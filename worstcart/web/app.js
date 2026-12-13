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
};

// ---------- helpers ----------
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const inr = (x) => (x < 0 ? "−₹" : "₹") + Math.abs(Number(x)).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
let RUN = null, FIXES = [];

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
  else { btn.disabled = false; btn.removeAttribute("aria-busy"); if (btn.dataset.label) btn.innerHTML = btn.dataset.label; }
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
function stampFor(f) {
  if (f.side === "engine") return ["Engine bug", "engine"];
  if (f.kind === "margin_floor") return [f.margin < 0 ? "Below cost" : "Under floor", ""];
  if (f.kind === "max_discount_promise") return ["Promise broken", ""];
  if (f.kind === "min_spend_promise") return ["Minimum not met", ""];
  return ["Rule broken", ""];
}
function receiptHTML(f, title, print = true) {
  const rows = [];
  rows.push(`<div class="r-head"><b>${esc(title)}</b><span>${f.items} item${f.items > 1 ? "s" : ""} · found by ${esc(f.found_by || "search")}</span></div>`);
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
  if (f.kind === "min_spend_promise") return f.message.replace(/^(\S+) promises/, "The offer $1 promises");
  if (f.side === "engine") return `Medusa's total is ${f.total_exact}: not a whole number of paise, so what is charged depends on rounding.`;
  return f.message;
}

function findingCard(pair, i) {
  const s = pair.smallest, eng = s.side === "engine";
  const badge = eng ? "checkout engine" : s.side === "shopper" ? "shopper promise" : "merchant loss";
  return `<article class="finding enter ${eng ? "engine" : ""}" id="f${i}" style="animation-delay:${i * 90}ms" aria-labelledby="f${i}-h">
    <div class="f-top"><div><span class="badge">${badge}</span><h3 id="f${i}-h">${esc(s.label)}</h3></div>
      <div class="amount" data-amt>${esc(s.amount_text)}</div></div>
    <p class="msg" data-msg>${esc(plain(s))}</p>
    <div data-rcpt>${receiptHTML(s, "SMALLEST CART")}</div>
    <div class="f-actions">
      <div class="seg" role="group" aria-label="Which cart to show">
        <button type="button" aria-pressed="true" data-which="smallest">Smallest · ${s.items}</button>
        <button type="button" aria-pressed="false" data-which="worst">Worst found · ${pair.worst.items}</button>
      </div>
      <button class="btn primary" data-replay>Replay on Medusa <span aria-hidden="true">→</span></button>
    </div>
    <div data-res aria-live="polite"></div>
  </article>`;
}

function render(run) {
  RUN = run; FIXES = [];
  $("#out").hidden = false;
  const bad = run.findings.filter((f) => f.worst.side !== "engine");
  const eng = run.findings.filter((f) => f.worst.side === "engine");
  const v = $("#verdict");
  let say;
  if (bad.length) {
    v.className = "verdict bad enter";
    say = `This sale fails ${bad.length} check${bad.length > 1 ? "s" : ""}.`;
    v.innerHTML = `<span class="v-ico" aria-hidden="true">✗</span><div><h2>${say}</h2><p>WorstCart searched <b>${run.evaluations.toLocaleString("en-IN")}</b> carts in <b>${run.search_seconds}s</b> and found the exact carts below${eng.length ? `, plus ${eng.length} checkout-engine note${eng.length > 1 ? "s" : ""}` : ""}.</p></div>`;
  } else if (run.reading && run.reading.status === "uncertain") {
    v.className = "verdict warn enter";
    say = "Needs review: WorstCart could not fully read this sale, so it won't call it safe.";
    v.innerHTML = `<span class="v-ico" aria-hidden="true">?</span><div><h2>${say}</h2><p>Check the promotions below, rephrase the lines listed, or pass exact promotions over the API or MCP.</p></div>`;
  } else {
    v.className = "verdict ok enter";
    say = "No merchant or shopper rule is broken within bounds.";
    v.innerHTML = `<span class="v-ico" aria-hidden="true">✓</span><div><h2>${say}</h2><p>${esc(run.bounds)}${eng.length ? " · checkout-engine notes below" : ""}</p></div>`;
  }
  const pattern = String(run.reader).startsWith("pattern");
  $("#reader").textContent = `· read by ${run.reader}${pattern ? " (best-effort fallback: check these match your sale)" : ""}`;
  const ur = (run.reading && run.reading.unread) || [];
  $("#unread").innerHTML = ur.length ? `<b>Not fully read.</b> Any offer, amount or limit on these lines is not represented exactly below:<ul>${ur.map((l) => `<li>“${esc(l)}”</li>`).join("")}</ul>` : "";
  $("#unread").hidden = !ur.length;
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
  order.forEach(([p, i]) => {
    if (p.smallest.side === "engine" && !engHead) { engHead = true; html += `<h3 class="eng-head">Checkout-engine notes <span class="muted">Medusa behaviour worth knowing, not a broken rule of yours</span></h3>`; }
    html += findingCard(p, i);
  });
  $("#findings").innerHTML = html;
  run.findings.forEach((pair, i) => { wireFinding(pair, i); animatePrint($(`#f${i} .receipt`)); });
  $("#fixcard").hidden = !bad.length;
  $("#fixes").innerHTML = ""; $("#gateres").innerHTML = ""; $("#cleanres").innerHTML = "";
  $("#bounds").textContent = `Verdict scope: ${run.bounds}. ${run.classes} product classes.`;
  DONE.clear(); markDone("read"); markDone("search");
  if (!bad.length) flow(["read", "search"], null);
  return say;
}

function wireFinding(pair, i) {
  const el = $(`#f${i}`);
  let which = "smallest";
  $$(".seg button", el).forEach((b) => b.onclick = () => {
    if (b.dataset.which === which) return;
    which = b.dataset.which;
    withTransition(() => {
      const f = pair[which];
      $$(".seg button", el).forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.which === which)));
      $("[data-rcpt]", el).innerHTML = receiptHTML(f, which === "smallest" ? "SMALLEST CART" : "WORST CART FOUND", false);
      $("[data-amt]", el).textContent = f.amount_text;
      $("[data-msg]", el).textContent = plain(f);
      $("[data-res]", el).innerHTML = "";
    });
  });
  $("[data-replay]", el).onclick = async (e) => {
    const b = e.currentTarget, res = $("[data-res]", el);
    busy(b, true, "Checking out on Medusa…");
    res.innerHTML = `<div class="replayres"><span class="spinner" aria-hidden="true"></span><span>Creating these promotions on the live Medusa store and checking out this exact cart…</span></div>`;
    try {
      const r = await api("/api/replay", { run_id: RUN.run_id, kind: pair.smallest.kind, which });
      if (r.error) throw new Error(r.error);
      const loss = r.engine_margin < 0 ? ` · loses <b>${inr(-r.engine_margin)}</b> against cost` : "";
      res.innerHTML = `<div class="replayres ${r.agree ? "ok" : "bad"} enter"><span class="ri" aria-hidden="true">${r.agree ? "✓" : "✗"}</span><div>
        <b>${esc(r.engine)} charged ${inr(Number(r.engine_total_exact))}</b> ${r.agree ? "— exactly what WorstCart predicted" : `— WorstCart predicted ${inr(r.model_total)}`}${loss}
        <small>unrounded engine total ${esc(r.engine_total_exact)} · live cart …${esc(String(r.cart_id).slice(-8))} · ${r.seconds}s</small></div></div>`;
      if (r.agree) { const rc = $(".receipt", el); if (rc && !$(".verified", rc)) rc.insertAdjacentHTML("beforeend", `<div class="stamp ok verified" aria-hidden="true">Medusa agrees</div>`); markDone("prove"); toast("Medusa agrees, to the paisa"); }
    } catch (err) {
      res.innerHTML = `<div class="replayres bad" role="alert"><span class="ri" aria-hidden="true">!</span><div>${esc(err.message)}<small>Is the local Medusa store running?</small></div></div>`;
    } finally { busy(b, false); }
  };
}

async function check() {
  const b = $("#go"), st = $("#status");
  busy(b, true, "Working…");
  flow([], "read");
  st.innerHTML = `<span class="spinner" aria-hidden="true"></span> Reading the sale…`;
  const t1 = setTimeout(() => { st.innerHTML = `<span class="spinner" aria-hidden="true"></span> Searching every cart up to 8 items, then deeper…`; flow(["read"], "search"); }, 900);
  try {
    const floor = Number($("#floor").value || 0);
    const run = await api("/api/check", { brief: $("#brief").value, spec: { margin_floor_pct: floor } });
    clearTimeout(t1);
    const say = render(run);
    st.textContent = `Done. ${say}`;
    const v = $("#verdict");
    v.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
    v.focus({ preventScroll: true });
  } catch (e) {
    clearTimeout(t1); flow([], null);
    st.innerHTML = `<span role="alert" style="color:var(--red-ink)">Couldn't check this sale: ${esc(e.message)}</span>`;
  } finally { busy(b, false); }
}

// ---------- fixes + gate ----------
async function fixes() {
  const b = $("#fixbtn");
  busy(b, true, "Re-proving edits…");
  $("#fixes").innerHTML = `<div class="replayres"><span class="spinner" aria-hidden="true"></span><span>Trying edits to the sale and re-proving each one with the same search…</span></div>`;
  try {
    const r = await api("/api/fixes", { run_id: RUN.run_id });
    FIXES = r.fixes;
    $("#fixes").innerHTML = (r.fixes.length ? r.fixes.map((f, i) => `<div class="fix enter" style="animation-delay:${i * 90}ms">
        <div class="fix-top"><b>Option ${i + 1}: ${f.steps.map(esc).join(" + ")}</b><span class="reach">${Math.round(f.reach_kept * 100)}%</span></div>
        <div class="meter" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(f.reach_kept * 100)}" aria-label="Share of shopper savings kept"><i data-w="${Math.round(f.reach_kept * 100)}"></i></div>
        <div class="muted small">of the discount shoppers get on everyday baskets is kept</div>
        <div class="ok-line">✓ passes every check (${esc(f.verified_bounds)})</div>
        <div><button class="btn" data-launch="${i}">Launch this fix through the gate</button></div>
        <div data-launchres="${i}" aria-live="polite"></div></div>`).join("")
      : "<p>No safe edit found within the search depth.</p>") +
      `<div class="advice"><b>${r.advice_by === "claude" ? "Claude's advice" : "Recommendation"}:</b> ${esc(r.advice)}
       <div class="muted small" style="margin-top:6px">${r.seconds}s · unit costs are never sent to an AI</div></div>`;
    requestAnimationFrame(() => setTimeout(() => $$("#fixes .meter i").forEach((m) => m.style.width = m.dataset.w + "%"), 60));
    markDone("fix");
  } catch (e) { $("#fixes").innerHTML = `<div class="replayres bad" role="alert"><span class="ri">!</span><div>${esc(e.message)}</div></div>`; }
  finally { busy(b, false); }
}

function ticket(o) {
  const rc = o.receipt;
  const rcHTML = rc ? `<div class="t-rcpt"><span>Signed receipt</span><span class="hash" title="SHA-256 of the canonical receipt body">${esc(rc.hash.slice(0, 16))}…</span>
      <span class="muted">Wellknown task-receipt v1 · Ed25519</span>
      <button class="btn xs" data-verify>Verify signature</button><button class="btn xs" data-tamper>Tamper, then verify</button>
      <span class="vres" data-vres aria-live="polite"></span></div>` : "";
  const who = o.identity ? `<div class="t-who"><span>Caller identity (Wellknown)</span> ${esc(o.identity.reason || "")}${o.identity.policy ? ` · store policy <code>${esc(o.identity.policy)}</code>` : ""}</div>` : "";
  if (o.created) return `<div class="ticket ok"><div class="t-main"><span class="ri" aria-hidden="true">✓</span><div><b>Gate passed: created on Medusa</b>
      <p>${esc(Object.values(o.codes || {}).join(", "))} · re-checked: ${esc(o.verdict || "")}. ${esc(o.demo_note || "")}</p></div></div>${who}${rcHTML}</div>`;
  const p = (o.problems || [])[0] || {};
  const why = p.check ? `${esc(p.check)}: cart ${esc(Object.entries(p.smallest_cart || {}).map(([h, q]) => `${q}× ${h}`).join(", "))} — ${esc(p.smallest_cart_problem)}` : esc(o.reason || o.error || (o.problems || []).join("; "));
  return `<div class="ticket bad"><div class="t-main"><span class="ri" aria-hidden="true">✗</span><div><b>Refused by the gate. Nothing was created.</b><p>${why}</p></div></div>${who}${rcHTML}</div>`;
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
    const t = JSON.parse(JSON.stringify(receipt));
    const h = t.body.task.outputHash; t.body.task.outputHash = h.slice(0, -1) + (h.endsWith("0") ? "1" : "0");
    run(t, "Decision edited by one character");
  };
}
async function launch(promotions, el, btn) {
  busy(btn, true, "Gate re-checking every cart…");
  el.innerHTML = `<div class="replayres"><span class="spinner" aria-hidden="true"></span><span>The gate re-checks every cart before creating anything…</span></div>`;
  try {
    const o = await api("/api/gate", { run_id: RUN.run_id, promotions });
    el.innerHTML = ticket(o);
    wireTicket(el, o.receipt);
    if (o.created) { markDone("gate"); toast("The verified fix passed the gate"); }
  } catch (e) { el.innerHTML = `<div class="replayres bad" role="alert"><span class="ri">!</span><div>${esc(e.message)}</div></div>`; }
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
    items.push(`<div class="stat reveal"><b>20 / 20</b><span>fresh blind sale briefs read exactly by the GPT-5.5 reader, 0 silent misreads; anything it can't map is flagged, never called safe</span></div>`);
    items.push(`<div class="stat reveal"><b>0 / 120</b><span>wrong answers when searching product classes vs brute force over every product (property test in CI)</span></div>`);
    const A = s["agent-sales-withcost"], B = s["agent-sales-nocost"];
    if (A && B) items.push(`<div class="stat reveal"><b>0 false alarms</b><span>on ${A.checked + B.checked} sales written blind by an AI marketing agent told the owner's rules</span></div>`);
    if (c) items.push(`<div class="stat reveal"><b>0 orders</b><span>break a rule with WorstCart's verified fix, across 10,000 simulated Diwali orders (${Math.round(c.as_written.share_breaking * 100)}% did as written)</span></div>`);
    $("#stats").innerHTML = items.join("");
    $("#heronums").innerHTML = [
      c && `<div class="reveal"><b class="bad" data-count="₹${Math.round(c.as_written.per_1000_orders.leak).toLocaleString("en-IN")}">₹0</b><span>per 1,000 orders in discounts the owner's own rules don't allow, in a simulated Diwali campaign</span></div>`,
      f && `<div class="reveal"><b data-count="${f.agree.toLocaleString()} / ${f.n.toLocaleString()}">${f.agree.toLocaleString()} / ${f.n.toLocaleString()}</b><span>random carts priced exactly like the live Medusa checkout</span></div>`,
      b && `<div class="reveal"><b>${esc(b.headline)}</b><span>known Medusa pricing bugs found blind; 2 still open in the latest release</span></div>`,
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
  if (st.tool === "verify_promotion") {
    const what = i.brief ? "checks the owner's sale, as written" : `checks a revised sale (${(i.promotions || []).length} promotions)`;
    const bad = o.verdict && o.verdict.startsWith("VIOLATION");
    const probs = (o.problems || []).map((p) => p.check).join(" · ");
    return [what, bad ? `✗ ${o.verdict}: ${probs}` : `✓ ${o.verdict || ""}`, bad ? "bad" : "ok"];
  }
  if (st.tool === "replay_on_checkout")
    return [`replays the cart that ${checkName(i.check)} on live Medusa`,
      o.engine_total_exact ? `Medusa charged ${inr(Number(o.engine_total_exact))}${o.agree ? ", exactly as predicted" : ""}${o.engine_margin < 0 ? ` · ${inr(-o.engine_margin)} below cost` : ""}` : (o.error || o.text || ""), o.agree ? "bad" : ""];
  if (st.tool === "propose_fixes")
    return ["asks for verified fixes", (o.fixes || []).map((f, k) => `${k + 1}. ${f.steps.join(" + ")} (keeps ${Math.round(f.reach_kept * 100)}%)`).join("   "), "ok"];
  if (st.tool === "create_promotion")
    return [o.created ? "launches the revised sale through the gate" : "tries to launch",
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
$("#brief").addEventListener("input", () => $$("#examples .chip").forEach((c) => c.setAttribute("aria-pressed", "false")));
$("#brief").addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") check(); });
$("#go").onclick = check;
$("#fixbtn").onclick = fixes;
$("#gatebtn").onclick = (e) => launch(null, $("#gateres"), e.currentTarget);
$("#cleanbtn").onclick = (e) => cleanRoom(e.currentTarget);

function osName(p) {
  const os = p.startsWith("macOS") ? "macOS " + (p.split("-")[1] || "") : p.split("-")[0];
  const arch = /x86_64|amd64/i.test(p) ? "x86_64" : /arm64|aarch64/i.test(p) ? "arm64" : "";
  return `${os.trim()}${/amzn/.test(p) ? " (Amazon Linux)" : ""} · ${arch}`;
}
async function cleanRoom(btn) {
  if (!RUN) return;
  const out = $("#cleanres"), t0 = Date.now();
  busy(btn, true, "Creating a sandbox on Sandcovery…");
  const tick = setInterval(() => {
    const s = Math.round((Date.now() - t0) / 1000);
    btn.lastChild.textContent = s < 8 ? ` Creating a sandbox on Sandcovery… ${s}s` : s < 12 ? ` Uploading the search core… ${s}s` : ` Running ${RUN.evaluations.toLocaleString("en-IN")} carts on the clean machine… ${s}s`;
  }, 500);
  try {
    const r = await api("/api/clean-room", { run_id: RUN.run_id });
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
  if (b && FIXES[b.dataset.launch]) launch(FIXES[b.dataset.launch].promotions, $(`[data-launchres="${b.dataset.launch}"]`), b);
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
