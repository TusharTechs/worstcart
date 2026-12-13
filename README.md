<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-reverse.svg">
    <img src="docs/brand/logo.svg" alt="WorstCart" width="320">
  </picture>
</p>

<h3 align="center">Find the one cart that makes your sale lose money, prove it on a real checkout,<br>and stop an AI agent from launching that sale.</h3>

<p align="center">
  <a href="https://github.com/TusharTechs/worstcart/actions/workflows/tests.yml"><img alt="tests" src="https://github.com/TusharTechs/worstcart/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776ab">
  <img alt="MCP server" src="https://img.shields.io/badge/MCP-4%20tools-111111">
  <img alt="Medusa 2.23.2" src="https://img.shields.io/badge/Medusa-2.23.2-7c3aed">
  <a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-c8201a"></a>
  <img alt="Agent Stack 48" src="https://img.shields.io/badge/Agent%20Stack%2048-Tools%20%26%20Toolkits-c8201a">
</p>

<p align="center">
  <a href="https://worstcart.vercel.app/"><img alt="Try the live WorstCart demo" src="https://img.shields.io/badge/Try_the_live_demo-c8201a?style=for-the-badge&amp;logo=vercel&amp;logoColor=white"></a>
</p>

| | |
|---|---|
| 🎬 **Demo video (2:59)** | [`pitch/WorstCart-demo.mp4`](pitch/WorstCart-demo.mp4) |
| 📊 **Pitch deck** | [`pitch/WorstCart-deck.pdf`](pitch/WorstCart-deck.pdf) |
| 🖥️ **Live demo** | [**Try WorstCart on Vercel**](https://worstcart.vercel.app/) · [Private Codespace](https://codespaces.new/TusharTechs/worstcart?quickstart=1) · [Run locally](#run-it-locally) |
| 🤖 **Recorded agent run** | [`study/agent_demo/transcript.json`](study/agent_demo/transcript.json) (Claude Code, WorstCart's MCP tools only) |
| 🪪 **Wellknown record** | [wellknown.network/agents/worstcart](https://wellknown.network/agents/worstcart) (claimed, `ag_88g5jcrdp7f6`) |
| 🔬 **Evidence** | [`results/`](results/) · [Why trust it](#why-trust-it) · [`bench/ANSWER_KEY.md`](bench/ANSWER_KEY.md) |
| 🧩 **MCP setup** | [For AI agents](#for-ai-agents-mcp) · [`.mcp.json`](.mcp.json) |
| 🏁 **Hackathon** | [AGENT STACK 48 · AI Agents & Tools](https://lablab.build/ai-hackathons/agent-stack-48-ai-agents-hackathon) · Tools & Toolkits track |

---

## The problem, in one cart

Merchants, and now AI agents, stack discounts. Each rule looks fine on its own. Together they create carts nobody
tested. The demo Diwali sale has four ordinary offers:

> *10% off everything sitewide · Flat ₹300 off on orders above ₹999 · Socks 50% off · Buy 2 tees or caps, get 1 tote free*

| 3 × Sport Socks (3-pack) + 1 × Tote Bag | |
|---|---:|
| Items | ₹1,046.00 |
| ₹300 off above ₹999 | −₹300.00 |
| Socks 50% off | −₹319.87 |
| 10% sitewide | −₹42.61 |
| **Shopper pays** | **₹383.52** |
| Cost of goods | ₹395.00 |
| **Margin** | **−₹11.48** |

Medusa applies the ₹300 first (it sorts by raw value), then 50% off the socks, then 10%. WorstCart finds this cart
in 0.7 s, and the live Medusa 2.23.2 checkout charges exactly this. Over 10,000 simulated orders (synthetic
catalog, stated basket assumptions), **21% of orders break one of the owner's rules**: **₹28,886 per 1,000 orders**
in discounts those rules don't allow. With WorstCart's verified fix, 0 orders break a rule.
[`study/campaign/run.py`](study/campaign/run.py) · [`results/campaign.json`](results/campaign.json)

## Judges: the 3-minute path

[Open the public demo](https://worstcart.vercel.app/) or [run it locally](#run-it-locally). The public demo uses the built-in pattern reader and a temporary synthetic store. The first Medusa replay may take several seconds while the store starts. Allow about a minute for the full fix search.

1. **Test the Diwali sale.** Three blocking findings, each with its smallest failing cart and a printed receipt.
2. **Replay on Medusa** on the first receipt. The real Medusa checkout prices that exact cart: *matches WorstCart to the paisa*.
3. **Test launch in demo.** The same `create_promotion` gate AI agents call over MCP refuses the sale: **0 promotions
   written**, with an Ed25519-signed receipt you can verify, then edit one character and watch it fail.
4. **Find a verified fix.** Each fix passes the same full search as the original. The **same basket, before and
   after**: margin −₹11.48 → +₹187.60. Press **Replay after on Medusa** to price the repaired side live.
5. **Optional local step.** Re-run in a BoxLite micro-VM or on Sandcovery. A fresh machine with its own kernel and network off gives a
   bit-identical result.
6. **Watch an agent repair a sale.** Step through the committed Claude Code run.

## What makes it different

- **It finds the cart, not a vibe.** Exhaustive over every cart up to 8 items (13,480 carts for the Diwali sale),
  a sampled deep scan up to 200 items, exact fractions, and every verdict states those bounds.
- **It proves the cart on the real engine.** Not a simulation of a simulation: the losing cart is checked out
  through Medusa's own Admin and Store APIs, and **1,000 / 1,000** random carts price identically to live Medusa.
- **It finds real engine bugs.** A random run on Medusa 2.22.0 and 2.23.2 matched **5 of 6** known Medusa pricing
  bugs from the public tracker, 2 of them still present in 2.23.2.
- **It repairs, and shows the repair.** Fixes are re-verified at the same policy, ranked by how much shopper
  discount they keep (64% for the best), and shown on the same basket before and after.
- **It is a gate agents can't talk past.** Four MCP tools; `create_promotion` re-checks every cart and refuses a
  failing sale. Callers can be required to prove who they are with **Wellknown**, and every decision is a
  **signed receipt** in Wellknown's format.
- **Don't trust one laptop.** The same search re-runs on a fresh **Sandcovery** cloud sandbox and in a **BoxLite**
  micro-VM with network off; both must return the same digest, bit for bit.
- **Honest by construction.** Live, recorded and simulated evidence are labelled as such; the demo store and its
  numbers are synthetic; limits are [stated plainly](#limits-stated-plainly).

## Architecture

```mermaid
flowchart LR
    U["Merchant<br/>(web app)"] --> API
    A["AI agent<br/>(Claude Code, any MCP client)"] -->|MCP: stdio or /mcp/| MCP
    subgraph WC["WorstCart (Python, FastAPI)"]
        API["Web API"] --> R
        MCP["MCP server<br/>4 tools"] --> R
        R["Reader<br/>GPT-5.5 / Claude / pattern"] --> S
        S["Search<br/>exact Medusa 2.23 model<br/>≤8 items exhaustive, ≤200 deep"] --> F["Fixes<br/>re-verified at the same policy"]
        S --> G["Gate<br/>create_promotion"]
        G --> RC["Ed25519 receipt<br/>(Wellknown v1 format)"]
    end
    S -->|replay the exact cart| M[("Medusa 2.23.2<br/>Admin + Store API<br/>Postgres, Redis")]
    G -->|create only if it passes| M
    G -->|who is calling?| WK["Wellknown<br/>index + receipt verifier"]
    S -->|same 8 files + the sale| SC["Sandcovery<br/>fresh cloud sandbox"]
    S -->|same 8 files + the sale| BL["BoxLite<br/>local micro-VM, network off"]
```

The search core (`worstcart/recheck.py` and the 7 files it imports) uses only the Python standard library, which
is what lets it run unchanged on a clean machine.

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

1. **Read the sale.** With an OpenAI key set, GPT-5.5 turns the brief into exact promotion objects and the
   promises to check (with an Anthropic key, Claude does; without a key, a labelled pattern reader). Anything it
   can't map is flagged *needs review*. Agents can skip this and pass exact promotions. Unit costs are never sent to an AI.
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
`<origin>/.well-known/worstcart-receipt-key.json`. The [hosted MCP endpoint](https://worstcart.vercel.app/mcp/) uses the temporary demo store.

**Live, recorded and simulated evidence**

| Evidence | Kind |
|---|---|
| Replay of a receipt or a repaired basket on Medusa 2.23.2 | live on Vercel or locally, on demand |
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

## Public demo

[WorstCart on Vercel](https://worstcart.vercel.app/) runs FastAPI, Medusa and PostgreSQL in a container.
The synthetic store resets when the instance shuts down. Each run ID includes encrypted inputs so a fresh
instance can repeat the search for up to an hour. Use only demo data. The hosted deployment has its own
receipt key and uses no paid AI or sandbox APIs.

## Run it locally

For a private copy, [open WorstCart in GitHub Codespaces](https://codespaces.new/TusharTechs/worstcart?quickstart=1).
GitHub builds the same all-in-one image below in your own account (about 5 minutes the first time) and opens the
app on port 7860. This copy runs privately in your codespace.

On your own machine (macOS, Linux and Windows), two ways:

### A. One Docker command (recommended, any OS)

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows and macOS) or Docker Engine (Linux).
The image contains everything: Postgres, the Medusa 2.23.2 store seeded with the synthetic catalog, and WorstCart.

```bash
git clone https://github.com/TusharTechs/worstcart.git
cd worstcart
docker build -f deploy/single/Dockerfile -t worstcart .
docker run --rm -p 7860:7860 worstcart
```

Open **http://localhost:7860** (first start takes a minute while the store seeds). No API key is needed: the
labelled pattern reader handles the example sales. To use the AI reader, add `-e OPENAI_API_KEY=...` (GPT-5.5)
or `-e ANTHROPIC_API_KEY=...` to `docker run`; running a check then spends that provider's credits.

To run Medusa, Postgres and Redis as separate services instead: `cp .env.example .env`, replace each value, then
`docker compose up -d --build` and open `http://localhost:8080`.

### B. From source (for development)

Needs Python 3.11+ with [uv](https://docs.astral.sh/uv/), Node.js 20+, and Docker for Postgres and Redis.

```bash
git clone https://github.com/TusharTechs/worstcart.git && cd worstcart
uv sync                                                         # Python dependencies into .venv
docker compose -f docker-compose.dev.yml up -d                  # Postgres + Redis
cd medusa && yarn install && npx medusa db:migrate && npx medusa exec ./src/scripts/seed-worstcart.ts
npx medusa user -e admin@worstcart.local -p <a-password>        # then add admin_email/admin_password to medusa/.worstcart-store.json
npx medusa develop                                              # Medusa on port 9000; keep it running
```

In a second terminal, from the repo root:

```bash
uv run uvicorn worstcart.app:app --port 8081                    # open http://localhost:8081
uv run pytest -q                                                # 69 tests, no Medusa and no AI needed
```

On Windows, run the same commands in PowerShell or WSL; `uv run` replaces the `.venv/bin/python` paths used elsewhere
in this README. Without Medusa running, everything except the live replay and the gate's store writes still works.

**Optional extras**

- **BoxLite re-check:** `uv pip install boxlite` (macOS on Apple silicon, or Linux with KVM). Adds the
  *Re-run in a BoxLite micro-VM* button; no account or key.
- **Sandcovery re-check:** set `SANDCOVERY_API_KEY` in `.env`.
- **MCP in Claude Code:** open the repo; [`.mcp.json`](.mcp.json) registers the server. Any other MCP client:
  `python -m worstcart.mcp_server` (stdio) or `http://localhost:8081/mcp/` (streamable HTTP).

## AI tools and technologies used

| Tool | How WorstCart uses it |
|---|---|
| **OpenAI GPT-5.5** | Default AI reader: turns a pasted sale into exact promotions and the promises to check; scored 20/20 on held-out briefs ([`study/reader_eval`](study/reader_eval/README.md)) |
| **Anthropic Claude** | Alternative reader (`ANTHROPIC_API_KEY`), and plain-language explanations of verified fixes |
| **Claude Code** | The agent in the recorded MCP run, limited to WorstCart's four tools; also used to build WorstCart |
| **Model Context Protocol** | `verify_promotion`, `replay_on_checkout`, `propose_fixes`, `create_promotion` over stdio and streamable HTTP (MCP Python SDK) |
| **Medusa 2.23.2** | The real, self-hosted checkout every finding is replayed on (MIT) |
| **Wellknown** | Caller identity at decision time (index lookup and receipt verifier), receipt format, WorstCart's claimed record |
| **Sandcovery** | Clean-room re-check on a fresh cloud sandbox |
| **BoxLite** | Clean-room re-check in a local micro-VM with outbound network off |
| **Python, FastAPI, `fractions`** | The engine and API; money is exact fractions, rounded only for display |
| **Ed25519 (`cryptography`)** | Signed decision receipts, verifiable at `/api/receipts/verify` |
| **Docker, Postgres, Redis, uv, pytest, GitHub Actions** | Packaging, the store's services, tooling and CI |

AI never decides money: the reader only turns text into promotions (and flags what it can't map), and fix
explanations are written from numbers the deterministic engine already verified. Unit costs are never sent to an AI.

## Project structure

```
worstcart/
├── worstcart/              # the product
│   ├── model.py            #   promotions, catalog, money (exact fractions)
│   ├── medusa_profile.py   #   exact model of Medusa 2.23's promotion engine
│   ├── search.py           #   cart search: exhaustive ≤8 items + deep scan ≤200
│   ├── invariants.py       #   the rules a cart can break (margin, minimum spend, banner cap, …)
│   ├── fixes.py            #   candidate edits, re-verified at the same policy
│   ├── referee.py          #   replays carts on live Medusa (Admin + Store API)
│   ├── service.py          #   one verification policy for checks, fixes, compare and the gate
│   ├── mcp_server.py       #   the four MCP tools
│   ├── receipts.py         #   Ed25519 receipts in Wellknown's v1 format
│   ├── identity.py         #   Wellknown caller identity
│   ├── recheck.py, codec.py#   standard-library search core used by the clean-room re-checks
│   ├── sandbox.py          #   Sandcovery re-check
│   ├── boxlite_box.py      #   BoxLite micro-VM re-check
│   ├── brief.py            #   AI and pattern readers
│   ├── app.py              #   FastAPI app and API
│   └── web/                #   the web app (HTML, CSS, JS)
├── medusa/                 # self-hosted Medusa 2.23.2 store + synthetic catalog seed
├── tests/                  # 69 tests, including a Diwali regression fixture
├── study/                  # reproducible studies: campaign, reader eval, agent run, identity, clean room
├── bench/                  # known-Medusa-bug benchmark and answer key
├── results/                # committed outputs of every study
├── deploy/single/          # all-in-one Docker image (also used by .devcontainer/ for Codespaces)
├── docs/                   # brand assets, demo script, evidence notes
└── pitch/                  # demo video, deck, cover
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

## Licence

WorstCart is released under the [MIT licence](LICENSE). Medusa (`medusa/`, from `medusajs/medusa-starter-default`)
is MIT-licensed by Medusa; BoxLite is Apache-2.0; the wordmark font, Archivo, is under the SIL Open Font License.
WorstCart is not affiliated with or endorsed by Medusa, Wellknown, Sandcovery or BoxLite. The demo store, its
products, prices and costs are synthetic.
