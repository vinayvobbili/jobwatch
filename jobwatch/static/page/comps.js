"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: the Comps tab, and About this tab.

// -- comps: opportunities and companies side by side (comps.py), and a ranked suggestion above them. A best
// value in a row is marked with a star; a company's health shows for every column, even one with no job.
// What is compared is kept per browser: null is the default (screening, interviewing and offer).
function pickedNow() {
  try { const v = JSON.parse(remembered("comps.picked", "null")); return Array.isArray(v) ? v : null; } catch { return null; }
}
const compView = { applied: remembered("comps.applied", "") === "1", picked: pickedNow(), editing: null, health: null,
  ranks: null, reveal: false };
function pickSave(list) { compView.picked = list; remember("comps.picked", JSON.stringify(list)); }
const MOST_PLACES = 3;
// "Where it stands": how far along each application is and when it is likely to decide. These rows come first, under
// their own caption, and never feed the order or the score: the suggestion above ranks on what a job is worth if offered.
// Dates are worked out from your tracking; the chance of an offer is the one thing here that you set (a small control).
const STAND_NOTE = "Not part of the order or the score. Dates come from your tracking; the chance of an offer is yours to set.";
const LIKELIHOODS = [["low", "Low"], ["medium", "Medium"], ["high", "High"]];
// A caption under a value, saying where it came from: yours, or worked out.
function srcNote(text, mine) { return h("div", { class: "srcnote" + (mine ? " mine" : "") }, mine ? icon("pencil", 11) : null, text); }
// One part of the pay by the year (a base, bonus, equity or sign-on from payyear.py) as a table cell: its figure, the words as typed
// under it, and how it was worked out on hover. A part with no figure says so plainly, never 0.
function payPartCell(p, starred) {
  if (!p) return null;
  if (p.state === "not given" || (p.part === "base" && p.from === "posted"))
    return h("span", { class: "none", title: p.from === "posted" ? "None kept: the posted pay stands in for the total" : "" }, "not given");
  if (p.state === "not valued")
    return h("div", {}, h("span", { class: "none", title: p.reason }, `not valued (${p.reason})`), p.text ? srcNote(p.text) : null);
  const tip = [p.text && `As said: ${p.text}`, p.detail].filter(Boolean).join(". ");
  return h("div", {}, h("span", { class: starred ? "best" : "", title: (starred ? "Highest of these. " : "") + tip },
    p.label + (p.part === "base" && p.from === "offered" ? " (the offer)" : "")), p.part !== "base" && p.text ? srcNote(p.text) : null);
}
// The total a year or the first year: its figure, and what it adds up (and what was left out as not valued) under it.
function payTotalCell(t, starred, year) {
  if (!year) return null;
  if (!t) return h("span", { class: "none" }, year.total ? "not valued (the sign-on has no figure)" : "not given");
  // cash first: a private company's total is its cash a year, compared as such; the paper beside it is never weighed
  const cash = t.name === "cash a year", paper = cash && year.with_paper;
  return h("div", {}, h("span", { class: starred ? "best" : "", title: (starred ? "Highest of these" : "") + (cash ? (starred ? ", on cash" : "Cash: base + bonus") : "") },
    t.label, cash ? h("small", { class: "cash-tag" }, " cash") : null), srcNote(t.note),
    paper ? h("div", { class: "paper-sum", title: "Base + bonus + the equity's paper value: not cash, a private company's shares can't be sold yet" },
      `${paper.label} with paper equity`) : null);
}
// The equity a year: as payPartCell, plus "paper" at a private company, or a nudge where nobody said public or private.
function equityCell(year) {
  const p = year && year.equity, cell = payPartCell(p);
  if (!cell || !year) return cell;
  if (p.paper) cell.append(srcNote("Paper: can't be sold yet"));
  else if (year.ask_listing) cell.append(h("div", { class: "srcnote ask" }, icon("info", 11),
    "Public or private? Not set, so it counts as cash: set it in Company health"));
  return cell;
}
// Your own read of how likely an offer is. Set by hand and never computed: a tap sets it, a tap on the set one clears it. It
// saves at once; a job has one control in the table and one on its phone card, which are kept in step.
function likelihoodControl(o) {
  const btns = LIKELIHOODS.map(([k, label]) => [k, h("button", { type: "button", "aria-pressed": "false",
    title: `${label}: your estimate of an offer from ${o.company} (tap again to clear)`, onclick: () => pick(k) }, label)]);
  const show = () => btns.forEach(([k, b]) => {
    const on = o.comp.likelihood === k;
    b.classList.toggle("on", on);
    b.setAttribute("aria-pressed", String(on));
  });
  const all = (compView.odds ||= new Map()).get(o.key) || [];
  all.push(show);
  compView.odds.set(o.key, all);
  const pick = k => {
    const was = o.comp.likelihood, next = was === k ? null : k;
    o.comp.likelihood = next;
    all.forEach(f => f());
    // one save at a time per job: two quick taps are answered in the order they were made, so the last one wins
    const saves = compView.saves ||= new Map();
    const save = (saves.get(o.key) || Promise.resolve()).then(async () => {
      try { await api("/api/comp", { key: o.key, likelihood: next || "" }); }
      catch (e) { o.comp.likelihood = was; all.forEach(f => f()); toast("Couldn't save the chance of an offer: " + e.message); }
    });
    saves.set(o.key, save);
    return save;
  };
  show();
  return h("div", { class: "odds" }, h("div", { class: "seg-ctl", role: "group", "aria-label": `Chance of an offer from ${o.company}, your estimate` },
    h("div", { class: "seg-row" }, btns.map(([, b]) => b))), srcNote("Your estimate", true));
}
const COMP_ROWS = [  // [label, the value (text or an element; null for none), the row of d.best to mark]
  ["Stage", o => o.status ? h("span", { class: "stage-plain" }, o.status) : null],
  ["Applied", (o, d) => o.applied_at ? `${fmtDay(o.applied_at, d.today)} · ${relDay(o.applied_at, d.today)}` : null],
  ["Next step", (o, d) => nextLine(o, d.today)],
  ["Next decision", (o, d) => !o.next_date ? null : h("div", {}, `${fmtDay(o.next_date, d.today)} · ${relDay(o.next_date, d.today)}`,
    srcNote(o.next_date_from === "round" ? "From its next scheduled round" : "From its follow-up day"))],
  ["Chance of an offer", o => o.kind === "job" ? likelihoodControl(o) : null],
  // a job posted in forty offices names the first few; the rest are a count, with all of them on hover
  ["Place", o => !o.places.length ? null : o.places.length <= MOST_PLACES ? o.places.join("; ")
    : h("span", { title: o.places.join("; ") }, `${o.places.slice(0, MOST_PLACES).join("; ")} and ${o.places.length - MOST_PLACES} more`)],
  ["Posted pay", o => o.pay || null, "pay"],
  // The pay by the year (o.pay_year, worked out in payyear.py): every part labelled and lined up, the typed words under it, a
  // part with no figure "not given" or "not valued" (never 0), the sign-on apart as one-time and out of the yearly total.
  ["Base (per year)", (o, d) => payPartCell(o.pay_year && o.pay_year.base, (d.best.base || []).includes(o.key))],
  ["Bonus (per year)", o => payPartCell(o.pay_year && o.pay_year.bonus)],
  ["Equity (per year)", o => equityCell(o.pay_year)],
  ["Sign-on (one-time)", o => payPartCell(o.pay_year && o.pay_year.signon)],
  ["Total a year", (o, d) => payTotalCell(o.pay_year && o.pay_year.total, (d.best.total || []).includes(o.key), o.pay_year)],
  ["First year", o => payTotalCell(o.pay_year && o.pay_year.first_year, false, o.pay_year)],
  ["You asked", o => o.comp.asked],
  ["Offered", o => o.comp.offered, "offered"],
  ["Glassdoor", o => !o.comp.glassdoor ? null : !o.glassdoor_url ? o.comp.glassdoor
    : h("a", { class: "paylink", href: o.glassdoor_url, target: "_blank", rel: "noopener noreferrer", "data-src": "glassdoor",
      title: `Open a Glassdoor salary search for ${o.company}, ${o.title} to verify: the figure is the one you entered` },
      o.comp.glassdoor, icon("external", 11))],
  ["Fit", o => o.fit ? `${Math.round(o.fit.score)}/100 · ${o.fit.total === 0 ? "no must-haves found" : `must-haves ${o.fit.met}/${o.fit.total}`}` + (o.fit.stale ? " (stale)" : "") : null, "fit"],
  ["Gaps", o => fitGaps(o.fit).length ? h("div", { class: "gapline" }, gapBullets(gapRows(o.fit, fitGaps(o.fit)), true)) : null],
  ["You know", o => o.contacts.length ? h("div", { class: "kn-cell" },
    o.contacts.map(p => h("div", {}, contactName(p), p.position ? ` (${p.position})` : ""))) : null],
  ["Note", o => o.comp.note],
  ["Role", o => ({ product: "Builds the product", customer: "Customer-facing", internal: "Internal tools" })[o.comp.role] || null],
  ["Career note", o => o.comp.career_note],
  ["Company", o => o.health && [o.health.listing, o.health.stage].filter(Boolean).join(" · ") || null],
  ["Kind", o => ({ tech: "Tech company", consulting: "Consulting", enterprise: "Enterprise" })[o.health?.kind] || null],
  ["Raised", o => o.health?.raised],
  ["Revenue", o => o.health?.revenue],
  ["Headcount", o => o.health?.headcount],
  ["Layoffs", o => o.health?.layoffs],
  ["Rating", o => o.health?.rating],
  ["Risk", o => o.health?.risk],
  ["Sources", o => o.health?.sources ? sourceLinks(o.health.sources) : null],
  ["Health as of", o => !o.health ? null : h("span", { class: o.health.stale ? "stale" : "", title: o.health.stale ? "Older than 90 days (or no date): look it up again" : "" },
    (o.health.as_of ? fmtDay(o.health.as_of, todayIso()) : "no date") + (o.health.stale ? " · stale" : ""))],
];
// Each row's icon and group: where it stands (stage, dates, your estimate) grey and first, then money green, place purple,
// fit and career amber, people and notes blue, the company teal.
const ROW_STYLE = {
  "Stage": ["layers", "stand"], "Applied": ["datecheck", "stand"], "Next step": ["flag", "stand"], "Next decision": ["clock", "stand"],
  "Chance of an offer": ["pencil", "stand"], "Place": ["pin", "process"],
  "Posted pay": ["dollar", "money"], "Base (per year)": ["banknote", "money"], "Bonus (per year)": ["gift", "money"],
  "Equity (per year)": ["pie", "money"], "Sign-on (one-time)": ["badge", "money"], "Total a year": ["trendup", "money"],
  "First year": ["datecheck", "money"], "You asked": ["chat", "money"], "Offered": ["award", "money"], "Glassdoor": ["star", "money"],
  "Fit": ["target", "fit"], "Gaps": ["alert", "fit"], "Role": ["briefcase", "fit"], "Career note": ["bulb", "fit"],
  "You know": ["users", "people"], "Note": ["note", "people"],
  "Company": ["building", "company"], "Kind": ["layers", "company"], "Raised": ["trendup", "company"], "Revenue": ["dollar", "company"],
  "Headcount": ["users", "company"], "Layoffs": ["trenddown", "company"], "Rating": ["star", "company"], "Risk": ["alert", "company"],
  "Sources": ["link", "company"], "Health as of": ["clock", "company"],
};
function rowGroup(label) { return (ROW_STYLE[label] || ["info", "people"])[1]; }
// The table row's classes: its group, and g-first on the first row of each block (a thin rule of the group's colour above it).
function compRowClass(i) { const g = rowGroup(COMP_ROWS[i][0]); return "g-" + g + (i && rowGroup(COMP_ROWS[i - 1][0]) === g ? "" : " g-first"); }
// Whether row i is the first of "Where it stands", which gets a caption of its own above it.
function opensStand(i) { return rowGroup(COMP_ROWS[i][0]) === "stand" && (!i || rowGroup(COMP_ROWS[i - 1][0]) !== "stand"); }
// A row's label: a small tinted chip with its icon (decorative), then the words.
function compLabel(label) {
  const [name, group] = ROW_STYLE[label] || ["info", "people"];
  return h("span", { class: "rowlab g-" + group }, h("i", { class: "rl-chip", "aria-hidden": "true" }, icon(name, 13)), h("span", { class: "rl-txt" }, label));
}
function compValue(o, d, [, get, best]) {
  const v = get(o, d);
  if (v === null || v === undefined || v === "") return h("span", { class: "none" }, "—");
  return best && d.best[best].includes(o.key) && typeof v === "string" ? h("span", { class: "best", title: "Highest of these" }, v) : v;
}
function compActions(o) {
  return h("div", { class: "comp-acts" }, o.kind === "job" ? originLine(o) : null,
    h("div", { style: "display:flex;gap:6px;margin-top:8px;flex-wrap:wrap" },
      o.kind === "job" ? h("button", { class: "btn", onclick: () => { compView.editing = o.key; compView.health = null; render(); } }, icon("pencil", 13), " Pay details") : null,
      h("button", { class: "btn", onclick: () => { compView.health = o.company; compView.editing = null; render(); } }, icon("pencil", 13), " Company health"),
      o.kind === "job" ? detailsButton(o) : null,
      compView.picked ? h("button", { class: "btn ghost", title: "Take out of the comparison", "aria-label": "Take " + o.company + " out",
        onclick: () => { pickSave(compView.picked.filter(p => p.id !== o.key && !(p.kind === "company" && o.kind === "company" && p.id === o.company))); render(); } }, "Remove") : null));
}
// A column's head: medal, logo, company, score ring, then the title. Only value is up here: the stage is in "Where it stands"
// below. The table keeps this part sticky under the nav (no buttons: compActions sit in the row below, which scrolls away); a
// phone's card adds them.
function compHead(o, withActions = true) {
  const rk = compView.ranks && compView.ranks.get(o.key);  // set by renderComps: where the suggestion put this job
  return [h("div", { class: "co-cell" }, rk ? rankMedal(rk.n) : null, monogram(o.company), h("b", {}, o.company),
      rk ? scoreRing(rk.r, "mini") : null),
    h("div", { class: "co-sub" },
      o.kind === "job" ? h("span", { class: "co-title", title: o.title }, o.url ? link(o.url, o.title) : o.title) : h("span", { class: "muted small" }, "company only"),
      staffingBadge(o)),
    o.posted_as ? h("div", { class: "co-posted" }, postedAs(o)) : null,
    withActions ? compActions(o) : null];
}
// While the table's head row is stuck under the nav it gets .stuck (a soft shadow under it), and a table wider than its box
// scrolls inside it (.hscroll, the head then sticks to that box's top) because a scroll box would stop the head sticking to the page.
function stickCompHead() {
  const wrap = document.querySelector(".comp-table");
  if (!wrap || wrap.offsetParent === null) return;
  const head = wrap.querySelector("thead tr.hd"), nav = document.querySelector("header").offsetHeight;
  wrap.classList.toggle("hscroll", wrap.querySelector("table").offsetWidth > wrap.clientWidth + 1);
  const top = wrap.classList.contains("hscroll") ? wrap.getBoundingClientRect().top : nav;  // where the head sticks
  wrap.classList.toggle("stuck", head.getBoundingClientRect().top <= top + 1 && wrap.getBoundingClientRect().bottom > top + head.offsetHeight);
}
addEventListener("scroll", () => requestAnimationFrame(stickCompHead), { passive: true });
addEventListener("resize", () => requestAnimationFrame(stickCompHead));
function compFormBox(title, hint, fields, extra, onsave) {
  const inputs = Object.fromEntries(fields.map(([k, , ph]) => [k, textInput(extra.values[k], ph)]));
  const note = extra.note ? areaInput([], extra.note.placeholder) : null;
  if (note) note.value = extra.values.note || "";
  // `extra.close`, `extra.saved` and `extra.untitled`: the form as a dialog's body, which has its own head and goes away on its own
  const close = extra.close || (() => { compView.editing = null; compView.health = null; render(); });
  return panel(extra.untitled ? null : title, h("p", { class: "small muted" }, hint),
    h("div", { class: "comp-form" }, fields.map(([k, label]) => field(label, inputs[k])), note ? field("Note", note, null, "wide") : null),
    h("div", { class: "row actions", style: "margin-top:12px" },
      h("button", { class: "btn primary", onclick: async () => {
        try {
          await onsave({ ...Object.fromEntries(fields.map(([k]) => [k, inputs[k].value])), ...(note ? { note: note.value } : {}) });
          await (extra.saved || close)();
        } catch (e) { toast(e.message); }
      } }, "Save"),
      h("button", { class: "btn", onclick: close }, "Cancel")));
}
const COMP_FORM = [["base", "Base range they gave", "165-195K"], ["bonus", "Bonus", "10% target"],
  ["equity", "Equity", "40K RSUs over 4 years"], ["signon", "Sign-on", "15K"], ["asked", "You asked for", "210-230K"],
  ["offered", "They offered", "180K"], ["glassdoor", "Glassdoor (typed in by you)", "170-210K"],
  ["role", "Role: product, customer or internal", "product"], ["career_note", "Career note", "observability product, staff IC"]];
const COMP_FORM_FIELDS = COMP_FORM.map(([k]) => k);
// The Pay details form for one job (`o`: key, company and the kept comp). On the Comps tab it replaces the table's head; as
// a dialog (openPayDetails) `nav` is { close, saved, untitled } (see compFormBox).
function compForm(o, nav = {}) {
  return compFormBox(`Pay details: ${o.company}`,
    "As the recruiter said them. Amounts like 165-195K are read to mark the highest; blank clears a field. Role and career note feed the career part of the suggestion.",
    COMP_FORM, { values: o.comp || {}, note: { placeholder: "e.g. 195K most likely their max" }, ...nav },
    values => api("/api/comp", { key: o.key, ...values }));
}
function healthForm(name, h0) {
  const fields = [["listing", "Public or private", "private"], ["kind", "Kind: tech, consulting or enterprise", "tech"], ["stage", "Stage and last round", "Series B, $50M, 2025"],
    ["raised", "Total raised", "$80M"], ["revenue", "Revenue or growth", "2x year over year"],
    ["headcount", "Headcount trend", "growing"], ["layoffs", "Recent layoffs", "none"], ["rating", "Employee rating", "4.1 Glassdoor"],
    ["risk", "Risk note", "one big customer"], ["sources", "Source links", "https://..."],
    ["lca_page", "H-1B (LCA) page on h1bgrader.com", "https://h1bgrader.com/h1b-sponsors/initech-4l0y3do1kx/lca/2026"],
    ["as_of", "As of (YYYY-MM-DD)", "today"]];
  return compFormBox(`Company health: ${name}`,
    "Typed in by you (jobwatch looks nothing up). Leave As of blank for today; health older than 90 days shows as stale. The H-1B page is the address of this company's page on h1bgrader.com (open it there and copy it: its address has an id jobwatch cannot guess); the LCA chip then offers it beside h1bdata.info, for the year the figure uses.",
    fields, { values: { ...(h0 || {}), as_of: "" } }, values => api("/api/health", { company: name, ...values, as_of: values.as_of || null }));
}
// The ranking above the table, as cards a glance can read: stat tiles, then per job a rank medal, the company, a score
// ring, four slim bars (one per part of the score) and its pay on a gauge against your target; the long reason is folded
// under "Why this rank" and in tooltips. A part with no real value is scored by the default 50 only as the last
// resort, never quietly: its bar is hatched amber, the ring has an asterisk and the card says how many are assumed,
// with one button per missing part that opens the editor to supply the real value (the default and its marks then go).
const SUGGEST_PARTS = { career: "Career", pay: "Pay", fit: "Fit", health: "Health" };
const SUGGEST_NUDGES = { career: "Add kind and role", pay: "Add pay", fit: "Read posting to score fit", health: "Add health" };
const HEAD_GOOD = { career: "strong career value", pay: "pay holds up", fit: "strong fit", health: "a healthy company" };
const HEAD_BAD = { career: "career value is modest", pay: "pay is under target", fit: "fit is thin", health: "health worries" };
const PAY_KINDS = { total: "Total a year", offered: "Offered", base: "Told", posted: "Posted", est: "Est." };
const MEDALS = ["gold", "silver", "bronze"];
const GAUGE_STEP = 10000;
function scoreTone(n) { return n >= 70 ? "hi" : n >= 50 ? "mid" : "lo"; }
// One short sentence from the parts with a real value: the strongest, and the weakest when it is a worry.
function rankHeadline(r) {
  const known = Object.entries(r.parts).filter(([, p]) => p.known !== false);
  if (!known.length) return "Little is known about it yet.";
  const best = known.reduce((a, b) => b[1].score > a[1].score ? b : a), worst = known.reduce((a, b) => b[1].score < a[1].score ? b : a);
  const good = best[1].score >= 60 ? HEAD_GOOD[best[0]] : null, bad = worst[1].score < 50 && (worst[0] !== best[0] || !good) ? HEAD_BAD[worst[0]] : null;
  const text = good && bad ? `${good}, but ${bad}` : good || bad || "middling so far";
  return text[0].toUpperCase() + text.slice(1) + ".";
}
// The gauge's low and high ends, shared by every card so they compare: a tenth of room each side, on round numbers.
function gaugeScale(figures, band) {
  const all = [...figures, ...(band || [])].filter(n => n > 0);
  if (!all.length) return null;
  const min = Math.floor(Math.round(Math.min(...all) * 0.9) / GAUGE_STEP) * GAUGE_STEP;
  return { min, max: Math.max(Math.ceil(Math.round(Math.max(...all) * 1.1) / GAUGE_STEP) * GAUGE_STEP, min + 2 * GAUGE_STEP) };
}
function gaugePct(scale, v) { return Math.round(Math.max(0, Math.min(100, (v - scale.min) / (scale.max - scale.min) * 100)) * 10) / 10; }
// A job's pay marker: what the pay part reads (offered, base told, posted middle), else the estimate (never scored).
function payMarker(r, opp) {
  if (r.pay) return { ...r.pay, label: PAY_KINDS[r.pay.kind] };
  const e = opp && opp.pay_estimate;
  return e ? { kind: "est", label: PAY_KINDS.est, figure: e.mid, rate: null, w2: false } : null;
}
// The tiles across the top, from the ranking alone: [{key, value, unit, label, sub}].
function suggestStats(s) {
  const rank = s.ranking, lo = s.target_low, hi = s.target_high, mid = lo ? (lo + hi) / 2 : 0;
  const told = rank.filter(r => r.pay && r.pay.kind !== "posted");
  const top = told.reduce((a, r) => !a || r.pay.figure > a.pay.figure ? r : a, null);
  const gap = r => !r.pay || !lo ? null : r.pay.figure < lo ? lo - r.pay.figure : r.pay.figure > hi ? r.pay.figure - hi : 0;
  const near = rank.filter(r => gap(r) !== null).reduce((a, r) => !a || gap(r) < gap(a) ||
    (gap(r) === gap(a) && Math.abs(r.pay.figure - mid) < Math.abs(a.pay.figure - mid)) ? r : a, null);
  const best = rank[0];
  return [
    { key: "count", value: String(rank.length), label: "Jobs compared", sub: rank.length === 1 ? "one in the running" : "side by side" },
    { key: "best", value: best ? String(best.total) : "—", unit: best ? "/100" : "", label: "Best score", sub: best ? best.company : "" },
    { key: "pay", value: top ? money(top.pay.figure) : "—", label: "Highest pay told", sub: top ? top.company : "none told yet" },
    { key: "near", label: "Closest to target", sub: near ? near.company : lo ? "no pay known yet" : "no pay target set",
      value: !near ? "—" : gap(near) === 0 ? "In band" : `${money(gap(near))} ${near.pay.figure < lo ? "under" : "over"}` },
  ];
}
function statTile(t, i) {
  return h("div", { class: "cmp-stat t-" + (t.key === "count" ? "count" : t.key === "best" ? "best" : t.key === "pay" ? "pay" : "near"),
    style: `--i:${i}` }, h("div", { class: "num" }, t.value, t.unit ? h("small", {}, t.unit) : null),
    h("div", { class: "lbl" }, t.label), h("div", { class: "sub", title: t.sub }, t.sub));
}
function rankMedal(n) { return h("div", { class: "medal " + (MEDALS[n] || "plain"), title: "Rank " + (n + 1) }, n + 1); }
// The score as a gradient ring, coloured by value; an asterisk and a dashed outer ring when it includes assumed values.
function scoreRing(r, size) {  // size: "mini" (a column's head), "big" (the dialog) or none
  const assumed = r.assumed || [];
  const tip = `Score ${r.total}/100` + (assumed.length ? "\nIncludes assumed values (not found, default 50 assumed): " +
    assumed.map(k => SUGGEST_PARTS[k]).join(", ") : "");
  return h("div", { class: `cmp-ring tone-${scoreTone(r.total)}` + (assumed.length ? " assumed" : "") + (size ? " " + size : ""),
    style: `--p:${r.total}`, role: "img", "aria-label": tip.replace("\n", ". "), title: tip },
  h("b", {}, r.total, assumed.length ? h("sup", {}, "*") : null));
}
function partBar(k, p) {
  const assumed = p.known === false, tip = partText([k, p]);
  return h("div", { class: "pbar " + (assumed ? "assumed" : "tone-" + scoreTone(p.score)), title: tip, role: "img", "aria-label": tip },
    h("span", { class: "pl" }, SUGGEST_PARTS[k]), h("span", { class: "pt" }, h("i", { style: `width:${p.score}%` })),
    h("span", { class: "pv" }, (assumed ? "~" : "") + p.score));
}
// One click from a missing part to the editor that supplies it (the same Pay details and Company health forms).
// before: what to do first (the "Why this rank" dialog closes itself, so the editor behind it can be seen).
function nudge(k, r, before) {
  const toForm = set => () => { set(); compView.reveal = true; render(); };
  const act = k === "pay" ? toForm(() => { compView.editing = r.key; compView.health = null; })
    : k === "fit" ? () => openDetails(r.key)
      : toForm(() => { compView.health = r.company; compView.editing = null; });
  return h("button", { class: "nudge", type: "button", title: partText([k, r.parts[k]]), onclick: () => { if (before) before(); act(); } },
    "+ ", SUGGEST_NUDGES[k]);
}
function payGauge(m, scale, lo, hi, big) {
  if (!m || !scale) return h("div", { class: "pgauge none" + (big ? " big" : "") }, h("span", { class: "pk" }, "Pay"), "No pay known yet");
  const per = m.rate ? `${m.rate}, about ${money(m.figure)} a year${m.w2 ? " as W-2" : " (a contract rate: no benefits or paid time off)"}` : "";
  const tip = `${m.label} ${money(m.figure)}` + (m.kind === "total" && m.uses ? ` (${m.uses}, each per year)` : "") + (per ? ` (${per})` : "") + (lo ? `; your target ${money(lo)}-${money(hi)}` : "");
  const band = lo ? h("i", { class: "pg-band", title: `Your target ${money(lo)}-${money(hi)}`,
    style: `left:${gaugePct(scale, lo)}%;width:${Math.max(1.5, Math.round((gaugePct(scale, hi) - gaugePct(scale, lo)) * 10) / 10)}%` }) : null;
  return h("div", { class: "pgauge" + (big ? " big" : ""), title: tip, role: "img", "aria-label": tip },
    h("span", { class: "pk" + (m.rate ? " w2" : "") }, m.label + (m.rate ? " " + m.rate : "")),
    h("div", { class: "pg-wrap" }, h("div", { class: "pg-track" }, band,
      h("span", { class: "pg-mark" + (m.rate ? " w2" : "") + (m.kind === "est" ? " est" : ""), style: `left:${gaugePct(scale, m.figure)}%` },
        h("em", {}, money(m.figure)))),
    h("div", { class: "pg-ends" }, h("span", {}, money(scale.min)), lo ? h("span", { class: "tg" }, `target ${money(lo)}-${money(hi)}`) : null,
      h("span", {}, money(scale.max)))));
}
// A source link per line, labelled by its site (the whole address on hover), for the health facts.
function sourceLabel(u) { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; } }
// The one place a company's Sources are shown as links (the Comps table and the "Why this rank" dialog): http(s) addresses
// split on spaces, commas, semicolons and new lines, trailing punctuation left off; anything else (another scheme, a few
// words) stays plain text. Anchors are built with DOM calls, so nothing in the data becomes markup.
function sourceLinks(text) {
  const urls = [], words = [];
  for (const bit of String(text).split(/[\s,;]+/).filter(Boolean)) {
    let url = bit.replace(/[.:!?'">\]}]+$/, "");
    while (url.endsWith(")") && url.split(")").length > url.split("(").length) url = url.slice(0, -1).replace(/[.:!?'">\]}]+$/, "");
    let web = false;
    try { web = /^https?:\/\//i.test(url) && /^https?:$/.test(new URL(url).protocol); } catch { web = false; }
    (web ? urls : words).push(web ? url : bit);
  }
  if (!urls.length) return text;
  return h("div", { class: "src-list" }, urls.map(u => h("a", { href: u, target: "_blank", rel: "noopener noreferrer", title: u, "aria-label": u },
    sourceLabel(u))), words.length ? h("span", { class: "muted" }, words.join(" ")) : null);
}
// What would add to the score, by plain arithmetic on the weights and parts the rank already has: a pay at your target
// (80 on the pay part), and any other known part raised to 70. [{points, text}], most points first. The stage is no move:
// it is not part of the score.
function scoreMoves(r, s) {
  const w = k => s.weights[k] || 0, known = k => r.parts[k] && r.parts[k].known !== false, moves = [];
  const add = (points, text) => { if (points >= 1) moves.push({ points, text }); };
  if (s.target && known("pay") && r.parts.pay.score < 80)
    add(Math.round(w("pay") * (80 - r.parts.pay.score)), `Pay at your ${s.target} target (the pay part is ${r.parts.pay.score}, 80 at target)`);
  for (const k of ["career", "fit", "health"])
    if (known(k) && r.parts[k].score < 70) add(Math.round(w(k) * (70 - r.parts[k].score)), `${SUGGEST_PARTS[k]} at 70, from ${r.parts[k].score}`);
  return moves.sort((a, b) => b.points - a.points).slice(0, 4);
}
// What the rank used, for the dialog's right side: [{title, rows: [[label, value]]}], leaving out what isn't kept.
function rankFacts(r, opp, s) {
  const o = opp || {}, c = o.comp || {}, hl = o.health, m = payMarker(r, o), day = x => x ? String(x).slice(0, 10) : null;
  const kinds = { tech: "Tech company", consulting: "Consulting", enterprise: "Enterprise" };
  const sections = [
    ["Pay", [[m && m.label, m && money(m.figure) + (m.rate ? ` (${m.rate}${m.w2 ? ", W-2" : ", a contract rate"})` : "")],
      ["Posted", o.pay], ["Base told", c.base], ["Offered", c.offered], ["You asked", c.asked], ["Your target", s.target]]],
    ["Company health the rank used", hl ? [["Listing", hl.listing], ["Stage", hl.stage], ["Kind", kinds[hl.kind]], ["Layoffs", hl.layoffs],
      ["Headcount", hl.headcount], ["Rating", hl.rating], ["Risk", hl.risk], ["Sources", hl.sources && sourceLinks(hl.sources)],
      ["As of", (day(hl.as_of) || "no date") + (hl.stale ? " (stale: look it up again)" : "")]] : []],
    ["The job (its stage and dates are not part of the rank)", [
      ["Place", (o.places || []).join("; ")], ["Fit", o.fit ? `${Math.round(o.fit.score)}/100, ${o.fit.total === 0 ? "no must-haves found" : `must-haves ${o.fit.met}/${o.fit.total}`}` : null],
      ["Gaps", ((o.fit && o.fit.gaps) || []).join(", ")], ["Role", c.role], ["Career note", c.career_note]]],
  ];
  return sections.map(([title, rows]) => ({ title, rows: rows.filter(([, v]) => v) })).filter(sec => sec.rows.length);
}
// One part of the score with its full reasoning: the bar, the input it came from, its share and what it adds.
function partWhy(k, p, w) {
  const assumed = p.known === false;
  return h("div", { class: "pwhy" }, partBar(k, p),
    h("p", { class: "pw-txt" + (assumed ? " assumed" : "") },
      (assumed ? `Not found, default ${p.score} assumed (${p.input})` : p.input[0].toUpperCase() + p.input.slice(1)) +
      ` · ${Math.round(w * 100)}% of the score · adds ${Math.round(w * p.score)} points`));
}
// The dialog's contents for one ranked job: header with the "2 of 5" stepper, then two columns.
function rankWhyBody(r, n, ctx, nav) {
  const { s, byKey, scale } = ctx, opp = byKey.get(r.key), total = s.ranking.length, assumed = r.assumed || [], moves = scoreMoves(r, s);
  const step = (label, to, text) => h("button", { class: "btn ghost rk-arrow", type: "button", "aria-label": label,
    title: label + " (arrow key)", disabled: to < 0 || to >= total, onclick: () => nav.go(to) }, text);
  return [
    h("div", { class: "rk-head" }, rankMedal(n), monogram(r.company),
      h("div", { class: "rk-title" }, h("h2", {}, r.company), h("div", { class: "muted small" }, r.url ? link(r.url, r.title) : r.title),
        opp && postedAs(opp)),
      h("div", { class: "rk-step" }, step("Previous job", n - 1, "‹"), h("span", { class: "rk-count", "aria-live": "polite" }, `${n + 1} of ${total}`),
        step("Next job", n + 1, "›")),
      closeButton(nav.close)),
    h("div", { class: "rk-body" },
      h("div", { class: "rk-col" },
        h("div", { class: "rk-lead" }, scoreRing(r, "big"),
          h("div", {}, h("h3", {}, rankHeadline(r)), h("p", { class: "muted" }, r.reason))),
        h("h4", { class: "rk-h" }, "How the score adds up"),
        Object.entries(r.parts).map(([k, p]) => partWhy(k, p, s.weights[k] || 0)),
        assumed.length ? h("div", { class: "rk-callout" },
          h("b", {}, `${assumed.length} of the ${Object.keys(r.parts).length} parts ${assumed.length === 1 ? "has" : "have"} no real value`),
          h("p", {}, "Each takes the default 50, which is in the score above until you supply the real one:"),
          h("div", { class: "nudges" }, assumed.map(k => nudge(k, r, nav.close))))
          : moves.length ? h("div", { class: "rk-card" }, h("h4", { class: "rk-h" }, "What would move this score"),
            h("ul", { class: "rk-moves" }, moves.map(m => h("li", {}, h("b", {}, `+${m.points}`), " " + m.text)))) : null),
      h("div", { class: "rk-col" },
        h("div", { class: "rk-card" }, h("h4", { class: "rk-h" }, "Pay against your target"),
          payGauge(payMarker(r, opp), scale, s.target_low, s.target_high, true)),
        rankFacts(r, opp, s).map(sec => h("div", { class: "rk-card" }, h("h4", { class: "rk-h" }, sec.title),
          h("dl", { class: "rk-facts" }, sec.rows.map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)])))))),
  ];
}
// The next index for an arrow key, stopping at the ends.
function rankStep(at, total, key) { return key === "ArrowRight" ? Math.min(at + 1, total - 1) : key === "ArrowLeft" ? Math.max(at - 1, 0) : at; }
// Tab stays inside the open dialog: from its last control to its first, and back.
function trapTab(box, e) {
  const items = [...box.querySelectorAll("button:not([disabled]), a[href], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex='-1'])")]
    .filter(el => el.offsetParent !== null);
  if (!items.length) return;
  const first = items[0], last = items[items.length - 1], on = document.activeElement;
  if (e.shiftKey && (on === first || on === box || !box.contains(on))) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && (on === last || !box.contains(on))) { e.preventDefault(); first.focus(); }
}

