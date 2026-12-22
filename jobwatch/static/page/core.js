"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part, the first: the tiny helpers, spinner clock, Pip, sounds, reading aloud and the morning brief.

const main = document.getElementById("main");
let tab = "today";
let settings = null;

// -- tiny helpers: build DOM with textContent only, so posting text can't inject markup
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "href") el.href = safeUrl(v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of flatKids(kids)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
// Arrays flatten to their items, and so do the live lists the DOM hands out (`children`, querySelectorAll): left whole
// they print as "[object HTMLCollection]" where the nodes belong.
function flatKids(kids) {
  return kids.flatMap(k => Array.isArray(k) ? flatKids(k) : k instanceof HTMLCollection || k instanceof NodeList ? [...k] : [k]);
}
// replaceChildren doesn't flatten arrays of cards
function fill(el, ...kids) { el.replaceChildren(...flatKids(kids).filter(k => k !== null && k !== undefined && k !== false)); }

// An on/off filter drawn as a switch chip: a small track and knob before the label, so it reads as a toggle, not a button.
// The state shows in the knob's side and a tick in it when on (never colour alone); a native button with aria-pressed, so
// Space and Enter work. Every on/off filter uses this; one-of-many choices (a select, segmented, radio chips) do not.
// `onflip(next)` runs on a click; call setToggle(chip, on) when the state changes some other way.
function toggleChip(label, on, tip, onflip, attrs = {}) {
  const b = h("button", { ...attrs, class: "chip toggle sw " + (attrs.class || ""), type: "button" },
    h("span", { class: "sw-track", "aria-hidden": "true" }, h("i", { class: "sw-knob" })), h("span", { class: "sw-label" }, label));
  b.dataset.tip = tip;
  setToggle(b, on);
  b.onclick = () => onflip(b.getAttribute("aria-pressed") !== "true");
  return b;
}
function setToggle(b, on) {
  b.classList.toggle("on", on);
  b.setAttribute("aria-pressed", String(on));
  b.title = `${b.dataset.tip}${/[.!?]$/.test(b.dataset.tip) ? "" : "."} ${on ? "On: click to turn it off." : "Off: click to turn it on."}`;
}

// -- spinner clock: every spinner and busy state shows how long it has been running ("12s", then "1m 05s"), so a wait
// never looks stuck and says how long to expect. ONE timer drives every ticker on the page (spinnerClock registers
// one; busyNote and loadingNote build the common shapes), recomputing from Date.now() so the count is right when a
// background tab comes back (no timer runs while the tab is hidden), and dropping a ticker once it leaves the page.
// The ticker is aria-live off: a screen reader hears when the work starts and when it finishes, never each second,
// and an `owner`'s aria-label ("Scoring, 12 seconds so far") changes every 10 seconds at most.
// An estimate ("of about 40s") shows only where one is real: given by the caller, or `usual`: the average of this
// browser's last 5 runs of that kind (rememberUsual, by stop(true)). Past it by half (and 10s), the ticker says
// "taking longer than usual" in the same calm voice; it is never an error.
// SPINNER-CLOCK-START
// A line that counts (a countdown, a clock, "17 of 50") holds its width while the numbers change, so nothing beside it
// moves: each run of digits sits in a slot as wide as the widest it could be ("00" at least: 9s to 10s keeps its width),
// drawn in tabular figures, right-aligned, and a unit right after it ("4s", "2m") in a slot as wide as "m", so a
// countdown going from minutes to seconds keeps its width too (CSS .steady-n, .steady-u: inline blocks, so the text
// reads the same as before: textContent, innerText and screen readers see only the words and digits).
function steadyNumbers(el, text) {
  text = String(text);
  if (el.textContent === text) return;
  el.replaceChildren(h("span", { class: "steady" }, ...text.split(/(\d+)/).flatMap((part, i) => {
    if (i % 2) return [h("span", { class: "steady-n", style: `--n:${Math.max(2, part.length)}` }, part)];
    const unit = i && /^[sm](?![a-z])/.exec(part);
    return unit ? [h("span", { class: "steady-u" }, unit[0]), part.slice(1)] : [part];
  })));
}
const CLOCKS = new Map();         // ticker element -> its state
const CLOCK_STARTS = new Map();   // key -> { at, seen }: the same work redrawn (a card drawn again) keeps counting
const CLOCK_TICK_MS = 500, CLOCK_GAP_MS = 4000, CLOCK_MIN_ESTIMATE = 5;
let clockTimer = 0;

function elapsedWords(s) {
  s = Math.max(0, Math.floor(s));
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
}
function elapsedSpoken(s) {
  s = Math.max(0, Math.floor(s));
  const unit = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  if (s < 60) return unit(s, "second");
  return s % 60 ? `${unit(Math.floor(s / 60), "minute")} ${unit(s % 60, "second")}` : unit(s / 60, "minute");
}
function usualSeconds(kind) {
  try {
    const t = JSON.parse(remembered(`${kind}-seconds`, "[]"));
    return t.length ? Math.round(t.reduce((a, b) => a + b) / t.length) : null;
  } catch { return null; }
}
function rememberUsual(kind, s) {
  try { remember(`${kind}-seconds`, JSON.stringify([...JSON.parse(remembered(`${kind}-seconds`, "[]")), s].slice(-5))); }
  catch { /* fine */ }
}
const clockSlow = (s, expected) => !!expected && s > Math.max(expected * 1.5, expected + 10);
// What a ticker says: "12s", "12s of about 40s", and past the estimate "12s of about 40s · taking longer than usual".
// Short (a ring too small for words): the seconds alone.
function clockWords(s, expected = null, short = false) {
  const out = elapsedWords(s);
  if (short || !expected) return out;
  return `${out} of about ${elapsedWords(expected)}` + (clockSlow(s, expected) ? " · taking longer than usual" : "");
}
// A hidden live region: the one place start and finish of a wait are spoken.
function announce(text) {
  let live = document.getElementById("announcer");
  if (!live) {
    live = h("div", { id: "announcer", class: "sr-only", role: "status", "aria-live": "polite" });
    document.body.append(live);
  }
  live.textContent = text;
}
function paintClock(c, now) {
  const s = Math.max(0, Math.floor((now - c.start) / 1000));
  const text = clockWords(s, c.expected, c.short), slow = clockSlow(s, c.expected);
  if (text !== c.text) {
    c.text = text;
    steadyNumbers(c.el, text);
    c.el.classList.toggle("slow", slow);
    c.el.classList.toggle("long", s >= 60);
    if (c.short && c.expected) c.el.title = slow ? "Taking longer than usual" : `Usually about ${elapsedWords(c.expected)}`;
    if (c.slowNote) c.slowNote.textContent = slow ? "taking longer than usual" : "";
    if (c.onTick) c.onTick(s);
  }
  const bucket = Math.floor(s / 10);
  if (c.owner && bucket !== c.bucket) {
    c.bucket = bucket;
    c.owner.setAttribute("aria-label", `${c.say || "Working"}, ${elapsedSpoken(s)} so far`);
  }
}
function dropClock(c, finished) {
  if (!CLOCKS.delete(c.el)) return;
  if (c.owner) { if (c.ownerLabel === null) c.owner.removeAttribute("aria-label"); else c.owner.setAttribute("aria-label", c.ownerLabel); }
  if (finished && c.key) CLOCK_STARTS.delete(c.key);
  if (finished && c.say) announce(`${c.say} finished`);
  if (!CLOCKS.size) stopClockTimer();
}
function tickClocks() {
  const now = Date.now();
  for (const c of [...CLOCKS.values()]) {
    if (c.el.isConnected) c.seen = true;
    else if (c.seen || now - c.start > 10000) { dropClock(c, false); continue; }  // left the page: no work, no leak
    paintClock(c, now);
    const k = c.key && CLOCK_STARTS.get(c.key);
    if (k) k.seen = now;
  }
}
function startClockTimer() {
  if (!clockTimer && CLOCKS.size && !document.hidden) clockTimer = setInterval(tickClocks, CLOCK_TICK_MS);
}
function stopClockTimer() { clearInterval(clockTimer); clockTimer = 0; }
document.addEventListener("visibilitychange", () => {
  if (document.hidden) return stopClockTimer();
  tickClocks();  // the count is recomputed from the start time, so it's right after the tab returns
  startClockTimer();
});
// Makes `el` a ticker. Options: expected (seconds), usual (a kind: its estimate from this browser's last runs, kept
// by stop(true)), key (the same work drawn again keeps its start), short (seconds only, for a small ring), say (the
// word for the work, "Scoring": spoken at start and finish), owner (the element whose aria-label says the count),
// slowNote (an element that gets "taking longer than usual"), since (when the work began, in ms: a wait drawn again
// after it started, as the server says it). Returns stop(ok): ok keeps the time as a `usual` run.
function spinnerClock(el, { expected = null, usual = null, key = null, short = false, say = "", owner = null,
    slowNote = null, onTick = null, since = null } = {}) {
  const now = Date.now();
  let start = since && since < now ? since : now;
  if (key) {
    const k = CLOCK_STARTS.get(key);
    if (k && now - k.seen < CLOCK_GAP_MS) start = k.at;
    CLOCK_STARTS.set(key, { at: start, seen: now });
  }
  if (expected == null && usual) expected = usualSeconds(usual);
  const c = { el, start, expected: expected >= CLOCK_MIN_ESTIMATE ? expected : null, short, say, owner, slowNote, onTick, key,
    bucket: -1, text: null, seen: false, ownerLabel: owner ? owner.getAttribute("aria-label") : null };
  el.classList.add("spin-clock");
  el.setAttribute("aria-live", "off");
  CLOCKS.set(el, c);
  paintClock(c, now);
  if (say && start === now) announce(`${say}…`);  // work drawn again (same key) was announced when it began
  startClockTimer();
  return (ok = false) => {
    if (ok && usual) rememberUsual(usual, Math.round((Date.now() - c.start) / 1000));
    dropClock(c, true);
  };
}
// A busy line: the words, then the ticker ("Saving… 4s"). node.stop(ok) ends it; removing it from the page does too.
function busyNote(text, opts = {}) {
  const tick = h("span", {});
  const note = h("span", { class: "busy-note" }, text, " ", tick);
  note.stop = spinnerClock(tick, { say: text.replace(/[….]+$/, ""), ...opts });
  return note;
}
// The "Loading…" a panel shows while its data comes.
const loadingNote = (text = "Loading…", opts = {}) => h("div", { class: "muted" }, busyNote(text, opts));
// A button just pressed: a ring, its word and the ticker ("Scoring… 4s"). Returns stop(ok); putting the button's
// own label back (replaceChildren) ends the ticker as well.
function buttonBusy(btn, text, opts = {}) {
  const tick = h("span", {});
  btn.replaceChildren(h("span", { class: "busy-spin", "aria-hidden": "true" }), text, " ", tick);
  return spinnerClock(tick, { say: text.replace(/[….]+$/, ""), owner: btn, ...opts });
}
// SPINNER-CLOCK-END
function put(...kids) { fill(main, ...kids); }
// A link's address: http(s) anywhere, or this page's own origin (a prep sheet's path, a blob download); a bare #fragment stays.
function safeUrl(u) {
  try { const x = new URL(u, location.href);
    return String(u).startsWith("#") ? u : /^https?:$/.test(x.protocol) || (x.origin !== "null" && x.origin === location.origin) ? x.href : "#";
  } catch { return "#"; }
}
// No link without a URL: an empty href opens jobwatch itself in a new tab (a job added by hand with no posting link).
function link(url, text, cls) {
  if (!url || url === "#") return h("span", { class: cls }, text);
  return h("a", { href: url, target: "_blank", rel: "noopener noreferrer", class: cls }, text);
}

// A job's title opens the company's own posting (the source of truth) whenever jobwatch knows it: the job's `url` is that
// posting, and only a job with no company posting yet keeps its LinkedIn, Indeed or other aggregator link there. These say
// which site a link goes to (for the tooltip) and offer the other one (`alert_url`: the page the job came in by).
const JOB_SITES = [[/(^|\.)linkedin\.com$/i, "LinkedIn"], [/(^|\.)indeed\.com$/i, "Indeed"], [/(^|\.)builtin(sf)?\.com$/i, "Built In"],
  [/(^|\.)theladders\.com$/i, "The Ladders"], [/(^|\.)jobright\.ai$/i, "Jobright"],
  [/(^|\.)(ziprecruiter|glassdoor|simplyhired|wellfound|monster|dice|jooble|adzuna|careerbuilder|lensa)\.com$/i, null]];
function jobSite(url) {
  let host;
  try { host = new URL(url).hostname.toLowerCase(); } catch { return ""; }
  const hit = JOB_SITES.find(([re]) => re.test(host));
  return hit ? hit[1] || host.replace(/^www\./, "").split(".")[0].replace(/^./, c => c.toUpperCase()) : "";
}
// Where a link opens, said plainly when it is an aggregator's or an alert source's (jobSite): "Opens on Jobright, from an
// alert email; the company's own page isn't linked yet". "" for the company's own board or careers host.
function aggregatorTip(job, url) {
  const site = jobSite(url);
  if (!site) return "";
  return `Opens on ${site}${/-alert$/.test(job.via || "") ? ", from an alert email" : ""}; the company's own page isn't linked yet`;
}
// "Opens the posting on the company's board" or "Opens on LinkedIn, ...": the title link's tooltip.
function titleLinkTip(job) {
  return aggregatorTip(job, job.url) || "Opens the posting on the company's board";
}
// The job's title as a link, its tooltip the full title and where the link goes.
function jobTitleLink(job, cls, text) {
  // No posting of its own (a job a list or alert only referenced): the page it was listed on, so the title always opens something
  if (!job.url && job.alert_url) {
    const b = link(job.alert_url, text || job.title, cls);
    b.title = `${text || job.title}\nOpens the ${jobSite(job.alert_url) || "list"} page it was listed on (no company posting found yet)`;
    return b;
  }
  const a = link(job.url, text || job.title, cls);
  if (job.url) a.title = `${text || job.title}\n${titleLinkTip(job)}`;
  return a;
}
// The posting's title, small, when the person gave the job their own (`jobwatch mark KEY --title`, or Edit): beside
// the title shown, never before it. Null for every other job.
function postedAs(job) {
  if (!job.posted_as) return null;
  return h("span", { class: "posted-as", title: `The title shown is yours. The posting calls this job: ${job.posted_as}` },
    icon("pencil", 11), h("span", {}, `posted as ${job.posted_as}`));
}
// A LinkedIn job search for a job, from its public title and company only (never its note, pay or people), to find the
// posting there: the hiring team and the people you know. By the posting's title, when yours is shown.
const linkedinJobSearch = job =>
  "https://www.linkedin.com/jobs/search/?keywords=" + encodeURIComponent(`${job.posted_as || job.title} ${job.company}`);
// The job's second link, a small plain text link at the end of its meta line (and beside the posting link where there is
// no meta line): the LinkedIn (or Indeed...) page it came in by, tooltip "Also posted on LinkedIn"; for a job with no such
// page (one read from a company's board), a LinkedIn search for it. Null for a job whose own link is LinkedIn already.
function altLink(job, cls = "altlink") {
  const site = job.alert_url && job.alert_url !== job.url && jobSite(job.alert_url);
  if (site) return h("a", { class: cls, href: job.alert_url, target: "_blank", rel: "noopener noreferrer",
    title: `Also posted on ${site}` }, `${site} ↗`);
  if (!job.title || !job.company || jobSite(job.url) === "LinkedIn") return null;
  return h("a", { class: cls, href: linkedinJobSearch(job), target: "_blank", rel: "noopener noreferrer",
    title: "Search LinkedIn for this job: hiring team, people you know" }, "LinkedIn ↗");
}

const ICONS = {
  eye: "M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  eyeoff: "M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24M1 1l22 22",
  refresh: "M21 12a9 9 0 1 1-2.64-6.36L21 8M21 3v5h-5",
  calendar: "M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z",
  users: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  info: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16v-4M12 8h.01",
  bookmark: "M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z",
  external: "M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6M15 3h6v6M10 14 21 3",
  gauge: "M12 14l4-4M3.34 19a10 10 0 1 1 17.32 0",
  chevron: "M9 18l6-6-6-6",
  filter: "M22 3H2l8 9.46V19l4 2v-8.54z",
  pencil: "M12 20h9M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z",
  check: "M20 6 9 17l-5-5",
  circle: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z",  // an empty box to tick: an action not done yet
  question: "M9.1 8.5a3 3 0 0 1 5.8 1c0 2-2.9 2.6-2.9 4.5M12 19h.01",
  arrow: "M5 12h14M13 5l7 7-7 7",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  inbox: "M22 12h-6l-2 3h-4l-2-3H2M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z",
  sparkle: "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 15v5M16.5 17.5h5M5 3v4M3 5h4",
  shrink: "M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7",
  corner: "M7 7l10 10M17 8v9H8M3 21h18V3",
  lock: "M6 11h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1zM8 11V7a4 4 0 0 1 8 0v4",
  cloud: "M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9z",
  send: "M12 19V5M5 12l7-7 7 7",
  stop: "M7 7h10v10H7z",
  x: "M18 6 6 18M6 6l12 12",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.35-4.35",
  clip: "M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48",
  file: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  download: "M12 3v12M7 10l5 5 5-5M5 21h14",
  dollar: "M12 1v22M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6",
  bulb: "M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.74V16h8v-1.26A7 7 0 0 0 12 2z",
  target: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 18a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  zap: "M13 2 3 14h9l-1 8 10-12h-9z",
  alert: "M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0zM12 9v4M12 17h.01",
  pause: "M10 4H6v16h4zM18 4h-4v16h4z",
  hand: "M18 11V6a2 2 0 0 0-4 0M14 10V4a2 2 0 0 0-4 0v2M10 10.5V6a2 2 0 0 0-4 0v8M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6-3.6a2 2 0 0 1 2.83-2.82L7 15",
  bell: "M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9M13.73 21a2 2 0 0 1-3.46 0",
  mic: "M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3zM19 10v2a7 7 0 0 1-14 0v-2M12 19v4M8 23h8",
  volume: "M11 5 6 9H2v6h4l5 4zM19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07",
  mute: "M11 5 6 9H2v6h4l5 4zM23 9l-6 6M17 9l6 6",
  play: "M6 4l14 8-14 8z",
  video: "M23 7l-7 5 7 5V7zM3 5h11a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z",
  phone: "M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z",
  // the Comps table's row labels
  pin: "M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0zM12 13a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  datecheck: "M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM9 16l2 2 4-4",
  flag: "M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1zM4 22v-7",
  banknote: "M2 6h20v12H2zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 12h.01M18 12h.01",
  gift: "M20 12v10H4V12M2 7h20v5H2zM12 22V7M12 7H7.5a2.5 2.5 0 0 1 0-5C11 2 12 7 12 7zM12 7h4.5a2.5 2.5 0 0 0 0-5C13 2 12 7 12 7z",
  pie: "M21.21 15.89A10 10 0 1 1 8 2.83M22 12A10 10 0 0 0 12 2v10z",
  badge: "M22 11.08V12a10 10 0 1 1-5.93-9.14M22 4 12 14.01l-3-3",
  chat: "M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z",
  award: "M12 15a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM8.21 13.89 7 23l5-3 5 3-1.21-9.12",
  star: "M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01z",
  note: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M16 13H8M16 17H8M10 9H8",
  briefcase: "M20 7H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2zM16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16",
  building: "M3 21h18M5 21V7l8-4v18M19 21V11l-6-4M9 9v.01M9 12v.01M9 15v.01M9 18v.01",
  layers: "M12 2 2 7l10 5 10-5zM2 17l10 5 10-5M2 12l10 5 10-5",
  trendup: "M23 6l-9.5 9.5-5-5L1 18M17 6h6v6",
  trenddown: "M23 18l-9.5-9.5-5 5L1 6M17 18h6v-6",
  link: "M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71",
  linkedin: "M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6zM2 9h4v12H2zM4 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  plane: "M22 2 11 13M22 2l-7 20-4-9-9-4z",
  // the tab bar's
  sun: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42",
  pulse: "M22 12h-4l-3 9L9 3l-3 9H2",
  sliders: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6",
  // Coaching's: the Profile section, and GitHub (code)
  user: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  code: "M16 18l6-6-6-6M8 6l-6 6 6 6",
};
function icon(name, size = 15) {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor",
    "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", class: "ico", "aria-hidden": "true" })) svg.setAttribute(k, v);
  const path = document.createElementNS(ns, "path"); path.setAttribute("d", ICONS[name]); svg.append(path);
  return svg;
}
// The Close button of every dialog: one look (.btn-close), an X and the word, or the X alone in a small dialog. Esc closes
// the dialog as well (the keydown handler near closeDetails), which the tooltip says.
function closeButton(onclick, iconOnly = false) {
  return h("button", { class: "btn btn-close" + (iconOnly ? " icon-only" : ""), type: "button", title: "Close (Esc)",
    ...(iconOnly ? { "aria-label": "Close" } : {}), onclick }, icon("x", 15), iconOnly ? null : "Close");
}

// A company's logo from its own site once jobwatch has found it (see logos.py), else its initials on a color
// picked from its name: the same company always looks the same.
// With toCompany set the logo is a button to the Company tab, as the company's name is a link there: use it only on
// a card whose name is not already a link or inside one (a dialog's head, the Company tab's own, Referrals' cards).
function monogram(name, toCompany = false) {
  const words = (name || "?").replace(/[^A-Za-z0-9 ]+/g, " ").trim().split(/\s+/).filter(Boolean);
  const letters = (words.length > 1 ? words[0][0] + words[1][0] : (words[0] || "?").slice(0, 2)).toUpperCase();
  let hash = 7;
  for (const c of (name || "").toLowerCase()) hash = (hash * 31 + c.charCodeAt(0)) >>> 0;
  const el = toCompany && name
    ? h("button", { class: "mono mono-link", type: "button", style: `--h:${hash % 360}`, title: `See everything at ${name}`,
        "aria-label": `See everything at ${name}`, onclick: e => { e.stopPropagation(); openCompany(name); } }, letters)
    : h("div", { class: "mono", style: `--h:${hash % 360}`, "aria-hidden": "true" }, letters);
  if (name) {
    const img = h("img", { src: `/logo/${TOKEN}/${encodeURIComponent(name)}`, alt: "", loading: "lazy", decoding: "async",
      onload: () => el.classList.add("logo"), onerror: () => img.remove() });
    el.append(img);
  }
  return el;
}

function pagehead(title, sub, ...right) {
  return h("div", { class: "pagehead" }, h("div", {}, h("h1", {}, title), sub ? h("p", { class: "sub" }, sub) : null), right);
}
// The home page's headline: a mono eyebrow, then the title with its key phrase in the gradient.
function heroHead(eyebrow, before, phrase, sub) {
  return h("div", { class: "pagehead" }, h("div", {}, h("span", { class: "mono-cap eyebrow" }, eyebrow),
    h("h1", { class: "hero-title" }, before, h("span", { class: "grad-text" }, phrase)), sub ? h("p", { class: "sub" }, sub) : null));
}
// Big numbers across the top: [value, label, class].
function hero(tiles) {
  return h("div", { class: "hero" }, tiles.map(([n, label, cls, tip]) =>
    h("div", { class: "stat " + (cls || ""), title: tip || null }, (() => { const el = h("div", { class: "num" }, "0"); countUp(el, n); return el; })(),
      h("div", { class: "lbl" }, label))));
}
function section(title, n, cls) {
  return h("div", { class: "section " + (cls || "") }, h("h3", {}, title), h("span", { class: "n" }, n));
}
function emptyState(text, extra) { return h("div", { class: "empty" }, icon("inbox", 30), text, extra); }

