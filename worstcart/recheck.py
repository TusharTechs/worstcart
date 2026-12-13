"""Clean-room re-check: the same exact search, reduced to a digest two machines can compare.

Standard library only. WorstCart ships these files (and nothing else) to a fresh Sandcovery sandbox, runs
`python3 -m worstcart.recheck`, and compares the digest with its own. A match means the verdict does not depend on
this laptop, its Python, its packages or its state.

    echo '{"promotions": [...], "spec": {...}}' | python3 -m worstcart.recheck
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import time

from .catalog import SYNTHETIC_CATALOG
from .codec import promo_from_dict, spec_from_dict
from .search import search

# What a sandbox needs to re-run the search: the pricing engine, the rules, the search, the synthetic catalog.
CORE_FILES = ["__init__.py", "model.py", "catalog.py", "medusa_profile.py", "invariants.py", "search.py",
              "codec.py", "recheck.py"]


def _cart(c: dict) -> list:
    return sorted([h, q] for h, q in c.items())


def summary(promotions: list, spec: dict | None, K: int = 8, max_items: int = 200) -> dict:
    """The parts of a search result that must be identical on any machine (no timings, no ids)."""
    r = search(SYNTHETIC_CATALOG, [promo_from_dict(p) for p in promotions], spec_from_dict(spec), K=K, max_items=max_items)
    found = {}
    for kind in sorted(r.findings):
        w, s = r.findings[kind], r.smallest[kind]
        found[kind] = {"worst": {"amount": str(w.amount), "cart": _cart(w.cart), "total": str(w.priced.total)},
                       "smallest": {"items": sum(s.cart.values()), "cart": _cart(s.cart), "total": str(s.priced.total)}}
    return {"verdict": r.verdict, "evaluations": r.evaluations, "bounds": r.bounds, "findings": found}


def digest(s: dict) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(s, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def run(promotions: list, spec: dict | None) -> dict:
    t0 = time.time()
    s = summary(promotions, spec)
    return {"digest": digest(s), "summary": s, "seconds": round(time.time() - t0, 3),
            "python": platform.python_version(), "platform": platform.platform()}


if __name__ == "__main__":
    job = json.load(sys.stdin)
    print(json.dumps(run(job["promotions"], job.get("spec"))))
