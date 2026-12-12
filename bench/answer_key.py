"""Blind answer-key benchmark against real Medusa releases.

For each engine version, the same seeded random sales and carts are priced by the engine and by WorstCart's
model, and every engine result goes through engine-sanity checks. Nothing here knows about any GitHub issue:
failures are grouped by mechanism signature only. Mapping signatures to public issues is a separate, manual step
(bench/ANSWER_KEY.md), and a signature counts as rediscovered only if the same carts pass on the fixed release.

Usage: python bench/answer_key.py <label> <base_url> <store_file> [configs] [carts] [seed]
"""
import json
import random
import sys
import time
from fractions import Fraction as F
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from worstcart import medusa_profile  # noqa: E402
from worstcart.catalog import SYNTHETIC_CATALOG as C  # noqa: E402
from worstcart.fidelity import random_cart, random_promos, wilson  # noqa: E402
from worstcart.referee import Referee  # noqa: E402

TOL = F(1, 10**6)


def signatures(promos, cart, m, eng, touched_total):
    sig = []
    for h, v in eng.line_totals.items():
        if v < -TOL:
            sig.append("ENGINE_NEGATIVE_LINE")
        if not C[h].discountable and eng.line_discounts.get(h, F(0)) > TOL:
            sig.append("ENGINE_DISCOUNTS_NONDISCOUNTABLE")
    if (eng.total * 100).denominator != 1:
        sig.append("ENGINE_TOTAL_NOT_WHOLE_PAISE")
    if touched_total is not None and abs(touched_total - eng.total) > TOL:
        sig.append("ENGINE_TOTAL_CHANGES_ON_NOOP_UPDATE")
    diff_lines = [h for h in m.line_total if abs(m.line_total[h] - eng.line_totals.get(h, F(0))) > TOL]
    if diff_lines:
        has_bg = any(p.type == "buyget" for p in promos)
        bg_targets = set()
        for p in promos:
            if p.type == "buyget":
                bg_targets |= set(p.target_handles or C.handles)
        if has_bg and all(h in bg_targets for h in diff_lines) and abs(m.discount_total - eng.discount_total) > TOL:
            sig.append("MODEL_DIFF_BUYGET_TARGET_DISCOUNT")
        elif has_bg and all(h in bg_targets for h in diff_lines):
            sig.append("MODEL_DIFF_BUYGET_TARGET_CHOICE")
        else:
            sig.append("MODEL_DIFF_OTHER")
    return sorted(set(sig)), diff_lines


def run(label, base, store, configs=40, carts=12, seed=7, touch_every=3):
    rng = random.Random(seed)
    rule_rng = random.Random(seed + 1)   # separate stream: keeps the sales and carts identical to earlier runs
    ref = Referee(base_url=base, store_file=Path(store))
    rows = []
    t0 = time.time()
    for c in range(configs):
        promos = random_promos(rng, C)
        for p in promos:   # Medusa lets a minimum use item_subtotal or item_total; try both
            if p.min_item_subtotal is not None and rule_rng.random() < 0.5:
                p.min_rule_attr = "item_total"
        codes = ref.create_promotions(promos)
        try:
            for k in range(carts):
                cart = random_cart(rng, C)
                eng = ref.price(cart, list(codes.values()))
                touched = ref.touch(eng.cart_id) if k % touch_every == 0 else None
                m = medusa_profile.price(cart, promos, C)
                sig, diff_lines = signatures(promos, cart, m, eng, touched)
                rows.append({"config": c, "cart": cart, "promos": [p.describe() for p in promos],
                             "promo_objs": [{k2: (str(v) if isinstance(v, F) else v) for k2, v in p.__dict__.items()} for p in promos],
                             "signatures": sig, "diff_lines": diff_lines,
                             "engine_total": str(eng.raw.get("total")), "model_total": str(float(m.total)),
                             "touched_total": str(touched) if touched is not None else None})
        finally:
            ref.deactivate(codes)
    agree = sum(1 for r in rows if not any(s.startswith("MODEL_DIFF") for s in r["signatures"]))
    counts = {}
    for r in rows:
        for s in r["signatures"]:
            counts[s] = counts.get(s, 0) + 1
    summary = {"label": label, "carts": len(rows), "model_agree": agree, "wilson95": [round(x, 4) for x in wilson(agree, len(rows))],
               "signature_counts": counts, "seed": seed, "seconds": round(time.time() - t0, 1)}
    out = Path(__file__).resolve().parent.parent / "results" / f"answer-key-{label}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    return summary


if __name__ == "__main__":
    a = sys.argv[1:]
    print(json.dumps(run(a[0], a[1], a[2], *(int(x) for x in a[3:])), indent=1))
