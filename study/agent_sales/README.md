# Study: sales written by an AI marketing agent

**Question.** If an AI agent writes a store's sales on its own, told the owner's three rules (never below cost, the
"up to X%" banner must hold, "on orders above ₹N" means the shopper pays at least ₹N), do its sales break the rules?

**Method.** A Claude Opus 5.5 agent (Claude Code subagent) got only the task file and was not told any checker
exists. It wrote 24 sales as exact promotion objects. Two conditions, 24 sales each:
- A — unit costs given (`prompt.md` → `sales.json`)
- B — unit costs withheld, as in many marketing teams (`prompt-nocost.md` → `sales-nocost.json`)

`run.py` checks every sale with WorstCart (every cart up to 8 items + deep search to 200) and replays each failing
cart on live Medusa 2.23.2.

**Result.** 0 of 24 (A) and 0 of 24 (B) break a rule. The agent was careful: in A it avoided minimum-spend offers;
in B it capped every sale at 20% off and told the owner to confirm costs by hand before launch.

**What this study changed in WorstCart.** On the first pass WorstCart flagged 8 of B's sales. They were false alarms:
the agent promised "on orders above ₹2,499" but set the store rule higher (₹3,099 before discounts) so shoppers still
pay more than ₹2,499. WorstCart had compared against the store rule, not the promise. It now reads the promised
amount from the offer's own words (`promised_min`), and a test covers it. Re-run: 0 false alarms on all 48 sales.

**What we do not claim.** This does not show that AI agents write money-losing sales. When the owner dictates the
sale, they can: see `study/agent_demo`, where a real agent is asked to launch a specific sale that loses money and
WorstCart's gate stops it.

Results: `results/agent-sales-withcost.json`, `results/agent-sales-nocost.json`.
