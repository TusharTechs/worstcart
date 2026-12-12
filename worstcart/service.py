"""One service layer used by the web app, the HTTP API and the MCP server."""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import asdict
from fractions import Fraction
from typing import Any

from . import medusa_profile
from .brief import compile_brief
from .catalog import SYNTHETIC_CATALOG
from .fixes import explain, propose
from .invariants import KIND_LABEL, rupees
from .model import Promotion, Spec
from .search import search

CATALOG = SYNTHETIC_CATALOG
RUNS: dict[str, dict] = {}


class InvalidSale(ValueError):
    """The sale can't be created on Medusa as written; nothing was searched."""
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def _num(f):
    if f is None:
        return None
    return int(f) if Fraction(f).denominator == 1 else float(f)


def promo_to_dict(p: Promotion) -> dict:
    d = asdict(p)
    for k in ("value", "min_item_subtotal", "promised_min"):
        d[k] = _num(d[k])
    d["summary"] = p.describe()
    return d


def promo_from_dict(d: dict) -> Promotion:
    d = {k: v for k, v in d.items() if k in Promotion.__dataclass_fields__}
    d["value"] = Fraction(str(d.get("value", 0)))
    for k in ("min_item_subtotal", "promised_min"):
        if d.get(k) is not None:
            d[k] = Fraction(str(d[k]))
    if d.get("promised_min") is None and d.get("min_item_subtotal") is not None and d.get("promise"):
        m = re.search(r"(?:above|over|of at least|minimum(?: order)?(?: of)?)\s*(?:₹|rs\.?|inr)\s*([\d,]+)", d["promise"], re.I)
        if m:   # the amount the shopper was promised, read from the offer's own words
            d["promised_min"] = Fraction(m.group(1).replace(",", ""))
    return Promotion(**d)


def spec_to_dict(s: Spec) -> dict:
    return {"margin_floor_pct": _num(s.margin_floor_pct), "no_below_cost_line": s.no_below_cost_line,
            "max_discount_pct": _num(s.max_discount_pct), "min_spend_after_discount": s.min_spend_after_discount,
            "whole_paise": s.whole_paise, "notes": s.notes}


def spec_from_dict(d: dict | None) -> Spec:
    d = d or {}
    return Spec(margin_floor_pct=Fraction(str(d["margin_floor_pct"])) if d.get("margin_floor_pct") is not None else Fraction(0),
                no_below_cost_line=bool(d.get("no_below_cost_line", False)),
                max_discount_pct=Fraction(str(d["max_discount_pct"])) if d.get("max_discount_pct") is not None else None,
                min_spend_after_discount=bool(d.get("min_spend_after_discount", False)),
                whole_paise=bool(d.get("whole_paise", True)), notes=list(d.get("notes", [])))


def cart_view(cart: dict, pc=None) -> list[dict]:
    rows = []
    for h, q in sorted(cart.items(), key=lambda x: -CATALOG[x[0]].price):
        p = CATALOG[h]
        row = {"handle": h, "title": p.title, "qty": q, "unit_price": _num(p.price)}
        if pc is not None:
            row["line_subtotal"] = float(pc.line_subtotal[h])
            row["line_discount"] = float(pc.line_discount.get(h, 0))
            row["line_total"] = float(pc.line_total[h])
        rows.append(row)
    return rows


def finding_view(f) -> dict:
    pc = f.priced
    return {"kind": f.kind, "label": KIND_LABEL.get(f.kind, f.kind), "side": f.side, "amount": float(f.amount),
            "amount_text": rupees(f.amount), "message": f.message, "items": sum(f.cart.values()), "cart": f.cart,
            "lines": cart_view(f.cart, pc), "item_subtotal": float(pc.item_subtotal),
            "discount_total": float(pc.discount_total), "total": float(pc.total),
            "total_exact": str(pc.total), "margin": float(pc.margin),
            "applied": {k: float(v) for k, v in pc.applied.items()},
            "found_by": f.found_by, "evaluations_to_find": f.evals_to_find}


def check(brief: str | None = None, promotions: list[dict] | None = None, spec: dict | None = None,
          K: int = 8, max_items: int = 200) -> dict:
    t0 = time.time()
    if promotions is not None:
        promos, reader = [promo_from_dict(p) for p in promotions], "given promotions"
        spec = dict(spec or {})
        if spec.get("min_spend_after_discount") is None and any(p.min_item_subtotal is not None for p in promos):
            spec["min_spend_after_discount"] = True   # "on orders above ₹N" means the shopper pays at least ₹N
        sp = spec_from_dict(spec)
    else:
        promos, sp, reader = compile_brief(brief or "", CATALOG)
        if spec:  # merchant overrides
            base = spec_to_dict(sp)
            base.update({k: v for k, v in spec.items() if v is not None})
            sp = spec_from_dict(base)
    problems = [m for p in promos for m in p.medusa_problems()]
    unknown = sorted({h for p in promos for h in (p.target_handles or []) + (p.buy_handles or []) if h not in CATALOG.by_handle})
    if unknown:
        problems.append(f"unknown product handles: {', '.join(unknown)}")
    if problems:
        raise InvalidSale(problems)
    r = search(CATALOG, promos, sp, K=K, max_items=max_items)
    run_id = uuid.uuid4().hex[:10]
    order = ["margin_floor", "min_spend_promise", "max_discount_promise", "below_cost_line",
             "negative_line", "nondiscountable_discounted", "whole_paise"]
    kinds = sorted(r.findings, key=lambda k: order.index(k) if k in order else 99)
    out = {
        "run_id": run_id, "reader": reader, "brief": brief,
        "promotions": [promo_to_dict(p) for p in promos], "spec": spec_to_dict(sp),
        "verdict": ("NEEDS REVIEW: the brief was not fully read" if sp.unread and not r.findings else r.verdict),
        "reading": {"status": "uncertain" if sp.unread else "complete", "unread": sp.unread},
        "bounds": r.bounds, "evaluations": r.evaluations,
        "search_seconds": round(r.seconds, 2), "classes": r.classes,
        "findings": [{"worst": finding_view(r.findings[k]), "smallest": finding_view(r.smallest[k])} for k in kinds],
        "seconds": round(time.time() - t0, 2),
    }
    RUNS[run_id] = {"promos": promos, "spec": sp, "result": out}
    while len(RUNS) > 500:  # keep memory bounded on a public demo
        RUNS.pop(next(iter(RUNS)))
    return out


def fixes(run_id: str | None = None, promotions: list[dict] | None = None, spec: dict | None = None) -> dict:
    if run_id:
        run = RUNS[run_id]
        promos, sp = run["promos"], run["spec"]
        problems = [f["worst"]["label"] for f in run["result"]["findings"] if f["worst"]["side"] != "engine"]
    else:
        promos, sp = [promo_from_dict(p) for p in promotions or []], spec_from_dict(spec)
        problems = []
    t0 = time.time()
    fx = propose(promos, sp, CATALOG)
    text, by = explain(fx, problems)
    return {"fixes": [{"steps": f.steps, "reach_kept": round(float(f.reach_kept), 4),
                       "verified_bounds": f.verified_bounds,
                       "promotions": [promo_to_dict(p) for p in f.promos]} for f in fx],
            "advice": text, "advice_by": by, "seconds": round(time.time() - t0, 1)}


def replay(promotions: list[dict], cart: dict) -> dict[str, Any]:
    """Price the cart on the live Medusa checkout and compare with WorstCart's model."""
    from .referee import Referee
    promos = [promo_from_dict(p) for p in promotions]
    ref = Referee()
    codes = ref.create_promotions(promos)
    try:
        eng = ref.price(cart, list(codes.values()))
    finally:
        ref.deactivate(codes)
    m = medusa_profile.price(cart, promos, CATALOG)
    tol = Fraction(1, 10**6)
    agree = abs(m.total - eng.total) <= tol and all(
        abs(m.line_total[h] - eng.line_totals.get(h, Fraction(0))) <= tol for h in m.line_total)
    return {"engine": "Medusa 2.23.2 (self-hosted)", "cart_id": eng.cart_id, "codes": list(codes.values()),
            "applied_codes": eng.applied_codes,
            "engine_total": float(eng.total), "engine_total_exact": str(eng.raw.get("total")),
            "engine_item_subtotal": float(eng.item_subtotal), "engine_discount_total": float(eng.discount_total),
            "engine_lines": {h: float(v) for h, v in eng.line_totals.items()},
            "model_total": float(m.total), "agree": agree, "seconds": round(eng.seconds, 2)}


def replay_finding(run_id: str, kind: str, which: str = "smallest") -> dict:
    run = RUNS[run_id]
    f = next(x[which] for x in run["result"]["findings"] if x[which]["kind"] == kind)
    res = replay(run["result"]["promotions"], f["cart"])
    res["cart"] = f["cart"]
    cost = sum(CATALOG[h].cost * q for h, q in f["cart"].items())
    res["engine_margin"] = float(Fraction(str(res["engine_total"])) - cost)
    return res
