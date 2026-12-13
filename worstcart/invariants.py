"""Two-sided checks run on every priced cart: merchant loss, and broken shopper promises / engine sanity."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .model import Catalog, PricedCart, Promotion, Spec, min_text, money


@dataclass
class Violation:
    kind: str            # stable id, e.g. "margin_floor"
    side: str            # "merchant" | "shopper" | "engine"
    amount: Fraction     # how bad, in rupees (bigger = worse)
    message: str
    measure: str = ""    # what `amount` is: loss | below_floor | shortfall | overage | engine


KIND_LABEL = {
    "margin_floor": "Order sold below the margin floor",
    "below_cost_line": "A product sold below its cost",
    "negative_line": "A line priced below zero",
    "nondiscountable_discounted": "A non-discountable item got a discount",
    "max_discount_promise": "Discount bigger than the banner promised",
    "min_spend_promise": "Offer applied, but the shopper pays less than its minimum",
    "whole_paise": "Checkout total isn't a whole number of paise",
}


def rupees(x: Fraction) -> str:
    v = float(x)
    sign, v = ("−" if v < 0 else ""), abs(v)
    if v < 0.01 and v != 0:
        return f"{sign}₹{v:.4f}"
    return f"{sign}₹{v:,.2f}"


def check(pc: PricedCart, spec: Spec, promos: list[Promotion], catalog: Catalog) -> list[Violation]:
    out: list[Violation] = []
    # merchant side
    # Only blame the sale: a cart that already misses the floor at full price is a catalog issue, not a promo bug.
    base_rev = sum((catalog[h].price * q for h, q in pc.cart.items()), Fraction(0))
    base_ok = spec.margin_floor_pct is None or (base_rev - pc.cost) >= spec.margin_floor_pct / 100 * base_rev
    if spec.margin_floor_pct is not None and pc.cart and base_ok:
        need = spec.margin_floor_pct / 100 * pc.item_total
        if pc.margin < need:
            gap = need - pc.margin
            what = (f"margin {rupees(pc.margin)} on revenue {rupees(pc.item_total)}"
                    + (f" (floor {spec.margin_floor_pct}%)" if spec.margin_floor_pct else ""))
            out.append(Violation("margin_floor", "merchant", gap, what, "loss" if pc.margin < 0 else "below_floor"))
    if spec.no_below_cost_line:
        for h, q in pc.cart.items():
            if q <= 0:
                continue
            c = catalog[h].cost * q
            if catalog[h].price >= catalog[h].cost and pc.line_total[h] < c:
                out.append(Violation("below_cost_line", "merchant", c - pc.line_total[h],
                                     f"{q}× {catalog[h].title} sold for {rupees(pc.line_total[h])}, cost {rupees(c)}", "loss"))
    # engine sanity (should never happen in any engine)
    for h, t in pc.line_total.items():
        if t < 0:
            out.append(Violation("negative_line", "engine", -t, f"{catalog[h].title} line total {rupees(t)}", "engine"))
        if not catalog[h].discountable and pc.line_discount.get(h, 0) > 0:
            out.append(Violation("nondiscountable_discounted", "engine", pc.line_discount[h],
                                 f"{catalog[h].title} is non-discountable but got {rupees(pc.line_discount[h])} off", "engine"))
    if spec.whole_paise:
        cents = pc.total * 100
        if cents.denominator != 1:
            frac = abs(cents - round(cents)) / 100
            out.append(Violation("whole_paise", "engine", frac, f"total {float(pc.total):.6f} is not whole paise", "engine"))
    # shopper side
    if spec.max_discount_pct is not None and pc.item_subtotal > 0:
        cap = spec.max_discount_pct / 100 * pc.item_subtotal
        if pc.discount_total > cap:
            out.append(Violation("max_discount_promise", "shopper", pc.discount_total - cap,
                                 f"discount {rupees(pc.discount_total)} > promised max {spec.max_discount_pct}% "
                                 f"({rupees(cap)})", "overage"))
    if spec.min_spend_after_discount:
        for p in promos:
            need = p.promised_min if p.promised_min is not None else p.min_item_subtotal
            if need is None or p.name not in pc.applied:
                continue
            # the merchant's own rule, on the amount actually paid: "above ₹999" needs ₹999.01, "₹999 or more" ₹999
            floor_paid = need + Fraction(1, 100) if p.min_strict else need
            if pc.item_total < floor_paid:
                out.append(Violation("min_spend_promise", "merchant", floor_paid - pc.item_total,
                                     f"{p.name} is for orders {min_text(need, p.min_strict)}; the shopper pays "
                                     f"{rupees(pc.item_total)} after discounts, {rupees(floor_paid - pc.item_total)} "
                                     f"short of {money(floor_paid)}", "shortfall"))
    return out
