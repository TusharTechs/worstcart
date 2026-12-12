"""Caller identity via Wellknown, decided at gate time (lookups mocked; live check in results/wellknown-identity.json)."""
from worstcart import identity, receipts

REC = {"query": "ag_real", "found": True, "id": "ag_real", "handle": "some-agent", "kind": "mcp_server",
       "claimed": False, "status": "live"}


def _fake(found):
    return lambda a: (dict(REC) if found else {"query": a, "found": False}) if found is not None else {"query": a, "found": None, "error": "down"}


def test_policies(monkeypatch):
    monkeypatch.setattr(identity, "lookup", _fake(True))
    monkeypatch.setenv("WORSTCART_AGENT_POLICY", "verify-if-given")
    assert identity.decide(None)["allowed"] and identity.decide("ag_real")["allowed"]
    monkeypatch.setenv("WORSTCART_AGENT_POLICY", "listed")
    assert not identity.decide(None)["allowed"] and identity.decide("ag_real")["allowed"]
    monkeypatch.setenv("WORSTCART_AGENT_POLICY", "claimed")
    assert not identity.decide("ag_real")["allowed"]                       # listed but unclaimed
    monkeypatch.setattr(identity, "lookup", _fake(False))
    monkeypatch.setenv("WORSTCART_AGENT_POLICY", "verify-if-given")
    assert not identity.decide("ag_madeup")["allowed"]                     # a false identity is refused
    monkeypatch.setattr(identity, "lookup", _fake(None))
    assert not identity.decide("ag_real")["allowed"]                       # Wellknown unreachable: fail closed


def test_gate_refuses_false_identity_and_receipt_names_real_one(fake_store, tmp_path, monkeypatch):
    monkeypatch.setattr(receipts, "KEY_FILE", tmp_path / "k.pem"); monkeypatch.setattr(receipts, "_key", None)
    from worstcart import mcp_server
    from tests.test_gate import BRIEF
    v = mcp_server.verify_promotion(brief=BRIEF)
    monkeypatch.setattr(identity, "lookup", _fake(False))
    out = mcp_server.create_promotion(promotions=v["promotions_json"], run_id=v["run_id"], agent_id="ag_madeup")
    assert out["created"] is False and out["verdict"] == "NOT AUTHORISED" and receipts.verify(out["receipt"])
    monkeypatch.setattr(identity, "lookup", _fake(True))
    out = mcp_server.create_promotion(promotions=v["promotions_json"], run_id=v["run_id"], agent_id="ag_real")
    assert out["created"] is False and out["identity"]["allowed"]          # identity fine, sale still fails checks
    assert out["receipt"]["body"]["requester"] == {"agentId": "ag_real", "name": "some-agent"}
