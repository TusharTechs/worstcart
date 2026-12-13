"""Core data model. Money is exact: Fraction of rupees (Medusa stores decimal major units)."""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Literal, Optional


@dataclass(frozen=True)
class Product:
    handle: str
    title: str
    price: Fraction          # unit price, rupees
    cost: Fraction           # unit cost, rupees (merchant-private; never sent to an LLM)
    collection: str
    discountable: bool = True


@dataclass
class Catalog:
    products: list[Product]

    def __post_init__(self):
        self.by_handle = {p.handle: p for p in self.products}

    def __getitem__(self, h: str) -> Product:
        return self.by_handle[h]

    @property
    def handles(self) -> list[str]:
        return [p.handle for p in self.products]

    def in_collections(self, cols: list[str]) -> list[str]:
        return [p.handle for p in self.products if p.collection in cols]


@dataclass
class Promotion:
    """A promotion in Medusa v2 terms (standard or buyget)."""
    name: str
    type: Literal["standard", "buyget"] = "standard"
    target: Literal["items", "order", "shipping_methods"] = "items"
    method: Literal["percentage", "fixed"] = "percentage"
    value: Fraction = Fraction(0)          # percent (e.g. 20) or rupees for fixed
    allocation: Literal["each", "across"] = "across"
    max_quantity: Optional[int] = None
    target_handles: Optional[list[str]] = None   # None = all products
    min_item_subtotal: Optional[Fraction] = None  # cart rule: <min_rule_attr> >= X (rupees)
    min_rule_attr: str = "item_subtotal"           # Medusa cart attribute for the minimum: item_subtotal | item_total
    min_strict: bool = False                       # "above ₹999" = strictly greater (Medusa operator gt); "at least" = gte
    promised_min: Optional[Fraction] = None        # the "on orders above ₹N" the shopper was told, if it differs from the rule
    # buy-get
    buy_handles: Optional[list[str]] = None
    buy_min_qty: int = 0
    apply_qty: int = 0
    # the shopper-facing promise attached to this promotion (from banner copy), optional
    promise: Optional[str] = None

    def medusa_problems(self) -> list[str]:
        """Shapes Medusa v2 refuses to create. A sale is only checked if Medusa could actually run it."""
        out = []
        if self.type == "standard" and self.target == "order":
            if self.target_handles is not None:
                out.append(f"{self.name}: an order-level promotion cannot be limited to products in Medusa; "
                           "use an item-level promotion on those products instead")
            if self.allocation == "each":
                out.append(f"{self.name}: order-level promotions must use allocation 'across'")
        if self.type == "standard" and self.allocation == "across" and self.max_quantity is not None:
            out.append(f"{self.name}: max_quantity is only allowed with allocation 'each'")
        if self.type == "buyget":
            if not self.buy_handles or self.buy_min_qty < 1 or self.apply_qty < 1 or not self.target_handles:
                out.append(f"{self.name}: a buy-get needs buy_handles, buy_min_qty >= 1, target_handles and apply_qty >= 1")
        if self.method == "percentage" and not (0 < self.value <= 100):
            out.append(f"{self.name}: a percentage must be between 0 and 100")
        if self.value < 0:
            out.append(f"{self.name}: value cannot be negative")
        return out

    def describe(self) -> str:
        scope = "all products" if self.target_handles is None else ", ".join(self.target_handles)
        if self.type == "buyget":
            v = "free" if (self.method == "percentage" and self.value == 100) else (
                f"{self.value}% off" if self.method == "percentage" else f"₹{self.value} off")
            return (f"{self.name}: buy {self.buy_min_qty} of [{', '.join(self.buy_handles or [])}], "
                    f"get {self.apply_qty} of [{scope}] {v}")
        v = f"{self.value}%" if self.method == "percentage" else f"₹{self.value}"
        tgt = {"items": f"on {scope}", "order": "on the order", "shipping_methods": "on shipping"}[self.target]
        cond = f" when items {min_text(self.min_item_subtotal, self.min_strict)}" if self.min_item_subtotal is not None else ""
        alloc = f" ({self.allocation}" + (f", max {self.max_quantity} units" if self.max_quantity else "") + ")"
        return f"{self.name}: {v} off {tgt}{cond}{alloc}"


def money(x) -> str:
    """₹ text for an exact amount: whole rupees without decimals, otherwise to the paisa (never a raw fraction)."""
    x = Fraction(x)
    if x.denominator == 1:
        return f"₹{int(x):,}"
    return f"₹{float(x):,.2f}" if (x * 100).denominator == 1 else f"₹{float(x):,.4f}"


def min_text(amount, strict: bool) -> str:
    return f"above {money(amount)}" if strict else f"{money(amount)} or more"


Cart = dict  # handle -> quantity (Medusa merges same-variant lines, so one line per product)


@dataclass
class Spec:
    """What the merchant intends and what the shopper was promised. Checked on every cart."""
    margin_floor_pct: Optional[Fraction] = Fraction(0)     # order margin must be >= this % of revenue
    no_below_cost_line: bool = False                       # strict: no product line below its cost (off: free gifts are normal)
    max_discount_pct: Optional[Fraction] = None            # banner promise: "up to X% off"
    min_spend_after_discount: bool = False                 # a min-spend offer requires paying >= the minimum
    whole_paise: bool = True                               # money on the checkout must be whole paise
    notes: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)          # brief lines the reader could not fully map (fail-safe)


@dataclass
class PricedCart:
    cart: Cart
    item_subtotal: Fraction
    discount_total: Fraction
    item_total: Fraction
    shipping_total: Fraction
    total: Fraction
    line_subtotal: dict
    line_discount: dict
    line_total: dict
    applied: dict            # promotion name -> discount amount
    cost: Fraction

    @property
    def margin(self) -> Fraction:
        return self.item_total - self.cost
