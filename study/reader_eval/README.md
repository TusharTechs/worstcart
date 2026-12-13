# Can WorstCart read a pasted sale correctly, and does it say so when it can't?

A reading counts as **correct** only if its promotions price **every cart of up to 4 items** (all 329 product mixes of
the demo catalog) exactly like the hand-labelled answer, the banner ceiling matches, and Medusa can express it.
A **silent misread** is a wrong reading the reader did *not* flag for review: the dangerous kind, because the sale
could then be called safe. Flagged briefs get the verdict *NEEDS REVIEW* and are never called safe.

Three sets, 56 briefs (Indian e-commerce copy: Hinglish, emojis, T&C noise, two offers per line, buy-get, caps):

| Set | Written by | Seen before scoring? |
|---|---|---|
| `cases.json` (20) | us, while building | yes |
| `heldout.json` (16) | a separate agent, blind to the reader code | no (first run), then used to fix |
| `heldout2.json` (20) | another separate agent, blind to the reader code and to both earlier sets | **no: written after the last reader change to the AI path** |

## Results, first run on each set (the honest numbers)

| Reader | cases (20) | heldout (16) | heldout2 (20, fully blind) |
|---|---|---|---|
| **GPT-5.5** (`WORSTCART_READER=openai`) | 20/20, 0 silent | 12/16, 0 silent, but flagged boilerplate on 12 | **20/20 correct, 0 silent misreads** |
| Pattern reader (no AI key) | 8/20, 0 silent | 7/16, **1 silent** | 4/20, **4 silent** |

After `heldout`, two general fixes went into the AI path: only flag lines that carry an offer term (%, ₹, buy, free,
max N), and treat "a ceiling" as only "up to / max / never more than". It then scored 20/20 and 16/16. `heldout2`
was written *after* those fixes and the AI reader was not changed again before scoring it: **20/20, 0 silent**.

The pattern reader's safeguards were tightened after each blind set (now 0 silent on all three), but it failed on
first contact both times, so treat it as a **best-effort fallback**: the page says so whenever it is used. With an
AI key configured, the AI reader is used and anything it cannot express in Medusa is flagged automatically.

Reproduce: `python study/reader_eval/run.py openai|rules --set cases|heldout|heldout2` (OpenAI key in the gitignored
`.env`/`.env.local`; ~8 s per brief). Per-brief results: `results/reader-eval-*.json`
(`*-firstrun.json` keep GPT-5.5's first runs on the first two sets).
