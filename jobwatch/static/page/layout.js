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
  // jobs (matching), resume (one is set), gaps (skills it doesn't show)
  skills: { mood: "studying", loading: "Reading what the jobs ask for…", what: "your skills", says: s =>
    !s.jobs ? ["studying", "Run a check below and I'll study up."]
    : !s.resume ? ["studying", "Add your resume and I'll compare."]
    : s.gaps ? ["studying", `${pipCount(s.gaps, "skill")} worth a look. Let's learn!`]
    : ["cheering", "Your resume covers them. Nice!"] },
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
  // the tip is the panel's focal point, right under the title; the bar and its seconds sit below it, quieter. Pip holds
  // on to the top edge, to the side, and reads along.
  const heading = h("p", { class: "wait-title" }, title), secs = h("span", {}), of = h("span", {});
  if (chat) count.append(secs, of);
  const el = h("div", { class: "wait-screen", role: "group", "aria-label": title, hidden: true },
    chat ? [h("div", { class: "wait-head" }, h("span", { class: "wait-dot", "aria-hidden": "true" }), heading), line,
      h("div", { class: "wait-foot" }, bar, count)]
      : [pipButton("peeking", 92), heading, line, bar, count], note ? h("p", { class: "wait-note" }, note) : null, tick);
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

let toastTimer;
// tone: "win" for good news, "onward" for a no or a skip, nothing for the rest (see .toast[data-tone]).
function toast(text, undo, tone, label = "Undo", ms = 6000) {
  const t = document.getElementById("toast");
  document.getElementById("toastText").textContent = plain(String(text));
  t.dataset.tone = tone || "";
  const b = document.getElementById("toastUndo");
  b.textContent = label;
  b.style.display = undo ? "" : "none";
  b.onclick = async () => { t.style.display = "none"; await undo(); };
  t.style.display = "flex";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.style.display = "none"; }, ms);
}

// -- delight: small celebrations for real progress. All of it stays still under "reduce motion".

const CONFETTI = ["#5a5cf2", "#a24af0", "#10b981", "#f59e0b", "#3b82f6", "#ec4899", "#22d3ee"];

// Paper confetti from an element (or the top of the screen), drawn on a throwaway canvas.
function confetti(from, { count = 90, power = 1 } = {}) {
  if (REDUCED || artOff()) return;
  const canvas = h("canvas", { style: "position:fixed;inset:0;pointer-events:none;z-index:30" });
  const dpr = devicePixelRatio || 1, W = innerWidth, H = innerHeight;
  canvas.width = W * dpr; canvas.height = H * dpr; canvas.style.width = W + "px"; canvas.style.height = H + "px";
  document.body.append(canvas);
  const ctx = canvas.getContext("2d"); ctx.scale(dpr, dpr);
  const r = from && from.getBoundingClientRect ? from.getBoundingClientRect() : { left: W / 2, top: H * .25, width: 0, height: 0 };
  const ox = r.left + r.width / 2, oy = r.top + r.height / 2;
  const bits = Array.from({ length: count }, () => {
    const a = -Math.PI / 2 + (Math.random() - .5) * Math.PI * 1.1, v = (6 + Math.random() * 9) * power;
    return { x: ox, y: oy, vx: Math.cos(a) * v, vy: Math.sin(a) * v, w: 5 + Math.random() * 6, h: 8 + Math.random() * 8,
      rot: Math.random() * 6, vr: (Math.random() - .5) * .4, color: CONFETTI[Math.floor(Math.random() * CONFETTI.length)],
      round: Math.random() < .3 };
  });
  const start = performance.now(), life = 1800 + 400 * power;
  (function frame(now) {
    const t = now - start;
    ctx.clearRect(0, 0, W, H);
    ctx.globalAlpha = Math.max(0, 1 - Math.max(0, t - life * .6) / (life * .4));
    for (const b of bits) {
      b.vx *= .985; b.vy = b.vy * .985 + .32; b.x += b.vx; b.y += b.vy; b.rot += b.vr;
      ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.rot); ctx.fillStyle = b.color;
      if (b.round) { ctx.beginPath(); ctx.arc(0, 0, b.w / 2, 0, 7); ctx.fill(); }
      else ctx.fillRect(-b.w / 2, -b.h / 2, b.w, b.h * Math.abs(Math.cos(b.rot * 2)) + 2);
      ctx.restore();
    }
    if (t < life) requestAnimationFrame(frame); else canvas.remove();
  })(start);
}

// Slide a card out and close the gap it leaves.
async function leave(el, dir = 1) {
  if (!el) return;
  if (REDUCED) return el.remove();
  if (el.tagName === "TR") {  // a table row only fades: its height isn't its own to close
    await el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, easing: "ease-out", fill: "forwards" }).finished;
    return el.remove();
  }
  const hgt = el.offsetHeight;
  await el.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateX(${dir * 48}px) scale(.98)` }],
    { duration: 260, easing: "cubic-bezier(.4,0,1,1)", fill: "forwards" }).finished;
  await el.animate([{ height: hgt + "px", marginTop: "12px", marginBottom: "12px", paddingTop: "18px", paddingBottom: "16px" },
    { height: "0px", marginTop: "0px", marginBottom: "0px", paddingTop: "0px", paddingBottom: "0px" }],
    { duration: 220, easing: "ease-out", fill: "forwards" }).finished;
  el.remove();
}

// Numbers roll up from zero when a page opens.
function countUp(el, n) {
  if (REDUCED || !n || main.classList.contains("quiet")) { el.textContent = Number(n).toLocaleString(); return; }
  const start = performance.now(), dur = 700 + Math.min(600, n * 4);
  (function frame(now) {
    const k = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - k, 3);
    el.textContent = Math.round(n * eased).toLocaleString();
    if (k < 1) requestAnimationFrame(frame);
  })(start);
}

function bump(el) { if (!el || REDUCED) return; el.classList.remove("bump"); void el.offsetWidth; el.classList.add("bump"); }

// A job search is mostly waiting and hearing no, so the page stays on the person's side: every step they take gets
// a kind word, and every no gets put in its place. One picked at random, so it doesn't read like a form letter.
const pick = list => list[Math.floor(Math.random() * list.length)];
const CHEERS = ["Nice work!", "Another one out the door.", "That's momentum. Keep going!", "Shot taken. Good luck!",
  "One step closer.", "You showed up. That's the hard part."];
const cheer = () => pick(CHEERS);
const QUEUED = ["Good pick.", "Worth a shot.", "This one could be it.", "Nice find."];
const SKIPPED = ["Onward.", "Not the one. Next!", "Saving room for a better fit.", "Good filter."];
const PASSED = ["Their loss. Onward.", "Their loss: someone else will say yes.", "Not your fit, not your fault. Next!",
  "Every no clears the way for the right yes.", "It stings, and it says nothing about what you're worth."];
// The toast for an application moved to a stage, from its card, its table row or its gone-quiet bar.
function stageWords(company, to) {
  return {
    screening: `📞 ${company} wants to talk. Nice!`, interviewing: `🎯 Interviewing at ${company}. You've got this.`,
    offer: `🥂 An offer from ${company}! Congratulations!`, rejected: `🌱 ${company} passed. ${pick(PASSED)}`,
    withdrawn: `Withdrawn from ${company}. Good call: your time is worth protecting.`,
    closed: `${company}: marked closed by the company.`,
    applied: `${company}: back to applied.` }[to] || `${company}: marked ${to}.`;
}
const TONES = { applied: "win", queued: "win", screening: "win", interviewing: "win", offer: "win",
  rejected: "onward", withdrawn: "onward", closed: "onward", skipped: "onward", snoozed: "onward" };

// The day's hello on Today, by the local hour.
// The greeting ends in an emoji, so a dash joins it to the line, not a full stop.
function todayLine(hello, companies, matching) {
  const watched = companies === 1 ? "company you watch" : `${companies} companies you watch`;
  return matching === 0 ? `${hello} — no roles waiting from the ${watched}.` : `${hello} — new roles at the ${watched}, best fit first.`;
}
function greeting(hour) {
  return hour < 5 ? "Burning the midnight oil 🌙" : hour < 12 ? "Good morning ☀️" : hour < 17 ? "Good afternoon 🌤️"
    : "Good evening 🌆";
}

function showError(where, err) {
  where.replaceChildren(h("div", { class: "card error" }, String(err.message || err)));
}

// approx: worked out from a job site's "2 weeks ago", not a date the posting gives
function age(days, approx) {
  if (days === null || days === undefined) return "";
  return days === 0 ? "posted today" : `posted ${approx ? "about " : ""}${days}d ago`;
}
// The youngest a posting can be, in days: its age, or for one with no posting date the whole days since jobwatch
// first saw it (`ingested`): it can't have been posted after that. Posted within goes by this (Job.least_age_days).
function leastAge(job) {
  if (job.age_days != null) return job.age_days;
  const at = Date.parse(job.ingested);
  return Number.isNaN(at) ? null : Math.max(0, Math.floor((Date.now() - at) / 86400000));
}
// A card's "date unknown", for a posting that gives no date (age_days null; a list that sends no age says nothing).
function undated(job) {
  if (job.age_days !== null) return null;
  const days = leastAge(job);
  return h("span", { class: "posted undated", title: "Posting date unknown: the posting gives none." +
    (days === null ? "" : ` jobwatch first saw it ${exactTime(job.ingested)}` +
      (days ? `, so it is at least ${days} day${days === 1 ? "" : "s"} old` : "") + ", and Posted within goes by that.") },
    "date unknown");
}

// "just now", "12 min ago", "2 h ago", "3 days ago", from an ISO time.
function ago(iso) {
  const min = Math.max(0, (Date.now() - new Date(iso).getTime()) / 60000);
  if (min < 1) return "just now";
  if (min < 60) return `${Math.round(min)} min ago`;
  if (min < 48 * 60) return `${Math.round(min / 60)} h ago`;
  return `${Math.round(min / 1440)} days ago`;
}

// "8 AM", "2:30 PM": the time of day of an ISO time, on the hour without the minutes.
function clock(iso) {
  const t = new Date(iso);
  return t.toLocaleTimeString(undefined, { hour: "numeric", ...(t.getMinutes() ? { minute: "2-digit" } : {}) });
}
// "Dec 2, 2026, 9:14 AM": an ISO time as this computer's date and time; a plain day stays a day, anything else is "".
function exactTime(iso) {
  const s = String(iso || "").trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return fmtDay(s) + `, ${s.slice(0, 4)}`;
  const d = new Date(s);
  return !s || isNaN(d) ? ""
    : d.toLocaleString("en-US", { year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

// Where a job came from (the server's `sources`, every way it was seen, the first one first: see origin.py) and when
// jobwatch ingested it, which is not when it was posted. One icon and one colour per kind of source; two ways are
// named and any more counted. The tooltips have each with its exact local date and time.
const SOURCE_LOOK = { board: ["building", "--tip-green"], alert: ["bell", "--tip-orange"], list: ["layers", "--tip-sky"],
  hn: ["chat", "--tip-rose"], vc: ["trendup", "--tip-violet"], link: ["link", "--tip-indigo"],
  pasted: ["clip", "--tip-teal"], hand: ["pencil", "--tip-teal"], you: ["pencil", "--tip-teal"] };
const SOURCES_NAMED = 2;
const sourcesSaid = list => list.map(s => `${s.label}: ${exactTime(s.at) || "time not kept"}`).join("\n");
// What each kind of source means, in plain words: first in its chip's tooltip ("alert" and "list" look alike).
const SOURCE_MEANS = { board: "read from the job board itself", alert: "from a job-alert email",
  list: "read from a list page open in your browser", hn: "from a post in Hacker News' monthly \"Who is hiring?\" thread",
  vc: "from a venture fund's board of the companies it backs", link: "you added it by its link",
  pasted: "you pasted the posting in", hand: "you typed it in", you: "you added it" };
const sourceMeans = s => `${s.label}: ${SOURCE_MEANS[s.kind] || SOURCE_MEANS.you}.`;
function sourceChips(job) {
  const all = job?.sources || [];
  if (!all.length) return [];
  const tip = `Where jobwatch saw this job:\n${sourcesSaid(all)}`;
  return [all.slice(0, SOURCES_NAMED).map(s => {
    const [ico, color] = SOURCE_LOOK[s.kind] || SOURCE_LOOK.you;
    return h("span", { class: "src", "data-kind": s.kind, style: `--sc:var(${color})`, title: `${sourceMeans(s)}\n\n${tip}` },
      icon(ico, 12), h("span", { class: "src-name" }, s.label));
  }), all.length > SOURCES_NAMED ? h("span", { class: "src-more", title: tip }, `+${all.length - SOURCES_NAMED}`) : null]
    .flat().filter(Boolean);
}
function originLine(job) {
  const chips = sourceChips(job), when = exactTime(job?.ingested);
  if (!chips.length && !when) return null;
  return h("div", { class: "origin" }, chips, when ? h("span", { class: "ingested",
    title: `Ingested ${when}: when jobwatch first recorded this job. The posting's own date is separate.` },
    icon("clock", 12), `Ingested ${/^\d{4}-\d{2}-\d{2}$/.test(job.ingested) ? when : ago(job.ingested)}`) : null);
}
// "a", "a and b", "a, b and c".
function listed(items, word = "and") { return items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} ${word} ${items.at(-1)}`; }

// A job whose board's hosted job pages are offline: where to apply instead (the server's link_note).
function linkNote(job) {
  return job.link_note ? h("div", { class: "warns linknote" }, h("b", {}, "Link: "), job.link_note) : null;
}

function people(list, most = 3) {
  const names = list.slice(0, most).map(p => (p.position ? `${p.name} (${p.position})` : p.name) +
    (p.why ? ` — ${p.why}` : ""));
  return names.join("; ") + (list.length > most ? ` and ${list.length - most} more` : "");
}

// Whom to ask for a referral, or not to: use/skip/clear, with a few words about the person (the Referrals tab, and
// "Don't use" on a job card). `who` is the person's key.
async function rateContact(who, verdict, note) {
  return api("/api/referrals/rate", { who, verdict, note: note || "" });
}
// "Won't suggest NAME. Undo", for 8 seconds, every time someone is set to Don't use: Undo puts them back as they were
// (before: { verdict, note }); then(): what to redraw.
function skippedToast(p, before, then) {
  toast(`Won't suggest ${p.name}.`, async () => {
    try { await rateContact(p.key, before.verdict || "clear", before.note); } catch (e) { toast(e.message); return; }
    await then();
  }, "onward", "Undo", 8000);
}

// Whom to look for when you know nobody there (known: how many people you know there now).
const referralLink = (job, known = job.contacts.length) =>
  link(job.find_referral, known ? "more on LinkedIn ↗" : "Find someone who can refer you ↗");
// The people you know at a company, ONE PERSON TO A LINE (people you chose to ask first, then the strongest ties): name,
// role, why, the note you gave them (muted, quoted), and at the line's end a ★ for someone you chose to ask first and
// "Don't use" to stop suggesting them. Under the list: "+N more" and the way to find someone else, on a line of their own.
// The same list everywhere. `owner`: a job (key, contacts, find_referral) or the Company tab's view (no key). `most`: the
// rows shown before "+N more" (a card shows three, Details all); "+N more" opens the job's Details, or with `inPlace` (the
// Company tab, which has the room, and any list without a job) shows the rest there. `full`: rows that wrap and breathe (Details, the Company tab), else a card's slim rows,
// each cut at the line's end with the whole text on hover. `head`: a "You know 3 people here" line, for where nothing else
// says who they are. `extra`: more for the line under the list ("Who to contact" on a card).
// "Don't use" takes the row out in place: the next person takes its place, the count follows, nothing else is drawn
// again, and Undo puts the row back where it was.
function peopleList(owner, { most = Infinity, full = false, head = false, inPlace = false, extra = [] } = {}) {
  const gone = new Set();
  let cap = most;
  const root = h("div", { class: "know" });
  const dontUse = (p, row) => h("button", { class: "dont", type: "button", "aria-label": `Don't use ${p.name}`,
    title: "Never suggest this person: hidden from \"You know\" lines and referral drafts (undo right after, or in the Referrals tab under Not suggested)",
    onclick: async () => {
      try { await rateContact(p.key, "skip", p.note); } catch (e) { toast(e.message); return; }
      const at = owner.contacts.filter(c => !gone.has(c)).indexOf(p), held = row.contains(document.activeElement);
      gone.add(p);
      draw(held ? at : null);
      if (root.closest("#dialog")) detailsDirty = true;  // closing Details draws the page behind it again
      skippedToast(p, { verdict: p.verdict, note: p.note }, () => { gone.delete(p); draw(); });
    } }, "Don't use");
  const person = p => {
    const text = (p.position ? `${p.name} (${p.position})` : p.name) + (p.why ? ` — ${p.why}` : "");
    const row = h("div", { class: "person", role: "listitem", "data-who": p.key || null },
      h("span", { class: "ptext", title: text + (p.note ? ` “${p.note}”` : "") },
        h("span", { class: "pname" }, p.name),
        p.position ? h("span", { class: "prole" }, ` (${p.position})`) : null,
        p.why ? h("span", { class: "pwhy" }, ` — ${p.why}`) : null,
        p.note && !full ? h("span", { class: "pnote" }, ` “${p.note}”`) : null));
    const star = p.verdict === "use" ? h("span", { class: "pstar", title: "You chose to ask this person first", "aria-label": "Ask first" },
      "★", h("span", { class: "pstar-w" }, " Ask first")) : null;
    if (star || p.key) row.append(h("span", { class: "pctl" }, star, p.key ? dontUse(p, row) : null));
    // a full row's note has the row's whole width, under the name and the controls
    if (p.note && full) row.append(h("span", { class: "pnote" }, `“${p.note}”`));
    return row;
  };
  // `focusAt`: the place in the list to hand the keyboard to after a row went (the one now in its place, else the last)
  function draw(focusAt = null) {
    const live = owner.contacts.filter(p => !gone.has(p)), rows = live.slice(0, cap), rest = live.length - rows.length;
    const here = inPlace || !owner.key, open = here ? () => { cap = Infinity; draw(); } : () => openDetails(owner.key);
    const bits = [rest > 0 ? h("button", { class: "pmore-open", type: "button", onclick: open,
        title: here ? "Show everyone you know there" : "Everyone you know there, in the job's details" }, `+${rest} more`) : null,
      owner.find_referral !== undefined ? referralLink(owner, live.length) : null, ...extra].filter(Boolean);
    root.className = "know" + (full ? " full" : "");
    fill(root,
      head && live.length ? h("div", { class: "know-head" }, icon("users", 14), `You know ${plural(live.length, "person", "people")} here`) : null,
      rows.length ? h("div", { class: "plist" + (full ? " full" : ""), role: "list" }, rows.map(person)) : null,
      bits.length ? h("div", { class: "pmore know-more" }, rows.length ? null : icon("users", 14),
        bits.flatMap((b, i) => i ? [" · ", b] : [b])) : null);
    if (focusAt !== null) {
      const buttons = root.querySelectorAll("button.dont");
      (buttons[Math.min(focusAt, buttons.length - 1)] || root.querySelector(".know-more a, .know-more button"))?.focus();
    }
  }
  draw();
  return root;
}

function fitClass(score) { return score >= 75 ? "hi" : score >= 50 ? "mid" : "lo"; }
function fitWord(score) { return score >= 85 ? "Excellent fit" : score >= 75 ? "Strong fit" : score >= 50 ? "Fair fit" : "Weak fit"; }

// Who made a score (score.scorer_label): "claude-sonnet-5-5", or "Qwen3.5-9B-MLX-4bit (local)".
function scorerLabel(by) {
  const [backend, ...rest] = by.split(":"), model = rest.join(":");
  return backend === "local" && model ? `${model.split("/").pop()} (local)` : model || backend;
}
// Why a score is stale, for a tooltip: it was made under an older resume (stale_why "older_resume": it stays as made
// until you decide, see the scores note), or you marked it stale (it is scored again). Same words as scorestate.wording.
function staleNote(fit) {
  if (!fit || !fit.stale) return "";
  if (fit.stale_why !== "marked") return "scored under an older resume";
  return "marked stale" + (fit.stale_at ? ` on ${String(fit.stale_at).slice(0, 10)}` : "") + (fit.stale_reason ? `: ${fit.stale_reason}` : "");
}
// key: the job's, for its Rescore button and so a new score from /events can take this one's place. `stay`: the fit
// filter a card kept on Today fell under (see STAYING): a chip says so beside the ring. The ring carries the number
// and the colour; the fit word ("Excellent fit") is its title and aria-label, so colour is never the only signal.
// worth: the job's Worth it score (comps.worth, once the list's extra part has come), a muted line under must-haves.
// resume: the job's resume score (once the list's extra part has come), a second small badge beside must-haves.
// What changed the must-haves count since the score was made: degrees your profile meets (fit.reconciled) and
// personality traits a resume can't show (fit.soft_traits, softtraits.py), both left to the server. The ring's number is
// the score as made: it still holds the traits.
function countNote(fit) {
  const notes = [fit.must_haves_total === 0 ? "The posting lists no must-haves: every requirement it names is a nice-to-have, " +
      "so the fit score rests on those alone, and a high one does not mean every required skill is met. Read the posting." : null,
    fit.reconciled ? `Reconciled with your profile: ${fit.reconciled.join("; ")}` : null,
    fit.soft_traits ? `Not counted, a trait a resume can't show: ${fit.soft_traits.join("; ")} (the fit score was made with it)` : null];
  return notes.filter(Boolean).join(". ") || null;
}
function fitBox(fit, key, stay = 0, worth = null, docs = null) {
  if (!fit) return null;
  // A posting that lists no must-haves (every requirement it names is a nice-to-have) scores on those alone: a 100 there is
  // not "every required skill met", so the card says so in words instead of "must-haves 0/0" and "Excellent fit".
  const s = Math.round(fit.score), none = fit.must_haves_total === 0, word = none ? "No must-haves found" : fitWord(s);
  // Two parts: .fitring (the ring and the model that scored it, the card header's right-most column) and .fitstats
  // (must-haves, Worth it and the notes: light lines a job card puts under its title, with the chips)
  return h("div", { class: "fitbox scored" + (fit.stale ? " stale" : "") + (key && RESCORING.has(key) ? " rescoring" : ""),
                    "data-fit": key || null,
                    title: `${none ? `${s}/100 on nice-to-haves only` : `${word}: ${s}/100`}` +
                      (fit.stale ? ` (stale: ${staleNote(fit)})` : "") +
                      (fit.scored_by ? `, scored by ${scorerLabel(fit.scored_by)}` : "") +
                      (fit.fallback ? ` as a fallback (${fit.fallback})` : "") + `, read: ${contextRead(fit)}` },
    h("div", { class: "fitring" },
      h("div", { class: `ring ${fitClass(s)}`, style: `--p:${s}` },
        h("span", { role: "img", "aria-label": `Fit ${s} out of 100, ${word}` }, s),
        fit.stale ? h("i", { class: "stale-badge" + (fit.stale_why === "marked" ? " marked" : ""), title: staleNote(fit),
                             role: "img", "aria-label": staleNote(fit) }, icon("clock", 12)) : null,
        key ? rescoreButton(key) : null),
      scorerTag(fit), localCheck(fit)),
    h("div", { class: "fitstats" },
      stay ? stayChip(s, stay) : null,
      h("small", { class: fit.reconciled || fit.soft_traits ? "reconciled" : null, "data-reconciled": fit.reconciled ? "1" : null,
                   "data-soft-traits": fit.soft_traits ? "1" : null, "data-no-must-haves": none ? "1" : null,
                   title: countNote(fit) },
        // in words when the posting lists none: a bare 0/0 reads as a failure, or as nothing to check
        none ? "no must-haves found" : `must-haves ${fit.must_haves_met}/${fit.must_haves_total}`),
      worthLine(worth),
      docs,
      storyMust(fit)));
}

// The badges of what is kept for a job: its resume score and its last ATS check, side by side. A job card keeps the
// place even while it is empty (:empty hides it), so a check run on the page puts its badge there at once (setAts;
// `keep` puts the new check on the record the card is drawn from, so a redraw shows it too).
function docBadges(rs, ats, key, compact = false, keep = null) {
  const box = h("span", { class: "docscores" + (compact ? " compact" : ""), "data-docs": key });
  const draw = () => fill(box, resumeBadge(rs, key, compact), atsBadge(ats, key));
  box.setAts = now => { keep?.(now); ats = now; draw(); };
  box.setScore = now => { rs = now; draw(); };
  draw();
  return box;
}
const jobDocs = job => docBadges(seenJob(job).resume_score, job.prepare?.ats, job.key, false,
  now => { job.prepare = { ...job.prepare, ats: now }; });
const appDocs = a => docBadges(seenJob(a).resume_score, a.ats, a.key, true, now => { a.ats = now; });
// A new ATS result goes to every place on the page that shows this job's badges, and to its Prepare button's dot.
function showAts(key, now) {
  document.querySelectorAll(`.docscores[data-docs="${CSS.escape(key)}"]`).forEach(el => el.setAts(now));
  document.querySelectorAll(`.prepare-go[data-prep="${CSS.escape(key)}"]`).forEach(el => el.mark?.());
}
// The record each job's badges were last drawn from, by key: what a dialog opened by key alone heads itself with.
const JOB_HEADS = new Map();
function seenJob(job) {
  if (job?.key && job.title) JOB_HEADS.set(job.key, job);
  return job;
}
// A dialog about one job is headed by that job, laid out like its card: logo, title at top left, company under it, then
// place, pay and the posting's link; at the right the dialog's own name as a small label, the fit ring and Close.
function jobHead(job, label, close) {
  const fit = job.fit_info || (typeof job.fit === "object" ? job.fit : null), s = fit?.score == null ? null : Math.round(fit.score);
  const tag = h("span", { class: "jh-label" }, label);
  const el = h("div", { class: "sd-head job-head" },
    monogram(job.company),
    h("div", { class: "jh-id" },
      h("h2", {}, job.title),
      h("div", { class: "jh-meta" }, h("b", {}, job.company), placeItem(job.locations || []),
        job.pay || job.told_pay || job.est_pay ? cardPay(job) : null,
        job.url ? link(job.url, "Posting ↗") : null)),
    tag,
    s == null ? null : h("div", { class: "jh-fit" }, h("div", { class: `ring ${fitClass(s)}`, style: `--p:${s}` },
      h("span", { role: "img", "aria-label": `Fit ${s} out of 100` }, s)), "fit"),
    closeButton(close));
  el.setLabel = word => { tag.textContent = word; };
  return el;
}
// A resume score that has just come in goes to the same places.
function showResumeScore(key, now) {
  document.querySelectorAll(`.docscores[data-docs="${CSS.escape(key)}"]`).forEach(el => el.setScore(now));
}
// The last ATS check kept for a job (prepare.saved_ats): "Keywords 7/12" (x of y real keywords; its color from the score,
// must-haves counting double), "older" once the posting or the resume has changed since. Nothing without a check or for
// a posting that names no keywords. It opens the keyword pass. Never a percentage to pass: no ATS has one.
function atsBadge(ats, key) {
  if (!ats || ats.score == null) return null;
  const f = atsFigures(ats), day = String(ats.at || "").slice(0, 10);
  return h("button", { class: `rscore ats ${fitClass(ats.score)}` + (ats.older ? " older" : ""), type: "button", "data-atsb": key,
    title: `Keyword pass: ${f.found} of the posting's ${f.total} real keywords in the resume's text` +
      (f.must[1] ? `, must-haves ${f.must[0]} of ${f.must[1]}` : "") + (day ? `, checked ${fmtDay(day)}` : "") +
      (f.todo ? `; ${f.todo} missing to decide on` : "") + (f.short ? `; ${f.short} hard requirement(s) you fall short of` : "") +
      ". It looks for the words the way an applicant tracking system's parser does; recruiters search by them, and there's " +
      "no score to pass. The resume score is a screener's judgement of what the resume shows." +
      (ats.older ? " Older: the posting or the resume has changed since." : "") + " Click for the keyword pass.",
    onclick: e => { e.stopPropagation(); openAts(key, ats); } },
    icon("search", 12), `Keywords ${f.found}/${f.total}`, ats.older ? h("small", {}, "older") : null);
}
// The kept check in a large dialog: the missing words, what would trip a parser, and Check again. Esc closes it.
function openAts(key, ats) {
  const back = document.activeElement;
  const shade = h("div", { class: "overlay story-shade ats-shade", style: "display:flex",
    onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog ats-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Keyword pass", tabindex: "-1" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    // back to the badge it was opened from (drawn again if the check was)
    (back?.isConnected ? back : document.querySelector(`[data-atsb="${CSS.escape(key)}"]`))?.focus();
  };
  const keys = e => { if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e); };
  document.addEventListener("keydown", keys, true);
  const panel = atsPanel({ key, prepare: { ats } }, true);
  panel.restore();
  const again = h("button", { class: "btn", type: "button", title: "Read the job's resume again and check it against the posting. " +
    "On this computer; nothing is changed." }, icon("refresh", 13), "Check again");
  again.onclick = async () => {
    const stop = buttonBusy(again, "Checking…", { usual: "ats" });
    again.disabled = true;
    const [state] = await panel.run();
    stop(state !== "err");
    again.disabled = false;
    fill(again, icon("refresh", 13), "Check again");
  };
  const job = JOB_HEADS.get(key);
  box.append(job ? jobHead(job, "Keyword pass", close)
    : h("div", { class: "sd-head" }, icon("search", 18), h("h2", {}, "Keyword pass"), closeButton(close)),
    h("div", { class: "sd-body" },
      h("p", { class: "muted small" }, "Which of the posting's real keywords the resume's text shows, read the way an applicant " +
        "tracking system's parser reads it, and what to do about each missing one."),
      panel.el, h("div", { class: "row", style: "margin-top:14px" }, again)));
  shade.append(box);
  document.body.append(shade);
  box.focus();
}

// A job's resume score (resumescore.py: a screener's read of the resume built for the job, kept with it): a small badge,
// "Resume 87" and the day. Nothing before one is kept, never a zero. It opens the job's details, where what the screener
// says is missing is listed (resumeScoreSection). `compact`: no day (an application's row).
function resumeBadge(rs, key, compact = false) {
  if (!rs || rs.score == null) return null;
  return h("button", { class: `rscore ${fitClass(rs.score)}`, type: "button", "data-rscore": key,
    title: `Resume score ${rs.score}/100: ${rs.met} of ${rs.total} must-haves seen` + (rs.date ? `, scored ${fmtDay(rs.date)}` : "") +
      (rs.by ? ` by ${scorerName(rs.by)}` : "") + ". Open the details to see what it says is missing.",
    onclick: e => { e.stopPropagation(); openDetails(key); } },
    icon("file", 12), `Resume ${rs.score}`, !compact && rs.date ? h("small", {}, fmtDay(rs.date)) : null);
}
// The Resume score section of a job's details: the score, who made it and when, the screener's summary, the must-haves
// it says the resume doesn't show (a real gap, one a guardrail says is true, is marked: don't add it) and the other
// requirements it only partly meets. Nothing when no score is kept.
function resumeScoreSection(j) {
  const r = j.package && j.package.resume_score;
  if (!r) return null;
  const s = Math.round(r.score), gaps = r.gaps || [], unmet = r.unmet || [];
  return h("div", { class: "rs-sec", "data-resume-score": s },
    h("div", { class: "d-head" }, icon("file", 14), "Resume score"),
    h("div", { class: "rs-top" },
      h("div", { class: `ring ${fitClass(s)}`, style: `--p:${s}` }, h("span", { role: "img", "aria-label": `Resume score ${s} out of 100` }, s)),
      h("div", { class: "rs-facts" },
        h("div", {}, h("b", {}, `${r.must_haves_met} of ${r.must_haves_total}`), " must-haves seen in the resume"),
        h("div", { class: "muted small" }, `Scored ${fmtDay(localDay(r.scored_at))}` + (r.scored_by ? ` by ${scorerName(r.scored_by)}` : "") +
          (r.version ? ` · version ${r.version}` : "")))),
    // why a scorer ahead of that one was left out or failed (resumechain.py)
    (r.passed_over || []).map(p => h("p", { class: "small rs-passed" }, icon("info", 13),
      h("span", {}, h("b", {}, `${p.scorer.startsWith("claude") ? "Claude" : scorerName(p.scorer)} didn't score it: `), p.why))),
    r.summary ? h("p", { class: "small muted" }, r.summary) : null,
    (r.flags || []).map(f => h("p", { class: "small error" }, f)),
    h("h5", {}, gaps.length ? "What the screener says is missing" : "The screener found every must-have"),
    gaps.length ? h("ul", {}, gaps.map(g => h("li", {}, g.gap,
      g.real ? h("span", { class: "rs-real", title: `A real gap, so don't add it to the resume: ${g.real}` }, "real gap") : null))) : null,
    unmet.length ? [h("h5", {}, "Requirements not fully met"),
      h("ul", {}, unmet.map(u => h("li", {}, h("span", { class: `rs-v ${u.verdict}` }, VERDICT[u.verdict] || u.verdict),
        u.id.replace(/_/g, " "), u.kind === "must_have" ? h("span", { class: "muted small" }, " · must-have") : null)))] : null);
}

// The kept ATS check in a job's details: its badge under a heading of its own. Nothing without one.
function atsSection(j) {
  if (!j.ats || j.ats.score == null) return null;
  return h("div", { class: "rs-sec ats-sec" }, h("div", { class: "d-head" }, icon("search", 14), "ATS check"),
    docBadges(null, j.ats, seenJob(j).key));
}

// Rescore: a small button on the ring opens a dialog of the models the score can be made again with (the scoring
// chain first). The job is scored in the background with the one picked and no other: the person chose it, so a
// failure is never handed to another scorer. While it runs the dialog shows the shared wait panel, naming the model,
// with its seconds; a failure is said there in plain words with the list again, to try again or pick another model
// (the score the job had stays). A model that can't score now (paused, or past a credit cap) says so on its row and
// can't be picked. Closing the dialog leaves the run going: its new score arrives on /events and takes the ring's place.
const RESCORING = new Set();  // jobs being scored again: their ring spins until the event comes
const RESCORE_HEARD = new Map();  // key -> the open dialog's ear for that job's score event, ({ kind, data })
const RESCORE_WHERE = { claude: "Claude API", agy: "agy", local: "this Mac" };
const RESCORE_EXPECT = { claude: 60, agy: 90, local: 120 };  // a run's seconds on the first visit, by backend
const rescoreName = c => c.model ? `${shortModel(c.model)} · ${RESCORE_WHERE[c.backend] || c.backend}` : RESCORE_WHERE[c.backend] || c.backend;
// a "backend:model" scored_by in the same words: "Gemini 3.8 Flash · agy"
const scorerName = by => { const [backend, ...rest] = (by || "").split(":"); return rescoreName({ backend, model: rest.join(":") }); };
function rescoreButton(key) {
  const b = h("button", { type: "button", class: "rescore-btn", title: "Score again with a model you pick",
    "aria-label": "Score again" }, icon("refresh", 12));
  b.onclick = e => { e.stopPropagation(); openRescore(key); };
  return b;
}
async function openRescore(key) {
  const shade = h("div", { class: "overlay rescore-shade", style: "display:flex" });
  const box = h("div", { class: "dialog rescore-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Score again" }, h("p", { class: "muted" }, busyNote("Loading the models…")));
  let wait = null;
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", esc);
    wait?.finish(false); RESCORE_HEARD.delete(key);  // the run goes on: the page hears its score all the same
    triageLive?.();  // Quick triage, under this dialog, says a run is on
  };
  const esc = e => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  shade.onclick = e => { if (e.target === shade) close(); };
  document.addEventListener("keydown", esc);
  shade.append(box);
  document.body.append(shade);
  let d;
  try { d = await api(`/api/rescore?key=${encodeURIComponent(key)}`); }
  catch (e) { fill(box, h("p", { class: "small error" }, e.message)); return; }
  const usable = c => c.ready && !c.paused;
  let picked = d.choices.find(c => usable(c) && `${c.backend}:${c.model}` !== d.scored_by) || d.choices.find(usable);
  const list = h("div", { class: "rescore-list", role: "radiogroup", "aria-label": "Model" });
  const draw = () => fill(list, d.choices.map(c => {
    const on = picked === c, now = `${c.backend}:${c.model}` === d.scored_by;
    const row = h("button", { type: "button", class: "rescore-pick" + (on ? " on" : "") + (c.paused ? " paused" : ""), role: "radio",
      "aria-checked": String(on), disabled: !usable(c),
      title: !c.ready ? `${c.backend} isn't set up here` : c.paused ? `Can't score now: ${c.paused}` : c.model },
      h("span", { class: "dot" }),
      h("span", { class: "pick-who" }, h("b", {}, shortModel(c.model)), h("span", { class: "muted small" }, ` · ${RESCORE_WHERE[c.backend] || c.backend}`),
        c.paused ? h("span", { class: "paused-why" }, icon("pause", 11), `Can't score now: ${c.paused}`) : null),
      h("span", { class: "tags" },
        c.role ? h("span", { class: "chip" }, c.role) : null,
        now ? h("span", { class: "chip on" }, "scored this") : null,
        h("span", { class: "cost " + c.backend }, c.cost)));
    row.onclick = () => { picked = c; draw(); };
    return row;
  }));
  draw();
  const head = h("div", { class: "row", style: "align-items:center" }, h("h2", { style: "flex:1;margin:0" }, "Score again"),
    closeButton(close, true));
  const failed = h("div", { class: "rescore-failed", role: "alert", hidden: true });
  const go = h("button", { class: "btn primary", type: "button" }, icon("refresh", 13), "Score again");
  const msg = h("span", { class: "small muted", role: "status" });
  go.disabled = d.running || !picked;
  const showList = () => fill(box, head,
    h("p", { class: "small muted" }, d.scored_by ? `Scored now by ${scorerLabel(d.scored_by)}${d.stale ? ` (stale: ${d.stale_note})` : ""}. ` +
      "Pick the model to score it again with; the new score replaces it." : "Pick the model to score it with."),
    failed, list,
    h("div", { class: "row", style: "margin-top:14px;align-items:center" }, go, msg));
  // The run, as the shared wait panel: the model's name, the seconds (since it began, for a dialog opened on a run
  // going on), a tip; then the dialog closes on its score, or shows why it failed above the list.
  const running = (c, since) => {
    const name = rescoreName(c);
    wait = waitScreen(`rescore-${c.backend}`, { title: `Scoring with ${name}`, inline: true, since,
      expected: RESCORE_EXPECT[c.backend] || 60, note: `Each call to the model gets up to ${d.timeout || 120} seconds.` });
    fill(box, head, h("p", { class: "small muted rescore-only" }, icon("lock", 12),
      `Only ${name} scores it. If it can't, this says why, and you pick again.`), wait.node,
      h("div", { class: "row", style: "margin-top:12px;align-items:center" },
        h("button", { class: "btn", type: "button", onclick: close }, "Close, keep it running"),
        h("span", { class: "small muted" }, "The new score shows on the page when it's done.")));
    RESCORE_HEARD.set(key, ({ kind, data }) => {
      RESCORE_HEARD.delete(key);
      wait.finish(kind === "score"); wait = null;
      if (kind === "score") return close();  // the ring, its toast and its note say the rest
      fill(failed, icon("alert", 15), h("span", {}, h("b", {}, data.why ? `${name} failed: ${data.why}.` : `${data.error}.`),
        d.scored_by ? " Try again, or pick another model; the score it had stays." : " Try again, or pick another model."));
      failed.hidden = false;
      picked = d.choices.find(x => x.backend === c.backend && x.model === c.model && usable(x)) || picked;
      d.running = false; go.disabled = !picked; fill(msg); draw(); showList();
      go.focus();
    });
  };
  go.onclick = async () => {
    go.disabled = true; msg.className = "small muted"; fill(msg, busyNote("Starting…"));
    try {
      await api("/api/rescore", { key, backend: picked.backend, model: picked.model });
      RESCORING.add(key);
      document.querySelectorAll(`[data-fit="${CSS.escape(key)}"]`).forEach(el => el.classList.add("rescoring"));
      failed.hidden = true;
      running(picked, Date.now());
    } catch (e) { msg.className = "small error"; msg.textContent = e.message; go.disabled = false; }
  };
  if (d.run) running(d.choices.find(c => c.backend === d.run.backend && c.model === d.run.model) || d.run, d.run.since * 1000);
  else showList();
}
// A line under the job's score on every card showing it (why a rescore failed, or which scorer made the score
// instead): muted, with an × to put it away. It stays until then, or the card is drawn again: a toast is easy to miss.
function cardNote(key, text, bad) {
  document.querySelectorAll(`[data-fit="${CSS.escape(key)}"]`).forEach(el => {
    el.querySelectorAll(".fit-note").forEach(n => n.remove());
    const note = h("div", { class: "small fit-note" + (bad ? " error" : ""), role: "status" }, h("span", {}, text),
      h("button", { type: "button", class: "note-x", title: "Dismiss", "aria-label": "Dismiss this note",
        onclick: e => { e.stopPropagation(); note.remove(); } }, icon("x", 11)));
    (el.querySelector(":scope > .fitstats") || el).append(note);
  });
}
// In Details, beside the score: why a fallback made it ("Sonnet 5.5 · agy was out of quota..."), kept with the score
// itself so it is there whenever Details opens, muted, with an × that puts it away for that score in this browser.
function fallbackNote(fit, key) {
  if (!fit?.fallback || !key) return null;
  const seen = `fallback-seen.${key}`, said = `${fit.scored_by}|${fit.fallback}`;
  if (remembered(seen, "") === said) return null;
  const note = h("div", { class: "small fallback-note", role: "note" }, icon("info", 13),
    h("span", {}, h("b", {}, `${scorerName(fit.scored_by)} stood in.`), ` The scorer before it couldn't: ${fit.fallback}`,
      localCheck(fit)),
    h("button", { type: "button", class: "note-x", title: "Dismiss", "aria-label": "Dismiss this note",
      onclick: () => { remember(seen, said); note.remove(); } }, icon("x", 11)));
  return note;
}
// A card with no score yet (a posting just read, being scored) has no rings to swap. On Today that card alone is drawn
// again (refreshTodayCard; `then[key]` is what the event itself said, for a server with no reason of its own yet).
// Elsewhere the page is drawn again, once for a burst of events, where it is.
let redrawTimer = 0;
function redrawUnscored(keys, then = {}) {
  const here = keys.filter(k => document.getElementById("job-" + k) && !document.querySelector(`[data-fit="${CSS.escape(k)}"]`));
  const alone = here.filter(k => tab === "today" && todayJobs.some(j => j.key === k));
  alone.forEach(k => refreshTodayCard(k, then[k]));
  if (here.length === alone.length) return;
  clearTimeout(redrawTimer);
  redrawTimer = setTimeout(() => redrawInPlace(true), 300);  // a score's own redraw: cards staying on Today stay
}

