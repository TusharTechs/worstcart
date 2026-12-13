# WorstCart, 90-second walkthrough

Run locally: `http://localhost:8081/` with the Medusa store up. Every number below is what the app shows on the
synthetic demo catalog; read it off the screen rather than from this script.

1. **0–12 s.** "Would you let an AI agent publish this sale? Three packs of socks and a tote cost the merchant ₹395.
   Watch what checkout asks for." Press **Test the Diwali sale**.
2. **12–30 s.** The verdict: 3 blocking checks. On the first receipt press **Replay on Medusa**: Medusa 2.23.2 prices
   the cart at ₹383.52, matching WorstCart to the paisa, a ₹11.48 loss.
3. **30–48 s.** Press **Test launch in demo** on the same receipt: the gate refuses, 0 promotions are written, the
   caller is anonymous under `verify-if-given`. **Verify signature** is valid; **Edit one character, then verify**
   fails. This is the web UI calling the same `create_promotion` gate agents use over MCP.
4. **48–72 s.** Press **Find a verified fix**. Option 1 drops the ₹300 offer and takes socks out of the 10% offer,
   keeping 64% of the shopper discount on all baskets of up to 3 items. The same basket repriced: ₹582.60, margin
   +₹187.60. Press **Replay after on Medusa**. The fix passed the same full check as the original. Creating it stays
   the merchant's choice.
5. **72–90 s.** Scroll to **Watch an agent repair a sale**: a recorded Claude Code run over MCP, labelled call by
   call (original, its own failed revision, fix option 1 created). End on: "Every failing cart can become a
   regression test" and show `pytest tests/test_regression_fixture.py`.

Recorded vs live: steps 2–4 are live on the local store; step 5 is a committed transcript; campaign figures are
simulated.
