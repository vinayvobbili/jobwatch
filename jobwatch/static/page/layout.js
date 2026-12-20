"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: tab heads, progressive loading, loading panels and delight.

// Every tab's header: Pip at the top right (any pagehead: the same spot and size on all of them), with one short line,
// in a bubble to its left, on what is true of the tab (pipLine, pipBubble), the header's buttons under the bubble. It is
// drawn at the same size from the first state to the last, so nothing under it moves as the data arrives. `name` is the
// tab (a key of PIP_TABS, or "today"), `state` what the line goes by to start with; el.pipSay(state) says it again.
// Returns the header.
const PIP_HEAD_BOX = "16 14 128 136";  // closer in than the empty states' drawing: Pip is bigger in the same room
function pipHead(name, el, state) {
  const text = el.firstElementChild, acts = [...el.children].slice(1);
  const spot = h("div", { class: "pip-spot" }), line = h("span", { class: "pip-line", id: `pip-line-${++pipLineIds}` });
  const say = h("div", { class: "pip-say" }, line, muteButton());
  text.classList.add("pip-text");
  el.append(spot, h("div", { class: "pip-top" }, say));  // (Pip first: Tab goes from it to the speaker it brings out)
  if (acts.length) el.append(h("div", { class: "pip-acts" }, acts));
  el.classList.add("pip-head");
  el.dataset.pip = name;
  const tint = TAB_ICONS[name]?.[1];  // the bar left of the title is the colour of the tab's icon
  if (tint) el.style.setProperty("--title-bar", `var(${tint})`);
  el.style.setProperty("--pip-clock", `-${Math.round(performance.now())}ms`);
  const bubble = pipBubble(spot, say);
  let last = null;  // the line last said with the tab's data in
  el.pipSay = now => {
    const s = pipLine(name, now);
    const bird = spot.firstElementChild;  // the button stays, with its focus and its trick; only the drawing changes
    if (!bird) {
      const b = pipButton(s.mood, 80, PIP_HEAD_BOX);
      b.setAttribute("aria-describedby", line.id);
      spot.append(b);
    } else if (bird.firstElementChild.dataset.anchor !== s.mood) {
      bird.firstElementChild.replaceWith(pipArt(s.mood, 80, PIP_HEAD_BOX));
      pipDress(bird);
    }
    el.dataset.state = s.state;
    if (line.textContent !== s.line) line.textContent = s.line;
    if (s.state === "loading" || now.pending) return;  // still coming: what follows is the page loading, not news
    if (last !== null && s.line !== last) bubble[pipNews(s, now) ? "news" : "routine"]();
    last = s.line;
  };
  el.pipSay(state || { phase: "loading" });
  return el;
}
// Today's header. Returns { el, say(state), matching(n) }: n roles on Today, once the list has said.
function todayHead() {
  const line = n => todayLine(plain(greeting(new Date().getHours())), settings.companies.length, n);
  const head = heroHead("Today", "Your best-fit roles, ", "ranked and ready", line());
  const sub = head.querySelector("p.sub");
  const el = pipHead("today", head);
  return { el, say: el.pipSay, matching: n => { sub.textContent = line(n); } };
}
// What Pip says on each tab but Today, from the data the tab already has, as data: its usual pose (mood), its line while
// loading, what it couldn't load, and says(state) -> [mood, line, state?] for the drawn tab. Lines are 40 characters at
// most, warm whatever the news, and count only what they are given.
const pipCount = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const PIP_TABS = {
  // live, today (calls still ahead today), done (today's, once all are over), later, unset (no time yet)
  interviews: { mood: "focused", loading: "Checking your upcoming calls…", what: "your interviews", says: s =>
    s.live ? ["focused", "On a call now. You've got this!"]
    : s.today ? ["excited", `${s.today === 1 ? "One call" : `${s.today} calls`} today. You've got this!`]
    : s.done ? ["relaxed", "Today's calls are done. Breathe!"]
    : s.later ? ["focused", `${s.later} coming up. ${s.later === 1 ? "Time to get ready." : "One prep at a time."}`]
    : s.unset ? ["focused", `${pipCount(s.unset, "call")} to put a time on.`]
    : ["relaxed", "Nothing booked. Enjoy the calm!"] },
  // n (jobs queued), cleared (it had some, and the last was just handled), extraFailed
  queue: { mood: "eager", loading: "Fetching your queue…", what: "your queue", says: s =>
    s.extraFailed ? ["worried", "Some pay and advice didn't load.", "error"]
    : s.cleared ? ["celebrating", "Queue cleared. Nicely done!", "done"]
    : !s.n ? ["relaxed", "Room for your next good one."]
    : ["eager", s.n === 1 ? "1 job ready. Let's send it!" : `${s.n} jobs ready. One at a time!`] },
  // total, offers, move (your move), inProgress, awaiting
  applied: { mood: "hopeful", loading: "Fetching your applications…", what: "your applications", says: s =>
    !s.total ? ["hopeful", "Your first one starts the story."]
    : s.offers ? ["cheering", s.offers === 1 ? "An offer is in! Take a bow." : `${s.offers} offers are in! Take a bow.`]
    : s.move ? ["hopeful", s.move === 1 ? "1 move is yours. You've got this!" : `${s.move} waiting on you. Small steps!`]
    : s.inProgress ? ["cheering", `${s.inProgress} in progress. Keep it rolling!`]
    : s.awaiting ? ["hopeful", `${s.awaiting} awaiting a reply. Fingers crossed!`]
    : ["hopeful", "Onward! The next yes is out there."] },
  // all (applications ever), n (in the dates picked), decided (reached a person or rejected unseen), findings (that hold)
  insights: { mood: "curious", loading: "Crunching your numbers…", what: "your insights", says: s => ["curious",
    !s.all ? "Your first application starts the stats."
    : !s.n ? "Nothing applied in these dates."
    : s.findings ? (s.findings === 1 ? "One pattern stands out. Take a look!" : `${s.findings} patterns stand out. Take a look!`)
    : s.decided < 16 ? `${s.decided} decided so far. Keep going!`
    : `${pipCount(s.n, "application")}, read and counted.`] },
  // none (no company picked), jobs, inProgress, people (known there), open (to act on), watched
  company: { mood: "detective", loading: "Digging into the records…", what: "this company", says: s => ["detective",
    s.none ? "Which company shall we look into?"
    : s.inProgress ? `Case open: ${s.inProgress} in progress here!`
    : s.people ? `Clue: you know ${s.people === 1 ? "1 person" : `${s.people} people`} here!`
    : s.open ? `${pipCount(s.open, "open role")} to look into.`
    : s.jobs ? "Here's the whole story so far."
    : s.watched ? "Quiet here for now. I'll keep watch." : "Not watched yet. Add its board?"] },
  // rows (side by side), offers
  comps: { mood: "counting", loading: "Stacking up the numbers…", what: "the comparison", says: s => ["counting",
    !s.rows ? "Add a job and I'll start counting."
    : s.offers ? (s.offers === 1 ? "An offer on the table. Let's count!" : `${s.offers} offers on the table. Let's count!`)
    : s.rows === 1 ? "1 on the table. Add one to compare." : `Comparing ${s.rows} side by side.`] },
  // connections (some are in), companies (where you know someone)
  referrals: { mood: "waving", loading: "Looking for friendly faces…", what: "your referrals", says: s => ["waving",
    !s.connections ? "Hi! Bring your connections along."
    : !s.companies ? "No overlaps yet. Add someone you know."
    : s.companies === 1 ? "1 company with a friendly face!" : `You know people at ${s.companies} companies!`] },
  // section: resume (resume: one is set, fix: checks to fix, total), profile (done, total) or skills (jobs (matching),
  // resume (one is set), gaps (skills it doesn't show)) or roles (jobs (scored), best (the best-fitting kind), strong
  // (its average is a strong fit))
  coaching: { mood: "bookish", loading: "Opening your coaching notes…", what: "your coaching", says: s =>
    s.section === "profile" ? (s.total && s.done >= s.total ? ["celebrating", "Profile checklist done. Bravo!", "done"]
      : s.done ? ["watering", `${s.done} of ${s.total} done. Keep growing!`]
      : ["watering", "Small steps grow a strong profile."])
    : s.section === "skills" ? (!s.jobs ? ["studying", "Run a check below and I'll study up."]
      : !s.resume ? ["studying", "Add your resume and I'll compare."]
      : s.gaps ? ["studying", `${pipCount(s.gaps, "skill")} worth a look. Let's learn!`]
      : ["cheering", "Your resume covers them. Nice!"])
    : s.section === "roles" ? (!s.jobs ? ["studying", "Score a few jobs and I'll compare roles."]
      : s.strong ? ["cheering", `${s.best} fits you best. Nice!`]
      : ["studying", `${s.best} fits you best so far.`])
    : !s.resume ? ["bookish", "Add your resume and I'll read it."]
    : s.fix ? ["bookish", s.fix === 1 ? "1 thing to polish. You've got this!" : `${s.fix} things to polish. One at a time!`]
    : s.total ? ["trophy", "Your resume looks sharp. Nice!", "done"]
    : ["bookish", "Your resume is in. Let's take a look."] },
  // boards, scoring (left), pay: running now; attention (boards that need it); logsError
  activity: { mood: "busy", loading: "Opening the logbook…", what: "the activity", says: s =>
    s.logsError ? ["worried", "Some logs didn't load.", "error"]
    : s.boards ? ["busy", "I'm checking the boards right now."]
    : s.scoring ? ["busy", s.left ? `Scoring jobs: ${s.left} to go.` : "I'm scoring jobs right now."]
    : s.pay ? ["busy", "I'm looking up pay right now."]
    : s.attention ? ["worried", s.attention === 1 ? "1 board needs a little help." : `${s.attention} boards need a little help.`]
    : ["dozing", "All quiet. I'll wake up for news."] },
  // companies (watched), dirty (unsaved changes), saving, saved, error (the save didn't go through)
  settings: { mood: "tinkering", loading: "Opening the toolbox…", what: "your settings", says: s =>
    s.error ? ["worried", "That didn't save. The reason's below.", "error"]
    : s.saving ? ["tinkering", "Tucking your changes in."]
    : s.dirty ? ["tinkering", "Unsaved changes. Press Save settings."]
    : s.saved ? ["cheering", "Saved. Nice tuning!", "done"]
    : ["tinkering", !s.companies ? "Add a few companies and I'll look."
      : `Watching ${s.companies === 1 ? "1 company" : `${s.companies} companies`}. Tune away!`] },
  // the welcome card: empty (set up before, no companies now), step (of the first-run questions, from 0), with a pose
  // for each of those
  welcome: { mood: "waving", loading: "Hi, I'm Pip! Let's set things up.", what: "the welcome", says: s => [
    ["waving", "detective", "hopeful", "tinkering"][s.step || 0] || "waving",
    s.empty ? "Hi! Shall I find some companies for you?" : s.step ? ["", "Thanks. Now, what should I look for?",
      "I'm finding companies hiring for you.", "Last bit, and it's all optional."][s.step] || "Nearly there."
      : "Hi, I'm Pip! Let's set things up."] },
};
// What Pip says on a tab, given what the tab knows: {mood, state, line}. state: "loading", "error" (a worried Pip), else
// how it is drawn. s.phase "loading" or "failed" comes before the tab's data.
function pipLine(name, s) {
  if (name === "today") return pipSays(s);
  const tab = PIP_TABS[name];
  if (s.phase === "loading") return { mood: tab.mood, state: "loading", line: tab.loading };
  if (s.phase === "failed") return { mood: "worried", state: "error", line: `I couldn't load ${tab.what}.` };
  const [mood, line, state = "quiet"] = tab.says(s);
  return { mood, state, line };
}
// The welcome card: Pip waving beside what it says (a title, a text and what follows).
function welcomeCard(state, ...kids) {
  const said = pipLine("welcome", state);
  return h("div", { class: "card welcome with-pip" }, h("div", { class: "pip-hello" }, pipButton(said.mood, 108, PIP_HEAD_BOX)),
    h("div", {}, h("div", { class: "pip-top" }, h("div", { class: "pip-say" }, h("span", { class: "pip-line" }, said.line), muteButton())), kids));
}
// What Pip says on Today, from what the page already knows, the most pressing thing first: {mood, state, line}.
// state: phase ("loading", "failed", else drawn), had (jobs the list came with), total (jobs still on Today), shown (the
// cards in view: today's picks, or every match), picks (they are today's picks), fresh (how many of those are new),
// pending ("pay" or "worth": the order waits for it), extraFailed, checking, checkError, unchecked (the boards never
// checked), arrived (new jobs a check just found), scoring ({running, left, error}) and paceMet. Lines stay short
// (40 characters at most): the bubble they're in doesn't grow.
function pipSays(s) {
  const say = (mood, state, line) => ({ mood, state, line });
  const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  if (s.phase === "loading") return say("reading", "loading", "Fetching today's jobs…");
  if (s.phase === "failed") return say("worried", "error", "I couldn't load today's jobs.");
  if (s.checkError) return say("worried", "error", "The last board check failed.");
  if (s.scoring?.error && !s.scoring.running) return say("worried", "error", "Fit scoring stopped.");
  if (s.extraFailed) return say("worried", "error", "Some pay and advice didn't load.");
  if (s.pending) return say("reading", "reading", s.pending === "worth" ? "Working out what each is worth…" : "Looking up pay…");
  if (s.arrived) return say("ready", "new", `${count(s.arrived, "new job")} just came in!`);
  const noun = s.picks ? "pick" : "job", n = count(s.shown, noun);
  const left = s.scoring?.running ? s.scoring.left : 0;
  if (left) return say("reading", "reading", s.shown ? `${n} waiting. Still reading ${left}.` : `Still reading postings: ${left} to go.`);
  if (s.checking) return say("reading", "reading", s.shown ? `${n} waiting. Checking for more…` : "Checking the boards for new jobs…");
  if (!s.total) {
    if (s.had) return say("celebrating", "done", "All caught up. Nicely done!");
    return say("waiting", "quiet", s.unchecked ? "No check yet: try Check for new jobs." : "Nothing to review right now.");
  }
  if (!s.shown) return say("curious", "quiet", "Nothing matches these filters.");
  if (s.paceMet) return say("celebrating", "done", "Today's pace is met. Nicely done!");
  if (s.fresh) return say("ready", "new", s.fresh >= s.shown ? `${count(s.shown, `new ${noun}`)} waiting!` : `${n} waiting, ${s.fresh} of them new!`);
  return say("waiting", "quiet", `Nothing new. ${n} still waiting.`);
}
// An empty state with Pip: the mascot, a warm headline, one plain line and the one next step (a button, or nothing).
function livelyEmpty(mood, title, text, action) {
  return h("div", { class: "empty lively" }, pipButton(mood), h("h2", {}, title), h("p", {}, text), action);
}
// The Queue's next step, the same in its two empty states: queueing happens on Today.
const findJobsButton = () => h("button", { class: "btn primary", type: "button", onclick: () => go("today") }, icon("search", 14), "Find jobs on Today");

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function fmtDay(day, today) {
  if (!day) return "";
  const [y, m, d] = day.split("-").map(Number);
  return `${MONTHS[m - 1]} ${d}` + (today && today.slice(0, 4) !== String(y) ? `, ${y}` : "");
}
// The day on this computer of one of the store's UTC stamps ("2026-11-26T03:13:00+00:00" is Nov 25 at 10 PM Eastern);
// a plain day comes back as it is, and anything unreadable gives "". Cutting a stamp with slice(0, 10) gives the UTC day.
function localDay(iso) {
  const s = String(iso || "").trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
  const d = new Date(s);
  if (!s || isNaN(d)) return "";
  const p = n => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
function dayDiff(day, today) { return Math.round((Date.parse(day) - Date.parse(today)) / 86400000); }
function relDay(day, today) {
  const n = dayDiff(day, today);
  return n === 0 ? "today" : n === 1 ? "tomorrow" : n === -1 ? "yesterday" : n > 0 ? `in ${n} days` : `${-n} days ago`;
}
function addDays(day, n) { return new Date(Date.parse(day) + n * 86400000).toISOString().slice(0, 10); }

// jobwatch was restarted since this page loaded, so its token is a new one: load the page again to get it (once,
// not in a loop if the reload doesn't help).
function staleToken() {
  try {
    const last = Number(sessionStorage.getItem("jobwatch-reloaded")) || 0;
    if (Date.now() - last < 30000) return;
    sessionStorage.setItem("jobwatch-reloaded", String(Date.now()));
  } catch { return; }
  toast("jobwatch restarted: reloading the page…");
  setTimeout(() => location.reload(), 800);
}
// The watchlist file as /api/settings last gave it. Every save of settings sends it back, so a save from a page
// that read before the file changed is refused instead of writing its old values over the change.
let settingsFile = null;
// How long a load waits for its answer before it stops and says so in place, with Retry (seconds): a request lost
// (jobwatch restarted while it was on its way) or stuck must never count seconds forever. Tab reads take seconds; on
// a busy Mac, a minute or two. (`let`, so a test can shorten them.)
let tabReadTimeout = 180, partReadTimeout = 60, lookupTimeout = 120;
const timeoutWords = s => s >= 120 ? `${Math.round(s / 60)} minutes` : `${s} second${s === 1 ? "" : "s"}`;
// `timeout` (seconds): give up after it with a plain error (not an AbortError: the caller shows it with Retry).
async function api(path, body, raw, signal, timeout) {
  const opts = { method: body === undefined && !raw ? "GET" : "POST", headers: { "X-Jobwatch-Token": TOKEN }, signal };
  const saving = path === "/api/settings" && body !== undefined && !raw;
  if (raw) { opts.body = raw; }
  else if (body !== undefined) {
    opts.body = JSON.stringify(saving && settingsFile ? { ...body, file_version: settingsFile } : body);
    opts.headers["Content-Type"] = "application/json";
  }
  const limit = timeout ? AbortSignal.timeout(timeout * 1000) : null;
  if (limit) opts.signal = signal ? AbortSignal.any([signal, limit]) : limit;
  const late = () => !!limit?.aborted && !signal?.aborted;
  let r, data;
  try {
    r = await fetch(path, opts);
    data = await r.json().catch(e => { if (late()) throw e; return { error: `HTTP ${r.status}` }; });
  } catch (e) {
    if (late()) throw Object.assign(new Error(`jobwatch didn't answer in ${timeoutWords(timeout)}. It may be busy, or it restarted: try again.`), { code: "timeout" });
    throw e;
  }
  if (r.status === 403 && /wrong token/.test(data.error || "")) staleToken();
  if (r.ok && data.file_version) settingsFile = data.file_version;  // settings, and the saves that write the file too
  if (saving && r.status === 409) {  // the file changed since the page read it: read it again, then show why
    try { settings = await api("/api/settings"); } catch { /* the next read will */ }
  }
  if (!r.ok) throw Object.assign(new Error(data.error || `HTTP ${r.status}`), { code: data.code });  // code: a name to key on
  if (opts.method === "POST" && !QUIET_POSTS.test(path)) memo.clear();  // an action changed something: no stale copy of any tab
  return data;
}

// -- progressive loading: a tab draws its shell (head, tiles, placeholders) at once and fills each part as its
// data lands; a revisited tab shows its last data at once and refreshes behind it; a tab left behind can't draw.
const memo = new Map();   // path -> { data, json }: the last answer of each tab's calls
const QUIET_POSTS = /^\/api\/(pay|advice|find|chat|contact|brief)\b/;  // lookups that change nothing a tab shows
let tabCtl = null;
const abortError = () => new DOMException("this tab was left", "AbortError");
const isAbort = e => !!e && e.name === "AbortError";
// Called when a tab opens: whatever the tab before it still waits on is dropped.
function abortTab() {
  tabCtl?.abort();
  abortWaits();  // (its loading panel goes with it: one panel at a time)
  tabCtl = new AbortController();
  main.removeAttribute("data-shell");
  refreshing = 0; refreshFailed = false; reconnecting = 0; reconnectTry = 0;
  showUpdating();
}
// A read that can't reach jobwatch at all (it is still starting, or was just restarted: the browser says "Failed to
// fetch") is tried again after 2s, 4s, 8s, 8s and 8s before it counts as failed; the pill below counts the seconds
// meanwhile. An answer of any kind, an error too, is not retried: jobwatch is up and said what it said.
const RETRY_AFTER = [2, 4, 8, 8, 8];
let reconnecting = 0, reconnectTry = 0;   // reads waiting to try again, and the latest try number among them
const pause = (seconds, signal) => new Promise((resolve, reject) => {
  const timer = setTimeout(resolve, seconds * 1000);
  signal.addEventListener("abort", () => { clearTimeout(timer); reject(abortError()); }, { once: true });
});
async function reaching(call, signal) {
  let counted = false;
  try {
    for (let n = 0; ; n++) {
      try { return await call(); }
      catch (e) {
        if (!(e instanceof TypeError) || signal.aborted) throw e;
        if (n >= RETRY_AFTER.length) throw new Error("jobwatch isn't answering. It may still be starting: try again in a moment.");
      }
      if (!counted) { counted = true; reconnecting++; }
      reconnectTry = Math.max(reconnectTry, n + 1);
      showUpdating();
      await pause(RETRY_AFTER[n], signal);
    }
  } finally {
    if (counted && !signal.aborted) { reconnecting--; if (!reconnecting) reconnectTry = 0; showUpdating(); }
  }
}
// The "Updating…" pill: shown while any part drawn from its last data is being fetched again, and, when one of those
// couldn't be, "Couldn't refresh this tab" with Retry, until the next try.
// While it shows, its seconds count on the shared spinner clock (one ticker, kept across redraws, stopped at zero).
let refreshing = 0, refreshFailed = false, updatingStop = null;
const updatingTick = h("span", {});
function showUpdating() {
  const el = document.getElementById("updating");
  const busy = refreshing > 0 || reconnecting > 0;
  const failed = refreshFailed && !busy;
  el.hidden = !busy && !failed;
  el.classList.toggle("failed", failed);
  fill(el, failed ? ["Couldn't refresh this tab", h("button", { class: "btn ghost", onclick: () => render() }, "Retry")]
    : reconnecting ? [h("i"), `Can't reach jobwatch yet (it may be starting). Trying again, try ${reconnectTry} of ${RETRY_AFTER.length}… `, updatingTick]
    : refreshing ? [h("i"), "Updating… ", updatingTick] : null);
  if (busy && !updatingStop) updatingStop = spinnerClock(updatingTick, { say: reconnecting ? "Reconnecting" : "Updating" });
  if (!busy && updatingStop) { updatingStop(); updatingStop = null; }
}
// What a tab's renderer uses to load: `get` (cancelled when the tab is left), `shell` (draw the head and placeholders now),
// `swr` (draw the last data at once if there is any, then the fresh copy when it differs) and `live`.
function loadCtx() {
  const ctl = tabCtl || (tabCtl = new AbortController());
  const load = loads;  // (the tab load this is for: a late call of an older one ends nothing of a newer)
  const ctx = {
    live: () => !ctl.signal.aborted,
    // The tab's cards are drawn and what still comes (their pay and advice) fills in behind them: the tab's own ring and
    // seconds in the header stop now, not when the last call lands.
    drawn: () => { if (load === loads && ctx.live()) endLoading(); },
    has: path => memo.has(path),
    kept: path => memo.get(path)?.data,  // the last answer for the path, if the tab has one
    get: path => reaching(() => api(path, undefined, undefined, ctl.signal, tabReadTimeout), ctl.signal),
    // The tab's loading panel (waitScreen: a progress bar, the seconds and a job-hunt tip, shown only if the load is slow).
    // Put its `node` on the page after the head. None when the tab's last answer for `path` is kept: it draws at once.
    // Leave it to the tab's own swr calls (which hold it up to its minimum time before they draw) and call `finish(ok)`
    // when the tab is drawn for good or can't be.
    waits: [],
    wait(title, { kind, path, expected = 8 } = {}) {
      if (path && memo.has(path)) return null;
      const w = waitScreen(kind, { title, expected });
      ctx.waits.push(w);
      return w;
    },
    hold: () => Promise.all(ctx.waits.map(w => w.settle())),
    // Draws the page now, its parts still placeholders, and returns `place`: call it before filling a part (it does
    // nothing the second time). A refresh of the tab already open keeps what's drawn until its data lands (no flash
    // of placeholders): there `place` is what draws it, at the first part.
    shell(...kids) {
      let done = false;
      const place = () => { if (!done && ctx.live()) { done = true; put(...kids); } };
      if (!main.classList.contains("quiet")) { place(); main.dataset.shell = "1"; }
      return place;
    },
    // Runs `draw(data)` for the last answer (if any), then for the fresh one unless it's the same. A failed refresh
    // leaves what's shown and offers Retry; with nothing shown it throws, for the caller to say so inline. url: what
    // to ask for, when it says more than the path the answer is kept under.
    async swr(path, draw, url = path) {
      const hit = memo.get(path);
      if (hit?.fresh) { hit.fresh = false; draw(hit.data); return hit.data; }  // read just now (refreshLive)
      // (a tab refreshing itself, as Activity does, stays quiet: the pill is for opening a tab on its last data)
      const counted = !!hit && !main.classList.contains("quiet");
      if (hit) draw(hit.data);
      if (counted) { refreshing++; showUpdating(); }
      const done = failed => {  // (a tab left meanwhile reset the count)
        if (!counted || !ctx.live()) return;
        refreshing--; refreshFailed ||= failed; showUpdating();
      };
      let data;
      try { data = await ctx.get(url); }
      catch (e) {
        if (isAbort(e)) throw e;
        if (!hit) { await ctx.hold(); throw e; }  // (the panel stays its minimum time before the error replaces it)
        done(true);
        return hit.data;
      }
      if (!ctx.live()) throw abortError();
      const json = JSON.stringify(data);
      memo.set(path, { data, json });
      if (memo.size > 24) memo.delete(memo.keys().next().value);
      done(false);
      if (!hit) { await ctx.hold(); if (!ctx.live()) throw abortError(); }  // (the panel stays its minimum time before the page replaces it)
      if (!hit || hit.json !== json) draw(data);
      return data;
    },
  };
  return ctx;
}
// A part that couldn't load, inline where it goes, with a way to try again; the rest of the page stays.
function partError(err, retry, what = "this part") {
  return h("div", { class: "card part-error", role: "alert" }, h("b", {}, `Couldn't load ${what}.`),
    h("span", { class: "small muted" }, err.message || String(err)), h("button", { class: "btn", onclick: retry }, "Retry"));
}
// A tab with one data call: its head and placeholders at once, the page when the data lands (the last data first on a
// revisit), and where it can't come an inline Retry in place of the placeholders, the head still there.
async function dataTab(ctx, path, { head, bar, skeleton, what, draw, kind }) {
  const host = h("div", {}, skeleton);
  const wait = ctx.wait(`Loading ${what}`, { kind, path });  // the loading panel, if it is slow
  const place = ctx.shell(head, bar, wait?.node, host);  // bar: a tab's own controls, which stay if the data can't come
  try { await ctx.swr(path, d => { place(); draw(d); }); wait?.finish(true); }
  catch (e) {
    wait?.finish(false);
    if (isAbort(e)) throw e;
    place();
    head.pipSay?.({ phase: "failed" });
    fill(host, partError(e, () => render(), what));
  }
}
// Placeholders the size of the real thing.
const skelCard = () => h("div", { class: "card skel-card", "aria-hidden": "true" },
  ["t", "m", "w", "s", "b"].map(c => h("div", { class: "skel " + c })));
const skelCards = (n = 6) => h("div", { class: "cards grid-cards top-aligned", "aria-hidden": "true" }, Array.from({ length: n }, skelCard));
const skelHero = (n = 4) => h("div", { class: "hero", "aria-hidden": "true" }, Array.from({ length: n },
  () => h("div", { class: "stat skel-stat" }, h("div", { class: "skel" }, ), h("div", { class: "skel" }))));
const skelRows = (n = 5) => h("div", { "aria-hidden": "true" }, Array.from({ length: n }, () => h("div", { class: "skel skel-row" })));
const skelPanel = () => h("div", { class: "panel", "aria-hidden": "true" }, h("div", { class: "skel" }), h("div", { class: "skel s" }), h("div", { class: "skel" }));

