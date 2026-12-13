"""Fix loop: propose whitelisted edits, re-prove each with the same search, rank by how much of the sale survives.

"Reach kept" = shopper discount on a fixed reference basket set under the fix, divided by the original sale's
discount on the same baskets. A fix is only offered if the search finds no merchant or shopper violation.
Engine-side findings (e.g. totals not rounded to paise) can't be fixed by changing promotions and are ignored here.
"""
from __future__ import annotations

import copy
import itertools
import os
from dataclasses import dataclass
from fractions import Fraction

from . import medusa_profile
from .model import Catalog, Promotion, Spec
from .search import search

FIXABLE_SIDES = {"merchant", "shopper"}


@dataclass
class Fix:
    steps: list[str]
    promos: list[Promotion]
    reach_kept: Fraction
    verified_bounds: str
    remaining: list[str]

    @property
    def ok(self) -> bool:
        return not self.remaining


def reference_baskets(catalog: Catalog, max_items: int = 3) -> list[dict]:
    out = []
    for n in range(1, max_items + 1):
        for combo in itertools.combinations_with_replacement(catalog.handles, n):
            c: dict = {}
            for h in combo:
                c[h] = c.get(h, 0) + 1
            out.append(c)
    return out


def generosity(promos: list[Promotion], catalog: Catalog, baskets: list[dict]) -> Fraction:
    return sum((medusa_profile.price(b, promos, catalog).discount_total for b in baskets), Fraction(0))


def fixable_kinds(promos, spec, catalog, K, max_items, quick=False) -> list[str]:
    r = search(catalog, promos, spec, K=K, max_items=max_items, quick=quick)
    return sorted(k for k, f in r.findings.items() if f.side in FIXABLE_SIDES)


def candidates(promos: list[Promotion], catalog: Catalog):
    for desc, q in _candidates(promos, catalog):
        if not any(x.medusa_problems() for x in q):
            yield desc, q


def _candidates(promos: list[Promotion], catalog: Catalog):
    for i, p in enumerate(promos):
        def edited(desc, **chg):
            q = copy.deepcopy(promos)
            for k, v in chg.items():
                setattr(q[i], k, v)
            return desc, q

        yield f"Remove {p.name}", promos[:i] + promos[i + 1:]
        for f in (Fraction(3, 4), Fraction(1, 2)):
            nv = (p.value * f).limit_denominator(100)
            if p.method == "percentage":
                nv = Fraction(int(nv))
            yield edited(f"Lower {p.name} from {p.value}{'%' if p.method == 'percentage' else ' ₹'} to "
                         f"{nv}{'%' if p.method == 'percentage' else ' ₹'}", value=nv)
        if p.type == "standard":
            for m in (499, 999, 1499, 1999, 2999):
                if p.min_item_subtotal is None or p.min_item_subtotal < m:
                    yield edited(f"Require ₹{m} cart minimum for {p.name}", min_item_subtotal=Fraction(m))
        if p.type == "buyget" or (p.target == "items" and p.allocation == "each"):
            for mq in (1, 2, 3):
                if p.max_quantity is None or p.max_quantity > mq:
                    yield edited(f"Cap {p.name} at {mq} unit(s) per order line", max_quantity=mq)
        tgt = p.target_handles if p.target_handles is not None else catalog.handles
        if p.target == "order":
            # Medusa can't limit an order promotion to products; a percentage becomes the same item-level promotion
            if p.method == "percentage":
                disc = [h for h in tgt if catalog[h].discountable]
                for h in disc:
                    rest = [x for x in disc if x != h]
                    if rest:
                        yield edited(f"Exclude {catalog[h].title} from {p.name} (as an item-level {p.value}% offer)",
                                     target="items", target_handles=rest, allocation="across", max_quantity=None)
        else:
            for h in tgt:
                rest = [x for x in tgt if x != h]
                if rest:
                    yield edited(f"Exclude {catalog[h].title} from {p.name}", target_handles=rest)
        if p.type == "buyget" and p.buy_min_qty < 4:
            yield edited(f"Raise {p.name} to buy {p.buy_min_qty + 1}", buy_min_qty=p.buy_min_qty + 1)


def propose(promos: list[Promotion], spec: Spec, catalog: Catalog, K: int = 4, max_items: int = 60,
            depth: int = 3, top: int = 3, final_K: int = 7, final_items: int = 150) -> list[Fix]:
    baskets = reference_baskets(catalog)
    base = generosity(promos, catalog, baskets) or Fraction(1)
    frontier = [([], promos)]
    done: list[Fix] = []
    seen = set()
    for _ in range(depth):
        scored = []
        for steps, cur in frontier:
            for desc, cand in candidates(cur, catalog):
                key = repr([(p.name, p.value, p.min_item_subtotal, p.max_quantity, p.target_handles, p.buy_min_qty)
                            for p in cand])
                if key in seen:
                    continue
                seen.add(key)
                rem = fixable_kinds(cand, spec, catalog, K, max_items, quick=True)
                reach = generosity(cand, catalog, baskets) / base
                scored.append((len(rem), -reach, steps + [desc], cand, rem, reach))
        scored.sort(key=lambda x: (x[0], x[1]))
        for n_rem, _, steps, cand, rem, reach in scored:
            if n_rem == 0:
                done.append(Fix(steps, cand, reach, f"screened: every cart ≤{K} items + quick deep ≤{max_items}", rem))
        if len(done) >= top:
            break
        frontier = [(s[2], s[3]) for s in scored if s[0] > 0][:4]
        if not frontier:
            break
    done.sort(key=lambda f: -f.reach_kept)
    final = []
    for f in done:
        rem = fixable_kinds(f.promos, spec, catalog, final_K, final_items)
        f.remaining, f.verified_bounds = rem, f"every cart ≤{final_K} items + deep search ≤{final_items} items"
        if not rem:
            final.append(f)
        if len(final) >= top:
            break
    return final


def explain(fixes: list[Fix], problems: list[str]) -> tuple[str, str]:
    """Claude explains the trade-off to the merchant (no costs sent). Falls back to a template."""
    facts = "\n".join(f"{i + 1}. {' + '.join(f.steps)} — keeps {float(f.reach_kept) * 100:.0f}% of the sale's "
                      f"discount on all baskets of up to 3 items; re-checked: {f.verified_bounds}" for i, f in enumerate(fixes))
    if fixes and (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        try:
            import anthropic
            client = anthropic.Anthropic()
            r = client.messages.create(
                model=os.environ.get("WORSTCART_MODEL", "claude-opus-5-5"), max_tokens=2000,
                output_config={"effort": "low"},
                system="You advise an Indian D2C merchant. Be concrete and brief (under 90 words). Recommend one "
                       "option and say what the shopper loses with it. Only use the facts given.",
                messages=[{"role": "user", "content": f"Problems found: {', '.join(problems)}\nVerified fixes:\n{facts}"}])
            text = next((b.text for b in r.content if b.type == "text"), "")
            if text and r.stop_reason != "refusal":
                return text, "claude"
        except Exception:
            pass
    if not fixes:
        return "No single safe edit found within the search depth; consider removing a promotion.", "template"
    f = fixes[0]
    return (f"Option 1 ({' + '.join(f.steps)}). It keeps {float(f.reach_kept) * 100:.0f}% of the shopper discount on "
            f"all baskets of up to 3 items and passes the full check ({f.verified_bounds})."), "template"
