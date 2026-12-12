"""Property test: searching over product classes finds exactly what product-level brute force finds."""
import itertools
import random
from fractions import Fraction as F

from worstcart import medusa_profile
from worstcart.fidelity import random_promos
from worstcart.invariants import check
from worstcart.model import Catalog, Product, Spec
from worstcart.search import Searcher


def random_catalog(rng):
    prods = []
    for i in range(rng.randint(4, 6)):
        price = F(rng.choice([149, 299, 499, 999]))
        prods.append(Product(f"p{i}", f"P{i}", price, price * F(rng.choice([40, 60, 75]), 100), "c",
                             discountable=rng.random() > 0.15))
    prods.append(Product("dup", "Dup", prods[0].price, prods[0].cost, "c", prods[0].discountable))  # interchangeable twin
    prods.append(Product("dup2", "Dup2", prods[0].price, prods[0].cost, "c", prods[0].discountable))
    return Catalog(prods)


def brute(catalog, promos, spec, K):
    worst = {}
    for n in range(1, K + 1):
        for combo in itertools.combinations_with_replacement(catalog.handles, n):
            cart = {}
            for h in combo:
                cart[h] = cart.get(h, 0) + 1
            pc = medusa_profile.price(cart, promos, catalog)
            for v in check(pc, spec, promos, catalog):
                worst[v.kind] = max(worst.get(v.kind, F(-1)), v.amount)
    return worst


def test_class_search_matches_brute_force():
    rng = random.Random(11)
    mismatches, checked = 0, 0
    for _ in range(120):
        cat = random_catalog(rng)
        promos = [p for p in random_promos(rng, cat)]
        spec = Spec(margin_floor_pct=F(rng.choice([0, 10, 20])), max_discount_pct=F(40), min_spend_after_discount=True)
        K = 5
        b = brute(cat, promos, spec, K)
        s = Searcher(cat, promos, spec)
        s.exhaustive(K)
        got = {k: f.amount for k, f in s.res.findings.items()}
        checked += 1
        if got != b:
            mismatches += 1
    assert checked == 120 and mismatches == 0
