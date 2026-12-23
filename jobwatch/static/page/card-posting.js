"use strict";
// Read posting met a bot check ("prove you are human"): the card offers to get past it, and reads the posting then.
// jobwatch never answers a check itself: the person does, in one of two places.
//  - Their own browser, where the posting usually opens without a fuss (a real browser passes most checks unseen). The
//    extension can't read a company's page by itself (it has no access to other sites), so the person clicks its icon
//    there and presses Save this posting; the server's "posting-saved" event fills this card in. Needs the extension,
//    and the job's own link (the page is matched to the job by it).
//  - A browser window of jobwatch's own (POST /api/posting/solve, asked how it goes each second): the way without the
//    extension, or when the person prefers it. Some sites' checks don't let a program-driven browser through.
// One window at a time (the server's Solver): many blocked cards never open a stream of windows. Paste the text stays.
const POSTING_WAITERS = new Map();  // job key -> what to do when its posting comes from the person's own browser
const OWN_BROWSER_WAIT_S = 300;     // as long as jobwatch's own window waits (challenge.WAIT)
function botCheckPass(job, box, done, say, given = "") {
  const url = (given || "").trim() || job.url;
  let host;
  try { host = new URL(url).hostname.replace(/^www\./, ""); } catch { return; }
  // the person's browser can send the text back only through the extension, and only for the job's own link
  const bridge = document.documentElement.dataset.jobwatchBridge === "1" && url === job.url;
  const status = h("div", { class: "bot-wait", role: "status", hidden: true });
  const mine = h("button", { class: bridge ? "btn primary" : "btn", type: "button",
    title: bridge ? "Opens the posting in a new tab of your browser. Pass the check there if it asks, then click the jobwatch " +
      "extension's icon and press Save this posting: this card fills in and the job is scored."
      : "Opens the posting in a new tab of your browser. With the jobwatch browser extension its text comes back by itself; " +
      "without it, copy the text from there into Paste the text instead." }, icon("external", 13), "Open in my browser");
  const own = h("button", { class: bridge ? "btn" : "btn primary", type: "button",
    title: "Opens the posting in a browser window of jobwatch's own (not your browser). Pass the check there, then jobwatch " +
      "reads the posting, closes the window and scores the job." }, icon("lock", 13), "Use a jobwatch window");
  const acts = h("div", { class: "bot-acts" }, bridge ? [mine, own] : [own, mine]);
  const panel = h("div", { class: "bot-pass" },
    h("div", { class: "bot-head" }, h("span", { class: "bot-ico" }, icon("lock", 16)),
      h("span", {}, h("b", {}, host), " asks visitors to prove they are human. Pass its check yourself and jobwatch reads the posting then.")),
    acts, status);
  fill(box, panel);
  // the waiting line: a spinner, the words and the seconds, a hint under it, and Cancel
  const waiting = (line, hint, cancel) => {
    acts.hidden = true;
    say("");
    const note = typeof line === "string" ? busyNote(line, { since: Date.now() }) : line;
    fill(status, h("div", { class: "bot-line" }, typeof line === "string" ? h("span", { class: "busy-spin", "aria-hidden": "true" }) : null, note), hint ? h("div", { class: "bot-hint" }, hint) : null,
      h("div", {}, h("button", { class: "btn ghost", type: "button", onclick: cancel }, icon("x", 13), "Cancel")));
    status.hidden = false;
    return note;
  };
  const back = (error) => {  // to the offer again, with what went wrong under it until the next try
    POSTING_HELD.delete(job.key);
    status.hidden = true;
    fill(status);
    acts.hidden = false;
    if (error) say(error, "error");
  };
  const read = (r, how) => {  // the posting is saved: the card changes as after any Read posting
    toast(readToast(r));
    releasePosting(job.key, () => done(r, how));
  };
  mine.onclick = () => {
    window.open(safeUrl(url), "_blank", "noopener");
    if (!bridge) return say(`Opened ${host} in a new tab. Copy the posting's text from there into Paste the text instead.`, "ok");
    holdPosting(job.key);
    let timer = 0;
    // the server tells this page when the posting comes (a "posting-saved" event) only while it is asked to wait
    api("/api/posting/await", { key: job.key }).catch(e => { end(true); back(e.message); });
    const end = (quiet = false) => {
      POSTING_WAITERS.delete(job.key); clearTimeout(timer); note.stop?.();
      if (!quiet) api("/api/posting/await", { key: job.key, stop: true }).catch(() => {});
    };
    const note = waiting("Waiting for the posting from your browser…",
      `On ${host}'s tab: pass the check if it asks, then click the jobwatch icon and press Save this posting.`,
      () => { end(); back(""); });
    timer = setTimeout(() => { end(); back(`Nothing came from your browser in ${OWN_BROWSER_WAIT_S / 60} minutes, so nothing was read. Try again, or paste the text instead.`); },
      OWN_BROWSER_WAIT_S * 1000);
    POSTING_WAITERS.set(job.key, r => { end(true); read(closedRead(r), "extension"); });
  };
  own.onclick = async () => {
    let s;
    try { s = await api("/api/posting/solve", { key: job.key, ...(url !== job.url ? { url } : {}) }); }
    catch (e) { return back(e.message); }
    holdPosting(job.key);
    const line = h("span", { class: "bot-progress" }, s.line);
    waiting(h("span", { class: "busy-note" }, h("span", { class: "busy-spin", "aria-hidden": "true" }), line),
      "jobwatch only watches the window: whatever the check asks, you do it there.",
      () => api("/api/posting/solve/cancel", { key: job.key }).catch(() => {}));
    try {
      while (s.stage !== "done") {
        await new Promise(r => setTimeout(r, 1000));
        s = await api(`/api/posting/solve?key=${encodeURIComponent(job.key)}`);
        line.textContent = s.line;
      }
    } catch (e) { return back(e.message); }
    if (!s.ok) return back(s.said);
    read(s, "window");
  };
}

// A job from a LinkedIn alert: opens its LinkedIn page in a new tab (jobwatch never reads linkedin.com itself). There,
// the extension's "Open the company's posting" presses LinkedIn's Apply button, and the company's page fills the job in.
function linkedinButton(job) {
  if (!/^https?:\/\/([\w-]+\.)?linkedin\.com\/jobs\//i.test(job.url || "")) return null;
  return h("a", { class: "btn", href: job.url, target: "_blank", rel: "noopener",
    title: "Open the job on LinkedIn. With the jobwatch browser extension, click its icon there and choose \"Open the " +
      "company's posting\" to get to the company's own page for it." }, "Open on LinkedIn ↗");
}

// A job from a LinkedIn or Indeed alert: those sites show a posting only to a signed-in browser, so jobwatch can't read it.
// This opens it in a new tab with #rp-read (readMarker) in the address; the jobwatch browser extension (which reads nothing
// there otherwise) copies the posting's text to jobwatch and closes the tab. Back here, the card fills in.
const BROWSER_POSTING = /^https?:\/\/([\w-]+\.)?(linkedin\.com\/jobs\/view\/|indeed\.com\/(m\/)?(viewjob|rc\/clk))/i;
// With the extension's page bridge (chrome-extension/page-bridge.js marks <html data-jobwatch-bridge>) the posting opens
// in a tab behind this one, so the person keeps their place, and `done(answer)` updates just this card when it is read.
// Without it the tab opens in front, and coming back redraws the page where it was. This page is served by the latest
// jobwatch and must work with any extension version (a Web Store release lags): the bridge also says what the extension
// can do (<html data-jobwatch-caps="readInBackground">, set once it answers a ping; an older extension answers with an
// empty list), and an extension that still says "unknown message" to the request is treated the same way. Both end in
// the tab opening in front, with a one-time hint to update or reload the extension.
const readWaiting = new Map(); // job key -> what to do with the extension's answer
window.addEventListener("message", e => {
  if (e.source === window && e.data?.type === "jobwatch:read-posting-done") readWaiting.get(e.data.key)?.(e.data);
});
const OLD_EXTENSION = /unknown message/i; // what an extension without the request answers
const EXTENSION_HINT = "Update or reload the jobwatch extension to read in the background.";
// The address marker the extension reads by: a neutral one (LinkedIn's and Indeed's scripts can read the address) when
// the extension says it knows it, else the older one, which every extension version reads
function readMarker() {
  const caps = document.documentElement.dataset.jobwatchCaps;
  return caps && caps.split(" ").includes("neutralMarker") ? "#rp-read" : "#jobwatch-read";
}
function readsInBackground() {
  const d = document.documentElement.dataset;
  if (d.jobwatchBridge !== "1") return false;
  return d.jobwatchCaps === undefined || d.jobwatchCaps.split(" ").includes("readInBackground"); // no answer yet: try it
}
function extensionHintOnce() {  // the hint, once per browser session: "" after that
  try {
    if (sessionStorage.getItem("readHintShown")) return "";
    sessionStorage.setItem("readHintShown", "1");
  } catch { /* no storage: say it each time */ }
  return " " + EXTENSION_HINT;
}
// keepStaying: a score's own redraw, not a refresh, so the cards staying on Today stay (renderToday reads it, before
// its first await).
async function redrawInPlace(keepStaying = false) {
  const y = window.scrollY;
  staying.keep = keepStaying === true;
  const drawn = render();
  staying.keep = false;
  await drawn;
  window.scrollTo(0, y);
}
// What Read posting says when it's done. A posting found closed (the site's banner, a 404 or 410, the board's mark) is
// not scored: the server says so in not_scored ({code, text, said}), and the toast leads with it.
const readToast = r => r.not_scored ? `Read it: ${r.not_scored.said}.` : r.said;
// An extension from before 0.13.3 reports `closed` but drops not_scored on its way to this page: a posting it found
// closed was still not scored (the server never does), so say so the same way instead of "scoring it now".
const closedRead = r => r.not_scored || !r.closed ? r : { ...r, not_scored: { code: "closed",
  text: "Closed: not scored. Press Score to score it anyway.",
  said: `the posting is closed (${new Date().toLocaleDateString("en-US", { month: "short", day: "numeric" })}), so it was not scored` } };
// A read that scores (the job is open) leaves the card "scoring now"; one that found it closed leaves the reason, and
// the card's Score button, which scores it anyway
// job key -> the server's "read-finished" for it, with when the page heard it
const READ_FINISHED = new Map();
function afterRead(job, r, how = "") {
  // the server said this read ended with no score coming (it can arrive before the extension's own answer)
  const fin = READ_FINISHED.get(job.key);
  if (!r.not_scored && fin && Date.now() - fin.at < 60000 && fin.code) r = { ...r, not_scored: fin };
  READ_FINISHED.delete(job.key);
  if (r.not_scored) job.unscored = { code: r.not_scored.code,
    text: r.not_scored.said ? `Read: ${r.not_scored.said}` : r.not_scored.text };
  else if (job.fit && !job.fit.stale) job.unscored = null;  // its score came first (a card held while it read)
  else if (r.has_text && r.scoring === false && how !== "form" && !job.fit)
    job.unscored = { code: "unscored", text: "Read: the posting was saved but not scored. Press Score to score it." };
  else if (r.has_text) job.unscored = how === "form" && !r.scoring ? { code: "queued", text: "Posting added: in line to score" }
    : { code: "scoring", text: "Posting read: scoring it now…" };
}
function readButton(job, done) {
  if (!BROWSER_POSTING.test(job.url || "")) return null;
  const site = /indeed/i.test(job.url) ? "Indeed" : "LinkedIn";
  const b = h("button", { class: "btn primary", title: `Open the posting on ${site} in a new tab (you need to be signed in). ` +
      "The jobwatch browser extension reads its text, gives it to jobwatch and closes the tab." }, "Read posting ↗");
  // The way every extension version reads: the tab opens in front, reads itself and closes; coming back redraws in place.
  const openInFront = (hint = false) => {
    window.open(safeUrl(job.url.split("#")[0] + readMarker()), "_blank", "noopener");
    toast(`Opened on ${site}. The extension reads the posting and closes the tab: come back here.` + (hint ? extensionHintOnce() : ""));
    window.addEventListener("focus", () => setTimeout(() => readCardAfterFocus(job), 1500), { once: true });
  };
  b.onclick = () => {
    if (!done || !readsInBackground()) return openInFront(document.documentElement.dataset.jobwatchBridge === "1" && !!done);
    b.disabled = true;
    const stop = buttonBusy(b, "Reading…", { usual: "read" });
    holdPosting(job.key);  // the score can come before the extension's answer: the card waits for it
    readWaiting.set(job.key, r => {
      readWaiting.delete(job.key);
      stop(r.ok);
      b.disabled = false;
      b.textContent = "Read posting ↗";
      if (!r.ok) {
        POSTING_HELD.delete(job.key);
        if (OLD_EXTENSION.test(r.error || "")) return openInFront(true);
        return toast(`Couldn't read the posting: ${r.error}`);
      }
      r = closedRead(r);
      toast(readToast(r));
      releasePosting(job.key, () => done(r));
    });
    window.postMessage({ type: "jobwatch:read-posting", key: job.key, url: job.url.split("#")[0] }, location.origin);
  };
  return b;
}

// `drawn(job)`: told as well after a read or a score, by a view that shows the job beside its card (Quick triage)
function scoreButton(job, canScore, card = j => todayCard(j, canScore, 0), drawn = null) {
  if (job.fit && !job.fit.stale) return null;
  const redraw = j => {
    document.getElementById("job-" + j.key)?.replaceWith(card(j));  // (gone if its tab was left)
    drawn?.(j);
  };
  if (job.unscored?.code === "no_text")
    return [postingControls(job, async (r, how) => {  // read in the background: this card alone changes
      // jobwatch scores a job as soon as its posting is read (whatever scoring.auto says): the card waits for the
      // "score" event (listenForEvents), or "score-failed". A text added by hand waits in the scorer's line. A posting
      // found closed is not scored: afterRead leaves the reason, and the card's advice is asked for again (it was
      // drawn before the read: "Score it first" is not what a closed posting's card says).
      afterRead(job, r, how);
      const code = job.unscored?.code, closedRead = ["closed", "checking"].includes(code);
      if (r.closed) Object.assign(job, { closed_state: "closed", closed: new Date().toISOString() });
      else if (closedRead) Object.assign(job, { closed_state: code, closed: job.closed || new Date().toISOString() });
      if (leaveIfShut(job)) return;
      if (closedRead) Object.assign(job, (await fetchAdvice([job.key]))[job.key] || {});
      redraw(job);
    }), linkedinButton(job), unscoredNote(job)];
  if (!canScore || NO_SCORE_BUTTON.includes(job.unscored?.code)) return unscoredNote(job);
  // Two buttons, one handler and one label: the bottom row's "Score" and the card's corner one (jobCard puts that one
  // where the empty score slot was and drops the bottom one). A press on a card turns the score's place into the
  // scoring ring; with no card around it the button itself says "Scoring…".
  const title = "Compare this posting with your resume (can take a while)";
  // A closed posting is not scored on its own: Score is a small secondary "Score anyway" (it forces the one call)
  const anyway = ["closed", "checking"].includes(job.unscored?.code), word = anyway ? "Score anyway" : undefined;
  const idle = () => actLabel("score", word);
  const b = actButton("score", { title, ...(anyway ? { class: "small secondary" } : {}) }, word);
  const corner = actButton("score", { class: "score-corner" + (anyway ? " small secondary" : ""), title }, word);
  const run = async () => {
    // one clock for the run, so a score that comes back teaches the estimate for the next one once
    b.disabled = corner.disabled = true;
    const key = "score-button:" + job.key;
    const stop = corner.isConnected ? ringInPlace(corner.parentElement, key)
      : buttonBusy(b, SCORING_WORD, { key, usual: "score", short: true });
    try {
      job.fit = await api("/api/score", { key: job.key });
      stop(true);
      Object.assign(job, (await fetchAdvice([job.key]))[job.key] || {});  // the card is drawn again from `job`
      stayHold(job.key, job.fit);  // on Today, a score under the fit filter keeps the card (drawn with its chip)
      redraw(job);
    } catch (e) {
      stop();
      b.disabled = corner.disabled = false;
      b.replaceChildren(...idle()); toast(e.message);
    }
  };
  b.onclick = corner.onclick = run;
  b.corner = corner;
  return [b, unscoredNote(job)];
}

// "Snooze": not a no, only not while another role at the same company is unsettled. The job comes back to the queue
// when those settle, or after store.SNOOZE_DAYS (many companies never say no). `act(status, label)` marks it. Offered
// when an application there is in progress, and on every card whose bottom line says to hold off (that one may wait
// on roles you only queued). No button when there's nothing to wait for.
const SNOOZE_LIMIT = "3 weeks";
function waitingWords(on) {
  const queued = on.filter(a => a.status === "queued").length;
  if (on.length === 1) return queued ? `the ${on[0].title} role you queued there` : `your ${on[0].title} application`;
  if (queued === on.length) return `the ${on.length} roles you queued there`;
  return queued ? `the ${on.length} other roles there you queued or applied to` : `your ${on.length} applications there`;
}
function snoozeButton(job, act) {
  const on = job.waiting_on || [];
  const wanted = job.verdict?.call === "hold" || on.some(a => a.status !== "queued");
  if (!on.length || !wanted || closedState(job) === "closed" || job.status === "snoozed") return null;
  const what = waitingWords(on), settled = on.length === 1 ? "is settled" : "are settled";
  return actButton("snooze", { title: `Set it aside until ${what} ${settled}. It comes back to your queue ` +
      `then, or in ${SNOOZE_LIMIT} if there's no news.`,
    onclick: () => act("snoozed", `😴 Snoozed: ${job.title}. Back in your queue when ${what} ${settled}, or in ${SNOOZE_LIMIT}.`) });
}
// A card for an opening your application already has (the same req or posting id, not posted again since): nothing
// on it queues, applies or skips. The next check folds the two into one entry.
function appliedAlready(job) {
  const d = job.duplicate_of;
  return !!d && d.strong && !d.reposted && !d.back && APPLIED.includes(d.status) && !APPLIED.includes(job.status);
}

// Opens the application form in a new tab, after a look that the posting is still open (apply-check.js); `then` runs
// once it opens, e.g. queueing the job. The jobwatch browser extension fills the form there and records it when it's
// submitted.
function applyButton(job, then) {
  if (closedState(job) === "closed" || !(job.apply_url || job.url)) return null;
  const href = job.apply_url || job.url, hold = jobHold(job.note), where = aggregatorTip(job, href);
  return actButton("apply", { href, target: "_blank", rel: "noopener", class: hold ? "later held" : null,
    "aria-label": "Apply (opens the application form in a new tab)",
    title: hold ? `This job is on hold: ${hold.text}`
      : where ? `${where}.` + (isManual(job) ? " Add its link under Details to apply there." : "")
      : "Open the application form. With the jobwatch browser extension, " +
        "click its icon there to fill the form; it marks the job applied when you submit.",
    onclick: e => {
      const link = e.currentTarget;
      // the browser extension (if there is one) learns which job the tab about to open is for, whatever host its form moves to
      if (e.button === 0) window.postMessage({ type: "jobwatch:apply-pressed", key: job.key }, location.origin);
      if (!hold) return applyChecked(job, e, link, then);
      e.preventDefault();
      askHold(hold, href, go => applyChecked(job, go, link, then));
    },
    onauxclick: e => {
      if (hold) e.preventDefault();
      else if (e.button === 1) window.postMessage({ type: "jobwatch:apply-pressed", key: job.key }, location.origin);
    } });
}

