"use strict";
// -- loading panel: a wait of more than a second or two shows a centered panel over the placeholders, so there is
// always something to look at. A progress bar counts "24 / 99 seconds", the expected time being how long the last
// first load of this kind took in this browser (kept in localStorage, a default on the first visit); past it the bar
// slides instead of sitting at 100% and says "Still working, 105 s". Under it, one job-hunt tip or word of encouragement (or,
// one in three or four, a tip about using jobwatch), a new one every 10
// seconds (the first at once, a random start, never the same twice running). It counts on the shared spinner clock,
// so it stops when the panel leaves the page; finish(ok) stops it by hand and, when the load worked, keeps its time.
// The lines are made up and generic: this app is public, so nothing in them names a person, an employer or anyone's data.
// WAIT-LINES-START
// One object per tip, on one line (tests/test_wait_tips.py reads them): `icon` (a name in ICONS), `accent` (a key of
// WAIT_ACCENTS: the colour of its icon and key phrase), `kind` ("hunt": a job-hunt tip or word of encouragement, up to 100
// characters; "usage": a tip about using jobwatch itself, up to 110), `text` (the whole sentence) and `em` (the key phrase,
// which must appear once in `text`; shown bold in the accent). A usage tip that quotes a control also has `control`: the
// control's own label, on the page or in the extension (the test looks for it), which is its `em` or part of it. A usage
// tip is about the page only: it names no terminal command, flag or terminal (the test checks). To add a tip, add a line: nothing else changes.
// KIND_LABEL: the small label shown above each tip, by its kind (never typed into a tip's text). A new kind needs a label here.
const KIND_LABEL = { hunt: "Job hunt tip", usage: "Jobwatch usage tip" };
const WAIT_ACCENTS = ["indigo", "violet", "green", "amber", "rose", "blue", "teal"];  // the .wait-tip[data-accent] rules map each to a theme token
const WAIT_LINES = [
  { icon: "target", accent: "indigo", kind: "hunt", text: "Tailor the headline, not the whole resume.", em: "Tailor the headline" },
  { icon: "users", accent: "violet", kind: "hunt", text: "A referral beats ten cold applications.", em: "A referral" },
  { icon: "trendup", accent: "green", kind: "hunt", text: "Rejections are data, not verdicts.", em: "data, not verdicts" },
  { icon: "send", accent: "blue", kind: "hunt", text: "Follow up once, politely — a week after you apply is just right.", em: "once, politely" },
  { icon: "zap", accent: "amber", kind: "hunt", text: "Apply early: fresh postings get the most looks!", em: "Apply early" },
  { icon: "chat", accent: "teal", kind: "hunt", text: "Prep two stories per skill the posting names.", em: "two stories" },
  { icon: "pencil", accent: "rose", kind: "hunt", text: "Lead each resume bullet with what changed because of you.", em: "what changed" },
  { icon: "star", accent: "violet", kind: "hunt", text: "One role you are excited about beats five you are lukewarm on.", em: "excited about" },
  { icon: "arrow", accent: "green", kind: "hunt", text: "Every conversation moves you forward — even the ones that go nowhere!", em: "moves you forward" },
  { icon: "award", accent: "amber", kind: "hunt", text: "You only need one yes. Keep the search moving!", em: "one yes" },
  { icon: "gauge", accent: "blue", kind: "hunt", text: "Say a number when you can: how many, how fast, how much.", em: "Say a number" },
  { icon: "eye", accent: "teal", kind: "hunt", text: "Read the posting twice — and mirror its words where they are true.", em: "twice" },
  { icon: "inbox", accent: "indigo", kind: "hunt", text: "A short note to someone who works there is worth more than a long cover letter.", em: "A short note" },
  { icon: "mic", accent: "rose", kind: "hunt", text: "Practice your answers out loud; the third try always sounds better than the first!", em: "out loud" },
  { icon: "bulb", accent: "amber", kind: "hunt", text: "Ask every interviewer one question you really want answered.", em: "one question" },
  { icon: "heart", accent: "rose", kind: "hunt", text: "Send a thank-you within a day, and mention something specific you talked about.", em: "thank-you within a day" },
  { icon: "sparkle", accent: "green", kind: "hunt", text: "Take a walk after a tough interview. You did more right than you remember!", em: "more right than you remember" },
  { icon: "note", accent: "indigo", kind: "hunt", text: "Keep a short list of your wins; it makes every answer easier.", em: "list of your wins" },
  { icon: "dollar", accent: "green", kind: "hunt", text: "Check the pay range and the location before you invest the time.", em: "pay range and the location" },
  { icon: "clock", accent: "blue", kind: "hunt", text: "Silence is rarely a no; it is usually a busy inbox.", em: "busy inbox" },
  { icon: "file", accent: "teal", kind: "hunt", text: "A plain, tidy resume gets through screeners that a fancy one does not.", em: "plain, tidy resume" },
  { icon: "user", accent: "violet", kind: "hunt", text: "Ask a past colleague to be a reference before you need one.", em: "before you need one" },
  { icon: "building", accent: "blue", kind: "hunt", text: "Read the company's latest announcement before every call.", em: "latest announcement" },
  { icon: "check", accent: "green", kind: "hunt", text: "Small steps count: one application, one message, one practice answer.", em: "Small steps count" },
  { icon: "coffee", accent: "teal", kind: "hunt", text: "Rest is part of the search — a clear head interviews better!", em: "Rest is part of the search" },
  { icon: "pin", accent: "indigo", kind: "hunt", text: "Your next role does not need to be perfect, only a step in the right direction.", em: "a step in the right direction" },
  { icon: "flag", accent: "violet", kind: "hunt", text: "Be specific about what you want; it makes you easier to refer.", em: "easier to refer" },
  { icon: "clipboard", accent: "amber", kind: "hunt", text: "Close the gap between what the posting asks and what you have done in your summary.", em: "your summary" },
  { icon: "badge", accent: "rose", kind: "hunt", text: "You have been hired before, and you will be again!", em: "you will be again" },
  // usage tips: about the page itself, never a terminal command (the people reading them use the page only). Each was checked against the page when it was written.
  { icon: "info", accent: "indigo", kind: "usage", text: "The Queue's Apply next order has rules: press (i) under the title to read them.", em: "(i)", control: "(i)" },
  { icon: "building", accent: "violet", kind: "usage", text: "Mark as a staffing firm in a job's Details: its jobs go after others in Apply next, never hidden.", em: "Mark as a staffing firm", control: "Mark as a staffing firm" },
  { icon: "link", accent: "blue", kind: "usage", text: "A card's small LinkedIn ↗ opens its LinkedIn post, or searches for the hiring team and people you know.", em: "LinkedIn ↗", control: "LinkedIn ↗" },
  { icon: "refresh", accent: "teal", kind: "usage", text: "Hover a score ring and press Score again to redo it with a model you pick.", em: "Score again", control: "Score again" },
  { icon: "clock", accent: "amber", kind: "usage", text: "A clock on a score ring means it is stale; Decide… keeps old scores or marks them to score again.", em: "Decide…", control: "Decide…" },
  { icon: "pie", accent: "green", kind: "usage", text: "Comps orders jobs by value if offered; your Chance of an offer and stage never change the order.", em: "Chance of an offer", control: "Chance of an offer" },
  { icon: "check", accent: "rose", kind: "usage", text: "Mark rejected or Mark withdrawn clears an application's next step and follow-up; notes stay.", em: "Mark rejected", control: "Mark rejected" },
  { icon: "note", accent: "indigo", kind: "usage", text: "A quiet application's Add note logs news as a dated line; Details shows them under History.", em: "Add note", control: "Add note" },
  { icon: "bookmark", accent: "violet", kind: "usage", text: "On a company's own job page, press the extension's Save this posting to jobwatch.", em: "Save this posting to jobwatch", control: "Save this posting to jobwatch" },
  { icon: "eye", accent: "blue", kind: "usage", text: "A LinkedIn job with no text? Read posting ↗ has the extension copy it from your signed-in tab.", em: "Read posting ↗", control: "Read posting ↗" },
  { icon: "search", accent: "teal", kind: "usage", text: "Press / on any tab to jump to Find a company; arrow keys pick a match and Enter opens it.", em: "Find a company", control: "Find a company" },
  { icon: "award", accent: "amber", kind: "usage", text: "In Why this rank on Comps, the left and right arrow keys step through the ranking.", em: "Why this rank", control: "Why this rank" },
  { icon: "users", accent: "rose", kind: "usage", text: "On Referrals, tab to a person's pill and press U, S or N: Ask first, Skip or no preference.", em: "U, S or N" },
  { icon: "bulb", accent: "green", kind: "usage", text: "A card's Why row gives the reasons to queue or skip it; Gaps lists what your resume doesn't show.", em: "Why row", control: "Why" },
  { icon: "download", accent: "blue", kind: "usage", text: "Today's Check for new jobs looks now; while the page runs it checks every few hours.", em: "Check for new jobs", control: "Check for new jobs" },
  { icon: "filter", accent: "amber", kind: "usage", text: "Short Today list? Widen Posted within: older postings stay hidden until you do.", em: "Posted within", control: "Posted within" },
  { icon: "pause", accent: "teal", kind: "usage", text: "Snooze a job while an application at the same company is live; it returns to your Queue after.", em: "Snooze", control: "Snooze" },
  { icon: "bell", accent: "rose", kind: "usage", text: "Something on Today look off? The Activity tab says what ran, and when.", em: "Activity", control: "Activity" },
  { icon: "calendar", accent: "teal", kind: "usage", text: "Put a day and time in a job's next step and it appears on the Interviews tab by itself.", em: "next step" },
];
// WAIT-LINES-END
// A tip as DOM: its icon in a soft circle, a small label for its kind, then its text with the key phrase in a <strong>.
// The accent drives the colours in CSS (the label stays neutral). A screen reader reads "Job hunt tip: ..." in this order.
function waitTip(tip) {
  const at = tip.text.indexOf(tip.em);
  return [h("span", { class: "wait-ico" }, icon(tip.icon, 24)),
    h("span", { class: "wait-kind" }, KIND_LABEL[tip.kind]),
    h("span", { class: "wait-text" }, tip.text.slice(0, at), h("strong", {}, tip.em), tip.text.slice(at + tip.em.length))];
}
const WAIT_DEFAULT_S = 30, WAIT_SHOW_AFTER_S = 1, WAIT_ROTATE_S = 10, WAIT_MIN_SHOW_MS = 400;
// The mix of the two kinds: after two or three job-hunt tips (the count drawn again each time) comes one usage tip, so
// about one in 3.5 teaches the page. `run` counts the job-hunt tips since the last usage tip; the first one is random.
const waitMix = { run: Math.floor(Math.random() * 3), gap: 2 + Math.floor(Math.random() * 2) };
// The index of the next line: random within the kind the mix calls for, and never the one just shown.
function nextWaitLine(prev, mix = waitMix) {
  const usage = mix.run >= mix.gap;
  const pool = WAIT_LINES.flatMap((tip, i) => (tip.kind === "usage") === usage && i !== prev ? [i] : []);
  if (usage) { mix.run = 0; mix.gap = 2 + Math.floor(Math.random() * 2); } else mix.run++;
  return pool[Math.floor(Math.random() * pool.length)];
}
// The one loading panel, for every tab and every slow dialog (Today, Queue, Applications, Comps, an open job, ...).
// waitScreen(kind, options) returns { node, parts(n), part(), settle(), finish(ok) }:
//  - node: put it on the page. A tab's panel is a zero-high sticky wrap over the placeholders (put it after the head);
//    with `inline` (a dialog) it sits in the flow, under a plain "Title… 0s" line that stands in for the first second.
//  - kind: what loads ("today", "queue"). Its last run's seconds are kept under it and become the next visit's estimate;
//    `expected` is the estimate on the first visit. No kind keeps nothing.
//  - the panel shows only once the load has run WAIT_SHOW_AFTER_S seconds (a fast load never flashes it) and settle()
//    resolves once it has been up WAIT_MIN_SHOW_MS (a load that ends just after it showed doesn't blink it): await
//    it before drawing what the load brought (ctx.swr does, and dialogLoad).
//  - parts(n) and part(): a load of n calls that lands one at a time moves the bar to n-parts-done of its way at once,
//    never back, instead of leaving it to the clock.
//  - finish(ok): the panel goes now, wherever the page has put it; ok keeps the seconds the load took.
//  - since: when the work began (ms), for a wait drawn again after it started (a dialog opened on a run going on).
//  - chat: the panel inside a chat's reply bubble, compact: it shows at once, without Pip (the bubble has its face), the
//    title (what is being waited for: say(title) changes it), the tip under it, then a slim bar with the one timer
//    ("12s of ~30s") at its end.
// A tab's panels (not `inline`) are the open tab's: leaving the tab ends them (abortWaits), so there is one at a time.
const tabWaits = new Set();
let lastWaitLine = -1;  // the tip a panel showed last: the next panel doesn't start on it
function waitScreen(kind, { title = "Loading", expected: byDefault = WAIT_DEFAULT_S, inline = false, note = null, since = null,
    chat = false } = {}) {
  const saved = kind ? Math.round(Number(remembered(`${kind}-first-load`, ""))) : 0;
  const expected = saved >= 5 && saved <= 900 ? saved : byDefault;
  const fillEl = h("div", { class: "wait-fill" });
  const bar = h("div", { class: "wait-bar", role: "progressbar", "aria-label": title, "aria-valuemin": "0", "aria-valuemax": String(expected) }, fillEl);
  const count = h("p", { class: "wait-count" }), line = h("p", { class: "wait-line wait-tip" });
  const tick = h("span", { hidden: true });  // the spinner clock's own ticker, never seen: onTick draws the panel
  // the radar (page/wait-radar.js) is the centrepiece, right under the title, the tip below it; the bar and its seconds
  // come last, quieter. Pip holds on to the top edge, to the side, and reads along.
  const heading = h("p", { class: "wait-title" }, title), secs = h("span", {}), of = h("span", {});
  if (chat) count.append(secs, of);
  const el = h("div", { class: "wait-screen", role: "group", "aria-label": title, hidden: true },
    chat ? [h("div", { class: "wait-head" }, h("span", { class: "wait-dot", "aria-hidden": "true" }), heading), line,
      h("div", { class: "wait-foot" }, bar, count)]
      : [pipButton("peeking", 92), heading, waitRadar(), line, bar, count], note ? h("p", { class: "wait-note" }, note) : null, tick);
  const lead = inline && !chat ? h("div", { class: "muted wait-lead" }, busyNote(`${title}…`, { since })) : null;
  const started = since && since < Date.now() ? since : Date.now();
  let slot = -1, shown = lastWaitLine, seconds = 0, total = 0, done = 0, shownAt = 0, over = false;
  const paint = s => {
    seconds = s;
    if ((chat || s >= WAIT_SHOW_AFTER_S) && el.hidden) {  // a load that is over in a second never flashes a panel
      el.hidden = false; shownAt = Date.now();
      if (lead) lead.hidden = true;
    }
    const slow = s >= expected;
    el.classList.toggle("indet", slow);
    if (chat) {  // only the seconds that change keep a steady width: "12s of ~30s", then "41s · still working"
      steadyNumbers(secs, `${s}s`);
      of.textContent = slow ? " · still working" : ` of ~${expected}s`;
    }
    if (slow) {
      bar.removeAttribute("aria-valuenow");
      if (!chat) steadyNumbers(count, `Still working, ${s} s`);
    } else {
      fillEl.style.width = `${Math.min(97, Math.max(s / expected * 100, total ? done / total * 90 : 0))}%`;
      bar.setAttribute("aria-valuenow", String(s));
      if (!chat) steadyNumbers(count, `${s} / ${expected} seconds`);
    }
    if (Math.floor(s / WAIT_ROTATE_S) !== slot) {
      slot = Math.floor(s / WAIT_ROTATE_S);
      shown = lastWaitLine = nextWaitLine(shown);
      const tip = WAIT_LINES[shown];
      line.dataset.accent = tip.accent;
      line.dataset.kind = tip.kind;
      line.replaceChildren(...waitTip(tip));  // new nodes, so the slide-in plays again for each tip
    }
  };
  const stop = spinnerClock(tick, { say: title, onTick: paint, since });
  const node = h("div", { class: "wait-wrap" + (inline ? " inline" : "") }, lead, el);
  if (chat) paint(0);
  const panel = {
    node,
    say(text) { heading.textContent = text; el.setAttribute("aria-label", text); },
    parts(n) { total = n; },
    part() { if (!over) { done = Math.min(done + 1, total); paint(seconds); } },
    settle() {
      const left = shownAt && !over ? WAIT_MIN_SHOW_MS - (Date.now() - shownAt) : 0;
      return left > 0 ? new Promise(resolve => setTimeout(resolve, left)) : Promise.resolve();
    },
    finish(ok = false) {
      if (over) return;
      over = true;
      stop();
      lead?.firstChild.stop?.();
      tabWaits.delete(panel);
      el.hidden = true;
      node.remove();  // the panel goes the moment the load is over, wherever the page has put it
      if (ok && kind) remember(`${kind}-first-load`, String(Math.max(1, Math.round((Date.now() - started) / 1000))));
    },
  };
  if (!inline) tabWaits.add(panel);
  return panel;
}
// The tab was left or is drawn again: whatever panels it still had are gone (a late answer of it draws nothing).
function abortWaits() { for (const w of [...tabWaits]) w.finish(false); }
// A dialog's own slow load: the panel in place of its content until `load()` answers. The panel is held its minimum
// time before the answer (or the error) is let through to be drawn, and is gone by then. Returns what `load` returns.
async function dialogLoad(dialog, title, load, opts = {}) {
  const wait = waitScreen(opts.kind || null, { title, inline: true, expected: opts.expected || 10, note: opts.note || null });
  dialog.replaceChildren(wait.node);
  let ok = false;
  try { const r = await load(); ok = true; return r; }
  finally { await wait.settle(); wait.finish(ok); }
}

