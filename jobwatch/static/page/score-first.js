"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: "Score it" (Today's Add a job). The job is saved without being queued, scored at once by the usual scorer, and
// kept at the top of Today, whatever its filters would hide, until you say Queue or Skip.

const DECIDE_KEY = "today.deciding";  // this browser's jobs waiting on a call: [{key, was: the status it had when added}]
const UNDECIDED = ["new", "shown"];
const DECIDE_JOBS = new Map();    // key -> /api/job's last answer, so a redraw shows the card at once
const SCORE_RUNS = new Map();     // key -> {since, note}: being scored for this card now
const SCORE_ERRORS = new Map();   // key -> why the last try got no score (kept until the next try)

function decidingList() {
  try {
    const list = JSON.parse(remembered(DECIDE_KEY, "[]"));
    return Array.isArray(list) ? list.filter(x => x && x.key) : [];
  } catch { return []; }
}
const isDeciding = key => decidingList().some(x => x.key === key);
const keepDeciding = list => remember(DECIDE_KEY, JSON.stringify(list));
const stopDeciding = key => keepDeciding(decidingList().filter(x => x.key !== key));
const pinDeciding = (key, was) => keepDeciding([{ key, was }, ...decidingList().filter(x => x.key !== key)]);

// A job just saved by "Score it": pinned, then scored if it can be. The panel on Today follows along.
async function scoreFirst(key) {
  SCORE_ERRORS.delete(key);
  DECIDE_JOBS.delete(key);
  try {
    const job = await api(`/api/job?key=${encodeURIComponent(key)}`);
    DECIDE_JOBS.set(key, job);
    pinDeciding(key, job.status);
    drawDeciding();
    if (!job.fit && job.has_text && UNDECIDED.concat("skipped").includes(job.status)) await scoreDeciding(key);
  } catch (e) {
    if (!isDeciding(key)) pinDeciding(key, "new");
    SCORE_ERRORS.set(key, e.message);
    drawDeciding();
  }
}

async function scoreDeciding(key) {
  if (SCORE_RUNS.has(key)) return;
  const run = { since: Date.now(), note: null };
  SCORE_RUNS.set(key, run);
  SCORE_ERRORS.delete(key);
  drawDeciding();
  let ok = false;
  try {
    await api("/api/score", { key });
    ok = true;
  } catch (e) { SCORE_ERRORS.set(key, e.message); }
  run.note?.stop(ok);
  SCORE_RUNS.delete(key);
  await loadDeciding(key);
}

// The job as the server has it now; unpinned when it is gone, or was decided somewhere else (Details, the queue).
async function loadDeciding(key) {
  try {
    const job = await api(`/api/job?key=${encodeURIComponent(key)}`);
    const pinned = decidingList().find(x => x.key === key);
    if (pinned && job.status !== pinned.was && !UNDECIDED.includes(job.status)) stopDeciding(key);
    DECIDE_JOBS.set(key, job);
  } catch (e) {
    if (/no job|not found|matches/i.test(e.message)) stopDeciding(key);
    else SCORE_ERRORS.set(key, e.message);
  }
  drawDeciding();
}

// A score (or its failure) heard on /events for a pinned job: Score again from its ring, or a board job's pasted text.
function decidingHeard(keys, failed = "") {
  for (const key of keys.filter(isDeciding)) {
    SCORE_RUNS.get(key)?.note?.stop(!failed);
    SCORE_RUNS.delete(key);
    if (failed) SCORE_ERRORS.set(key, failed); else SCORE_ERRORS.delete(key);
    loadDeciding(key);
  }
}

// Today's pinned jobs, drawn into their place; each is read again from the server.
function decidingPanel() {
  const host = h("div", { class: "deciding-host" });
  setTimeout(() => {
    drawDeciding();
    for (const { key } of decidingList()) loadDeciding(key);
  });
  return host;
}

function drawDeciding() {
  const host = document.querySelector(".deciding-host");
  if (!host) return;
  // a text being pasted into a card is kept across the redraw
  const typed = new Map([...host.querySelectorAll(".decide-card textarea")].map(t => [t.closest(".decide-card").dataset.key,
    { value: t.value, focus: t === document.activeElement }]));
  fill(host, decidingList().map(x => decideCard(x.key)));
  for (const [key, was] of typed) {
    const t = host.querySelector(`.decide-card[data-key="${CSS.escape(key)}"] textarea`);
    if (!t) continue;
    t.value = was.value;
    if (was.focus) t.focus();
  }
}

function decideCard(key) {
  const job = DECIDE_JOBS.get(key), error = SCORE_ERRORS.get(key), run = SCORE_RUNS.get(key);
  const card = h("section", { class: "card decide-card", "data-key": key, "aria-label": "Waiting on your call" });
  if (!job) {
    fill(card, error ? h("div", { class: "error", role: "alert" }, error, " ",
      h("button", { class: "btn small", onclick: () => loadDeciding(key) }, "Try again")) : loadingNote("Reading the job…"));
    return card;
  }
  const settled = !UNDECIDED.includes(job.status) && job.status !== "skipped";  // already queued or further along
  const fit = job.fit;
  fill(card,
    h("div", { class: "dc-eyebrow" }, icon("gauge", 13), fit ? "Scored. Your call: queue it or skip it?" : "Saved, not queued. Your call."),
    h("div", { class: "dc-head" },
      monogram(job.company),
      h("div", { class: "dc-id" },
        jobTitleLink(job, "title"),
        h("div", { class: "meta" }, h("b", {}, job.company), placeItem(job.locations || []))),
      fit ? h("div", { class: "dc-fit" }, fitBox(fit, key)) : null),
    settled ? h("div", { class: "dc-note" }, `You already have this one: it is ${stageLabel(job.status).toLowerCase()}.`) : null,
    job.status === "skipped" ? h("div", { class: "dc-note" }, "You skipped this one before.") : null,
    dupeNote(job.duplicate_of),
    decideBody(job, run, error),
    h("div", { class: "row dc-foot" },
      settled ? h("button", { class: "btn primary", onclick: () => { stopDeciding(key); redrawInPlace(true); } }, "OK, got it")
        : [actButton("queue", { class: "primary", onclick: e => decide(job, "queued", e.currentTarget) }),
          actButton("skip", { onclick: e => decide(job, "skipped", e.currentTarget) })],
      detailsButton(job)));
  return card;
}

// Between the head and the buttons: the spinner, what stands in the way, or the score's must-haves and gaps.
function decideBody(job, run, error) {
  const key = job.key, fit = job.fit;
  if (run) {
    run.note = busyNote("Scoring it against your resume…", { usual: "score", key: "decide:" + key, since: run.since });
    return h("div", { class: "dc-wait" }, run.note);
  }
  const failed = error || (!fit && job.unscored?.code === "failed" ? job.unscored.text : "");
  const problem = failed ? h("div", { class: "error dc-error", role: "alert" }, failed) : null;
  if (fit) return [problem, fit.summary ? h("p", { class: "dc-summary" }, fit.summary) : null, decideReasons(job)];
  if (!job.has_text) return [problem, decideText(job)];
  const noResume = /resume/i.test(failed) || job.unscored?.code === "no_resume";
  return [problem || h("div", { class: "dc-note" }, job.unscored?.text || "Not scored yet."),
    h("div", { class: "row dc-fix" },
      noResume ? h("button", { class: "btn", onclick: () => go("settings") }, "Open Settings") : null,
      h("button", { class: "btn", onclick: () => scoreDeciding(key) }, icon("refresh", 13), failed ? "Try again" : "Score it"),
      failed && !noResume ? h("span", { class: "muted small" }, "If it keeps failing, check Settings › Where the AI runs.") : null)];
}

function decideReasons(job) {
  const fit = job.fit, musts = (fit.requirements || []).filter(r => r.kind === "must_have"), screen = job.must || [];
  const gaps = gapsLine(fit);
  return h("div", { class: "dc-cols" },
    h("div", { class: "dc-col" },
      h("h4", {}, icon("check", 13), fit.must_haves_total ? `Must-haves: ${fit.must_haves_met} of ${fit.must_haves_total} met` : "Must-haves"),
      musts.length ? h("ul", { class: "dc-musts whyfit" }, musts.map(r => h("li", {},
        h("span", { class: `v ${r.verdict}` }, VERDICT[r.verdict] || r.verdict), r.requirement)))
        : h("p", { class: "muted small" }, fit.must_haves_total ? "Open Details to read them." : "The posting lists no must-haves."),
      screen.length ? [h("h4", {}, icon("alert", 13), "A form may screen on"),
        h("ul", { class: "dc-screen" }, screen.map(m => h("li", { class: "s-" + m.status },
          h("b", {}, m.what), `: asks ${m.asks}; ${m.you}`)))] : null),
    h("div", { class: "dc-col" },
      h("h4", {}, icon("zap", 13), "Gaps"),
      gaps || h("p", { class: "muted small" }, "None the scorer found.")));
}

// No posting text, so nothing to score: paste it here.
function decideText(job) {
  const text = h("textarea", { rows: 5, "aria-label": "The posting's text", placeholder: "Paste the posting's text here" });
  const msg = h("div", { class: "error small", role: "alert" });
  const save = h("button", { class: "btn" }, icon("gauge", 13), "Save and score");
  save.onclick = async () => {
    if (!text.value.trim()) { msg.textContent = "Paste the posting's text first."; text.focus(); return; }
    save.disabled = true; msg.textContent = "";
    try {
      const r = await api("/api/posting", { key: job.key, text: text.value });
      text.value = "";
      DECIDE_JOBS.set(job.key, { ...job, has_text: true });
      if (!r.scoring) return await scoreDeciding(job.key);
      SCORE_RUNS.set(job.key, { since: Date.now(), note: null });  // the server is on it: its event ends the wait
      drawDeciding();
    } catch (e) { msg.textContent = e.message; save.disabled = false; }
  };
  return h("div", { class: "dc-paste" },
    h("div", { class: "dc-note" }, "There is no posting text yet, so it can't be scored. Open the posting, copy its text and paste it here."),
    text, h("div", { class: "row dc-fix" }, save, msg));
}

async function decide(job, status, button) {
  const key = job.key, was = job.status;
  const done = pending(button.closest(".decide-card"), button);
  let r = {};
  try { if (status !== was) r = await slowGuard(api("/api/mark", { keys: [key], status })); }
  catch (e) { done(); SCORE_ERRORS.set(key, e.message); drawDeciding(); return; }
  stopDeciding(key);
  SCORE_ERRORS.delete(key);
  const said = status === "queued" ? `📌 Queued: ${job.title}. ${pick(QUEUED)}` : `Skipped: ${job.title}. ${pick(SKIPPED)}`;
  toast(r.warning ? `${said}. ${r.warning}` : said, async () => {
    if (status !== was) await api("/api/mark", { keys: [key], status: was });
    pinDeciding(key, was);
    render();
  }, TONES[status]);
  refreshQueueCount();
  await redrawInPlace(true);
}
