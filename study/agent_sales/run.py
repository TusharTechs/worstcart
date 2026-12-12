"""AI-written sales study.

An AI marketing agent (Claude Opus 5.5, prompt in prompt.md, given unit costs and the owner's three rules, and not
told that any checker exists) wrote 24 sales as exact promotion objects (sales.json, kept verbatim).
This script checks every sale with WorstCart and replays each failing sale's smallest breaking cart on the live
Medusa 2.23.2 store, so every reported failure is confirmed by the real checkout, not just by WorstCart's model.

Usage: python study/agent_sales/run.py [sales.json|sales-nocost.json]   (needs the Medusa referee on MEDUSA_URL, default http://localhost:9000)
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from worstcart import service  # noqa: E402

HERE = Path(__file__).resolve().parent
RULE_KINDS = {"margin_floor": "rule 1 (below cost)", "max_discount_promise": "rule 2 (banner promise)",
              "min_spend_promise": "rule 3 (minimum spend)"}


def main(name="sales.json"):
    sales = json.loads((HERE / name).read_text())["sales"]
    rows, t0 = [], time.time()
    for s in sales:
        has_min = any(p.get("min_item_subtotal") is not None for p in s["promotions"])
        spec = {"margin_floor_pct": 0, "max_discount_pct": s.get("max_discount_pct"), "min_spend_after_discount": has_min}
        try:
            run = service.check(promotions=s["promotions"], spec=spec)
        except Exception as e:  # malformed promotion from the agent
            rows.append({"id": s["id"], "occasion": s["occasion"], "banner": s.get("banner"), "error": f"{type(e).__name__}: {e}"})
            continue
        broken = []
        for f in run["findings"]:
            k = f["smallest"]["kind"]
            if k not in RULE_KINDS:
                continue
            rep = service.replay_finding(run["run_id"], k, "smallest")
            broken.append({"rule": RULE_KINDS[k], "cart": f["smallest"]["cart"], "items": f["smallest"]["items"],
                           "problem": f["smallest"]["message"], "amount": f["smallest"]["amount_text"],
                           "worst_amount": f["worst"]["amount_text"],
                           "medusa_total": rep.get("engine_total_exact"), "medusa_agrees": rep.get("agree"),
                           "medusa_margin": rep.get("engine_margin")})
        rows.append({"id": s["id"], "occasion": s["occasion"], "banner": s.get("banner"),
                     "promotions": [p["summary"] for p in run["promotions"]], "verdict_bounds": run["bounds"],
                     "carts_searched": run["evaluations"], "breaks": broken})
        print(s["id"], "BREAKS" if broken else "ok", [b["rule"] for b in broken], flush=True)
    ok = [r for r in rows if "error" not in r]
    failing = [r for r in ok if r["breaks"]]
    confirmed = [r for r in failing if all(b["medusa_agrees"] for b in r["breaks"])]
    by_rule = {v: sum(1 for r in ok for b in r["breaks"] if b["rule"] == v) for v in RULE_KINDS.values()}
    below_cost = [b for r in ok for b in r["breaks"] if b["rule"] == RULE_KINDS["margin_floor"]]
    summary = {"sales": len(sales), "checked": len(ok), "malformed": len(rows) - len(ok),
               "sales_breaking_a_rule": len(failing), "confirmed_on_medusa": len(confirmed), "breaks_by_rule": by_rule,
               "smallest_below_cost_cart_items": min((b["items"] for b in below_cost), default=None),
               "seconds": round(time.time() - t0, 1), "author_model": "claude-opus-5-5 (Claude Code subagent)",
               "checker": "WorstCart search + live Medusa 2.23.2 replay"}
    summary["condition"] = "no unit costs given" if "nocost" in name else "unit costs given"
    out = "agent-sales-nocost.json" if "nocost" in name else "agent-sales-withcost.json"
    (ROOT / "results" / out).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:2])
