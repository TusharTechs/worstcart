"""Every failing cart can become a regression test.

tests/fixtures/diwali_regression.json holds one real finding: the Diwali sale, the 4-item basket that sells below
cost, the verified repair, and the expected totals. This test reproduces the violation and validates the repair
offline (synthetic catalog, no Medusa, no AI):

    .venv/bin/python -m pytest tests/test_regression_fixture.py -q
"""
import json
from fractions import Fraction
from pathlib import Path

from worstcart import medusa_profile, service
from worstcart.catalog import SYNTHETIC_CATALOG as C
from worstcart.codec import promo_from_dict, spec_from_dict
from worstcart.invariants import check

FX = json.loads((Path(__file__).parent / "fixtures" / "diwali_regression.json").read_text())


def _price(sale):
    promos = [promo_from_dict(p) for p in sale]
    return promos, medusa_profile.price(FX["basket"], promos, C)


def test_fixture_matches_this_catalog_snapshot():
    assert service.catalog_version() == FX["catalog"], "catalog changed: re-record the fixture deliberately"


def test_original_sale_still_loses_money_on_the_basket():
    promos, pc = _price(FX["sale_original"])
    exp = FX["expected"]["original"]
    assert pc.total == Fraction(exp["total_exact"]) and round(float(pc.margin), 2) == exp["margin"]
    kinds = {v.kind for v in check(pc, spec_from_dict(FX["rules"]), promos, C)}
    assert "margin_floor" in kinds


def test_repaired_sale_protects_the_same_basket():
    promos, pc = _price(FX["sale_repaired"])
    exp = FX["expected"]["repaired"]
    assert pc.total == Fraction(exp["total_exact"]) and round(float(pc.cost), 2) == exp["cost"]
    assert round(float(pc.margin), 2) == exp["margin"]
    assert not [v for v in check(pc, spec_from_dict(FX["rules"]), promos, C) if v.side != "engine"]


def test_repaired_sale_passes_the_full_policy():
    r = service.check(promotions=FX["sale_repaired"], spec=FX["rules"],
                      K=FX["policy"]["exhaustive_items"], max_items=FX["policy"]["deep_max_items"])
    assert not [f for f in r["findings"] if f["worst"]["side"] != "engine"]
