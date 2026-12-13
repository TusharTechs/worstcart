"""The BoxLite clean-room re-check: same digest as this machine, outbound network off, box removed.

Boots a real micro-VM, so it is skipped where the optional boxlite package is not installed.
"""
import os
from pathlib import Path

import pytest

from worstcart import boxlite_box, service

pytestmark = pytest.mark.skipif(not boxlite_box.available(), reason="boxlite not installed (pip install boxlite)")

DIWALI = ("DIWALI DHAMAKA — up to 50% off!\n10% off everything sitewide.\nFlat ₹300 off on orders above ₹999.\n"
          "Socks: 50% off.\nBuy 2 tees or caps, get 1 tote free.")


def test_boxlite_recheck_matches_with_network_off(monkeypatch):
    # its own BoxLite home, so it runs even while the web app holds the default one
    monkeypatch.setenv("WORSTCART_BOXLITE_HOME", os.environ.get("WORSTCART_BOXLITE_HOME") or str(Path.home() / ".boxlite-worstcart-tests"))
    run = service.check(brief=DIWALI)
    r = boxlite_box.recheck_in_box(run["promotions"], run["spec"])
    assert r["match"] is True
    assert r["box"]["digest"] == r["local"]["digest"]
    assert r["box"]["platform"].startswith("Linux")
    assert r["network_probe"].startswith("blocked")
    assert r["removed"] is True
