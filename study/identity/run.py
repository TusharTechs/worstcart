"""Live check: WorstCart's gate deciding caller identity with Wellknown (index lookup + stateless receipt verifier).

Uses the failing demo sale, so the gate never creates anything on the store. The impersonation case signs a proof
with a key WorstCart generates on the spot for a public record it does not own; Wellknown must refuse to verify it.
Writes results/wellknown-identity.json.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("WORSTCART_READER", "rules")
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from worstcart import identity, mcp_server, receipts  # noqa: E402
from tests.test_gate import BRIEF  # noqa: E402

PUBLIC = "ag_qvq4cp95p7nz"   # a public, unclaimed record on Wellknown that WorstCart does not own
v = mcp_server.verify_promotion(brief=BRIEF)
P, RUN = v["promotions_json"], v["run_id"]
rows = []


def case(name, policy, agent, proof=None):
    os.environ["WORSTCART_AGENT_POLICY"] = policy
    out = mcp_server.create_promotion(promotions=P, run_id=RUN, agent_id=agent, identity_proof=proof)
    who = out.get("identity") or {}
    wk = (who.get("proof") or {}).get("wellknown")
    rows.append({"case": name, "policy": policy, "agent_id": agent, "proof_sent": bool(proof),
                 "identity_allowed": who.get("allowed"), "assurance": who.get("assurance"),
                 "identity_reason": who.get("reason"), "wellknown_verifier_said": wk,
                 "created": out["created"], "verdict": out["verdict"],
                 "receipt_requester": out["receipt"]["body"]["requester"],
                 "receipt_valid": receipts.verify(out["receipt"])})
    print(f"{name:52} -> {who.get('assurance')}, allowed={who.get('allowed')}, verdict={out['verdict']}")


sk = Ed25519PrivateKey.generate()
case("made-up id", "verify-if-given", "ag_madeup000000")
case("names a real public record, no proof", "verify-if-given", PUBLIC)
case("names a real public record, no proof", "proven", PUBLIC)
case("impersonation: proof signed with a key not on the record", "proven", PUBLIC,
     receipts.identity_proof(sk, PUBLIC, P, RUN))
case("proof made for a different request", "proven", PUBLIC,
     receipts.identity_proof(sk, PUBLIC, [{"code": "OTHER"}], RUN))
OWN = receipts.PROVIDER_ID   # WorstCart's own record, once study/identity/claim.py has listed and claimed it
if OWN != "ag_unlisted":
    case("claimed record, proof signed with the key attached to it", "proven", OWN,
         receipts.identity_proof(receipts.key(), OWN, P, RUN))
out = {"what": "Live check of WorstCart's create_promotion gate deciding caller identity with Wellknown: the public "
               "index (GET /api/v1/agents/{id}) and the stateless verifier (POST /api/v1/receipts/verify). The demo "
               "sale fails WorstCart's checks, so nothing was created on the store.",
       "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
       "note": ("The positive case uses WorstCart's own claimed record " + OWN + "; it passes only once the public key "
                "is attached to that record." if OWN != "ag_unlisted" else
                "The positive 'proven' case needs a Wellknown record WorstCart has claimed with its key on record; "
                "not yet done. The path is covered offline in tests/test_identity.py."),
       "rows": rows}
(ROOT / "results/wellknown-identity.json").write_text(json.dumps(out, indent=1) + "\n")
