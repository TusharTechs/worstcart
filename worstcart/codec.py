"""Promotion and rule objects from plain JSON. Standard library only, so the clean-room re-check can ship it."""
from __future__ import annotations

import re
from fractions import Fraction

from .model import Promotion, Spec


def min_is_strict(text: str) -> bool:
    """'above ₹999' / 'over' / 'more than' is strictly greater; 'at least', 'minimum', '₹999 and above' are inclusive."""
    low = text.lower()
    if re.search(r"at least|minimum|min\.? |or more|and above|or above|and over|& above|\+\s*(?:only)?$|of (?:rs\.?|inr|₹)", low):
        return False
    return bool(re.search(r"\b(?:above|over|more than|exceeding|greater than)\b", low))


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
    if "min_strict" not in d and d.get("min_item_subtotal") is not None and d.get("promise"):
        d["min_strict"] = min_is_strict(d["promise"])   # older clients: the offer's own words decide
    return Promotion(**d)


def spec_from_dict(d: dict | None) -> Spec:
    d = d or {}
    return Spec(margin_floor_pct=Fraction(str(d["margin_floor_pct"])) if d.get("margin_floor_pct") is not None else Fraction(0),
                no_below_cost_line=bool(d.get("no_below_cost_line", False)),
                max_discount_pct=Fraction(str(d["max_discount_pct"])) if d.get("max_discount_pct") is not None else None,
                min_spend_after_discount=bool(d.get("min_spend_after_discount", False)),
                whole_paise=bool(d.get("whole_paise", True)), notes=list(d.get("notes", [])))
