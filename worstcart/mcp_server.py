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
    if promotions is not None:
        run = service.check(promotions=promotions, spec=spec)
    else:
        run = service.check(brief=brief or "", spec=spec)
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
def create_promotion(promotions: list[dict[str, Any]], margin_floor_pct: Optional[float] = None,
                     max_discount_pct: Optional[float] = None) -> dict:
    """Create promotions on the store. Runs verify first and refuses if any merchant or shopper check fails."""
    run = service.check(promotions=promotions,
                        spec={"margin_floor_pct": margin_floor_pct, "max_discount_pct": max_discount_pct})
    blocking = [f for f in run["findings"] if f["worst"]["side"] in ("merchant", "shopper")]
    if blocking:
        out = _compact(run)
        out["created"] = False
        out["reason"] = "Blocked by WorstCart: this sale fails verification. Fix it (propose_fixes) and retry."
        return out
    from .referee import Referee
    codes = Referee().create_promotions([service.promo_from_dict(p) for p in promotions])
    return {"created": True, "codes": codes, "verdict": run["verdict"], "bounds": run["bounds"],
            "note": "Engine-side notes (e.g. paise rounding) are reported but do not block." if run["findings"] else ""}


if __name__ == "__main__":
    mcp.run("stdio")
