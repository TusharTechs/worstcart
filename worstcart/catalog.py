"""SYNTHETIC demo catalog (made-up products, prices and costs). Must match medusa/src/scripts/seed-worstcart.ts."""
from fractions import Fraction as F

from .model import Catalog, Product

SYNTHETIC_CATALOG = Catalog([
    Product("classic-tee", "Classic Tee", F(499), F(210), "apparel"),
    Product("sport-socks-3", "Sport Socks (3-pack)", F(299), F(95), "accessories"),
    Product("zip-hoodie", "Zip Hoodie", F(1999), F(900), "apparel"),
    Product("runner-sneakers", "Runner Sneakers", F(3499), F(1800), "footwear"),
    Product("canvas-cap", "Canvas Cap", F(399), F(150), "accessories"),
    Product("tote-bag", "Tote Bag", F(149), F(110), "accessories"),
    Product("gift-wrap", "Gift Wrap", F(49), F(45), "accessories", discountable=False),
])
