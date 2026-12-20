"use strict";
// Applications sent today against the watchlist's pace: "Applied today: 1 of 3". Advice only: nothing is held
// back once it's met. Nothing shows when the pace is off (pace.daily 0). "I applied" redraws it.
let drawPace = () => {};
function paceLine(el, p, again) {  // again(pace): told each time the pace is read anew
  const draw = p => {
    el.classList.toggle("met", !!(p && p.met));
    fill(el, p ? h("span", { title: `Your pace: ${p.daily} a day, ${p.max} at most (Settings)` }, p.line) : null);
  };
  drawPace = async () => {
    try { if (el.isConnected) { const { pace } = await api("/api/pace"); draw(pace); again?.(pace); } } catch { /* a hint, not the page */ }
  };
  draw(p);
  return el;
}

// Reading postings by itself (the extension's auto-reader, with "Read postings automatically" on in Settings): the status
// the extension sends through its page bridge, in a line, with Pause / Resume / Off. The words are the extension's own
// (chrome-extension/auto-read.js statusLine); tests/test_auto_read.py holds the two to the same text.
function autoReadCountdown(ms) { const s = Math.max(1, Math.ceil(ms / 1000)); return s < 60 ? `${s}s` : `${Math.ceil(s / 60)}m`; }
function autoReadLine(st, now = Date.now()) {
  if (st.state === "off") return "Auto-read is off in this browser.";
  if (st.state === "paused") return "Reading postings is paused. Press Resume to continue.";
  if (st.state === "disabled") return "Reading postings is off in jobwatch's Settings.";
  if (st.state === "stopped") return st.reason;
  const head = `Reading postings: ${st.planned > st.done ? `${st.done} of ${st.planned} today` : `${st.done} today`}`;
  const tail = { capped: "done for today, back tomorrow", reading: "reading one now", deferred: "waiting until you leave LinkedIn or Indeed",
    empty: "nothing waiting" }[st.state] || `next in ${autoReadCountdown(Math.max(0, st.nextAt - now))}`;
  return `${head} · ${tail}`;
}
const AUTO_READ_BUTTONS = { pause: ["Pause", "Pause reading for now"], resume: ["Resume", "Read again, after a new pause"],
  off: ["Off", "Turn automatic reading off in this browser (jobwatch's Settings still has it on)"], on: ["Turn on", "Read postings automatically again"] };
const autoReadHearers = new Set();
window.addEventListener("message", e => {
  if (e.source === window && e.data?.type === "jobwatch:auto-read-status") autoReadHearers.forEach(f => f(e.data.status));
});
// A stop for the day lists the pages that led to it, each a link to the job's page (opened in a new tab) with why it had no
// posting; the tab the stop kept open (the last of them) has "Open the tab", which brings it to the front.
function autoReadPages(st) {
  return (st.state === "stopped" && Array.isArray(st.pages) ? st.pages : []).map(p => {
    const name = [p.title, p.company].filter(Boolean).join(" · ") || p.url || "A page";
    return h("li", {}, p.url ? h("a", { href: p.url, target: "_blank", rel: "noopener", title: "Open this job's page in a new tab" },
      h("span", { class: "ar-go", "aria-hidden": "true" }, "↗"), name) : h("span", {}, name),
      p.reason ? h("span", { class: "ar-why" }, ` — ${p.reason.replace(/\.+$/, "")}`) : null);
  });
}
function autoReadChip() {
  const line = h("span", { role: "status" }), buttons = h("span", { class: "ar-buttons" }), pages = h("ul", { class: "ar-pages", hidden: true });
  const el = h("div", { class: "autoread", id: "autoread", hidden: true, title: "The jobwatch extension reads LinkedIn and Indeed postings by itself, " +
    "one at a time, a few a day. Settings > Browser extension has the limits." }, h("span", { class: "ar-dot" }), line, buttons, pages);
  let st = null, shape = "";
  const draw = () => {
    el.hidden = !st || st.state === "disabled";  // jobwatch's own setting is off: nothing to show
    if (el.hidden) return;
    el.dataset.state = st.state;
    // the countdown and the count change, the pill's width doesn't; a line without them (a stop's why) is plain words
    if (["off", "paused", "disabled", "stopped"].includes(st.state)) line.textContent = autoReadLine(st);
    else steadyNumbers(line, autoReadLine(st));
    const open = st.state === "stopped" && st.kept?.open;
    const now = JSON.stringify([st.buttons, open, st.state === "stopped" ? st.pages : []]);
    if (now === shape) return;  // drawn every second for the countdown: the buttons and links change only with the status
    shape = now;
    buttons.replaceChildren(...(open ? [h("button", { class: "btn", id: "autoread-open-tab", title: `Bring the ${st.kept.name || "site"} tab that needs you to the front`,
      onclick: () => ask("open-tab") }, "Open the tab")] : []),
      ...st.buttons.map(cmd => h("button", { class: "btn", title: AUTO_READ_BUTTONS[cmd][1], onclick: () => ask(cmd) }, AUTO_READ_BUTTONS[cmd][0])));
    pages.replaceChildren(...autoReadPages(st));
    pages.hidden = !pages.children.length;
  };
  const ask = (command = "status") => window.postMessage({ type: "jobwatch:auto-read", command }, location.origin);
  const hear = s => { st = s; draw(); };
  autoReadHearers.add(hear);
  let ticks = 0;
  const timer = setInterval(() => {
    if (!el.isConnected) { clearInterval(timer); autoReadHearers.delete(hear); return; }
    if (++ticks % 15 === 0) ask();  // the extension changes it as it reads: asked again every 15 seconds
    draw();
  }, 1000);
  if (document.documentElement.dataset.jobwatchBridge === "1") ask(); else setTimeout(() => document.documentElement.dataset.jobwatchBridge === "1" && ask(), 1500);
  return el;
}

// "No score yet" as this browser keeps it: what it was set to with no fit chip on. A fit chip being on never changes it.
function keptNoScore() { return remembered("today.noscore", "show") === "hide" ? "hide" : "show"; }
// Choosing a fit minimum hides the jobs with no score yet (they can't meet it); the switch shows Hide, and a Show picked
// by hand sticks until the fit changes. Back to Any, the switch is what the browser kept.
function setFit(v, k) {
  v.fit = k;
  v.noScore = k ? "hide" : keptNoScore();
}
// all: every matching job, paged, rather than today's picks (the top display.today in the order picked).
// where, fit, pay: the quick narrowing (see quickNarrow); "any" and 0 mean off.
const todayView = { q: "", sort: remembered("today.sort", "fit"), company: "", where: remembered("today.where", "any"),source: "any", fit: 0, pay: 0, posted: 0, page: 1, all: false,
  noScore: keptNoScore(),  // jobs with no fit score yet, while a fit chip is on (Hide whenever one is chosen: setFit)
  noClue: remembered("today.noclue", "hide") === "show" ? "show" : "hide",  // jobs with no pay clue, while a pay chip is on: Hide until chosen
  rolesOff: rolesOffKept() };
// Today's Roles checkboxes: the kinds of work unticked, kept in this browser (a view, not a filter in the watchlist).
function rolesOffKept() {
  try { return new Set(JSON.parse(remembered("today.roles-off", "[]"))); } catch { return new Set(); }
}
// A job stays while any kind of work its title names is ticked (a server from before `roles` sends none: it stays).
const roleShown = (j, v) => !(v.rolesOff && v.rolesOff.size) || !(j.roles || []).length ||
  j.roles.some(r => !v.rolesOff.has(r));
const SORTED = { fit: "best fit first", new: "newest first", pay: "top pay first", worth: "most worth it first" };
// Today's picks: the top `n` in order, but each company's best job before a second one from anywhere, so the
// applications go to many companies rather than again and again to one.
function spreadPicks(jobs, n) {
  const seen = new Set(), first = [], rest = [];
  for (const j of jobs) (seen.has(j.company) ? rest : (seen.add(j.company), first)).push(j);
  return [...first, ...rest].slice(0, n);
}
// The work wanted most (the watchlist's focus) leads whichever sort is picked, a title hitting more focus patterns
// first ("Cybersecurity AI" above "AI"); each part keeps that sort's order (sort is stable).
// Under Best fit, a posting past display.age_decay.cutoff_days stays below every younger one, focus or not (the
// server's order, which is where the age penalty is).
function focusFirst(jobs, v) {
  const aged = v && v.sort === "fit" ? j => +!!j.aged_out : () => 0;
  return [...jobs].sort((a, b) => aged(a) - aged(b) || (+b.focus || 0) - (+a.focus || 0));
}
// Posted within: the chip Today opens on is the watchlist's (7 days unless set); a choice made here, Any included, is
// kept in this browser and wins; Clear filters forgets it. A server from before the default sends none: Any.
const POSTED = [[0, "Any"], [1, "24h"], [3, "3d"], [7, "7d"], [14, "14d"]];
function postedStart(fallback) {
  const kept = remembered("today.posted", "");
  return kept !== "" && Number.isFinite(Number(kept)) ? Number(kept) : fallback;
}
const dayCount = n => `${n} day${n === 1 ? "" : "s"}`;
// "Worth it": the Comps tab's weighted score (career, pay, fit, company health); a card's score box shows it under
// must-haves once it has come (the list's extra part), whatever the order.
// A card whose bottom line says skip it comes after all the others, whatever it would be worth.
// The same for Best fit: the order stays as it was, and the skip-it cards move to the end (a stable sort).
function skipLast(jobs) { return [...jobs.filter(j => j.verdict?.call !== "skip"), ...jobs.filter(j => j.verdict?.call === "skip")]; }
function byWorth(a, b) { return (a.verdict?.call === "skip") - (b.verdict?.call === "skip") || (b.worth?.score ?? -1) - (a.worth?.score ?? -1); }
// A part with nothing to go on shows "?", not its neutral 50, so an unknown doesn't read as middling.
const partText = ([k, p]) => p.known === false ? `${k}: not found, default ${p.score} assumed (${p.input})` : `${k} ${p.score} (${p.input})`;
function worthLine(worth) {
  if (!worth) return null;
  const parts = Object.entries(worth.parts).map(partText).join("\n");
  return h("small", { class: "worth", "data-worth": worth.score,
    title: `Worth it ${worth.score}/100 weighs the whole job (your career, the pay, the fit and the company's health); the ` +
      "ring is only how well your resume matches. The two can differ, a fit of 100 with a middling worth it, by the " +
      "Comps tab's rules:\n" + parts }, "worth it ", h("b", {}, worth.score));
}

// Today's quick narrowing, on top of the saved filters: how the job is worked, a lowest fit score, a lowest top of
// the best known pay. A job with no location or no score yet isn't hidden by that part, the same as the saved
// filters treat them.
// The pay chip compares its threshold with the job's best pay clue (payTop): a clue under it hides the job, one at or
// over it keeps it. A job with no clue at all is hidden by default (so a $175K+ chip lists only jobs known to pay that),
// and shows when "No pay clue" is on Show, a choice kept in this browser.
// (a job whose other pay figures haven't come yet, extraPending, may still qualify by one: it stays until they do)
const payShown = (j, v) => { const t = payTop(j); return !v.pay || (t == null ? j.extraPending || v.noClue !== "hide" : t >= v.pay); };
// The Top pay chips' steps. A watchlist whose pay floor is well under the usual ones (nursing, teaching and most
// work outside software) steps up from its own floor instead: a $78K floor gives $90K+, $110K+, $130K+, $150K+.
const payChips = floor => {
  const from = Math.ceil((floor || 0) / 10000) * 10000 + 10000;
  const steps = floor && floor < 150000 ? [0, 1, 2, 3].map(i => from + i * 20000) : [175000, 200000, 250000, 300000];
  return [[0, "Any"], ...steps.map(n => [n, `$${n / 1000}K+`])];
};
// With a pay chip on, jobs with a pay clue come before the ones without, each part in the order it was in.
const cluesFirst = (jobs, v) => !v.pay ? jobs : [...jobs.filter(j => payTop(j) != null), ...jobs.filter(j => payTop(j) == null)];
// With a fit chip on, scored jobs come before the ones not scored yet, each part in the order it was in.
const scoredFirst = (jobs, v) => !v.fit ? jobs : [...jobs.filter(j => j.fit), ...jobs.filter(j => !j.fit)];
// The kinds of source Today can be narrowed to: [value, label, the kinds of origin.py's it takes in]. A job seen more
// than one way is under each.
const SOURCE_KINDS = [["board", "Boards", ["board"]], ["alert", "Alerts", ["alert"]], ["list", "Lists", ["list"]],
  ["yours", "Yours", ["link", "pasted", "hand", "you"]], ["hn", "HN", ["hn"]], ["vc", "VC", ["vc"]]];
const fromSource = (j, value) => !value || value === "any" || !j.sources?.length ||
  j.sources.some(s => SOURCE_KINDS.find(k => k[0] === value)?.[2].includes(s.kind));
function quickNarrow(j, v) {
  const where = j.where || [];  // a server from before `where` sends none
  const old = v.posted ? leastAge(j) : null;  // no posting date: it counts from the day jobwatch first saw it
  // (your own area goes by the places' names, not by how the job is worked: see local-area.js)
  const there = v.where === "any" || (v.where === "local" ? inLocalArea(j) : !where.length || where.includes(v.where));
  return roleShown(j, v) && fromSource(j, v.source) && there &&
    (!v.fit || (j.fit ? fitValue(j.fit) >= v.fit : v.noScore !== "hide")) &&  // not scored yet: shows unless set to Hide
    payShown(j, v) &&
    (old === null || old <= v.posted);
}
// Jobs per company among the ones the other filters (search, quick narrowing) let through: a company's count is what
// picking it shows. `into` is refilled in place, since the Companies list keeps reading it.
function companyCounts(jobs, v, into = {}) {
  const q = v.q.trim().toLowerCase();
  for (const k of Object.keys(into)) delete into[k];
  for (const j of jobs)
    if ((!q || `${j.title} ${j.posted_as || ""} ${j.company}`.toLowerCase().includes(q)) && quickNarrow(j, v))
      into[j.company] = (into[j.company] || 0) + 1;
  if (v.company && !(v.company in into)) into[v.company] = 0;  // the picked one stays listed, to unpick
  return into;
}
let todayJobs = [], todayCanScore = false, drawToday = () => {}, sayToday = () => {};  // sayToday: Pip's line, again

// Today's Roles list: a checkbox per kind of work ([key, label] from the server), with how many of Today's jobs
// name it. Unticking one hides the jobs that are only that kind (see roleShown); the name shows that kind alone,
// and again brings every kind back. Kept in this browser.
function rolesList(kinds, jobs, v, changed) {
  const list = h("div", {});
  const keep = () => { remember("today.roles-off", JSON.stringify([...v.rolesOff])); changed(); };
  // All ticks every kind; None unticks them all (an empty wall), to tick just the ones wanted.
  const tools = h("div", { class: "facet-tools" },
    h("button", { class: "btn ghost", title: "Tick every kind of role", onclick: () => { v.rolesOff = new Set(); keep(); } }, "All"),
    h("button", { class: "btn ghost", title: "Untick every kind of role, then tick the ones you want",
      onclick: () => { v.rolesOff = new Set(kinds.map(([k]) => k)); keep(); } }, "None"));
  const el = h("div", {}, tools, list);
  const draw = () => {
    const n = Object.fromEntries(kinds.map(([k]) => [k, jobs.filter(j => (j.roles || []).includes(k)).length]));
    const only = k => v.rolesOff.size === kinds.length - 1 && !v.rolesOff.has(k);
    fill(list, kinds.filter(([k]) => n[k]).map(([k, label]) => {
      const box = h("input", { type: "checkbox", "aria-label": `Show ${label} jobs`,
        title: v.rolesOff.has(k) ? `Tick to show ${label} jobs` : `Untick to hide jobs that are only ${label}` });
      box.checked = !v.rolesOff.has(k);
      box.onchange = () => { box.checked ? v.rolesOff.delete(k) : v.rolesOff.add(k); keep(); };
      return h("div", { class: "facet row" + (only(k) ? " on" : "") + (v.rolesOff.has(k) ? " off" : "") }, box,
        h("button", { class: "fname", title: only(k) ? "Show every kind again" : `Only ${label} jobs`, onclick: () => {
          v.rolesOff = only(k) ? new Set() : new Set(kinds.map(([x]) => x).filter(x => x !== k)); keep();
        } }, label),
        h("span", { class: "c" }, n[k]));
    }));
  };
  draw();
  el.redraw = draw;
  return el;
}

// The checkboxes in Today's Companies list are a view: unticking one hides its cards from Today and nothing else. Its
// board is still read and its jobs scored, notified and in digests; "Leave out companies" in Settings
// (filters.exclude_companies) is the rule for a company never wanted. Ticking it again shows them, each change with
// Undo. The unticked names are kept in this browser, as the Roles ticks are: a tick never writes the watchlist.
let settingsSaves = Promise.resolve();  // the page's own watchlist saves, one at a time
const sameName = (a, b) => a.toLowerCase() === b.toLowerCase();
let hiddenNames = null;  // read once; held here too, so a browser that keeps nothing has them until the page is reloaded
function keptHidden() {
  try {
    const kept = JSON.parse(remembered("today.hidden", "[]"));
    return Array.isArray(kept) ? kept.filter(n => typeof n === "string") : [];
  } catch { return []; }
}
const viewHidden = () => hiddenNames ??= keptHidden();
function keepHidden(names, hide) {
  hiddenNames = [...viewHidden().filter(n => !names.some(m => sameName(m, n))), ...(hide ? names : [])];
  remember("today.hidden", JSON.stringify(hiddenNames));
}
// A list an earlier jobwatch saved in the watchlist (display.today_hidden) moves to this browser, and the key goes
// from the watchlist, only once the browser has kept it. A list taken over before isn't taken again: a removal that
// failed doesn't hide a company that has been ticked back since.
function adoptSavedHidden() {
  const saved = (settings.display || {}).today_hidden;
  if (!saved?.length) return;
  const list = JSON.stringify(saved);
  if (remembered("today.hidden-from-watchlist", "") !== list) {
    keepHidden(saved, true);
    if (JSON.stringify(keptHidden()) !== JSON.stringify(viewHidden())) return;  // not kept: it stays in the watchlist
    remember("today.hidden-from-watchlist", list);
  }
  const display = merged(settings.display, { today_hidden: [] });
  settings.display = display;
  settingsSaves = settingsSaves.then(() => api("/api/settings", { display }))
    .catch(() => { settings.display = { ...settings.display, today_hidden: saved }; });  // tried again next visit
}
// What Today's list asks for: the unticked companies' jobs aren't shown, so the server leaves them new to you. (As many
// names as fit a request line.)
function unseenQuery() {
  let q = "";
  for (const name of viewHidden()) {
    const next = `${q}&hidden=${encodeURIComponent(name)}`;
    if (next.length > 60000) break;
    q = next;
  }
  return q;
}
// [the jobs Today shows, the ones set aside because their company is unticked]
function splitHidden(jobs) {
  const gone = new Set(viewHidden().map(n => n.toLowerCase())), shown = [], aside = [];
  for (const j of jobs) (gone.has((j.company || "").toLowerCase()) ? aside : shown).push(j);
  return [shown, aside];
}
const companiesWord = names => names.length === 1 ? names[0] : `${names.length} companies`;
// Hides `names` from Today (hide) or shows them again, at once (the page keeps every job: nothing to fetch).
function changeViewHidden(names, hide) {
  keepHidden(names, hide);
  if (tab === "today") drawToday({ keepStaying: true });
}
// Over Today's cards while any company is unticked: which, how many jobs that keeps off the page, and all of them back.
function viewHiddenNote(names, n) {
  if (!names.length) return null;
  return h("div", { class: "view-hidden", role: "status" }, h("span", { class: "vh-eye", "aria-hidden": "true" }, "🙈"),
    h("span", { class: "vh-say", title: names.join(", ") },
      h("b", {}, `${companiesWord(names)} ${names.length === 1 ? "is" : "are"} hidden from this view`),
      n ? ` · ${n} job${n === 1 ? "" : "s"} not shown` : "",
      h("span", { class: "small muted" }, " Still checked, scored and in your digests.")),
    h("button", { class: "btn", onclick: () => showCompanies(names) }, "Show all"));
}
function hideCompany(name) {
  if (todayView.company === name) todayView.company = "";
  changeViewHidden([name], true);
  toast(`🙈 Hid ${name} from Today: it waits unticked at the bottom of Companies.`, () => changeViewHidden([name], false));
}
function hideCompanies(names) {
  if (names.includes(todayView.company)) todayView.company = "";
  const added = names.filter(n => !viewHidden().some(m => sameName(m, n)));
  changeViewHidden(names, true);
  toast(`🙈 Hid ${names.length} compan${names.length === 1 ? "y" : "ies"} from Today: tick the ones you want back.`,
    () => changeViewHidden(added, false));
}
function showCompanies(names) {
  changeViewHidden(names, false);
  toast(`👀 ${names.length} compan${names.length === 1 ? "y is" : "ies are"} back on Today.`, () => changeViewHidden(names, true), "win");
}
function showCompany(name) {
  changeViewHidden([name], false);
  toast(`👀 ${name}'s jobs are back on Today.`, () => changeViewHidden([name], true), "win");
}

