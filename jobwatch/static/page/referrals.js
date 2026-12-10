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
// The shell of every Referrals dialog: a large dialog (rank-dialog's frame) over the page for one of n siblings; at: which it
// opens on. Esc and a click outside close it, the arrow keys go to the previous or next sibling (not while typing in a box),
// Tab stays inside, and focus goes back to o.back(i), the button it was opened from. o.noun names the siblings ("company").
// o.draw(i, put, head, close) builds one: head(lead, title, sub) is its header (with "3 of 12" and the arrows) and
// put(label, ...kids) puts the header and the rest in the dialog. A job's details open above it, and a dialog opened from
// another one takes the keys while it is on top. Returns { close, redraw }.
function refFrame(n, at, o) {
  const shade = h("div", { class: "overlay rank-shade ref-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog ref-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1" });
  let cur = at;
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true); refClosers.delete(close);
    const back = o.back && o.back(cur);
    if (back && back.isConnected) back.focus();
  };
  refClosers.add(close);
  const step = (label, to, text) => h("button", { class: "btn ghost rk-arrow", type: "button", "aria-label": label,
    title: label + " (arrow key)", disabled: to < 0 || to >= n, onclick: () => show(to) }, text);
  const head = (lead, title, sub) => h("div", { class: "rk-head" }, lead,
    h("div", { class: "rk-title" }, h("h2", {}, title), h("div", { class: "muted small" }, sub)),
    h("div", { class: "rk-step" }, step(`Previous ${o.noun}`, cur - 1, "‹"),
      h("span", { class: "rk-count", "aria-live": "polite" }, `${cur + 1} of ${n}`), step(`Next ${o.noun}`, cur + 1, "›")),
    closeButton(close));
  const show = i => {
    cur = i;
    o.draw(i, (label, ...kids) => { fill(box, ...kids); box.setAttribute("aria-label", label); }, head, close);
    box.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a job's details, or another of these, is open on top: it takes the keys
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "/" && !e.target.closest?.("input, textarea, select")) {
      const box2 = [...box.querySelectorAll(".ref-jq")].find(i => !i.hidden);
      if (box2) { e.preventDefault(); e.stopImmediatePropagation(); box2.focus(); }
    } else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.target.closest?.("input, textarea, select, .ref-seg")) {  // the choice's own keys
      const to = rankStep(cur, n, e.key);
      if (to !== cur) { e.preventDefault(); show(to); }
    } else if (e.key === "Tab") trapTab(box, e);
  };
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  show(at);
  return { close, redraw: () => show(cur) };
}
// -- people added by hand: someone who isn't a LinkedIn connection (a friend, an ex-colleague, someone met in person). They are kept
// in jobwatch's own state (never in the LinkedIn file, which a fresh export overwrites) and listed like any connection: the same
// Ask? / Ask first / Skip pill, the same "You know" lines, matched to a company by its name however it is spelled. One large dialog
// adds or edits one (openPersonForm); an added person's dialog has Edit and Delete (a connection can only be skipped).
const REACH_PICK = [["whatsapp", "WhatsApp"], ["text", "Text"], ["email", "Email"], ["phone", "Phone"], ["in person", "In person"]];
const REACH_LABEL = Object.fromEntries(REACH_PICK);
// The company names the autocomplete offers before anything is typed: the cards on the page (set by renderReferrals).
let refNames = [];
// "Added Nov 2026", from an ISO time ("" when there is none).
const refAdded = at => { const m = /^(\d{4})-(\d{2})/.exec(at || ""); return m ? `${MONTHS[m[2] - 1]} ${m[1]}` : ""; };
// Every Referrals dialog still open, so one that is changed under them (a person removed) can close them all.
const refClosers = new Set();
const closeRefDialogs = () => [...refClosers].forEach(close => close());
// The large dialog that adds a person (o.person: null) or changes one added by hand (o.person: them). o.company fills the company in,
// o.names are company names to suggest (more are looked up as you type; any text is allowed), and o.done(saved) runs once saved. Esc and a
// click outside close it, Tab stays inside, and focus goes back to the button that opened it. Name and company are required; someone already
// listed with that name at that company is flagged as you type ("Already in your connections") and not saved.
function openPersonForm(o = {}) {
  const editing = o.person || null, opener = document.activeElement, v = editing || {};
  const shade = h("div", { class: "overlay rank-shade ref-shade person-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog ref-dialog person-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1",
    "aria-label": editing ? `Change ${editing.name}` : "Add a person" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true); refClosers.delete(close);
    if (opener && opener.isConnected) opener.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a toast or another dialog on top takes the keys
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const names = h("datalist", { id: "addp-companies" }, refNames.map(n => h("option", { value: n })));
  const text = (key, ph, extra = {}) => { const i = h("input", { type: "text", name: key, placeholder: ph, autocomplete: "off", spellcheck: "false", ...extra }); i.value = v[key] || ""; return i; };
  const f = { name: text("name", "Jane Doe", { maxlength: 120, "aria-required": "true" }),
    company: text("company", "Globex", { maxlength: 120, list: "addp-companies", "aria-required": "true" }),
    title: text("title", "Staff Engineer (optional)", { maxlength: 120 }),
    url: text("url", "linkedin.com/in/jane-doe (optional)", { inputmode: "url" }),
    email: text("email", "jane@example.com (optional)", { inputmode: "email" }), phone: text("phone", "(optional)", { inputmode: "tel" }) };
  f.title.value = v.position || "";
  f.company.value = v.company || o.company || "";
  const note = h("textarea", { class: "ref-note", name: "note", rows: 3, maxlength: 200, placeholder: "e.g. not on LinkedIn; met at a meetup; worked together at Initech" });
  note.value = v.about || "";
  let reach = v.reach || "";
  const picks = h("div", { class: "addp-reach", role: "radiogroup", "aria-label": "How you reach them" }, REACH_PICK.map(([k, label]) =>
    h("button", { class: "chip toggle" + (k === reach ? " on" : ""), type: "button", role: "radio", "data-reach": k, "aria-checked": String(k === reach),
      title: k === reach ? "Click again to clear" : `You reach them by ${label.toLowerCase()}`,
      onclick: () => { reach = reach === k ? "" : k; for (const b of picks.children) { const on = b.dataset.reach === reach; b.classList.toggle("on", on); b.setAttribute("aria-checked", String(on)); } } }, label)));
  const err = Object.fromEntries(["name", "company"].map(k => [k, h("div", { class: "addp-err small error", role: "alert", hidden: true })]));
  const dupBox = h("div", { class: "addp-dup", role: "status", hidden: true });
  const formErr = h("div", { class: "addp-err small error", role: "alert", hidden: true });
  const save = h("button", { class: "btn primary", type: "submit" }, editing ? "Save" : "Add person");
  let dup = null, asked = 0, timer = 0;
  // asks the server whether this name is already listed at this company; the newest answer wins
  const looksDuplicate = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const name = f.name.value.trim(), co = f.company.value.trim(), n = ++asked;
      let found = null;
      if (name && co) { try { found = (await api(`/api/referrals/duplicate?name=${encodeURIComponent(name)}&company=${encodeURIComponent(co)}`)).duplicate; } catch { found = null; } }
      if (n !== asked) return;
      dup = found && !(editing && found.name.toLowerCase() === editing.name.toLowerCase()) ? found : null;
      dupBox.hidden = !dup;
      dupBox.textContent = dup ? `Already ${dup.by_hand ? "added by hand" : "in your connections"}: ${dup.name} at ${dup.company}.` : "";
      f.name.setAttribute("aria-invalid", String(!!dup));
      save.disabled = !!dup;
    }, 250);
  };
  // more company names as you type: the tracked ones that match
  let looked = 0;
  f.company.addEventListener("input", async () => {
    looksDuplicate();
    const q = f.company.value.trim(), n = ++looked;
    if (q.length < 2) return;
    try {
      const found = await api(`/api/companies?q=${encodeURIComponent(q)}`);
      if (n === looked) fill(names, [...new Set([...found.map(c => c.name), ...refNames])].map(c => h("option", { value: c })));
    } catch { /* the page's own names stay */ }
  });
  f.name.addEventListener("input", looksDuplicate);
  const check = () => {
    let first = null;
    for (const k of ["name", "company"]) {
      const bad = !f[k].value.trim();
      err[k].hidden = !bad;
      err[k].textContent = bad ? (k === "name" ? "Their name is needed." : "Where they work is needed.") : "";
      f[k].setAttribute("aria-invalid", String(bad));
      if (bad && !first) first = f[k];
    }
    if (first) first.focus();
    return !first;
  };
  const submit = async e => {
    e.preventDefault();
    formErr.hidden = true;
    if (!check() || dup) return;
    save.disabled = true;
    buttonBusy(save, "Saving…");  // the label goes back below on a failure; on success the dialog closes
    const body = { name: f.name.value, company: f.company.value, title: f.title.value, note: note.value, reach, url: f.url.value, email: f.email.value, phone: f.phone.value };
    try {
      const saved = editing ? await api("/api/referrals/person", { who: editing.key, ...body }) : await api("/api/referrals/add", body);
      close();
      await o.done(saved, editing);
    } catch (x) {
      formErr.textContent = x.message; formErr.hidden = false; save.disabled = !!dup; save.textContent = editing ? "Save" : "Add person";
      if (/^Already /.test(x.message)) { dupBox.hidden = false; dupBox.textContent = x.message; }
    }
  };
  const row = (label, input, help, ...extra) => h("label", { class: "addp-f" }, h("span", { class: "addp-l" }, label), input, ...extra, help ? h("span", { class: "small muted" }, help) : null);
  document.addEventListener("keydown", keys, true);
  refClosers.add(close);
  fill(box,
    h("div", { class: "rk-head" }, h("div", { class: "ref-av addp-av", "aria-hidden": "true" }, icon("users", 22)),
      h("div", { class: "rk-title" }, h("h2", {}, editing ? `Change ${editing.name}` : "Add a person"),
        h("div", { class: "muted small" }, editing ? "Added by hand: not from LinkedIn." : "Someone you know who isn't a LinkedIn connection: a friend, an ex-colleague, someone you met.")),
      closeButton(close)),
    h("form", { class: "ref-list over", novalidate: true, onsubmit: submit }, h("div", { class: "ref-over" },
      h("section", { class: "ref-sec" }, h("h3", {}, "Who"),
        h("div", { class: "addp-grid" },
          row("Name *", f.name, null, err.name), row("Company *", f.company, "Any spelling of a tracked company's name matches (Globex, Globex Corporation).", names, err.company),
          row("Title", f.title)),
        dupBox),
      h("section", { class: "ref-sec" }, h("h3", {}, "How you reach them"),
        picks, h("div", { class: "small muted" }, "Shown beside their name on the cards. Pick one, or leave it and say how in the note.")),
      h("section", { class: "ref-sec" }, h("h3", {}, "How you know them"),
        note, h("div", { class: "small muted" }, "A few words, shown on the card and beside their name (up to 200 characters).")),
      h("section", { class: "ref-sec" }, h("h3", {}, "Contact details (optional)"),
        h("div", { class: "addp-grid" }, row("LinkedIn link", f.url), row("Email", f.email), row("Phone", f.phone))),
      formErr,
      h("div", { class: "row addp-actions" }, save, h("button", { class: "btn", type: "button", onclick: close }, "Cancel"),
        h("span", { class: "small muted" }, "Kept in jobwatch on this computer, apart from your LinkedIn file."))
    )));
  shade.append(box);
  document.body.append(shade);
  f.name.focus();
}
// Add a person from anywhere (the Referrals toolbar, a company card, the Company tab); company fills the company field in.
function openAddPerson(company = "") {
  openPersonForm({ company, names: refNames, done: personAdded });
}
// After a person is added: "Added NAME at COMPANY. Undo" for 8 seconds, and a word when no job you track is at that company yet (so
// they have no card yet); the page behind is drawn again.
async function personAdded(got) {
  const where = got.tracked ? "" : ` No job you track is at ${got.company} yet: they show on its card once one is.`;
  toast(`Added ${got.name} at ${got.company}.${where}`, async () => {
    try { await api("/api/referrals/remove", { who: got.key }); } catch (e) { toast(e.message); return; }
    await render();
  }, "win", "Undo", 8000);
  await render();
}
// "+ Add" for a company: opens the add dialog with it filled in.
function addPersonButton(company, cls = "") {
  return h("button", { class: `btn ghost ref-addbtn ${cls}`.trim(), type: "button", "aria-haspopup": "dialog", title: `Add someone you know at ${company}, even if they aren't on LinkedIn`,
    "aria-label": `Add a person at ${company}`, onclick: () => openAddPerson(company) }, icon("plus", 12), cls === "ref-addcard" ? null : "Add");
}
// Change a person added by hand, from their dialog. Saved, they are updated in place (redraw: the dialog again; the lists behind share the
// object); one moved to another company closes the Referrals dialogs instead (close), since the company they were listed under is out of date.
function changeAdded(p, redraw, close) {
  openPersonForm({ person: p, names: refNames, done: async saved => {
    const moved = saved.company !== p.company;
    Object.assign(p, saved);
    toast("Saved");
    if (moved) close(); else redraw();
    await render();
  } });
}
// Delete a person added by hand: they go at once with "Removed NAME. Undo" for 8 seconds (Undo puts them back as they were, on the day
// they were added, with their choice). The Referrals dialogs close, since the lists in them are out of date.
async function removeAdded(p) {
  let gone;
  try { gone = await api("/api/referrals/remove", { who: p.key }); } catch (e) { toast(e.message); return; }
  closeRefDialogs();
  toast(`Removed ${gone.name}.`, async () => {
    try {
      const back = await api("/api/referrals/add", { name: gone.name, company: gone.company, title: gone.position, note: gone.about, reach: gone.reach,
        url: gone.url, email: gone.email, phone: gone.phone, added_at: gone.added_at });
      if (gone.verdict) await rateContact(back.key, gone.verdict, "");
    } catch (e) { toast(e.message); return; }
    await render();
  }, "onward", "Undo", 8000);
  await render();
}
// A company's overview (the dialog's first tab): the counts, what you are working there, the best good fits, the people you
// know, what is kept of its health, and the way to its page. go(tab) switches tab; close shuts the dialog.
const REF_HEALTH = { listing: "Listing", stage: "Stage", raised: "Raised", revenue: "Revenue", headcount: "Headcount", layoffs: "Layoffs",
  rating: "Rating", risk: "Risk", as_of: "As of" };
function refOverview(c, ctx, go, close) {
  const live = c.jobs.filter(j => REF_LIVE.includes(j.status)).sort(byFit), health = c.health || {};
  const tile = (n, label) => h("div", { class: "ref-tile" }, h("b", {}, n), h("span", {}, label));
  const sec = (title, ...kids) => h("section", { class: "ref-sec" }, h("h3", {}, title), ...kids);
  const more = (label, tab) => h("button", { class: "btn ref-all", type: "button", onclick: () => go(tab) }, label);
  const rows = Object.entries(REF_HEALTH).filter(([k]) => health[k]).map(([k, label]) => h("div", { class: "ref-fact" }, h("span", {}, label), h("b", {}, health[k])));
  return [
    h("div", { class: "ref-tiles" }, tile(c.people.length, c.people.length === 1 ? "person you know" : "people you know"),
      tile(c.sum.good, c.sum.good === 1 ? "good fit" : "good fits"), tile(live.length, "applied or queued"), tile(c.sum.total, "open jobs"),
      c.sum.checking ? tile(c.sum.checking, "may have closed") : null),
    sec("Applications and interviews here", live.length ? live.map(j => refRow(j, [])) : h("div", { class: "muted small" }, "Nothing queued or applied to here yet.")),
    sec("The best good fits", c.sum.top.length ? [c.sum.top.map(j => refRow(j, [])), c.sum.good > c.sum.top.length ? more(`All ${c.sum.good} good fits`, "good") : null]
      : h("div", { class: "muted small" }, "No good fit yet: the not-scored jobs are a tab away."), null),
    sec("People you know", c.people.slice(0, 6).map(p => refPerson(p, ctx)), c.people.length > 6 ? more(`All ${c.people.length} people`, "people") : null),
    sec("Company health", rows.length ? h("div", { class: "ref-facts" }, rows, health.sources ? h("div", { class: "ref-fact wide" }, h("span", {}, "Sources"), sourceLinks(health.sources)) : null)
      : h("div", { class: "muted small" }, "Nothing kept yet: add it from the Comps tab.")),
    sec("Links", h("button", { class: "btn", type: "button", title: "Everything tracked at this company, whatever its status",
      onclick: () => { close(); openCompany(c.name); } }, `Everything tracked at ${c.name} ›`)),
  ];
}
// A person's details: name, title and company, how close you are, your choice (Use / Don't use / Clear) and a note to save, their
// LinkedIn link, the jobs there you are working or the best fits, and a way to draft a referral request (the job's "Who to
// contact"). people: the siblings the arrows step through; ctx: { rate, company } (company is null for someone left out).
function openRefPerson(people, at, ctx) {
  const opener = document.activeElement;
  const frame = refFrame(people.length, at, { noun: "person", back: () => opener, draw: (i, put, head) => {
    const p = people[i], c = ctx.company, live = c ? c.jobs.filter(j => REF_LIVE.includes(j.status)).sort(byFit) : [];
    const shown = live.length ? live : c ? c.sum.top : [];
    const note = h("textarea", { class: "ref-note", rows: 3, maxlength: 200, "aria-label": "Note about " + p.name, placeholder: "e.g. reach on WhatsApp" });
    note.value = p.note;
    // a choice saves at once (and the pill behind updates); the dialog is drawn again and focus stays on the choice
    const choose = async state => {
      await ctx.rate(p, REF_VERDICT[state], note.value);
      frame.redraw();
      refSegFocus();
    };
    const save = () => p.verdict ? ctx.rate(p, p.verdict, note.value, true).then(() => { toast("Saved"); frame.redraw(); })
      : toast("Choose Ask first or Don't use first, then the note is kept");
    const sec = (title, ...kids) => h("section", { class: "ref-sec" }, h("h3", {}, title), ...kids);
    const fact = (label, ...kids) => h("div", { class: "ref-fact" }, h("span", {}, label), h("b", {}, ...kids));
    const best = live[0] || (c && (c.sum.top[0] || c.jobs[0]));
    const [who, whoPanel] = best ? whoToContact({ key: best.key }) : [null, null];
    put(`${p.name}, ${i + 1} of ${people.length}`,
      head(refAvatar(p.name), p.name, [p.position, p.company].filter(Boolean).join(" · ")),
      h("div", { class: "ref-list over" }, h("div", { class: "ref-over" },
        sec("Your choice", p.from_file ? h("div", { class: "small muted" }, "In your watchlist file (connections_skip): edit it there to bring them back.")
          : [refSegments(p, choose),
            p.verdict ? h("button", { class: "btn ghost ref-clearchoice", type: "button", title: "Back to no preference: the default order",
              onclick: () => choose("none") }, "Clear") : null,
            p.by_hand ? h("div", { class: "small muted" }, "Their note is kept with their details, under Added by hand below.")  // (a note box would only echo it)
              : [note, h("div", { class: "row" }, h("button", { class: "btn primary", type: "button", onclick: save }, "Save note"),
                h("span", { class: "small muted" }, "Kept with their name, and shown on the cards."))]]),
        p.by_hand ? sec("Added by hand", h("div", { class: "small muted" }, "Not from LinkedIn: kept in jobwatch, so a new LinkedIn export never drops them."),
          h("div", { class: "ref-facts" }, fact("Added", refAdded(p.added_at) || "by hand"), fact("How you reach them", REACH_LABEL[p.reach] || "not said"),
            fact("Note", p.about || "none"), p.email ? fact("Email", p.email) : null, p.phone ? fact("Phone", p.phone) : null),
          h("div", { class: "row" }, h("button", { class: "btn", type: "button", onclick: () => changeAdded(p, () => frame.redraw(), closeRefDialogs) }, icon("pencil", 13), " Edit"),
            h("button", { class: "btn ghost ref-delete", type: "button", title: "Remove them from jobwatch (Undo right after)", onclick: () => removeAdded(p) }, icon("trash", 13), " Delete"))) : null,
        sec("About", h("div", { class: "ref-facts" }, fact("Name", p.name), fact("Title", p.position || "not listed"), fact("Company", c ? c.name : p.company),
          fact("How close", refWhy(p.why)), fact("Last messaged", refLast(p) ? refWhy(refLast(p)) : "never in your data"))),
        sec("Links", p.url ? link(p.url, "LinkedIn profile ↗", "btn")
          : link(`https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(p.name + " " + p.company)}`, "Search LinkedIn for them ↗", "btn")),
        c ? sec(live.length ? `Jobs at ${c.name} you are working` : `The best fits at ${c.name}`,
          shown.length ? shown.map(j => refRow(j, [])) : h("div", { class: "muted small" }, "No good fit yet: the company's other jobs are in its dialog.")) : null,
        best ? sec("Draft a referral request", h("div", { class: "small muted" }, `For ${best.title}: Who to contact lists them among the people you know, with a note to write.`),
          h("div", { class: "who-host" }, who, whoPanel)) : null)));
  } });
}
// The large dialog for one company: tabs Overview, Good fits, Applied and queued, Not scored, All and People (everyone you know
// there, with Use / Don't use; a name opens their details). list: the companies the arrows step through; at: which it opens on;
// start: "overview", "people" or (the default) the Good fits to open on (and stay on when stepping); rate: what Use / Don't use call.
function openRefJobs(list, at, start, rate) {
  const st = { q: "", pq: start === "people" ? refView.q : "", sort: "fit", tab: "good", cut: 60, n: REF_ROWS };
  refFrame(list.length, at, { noun: "company", back: i => refButtons.get(list[i].key + ":" + (start || "jobs")) || refButtons.get(list[i].key + ":jobs"),
    draw: (i, put, head, close) => {
    const c = list[i], { jobs, cut } = c, list2 = h("div", { class: "ref-list", tabindex: "0", "aria-label": `Jobs at ${c.name}` });
    const total = h("span", { class: "ref-total small muted", "aria-live": "polite" });
    st.cut = cut; st.n = REF_ROWS;
    // each company opens on its Good fits (or the first tab with a job when there are none); "checking" (the card's "may have
    // closed" line) on that tab when the company has some
    st.tab = start === "people" || start === "overview" ? start : start === "checking" && c.sum.checking ? "checking" : refFirstTab(jobs, cut);
    const go = k => { st.tab = k; st.n = REF_ROWS; for (const b of tabsEl.children) { const on = b.dataset.tab === k; b.classList.toggle("on", on); b.setAttribute("aria-selected", String(on)); } draw(); };
    const tabs = [["overview", "Overview"], ...Object.entries(REF_TAB_NAMES).filter(([k]) => k !== "checking" || c.sum.checking)
      .map(([k, name]) => [k, `${name} (${jobs.filter(j => REF_TABS[k](j, cut)).length})`]),
      ["people", `People (${c.people.length})`]].map(([k, label]) =>
      h("button", { class: "ref-tab" + (k === st.tab ? " on" : ""), type: "button", role: "tab", "data-tab": k,
        "aria-selected": String(k === st.tab), onclick: () => go(k) }, label));
    const tabsEl = h("div", { class: "ref-tabs", role: "tablist", "aria-label": "Overview, which jobs, or the people" }, tabs);
    const rateHere = async (...args) => { await rate(...args); draw(); };  // the page behind redraws too; this list keeps up
    // a long list shows REF_ROWS rows at a time (a company with hundreds of jobs or people), then a button for more
    const moreRows = n => n <= st.n ? null : h("button", { class: "btn ref-showmore", type: "button",
      onclick: () => { st.n += REF_ROWS; draw(); } }, `Show ${Math.min(REF_ROWS, n - st.n)} more (${n - st.n} not shown)`);
    const draw = () => {
      const people = st.tab === "people", over = st.tab === "overview";
      q.hidden = people || over; sort.hidden = people || over; pq.hidden = !people;
      list2.classList.toggle("over", over);
      if (over) {
        fill(list2, h("div", { class: "ref-over" }, refOverview(c, { tokens: [], rate: rateHere, people: c.people, company: c }, go, close)));
        total.textContent = "";
        return;
      }
      if (people) {
        const tokens = searchTokens(st.pq), rows = c.people.filter(p => p.verdict !== "skip" && personMatches(p, tokens, c.name));
        fill(list2, rows.length ? [rows.slice(0, st.n).map(p => refPerson(p, { tokens, rate: rateHere, people: c.people, company: c })), moreRows(rows.length)]
          : h("div", { class: "empty" }, st.pq ? `No one matches '${st.pq}'` : "No one here."));
        total.textContent = plural(rows.length, "person", "people");
        return;
      }
      const tokens = searchTokens(st.q), rows = refListJobs(jobs, st);
      fill(list2,
        st.tab === "unscored" && rows.length ? h("div", { class: "ref-hint" },
          "No fit score yet, so they are not counted as good fits. The scorer reaches them in time; or open one and press Read posting to score it now.") : null,
        st.tab === "checking" && rows.length ? h("div", { class: "ref-hint" },
          "Their postings left the company's board once. jobwatch looks again: one back on the board counts as open again, one still gone is closed. Until then they are not counted as open or as good fits.") : null,
        rows.length ? [rows.slice(0, st.n).map(j => refRow(j, tokens)), moreRows(rows.length)]
          : h("div", { class: "empty" }, st.q ? `No jobs match '${st.q}'` : st.tab === "good" ? "No good fit yet: the other tabs hold the rest." : "Nothing here."));
      total.textContent = plural(rows.length, "job");
    };
    const q = h("input", { type: "text", class: "ref-jq", placeholder: "Search these jobs", "aria-label": "Search these jobs", autocomplete: "off" });
    q.value = st.q;
    q.oninput = () => { st.q = q.value; st.n = REF_ROWS; draw(); };
    const pq = h("input", { type: "text", class: "ref-jq", placeholder: "Search these people", "aria-label": "Search these people", autocomplete: "off" });
    pq.value = st.pq;
    pq.oninput = () => { st.pq = pq.value; st.n = REF_ROWS; draw(); };
    const sort = h("select", { class: "ref-sort", "aria-label": "Sort these jobs" },
      Object.entries({ fit: "Best fit", new: "Newest", title: "Title" }).map(([k, v]) => h("option", { value: k }, v)));
    sort.value = st.sort;
    sort.onchange = () => { st.sort = sort.value; st.n = REF_ROWS; draw(); };
    draw();
    put(`Jobs at ${c.name}, ${i + 1} of ${list.length}`,
      head(monogram(c.name), `Jobs at ${c.name}`, `${refPeopleWords(c).known} · ${refLabels(c.sum).good}`),
      tabsEl, h("div", { class: "ref-tools" }, q, pq, sort, total), list2);
  } });
}
// One person as a slim row of three lines: avatar, name, their choice as one pill (Ask? / ★ Ask first / Skip: refPill) and a
// details button; their title (the whole of it on hover); how close you are and, in accent, their note (one line each, cut with
// an ellipsis). A click on the avatar, name, pill, note line or button opens their details (openRefPerson, the pill on the editor).
// ctx: tokens (the search words to mark), rate, people (the siblings the details step through) and company (null for someone
// left out: their pill says Skip and changes them back).
function refPerson(p, ctx) {
  const { tokens, rate } = ctx;
  const open = () => openRefPerson(ctx.people || [p], Math.max(0, (ctx.people || [p]).indexOf(p)), ctx);
  const more = h("button", { class: "btn ghost pp-notebtn" + (p.note ? " has" : ""), type: "button", "aria-label": "Open the details and note for " + p.name,
    title: p.note ? "Note: " + p.note : "Details and a note", onclick: open }, icon("note", 14));
  const act = p.from_file ? h("div", { class: "pp-act" }, h("span", { class: "small muted", title: "In your watchlist file (connections_skip): edit it there" }, "in your file"), more)
    : h("div", { class: "pp-act" }, refPill(p, rate, open), more);
  // someone added by hand has the tag beside the name, so their line says what else is known of how close you are (else when they were added)
  const ties = p.by_hand ? (p.why || "").replace(/;?\s*added by hand/, "").replace(/^;\s*/, "") : p.why;
  const why = p.by_hand ? (ties ? refWhy(ties) : refAdded(p.added_at) ? "added " + refAdded(p.added_at) : "") : p.why ? refWhy(p.why) : "no messages or endorsements";
  return h("div", { class: "ref-p" + (p.verdict === "use" ? " use" : ""), style: `--h:${nameHue(p.name)}` },
    h("button", { class: "ref-avbtn", type: "button", tabindex: "-1", "aria-hidden": "true", onclick: open }, refAvatar(p.name)),
    h("div", { class: "pp-name" }, h("button", { class: "pp-namebtn", type: "button", title: p.name + ": details and a note", "aria-label": p.name + ": details and a note", onclick: open }, marked(p.name, tokens)),
      p.by_hand ? h("span", { class: "chip ref-hand", title: "Added by hand: not one of your LinkedIn connections" }, "added by hand") : null),
    act,
    h("div", { class: "pp-sub", title: p.position || "" }, p.position ? marked(p.position, tokens) : h("span", { class: "muted" }, "no title listed")),
    h("button", { class: "pp-sub2", type: "button", title: [why, p.note && "Note: " + p.note].filter(Boolean).join("\n"), onclick: open },
      h("span", { class: "pp-why small muted" }, why), p.note ? h("span", { class: "pp-notetxt" }, p.note) : null));
}
// The Company tab's "Careers ↗" chip, next to the company's name: its job board or careers site in a new tab (kind "search": a
// web search for its careers page). careers: { url, kind } from the server (see company.careers).
function careersChip(name, careers) {
  if (!careers) return null;
  const search = careers.kind === "search";
  const tip = search ? `Search careers: look for ${name}'s careers page on the web, in a new tab` : `Open ${name} careers in a new tab`;
  return h("a", { class: "co-careers", href: careers.url, target: "_blank", rel: "noopener noreferrer", title: tip, "aria-label": tip },
    search ? "Search careers" : "Careers", h("span", { "aria-hidden": "true" }, " ↗"));
}
// One company: logo, name and "3 people you know", the good-fits pill with the not-scored and open counts (all
// a card with no good fit has of the jobs), the best three jobs and "+ 8 more", the first three people, and the two buttons
// pinned to the foot ("See the 23 good fits", "+ 8 more people"). A card is as tall as its content needs and the cards in a
// row of the grid are as tall as the tallest of them; no room is kept for what a company doesn't have. Every text is cut with
// an ellipsis (the whole of it on hover).
function refCard(c, ctx, i) {
  const { sum } = c, { tokens, rate } = ctx, words = refLabels(sum), people = refPeopleWords(c);
  const go = start => () => { const list = ctx.navigable(), at = list.findIndex(x => x.key === c.key); if (at >= 0) openRefJobs(list, at, start, rate); };
  const reg = (start, el) => { refButtons.set(c.key + ":" + start, el); el.onclick = go(start); return el; };
  const stage = sum.stage;
  // the name and the logo take you to the Company tab, as a company on a Today card does (no dialog)
  const toCompany = { href: "#company/" + encodeURIComponent(c.name), title: `See everything at ${c.name}`, "aria-label": `${c.name}: everything tracked there`,
    onclick: e => { e.preventDefault(); e.stopPropagation(); openCompany(c.name); } };
  const jobs = h("div", { class: "ref-jobs" },
    h("div", { class: "ref-jhead" }, h("button", { class: "ref-n" + (sum.good ? "" : " none"), type: "button", onclick: go("jobs"),
      title: `A good fit is a job you queued or applied to, or one with a fit score of ${c.cut} or more (${c.cutSet ? "your Fit minimum" : "the default: you have not set a Fit minimum"}), whose title your filters do not turn down.${sum.good ? "" : " None yet: the other jobs are a click away."} Click for the list.` }, words.good),
    words.unscored ? h("span", { class: "small muted", title: "No fit score yet, so not counted as good fits: the scorer reaches them in time, or Read posting scores one" }, words.unscored) : null,
    words.of ? h("span", { class: "ref-of", title: `${sum.total} open jobs at ${c.name} in all: the rest score below ${c.cut}, are not scored yet or are not a title you look for` }, words.of) : null),
    sum.top.map(refJob),
    words.more ? h("div", { class: "ref-soft", title: "More good fits: they are in the list" }, words.more) : null,
    // the jobs no count above holds: their postings left the board once; a click lists them (nothing is left out without a word)
    words.checking ? reg("checking", h("button", { class: "ref-checking small muted", type: "button", "aria-haspopup": "dialog",
      title: `Their postings left ${c.name}'s board once and are not counted as open or as good fits until jobwatch looks again. Click to see them.` }, words.checking)) : null);
  const list = h("div", { class: "ref-people" }, c.shown.slice(0, REF_CAP).map(p => refPerson(p, { tokens, rate, people: c.people, company: c })));
  const foot = h("div", { class: "ref-foot" },
    reg("jobs", h("button", { class: "btn ref-all", type: "button", "aria-haspopup": "dialog",
      title: `The good fits at ${c.name}, with the jobs you applied to or queued, the ones not scored yet and all of them a tab away` }, words.button)),
    reg("people", h("button", { class: "btn ref-more", type: "button", "aria-haspopup": "dialog", title: `Everyone you know at ${c.name}, with search` },
      people.more || people.all)));
  return h("article", { class: "card ref " + refAccent(stage), style: `--i:${Math.min(i, 12)};--h:${nameHue(c.name)}` },
    stage ? h("span", { class: "ref-ribbon", title: `Your furthest job here: ${(REF_STAGES[stage] || STAGE_NAMES[stage] || stage).toLowerCase()}` }, REF_STAGES[stage] || STAGE_NAMES[stage] || stage) : null,
    h("div", { class: "ref-top" },
      h("a", { class: "ref-logo", ...toCompany, tabindex: "-1" }, monogram(c.name)),
      h("a", { class: "ref-name", ...toCompany }, marked(c.name, tokens)),
      // a small + to add someone here, then just the people icon and the count, at the right of the name's row; the words are the label and the tooltip
      ctx.add ? addPersonButton(c.name, "ref-addcard") : null,
      reg("overview", h("button", { class: "ref-know", type: "button", "aria-haspopup": "dialog", "aria-label": people.known,
        title: `${people.known} at ${c.name}: open the list` }, icon("users", 12), h("span", { "aria-hidden": "true" }, String(c.people.length))))),
    jobs, list, foot);
}
// What a first-time person sees with no LinkedIn data yet: what Referrals is, how to get the data in, what happens next.
function refFirstRun() {
  return h("div", { class: "empty ref-first" }, icon("users", 34),
    h("h2", {}, "See who you know at the companies you're tracking"),
    h("p", {}, "Referrals lists the people from your LinkedIn connections who work at a company with a job you are tracking, so you can ask one of them " +
      "for a referral before you apply. It starts once jobwatch has your LinkedIn data. It is read on this computer only."),
    h("ol", {},
      h("li", {}, "On LinkedIn, open Settings → Data privacy → Get a copy of your data and ask for your connections (the full archive also tells jobwatch " +
        "whom you talk to, so those people come first). LinkedIn emails you a .zip."),
      h("li", {}, "Upload that .zip (or just its Connections.csv) in ", h("a", { href: "#settings/people" }, "Settings → People & pay"), "."),
      h("li", {}, "Come back here: each company with a tracked job and someone you know gets a card, with its best-fitting jobs and those people.")),
    h("p", {}, "Someone who isn't on LinkedIn (a friend, an ex-colleague)? Add them by hand with ", h("b", {}, "Add a person"), " above: it works without any LinkedIn data."),
    h("p", { class: "small muted" }, "Companies and their jobs come from the boards you watch (",
      h("a", { href: "#settings/search" }, "Settings → Your search"), ")."));
}
// What shows when you have connections but none works at a company with a tracked job.
function refNoCompany() {
  return h("div", { class: "empty ref-first" }, icon("inbox", 30),
    h("p", {}, "None of the people you know works at a company with a job you are tracking yet."),
    h("p", { class: "small muted" }, "Add the companies you are interested in (",
      h("a", { href: "#settings/search" }, "Settings → Your search"), "), then check for new jobs. Their cards appear here as soon as a tracked job is at a company where you know someone."),
    h("div", { class: "row", style: "justify-content:center" }, checkNowButton()));
}
const REF_HEAD = state => pipHead("referrals", pagehead("Referrals", "People you know (your LinkedIn connections, and anyone you add by hand) at the companies you're tracking: a referral gets read before " +
  "an application does. Set each person to Ask first or Skip with the pill beside their name."), state);

async function renderReferrals() {
  await dataTab(loadCtx(), "/api/referrals", { what: "the people you know", kind: "referrals", head: REF_HEAD(), draw: drawReferrals,
    skeleton: [h("div", { class: "skel skel-row", "aria-hidden": "true" }), skelCards(6)] });
}

function drawReferrals(d) {
  const head = REF_HEAD({ connections: d.has_connections, companies: d.has_connections ? refCompanies(d).length : 0 });
  // "Add a person": someone who isn't a LinkedIn connection (a friend, an ex-colleague); the first button of the toolbar, with or without LinkedIn data
  const addBtn = h("button", { class: "btn primary ref-add", type: "button", "aria-haspopup": "dialog",
    title: "Add someone you know who isn't a LinkedIn connection: a friend, an ex-colleague, someone you met", onclick: () => openAddPerson() }, icon("plus", 14), "Add a person");
  if (!d.has_connections) return put(head, h("div", { class: "ref-bar" }, addBtn), refFirstRun());
  // Saves one person's choice. A new Skip says so, with Undo for 8 seconds; any other change says "Saved" (quiet: the note's own save says it too).
  const rate = async (p, verdict, note, quiet) => {
    const before = { verdict: p.verdict, note: p.note };
    try {
      await rateContact(p.key, verdict, note);
      p.verdict = verdict === "clear" ? "" : verdict;  // a dialog still open keeps this list; the page behind is redrawn from the server
      p.note = verdict === "clear" ? "" : (note || "").trim();
      if (verdict === "skip" && before.verdict !== "skip") skippedToast(p, before, async () => { p.verdict = before.verdict; p.note = before.note; await render(); });
      else if (!quiet) toast("Saved");
      await render();
    } catch (e) { toast(e.message); }
  };
  const legend = remembered("referrals.legend", "") === "1" ? null : h("div", { class: "ref-legend", role: "note" },
    h("span", { class: "ref-pill use" }, REF_STATES.use.pill), "listed first in \"You know\" lines and referral drafts",
    h("span", { class: "ref-pill skip" }, REF_STATES.skip.pill), "never suggested: they move to Not suggested, undo anytime",
    h("span", { class: "small" }, "Click a pill to change it."),
    h("button", { class: "btn ghost ref-gotit", type: "button", "aria-label": "Hide this explanation", title: "Hide this explanation (it stays hidden)",
      onclick: () => { remember("referrals.legend", "1"); legend.remove(); } }, "Got it"));
  const companies = refCompanies(d), left = d.skipped;
  refNames = [...new Set(companies.map(c => c.name))].sort((a, b) => a.localeCompare(b));
  const grid = h("div", { class: "cards ref-grid" }), moreHost = h("div", { class: "ref-morehost" }), foldHost = h("div"), noteHost = h("div");
  const total = h("span", { class: "ref-total small muted", "aria-live": "polite" });
  let shown = [], drawn = false;
  const navigable = () => shown.filter(c => c.jobs.length);
  const draw = () => {
    refButtons.clear();
    const tokens = searchTokens(refView.q);
    shown = refVisible(companies, refView);
    const ctx = { tokens, rate, navigable, add: true };
    // a long list shows REF_PAGE cards at a time (the cards are equal in height, so more is a button, not a long scroll to build)
    const hidden = refView.noGood ? refHidden(companies, refView) : [], quiet = companies.filter(refNoGoodFits).length;
    fill(grid, shown.length ? shown.slice(0, refView.limit).map((c, i) => refCard(c, ctx, i))
      : !companies.length ? refNoCompany()
      : hidden.length && !refView.q.trim() ? emptyState(`Every company here has no good fits (${hidden.length} hidden).`,
        h("button", { class: "btn ref-showmore", type: "button", onclick: () => setNoGood(false) }, "Show them"))
      : emptyState(refView.q.trim() ? (left.some(p => personMatches(p, tokens)) ? `No company card matches '${refView.q.trim()}'; the people it finds are under Not suggested below.`
        : `No one matches '${refView.q.trim()}'`) : "No one matches these filters."));
    // what the filter is doing, in words: a search that matches a company it hides says so; many quiet companies offer to hide them
    fill(noteHost,
      refView.q.trim() && hidden.length ? h("div", { class: "ref-hint ref-nofit ref-hidden" },
        `${plural(hidden.length, "match", "matches")} hidden by 'no good fits'. `,
        h("button", { class: "btn ref-showmore", type: "button", onclick: () => setNoGood(false) }, hidden.length === 1 ? "Show it" : "Show them")) : null,
      !refView.noGood && quiet && quiet / companies.length > .25 ? h("div", { class: "ref-hint ref-nofit ref-quiet" },
        `${plural(quiet, "company", "companies")} ${quiet === 1 ? "has" : "have"} no good fits: hide them? `,
        h("button", { class: "btn ref-showmore", type: "button", onclick: () => setNoGood(true) }, "Hide them")) : null);
    fill(moreHost, shown.length > refView.limit ? h("button", { class: "btn ref-showmore", type: "button",
      onclick: () => { refView.limit += REF_PAGE; draw(); } }, `Show ${Math.min(REF_PAGE, shown.length - refView.limit)} more companies (${shown.length - refView.limit} not shown)`) : null);
    grid.classList.toggle("again", drawn);
    drawn = true;
    total.textContent = refCount(shown, companies.length, hidden.length);
    // a search finds the people left out too: the section opens by itself with them, the muted Skip pill on each
    const lefts = left.filter(p => personMatches(p, tokens)).sort(refPeopleOrder), searching = tokens.length > 0;
    fill(foldHost, lefts.length ? h("details", { class: "fold ref-fold", open: refView.foldOpen || searching, ontoggle: e => { if (!searching) refView.foldOpen = e.target.open; } },
      h("summary", { title: "People you chose Skip for, or listed under connections_skip in your watchlist file. Open one to bring them back." }, `Not suggested (${lefts.length})`),
      h("div", { class: "ref-left again" }, lefts.slice(0, refView.leftLimit).map(p => refPerson(p, { tokens, rate, restore: true, people: lefts, company: null }))),
      lefts.length > refView.leftLimit ? h("button", { class: "btn ref-showmore", type: "button",
        onclick: () => { refView.leftLimit += REF_ROWS; draw(); } }, `Show ${Math.min(REF_ROWS, lefts.length - refView.leftLimit)} more (${lefts.length - refView.leftLimit} not shown)`) : null) : null);
  };
  const restart = () => { refView.limit = REF_PAGE; refView.leftLimit = REF_ROWS; };  // a new search, filter or order starts at the top
  const input = h("input", { type: "text", class: "ref-q", placeholder: "Search name, company or title", autocomplete: "off", spellcheck: "false",
    "aria-label": "Search people by name, company or title" });
  input.value = refView.q;
  const clear = h("button", { class: "ref-clear", type: "button", "aria-label": "Clear the search", title: "Clear (Esc)", hidden: !refView.q,
    onclick: () => { setQ(""); input.focus(); } }, icon("x", 13));
  const setQ = v => { refView.q = v; input.value = v; clear.hidden = !v; remember("referrals.q", v); restart(); draw(); };
  input.addEventListener("input", () => { refView.q = input.value; clear.hidden = !input.value; remember("referrals.q", input.value); restart(); draw(); });
  input.addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    if (input.value) { e.stopPropagation(); setQ(""); } else input.blur();
  });
  refSearchBox = input;
  const sort = h("select", { class: "ref-sort", "aria-label": "Sort people", title: "Sort the people" },
    Object.entries(REF_SORTS).map(([k, v]) => h("option", { value: k }, v)));
  sort.value = refView.sort;
  sort.onchange = () => { refView.sort = sort.value; remember("referrals.sort", sort.value); restart(); draw(); };
  const toggle = (key, label, title) => {
    const b = toggleChip(label, refView[key], title, on => { refView[key] = on; setToggle(b, on); restart(); draw(); });
    return b;
  };
  // "Hide companies with no good fits": remembered in this browser; a company with an application in flight or a person you set to Ask first is never hidden
  const noGoodChip = toggleChip("Hide companies with no good fits", refView.noGood,
    "Hide the companies whose card reads 'No good fit yet'. One you queued or applied to a job at, or with a person you set to Ask first, stays.",
    on => setNoGood(on), { class: "ref-nogood" });
  const setNoGood = v => {
    refView.noGood = v; remember("referrals.nogood", v ? "1" : "");
    setToggle(noGoodChip, v);
    restart(); draw();
  };
  // "Not suggested (N)": the way back to the people set to Skip (hidden when there are none): opens that section and goes to it
  const notSugChip = left.length ? h("button", { class: "chip toggle ref-notsug", type: "button", title: "People you chose Skip for: they wait here, and one click on a pill brings them back",
    onclick: () => { refView.foldOpen = true; draw(); const f = foldHost.querySelector("summary"); f?.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" }); f?.focus(); } },
    `Not suggested (${left.length})`) : null;
  draw();
  put(head, legend,
    companies.length || left.length ? h("div", { class: "ref-bar" }, addBtn,
      h("div", { class: "ref-search" }, icon("search", 15), input, h("kbd", { title: "Press / to search" }, "/"), clear),
      sort, toggle("ask", "Ask first", "Only the people you set to Ask first"),
      toggle("working", "Working a job", "Only the companies where you queued or applied to a job"), noGoodChip, notSugChip, total)
      : h("div", { class: "ref-bar" }, addBtn),
    noteHost,
    d.min_fit_set === false && companies.length ? h("div", { class: "ref-hint ref-nofit ref-nomin" },
      `You have not set a Fit minimum, so a job counts as a good fit from a score of ${d.min_fit} (the default). Set your own in `,
      h("a", { href: "#settings/search" }, "Settings → Your search"), ".") : null,
    grid, moreHost, foldHost);
}

