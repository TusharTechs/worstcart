"""Who is asking to launch a sale: the calling agent's identity, checked on Wellknown at decision time.

Two levels of assurance, both decided live while the gate decides:

  existence-checked  the agent names a Wellknown record id (ag_...) or handle; WorstCart looks it up on Wellknown's
                     public index (GET /api/v1/agents/{id}). This proves the record exists, NOT that the caller is it.
  proven             the agent also sends identity_proof: a Wellknown task receipt (v1) for THIS request, signed as
                     requester with its own Ed25519 key. WorstCart checks it is bound to this request (inputHash of the
                     exact promotions + run_id, fresh, nonce unused) and asks Wellknown's stateless verifier
                     (POST /api/v1/receipts/verify) whether the signature matches the keys on the agent's record.
                     Only Wellknown's answer (requester.verified) makes the caller proven.

Store owner's policy (WORSTCART_AGENT_POLICY):
  verify-if-given (default)  a named identity must exist; a proof, if sent, must verify; anonymous calls allowed
  listed                     only agents with a Wellknown record (existence-checked)
  proven                     only agents that prove control of their record ("claimed" is accepted as an alias)
  off                        never look anything up

The record id (or ag_unlisted) goes into WorstCart's own signed receipt as the requester. Anything that cannot be
checked (Wellknown unreachable, malformed proof) is refused: fail closed.
"""
from __future__ import annotations

import os
import re
import time
from datetime import datetime, timezone

import httpx

API = os.environ.get("WELLKNOWN_API", "https://wellknown.network/api/v1")
POLICIES = ("verify-if-given", "listed", "proven", "off")
FRESH_SECONDS = 600
_cache: dict[str, tuple[float, dict]] = {}
_nonces: dict[str, float] = {}
TTL = 600
UA = {"accept": "application/json", "user-agent": "worstcart-gate/0.1"}


def policy() -> str:
    p = os.environ.get("WORSTCART_AGENT_POLICY", "verify-if-given").lower()
    p = "proven" if p == "claimed" else p
    return p if p in POLICIES else "verify-if-given"


def lookup(agent: str) -> dict:
    """Public Wellknown record summary for an id or handle. found is None when Wellknown could not be reached."""
    agent = agent.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{2,120}", agent):
        return {"query": agent[:120], "found": False, "error": "not a valid Wellknown id or handle"}
    hit = _cache.get(agent)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:
        r = httpx.get(f"{API}/agents/{agent}", timeout=6, headers=UA)
    except httpx.HTTPError as e:
        return {"query": agent, "found": None, "error": f"Wellknown unreachable ({type(e).__name__})"}
    if r.status_code == 404:
        out = {"query": agent, "found": False}
    elif r.status_code != 200:
        return {"query": agent, "found": None, "error": f"Wellknown answered {r.status_code}"}
    else:
        d = r.json()
        out = {"query": agent, "found": True, "id": d.get("id"), "handle": d.get("handle"), "kind": d.get("kind"),
               "claimed": bool((d.get("verification") or {}).get("claimed")),
               "status": (d.get("observed") or {}).get("status")}
    _cache[agent] = (time.time(), out)
    return out


def wellknown_verify(submission: dict) -> dict:
    """Ask Wellknown's stateless verifier. Returns its JSON, or {"error": ...} when it cannot be asked."""
    try:
        r = httpx.post(f"{API}/receipts/verify", json=submission, timeout=8, headers=UA)
    except httpx.HTTPError as e:
        return {"error": f"Wellknown unreachable ({type(e).__name__})"}
    if r.status_code != 200:
        return {"error": f"Wellknown answered {r.status_code}"}
    return r.json()


def _parse_time(s: str) -> float | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except (TypeError, ValueError):
        return None


def prove(record_id: str, proof: dict, expected_input_hash: str) -> dict:
    """Check an identity proof (a requester-signed Wellknown receipt for this request). {"proven": bool, "reason": ...}."""
    from . import receipts
    if not isinstance(proof, dict) or not isinstance(proof.get("body"), dict) or not proof.get("requesterSignature"):
        return {"proven": False, "reason": "identity_proof must be a Wellknown receipt {body, requesterSignature}"}
    b = proof["body"]
    task, req, tl = b.get("task") or {}, b.get("requester") or {}, b.get("timeline") or {}
    if b.get("version") != "1":
        return {"proven": False, "reason": "identity_proof must be a v1 Wellknown task receipt"}
    if req.get("agentId") != record_id:
        return {"proven": False, "reason": f"proof is signed for {req.get('agentId')!r}, not {record_id!r}"}
    if task.get("inputHash") != expected_input_hash:
        return {"proven": False, "reason": "proof is not bound to this request (task.inputHash must be the sha256 of "
                                           "{'promotions': ..., 'run_id': ...} in canonical JSON)"}
    t = _parse_time(tl.get("requestedAt"))
    if t is None or abs(time.time() - t) > FRESH_SECONDS:
        return {"proven": False, "reason": f"proof is not fresh (timeline.requestedAt must be within {FRESH_SECONDS // 60} minutes)"}
    nonce = str(b.get("nonce") or "")
    now = time.time()
    for k in [k for k, v in _nonces.items() if now - v > 2 * FRESH_SECONDS]:
        _nonces.pop(k, None)
    if len(nonce) < 8 or nonce in _nonces:
        return {"proven": False, "reason": "proof nonce missing or already used (replay)"}
    wk = wellknown_verify({"body": b, "requesterSignature": proof["requesterSignature"]})
    if "error" in wk:
        return {"proven": False, "reason": f"could not ask Wellknown to verify the proof ({wk['error']}); refusing", "wellknown": wk}
    if wk.get("hash") and wk["hash"] != receipts.canonical_hash(b):
        return {"proven": False, "reason": "Wellknown computed a different receipt hash", "wellknown": wk}
    r = wk.get("requester") or {}
    _nonces[nonce] = now
    if r.get("verified") is True:
        return {"proven": True, "reason": "Wellknown verified the requester signature against the keys on its record",
                "wellknown": r}
    return {"proven": False, "wellknown": r,
            "reason": f"Wellknown did not verify the requester signature ({r.get('keysOnRecord', 0)} key(s) on record)"}


def decide(agent: str | None, proof: dict | None = None, input_hash: str | None = None) -> dict:
    """Identity part of the gate decision: {"allowed", "assurance", "reason", "record", "policy"[, "proof"]}."""
    p = policy()
    if p == "off":
        return {"allowed": True, "policy": p, "assurance": "unchecked", "record": None, "reason": "identity checks off"}
    if not agent:
        if p == "verify-if-given" and not proof:
            return {"allowed": True, "policy": p, "assurance": "anonymous", "record": None,
                    "reason": "anonymous caller (no Wellknown id given)"}
        return {"allowed": False, "policy": p, "assurance": "anonymous", "record": None,
                "reason": f"store policy '{p}': pass agent_id (your Wellknown id or handle)"
                          + (" and identity_proof" if p == "proven" else "")}
    rec = lookup(agent)
    if rec.get("found") is None:
        return {"allowed": False, "policy": p, "assurance": "unknown", "record": rec,
                "reason": f"could not check '{agent}' on Wellknown ({rec.get('error')}); refusing rather than guessing"}
    if not rec["found"]:
        return {"allowed": False, "policy": p, "assurance": "none", "record": rec,
                "reason": f"'{agent}' is not a Wellknown record; an agent may not claim an identity it does not have"}
    who = f"{rec['handle']} ({rec['id']})"
    if proof:
        pr = prove(rec["id"], proof, input_hash or "")
        if not pr["proven"]:
            return {"allowed": False, "policy": p, "assurance": "existence-checked", "record": rec, "proof": pr,
                    "reason": f"identity proof for {who} failed: {pr['reason']}"}
        return {"allowed": True, "policy": p, "assurance": "proven", "record": rec, "proof": pr,
                "reason": f"{who} proven: {pr['reason']}"}
    if p == "proven":
        return {"allowed": False, "policy": p, "assurance": "existence-checked", "record": rec,
                "reason": f"store policy 'proven': {who} exists on Wellknown, but naming a record is not proof; "
                          "send identity_proof signed with the record's key"}
    return {"allowed": True, "policy": p, "assurance": "existence-checked", "record": rec,
            "reason": f"{who} exists on Wellknown (existence-checked, not proven: anyone can name a public record)"}
