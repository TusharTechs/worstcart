"""Referee: a real, self-hosted Medusa v2 checkout.

WorstCart's model finds candidate carts; the referee prices the same cart through Medusa's
Admin + Store HTTP APIs, so every counterexample can be checked against a real commerce engine.
All money values at this boundary are in rupees (Medusa uses major units), kept exact as Fractions.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import httpx

from .model import Cart, Promotion

DEFAULT_STORE_FILE = Path(__file__).resolve().parent.parent / "medusa" / ".worstcart-store.json"


def _num(f):
    """Fraction -> JSON number (int when whole)."""
    return int(f) if f.denominator == 1 else float(f)


def exact(x) -> Fraction:
    """JSON number -> Fraction via its decimal text (no binary float noise)."""
    return Fraction(str(x if x is not None else 0))


@dataclass
class RefereeResult:
    """Exact values as Medusa returned them (rupees, Fractions of the JSON decimals)."""
    cart_id: str
    total: Fraction            # what the shopper pays, incl. shipping
    item_subtotal: Fraction
    discount_total: Fraction
    shipping_total: Fraction
    item_total: Fraction
    line_totals: dict          # product handle -> line total after discounts
    line_discounts: dict       # product handle -> discount on that line
    applied_codes: list
    raw: dict
    seconds: float


class Referee:
    def __init__(self, base_url: str | None = None, store_file: Path | None = None):
        self.base = (base_url or os.environ.get("MEDUSA_URL", "http://localhost:9000")).rstrip("/")
        cfg_path = Path(os.environ.get("WORSTCART_STORE_FILE", store_file or DEFAULT_STORE_FILE))
        self.cfg = json.loads(cfg_path.read_text())
        self.http = httpx.Client(timeout=60)
        self._token: str | None = None
        self.variant_by_handle = {p["handle"]: p["variant_id"] for p in self.cfg["products"]}
        self.product_by_handle = {p["handle"]: p["id"] for p in self.cfg["products"]}

    # ---------- admin ----------
    def _admin_headers(self) -> dict:
        if not self._token:
            r = self.http.post(f"{self.base}/auth/user/emailpass",
                               json={"email": self.cfg["admin_email"], "password": self.cfg["admin_password"]})
            r.raise_for_status()
            self._token = r.json()["token"]
        return {"Authorization": f"Bearer {self._token}"}

    def medusa_payload(self, promo: Promotion, code: str) -> dict:
        """Translate a WorstCart promotion into Medusa's Admin API shape."""
        am: dict = {
            "type": promo.method,                      # percentage | fixed
            "target_type": promo.target,               # items | order | shipping_methods
            "value": _num(promo.value),
            "currency_code": "inr",
        }
        if promo.type == "buyget":
            am["allocation"] = "each"
        elif promo.target == "order":
            am["allocation"] = "across"
        else:
            am["allocation"] = promo.allocation
        if promo.max_quantity is not None:
            am["max_quantity"] = promo.max_quantity
        if promo.target_handles is not None:
            am["target_rules"] = [{"attribute": "items.product.id", "operator": "in",
                                   "values": [self.product_by_handle[h] for h in promo.target_handles]}]
        if promo.type == "buyget":
            am["buy_rules"] = [{"attribute": "items.product.id", "operator": "in",
                                "values": [self.product_by_handle[h] for h in promo.buy_handles]}]
            am["buy_rules_min_quantity"] = promo.buy_min_qty
            am["apply_to_quantity"] = promo.apply_qty
            am.setdefault("max_quantity", promo.apply_qty)
        rules = []
        if promo.min_item_subtotal is not None:
            rules.append({"attribute": promo.min_rule_attr, "operator": "gt" if promo.min_strict else "gte",
                          "values": [str(_num(promo.min_item_subtotal))]})
        return {"code": code, "type": promo.type, "status": "active", "is_automatic": False,
                "application_method": am, "rules": rules}

    def create_promotions(self, promos: list[Promotion], run_id: str | None = None) -> dict[str, str]:
        """Create promotions on Medusa with unique codes; returns WorstCart name -> Medusa code."""
        run_id = run_id or uuid.uuid4().hex[:6].upper()
        codes = {}
        for p in promos:
            code = f"WC{run_id}-{p.name}".upper().replace(" ", "")[:60]
            r = self.http.post(f"{self.base}/admin/promotions", headers=self._admin_headers(),
                               json=self.medusa_payload(p, code))
            if r.status_code >= 300:
                raise RuntimeError(f"Medusa rejected promotion {p.name}: {r.status_code} {r.text[:400]}")
            codes[p.name] = code
        return codes

    def deactivate(self, codes: dict[str, str]) -> None:
        h = self._admin_headers()
        for code in codes.values():
            r = self.http.get(f"{self.base}/admin/promotions", headers=h, params={"q": code})
            for p in r.json().get("promotions", []):
                if p["code"] == code:
                    self.http.post(f"{self.base}/admin/promotions/{p['id']}", headers=h, json={"status": "inactive"})

    # ---------- store ----------
    def _store_headers(self) -> dict:
        return {"x-publishable-api-key": self.cfg["publishable_key"]}

    def price(self, cart: Cart, codes: list[str], with_shipping: bool = False) -> RefereeResult:
        t0 = time.time()
        h = self._store_headers()
        items = [{"variant_id": self.variant_by_handle[hd], "quantity": q} for hd, q in cart.items() if q > 0]
        r = self.http.post(f"{self.base}/store/carts", headers=h, json={
            "region_id": self.cfg["region_id"], "sales_channel_id": self.cfg["sales_channel_id"],
            "items": items, "shipping_address": {"country_code": "in"}})
        r.raise_for_status()
        cid = r.json()["cart"]["id"]
        if with_shipping:
            r = self.http.post(f"{self.base}/store/carts/{cid}/shipping-methods", headers=h,
                               json={"option_id": self.cfg["shipping_option_id"]})
            r.raise_for_status()
        if codes:
            r = self.http.post(f"{self.base}/store/carts/{cid}/promotions", headers=h, json={"promo_codes": codes})
            r.raise_for_status()
        fields = ("+items.adjustments.*,+items.total,+items.subtotal,+items.discount_total,+promotions.code,"
                  "+item_subtotal,+item_total,+discount_total,+shipping_total,+total")
        r = self.http.get(f"{self.base}/store/carts/{cid}", headers=h, params={"fields": fields})
        r.raise_for_status()
        c = r.json()["cart"]
        handle_by_variant = {v: k for k, v in self.variant_by_handle.items()}
        line_totals, line_discounts = {}, {}
        for it in c["items"]:
            hd = handle_by_variant.get(it["variant_id"], it["variant_id"])
            line_totals[hd] = line_totals.get(hd, Fraction(0)) + exact(it.get("total"))
            line_discounts[hd] = line_discounts.get(hd, Fraction(0)) + exact(it.get("discount_total"))
        return RefereeResult(
            cart_id=cid, total=exact(c["total"]), item_subtotal=exact(c.get("item_subtotal")),
            discount_total=exact(c.get("discount_total")), shipping_total=exact(c.get("shipping_total")),
            item_total=exact(c.get("item_total")), line_totals=line_totals, line_discounts=line_discounts,
            applied_codes=[p["code"] for p in c.get("promotions", [])], raw=c, seconds=time.time() - t0)

    def touch(self, cart_id: str) -> "Fraction":
        """Re-save the first line with the same quantity (a no-op edit) and return the new cart total.
        A stable engine must return the same total."""
        h = self._store_headers()
        c = self.http.get(f"{self.base}/store/carts/{cart_id}", headers=h, params={"fields": "+items.quantity"}).json()["cart"]
        it = c["items"][0]
        r = self.http.post(f"{self.base}/store/carts/{cart_id}/line-items/{it['id']}", headers=h,
                           json={"quantity": it["quantity"]})
        r.raise_for_status()
        c = self.http.get(f"{self.base}/store/carts/{cart_id}", headers=h, params={"fields": "+total"}).json()["cart"]
        return exact(c["total"])
