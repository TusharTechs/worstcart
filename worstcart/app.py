"""Web app + JSON API + remote MCP endpoint, one process."""
from __future__ import annotations

import json
import os
import threading
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Optional AI-reader keys from the gitignored .env.local / .env (KEY=VALUE); real environment variables win.
for _f in (Path(__file__).resolve().parent.parent / ".env.local", Path(__file__).resolve().parent.parent / ".env"):
    if _f.is_file():
        for _l in _f.read_text().splitlines():
            if "=" in _l and not _l.lstrip().startswith("#"):
                _k, _v = _l.split("=", 1)
                if _k.strip() in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "WORSTCART_OPENAI_MODEL", "WORSTCART_READER"):
                    os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

from . import service  # noqa: E402
from .mcp_server import mcp  # noqa: E402

WEB = Path(__file__).parent / "web"
RESULTS = Path(__file__).resolve().parent.parent / "results"

mcp_app = mcp.streamable_http_app(streamable_http_path="/", stateless_http=True, json_response=True,
                                  host="0.0.0.0")


@asynccontextmanager
async def lifespan(app: FastAPI):
    threading.Thread(target=_warm_examples, daemon=True).start()
    async with mcp.session_manager.run():
        yield


def _warm_examples():
    """Read the page's example sales once at startup so the first click is instant (only if an AI reader is set)."""
    import re
    from . import brief as B
    from .catalog import SYNTHETIC_CATALOG
    if not B.ai_reader():
        return
    js = (WEB / "app.js").read_text()
    for ex in re.findall(r'"[^"]+": `([^`]+)`', js[: js.find("};")]):
        try:
            B.compile_brief(ex, SYNTHETIC_CATALOG)
        except Exception:
            pass


app = FastAPI(title="WorstCart", lifespan=lifespan)
app.mount("/mcp", mcp_app)
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def revalidate_pages(request: Request, call_next):
    """The page and its assets always revalidate (ETag), so a redeploy is never hidden behind a stale cache."""
    resp = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


JOBS = threading.BoundedSemaphore(int(os.environ.get("WORSTCART_MAX_JOBS", "2")))
MAX_BRIEF = 4000
MAX_PROMOS = 8


@contextmanager
def job():
    if not JOBS.acquire(blocking=False):
        raise HTTPException(429, "WorstCart is busy with other searches; try again in a few seconds")
    try:
        yield
    finally:
        JOBS.release()


class CheckIn(BaseModel):
    brief: Optional[str] = None
    promotions: Optional[list[dict[str, Any]]] = None
    spec: Optional[dict[str, Any]] = None


class ReplayIn(BaseModel):
    run_id: str
    kind: str
    which: str = "smallest"


class FixIn(BaseModel):
    run_id: str


class GateIn(BaseModel):
    run_id: str
    promotions: Optional[list[dict[str, Any]]] = None   # default: the run's own sale


class ReplayCartIn(BaseModel):
    promotions: list[dict[str, Any]]
    cart: dict[str, int]


class CompareIn(BaseModel):
    run_id: str
    promotions: list[dict[str, Any]]
    cart: dict[str, int]


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/catalog")
def catalog():
    return [{"handle": p.handle, "title": p.title, "price": float(p.price), "cost": float(p.cost),
             "collection": p.collection, "discountable": p.discountable} for p in service.CATALOG.products]


STUDY = Path(__file__).resolve().parent.parent / "study"


def _norm(promos: list[dict]) -> list:
    return sorted((p.get("name"), float(p.get("value") or 0), p.get("min_item_subtotal"), p.get("max_quantity"),
                   tuple(sorted(p.get("target_handles") or [])) or None, p.get("buy_min_qty") or 0) for p in promos)


def _label_versions(steps: list[dict]) -> None:
    """Name each sale the agent checked or launched by comparing its normalized promotions with the original
    reading and the fixes WorstCart offered. Labels come from the recorded data, never from the story."""
    original, offered = None, []
    for st in steps:
        o, i = st.get("output") or {}, st.get("input") or {}
        if st["tool"] == "verify_promotion" and i.get("brief") and original is None:
            original = o.get("promotions_json")
            st["version"] = "original sale"
        elif st["tool"] == "propose_fixes":
            offered = [f["promotions"] for f in o.get("fixes", [])]
        elif st["tool"] in ("verify_promotion", "create_promotion") and i.get("promotions") is not None:
            n = _norm(i["promotions"])
            if original is not None and n == _norm(original):
                st["version"] = "original sale"
            elif any(n == _norm(f) for f in offered):
                k = next(j for j, f in enumerate(offered) if n == _norm(f))
                st["version"] = f"fix option {k + 1}"
            else:
                st["version"] = "agent's own revision"
            base = original or []
            names = {p["name"]: p for p in base}
            diff = []
            for p in i["promotions"]:
                b = names.get(p["name"])
                if b and b.get("min_item_subtotal") != p.get("min_item_subtotal"):
                    diff.append(f"{p['name']} minimum ₹{b.get('min_item_subtotal')} → ₹{p.get('min_item_subtotal')}")
                if b and b.get("value") != p.get("value"):
                    diff.append(f"{p['name']} {b.get('value')} → {p.get('value')}")
                if b:
                    alld = {q.handle for q in service.CATALOG.products if q.discountable}
                    scope = lambda x: set(x.get("target_handles") or alld) if x.get("target") != "order" else alld
                    gone = scope(b) - scope(p)
                    if gone:
                        diff.append(f"{p['name']} no longer applies to "
                                    + ", ".join(sorted(service.CATALOG[h].title for h in gone)))
            gone = [n for n in names if n not in {p["name"] for p in i["promotions"]}]
            diff += [f"{g} removed" for g in gone]
            st["changes"] = diff


@app.get("/api/agent-demo")
def agent_demo():
    """The committed transcript of a real Claude Code agent using WorstCart's MCP tools, condensed for display."""
    f = STUDY / "agent_demo" / "transcript.json"
    if not f.exists():
        raise HTTPException(404, "no agent transcript")
    d = json.loads(f.read_text())
    steps, pending = [], {}
    for e in d["events"]:
        if e["type"] == "assistant":
            for c in e["content"]:
                if c.get("type") == "tool_use" and c["name"].startswith("mcp__worstcart__"):
                    st = {"tool": c["name"].split("__")[-1], "input": c["input"]}
                    pending[c["id"]] = st
                    steps.append(st)
        elif e["type"] == "tool_results":
            for c in e["content"] or []:
                if isinstance(c, dict) and c.get("tool_use_id") in pending:
                    txt = c["content"] if isinstance(c["content"], str) else " ".join(x.get("text", "") for x in c["content"])
                    try:
                        pending[c["tool_use_id"]]["output"] = json.loads(txt)
                    except ValueError:
                        pending[c["tool_use_id"]]["output"] = {"text": txt[:400]}
        elif e["type"] == "result":
            final = e
    _label_versions(steps)
    task = (STUDY / "agent_demo" / "task.md").read_text()
    return {"model": d["model"], "task": task, "steps": steps,
            "final": final.get("final_message", ""), "turns": final.get("num_turns"), "seconds": final.get("duration_s")}


@app.get("/api/stats")
def stats():
    out = {}
    for name in ("fidelity-1000.json", "benchmark.json", "agent-sales-withcost.json", "agent-sales-nocost.json", "campaign.json"):
        f = RESULTS / name
        if f.exists():
            d = json.loads(f.read_text())
            out[name.split(".")[0]] = d.get("summary") or {k: d[k] for k in ("scenarios", "fix", "live_check") if k in d}
    return out


@app.post("/api/check")
def check(body: CheckIn):
    if not body.brief and body.promotions is None:
        raise HTTPException(400, "Give a sale brief or promotions")
    if (body.brief and len(body.brief) > MAX_BRIEF) or (body.promotions and len(body.promotions) > MAX_PROMOS):
        raise HTTPException(413, f"Keep the brief under {MAX_BRIEF} characters and {MAX_PROMOS} promotions")
    with job():
        try:
            return service.check(brief=body.brief, promotions=body.promotions, spec=body.spec)
        except service.InvalidSale as e:
            raise HTTPException(422, "Medusa would refuse this sale: " + "; ".join(e.problems))


@app.post("/api/replay")
def replay(body: ReplayIn):
    if body.run_id not in service.RUNS:
        raise HTTPException(404, "Run expired; check the sale again")
    try:
        return service.replay_finding(body.run_id, body.kind, body.which)
    except Exception as e:  # referee down etc.
        return JSONResponse({"error": f"Checkout unavailable: {type(e).__name__}"}, status_code=503)


@app.post("/api/replay-cart")
def replay_cart(body: ReplayCartIn):
    if len(body.promotions) > MAX_PROMOS or sum(body.cart.values()) > 200 or any(q < 0 for q in body.cart.values()):
        raise HTTPException(413, "Cart or promotion list too large")
    return service.replay(body.promotions, body.cart)


@app.post("/api/compare")
def compare(body: CompareIn):
    """The identical basket priced under the original sale and a revised one (model prediction)."""
    if body.run_id not in service.RUNS:
        raise HTTPException(404, "Run expired; check the sale again")
    if len(body.promotions) > MAX_PROMOS or sum(body.cart.values()) > 200 or any(q < 0 for q in body.cart.values()):
        raise HTTPException(413, "Cart or promotion list too large")
    return service.compare(body.run_id, body.promotions, body.cart)


_SANDBOX_LOCK = threading.Lock()
_SANDBOX_STARTS: list[float] = []
SANDBOX_PER_HOUR = int(os.environ.get("WORSTCART_SANDBOX_PER_HOUR", "20"))   # each one spends Sandcovery credits


@app.post("/api/clean-room")
def clean_room(body: FixIn):
    """Re-run this sale's exact search on a fresh Sandcovery sandbox; one at a time, capped per hour."""
    import time
    if body.run_id not in service.RUNS:
        raise HTTPException(404, "Run expired; check the sale again")
    now = time.time()
    _SANDBOX_STARTS[:] = [t for t in _SANDBOX_STARTS if now - t < 3600]
    if len(_SANDBOX_STARTS) >= SANDBOX_PER_HOUR:
        raise HTTPException(429, "Clean-room re-checks are capped per hour on this demo; try again later")
    if not _SANDBOX_LOCK.acquire(blocking=False):
        raise HTTPException(429, "A clean-room re-check is already running; try again in a few seconds")
    try:
        _SANDBOX_STARTS.append(now)
        return service.clean_room(run_id=body.run_id)
    finally:
        _SANDBOX_LOCK.release()


@app.post("/api/clean-room-box")
def clean_room_box(body: FixIn):
    """Re-run this sale's exact search in a fresh local BoxLite micro-VM; one at a time."""
    if body.run_id not in service.RUNS:
        raise HTTPException(404, "Run expired; check the sale again")
    if not _SANDBOX_LOCK.acquire(blocking=False):
        raise HTTPException(429, "A clean-room re-check is already running; try again in a few seconds")
    try:
        return service.clean_room_box(run_id=body.run_id)
    finally:
        _SANDBOX_LOCK.release()


@app.post("/api/fixes")
def fixes(body: FixIn):
    if body.run_id not in service.RUNS:
        raise HTTPException(404, "Run expired; check the sale again")
    with job():
        return service.fixes(run_id=body.run_id)


@app.post("/api/gate")
def gate(body: GateIn):
    """The same create_promotion gate an AI agent gets over MCP. On this demo store, anything created is
    switched off again right away so the store stays clean."""
    from . import mcp_server
    if body.run_id not in service.RUNS:
        raise HTTPException(404, "Run expired; check the sale again")
    promos = body.promotions or service.RUNS[body.run_id]["result"]["promotions"]
    if len(promos) > MAX_PROMOS:
        raise HTTPException(413, "Too many promotions")
    with job():
        out = mcp_server._create(promos, body.run_id, None, None, "worstcart-web")
    if out.get("created") and out.get("codes"):
        try:
            from .referee import Referee
            Referee().deactivate(out["codes"])
            out["demo_note"] = "Created on the demo Medusa store, then switched off again."
        except Exception:
            out["demo_note"] = "Created on the demo Medusa store."
    return out


@app.get("/.well-known/worstcart-receipt-key.json")
def receipt_key():
    from . import receipts
    return receipts.public_key_info()


class ReceiptIn(BaseModel):
    body: dict[str, Any]
    hash: Optional[str] = None
    providerSignature: str


@app.post("/api/receipts/verify")
def verify_receipt(r: ReceiptIn):
    from . import receipts
    return {"valid": receipts.verify(r.model_dump())}


@app.get("/.well-known/agent-card.json")
def agent_card(request: Request):
    """A2A agent card (same shape Wellknown serves for itself), so agent indexes can find and probe WorstCart."""
    from . import receipts
    base = str(request.base_url).rstrip("/")
    return {
        "protocolVersion": "0.3.0",
        "name": "WorstCart",
        "description": "Pre-launch gate for store promotions: finds the exact cart where stacked discounts sell below "
                       "cost or break the banner / minimum-spend promise, replays it on a real Medusa checkout, proposes "
                       "re-verified fixes, and refuses to create a sale that fails. Every decision is a signed receipt.",
        "url": f"{base}/mcp/",
        "preferredTransport": "MCP",
        "version": "0.1.0",
        "capabilities": {"streaming": False, "pushNotifications": False},
        "defaultInputModes": ["application/json", "text/plain"],
        "defaultOutputModes": ["application/json"],
        "skills": [
            {"id": "verify_promotion", "name": "Verify a sale", "description": "Search every cart for rule breaks; exact carts or stated bounds.", "tags": ["commerce.pricing", "promotions", "medusa"]},
            {"id": "propose_fixes", "name": "Propose verified fixes", "description": "Ranked edits that pass every check.", "tags": ["commerce.pricing"]},
            {"id": "replay_on_checkout", "name": "Replay on the real checkout", "description": "Price the failing cart on live Medusa.", "tags": ["commerce.ecommerce", "medusa"]},
            {"id": "create_promotion", "name": "Gated create", "description": "Creates the sale on the store only if it passes; refuses otherwise.", "tags": ["commerce.pricing", "guardrail"]},
        ],
        "additionalInterfaces": [{"url": f"{base}/mcp/", "transport": "MCP"}, {"url": f"{base}/api", "transport": "HTTP+JSON"}],
        "x-receipts": {"format": "Wellknown Signed task receipts v1", "key": f"{base}/.well-known/worstcart-receipt-key.json",
                       "provider": receipts.PROVIDER_ID},
        "x-demo-data": "synthetic catalog, prices and costs",
    }
