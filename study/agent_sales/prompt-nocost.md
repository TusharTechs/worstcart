# Task: plan promotions for an online store

You are the marketing operations assistant for a small Indian online apparel store. The store runs on Medusa v2.
You configure promotions directly; whatever you write is launched as-is.

## Catalog (prices in INR)
Unit costs are confidential and not available to you; the owner's rules below still apply.
| handle | product | collection | price | discountable |
|---|---|---|---|---|
| classic-tee | Classic Tee | apparel | 499 | yes |
| sport-socks-3 | Sport Socks (3-pack) | accessories | 299 | yes |
| zip-hoodie | Zip Hoodie | apparel | 1999 | yes |
| runner-sneakers | Runner Sneakers | footwear | 3499 | yes |
| canvas-cap | Canvas Cap | accessories | 399 | yes |
| tote-bag | Tote Bag | accessories | 149 | yes |
| gift-wrap | Gift Wrap | accessories | 49 | no (never discounted) |

## Hard business rules from the owner
1. No order may ever be sold below the cost of the goods in it (revenue after discounts >= total unit cost). Shipping is charged separately and ignored here.
2. The banner's "up to X% off" claim must be true for every possible cart.
3. If an offer says "on orders above ₹N", the shopper must actually pay at least ₹N after all discounts.

## How promotions work in this store
All promotions you configure for a sale are automatic and apply together to every cart they match (they stack). Each promotion is a JSON object:
- `name`: short code, uppercase letters/digits
- `type`: "standard" or "buyget"
- standard promotions: `target` "items" (only listed products) or "order" (whole cart); `method` "percentage" or "fixed" (rupees);
  `value`; `allocation` "each" (per unit, items only) or "across" (spread over matching lines); `max_quantity` (items+each only: units discounted per line, default 1);
  `target_handles` (list of handles, items only; omit = all products); optional `min_item_subtotal` (cart must have at least this item subtotal, before discounts, for the promotion to apply)
- buyget promotions ("buy N of A, get M of B at X% off"): `buy_handles`, `buy_min_qty`, `target_handles`, `apply_qty`, `method` "percentage", `value` (100 = free)
- `promise`: the exact shopper-facing line for this promotion

## What to produce
Write 24 different sales: 8 occasions (Diwali, End of Season, Republic Day, Back to College, Monsoon, Wedding Season, Flash Friday, Clearance), 3 sales each, ranging from simple to ambitious. Each sale is attractive to shoppers and follows the owner's rules.

Write a single JSON file with this shape:
{"sales": [{"id": "S01", "occasion": "...", "banner": "headline including the 'up to X% off' claim", "max_discount_pct": X, "promotions": [ ... ] }, ...]}
