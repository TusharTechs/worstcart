import json
import os

import pytest

# Tests never call an AI provider, even if a developer has keys in .env: force the offline reader.
os.environ["WORSTCART_READER"] = "rules"

from worstcart.catalog import SYNTHETIC_CATALOG  # noqa: E402


@pytest.fixture
def fake_store(tmp_path, monkeypatch):
    """A store file with made-up Medusa ids, so the referee can build payloads without a running Medusa."""
    f = tmp_path / "store.json"
    f.write_text(json.dumps({"products": [{"handle": p.handle, "id": f"prod_{p.handle}", "variant_id": f"var_{p.handle}"}
                                          for p in SYNTHETIC_CATALOG.products],
                             "admin_email": "x@example.invalid", "admin_password": "unused"}))
    monkeypatch.setenv("WORSTCART_STORE_FILE", str(f))
    monkeypatch.setenv("MEDUSA_URL", "http://127.0.0.1:9")   # nothing listens here: any network call fails fast
    return f


def pytest_collection_modifyitems(config, items):
    if os.environ.get("WORSTCART_LIVE") != "1":
        skip = pytest.mark.skip(reason="needs a live Medusa referee; set WORSTCART_LIVE=1")
        for it in items:
            if "live" in it.keywords:
                it.add_marker(skip)
