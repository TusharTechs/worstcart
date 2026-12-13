"""List WorstCart on Wellknown and claim the record, over Wellknown's public API (no account, no browser).

Steps, each resumable (state in .wellknown-claim.json, gitignored because it holds the one-time verify secret):
  submit  announce WorstCart with an inline manifest that points at the GitHub repository
  claim   start a repo_file claim, commit .wellknown-verify to the default branch and push
  verify  ask Wellknown to check the proof; the owner API key it returns once goes to .env, never to stdout
  keys    try to attach WorstCart's Ed25519 public key to the record (not documented over the API; result recorded)
  all     run every step in order

The repository must be public before `verify`, or Wellknown cannot read the proof file.
The public record id goes to wellknown.json (committed): receipts then name WorstCart's real record.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
API = "https://wellknown.network/api/v1"
REPO = "https://github.com/TusharTechs/worstcart"
STATE = ROOT / ".wellknown-claim.json"
PUBLIC = ROOT / "wellknown.json"
LOG = ROOT / "results" / "wellknown-claim.json"
SECRET_FIELDS = {"authorization", "verifySecret", "secret", "plaintext", "token"}

MANIFEST = {
    "name": "WorstCart",
    "kind": "mcp_server",
    "summary": "Finds the cart where stacked discounts sell below cost or break the banner promise, proves it on a "
               "real Medusa checkout, and gates AI agents so they can't launch that sale.",
    "repository": REPO,
    "homepage": REPO,
    "publisher": {"name": "WorstCart", "url": REPO},
    "protocols": ["mcp"],
    "tags": ["ecommerce", "pricing", "promotions", "discounts", "medusa", "guardrail", "mcp"],
    "pricing": {"model": "freemium", "currency": "INR", "from": 0,
                "notes": "Open-source core, self-hosted. Planned hosted gate: INR 4,999 per store per month."},
    "skills": [
        {"name": "verify_promotion", "description": "Search every cart for one that breaks the owner's rules."},
        {"name": "replay_on_checkout", "description": "Re-price the worst cart on a live Medusa checkout."},
        {"name": "propose_fixes", "description": "Suggest changes and check each with the same full search as the original."},
        {"name": "create_promotion", "description": "Gate: create the sale only if it passes; signed receipt."},
    ],
}


def load():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(st):
    STATE.write_text(json.dumps(st, indent=2))
    STATE.chmod(0o600)


def redact(x):
    if isinstance(x, dict):
        return {k: ("<redacted>" if k in SECRET_FIELDS else redact(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [redact(v) for v in x]
    return x


def log(step, status, body):
    rows = json.loads(LOG.read_text()) if LOG.exists() else []
    rows.append({"step": step, "http": status, "response": redact(body)})
    LOG.write_text(json.dumps(rows, indent=2) + "\n")


def call(method, path, body=None, bearer=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"content-type": "application/json", "accept": "application/json",
                                          "user-agent": "worstcart-claim/1"})
    if bearer:
        req.add_header("authorization", "Bearer " + bearer)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def submit(st):
    if st.get("agent_id"):
        return print("submit: already have", st["agent_id"])
    for endpoints in ([], [{"url": REPO, "type": "http", "auth": "none"}]):
        code, out = call("POST", "/submit", {"manifest": {**MANIFEST, "endpoints": endpoints}})
        log("submit", code, out)
        if code == 200:
            break
    if code != 200:
        sys.exit(f"submit failed: HTTP {code} {redact(out)}")
    st["agent_id"], st["handle"] = out["agent"]["id"], out["agent"].get("handle")
    save(st)
    PUBLIC.write_text(json.dumps({"id": st["agent_id"], "handle": st["handle"],
                                  "record": f"https://wellknown.network/agents/{st['handle']}"}, indent=2) + "\n")
    print("submit:", out.get("status"), st["agent_id"], st["handle"])


def claim(st):
    if st.get("claim_id"):
        return print("claim: already started", st["claim_id"])
    code, out = call("POST", "/claims", {"agent": st["agent_id"], "method": "repo_file", "target": REPO})
    if code == 422:   # target not needed when the record offers one repository
        code, out = call("POST", "/claims", {"agent": st["agent_id"], "method": "repo_file"})
    log("claim", code, out)
    if code != 200:
        sys.exit(f"claim failed: HTTP {code} {redact(out)}")
    c = out["claim"]
    snippet = (c.get("instructions") or {}).get("snippet")
    secret = (c.get("verify") or {}).get("authorization", "")
    st.update(claim_id=c["id"], verify_secret=secret.removeprefix("Bearer ").strip(), snippet=snippet)
    save(st)
    (ROOT / ".wellknown-verify").write_text(snippet.strip() + "\n")
    git = ["git", "-c", "user.name=WorstCart", "-c", "user.email=worstcart@users.noreply.github.com"]
    subprocess.run(git + ["add", ".wellknown-verify"], cwd=ROOT, check=True)
    subprocess.run(git + ["commit", "-q", "-m", "Wellknown ownership proof\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"],
                   cwd=ROOT, check=True)
    subprocess.run(["git", "push", "-q"], cwd=ROOT, check=True)
    print("claim: started", c["id"], "- proof committed and pushed")


def verify(st):
    if st.get("verified"):
        return print("verify: already verified")
    code, out = call("POST", f"/claims/{st['claim_id']}/verify", bearer=st["verify_secret"])
    log("verify", code, out)
    if not out.get("verified"):
        sys.exit(f"verify: not yet ({code}): {out.get('error')}")
    key = (out.get("apiKey") or {}).get("plaintext")
    if key:
        env = ROOT / ".env"
        lines = [l for l in (env.read_text().splitlines() if env.exists() else []) if not l.startswith("WELLKNOWN_API_KEY=")]
        env.write_text("\n".join(lines + [f"WELLKNOWN_API_KEY={key}"]) + "\n")
        print("verify: verified; owner key saved to .env (scopes:", (out["apiKey"].get("scopes")), ")")
    st["verified"] = True
    save(st)


def keys(st):
    from worstcart import receipts
    import os
    env = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
    tok = os.environ.get("WELLKNOWN_API_KEY") or env.get("WELLKNOWN_API_KEY")
    pub = receipts.public_key_info()["publicKey"]
    tried = []
    for body in ({"keys": [{"type": "ed25519", "publicKey": pub}]}, {"publicKeys": [pub]}):
        code, out = call("PATCH", f"/agents/{st['agent_id']}", body, bearer=tok)
        log("keys", code, out)
        tried.append(code)
        if code == 200:
            return print("keys: attached")
    print("keys: not accepted over the API", tried, "- attach on the owner page instead")


if __name__ == "__main__":
    st = load()
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    for s in (["submit", "claim", "verify", "keys"] if step == "all" else [step]):
        globals()[s](st)
