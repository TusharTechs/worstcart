from fractions import Fraction as F

from worstcart import fixes, search
from worstcart.catalog import SYNTHETIC_CATALOG as C
from worstcart.model import Promotion, Spec
from tests.test_model import DIWALI


def test_search_finds_the_smallest_losing_cart():
    r = search.search(C, DIWALI, Spec(margin_floor_pct=F(0), max_discount_pct=F(50), min_spend_after_discount=True), K=6, max_items=40, quick=True)
    assert r.verdict.startswith("VIOLATION")
    assert set(r.findings) >= {"margin_floor", "max_discount_promise", "min_spend_promise"}
    assert sum(r.smallest["max_discount_promise"].cart.values()) == 1     # one sock pack: 55% off on a 50% banner
    assert sum(r.smallest["margin_floor"].cart.values()) <= 4


def test_safe_sale_passes():
    safe = [Promotion("PCT10", target="order", value=F(10))]
    r = search.search(C, safe, Spec(margin_floor_pct=F(0), max_discount_pct=F(10)), K=6, max_items=40, quick=True)
    assert r.findings == {}


def test_every_fix_is_creatable_and_passes():
    spec = Spec(margin_floor_pct=F(0), max_discount_pct=F(50), min_spend_after_discount=True)
    fx = fixes.propose(DIWALI, spec, C, K=4, max_items=40, final_K=5, final_items=60)
    assert fx, "expected at least one verified fix"
    for f in fx:
        assert not any(p.medusa_problems() for p in f.promos)
        r = search.search(C, f.promos, spec, K=5, max_items=40, quick=True)
        assert not ({"margin_floor", "max_discount_promise", "min_spend_promise"} & set(r.findings))
        assert 0 < f.reach_kept <= 1


def test_medusa_shape_validation():
    bad = Promotion("BAD", target="order", value=F(10), target_handles=["classic-tee"])
    assert bad.medusa_problems()
    assert not Promotion("OK", target="items", value=F(10), target_handles=["classic-tee"]).medusa_problems()
    assert Promotion("ACR", target="items", value=F(10), max_quantity=2).medusa_problems()
