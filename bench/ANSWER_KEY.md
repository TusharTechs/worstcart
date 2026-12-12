# Answer key: does WorstCart find real Medusa promotion bugs?

**Method (blind run, then manual mapping).** `bench/answer_key.py` creates 40 random sales (seed 7) on a real
Medusa store and checks out 12 random carts per sale (480 carts per release). Every cart is priced by Medusa and
by WorstCart's model of current Medusa, and every engine result goes through sanity checks: negative lines,
discount on a non-discountable product, totals that aren't whole paise, and a total that changes when the cart is
re-saved with no change. The script knows nothing about GitHub issues. We ran it on two real releases, then
mapped each failure signature to public Medusa issues and fix commits by hand.

**Caveat, stated plainly.** We wrote the sanity checks knowing these *classes* of bug exist (for example, the
no-op re-save check exists because minimum-spend bugs are common). The sales and carts were random; the checks were not.

| Behaviour found (signature) | 2.22.0 (Oct 21) | 2.23.2 (Dec 3) | Public record | Status |
|---|---|---|---|---|
| Buy-get picks targets by line subtotal, not unit price (`MODEL_DIFF_BUYGET_*`) | 3 carts | 0 | issue #17272, fix PR #17444 (Oct 23) | fixed — rediscovered |
| Buy-get discounts a non-discountable product (`ENGINE_DISCOUNTS_NONDISCOUNTABLE`) | 2 carts | 0 | issue #17325, fix PR #17443 (Nov 10) | fixed — rediscovered |
| Two buy-gets reuse the same units (`MODEL_DIFF_OTHER`) | 1 cart | 0 | fix PR #17134 (Nov 10, internal ticket, no public issue) | fixed — rediscovered |
| `item_total` minimum removes itself on the next cart update (`ENGINE_TOTAL_CHANGES_ON_NOOP_UPDATE`) | 3 carts | 3 carts | issue #17359 | **open — live in current release** |
| Totals not rounded to the currency's smallest unit (`ENGINE_TOTAL_NOT_WHOLE_PAISE`) | 65 carts | 64 carts | issue #17630 | **open — live in current release** |
| Buy-get pushes a line below zero after an earlier promotion | 0 | 0 | issue #17606 | open — **not found** |

**Explaining 2.22.0 exactly.** WorstCart's model has three switches for the old behaviours above
(`LEGACY` in `worstcart/medusa_profile.py`). With them on, the model matches 2.22.0 on **480/480** carts; with
them off it matches 2.23.2 on **480/480**. Each switch alone closes only its own disagreements, so each
behaviour is separately confirmed.

**Reproduce.**
```
python bench/answer_key.py v2.23.2 http://localhost:9000 medusa/.worstcart-store.json 40 12 7
python bench/answer_key.py v2.22.0 http://localhost:9001 bench/medusa-2.22.0/.worstcart-store.json 40 12 7
```
Raw rows: `results/answer-key-v2.22.0.json`, `results/answer-key-v2.23.2.json`. No upstream issue has been filed.
