"""Live check: each demo sale's exact search re-run in a fresh local BoxLite micro-VM, digests compared.

The deterministic rules reader is used, so the run needs no LLM. Each box boots python:3.12-slim with outbound
networking disabled, gets only the eight standard-library files of the search core plus the sale, runs
`python3 -m worstcart.recheck`, and is removed afterwards. Writes results/boxlite-recheck.json.
Needs `pip install boxlite` (Apache-2.0); no account or API key.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("WORSTCART_READER", "rules")
from worstcart import boxlite_box, recheck, service  # noqa: E402

SALES = {   # the same three demo sales as the Sandcovery check (synthetic store)
    "Diwali sale": "DIWALI DHAMAKA — up to 50% off!\n10% off everything sitewide.\nFlat ₹300 off on orders above ₹999.\n"
                   "Socks: 50% off.\nBuy 2 tees or caps, get 1 tote free.",
    "Weekend B2G1": "WEEKEND ONLY — up to 40% off\nBuy 2 tees, get 1 free.\n15% off everything.\n₹200 off orders above ₹1499.",
    "Careful sale": "Festive picks — up to 30% off\n20% off hoodies and sneakers.\nFlat ₹100 off on orders above ₹2999.",
}

import boxlite  # noqa: E402

rows = []
for name, brief in SALES.items():
    run = service.check(brief=brief)
    r = boxlite_box.recheck_in_box(run["promotions"], run["spec"])
    rows.append({"sale": name, "verdict": run["verdict"], **{k: r.get(k) for k in (
        "match", "image", "outbound_network", "network_probe", "kernel", "box_id", "removed", "local", "box", "seconds")}})
    print(f"{name:14} {run['verdict'][:26]:26} match={r.get('match')} kernel={r.get('kernel')} "
          f"net={r.get('network_probe')} in {(r.get('seconds') or {}).get('total')}s, removed={r.get('removed')}")
out = {"what": "Each demo sale's exact search re-run in a fresh BoxLite micro-VM (its own Linux kernel) on this "
               "machine with outbound networking disabled; WorstCart compares the result digest (verdict, carts "
               "searched, every finding's worst and smallest cart and exact totals).",
       "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
       "boxlite_version": getattr(boxlite, "__version__", None),
       "uploaded_files": recheck.CORE_FILES,
       "note": "The host pulled the official python:3.12-slim image; inside the box nothing is installed or "
               "downloaded, and a TCP connection attempt from inside the box is part of each run (network_probe).",
       "all_match": all(r["match"] for r in rows), "rows": rows}
(ROOT / "results/boxlite-recheck.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
