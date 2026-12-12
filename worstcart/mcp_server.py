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

from . import service

mcp = MCPServer(
    name="worstcart",
    title="WorstCart",
    description="Finds the cart where a sale loses money or breaks its promise, and proves it on a real checkout.",
    instructions=("Call verify_promotion before launching any sale. If the verdict is VIOLATION, do not create the "
                  "promotions: show the merchant the cart, then call propose_fixes and verify the revised sale. "
                  "create_promotion refuses sales that fail verification."),
)


def _compact(run: dict) -> dict:
    return {
        "run_id": run["run_id"], "verdict": run["verdict"], "bounds": run["bounds"],
        "reader": run["reader"], "promotions": [p["summary"] for p in run["promotions"]],
        "checks": run["spec"],
        "promotions_json": [{k: v for k, v in p.items() if k != "summary"} for p in run["promotions"]],
        "problems": [{"check": f["worst"]["label"], "side": f["worst"]["side"],
                      "smallest_cart": f["smallest"]["cart"], "smallest_cart_problem": f["smallest"]["message"],
                      "worst_cart": f["worst"]["cart"], "worst_amount": f["worst"]["amount_text"]}
                     for f in run["findings"]],
    }


@mcp.tool()
def verify_promotion(brief: Optional[str] = None, promotions: Optional[list[dict[str, Any]]] = None,
                     margin_floor_pct: Optional[float] = None, max_discount_pct: Optional[float] = None) -> dict:
    """Check a sale before launch. Give either a plain-language sale brief (banner copy, T&Cs, discount list)
    or exact promotions (WorstCart promotion objects). Returns VIOLATION with the exact carts, or
    'NO VIOLATION within bounds' with the bounds searched."""
    spec = {"margin_floor_pct": margin_floor_pct, "max_discount_pct": max_discount_pct}
    try:
        if promotions is not None:
            run = service.check(promotions=promotions, spec=spec)
        else:
            run = service.check(brief=brief or "", spec=spec)
    except service.InvalidSale as e:
        return {"verdict": "INVALID", "problems": e.problems,
                "hint": "Medusa would refuse to create this sale as written; fix these and verify again."}
    return _compact(run)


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
                     margin_floor_pct: Optional[float] = None, max_discount_pct: Optional[float] = None) -> dict:
    """Create promotions on the store. Re-runs verification first and refuses if any merchant or shopper check fails.
    Pass the run_id from verify_promotion so the same owner rules (margin floor, banner promise, minimum spend) apply;
    promotions are exact objects (promotions_json from verify_promotion, or a fix's promotions from propose_fixes)."""
    if run_id and run_id in service.RUNS:
        spec = dict(service.RUNS[run_id]["result"]["spec"])
    else:
        spec = {"margin_floor_pct": margin_floor_pct, "max_discount_pct": max_discount_pct}
    if any(p.get("min_item_subtotal") is not None for p in promotions):
        spec["min_spend_after_discount"] = True
    try:
        run = service.check(promotions=promotions, spec=spec)
    except service.InvalidSale as e:
        return {"created": False, "verdict": "INVALID", "problems": e.problems}
    blocking = [f for f in run["findings"] if f["worst"]["side"] in ("merchant", "shopper")]
    if blocking:
        out = _compact(run)
        out["created"] = False
        out["reason"] = "Blocked by WorstCart: this sale fails verification. Fix it (propose_fixes) and retry."
        return out
    from .referee import Referee
    try:
        codes = Referee().create_promotions([service.promo_from_dict(p) for p in promotions])
    except Exception as e:  # report the store's own words instead of a blank tool error
        return {"created": False, "verdict": run["verdict"], "error": str(e)[:500]}
    return {"created": True, "codes": codes, "verdict": run["verdict"], "bounds": run["bounds"], "checks": run["spec"],
            "note": "Engine-side notes (e.g. paise rounding) are reported but do not block." if run["findings"] else ""}


if __name__ == "__main__":
    mcp.run("stdio")
