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
from .codec import promo_from_dict, spec_from_dict  # noqa: F401  (re-exported)
from .model import Promotion, Spec
from .search import search
from . import sandbox

CATALOG = SYNTHETIC_CATALOG
RUNS: dict[str, dict] = {}

# One verification policy, owned by the server, for the original sale, every offered fix and the gate.
VERIFY_K = 8            # every cart up to this many items, exhaustively (over product classes)
VERIFY_ITEMS = 200      # deep scan (quantity scans + greedy descent) up to this many items: sampled, not exhaustive


def catalog_version(catalog=None) -> str:
    import hashlib
    c = catalog or CATALOG
    rows = sorted((p.handle, str(p.price), str(p.cost), p.discountable) for p in c.products)
    return "synthetic-" + hashlib.sha256(repr(rows).encode()).hexdigest()[:10]


def policy(spec: dict | None = None) -> dict:
    return {"exhaustive_items": VERIFY_K, "deep_max_items": VERIFY_ITEMS,
            "deep_strategy": "single- and two-product quantity scans, then greedy descent from the worst carts (sampled)",
            "catalog": catalog_version(), "pricing": "Medusa 2.23 promotion profile in exact fractions; no rounding",
            "display": "amounts rounded to the paisa for display only",
            "threshold_basis": "offer eligibility: merchandise subtotal (Medusa cart rule, gt for 'above', gte for "
                               "'at least'); optional merchant rule: the amount the shopper pays",
            "rules": spec}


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


def spec_to_dict(s: Spec) -> dict:
    return {"margin_floor_pct": _num(s.margin_floor_pct), "no_below_cost_line": s.no_below_cost_line,
            "max_discount_pct": _num(s.max_discount_pct), "min_spend_after_discount": s.min_spend_after_discount,
            "whole_paise": s.whole_paise, "notes": s.notes}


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


def finding_view(f, K: int = VERIFY_K) -> dict:
    pc = f.priced
    return {"measure": f.measure, "cost": float(pc.cost),
            # exhaustive search walks cart sizes upwards, so a cart it found is the smallest possible (in the model)
            "minimal": str(f.found_by).startswith("exhaustive") and sum(f.cart.values()) <= K,
            "kind": f.kind, "label": KIND_LABEL.get(f.kind, f.kind), "side": f.side, "amount": float(f.amount),
            "amount_text": rupees(f.amount), "message": f.message, "items": sum(f.cart.values()), "cart": f.cart,
            "lines": cart_view(f.cart, pc), "item_subtotal": float(pc.item_subtotal),
            "discount_total": float(pc.discount_total), "total": float(pc.total),
            "total_exact": str(pc.total), "margin": float(pc.margin),
            "applied": {k: float(v) for k, v in pc.applied.items()},
            "found_by": f.found_by, "evaluations_to_find": f.evals_to_find}


def check(brief: str | None = None, promotions: list[dict] | None = None, spec: dict | None = None,
          K: int = VERIFY_K, max_items: int = VERIFY_ITEMS) -> dict:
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
        "findings": [{"worst": finding_view(r.findings[k], K), "smallest": finding_view(r.smallest[k], K)} for k in kinds],
        "policy": policy(spec_to_dict(sp)) | {"exhaustive_items": K, "deep_max_items": max_items},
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
    # candidates are screened fast (≤4 items, quick deep ≤60); only fixes that pass the full policy are returned
    fx = propose(promos, sp, CATALOG, final_K=VERIFY_K, final_items=VERIFY_ITEMS)
    text, by = explain(fx, problems)
    from .fixes import reference_baskets
    return {"fixes": [{"steps": f.steps, "reach_kept": round(float(f.reach_kept), 4),
                       "verified_bounds": f.verified_bounds, "verified": f.ok,
                       "changes": promo_diff(promos, f.promos), "excluded": excluded_titles(promos, f.promos),
                       "banner": banner(f.promos, sp),
                       "promotions": [promo_to_dict(p) for p in f.promos]} for f in fx],
            "policy": policy(spec_to_dict(sp)),
            "screening": "candidates screened on every cart ≤4 items + a quick deep scan ≤60 (preliminary)",
            "reach_basis": {"baskets": len(reference_baskets(CATALOG)), "max_items": 3,
                            "meaning": "shopper discount on every basket of up to 3 items under the fix, divided by "
                                       "the original sale's discount on the same baskets. Not conversion or revenue."},
            "advice": text, "advice_by": by, "seconds": round(time.time() - t0, 1)}


def _scope(p: Promotion) -> set[str]:
    if p.target == "order" or p.target_handles is None:
        return {q.handle for q in CATALOG.products if q.discountable}
    return set(p.target_handles)


def _titles(hs) -> str:
    return ", ".join(sorted(CATALOG[h].title for h in hs))


def _offer(p: Promotion) -> str:
    return f"“{p.promise.strip(' -•')}”" if p.promise else p.describe().split(": ", 1)[-1]


def promo_diff(before: list[Promotion], after: list[Promotion]) -> list[str]:
    """What changed, in the merchant's words, comparing normalized offers by name."""
    from .model import min_text, money
    a = {p.name: p for p in after}
    out = []
    for p in before:
        q = a.get(p.name)
        if q is None:
            out.append(f"Drop {_offer(p)}")
            continue
        if q.value != p.value:
            unit = "%" if p.method == "percentage" else ""
            out.append(f"{_offer(p)}: {money(p.value) if not unit else str(p.value) + unit} → "
                       f"{money(q.value) if not unit else str(q.value) + unit}")
        if q.min_item_subtotal != p.min_item_subtotal:
            old = min_text(p.min_item_subtotal, p.min_strict) if p.min_item_subtotal is not None else "no minimum"
            out.append(f"{_offer(p)}: minimum {old} → {min_text(q.min_item_subtotal, q.min_strict)}")
        gone = _scope(p) - _scope(q)
        if gone:
            out.append(f"{_offer(p)}: no longer applies to {_titles(gone)}")
        if q.max_quantity != p.max_quantity and q.max_quantity is not None:
            out.append(f"{_offer(p)}: capped at {q.max_quantity} unit(s) per line")
        if q.buy_min_qty != p.buy_min_qty:
            out.append(f"{_offer(p)}: buy {p.buy_min_qty} → buy {q.buy_min_qty}")
    return out


def excluded_titles(before: list[Promotion], after: list[Promotion]) -> list[str]:
    a = {p.name: p for p in after}
    gone = set()
    for p in before:
        if p.name in a:
            gone |= _scope(p) - _scope(a[p.name])
    return sorted(CATALOG[h].title for h in gone)


def banner(promos: list[Promotion], sp: Spec) -> list[str]:
    """Suggested shopper-facing copy for a fix, one line per offer, generated from the exact promotions."""
    from .model import min_text, money
    alld = {q.handle for q in CATALOG.products if q.discountable}
    lines = []
    if sp.max_discount_pct is not None:
        lines.append(f"Up to {_num(sp.max_discount_pct)}% off")
    for p in promos:
        if p.type == "buyget":
            get = "free" if p.method == "percentage" and p.value == 100 else f"{_num(p.value)}% off"
            lines.append(f"Buy {p.buy_min_qty} {_titles(p.buy_handles or []).replace(', ', ' or ')}, get {p.apply_qty} "
                         f"{_titles(p.target_handles or [])} {get}")
            continue
        sc = _scope(p)
        where = ("everything" if sc == alld else f"everything except {_titles(alld - sc)}" if len(sc) > len(alld) / 2
                 else _titles(sc))
        amt = f"{_num(p.value)}% off" if p.method == "percentage" else f"{money(p.value)} off"
        cond = f" on orders {min_text(p.min_item_subtotal, p.min_strict)}" if p.min_item_subtotal is not None else ""
        lines.append(f"{amt} {where}{cond}" if p.target != "order" or cond == "" else f"{amt}{cond}")
    return lines


def compare(run_id: str, promotions: list[dict], cart: dict) -> dict:
    """The identical basket (same SKUs, quantities, unit costs, catalog snapshot) priced under the original sale
    and under a revised one. Model prediction only; replay the revised side on Medusa to confirm."""
    from .invariants import check as inv
    run = RUNS[run_id]
    before_p, sp = run["promos"], run["spec"]
    after_p = [promo_from_dict(p) for p in promotions]
    cart = {h: int(q) for h, q in cart.items() if q}
    out = {"cart": cart, "lines": cart_view(cart), "catalog": catalog_version(), "items": sum(cart.values())}
    for side, ps in (("before", before_p), ("after", after_p)):
        pc = medusa_profile.price(cart, ps, CATALOG)
        out[side] = {"item_subtotal": float(pc.item_subtotal), "discount_total": float(pc.discount_total),
                     "total": float(pc.total), "total_exact": str(pc.total), "cost": float(pc.cost),
                     "margin": float(pc.margin), "applied": {k: float(v) for k, v in pc.applied.items() if v},
                     "violations": [{"kind": v.kind, "label": KIND_LABEL.get(v.kind, v.kind), "side": v.side,
                                     "measure": v.measure, "amount_text": rupees(v.amount)}
                                    for v in inv(pc, sp, ps, CATALOG)]}
    out["margin_delta"] = round(out["after"]["margin"] - out["before"]["margin"], 6)
    out["basis"] = "predicted by WorstCart's Medusa 2.23 model"
    return out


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


def clean_room(run_id: str | None = None, promotions: list[dict] | None = None, spec: dict | None = None) -> dict:
    """Re-run the exact search on a fresh Sandcovery sandbox and compare digests with this machine's run."""
    if run_id:
        res = RUNS[run_id]["result"]
        promotions, spec = res["promotions"], res["spec"]
    try:
        return sandbox.recheck_in_sandbox(promotions or [], spec)
    except sandbox.SandboxError as e:
        return {"available": True, "error": str(e)}


def clean_room_box(run_id: str) -> dict:
    """Re-run the exact search in a fresh local BoxLite micro-VM (outbound network off) and compare digests."""
    from . import boxlite_box
    res = RUNS[run_id]["result"]
    try:
        return boxlite_box.recheck_in_box(res["promotions"], res["spec"])
    except Exception as e:  # noqa: BLE001  (the VM runtime can fail on hosts without virtualization)
        return {"available": True, "error": f"{type(e).__name__}: {str(e)[:300]}"}


def clean_room_view(r: dict) -> dict:
    """What an agent or a receipt needs from a clean-room re-check."""
    if not r.get("available") or r.get("error"):
        return {k: r.get(k) for k in ("available", "reason", "error") if r.get(k) is not None}
    return {"match": r["match"], "sandbox": f"Sandcovery {r['slug']} ({r['sandbox']['platform']}, Python "
            f"{r['sandbox']['python']})", "sandbox_id": r["sandbox_id"], "digest": r["sandbox"]["digest"],
            "local_digest": r["local"]["digest"], "egress": r["egress"], "destroyed": r.get("destroyed"),
            "seconds": r["seconds"]["total"]}

