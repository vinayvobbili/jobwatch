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
  [/(^|\.)theladders\.com$/i, "The Ladders"], [/(^|\.)(ziprecruiter|glassdoor|simplyhired|wellfound|monster|dice|jooble|adzuna|careerbuilder|lensa)\.com$/i, null]];
function jobSite(url) {
  let host;
  try { host = new URL(url).hostname.toLowerCase(); } catch { return ""; }
  const hit = JOB_SITES.find(([re]) => re.test(host));
  return hit ? hit[1] || host.replace(/^www\./, "").split(".")[0].replace(/^./, c => c.toUpperCase()) : "";
}
// "Opens the posting on the company's board" or "Opens the LinkedIn posting": the title link's tooltip.
function titleLinkTip(job) {
  const site = jobSite(job.url);
  return site ? `Opens the ${site} posting (jobwatch hasn't found this job on the company's own board)`
    : "Opens the posting on the company's board";
}
// The job's title as a link, its tooltip the full title and where the link goes.
function jobTitleLink(job, cls, text) {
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
  // the tab bar's
  sun: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42",
  pulse: "M22 12h-4l-3 9L9 3l-3 9H2",
  sliders: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6",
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

// Pip, the page's own mascot (original art, drawn here): a round little bird with a tuft. One component, many moods, each
// a drawing in PIP_MOODS. Over a tray, for empty states: "waiting" (peeks over an empty one), "ready" (it has cards in
// it), "celebrating" (wings up over a tick, confetti) and "curious" (tilts its head, a "?" over it). "reading" is over an
// open book, "peeking" is head and wings over a ledge (the loading panel's top edge). Standing, with a prop, for the tab
// headers: "excited" (microphone), "focused" (note cards), "relaxed" (a warm mug), "eager" (a paper plane), "hopeful"
// (a potted sprout), "cheering" (pom-poms), "detective" (hat and magnifying glass), "counting" (coins), "waving",
// "studying" (cap and book), "busy" (gears), "dozing" (nightcap), "tinkering" (goggles and wrench) and "worried" (an
// error). And a family that plays with a prop ("watering" to "floating"), taking turns with those at their moments
// (PIP_STAND_INS, pipVary); `python scripts/pip_gallery.py` draws them all on one page. The colours are the theme's (--accent for the body, --accent-2 for the cheeks, --good for what grows), so Pip
// is right in light and dark; every movement stops under prefers-reduced-motion (the .mascot CSS). Empty states take Pip
// with livelyEmpty(), each tab's header with pipHead(), the loading panel in waitScreen(), the welcome card with
// welcomeCard(). Settings can hide the lot (display.mascot). Everywhere on the page Pip is clickable (pipButton()).
const PIP_TRAY = inside => `<path class="m-tray" d="M28 100 H132 L124 140 Q123 145 118 145 H42 Q37 145 36 140 Z"/>
  <path class="m-rim" d="M24 99 Q24 95 28 95 H132 Q136 95 136 99 Q136 104 132 104 H28 Q24 104 24 99Z"/>${inside}`;
const PIP_EMPTY_TRAY = `<path class="m-slot" d="M50 118 H110 M58 129 H102"/>`;
const PIP_WINGS_DOWN = `<ellipse class="m-wing" cx="43" cy="97" rx="11" ry="7" transform="rotate(-12 43 97)"/>
  <ellipse class="m-wing" cx="117" cy="97" rx="11" ry="7" transform="rotate(12 117 97)"/>`;
const PIP_FACE = (eyes, mouth) => `<ellipse class="m-cheek" cx="51" cy="82" rx="6" ry="4"/><ellipse class="m-cheek" cx="109" cy="82" rx="6" ry="4"/>${eyes}${mouth}`;
const PIP_OPEN_EYES = (dx, dy, reading = false) => `<g class="m-eyes"><circle class="m-eye" cx="65" cy="66" r="11"/><circle class="m-eye" cx="95" cy="66" r="11"/>
  <g${reading ? ` class="m-read"` : ""}><circle class="m-pupil" cx="${67 + dx}" cy="${68 + dy}" r="5.5"/><circle class="m-pupil" cx="${97 + dx}" cy="${68 + dy}" r="5.5"/>
  <circle class="m-glint" cx="${69 + dx}" cy="${66 + dy}" r="1.9"/><circle class="m-glint" cx="${99 + dx}" cy="${66 + dy}" r="1.9"/></g></g>`;
const PIP_SMILE = `<path class="m-mouth" d="M73 85 Q80 92 87 85"/>`;
const PIP_BODY = `<path class="m-tuft" d="M72 34 Q68 19 76 22 M84 33 Q88 16 97 21"/><ellipse class="m-body" cx="80" cy="78" rx="44" ry="46"/>
  <ellipse class="m-sheen" cx="62" cy="48" rx="16" ry="8" transform="rotate(-28 62 48)"/>`;
const PIP_SHADOW = `<ellipse class="m-shadow" cx="80" cy="147" rx="54" ry="3.5"/>`;
// The standing pose of the tab headers: feet on the ground, the body 14 units down from the tray poses'. `body` is drawn
// with it (its coordinates: the face, wings, a hat), `props` over it in the drawing's own, `back` behind and still.
const PIP_STAND = (body, props = "", back = "") => `${PIP_SHADOW}${back}<path class="m-feet" d="M66 134 V145 M58 146 H72 M94 134 V145 M88 146 H102"/>
  <g class="m-bob"><g transform="translate(0 14)">${PIP_BODY}${body}</g>${props}</g>`;
const PIP_WING = (x, y, turn, cls = "") => `<ellipse class="m-wing${cls}" cx="${x}" cy="${y}" rx="8" ry="14" transform="rotate(${turn} ${x} ${y})"/>`;
const PIP_LEFT = PIP_WING(39, 91, 18), PIP_RIGHT = PIP_WING(121, 91, -18);  // wings at its sides
const PIP_HAPPY_EYES = `<path class="m-happy" d="M55 68 Q65 58 75 68 M85 68 Q95 58 105 68"/>`;
const PIP_SHUT_EYES = `<path class="m-happy" d="M56 65 Q65 73 74 65 M86 65 Q95 73 104 65"/>`;
const PIP_GRIN = `<path class="m-mouth-open" d="M70 82 Q80 100 90 82 Z"/>`;
const PIP_SPARK = (x, y, r = 6) => `<path class="m-spark" d="M${x} ${y - r} Q${x} ${y} ${x + r} ${y} Q${x} ${y} ${x} ${y + r} Q${x} ${y} ${x - r} ${y} Q${x} ${y} ${x} ${y - r}Z"/>`;
const PIP_COIN = (x, y) => `<ellipse class="m-gold" cx="${x}" cy="${y}" rx="13" ry="5"/>`;
const PIP_GEAR = (x, y, r, cls = "m-steel") => {
  const points = Array.from({ length: 32 }, (_, i) => {
    const a = i / 32 * 2 * Math.PI, d = i % 4 < 2 ? r : r * .74;
    return `${(x + d * Math.cos(a)).toFixed(1)} ${(y + d * Math.sin(a)).toFixed(1)}`;
  });
  return `<g class="m-spin"><path class="${cls}" d="M${points.join(" L")}Z"/><circle class="m-prop" cx="${x}" cy="${y}" r="${(r * .3).toFixed(1)}"/></g>`;
};
// For the poses with a prop Pip plays with (PIP_STAND_INS): a drop with its tip at x, y; a heart with its point at x, y
// (in a group of its own, so whatever moves it keeps it in place); a juggled ball, drawn where it rests when nothing
// may move (`still`: the offset along its throw) and thrown from the left wing at x, y when it may.
const PIP_DROP = (x, y, s = 1) => `<path class="m-drop" d="M${x} ${y} Q${x + 3.5 * s} ${y + 6 * s} ${x} ${y + 8 * s} Q${x - 3.5 * s} ${y + 6 * s} ${x} ${y}Z"/>`;
const PIP_HEART = (x, y, s = 1, play = "") => `<g transform="translate(${x} ${y}) scale(${s})"><path class="m-heart${play ? ` m-hide m-play" style="--play:${play}` : ""}"
  d="M0 0 C-10 -8 -11 -18 -4 -20 Q0 -21 1 -15 Q3 -21 8 -19 C15 -15 9 -6 0 0Z"/></g>`;
const PIP_BALL = (x, y, i, [sx, sy]) => `<g class="m-jx" transform="translate(${sx} 0)" style="animation-delay:${-i * 1.6}s">
  <g class="m-jy" transform="translate(0 ${sy})" style="animation-delay:${-i * 1.6}s"><circle class="m-ball c${i + 1}" cx="${x}" cy="${y}" r="6.5"/></g></g>`;
// A part a click plays (pipClick's "play" act): class="m-play" and its one-shot in --play (the .mascot[data-play] rule);
// with m-hide it is seen only then.
const PIP_PLAY = (play, hide = false) => `class="${hide ? "m-hide " : ""}m-play" style="--play:${play}"`;
const PIP_MOODS = {
  excited: { label: "Pip, the mascot, excited, with a microphone", art: PIP_STAND(
    `${PIP_WING(34, 70, -40)}${PIP_FACE(PIP_OPEN_EYES(1, -1), PIP_GRIN)}`,
    `<rect class="m-hat" x="108" y="100" width="9" height="28" rx="4" transform="rotate(22 112 114)"/><circle class="m-steel" cx="119" cy="95" r="12"/>
     <path class="m-spine" d="M110 91 H128 M109 97 H129 M116 84 V106 M123 84 V106"/>${PIP_WING(108, 127, 60)}
     <g class="m-conf">${PIP_SPARK(28, 38, 8)}${PIP_SPARK(135, 52, 7)}${PIP_SPARK(24, 108, 5)}</g>`) },
  focused: { label: "Pip, the mascot, focused, going over its note cards", art: PIP_STAND(
    `${PIP_FACE(`${PIP_OPEN_EYES(0, 3, true)}<path class="m-brow" d="M57 51 L72 53 M103 51 L88 53"/>`, `<path class="m-mouth" d="M74 85 Q80 90 86 85"/>`)}`,
    `<rect class="m-prop" x="56" y="107" width="46" height="31" rx="4" transform="rotate(-9 79 122)"/><rect class="m-prop" x="57" y="108" width="47" height="32" rx="4"/>
     <path class="m-mark" d="M64 117 H90"/><path class="m-slot" d="M64 126 H97 M64 133 H88"/>${PIP_WING(55, 124, -52)}${PIP_WING(107, 124, 52)}`) },
  relaxed: { label: "Pip, the mascot, relaxed, with a warm mug", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_SHUT_EYES, `<path class="m-mouth" d="M72 84 Q80 92 88 84"/>`)}`,
    `<path class="m-prop" d="M128 113 Q142 113 140 122 Q138 130 127 129" style="fill:none;stroke-width:3.5"/><rect class="m-warm" x="97" y="105" width="32" height="31" rx="7"/>
     <path class="m-steam" d="M106 99 Q100 92 106 86 Q111 80 106 74 M119 99 Q113 92 119 86"/>${PIP_WING(100, 125, 62)}`) },
  eager: { label: "Pip, the mascot, eager, sending off a paper plane", art: PIP_STAND(
    `${PIP_LEFT}${PIP_WING(122, 66, 42)}${PIP_FACE(PIP_OPEN_EYES(3, -3), PIP_GRIN)}`,
    `<g class="m-float"><path class="m-prop" d="M101 39 L142 20 L127 56 L119 45 Z"/><path class="m-mark" d="M119 45 L142 20"/></g>
     <path class="m-trail" d="M98 24 Q82 18 66 22 M106 56 Q112 62 108 70"/>`) },
  hopeful: { label: "Pip, the mascot, hopeful, minding a little sprout", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_OPEN_EYES(1, -3), PIP_SMILE)}`,
    `<path class="m-stalk" d="M119 117 Q118 104 121 95"/><path class="m-leaf" d="M120 105 Q105 106 102 91 Q118 89 120 105Z"/><path class="m-leaf" d="M121 96 Q123 81 140 80 Q139 97 121 96Z"/>
     <path class="m-warm" d="M103 117 H136 L131 143 Q130 146 126 146 H113 Q109 146 108 143 Z"/><rect class="m-warm" x="100" y="114" width="39" height="8" rx="3"/>${PIP_WING(103, 130, 55)}
     <g class="m-conf">${PIP_SPARK(130, 40, 7)}${PIP_SPARK(28, 52, 5)}</g>`) },
  cheering: { label: "Pip, the mascot, cheering with pom-poms", art: PIP_STAND(
    `${PIP_WING(36, 66, -48)}${PIP_WING(124, 66, 48)}${PIP_FACE(PIP_HAPPY_EYES, PIP_GRIN)}`,
    `${[[29, 62, "m-warm"], [131, 62, "m-gold"]].map(([x, y, c]) => `<g class="m-float">${[[0, 0], [-8, -5], [8, -5], [-7, 6], [7, 6], [0, -10], [0, 10]]
       .map(([dx, dy]) => `<circle class="${c}" cx="${x + dx}" cy="${y + dy}" r="6"/>`).join("")}</g>`).join("")}
     <g class="m-conf"><rect class="c1" x="46" y="20" width="6" height="6" rx="2"/><circle class="c3" cx="108" cy="22" r="3.5"/><rect class="c4" x="134" y="96" width="6" height="6" rx="2" transform="rotate(25 137 99)"/>
       <circle class="c2" cx="24" cy="100" r="3.5"/><circle class="c1" cx="80" cy="17" r="3"/></g>`) },
  detective: { label: "Pip, the mascot, a detective with a magnifying glass", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(`${PIP_OPEN_EYES(2, 1)}<circle class="m-eye" cx="97" cy="66" r="14"/><circle class="m-pupil" cx="99" cy="68" r="8"/><circle class="m-glint" cx="102" cy="65" r="2.6"/>`,
      `<path class="m-mouth" d="M70 88 Q77 93 86 87"/>`)}
     <path class="m-hat" d="M44 47 Q48 17 80 17 Q112 17 116 47 Q80 37 44 47Z"/><path class="m-hat" d="M44 47 Q31 49 29 58 Q42 57 52 50 Z M116 47 Q129 49 131 58 Q118 57 108 50 Z"/>
     <path class="m-spine" d="M80 18 V40 M60 22 Q56 32 57 43 M100 22 Q104 32 103 43"/><circle class="m-warm" cx="80" cy="17" r="3.5"/>`,
    `<path class="m-rod" d="M110 94 L134 126"/><circle class="m-glass" cx="97" cy="80" r="18"/>${PIP_WING(125, 124, -38)}`) },
  counting: { label: "Pip, the mascot, counting stacks of coins", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(2, 3), `<path class="m-mouth" d="M73 85 Q80 93 87 85"/>`)}`,
    `${[142, 135, 128].map(y => PIP_COIN(34, y)).join("")}${[142, 135, 128, 121, 114].map(y => PIP_COIN(125, y)).join("")}
     ${PIP_WING(47, 113, -38)}${PIP_WING(109, 108, 62)}<g class="m-float"><circle class="m-gold" cx="125" cy="92" r="11"/><path class="m-spine" d="M125 86 V98"/></g>
     <g class="m-conf">${PIP_SPARK(135, 52, 6)}${PIP_SPARK(24, 96, 5)}</g>`) },
  waving: { label: "Pip, the mascot, waving hello", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_OPEN_EYES(0, 0), PIP_GRIN)}`,
    `<g class="m-wave"><ellipse class="m-wing" cx="128" cy="67" rx="9.5" ry="23" transform="rotate(32 128 67)"/></g>
     <path class="m-trail" d="M132 34 Q142 42 142 54 M122 26 Q128 28 132 31"/>
     <g class="m-float"><path class="m-heart" d="M30 48 C20 40 19 30 26 28 Q30 27 31 33 Q33 27 38 29 C45 33 39 42 30 48Z"/></g>`) },
  talking: { label: "Pip, the mascot, reading you the brief", art: PIP_STAND(
    `${PIP_LEFT}${PIP_RIGHT}${PIP_FACE(PIP_OPEN_EYES(0, 0), `<g class="m-talk"><ellipse class="m-mouth-open" cx="80" cy="88" rx="7.5" ry="6.5"/></g>`)}`,
    `<g class="m-waves"><path class="m-trail" d="M127 76 Q134 86 127 96"/><path class="m-trail" d="M137 68 Q149 86 137 104"/></g>`) },
  studying: { label: "Pip, the mascot, studying in a graduation cap", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(0, 3, true), PIP_SMILE)}
     <path class="m-hat" d="M56 35 Q80 27 104 35 L104 45 Q80 38 56 45Z"/><path class="m-hat" d="M36 31 L80 16 L124 31 L80 46Z"/>
     <path class="m-stalk" d="M80 30 L117 35 V50"/><circle class="m-gold" cx="117" cy="53" r="4.5"/>`,
    `<path class="m-tray" d="M44 112 Q62 105 80 114 Q98 105 116 112 V139 Q98 133 80 143 Q62 133 44 139 Z"/>
     <path class="m-slot" d="M53 119 Q63 117 72 121 M53 129 Q63 127 72 131 M88 121 Q97 117 107 119 M88 131 Q97 127 107 129"/><path class="m-spine" d="M80 114 V143"/>
     ${PIP_WING(45, 123, -34)}${PIP_WING(115, 123, 34)}`) },
  busy: { label: "Pip, the mascot, busy at work among turning gears", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(`${PIP_OPEN_EYES(3, 1)}<path class="m-brow" d="M56 52 L73 53 M104 52 L87 53"/>`, `<path class="m-mouth" d="M73 87 Q80 84 87 87"/>`)}`,
    `${PIP_GEAR(121, 117, 21)}${PIP_GEAR(135, 87, 10, "m-gold")}${PIP_WING(103, 112, 70)}<path class="m-trail" d="M26 52 H16 M30 66 H18 M26 80 H20"/>`) },
  dozing: { label: "Pip, the mascot, dozing in a nightcap", art: PIP_STAND(
    `${PIP_WING(41, 95, 10)}${PIP_WING(119, 95, -10)}${PIP_FACE(PIP_SHUT_EYES, `<ellipse class="m-mouth-open" cx="80" cy="88" rx="3.5" ry="4"/>`)}
     <path class="m-hat" d="M46 46 Q56 14 86 19 Q112 22 126 54 Q112 42 114 49 Q82 33 46 46Z"/><path class="m-prop" d="M45 44 Q80 30 115 47 L112 55 Q80 40 48 52Z"/>
     <circle class="m-prop" cx="128" cy="59" r="7"/>`,
    `<path class="m-zzz" d="M18 34 H26 L18 43 H26"/><path class="m-zzz" d="M27 17 H39 L27 30 H39"/>`) },
  tinkering: { label: "Pip, the mascot, tinkering with a wrench", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_OPEN_EYES(2, 2), `<path class="m-mouth" d="M72 86 Q80 93 88 85"/><path class="m-mouth" d="M84 90 Q87 95 89 87"/>`)}
     <path class="m-brow" d="M38 52 Q80 34 122 52" opacity=".55"/><circle class="m-glass" cx="65" cy="43" r="9.5"/><circle class="m-glass" cx="95" cy="43" r="9.5"/>`,
    `<g transform="rotate(32 121 104)"><path class="m-steel" d="M117 92 Q106 88 107 76 Q108 70 113 67 V79 H129 V67 Q135 70 135 77 Q135 89 125 92 V132 Q121 137 117 132 Z"/></g>
     ${PIP_WING(112, 115, 62)}${PIP_GEAR(28, 128, 12, "m-gold")}`) },
  worried: { label: "Pip, the mascot, worried", art: PIP_STAND(
    `${PIP_FACE(`${PIP_OPEN_EYES(0, 2)}<path class="m-brow" d="M55 54 L72 47 M105 54 L88 47"/>`, `<path class="m-mouth" d="M70 89 Q74 83 78 88 Q82 93 86 87 Q88 85 90 87"/>`)}`,
    `${PIP_WING(56, 112, -62)}${PIP_WING(104, 112, 62)}<g class="m-float"><path class="m-drop" d="M128 38 Q139 54 133 60 Q128 65 123 60 Q117 54 128 38Z"/></g>`) },
  waiting: { label: "Pip, the mascot, peeking over an empty tray", art: `${PIP_SHADOW}
    <g class="m-bob">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(0, 1), PIP_SMILE)}</g>
    ${PIP_TRAY(PIP_EMPTY_TRAY)}${PIP_WINGS_DOWN}` },
  ready: { label: "Pip, the mascot, minding a tray with letters in it", art: `${PIP_SHADOW}
    <g transform="rotate(-20 38 82)"><rect class="m-sheet" x="22" y="58" width="32" height="46" rx="4"/><path class="m-mark" d="M28 67 H38 M28 75 H35"/></g>
    <g transform="rotate(20 122 82)"><rect class="m-sheet" x="106" y="58" width="32" height="46" rx="4"/><path class="m-mark" d="M122 67 H132 M125 75 H132"/></g>
    <g class="m-bob">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(0, 1), `<path class="m-mouth-open" d="M72 83 Q80 96 88 83 Z"/>`)}</g>
    ${PIP_TRAY(`<path class="m-star" d="M80 111 L83.5 118 L91 119 L85.5 124.5 L87 132 L80 128.5 L73 132 L74.5 124.5 L69 119 L76.5 118 Z"/>`)}${PIP_WINGS_DOWN}` },
  reading: { label: "Pip, the mascot, reading", art: `${PIP_SHADOW}
    <g class="m-bob">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(0, 3, true), PIP_SMILE)}</g>
    <path class="m-tray" d="M30 104 Q56 95 80 107 Q104 95 130 104 V141 Q104 133 80 145 Q56 133 30 141 Z"/>
    <path class="m-slot" d="M42 114 Q56 110 70 117 M42 126 Q56 122 70 129 M90 117 Q104 110 118 114 M90 129 Q104 122 118 126"/>
    <path class="m-spine" d="M80 107 V145"/>
    <ellipse class="m-wing" cx="32" cy="116" rx="10" ry="7" transform="rotate(-24 32 116)"/><ellipse class="m-wing" cx="128" cy="116" rx="10" ry="7" transform="rotate(24 128 116)"/>` },
  // the loading panel's: its bottom is a ledge (the panel's top edge, 8 units above the drawing's own), the body behind
  // it cut off by the nested svg, the wings over it
  peeking: { label: "Pip, the mascot, peeking over the edge and reading along", box: "24 10 112 98", art: `
    <svg x="0" y="0" width="160" height="100" viewBox="0 0 160 100"><g class="m-bob">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(0, 3, true), PIP_SMILE)}</g></svg>
    <ellipse class="m-wing" cx="52" cy="100" rx="12" ry="7"/><ellipse class="m-wing" cx="108" cy="100" rx="12" ry="7"/>` },
  celebrating: { label: "Pip, the mascot, cheering with both wings up", art: `${PIP_SHADOW}
    <g class="m-conf"><rect class="c1" x="20" y="24" width="7" height="7" rx="2"/><circle class="c2" cx="138" cy="30" r="4"/>
      <rect class="c3" x="128" y="62" width="6" height="6" rx="2" transform="rotate(25 131 65)"/><circle class="c4" cx="26" cy="64" r="3.5"/>
      <rect class="c2" x="104" y="10" width="6" height="6" rx="2" transform="rotate(-20 107 13)"/><circle class="c1" cx="50" cy="8" r="3"/></g>
    <g class="m-bob"><g transform="translate(0 -14)">${PIP_BODY}
      <ellipse class="m-wing" cx="33" cy="66" rx="12" ry="7.5" transform="rotate(-48 33 66)"/><ellipse class="m-wing" cx="127" cy="66" rx="12" ry="7.5" transform="rotate(48 127 66)"/>
      ${PIP_FACE(`<path class="m-happy" d="M55 67 Q65 57 75 67 M85 67 Q95 57 105 67"/>`, `<path class="m-mouth-open" d="M70 80 Q80 98 90 80 Z"/>`)}</g></g>
    ${PIP_TRAY(`<circle class="m-tick-bg" cx="80" cy="123" r="11"/><path class="m-tick" d="M74 123 L78.5 127.5 L87 118"/>`)}` },
  curious: { label: "Pip, the mascot, tilting its head, curious", art: `${PIP_SHADOW}
    <g class="m-bob"><g transform="rotate(-6 80 120)">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(2, -2), `<ellipse class="m-mouth-open" cx="80" cy="88" rx="4" ry="5"/>`)}</g>
      <g class="m-bubble"><circle cx="131" cy="30" r="15"/><path d="M118 40 L113 49 L127 43Z"/><text x="131" y="37" text-anchor="middle">?</text></g></g>
    ${PIP_TRAY(PIP_EMPTY_TRAY)}${PIP_WINGS_DOWN}` },
  // Pip with a prop it plays with: each moves in a small calm loop, and a click plays its own one-shot (`lines` are
  // what it says then, `bits` what it throws). Shown in turn with the pose of a moment (PIP_STAND_INS).
  watering: { label: "Pip, the mascot, watering its potted sprout, which grows a new leaf", art: PIP_STAND(
    `${PIP_RIGHT}${PIP_FACE(PIP_OPEN_EYES(-3, 3), PIP_SMILE)}`,
    `<path class="m-stalk" d="M32 124 Q31 116 33 109"/><path class="m-leaf" d="M32 118 Q21 119 19 109 Q30 108 32 118Z"/>
     <path class="m-leaf m-grow m-play" style="--play:mascot-sprout 1.6s ease-in-out;transform-origin:33px 110px" d="M33 110 Q35 100 46 99 Q45 110 33 110Z"/>
     <path class="m-warm" d="M19 128 H47 L43 145 Q42 148 39 148 H27 Q24 148 23 145 Z"/><rect class="m-warm" x="17" y="123" width="32" height="7" rx="3"/>
     <g class="m-pour" style="transform-origin:62px 108px"><path class="m-steel" d="M54 101 L39 90 L36 94 L52 108 Z"/>
       <ellipse class="m-steel" cx="37" cy="92" rx="3" ry="5.5" transform="rotate(55 37 92)"/>
       <path class="m-steel" d="M50 96 H72 L70 114 Q69 117 66 117 H56 Q53 117 52 114 Z"/><path class="m-handle" d="M71 99 Q81 104 70 112"/>
       <g class="m-drops">${PIP_DROP(35, 97, .8)}${PIP_DROP(30, 99, .7)}${PIP_DROP(39, 100, .7)}</g></g>
     ${PIP_WING(67, 113, -50)}<g ${PIP_PLAY("mascot-pop 1.6s ease-out", true)}>${PIP_SPARK(48, 96, 6)}${PIP_SPARK(20, 102, 4)}</g>`),
    lines: ["Look, a brand new leaf! Growth takes time.", "A little care each day. That's the trick!"] },
  sipping: { label: "Pip, the mascot, sipping a warm drink", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_SHUT_EYES, `<path class="m-mouth" d="M74 85 Q79 89 84 85"/>`)}`,
    `<g class="m-sip m-play" style="--play:mascot-gulp 1.6s ease-in-out;transform-origin:112px 120px">
       <path class="m-steam" d="M106 88 Q101 81 106 75 Q110 69 106 63"/><path class="m-steam" d="M117 88 Q112 81 117 75"/>
       <path class="m-cup-handle" d="M122 100 Q133 100 132 108 Q131 116 121 115"/><rect class="m-warm" x="99" y="94" width="25" height="25" rx="6"/>
       <ellipse class="m-coffee" cx="111.5" cy="97.5" rx="9.5" ry="2.6"/>${PIP_WING(104, 118, 62)}</g>
     ${PIP_HEART(110, 70, .8, "mascot-rise 1.8s ease-out")}`),
    lines: ["Ahh. A warm sip, then the next step.", "Breaks count as progress too!"] },
  peering: { label: "Pip, the mascot, peering at a page through a magnifying glass", art: PIP_STAND(
    `${PIP_FACE(`${PIP_OPEN_EYES(0, 4, true)}<path class="m-brow" d="M57 50 Q65 45 72 49 M88 49 Q95 45 103 50"/>`, `<ellipse class="m-mouth-open" cx="80" cy="88" rx="3.5" ry="4"/>`)}`,
    `<g transform="rotate(-6 70 124)"><rect class="m-sheet" x="44" y="108" width="50" height="36" rx="4"/><path class="m-mark" d="M51 117 H74"/>
       <path class="m-slot" d="M51 126 H86 M51 134 H80"/></g>${PIP_WING(46, 128, -50)}
     <g class="m-sweep"><path class="m-rod" d="M91 131 L106 143"/><circle class="m-glass" cx="82" cy="122" r="13"/>
       <g ${PIP_PLAY("mascot-pop 1.6s ease-out", true)}>${PIP_SPARK(82, 122, 7)}</g>${PIP_WING(112, 140, 40)}</g>`),
    lines: ["Found it! A detail worth a closer look.", "Read it twice, apply once!"] },
  letter: { label: "Pip, the mascot, opening an envelope with a letter in it", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(0, 3), `<ellipse class="m-mouth-open" cx="80" cy="88" rx="4.5" ry="5"/>`)}`,
    `<rect class="m-prop" x="52" y="118" width="56" height="28" rx="4"/><path class="m-prop" d="M52 120 L80 104 L108 120 Z"/>
     <g class="m-letter m-play" style="--play:mascot-unseal 1.8s ease-in-out"><rect class="m-sheet" x="60" y="108" width="40" height="32" rx="3"/>
       <path class="m-slot" d="M66 127 H94 M66 134 H88"/>${PIP_HEART(80, 122, .42)}</g>
     <path class="m-prop" d="M52 120 L80 135 L108 120 V142 Q108 146 104 146 H56 Q52 146 52 142 Z"/><path class="m-spine" d="M53 145 L73 131 M107 145 L87 131"/>
     ${PIP_WING(53, 132, -52)}${PIP_WING(107, 132, 52)}${PIP_HEART(80, 100, .7, "mascot-rise 1.8s ease-out .3s")}`),
    lines: ["Ooh, a letter! Good news loves a ready reply.", "Something new came in. Let's read it!"] },
  launching: { label: "Pip, the mascot, flying a paper plane in a loop", art: PIP_STAND(
    `${PIP_RIGHT}${PIP_WING(36, 64, -40)}${PIP_FACE(PIP_OPEN_EYES(-3, -3), PIP_GRIN)}`,
    `<path class="m-trail" d="M62 34 Q50 52 34 54"/>
     <g class="m-loop m-play" style="--play:mascot-loopdeloop 1.5s ease-in-out"><path class="m-prop" d="M22 36 L60 22 L47 52 L41 42 Z"/><path class="m-mark" d="M41 42 L60 22"/></g>
     <g class="m-conf">${PIP_SPARK(128, 38, 6)}${PIP_SPARK(140, 72, 4)}</g>`),
    lines: ["Whoosh! Off it goes. Send yours too!", "A loop-de-loop for every one you send!"] },
  bookish: { label: "Pip, the mascot, in reading glasses, turning the pages of a book", art: PIP_STAND(
    `${PIP_FACE(`${PIP_OPEN_EYES(0, 3, true)}<circle class="m-specs" cx="65" cy="66" r="13"/><circle class="m-specs" cx="95" cy="66" r="13"/><path class="m-specs" d="M78 64 Q80 61 82 64"/>`, PIP_SMILE)}`,
    `<path class="m-tray" d="M42 112 Q61 104 80 113 Q99 104 118 112 V142 Q99 135 80 145 Q61 135 42 142 Z"/>
     <path class="m-sheet" d="M46 114 Q62 107 80 115 V141 Q62 134 46 139 Z"/><path class="m-sheet" d="M80 115 Q98 107 114 114 V139 Q98 134 80 141 Z"/>
     <path class="m-slot" d="M52 121 Q62 118 72 122 M52 130 Q62 127 72 131 M88 122 Q98 118 108 121 M88 131 Q98 127 108 130"/>
     <path class="m-sheet m-page m-play" style="--play:mascot-flip .6s ease-in-out 3" d="M80 115 Q98 107 114 114 V139 Q98 134 80 141 Z"/>
     <path class="m-ribbon" d="M98 140 V150 L101 147 L104 150 V139"/>${PIP_WING(44, 127, -34)}${PIP_WING(116, 127, 34)}`),
    lines: ["Page by page, chapter by chapter!", "Every page makes you a little sharper."] },
  stargazing: { label: "Pip, the mascot, looking at the stars through a telescope", art: PIP_STAND(
    `${PIP_FACE(`<path class="m-happy" d="M56 66 Q65 71 74 66"/><g class="m-eyes"><circle class="m-eye" cx="95" cy="66" r="11"/>
       <circle class="m-pupil" cx="92" cy="63" r="5.5"/><circle class="m-glint" cx="94" cy="61" r="1.9"/></g>`, PIP_SMILE)}`,
    `<g class="m-scope m-play" style="--play:mascot-twirl 1.2s ease-in-out;transform-origin:58px 84px">
       <path class="m-tube" d="M58 84 L31 55"/><path class="m-tube-end" d="M33 57 L24 47"/></g>${PIP_WING(52, 102, -30)}
     <g class="m-conf">${PIP_SPARK(20, 22, 6)}${PIP_SPARK(46, 18, 4)}${PIP_SPARK(130, 28, 5)}</g>
     <g class="m-float"><circle class="m-warm" cx="134" cy="58" r="6"/><ellipse class="m-ring" cx="134" cy="58" rx="11" ry="3.5" transform="rotate(-18 134 58)"/></g>
     <g ${PIP_PLAY("mascot-shoot 1.4s ease-out", true)}><path class="m-shoot" d="M142 18 L120 28"/>${PIP_SPARK(142, 18, 5)}</g>`,
    `<path class="m-leg" d="M42 68 L26 146 M42 68 L50 146 M42 68 L38 146"/>`),
    lines: ["Make a wish! I see a shooting star.", "Aim high. The right role is out there!"] },
  juggling: { label: "Pip, the mascot, juggling three balls", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(0, -4), `<path class="m-mouth" d="M73 85 Q80 92 87 85"/>`)}`,
    `${PIP_WING(30, 104, -62)}${PIP_WING(130, 104, 62)}${[[0, 0], [52, -64], [92, -30]].map((still, i) => PIP_BALL(28, 94, i, still)).join("")}
     <g ${PIP_PLAY("mascot-toss 1.6s ease-out", true)}><path class="m-star" d="M80 52 L83.5 59 L91 60 L85.5 65.5 L87 73 L80 69.5 L73 73 L74.5 65.5 L69 60 L76.5 59 Z"/></g>`),
    lines: ["Keeping it all in the air. You too!", "Whoops, a bonus star! Nice catch!"] },
  drizzle: { label: "Pip, the mascot, staying dry under an umbrella in a light drizzle", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_OPEN_EYES(-1, -2), PIP_SMILE)}`,
    `<g class="m-rain m-play" style="--play:mascot-hush 1.8s ease-in-out"><path d="M22 70 l-3 9"/><path d="M30 92 l-3 9"/><path d="M19 112 l-3 9"/>
       <path d="M141 64 l-3 9"/><path d="M136 88 l-3 9"/><path d="M142 110 l-3 9"/></g><ellipse class="m-puddle" cx="30" cy="146" rx="13" ry="2.5"/>
     <g class="m-sway m-play" style="--play:mascot-twirl 1.2s ease-in-out;transform-origin:118px 112px">
       <path class="m-handle" d="M92 28 L118 110 Q120 118 112 118"/>
       <g transform="rotate(-17 92 28)"><path class="m-canopy" d="M40 52 Q44 16 92 16 Q140 16 144 52 Q131 45 118 52 Q105 45 92 52 Q79 45 66 52 Q53 45 40 52Z"/>
         <path class="m-canopy-rib" d="M92 16 Q78 30 66 52 M92 16 V52 M92 16 Q106 30 118 52"/><circle class="m-gold" cx="92" cy="14" r="3"/></g></g>
     ${PIP_WING(116, 112, -30)}<g ${PIP_PLAY("mascot-pop 1.8s ease-out", true)}>${PIP_SPARK(24, 84, 7)}${PIP_SPARK(140, 96, 5)}</g>`),
    lines: ["A little rain never stopped us!", "Clouds pass. This one will too."] },
  trophy: { label: "Pip, the mascot, raising a trophy among confetti", art: PIP_STAND(
    `${PIP_LEFT}${PIP_WING(122, 66, 42)}${PIP_FACE(PIP_HAPPY_EYES, PIP_GRIN)}`,
    `<g class="m-float"><g ${PIP_PLAY("mascot-hoist 1.4s ease-in-out")}>
       <path class="m-gold-line" d="M108 26 Q98 26 100 34 Q102 40 110 39 M134 26 Q144 26 142 34 Q140 40 132 39"/>
       <path class="m-gold" d="M106 21 H136 Q136 42 121 46 Q106 42 106 21Z"/><rect class="m-gold" x="118" y="45" width="6" height="8"/>
       <rect class="m-gold" x="112" y="52" width="18" height="6" rx="2"/><path class="m-shine" d="M111 26 Q111 35 116 40"/></g></g>
     <g class="m-conf"><rect class="c1" x="24" y="30" width="6" height="6" rx="2"/><circle class="c3" cx="52" cy="20" r="3.5"/>
       <rect class="c2" x="88" y="14" width="6" height="6" rx="2" transform="rotate(25 91 17)"/><circle class="c4" cx="20" cy="70" r="3"/>
       <circle class="c2" cx="140" cy="66" r="3"/>${PIP_SPARK(144, 20, 5)}</g>`),
    lines: ["We did it! Take a bow, champ!", "A win is a win. Savour it!"], bits: ["confetti", 24] },
  typing: { label: "Pip, the mascot, tapping away on a laptop", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(0, 4, true), `<path class="m-mouth" d="M74 86 Q80 90 86 86"/>`)}`,
    `<ellipse class="m-screenlight" cx="80" cy="102" rx="32" ry="9"/><rect class="m-lid" x="50" y="104" width="60" height="38" rx="5"/>
     ${PIP_HEART(80, 130, .55)}<rect class="m-base" x="44" y="140" width="72" height="6" rx="3"/>
     <g class="m-tap">${PIP_WING(54, 104, -70)}</g><g class="m-tap">${PIP_WING(106, 104, 70)}</g>
     <g ${PIP_PLAY("mascot-pop 1.8s ease-out", true)}><circle class="m-tick-bg" cx="126" cy="44" r="11"/><path class="m-tick" d="M120 44 L124.5 48.5 L132 40"/></g>`),
    lines: ["Tap tap tap... done! Sent with care.", "One more draft, a little better each time!"] },
  floating: { label: "Pip, the mascot, lifted off its feet by a balloon", art: `<ellipse class="m-shadow m-shrink" cx="80" cy="147" rx="44" ry="3.5"/>
    <g class="m-lift m-play" style="--play:mascot-uplift 1.8s ease-in-out"><path class="m-feet" d="M68 132 L65 141 M59 142 H70 M92 132 L95 141 M90 142 H101"/>
      <g class="m-sway" style="transform-origin:130px 76px"><path class="m-string" d="M130 76 Q124 66 128 52"/>
        <ellipse class="m-balloon" cx="128" cy="36" rx="13" ry="16"/><path class="m-balloon" d="M128 51 L125 55 H131 Z"/><ellipse class="m-sheen" cx="123" cy="29" rx="3.5" ry="6" transform="rotate(20 123 29)"/></g>
      <g class="m-bob"><g transform="translate(0 10)">${PIP_BODY}${PIP_LEFT}${PIP_WING(122, 66, 42)}${PIP_FACE(PIP_OPEN_EYES(2, -3), PIP_GRIN)}</g></g></g>`,
    lines: ["Wheee! Spirits up, feet up!", "Up we go! Light as a feather."] },
};
// The moments Pip turns up for, each with its usual pose (the key: the one a spot asks for) and the poses with a prop that
// take turns with it there (pipVary), so the same spot doesn't always show the same Pip.
const PIP_STAND_INS = {
  waiting: { moment: "an empty queue, nothing new", poses: ["watering", "sipping", "bookish", "juggling"] },
  relaxed: { moment: "a calm day, nothing booked", poses: ["sipping", "watering", "bookish"] },
  dozing: { moment: "all quiet, nothing new", poses: ["bookish", "sipping"] },
  reading: { moment: "searching and loading", poses: ["peering", "stargazing", "typing"] },
  busy: { moment: "checking boards, scoring", poses: ["typing", "juggling"] },
  curious: { moment: "nothing matches, looking into it", poses: ["peering", "stargazing"] },
  ready: { moment: "a new match", poses: ["letter", "floating"] },
  eager: { moment: "jobs ready to send", poses: ["launching"] },
  hopeful: { moment: "applied, awaiting replies", poses: ["watering", "launching", "floating"] },
  cheering: { moment: "applied and moving, an offer", poses: ["trophy", "launching"] },
  celebrating: { moment: "all done, a cleared queue", poses: ["trophy", "floating"] },
  focused: { moment: "an interview ahead", poses: ["bookish", "typing", "sipping"] },
  worried: { moment: "something went wrong", poses: ["drizzle"] },
};
function mascot(mood = "waiting", width = 168, box = null) {
  const name = mood in PIP_MOODS ? mood : "waiting", t = document.createElement("template");
  const view = box || PIP_MOODS[name].box || "0 0 160 150", [, , w, tall] = view.split(" ").map(Number);
  t.innerHTML = `<svg class="mascot" data-mood="${name}" viewBox="${view}" width="${width}" height="${Math.round(width * tall / w)}" role="img" aria-label="${PIP_MOODS[name].label}">${PIP_MOODS[name].art}</svg>`;
  return t.content.firstElementChild;
}
// Pip takes turns with its props: a spot that asks for a pose may show one of its stand-ins (PIP_STAND_INS) instead, the
// next in turn on each visit. The pick holds while the page is open (a tab drawn again keeps its Pip), and the turn moves
// on only once a pose has been up for PIP_TURN_MS, so a quick reload shows the same Pip.
const PIP_TURN_MS = 20000, pipTurns = new Map();
function pipVary(mood) {
  const poses = [mood, ...(PIP_STAND_INS[mood]?.poses || [])];
  if (poses.length < 2) return mood;
  if (!pipTurns.has(mood)) {
    const turn = Number(remembered(`pip.turn.${mood}`, "0")) % poses.length || 0;
    pipTurns.set(mood, poses[turn]);
    setTimeout(() => remember(`pip.turn.${mood}`, String((turn + 1) % poses.length)), PIP_TURN_MS);
  }
  return pipTurns.get(mood);
}
// A Pip scrolled out of view holds still: data-away pauses its loops (the .mascot[data-away] rule).
const pipSeen = "IntersectionObserver" in window ? new IntersectionObserver(seen => {
  for (const e of seen) {
    if (!e.target.isConnected) pipSeen.unobserve(e.target);
    else e.target.toggleAttribute("data-away", !e.isIntersecting);
  }
}) : null;
// Pip for a spot on the page: the pose asked for (data-anchor) or the stand-in whose turn it is, held still out of view.
function pipArt(mood, width, box) {
  const art = mascot(pipVary(mood), width, box);
  art.dataset.anchor = mood in PIP_MOODS ? mood : "waiting";
  pipSeen?.observe(art);
  return art;
}
// -- Pip does tricks. Wherever Pip is on the page it is a button (pipButton): a click plays a trick, never the one just
// played, and says a cheerful line in a bubble. Clicks in quick succession go from a giggle to dizzy to "back to work",
// and now and then there is a party hat. The button's box never changes: the drawing moves inside it by transforms, the
// bubble and the loose bits (feathers, confetti, notes) are drawn on a layer over the page that takes no clicks, and all
// of it is gone after PIP_STAY_MS, on Esc, or with its Pip. Under prefers-reduced-motion a trick is a change of face and
// the line, nothing moving. Nothing is sent, saved or logged.
const PIP_STAY_MS = 4200, PIP_QUICK_MS = 900, PIP_PARTY_ODDS = 1 / 20;
let pipRandom = () => Math.random();  // (a test deals its own)
const PIP_LINES = [
  "One good application beats ten rushed ones!",
  "Small steps still count. Nice one!",
  "That next yes could be one email away!",
  "Your experience is real. Tell it plainly!",
  "A short follow-up can open a long door.",
  "Stretch, sip some water, then onward!",
  "A no clears the way for a better yes!",
  "You only need one great match!",
  "Future you says thanks for today's effort!",
  "Say one answer out loud. Braver already!",
  "Ask for that referral. People like to help!",
  "Progress beats perfection. Keep going!",
  "I believe in you. Chirp chirp!",
  "Sent beats perfect and still in drafts!",
  "Take the break. You've earned it!",
  "You're more ready than you feel!",
  "A curious question makes a great interview!",
  "Look how far you've come already!",
];
// the quick-click ladder and the surprise, each with its own lines
const PIP_EGG_LINES = {
  giggle: ["Hee hee! That tickles!", "Hehe, stop it, you!"],
  dizzy: ["Whoa... everything is spinning!", "So many stars! Which way is up?"],
  grumpy: ["Okay, okay... back to work!", "Hmph! Applications won't send themselves."],
  party: ["Surprise! A party for showing up today!", "Hats on! You deserve a little party!"],
};
const PIP_TRICKS = ["hop", "spin", "flip", "flap", "wave", "peekaboo", "dance", "feathers", "confetti"];
const PIP_LEDGE_TRICKS = ["hop", "flap", "wave", "peekaboo", "feathers", "confetti"];  // peeking over a ledge: no turning over
const PIP_RAISED = `<g class="px-wave"><ellipse class="m-wing" cx="130" cy="59" rx="9.5" ry="22" transform="rotate(34 130 59)"/></g>`;
const PIP_FLAPPING = [["l", 29, 76, -60], ["r", 131, 76, 60]].map(([side, x, y, turn]) =>
  `<g class="px-flap-${side}"><ellipse class="m-wing" cx="${x}" cy="${y}" rx="9" ry="21" transform="rotate(${turn} ${x} ${y})"/></g>`).join("");
const PIP_PEEKERS = [["l", 63, 24], ["r", 97, -24]].map(([side, x, turn]) =>
  `<g class="px-peek-${side}"><ellipse class="m-wing" cx="${x}" cy="67" rx="19" ry="13.5" transform="rotate(${turn} ${x} 67)"/></g>`).join("");
const PIP_SWIRL = cx => `<circle class="m-eye" cx="${cx}" cy="66" r="11"/><path class="px-swirl" d="M${Array.from({ length: 36 }, (_, i) => {
  const a = i / 35 * 4 * Math.PI, d = .5 + i / 35 * 8.5;
  return `${(cx + d * Math.cos(a)).toFixed(1)} ${(66 + d * Math.sin(a)).toFixed(1)}`;
}).join(" L")}"/>`;
const PIP_STARS = `<g transform="translate(80 24)">${[[42, 0], [-21, 10], [-21, -10]].map(([x, y], i) =>
  `<g class="px-orbit" style="animation-delay:${-i * .5}s" transform="translate(${x} ${y})"><path class="m-gold" d="M0 -9 L2.6 -2.8 L9 -2.4 L4 1.8 L5.6 8 L0 4.6 L-5.6 8 L-4 1.8 L-9 -2.4 L-2.6 -2.8Z"/></g>`).join("")}</g>`;
const PIP_PARTY_HAT = `<g class="px-hat" transform="rotate(10 82 36)"><path class="m-warm" d="M62 39 L82 1 L102 39 Q82 30 62 39Z"/>
  <path class="px-stripe" d="M70 25 Q82 21 94 25 M76 14 Q82 12 88 14"/><circle class="m-gold" cx="82" cy="0" r="6.5"/></g>`;
const PIP_JOY = { eyes: true, mouth: true, art: PIP_HAPPY_EYES + PIP_GRIN };
// What each act draws over the pose (`eyes`, `mouth`, `brows`: the pose's own are put away), the loose bits it throws,
// and `still`: the drawing instead when nothing may move.
const PIP_ACTS = {
  hop: PIP_JOY,
  spin: { mouth: true, art: PIP_GRIN },
  flip: PIP_JOY,
  flap: { ...PIP_JOY, art: PIP_JOY.art + PIP_FLAPPING, still: PIP_JOY.art + PIP_RAISED, bits: ["feather", 3] },
  wave: { mouth: true, art: PIP_GRIN + PIP_RAISED },
  peekaboo: { ...PIP_JOY, art: PIP_JOY.art + PIP_PEEKERS, still: PIP_JOY.art + PIP_RAISED },
  dance: { ...PIP_JOY, bits: ["note", 5] },
  feathers: { eyes: true, art: PIP_SHUT_EYES, bits: ["feather", 10] },
  confetti: { ...PIP_JOY, bits: ["confetti", 26] },
  giggle: { ...PIP_JOY, art: PIP_JOY.art + `<ellipse class="m-cheek" cx="50" cy="83" rx="9" ry="6"/><ellipse class="m-cheek" cx="110" cy="83" rx="9" ry="6"/>` },
  dizzy: { eyes: true, mouth: true, brows: true,
    art: `${PIP_SWIRL(65)}${PIP_SWIRL(95)}<path class="m-mouth" d="M70 90 Q75 85 80 90 Q85 95 90 90"/>${PIP_STARS}` },
  grumpy: { mouth: true, brows: true,
    art: `<path class="m-brow px-frown" d="M53 48 L75 57 M107 48 L85 57"/><path class="m-mouth" d="M71 92 Q80 82 89 92"/>
      <path class="px-huff" d="M113 35 Q119 37 119 31 M127 31 Q125 37 131 39 M129 49 Q123 47 121 53 M115 49 Q117 45 111 43"/>` },
  party: { ...PIP_JOY, art: PIP_JOY.art + PIP_PARTY_HAT, bits: ["confetti", 30] },
  // a pose with a prop plays with it (its parts' --play), says one of its own lines and throws its own bits
  play: { mouth: true, art: PIP_GRIN },
};
const pipTricks = { last: null, line: "", at: -Infinity, streak: 0, live: null };  // live: the act on show
const pipStill = () => REDUCED;
// Pip as a button: mascot() inside, the same size, with a hover tilt and eyes that look at the pointer.
function pipButton(mood, width, box) {
  const b = h("button", { class: "pip-btn", type: "button", "aria-label": "Pip, the mascot: press for a trick",
    title: "Click me! I know a few tricks.", onclick: () => pipClick(b), onpointermove: e => pipLook(b, e),
    onpointerleave: () => pipLook(b) }, pipArt(mood, width, box));
  return b;
}
function pipLook(b, e) {
  const art = b.firstElementChild;
  if (!e || pipStill()) { art.style.removeProperty("--look-x"); art.style.removeProperty("--look-y"); return; }
  const r = b.getBoundingClientRect(), dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height * .45);
  const far = Math.max(Math.hypot(dx, dy), r.width / 3);
  art.style.setProperty("--look-x", `${(dx / far * 2.5).toFixed(2)}px`);
  art.style.setProperty("--look-y", `${(dy / far * 2.5).toFixed(2)}px`);
}
// The act for the `streak`th click in a row on a Pip in this mood.
function pipPick(streak, mood) {
  if (streak >= 7) return "grumpy";
  if (streak >= 5) return "dizzy";
  if (streak >= 3) return "giggle";
  if (PIP_MOODS[mood]?.lines && pipTricks.last !== "play") return "play";  // a prop: it plays with it, a trick the next time
  if (pipTricks.last !== "party" && pipRandom() < PIP_PARTY_ODDS) return "party";
  const pool = (mood === "peeking" ? PIP_LEDGE_TRICKS : PIP_TRICKS).filter(t => t !== pipTricks.last);
  return pool[Math.floor(pipRandom() * pool.length) % pool.length];
}
function pipWords(act, mood) {
  const pool = ((act === "play" && PIP_MOODS[mood]?.lines) || PIP_EGG_LINES[act] || PIP_LINES).filter(l => l !== pipTricks.line);
  return pool[Math.floor(pipRandom() * pool.length) % pool.length];
}
function pipClick(b) {
  if (document.documentElement.dataset.mascot === "off") return;
  const now = Date.now();
  pipTricks.streak = now - pipTricks.at < PIP_QUICK_MS ? pipTricks.streak + 1 : 1;
  pipTricks.at = now;
  const mood = b.firstElementChild.dataset.mood, act = pipPick(pipTricks.streak, mood), line = pipWords(act, mood);
  pipClear();
  pipSound(act);
  pipTricks.last = act;
  pipTricks.line = line;
  const layer = h("div", { class: "pip-fx", "aria-hidden": "true" });
  const bubble = h("div", { class: "pip-pop", "data-act": act }, line);
  layer.append(bubble);
  document.body.append(layer);
  void b.offsetWidth;  // the same act again plays again
  b.dataset.trick = act;
  pipDress(b);
  pipPlace(bubble, b);
  const bits = act === "play" ? PIP_MOODS[mood].bits : PIP_ACTS[act].bits;
  if (!pipStill() && bits) pipThrow(layer, b, ...bits);
  const moved = () => pipPlace(bubble, b);
  addEventListener("scroll", moved, true);
  addEventListener("resize", moved);
  const timer = setTimeout(pipClear, PIP_STAY_MS);
  // its Pip can leave under it: another tab, a panel done loading, a dialog over it, Settings → Mascot: Hide
  const watch = setInterval(() => {
    const top = topDialog();
    if (!b.isConnected || !b.getClientRects().length || (top && !top.contains(b))) pipClear();
  }, 200);
  pipTricks.live = { b, end() {
    clearTimeout(timer); clearInterval(watch);
    removeEventListener("scroll", moved, true); removeEventListener("resize", moved);
    layer.remove();
  } };
  announce(line);
}
function pipClear() {
  const live = pipTricks.live;
  if (!live) return;
  pipTricks.live = null;
  pipHush();  // its sound goes with it
  live.end();
  delete live.b.dataset.trick;
  pipUndress(live.b);
}
function pipUndress(b) {
  const art = b.firstElementChild;
  art.querySelectorAll(".px").forEach(n => n.remove());
  art.classList.remove("px-no-eyes", "px-no-mouth", "px-no-brows");
  art.removeAttribute("data-play");
}
// The act's face and props, drawn into the body's own group so they bob and tilt with it (again after a change of mood).
function pipDress(b) {
  const act = PIP_ACTS[b.dataset.trick];
  if (!act) return;
  pipUndress(b);
  const art = b.firstElementChild, over = document.createElementNS("http://www.w3.org/2000/svg", "g");
  over.setAttribute("class", "px");
  over.innerHTML = (pipStill() && act.still) || act.art || "";
  for (const part of ["eyes", "mouth", "brows"]) art.classList.toggle(`px-no-${part}`, !!act[part]);
  art.toggleAttribute("data-play", b.dataset.trick === "play");
  art.querySelector(".m-body").parentNode.append(over);
}
// The bubble goes beside its Pip: the first of right, above, below and left that is inside the window and over no
// control, else the one over the least. A header's Pip, at the top right, opens its bubble to the left (where its line
// was, clear of the button under it) or below and to the left. Its faded line's speaker is no control meanwhile.
const PIP_ROW = 48;  // the height of the header's bubble row: what opens to the left stays within it
function pipPlace(bubble, b) {
  const r = b.getBoundingClientRect(), w = bubble.offsetWidth, tall = bubble.offsetHeight, gap = 12, edge = 8;
  const wide = document.documentElement.clientWidth, high = innerHeight;
  const within = (v, size, room) => Math.max(edge, Math.min(v, room - size - edge));
  const head = b.closest(".pip-head"), corner = !!head && r.left > wide / 2;
  const controls = [...document.querySelectorAll("button, a[href], input, select, textarea, summary")]
    .filter(c => c !== b && !(head && c.matches(".pip-mute") && head.contains(c)))
    .map(c => c.getBoundingClientRect()).filter(c => c.width && c.height);
  const shared = (x, y, c) => Math.max(0, Math.min(x + w, c.right) - Math.max(x, c.left))
    * Math.max(0, Math.min(y + tall, c.bottom) - Math.max(y, c.top));
  const mid = r.left + r.width / 2, face = r.top + r.height * .45;
  const sides = corner
    ? [["left", r.left - w - gap, Math.min(r.top + PIP_ROW / 2 - tall / 2, r.top + PIP_ROW - tall)],
      ["below", r.right - w, r.bottom + gap]]
    : [["right", r.right + gap, face - tall / 2], ["above", mid - w / 2, r.top - tall - gap],
      ["below", mid - w / 2, r.bottom + gap], ["left", r.left - w - gap, face - tall / 2]];
  const tries = sides.map(([side, x, y]) => {
    const left = within(x, w, wide), top = within(y, tall, high);
    const covered = controls.reduce((sum, c) => sum + shared(left, top, c), 0);
    return { side, left, top, cost: covered + 1000 * shared(left, top, r) };
  });
  const best = tries.reduce((a, t) => t.cost < a.cost ? t : a);
  const across = best.side === "above" || best.side === "below";
  Object.assign(bubble.style, { left: `${Math.round(best.left)}px`, top: `${Math.round(best.top)}px` });
  bubble.dataset.side = best.side;
  const to = corner && !across ? r.top + PIP_ROW / 2 : face;  // the corner's tail sits where its line's did
  bubble.style.setProperty("--tail", `${Math.round(within(across ? mid - best.left : to - best.top, 6, across ? w : tall))}px`);
}
// Loose bits from Pip's middle: feathers drift down, confetti pops up and falls, notes float away. A header's Pip, in the
// top right corner, throws them all leftward and mostly down. Kept inside the window.
function pipThrow(layer, b, kind, n) {
  const r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const wide = document.documentElement.clientWidth, corner = !!b.closest(".pip-head") && r.left > wide / 2;
  for (let i = 0; i < n; i++) {
    const side = corner || !(i % 2) ? -1 : 1, reach = r.width * (corner ? .15 + Math.random() * 1.7 : .35 + Math.random() * .75);
    const dx = Math.max(10 - x, Math.min(side * reach, wide - x - 24));
    const dy = kind === "feather" ? 20 + Math.random() * 70 : kind === "note" ? (corner ? 5 + Math.random() * 65 : -30 - Math.random() * 60)
      : (corner ? -20 : -45) + Math.random() * 110;
    const bit = h("i", { class: `pip-bit pip-${kind} c${i % 4}` });
    if (kind === "note") bit.textContent = i % 3 ? "♪" : "♫";
    bit.style.cssText = `left:${x}px;top:${y}px;--dx:${dx.toFixed(0)}px;--dy:${dy.toFixed(0)}px;` +
      `--turn:${(side * (90 + Math.random() * 260)).toFixed(0)}deg;animation-delay:${(Math.random() * .25).toFixed(2)}s`;
    layer.append(bit);
  }
}
// Esc puts the bubble away first: it is the page's, not the dialog's, unless the focus has moved on to something else.
addEventListener("keydown", e => {
  if (e.key !== "Escape" || !pipTricks.live) return;
  const at = document.activeElement, ours = !at || at === document.body || at.classList.contains("pip-btn")
    || at.classList.contains("dialog");
  pipClear();
  if (ours) { e.preventDefault(); e.stopImmediatePropagation(); }
}, true);
// -- Pip's sounds: soft chirps, coos and trills, made in the browser as they play (Web Audio: no files, nothing fetched
// or sent), one for each act, only on a click or key press on Pip. Each is under a second and quiet (PIP_VOLUME),
// through a low-pass so nothing is sharp, and a new one cuts the last, so quick clicks never pile into noise. Muted by
// the speaker in Pip's bubble or Settings → Mascot sounds (remembered in this browser), and silent with the mascot
// hidden or while the morning brief is being read.
const PIP_VOLUME = .13;
// a note: starts (s), lasts (s), glides from and to (Hz), loudness (0 to 1), its wave and wobble ([times a second, Hz])
const pipChirp = (at, len, from, to, loud = 1) => ({ at, len, from, to, loud, wave: "sine" });
const pipCoo = (at, len, from, to, loud = .9) => ({ at, len, from, to, loud, wave: "triangle", wobble: [7, from * .035] });
const pipTrill = (at, len, from, to, rate, loud = .7) => ({ at, len, from, to, loud, wave: "sine", wobble: [rate, from * .09] });
const PIP_SOUNDS = {
  hop: [pipChirp(0, .09, 880, 1320), pipChirp(.12, .1, 990, 1560, .9)],
  spin: [{ ...pipChirp(0, .44, 520, 1480, .7), wobble: [12, 30] }],
  flip: [pipChirp(0, .14, 1200, 700), pipChirp(.17, .18, 720, 1400)],
  flap: [pipTrill(0, .38, 720, 840, 18)],
  wave: [pipChirp(0, .11, 1050, 1180), pipChirp(.16, .17, 880, 780, .85)],
  peekaboo: [pipCoo(0, .24, 420, 380), pipChirp(.34, .13, 900, 1500)],
  dance: [pipChirp(0, .1, 784, 800), pipChirp(.13, .1, 988, 1000), pipChirp(.26, .1, 880, 900), pipChirp(.39, .16, 1175, 1200)],
  feathers: [pipCoo(0, .38, 470, 390, .8)],
  confetti: [pipChirp(0, .08, 660, 700, .8), pipChirp(.07, .08, 880, 920, .8), pipChirp(.14, .08, 1100, 1150, .8), pipChirp(.21, .18, 1320, 1500, .8)],
  giggle: [0, 1, 2, 3].map(i => pipChirp(i * .09, .07, 1350 - i * 70, 1100 - i * 70, .75)),
  dizzy: [{ ...pipChirp(0, .62, 900, 360, .65), wobble: [9, 70] }],
  grumpy: [pipCoo(0, .17, 300, 240, .8), pipCoo(.22, .28, 270, 200, .8)],
  party: [pipChirp(0, .1, 784, 790), pipChirp(.12, .1, 784, 790), pipChirp(.24, .11, 1047, 1060), pipTrill(.38, .38, 1319, 1319, 14)],
  play: [pipChirp(0, .1, 880, 1050, .85), pipChirp(.15, .18, 1050, 1480, .85)],
};
// The act's notes set up on an audio context from `start` (its own clock): {out, sources, end}.
function pipSchedule(ctx, act, start) {
  const out = ctx.createGain(), warm = ctx.createBiquadFilter(), sources = [];
  out.gain.value = PIP_VOLUME;
  warm.type = "lowpass"; warm.frequency.value = 3200;
  out.connect(warm); warm.connect(ctx.destination);
  let end = start;
  for (const n of PIP_SOUNDS[act]) {
    const from = start + n.at, to = from + n.len, tone = ctx.createOscillator(), fade = ctx.createGain();
    tone.type = n.wave;
    tone.frequency.setValueAtTime(n.from, from);
    tone.frequency.exponentialRampToValueAtTime(n.to, to);
    fade.gain.setValueAtTime(0, from);
    fade.gain.linearRampToValueAtTime(n.loud, from + Math.min(.025, n.len / 3));  // a soft start: no click
    fade.gain.exponentialRampToValueAtTime(.001, to);
    tone.connect(fade); fade.connect(out);
    if (n.wobble) {
      const wobble = ctx.createOscillator(), depth = ctx.createGain();
      wobble.frequency.value = n.wobble[0]; depth.gain.value = n.wobble[1];
      wobble.connect(depth); depth.connect(tone.frequency);
      wobble.start(from); wobble.stop(to); sources.push(wobble);
    }
    tone.start(from); tone.stop(to); sources.push(tone);
    end = Math.max(end, to);
  }
  return { out, sources, end };
}
let soundsOn = remembered("sounds", "on") !== "off";
let pipCtx = null, pipSinging = null;  // the audio context (made at the first sound, never before) and the sound playing
function pipHush() {
  const was = pipSinging;
  pipSinging = null;
  if (!was) return;
  const now = pipCtx.currentTime;
  was.out.gain.setTargetAtTime(0, now, .012);
  for (const s of was.sources) { try { s.stop(now + .06); } catch { /* it has ended */ } }
}
function pipSound(act) {
  if (!soundsOn || !PIP_SOUNDS[act] || briefTalking()) return;
  try {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!pipCtx && !Context) return;
    pipCtx ||= new Context();
    if (pipCtx.state === "suspended") pipCtx.resume()?.catch?.(() => {});
    pipHush();
    pipSinging = pipSchedule(pipCtx, act, pipCtx.currentTime + .03);
  } catch { /* no sound here: the trick plays on without it */ }
}
function paintMute(b) {
  b.setAttribute("aria-pressed", String(soundsOn));
  b.title = soundsOn ? "Pip's sounds are on: click to mute" : "Pip is muted: click for sounds";
  fill(b, icon(soundsOn ? "volume" : "mute", 13));
}
// The small speaker in Pip's bubble.
function muteButton() {
  const b = h("button", { class: "pip-mute", type: "button", "aria-label": "Pip's sounds", onclick: () => setPipSounds(!soundsOn) });
  paintMute(b);
  return b;
}
function soundsControl(host = h("div", { class: "sounds-ctl" })) {
  fill(host, segmented([["on", "On"], ["off", "Off"]], soundsOn ? "on" : "off", v => setPipSounds(v === "on")));
  return host;
}
function paintSounds() {
  for (const b of document.querySelectorAll(".pip-mute")) paintMute(b);
  // (the control just clicked has drawn itself, and keeps the focus)
  for (const c of document.querySelectorAll(".sounds-ctl")) if (!c.contains(document.activeElement)) soundsControl(c);
}
function setPipSounds(on) {
  soundsOn = on;
  remember("sounds", on ? "on" : "off");
  if (!on) pipHush();
  paintSounds();
  announce(on ? "Pip's sounds are on" : "Pip is muted");
}
addEventListener("storage", e => { if (e.key === "jobwatch.sounds") { soundsOn = e.newValue !== "off"; paintSounds(); } });

// -- reading aloud with the browser: only a voice that runs on this computer (localService), never one that sends the
// text to a cloud service (Chrome's "Google" voices, Edge's "Online" ones), and never the browser's default, which may
// be one of those. English, the nicer voices first.
const NOVELTY_VOICE = /^(Albert|Bad News|Bahh|Bells|Boing|Bubbles|Cellos|Eddy|Flo|Fred|Good News|Grandma|Grandpa|Jester|Junior|Kathy|Organ|Ralph|Reed|Rocko|Sandy|Shelley|Superstar|Trinoids|Whisper|Wobble|Zarvox)\b/;
function localVoice(voices) {
  const rank = v => (/premium|enhanced|natural/i.test(v.name) ? 8 : 0) + (/^(Ava|Samantha|Zoe|Allison|Serena|Daniel)\b/.test(v.name) ? 4 : 0)
    + (/^en[-_]US$/i.test(v.lang) ? 2 : 0) + (v.default ? 1 : 0) - (NOVELTY_VOICE.test(v.name) ? 20 : 0);
  return [...voices].filter(v => v.localService === true && /^en([-_]|$)/i.test(v.lang)).sort((a, b) => rank(b) - rank(a))[0] || null;
}
// That voice, once the browser has listed its voices (Chrome does after a moment); null when none runs here.
function whenLocalVoice(wait = 1500) {
  const synth = window.speechSynthesis;
  if (!synth || !window.SpeechSynthesisUtterance) return Promise.resolve(null);
  if (synth.getVoices().length) return Promise.resolve(localVoice(synth.getVoices()));
  return new Promise(resolve => {
    const done = () => { clearTimeout(timer); synth.removeEventListener?.("voiceschanged", done); resolve(localVoice(synth.getVoices())); };
    const timer = setTimeout(done, wait);
    synth.addEventListener?.("voiceschanged", done);
  });
}
function localUtterance(text, voice) {
  const u = new SpeechSynthesisUtterance(text);
  u.voice = voice;
  u.lang = voice.lang;
  return u;
}

// -- the morning brief: Today's Play button. GET /api/brief writes it from jobwatch's own data (daybrief.py); Kokoro on
// this computer reads it (POST /api/brief/audio, one clip a sentence), else a browser voice that runs on this computer.
// Its text is on the page with the sentence being read lit, and Pip beside it talks. It never plays by itself: only
// Play, Play again and Resume make a sound. Leaving Today or Close stops it.
const brief = { state: "off", run: 0, data: null, at: 0, player: null, abort: null, ui: null };
const briefTalking = () => brief.state === "playing";
const BRIEF_USUAL_S = 10;  // the voice, before this browser has timed one
const BRIEF_ICONS = { hello: "sparkle", interviews: "calendar", followups: "send", jobs: "briefcase", queue: "bookmark", bye: "star" };
const BRIEF_NO_VOICE = "No voice on this computer: this browser has none that runs here, only online ones (which would send your brief away) or none at all. So nothing is read out; the brief is below to read.";
function briefButton() {
  return h("button", { class: "btn brief-play", type: "button", onclick: briefPlay,
    title: "Hear today in about 45 seconds: interviews, follow-ups and the best new jobs. The voice stays on this computer." },
    icon("play", 13), "Play brief");
}
// The panel: one for the visit, kept across Today's redraws, hidden until Play.
function briefBox() {
  if (brief.ui) return brief.ui.box;
  const ui = brief.ui = {
    voice: h("span", { class: "brief-voice" }), ctl: h("div", { class: "brief-ctl" }),
    wait: h("div", { class: "brief-wait", hidden: true }), note: h("p", { class: "brief-note", role: "status", hidden: true }),
    lines: h("ol", { class: "brief-lines" }),
  };
  ui.box = h("section", { class: "card brief", hidden: true, "aria-label": "Morning brief", "data-state": "off",
      onkeydown: e => { if (e.key === "Escape" && !pipTricks.live) { e.preventDefault(); briefClose(true); } } },
    h("div", { class: "brief-pip" }, pipButton("talking", 104, PIP_HEAD_BOX)),
    h("div", { class: "brief-body" },
      h("div", { class: "brief-top" }, h("h3", {}, icon("volume", 17), "Morning brief"), ui.voice, ui.ctl),
      ui.wait, ui.note, ui.lines));
  return ui.box;
}
function briefState(state) {
  brief.state = state;
  const ui = brief.ui;
  ui.box.dataset.state = state;
  const button = (name, label, onclick, cls = "") => h("button", { class: `btn brief-${name} ${cls}`, type: "button", onclick },
    icon({ pause: "pause", resume: "play", again: "refresh", stop: "stop" }[name], 13), label);
  const had = ui.ctl.contains(document.activeElement);
  fill(ui.ctl,
    state === "playing" ? button("pause", "Pause", briefPause, "primary") : null,
    state === "paused" ? button("resume", "Resume", briefResume, "primary") : null,
    ["writing", "preparing", "playing", "paused"].includes(state) ? button("stop", "Stop", briefStop) : null,
    ["stopped", "done", "failed"].includes(state) ? button("again", "Play again", briefPlay, "primary") : null,
    closeButton(() => briefClose(true), true));
  if (had) ui.ctl.querySelector("button").focus();
  if (!["playing", "paused"].includes(state)) briefLight(-1);
}
function briefNote(text, bad = false) {
  brief.ui.note.hidden = !text;
  brief.ui.note.textContent = text || "";
  brief.ui.note.classList.toggle("error", bad);
}
// A wait with its seconds and a bar toward the usual time (past it the bar sweeps: still working).
function briefWait(words, opts = {}) {
  const box = brief.ui.wait;
  box.hidden = !words;
  if (!words) return fill(box, null);
  const done = h("i"), bar = h("div", { class: "brief-bar", "aria-hidden": "true" }, done);
  const expected = (opts.usual && usualSeconds(opts.usual)) || opts.expected || 0;
  const note = busyNote(words, { ...opts, expected: expected || null, onTick: s => {
    bar.classList.toggle("over", !!expected && s >= expected);
    done.style.width = expected ? `${Math.min(95, s / expected * 100)}%` : "";
  } });
  fill(box, h("span", { class: "busy-spin", "aria-hidden": "true" }), note, expected ? bar : null);
  return note.stop;
}
function briefLight(at) {
  [...brief.ui.lines.children].forEach((li, i) => {
    li.classList.toggle("on", i === at);
    if (i === at) li.setAttribute("aria-current", "true"); else li.removeAttribute("aria-current");
  });
}
function briefHalt() {
  brief.run++;
  brief.abort?.abort();
  brief.abort = null;
  brief.player?.stop();
  brief.player = null;
}
function briefStop() {
  briefHalt();
  briefWait("");
  briefState(brief.data ? "stopped" : "failed");
}
function briefClose(refocus = false) {
  if (!brief.ui || brief.ui.box.hidden) return;
  briefHalt();
  briefWait("");
  briefState("off");
  brief.ui.box.hidden = true;
  if (refocus) document.querySelector("button.brief-play")?.focus();
}
async function briefPlay() {
  briefBox();
  if (brief.state === "paused") return briefResume();
  if (["writing", "preparing", "playing"].includes(brief.state)) return;
  briefHalt();
  pipHush();
  const run = brief.run, ui = brief.ui, abort = brief.abort = new AbortController();
  ui.box.hidden = false;
  brief.data = null;
  fill(ui.lines, null);
  fill(ui.voice, null);
  briefNote("");
  briefState("writing");
  briefWait("Writing your brief…");
  let data;
  try { data = await api("/api/brief", undefined, undefined, abort.signal, 60); }
  catch (e) {
    if (run !== brief.run) return;
    briefWait("");
    briefState("failed");
    return briefNote(`Couldn't write the brief: ${e.message}`, true);
  }
  if (run !== brief.run) return;
  brief.data = data;
  fill(ui.lines, data.sentences.map(s => h("li", { "data-part": s.part }, icon(BRIEF_ICONS[s.part] || "sparkle", 15), h("span", {}, s.text))));
  let player = null, why = "";
  if (data.voice === "kokoro") {
    briefState("preparing");
    const stop = briefWait("Making the voice on this computer…", { usual: "brief-voice", expected: BRIEF_USUAL_S });
    try {
      const audio = await api("/api/brief/audio", { id: data.id }, undefined, abort.signal, 200);
      if (run !== brief.run) return;
      stop(true);
      player = clipPlayer(audio.clips);
      fill(ui.voice, icon("lock", 12), data.voice_name);
    } catch (e) {
      if (run !== brief.run) return;
      stop();
      why = `${e.message.replace(/\.$/, "")}. `;
    }
  }
  if (!player) {
    const voice = await whenLocalVoice();
    if (run !== brief.run) return;
    if (!voice) {
      briefWait("");
      briefState("silent");
      return briefNote(why + BRIEF_NO_VOICE, !!why);
    }
    player = browserPlayer(voice);
    fill(ui.voice, icon("lock", 12), `${voice.name}, a voice on this computer`);
    briefNote(why && `${why}Reading it with your browser's own voice instead.`, true);
  }
  briefWait("");
  brief.player = player;
  briefSay(0);
}
function briefSay(at) {
  const run = brief.run;
  if (at >= brief.data.sentences.length) { brief.player = null; return briefState("done"); }
  brief.at = at;
  briefState("playing");
  briefLight(at);
  brief.player.say(at, () => { if (run === brief.run) briefSay(at + 1); }, why => {
    if (run !== brief.run) return;
    briefState("paused");
    briefLight(at);
    briefNote(`${why} Press Resume to try again.`, true);
  });
}
function briefPause() {
  if (brief.state !== "playing") return;
  brief.player.pause();
  briefState("paused");
}
function briefResume() {
  if (brief.state !== "paused") return;
  pipHush();
  briefNote("");
  briefState("playing");
  brief.player.resume();
}
// Kokoro's clips, one after the other, in one audio element.
function clipPlayer(clips) {
  const audio = new Audio();
  let failed = () => {};
  const go = () => audio.play()?.catch?.(e => { if (e.name !== "AbortError") failed("The browser held the sound back."); });
  const quiet = () => { audio.onended = audio.onerror = null; audio.pause(); };
  return {
    say(i, done, fail) {
      failed = fail;
      audio.onended = done;
      audio.onerror = () => failed("The sound couldn't be played.");
      audio.src = `data:audio/wav;base64,${clips[i]}`;
      go();
    },
    pause: () => audio.pause(),
    resume: go,
    stop: quiet,
  };
}
// The browser's voice, one utterance a sentence. A pause drops the sentence and Resume says it again from its start
// (a browser's own pause doesn't always come back).
function browserPlayer(voice) {
  const synth = window.speechSynthesis;
  let current = null, now = null;
  const drop = () => { current = null; synth.cancel(); };
  const go = () => {
    const u = current = localUtterance(brief.data.sentences[now.at].text, voice);
    u.onend = () => { if (current === u) { current = null; now.done(); } };
    u.onerror = () => { if (current === u) { current = null; now.fail("The browser's voice stopped."); } };
    synth.speak(u);
  };
  synth.cancel();
  return { say(at, done, fail) { now = { at, done, fail }; go(); }, pause: drop, resume: go, stop: drop };
}
addEventListener("pagehide", () => briefClose());  // a browser voice would go on talking over the next page

// A header's bubble is rolled up at rest: not seen, not clickable and not read as text of the page (its words are the Pip
// button's description). It rolls out of Pip while the pointer, or the keyboard's focus, is on Pip or on the bubble, and
// back PIP_LINGER_MS after they leave. News (pipNews) brings it out by itself for PIP_STAY_MS. Esc rolls it up.
const PIP_LINGER_MS = 350;
let pipLineIds = 0;
function pipBubble(spot, say) {
  const parts = [spot, say];
  let leaving = 0, telling = 0;  // timers: about to roll up; out by itself with news
  // The keyboard brought the focus here. (Noted as it arrives: asked later, a mouse's focus counts too once a key such
  // as Esc is pressed.)
  let keyed = false;
  const held = () => !!telling || keyed || parts.some(p => p.matches(":hover"));
  const open = () => { clearTimeout(leaving); say.dataset.open = ""; };
  const leave = () => {
    clearTimeout(leaving);
    leaving = setTimeout(() => { if (!held()) delete say.dataset.open; }, PIP_LINGER_MS);
  };
  const told = () => { clearTimeout(telling); telling = 0; };
  for (const p of parts) {
    p.addEventListener("pointerenter", open);
    p.addEventListener("pointerleave", leave);
    p.addEventListener("focusin", e => { keyed = e.target.matches(":focus-visible"); if (keyed) open(); });
    p.addEventListener("focusout", () => { keyed = false; leave(); });
  }
  say.pipShut = () => { told(); keyed = false; clearTimeout(leaving); delete say.dataset.open; };
  return {
    news() { told(); open(); telling = setTimeout(() => { telling = 0; leave(); }, PIP_STAY_MS); },
    routine() { if (telling) { told(); leave(); } },  // the news is out of date: it doesn't stay out for the next line
  };
}
addEventListener("keydown", e => {
  if (e.key === "Escape") for (const say of document.querySelectorAll(".pip-head .pip-say[data-open]")) say.pipShut();
});
// A line that answers something just done, so the bubble comes out by itself for it: a celebration, jobs a check just
// found, a save that didn't go through. `now` is what pipLine was given.
const pipNews = (said, now) => said.state === "done" || (said.state === "new" && !!now.arrived)
  || (said.state === "error" && !!now.error);

