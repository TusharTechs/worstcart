"""Sale brief -> promotions + spec.

AI path: an LLM (Claude via the Anthropic API, or an OpenAI model) reads the messy brief (banner copy, T&Cs, discount list) and returns a schema-validated
structure. Fallback path: a deterministic pattern reader for common phrasings, used when no API key is
configured or the model call fails. Either way the merchant reviews the result before anything is checked,
and unit costs are never sent to the model.
"""
from __future__ import annotations

import os
import re
from fractions import Fraction
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .codec import min_is_strict
from .model import Catalog, Promotion, Spec

MODEL = os.environ.get("WORSTCART_MODEL", "claude-opus-5-5")
OPENAI_MODEL = os.environ.get("WORSTCART_OPENAI_MODEL", "gpt-5.5")   # scored in study/reader_eval


class PromoOut(BaseModel):
    name: str = Field(description="Short code-like name, e.g. SITEWIDE10")
    type: Literal["standard", "buyget"]
    target: Literal["items", "order"]
    method: Literal["percentage", "fixed"]
    value: float = Field(description="Percent (e.g. 20) or rupees for fixed")
    allocation: Literal["each", "across"]
    max_quantity: Optional[int] = Field(None, description="Units per line that get the discount (each allocation / buy-get)")
    target_products: Optional[list[str]] = Field(None, description="Product handles the discount applies to; null = all")
    min_item_subtotal: Optional[float] = Field(None, description="Minimum cart item subtotal in rupees, if any")
    buy_products: Optional[list[str]] = None
    buy_min_qty: int = 0
    apply_qty: int = 0
    source_text: str = Field(description="The words in the brief this promotion comes from")


class SpecOut(BaseModel):
    margin_floor_pct: Optional[float] = Field(None, description="Minimum order margin % if the brief states one")
    max_discount_pct: Optional[float] = Field(None, description="A stated ceiling on the discount: 'up to X% off', 'max X%', 'never more than X%'. Leave empty for a plain 'X% off' or 'flat X% off', which states a discount, not a ceiling")
    min_spend_after_discount: bool = Field(False, description="True if a minimum-spend offer is promised on the amount actually paid")
    promises: list[str] = Field(default_factory=list, description="Shopper-facing promises quoted from the banner")
    assumptions: list[str] = Field(default_factory=list, description="Anything ambiguous you had to assume")
    unread: list[str] = Field(default_factory=list, description="Phrases with an offer, number or limit you could not map exactly; empty only if every offer in the brief is represented")


class CompiledSale(BaseModel):
    promotions: list[PromoOut]
    spec: SpecOut


SYSTEM = """You turn an Indian e-commerce merchant's sale brief into exact Medusa v2 promotions and the
promises the shopper was given. Only use product handles from the catalog provided. Use rupees.
"Free" in buy X get Y means a 100% percentage discount. Item discounts on specific products use target
"items"; discounts on the whole order use target "order" with allocation "across". If the brief is
ambiguous, choose the most literal reading and record the assumption. Never invent promotions."""


def catalog_for_prompt(catalog: Catalog) -> str:
    # Titles, handles, prices and collections only: unit costs stay private.
    return "\n".join(f"- {p.handle}: {p.title}, ₹{p.price}, collection {p.collection}"
                     + ("" if p.discountable else ", NOT discountable") for p in catalog.products)


def to_model(cs: CompiledSale, catalog: Catalog) -> tuple[list[Promotion], Spec]:
    valid = set(catalog.handles)

    def hs(xs):
        return None if xs is None else [h for h in xs if h in valid]

    promos = []
    for p in cs.promotions:
        promos.append(Promotion(
            name=re.sub(r"[^A-Za-z0-9]", "", p.name)[:24] or f"P{len(promos)}", type=p.type, target=p.target,
            method=p.method, value=Fraction(str(p.value)), allocation=p.allocation if p.target == "items" else "across",
            max_quantity=p.max_quantity, target_handles=hs(p.target_products),
            min_item_subtotal=Fraction(str(p.min_item_subtotal)) if p.min_item_subtotal else None,
            buy_handles=hs(p.buy_products), buy_min_qty=p.buy_min_qty, apply_qty=p.apply_qty,
            promise=p.source_text))
        if p.type == "buyget" and promos[-1].max_quantity is None:
            promos[-1].max_quantity = p.apply_qty
        if p.type == "standard" and p.target == "items" and p.allocation == "each" and p.max_quantity is None:
            promos[-1].max_quantity = 10
    for p in promos:   # the offer's own words decide the comparator, whichever reader produced it
        if p.min_item_subtotal is not None:
            p.min_strict = min_is_strict(p.promise or "")
    s = cs.spec
    if not s.min_spend_after_discount and any(p.min_item_subtotal for p in promos):
        s.min_spend_after_discount = True
        s.assumptions.append("A 'minimum order' means what the shopper actually pays after discounts")
    spec = Spec(margin_floor_pct=Fraction(str(s.margin_floor_pct)) if s.margin_floor_pct is not None else Fraction(0),
                max_discount_pct=Fraction(str(s.max_discount_pct)) if s.max_discount_pct is not None else None,
                min_spend_after_discount=s.min_spend_after_discount,
                notes=s.promises + [f"Assumed: {a}" for a in s.assumptions], unread=list(s.unread))
    return promos, spec


def compile_with_claude(brief: str, catalog: Catalog) -> CompiledSale:
    import anthropic
    client = anthropic.Anthropic()
    resp = client.messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": f"Catalog:\n{catalog_for_prompt(catalog)}\n\nSale brief:\n{brief}"}],
        output_format=CompiledSale,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError(f"model returned no usable output (stop_reason={resp.stop_reason})")
    return resp.parsed_output


def compile_with_openai(brief: str, catalog: Catalog) -> CompiledSale:
    from openai import OpenAI
    if not OPENAI_MODEL:
        raise RuntimeError("set WORSTCART_OPENAI_MODEL")
    resp = OpenAI().responses.parse(
        model=OPENAI_MODEL,
        instructions=SYSTEM,
        input=f"Catalog:\n{catalog_for_prompt(catalog)}\n\nSale brief:\n{brief}",
        text_format=CompiledSale,
    )
    if resp.output_parsed is None:
        raise RuntimeError("model returned no usable output")
    return resp.output_parsed


def ai_reader() -> str | None:
    """Which AI reader to use: WORSTCART_READER (claude | openai | rules), else whichever key is configured."""
    pick = os.environ.get("WORSTCART_READER", "").lower()
    if pick in ("claude", "openai", "rules"):
        return None if pick == "rules" else pick
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return "claude"
    if os.environ.get("OPENAI_API_KEY") and OPENAI_MODEL:
        return "openai"
    return None


# ---------------- deterministic fallback ----------------
_NUM = r"(\d+(?:\.\d+)?)"


def _match_products(text: str, catalog: Catalog) -> Optional[list[str]]:
    t = text.lower()
    hits = []
    for p in catalog.products:
        words = [w.rstrip("s") for w in re.split(r"[\s()\-]+", p.title.lower()) if len(w) > 2 and not w.isdigit()]
        words = [w for w in words if w not in ("pack", "classic")]
        if p.handle in t or any(re.search(r"\b" + re.escape(w), t) for w in words):
            hits.append(p.handle)
    for col in {p.collection for p in catalog.products}:
        if col in t:
            hits += [h for h in catalog.in_collections([col]) if h not in hits]
    return hits or None


_ATOMS = [r"\d+(?:\.\d+)?\s*%", r"(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d+)?", r"\d[\d,]*\s*(?:rs|inr|rupees)\b",
           r"\bbuy\b", r"\bfree\b",
           r"\b(?:max(?:imum)?|at most|up to|limit(?:ed)? to)\s+(?:of\s+)?\d+\s*(?!%|\d)(?:units?|pcs|pieces|items|packs?|pairs?|[a-z]+)"]
_CAUTION = re.compile(r"\b(?:never|max(?:imum)?|at most|(?:not |no )?more than|ever|up to|except|excluding|else|other than|but not)\b")
# Wording the pattern reader cannot be trusted with: store-wide scope, "every"/"har" quantities, combos.
_STOREWIDE = re.compile(r"\b(?:store|sitewide|site-wide|everything|sab kuch|sabhi|sab pe|all products|entire|poore|pure|whole)\b")
_EVERY = re.compile(r"\b(?:every|each|per|har|jitne|any|all)\b")
_COMBO = re.compile(r"\b(?:combo|with|lo|pao|paao|along with|when you buy|on purchase of)\b")


def _atoms(line: str) -> int:
    low = line.lower()
    return sum(len(re.findall(a, low)) for a in _ATOMS)


def compile_with_rules(brief: str, catalog: Catalog) -> CompiledSale:
    """Pattern reader. Fails safe: any line whose offers, amounts or limits are not all used by the reading is
    reported in spec.unread, and WorstCart then refuses to call the sale safe until a person checks it."""
    promos: list[PromoOut] = []
    spec = SpecOut(assumptions=["Read with the built-in pattern reader (no AI key configured)"])
    def one(line: str, low: str) -> None:
        m = re.search(r"up to " + _NUM + r"\s*% off", low) or re.search(r"never more than " + _NUM + r"\s*%", low)
        if m:
            spec.max_discount_pct = float(m.group(1))
            spec.promises.append(line)
            return
        m = re.search(r"margin (?:floor|of at least|≥|>=)\s*" + _NUM + r"\s*%", low)
        if m:
            spec.margin_floor_pct = float(m.group(1))
            return
        mins = re.search(r"(?:above|over|on orders of|min(?:imum)?(?: spend)?(?: of)?)\s*(?:rs\.?|inr|₹)?\s*" + _NUM, low)
        minv = float(mins.group(1)) if mins else None
        if minv is not None and re.search(r"(?:pay|paid|after discount)", low):
            spec.min_spend_after_discount = True
        m = re.search(r"buy\s*(\d+)(.*?)get\s*(\d+)(.*?)(free|" + _NUM + r"\s*% off)", low)
        if m:
            buy_p = _match_products(m.group(2), catalog)
            get_p = _match_products(m.group(4), catalog) or buy_p
            if buy_p is None and get_p is None:  # "buy 3 get 1 free on sneakers"
                buy_p = get_p = _match_products(line[m.end():], catalog)
            val = 100.0 if m.group(5) == "free" else float(m.group(6))
            promos.append(PromoOut(name=f"B{m.group(1)}G{m.group(3)}", type="buyget", target="items", method="percentage",
                                   value=val, allocation="each", max_quantity=int(m.group(3)), target_products=get_p,
                                   buy_products=buy_p or catalog.handles, buy_min_qty=int(m.group(1)),
                                   apply_qty=int(m.group(3)), source_text=line))
            return
        m = re.search(_NUM + r"\s*% off", low)
        if m:
            prods = None if re.search(r"everything|sitewide|site-wide|entire|whole|all products|your order|cart", low) \
                else _match_products(line, catalog)
            promos.append(PromoOut(name=f"PCT{int(float(m.group(1)))}{len(promos)}", type="standard",
                                   target="order" if prods is None else "items", method="percentage",
                                   value=float(m.group(1)), allocation="across" if prods is None else "each",
                                   max_quantity=None if prods is None else 10, target_products=prods,
                                   min_item_subtotal=minv, source_text=line))
            return
        m = re.search(r"(?:rs\.?|inr|₹)\s*" + _NUM + r"\s*off", low) or re.search(_NUM + r"\s*(?:rs|inr|rupees)\s*off", low)
        if m:
            prods = None if re.search(r"order|cart|everything|sitewide", low) else _match_products(line, catalog)
            promos.append(PromoOut(name=f"FLAT{int(float(m.group(1)))}", type="standard",
                                   target="order" if prods is None else "items", method="fixed", value=float(m.group(1)),
                                   allocation="across" if prods is None else "each",
                                   max_quantity=None if prods is None else 1, target_products=prods,
                                   min_item_subtotal=minv, source_text=line))


    for raw in re.split(r"[\n;•]+|(?<=[.!])\s+", brief):
        line = raw.strip()
        low = line.lower().replace(",", "")
        if not line:
            continue
        n0, max0, margin0 = len(promos), spec.max_discount_pct, spec.margin_floor_pct
        one(line, low)
        made = promos[n0:]
        used = (spec.max_discount_pct != max0) + (spec.margin_floor_pct != margin0)
        for p in made:
            used += 2 if p.type == "buyget" else 1 + (p.min_item_subtotal is not None)
        allowed = {q.handle for q in catalog.products if q.discountable}
        ambiguous = bool(made) and bool(
            _CAUTION.search(low)
            or any(p.method == "fixed" and p.target == "items" and p.max_quantity == 1 and _EVERY.search(low) for p in made)
            or (_STOREWIDE.search(low) and any(p.target == "items" and not allowed <= set(p.target_products or []) for p in made))
            or (_COMBO.search(low) and any(p.type != "buyget" and len(p.target_products or []) >= 2 for p in made))
            or len({(p.method, p.value) for p in made}) < len(made))
        if _atoms(line) > used or ambiguous:
            spec.unread.append(line)
    return CompiledSale(promotions=promos, spec=spec)


_AI_CACHE: dict[tuple, tuple["CompiledSale", str]] = {}


def compile_brief(brief: str, catalog: Catalog, use_ai: bool | None = None) -> tuple[list[Promotion], Spec, str]:
    """Returns (promotions, spec, engine) where engine says which reader produced them."""
    which = ai_reader() if use_ai is None else ("claude" if use_ai is True else (use_ai or None))
    if which:
        try:
            key = (which, brief.strip(), tuple(catalog.handles))
            if key in _AI_CACHE:                       # same brief, same reader: reuse the reading (deep copy)
                cs, label = _AI_CACHE[key]
                cs = cs.model_copy(deep=True)
            else:
                if which == "openai":
                    cs, label = compile_with_openai(brief, catalog), f"openai ({OPENAI_MODEL})"
                else:
                    cs, label = compile_with_claude(brief, catalog), f"claude ({MODEL})"
                if len(_AI_CACHE) > 256:
                    _AI_CACHE.clear()
                _AI_CACHE[key] = (cs.model_copy(deep=True), label)
            promos, spec = to_model(cs, catalog)
            # Fail safe, deterministically: keep only flagged lines that carry an offer term (%, ₹, buy, free, max N);
            # dates and T&C boilerplate are not pricing. A promotion Medusa cannot express is always flagged.
            spec.unread = [u for u in spec.unread if _atoms(u)]
            # An order-level discount "on" every discountable product is simply store-wide: same price on every cart.
            allowed = {p.handle for p in catalog.products if p.discountable}
            for p in promos:
                if p.target == "order" and p.target_handles and allowed <= set(p.target_handles):
                    p.target_handles = None
            spec.unread += [f"{p.name}: {m}" for p in promos for m in p.medusa_problems()]
            return promos, spec, label
        except Exception as e:  # fall back, but say so
            cs = compile_with_rules(brief, catalog)
            cs.spec.assumptions.append(f"AI reader unavailable ({type(e).__name__}); used pattern reader")
            promos, spec = to_model(cs, catalog)
            return promos, spec, "pattern reader (AI fallback)"
    cs = compile_with_rules(brief, catalog)
    promos, spec = to_model(cs, catalog)
    return promos, spec, "pattern reader"
