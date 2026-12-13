"""Score a sale-brief reader against the hand-labelled answer key (cases.json).

A reading is correct when its promotions price EVERY cart of up to 4 items (all 329 product mixes of the demo
catalog) exactly like the answer key's promotions on WorstCart's Medusa model, and its banner promise
("up to X% off") matches. Names, field order and harmless representation choices do not matter.

Also counts silent misreads: wrong readings the reader did NOT flag for review (the dangerous kind).
Usage: python study/reader_eval/run.py rules|openai|claude [--set cases|heldout] -> results/reader-eval-<reader>[-heldout].json
"""
from __future__ import annotations

import itertools
import json
import sys
import time
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Optional keys live in the gitignored .env.local or .env (KEY=VALUE lines); nothing from them is printed.
import os  # noqa: E402
for _envf in (ROOT / ".env.local", ROOT / ".env"):
    if not _envf.exists():
        continue
    for line in _envf.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

from worstcart import brief as B, medusa_profile as M  # noqa: E402
from worstcart.catalog import SYNTHETIC_CATALOG as C  # noqa: E402

CARTS = [dict((h, c.count(h)) for h in set(c)) for n in range(1, 5)
         for c in itertools.combinations_with_replacement(C.handles, n)]


def gold(case):
    cs = B.CompiledSale(promotions=[B.PromoOut(**{**p, "source_text": ""}) for p in case["expected_promotions"]],
                        spec=B.SpecOut(max_discount_pct=case["expected_max_discount_pct"]))
    return B.to_model(cs, C)


def same_pricing(pa, pb) -> tuple[bool, dict | None]:
    for cart in CARTS:
        a, b = M.price(cart, pa, C), M.price(cart, pb, C)
        if a.total != b.total or any(a.line_total[h] != b.line_total[h] for h in cart):
            return False, {"cart": cart, "expected_total": float(a.total), "got_total": float(b.total)}
    return True, None


def main(reader: str):
    cases = json.loads((Path(__file__).parent / f"{SET}.json").read_text())["cases"]
    rows, t0 = [], time.time()
    for case in cases:
        gp, gs = gold(case)
        t = time.time()
        try:
            promos, spec, engine = B.compile_brief(case["brief"], C, use_ai=None if reader == "auto" else
                                                   (False if reader == "rules" else reader))
        except Exception as e:  # pragma: no cover
            rows.append({"id": case["id"], "correct": False, "error": f"{type(e).__name__}: {e}"[:300]})
            continue
        invalid = [m for p in promos for m in p.medusa_problems()]
        eq, diff = same_pricing(gp, promos)
        banner = (spec.max_discount_pct == gs.max_discount_pct)
        ok = eq and banner and not invalid
        flagged = bool(spec.unread)
        rows.append({"id": case["id"], "title": case["title"], "engine": engine, "correct": ok,
                     "flagged_for_review": flagged, "silent_misread": (not ok) and not flagged, "unread": spec.unread,
                     "promotions_equivalent": eq, "banner_matches": banner, "medusa_valid": not invalid,
                     "first_difference": diff, "got": [p.describe() for p in promos],
                     "got_max_discount_pct": None if spec.max_discount_pct is None else float(spec.max_discount_pct),
                     "seconds": round(time.time() - t, 2)})
        print(case["id"], "OK " if ok else ("FLAGGED" if flagged else "SILENT-MISREAD"), "(flagged)" if ok and flagged else "", case["title"], "|", engine)
    n_ok = sum(r["correct"] for r in rows)
    silent = sum(r.get("silent_misread", True) for r in rows)
    false_flags = sum(r["correct"] and r.get("flagged_for_review", False) for r in rows)
    out = {"reader": reader, "set": SET, "silent_misreads": silent, "correct_but_flagged": false_flags, "engines": sorted({r.get("engine", "error") for r in rows}), "cases": len(rows), "correct": n_ok,
           "carts_compared_per_case": len(CARTS), "seconds": round(time.time() - t0, 1), "rows": rows}
    (ROOT / "results" / f"reader-eval-{reader}{'' if SET == 'cases' else '-' + SET}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"{reader} on {SET}: {n_ok}/{len(rows)} correct, {silent} silent misreads, {false_flags} correct-but-flagged")


SET = "cases"
if __name__ == "__main__":
    if "--set" in sys.argv:
        SET = sys.argv[sys.argv.index("--set") + 1]
    main(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "rules")
