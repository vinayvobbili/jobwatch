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
    o.contacts.map(p => h("div", {}, p.name + (p.position ? ` (${p.position})` : "")))) : null],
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

// -- About this tab: the "i" beside every tab's title opens a large dialog that says, in plain words, what the tab is
// for, what you can do on it, a tip or two, and where the guide goes deeper, with the matching tutorial video when there is
// one. The words live here, in TAB_INFO (one entry per tab, the keys of the nav buttons' data-tab; a tab names its videos by
// key, and a test keeps both in step). The videos themselves (title, length, YouTube id, GitHub address) are one list,
// jobwatch/data/videos.json, which the page reads from /api/videos when the dialog opens. A video is not requested until its Watch
// button is pressed, so opening the page or the dialog sends nothing to YouTube or GitHub. The lines are made up and generic.
// TAB-INFO-START
const TAB_INFO_DOCS = "https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/";
// A video's `youtube` id (11 letters, digits, - and _) plays in a privacy-friendly frame (youtube-nocookie.com). Without one the
// video is tried in a <video> tag from the project's GitHub Pages site (`file`, with its captions; GitHub does not serve the
// user-attachments address to a <video> tag), and its `github` address is the link to open it in GitHub's own player.
const TAB_VIDEO_FILES = "https://vinayvobbili.github.io/jobwatch/tutorials/";
function youtubeId(video) { return /^[\w-]{11}$/.test(video.youtube || "") ? video.youtube : ""; }
// 1.5 reads "1½ min", 2 reads "2 min".
function minutesWords(m) {
  const whole = Math.floor(m), part = { .25: "¼", .5: "½", .75: "¾" }[Math.round((m - whole) * 4) / 4] || "";
  return `${whole || ""}${part} min`;
}
let tabVideosLoad = null;  // the videos by key, read once from the app
function tabVideos() {
  tabVideosLoad ||= api("/api/videos").then(d => Object.fromEntries(d.videos.map(v => [v.key, v])))
    .catch(() => { tabVideosLoad = null; return {}; });  // no list: the dialog shows no video, and asks again next time
  return tabVideosLoad;
}
const TAB_INFO = {
  today: {
    title: "Today",
    about: "Today is your daily list: the new jobs from the companies you watch, ranked by how well they fit you, so you can " +
      "decide quickly which ones deserve your time.",
    can: [
      "See each job's fit score (the ring, out of 100), its pay and how long ago it was posted.",
      "Queue the jobs you want to apply to and Skip the rest. Every Skip has an Undo.",
      "Press Quick triage to go through the list one job at a time, large: Q queues, S skips, U undoes, the arrows step, " +
        "R reads a missing posting and F scores. Nothing is applied or sent.",
      "Narrow the list with the search box, the Posted within and Fit score chips, and the Companies list.",
      "Open Filters to see, in plain words, what jobwatch is leaving out and why.",
      "Press Check for new jobs to look at the boards right now, or leave it: it checks by itself every few hours.",
      "Press Ask Pip (Ask jobwatch if you hide the mascot) to ask jobwatch's helper about today's jobs.",
    ],
    tips: [
      "Today leads with the top picks. Show all opens every match.",
      "If the list looks short, widen Posted within: older postings stay hidden until you do.",
      "A strong fit starts around 75 out of 100. Read the details before you queue a job.",
    ],
    learn: ["the-page.md", "The page and the command line"],
    videos: ["routine", "start"],
  },
  interviews: {
    title: "Interviews",
    about: "Interviews lists the calls and interviews coming up, today's first, then the next two weeks, soonest first.",
    can: [
      "See today's interviews at a glance; the number on the tab counts them.",
      "Open a card for the time, the whole note, what you sent, the people you know there and the posting.",
      "Open a prep sheet for the interview from the Start here chip on its card.",
      "Spot an interview that has no time yet: it says it is not scheduled.",
      "See who you are still waiting on: screening and interviewing applications with no meeting are listed last.",
    ],
    tips: [
      "Write the time in a job's next step (for example, Interview with Sam Tue 3/10 2:00 PM) and it shows up here by itself.",
      "The same interviews can show in your calendar app through jobwatch's calendar feed.",
    ],
    learn: ["tracking.md#interviews", "Tracking applications: Interviews"],
    videos: ["tracking", "prep"],
  },
  queue: {
    title: "Queue",
    about: "The Queue is your short list: the jobs you picked to apply to. Apply next puts them in the order to apply, and every place comes with its reasons. The rules it follows are written out below.",
    how: "/api/apply-next/rules",
    can: [
      "Press Apply and submit on the company's site: the jobwatch extension moves the job to Applications. " +
        "Applied without it? Open the job and mark it as applied.",
      "Add a job you found somewhere else with the Add a job button on Today, or bring back a snoozed one with Queue now.",
      "Read each card's number and its one line saying why: the cards are in the order to apply to them, first one first. Jobs left out of the order wait under Not now, with the reason.",
      "Switch the order between Apply next, oldest first and most worth it.",
      "See the people you know at a company, and any warning worth checking, before you apply.",
      "Press Prepare to see what can be made for a job (a tailored resume with resume-kit, the ATS keyword check, the resume score, a cover letter) and run what you pick.",
    ],
    tips: [
      "Ask someone you know there for a referral before you apply: a referral gets read first. Only people you have messaged lately move a job up.",
      "The pace line counts your day. A few good applications beat a long list; it is advice and never blocks you.",
      "Queued a job by mistake? Skip it, or use the Undo that appears.",
    ],
    learn: ["applying.md", "The apply queue"],
    videos: ["applying", "routine"],
  },
  applied: {
    title: "Applications",
    about: "Applications lists every job you applied to and where it stands, with the next step and a follow-up day.",
    can: [
      "Move a job between stages: applied, screening, interviewing, offer, rejected, withdrawn or closed.",
      "Filter with the pills over the list (All, Open, Closed, Your move, or a status under them), or click the bar above them.",
      "Switch between Cards and a sortable Table.",
      "Add an application you found elsewhere, such as a referral or a recruiter.",
      "See what you sent: the resume, the cover letter and your form answers.",
      "Draft a follow-up or thank-you email to read and send yourself. jobwatch never sends anything.",
    ],
    tips: [
      "Give each application a next step and a follow-up day, and the quiet ones come first when it is time to nudge.",
      "A posting that closed gets an amber badge. Clear it once you have seen it.",
    ],
    learn: ["tracking.md", "Tracking applications"],
    videos: ["tracking"],
  },
  company: {
    title: "Company",
    about: "Company shows everything jobwatch has on one company: its open jobs, your applications there, your notes and the " +
      "people you know.",
    can: [
      "Find a company with the box at the top, or click a company's name on any card.",
      "See every job tracked there, whatever its status, as cards with the buttons that status needs.",
      "Follow the Careers link to the company's own jobs page.",
      "Show the open roles your filters left out, to check nothing good was missed.",
      "Snooze a job while you have an application going at the same company.",
    ],
    tips: [
      "Press the / key on any tab to jump to the company search box.",
      "A job you snoozed is not a no: it comes back to your Queue when that application ends.",
    ],
    learn: ["tracking.md#looking-up-a-company", "Tracking applications: Looking up a company"],
    videos: [],
  },
  insights: {
    title: "Insights",
    about: "Insights turns your own applications into numbers, trends and comparisons: how many reached a person, how long " +
      "answers take, and what the ones that got through have in common.",
    can: [
      "Click any number, bar or dot to see the applications behind it, and open one from there.",
      "Follow the funnel from applied to offer, and applications and replies by week and month.",
      "Compare the ones that reached a person with the ones rejected unseen: keyword coverage, fit, resume score, posting age.",
      "See each kind side by side: how you applied, the application system, level, pay against your target and more.",
      "Pick a quick range or your own dates under the header, and download those applications as a CSV file for a spreadsheet.",
      "Fill in missing keyword checks on this computer, free, with one button.",
    ],
    tips: [
      "A difference is called out only when it holds after allowing for how many comparisons were made.",
      "Small groups say too few to say: a few more answers make them count.",
      "Everything is worked out on this computer from what jobwatch keeps. Nothing is sent anywhere.",
    ],
    learn: ["tracking.md#insights", "Tracking applications: Insights"],
    videos: [],
  },
  comps: {
    title: "Comps",
    about: "Comps puts your live opportunities and any company you pick side by side, so you can compare pay, fit and company " +
      "health before you decide.",
    can: [
      "See each opportunity as a column, best value first: pay, place, fit score and the people you know there. The best in a row is starred.",
      "Read where each one stands (its stage and next date) in its own block. It never changes the order.",
      "Mark your own chance of an offer: low, medium or high.",
      "Get a note when two live processes will decide more than two weeks apart.",
      "Add any tracked job or company to compare with the box on the tab.",
      "Keep what a recruiter told you about pay, and a company's funding, layoffs and rating, with where you read it.",
    ],
    tips: [
      "Each pay chip links to where the number came from, so you can check it yourself.",
      "Write down what a recruiter says about pay right after the call. It stays with the job.",
      "Estimates only show for a job whose posting lists no pay, and they say they are estimates.",
    ],
    learn: ["comps.md", "Comparing opportunities"],
    videos: ["comps"],
  },
  referrals: {
    title: "Referrals",
    about: "Referrals shows who you know at the companies you are tracking, so you can ask one of them for a referral before " +
      "you apply.",
    can: [
      "See one card per company: how many people you know there and its best-fitting jobs.",
      "Choose Ask first or Skip for a person, so the right people come up first everywhere.",
      "Add someone who is not on LinkedIn by hand, and keep a note about them.",
      "Open a person for who to contact about a job and a short message to start from.",
      "Upload your LinkedIn connections in Settings to fill the tab.",
    ],
    tips: [
      "People you chose Ask first lead the You know lines on jobs and drafts.",
      "Messages are drafts for you to read and send. jobwatch never contacts anyone for you.",
    ],
    learn: ["contacts.md#the-referrals-tab", "Who you know there: the Referrals tab"],
    videos: ["comps"],
  },
  skills: {
    title: "Skills",
    about: "Skills lists what your matching jobs ask for that your resume does not show, most-asked first, with courses to close " +
      "each gap.",
    can: [
      "See the skills most of your matching jobs mention, and how many jobs ask for each.",
      "Change the timeline (a week, a month, a quarter or any) to see courses that fit the time you have.",
      "Open courses and certifications from the official pages, with a rough time for each.",
      "Find gaps no course closes, such as a clearance or a degree, listed apart.",
    ],
    tips: [
      "A must-have that a fit score found missing counts three times, so the top of the list matters most.",
      "Pick a shorter timeline to hide the long courses.",
    ],
    learn: ["skills.md", "Skills to build"],
    videos: [],
  },
  activity: {
    title: "Activity",
    about: "Activity is a running log of what jobwatch has been doing: checking the boards, reading your job-alert emails, scoring " +
      "jobs and looking up pay.",
    can: [
      "See when the boards were last checked and what turned up.",
      "Spot a board that failed or came back empty, said once so it is not noise.",
      "Follow what was scored or read and when, to see why a card looks the way it does.",
      "Leave it open: it updates by itself.",
    ],
    tips: [
      "If something on Today looks off, look here first. It says what happened and when.",
      "A quiet log is a good sign: nothing needed your attention.",
    ],
    learn: ["the-page.md", "The page and the command line"],
    videos: [],
  },
  settings: {
    title: "Settings",
    about: "Settings is where you shape jobwatch: the companies it watches, your filters, where fit scores run, your resume and how " +
      "the page looks.",
    can: [
      "Add or remove the companies you watch, and choose how often they are checked.",
      "Set your filters: titles, places, pay, how old a posting can be and a minimum fit score.",
      "Choose where the AI runs: the Claude API, Antigravity or a model on this Mac.",
      "Add your resume and your LinkedIn connections.",
      "Pick the theme (System, Light or Dark) and the page width (Standard, Wide or Full).",
      "Jump to any card with the bar at the top; Save stays in reach.",
    ],
    tips: [
      "Each setting says in a line what it does, and a blank one shows its default.",
      "A model on this Mac sends nothing off your computer. The other choices say what they send.",
      "Wide and Full use a big monitor better.",
    ],
    learn: ["watchlist.md", "The watchlist: every setting"],
    videos: ["ai"],
  },
};
// TAB-INFO-END

// The dialog for one tab. Esc and a click outside close it, Tab stays inside, focus goes back to the "i" it came from.
async function openTabInfo(name) {
  const info = TAB_INFO[name];
  if (!info || document.querySelector(".tabinfo-shade")) return;
  const opener = document.activeElement;
  const videos = await tabVideos();  // from the app itself (a quick local call); no video can be asked for before it
  const how = info.how ? await api(info.how).catch(() => null) : null;  // the order's rules, made by the app from its own code
  if (document.querySelector(".tabinfo-shade")) return;  // a second press while it was coming
  const shade = h("div", { class: "overlay rank-shade tabinfo-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog tabinfo-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1",
    "aria-label": `About ${info.title}`, "data-info": name });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    const back = opener && opener.isConnected && opener !== document.body ? opener : tabInfoBtn;
    if (back) back.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a toast or another dialog on top takes the keys
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  // One video: a facade (its title and a Watch button, no picture fetched), then the player. Nothing is requested from
  // YouTube or GitHub until the button is pressed. With a YouTube id the player is a youtube-nocookie.com frame and the
  // fallback link is YouTube's; without one the video is tried in a <video> tag and the fallback link is GitHub's.
  const stops = [];  // each card's way to stop its player, so only one plays at a time
  const videoCard = key => {
    const v = videos[key];
    if (!v) return null;
    const yt = youtubeId(v), file = TAB_VIDEO_FILES + v.file;
    const fail = h("p", { class: "ti-fail", role: "status" });
    const poster = !yt && !v.file ? null : h("div", { class: "ti-poster" },
      h("button", { class: "btn primary", type: "button", onclick: () => play() }, icon("play", 14), "Watch the video"),
      h("div", { class: "small muted" }, `It plays from ${yt ? "YouTube" : "GitHub"} when you press the button. Until then, nothing is requested.`));
    let stage = null, video = null;
    const play = () => {
      for (const stop of stops) stop();
      if (yt) {
        const frame = h("iframe", { src: `https://www.youtube-nocookie.com/embed/${yt}?autoplay=1&rel=0`, title: v.title,
          allow: "autoplay; encrypted-media; picture-in-picture; fullscreen", allowfullscreen: true,
          referrerpolicy: "strict-origin-when-cross-origin", "data-youtube": yt });
        stage = h("div", { class: "ti-stage", tabindex: "-1" }, frame);
        poster.replaceWith(stage);
        stage.focus();  // not the frame: keys pressed inside a frame never reach this page, so Esc would stop closing the dialog
        return;
      }
      video = h("video", { controls: true, autoplay: true, playsinline: true, preload: "metadata", crossorigin: "anonymous",
        "aria-label": v.title, src: file + ".mp4" },
        h("track", { kind: "captions", srclang: "en", label: "English", src: file + ".vtt" }));
      video.addEventListener("error", () => fill(fail, "This video would not play here. Open it on GitHub instead."));
      stage = h("div", { class: "ti-stage" }, video);
      poster.replaceWith(stage);
      video.focus();
    };
    stops.push(() => {
      if (video) video.pause();
      if (yt && stage && stage.isConnected) { stage.replaceWith(poster); stage = null; }  // a frame can't be paused from here
    });
    return h("section", { class: "rk-card ti-vid", "data-video": key },
      h("div", { class: "ti-vid-head" }, icon("play", 15), h("h3", {}, v.title), h("span", { class: "muted" }, minutesWords(v.minutes))),
      h("p", { class: "muted" }, v.blurb), poster, fail,
      h("div", { class: "ti-vid-links" }, yt
        ? h("a", { href: `https://www.youtube.com/watch?v=${yt}`, target: "_blank", rel: "noopener noreferrer" }, icon("external", 13), " Open on YouTube")
        : h("a", { href: v.github, target: "_blank", rel: "noopener noreferrer" }, icon("external", 13), " Open on GitHub")));
  };
  const card = (heading, ...kids) => h("section", { class: "rk-card" }, h("h3", { class: "rk-h" }, heading), ...kids);
  // The tips sit under the list on the left when a video fills the right; with no video they head the right column.
  const tips = card("Tips", h("ul", { class: "ti-tips" }, info.tips.map(t => h("li", {}, icon("bulb", 15), h("span", {}, t)))));
  // A rule reads "Referral. A job where ...": its name in bold, then the sentence.
  const ruleStep = text => { const at = text.indexOf(". "); return h("li", {}, h("b", {}, text.slice(0, at + 1)), text.slice(at + 1)); };
  const howBlock = !how ? null : h("div", { class: "ti-how", "data-how": name },
    h("section", { class: "rk-card" }, h("h3", { class: "rk-h" }, "How the order is worked out"),
      h("p", { class: "ti-intro" }, how.intro), h("ol", { class: "ti-steps" }, how.steps.map(ruleStep))),
    h("div", { class: "ti-more" }, how.sections.map(s => card(s.heading, ...s.paragraphs.map(p => h("p", {}, p))))));
  const cards = info.videos.map(videoCard).filter(Boolean);  // none when the list could not be read
  const hasVideo = cards.length > 0;
  fill(box,
    h("div", { class: "rk-head" }, h("div", { class: "ti-av", "aria-hidden": "true" }, icon("info", 22)),
      h("div", { class: "rk-title" }, h("h2", {}, info.title), h("div", { class: "muted small" }, "About this tab")),
      closeButton(close)),
    h("div", { class: "rk-body" },
      h("div", { class: "rk-col" },
        h("section", { class: "rk-card" }, h("p", { class: "ti-about" }, info.about)),
        card("What you can do here", h("ul", { class: "ti-list" }, info.can.map(t => h("li", {}, t)))),
        hasVideo ? tips : null),
      h("div", { class: "rk-col" },
        cards,
        hasVideo ? null : tips,
        h("section", { class: "rk-card ti-foot" }, h("span", { class: "rk-h" }, "Learn more"),
          h("a", { href: TAB_INFO_DOCS + info.learn[0], target: "_blank", rel: "noopener noreferrer", "data-learn": name },
            icon("external", 13), " ", info.learn[1]))),
      howBlock));
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
}
// One button for every tab, so a dialog's way back to it survives a redraw: it moves to just after the title of the
// header main holds, and where there is none it waits in the corner before main. A redraw that moved it while it had
// the keyboard gives it the focus back.
const tabInfoBtn = document.getElementById("tabInfoBtn");
let tabInfoHadFocus = false;
tabInfoBtn.append(icon("info", 18));
tabInfoBtn.addEventListener("click", () => openTabInfo(tab));
document.addEventListener("focusin", e => { tabInfoHadFocus = e.target === tabInfoBtn; });
document.addEventListener("pointerdown", e => { if (!tabInfoBtn.contains(e.target)) tabInfoHadFocus = false; }, true);
function homeTabInfo() {
  const title = main.querySelector(".pagehead h1");
  if (title ? title.nextElementSibling === tabInfoBtn : tabInfoBtn.nextElementSibling === main) return;
  if (title) title.after(tabInfoBtn); else main.before(tabInfoBtn);
  if (tabInfoHadFocus && document.activeElement === document.body) tabInfoBtn.focus({ preventScroll: true });
}
new MutationObserver(homeTabInfo).observe(main, { childList: true, subtree: true });
homeTabInfo();

// "Why this rank": a large dialog over the page (Esc, the backdrop and the Close chip shut it; the arrow keys step through
// the ranked jobs; focus goes back to the card's button). ctx: {s, byKey, scale, buttons} from suggestionPanel.
function openRankWhy(ctx, n) {
  const total = ctx.s.ranking.length;
  const shade = h("div", { class: "overlay rank-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog", role: "dialog", "aria-modal": "true", "aria-label": "Why this rank", tabindex: "-1" });
  let at = n;
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    const back = ctx.buttons[at];
    if (back) back.focus();
  };
  const show = i => { at = i; fill(box, rankWhyBody(ctx.s.ranking[i], i, ctx, { go: show, close })); box.scrollTop = 0; box.focus(); };
  const keys = e => {
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      const to = rankStep(at, total, e.key);
      if (to !== at) { e.preventDefault(); show(to); }
    } else if (e.key === "Tab") trapTab(box, e);
  };
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  show(n);
}
function suggestCard(r, n, ctx) {
  const { s, byKey, scale } = ctx, opp = byKey.get(r.key), assumed = r.assumed || [];
  const sub = r.url ? link(r.url, r.title) : h("span", { class: "ttl" }, r.title);
  // no stage on the card: how far along a job is plays no part in its rank (it is in the table, under "Where it stands")
  return h("li", { class: "cmp-card" + (MEDALS[n] ? " m-" + MEDALS[n] : ""), style: `--i:${n}` },
    h("div", { class: "cmp-top" }, rankMedal(n), monogram(r.company), h("div", { class: "cmp-who" }, h("b", { title: r.company }, r.company), sub,
      opp && postedAs(opp), staffingBadge(opp)), scoreRing(r)),
    assumed.length ? h("div", { class: "cmp-meta" }, h("span", { class: "asm-badge" + (r.mostly_assumed ? " heavy" : ""),
      title: "Parts with no real value, scored by the default 50: " + assumed.map(k => SUGGEST_PARTS[k]).join(", ") },
    r.mostly_assumed ? `mostly assumed (${assumed.length})` : `${assumed.length} assumed`)) : null,
    h("p", { class: "cmp-head" }, rankHeadline(r)),
    h("div", { class: "pbars" }, Object.entries(r.parts).map(([k, p]) => partBar(k, p))),
    assumed.length ? h("div", { class: "nudges" }, "Not found, default 50 assumed:", assumed.map(k => nudge(k, r))) : null,
    payGauge(payMarker(r, opp), scale, s.target_low, s.target_high),
    (ctx.buttons[n] = h("button", { class: "why-btn", type: "button", "aria-haspopup": "dialog",
      title: "The full reasoning behind this rank", onclick: () => openRankWhy(ctx, n) }, "Why this rank")));
}
function suggestionPanel(s, opps) {
  if (!s.ranking.length) return null;
  const byKey = new Map(opps.map(o => [o.key, o])), band = s.target_low ? [s.target_low, s.target_high] : null;
  const scale = gaugeScale(s.ranking.map(r => payMarker(r, byKey.get(r.key))).filter(Boolean).map(m => m.figure), band);
  const ctx = { s, byKey, scale, buttons: [] };  // buttons: each card's "Why this rank", for focus to return to
  return h("section", { class: "cmp-suggest" },
    h("div", { class: "cmp-title" }, h("h3", {}, "Suggestion"), h("span", { class: "mono-cap muted" }, "best first")),
    h("div", { class: "cmp-stats" }, suggestStats(s).map(statTile)),
    h("details", { class: "cmp-how" }, h("summary", {}, "How ranks are worked out"),
      h("div", { class: "cmp-weights" }, Object.entries(s.weights).map(([k, v]) => h("span", { class: "wchip" }, SUGGEST_PARTS[k], h("b", {}, Math.round(v * 100) + "%")))),
      h("p", { class: "small" }, "Rules, no model. Pay is measured against " + (s.target ? `your ${s.target} target` : "the best of these (set pay.target in the watchlist for yours)") +
        ". A part with no real value takes a default of 50, flagged on its card until you supply it.")),
    h("ol", { class: "cmp-cards" }, s.ranking.map((r, n) => suggestCard(r, n, ctx))));
}
// Choose what to compare: chips to take out, a box to add a tracked job or any company by name.
function comparePicker(d) {
  const selected = d.opportunities.map(o => ({ kind: o.kind, id: o.kind === "job" ? o.key : o.company, label: o.kind === "job" ? `${o.company}: ${o.title}` : o.company }));
  const change = list => { pickSave(list.map(({ kind, id }) => ({ kind, id }))); render(); };
  const input = h("input", { type: "text", list: "comp-choices", placeholder: "To add a job or company, type its name here, then click Add", "aria-label": "Add to the comparison",
    style: "flex:1 1 34em;min-width:0;max-width:100%" });  // wide enough to show the whole hint; it shrinks on a phone
  const options = h("datalist", { id: "comp-choices" }, d.choices.map(c => h("option", { value: c.label })));
  const chipRow = h("div", { class: "chips cmp-picked" }, selected.map(s => h("span", { class: "chip" }, s.label, " ",
    h("button", { style: "border:0;background:none;cursor:pointer;color:inherit", title: "Take out", "aria-label": "Take " + s.label + " out",
      onclick: () => change(selected.filter(x => x !== s)) }, "×"))));
  const add = () => {
    const text = input.value.trim();
    if (!text) return;  // the button is off while the box is empty; Enter does nothing there
    const hit = d.choices.find(c => c.label.toLowerCase() === text.toLowerCase());
    const item = hit ? { kind: hit.kind, id: hit.id } : { kind: "company", id: text };
    const have = selected.findIndex(s => s.kind === item.kind && s.id.toLowerCase() === item.id.toLowerCase());
    if (have < 0) { change([...selected, item]); return; }
    toast("Already in the comparison");
    const chip = chipRow.children[have];  // the one it matches lights up for a moment
    chip.classList.add("flash");
    chip.scrollIntoView({ block: "nearest" });
    setTimeout(() => chip.classList.remove("flash"), 1600);
  };
  const addBtn = h("button", { class: "btn", onclick: add, disabled: true, title: "Type a job or company first" }, "Add");
  const sync = () => {  // a typed letter or a picked suggestion turns Add on; an empty box turns it off
    const empty = !input.value.trim();
    addBtn.disabled = empty;
    addBtn.title = empty ? "Type a job or company first" : "";
  };
  input.oninput = sync;
  input.onchange = sync;
  input.onkeydown = e => { if (e.key === "Enter") add(); };
  return panel("Compare", chipRow,
    h("div", { style: "display:flex;gap:8px;margin-top:8px;flex-wrap:wrap" }, input, options, addBtn,
      compView.picked ? h("button", { class: "btn ghost", onclick: () => { pickSave(null); render(); } }, "Back to the live ones") : null));
}
async function renderComps() {
  const picked = compView.picked;
  const query = picked ? picked.map(p => `${p.kind === "job" ? "key" : "company"}=${encodeURIComponent(p.id)}`).join("&")
    : "stages=" + (compView.applied ? "screening,interviewing,offer,applied" : "screening,interviewing,offer");
  const ctx = loadCtx();
  const head = compsHead();
  const host = h("div", {}, skelRows(2), skelRows(5));
  const path = "/api/comps?" + query;
  const wait = ctx.wait("Loading the comparison", { kind: "comps", path });  // the loading panel, if it is slow
  const place = ctx.shell(head, wait?.node, host);
  try { await ctx.swr(path, d => { place(); drawComps(d); }); wait?.finish(true); }
  catch (e) {
    wait?.finish(false);
    if (isAbort(e)) throw e;
    if (picked) { pickSave(null); toast("Something picked is gone: back to the live ones"); return renderComps(); }
    place();
    head.pipSay({ phase: "failed" });
    fill(host, partError(e, () => render(), "the comparison"));
  }
}
const compsHead = state => pipHead("comps", pagehead("Comps", "Opportunities and companies side by side. Pay as posted comes from the job; what recruiters told you " +
  "and what you know of a company you add with Pay details and Company health (or `jobwatch comp` and `jobwatch health`)."), state);

// One calm line at the top when two live processes decide more than two weeks apart (comps.decision_gap words it, so the
// text report and the tool say the same). It is worked out from your dates, and says so; it is not part of the ranking.
function timingNote(t) {
  if (!t) return null;
  return h("div", { class: "timing-note", role: "note" }, icon("clock", 18),
    h("div", {}, h("div", { class: "tn-k" }, "Timing", h("span", {}, " · worked out from your dates, not part of the ranking")),
      h("p", {}, t.line)));
}

function drawComps(d) {
  const rows = d.opportunities, editing = rows.find(o => o.key === compView.editing);
  const picked = compView.picked;
  compView.ranks = new Map(d.suggestion.ranking.map((r, n) => [r.key, { n, r }]));
  const include = checkLine(compView.applied, "Include applications still at applied");
  include.box.onchange = () => { compView.applied = include.box.checked; remember("comps.applied", compView.applied ? "1" : ""); render(); };
  compView.odds = new Map();  // each job's likelihood controls (the table's and the phone card's), kept in step
  const colour = () => "--sc:var(--accent)";  // one accent for every column: the stage no longer colours it
  const table = h("div", { class: "table-wrap comp-table" }, h("table", { class: "comps" },
    h("thead", {}, h("tr", { class: "hd" }, h("th", { class: "lbl" }, ""), rows.map(o => h("th", { style: colour(o) }, compHead(o, false)))),
      h("tr", { class: "acts" }, h("th", { class: "lbl" }, ""), rows.map(o => h("th", { style: colour(o) }, compActions(o))))),
    h("tbody", {}, COMP_ROWS.map((r, i) => [opensStand(i) ? h("tr", { class: "sect" }, h("th", { class: "lbl" }, "Where it stands"),
      h("td", { colspan: rows.length }, STAND_NOTE)) : null,
    h("tr", { class: compRowClass(i) }, h("th", { class: "lbl" }, compLabel(r[0])), rows.map(o => h("td", {}, compValue(o, d, r))))]))));
  const cards = h("div", { class: "comp-cards" }, rows.map(o => h("div", { class: "panel", style: colour(o) },
    compHead(o), h("dl", {}, COMP_ROWS.map((r, i) => [opensStand(i) ? h("dt", { class: "sect" }, h("b", {}, "Where it stands"), h("span", {}, STAND_NOTE)) : null,
      h("dt", {}, compLabel(r[0])), h("dd", {}, compValue(o, d, r))])))));
  const company = compView.health && rows.find(o => o.company === compView.health);
  const form = editing ? compForm(editing) : company ? healthForm(company.company, company.health) : null;
  put(compsHead({ rows: rows.length, offers: rows.filter(o => o.status === "offer").length }),
    timingNote(d.timing), suggestionPanel(d.suggestion, rows), comparePicker(d),
    picked ? null : h("div", { style: "margin:10px 0" }, include.el),
    form,
    rows.length ? [table, cards] : emptyState("Nothing to compare yet: add a job or a company above."));
  if (form && compView.reveal) form.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "center" });
  compView.reveal = false;
  stickCompHead();
}

