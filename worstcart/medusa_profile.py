"""Medusa v2 promotion semantics (profile for @medusajs/promotion 2.23.x), in exact arithmetic.

Ported from reading Medusa's MIT-licensed source (promotion-module computeActions, compute-actions/
line-items.ts and buy-get.ts, utils/totals/promotion). It covers standard item/order promotions
(percentage/fixed, each/across, max_quantity, product target rules, item_subtotal rules) and
buy-get promotions. It deliberately does NOT round to paise, because Medusa 2.23 doesn't either
(open issue #17630). Shipping promotions and campaign budgets are not modelled yet.

Agreement with the live engine is measured, not assumed: see worstcart/fidelity.py.
"""
from __future__ import annotations

from fractions import Fraction

from .model import Catalog, Cart, PricedCart, Promotion

EPS = Fraction(1, 10000)   # MEDUSA_EPSILON default "0.0001"

# Historical behaviour switches, used only by the answer-key benchmark to explain older releases.
LEGACY = {"rank_buyget_by_line_subtotal": False,     # Medusa < PR #17444 (issue #17272)
          "buyget_targets_nondiscountable": False,   # Medusa < PR #17443 (issue #17325)
          "buyget_consumed_per_side": False}         # older releases: other buy-gets' units counted per side only


def _sort_key_promos(promos: list[Promotion]) -> list[Promotion]:
    # DB query orders by application_method.value DESC, then a stable sort puts buy-get first
    # (equal-value buy-gets: higher buy_rules_min_quantity, then higher apply_to_quantity first).
    by_value = sorted(promos, key=lambda p: -p.value)
    std = [p for p in by_value if p.type != "buyget"]
    bg = sorted([p for p in by_value if p.type == "buyget"],
                key=lambda p: (-p.value, -p.buy_min_qty, -p.apply_qty))
    return bg + std


class _Item:
    __slots__ = ("id", "qty", "subtotal", "discountable")

    def __init__(self, handle, qty, unit, discountable):
        self.id, self.qty, self.subtotal, self.discountable = handle, qty, unit * qty, discountable


def _adjustment(item: _Item, p: Promotion, applied: Fraction, alloc: str, max_q, line_items_amount):
    if alloc == "across":
        q = min(item.qty, max_q) if max_q else item.qty
        line_amount = (item.subtotal / item.qty) * q
        applicable = line_amount - applied
        if applicable <= EPS:
            return Fraction(0)
        if p.method == "percentage":
            pv = p.value / 100 * applicable
        else:
            pv = applicable / line_items_amount * p.value
            if pv > applicable:
                pv = applicable
        r = min(pv, applicable)
        return r if r > EPS else Fraction(0)
    # each
    remaining = item.subtotal - applied
    unit = item.subtotal / item.qty
    max_amt = unit * (max_q if max_q is not None else 1)
    applicable = min(remaining, max_amt)
    if applicable <= EPS:
        return Fraction(0)
    if p.method == "percentage":
        pv = p.value / 100 * applicable
    else:
        pv = min(p.value * min(item.qty, max_q if max_q is not None else 1), applicable)
    r = min(pv, applicable)
    return r if r > EPS else Fraction(0)


def _apply_standard(p: Promotion, items: list[_Item], applied: dict, out: dict):
    alloc = p.allocation if p.target == "items" else (p.allocation or "across")
    if p.target == "order":
        alloc = "across" if not p.allocation else p.allocation
    tgt = set(p.target_handles) if p.target_handles is not None else None
    valid = [i for i in items if i.discountable and i.subtotal > 0 and (tgt is None or i.id in tgt)]
    if not valid:
        return
    lia = Fraction(0)
    if alloc == "across":
        lia = sum((i.subtotal - applied.get(i.id, 0) for i in valid), Fraction(0))
        if lia <= 0:
            return
    for i in valid:
        a = _adjustment(i, p, applied.get(i.id, Fraction(0)), alloc, p.max_quantity, lia)
        if a <= 0:
            continue
        applied[i.id] = applied.get(i.id, Fraction(0)) + a
        out[i.id] = out.get(i.id, Fraction(0)) + a


def _apply_buyget(p: Promotion, items: list[_Item], applied: dict, out: dict, consumed: dict):
    if not items or p.buy_min_qty <= 0 or not p.buy_handles:
        return
    unit = {i.id: i.subtotal / i.qty for i in items}
    buy_set, tgt_set = set(p.buy_handles), (set(p.target_handles) if p.target_handles is not None else None)
    # most expensive unit price first; stable for ties
    rank = (lambda i: -i.subtotal) if LEGACY["rank_buyget_by_line_subtotal"] else (lambda i: -unit[i.id])
    disc_ok = (lambda i: True) if LEGACY["buyget_targets_nondiscountable"] else (lambda i: i.discountable)
    buy = sorted([i for i in items if i.id in buy_set], key=rank)
    tgt = sorted([i for i in items if disc_ok(i) and (tgt_set is None or i.id in tgt_set)], key=rank)
    other_consumed = {k: v for k, v in consumed.items() if k != p.name and not k.endswith("|buy") and not k.endswith("|tgt")}
    other_buy = {k: v for k, v in consumed.items() if k.endswith("|buy") and k[:-4] != p.name}
    other_tgt = {k: v for k, v in consumed.items() if k.endswith("|tgt") and k[:-4] != p.name}

    def remaining(lst, side=None):
        r = {}
        src = other_consumed if not LEGACY["buyget_consumed_per_side"] else (other_buy if side == "buy" else other_tgt)
        for i in lst:
            used = sum(c.get(i.id, 0) for c in src.values())
            r[i.id] = max(i.qty - used, 0)
        return r

    rem_buy, rem_tgt = remaining(buy, "buy"), remaining(tgt, "tgt")
    buy_used_total: dict = {}
    tgt_used_total: dict = {}
    tgt_ids = {i.id for i in tgt}
    buy_order = [i for i in buy if i.id not in tgt_ids] + [i for i in buy if i.id in tgt_ids]
    max_apply = p.max_quantity if p.max_quantity is not None else 1
    applied_qty = 0
    amounts: dict = {}
    total_used: dict = {}
    for _ in range(1000):
        if sum(rem_buy.values()) < p.buy_min_qty:
            break
        acc, buy_res = 0, []
        for i in buy_order:
            if acc >= p.buy_min_qty:
                break
            av = rem_buy.get(i.id, 0)
            if av <= 0:
                continue
            take = min(av, p.buy_min_qty - acc)
            if take <= 0:
                continue
            buy_res.append((i.id, take))
            acc += take
        if acc < p.buy_min_qty:
            break
        used_in_buy: dict = {}
        for iid, q in buy_res:
            used_in_buy[iid] = used_in_buy.get(iid, 0) + q
        tgt_res, avail = [], 0
        for i in tgt:
            applicable = rem_tgt.get(i.id, 0) - used_in_buy.get(i.id, 0)
            if applicable <= 0:
                continue
            fulfil = min(p.apply_qty - avail, applicable, max_apply - applied_qty)
            if fulfil <= 0:
                continue
            tgt_res.append((i.id, fulfil))
            avail += fulfil
            if avail >= p.apply_qty:
                break
        if avail < p.apply_qty:
            break
        # apply
        left = p.apply_qty
        for iid, q in tgt_res:
            if left <= 0:
                break
            mult = min(q, left)
            applicable = unit[iid] * mult
            if p.method == "fixed":
                amt = min(p.value * mult, applicable)
            else:
                amt = applicable * p.value / 100
            if amt <= 0:
                continue
            left -= mult
            applied[iid] = applied.get(iid, Fraction(0)) + amt
            amounts[iid] = amounts.get(iid, Fraction(0)) + amt
            applied_qty += mult
        consumed_now: dict = {}
        for iid, q in buy_res + tgt_res:
            consumed_now[iid] = consumed_now.get(iid, 0) + q
        for iid, q in consumed_now.items():
            if iid in rem_buy:
                rem_buy[iid] -= q
            if iid in rem_tgt:
                rem_tgt[iid] -= q
        for iid, q in buy_res + tgt_res:
            total_used[iid] = total_used.get(iid, 0) + q
        for iid, q in buy_res:
            buy_used_total[iid] = buy_used_total.get(iid, 0) + q
        for iid, q in tgt_res:
            tgt_used_total[iid] = tgt_used_total.get(iid, 0) + q
    consumed[p.name] = total_used
    consumed[p.name + "|buy"] = buy_used_total
    consumed[p.name + "|tgt"] = tgt_used_total
    for iid, a in amounts.items():
        if a > 0:
            out[iid] = out.get(iid, Fraction(0)) + a


def price(cart: Cart, promos: list[Promotion], catalog: Catalog) -> PricedCart:
    items = [_Item(h, q, catalog[h].price, catalog[h].discountable) for h, q in cart.items() if q > 0]
    item_subtotal = sum((i.subtotal for i in items), Fraction(0))
    applied: dict = {}
    per_promo: dict = {}
    line_disc: dict = {}
    consumed: dict = {}
    for p in _sort_key_promos(promos):
        if p.min_item_subtotal is not None and not (item_subtotal > p.min_item_subtotal if p.min_strict
                                                     else item_subtotal >= p.min_item_subtotal):
            continue
        out: dict = {}
        if p.type == "buyget":
            _apply_buyget(p, items, applied, out, consumed)
        elif p.target in ("items", "order"):
            _apply_standard(p, items, applied, out)
        else:
            continue  # shipping promotions: not modelled yet
        for k, v in out.items():
            line_disc[k] = line_disc.get(k, Fraction(0)) + v
        if out:
            per_promo[p.name] = sum(out.values(), Fraction(0))
    line_sub = {i.id: i.subtotal for i in items}
    line_tot = {h: line_sub[h] - line_disc.get(h, Fraction(0)) for h in line_sub}
    disc = sum(line_disc.values(), Fraction(0))
    item_total = item_subtotal - disc
    cost = sum((catalog[h].cost * q for h, q in cart.items() if q > 0), Fraction(0))
    return PricedCart(cart=dict(cart), item_subtotal=item_subtotal, discount_total=disc, item_total=item_total,
                      shipping_total=Fraction(0), total=item_total, line_subtotal=line_sub,
                      line_discount={h: line_disc.get(h, Fraction(0)) for h in line_sub}, line_total=line_tot,
                      applied=per_promo, cost=cost)
