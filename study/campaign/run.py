"""Campaign-level estimate: what the demo Diwali sale costs over a whole campaign of orders.

Everything here is SYNTHETIC and stated: the catalog, its costs, the basket-size and product-popularity
assumptions below. Orders are priced with WorstCart's exact Medusa model (1,000/1,000 agreement with live
Medusa, see results/fidelity-1000.json), and a random sample is re-priced on the live Medusa checkout.

Per order we measure three kinds of money given away against the owner's own rules:
  below_cost   cost of goods minus what the shopper pays, when the order sells below cost
  over_banner  discount beyond the "up to 50% off" banner promise
  unearned     "₹300 off above ₹999" paid on an order where the shopper pays less than ₹999
They can overlap on one order, so the per-order leak is the LARGEST of the three (a lower bound, no double count).

Usage: python study/campaign/run.py [--live N]   -> results/campaign.json
"""
from __future__ import annotations

import json
import random
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from worstcart import medusa_profile as M, service  # noqa: E402
from worstcart.catalog import SYNTHETIC_CATALOG as C  # noqa: E402

BRIEF = """DIWALI DHAMAKA — up to 50% off!
10% off everything sitewide.
Flat ₹300 off on orders above ₹999.
Socks: 50% off.
Buy 2 tees or caps, get 1 tote free."""

# ASSUMPTIONS (synthetic, stated). Items per order, and how often each product is picked.
BASKETS = {
    "small baskets": {1: 55, 2: 25, 3: 12, 4: 5, 5: 2, 6: 1},
    "base": {1: 40, 2: 27, 3: 16, 4: 9, 5: 5, 6: 3},
    "large baskets": {1: 25, 2: 25, 3: 20, 4: 14, 5: 9, 6: 7},
}
POPULARITY = {"classic-tee": 30, "sport-socks-3": 25, "canvas-cap": 12, "tote-bag": 12,
              "zip-hoodie": 10, "runner-sneakers": 6, "gift-wrap": 5}
ORDERS = 10_000
SEED = 48


def draw(rng: random.Random, sizes: dict) -> dict:
    n = rng.choices(list(sizes), weights=list(sizes.values()))[0]
    cart: dict[str, int] = {}
    for h in rng.choices(list(POPULARITY), weights=list(POPULARITY.values()), k=n):
        cart[h] = cart.get(h, 0) + 1
    return cart


def leak(pc, spec, promos) -> dict:
    below = max(F(0), pc.cost - pc.item_total)
    over = F(0)
    if spec.max_discount_pct is not None:
        over = max(F(0), pc.discount_total - pc.item_subtotal * spec.max_discount_pct / 100)
    unearned = F(0)
    for p in promos:
        need = p.promised_min if p.promised_min is not None else p.min_item_subtotal
        if need is not None and p.name in pc.applied and pc.item_total < need:
            unearned += pc.applied[p.name]
    return {"below_cost": below, "over_banner": over, "unearned": unearned, "leak": max(below, over, unearned)}


def campaign(promos, spec, sizes, seed=SEED, n=ORDERS):
    rng = random.Random(seed)
    tot = {k: F(0) for k in ("below_cost", "over_banner", "unearned", "leak", "revenue", "margin", "savings")}
    broken = 0
    carts = []
    for _ in range(n):
        cart = draw(rng, sizes)
        pc = M.price(cart, promos, C)
        lk = leak(pc, spec, promos)
        for k in ("below_cost", "over_banner", "unearned", "leak"):
            tot[k] += lk[k]
        tot["revenue"] += pc.item_total
        tot["margin"] += pc.margin
        tot["savings"] += pc.discount_total
        broken += lk["leak"] > 0
        carts.append(cart)
    per1k = {k: round(float(v) * 1000 / n, 2) for k, v in tot.items()}
    return {"orders": n, "orders_breaking_a_rule": broken, "share_breaking": round(broken / n, 4),
            "per_1000_orders": per1k}, carts


def main(live: int = 0):
    base = service.check(brief=BRIEF)
    promos = [service.promo_from_dict(p) for p in base["promotions"]]
    spec = service.spec_from_dict(base["spec"])
    fx = service.fixes(run_id=base["run_id"])["fixes"][0]
    fix_promos = [service.promo_from_dict(p) for p in fx["promotions"]]
    out = {"what": "Demo Diwali sale over a simulated campaign. SYNTHETIC catalog, costs and order mix; assumptions below.",
           "brief": BRIEF, "assumptions": {"orders_per_scenario": ORDERS, "seed": SEED, "items_per_order_weights": BASKETS,
                                          "product_popularity_weights": POPULARITY,
                                          "leak_definition": "per order, the largest of: below-cost shortfall, discount beyond the banner %, min-spend discount paid below the minimum"},
           "fix": {"steps": fx["steps"], "reach_kept": fx["reach_kept"]}, "scenarios": {}}
    for name, sizes in BASKETS.items():
        as_written, carts = campaign(promos, spec, sizes)
        fixed, _ = campaign(fix_promos, spec, sizes)
        out["scenarios"][name] = {"as_written": as_written, "with_fix": fixed}
        print(name, "| breaking:", as_written["share_breaking"], "| leak/1k: ₹", as_written["per_1000_orders"]["leak"],
              "| fixed breaking:", fixed["orders_breaking_a_rule"],
              "| margin/1k ₹", as_written["per_1000_orders"]["margin"], "->", fixed["per_1000_orders"]["margin"])
        if name == "base" and live:
            rng = random.Random(7)
            sample = rng.sample(carts, live)
            agree = 0
            for cart in sample:
                r = service.replay(base["promotions"], cart)
                agree += bool(r["agree"])
            out["live_check"] = {"engine": "Medusa 2.23.2 (self-hosted)", "orders_replayed": live, "totals_agree": agree}
            print("live Medusa agreement:", agree, "/", live)
    (ROOT / "results" / "campaign.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    n = int(sys.argv[sys.argv.index("--live") + 1]) if "--live" in sys.argv else 0
    main(n)
