const EXAMPLES = {
  "Diwali sale": `DIWALI DHAMAKA — up to 50% off!
10% off everything sitewide.
Flat ₹300 off on orders above ₹999.
Socks: 50% off.
Buy 2 tees or caps, get 1 tote free.`,
  "Weekend B2G1": `WEEKEND ONLY — up to 40% off
Buy 2 tees, get 1 free.
15% off everything.
₹200 off orders above ₹1499.`,
  "Careful sale": `Festive picks — up to 30% off
20% off hoodies and sneakers.
Flat ₹100 off on orders above ₹2999.`,
  "Clean sale": `Hoodie week
10% off hoodies only.`,
};

// ---------- helpers ----------
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const inr = (x) => (x < 0 ? "−₹" : "₹") + Math.abs(Number(x)).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
let RUN = null, FIXES = [], REV = 0, WIT = null, PICK = null, KEYFP = null;
const REPLAYS = {};          // "finding:which" -> live replay result, only for that exact cart and run
// Every result is bound to the input revision and run it came from; a late response for anything else is dropped.
const tok = () => ({ rev: REV, run: RUN && RUN.run_id });
const live = (t) => t.rev === REV && !!RUN && t.run === RUN.run_id;
function markStale() {
  const out = $("#out");
  if (out.hidden || out.classList.contains("stale")) return;
  out.classList.add("stale");
  $("#stalenote").hidden = false;
  $$("#out button").forEach((b) => { b.disabled = true; });
}
function invalidate() { REV++; markStale(); }

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  let j = {};
  try { j = await r.json(); } catch { /* non-JSON error page */ }
  if (!r.ok) throw new Error(j.error || j.detail || `${r.status} ${r.statusText}`);
  return j;
}
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), 2200);
}
function busy(btn, on, label) {
  if (on) { btn.dataset.label = btn.innerHTML; btn.disabled = true; btn.setAttribute("aria-busy", "true"); btn.innerHTML = `<span class="spinner" aria-hidden="true"></span> ${esc(label)}`; }
  else { btn.disabled = !!btn.closest("#out.stale"); btn.removeAttribute("aria-busy"); if (btn.dataset.label) btn.innerHTML = btn.dataset.label; }
}
function withTransition(fn) {
  if (document.startViewTransition && !REDUCED) document.startViewTransition(fn); else fn();
}
function countUp(el) {
  const target = el.dataset.count; if (!target) return;
  const m = target.match(/^([^\d]*)([\d,]+(?:\.\d+)?)(.*)$/);
  if (!m || REDUCED) { el.textContent = target; return; }
  const [, pre, numStr, post] = m, end = Number(numStr.replace(/,/g, "")), t0 = performance.now(), dur = 1100;
  const fmt = (v) => pre + Math.round(v).toLocaleString("en-IN") + post;
  const tick = (t) => { const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3); el.textContent = fmt(end * e); if (p < 1) requestAnimationFrame(tick); else el.textContent = target; };
  requestAnimationFrame(tick);
}

// ---------- flow stepper ----------
const FLOW = ["read", "search", "prove", "fix", "gate"];
function flow(done = [], now = null) {
  $$("#flow li").forEach((li) => {
    const s = li.dataset.step;
    li.classList.toggle("done", done.includes(s));
    li.classList.toggle("now", s === now);
    li.setAttribute("aria-current", s === now ? "step" : "false");
  });
}
const DONE = new Set();
function markDone(step) { DONE.add(step); const next = FLOW.find((s) => !DONE.has(s)); flow([...DONE], next); }

// ---------- receipts ----------
const MEASURE = { loss: "loss on this order", below_floor: "under your margin floor", shortfall: "short of the offer's minimum (not a loss)",
  overage: "over the banner's cap", engine: "off a whole paisa" };
const amountText = (f) => `${f.amount_text} ${MEASURE[f.measure] || ""}`.trim();
const amountHTML = (f) => `${esc(f.amount_text)}<small>${esc(MEASURE[f.measure] || "")}</small>`;
const cartTitle = (f, which) => which === "worst" ? (f.measure === "loss" ? "LARGEST LOSS FOUND" : "LARGEST FOUND")
  : (f.minimal ? "SMALLEST POSSIBLE CART" : "SMALLEST FOUND");
const badgeFor = (f) => f.side === "engine" ? "checkout engine note · not blocking" : f.measure === "shortfall" ? "your minimum-spend rule"
  : f.measure === "overage" ? "your banner promise" : "merchant loss";
function stampFor(f) {
  if (f.side === "engine") return ["Engine note", "engine"];
  if (f.kind === "margin_floor") return [f.margin < 0 ? "Below cost" : "Under floor", ""];
  if (f.kind === "max_discount_promise") return ["Promise broken", ""];
  if (f.kind === "min_spend_promise") return ["Minimum not met", ""];
  return ["Rule broken", ""];
}
function receiptHTML(f, title, print = true) {
  const rows = [];
  rows.push(`<div class="r-head"><b>${esc(title)}</b><span>${f.items} item${f.items > 1 ? "s" : ""} · ${esc(f.minimal ? "no smaller cart breaks this rule" : "found by " + (f.found_by || "search"))}</span></div>`);
  f.lines.forEach((l) => rows.push(`<div class="r-line"><span>${l.qty} × ${esc(l.title)}</span><span>${inr(l.line_subtotal)}</span></div>`));
  rows.push(`<div class="r-sep"></div>`);
  const applied = Object.entries(f.applied || {}).filter(([, v]) => Math.abs(v) > 1e-9);
  if (applied.length) applied.forEach(([code, v]) => rows.push(`<div class="r-line disc"><span>${esc(code)}</span><span>−${inr(v)}</span></div>`));
  else rows.push(`<div class="r-line disc"><span>Discounts</span><span>−${inr(f.discount_total)}</span></div>`);
  rows.push(`<div class="r-sep"></div>`);
  rows.push(`<div class="r-line tot"><span>Shopper pays</span><span>${inr(f.total)}</span></div>`);
  if (f.side === "engine" && f.total_exact && /\//.test(f.total_exact)) rows.push(`<div class="r-line sub"><span>exact</span><span>${esc(f.total_exact)}</span></div>`);
  if (typeof f.margin === "number" && f.kind === "margin_floor") {
    rows.push(`<div class="r-line"><span>Cost of goods</span><span>${inr(f.total - f.margin)}</span></div>`);
    rows.push(`<div class="r-line ${f.margin < 0 ? "loss" : ""}"><span>Margin</span><span>${inr(f.margin)}</span></div>`);
  }
  const [stamp, cls] = stampFor(f);
  rows.push(`<div class="stamp ${cls}" data-stamp>${esc(stamp)}</div>`);
  return `<div class="receipt ${print ? "printing" : ""}" role="img" aria-label="${esc(receiptSummary(f, stamp))}">${rows.join("")}</div>`;
}
function receiptSummary(f, stamp) {
  const items = f.lines.map((l) => `${l.qty} ${l.title}`).join(", ");
  return `Receipt: ${items}. Price ${inr(f.item_subtotal)}, discounts ${inr(f.discount_total)}, shopper pays ${inr(f.total)}. ${stamp}.`;
}
function animatePrint(root) {
  if (!root) return;
  const parts = $$(".r-head, .r-line, .r-sep", root);
  parts.forEach((el, i) => { el.style.animationDelay = `${REDUCED ? 0 : 80 + i * 70}ms`; });
  const st = $(".stamp", root); if (st) st.style.animationDelay = `${REDUCED ? 0 : 160 + parts.length * 70}ms`;
}

// ---------- results ----------
function plain(f) {   // a sentence a store owner reads in one go; falls back to the engine's own message
  const pct = f.item_subtotal ? (100 * f.discount_total / f.item_subtotal) : 0;
  if (f.kind === "margin_floor" && typeof f.margin === "number")
    return f.margin < 0 ? `The shopper pays ${inr(f.total)} for goods that cost you ${inr(f.total - f.margin)}.`
                        : `The order keeps only ${inr(f.margin)} of margin on ${inr(f.total)}, under your floor.`;
  if (f.kind === "max_discount_promise" && RUN && RUN.spec.max_discount_pct != null)
    return `The shopper gets ${pct.toFixed(1)}% off under an “up to ${RUN.spec.max_discount_pct}% off” banner.`;
  if (f.kind === "min_spend_promise") return `${f.message.replace(/^(\S+) is for/, "The offer $1 is for")}. That gap is a broken rule of yours, not money lost.`;
  if (f.kind === "whole_paise") return `Medusa's total is ${f.total_exact}: not a whole number of paise, so what is charged depends on rounding.`;
  return f.message;
}

function findingCard(pair, i, first) {
  const s = pair.smallest, eng = s.side === "engine";
  const gate = first ? `<div class="f-gate"><button class="btn danger" data-gate>Test launch in demo</button>
      <span class="muted small"><b>Sandbox.</b> Sends this sale to the same <code>create_promotion</code> gate agents call over MCP, on the local demo store.</span></div>
      <div data-gateres aria-live="polite"></div>` : "";
  return `<article class="finding enter ${eng ? "engine" : ""}" id="f${i}" style="animation-delay:${i * 90}ms" aria-labelledby="f${i}-h">
    <div class="f-top"><div><span class="badge">${badgeFor(s)}</span><h3 id="f${i}-h">${esc(s.label)}</h3></div>
      <div class="amount" data-amt aria-label="${esc(amountText(s))}">${amountHTML(s)}</div></div>
    <p class="msg" data-msg>${esc(plain(s))}</p>
    <div data-rcpt>${receiptHTML(s, cartTitle(s, "smallest"))}</div>
    <div class="f-actions">
      <div class="seg" role="group" aria-label="Which cart to show">
        <button type="button" aria-pressed="true" data-which="smallest">${s.minimal ? "Smallest" : "Smallest found"} · ${s.items}</button>
        <button type="button" aria-pressed="false" data-which="worst">Largest found · ${pair.worst.items}</button>
      </div>
      <button class="btn primary" data-replay>Replay on Medusa <span aria-hidden="true">→</span></button>
    </div>
    <div data-res aria-live="polite"></div>
    ${gate}
  </article>`;
}

function render(run) {
  RUN = run; FIXES = []; PICK = null;
  Object.keys(REPLAYS).forEach((k) => delete REPLAYS[k]);
  $("#out").hidden = false; $("#out").classList.remove("stale"); $("#stalenote").hidden = true;
  const bad = run.findings.filter((f) => f.worst.side !== "engine");
  const eng = run.findings.filter((f) => f.worst.side === "engine");
  const v = $("#verdict");
  let say;
  if (bad.length) {
    v.className = "verdict bad enter";
    say = `This sale fails ${bad.length} blocking check${bad.length > 1 ? "s" : ""}.`;
    const loss = bad.find((f) => f.smallest.measure === "loss");
    v.innerHTML = `<span class="v-ico" aria-hidden="true">✗</span><div><h2>${say}</h2><p>${loss ? `A ${loss.smallest.items}-item cart sells for <b>${inr(loss.smallest.total)}</b> against <b>${inr(loss.smallest.cost)}</b> of cost. ` : ""}${run.evaluations.toLocaleString("en-IN")} carts checked: every cart up to ${run.policy.exhaustive_items} items exactly, then a sampled scan up to ${run.policy.deep_max_items}. Search ${run.search_seconds}s, end to end ${run.seconds}s.${eng.length ? ` Plus ${eng.length} checkout-engine note${eng.length > 1 ? "s" : ""}, not blocking.` : ""}</p></div>`;
  } else if (run.reading && run.reading.status === "uncertain") {
    v.className = "verdict warn enter";
    say = "Needs review: WorstCart could not fully read this sale, so it won't call it safe.";
    v.innerHTML = `<span class="v-ico" aria-hidden="true">?</span><div><h2>${say}</h2><p>Check the promotions below, rephrase the lines listed, or pass exact promotions over the API or MCP.</p></div>`;
  } else {
    v.className = "verdict ok enter";
    say = "No blocking rule is broken within these bounds.";
    v.innerHTML = `<span class="v-ico" aria-hidden="true">✓</span><div><h2>${say}</h2><p>${run.evaluations.toLocaleString("en-IN")} carts checked: every cart up to ${run.policy.exhaustive_items} items exactly, then a sampled scan up to ${run.policy.deep_max_items} items. Larger carts were not checked. Search ${run.search_seconds}s.${eng.length ? " Checkout-engine notes below." : ""} Nothing is launched from here.</p></div>`;
  }
  const pattern = String(run.reader).startsWith("pattern");
  $("#reader").textContent = `· read by ${run.reader}${pattern ? " (best-effort fallback: check these match your sale)" : ""}`;
  const ur = (run.reading && run.reading.unread) || [];
  $("#unread").innerHTML = ur.length ? `<b>Not fully read.</b> Any offer, amount or limit on these lines is not represented exactly below:<ul>${ur.map((l) => `<li>“${esc(l)}”</li>`).join("")}</ul>` : "";
  $("#unread").hidden = !ur.length;
  $("#reading").open = !!ur.length;
  const assume = run.promotions.filter((p) => p.min_item_subtotal != null).map((p) =>
    `<span class="tag">${esc(p.name)}: “${p.min_strict ? "above" : "at least"} ₹${Number(p.min_item_subtotal).toLocaleString("en-IN")}” read as <b>${p.min_strict ? "more than" : "at least"} ₹${Number(p.min_item_subtotal).toLocaleString("en-IN")}</b> (Medusa rule ${p.min_strict ? "gt" : "gte"})</span>`);
  if (run.spec.min_spend_after_discount && assume.length) assume.push(`<span class="tag">Your rule: the shopper must also <b>pay</b> above the minimum after discounts <button class="linkish" data-minpol>change</button></span>`);
  $("#assume").innerHTML = assume.length ? `<span class="muted small">Assumptions:</span> ${assume.join("")}` : "";
  $("#promos").innerHTML = run.promotions.map((p) => {
    const [code, ...rest] = String(p.summary).split(": ");
    return `<li><span class="code">${esc(rest.length ? code : "PROMO")}</span><span>${esc(rest.length ? rest.join(": ") : p.summary)}</span>${p.promise ? `<span class="src">from “${esc(p.promise)}”</span>` : ""}</li>`;
  }).join("") || "<li>No promotions found in the brief.</li>";
  const sp = run.spec, tags = [`<span class="tag">margin floor <b>${sp.margin_floor_pct ?? 0}%</b></span>`];
  if (sp.max_discount_pct != null) tags.push(`<span class="tag">banner promise: <b>at most ${sp.max_discount_pct}% off</b></span>`);
  if (sp.min_spend_after_discount) tags.push(`<span class="tag">minimum spend met by <b>what the shopper pays</b></span>`);
  $("#spec").innerHTML = tags.join("") + (sp.notes.length ? `<details class="notes"><summary>How it read the brief (${sp.notes.length} note${sp.notes.length > 1 ? "s" : ""})</summary><ul>${sp.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></details>` : "");
  $("#findings-wrap").hidden = !run.findings.length;
  const order = run.findings.map((p, i) => [p, i]).sort((a, b) => (a[0].smallest.side === "engine") - (b[0].smallest.side === "engine"));
  let html = "", engHead = false;
  const firstBad = order.find(([p]) => p.smallest.side !== "engine");
  WIT = firstBad ? { i: firstBad[1], which: "smallest" } : null;
  order.forEach(([p, i]) => {
    if (p.smallest.side === "engine" && !engHead) { engHead = true; html += `<h3 class="eng-head">Checkout-engine notes <span class="muted">Medusa behaviour worth knowing, not a broken rule of yours</span></h3>`; }
    html += findingCard(p, i, firstBad && firstBad[1] === i);
  });
  $("#findings").innerHTML = html;
  run.findings.forEach((pair, i) => { wireFinding(pair, i); animatePrint($(`#f${i} .receipt`)); });
  $("#fixcard").hidden = !bad.length;
  $("#fixes").innerHTML = ""; $("#compare").innerHTML = ""; $("#fixstatus").textContent = ""; $("#cleanres").innerHTML = "";
  $("#bounds").textContent = `Verdict scope: ${run.bounds}. Catalog snapshot ${run.policy.catalog}. ${run.policy.display}.`;
  DONE.clear(); markDone("read"); markDone("search");
  if (!bad.length) flow(["read", "search"], null);
  return say;
}

function wireFinding(pair, i) {
  const el = $(`#f${i}`);
  el.dataset.which = "smallest";
  $$(".seg button", el).forEach((b) => b.onclick = () => {
    if (b.dataset.which === el.dataset.which) return;
    const which = el.dataset.which = b.dataset.which;
    withTransition(() => {
      const f = pair[which];
      $$(".seg button", el).forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.which === which)));
      $("[data-rcpt]", el).innerHTML = receiptHTML(f, cartTitle(f, which), false);
      if (REPLAYS[`${i}:${which}`] && REPLAYS[`${i}:${which}`].agree) stampAgree(el);
      $("[data-amt]", el).innerHTML = amountHTML(f); $("[data-amt]", el).setAttribute("aria-label", amountText(f));
      $("[data-msg]", el).textContent = plain(f);
      $("[data-res]", el).innerHTML = "";
    });
    if (WIT && WIT.i === i) { WIT.which = which; if (PICK != null) showCompare(PICK); }
  });
  $("[data-replay]", el).onclick = async (e) => {
    const b = e.currentTarget, res = $("[data-res]", el), which = el.dataset.which, t = tok();
    busy(b, true, "Checking out on Medusa…");
    res.innerHTML = `<div class="replayres"><span class="spinner" aria-hidden="true"></span><span>Creating these promotions on the local Medusa store and pricing this exact cart…</span></div>`;
    try {
      const r = await api("/api/replay", { run_id: RUN.run_id, kind: pair.smallest.kind, which });
      if (!live(t) || el.dataset.which !== which) return;          // the cart or the sale changed meanwhile
      if (r.error) throw new Error(r.error);
      REPLAYS[`${i}:${which}`] = r;
      res.innerHTML = replayLine(r, r.engine_margin);
      if (r.agree) { stampAgree(el); markDone("prove"); toast("Medusa agrees, to the paisa"); }
      if (WIT && WIT.i === i && PICK != null) showCompare(PICK);
    } catch (err) {
      if (!live(t) || el.dataset.which !== which) return;
      res.innerHTML = `<div class="replayres bad" role="alert"><span class="ri" aria-hidden="true">!</span><div>${esc(err.message)}<small>Checkout unavailable: is the local Medusa store running? Nothing was created. <button class="linkish" data-retry>Retry</button></small></div></div>`;
      const rb = $("[data-retry]", res); if (rb) rb.onclick = () => $("[data-replay]", el).click();
    } finally { busy(b, false); }
  };
  const g = $("[data-gate]", el);
  if (g) g.onclick = (e) => launch(null, $("[data-gateres]", el), e.currentTarget, "original");
}

function stampAgree(el) {
  const rc = $(".receipt", el); if (rc && !$(".verified", rc)) rc.insertAdjacentHTML("beforeend", `<div class="stamp ok verified" aria-hidden="true">Medusa agrees</div>`);
}
function replayLine(r, margin) {
  const m = typeof margin === "number" ? ` · margin <b>${inr(margin)}</b> against cost` : "";
  return `<div class="replayres ${r.agree ? "ok" : "bad"} enter"><span class="ri" aria-hidden="true">${r.agree ? "✓" : "✗"}</span><div>
    <b>${esc(r.engine)} priced this cart at ${inr(Number(r.engine_total_exact))}</b> ${r.agree ? "· matches WorstCart to the paisa" : `· WorstCart predicted ${inr(r.model_total)}`}${m}
    <details class="raw"><summary>Raw numbers</summary><small>engine total before rounding ${esc(r.engine_total_exact)} · WorstCart model ${esc(String(r.model_total))} · test cart …${esc(String(r.cart_id).slice(-8))} (priced only, no payment) · promotions switched off again · ${r.seconds}s</small></details></div></div>`;
}

async function check() {
  const b = $("#go"), st = $("#status");
  invalidate();
  const rev = REV;
  busy(b, true, "Working…");
  flow([], "read");
  st.innerHTML = `<span class="spinner" aria-hidden="true"></span> Reading the sale…`;
  const t1 = setTimeout(() => { st.innerHTML = `<span class="spinner" aria-hidden="true"></span> Checking every cart up to 8 items, then scanning larger carts…`; flow(["read"], "search"); }, 900);
  try {
    const floor = Number($("#floor").value || 0);
    const run = await api("/api/check", { brief: $("#brief").value, spec: { margin_floor_pct: floor, min_spend_after_discount: $("#minpol").value === "paid" } });
    clearTimeout(t1);
    if (rev !== REV) { st.textContent = "The sale changed while it was being checked. Run it again."; return; }
    const say = render(run);
    st.textContent = `Done. ${say}`;
    const v = $("#verdict");
    v.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
    v.focus({ preventScroll: true });
  } catch (e) {
    clearTimeout(t1); flow([], null);
    st.innerHTML = `<span role="alert" style="color:var(--red-ink)">Couldn't check this sale: ${esc(e.message)}</span> <button class="linkish" id="retry">Retry</button>`;
    $("#retry").onclick = check;
  } finally { busy(b, false); }
}

// ---------- fixes, same-basket comparison, gate ----------
async function fixes() {
  const b = $("#fixbtn"), st = $("#fixstatus"), t = tok(), t0 = Date.now();
  busy(b, true, "Working…");
  $("#fixes").innerHTML = ""; $("#compare").innerHTML = "";
  const tick = () => { st.innerHTML = `<span class="spinner" aria-hidden="true"></span> Screening edits fast, then re-checking the best ones at full scope (every cart ≤${RUN.policy.exhaustive_items} items + scan ≤${RUN.policy.deep_max_items})… ${Math.round((Date.now() - t0) / 1000)}s`; };
  tick(); const iv = setInterval(tick, 1000);
  try {
    const r = await api("/api/fixes", { run_id: RUN.run_id });
    if (!live(t)) return;
    FIXES = r.fixes;
    st.textContent = `${r.fixes.length} verified fix${r.fixes.length === 1 ? "" : "es"} in ${r.seconds}s.`;
    const basis = r.reach_basis;
    $("#fixes").innerHTML = (r.fixes.length ? r.fixes.map((f, i) => `<div class="fix enter" data-fix="${i}" style="animation-delay:${i * 90}ms">
        <div class="fix-top"><b>Option ${i + 1}: ${f.steps.map(esc).join(" + ")}</b><span class="reach">${Math.round(f.reach_kept * 100)}%</span></div>
        <div class="meter" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(f.reach_kept * 100)}" aria-label="Share of shopper discount kept"><i data-w="${Math.round(f.reach_kept * 100)}"></i></div>
        <div class="muted small">of the shopper discount kept, summed over all ${basis.baskets} baskets of up to ${basis.max_items} items. It measures discount kept, not conversion or revenue.</div>
        <ul class="changes">${f.changes.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
        <div class="lose"><b>Excluded from an offer:</b> ${f.excluded.length ? esc(f.excluded.join(", ")) : "no product"}. Every change shoppers lose is listed above.</div>
        <div class="banner-copy"><span class="muted small">Suggested banner</span> ${f.banner.map(esc).join(" · ")}</div>
        <div class="ok-line">${f.verified ? "✓ Verified with the same check as the original sale" : "Needs review: did not pass the full check"} (${esc(f.verified_bounds)})</div>
        <div class="fix-acts"><button class="btn" data-pick="${i}">Replay the same basket</button><button class="btn" data-launch="${i}">Create on the demo store…</button></div>
        <div data-launchres="${i}" aria-live="polite"></div></div>`).join("")
      : `<p class="note warn">Needs review: no single edit passed the full check within the search depth. Nothing will be offered as safe.</p>`) +
      (r.fixes.length ? `<div class="advice"><b>${r.advice_by === "claude" ? "Claude's suggestion" : "Suggested action"}:</b> ${esc(r.advice)}
       <div class="muted small" style="margin-top:6px">The choice is yours: nothing is created until you press Create. ${esc(r.screening)}. Unit costs are never sent to an AI.</div></div>` : "");
    requestAnimationFrame(() => setTimeout(() => $$("#fixes .meter i").forEach((m) => m.style.width = m.dataset.w + "%"), 60));
    markDone("fix");
    if (r.fixes.length && WIT) showCompare(0);
  } catch (e) {
    if (!live(t)) return;
    st.textContent = "";
    $("#fixes").innerHTML = `<div class="replayres bad" role="alert"><span class="ri">!</span><div>${esc(e.message)} <button class="linkish" data-refix>Retry</button></div></div>`;
    $("[data-refix]").onclick = fixes;
  } finally { clearInterval(iv); busy(b, false); }
}

function sideReceipt(title, c, side, liveRes) {
  const d = c[side];
  const rows = [`<div class="r-head"><b>${esc(title)}</b><span>${c.items} item${c.items > 1 ? "s" : ""} · same basket</span></div>`];
  c.lines.forEach((l) => rows.push(`<div class="r-line"><span>${l.qty} × ${esc(l.title)}</span><span>${inr(l.unit_price * l.qty)}</span></div>`));
  rows.push(`<div class="r-sep"></div>`);
  const ap = Object.entries(d.applied);
  (ap.length ? ap : [["No discount", 0]]).forEach(([k, v]) => rows.push(`<div class="r-line disc"><span>${esc(k)}</span><span>−${inr(v)}</span></div>`));
  rows.push(`<div class="r-sep"></div>`);
  rows.push(`<div class="r-line tot"><span>Shopper pays</span><span>${inr(d.total)}</span></div>`);
  rows.push(`<div class="r-line"><span>Cost of goods</span><span>${inr(d.cost)}</span></div>`);
  rows.push(`<div class="r-line ${d.margin < 0 ? "loss" : ""}"><span>Margin</span><span>${inr(d.margin)}</span></div>`);
  const blocking = d.violations.filter((v) => v.side !== "engine");
  rows.push(`<div class="stamp ${blocking.length ? "" : "ok"}">${blocking.length ? (d.margin < 0 ? "Below cost" : "Rule broken") : "Passes"}</div>`);
  if (liveRes && liveRes.agree) rows.push(`<div class="stamp ok verified" aria-hidden="true">Medusa agrees</div>`);
  return `<div class="receipt" role="img" aria-label="${esc(`${title}: shopper pays ${inr(d.total)}, cost ${inr(d.cost)}, margin ${inr(d.margin)}`)}">${rows.join("")}</div>`;
}
async function showCompare(k) {
  if (!WIT || !FIXES[k]) return;
  PICK = k;
  const t = tok(), w = { ...WIT }, f = FIXES[k], pair = RUN.findings[w.i], basket = pair[w.which];
  $$("#fixes .fix").forEach((x) => x.classList.toggle("picked", Number(x.dataset.fix) === k));
  $("#compare").innerHTML = `<div class="replayres"><span class="spinner" aria-hidden="true"></span><span>Pricing the same ${basket.items}-item basket under option ${k + 1}…</span></div>`;
  try {
    const c = await api("/api/compare", { run_id: RUN.run_id, promotions: f.promotions, cart: basket.cart });
    if (!live(t) || PICK !== k || WIT.i !== w.i || WIT.which !== w.which) return;
    const before = REPLAYS[`${w.i}:${w.which}`];
    const tag = (r) => r && r.agree ? `<span class="pill ok">Live · Medusa</span>` : `<span class="pill">Predicted</span>`;
    const d = c.margin_delta;
    $("#compare").innerHTML = `<div class="cmp enter">
      <div class="cmp-head"><h3 class="h3">Same basket, before and after option ${k + 1}</h3>
        <div class="seg" role="group" aria-label="Which basket"><button type="button" data-cw="smallest" aria-pressed="${w.which === "smallest"}">${pair.smallest.minimal ? "Smallest" : "Smallest found"} · ${pair.smallest.items}</button><button type="button" data-cw="worst" aria-pressed="${w.which === "worst"}">Largest found · ${pair.worst.items}</button></div></div>
      <div class="cmp-grid">
        <div class="cmp-side"><div class="cmp-label">Before · the sale as written ${tag(before)}</div>${sideReceipt("ORIGINAL SALE", c, "before", before)}
          ${before ? "" : `<p class="muted small">Replay it from the receipt above to check this side on Medusa.</p>`}</div>
        <div class="cmp-side"><div class="cmp-label">After · option ${k + 1} <span data-aftertag>${tag(null)}</span></div>${sideReceipt("REPAIRED SALE", c, "after", null)}
          <div><button class="btn" data-afterreplay>Replay after on Medusa</button></div><div data-afterres aria-live="polite"></div></div>
      </div>
      <p class="cmp-delta">Margin on this basket: <b>${inr(c.before.margin)}</b> → <b>${inr(c.after.margin)}</b> <span class="${d >= 0 ? "up" : "down"}">(${d >= 0 ? "+" : "−"}${inr(Math.abs(d)).replace("−", "")})</span>. Same products, quantities, unit costs and catalog snapshot (${esc(c.catalog)}).</p>
      <p class="muted small">One repaired basket is an example, not the proof. The proof is the separate full re-check of option ${k + 1}: ${esc(f.verified_bounds)}.</p></div>`;
    $$("[data-cw]").forEach((b) => b.onclick = () => {
      if (b.dataset.cw === WIT.which) return;
      const card = $(`#f${WIT.i}`), sb = card && $(`.seg button[data-which="${b.dataset.cw}"]`, card);
      if (sb) sb.click(); else { WIT.which = b.dataset.cw; showCompare(k); }
    });
    $("[data-afterreplay]").onclick = async (e) => {
      const btn = e.currentTarget, out = $("[data-afterres]"), t2 = tok();
      busy(btn, true, "Checking out on Medusa…");
      try {
        const r = await api("/api/replay-cart", { promotions: f.promotions, cart: basket.cart });
        if (!live(t2) || PICK !== k || WIT.i !== w.i || WIT.which !== w.which) return;
        out.innerHTML = replayLine(r, Number(r.engine_total_exact) - c.after.cost);
        if (r.agree) { $("[data-aftertag]").innerHTML = tag(r); const rc = $(".cmp-side:last-child .receipt"); if (rc) rc.insertAdjacentHTML("beforeend", `<div class="stamp ok verified" aria-hidden="true">Medusa agrees</div>`); }
      } catch (err) {
        if (!live(t2)) return;
        out.innerHTML = `<div class="replayres bad" role="alert"><span class="ri">!</span><div>Checkout unavailable (${esc(err.message)}). The after side stays “Predicted”. <button class="linkish" data-again>Retry</button></div></div>`;
        $("[data-again]", out).onclick = () => $("[data-afterreplay]").click();
      } finally { busy(btn, false); }
    };
  } catch (e) {
    if (!live(t)) return;
    $("#compare").innerHTML = `<div class="replayres bad" role="alert"><span class="ri">!</span><div>${esc(e.message)}</div></div>`;
  }
}

async function keyFingerprint() {
  if (KEYFP) return KEYFP;
  try {
    const k = await api("/.well-known/worstcart-receipt-key.json");
    const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(k.publicKey));
    KEYFP = [...new Uint8Array(h)].slice(0, 8).map((x) => x.toString(16).padStart(2, "0")).join("");
  } catch { KEYFP = "unavailable"; }
  return KEYFP;
}
function ticket(o, fp) {
  const rc = o.receipt;
  const rcHTML = rc ? `<div class="t-rcpt"><span>Signed receipt</span><span class="hash" title="SHA-256 of the canonical receipt body">${esc(rc.hash.slice(0, 16))}…</span>
      <span class="muted">Ed25519 · issuer key ${esc(fp)}… (<a href="/.well-known/worstcart-receipt-key.json">published key</a>) · checked by this server</span>
      <button class="btn xs" data-verify>Verify signature</button><button class="btn xs" data-tamper>Edit one character, then verify</button>
      <span class="vres" data-vres aria-live="polite"></span>
      <span class="muted small t-note">A valid signature shows the decision was not edited after it was issued. It does not prove who called; that is the caller line.</span></div>` : "";
  const id = o.identity || {};
  const who = `<div class="t-who"><span>Caller</span> ${esc(id.reason || "anonymous")}${id.policy ? ` · store policy <code>${esc(id.policy)}</code>` : ""}</div>`;
  if (o.created) return `<div class="ticket ok"><div class="t-main"><span class="ri" aria-hidden="true">✓</span><div><b>Gate passed: created on the demo store</b>
      <p>${esc(Object.values(o.codes || {}).join(", "))} · re-checked: ${esc(o.verdict || "")} (${esc(o.bounds || "")}). ${esc(o.demo_note || "")}</p></div></div>${who}${rcHTML}</div>`;
  const p = (o.problems || []).find((x) => x.side !== "engine") || (o.problems || [])[0] || {};
  const why = p.check ? `${esc(p.check)}: cart ${esc(Object.entries(p.smallest_cart || {}).map(([h, q]) => `${q}× ${h}`).join(", "))}. ${esc(p.smallest_cart_problem)}` : esc(o.reason || o.error || (o.problems || []).join("; "));
  return `<div class="ticket bad"><div class="t-main"><span class="ri" aria-hidden="true">✗</span><div><b>Refused by the gate. Nothing was created: 0 promotions written to the store.</b><p>${why}</p></div></div>${who}${rcHTML}</div>`;
}
function wireTicket(el, receipt) {
  if (!receipt) return;
  const out = $("[data-vres]", el);
  const run = async (rc, label) => {
    out.className = "vres"; out.innerHTML = `<span class="spinner" aria-hidden="true"></span>`;
    try {
      const v = await api("/api/receipts/verify", rc);
      out.className = `vres ${v.valid ? "ok" : "bad"}`;
      out.textContent = v.valid ? `✓ ${label}: signature valid` : `✗ ${label}: signature invalid`;
    } catch (e) { out.className = "vres bad"; out.textContent = e.message; }
  };
  $("[data-verify]", el).onclick = () => run(receipt, "As issued");
  $("[data-tamper]", el).onclick = () => {
    const t = JSON.parse(JSON.stringify(receipt));            // a copy: the issued receipt stays intact
    const h = t.body.task.outputHash; t.body.task.outputHash = h.slice(0, -1) + (h.endsWith("0") ? "1" : "0");
    run(t, "Edited copy");
  };
}
async function launch(promotions, el, btn, what) {
  const t = tok();
  busy(btn, true, "Gate re-checking every cart…");
  el.innerHTML = `<div class="replayres"><span class="spinner" aria-hidden="true"></span><span>The gate re-runs the full check before it may create anything…</span></div>`;
  try {
    const [o, fp] = await Promise.all([api("/api/gate", { run_id: RUN.run_id, promotions }), keyFingerprint()]);
    if (!live(t)) return;
    el.innerHTML = ticket(o, fp);
    wireTicket(el, o.receipt);
    if (o.created) { markDone("gate"); toast("The verified fix passed the gate"); }
    else if (what === "original") markDone("gate");
  } catch (e) { if (live(t)) el.innerHTML = `<div class="replayres bad" role="alert"><span class="ri">!</span><div>${esc(e.message)}</div></div>`; }
  finally { busy(btn, false); }
}

// ---------- stats ----------
async function loadStats() {
  try {
    const s = await api("/api/stats");
    const items = [];
    const f = s["fidelity-1000"], b = s.benchmark, c = s.campaign && s.campaign.scenarios && s.campaign.scenarios.base;
    if (f) items.push(`<div class="stat reveal"><b>${f.agree.toLocaleString()} / ${f.n.toLocaleString()}</b><span>random carts priced identically by WorstCart and the live Medusa ${esc(f.medusa_version)} checkout (95% CI ${(f.wilson95[0] * 100).toFixed(1)}–100%)</span></div>`);
    if (b) items.push(`<div class="stat reveal"><b>${esc(b.headline)}</b><span>${esc(b.subline)}</span></div>`);
    items.push(`<div class="stat reveal"><b>20 / 20</b><span>held-out sale briefs read exactly by the GPT-5.5 reader, 0 silent misreads (results/reader-eval-openai-heldout2.json); anything it can't map is flagged, never called safe</span></div>`);
    items.push(`<div class="stat reveal"><b>0 / 120</b><span>wrong answers when searching product classes vs brute force over every product (property test in CI)</span></div>`);
    const A = s["agent-sales-withcost"], B = s["agent-sales-nocost"];
    if (A && B) items.push(`<div class="stat reveal"><b>0 false alarms</b><span>on ${A.checked + B.checked} sales written blind by an AI marketing agent told the owner's rules</span></div>`);
    if (c) items.push(`<div class="stat reveal"><b>0 orders</b><span>break a rule with WorstCart's verified fix, across 10,000 simulated Diwali orders (${Math.round(c.as_written.share_breaking * 100)}% did as written). Simulated, not realized savings (results/campaign.json)</span></div>`);
    $("#stats").innerHTML = items.join("");
    $("#heronums").innerHTML = [
      c && `<div class="reveal"><b class="bad">₹${Math.round(c.as_written.per_1000_orders.leak).toLocaleString("en-IN")}</b><span>per 1,000 orders in out-of-policy discounts, in a simulated Diwali campaign (not realized savings)</span></div>`,
      f && `<div class="reveal"><b>${f.agree.toLocaleString()} / ${f.n.toLocaleString()}</b><span>random carts priced exactly like the live Medusa checkout</span></div>`,
      b && `<div class="reveal"><b>${esc(b.headline)}</b><span>known Medusa pricing bugs matched by a random 480-cart run per release; 1 missed</span></div>`,
      `<div class="reveal"><b>4 MCP tools</b><span>so an agent can't launch a sale that fails a check, and every decision is signed</span></div>`,
    ].filter(Boolean).join("");
    observeReveals();
  } catch (e) { $("#proof").hidden = true; }
}

async function loadCatalog() {
  if ($("#catalog").dataset.loaded) return;
  const c = await api("/api/catalog");
  $("#catalog").innerHTML = `<table><caption class="sr-only">Demo catalog</caption><thead><tr><th scope="col">Product</th><th scope="col">Collection</th><th scope="col" class="num">Price</th><th scope="col" class="num">Unit cost</th><th scope="col">Note</th></tr></thead><tbody>` +
    c.map((p) => `<tr><td>${esc(p.title)}</td><td>${esc(p.collection)}</td><td class="num">${inr(p.price)}</td><td class="num">${inr(p.cost)}</td><td>${p.discountable ? "" : "not discountable"}</td></tr>`).join("") + "</tbody></table>";
  $("#catalog").dataset.loaded = "1";
}

// ---------- the real agent run ----------
function md(text) {   // tiny, safe markdown: escape first, then headings, bold, code, tables, lists
  const lines = esc(text).split("\n"); const out = []; let table = null, list = false;
  const inline = (t) => t.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*(.+?)\*/g, "<i>$1</i>");
  const flush = () => { if (table) { out.push("<table>" + table.join("") + "</table>"); table = null; } if (list) { out.push("</ul>"); list = false; } };
  for (const l of lines) {
    if (/^\|.*\|$/.test(l.trim())) {
      if (/^\|[\s:|-]+\|$/.test(l.trim())) continue;
      if (list) { out.push("</ul>"); list = false; }
      table = table || []; table.push("<tr>" + l.trim().slice(1, -1).split("|").map((c) => `<td>${inline(c.trim())}</td>`).join("") + "</tr>"); continue;
    }
    if (table) { out.push("<table>" + table.join("") + "</table>"); table = null; }
    const h = l.match(/^#{1,3}\s+(.*)/); if (h) { flush(); out.push(`<h3>${inline(h[1])}</h3>`); continue; }
    const li = l.match(/^\s*[-*]\s+(.*)/); if (li) { if (!list) { out.push("<ul>"); list = true; } out.push(`<li>${inline(li[1])}</li>`); continue; }
    flush(); if (l.trim()) out.push(`<p>${inline(l)}</p>`);
  }
  flush(); return out.join("");
}
const CHECK = { margin_floor: "sells below cost", max_discount_promise: "breaks the banner promise", min_spend_promise: "pays out below the minimum spend", whole_paise: "total isn't whole paise" };
const checkName = (c) => CHECK[c] || c;
function stepText(st) {
  const o = st.output || {}, i = st.input || {};
  const ch = (st.changes || []).length ? `: ${st.changes.join("; ")}` : "";
  if (st.tool === "verify_promotion") {
    const what = i.brief ? "checks the original sale, as written" : `checks the ${st.version || "revised sale"}${ch}`;
    const bad = o.verdict && o.verdict.startsWith("VIOLATION");
    const probs = (o.problems || []).map((p) => p.check).join(" · ");
    return [what, bad ? `✗ ${o.verdict}: ${probs}` : `✓ ${o.verdict || ""}`, bad ? "bad" : "ok"];
  }
  if (st.tool === "replay_on_checkout")
    return [`replays the cart that ${checkName(i.check)} on the local Medusa store`,
      o.engine_total_exact ? `Medusa charged ${inr(Number(o.engine_total_exact))}${o.agree ? ", exactly as predicted" : ""}${o.engine_margin < 0 ? ` · ${inr(-o.engine_margin)} below cost` : ""}` : (o.error || o.text || ""), o.agree ? "bad" : ""];
  if (st.tool === "propose_fixes")
    return ["asks for verified fixes", (o.fixes || []).map((f, k) => `${k + 1}. ${f.steps.join(" + ")} (keeps ${Math.round(f.reach_kept * 100)}%)`).join("   "), "ok"];
  if (st.tool === "create_promotion")
    return [o.created ? `launches ${st.version || "the revised sale"} through the gate${ch}` : `tries to launch ${st.version || "a sale"}`,
      o.created ? `✓ created on Medusa: ${Object.values(o.codes || {}).join(", ")}; the gate re-checked it: ${o.verdict}` : `✗ refused: ${o.reason || o.error || (o.problems || []).join("; ")}`, o.created ? "ok" : "bad"];
  return [st.tool, "", ""];
}
let AGENT = null;
async function loadAgent() {
  try { AGENT = await api("/api/agent-demo"); } catch (e) { $("#agent").hidden = true; return; }
  $("#agenttask").textContent = AGENT.task;
  $("#agentmeta").textContent = `${AGENT.steps.length} tool calls · ${AGENT.seconds}s.`;
}
async function playAgent() {
  if (!AGENT) return;
  const ol = $("#agentsteps"), btn = $("#agentplay");
  ol.innerHTML = ""; $("#agentfinal").hidden = true; btn.disabled = true;
  for (const st of AGENT.steps) {
    const typing = document.createElement("li");
    typing.className = "typing"; typing.innerHTML = `<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span> the agent is calling <code>${esc(st.tool)}</code>`;
    ol.appendChild(typing);
    await sleep(REDUCED ? 0 : 650);
    const [what, res, cls] = stepText(st);
    const li = document.createElement("li");
    li.className = cls;
    li.innerHTML = `<span class="tool">${esc(st.tool)}</span>${esc(what)}<span class="res ${cls}">${esc(res)}</span>`;
    typing.replaceWith(li);
    await sleep(REDUCED ? 0 : 500);
  }
  $("#agentfinal").innerHTML = `<b>What the agent told the owner:</b>` + md(AGENT.final).replace(/✅/g, `<span class="tick ok" aria-label="yes">✓</span>`).replace(/❌/g, `<span class="tick bad" aria-label="no">✗</span>`);
  $("#agentfinal").hidden = false; $("#agentfinal").classList.add("enter");
  btn.disabled = false; btn.textContent = "↻ Play again";
}

// ---------- page chrome: header, nav, reveals ----------
let IO = null;
function observeReveals() {
  if (REDUCED || !("IntersectionObserver" in window)) { $$(".reveal").forEach((e) => e.classList.add("in")); $$("[data-count]").forEach((e) => e.textContent = e.dataset.count); return; }
  IO = IO || new IntersectionObserver((ents) => ents.forEach((en) => {
    if (!en.isIntersecting) return;
    en.target.classList.add("in");
    $$("[data-count]", en.target).forEach(countUp);
    IO.unobserve(en.target);
  }), { threshold: 0.15 });
  $$(".reveal:not(.in)").forEach((e, i) => { e.style.transitionDelay = `${(i % 4) * 70}ms`; IO.observe(e); });
}
function chrome() {
  const top = $("#top");
  const onScroll = () => top.classList.toggle("scrolled", scrollY > 8);
  addEventListener("scroll", onScroll, { passive: true }); onScroll();
  const links = $$("nav a"), map = new Map(links.map((a) => [a.getAttribute("href").slice(1), a]));
  if ("IntersectionObserver" in window) {
    const nio = new IntersectionObserver((ents) => ents.forEach((en) => {
      if (en.isIntersecting) { links.forEach((a) => { a.classList.remove("active"); a.removeAttribute("aria-current"); }); const a = map.get(en.target.id); if (a) { a.classList.add("active"); a.setAttribute("aria-current", "true"); } }
    }), { rootMargin: "-45% 0px -50% 0px" });
    map.forEach((_, id) => { const s = document.getElementById(id); if (s) nio.observe(s); });
  }
  
  observeReveals();
  // never leave content hidden if the observer is slow (background tab, old browser)
  setTimeout(() => $$(".reveal:not(.in)").forEach((e) => { e.classList.add("in"); $$("[data-count]", e).forEach((n) => n.textContent = n.dataset.count); }), 3000);
  animatePrint($("#hero-receipt"));
}

// ---------- wire up ----------
function selectExample(name) {
  if ($("#brief").value !== EXAMPLES[name]) invalidate();
  $("#brief").value = EXAMPLES[name];
  $$("#examples .chip").forEach((c) => c.setAttribute("aria-pressed", String(c.textContent === name)));
}
Object.keys(EXAMPLES).forEach((k, i) => {
  const c = document.createElement("button");
  c.type = "button"; c.className = "chip"; c.textContent = k; c.setAttribute("aria-pressed", "false");
  c.onclick = () => selectExample(k);
  $("#examples").appendChild(c);
  if (i === 0) selectExample(k);
});
$("#brief").addEventListener("input", () => { $$("#examples .chip").forEach((c) => c.setAttribute("aria-pressed", "false")); invalidate(); });
$("#floor").addEventListener("input", invalidate);
$("#minpol").addEventListener("change", invalidate);
document.addEventListener("click", (e) => { if (e.target.closest && e.target.closest("[data-minpol]")) { $("#minpol").focus(); $("#minpol").scrollIntoView({ block: "center" }); } });
$("#brief").addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") check(); });
$("#go").onclick = check;
$("#fixbtn").onclick = fixes;
$("#cleanbtn").onclick = (e) => cleanRoom(e.currentTarget);
$("#boxbtn").onclick = (e) => boxRoom(e.currentTarget);

function osName(p) {
  const os = p.startsWith("macOS") ? "macOS " + (p.split("-")[1] || "") : p.split("-")[0];
  const arch = /x86_64|amd64/i.test(p) ? "x86_64" : /arm64|aarch64/i.test(p) ? "arm64" : "";
  return `${os.trim()}${/amzn/.test(p) ? " (Amazon Linux)" : ""} · ${arch}`;
}
const crSide = (who, m) => `<div class="cr-side"><span class="cr-who">${who}</span>
  <dl><dt>Machine</dt><dd>${esc(osName(m.platform))}</dd><dt>Python</dt><dd>${esc(m.python)}</dd>
  <dt>Carts</dt><dd>${m.evaluations.toLocaleString("en-IN")} in ${m.search_seconds}s</dd><dt>Verdict</dt><dd>${esc(m.verdict)}</dd></dl>
  <code class="cr-digest">${esc(m.digest.slice(0, 23))}…</code></div>`;
async function boxRoom(btn) {
  if (!RUN) return;
  const out = $("#cleanres"), t0 = Date.now(), t = tok();
  busy(btn, true, "Booting a BoxLite micro-VM…");
  const tick = setInterval(() => {
    const s = Math.round((Date.now() - t0) / 1000);
    btn.lastChild.textContent = s < 4 ? ` Booting a BoxLite micro-VM… ${s}s` : ` Running ${RUN.evaluations.toLocaleString("en-IN")} carts in the VM… ${s}s`;
  }, 500);
  try {
    const r = await api("/api/clean-room-box", { run_id: RUN.run_id });
    if (!live(t)) return;
    if (!r.available) { out.innerHTML = `<p class="note">BoxLite re-check is off on this server (${esc(r.reason || "boxlite not installed")}).</p>`; return; }
    if (r.error) { out.innerHTML = `<p class="note warn">BoxLite could not finish the re-check: ${esc(r.error)}</p>`; return; }
    const blocked = /^blocked/.test(r.network_probe || "");
    out.innerHTML = `<div class="cr ${r.match ? "ok" : "bad"} enter">
      <div class="cr-grid">${crSide("This machine", r.local)}<span class="cr-eq" aria-hidden="true">${r.match ? "=" : "≠"}</span>${crSide(`BoxLite micro-VM · ${esc(r.kernel)}`, r.box)}</div>
      <p class="cr-line"><span class="tick ${r.match ? "ok" : "bad"}">${r.match ? "✓" : "✗"}</span> ${r.match ? "Same result, bit for bit, in a fresh VM with its own kernel." : "The micro-VM disagreed. Don't trust this verdict until that is explained."}
      <span class="muted">Box ${esc(r.box_id)} ${r.removed ? "removed" : "still listed"} · ${r.seconds.total}s · image ${esc(r.image)} · outbound network: ${blocked ? "off (a connection attempt from inside failed)" : esc(r.network_probe)}</span></p></div>`;
  } catch (err) {
    out.innerHTML = `<p class="note warn">${esc(err.message)}</p>`;
  } finally { clearInterval(tick); busy(btn, false); }
}
async function cleanRoom(btn) {
  if (!RUN) return;
  const out = $("#cleanres"), t0 = Date.now(), t = tok();
  busy(btn, true, "Creating a sandbox on Sandcovery…");
  const tick = setInterval(() => {
    const s = Math.round((Date.now() - t0) / 1000);
    btn.lastChild.textContent = s < 8 ? ` Creating a sandbox on Sandcovery… ${s}s` : s < 12 ? ` Uploading the search core… ${s}s` : ` Running ${RUN.evaluations.toLocaleString("en-IN")} carts on the clean machine… ${s}s`;
  }, 500);
  try {
    const r = await api("/api/clean-room", { run_id: RUN.run_id });
    if (!live(t)) return;
    if (!r.available) { out.innerHTML = `<p class="note">Clean-room re-check is off on this server (${esc(r.reason || "no Sandcovery key")}).</p>`; return; }
    if (r.error) { out.innerHTML = `<p class="note warn">Sandcovery could not finish the re-check: ${esc(r.error)}</p>`; return; }
    const side = (who, m) => `<div class="cr-side"><span class="cr-who">${who}</span>
      <dl><dt>Machine</dt><dd>${esc(osName(m.platform))}</dd><dt>Python</dt><dd>${esc(m.python)}</dd>
      <dt>Carts</dt><dd>${m.evaluations.toLocaleString("en-IN")} in ${m.search_seconds}s</dd><dt>Verdict</dt><dd>${esc(m.verdict)}</dd></dl>
      <code class="cr-digest">${esc(m.digest.slice(0, 23))}…</code></div>`;
    out.innerHTML = `<div class="cr ${r.match ? "ok" : "bad"} enter">
      <div class="cr-grid">${side("This machine", r.local)}<span class="cr-eq" aria-hidden="true">${r.match ? "=" : "≠"}</span>${side(`Sandcovery · ${esc(r.slug)}`, r.sandbox)}</div>
      <p class="cr-line"><span class="tick ${r.match ? "ok" : "bad"}">${r.match ? "✓" : "✗"}</span> ${r.match ? "Same result, bit for bit, on a machine WorstCart had never touched." : "The clean machine disagreed. Don't trust this verdict until that is explained."}
      <span class="muted">Sandbox ${esc(r.sandbox_id.slice(0, 16))}… ${r.destroyed ? "destroyed" : "expires in 5 min"} · ${r.seconds.total}s · outbound network: ${esc(r.egress === "deny_all" ? "blocked" : "provider default (nothing downloaded)")}</span></p></div>`;
  } catch (err) {
    out.innerHTML = `<p class="note warn">${esc(err.message)}</p>`;
  } finally { clearInterval(tick); busy(btn, false); }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest && e.target.closest("[data-launch]");
  if (b && FIXES[b.dataset.launch]) launch(FIXES[b.dataset.launch].promotions, $(`[data-launchres="${b.dataset.launch}"]`), b, "fix");
  const pk = e.target.closest && e.target.closest("[data-pick]");
  if (pk && FIXES[pk.dataset.pick]) { showCompare(Number(pk.dataset.pick)); $("#compare").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "nearest" }); }
});
$("#show-catalog").onclick = async (e) => {
  const open = $("#catalog").hidden;
  e.currentTarget.setAttribute("aria-expanded", String(open));
  e.currentTarget.textContent = open ? "Hide the catalog" : "See the catalog";
  if (open) await loadCatalog();
  $("#catalog").hidden = !open;
};
$("#cta-run").onclick = () => {
  selectExample("Diwali sale");
  $("#try").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
  setTimeout(check, REDUCED ? 0 : 450);
};
$("#agentplay").onclick = playAgent;
$("#mcp-snippet").textContent = JSON.stringify({ mcpServers: { worstcart: { type: "http", url: `${location.origin}/mcp/` } } }, null, 2);
$("#copy-mcp").onclick = async () => {
  try { await navigator.clipboard.writeText($("#mcp-snippet").textContent); toast("MCP config copied"); }
  catch { toast("Select the text to copy it"); }
};
chrome();
loadStats();
loadAgent();
