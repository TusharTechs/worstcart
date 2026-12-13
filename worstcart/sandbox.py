"""Re-run WorstCart's search on a fresh machine through Sandcovery, and compare digests.

Sandcovery (https://www.sandcovery.com) routes one API call to an ephemeral sandbox on a cloud provider. WorstCart
creates one, uploads only the standard-library search core (worstcart/recheck.py: CORE_FILES) and the sale, runs
the search there, reads back the digest and destroys the sandbox. Nothing is installed and nothing is downloaded
inside the sandbox; the store, the keys and this machine's state never leave it.

Key: SANDCOVERY_API_KEY in the environment or in the repo's .env (never logged, never returned).
"""
from __future__ import annotations

import io
import json
import os
import tarfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import recheck

API = os.environ.get("SANDCOVERY_API", "https://www.sandcovery.com/api/v1")
SLUG = os.environ.get("WORSTCART_SANDBOX_SLUG", "sandcovery/2x4:cheapest")
TTL = 300                     # Sandcovery destroys the sandbox after 5 minutes even if WorstCart never comes back
PKG = Path(__file__).resolve().parent
ROOT = PKG.parent


class SandboxError(RuntimeError):
    pass


def _key() -> str | None:
    k = os.environ.get("SANDCOVERY_API_KEY")
    if not k and (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text().splitlines():
            if line.startswith("SANDCOVERY_API_KEY="):
                k = line.split("=", 1)[1].strip().strip('"').strip("'")
    return k or None


def available() -> bool:
    return _key() is not None


def _call(method: str, path: str, body=None, raw: bytes | None = None, headers: dict | None = None, timeout=120):
    h = {"Authorization": "Bearer " + (_key() or ""), "Accept": "application/json",
         "Content-Type": "application/octet-stream" if raw is not None else "application/json",
         "User-Agent": "worstcart-recheck/1"}
    h.update(headers or {})
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(API + path, method=method, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def _bundle() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in recheck.CORE_FILES:
            tar.add(PKG / name, arcname=f"worstcart/{name}")
    return buf.getvalue()


def _create() -> tuple[dict, list]:
    """Prefer a sandbox with no outbound network; fall back to the provider's default and say so."""
    tried = []
    for egress in ({"mode": "deny_all"}, None):
        body = {"slug": SLUG, "ttl_seconds": TTL}
        if egress:
            body["egress"] = egress
        code, out = _call("POST", "/sandboxes", body, headers={"Idempotency-Key": "worstcart-" + uuid.uuid4().hex})
        tried.append({"egress": (egress or {}).get("mode", "provider default"), "http": code,
                      "error": out.get("error") if code >= 300 else None})
        if code < 300:
            return out, tried
    raise SandboxError(f"Sandcovery could not create a sandbox: {out.get('error')}: {str(out.get('message'))[:200]}")


def recheck_in_sandbox(promotions: list, spec: dict | None) -> dict:
    """Run the exact search locally and in a fresh Sandcovery sandbox; report whether the digests match."""
    if not available():
        return {"available": False, "reason": "SANDCOVERY_API_KEY is not set"}
    local = recheck.run(promotions, spec)
    t0 = time.time()
    box, tried = _create()
    sid = box["id"]
    out = {"available": True, "sandbox_id": sid, "egress_attempts": tried}
    try:
        while box.get("status") == "creating" and time.time() - t0 < 120:
            time.sleep(1.5)
            _, box = _call("GET", f"/sandboxes/{sid}")
        if box.get("status") != "running":
            raise SandboxError(f"sandbox ended up {box.get('status')}: {box.get('end_reason')}")
        ready = time.time() - t0
        job = json.dumps({"promotions": promotions, "spec": spec}).encode()
        for path, data in (("/tmp/wc/core.tgz", _bundle()), ("/tmp/wc/job.json", job)):
            code, res = _call("PUT", f"/sandboxes/{sid}/files/content?path={path}", raw=data)
            if code >= 300:
                raise SandboxError(f"upload {path} failed: HTTP {code} {res.get('error')}")
        code, res = _call("POST", f"/sandboxes/{sid}/exec", {
            "command": "cd /tmp/wc && tar xzf core.tgz && PYTHONDONTWRITEBYTECODE=1 python3 -m worstcart.recheck < job.json",
            "timeout_seconds": 120}, timeout=180)
        if code >= 300 or res.get("exit_code") != 0:
            raise SandboxError(f"re-check failed in the sandbox (exit {res.get('exit_code')}): {res.get('stderr', '')[-400:]}")
        remote = json.loads(res["stdout"].strip().splitlines()[-1])
        out.update({
            "match": remote["digest"] == local["digest"],
            "provider": box.get("provider"), "slug": box.get("slug"),
            "egress": (box.get("egress") or {}).get("mode"),
            "sandbox": {"digest": remote["digest"], "python": remote["python"], "platform": remote["platform"],
                        "search_seconds": remote["seconds"], "verdict": remote["summary"]["verdict"],
                        "evaluations": remote["summary"]["evaluations"]},
            "local": {"digest": local["digest"], "python": local["python"], "platform": local["platform"],
                      "search_seconds": local["seconds"], "verdict": local["summary"]["verdict"],
                      "evaluations": local["summary"]["evaluations"]},
            "seconds": {"to_running": round(ready, 1), "total": round(time.time() - t0, 1)},
            "uploaded": recheck.CORE_FILES,
        })
        return out
    finally:
        code, res = _call("DELETE", f"/sandboxes/{sid}")
        out["destroyed"] = code < 300 and res.get("status") in ("destroyed", "destroying")
