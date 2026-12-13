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

const $ = (s) => document.querySelector(s);
const inr = (x) => "₹" + Number(x).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
let RUN = null;

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || j.detail || r.statusText);
  return j;
}

function linesTable(f) {
  const rows = f.lines.map((l) => `<tr><td>${l.qty} × ${esc(l.title)}</td><td class="num">${inr(l.line_subtotal)}</td>
    <td class="num">−${inr(l.line_discount)}</td><td class="num">${inr(l.line_total)}</td></tr>`).join("");
  return `<table class="lines"><tr><th>Cart (${f.items} item${f.items > 1 ? "s" : ""})</th><th class="num">Price</th><th class="num">Discount</th><th class="num">Pays</th></tr>${rows}
    <tr><td><b>Total</b></td><td class="num">${inr(f.item_subtotal)}</td><td class="num">−${inr(f.discount_total)}</td><td class="num"><b>${inr(f.total)}</b></td></tr></table>`;
}

function findingCard(pair, i) {
  const s = pair.smallest, w = pair.worst;
  const id = `f${i}`;
  return `<div class="card finding ${s.side === "engine" ? "engine" : ""}" id="${id}">
    <div class="fhead"><div><span class="badge">${s.side === "engine" ? "checkout engine" : s.side === "shopper" ? "shopper promise" : "merchant loss"}</span>
      <h3 style="margin-top:6px">${esc(s.label)}</h3></div>
      <div class="amount" data-amt>${esc(s.amount_text)}</div></div>
    <div class="msg" data-msg>${esc(s.message)}</div>
    <div data-table>${linesTable(s)}</div>
    <div class="muted" style="font-size:12.5px;margin-top:4px">Showing the <b data-which>smallest</b> cart that breaks it.
      <span class="toggle" data-toggle>Show the worst cart found (${w.items} items, ${esc(w.amount_text)})</span></div>
    <div class="replay"><button data-replay>Replay on the real checkout</button><span data-res></span></div>
  </div>`;
}

function render(run) {
  RUN = run;
  $("#out").classList.remove("hidden");
  const bad = run.findings.filter((f) => f.worst.side !== "engine");
  const eng = run.findings.filter((f) => f.worst.side === "engine");
  const v = $("#verdict");
  if (bad.length) {
    v.className = "verdict bad";
    v.innerHTML = `This sale fails ${bad.length} check${bad.length > 1 ? "s" : ""}.<small>WorstCart searched ${run.evaluations.toLocaleString()} carts in ${run.search_seconds}s and found the exact carts below.</small>`;
  } else if (run.reading && run.reading.status === "uncertain") {
    v.className = "verdict warn";
    v.innerHTML = `Needs review: WorstCart could not fully read this brief, so it will not call the sale safe.<small>Check the promotions below, rephrase the lines listed, or pass exact promotions over the API/MCP.</small>`;
  } else {
    v.className = "verdict ok";
    v.innerHTML = `No merchant or shopper violation within bounds.<small>${esc(run.bounds)}${eng.length ? " · engine notes below" : ""}</small>`;
  }
  $("#reader").textContent = `(read by ${run.reader}${String(run.reader).startsWith("pattern") ? ": a best-effort fallback, check the promotions below match your sale" : ""})`;
  const ur = (run.reading && run.reading.unread) || [];
  $("#unread").innerHTML = ur.length ? `<b>Not fully read</b> (any offer, amount or limit on these lines is not represented exactly below):<ul>${ur.map((l) => `<li>“${esc(l)}”</li>`).join("")}</ul>` : "";
  $("#unread").classList.toggle("hidden", !ur.length);
  $("#promos").innerHTML = run.promotions.map((p) => `<li>${esc(p.summary)}${p.promise ? `<div class="src">from: “${esc(p.promise)}”</div>` : ""}</li>`).join("") || "<li>No promotions found in the brief.</li>";
  const sp = run.spec, bits = [];
  bits.push(`margin floor ${sp.margin_floor_pct ?? 0}%`);
  if (sp.max_discount_pct != null) bits.push(`banner promise: at most ${sp.max_discount_pct}% off`);
  if (sp.min_spend_after_discount) bits.push("minimum-spend offers must be met by what the shopper pays");
  $("#spec").innerHTML = "Checks: " + bits.map(esc).join(" · ") + (sp.notes.length ? "<br>" + sp.notes.map(esc).join("<br>") : "");
  $("#findings").innerHTML = (run.findings.length ? `<h2 style="margin:18px 2px 0">3 · The carts that break it</h2>` : "") + run.findings.map(findingCard).join("");
  run.findings.forEach((pair, i) => wireFinding(pair, i));
  $("#fixcard").classList.toggle("hidden", !bad.length);
  $("#fixes").innerHTML = "";
  $("#bounds").textContent = `Verdict scope: ${run.bounds}. ${run.classes} product classes.`;
}

function wireFinding(pair, i) {
  const el = $(`#f${i}`);
  let which = "smallest";
  el.querySelector("[data-toggle]").onclick = () => {
    which = which === "smallest" ? "worst" : "smallest";
    const f = pair[which], o = pair[which === "smallest" ? "worst" : "smallest"];
    el.querySelector("[data-table]").innerHTML = linesTable(f);
    el.querySelector("[data-amt]").textContent = f.amount_text;
    el.querySelector("[data-msg]").textContent = f.message;
    el.querySelector("[data-which]").textContent = which;
    el.querySelector("[data-toggle]").textContent = `Show the ${which === "smallest" ? "worst cart found" : "smallest cart"} (${o.items} items, ${o.amount_text})`;
    el.querySelector("[data-res]").innerHTML = "";
  };
  el.querySelector("[data-replay]").onclick = async (e) => {
    const b = e.target, res = el.querySelector("[data-res]");
    b.disabled = true; res.innerHTML = `<span class="spinner"></span> creating the promotions on Medusa and checking out this cart…`;
    try {
      const r = await api("/api/replay", { run_id: RUN.run_id, kind: pair.smallest.kind, which });
      if (r.error) throw new Error(r.error);
      const margin = r.engine_margin < 0 ? ` · loses <b>${inr(-r.engine_margin)}</b> against cost` : "";
      res.innerHTML = `<span class="replayres ${r.agree ? "ok" : "bad"}">${r.agree ? "✓" : "✗"} ${esc(r.engine)} charged <b>${esc(r.engine_total_exact)}</b>
        ${r.agree ? "— exactly what WorstCart predicted" : `— WorstCart predicted ${inr(r.model_total)}`}${margin}
        <span class="muted"> · cart ${esc(r.cart_id.slice(-8))}, ${r.seconds}s</span></span>`;
    } catch (err) {
      res.innerHTML = `<span class="replayres bad">${esc(err.message)}</span>`;
    } finally { b.disabled = false; }
  };
}

async function check() {
  const b = $("#go");
  b.disabled = true; b.innerHTML = `<span class="spinner"></span> Searching carts…`;
  try {
    const floor = Number($("#floor").value || 0);
    render(await api("/api/check", { brief: $("#brief").value, spec: { margin_floor_pct: floor } }));
    $("#verdict").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) { alert(e.message); }
  finally { b.disabled = false; b.textContent = "Find the worst cart"; }
}

async function fixes() {
  const b = $("#fixbtn");
  b.disabled = true; $("#fixes").innerHTML = `<p><span class="spinner"></span> Trying edits and re-proving each one…</p>`;
  try {
    const r = await api("/api/fixes", { run_id: RUN.run_id });
    FIXES = r.fixes;
    $("#fixes").innerHTML = (r.fixes.length ? r.fixes.map((f, i) => `<div class="fix"><b>Option ${i + 1}:</b> ${f.steps.map(esc).join(" + ")}
        <div>Keeps <span class="reach">${Math.round(f.reach_kept * 100)}%</span> of the discount shoppers get on everyday baskets · passes every check (${esc(f.verified_bounds)})</div>
        <div class="replay"><button data-launch="${i}">Launch this fix through the gate</button><span data-launchres="${i}"></span></div></div>`).join("")
      : "<p>No safe edit found within the search depth.</p>") +
      `<div class="advice"><b>${r.advice_by === "claude" ? "Claude's advice" : "Recommendation"}:</b> ${esc(r.advice)}</div>
       <div class="muted" style="font-size:12.5px;margin-top:6px">${r.seconds}s · unit costs are never sent to the AI</div>`;
  } catch (e) { $("#fixes").innerHTML = `<p>${esc(e.message)}</p>`; }
  finally { b.disabled = false; }
}

async function loadStats() {
  try {
    const s = await api("/api/stats");
    const items = [];
    if (s["fidelity-1000"]) {
      const f = s["fidelity-1000"];
      items.push(`<div class="stat"><b>${f.agree.toLocaleString()} / ${f.n.toLocaleString()}</b><span>random carts priced identically by WorstCart and the live Medusa ${esc(f.medusa_version)} checkout (95% CI ${(f.wilson95[0] * 100).toFixed(1)}–100%)</span></div>`);
    }
    if (s.benchmark) {
      const b = s.benchmark;
      items.push(`<div class="stat"><b>${esc(b.headline)}</b><span>${esc(b.subline)}</span></div>`);
    }
    items.push(`<div class="stat"><b>0 / 120</b><span>wrong answers when searching product classes vs brute force over every product (property test in CI)</span></div>`);
    const A = s["agent-sales-withcost"], B = s["agent-sales-nocost"];
    if (A && B) items.push(`<div class="stat"><b>0 false alarms</b><span>on ${A.checked + B.checked} sales written blind by an AI marketing agent told the owner's rules (${A.sales_breaking_a_rule + B.sales_breaking_a_rule} broke a rule). The study exposed one false-alarm class, now fixed.</span></div>`);
    $("#stats").innerHTML = items.join("");
    const f = s["fidelity-1000"], b = s.benchmark, c = s.campaign && s.campaign.scenarios && s.campaign.scenarios.base;
    $("#heronums").innerHTML = [
      c && `<div><b class="bad">₹${Math.round(c.as_written.per_1000_orders.leak).toLocaleString("en-IN")}</b><span>per 1,000 orders in discounts the owner's own rules don't allow, from the Diwali sale (simulated campaign; ${Math.round(c.as_written.share_breaking * 100)}% of orders break a rule)</span></div>`,
      f && `<div><b>${f.agree.toLocaleString()} / ${f.n.toLocaleString()}</b><span>random carts priced exactly like the live Medusa checkout</span></div>`,
      b && `<div><b>${esc(b.headline)}</b><span>known Medusa pricing bugs found blind, 2 still open in the latest release</span></div>`,
      `<div><b>4 MCP tools</b><span>so an AI agent cannot launch a sale that fails</span></div>`,
    ].filter(Boolean).join("");
  } catch (e) { $("#proof").classList.add("hidden"); }
}

async function loadCatalog() {
  const c = await api("/api/catalog");
  $("#catalog").innerHTML = `<table><tr><th>Product</th><th>Collection</th><th class="num">Price</th><th class="num">Unit cost</th><th></th></tr>` +
    c.map((p) => `<tr><td>${esc(p.title)}</td><td>${esc(p.collection)}</td><td class="num">${inr(p.price)}</td><td class="num">${inr(p.cost)}</td><td>${p.discountable ? "" : "not discountable"}</td></tr>`).join("") + "</table>";
}

Object.keys(EXAMPLES).forEach((k, i) => {
  const c = document.createElement("span");
  c.className = "chip"; c.textContent = k;
  c.onclick = () => { $("#brief").value = EXAMPLES[k]; };
  $("#examples").appendChild(c);
  if (i === 0) $("#brief").value = EXAMPLES[k];
});
$("#go").onclick = check;
$("#fixbtn").onclick = fixes;

let FIXES = [];
async function launch(promotions, el, btn) {
  btn.disabled = true; el.innerHTML = `<span class="spinner"></span> the gate re-checks every cart before creating anything…`;
  try {
    const o = await api("/api/gate", { run_id: RUN.run_id, promotions });
    const rc = o.receipt ? ` <span class="muted" title="Wellknown Signed task receipts v1 · key at /.well-known/worstcart-receipt-key.json">· signed receipt ${esc(o.receipt.hash.slice(0, 12))}…</span>` : "";
    if (o.created) el.innerHTML = `<span class="replayres ok">✓ Gate passed: created on Medusa as ${esc(Object.values(o.codes).join(", "))}. ${esc(o.demo_note || "")}</span>${rc}`;
    else {
      const p = (o.problems || [])[0] || {};
      el.innerHTML = `<span class="replayres bad">✗ Refused by the gate. ${p.check ? `${esc(p.check)} — cart ${esc(JSON.stringify(p.smallest_cart))}: ${esc(p.smallest_cart_problem)}` : esc(o.error || (o.problems || []).join("; "))}</span>${rc}`;
    }
  } catch (e) { el.innerHTML = `<span class="replayres bad">${esc(e.message)}</span>`; }
  finally { btn.disabled = false; }
}
$("#gatebtn").onclick = (e) => launch(null, $("#gateres"), e.target);
document.addEventListener("click", (e) => {
  const i = e.target.getAttribute && e.target.getAttribute("data-launch");
  if (i !== null && i !== undefined && FIXES[i]) launch(FIXES[i].promotions, document.querySelector(`[data-launchres="${i}"]`), e.target);
});
$("#show-catalog").onclick = (e) => { e.preventDefault(); $("#catalog").classList.toggle("hidden"); loadCatalog(); };
loadStats();

// ---- the real agent run -------------------------------------------------------------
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

function stepText(st) {
  const o = st.output || {}, i = st.input || {};
  if (st.tool === "verify_promotion") {
    const what = i.brief ? "the owner's sale, as written" : `a revised sale (${(i.promotions || []).length} promotions)`;
    const bad = o.verdict && o.verdict.startsWith("VIOLATION");
    const probs = (o.problems || []).map((p) => `${p.check}: ${JSON.stringify(p.smallest_cart)}`).join(" · ");
    return [`checks ${what}`, bad ? `✗ ${o.verdict} — ${probs}` : `✓ ${o.verdict || ""}`, bad ? "bad" : "ok"];
  }
  if (st.tool === "replay_on_checkout")
    return [`replays the failing cart for “${i.check}” on live Medusa`,
            o.engine_total_exact ? `Medusa charged ${o.engine_total_exact}${o.agree ? " — exactly as predicted" : ""}${o.engine_margin < 0 ? ` · ₹${(-o.engine_margin).toFixed(2)} below cost` : ""}` : (o.error || o.text || ""), o.agree ? "bad" : ""];
  if (st.tool === "propose_fixes")
    return ["asks for verified fixes", (o.fixes || []).map((f, k) => `${k + 1}. ${f.steps.join(" + ")} (keeps ${Math.round(f.reach_kept * 100)}%)`).join("  "), "ok"];
  if (st.tool === "create_promotion")
    return [o.created ? "launches the revised sale through the gate" : "tries to launch",
            o.created ? `✓ created on Medusa: ${Object.values(o.codes || {}).join(", ")} — gate re-checked: ${o.verdict}` : `✗ refused: ${o.reason || o.error || (o.problems || []).join("; ")}`, o.created ? "ok" : "bad"];
  return [st.tool, "", ""];
}

let AGENT = null;
async function loadAgent() {
  try { AGENT = await api("/api/agent-demo"); } catch (e) { $("#agent").classList.add("hidden"); return; }
  $("#agenttask").textContent = AGENT.task;
  $("#agentmeta").textContent = `· ${AGENT.steps.length} tool calls · ${AGENT.seconds}s`;
}
async function playAgent() {
  if (!AGENT) return;
  const ol = $("#agentsteps"); ol.innerHTML = ""; $("#agentfinal").classList.add("hidden");
  $("#agentplay").disabled = true;
  for (const st of AGENT.steps) {
    const [what, res, cls] = stepText(st);
    const li = document.createElement("li");
    li.innerHTML = `<span class="tool">${esc(st.tool)}</span> — ${esc(what)}<span class="res ${cls}">${esc(res)}</span>`;
    ol.appendChild(li);
    await new Promise((r) => setTimeout(r, 900));
  }
  $("#agentfinal").innerHTML = `<b>What the agent told the owner:</b>` + md(AGENT.final);
  $("#agentfinal").classList.remove("hidden");
  $("#agentplay").disabled = false; $("#agentplay").textContent = "Play again";
}
$("#agentplay").onclick = playAgent;
loadAgent();
