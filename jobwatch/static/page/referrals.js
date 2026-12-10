"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: the Referrals tab and people added by hand.

// -- referrals: the people you know at companies with jobs you're tracking, and whom to ask. Use puts someone
// ahead of closer ties, Don't use hides them from every "You know" line (they wait in the fold to be restored);
// people in the watchlist's connections_skip are listed there too, but only that file changes them.
// One card per company, in a grid that fills the width, so what the people there share is said once. It shows what suits
// you, not what exists: the good fits at the company (a job you queued or applied to, or a fit at or above the Fit
// minimum, and not a title the watchlist's filters turn down), the best five of them, then the jobs not scored yet and the
// total as small text. Below, a slim row per person you know there (the closest first), the first four and "+ N more
// people". "See the good fits" opens a large dialog on its Good fits tab, with Applied and queued, Not scored, All and
// People a click away (search, sort; the arrow keys step through the companies). The search box finds a person by name,
// company or title and keeps the company's card with just the people it matched. The jobs you are working are always
// worth a line.
const REF_LIVE = ["queued", "applied", "screening", "interviewing", "offer"];
const REF_TOP = 3;
const REF_CAP = 3;
// A long list shows this many at a time, with a button for more: the cards (500 companies are 500 cards), the people left out and a dialog's rows.
const REF_PAGE = 24;
const REF_ROWS = 100;
// The furthest a company's jobs have got comes first.
const REF_FURTHEST = ["offer", "interviewing", "screening", "applied", "queued"];
const REF_SORTS = { fit: "Best fit first", count: "Most good fits", people: "Most people you know", recent: "Last messaged", name: "A-Z" };
// "Hide companies with no good fits" is remembered as referrals.nogood; it was "Hide companies with no openings" (referrals.noopen):
// an old "on" carries over to the new key, and the old one is cleared.
function refNoGoodRemembered() {
  if (remembered("referrals.noopen", "")) { remember("referrals.nogood", "1"); remember("referrals.noopen", ""); }
  return remembered("referrals.nogood", "") === "1";
}
const refView = { q: remembered("referrals.q", ""), sort: remembered("referrals.sort", "fit"), ask: false, working: false, foldOpen: false,
  noGood: refNoGoodRemembered(), limit: REF_PAGE, leftLimit: REF_ROWS };
if (!REF_SORTS[refView.sort]) refView.sort = "fit";
const refButtons = new Map();  // company key + ":jobs" or ":people" -> that button now on the page, for focus to return to
let refSearchBox = null;       // the page's search box while the tab is open (the "/" key focuses it)

// One character for one, lower case and without accents, so a match found in the folded text sits at the same place in
// the original (which is what gets highlighted).
function foldChar(c) {
  const f = c.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  return f.length === 1 ? f : c.toLowerCase().length === 1 ? c.toLowerCase() : c;
}
function foldText(s) { return Array.from(String(s ?? ""), foldChar).join(""); }
function searchTokens(q) { return foldText(q).split(/\s+/).filter(Boolean); }
// Every word typed must be somewhere in the name, company or title (or the card's company name, extra): any order, any
// case, accents ignored.
// What is searched in a person is folded once (a search runs on every key, over thousands of people).
const refHays = new WeakMap();
const refFolds = new Map();
function personMatches(p, tokens, extra = "") {
  if (!tokens.length) return true;
  let hay = refHays.get(p);
  if (hay === undefined) refHays.set(p, hay = foldText([p.name, p.company, p.position].join(" ")));
  if (extra) {
    let f = refFolds.get(extra);
    if (f === undefined) refFolds.set(extra, f = foldText(extra));
    hay = hay + " " + f;
  }
  return tokens.every(t => hay.includes(t));
}
function markRanges(text, tokens) {
  const f = foldText(text), spans = [], merged = [];
  for (const t of tokens) for (let i = f.indexOf(t); i >= 0; i = f.indexOf(t, i + t.length)) spans.push([i, i + t.length]);
  for (const s of spans.sort((a, b) => a[0] - b[0])) {
    const last = merged[merged.length - 1];
    if (last && s[0] <= last[1]) last[1] = Math.max(last[1], s[1]); else merged.push([...s]);
  }
  return merged;
}
// The text with what the search matched in <mark>.
function marked(text, tokens) {
  const s = String(text ?? ""), out = [];
  let at = 0;
  for (const [a, b] of markRanges(s, tokens)) {
    if (a > at) out.push(s.slice(at, a));
    out.push(h("mark", {}, s.slice(a, b)));
    at = b;
  }
  if (at < s.length) out.push(s.slice(at));
  return out;
}
// Best fit first, an unscored job after every scored one, then the freshest.
const byFit = (a, b) => (b.fit ?? -1) - (a.fit ?? -1) || (b.seen || "").localeCompare(a.seen || "") || a.title.localeCompare(b.title);
// A good fit: a job you queued or applied to, or one with a fit at or above the minimum unless the watchlist's title
// filters turn its title down (j.off). A job with no score yet is never one by its score.
// A job you never acted on whose posting left its board once and is not settled yet (j.checking): it may have closed, so it is
// neither open nor a good fit until a later look says which. One you queued or applied to counts as before.
const refMaybeClosed = j => !!j.checking && !REF_LIVE.includes(j.status);
const refGood = (j, minFit) => REF_LIVE.includes(j.status) || (!j.checking && !j.off && j.fit != null && j.fit >= minFit);
// A company's jobs boiled down: how many are open, the good fits best first and the top five of them, how many are not
// scored yet, how many may have closed (counted in none of those), the best fit among the good ones (0 when only a job you
// are working has none), and the furthest stage.
function refSummary(jobs, minFit) {
  const open = jobs.filter(j => !refMaybeClosed(j)), good = open.filter(j => refGood(j, minFit)).sort(byFit), top = good.slice(0, REF_TOP);
  return { total: open.length, open: open.filter(j => !j.closed).length, good: good.length, top, more: good.length - top.length, unscored: open.filter(j => j.fit == null).length,
    checking: jobs.length - open.length,
    best: good.length ? Math.max(0, ...good.map(j => j.fit ?? 0)) : -1, stage: REF_FURTHEST.find(s => jobs.some(j => j.status === s)) || null };
}
// "1 job", "2 jobs": the count with its noun (a plural of more than an "s" is given).
function plural(n, one, many = one + "s") { return `${n} ${n === 1 ? one : many}`; }
// The card's words: "12 good fits" or "No good fit yet", "262 not scored yet", "of 313 open" (only when there are others), "+ 7 more"
// and the button ("See the 12 good fits", "See the good fit"; with none, every job: "See all 313 jobs", "See the job").
// "2 may have closed, checking": the jobs left out of every count because their posting left the board once.
function refLabels(sum) {
  const all = sum.total + (sum.checking || 0);
  return { good: sum.good ? plural(sum.good, "good fit") : "No good fit yet", unscored: sum.unscored ? `${sum.unscored} not scored yet` : null,
    of: sum.total > sum.good ? `of ${sum.total} open` : null, more: sum.more ? `+ ${sum.more} more` : null,
    checking: sum.checking ? `${sum.checking} may have closed, checking` : null,
    button: sum.good ? (sum.good === 1 ? "See the good fit" : `See the ${sum.good} good fits`) : all === 1 ? "See the job" : `See all ${all} jobs` };
}
// The accent a card takes from the jobs you are working there: a job in progress (amber) outranks one only queued (green),
// and the ribbon names the furthest stage.
const refAccent = stage => !stage ? "" : stage === "queued" ? "live live-queued" : "live live-working";
// The people with their jobs filled in from d.details (what a job lists is sent once per job, not per person).
function refEntries(d) {
  const det = d.details || {};
  return d.people.map(p => ({ p, jobs: p.jobs.map(j => ({ fit: null, stale: false, place: "", pay: "", seen: "", off: false, closed: false, checking: false, ...det[j.key], ...j })) }));
}
// The day of the last message, from "messaged 9×, last 2026-06-23" ("" when there is none).
const refLast = p => (/last (\d{4}-\d{2}-\d{2})/.exec(p.why || "") || [])[1] || "";
// The people at a company, the closest first: those you chose to ask first, then those who messaged or endorsed you (the
// latest first), then the rest A-Z.
function refPeopleOrder(a, b) {
  const known = !!a.why && !!b.why;
  return (b.verdict === "use") - (a.verdict === "use") || !!b.why - !!a.why ||
    (known ? refLast(b).localeCompare(refLast(a)) || (b.strength || 0) - (a.strength || 0) : 0) || a.name.localeCompare(b.name);
}
// The companies: people who share a tracked job are one company, whatever each one's LinkedIn employer says ("Amazon", "Amazon
// Web Services (AWS)"). Each has its people, its jobs once, the summary of them and its name (the one its jobs carry).
function refCompanies(d) {
  const cut = d.min_fit || 60, groups = [], owner = new Map();
  for (const { p, jobs } of refEntries(d)) {
    const keys = jobs.length ? jobs.map(j => j.key) : ["co:" + foldText(p.company)];
    const found = [...new Set(keys.map(k => owner.get(k)).filter(Boolean))];
    let g = found[0];
    if (!g) groups.push(g = { people: [], jobs: new Map() });
    for (const other of found.slice(1)) {  // a person who bridges two companies' jobs joins them
      g.people.push(...other.people);
      for (const [k, j] of other.jobs) { g.jobs.set(k, j); owner.set(k, g); }
      other.people = []; other.jobs = new Map();
    }
    g.people.push(p);
    for (const j of jobs) g.jobs.set(j.key, j);
    for (const k of keys) owner.set(k, g);
  }
  return groups.filter(g => g.people.length).map(g => {
    const jobs = [...g.jobs.values()], seen = {};
    for (const j of jobs) seen[j.company] = (seen[j.company] || 0) + 1;
    const name = Object.keys(seen).sort((a, b) => seen[b] - seen[a])[0] || g.people[0].company;
    const people = g.people.sort(refPeopleOrder);
    return { key: jobs.length ? jobs.map(j => j.key).sort()[0] : "co:" + foldText(name), name, people, jobs, cut, cutSet: d.min_fit_set !== false,
      sum: refSummary(jobs, cut), last: people.map(refLast).sort().pop() || "", health: (d.health || {})[name] || null };
  });
}
// The companies to show: the search words, then the filters, then the sort (stable). A company stays while one of its
// people matches the words (and, with Ask first, is one you chose) and then lists just those in c.shown; the company's
// own name counts as part of each person's text. Best fit first puts a company with a good fit above those with none, the
// best fit leading.
function refVisible(companies, view) {
  const tokens = searchTokens(view.q), keep = [];
  for (const c of companies) {
    if (view.working && !c.sum.stage) continue;
    if (view.noGood && refNoGoodFits(c)) continue;
    const shown = c.people.filter(p => (!view.ask || p.verdict === "use") && personMatches(p, tokens, c.name));
    if (shown.length) keep.push({ ...c, shown });
  }
  const fit = (a, b) => b.sum.best - a.sum.best || b.sum.good - a.sum.good;
  const by = { fit, count: (a, b) => b.sum.good - a.sum.good || fit(a, b), people: (a, b) => b.people.length - a.people.length || fit(a, b),
    recent: (a, b) => b.last.localeCompare(a.last) || fit(a, b), name: (a, b) => a.name.localeCompare(b.name) }[view.sort];
  return by ? keep.sort(by) : keep;
}
// A company with no good fits: the card would read "No good fit yet" (the same count as the card's pill and the Good fits tab,
// so the Fit minimum decides). One you have an application in flight at (queued, applied, screening, interviewing, offer) never
// is, nor one with a person you set to Ask first or one you added by hand (you put them there on purpose).
const refNoGoodFits = c => c.sum.good === 0 && !c.sum.stage && !c.people.some(p => p.verdict === "use" || p.by_hand);
// The companies the "Hide companies with no good fits" filter alone is hiding now: those that pass the search and the other filters.
const refHidden = (companies, view) => refVisible(companies, { ...view, noGood: false }).filter(refNoGoodFits);
// "12 of 31 companies · 73 people": the companies on show of all of them, and the people on those cards; with hidden companies
// "(4 hidden: no good fits)", so none goes without a word.
function refCount(shown, total, hidden = 0) {
  return `${shown.length} of ${total} ${total === 1 ? "company" : "companies"} · ${plural(shown.reduce((n, c) => n + c.shown.length, 0), "person", "people")}` +
    (hidden ? ` (${hidden} hidden: no good fits)` : "");
}
// A card's words about its people: "3 people you know", past the first four "+ 2 more people", else "See the 3 people".
function refPeopleWords(c) {
  const more = (c.shown || c.people).length - REF_CAP, n = c.people.length;
  return { known: `${plural(n, "person", "people")} you know`, more: more > 0 ? `+ ${more} more ${more === 1 ? "person" : "people"}` : null,
    all: n === 1 ? "See the person" : `See the ${n} people` };
}
// The dialog's tabs, each a test of a job (cut: the fit that makes a good fit).
// May have closed: the jobs the card's counts leave out (refMaybeClosed); its tab shows only when there are some.
const REF_TABS = { good: (j, cut) => refGood(j, cut), working: j => REF_LIVE.includes(j.status), unscored: j => j.fit == null && !refMaybeClosed(j),
  checking: refMaybeClosed, all: () => true };
const REF_TAB_NAMES = { good: "Good fits", working: "Applied and queued", unscored: "Not scored", checking: "May have closed", all: "All" };
// The tab the dialog opens on: Good fits, or with none the first of the others that holds a job.
const refFirstTab = (jobs, cut) => ["good", "working", "unscored", "all"].find(t => jobs.some(j => REF_TABS[t](j, cut))) || "good";
// The dialog's list: o.tab (REF_TABS) and o.cut, o.q (words, in the title, place, pay or stage), o.sort (fit, new or title).
function refListJobs(jobs, o) {
  const tokens = searchTokens(o.q), tab = REF_TABS[o.tab || "good"];
  const order = { fit: byFit, new: (a, b) => (b.seen || "").localeCompare(a.seen || "") || byFit(a, b), title: (a, b) => a.title.localeCompare(b.title) };
  return jobs.filter(j => {
    const hay = foldText([j.title, j.place, j.pay, j.status].join(" "));
    return tab(j, o.cut) && tokens.every(t => hay.includes(t));
  }).sort(order[o.sort] || byFit);
}
// "messaged 9×, last 2026-06-23" as "messaged 9×, last Jun 2026".
const refWhy = why => why ? why.replace(/(\d{4})-(\d{2})-\d{2}/g, (_, y, m) => `${MONTHS[m - 1]} ${y}`) : "no messages or endorsements in your data";
const nameHue = name => { let n = 11; for (const c of (name || "").toLowerCase()) n = (n * 31 + c.charCodeAt(0)) >>> 0; return n % 360; };
function refAvatar(name) {
  const w = (name || "?").replace(/[^\p{L}\p{N} ]+/gu, " ").trim().split(/\s+/).filter(Boolean);
  return h("div", { class: "ref-av", style: `--h:${nameHue(name)}`, "aria-hidden": "true" },
    (w.length > 1 ? w[0][0] + w[w.length - 1][0] : (w[0] || "?").slice(0, 2)).toUpperCase());
}
function fitPill(j) {
  return h("span", { class: "fitpill " + (j.fit == null ? "none" : "tone-" + scoreTone(j.fit)),
    title: j.fit == null ? "Not scored yet" : `Fit ${j.fit}/100` + (j.stale ? " (stale: scored under an older resume)" : "") }, j.fit == null ? "–" : j.fit);
}
// A person's choice: what each of the three states is called and does. use and skip are stored as such (see rateContact); no
// choice is none, saved as "clear". REF_KEYS: the keys U, S and N set one from a pill without opening its dialog.
const REF_STATES = {
  use: { pill: "★ Ask first", word: "ask first", option: "Ask first",
    tip: "Ask this person first: they are listed first in \"You know\" lines and in referral drafts.",
    about: "Listed first in \"You know\" lines and used in referral drafts." },
  none: { pill: "Ask?", word: "no preference", option: "No preference",
    tip: "No choice yet: the people you have messaged most are listed first.",
    about: "The default order: the people you have messaged most come first." },
  skip: { pill: "Skip", word: "skipped", option: "Don't use",
    tip: "Never suggest this person: hidden from \"You know\" lines and referral drafts. Skipped people move to Not suggested; undo anytime.",
    about: "Never suggested: hidden from \"You know\" lines and referral drafts. They wait under Not suggested; undo anytime." },
};
const REF_VERDICT = { use: "use", skip: "skip", none: "clear" };
const REF_KEYS = { u: "use", s: "skip", n: "none" };
const refState = p => p.verdict === "use" || p.verdict === "skip" ? p.verdict : "none";
const REF_PILL_TIP = " Click to change · U ask first · S skip · N none";
// After a change the page is drawn again: focus goes back to that person's pill (in the dialog on top, else on the page).
function refFocusPill(key) {
  const root = topDialog() || document;
  root.querySelector?.(`.ref-pill[data-who="${CSS.escape(key)}"]`)?.focus();
}
const refSegFocus = () => (topDialog() || document).querySelector?.(".ref-opt[aria-checked=true]")?.focus();
// A person's choice as one small pill (see REF_STATES). A click opens their dialog on the editor; the keys U, S and N set the
// choice from the pill itself, without opening anything. rate(p, verdict, note) saves; open() opens the dialog.
function refPill(p, rate, open) {
  const s = refState(p), st = REF_STATES[s];
  return h("button", { class: `ref-pill ${s}`, type: "button", "data-who": p.key, "data-state": s, "aria-haspopup": "dialog",
    "aria-label": `${p.name}: ${st.word}. Change`, title: st.tip + REF_PILL_TIP, onclick: open,
    onkeydown: e => {
      const to = !e.ctrlKey && !e.metaKey && !e.altKey && REF_KEYS[e.key.toLowerCase()];
      if (!to) return;
      e.preventDefault(); e.stopPropagation();
      if (to !== refState(p)) rate(p, REF_VERDICT[to], p.note).then(() => refFocusPill(p.key));
    } }, st.pill);
}
// The three choices of the person's dialog as one segmented control (a radio group: the arrow keys change the choice, which saves
// at once). choose(state) saves it.
function refSegments(p, choose) {
  const states = ["use", "none", "skip"], now = refState(p);
  const seg = h("div", { class: "ref-seg", role: "radiogroup", "aria-label": `Your choice for ${p.name}` },
    states.map(s => h("button", { class: `ref-opt ${s}`, type: "button", role: "radio", "data-state": s, "aria-checked": String(s === now),
      tabindex: s === now ? "0" : "-1", onclick: () => s === now || choose(s) },
    h("b", {}, REF_STATES[s].option), h("span", {}, REF_STATES[s].about))));
  seg.onkeydown = e => {
    const by = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key];
    if (!by) return;
    e.preventDefault(); e.stopPropagation();
    const to = states[Math.max(0, Math.min(2, states.indexOf(now) + by))];
    if (to !== now) choose(to);
  };
  return seg;
}
const REF_STAGES = { queued: "Queued", new: "Open", shown: "Open" };
function refStatus(j, always) {
  if (refMaybeClosed(j)) return h("span", { class: "badge checking", title: `Its posting left the board${j.closed_day ? " on " + fmtDay(j.closed_day) : ""}: jobwatch looks again before calling it closed` },
    "may have closed");
  if (!always && ["new", "shown"].includes(j.status)) return null;
  const k = ["new", "shown"].includes(j.status) ? "new" : j.status;
  return h("span", { class: "stagebadge", style: `--sc:var(--s-${k})` }, REF_STAGES[j.status] || STAGE_NAMES[j.status] || j.status);
}
// A job in the card's summary: slim, with its fit; it opens the job's details like a chip always did.
function refJob(j) {
  return h("button", { class: "ref-job", type: "button", title: `${j.title}\n${j.place || ""}`.trim(), onclick: () => openDetails(j.key) },
    fitPill(j), h("span", { class: "t" }, j.title), refStatus(j));
}
// A job in the dialog: fit, title, place and pay, and its stage.
function refRow(j, tokens) {
  return h("button", { class: "ref-row", type: "button", title: j.title, onclick: () => openDetails(j.key) },
    fitPill(j),
    h("span", { class: "rt" }, h("span", { class: "t" }, marked(j.title, tokens)),
      h("span", { class: "s" }, j.place ? marked(j.place, tokens) : h("span", { class: "muted" }, "no place listed"),
        j.pay ? h("span", { class: "paychip" }, j.pay) : null)),
    refStatus(j, true));
}
