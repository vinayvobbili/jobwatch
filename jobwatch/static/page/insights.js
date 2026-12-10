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

// -- skills: what the matching jobs ask for that the resume doesn't show, and where to learn it
const skillsView = { timeline: null, covered: false };
const TIMELINES = [["week", "Week"], ["month", "Month"], ["quarter", "Quarter"], ["any", "Any"]];

async function renderSkills() {
  const q = skillsView.timeline ? "?timeline=" + skillsView.timeline : "";
  await dataTab(loadCtx(), "/api/skills" + q, { what: "your skills", kind: "skills", draw: drawSkills,
    head: pipHead("skills", pagehead("Skills to build", "What your matching jobs ask for that your resume doesn't show, and where to learn it.")),
    skeleton: layout([skelHero(2), skelPanel()], skelCards(4)) });
}

function drawSkills(d) {
  skillsView.timeline = d.timeline;
  const gaps = d.skills.filter(s => !s.on_resume), shown = skillsView.covered ? d.skills : gaps;
  const jobChip = j => h("button", { class: "chip", style: "border:0;cursor:pointer", title: "Open this job",
    onclick: () => openDetails(j.key) }, `${j.company}: ${j.title}`);
  const card = sk => h("div", { class: "card skill" + (sk.gap_count ? " must" : "") },
    h("h2", {}, sk.name, sk.on_resume ? h("span", { class: "chip hit", style: "margin-left:8px" }, "on your resume") : null),
    h("div", { class: "small muted" }, `Asked for in ${sk.count} of ${sk.of} jobs`,
      sk.gap_count ? h("b", { style: "color:var(--warn)" }, ` · a missing must-have in ${sk.gap_count} scored job${sk.gap_count === 1 ? "" : "s"}`) : null),
    sk.years ? h("div", { class: "small muted", style: "margin-top:4px" },
      "Some ask for years of it: a course gives you something concrete to point to, not the years.") : null,
    sk.options.length ? h("ul", { class: "opts" }, sk.options.map(o =>
      h("li", { class: o.fits ? null : "later", title: o.fits ? null : "Takes longer than your timeline" },
        link(o.url, o.name), h("span", { class: "small muted" }, o.provider),
        h("span", { class: "chip" }, o.kind), h("span", { class: "chip" + (o.cost === "free" ? " hit" : "") }, o.cost),
        h("span", { class: "chip" }, o.time_label)))) : null,
    sk.more.length ? h("div", { class: "small more" }, h("span", { class: "muted" }, "More: "), sk.more.map(m => link(m.url, m.provider))) : null,
    sk.jobs.length ? h("div", { class: "chips", style: "margin-top:10px" }, sk.jobs.map(jobChip)) : null);
  const side = h("div", {},
    hero([[d.jobs, "matching jobs"], [gaps.length, "skills to build", "lead"]]),
    panel("How soon", segmented(TIMELINES, d.timeline, t => { skillsView.timeline = t; render(); })),
    panel(null, h("label", { class: "small" }, (() => {
      const c = h("input", { type: "checkbox" });
      c.checked = skillsView.covered;
      c.onchange = () => { skillsView.covered = c.checked; render(); };
      return c;
    })(), " Include skills you already have")),
    d.has_resume ? null : panel(null, h("p", { class: "small muted" }, "Add your resume in ",
      h("a", { href: "#settings", onclick: e => { e.preventDefault(); go("settings"); } }, "Settings"),
      " to see which of these you already have.")));
  const other = d.other_gaps.length ? h("div", {}, section("Other gaps from fit scores", d.other_gaps.length),
    h("div", { class: "card" }, h("ul", { class: "opts" }, d.other_gaps.map(g =>
      h("li", {}, link(g.search, g.gap), h("span", { class: "small muted" }, `${g.company}: ${g.title}`)))))) : null;
  const blockers = d.blockers.length ? h("div", {}, section("Gaps no course closes", d.blockers.length),
    h("div", { class: "card" }, h("ul", { class: "opts" }, d.blockers.map(b =>
      h("li", {}, h("b", {}, b.label), h("span", { class: "small muted" },
        b.gaps.map(g => `${g.company}: ${g.gap}`).join(" · "))))))) : null;
  put(pipHead("skills", pagehead("Skills to build", `What your matching jobs ask for that your resume doesn't show, and where to learn it. From ${d.jobs} jobs${d.scored ? `, ${d.scored} with fit scores` : ""}.`),
      { jobs: d.jobs, resume: d.has_resume, gaps: gaps.length }),
    layout(side, h("div", {},
      h("div", { class: "cards grid-cards" }, shown.length ? shown.map(card)
        : d.jobs ? emptyState(plain("Your resume covers what your matching jobs ask for. 💪"))
        : emptyState("No matching jobs yet.", h("div", { class: "row", style: "justify-content:center;margin-top:10px" }, checkNowButton()))),
      other, blockers)));
}

// -- activity: what jobwatch has been doing (checking the boards, reading job-alert mail, scoring, pay), newest
// first, and what it's doing now. It asks again every 10 seconds while it's open; details left open stay open.
// One list at a time (the kinds each shows), so the hundreds of jobs scored don't bury the board checks and emails.
const ACT_KINDS = [["boards", "Job Boards"], ["mail", "Gmail"], ["score,pay,logos", "Scored"], ["prep", "Prep sheets"]];
// the list an event's kind is shown in ("score" → "score,pay,logos"), so a notice opens Activity where it is
function actListFor(kind) { return (ACT_KINDS.find(([k]) => k.split(",").includes(kind)) || ACT_KINDS[0])[0]; }
const activityView = { kind: remembered("activity.kind", "boards"), open: new Set(), timer: null, seen: "0" };
const ACT_ICON = { boards: "refresh", mail: "inbox", score: "sparkle", pay: "dollar", logos: "cloud", prep: "file" };
// what started it, said only when it was you: the schedule and the background are what jobwatch always does
// A backfill's rows (resumescore.BACKFILL*) are about applications already sent: each says nothing was reopened, and
// looks apart from what happened today (a stack for an icon, a dashed edge).
const ACT_BY = { page: "You asked for a check",
  "resume-backfill": "Past application, for analysis only. Nothing was reopened.",
  "resume-backfill-skipped": "Past applications, left as they were sent. Nothing was reopened; nothing to do." };
const actBackfill = e => (e.by || "").startsWith("resume-backfill");

// A link to a job a row is about: its card on its tab (see openJobCard), its details when it has no card.
function actJobLink(ref, label) {
  const where = CARD_TAB[ref.status] ? `its card in ${TAB_NAMES[CARD_TAB[ref.status]]}` : "its details";
  return h("a", { class: "act-job", href: "#", title: `${ref.company}: ${ref.title}. Opens ${where}`,
    onclick: e => { e.preventDefault(); openJobCard(ref); } }, label || `${ref.company}: ${ref.title}`);
}

// A row's line, with the job it names a link when exactly one job is meant and its "Company: Title" is in the line.
// The rows that name several jobs list them (see actJobsList); one whose line doesn't name its job says "About".
function actWhat(e) {
  const refs = e.jobs || [];
  const one = refs.length === 1 ? refs[0] : null;
  const name = one && `${one.company}: ${one.title}`;
  const at = name ? e.text.indexOf(name) : -1;
  if (at < 0) return [e.text];
  return [e.text.slice(0, at), actJobLink(one), e.text.slice(at + name.length)];
}

function actAbout(e) {
  const one = (e.jobs || []).length === 1 ? e.jobs[0] : null;
  return one && !e.text.includes(`${one.company}: ${one.title}`)
    ? h("div", { class: "small act-about" }, "About ", actJobLink(one)) : null;
}

// The jobs of a row that is about several, each a link, folded like the details.
function actJobsList(e, open) {
  const refs = e.jobs || [];
  if (refs.length < 2) return null;
  const more = h("details", { class: "act-jobs" }, h("summary", {}, `${refs.length} jobs`),
    h("ul", {}, refs.map(r => h("li", {}, actJobLink(r)))));
  more.open = open.has(e.at + "#jobs");
  more.ontoggle = () => more.open ? open.add(e.at + "#jobs") : open.delete(e.at + "#jobs");
  return more;
}

function activityTick() {
  clearTimeout(activityView.timer);
  activityView.timer = setTimeout(() => {
    if (tab !== "activity") return;
    if (document.hidden || healthBusy) activityTick(); else render();
  }, 10000);
}

async function renderActivity() {
  // a notice not seen yet (a strong fit, say) opens the list it's in, not the one picked last time; the pick stays
  if (notices.list) { activityView.kind = notices.list; notices.list = null; }
  // what's worth a look and new since you last looked stands out; looking marks it seen (see watchNotices)
  // (what was new when the tab opened stays marked while it refreshes itself)
  if (!main.classList.contains("quiet")) activityView.seen = remembered("activity.seen", "0");
  // the list's own calls (the logs the watchlist names, and the events of the list shown) are made together, and the
  // page is drawn once both are here (a log's lines come with its list of logs)
  const ctx = loadCtx();
  const host = h("div", {}, layout([skelPanel(), skelPanel()], skelRows(8)));
  const evPath = "/api/activity?kind=" + (activityView.kind.startsWith("log:") ? ACT_KINDS[0][0] : activityView.kind);
  const wait = ctx.wait("Loading the activity", { kind: "activity", path: evPath });  // the loading panel, if it is slow
  wait?.parts(2);  // the logs, and the events
  const head = activityHead();
  const place = ctx.shell(head, wait?.node, host);
  // The events are what the page is for: it is drawn as they land, and the panel goes with it. The other programs' logs
  // only add their chips (and are the page itself when one of them is shown, which waits for them): they are drawn in
  // when they land, and a failure of them is a note with Retry, the events staying.
  let logsData = null, events = null, logsError = null;
  const needsLogs = () => activityView.kind.startsWith("log:");
  const maybe = () => {
    if (!events || (needsLogs() && !logsData)) return;
    place();
    drawActivity(logsData?.logs || [], events, logsError);
    wait?.finish(true);
    ctx.drawn();
  };
  try {
    await Promise.all([
      ctx.swr("/api/activity-logs", x => { logsData = x; maybe(); }).then(() => wait?.part(), e => {
        if (isAbort(e) || needsLogs()) throw e;
        logsError = e;
        maybe();
      }),
      ctx.swr(evPath, x => { events = x; maybe(); }).then(() => wait?.part())]);
    wait?.finish(true);
  } catch (e) {
    wait?.finish(false);
    if (isAbort(e)) throw e;
    place();
    head.pipSay({ phase: "failed" });
    fill(host, partError(e, () => render(), "the activity list"));
  }
  activityTick();
}
const activityHead = state => pipHead("activity", pagehead("Activity",
  "What jobwatch has been doing: checking the boards, reading your job-alert emails, scoring jobs and looking up pay. It updates by itself."), state);

function drawActivity(logs, d, logsError = null) {
  // other programs' logs the watchlist names (ui.activity_logs) get a chip each, beside jobwatch's own lists
  const kinds = [...ACT_KINDS, ...logs.map(l => ["log:" + l.name, l.name])];
  if (!kinds.some(([k]) => k === activityView.kind)) activityView.kind = ACT_KINDS[0][0];
  const log = logs.find(l => "log:" + l.name === activityView.kind);
  const seen = activityView.seen, newest = d.events.find(e => e.notable)?.at;
  if (newest && newest > remembered("activity.seen", "0")) remember("activity.seen", newest);
  const s = d.now.score;
  const now = [d.now.boards && "Checking the boards for new jobs",
    s.running && `Scoring ${s.current || "jobs"}` + (s.left ? ` · ${s.left} left` : ""),
    d.now.pay && "Looking up expected pay on Levels.fyi"].filter(Boolean);
  const line = (text, idle) => h("div", { class: "now-line" + (idle ? " idle" : "") }, h("span", { class: "dot" }), text);
  const side = h("div", {},
    panel("Now", now.length ? now.map(t => line(t)) : line("Nothing running", true)),
    panel("Show", segmented(kinds, activityView.kind, k => {
      activityView.kind = k;
      remember("activity.kind", k);
      render();
    })),
    logsError ? partError(logsError, () => render(), "the other programs' logs") : null);
  const rows = [];
  let day = "";
  for (const e of log ? [] : d.events) {
    const at = new Date(e.at);
    const label = at.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" });
    if (label !== day) rows.push(h("div", { class: "acts-day" }, day = label));
    let more = null;
    if (e.detail.length && e.by !== "resume-backfill-skipped") {  // its details name the jobs it links already
      more = h("details", {}, h("summary", {}, `${e.detail.length} detail${e.detail.length === 1 ? "" : "s"}`),
        h("ul", {}, e.detail.map(x => h("li", {}, x))));
      more.open = activityView.open.has(e.at);
      more.ontoggle = () => more.open ? activityView.open.add(e.at) : activityView.open.delete(e.at);
    }
    const one = (e.jobs || []).length === 1 ? e.jobs[0] : null;
    rows.push(h("div", { class: "act" + (e.ok ? "" : " fail") + (e.notable ? " notable" : "") + (e.notable && e.at > seen ? " unseen" : "")
        + (actBackfill(e) ? " backfill" : ""),
      title: e.notable ? "Worth a look" : null },
      // the time first, so a day's list reads down the clock
      h("span", { class: "when", title: `${at.toLocaleString()} (${ago(e.at)})` },
        at.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })),
      icon(actBackfill(e) ? "layers" : ACT_ICON[e.kind] || "file", 16),
      h("div", { class: "body" }, h("div", { class: "what" }, actWhat(e)), actAbout(e),
        ACT_BY[e.by] ? h("div", { class: "small muted" }, ACT_BY[e.by]) : null, actJobsList(e, activityView.open), more),
      // for the keyboard and the hover: a button to the one job's card, beside the link in the line
      one ? h("button", { class: "btn ghost act-open", title: `Open ${one.company}: ${one.title}`,
        onclick: () => openJobCard(one) }, "open card", icon("arrow", 12)) : null));
  }
  if (log) {
    // a log's last lines, newest first; a line with no time of its own sits under the day above it
    if (!log.exists) rows.push(h("div", { class: "quiet-note" }, "No log yet"));
    else if (!log.lines.length) rows.push(h("div", { class: "quiet-note" }, "Nothing in this log yet"));
    for (const e of log.lines) {
      const at = e.at ? new Date(e.at) : null;
      const label = at ? at.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" }) : day;
      if (label && label !== day) rows.push(h("div", { class: "acts-day" }, day = label));
      rows.push(h("div", { class: "act" },
        h("span", { class: "when sec", title: at ? `${at.toLocaleString()} (${ago(at.toISOString())})` : null },
          at ? at.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" }) : ""),
        icon("file", 16),
        h("div", { class: "body" }, h("div", { class: "what logline" }, actWhat(e)), actAbout(e)),
        h("span", { class: "src-badge" }, log.name)));
    }
  }
  put(activityHead({ boards: d.now.boards, scoring: s.running, left: s.left, pay: d.now.pay, attention: (d.attention || []).length,
      logsError: !!logsError }),
    layout(side, h("div", {}, activityView.kind === ACT_KINDS[0][0] ? boardsNeedingAttention(d.attention) : null,
      rows.length ? rows
      : emptyState("Nothing yet. What jobwatch does shows up here as it happens."))));
}

// -- Boards that fail (failures.py). A board is shown in plain words ("Not found (404): this board no longer exists at
// that address") with its raw error folded away and the actions that fit: Retry now (reads just that board, with a
// ticker), Resume (a paused board), Remove (with Undo). Used by Activity's "Boards needing attention" and by the
// Companies list in Settings. `hl` is a board's status (failures.status); `after(result)` redraws the caller's view.
let healthBusy = 0;  // actions in flight: Activity doesn't redraw itself under them
const HEALTH_NOTES = new Map();  // entry -> what its last Retry now said, kept while it fails
// entry -> { hl, said, at }: a board read after its check was passed in a browser window (Solve in browser). It no
// longer needs attention, so it would vanish: its row stays, saying what was read, until OK or 10 minutes.
const HEALTH_SOLVED = new Map();
const solvedNow = () => [...HEALTH_SOLVED.values()].filter(x => Date.now() - x.at < 600000);
const healthName = hl => hl.name || hl.entry;
function healthBadge(hl) {
  const word = hl.state === "paused" ? `Paused: ${hl.label.replace(/ \(.*\)/, "").toLowerCase()}` : hl.label;
  return h("span", { class: `badge health ${hl.state} ${hl.kind}`, title: hl.plain }, word);
}
// "since Nov 25 · slow 2 of last 5 checks", or for a paused board when it is asked again
function healthMeta(hl) {
  const day = iso => new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  return [hl.state === "paused" ? `paused ${ago(hl.since)}` : hl.since ? `since ${day(hl.since)}` : null,
    hl.history || (hl.streak > 1 ? `${hl.streak} checks in a row` : null),
    hl.next_try ? `asked again about ${day(hl.next_try)}` : null].filter(Boolean).join(" · ");
}
function healthActions(hl, after, note) {
  const name = healthName(hl);
  const run = async (btn, text, fn) => {
    const label = [...btn.childNodes], all = [...btn.parentElement.querySelectorAll("button")];
    const stop = buttonBusy(btn, text);  // a ring, the word and the seconds
    all.forEach(b => { b.disabled = true; });
    healthBusy++;
    note.textContent = "";
    try { await fn(); stop(true); } catch (e) { stop(); note.textContent = e.message; }
    finally {
      healthBusy--;
      btn.replaceChildren(...label);
      all.forEach(b => { b.disabled = false; });
    }
  };
  const retry = h("button", { class: "btn", type: "button", title: "Read just this board again now",
    onclick: () => run(retry, "Retrying…", async () => {
      const r = await api("/api/board/retry", { entry: hl.entry });
      if (r.ok) {
        HEALTH_NOTES.delete(hl.entry);
        toast(`${name} answers: ${r.jobs.toLocaleString()} open job${r.jobs === 1 ? "" : "s"}.`, null, "win");
      } else HEALTH_NOTES.set(hl.entry, `Still failing: ${r.error}`);
      after(r);
    }) }, icon("refresh", 13), "Retry now");
  // A bot check ("prove you are human"): jobwatch opens the site in a window of its own, the person passes the check
  // there, and jobwatch reads the board in that window (challenge.py). The card says how it goes each second.
  const solve = h("button", { class: "btn primary", type: "button",
    title: "Opens the site in a browser window of jobwatch's own: pass its check there, then jobwatch reads the jobs and closes the window",
    onclick: () => run(solve, "In the window…", async () => {
      let s = await api("/api/board/solve", { entry: hl.entry });
      note.classList.add("wait");
      try {
        while (s.stage !== "done") {
          note.textContent = s.line;
          await new Promise(r => setTimeout(r, 1000));
          s = await api(`/api/board/solve?entry=${encodeURIComponent(hl.entry)}`);
        }
      } finally { note.classList.remove("wait"); }
      if (s.ok || !s.status) {  // read, or read nothing from a board that no longer fails: its row would vanish
        HEALTH_NOTES.delete(hl.entry);
        HEALTH_SOLVED.set(hl.entry, { hl, said: s.said, ok: s.ok, at: Date.now() });
      } else HEALTH_NOTES.set(hl.entry, s.said);
      after(s);
    }) }, icon("external", 13), "Solve in browser");
  const resume = h("button", { class: "btn primary", type: "button", title: "Read this board again from the next check on",
    onclick: () => run(resume, "Resuming…", async () => {
      await api("/api/board/resume", { entry: hl.entry });
      HEALTH_NOTES.delete(hl.entry);
      toast(`Resumed ${name}. It is read at the next check.`, async () => {
        await api("/api/board/pause", { entry: hl.entry, kind: hl.kind, raw: hl.raw });
        after({ paused: true });
      }, "win", "Undo", 8000);
      after({ resumed: true });
    }) }, icon("check", 13), "Resume");
  const remove = h("button", { class: "btn ghost", type: "button", title: `Stop watching ${name} (Undo right after)`,
    onclick: () => run(remove, "Removing…", async () => {
      const gone = await api("/api/board/remove", { entry: hl.entry });
      HEALTH_NOTES.delete(hl.entry);
      toast(`Removed ${name} from your watchlist.`, async () => {
        await api("/api/board/restore", { board: gone.board, at: gone.at, state: gone.state });
        after({ restored: true, at: gone.at });
      }, "onward", "Undo", 8000);
      after({ removed: true, entry: hl.entry });
    }) }, icon("x", 13), "Remove");
  return [hl.state === "paused" ? resume : null, hl.challenge ? solve : null, hl.kind === "unsupported" ? null : retry, remove];
}
// What Solve in browser does, under a board blocked by a bot check; and, when a check passed before stopped working, that.
function solveHint(hl) {
  if (!hl.challenge) return null;
  const lost = hl.clearance_lost ? `The check you passed in a browser window stopped working ${ago(hl.clearance_lost)}: the site asks again. ` : "";
  return h("div", { class: "hl-hint" }, lost + "Solve in browser opens the site in a window of jobwatch's own (not your browser). " +
    "Pass its check there, then jobwatch reads the jobs and closes the window; later checks reuse it while the site allows.");
}
function healthRow(hl, after) {
  const note = h("div", { class: "hl-note", role: "status" }, HEALTH_NOTES.get(hl.entry) || "");
  return h("div", { class: "health-row", "data-entry": hl.entry },
    h("div", { class: "hl-main" },
      h("div", {}, healthBadge(hl), h("span", { class: "hl-name" }, healthName(hl)), h("span", { class: "hl-id" }, hl.entry)),
      h("div", { class: "hl-plain" }, hl.plain),
      solveHint(hl),
      h("div", { class: "hl-meta" }, healthMeta(hl)),
      hl.raw ? h("details", {}, h("summary", {}, "Details"), h("code", {}, hl.raw)) : null),
    h("div", { class: "hl-acts" }, healthActions(hl, after, note)), note);
}
// A board just read through Solve in browser (HEALTH_SOLVED): what was read, or that nothing was, until OK.
function solvedRow(x, after) {
  return h("div", { class: "health-row solved" + (x.ok ? "" : " nothing"), "data-entry": x.hl.entry },
    h("div", { class: "hl-main" },
      h("div", {}, h("span", { class: "badge health" + (x.ok ? " read" : "") }, x.ok ? "Read" : "Read nothing"),
        h("span", { class: "hl-name" }, healthName(x.hl)),
        h("span", { class: "hl-id" }, x.hl.entry)),
      h("div", { class: "hl-plain", role: "status" }, x.said)),
    h("div", { class: "hl-acts" }, h("button", { class: "btn ghost", type: "button", title: "Done: take this row away",
      onclick: () => { HEALTH_SOLVED.delete(x.hl.entry); after(); } }, icon("check", 13), "OK")));
}
// Activity's group of every board that fails or is paused, shown once however many checks said so.
function boardsNeedingAttention(list) {
  const solved = solvedNow().filter(x => !(list || []).some(hl => hl.entry === x.hl.entry));
  if ((!list || !list.length) && !solved.length) return null;
  const el = h("div", { class: "panel health-panel", id: "needs-attention" },
    h("h4", {}, icon("alert", 15), "Boards needing attention", h("span", { class: "n" }, (list || []).length)),
    h("p", { class: "small muted" }, "Each is said here once, not at every check. A board that is gone is paused for you " +
      "and asked again once a week, in case the company is back."),
    (list || []).map(hl => healthRow(hl, () => render())), solved.map(x => solvedRow(x, () => render())));
  return el;
}

const STAR_URL = "https://github.com/vinayvobbili/jobwatch", TIP_URL = "https://ko-fi.com/vinayvobbili";
// How much a keyword matters (keywords: word -> 1, 2 or 3), as three stars: a click on one sets it, arrow keys too.
// The choice is kept in the element's data-value; changed() says it moved.
const KW_WEIGHTS = ["matters", "matters more", "matters most"];
function kwWeight(value, changed) {
  const el = h("div", { class: "kww", role: "radiogroup", "aria-label": "How much it matters" });
  const show = n => {
    el.dataset.value = n;
    el.title = KW_WEIGHTS[n - 1];
    stars.forEach((b, i) => {
      b.classList.toggle("on", i < n);
      b.setAttribute("aria-checked", String(i === n - 1));
      b.tabIndex = i === n - 1 ? 0 : -1;
    });
  };
  const pick = n => { show(n); changed(); };
  const stars = KW_WEIGHTS.map((label, i) => h("button", { type: "button", role: "radio", title: label, "aria-label": label,
    onclick: () => pick(i + 1) }, "★"));
  el.addEventListener("keydown", e => {
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    pick(Math.min(3, Math.max(1, Number(el.dataset.value) + step)));
    stars[el.dataset.value - 1].focus();
  });
  el.append(...stars);
  show(Math.min(3, Math.max(1, Math.round(value))));
  return el;
}
function renderSettings() {
  const s = settings, f = s.filters || {};
  const companies = s.companies.map(c => ({ ...c }));
  const companyList = h("div", { class: "companies" });
  const watching = h("span", { class: "muted small" });
  let editing = null;  // the company whose name, careers link and search words are being edited
  // Its name as shown; careers: the company's own site, where its jobs link while its board's hosted pages are
  // offline; and, for a board with a search of its own, words that search is asked for too (search_words), for a
  // company with more openings than one check reads. Edited in place; saved with the rest.
  const editRow = c => {
    const name = textInput(c.name, c.board), careers = textInput(c.careers, "https://… (only if its board's pages are offline)");
    name.oninput = () => { c.name = name.value.trim(); };
    careers.oninput = () => { c.careers = careers.value.trim(); };
    let words = null;
    if ((s.word_search || []).includes(c.source)) {
      words = textInput((c.search_words || []).join(", "), "Search words, e.g. robotics, compiler engineer");
      words.setAttribute("aria-label", "Search words");
      words.oninput = () => { c.search_words = words.value.split(",").map(w => w.trim()).filter(Boolean); };
    }
    queueMicrotask(() => name.focus());  // once the row is in the page; a timer's turn could come after another box's
    return h("div", { class: "company editing" }, h("div", { class: "who" },
      h("span", {}, `${c.source}:${c.board}`), name, careers, words,
      words ? h("span", { class: "words-hint" }, "Search words, separated by commas: this company's own search is " +
        `asked for each too, for one with more openings than a check reads (at most ${s.max_search_words}).`) : null),
      h("button", { class: "btn", onclick: () => { editing = null; drawCompanies(); } }, "Done"));
  };
  // A board that fails or is paused (c.health, see failures.py) says so in plain words under its name, with Retry now,
  // Resume and Remove. Those act at once (on the watchlist file and the store); the rest of this card saves with Save.
  const refreshHealth = async () => {
    settings = await api("/api/settings");
    for (const c of companies) {
      c.health = (settings.companies.find(x => x.source === c.source && x.board === c.board) || {}).health;
    }
    drawCompanies();
  };
  const healthAfter = async r => {
    if (r.removed) {
      const i = companies.findIndex(x => `${x.source}:${x.board}` === r.entry);
      if (i >= 0) companies.splice(i, 1);
      editing = null;
    } else if (r.restored) {
      settings = await api("/api/settings");
      for (const c of settings.companies) {
        if (!companies.some(x => x.source === c.source && x.board === c.board)) companies.splice(Math.min(r.at, companies.length), 0, { ...c });
      }
    }
    try { await refreshHealth(); } catch { drawCompanies(); }
  };
  const drawCompanies = () => (watching.textContent = `Watching ${companies.length} ${companies.length === 1 ? "company" : "companies"}`,
    companyList.replaceChildren(...(companies.length ? companies.map((c, i) => i === editing ? editRow(c) :
    // c.error: a source this version can't read (a newer jobwatch's). It's skipped; remove it or update jobwatch.
    h("div", { class: "company" + (c.error ? " bad" : "") + (c.health || HEALTH_SOLVED.has(`${c.source}:${c.board}`) ? " health" : ""), title: c.error || null }, monogram(c.name || c.board),
      h("div", { class: "who" }, h("b", {}, c.name || c.board), h("span", {}, `${c.source}:${c.board}`),
        c.careers ? h("span", { title: "Its jobs link to the company's own careers site" }, link(c.careers, "careers site ↗")) : null,
        c.search_words && c.search_words.length ? h("span", { class: "also",
          title: `Its own search is also asked for: ${c.search_words.join(", ")}` }, icon("search", 11), c.search_words.join(", ")) : null,
        c.error ? h("span", { class: "err" }, "Unknown source: update jobwatch or remove") : null),
      h("button", { class: "x", title: `Edit ${c.name || c.board}'s ${(s.word_search || []).includes(c.source) ? "name, careers link or search words" : "name or careers link"}`, "aria-label": "Edit",
        onclick: () => { editing = i; drawCompanies(); } }, icon("pencil", 13)),
      h("button", { class: "x", title: `Stop watching ${c.name || c.board}`, "aria-label": "Remove",
        onclick: () => { companies.splice(i, 1); editing = null; drawCompanies(); } }, "✕"),
      c.health ? healthRow(c.health, healthAfter)
      : HEALTH_SOLVED.has(`${c.source}:${c.board}`) ? solvedRow(HEALTH_SOLVED.get(`${c.source}:${c.board}`), drawCompanies) : null))
    : [h("div", { class: "muted small" }, "No companies yet.")])));
  drawCompanies();

  const finder = companyFinder(hit => companies.some(c => c.source === hit.source && c.board === hit.board),
    (hit, typed) => { companies.push({ source: hit.source, board: hit.board, name: hit.name || typed }); drawCompanies(); },
    // kept at once (the file's version comes back with it), and in what Save sends, so Save doesn't take it off
    async name => { sug.watch_always = (await api("/api/companies/keep", { company: name })).kept; });

  const inp = filterInputs(f);
  const { locations, country, minPay, requirePay, maxAge } = inp;
  const departments = areaInput(f.exclude_departments, "sales\nrecruiting");

  // filters.flags: not filters, warnings on queued jobs whose posting says this (words, and why it matters)
  const flags = ruleList("flags", Object.keys(f.flags || {}), (s.rules || {}).flags, { warnings: f.flags || {} });

  // Keywords, several to a row: the word, how much it matters (kwWeight) and ✕. Enter in a word starts the next one.
  const kwRows = h("div", { class: "kws" });
  const addKw = (k = "", w = 1) => {
    const word = h("input", { type: "text", placeholder: "e.g. Python", "aria-label": "Keyword" }); word.value = k;
    const weight = kwWeight(w, () => kwRows.dispatchEvent(new Event("change", { bubbles: true })));
    const row = h("div", { class: "kwi" }, word, weight,
      h("button", { type: "button", class: "kwx", title: "Remove this keyword", "aria-label": "Remove this keyword",
        onclick: () => row.remove() }, "✕"));
    word.addEventListener("keydown", e => {
      if (e.key !== "Enter" || e.isComposing || !word.value.trim()) return;
      e.preventDefault();
      addKw().focus();
    });
    kwRows.append(row);
    return word;
  };
  Object.entries(s.keywords || {}).forEach(([k, w]) => addKw(k, w));
  if (!Object.keys(s.keywords || {}).length) addKw();

  // How often the page checks the boards by itself (fetch_every). A value written by hand that isn't one of these
  // shows as itself, and is kept.
  const EVERY = [["1h", "every hour"], ["3h", "every 3 hours"], ["6h", "every 6 hours"], ["12h", "every 12 hours"],
    ["1d", "once a day"], ["8am, 2pm, 8pm", "at 8 AM, 2 PM and 8 PM"],
    ["off", "only when I ask for a check"]];
  const everyNow = s.fetch_every === null || s.fetch_every === undefined ? "6h"
    : ["0", "false", "no", "never"].includes(String(s.fetch_every).toLowerCase()) ? "off" : String(s.fetch_every);
  const every = h("select", {}, EVERY.some(([v]) => v === everyNow) ? null : h("option", { value: everyNow }, everyNow),
    EVERY.map(([v, label]) => h("option", { value: v }, label)));
  every.value = everyNow;

  // Today's picks (display.today) and the pace (pace.daily, pace.max). Blank: the default, shown greyed.
  const D = s.defaults, pace = s.pace || {};
  const picksN = numInput((s.display || {}).today, D.display.today), daily = numInput(pace.daily, D.pace.daily),
    most = numInput(pace.max, D.pace.max);
  // Today's Posted within chip (display.today_defaults.posted) and how age lowers Best fit's order (display.age_decay).
  const decayNow = (s.display || {}).age_decay || {};
  const postedN = numInput(((s.display || {}).today_defaults || {}).posted, D.display.today_defaults.posted),
    grace = numInput(decayNow.grace_days, D.display.age_decay.grace_days),
    perDay = numInput(decayNow.per_day, D.display.age_decay.per_day, { step: 0.1 }),
    cutoff = numInput(decayNow.cutoff_days, D.display.age_decay.cutoff_days);

  // Fit scores: where the model runs and what's tried when it can't (aiSetup), which model, and when it scores by
  // itself (on for the local model unless set).
  const scoring = s.scoring || {};
  const aiS = aiSetup(s), backend = aiS.select;
  aiS.showUsage();  // each backend's counts and cost, on its card
  const autoDefault = () => backend.value === "local";
  const auto = checkLine(scoring.auto ?? autoDefault(), "Score new jobs by themselves while the page is open");
  backend.addEventListener("change", () => { if (scoring.auto === undefined) auto.box.checked = autoDefault(); });
  // Background scoring through the Message Batches API, half price, landing in minutes to hours, while Claude scores
  // first in the chain as shown above (scoring.backend, or a dated Claude step ahead of it); the Score button and
  // every other score asked for in the page stay one instant call. With another scorer first it shows, switched
  // off, saying why (hidden, it looked like a setting left off).
  const batchApi = checkLine(scoring.batch_api, "Half price for background scoring: Claude through the Batches API " +
    "(scores land in minutes to hours). The Score button stays instant");
  const batchWhy = h("span", { class: "muted small" });
  batchApi.el.append(batchWhy);
  const showBatch = () => {
    const claude = aiS.first() === "claude";
    batchApi.box.disabled = !claude;
    if (!claude) batchApi.box.checked = false;
    batchApi.el.classList.toggle("off", !claude);
    batchWhy.textContent = claude ? "" : " · only when Claude API scores first";
  };
  aiS.onChain(showBatch); showBatch();
  const top = numInput(scoring.top, D.scoring.top);
  const perCompany = numInput(scoring.per_company, 0);
  const prompts = fitPromptsCard(s.fit_prompts);
  const scoringValues = () => {
    const out = merged(scoring, { ...aiS.values(), top: numberOf(top), auto: auto.box.checked === autoDefault() ? null : auto.box.checked,
      batch_api: aiS.first() === "claude" && batchApi.box.checked ? true : null,
      per_company: numberOf(perCompany) || null });
    if (prompts && prompts.editable) {  // otherwise the watchlist's are kept as they are
      const edited = prompts.edited();
      if (Object.keys(edited).length) out.prompts = edited; else delete out.prompts;
    }
    return out;
  };
  const chatC = chatCard(s), payC = payCard(s), alertsC = alertsCard(s), goalsC = goalsCard(s);
  const applicantC = applicantCard(s), extensionC = extensionCard(), incomingC = incomingCard(s), autoreadC = autoreadCard(s);
  const resumeKit = textInput(s.resume_kit, "resume");
  const tailorC = setCard("tailor", "Tailor resumes", "optional",
    h("p", { class: "small muted lead" }, "Prepare on a queued job can draft a resume for it with resume-kit " +
      "and keeps the PDF with the application, so Apply and the extension attach it. " +
      (s.tailor_ready ? "resume-kit is ready." : s.tailor_setup)),
    h("div", { class: "fields" },
      field("resume-kit command", resumeKit, "Blank: the `resume` command on your PATH. Otherwise its full path, " +
        "e.g. ~/tools/resume-kit/.venv/bin/resume.", "span3")));
  tailorC.classList.add("full");

  // Companies to watch (suggestions) and Skills to build (learning)
  const sug = s.suggestions || {}, learning = s.learning || {};
  const halfLife = numInput(sug.half_life, D.suggestions.half_life, { min: 1, max: 3650 });
  const sugLimit = numInput(sug.limit, D.suggestions.limit, { min: 1, max: 50 });
  const timeline = choice(TIMELINES.map(([v, label]) => [v, v === "any" ? "Any time" : `Within a ${label.toLowerCase()}`]),
    learning.timeline || D.learning.timeline);
  const near = textInput(learning.near, "e.g. Boulder, CO");
  const exampleJobs = numInput(learning.jobs, D.learning.jobs);

  const saveMsg = h("span", { class: "small muted", role: "status" });
  const head = pipHead("settings", pagehead("Settings", h("span", {}, "Your watchlist, saved to ", h("code", {}, s.path))),
    { companies: companies.length });
  const pipNote = now => head.pipSay({ companies: companies.length, ...now });
  const save = async () => {
    const keywords = {};
    for (const row of kwRows.children) {
      const word = row.querySelector("input");
      if (word.value.trim()) keywords[word.value.trim()] = Number(row.querySelector(".kww").dataset.value);
    }
    await Promise.all([flushRules(inp), flags.flush()]);
    const filters = mergeFilters(f, { ...filterValues(inp), exclude_departments: unlines(departments.value),
      flags: flags.warnings() });
    // theme and width save on their own
    const shown = settings.display || {};
    const display = merged(settings.display, {
      today: numberOf(picksN),
      today_defaults: merged(shown.today_defaults, { posted: numberOf(postedN) }),
      age_decay: merged(shown.age_decay, { grace_days: numberOf(grace), per_day: numberOf(perDay), cutoff_days: numberOf(cutoff) }) });
    fill(saveMsg, busyNote("Saving…")); saveMsg.className = "small muted";
    pipNote({ saving: true });
    try {
      await api("/api/settings", { companies: companies.map(c => ({ ...c, careers: c.careers || null })),
        filters, keywords, scoring: scoringValues(), chat: chatC.values(),
        learning: merged(learning, { timeline: timeline.value === D.learning.timeline && !learning.timeline ? null
          : timeline.value, near: textOf(near), jobs: numberOf(exampleJobs) }),
        display, pace: merged(pace, { daily: numberOf(daily), max: numberOf(most) }),
        pay: merged(payC.values(), goalsC.payValues()), alerts: alertsC.values(), incoming: incomingC.values(),
        goals: goalsC.goals(), comps: goalsC.weights(), applicant: applicantC.values(), autoread: autoreadC.values(),
        resume_kit: textOf(resumeKit),
        suggestions: merged(sug, { half_life: numberOf(halfLife), limit: numberOf(sugLimit) }),
        fetch_every: every.value === everyNow && (s.fetch_every === null || s.fetch_every === undefined) ? null : every.value });
      settings = await api("/api/settings");
      saveMsg.textContent = "Saved."; saveMsg.className = "small muted";
      pipNote({ saved: true });
      if (companies.length) toast("Saved. Look at the boards now?", startCheck, null, "Check now", 8000);
    } catch (e) { saveMsg.textContent = e.message; saveMsg.className = "small error"; pipNote({ error: true }); }
  };

  const companiesCard = setCard("companies", "Companies you watch", null,
    h("div", { class: "row find" }, h("div", { style: "flex:1" }, finder.input), finder.button),
    finder.out,
    h("div", { class: "row between" }, watching,
      h("div", { class: "row every" }, h("span", { class: "small muted" }, "Check for new jobs"), every,
        checkNowButton("Check boards now", "btn ghost"))),
    companyList);
  companiesCard.classList.add("full");

  const filtersCard = setCard("filters", "What you're looking for", "a job must pass these to show",
    h("div", { class: "fields" },
      field("Job titles", inp.titles.el, "A job shows when its title has one of these. Plain words match in any order; " +
        "“quotes” keep them in order. A card is a rule with conditions; Advanced shows the rules as patterns.", "wide"),
      field("Leave out titles with", inp.exclude.el, "Whole words: “intern” leaves out Intern, not Internal Tools. " +
        "End a word with … for its endings (recruit… is recruiter and recruiting).", "wide"),
      field("Leave out postings that mention", inp.excludeText.el,
        "Matched in the whole posting, as whole words; jobs listed without their text still show.", "wide"),
      field("Try a job title", inp.tryBox, "Whether a job with this title would show, and the rule that decides it.", "wide"),
      field("Leave out companies", inp.excludeCompanies,
        "One per line, by name. A lasting rule for companies you never want: their jobs aren't shown, scored, notified " +
        "or put in digests (their boards are still checked). To only hide one from Today, untick it in Today's Companies list."),
      field("Places", h("div", { class: "stack" }, locations, country), "“remote”, or a city or state, one per line."),
      field("Leave out departments", departments, "One per line, for boards that list a department."),
      field("Your state", inp.home, "US only: remote jobs open only in other states are left out."),
      field("Companies with an office near you", inp.nearOffices,
        "One per line. Their jobs anywhere show, to ask the recruiter about working from that office; " +
        "`jobwatch offices` finds the ones that have posted jobs in your places."),
      field("Minimum pay per year" + payIn(), h("div", { class: "stack" }, minPay,
        h("label", { class: "check" }, requirePay, h("span", {}, "Only jobs that list pay"))),
        "Jobs that don't list pay still show, unless ticked."),
      field("Posted within (days)", maxAge, "Older postings are left out."),
      field("Minimum fit score", h("div", { class: "fitrange" }, inp.minFit, inp.fitOut),
        "Hides jobs scored below it; jobs not scored yet still show."),
      field("Warnings", flags.el,
        "Not filters: a queued job whose posting says this is flagged, with why it matters (the name on each card).", "wide")));
  filtersCard.classList.add("full");

  const cards = [
    goalsC,
    companiesCard,
    filtersCard,
    setCard("keywords", "Keywords", "jobs mentioning these rank higher; a title match counts double",
      kwRows, h("div", { class: "row kw-foot" },
        h("button", { type: "button", class: "btn", onclick: () => addKw().focus() }, "Add keyword"),
        h("span", { class: "small muted" }, KW_WEIGHTS.map((w, i) => `${"★".repeat(i + 1)} ${w}`).join(" · "),
          " · Enter in a keyword starts the next one"))),
    setCard("today", "Today's picks and your pace", null,
      h("div", { class: "fields" },
        field("Today shows the top", picksN, "In the order you sort by; 0 shows every match."),
        field("Today opens on posted within (days)", postedN, "The Posted within chip Today starts on: 7 days unless " +
          "you set it; 0 starts on Any. A choice you make there is kept in this browser."),
        field("Best fit: days before older postings rank lower", grace, "A posting this new or newer isn't marked down."),
        field("Best fit: points lost a day after that", perDay, "Taken off the posting's rank score, never its fit " +
          "score or badge, so a month-old posting needs a clearly better fit than a fresh one. 0 turns this off."),
        field("Best fit: days after which a posting sorts last", cutoff, "Older than this, a posting is listed below " +
          "every younger one. 0: no cutoff."),
        field("Applications a day", daily, "Today and the queue count them; 0 turns this off."),
        field("At most", most, "Past this, a note says the rest can wait. Nothing is ever blocked."))),
    writersCard(),
    setCard("resume", "Your resume and fit scores", "optional",
      uploadField("resume", ".pdf,.docx,.txt,.md", s.resume, "Fit scores compare a posting's requirements with your resume. " +
        `They need the scoring add-on: ${s.install_score || "pip install 'jobwatch[score]'"}.`),
      aiS.el,
      h("div", { class: "fields" },
        contextField(s),
        field("Score per digest", top, "jobwatch digest scores this many new jobs; 0 none."),
        field("Per company a day", perCompany, "The most jobs from one company the page scores by itself a day; " +
          "Score still scores any. 0: no cap.")),
      auto.el, batchApi.el),
    setCard("providers", "Cloud providers", null, providersCard(s, aiS)),
    setCard("people", "People you know", "optional",
      uploadField("connections", ".zip,.csv", s.connections, "On LinkedIn: Settings → Data privacy → Get a copy of your " +
        "data. Upload the archive (.zip) LinkedIn emails you, and each job shows who you know there, the people you " +
        "actually talk to first (from how often you've messaged, recommended or endorsed each other). Only those " +
        "counts are kept, never your messages. Connections.csv on its own works too. Everything stays on this " +
        "computer.")),
    scoresCard(),
    prompts,
    chatC,
    payC,
    alertsC,
    incomingC,
    setCard("suggestions", "Companies to watch", "suggested from alerts, jobs you add and HN posts",
      h("div", { class: "fields" },
        field("Recent counts more", halfLife, "Days: a job this old counts half as much as today's."),
        field("Companies listed", sugLimit, "Today's panel shows up to 5 of them."))),
    setCard("skills", "Skills to build", null,
      h("div", { class: "fields" },
        field("How soon", timeline, "Courses longer than this are greyed."),
        field("Programs near", near, "A city, for certificate programs nearby. Blank: your first place."),
        field("Example jobs", exampleJobs, "Jobs listed with each skill."))),
    displayCard(s),
    uiCard(),
    updatesCard(),
    applicantC,
    tailorC,
    extensionC,
    autoreadC,
  ].filter(Boolean);

  // A bar that stays on screen: a link to each card, what's unsaved, and Save.
  // Sub tabs: one group of cards at a time. Every card stays in the page (just hidden), so Save reads all of them.
  const tabEls = SET_GROUPS.map(g => h("button", { type: "button", role: "tab", id: "set-tab-" + g.id, "data-group": g.id,
    "aria-controls": "set-panel", onclick: () => showGroup(g.id) }, g.label));
  const tablist = h("div", { class: "links", role: "tablist", "aria-label": "Settings" }, tabEls);
  tablist.addEventListener("keydown", e => {
    const i = tabEls.findIndex(t => t.tabIndex === 0);
    const to = { ArrowRight: (i + 1) % tabEls.length, ArrowLeft: (i - 1 + tabEls.length) % tabEls.length, Home: 0,
      End: tabEls.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault(); showGroup(SET_GROUPS[to].id); tabEls[to].focus();
  });
  const bar = h("div", { class: "snav" }, tablist,
    saveMsg, h("button", { class: "btn primary", onclick: save }, icon("check", 14), "Save settings"));
  const grid = h("div", { class: "settings-grid", id: "set-panel", role: "tabpanel" }, cards);
  function showGroup(id, { card = null, hash = true } = {}) {
    const g = SET_GROUPS.find(x => x.id === id) || SET_GROUPS[0];
    for (const c of cards) c.hidden = !g.cards.includes(c.id.slice(4));
    for (const t of tabEls) {
      const on = t.dataset.group === g.id;
      t.setAttribute("aria-selected", String(on)); t.tabIndex = on ? 0 : -1;
    }
    grid.setAttribute("aria-labelledby", "set-tab-" + g.id);
    remember("settings.tab", g.id);
    if (hash) history.replaceState(null, "", "#settings/" + g.id);
    if (card) setTimeout(() => document.getElementById(card)?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }
  renderSettings.show = showGroup;
  const wanted = pageOfHash(location.hash, TABS);
  showGroup(wanted && wanted.tab === "settings" && wanted.sub ? wanted.sub : remembered("settings.tab", SET_GROUPS[0].id),
    { card: wanted && wanted.card });
  const dirty = e => {
    if (e.target.closest("#set-display, #set-ui")) return;  // these save at once
    saveMsg.textContent = "Unsaved changes"; saveMsg.className = "small unsaved";
    pipNote({ dirty: true });
  };
  grid.addEventListener("input", dirty);
  grid.addEventListener("change", dirty);
  grid.addEventListener("click", e => { if (e.target.closest(".company .x, .kw .btn, .kwx, .prompt .btn, .list-item .btn")) dirty(e); });
  put(head, bar, grid,
    h("div", { class: "row end" }, h("button", { class: "btn primary", onclick: save }, icon("check", 14), "Save settings")),
    // jobwatch has no usage tracking, so a star is the only way its author learns anyone uses it
    h("p", { class: "small muted", style: "text-align:center;margin-top:24px" }, "Does jobwatch help your search? ",
      h("a", { href: STAR_URL, target: "_blank", rel: "noopener" }, "Star it on GitHub"),
      ": jobwatch has no usage tracking, so a star is the only way I know it helps. Landed an interview? ",
      h("a", { href: TIP_URL, target: "_blank", rel: "noopener" }, "Buy me a $1 coffee"), "."));
}

