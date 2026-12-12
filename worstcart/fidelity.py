"""Fidelity: does WorstCart's Medusa model price carts exactly like the live Medusa checkout?

Random promotion configs x random carts, priced by both. Reports n/N agreement with a Wilson 95% CI.
Agreement = every line total and the cart total match to within ₹0.000001 (float noise in Medusa's JSON).
"""
from __future__ import annotations

import json
import math
import random
import sys
import time
from fractions import Fraction as F
from pathlib import Path

from . import medusa_profile
from .catalog import SYNTHETIC_CATALOG
from .model import Promotion
from .referee import Referee

TOL = F(1, 10**6)


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def random_promos(rng: random.Random, catalog, allow_buyget=True) -> list[Promotion]:
    hs = [p.handle for p in catalog.products]
    out = []
    for i in range(rng.randint(1, 4)):
        kind = rng.choice(["order_pct", "order_fixed", "items_pct", "items_fixed"] + (["buyget"] if allow_buyget else []))
        name = f"P{i}{kind[:2].upper()}"
        tgt = rng.sample(hs, rng.randint(1, 4)) if rng.random() < 0.6 else None
        mins = F(rng.choice([499, 999, 1499, 2999])) if rng.random() < 0.35 else None
        if kind == "order_pct":
            out.append(Promotion(name, target="order", method="percentage", value=F(rng.choice([5, 10, 15, 20, 25])), min_item_subtotal=mins))
        elif kind == "order_fixed":
            out.append(Promotion(name, target="order", method="fixed", value=F(rng.choice([50, 100, 200, 300, 500])), min_item_subtotal=mins))
        elif kind == "items_pct":
            alloc = rng.choice(["each", "across"])
            out.append(Promotion(name, target="items", method="percentage", value=F(rng.choice([10, 20, 30, 40, 50])),
                                 allocation=alloc, max_quantity=rng.choice([1, 2, 5, 10]) if alloc == "each" else None,
                                 target_handles=tgt or hs[:3], min_item_subtotal=mins))
        elif kind == "items_fixed":
            alloc = rng.choice(["each", "across"])
            out.append(Promotion(name, target="items", method="fixed", value=F(rng.choice([25, 50, 100, 150, 250])),
                                 allocation=alloc, max_quantity=rng.choice([1, 2, 5, 10]) if alloc == "each" else None,
                                 target_handles=tgt or hs[:3], min_item_subtotal=mins))
        else:
            buy = rng.sample(hs, rng.randint(1, 3))
            get = rng.sample(hs, rng.randint(1, 3))
            n = rng.choice([1, 2, 3])
            out.append(Promotion(name, type="buyget", method="percentage", value=F(rng.choice([50, 100])),
                                 buy_handles=buy, buy_min_qty=rng.choice([1, 2, 3]), apply_qty=n,
                                 max_quantity=n * rng.choice([1, 2]), target_handles=get))
    return out


def random_cart(rng: random.Random, catalog) -> dict:
    hs = [p.handle for p in catalog.products]
    return {h: rng.randint(1, 6) for h in rng.sample(hs, rng.randint(1, 4))}


def compare(model_pc, eng) -> tuple[bool, str]:
    if abs(model_pc.total - eng.total) > TOL:
        return False, f"total model {float(model_pc.total):.6f} vs engine {float(eng.total):.6f}"
    for h, t in model_pc.line_total.items():
        if abs(t - eng.line_totals.get(h, F(0))) > TOL:
            return False, f"line {h} model {float(t):.6f} vs engine {float(eng.line_totals.get(h, 0)):.6f}"
    return True, ""


def run(configs: int, carts_per: int, seed: int, out: Path | None, allow_buyget=True) -> dict:
    rng = random.Random(seed)
    ref = Referee()
    rows, agree = [], 0
    t0 = time.time()
    for c in range(configs):
        promos = random_promos(rng, SYNTHETIC_CATALOG, allow_buyget)
        codes = ref.create_promotions(promos)
        try:
            for _ in range(carts_per):
                cart = random_cart(rng, SYNTHETIC_CATALOG)
                eng = ref.price(cart, list(codes.values()))
                m = medusa_profile.price(cart, promos, SYNTHETIC_CATALOG)
                ok, why = compare(m, eng)
                agree += ok
                rows.append({"config": c, "promos": [p.describe() for p in promos], "cart": cart, "agree": ok,
                             "why": why, "engine_total": str(eng.total), "model_total": str(float(m.total))})
        finally:
            ref.deactivate(codes)
    n = len(rows)
    lo, hi = wilson(agree, n)
    summary = {"agree": agree, "n": n, "rate": agree / n if n else 0, "wilson95": [round(lo, 4), round(hi, 4)],
               "seed": seed, "configs": configs, "carts_per_config": carts_per, "seconds": round(time.time() - t0, 1),
               "medusa_version": "2.23.2", "buyget_included": allow_buyget}
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    return summary


if __name__ == "__main__":
    cfgs = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    per = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    s = run(cfgs, per, seed, Path("results/fidelity.json"))
    print(json.dumps(s, indent=1))
