"""Signed decision receipts in Wellknown's "Signed task receipts (v1)" format.

Every gate decision (verify_promotion, create_promotion) returns a receipt: this requester asked WorstCart to
check this exact sale at this time, and this is what WorstCart decided. inputHash covers the exact promotions and
owner rules; outputHash covers the decision. Anyone can check the signature with WorstCart's public key
(GET /.well-known/worstcart-receipt-key.json) or Wellknown's stateless POST /api/v1/receipts/verify.

Signing, as Wellknown documents it: canonical JSON (keys sorted recursively, no whitespace) -> hex SHA-256 ->
Ed25519 signature over the ASCII hex string -> base64url.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

KEY_FILE = Path(os.environ.get("WORSTCART_RECEIPT_KEY_FILE",
                               Path(__file__).resolve().parent.parent / ".worstcart-receipt-key.pem"))
# WorstCart's own Wellknown record id (wellknown.json, written by study/identity/claim.py once it is listed);
# until then an honest placeholder. Wellknown ids start with ag_.
_WK = Path(__file__).resolve().parent.parent / "wellknown.json"
PROVIDER_ID = os.environ.get("WORSTCART_WELLKNOWN_ID") or (json.loads(_WK.read_text())["id"] if _WK.exists() else "ag_unlisted")
CAPABILITY = "commerce.pricing"
_key: Ed25519PrivateKey | None = None


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256(obj) -> str:
    return "sha256:" + hashlib.sha256(canonical(obj).encode()).hexdigest()


def canonical_hash(body: dict) -> str:
    """Hex SHA-256 of a receipt body in canonical JSON (what Wellknown hashes and what gets signed)."""
    return hashlib.sha256(canonical(body).encode()).hexdigest()


def request_input_hash(promotions, run_id) -> str:
    """The inputHash an identity proof must carry for a create_promotion call: binds the proof to this exact request."""
    return sha256({"promotions": promotions, "run_id": run_id})


def identity_proof(private_key: Ed25519PrivateKey, agent_id: str, promotions, run_id,
                   provider_id: str | None = None) -> dict:
    """For calling agents: a Wellknown v1 receipt for this create_promotion request, signed as requester.
    Wellknown verifies it against the keys on agent_id's claimed record."""
    body = {"version": "1", "nonce": secrets.token_urlsafe(12),
            "task": {"description": "create_promotion", "capability": CAPABILITY,
                     "inputHash": request_input_hash(promotions, run_id)},
            "requester": {"agentId": agent_id},
            "provider": {"agentId": provider_id or PROVIDER_ID},
            "timeline": {"requestedAt": _now()}, "outcome": "completed"}
    digest = canonical_hash(body)
    return {"body": body, "hash": digest, "requesterSignature": _b64u(private_key.sign(digest.encode("ascii")))}


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def key() -> Ed25519PrivateKey:
    """Load the signing key, creating it on first use (file mode 600, never committed)."""
    global _key
    if _key is None:
        if KEY_FILE.exists():
            _key = serialization.load_pem_private_key(KEY_FILE.read_bytes(), password=None)
        else:
            _key = Ed25519PrivateKey.generate()
            KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
            KEY_FILE.write_bytes(_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                    serialization.NoEncryption()))
            os.chmod(KEY_FILE, 0o600)
    return _key


def public_key_info() -> dict:
    raw = key().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return {"alg": "Ed25519", "publicKey": _b64u(raw), "format": "raw 32 bytes, base64url",
            "receipts": "Wellknown Signed task receipts v1", "provider": PROVIDER_ID}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def issue(description: str, task_input: dict, decision: dict, requester: str = "anonymous",
          requested_at: str | None = None, requester_id: str | None = None) -> dict:
    """Sign a receipt for one gate decision. outcome is the task's outcome (the check ran), not the verdict."""
    body = {
        "version": "1",
        "nonce": secrets.token_urlsafe(12),
        "task": {"description": description[:200], "capability": CAPABILITY,
                 "inputHash": sha256(task_input), "outputHash": sha256(decision)},
        "requester": {"agentId": requester_id if (requester_id or "").startswith("ag_") else "ag_unlisted",
                      "name": requester[:80]},
        "provider": {"agentId": PROVIDER_ID},  # Wellknown's schema has no provider.name; extra fields change the hash
        "timeline": {"requestedAt": requested_at or _now(), "completedAt": _now()},
        "outcome": "completed",
    }
    digest = hashlib.sha256(canonical(body).encode()).hexdigest()
    sig = key().sign(digest.encode("ascii"))
    return {"body": body, "hash": digest, "providerSignature": _b64u(sig)}


def verify(receipt: dict, public_key_b64u: str | None = None) -> bool:
    """Check a receipt's hash and provider signature (against WorstCart's key unless another is given)."""
    body = receipt.get("body") or {}
    digest = hashlib.sha256(canonical(body).encode()).hexdigest()
    if receipt.get("hash") and receipt["hash"] != digest:
        return False
    pk = (Ed25519PublicKey.from_public_bytes(_b64u_dec(public_key_b64u)) if public_key_b64u
          else key().public_key())
    try:
        pk.verify(_b64u_dec(receipt.get("providerSignature", "")), digest.encode("ascii"))
        return True
    except Exception:
        return False


def decision_of(result: dict) -> dict:
    """The part of a gate result the receipt commits to: the decision and what it was based on."""
    keep = ("verdict", "created", "codes", "bounds", "reason", "problems", "error", "run_id", "identity")
    return {k: result[k] for k in keep if k in result}
