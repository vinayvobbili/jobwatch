"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: the Insights, Skills and Activity tabs, and boards that fail.

// -- insights: numbers, trends and comparisons from your own applications. insights.py works them out on this computer
// (no model, nothing fetched); the page draws them. Every number, bar and dot opens the applications behind it.
// the quick ranges; days picked by hand are "custom", which no chip stands for
const INS_PRESETS = [["week", "This week"], ["30", "30 days"], ["90", "90 days"], ["year", "This year"], ["all", "All time"]];
const insightsView = { preset: remembered("insights.preset", "all"), from: remembered("insights.from", ""),
  to: remembered("insights.to", ""), scorer: "" };
const INS_SIDES = { reached: "Reached a person", unseen: "Rejected unseen", open: "Still open", other: "Withdrawn or closed" };
const INS_STEPS = ["Applied", "Reached a person", "Interview", "Final round", "Offer"];
const INS_STEP_COLORS = ["var(--ins-open)", "var(--ins-reached)", "var(--s-interviewing)", "var(--accent-2)", "var(--s-offer)"];
const INS_SAYS = { finding: ["sparkle", "Stands out"], lean: ["eye", ""], none: ["check", ""], fact: ["bulb", ""],
  young: ["clock", ""], few: ["info", ""] };
// A value as insights.py counts it (Python's str): the drill-down picks the same applications the counts were made of.
const insVal = v => v === null || v === undefined ? "None" : v === true ? "True" : v === false ? "False" : String(v);
const insPlural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const insMonday = day => addDays(day, -((new Date(day + "T00:00:00Z").getUTCDay() + 6) % 7));
const insMonth = (m, long) => { const [y, n] = m.split("-").map(Number); return long ? `${MONTHS[n - 1]} ${y}` : MONTHS[n - 1]; };
// The days the range picked stands for: [from, to] ("" for open-ended).
function insightsDates() {
  const v = insightsView, today = localDay(new Date().toISOString());
  if (v.preset === "custom") return [v.from, v.to];
  if (v.preset === "week") return [insMonday(today), ""];
  if (v.preset === "year") return [today.slice(0, 4) + "-01-01", ""];
  if (v.preset === "30" || v.preset === "90") return [addDays(today, -Number(v.preset)), ""];
  return ["", ""];
}
function insightsQuery() {
  const [from, to] = insightsDates();
  const q = new URLSearchParams(Object.entries({ from, to, scorer: insightsView.scorer }).filter(([, v]) => v)).toString();
  return q ? "?" + q : "";
}

async function renderInsights() {
  await dataTab(loadCtx(), "/api/insights" + insightsQuery(), { what: "your insights", kind: "insights", draw: drawInsights,
    head: insightsHead(), bar: insightsBar(), skeleton: h("div", {}, skelHero(4), skelPanel(), skelRows(4)) });
}

function insightsHead(state) {
  return pipHead("insights", pagehead("Insights", "Numbers, trends and comparisons from your own applications, worked out on this computer."), state);
}

function insightsPick(preset) {
  insightsView.preset = preset;
  for (const k of ["preset", "from", "to"]) remember("insights." + k, insightsView[k]);
  render();
}

// Which applications the tab counts, by the day applied: a quick range or two days of your own, and those as a CSV file.
function insightsBar() {
  const v = insightsView, [from, to] = insightsDates();
  const chips = INS_PRESETS.map(([k, label]) => h("button", { type: "button", class: "datebar-chip", "aria-pressed": String(v.preset === k),
    onclick: () => insightsPick(k) }, label));
  const day = (value, label) => { const el = h("input", { type: "date", "aria-label": label, title: label }); el.value = value; return el; };
  const a = day(from, "Applied from"), b = day(to, "Applied up to");
  a.onchange = b.onchange = () => { v.from = a.value; v.to = b.value; insightsPick("custom"); };
  const field = (word, input) => h("label", { class: "datebar-day" }, h("span", {}, word), input);
  const csv = h("button", { class: "btn datebar-csv", type: "button", title: "One row per application in these dates, for a spreadsheet" },
    icon("download", 15), "CSV");
  csv.onclick = () => insightsCsv(csv);
  return h("div", { class: "datebar" },
    h("span", { class: "datebar-lbl", title: "Applications applied in these dates" }, h("i", {}, icon("calendar", 17)), "Applied"),
    h("div", { class: "datebar-chips", role: "group", "aria-label": "Which applications" }, chips),
    h("div", { class: "datebar-dates", "data-on": v.preset === "custom" ? "" : null },
      field("From", a), h("span", { class: "datebar-arrow", "aria-hidden": "true" }, icon("arrow", 14)), field("To", b)),
    csv);
}

async function insightsCsv(btn) {
  const label = [...btn.childNodes];
  const stop = buttonBusy(btn, "Preparing…");
  btn.disabled = true;
  try {
    const r = await fetch("/api/insights/csv" + insightsQuery(), { headers: { "X-Jobwatch-Token": TOKEN } });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
    const named = /filename\*=UTF-8''([^;]+)/.exec(r.headers.get("Content-Disposition") || "");
    saveBlob(await r.blob(), named ? decodeURIComponent(named[1]) : "jobwatch-applications.csv");
    stop(true);
  } catch (e) { stop(false); toast(e.message); }
  btn.disabled = false;
  btn.replaceChildren(...label);
}

// The applications behind a number, in a large dialog: one row each, newest first unless `sort` says otherwise; a row
// opens the job.
function openInsRows(title, list, { note = "", sort = null } = {}) {
  const opener = document.activeElement;
  const shade = h("div", { class: "overlay rank-shade ins-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog", role: "dialog", "aria-modal": "true", "aria-label": title, tabindex: "-1" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (opener?.isConnected && opener !== document.body) opener.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // the job opened from it is on top: Esc is its
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const rows = [...list].sort(sort || ((x, y) => (y.applied || "").localeCompare(x.applied || "")));
  const num = (v, unit = "") => v === null || v === undefined ? "" : `${v}${unit}`;
  const out = r => h("span", { class: "ins-out", style: `--c:var(--ins-${r.side})` }, h("i", {}), INS_SIDES[r.side]);
  const table = h("div", { class: "table-wrap" }, h("table", { class: "ins-table" },
    h("thead", {}, h("tr", {}, ["Application", "Applied", "Outcome", "Got to", "Days to answer", "How applied", "System", "Fit",
      "Keywords", "Resume score"].map(c => h("th", {}, c)))),
    h("tbody", {}, rows.map(r => h("tr", {},
      h("td", {}, h("button", { class: "open", type: "button", title: "Open this job", onclick: () => openDetails(r.key) }, r.company),
        h("div", { class: "small muted" }, r.title)),
      h("td", {}, fmtDay(r.applied, localDay(new Date().toISOString()))), h("td", {}, out(r)), h("td", {}, INS_STEPS[r.step]),
      h("td", { class: "num", title: r.batch ? "Marked on a catch-up day: left out of timing" : null },
        num(r.days), r.batch ? h("div", { class: "small muted" }, "catch-up") : null),
      h("td", {}, r.channel), h("td", {}, r.system), h("td", { class: "num" }, num(r.fit)), h("td", { class: "num" }, num(r.ats, "%")),
      h("td", { class: "num" }, num(r.resume_score)))))));
  box.append(h("div", { class: "rk-head" }, icon("layers", 20),
      h("div", { class: "rk-title" }, h("h2", {}, title), h("div", { class: "small muted" }, insPlural(rows.length, "application") + (note ? ` · ${note}` : ""))),
      closeButton(close)),
    h("div", { class: "ins-dialog-body" }, rows.length ? table : emptyState("None here.")));
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
}

// A bar chart in HTML: items [{label, value, text?, tip, cls?, color?, onclick?}], scaled to `max` (else the tallest).
function insBars(items, { max = 0, ends = false } = {}) {
  const top = max || Math.max(1, ...items.map(i => i.value || 0)), say = items.length <= 26;
  return h("div", {}, h("div", { class: "ins-bars" }, items.map((it, n) => h("button", { type: "button", title: it.tip, "aria-label": it.tip,
      onclick: it.onclick || null, disabled: !it.onclick },
    say ? h("span", { class: "v" }, it.text ?? String(it.value ?? "")) : null,
    h("span", { class: "ins-b" + (it.value ? "" : " zero") + (it.cls ? " " + it.cls : ""),
      style: `height:${it.value ? `calc((100% - 18px) * ${Math.max(.02, it.value / top)})` : "2px"};${it.color ? `--bc:${it.color};` : ""}` +
        `animation-delay:${Math.min(n * 25, 500)}ms` })))),
    ends && items.length > 1 ? h("div", { class: "ins-axis ends" }, h("span", {}, items[0].label), h("span", {}, items[items.length - 1].label))
      : h("div", { class: "ins-axis" }, items.map(it => h("span", { title: it.label }, it.label))));
}

function drawInsights(d) {
  const t = d.tiles, rows = d.rows, today = d.today, min = d.min_decided;
  const findings = d.tests.filter(x => x.holds);
  const head = insightsHead({ all: d.all, n: t.applications, decided: t.decided, findings: findings.length });
  const bar = insightsBar();
  if (!d.all) return put(head, bar, livelyEmpty("curious", "Your insights start with your first application",
    "Mark a job applied, or add one you applied to elsewhere, and this tab counts the replies, the trends and what the ones " +
    "that reach a person have in common. All of it worked out on this computer.",
    h("button", { class: "btn primary", type: "button", onclick: () => go("applied") }, icon("plus", 14), "Go to Applications")));
  if (!t.applications) return put(head, bar, emptyState("No applications in these dates.",
    h("button", { class: "btn primary", type: "button", style: "margin-top:10px", onclick: () => insightsPick("all") },
      icon("calendar", 14), "Show all time")));
  const open = (title, list, opts) => openInsRows(title, list, opts);
  const timed = rows.filter(r => r.side === "unseen" && r.days !== null && r.days >= 0 && !r.batch);
  const testOf = (field, value) => d.tests.find(x => x.field === field && (value === undefined || x.value === value));
  const detail = x => `Chance of a split at least this lopsided if it made no difference: ${x.p}; allowing for the ` +
    `${d.tests.length} comparisons made: ${x.adjusted}.`;
  const badge = x => !x ? null : x.holds ? h("span", { class: "ins-badge finding", title: detail(x) }, "Stands out")
    : x.p < .05 ? h("span", { class: "ins-badge lean", title: detail(x) + " Could be chance." }, "Worth watching") : null;

  // the six numbers
  const tile = (n, label, sub, list, cls, tip, opts) => {
    const num = h("div", { class: "num" }, "0");
    if (typeof n === "number" && Number.isInteger(n)) countUp(num, n); else num.textContent = n ?? "–";
    return h("button", { type: "button", class: "stat " + (cls || ""), title: tip, onclick: () => open(label[0].toUpperCase() + label.slice(1), list, opts) },
      num, h("div", { class: "lbl" }, label), sub ? h("div", { class: "sub" }, sub) : null);
  };
  const pct = (a, b) => b ? Math.round(100 * a / b) : 0;
  const tiles = h("div", { class: "ins-tiles" },
    tile(t.applications, "applications sent", d.range.first ? `since ${fmtDay(d.range.from || d.range.first, today)}` : "", rows, "",
      "Every application in these dates"),
    tile(t.heard_back, "heard back", `${pct(t.heard_back, t.applications)}% of sent`,
      rows.filter(r => r.side === "reached" || r.status === "rejected"), "", "A person reached out, or a rejection came"),
    tile(t.reached, "reached a person", t.decided ? `${t.reached_rate}% of ${t.decided} decided` : "none decided yet",
      rows.filter(r => r.side === "reached"), "lead", "A screen, an interview or more: a person looked"),
    tile(t.unseen, "rejected unseen", "no screen or interview", rows.filter(r => r.side === "unseen"), "",
      "Rejected with no screen or interview recorded"),
    tile(t.open, "still open", "no answer yet", rows.filter(r => r.side === "open"), "", "Applied, and nobody has answered yet"),
    tile(t.median_days, "median days to a rejection", `${t.timed} timed` + (t.batch ? `, ${t.batch} catch-ups left out` : ""),
      timed, "", "From applying to a rejection with no screen. Rejections marked on a catch-up day are left out.",
      { sort: (x, y) => x.days - y.days, note: "fastest first" }));

  // what this suggests, and the funnel
  const says = h("ul", { class: "ins-says" }, d.suggestions.map(s => {
    const [ic, tag] = INS_SAYS[s.kind] || INS_SAYS.fact;
    const behind = s.field && s.value !== undefined ? rows.filter(r => insVal(r[s.field]) === s.value)
      : s.field ? rows.filter(r => (r.side === "reached" || r.side === "unseen") && r[s.field] !== null) : null;
    return h("li", { "data-kind": s.kind, title: s.detail || null }, icon(ic, 16),
      h("div", {}, tag ? h("b", { class: "tag" }, tag) : null, s.text,
        behind ? h("button", { class: "link", type: "button", onclick: () => open(s.value !== undefined ? `${s.value}` : s.text.split(":")[0], behind,
          s.value === undefined ? { sort: (x, y) => (y[s.field] ?? -1) - (x[s.field] ?? -1), note: "highest first" } : undefined) }, "Show them") : null));
  }));
  const funnel = h("div", { class: "ins-funnel" }, d.funnel.map((s, i) => h("button", { type: "button",
      title: `${s.label}: ${s.n}` + (s.of_previous !== null ? ` (${s.of_previous}% of the step before)` : ""),
      onclick: () => open(i ? `Got to: ${s.label}` : "Applied", rows.filter(r => r.step >= i)) },
    h("span", {}, s.label), h("div", { class: "lane" }, h("div", { class: "fillbar",
      style: `width:${Math.max(1.5, s.of_applied || 0)}%;--fc:${INS_STEP_COLORS[i]};animation-delay:${i * 90}ms` })),
    h("span", { class: "n" }, String(s.n), s.of_previous !== null ? h("small", {}, ` · ${s.of_previous}%`) : null))));
  const top = h("div", { class: "ins-row" },
    h("div", { class: "panel" }, h("h4", {}, "What this suggests"), says,
      h("p", { class: "ins-note" }, "From fixed rules on your own numbers. A difference is called out only when it holds after allowing for every " +
        "comparison made; hover a line for the figures.")),
    h("div", { class: "panel" }, h("h4", {}, "Funnel"), funnel,
      h("p", { class: "ins-note" }, "Each step counts the ones that got at least that far; the percent is of the step before.")));

  // trends
  const monthRows = m => rows.filter(r => r.month === m);
  const weekly = insBars(d.weeks.map(w => ({ label: fmtDay(w.week, today), value: w.n, color: "var(--grad)",
    tip: `Week of ${fmtDay(w.week, today)}: ${insPlural(w.n, "application")}`,
    onclick: w.n ? () => open(`Applied the week of ${fmtDay(w.week, today)}`, rows.filter(r => r.applied && insMonday(r.applied) === w.week)) : null })),
    { ends: d.weeks.length > 12 });
  const rate = insBars(d.months.map(m => ({ label: `${insMonth(m.month)} (${m.decided})`, value: m.rate || 0,
    text: m.rate === null ? "–" : `${m.rate}%`, cls: m.young ? "young" : "", color: "var(--ins-reached)",
    tip: `${insMonth(m.month, true)}: ${m.reached} of ${m.decided} decided reached a person; ${m.n} applied, ${m.open} still open` +
      (m.young ? ". Most are still open, so this will move." : ""),
    onclick: () => open(`Applied in ${insMonth(m.month, true)}`, monthRows(m.month)) })), { max: 100 });
  const buckets = insBars(d.timing.buckets.map(b => ({ label: b.label, value: b.n, color: "var(--ins-unseen)",
    tip: `${b.label}: ${insPlural(b.n, "rejection")} with no screen`,
    onclick: b.n ? () => open(`Rejected unseen, ${b.label} after applying`, timed.filter(r => r.days >= b.low && r.days <= b.high)) : null })));
  const medians = insBars(d.months.map(m => ({ label: `${insMonth(m.month)} (${m.timed})`, value: m.median_days || 0,
    text: m.median_days === null ? "–" : `${m.median_days}d`, color: "var(--accent-2)",
    tip: `${insMonth(m.month, true)}: median ${m.median_days ?? "–"} days, from ${insPlural(m.timed, "timed rejection")}`,
    onclick: m.timed ? () => open(`Rejected unseen, applied in ${insMonth(m.month, true)}`, timed.filter(r => r.month === m.month),
      { sort: (x, y) => x.days - y.days, note: "fastest first" }) : null })));
  const catchups = Object.entries(d.timing.batch_days);
  const key = (...items) => h("div", { class: "ins-key" }, items.map(([c, text, hatch]) => h("span", {}, h("i", { class: hatch ? "hatch" : null, style: `--c:${c}` }), text)));
  const trends = h("div", { class: "ins-grid" },
    h("div", { class: "panel" }, h("h4", {}, "Applications per week"), weekly),
    h("div", { class: "panel" }, h("h4", {}, "Reached a person, by month applied"), rate,
      key(["var(--ins-reached)", "share of the decided (in brackets) that reached a person"], ["var(--ins-reached)", "most still open: will move", true])),
    h("div", { class: "panel" }, h("h4", {}, "Days to a rejection with no screen"), buckets,
      h("p", { class: "ins-note" }, `${insPlural(d.timing.n, "rejection")} timed, to the day each was marked or read from mail.` +
        (catchups.length ? ` Left out: ${catchups.map(([day, n]) => `${fmtDay(day, today)} (${n})`).join(", ")}, days with ` +
          `${d.timing.batch_min} or more marked at once, which say nothing of when the answer came.` : "") +
        (d.timing.before_applied ? ` ${d.timing.before_applied} dated before applying are left out too.` : ""))),
    h("div", { class: "panel" }, h("h4", {}, "Median days to a rejection, by month applied"), medians,
      h("p", { class: "ins-note" }, "In brackets: how many rejections each median rests on.")));

  // side by side
  const sideBy = h("div", { class: "panel" }, h("h4", {}, "Reached a person and rejected unseen, side by side"),
    h("div", { class: "ins-side" }, d.measures.map(m => insStrips(m, d, rows, testOf(m.id), badge, min))),
    h("p", { class: "ins-note" }, "Each dot is an application (click it to open it); the dark line is the median. Values that are missing are " +
      "left out, and the count says how many each side rests on."));

  // the kinds
  const kinds = h("div", { class: "ins-cards" }, d.breakdowns.map(b => {
    const most = Math.max(1, ...b.values.map(e => e.n)), FEW = 8;
    const more = b.values.length > FEW + 1 ? h("button", { class: "btn ghost more", type: "button" }, `Show all ${b.values.length}`) : null;
    const body = h("tbody", {}, b.values.map((e, n) => {
      const x = testOf(b.id, e.value);
      const say = e.missing ? `${e.n} · not compared`
        : e.decided < min ? `${e.reached} of ${e.decided} decided · too few to say`
        : `${e.reached} of ${e.decided} reached (${e.rate}%)`;
      return h("tr", { class: e.missing ? "missing" : null, hidden: more && n >= FEW && !e.missing },
        h("td", { class: "val" }, h("button", { type: "button", title: `Show the ${e.n} with ${b.label.toLowerCase()}: ${e.value}`,
          onclick: () => open(`${b.label}: ${e.value}`, rows.filter(r => insVal(r[b.id]) === e.value)) }, e.value)),
        h("td", { class: "ins-cell" }, h("div", { class: "ins-stack", title: `${e.n}: ${e.reached} reached a person, ${e.unseen} rejected unseen, ` +
            `${e.open} still open, ${e.other} withdrawn or closed` },
          ["reached", "unseen", "open", "other"].map(s => e[s] ? h("span", { style: `width:${100 * e[s] / most}%;--c:var(--ins-${s})` }) : null))),
        h("td", { class: "say" }, say, badge(x)));
    }));
    if (more) more.onclick = () => { for (const tr of body.rows) tr.hidden = false; more.remove(); };
    return h("div", { class: "panel ins-kind" }, h("h4", {}, b.label), h("table", {}, body), more);
  }));
  const kindsHead = h("div", {}, section("By kind", d.breakdowns.length),
    key(...Object.entries(INS_SIDES).map(([s, label]) => [`var(--ins-${s})`, label])),
    t.decided < 2 * min ? h("p", { class: "ins-note" }, `Comparisons start at ${2 * min} decided; you have ${t.decided}. ` +
      "The counts are here already.") : null);

  put(head, bar, tiles, top, section("Trends", ""), trends, sideBy, kindsHead, kinds, insCoverage(d, rows));
}

// One number's dot strips: reached a person, rejected unseen and still open on one scale, each with its median.
function insStrips(m, d, rows, test, badge, min) {
  const byKey = new Map(rows.map(r => [r.key, r]));
  const values = ["reached", "unseen", "open"].flatMap(s => m.points[s].map(p => p[0]));
  const hi = m.id === "posting_age" ? Math.max(30, Math.ceil(Math.max(0, ...values) / 10) * 10) : 100;
  const at = v => `${Math.max(0, Math.min(100, 100 * v / hi))}%`;
  const a = m.spread.reached, b = m.spread.unseen;
  const verdict = test ? badge(test) || h("span", { class: "small muted", title: `Chance of a gap this large if they didn't differ: ${test.p}.` },
      "no clear difference")
    : h("span", { class: "small muted" }, `too few to compare (each side needs ${min})`);
  const strip = s => {
    const sp = m.spread[s], lack = m.lacking[s];
    return h("div", { class: "ins-strip", style: `--c:var(--ins-${s})` },
      h("span", { class: "ins-who" }, h("i", {}), INS_SIDES[s]),
      h("div", { class: "track" }, m.points[s].map(([v, key]) => {
        const r = byKey.get(key);
        return h("button", { class: "dot", type: "button", style: `left:${at(v)}`, title: `${r ? `${r.company}: ${r.title}` : key} · ${v}${m.unit}`,
          "aria-label": `${r ? r.company : key}, ${v}${m.unit}`, onclick: () => openDetails(key) });
      }), sp.n ? h("span", { class: "med", style: `left:${at(sp.median)}`, title: `Median ${sp.median}${m.unit}` }) : null),
      h("span", { class: "stat-txt" }, sp.n ? `median ${sp.median}${m.unit} · ${sp.n}` : "none", lack ? ` (${lack} without)` : ""));
  };
  return h("div", { class: "ins-measure" },
    h("h5", {}, m.label, m.scorer ? h("small", {}, `scores by ${m.scorer} only`) : null,
      a.n && b.n ? h("small", {}, `median ${a.median}${m.unit} against ${b.median}${m.unit}`) : null, verdict),
    ["reached", "unseen", "open"].map(strip),
    h("div", { class: "ins-scale" }, h("span", {}), h("div", {}, h("span", {}, "0"), h("span", {}, `${hi}${m.unit}`)), h("span", {})));
}

// What each number rests on, why the rest lack it, and the free local fill-in: keyword checks. Fit and resume scores come
// from a model you run yourself; this tab never starts one.
function insCoverage(d, rows) {
  const scorers = Object.entries(d.scorers);
  const meters = h("div", { class: "ins-cover" }, d.coverage.map(c => h("div", {},
    h("div", {}, h("b", {}, c.label), h("span", { class: "small muted" }, ` · ${c.have} of ${c.of}`)),
    h("div", { class: "meter" }, h("span", { style: `width:${c.of ? 100 * c.have / c.of : 0}%` })),
    h("div", { class: "why" }, Object.entries(c.why).map(([why, n]) => `${why} ${n}`).join(" · ") || "every one has it"))));
  const acts = h("div", { class: "ins-acts" });
  if (d.checkable) {
    const btn = h("button", { class: "btn primary", type: "button" }, icon("search", 14), `Check ${insPlural(d.checkable, "resume")} now`);
    btn.onclick = async () => {
      const stop = buttonBusy(btn, "Checking…");
      btn.disabled = true;
      try {
        const got = await api("/api/insights/check", {}, undefined, undefined, 600);
        stop(true);
        toast(`${insPlural(got.checked, "keyword check")} added in ${got.seconds} s.`);
        render();
      } catch (e) { stop(false); btn.disabled = false; fill(btn, icon("search", 14), `Check ${insPlural(d.checkable, "resume")} now`); toast(e.message); }
    };
    acts.append(btn, h("span", { class: "small muted" }, `Keyword coverage of the resume you sent against its posting, on this computer ` +
      `and free: about ${Math.max(2, Math.round(d.checkable / 10))} seconds. Kept, so it's done once.`));
  }
  if (scorers.length > 1) {
    const pick = h("select", { "aria-label": "Whose resume scores to compare" }, scorers.map(([name, n]) => h("option", { value: name }, `${name} (${n})`)));
    pick.value = d.scorer;
    pick.onchange = () => { insightsView.scorer = pick.value; render(); };
    acts.append(h("label", { class: "small ins-scorer" }, "Resume scores by ", pick));
  }
  return h("div", { class: "panel", style: "margin-top:14px" }, h("h4", {}, "What each number rests on"), meters, acts,
    h("p", { class: "ins-note" }, (d.scorer ? `Resume scores from different scorers are never mixed: only ${d.scorer}'s are compared. ` : "") +
      "Fit and resume scores come from a model you run yourself; this tab never starts one. Everything here is worked out on this computer."));
}

