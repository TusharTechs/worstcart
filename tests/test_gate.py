"""The MCP gate and the web API, without a running Medusa."""
from fastapi.testclient import TestClient

from worstcart import mcp_server as m

BRIEF = "Diwali — up to 50% off. 10% off everything. Flat ₹300 off on orders above ₹999. Socks: 50% off."


def test_verify_returns_carts_and_exact_promotions():
    r = m.verify_promotion(brief=BRIEF)
    assert r["verdict"].startswith("VIOLATION")
    assert r["promotions_json"] and all("summary" not in p for p in r["promotions_json"])
    assert any(p["check"].startswith("Order sold below") for p in r["problems"])


def test_create_refuses_failing_sale_before_touching_the_store(fake_store):
    r = m.verify_promotion(brief=BRIEF)
    out = m.create_promotion(promotions=r["promotions_json"], run_id=r["run_id"])
    assert out["created"] is False and "Blocked" in out["reason"]
    assert out["problems"][0]["smallest_cart"]


def test_create_refuses_shapes_medusa_cannot_run(fake_store):
    out = m.create_promotion(promotions=[{"name": "BAD", "target": "order", "value": 10, "target_handles": ["tote-bag"]}])
    assert out["created"] is False and out["verdict"] == "INVALID"


def test_create_reports_store_errors_instead_of_crashing(fake_store):
    out = m.create_promotion(promotions=[{"name": "SAFE", "target": "order", "value": 5}], max_discount_pct=5)
    assert out["created"] is False and "error" in out           # nothing listens on the fake store URL


def test_referee_payload_shapes(fake_store):
    from fractions import Fraction as F
    from worstcart.model import Promotion
    from worstcart.referee import Referee
    ref = Referee()
    p = ref.medusa_payload(Promotion("M", target="order", method="fixed", value=F(300), min_item_subtotal=F(999)), "C1")
    assert p["application_method"]["allocation"] == "across" and p["rules"][0]["attribute"] == "item_subtotal"
    bg = ref.medusa_payload(Promotion("B", type="buyget", value=F(100), buy_handles=["classic-tee"], buy_min_qty=2,
                                      target_handles=["tote-bag"], apply_qty=1), "C2")
    am = bg["application_method"]
    assert am["allocation"] == "each" and am["buy_rules_min_quantity"] == 2 and am["max_quantity"] == 1
    assert am["target_rules"][0]["values"] == ["prod_tote-bag"]


def test_api_check_gate_and_limits(fake_store):
    from worstcart.app import app
    with TestClient(app) as c:
        assert c.get("/api/health").json() == {"ok": True}
        r = c.post("/api/check", json={"brief": BRIEF})
        assert r.status_code == 200 and r.json()["findings"]
        g = c.post("/api/gate", json={"run_id": r.json()["run_id"]}).json()     # same gate agents get over MCP
        assert g["created"] is False and g["problems"]
        assert c.post("/api/check", json={"brief": "x" * 5000}).status_code == 413
        assert c.post("/api/check", json={}).status_code == 400
        bad = c.post("/api/check", json={"promotions": [{"name": "B", "target": "order", "value": 10, "target_handles": ["tote-bag"]}]})
        assert bad.status_code == 422
        assert c.post("/api/fixes", json={"run_id": "nope"}).status_code == 404


def test_mcp_lists_four_tools():
    import asyncio
    names = sorted(t.name for t in asyncio.run(m.mcp.list_tools()))
    assert names == ["create_promotion", "propose_fixes", "replay_on_checkout", "verify_promotion"]

