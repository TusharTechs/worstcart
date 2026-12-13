"""Re-run WorstCart's search inside a local BoxLite micro-VM with outbound network off, and compare digests.

BoxLite (https://github.com/boxlite-ai/boxlite, Apache-2.0) boots a hardware-isolated micro-VM with its own Linux
kernel from an OCI image, on this machine, with no daemon and no account. WorstCart starts a fresh box from the
official python:3.12-slim image with outbound networking disabled, copies in only the standard-library search
core (worstcart/recheck.py: CORE_FILES) and the sale, runs the search, reads back the digest and removes the box.
The host pulls the image once; nothing is installed or downloaded inside the box. Optional: `pip install boxlite`.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from . import recheck

IMAGE = "python:3.12-slim"
PKG = Path(__file__).resolve().parent
NET_PROBE = ("import socket\ntry:\n socket.create_connection(('1.1.1.1', 443), timeout=3); print('reachable')\n"
             "except OSError as e:\n print('blocked: ' + type(e).__name__)")


def available() -> bool:
    try:
        import boxlite  # noqa: F401
        return True
    except ImportError:
        return False


def _summary(r: dict) -> dict:
    return {"digest": r["digest"], "python": r["python"], "platform": r["platform"], "search_seconds": r["seconds"],
            "verdict": r["summary"]["verdict"], "evaluations": r["summary"]["evaluations"]}


async def _run_in_box(promotions: list, spec: dict | None) -> dict:
    import boxlite
    net = boxlite.NetworkSpec(outbound=boxlite.OutboundNetworkSpec(mode="disabled"))
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "wc"
        (src / "worstcart").mkdir(parents=True)
        for name in recheck.CORE_FILES:
            shutil.copy(PKG / name, src / "worstcart" / name)
        (src / "job.json").write_text(json.dumps({"promotions": promotions, "spec": spec}))
        t0 = time.time()
        # BoxLite lets one process at a time hold a home directory; WORSTCART_BOXLITE_HOME gives a second process
        # (the tests, a CLI run beside the web app) its own.
        rt = boxlite.Boxlite(boxlite.Options(home_dir=os.environ.get("WORSTCART_BOXLITE_HOME") or None))
        try:
            return await _in(rt, boxlite, net, src, t0)
        finally:
            await _close(rt)


async def _close(rt) -> None:
    for name in ("shutdown", "close"):
        fn = getattr(rt, name, None)
        if fn:
            out = fn()
            if asyncio.iscoroutine(out) or isinstance(out, asyncio.Future):
                await out


async def _in(rt, boxlite, net, src: Path, t0: float) -> dict:
    async with boxlite.SimpleBox(image=IMAGE, network=net, memory_mib=1024, cpus=2, runtime=rt) as box:
        ready = time.time() - t0
        await box.copy_in(str(src) + "/.", "/wc")
        probe = await box.exec("python3", "-c", NET_PROBE)
        res = await box.exec("sh", "-c", "cd /wc && PYTHONDONTWRITEBYTECODE=1 python3 -m worstcart.recheck < job.json")
        if res.exit_code != 0:
            raise RuntimeError(f"re-check failed in the box (exit {res.exit_code}): {res.stderr[-400:]}")
        kernel = (await box.exec("uname", "-sr")).stdout.strip()
        box_id = box.id
    left = await rt.list_info()
    removed = all(getattr(i, "id", None) != box_id for i in left)
    return {"remote": json.loads(res.stdout.strip().splitlines()[-1]), "network_probe": probe.stdout.strip(),
            "removed": removed,
            "kernel": kernel, "box_id": box_id,
            "seconds": {"to_running": round(ready, 1), "total": round(time.time() - t0, 1)}}


def recheck_in_box(promotions: list, spec: dict | None) -> dict:
    """Run the exact search locally and in a fresh BoxLite micro-VM; report whether the digests match."""
    if not available():
        return {"available": False, "reason": "boxlite is not installed (pip install boxlite)"}
    local = recheck.run(promotions, spec)
    got = asyncio.run(_run_in_box(promotions, spec))
    return {"available": True, "match": got["remote"]["digest"] == local["digest"], "image": IMAGE,
            "outbound_network": "disabled", "network_probe": got["network_probe"], "kernel": got["kernel"],
            "box_id": got["box_id"], "removed": got["removed"], "box": _summary(got["remote"]), "local": _summary(local),
            "seconds": got["seconds"], "uploaded": recheck.CORE_FILES}
