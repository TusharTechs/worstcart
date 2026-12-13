"""Worst-cart search.

1. Class collapse: products that are interchangeable for every promotion and check (same price, cost,
   discountability, and membership in every target/buy set) are searched as one class. Property-tested
   against product-level brute force (tests/test_classes.py).
2. Exhaustive: every cart (multiset of classes) with up to K items.
3. Deep: quantity scans and greedy descent from the worst small carts, up to `max_items` units, for
   losses that only appear in large carts (e.g. a fixed discount spread thin, or a buy-get repeated).

Verdicts are scoped: VIOLATION (with the exact cart), or NO VIOLATION within the stated bounds.
"""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field
from fractions import Fraction

from . import medusa_profile
from .invariants import Violation, check
from .model import Cart, Catalog, PricedCart, Promotion, Spec


def class_key(product, promos: list[Promotion]):
    member = []
    for p in promos:
        member.append(p.target_handles is None or product.handle in p.target_handles)
        member.append(bool(p.buy_handles) and product.handle in p.buy_handles)
    return (product.price, product.cost, product.discountable, tuple(member))


def classes(catalog: Catalog, promos: list[Promotion]) -> list[list[str]]:
    groups: dict = {}
    for prod in catalog.products:
        groups.setdefault(class_key(prod, promos), []).append(prod.handle)
    return list(groups.values())


def partitions(n: int, max_parts: int, max_part: int | None = None):
    """Integer partitions of n into at most max_parts parts (non-increasing)."""
    if max_part is None:
        max_part = n
    if n == 0:
        yield ()
        return
    if max_parts == 0:
        return
    for k in range(min(n, max_part), 0, -1):
        for rest in partitions(n - k, max_parts - 1, k):
            yield (k,) + rest


@dataclass
class Finding:
    kind: str
    side: str
    amount: Fraction
    message: str
    cart: Cart
    priced: PricedCart
    found_by: str
    evals_to_find: int
    measure: str = ""


@dataclass
class SearchResult:
    findings: dict = field(default_factory=dict)     # kind -> worst Finding (largest amount)
    smallest: dict = field(default_factory=dict)     # kind -> smallest violating cart (fewest items)
    evaluations: int = 0
    seconds: float = 0.0
    bounds: str = ""
    classes: int = 0

    @property
    def verdict(self) -> str:
        return "VIOLATION" if self.findings else "NO VIOLATION within bounds"


class Searcher:
    def __init__(self, catalog: Catalog, promos: list[Promotion], spec: Spec,
                 pricer=medusa_profile.price, budget: int | None = None):
        self.catalog, self.promos, self.spec, self.pricer = catalog, promos, spec, pricer
        self.groups = classes(catalog, promos)
        self.reps = [g[0] for g in self.groups]
        self.members = {g[0]: g for g in self.groups}
        self.res = SearchResult(classes=len(self.reps))
        self.budget = budget
        self._seen: set = set()

    def _out_of_budget(self) -> bool:
        return self.budget is not None and self.res.evaluations >= self.budget

    def splits(self, counts: dict):
        """Line splits: a class count can be spread over its interchangeable products, which Medusa keeps as
        separate lines (per-line caps such as max_quantity then apply per line)."""
        opts = []
        for rep, n in counts.items():
            mem = self.members[rep]
            if len(mem) == 1:
                opts.append([{rep: n}])
            else:
                opts.append([{mem[i]: k for i, k in enumerate(part)} for part in partitions(n, len(mem))])
        for choice in itertools.product(*opts):
            cart: Cart = {}
            for d in choice:
                cart.update(d)
            yield cart

    def evaluate(self, cart: Cart, phase: str) -> list[Violation]:
        key = tuple(sorted((h, q) for h, q in cart.items() if q > 0))
        if not key or key in self._seen or self._out_of_budget():
            return []
        self._seen.add(key)
        self.res.evaluations += 1
        pc = self.pricer(dict(key), self.promos, self.catalog)
        vs = check(pc, self.spec, self.promos, self.catalog)
        n_items = sum(q for _, q in key)
        for v in vs:
            sm = self.res.smallest.get(v.kind)
            if sm is None or n_items < sum(sm.cart.values()) or (
                    n_items == sum(sm.cart.values()) and v.amount > sm.amount):
                self.res.smallest[v.kind] = Finding(v.kind, v.side, v.amount, v.message, dict(key), pc, phase,
                                                    self.res.evaluations, v.measure)
            cur = self.res.findings.get(v.kind)
            if cur is None or v.amount > cur.amount:
                self.res.findings[v.kind] = Finding(v.kind, v.side, v.amount, v.message, dict(key), pc, phase,
                                                    self.res.evaluations, v.measure)
        return vs

    def score(self, cart: Cart, kind: str) -> Fraction:
        pc = self.pricer(cart, self.promos, self.catalog)
        for v in check(pc, self.spec, self.promos, self.catalog):
            if v.kind == kind:
                return v.amount
        # not violated: how close (negative = distance to violation) for margin
        if kind == "margin_floor" and self.spec.margin_floor_pct is not None:
            return -(pc.margin - self.spec.margin_floor_pct / 100 * pc.item_total)
        return Fraction(-10**9)

    def exhaustive(self, K: int):
        for n in range(1, K + 1):
            for combo in itertools.combinations_with_replacement(self.reps, n):
                if self._out_of_budget():
                    return
                counts: dict = {}
                for h in combo:
                    counts[h] = counts.get(h, 0) + 1
                for cart in self.splits(counts):
                    self.evaluate(cart, f"exhaustive ≤{K} items")

    def deep(self, max_items: int, seeds: int = 12, quick: bool = False):
        reps = self.reps
        # 1. single-class and pair quantity scans
        qs = [1, 2, 3, 5, 10, 20, 40, 60, 100] if quick else [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60,
                                                              80, 100, 150, 200]
        qs = [q for q in qs if q <= max_items]
        if quick:
            seeds = 3
        for h in reps:
            for q in qs:
                self.evaluate({h: q}, f"deep scan ≤{max_items}")
        for a, b in itertools.combinations(reps, 2):
            for qa in qs:
                for qb in qs:
                    if qa + qb <= max_items:
                        self.evaluate({a: qa, b: qb}, f"deep scan ≤{max_items}")
        # 2. greedy descent from the worst carts found so far, per violated kind (and margin even if not violated)
        kinds = set(self.res.findings) | {"margin_floor"}
        for kind in kinds:
            start = self.res.findings[kind].cart if kind in self.res.findings else {reps[0]: 1}
            cart = dict(start)
            best = self.score(cart, kind)
            for _ in range(seeds * 10):
                if self._out_of_budget():
                    return
                improved = False
                for h in reps:
                    for step in (1, 5, 20):
                        for sign in (1, -1):
                            c2 = dict(cart)
                            c2[h] = c2.get(h, 0) + sign * step
                            if c2[h] < 0 or sum(c2.values()) > max_items or sum(c2.values()) == 0:
                                continue
                            self.evaluate(c2, f"deep descent ≤{max_items}")
                            s2 = self.score(c2, kind)
                            if s2 > best:
                                cart, best, improved = c2, s2, True
                if not improved:
                    break


def search(catalog: Catalog, promos: list[Promotion], spec: Spec, K: int = 8, max_items: int = 200,
           pricer=medusa_profile.price, budget: int | None = None, quick: bool = False) -> SearchResult:
    t0 = time.time()
    s = Searcher(catalog, promos, spec, pricer, budget)
    s.exhaustive(K)
    s.deep(max_items, quick=quick)
    s.res.seconds = time.time() - t0
    s.res.bounds = f"every cart up to {K} items over {s.res.classes} product classes, plus deep search up to {max_items} items"
    return s.res
