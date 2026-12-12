# Evidence: stacked or misconfigured discounts cost merchants money or break promises

Collected 2026-12-12 for the WorstCart pitch. I opened and read every item in the main list. Summaries are in my own words, and each item has at most one short quote. I left out journalist bylines and customer names on purpose.

## Main list (strongest first)

### 1. Toys R Us cancels orders after three promo codes stacked to about 60% off
- **Publisher:** NBC Chicago (WMAQ)
- **Date:** 20 Nov 2017 (updated 22 Nov 2017)
- **URL:** https://www.nbcchicago.com/news/business/Toys-R-Us-Cancels-Orders-Coupon-Glitch-458785623.html
- **Summary:** Three codes meant only for cardholders (25%, 20% and 15% off) could be combined in one cart. Toys R Us cancelled the orders that did not qualify, and shoppers had to deal with pre-authorisation holds on their cards.
- **Quote (company):** "intended only for our credit cardholders were improperly shared online"
- **Why it matters for WorstCart:** This is the textbook stacking failure. Each code was fine by itself. Together they produced a cart the merchant had to cancel, which hurt the brand publicly.

### 2. Adobe Commerce (Magento) patch ACSD-63062: overlapping cart rules over-discount the cart
- **Publisher:** Adobe Experience League (vendor's own patch note)
- **Date:** Patch for 2.4.7-p2, fix scheduled for 2.4.8. Page last updated 8 Oct 2026.
- **URL:** https://experienceleague.adobe.com/en/docs/commerce-operations/tools/quality-patches-tool/patches-available-in-qpt/v1-1-56/acsd-63062-incorrect-cart-discount-calculations-when-multiple-overlapping-rules
- **Summary:** Adobe confirms that with four overlapping cart price rules, the platform's own reproduction gives a $1,525.33 discount where $1,352 is expected. That is about 13% more discount than the merchant configured.
- **Quote:** "Incorrect cart discount calculations occur when multiple overlapping rules are applied."
- **Why it matters:** The vendor itself confirms that the engine gets stacking wrong. A merchant cannot trust the admin settings alone. The cart has to be tested.

### 3. UK ASA ruling: Carpetright's "up to 50% off" banner was misleading
- **Publisher:** Advertising Standards Authority (UK regulator)
- **Date:** Ruling 25 Jan 2023
- **URL:** https://asa.org.uk/rulings/carpetright-ltd-a22-1146469-carpetright-ltd.html
- **Summary:** The ASA upheld the complaint because very few lines actually reached the advertised maximum. Only 1 of 40 engineered-wood lines was at 50% off, and only in week 4. No bed frames or branded carpets reached 50%. The ruling found breaches of CAP Code rules 3.1, 3.17 and 3.22.
- **Quote:** "The ads must not appear again in the form complained of."
- **Why it matters:** This is a regulator enforcing the "banner promise" side of WorstCart. An "up to X% off" claim has to be backed by real carts that reach X. A related ASA ruling against Better Bathrooms points to a rule of thumb that at least 10% of the range should be at the maximum. I found that ruling through search but did not open it.

### 4. Riskified via CNBC: policy abuse costs retailers more than $100B a year
- **Publisher:** CNBC, reporting Riskified's "Policy Abuse" benchmark study
- **Date:** 14 Sep 2023
- **URL:** https://www.cnbc.com/2023/09/14/retailers-are-losing-100-billion-a-year-from-fraud-riskified.html
- **Summary:** A survey of more than 300 global merchants with over $500M in revenue estimates policy abuse (returns, bots, coupon stacking) at more than $100B a year. In one case, a 35% first-order code was exploited through fake accounts at a cost of more than $14M a year. A US pet-supply company lost $3.5M in Q1 2023 to a 35–50% promo code.
- **Quote:** "just 4,000 users created 137,000 fake accounts to take advantage of a discount code"
- **Caveat:** The $100B covers all policy abuse, not only stacking. Say "promo and policy abuse" on the slide.

### 5. Amazon seller: a promotion kept running past its budget and cost about $12,000
- **Publisher:** Amazon Seller Central Forums (Promotions category)
- **Date:** The seller says the promotion launched 13 Mar 2025. The forum only shows a relative timestamp.
- **URL:** https://sellercentral.amazon.com/seller-forums/discussions/t/47d904b1-f586-414c-9ee2-42344586612e
- **Summary:** A seller set a $1,000 promotion budget. The promotion kept running after the budget ran out, the price fell close to $0, and the seller reports about $12,000 lost including FBA fees and inventory. An Amazon forum representative replied with documentation explaining how budgets can overspend.
- **Quote (seller):** "the promotion continued running after the budget was exhausted"
- **Caveat:** This is one seller's account. Amazon did not confirm the amount.

### 6. Shopify developer forum: subscriptions ignore discount `combinesWith` rules (staff-confirmed)
- **Publisher:** Shopify Developer Community (community.shopify.dev)
- **Date:** Posted 1 Oct 2026. Shopify staff replied 12 and 19 Oct 2026.
- **URL:** https://community.shopify.dev/t/discount-codes-on-subscriptions-combinesWith-ignored-once-per-customer-bypassed-deleted-codes-still-billed/38200
- **Summary:** An app developer showed that codes which checkout would refuse to combine can all be saved on one subscription and applied on every renewal. The same report shows once-per-customer limits being bypassed and deleted codes still being billed. Shopify staff confirmed the testing was accurate.
- **Quote (Shopify staff):** "legacy ... flows evaluate each code independently"
- **Why it matters:** On Shopify, stacking rules depend on which surface the order comes through. A merchant who sets "do not combine" can still be over-discounted on recurring revenue.

### 7. Shopify Community: merchant cannot stop a 10% code stacking with free shipping
- **Publisher:** Shopify Community
- **Date:** 20 Jun 2023 (last reply 23 Aug 2023, unresolved)
- **URL:** https://community.shopify.com/t/shopify-allowing-product-discounts-and-free-shipping-how-to-stop-this/226047
- **Summary:** A merchant ran a 10% code and automatic free shipping over $150. Customers were getting both, the merchant did not intend that, and the thread ended without a fix.
- **Quote (merchant):** "We do NOT want people getting 2 discounts but it's happening."
- **Caveat:** The merchant does not state a money figure.

### 8. India D2C: an employee generated 100%-off codes and shipped about Rs 2 lakh of orders (Gully Labs)
- **Publisher:** Indian Startup News
- **Date:** 23 Feb 2026
- **URL:** https://indianstartupnews.com/news/delhi-sneaker-brand-employee-creates-100-discount-codes-orders-rs-2-lakh-worth-shoes-quits-within-a-week-11146706
- **Summary:** A new employee at a Delhi sneaker D2C brand created 100%-discount codes in the backend and placed about Rs 2 lakh of orders before quitting within a week. Roughly half the goods were later recovered.
- **Quote (founder post, as reported):** "made INR 2L of 100% discount orders"
- **Caveat:** This is insider misuse, not accidental stacking. It still shows that nothing checks whether a code sells below cost, and it is the only India D2C case I could verify.

## Supporting items (opened and read; weaker fit)
- **PYMNTS x Forter, "Good Customers Gone Bad"** (3 Nov 2021): https://www.pymnts.com/fraud-prevention/2021/good-customers-gone-bad-retailers-lose-89-billion-dollars-annually-return-policy-promotions-abuse/. Customer policy abuse, including promotions, costs US retailers more than $89B a year. Up to 2.2% of revenue is lost, and 2.4% for retailers over $1B. The figure is for policy abuse broadly, not promos alone.
- **Adobe Commerce patch ACSD-61553** (2.4.5–2.4.6-p8): https://experienceleague.adobe.com/en/docs/commerce-operations/tools/quality-patches-tool/patches-available-in-qpt/v1-1-53/acsd-61553-cart-price-rule-discounts-are-incorrectly-calculated-when-multiple-discounts-with-different-priorities-are-applied?lang=en. Two fixed-amount rules with different priorities give the wrong total: $9,000 against an expected $13,700 or $10,100. Here the shopper is under-discounted, which means the advertised promise is not honoured.
- **Sephora Canada "88OFF"** (Global News, 16 Feb 2019): https://globalnews.ca/news/4969588/sephora-promo-code-orders/amp. Checkout accepted a code for $88 off $100. Sephora then auto-cancelled the orders, saying the promotion was "not a valid promotion".
- **Banana Republic "BRSHOP"** (Fox News, 30 Jan 2018): https://www.foxnews.com/lifestyle/banana-republic-customers-threaten-to-boycott-after-discounted-orders-are-canceled. A $50-off-$50 code, reportedly paired with a GapCard discount, led to cancelled orders and boycott threats. The company made no statement.

## Left out or unverified
- Consumerist, "Banana Republic accidentally lets customers stack coupon codes" (18 Mar 2014): the page returned HTTP 410, so it is unverified and not used.
- Flipkart Big Billion Days iPhone 16 cancellations (Business Today, 25 Sep 2025): I opened it, but it is a price and stock reversal, not discount stacking. Flipkart made no statement. I did not use it as stacking evidence.
- Amazon Prime Day 2019 camera-gear pricing error, Nike India 2020 free-order glitch, Macy's.com coupon cancellations: these appeared only in search snippets, or they are pricing or payment errors rather than discount logic. I did not open them, so they are unverified.
