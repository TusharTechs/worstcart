"""Exact Medusa pricing on hand-checked carts (no network)."""
from fractions import Fraction as F

from worstcart import medusa_profile as M
from worstcart.catalog import SYNTHETIC_CATALOG as C
from worstcart.model import Promotion

DIWALI = [Promotion("PCT100", target="order", value=F(10)),
          Promotion("FLAT300", target="order", method="fixed", value=F(300), min_item_subtotal=F(999)),
          Promotion("PCT502", target="items", value=F(50), allocation="each", max_quantity=10,
                    target_handles=["sport-socks-3"])]


def test_known_below_cost_cart():
    pc = M.price({"sport-socks-3": 3, "tote-bag": 1}, DIWALI, C)
    assert pc.item_subtotal == 1046
    assert abs(float(pc.total) - 383.5195984703633) < 1e-9          # what live Medusa 2.23.2 charged
    assert pc.cost == 3 * 95 + 110
    assert pc.total < pc.cost                                         # sold ₹11.48 below cost


def test_fixed_runs_before_percentage_like_medusa():
    # Medusa sorts promotions by raw value: 300 (₹) runs before 50 (%), whatever the types
    order = M._sort_key_promos(DIWALI)
    assert [p.name for p in order] == ["FLAT300", "PCT502", "PCT100"]


def test_minimum_uses_pre_discount_subtotal():
    pc = M.price({"classic-tee": 1, "sport-socks-3": 2}, DIWALI, C)   # subtotal 1097 >= 999
    assert pc.applied.get("FLAT300", 0) > 0
    assert pc.total < 999                                             # pays out below the minimum


def test_each_without_max_quantity_discounts_one_unit():
    p = [Promotion("TEE", target="items", value=F(50), allocation="each", target_handles=["classic-tee"])]
    pc = M.price({"classic-tee": 3}, p, C)
    assert pc.discount_total == F(499, 2)


def test_buyget_free_tote():
    p = [Promotion("B2G1", type="buyget", value=F(100), buy_handles=["classic-tee"], buy_min_qty=2,
                   target_handles=["tote-bag"], apply_qty=1)]
    assert M.price({"classic-tee": 2, "tote-bag": 1}, p, C).discount_total == 149
    assert M.price({"classic-tee": 1, "tote-bag": 1}, p, C).discount_total == 0


def test_gift_wrap_never_discounted():
    pc = M.price({"gift-wrap": 4, "classic-tee": 1}, [Promotion("ALL", target="order", value=F(50))], C)
    assert pc.line_discount.get("gift-wrap", 0) == 0


def test_totals_are_not_rounded_to_paise_like_medusa():
    pc = M.price({"zip-hoodie": 1, "sport-socks-3": 1}, DIWALI, C)
    assert (pc.total * 100).denominator != 1


def test_min_spend_uses_the_promised_amount_when_it_differs():
    from worstcart import invariants, service
    from worstcart.model import Spec
    p = service.promo_from_dict({"name": "X200", "target": "order", "method": "fixed", "value": 200, "min_item_subtotal": 3099,
                                 "promise": "Extra ₹200 off on orders above ₹2,499"})
    assert p.promised_min == 2499
    pc = M.price({"runner-sneakers": 1}, [Promotion("P10", target="order", value=F(10)), p], C)   # pays more than 2499
    assert not [v for v in invariants.check(pc, Spec(min_spend_after_discount=True), [p], C) if v.kind == "min_spend_promise"]
