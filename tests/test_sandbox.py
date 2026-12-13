"""Clean-room re-check: the digest is machine-independent, and the Sandcovery flow is driven correctly (offline)."""
import io
import json
import os
import subprocess
import sys
import tarfile

os.environ.setdefault("WORSTCART_READER", "rules")
from worstcart import recheck, sandbox, service  # noqa: E402
from tests.test_gate import BRIEF  # noqa: E402

RUN = service.check(brief=BRIEF)
JOB = {"promotions": RUN["promotions"], "spec": RUN["spec"]}


def test_digest_is_stable_across_processes_and_hash_seeds():
    digests = set()
    for seed in ("0", "7"):
        out = subprocess.run([sys.executable, "-m", "worstcart.recheck"], input=json.dumps(JOB), capture_output=True,
                             text=True, check=True, env={**os.environ, "PYTHONHASHSEED": seed})
        digests.add(json.loads(out.stdout)["digest"])
    assert digests == {recheck.run(JOB["promotions"], JOB["spec"])["digest"]}


def test_digest_changes_when_the_sale_changes():
    other = [dict(p) for p in JOB["promotions"]]
    other[0]["value"] = (other[0]["value"] or 0) + 1
    assert recheck.run(other, JOB["spec"])["digest"] != recheck.run(JOB["promotions"], JOB["spec"])["digest"]


def test_core_bundle_is_standard_library_only():
    names = tarfile.open(fileobj=io.BytesIO(sandbox._bundle())).getnames()
    assert names == [f"worstcart/{n}" for n in recheck.CORE_FILES]
    for n in recheck.CORE_FILES:
        src = (sandbox.PKG / n).read_text()
        assert "import requests" not in src and "fastapi" not in src and "openai" not in src and "anthropic" not in src


def test_sandbox_flow_creates_uploads_runs_and_destroys(monkeypatch):
    calls = []
    local = recheck.run(JOB["promotions"], JOB["spec"])

    def fake(method, path, body=None, raw=None, headers=None, timeout=120):
        calls.append((method, path.split("?")[0], (body or {}).get("egress")))
        if method == "POST" and path == "/sandboxes":
            if (body or {}).get("egress"):
                return 422, {"error": "unsupported"}
            return 201, {"id": "sbx_test", "status": "running", "provider": "ec2", "slug": "ec2/2x4",
                         "egress": {"mode": "allow_all"}}
        if method == "PUT":
            return 200, {"path": path}
        if path.endswith("/exec"):
            return 200, {"exit_code": 0, "stderr": "", "stdout": json.dumps({**local, "python": "3.9.25"})}
        if method == "DELETE":
            return 200, {"status": "destroyed"}
        raise AssertionError(path)

    monkeypatch.setenv("SANDCOVERY_API_KEY", "test")
    monkeypatch.setattr(sandbox, "_call", fake)
    r = sandbox.recheck_in_sandbox(JOB["promotions"], JOB["spec"])
    assert r["match"] and r["destroyed"] and r["egress"] == "allow_all"
    assert [a["egress"] for a in r["egress_attempts"]] == ["deny_all", "provider default"]
    assert [c[0] for c in calls] == ["POST", "POST", "PUT", "PUT", "POST", "DELETE"]


def test_sandbox_is_destroyed_even_when_the_run_fails(monkeypatch):
    seen = []

    def fake(method, path, body=None, raw=None, headers=None, timeout=120):
        seen.append(method)
        if method == "POST" and path == "/sandboxes":
            return 201, {"id": "sbx_x", "status": "running", "egress": {"mode": "allow_all"}}
        if method == "PUT":
            return 200, {}
        if path.endswith("/exec"):
            return 200, {"exit_code": 1, "stderr": "boom", "stdout": ""}
        return 200, {"status": "destroyed"}

    monkeypatch.setenv("SANDCOVERY_API_KEY", "test")
    monkeypatch.setattr(sandbox, "_call", fake)
    out = service.clean_room(promotions=JOB["promotions"], spec=JOB["spec"])
    assert "error" in out and seen[-1] == "DELETE"


def test_mismatch_is_reported(monkeypatch):
    def fake(method, path, body=None, raw=None, headers=None, timeout=120):
        if method == "POST" and path == "/sandboxes":
            return 201, {"id": "sbx_y", "status": "running", "egress": {"mode": "allow_all"}}
        if path.endswith("/exec"):
            bad = recheck.run(JOB["promotions"], JOB["spec"]); bad["digest"] = "sha256:different"
            return 200, {"exit_code": 0, "stderr": "", "stdout": json.dumps(bad)}
        return 200, {"status": "destroyed"}

    monkeypatch.setenv("SANDCOVERY_API_KEY", "test")
    monkeypatch.setattr(sandbox, "_call", fake)
    assert sandbox.recheck_in_sandbox(JOB["promotions"], JOB["spec"])["match"] is False


def test_off_without_a_key(monkeypatch):
    monkeypatch.delenv("SANDCOVERY_API_KEY", raising=False)
    monkeypatch.setattr(sandbox, "ROOT", sandbox.PKG)   # no .env there
    assert sandbox.recheck_in_sandbox(JOB["promotions"], JOB["spec"]) == {"available": False,
                                                                          "reason": "SANDCOVERY_API_KEY is not set"}
