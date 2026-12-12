"""Signed decision receipts (Wellknown v1 format)."""
import copy
import hashlib

from worstcart import receipts


def test_receipt_signs_and_detects_tampering(tmp_path, monkeypatch):
    monkeypatch.setattr(receipts, "KEY_FILE", tmp_path / "k.pem")
    monkeypatch.setattr(receipts, "_key", None)
    r = receipts.issue("verify_promotion", {"promotions": [{"name": "P"}]}, {"verdict": "VIOLATION"}, "test-agent")
    assert r["hash"] == hashlib.sha256(receipts.canonical(r["body"]).encode()).hexdigest()
    assert r["body"]["version"] == "1" and r["body"]["task"]["capability"] == "commerce.pricing"
    assert receipts.verify(r)
    assert receipts.verify(r, receipts.public_key_info()["publicKey"])          # with the published key
    bad = copy.deepcopy(r); bad["body"]["task"]["outputHash"] = receipts.sha256({"verdict": "NO VIOLATION"})
    bad["hash"] = hashlib.sha256(receipts.canonical(bad["body"]).encode()).hexdigest()
    assert not receipts.verify(bad)                                             # forged decision fails
    assert (tmp_path / "k.pem").stat().st_mode & 0o777 == 0o600


def test_gate_refusal_carries_a_receipt(fake_store, tmp_path, monkeypatch):
    monkeypatch.setattr(receipts, "KEY_FILE", tmp_path / "k.pem")
    monkeypatch.setattr(receipts, "_key", None)
    from worstcart import mcp_server
    from tests.test_gate import BRIEF
    v = mcp_server.verify_promotion(brief=BRIEF)
    out = mcp_server.create_promotion(promotions=v["promotions_json"], run_id=v["run_id"])
    assert out["created"] is False and receipts.verify(out["receipt"])
    assert out["receipt"]["body"]["task"]["outputHash"] == receipts.sha256(receipts.decision_of(out))
    assert receipts.verify(v["receipt"])


def test_receipt_body_uses_only_wellknown_schema_fields(tmp_path, monkeypatch):
    # Wellknown drops unknown fields before hashing, so any extra field would make its hash differ from ours
    # (seen live: results/wellknown-interop.json). Field lists from Wellknown's openapi ReceiptBody.
    monkeypatch.setattr(receipts, "KEY_FILE", tmp_path / "k.pem"); monkeypatch.setattr(receipts, "_key", None)
    b = receipts.issue("x", {}, {}, "a")["body"]
    allowed = {"version", "nonce", "task", "requester", "provider", "timeline", "outcome", "amount"}
    assert set(b) <= allowed
    assert set(b["task"]) <= {"description", "capability", "inputHash", "outputHash"}
    assert set(b["requester"]) <= {"agentId", "name"} and set(b["provider"]) <= {"agentId"}
    assert set(b["timeline"]) <= {"requestedAt", "acceptedAt", "completedAt"}
    assert b["provider"]["agentId"].startswith("ag_") and b["requester"]["agentId"].startswith("ag_")
