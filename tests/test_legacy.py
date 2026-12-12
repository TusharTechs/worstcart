"""The model's legacy switches must reproduce recorded Medusa 2.22.0 prices, and be off by default."""
import json
from fractions import Fraction as F
from pathlib import Path

import pytest

from worstcart import medusa_profile as M
from worstcart.catalog import SYNTHETIC_CATALOG as C
from worstcart.model import Promotion

ROOT = Path(__file__).resolve().parent.parent / "results"


def _p(o):
    o = dict(o)
    o["value"] = F(o["value"])
    if o.get("min_item_subtotal") is not None:
        o["min_item_subtotal"] = F(o["min_item_subtotal"])
    return Promotion(**o)


def _agree(path):
    rows = json.loads(path.read_text())["rows"]
    return sum(abs(M.price(r["cart"], [_p(o) for o in r["promo_objs"]], C).total - F(r["engine_total"])) <= F(1, 10**6)
               for r in rows), len(rows)


@pytest.mark.skipif(not (ROOT / "answer-key-v2.22.0.json").exists(), reason="benchmark results not present")
def test_legacy_switches_explain_2_22_0():
    assert not any(M.LEGACY.values())
    try:
        for k in M.LEGACY:
            M.LEGACY[k] = True
        ok, n = _agree(ROOT / "answer-key-v2.22.0.json")
        assert ok == n
    finally:
        for k in M.LEGACY:
            M.LEGACY[k] = False
    ok, n = _agree(ROOT / "answer-key-v2.23.2.json")
    assert ok == n
