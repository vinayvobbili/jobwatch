"use strict";
// The server can take a moment to answer a button on a card (Queue checks for a duplicate, an application keeps its
// posting), so the click shows at once: the card dims and pulses, its buttons are off (no second click) and the one
// pressed turns into a spinner with a word for what's happening. pending() returns the function that undoes it all,
// for when the request fails.
let lastAct = null;  // the button being clicked: handlers don't get the event, but this sees it first
document.addEventListener("click", e => {
  lastAct = e.target.closest?.(".btn") || null;
  setTimeout(() => { lastAct = null; });  // after the click's handlers have run (they read it before their first await)
}, true);
const BUSY = { queue: "Queuing…", apply: "Queuing…", skip: "Skipping…", snooze: "Snoozing…", applied: "Saving…",
  remove: "Removing…", hold: "Holding…" };
const SLOW_MS = 30000;  // a request that takes this long is called failed, so the card isn't stuck dimmed for good
const JOB_ROWS = ".card.job, tr.jrow";  // a job on Today or the Queue, as a card or a table row
function pending(card, btn = lastAct, text = "") {
  const buttons = card ? [...card.querySelectorAll("button, a.btn")] : btn ? [btn] : [];
  if (btn && !buttons.includes(btn)) btn = null;
  const was = buttons.map(b => [b, b.disabled]);
  card?.classList.add("pending");
  card?.setAttribute("aria-busy", "true");
  for (const b of buttons) {
    if (b.tagName === "BUTTON") b.disabled = true; else { b.setAttribute("aria-disabled", "true"); b.tabIndex = -1; }
  }
  let spin, label, before, tick, stop;
  if (btn) {
    const kind = [...btn.classList].find(c => c.startsWith("act-"))?.slice(4);
    label = btn.querySelector(".label") || btn;
    before = label.textContent;
    label.textContent = (text || BUSY[kind] || "Working…") + " ";  // a space, then the seconds
    spin = h("span", { class: "busy-spin", "aria-hidden": "true" });
    tick = h("span", {});  // the seconds, after the word (spinnerClock)
    btn.classList.add("busy");
    btn.prepend(spin);
    btn.append(tick);
    stop = spinnerClock(tick, { say: label.textContent.replace(/[….\s]+$/, ""), owner: btn });
  }
  return () => {
    card?.classList.remove("pending");
    card?.removeAttribute("aria-busy");
    for (const [b, off] of was) {
      if (b.tagName === "BUTTON") b.disabled = off; else { b.removeAttribute("aria-disabled"); b.removeAttribute("tabindex"); }
    }
    if (btn) { stop(); spin.remove(); tick.remove(); label.textContent = before; btn.classList.remove("busy"); }
  };
}
// api() that gives up after SLOW_MS (the request itself can't be taken back; the message says to look again).
const slowGuard = (call) => Promise.race([call, new Promise((_, no) => setTimeout(() => no(new Error(
  "The server didn't answer in time. Reload to see whether it went through.")), SLOW_MS))]);

// `undone`: also run after its Undo (an open dialog reads the job again). True once the mark is saved.
async function mark(job, status, note, label, undoStatus, undone) {
  const origin = document.activeElement;
  const row = document.getElementById("job-" + job.key);
  // a table row acted on from itself: the focus goes to the row that takes its place
  const beside = row?.tagName === "TR" && row.contains(origin) ? (row.nextElementSibling || row.previousElementSibling)?.id : null;
  const done = pending(row);
  let r;
  try { r = await slowGuard(api("/api/mark", { keys: job.keys || [job.key], status, note })); }
  catch (e) { done(); toast(e.message); return false; }
  if (r.warning) label = `${label}. ${r.warning}`;
  const card = document.getElementById("job-" + job.key);
  if (status === "applied") { confetti(origin); label = `🎉 Applied: ${job.title}. ${cheer()}`; drawPace(); }
  if (r.first_queued) firstQueuedCheer();
  await leave(card, status === "skipped" ? -1 : 1);
  STAYING.delete(job.key);  // a card kept after its score goes like any other: at once
  if (tab === "today") {
    todayJobs = todayJobs.filter(j => j.key !== job.key);
    if (todayJobs.length && !main.querySelector(JOB_ROWS)) drawToday();
    else sayToday();  // (one card fewer, or none left)
    if (status === "queued") refreshSiblings(job, todayJobs).then(changed => changed.length && drawToday({ keepStaying: true }));
  }
  if (tab === "queue") {
    queueJobs = queueJobs.filter(j => j.key !== job.key);
    queueRefresh();  // the numbers and the order's note: this job is gone
    if (queueJobs.length && (jobsView() === "table" || !main.querySelector(JOB_ROWS))) drawQueue();  // (a table renumbers)
  }
  refreshQueueCount();
  if (beside) document.getElementById(beside)?.querySelector(".sh-open")?.focus({ preventScroll: true });
  toast(label, undoStatus ? async () => {
    await api("/api/mark", { keys: job.keys || [job.key], status: undoStatus });
    render(); undone?.();
  } : null, TONES[status], "Undo", undoStatus ? 8000 : undefined);
  // (a queue with only held jobs left has no rows either, but isn't cleared: drawQueue has said so)
  if (!main.querySelector(JOB_ROWS) && (tab === "today" || (tab === "queue" && !queueJobs.length))) {
    const [title, text] = tab === "today"
      ? ["All caught up", "You've been through every match. New roles show up here when you check again."]
      : ["Queue cleared", "Every job you picked has been handled. Nicely done."];
    fill(main.querySelector(".cards") || main, tab === "queue"
      ? livelyEmpty("celebrating", title, text, findJobsButton())
      : h("div", { class: "empty done" }, h("div", { class: "big" }, "✨"), h("h2", {}, title), text));
    confetti(null, { count: 60, power: .8 });
  }
  return true;
}

// The recurring actions (Queue, Apply, Skip, Details, Score, Prepare, Snooze, Remove) each keep one
// icon and one color on every view, so a hand finds them without reading. Every one is built here: icon + label, the
// classes `act act-<kind>` (the page's CSS gives each kind its look); its name for a screen reader is its label (the icon
// is aria-hidden), or the `aria-label` a caller gives. An `href` makes it a link. A third word is the name (and
// tooltip) of a button whose label is shorter than what it does.
const ACT = { queue: ["bookmark", "Queue"], apply: ["external", "Apply"], skip: ["x", "Skip"], details: ["info", "Details"],
  score: ["gauge", "Score"], prepare: ["sparkle", "Prepare"], snooze: ["clock", "Snooze"],
  remove: ["minus", "Remove", "Remove from queue"], hold: ["pause", "Hold"] };
const actLabel = (kind, label = ACT[kind][1]) => [icon(ACT[kind][0], 14), h("span", { class: "label" }, label)];
// An action as its icon alone (its look kept): the words stay as its name, and lead its tooltip.
function iconOnly(b) {
  if (!b?.classList?.contains("act")) return b;
  const name = b.getAttribute("aria-label") || b.querySelector(".label")?.textContent || "";
  b.classList.add("icon-only");
  b.setAttribute("aria-label", name);
  if (!b.title.startsWith(name)) b.title = b.title ? `${name}. ${b.title}` : name;
  return b;
}
// The foot of a queued job's card, one row where the card has the room: the actions that move it on (prepareButton's
// Prepare or Review, then Apply), and the rest at the right (Hold, Remove and Details keep their words, the others
// are icons).
const WORDED = ["act-hold", "act-remove", "act-details"];
function preparedFoot(main, side) {
  const small = b => WORDED.some(c => b.classList.contains(c)) ? b : iconOnly(b);
  return [h("div", { class: "f-main" }, main), h("div", { class: "f-side" }, side.filter(Boolean).map(small))];
}
function actButton(kind, attrs = {}, label = ACT[kind][1]) {
  const { class: more, ...rest } = attrs;
  const name = ACT[kind][2] && label === ACT[kind][1] ? { title: ACT[kind][2], "aria-label": ACT[kind][2] } : {};
  return h(attrs.href ? "a" : "button", { ...name, ...rest, class: `btn act act-${kind}` + (more ? ` ${more}` : "") },
    actLabel(kind, label));
}
function detailsButton(job) { return actButton("details", { onclick: () => openDetails(job.key) }); }

// Why a job has no fit score yet (the server's `unscored`: in line, no posting text, failed...).
// No Score button while it's being scored, or for a post listing several roles (never scored).
const NO_SCORE_BUTTON = ["scoring", "many_roles", "no_addon"];
const SCORING_WORD = "Scoring…";
const scoringNow = job => job.unscored?.code === "scoring";
function unscoredNote(job) {
  if (scoringNow(job)) return null;  // the card's ring spot shows a spinner instead (noFitBox)
  return job.unscored ? h("span", { class: "muted small", title: job.unscored.text }, job.unscored.text) : null;
}
// A job with no posting text gets it here. What a card offers depends on where the job came from (postingOffer):
//  - a job from a board has its link set by the board, so a link is only ever READ for its text: when the board's link
//    is the company's posting, "Read posting" reads it; when it only lists the job (an aggregator, the VC fund's own
//    board), a link box asks for the company's own page; either way the text can be pasted
//  - a job added by hand (or from an alert email) can have its link set too: the form is "Add the posting"
//  - a LinkedIn or Indeed link is read by the browser extension (readButton), unchanged.
// Hosts that list jobs without being the company's posting: a link there says where the job was found, not what it says.
const LISTING_HOST = /(^|\.)(theladders|ziprecruiter|glassdoor|simplyhired|builtin|builtinsf|wellfound|monster|dice|jooble|adzuna|careerbuilder|lensa|workatastartup|ycombinator)\.(com|org)$/i;
const isManual = job => job.manual ?? String(job.key).startsWith("manual:");
// Whether a board job's own link goes to the company's posting, not to a page that lists jobs: an aggregator, or the VC
// fund's own portfolio board (its key names the board: vc:<host/path>:<id>).
function linkIsPosting(job) {
  let host;
  try { host = new URL(job.url).hostname.toLowerCase().replace(/^www\./, ""); } catch { return false; }
  if (LISTING_HOST.test(host)) return false;
  if (String(job.key).startsWith("vc:")) {
    const board = job.key.slice(3).split("/")[0].toLowerCase().replace(/^www\./, "");
    if (board && (host === board || host.endsWith("." + board))) return false;
  }
  return true;
}
function postingOffer(job) {
  const manual = isManual(job), browser = BROWSER_POSTING.test(job.url || "");
  const direct = !!job.url && !browser && (manual || linkIsPosting(job));  // a link to read now
  const linkBox = manual || (!browser && !direct);  // a board's own link can't be replaced: a box only when it isn't the posting
  return { manual, browser, direct, linkBox,
    open: manual ? "Add the posting" : linkBox ? "Read posting" : "Paste the text instead" };
}
// An error from this form in plain words: the job's company and title (never its key) with what the server said.
function postingFailure(job, message) {
  const who = `${job.company}: ${job.title}`;
  const text = String(message || "Something went wrong").split(job.key).join(who);
  return text.includes(job.title) ? text : `${who}: ${text}`;
}
const SAVED_SHOWN_MS = 900;  // how long "Saved: now scoring" stays up before the card changes
function postingControls(job, done) {
  const offer = postingOffer(job);
  // Under the buttons, until the next try: what went wrong, in words (also a toast, which is gone in seconds)
  const msg = h("div", { class: "post-msg", role: "alert", hidden: true });
  const say = (text, tone) => { msg.textContent = text || ""; msg.dataset.tone = tone || ""; msg.hidden = !text; };
  const offerBox = h("div", { class: "post-offer" });  // "Watch <company>'s board", after a link was read
  // The one call every button of this form makes: spinner while it works, the answer shown, then the card changes.
  const send = async (body, button, idle, working) => {
    button.disabled = true;
    const stop = buttonBusy(button, working, { usual: "posting" });  // the seconds say it is running, not stuck
    say("");
    holdPosting(job.key);  // the score may come first: the card stays as it is until this lets go of it
    const finish = r => releasePosting(job.key, () => done(r, "form"));
    try {
      const r = await api("/api/posting", { key: job.key, ...body });
      stop(!!r.has_text);  // a read that got text teaches the estimate for the next one
      const saved = r.has_text ? (r.scoring === false || r.not_scored ? "Saved" : "Saved: now scoring") : "Saved";
      button.replaceChildren(saved);
      say(`${saved}. ${r.said}`, "ok");
      toast(readToast(r));
      if (r.bot_check) {  // the link was kept, but its site asks visitors to prove they are human: offer to get past it
        POSTING_HELD.delete(job.key);
        if (body.url) job.url = body.url.trim();
        return botCheckPass(job, offerBox, done, say);
      }
      if (!r.board_offer) return void setTimeout(() => finish(r), SAVED_SHOWN_MS);
      // The link names the company's unwatched board: offer to watch it here, and change the card when they're done
      fill(offerBox, ...watchOffer(r.board_offer, () => finish(r)));
    } catch (e) {
      POSTING_HELD.delete(job.key);
      stop();
      const text = postingFailure(job, e.message);
      say(text, "error");
      toast(text);
      button.disabled = false;
      button.replaceChildren(...idle);
      if (e.code === "bot_check") botCheckPass(job, offerBox, done, say, body.url);
    }
  };
  const read = !offer.direct ? null : h("button", { class: "btn primary", title: `Read the posting at ${new URL(job.url).hostname.replace(/^www\./, "")}` +
      ", save its text and score the job (the job's link is not changed)" }, "Read posting");
  if (read) read.onclick = () => send({ url: job.url }, read, ["Read posting"], "Reading…");
  const open = h("button", { class: offer.linkBox && !offer.manual ? "btn primary" : "btn",
    title: offer.manual ? "Add a link to the company's posting, or paste its text, so it can be scored"
      : offer.linkBox ? "Give the company's own page for this job, or paste its text, so it can be scored"
      : "Paste the posting's text instead of reading it" }, offer.open);
  open.onclick = () => {
    const id = `post-url-${job.key.replace(/\W/g, "-")}`;
    const url = !offer.linkBox ? null : h("input", { type: "url", id, placeholder: "https://…" });
    const text = h("textarea", { rows: 4, placeholder: offer.linkBox ? "…or paste the posting's text" : "Paste the posting's text" });
    const label = offer.manual ? "Link to the company's posting"
      : "Link to the company's own posting (only used to read the text)";
    const save = h("button", { class: "btn primary" }, offer.linkBox && !offer.manual ? "Read posting" : "Save");
    const idle = [save.textContent];
    save.onclick = () => send({ ...(url ? { url: url.value } : {}), text: text.value }, save, idle,
      !offer.manual && url?.value.trim() && !text.value.trim() ? "Reading…" : "Saving…");
    // Where a read button is also there, the form is only for pasting; the box only when a link can be given
    const form = h("div", { class: "post-form" }, url ? h("label", { for: id }, label) : null, url, text, h("div", {}, save));
    open.replaceWith(form);
    (url || text).focus();
  };
  return [offer.browser ? readButton(job, (r) => done(r, "extension")) : read, open, msg, offerBox];
}

