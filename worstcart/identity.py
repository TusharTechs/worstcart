"""Who is asking to launch a sale: the calling agent's identity, looked up on Wellknown at decision time.

An agent may pass its Wellknown record id (ag_...) or handle to create_promotion. WorstCart looks it up live on
Wellknown's public index (GET /api/v1/agents/{id}) and applies the store owner's policy (WORSTCART_AGENT_POLICY):

  verify-if-given (default)  an agent that names a record must really have one; anonymous calls are allowed
  listed                     only agents with a Wellknown record may create sales
  claimed                    only agents whose record is claimed (ownership proven) may create sales
  off                        never look anything up

The record id (or ag_unlisted) goes into the signed receipt as the requester, so receipts point at real agents.
If Wellknown cannot be reached, a policy that needs it refuses (fail closed); verify-if-given records the gap.
"""
from __future__ import annotations

import os
import re
import time

import httpx

API = os.environ.get("WELLKNOWN_API", "https://wellknown.network/api/v1")
POLICIES = ("verify-if-given", "listed", "claimed", "off")
_cache: dict[str, tuple[float, dict]] = {}
TTL = 600


def policy() -> str:
    p = os.environ.get("WORSTCART_AGENT_POLICY", "verify-if-given").lower()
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
        r = httpx.get(f"{API}/agents/{agent}", timeout=6, headers={"accept": "application/json",
                                                                    "user-agent": "worstcart-gate/0.1"})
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


def decide(agent: str | None) -> dict:
    """Identity part of the gate decision: {"allowed": bool, "reason": str, "record": {...} | None, "policy": p}."""
    p = policy()
    if p == "off":
        return {"allowed": True, "policy": p, "record": None, "reason": "identity checks off"}
    if not agent:
        if p == "verify-if-given":
            return {"allowed": True, "policy": p, "record": None, "reason": "anonymous caller (no Wellknown id given)"}
        return {"allowed": False, "policy": p, "record": None,
                "reason": f"store policy '{p}': pass agent_id, your Wellknown record id (ag_...) or handle"}
    rec = lookup(agent)
    if rec.get("found") is None:
        return {"allowed": False, "policy": p, "record": rec,
                "reason": f"could not check '{agent}' on Wellknown ({rec.get('error')}); refusing rather than guessing"}
    if not rec["found"]:
        return {"allowed": False, "policy": p, "record": rec,
                "reason": f"'{agent}' is not a Wellknown record; an agent may not claim an identity it does not have"}
    if p == "claimed" and not rec.get("claimed"):
        return {"allowed": False, "policy": p, "record": rec,
                "reason": f"store policy 'claimed': {rec['handle']} ({rec['id']}) has not proven ownership on Wellknown"}
    return {"allowed": True, "policy": p, "record": rec,
            "reason": f"{rec['handle']} ({rec['id']}) found on Wellknown"
                      + (", claimed" if rec.get("claimed") else ", unclaimed")}
