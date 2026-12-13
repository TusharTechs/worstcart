"""Thresholds, the shared verification policy, shortfall vs loss, and the same-basket comparison (offline)."""
from fractions import Fraction as F

import pytest

from worstcart import medusa_profile, service
from worstcart.catalog import SYNTHETIC_CATALOG as C
from worstcart.codec import min_is_strict, promo_from_dict
from worstcart.invariants import check
from worstcart.model import Promotion, Spec, money

DIWALI = """DIWALI DHAMAKA — up to 50% off!
10% off everything sitewide.
Flat ₹300 off on orders above ₹999.
Socks: 50% off.
Buy 2 tees or caps, get 1 tote free."""


@pytest.mark.parametrize("text,strict", [
    ("Flat ₹300 off on orders above ₹999.", True), ("₹200 off orders over Rs 1499", True),
    ("₹100 off on orders more than ₹2999", True), ("₹300 off on orders of at least ₹999", False),
    ("Minimum order ₹999", False), ("on orders of ₹999 and above", False), ("₹999 or more", False)])
def test_above_is_strict_at_least_is_inclusive(text, strict):
    assert min_is_strict(text) is strict


@pytest.mark.parametrize("threshold", [999, 1499, 2999])
@pytest.mark.parametrize("strict", [True, False])
def test_threshold_boundaries_match_the_medusa_operator(threshold, strict):
    """Eligibility on merchandise subtotal: gt for 'above', gte for 'at least', at ₹N − 0.01, ₹N and ₹N + 0.01."""
    p = Promotion("FLAT", target="order", method="fixed", value=F(100), min_item_subtotal=F(threshold), min_strict=strict)
    from worstcart.model import Catalog, Product
    for delta, expect in ((F(-1, 100), False), (F(0), not strict), (F(1, 100), True)):
        cat = Catalog([Product("x", "X", F(threshold) + delta, F(1), "c")])
        pc = medusa_profile.price({"x": 1}, [p], cat)
        assert ("FLAT" in pc.applied) is expect, (threshold, strict, delta)


def test_referee_sends_gt_for_above(fake_store):
    from worstcart.referee import Referee
    ref = Referee()
    gt = ref.medusa_payload(Promotion("A", target="order", method="fixed", value=F(300), min_item_subtotal=F(999),
                                      min_strict=True), "C1")
    gte = ref.medusa_payload(Promotion("B", target="order", method="fixed", value=F(300), min_item_subtotal=F(999)), "C2")
    assert gt["rules"][0]["operator"] == "gt" and gte["rules"][0]["operator"] == "gte"


def test_old_clients_get_strictness_from_the_offer_words():
    p = promo_from_dict({"name": "F", "target": "order", "method": "fixed", "value": 300, "min_item_subtotal": 999,
                         "promise": "Flat ₹300 off on orders above ₹999."})
    assert p.min_strict is True
    assert promo_from_dict({"name": "F", "value": 5, "min_item_subtotal": 999, "min_strict": False,
                            "promise": "above ₹999"}).min_strict is False


def test_money_text_never_shows_a_raw_fraction():
    assert money(F(99901, 100)) == "₹999.01" and money(F(999)) == "₹999" and money(F(1499)) == "₹1,499"
    p = Promotion("F", target="order", method="fixed", value=F(300), min_item_subtotal=F(99901, 100))
    assert "/" not in p.describe() and "₹999.01 or more" in p.describe()


def test_shortfall_is_reported_as_shortfall_not_loss():
    r = service.check(brief=DIWALI)
    ms = next(f["smallest"] for f in r["findings"] if f["smallest"]["kind"] == "min_spend_promise")
    assert ms["measure"] == "shortfall" and "short of ₹999.01" in ms["message"]
    # ₹999.01 needed under "above ₹999"; the shortfall is the gap, not money lost
    assert abs(ms["amount"] - (999.01 - ms["total"])) < 1e-9
    loss = next(f["smallest"] for f in r["findings"] if f["smallest"]["kind"] == "margin_floor")
    assert loss["measure"] == "loss" and loss["margin"] < 0
    eng = [f for f in r["findings"] if f["smallest"]["side"] == "engine"]
    assert all(f["smallest"]["measure"] == "engine" for f in eng)


def test_min_spend_policy_is_optional():
    r = service.check(brief=DIWALI, spec={"min_spend_after_discount": False})
    assert not any(f["smallest"]["kind"] == "min_spend_promise" for f in r["findings"])
    p = Promotion("F", target="order", method="fixed", value=F(300), min_item_subtotal=F(999), min_strict=True)
    pc = medusa_profile.price({"zip-hoodie": 1}, [p], C)
    assert not check(pc, Spec(min_spend_after_discount=False), [p], C)


def test_smallest_is_only_called_minimal_when_exhaustive_found_it():
    r = service.check(brief=DIWALI)
    for f in r["findings"]:
        for side in ("smallest", "worst"):
            v = f[side]
            assert v["minimal"] == (v["found_by"].startswith("exhaustive") and v["items"] <= 8)


def test_fixes_are_verified_with_the_same_policy_as_the_original():
    r = service.check(brief=DIWALI)
    fx = service.fixes(run_id=r["run_id"])
    assert fx["fixes"], "Diwali should have a verified fix"
    assert fx["policy"]["exhaustive_items"] == r["policy"]["exhaustive_items"] == service.VERIFY_K
    assert fx["policy"]["deep_max_items"] == r["policy"]["deep_max_items"] == service.VERIFY_ITEMS
    assert fx["policy"]["catalog"] == r["policy"]["catalog"]
    for f in fx["fixes"]:
        assert f["verified"] and f["verified_bounds"] == f"every cart ≤{service.VERIFY_K} items + deep search ≤{service.VERIFY_ITEMS} items"
        again = service.check(promotions=f["promotions"], spec=r["spec"])
        assert not [x for x in again["findings"] if x["worst"]["side"] != "engine"]
        assert f["changes"]


def test_retained_discount_is_the_documented_ratio():
    from worstcart.fixes import generosity, reference_baskets
    r = service.check(brief=DIWALI)
    fx = service.fixes(run_id=r["run_id"])
    b = reference_baskets(C)
    assert fx["reach_basis"]["baskets"] == len(b)
    f = fx["fixes"][0]
    ratio = generosity([promo_from_dict(p) for p in f["promotions"]], C, b) / generosity(service.RUNS[r["run_id"]]["promos"], C, b)
    assert abs(float(ratio) - f["reach_kept"]) < 1e-4


def test_identical_basket_before_and_after():
    r = service.check(brief=DIWALI)
    w = next(f["smallest"] for f in r["findings"] if f["smallest"]["kind"] == "margin_floor")
    fix = service.fixes(run_id=r["run_id"])["fixes"][0]
    c = service.compare(r["run_id"], fix["promotions"], w["cart"])
    assert c["cart"] == w["cart"] and c["before"]["cost"] == c["after"]["cost"]          # same SKUs, qty, unit cost
    assert c["before"]["item_subtotal"] == c["after"]["item_subtotal"]
    assert abs(c["before"]["total"] - w["total"]) < 1e-9 and c["before"]["margin"] < 0
    assert c["after"]["margin"] >= 0 and not [v for v in c["after"]["violations"] if v["side"] != "engine"]
    assert abs(c["margin_delta"] - (c["after"]["margin"] - c["before"]["margin"])) < 1e-6


def test_gate_refuses_with_zero_store_writes(fake_store, monkeypatch):
    from worstcart import mcp_server, referee
    writes = []
    monkeypatch.setattr(referee.Referee, "create_promotions", lambda self, ps: writes.append(ps) or {})
    r = service.check(brief=DIWALI)
    out = mcp_server.create_promotion(promotions=[{k: v for k, v in p.items() if k != "summary"} for p in r["promotions"]],
                                      run_id=r["run_id"])
    assert out["created"] is False and writes == []
    assert out["policy"]["exhaustive_items"] == service.VERIFY_K


def test_changed_catalog_between_verify_and_create_is_rechecked(fake_store, monkeypatch):
    """A fix verified against one catalog snapshot must not be approved after costs change: the gate re-checks."""
    from worstcart import mcp_server, referee
    from worstcart.model import Catalog, Product
    writes = []
    monkeypatch.setattr(referee.Referee, "create_promotions", lambda self, ps: writes.append(ps) or {"x": "X"})
    r = service.check(brief=DIWALI)
    fix = service.fixes(run_id=r["run_id"])["fixes"][0]
    v0 = service.catalog_version()
    dear = Catalog([Product(p.handle, p.title, p.price, p.price if p.discountable else p.cost, p.collection,
                            p.discountable) for p in C.products])          # costs rise to the full price
    monkeypatch.setattr(service, "CATALOG", dear)
    assert service.catalog_version() != v0
    out = mcp_server.create_promotion(promotions=fix["promotions"], run_id=r["run_id"])
    assert out["created"] is False and writes == [] and out["policy"]["catalog"] == service.catalog_version()


def test_signature_verifies_and_one_character_edit_fails(fake_store):
    import copy
    from worstcart import mcp_server, receipts
    r = service.check(brief=DIWALI)
    out = mcp_server.create_promotion(promotions=[{k: v for k, v in p.items() if k != "summary"} for p in r["promotions"]],
                                      run_id=r["run_id"])
    rc = out["receipt"]
    assert receipts.verify(rc)
    t = copy.deepcopy(rc)
    h = t["body"]["task"]["outputHash"]
    t["body"]["task"]["outputHash"] = h[:-1] + ("1" if h.endswith("0") else "0")
    assert not receipts.verify(t) and receipts.verify(rc)     # original stays intact
