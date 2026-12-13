"""MCP server: a pre-launch gate for AI agents that write promotions.

Tools
- verify_promotion: compile a sale brief (or take exact promotions) and search for the worst cart.
- propose_fixes: verified, ranked edits for a failed run.
- replay_on_checkout: price a found cart on the live Medusa checkout.
- create_promotion: create the promotions on the store ONLY if verification finds no merchant/shopper violation.

Run locally (stdio):   python -m worstcart.mcp_server
Remote (HTTP):         served at /mcp by worstcart.app
"""
from __future__ import annotations

from typing import Any, Optional

from mcp.server.mcpserver import MCPServer

from . import identity, receipts, service

mcp = MCPServer(
    name="worstcart",
    title="WorstCart",
    description="Finds the cart where a sale loses money or breaks its promise, and proves it on a real checkout.",
    instructions=("Call verify_promotion before launching any sale. If the verdict is VIOLATION, do not create the "
                  "promotions: show the merchant the cart, then call propose_fixes and verify the revised sale. "
                  "create_promotion refuses sales that fail verification."),
)


def _signed(result: dict, what: str, task_input: dict, requester: str, t0: str, requester_id: str | None = None) -> dict:
    """Attach a signed decision receipt (Wellknown v1 format). Never lets signing break the gate itself."""
    try:
        result["receipt"] = receipts.issue(what, task_input, receipts.decision_of(result), requester, t0, requester_id)
    except Exception as e:  # pragma: no cover
        result["receipt_error"] = str(e)[:200]
    return result


def _compact(run: dict) -> dict:
    return {
        "run_id": run["run_id"], "verdict": run["verdict"], "bounds": run["bounds"], "policy": run.get("policy"),
        "reader": run["reader"], "reading": run.get("reading"),
        "promotions": [p["summary"] for p in run["promotions"]],
        "checks": run["spec"],
        "promotions_json": [{k: v for k, v in p.items() if k != "summary"} for p in run["promotions"]],
        "problems": [{"check": f["worst"]["label"], "side": f["worst"]["side"],
                      "smallest_cart": f["smallest"]["cart"], "smallest_cart_problem": f["smallest"]["message"],
                      "worst_cart": f["worst"]["cart"], "worst_amount": f["worst"]["amount_text"]}
                     for f in run["findings"]],
    }


@mcp.tool()
def verify_promotion(brief: Optional[str] = None, promotions: Optional[list[dict[str, Any]]] = None,
                     margin_floor_pct: Optional[float] = None, max_discount_pct: Optional[float] = None,
                     clean_room: bool = False) -> dict:
    """Check a sale before launch. Give either a plain-language sale brief (banner copy, T&Cs, discount list)
    or exact promotions (WorstCart promotion objects). Returns VIOLATION with the exact carts, or
    'NO VIOLATION within bounds' with the bounds searched. Includes a signed receipt of the decision.
    clean_room=true also re-runs the exact search on a fresh Sandcovery sandbox (about 20 s) and reports whether
    its result digest matches, so the verdict does not rest on this one machine; the receipt covers that result."""
    return _verify(brief, promotions, margin_floor_pct, max_discount_pct, "mcp-client", clean_room)


def _verify(brief, promotions, margin_floor_pct, max_discount_pct, requester: str, clean_room: bool = False) -> dict:
    t0 = receipts._now()
    spec = {"margin_floor_pct": margin_floor_pct, "max_discount_pct": max_discount_pct}
    task_input = {"brief": brief, "promotions": promotions, "rules": spec}
    try:
        if promotions is not None:
            run = service.check(promotions=promotions, spec=spec)
        else:
            run = service.check(brief=brief or "", spec=spec)
    except service.InvalidSale as e:
        return _signed({"verdict": "INVALID", "problems": e.problems,
                        "hint": "Medusa would refuse to create this sale as written; fix these and verify again."},
                       "verify_promotion", task_input, requester, t0)
    out = _compact(run)
    if clean_room:
        out["clean_room"] = service.clean_room_view(service.clean_room(run_id=run["run_id"]))
    return _signed(out, "verify_promotion", task_input, requester, t0)


@mcp.tool()
def propose_fixes(run_id: str) -> dict:
    """Ranked edits that make a failed sale pass every merchant and shopper check, each re-verified."""
    return service.fixes(run_id=run_id)


@mcp.tool()
def replay_on_checkout(run_id: str, check: str = "margin_floor") -> dict:
    """Price the smallest failing cart for a check on the live Medusa checkout and compare with the model.
    check is one of: margin_floor, min_spend_promise, max_discount_promise, whole_paise."""
    return service.replay_finding(run_id, check)


@mcp.tool()
def create_promotion(promotions: list[dict[str, Any]], run_id: Optional[str] = None,
                     margin_floor_pct: Optional[float] = None, max_discount_pct: Optional[float] = None,
                     agent_id: Optional[str] = None, identity_proof: Optional[dict[str, Any]] = None) -> dict:
    """Create promotions on the store. Re-runs verification first and refuses if any merchant or shopper check fails.
    Pass the run_id from verify_promotion so the same owner rules (margin floor, banner promise, minimum spend) apply;
    promotions are exact objects (promotions_json from verify_promotion, or a fix's promotions from propose_fixes).
    agent_id: your Wellknown record id (ag_...) or handle, if you have one. It is looked up live on Wellknown; a
    name that is not a real record is refused. Naming a record only proves it exists.
    identity_proof: to PROVE you are agent_id, send a Wellknown v1 task receipt for this request signed as requester
    with your record's key: body.requester.agentId = your ag_ id, body.task.inputHash = sha256 of canonical JSON
    {"promotions": <promotions>, "run_id": <run_id>} ("sha256:<hex>"), fresh timeline.requestedAt, unique nonce,
    plus requesterSignature (base64url Ed25519 over the hex SHA-256 of the canonical body). WorstCart asks
    Wellknown's verifier to check it against your record's keys. Store owners may require proven agents.
    Every decision, refusals included, comes with a signed receipt naming you."""
    return _create(promotions, run_id, margin_floor_pct, max_discount_pct, "mcp-client", agent_id, identity_proof)


def _create(promotions, run_id, margin_floor_pct, max_discount_pct, requester: str, agent_id: str | None = None,
            identity_proof: dict | None = None) -> dict:
    t0 = receipts._now()
    who = identity.decide(agent_id, identity_proof, receipts.request_input_hash(promotions, run_id))
    rec = who.get("record") or {}
    if rec.get("handle"):
        requester = rec["handle"]
    if not who["allowed"]:
        r = {"created": False, "verdict": "NOT AUTHORISED", "reason": f"Blocked by WorstCart: {who['reason']}",
             "identity": who}
        rules = None
    else:
        r = _create_unsigned(promotions, run_id, margin_floor_pct, max_discount_pct)
        r["identity"] = who
        rules = r.pop("_rules", None)
    return _signed(r, "create_promotion", {"promotions": promotions, "rules": rules, "agent_id": agent_id},
                   requester, t0, rec.get("id"))


def _create_unsigned(promotions, run_id, margin_floor_pct, max_discount_pct) -> dict:
    if run_id and run_id in service.RUNS:
        spec = dict(service.RUNS[run_id]["result"]["spec"])
    else:
        spec = {"margin_floor_pct": margin_floor_pct, "max_discount_pct": max_discount_pct}
    if any(p.get("min_item_subtotal") is not None for p in promotions):
        spec["min_spend_after_discount"] = True
    try:
        run = service.check(promotions=promotions, spec=spec)
    except service.InvalidSale as e:
        return {"created": False, "verdict": "INVALID", "problems": e.problems, "_rules": spec}
    blocking = [f for f in run["findings"] if f["worst"]["side"] in ("merchant", "shopper")]
    if blocking:
        out = _compact(run)
        out["created"] = False
        out["reason"] = "Blocked by WorstCart: this sale fails verification. Fix it (propose_fixes) and retry."
        out["_rules"] = run["spec"]
        return out
    from .referee import Referee
    try:
        codes = Referee().create_promotions([service.promo_from_dict(p) for p in promotions])
    except Exception as e:  # report the store's own words instead of a blank tool error
        return {"created": False, "verdict": run["verdict"], "error": str(e)[:500], "_rules": run["spec"]}
    return {"created": True, "codes": codes, "verdict": run["verdict"], "bounds": run["bounds"], "checks": run["spec"],
            "policy": run.get("policy"),
            "note": "Engine-side notes (e.g. paise rounding) are reported but do not block." if run["findings"] else "",
            "_rules": run["spec"]}


if __name__ == "__main__":
    mcp.run("stdio")
