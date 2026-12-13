"""Live check: each demo sale's exact search re-run on a fresh Sandcovery sandbox, digests compared.

The deterministic rules reader is used, so the run needs no LLM. Each sandbox gets only the eight standard-library
files of the search core plus the sale, runs `python3 -m worstcart.recheck`, and is destroyed afterwards.
Writes results/sandcovery-recheck.json. Needs SANDCOVERY_API_KEY (environment or .env).
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("WORSTCART_READER", "rules")
from worstcart import recheck, sandbox, service  # noqa: E402

SALES = {   # the three example sales on the demo page (synthetic store)
    "Diwali sale": "DIWALI DHAMAKA — up to 50% off!\n10% off everything sitewide.\nFlat ₹300 off on orders above ₹999.\n"
                   "Socks: 50% off.\nBuy 2 tees or caps, get 1 tote free.",
    "Weekend B2G1": "WEEKEND ONLY — up to 40% off\nBuy 2 tees, get 1 free.\n15% off everything.\n₹200 off orders above ₹1499.",
    "Careful sale": "Festive picks — up to 30% off\n20% off hoodies and sneakers.\nFlat ₹100 off on orders above ₹2999.",
}
rows = []
for name, brief in SALES.items():
    run = service.check(brief=brief)
    r = sandbox.recheck_in_sandbox(run["promotions"], run["spec"])
    rows.append({"sale": name, "verdict": run["verdict"], "match": r.get("match"), "destroyed": r.get("destroyed"),
                 "provider": r.get("provider"), "slug": r.get("slug"), "egress": r.get("egress"),
                 "egress_attempts": r.get("egress_attempts"), "sandbox_id": r.get("sandbox_id"),
                 "local": r.get("local"), "sandbox": r.get("sandbox"), "seconds": r.get("seconds")})
    print(f"{name:14} {run['verdict'][:26]:26} match={r.get('match')} on {r.get('slug')} "
          f"(Python {(r.get('sandbox') or {}).get('python')}) in {(r.get('seconds') or {}).get('total')}s, "
          f"destroyed={r.get('destroyed')}")
out = {"what": "Each demo sale's exact search re-run on a fresh Sandcovery sandbox; WorstCart compares the result "
               "digest (verdict, carts searched, every finding's worst and smallest cart and exact totals).",
       "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
       "uploaded_files": recheck.CORE_FILES,
       "note": "Sandcovery routed to Amazon EC2, which cannot block outbound network (deny_all was asked for first "
               "and refused), so the sandbox ran with the provider default; the job downloads and installs nothing.",
       "all_match": all(r["match"] for r in rows), "rows": rows}
(ROOT / "results/sandcovery-recheck.json").write_text(json.dumps(out, indent=1) + "\n")
