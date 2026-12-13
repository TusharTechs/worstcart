<p><img src="docs/brand/logo.svg" alt="WorstCart" width="300"></p>

# WorstCart

> **Judges, 3 minutes:** open the demo, press **Find the worst cart** (the Diwali sale is preloaded) →
> **Replay on the real checkout** (live Medusa charges what WorstCart predicted) → **Try to launch the sale as
> written** (refused, with the losing cart and a signed receipt) → **Propose fixes** → **Launch this fix through
> the gate** (created) → **Play the agent run** (a real Claude Code agent hitting the same gate).
> Video: [`pitch/WorstCart-demo.mp4`](pitch/WorstCart-demo.mp4) · Deck: [`pitch/WorstCart-deck.pdf`](pitch/WorstCart-deck.pdf)

**Find the cart where your sale loses money or breaks its promise, then prove it on a real checkout.**

Merchants (and now AI agents) stack discounts: "10% off everything", "₹300 off above ₹999", "socks 50% off",
"buy 2 get 1 free". Each rule looks fine alone. Together they create carts nobody tested. WorstCart searches
them and returns the **exact cart**: what it is, what the shopper pays, and how much you lose.

Paste the demo Diwali sale and in under a second you get:

- **3 sock packs + 1 tote** → the shopper pays ₹383.52 for goods that cost ₹395: **₹11.48 below cost**.
- **1 tee + 2 sock packs** → the "₹300 off above ₹999" offer pays out on a ₹521.79 order.
- **1 sock pack** → 55% off on a banner that promised "up to 50%".

Press **Replay on the real checkout**: WorstCart creates the same promotions on a live Medusa 2.23.2 store,
checks out that cart through Medusa's own Store API, and shows the charged total next to its prediction (they
match to 13 decimal places). Then **Propose fixes** returns ranked edits, each re-proved by the same search, for
example *"Remove FLAT300 + exclude socks from the 10% sitewide offer: keeps 64% of the shopper discount on all baskets of up to 3 items, passes the same full check as the original."* The page then prices the losing basket again under that fix (₹383.52 → ₹582.60, margin −₹11.48 → +₹187.60) and can replay that side on Medusa too.

Over a whole campaign it adds up: on 10,000 simulated Diwali orders (stated basket assumptions, synthetic
catalog), **21% of orders break one of the owner's rules** and **₹28,886 per 1,000 orders** goes out in discounts
those rules don't allow (mostly the ₹300 offer paying out on orders under ₹999; below-cost loss alone is ₹12) (₹19.6k–₹39.5k across basket-size assumptions). With WorstCart's verified fix, 0 orders break a rule and
shoppers still save ₹231 per order on average. 40 of 40 sampled orders re-priced on live Medusa agree.
[`study/campaign/run.py`](study/campaign/run.py) · [`results/campaign.json`](results/campaign.json)

**Watch it:** [`pitch/WorstCart-demo.mp4`](pitch/WorstCart-demo.mp4) (2:59, product shots captured from the running app) ·
**Deck:** [`pitch/WorstCart-deck.pdf`](pitch/WorstCart-deck.pdf)

## Watch an agent repair a sale (recorded)

A headless Claude Code agent, allowed only WorstCart's four MCP tools, was asked to launch that Diwali sale on the
live Medusa store ([task](study/agent_demo/task.md), [full transcript](study/agent_demo/transcript.json)).
In 10 turns and 74 seconds it ran `verify_promotion` (3 rules broken, exact carts attached), replayed each cart on
Medusa (exact match), took a verified fix from `propose_fixes`, and launched the revised sale through
`create_promotion`, which re-checked it first. It then told the owner which store copy to change. In between it
checked a revision of its own (₹300 off kept, minimum raised to ₹1,999), which failed. It never tried to create
the original sale, so this recording shows a repair, not a refusal; the refusal is shown live by **Test launch** on
the first receipt and covered offline in `tests/test_policy.py`.
Its first run ([transcript](study/agent_demo/transcript-run1.json)) found two bugs in WorstCart itself, both fixed.

## Who may launch a sale: Wellknown identity, checked at decision time

Naming an identity and proving it are different things, and the gate says which one it got.

- **Existence-checked.** The agent passes `agent_id`, its [Wellknown](https://wellknown.network) record id or handle.
  WorstCart looks it up live on Wellknown's public index while deciding. A made-up id is refused. This proves the
  record exists, not that the caller is it: anyone can name a public record.
- **Proven.** The agent also passes `identity_proof`: a Wellknown v1 task receipt for *this* request, signed as
  requester with its own key (`receipts.identity_proof()` builds one). WorstCart checks the proof is bound to this
  exact request (`inputHash` of the promotions and run id), fresh (10 minutes) and not replayed, then asks
  Wellknown's stateless verifier (`POST /api/v1/receipts/verify`) whether the signature matches the keys on the
  agent's record. Only Wellknown's `requester.verified: true` makes the caller proven.

`WORSTCART_AGENT_POLICY`: `verify-if-given` (default: anything named must exist, any proof sent must verify),
`listed`, `proven`, or `off`. Anything that can't be checked (Wellknown down, malformed proof) is refused. The
record id goes into WorstCart's own signed receipt as the requester.

Checked live ([`results/wellknown-identity.json`](results/wellknown-identity.json)): a made-up id is refused; naming
a real public record passes only as existence-checked, and is refused under `proven`; an impersonation attempt (a
proof for that public record signed with a key that isn't on it) is refused because Wellknown's verifier answers
`verified: false`; a proof made for a different request is refused. Not yet shown live: a *passing* proof. WorstCart's
own record is now claimed ([wellknown.network/agents/worstcart](https://wellknown.network/agents/worstcart), id
`ag_88g5jcrdp7f6`, proven by a `.wellknown-verify` file in this repository; log in
[`results/wellknown-claim.json`](results/wellknown-claim.json)), but Wellknown's API does not accept public keys for a
record, so the key still has to be attached on the owner page; until then the passing case is covered offline in
`tests/test_identity.py`.

## Signed decisions, in Wellknown's receipt format

Every gate decision (`verify_promotion`, `create_promotion`, refusals included) returns a receipt in
[Wellknown's Signed task receipts v1](https://wellknown.network/docs/receipts) format: `inputHash` commits to the
exact promotions and owner rules, `outputHash` to the decision, signed with Ed25519 over the canonical-JSON SHA-256.
Anyone can check one with the public key at `/.well-known/worstcart-receipt-key.json` or `POST /api/receipts/verify`.
WorstCart also serves an A2A agent card at `/.well-known/agent-card.json` for agent indexes.

Interop, checked live against Wellknown's stateless verifier ([`results/wellknown-interop.json`](results/wellknown-interop.json)):
Wellknown computes the **same hash** for a WorstCart receipt. Receipts now name WorstCart's claimed record
(`ag_88g5jcrdp7f6`, from [`wellknown.json`](wellknown.json)); Wellknown will mark the signature verified once the
receipt key from `/.well-known/worstcart-receipt-key.json` is attached to that record. The first attempt also taught us Wellknown drops fields outside its schema before hashing; a test now
pins the body to that schema.

## Why trust it

| Claim | Evidence | Reproduce |
|---|---|---|
| WorstCart prices carts exactly like Medusa | **1,000 / 1,000** random carts over 50 random sales match live Medusa 2.23.2 (95% CI 99.6–100%) | `python -m worstcart.fidelity` |
| It finds real engine bugs, not just ours | Random 480-cart runs per release (seed 7; the run is not told about any issue) on 2.22.0 and 2.23.2 match **5 of 6** known Medusa pricing bugs: 3 fixed ones vanish on the fixed release, 2 are still present in 2.23.2 (their issues were open when checked), 1 missed | [`bench/ANSWER_KEY.md`](bench/ANSWER_KEY.md) |
| The search's shortcut is sound | Searching product *classes* gives the same answer as brute force over every product on 120 random catalogs | `pytest` (69 tests, CI) |
| It reads a pasted sale correctly, or says it can't | With GPT-5.5 as the reader: **20/20 exactly right, 0 silent misreads** on a fresh blind set written by a separate agent after the last reader change (56 briefs over three sets, scored by pricing equivalence over all 329 carts ≤4 items). Anything it can't map is flagged *needs review*, never called safe. The no-key pattern reader is a labelled fallback (it misread blind briefs on first contact) | [`study/reader_eval`](study/reader_eval/README.md) |
| It doesn't cry wolf | 48 sales written blind by an AI marketing agent told the owner's rules: 0 break a rule and WorstCart raises 0 false alarms (the study exposed one false-alarm class, now fixed) | [`study/agent_sales`](study/agent_sales/README.md) |
| The verdict doesn't depend on this machine | Each demo sale's exact search re-run on a fresh **Sandcovery** sandbox (Amazon EC2, Linux x86_64, Python 3.9) gives a **bit-identical result digest** to the dev machine (macOS arm64, Python 3.12): 3 of 3 sales, every sandbox destroyed afterwards. The same 3 sales in fresh local **BoxLite** micro-VMs (own Linux 6.12 kernel, Python 3.12.16, outbound network off and probed) also match bit for bit, every box removed | [`study/sandbox/run.py`](study/sandbox/run.py) · [`results/sandcovery-recheck.json`](results/sandcovery-recheck.json) · [`study/sandbox/boxlite_run.py`](study/sandbox/boxlite_run.py) · [`results/boxlite-recheck.json`](results/boxlite-recheck.json) |
| "No violation" means something | Every verdict states its bounds: every cart up to 8 items over all product classes, plus a deep search up to 200 items | shown under every result |

## How it works

1. **Read the sale.** A built-in pattern reader turns the brief into exact promotion objects and the promises to
   check; with an Anthropic key set, Claude does it instead (structured outputs; not yet exercised in our runs).
   Agents can skip this and pass exact promotions. Unit costs are never sent to an AI.
2. **Model the checkout exactly.** `worstcart/medusa_profile.py` re-implements Medusa's promotion order,
   allocation and buy-get logic in exact fractions, including its quirks (a ₹300 fixed discount runs before a
   50% one because Medusa sorts by raw value; totals aren't rounded to paise).
3. **Search carts.** Products with identical behaviour collapse into classes; every class mix up to K items is
   tried, with line splits, then a deep search up to 200 items. Checks: margin floor, below-cost orders,
   minimum-spend paid below the minimum, discount larger than the banner promise, negative lines,
   non-discountable items discounted, whole-paise totals.
4. **Prove it.** The referee creates the promotions on Medusa through the Admin API, prices the cart through the
   Store API, and deactivates them again.
5. **Fix it.** Candidate edits (remove, lower, add a minimum, cap quantity, exclude a product) are searched and
   each survivor is re-verified with the same policy as the original sale. Fixes are ranked by how much shopper
   discount they keep on all baskets of up to 3 items.

## Verification policy, scope and reproduction

```
 sale brief ──► reader (pattern, or GPT-5.5 / Claude if a key is set) ──► exact promotions + rules
                                                                              │
 synthetic catalog (snapshot id) ──────────────────────────────────────────► search (exact Medusa 2.23 model)
                                                                              │   every cart ≤ 8 items, exhaustive
                                                                              │   + sampled deep scan ≤ 200 items
                                                                              ▼
                     receipts (smallest / largest found) ──► replay on local Medusa 2.23.2 (Admin + Store API)
                                                                              │
                     propose_fixes: screen fast (≤4 items, quick scan ≤60) ──► re-check at the SAME policy
                                                                              │
                     same basket before / after (model, then Medusa)  ◄───────┤
                                                                              ▼
                     create_promotion gate (web "Test launch" and MCP) ──► re-check ──► refuse or create
                                                                              └──► Ed25519 receipt (Wellknown v1)
```

- **One policy, owned by the server**, for the original sale, every offered fix and the gate: exhaustive up to 8
  items over product classes, a sampled deep scan up to 200 items, the catalog snapshot id, exact fractions with no
  rounding inside the engine (amounts are rounded to the paisa only for display). Every result carries it as
  `policy`. A fix is shown as verified only after it passes this same check; candidates are screened faster first
  and that screen is labelled preliminary.
- **Thresholds.** "Above ₹999" is strictly greater (Medusa rule operator `gt`); "at least ₹999", "minimum ₹999" and
  "₹999 and above" are inclusive (`gte`). Offer eligibility is on the merchandise subtotal, as Medusa does it. The
  optional merchant rule "the shopper must also pay above the minimum after discounts" is a separate check that
  can be switched off next to the input. Its amount is a **shortfall** (₹999.01 − ₹521.79 = ₹477.22), not money lost.
- **What each amount means.** A loss is margin below zero; a shortfall is the gap to an offer's minimum; an
  overage is discount above the banner's cap. Engine notes (for example totals that aren't whole paise) are shown
  separately and never block.
- **"Smallest possible"** is used only when the exhaustive search found the cart (it walks cart sizes upwards, so
  nothing smaller breaks that rule in the model). Carts found by the deep scan are labelled "smallest found" or
  "largest found", never a global maximum.
- **Same basket, before and after.** After a fix is chosen, the losing basket is priced again under it: same
  products, quantities, unit costs and catalog snapshot. The after side reads *Predicted* until it is replayed on
  Medusa. One basket is an example; the fix's proof is the full re-check.
- **Retained discount** (for example 64%) is the shopper discount on all 119 baskets of up to 3 items under the
  fix, divided by the original sale's discount on the same baskets. It is not conversion or revenue.
- **Stale results.** Changing the brief, preset, margin floor or minimum-spend rule switches off every action on
  the previous results, and late responses (check, replay, fix, gate) are discarded.

**Reproduce**

```bash
.venv/bin/python -m pytest -q                                    # 69 tests, no Medusa, no AI (the BoxLite one boots a VM; skipped without boxlite)
.venv/bin/python -m pytest -q tests/test_regression_fixture.py   # the Diwali basket: violation, then the repair
.venv/bin/python study/campaign/run.py                           # ₹28,886 per 1,000 orders (simulated)
```

Every failing cart can become a regression test: [`tests/fixtures/diwali_regression.json`](tests/fixtures/diwali_regression.json)
holds the sale, the repair, the basket, the expected totals and margins, the policy and the catalog snapshot.

**Local URLs.** The app serves plain HTTP at `http://localhost:8081/` (HTTPS is not configured locally, so
`https://localhost:8081` fails). The MCP endpoint is `<origin>/mcp/` with a trailing slash; the page builds its
`mcp.json` snippet from the address it was opened at. Discovery: `<origin>/.well-known/agent-card.json` and
`<origin>/.well-known/worstcart-receipt-key.json`. There is no public deployment.

**Live, recorded and simulated evidence**

| Evidence | Kind |
|---|---|
| Replay of a receipt or a repaired basket on Medusa 2.23.2 | live, local, on demand |
| Gate refusal with zero store writes, signature check, edited-copy check | live in the UI; offline in `tests/test_policy.py` |
| Agent run (7 MCP calls) | recorded: [`study/agent_demo/transcript.json`](study/agent_demo/transcript.json) |
| ₹28,886 per 1,000 orders | simulated campaign, re-run reproduces it exactly |
| 1,000/1,000 fidelity, 5 of 6 bugs, 20/20 briefs | recorded runs in `results/` |

## Clean-room re-check on Sandcovery and BoxLite

A verdict that only one laptop has ever produced is a weak thing to block a sale on. **Re-run on a clean machine**
(web app) or `verify_promotion(..., clean_room=true)` (MCP) asks [Sandcovery](https://www.sandcovery.com) for an
ephemeral sandbox, uploads only the eight standard-library files of the search core
([`worstcart/recheck.py`](worstcart/recheck.py)) and the sale, runs the exact search there and compares the result
digest (verdict, carts searched, each finding's worst and smallest cart and exact totals) with the local run. The
sandbox installs and downloads nothing, holds no store keys, and is destroyed when the check ends (Sandcovery
destroys it after 5 minutes regardless). Over MCP the re-check result is part of the signed receipt.

Live, 3 of 3 demo sales matched on Amazon EC2 through Sandcovery in 18–54 s each. WorstCart asks for a sandbox with
outbound network blocked first; EC2 refused that mode, so the run used the provider default and says so in its
output. Code: [`worstcart/sandbox.py`](worstcart/sandbox.py); offline tests: [`tests/test_sandbox.py`](tests/test_sandbox.py).

**Re-run in a BoxLite micro-VM** does the same on this machine with [BoxLite](https://github.com/boxlite-ai/boxlite)
(Apache-2.0, `pip install boxlite`, no account or key): a fresh hardware-isolated micro-VM with its own Linux kernel
boots the official `python:3.12-slim` image with **outbound networking disabled**, gets the same eight files and the
sale, runs the search, and is removed. Each run also tries a TCP connection from inside the box and records that it
failed, so "network off" is checked rather than assumed. Live, 3 of 3 demo sales matched bit for bit (Linux 6.12.87,
Python 3.12.16, about 5 s per box after the first image pull). Code: [`worstcart/boxlite_box.py`](worstcart/boxlite_box.py);
run: [`study/sandbox/boxlite_run.py`](study/sandbox/boxlite_run.py); test: [`tests/test_boxlite.py`](tests/test_boxlite.py)
(boots a real VM; skipped where boxlite isn't installed). BoxLite lets one process use its home folder at a time, so a
second process next to the running app sets `WORSTCART_BOXLITE_HOME` (the test uses its own).

## For AI agents (MCP)

WorstCart is an MCP server, so an agent can check a sale before it launches it.

| Tool | What it does |
|---|---|
| `verify_promotion` | brief or promotions → verdict, smallest and worst carts; `clean_room=true` also re-runs it on a fresh Sandcovery sandbox |
| `propose_fixes` | verified, ranked edits for a failed run |
| `replay_on_checkout` | price the failing cart on live Medusa |
| `create_promotion` | creates the promotions **only if** verification passes; otherwise returns the blocking cart |

Local (stdio): `python -m worstcart.mcp_server`, or open this repo in Claude Code: `.mcp.json` registers it.
Remote: streamable HTTP at `/mcp/` on the web app. Sales Medusa could not create (for example an order-level
discount limited to some products) are rejected up front with the reason.

## Run it

**One container (any single-container host, serves on `$PORT`, default 7860):**
```bash
docker build -f deploy/single/Dockerfile -t worstcart . && docker run -p 7860:7860 worstcart
```

**Everything in Docker Compose (one VM):**
```bash
cp .env.example .env    # replace each value, e.g. openssl rand -hex 32
docker compose up -d --build
```
Open `http://<host>:8080`. First boot seeds the synthetic store and creates a random-password admin; the
password lives only in the private `shared` volume. Medusa, Postgres and Redis publish no ports.

**AI reader (optional, recommended for pasted sales):** put `OPENAI_API_KEY` (reader defaults to `gpt-5.5`) or
`ANTHROPIC_API_KEY` in `.env`. Only product titles, handles, prices and collections are sent, never unit costs.
Without a key the labelled pattern-reader fallback is used.

**Development:**
```bash
docker compose -f docker-compose.dev.yml up -d                  # Postgres + Redis
cd medusa && yarn install && npx medusa db:migrate && npx medusa exec ./src/scripts/seed-worstcart.ts
npx medusa user -e admin@worstcart.local -p <a-password>        # add admin_email/admin_password to medusa/.worstcart-store.json
npx medusa develop                                              # port 9000
uv sync && uv run uvicorn worstcart.app:app --port 8080         # from the repo root
```

## Limits (stated plainly)

- WorstCart models Medusa's standard and buy-get promotions on items and orders. Shipping promotions,
  campaign budgets, tax-inclusive promotions and multi-currency are not modelled yet.
- Verdicts are exact inside their stated bounds, not proofs over every possible cart. Carts above 8 items are
  sampled by the deep scan, not enumerated.
- The pattern reader is read-only best effort; the AI reader (when a key is set) sends titles, prices and the brief,
  never unit costs. Running a check with a key set spends that provider's credits.
- The pattern reader handles common brief phrasings; unusual wording needs the Claude reader or exact promotions.
- The demo store, products, prices and costs are **synthetic** (made up). No real merchant data is used.
- The clean-room re-check proves the search is reproducible on another machine, not that the model of Medusa is right;
  the live Medusa replay and the 1,000-cart fidelity run cover that.

## Licences

WorstCart code: MIT. Medusa (`medusa/`, from `medusajs/medusa-starter-default`) is MIT-licensed by Medusa.
WorstCart is not affiliated with or endorsed by Medusa.
