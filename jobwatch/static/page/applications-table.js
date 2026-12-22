"use strict";
// Every application as one row: sort by a column's header, change a stage in place, open the details. The fit score, the
// resume score and the keyword pass are columns of their own, so a pattern shows in a sort; a rejection's day and the
// days it took are two more, there when a listed application was rejected.
const APP_COLUMNS = [
  ["company", "Company"], ["title", "Role"], ["status", "Stage"],
  ["fit", "Fit", "num", "How well you match the posting, 0 to 100"],
  ["resume", "Resume", "num", "The resume score: a screener's read of the resume built for the job, 0 to 100"],
  ["keywords", "Keywords", "num", "The ATS check's keyword pass: how many of the posting's real keywords the resume's text shows"],
  ["source", "Source", "", "Where jobwatch saw the job"], ["applied_at", "Applied"],
  ["rejected_at", "Rejected", "", "The day it was marked Rejected in jobwatch: the email may have come earlier"],
  ["days", "Days", "num", "Days from applying to the day it was marked Rejected"],
  ["next", "Next step"], [null, "Sent", "col-sent"], [null, ""]];
// The columns for the applications listed: the rejection's two when one was rejected, and no Next step in a list where
// every one is over with no step or round to show.
function appColumns(listed) {
  const rejected = listed.some(a => a.status === "rejected");
  const next = !listed.every(a => isOverStatus(a.status) && !a.next_step && !a.rounds);
  return APP_COLUMNS.filter(([k]) => (rejected || k !== "rejected_at" && k !== "days") && (next || k !== "next"));
}
// A column picked for the first time starts with what is looked for first: the best score, the latest rejection.
const DOWN_FIRST = ["fit", "resume", "keywords", "rejected_at"];
// The column the table is ordered by. With a furthest stage under Rejected and no column picked: the latest ending first.
const tableSort = ended => ended && appView.sort === "next" ? { sort: "rejected_at", dir: -1 }
  : { sort: appView.sort, dir: appView.dir };

const rejectedDay = a => a.status === "rejected" ? localDay(a.status_at) : "";
function daysToReject(a) {
  const on = rejectedDay(a), n = on && a.applied_at ? dayDiff(on, a.applied_at.slice(0, 10)) : -1;
  return n >= 0 ? n : null;
}
// The share of the posting's keywords found, 0 to 1; null with no check or a posting that names none.
function keywordShare(a) {
  const f = a.ats && a.ats.score != null && a.ats.tailored !== false ? atsFigures(a.ats) : null;  // not a general resume's count
  return f && f.total ? f.found / f.total : null;
}
// What a column sorts by for one application; null (no number) goes last whichever way the column is sorted.
const APP_VALUES = { fit: a => a.fit ?? null, resume: a => a.resume_score?.score ?? null, keywords: keywordShare,
  source: a => a.sources?.[0]?.label.toLowerCase() || null, rejected_at: a => a.status === "rejected" && a.status_at || null,
  days: daysToReject };

// The table's order: the column picked, either way (see tableSort).
function sortApps(apps, d, by = { sort: appView.sort, dir: appView.dir }) {
  const byNext = a => [a.place.move ? 0 : isEndedStatus(a.status) ? 2 : 1, (followOf(a) !== "hidden" && a.follow_up) || "9999", a.applied_at ? -Date.parse(a.applied_at) : 0];
  const value = APP_VALUES[by.sort];
  const key = {
    company: a => [a.company.toLowerCase()], title: a => [a.title.toLowerCase()],
    status: a => [d.stages.indexOf(a.status)], applied_at: a => [a.applied_at || ""], next: byNext }[by.sort]
    || (a => [value(a)]);
  const cmp = (x, y) => { for (let n = 0; n < x.length; n++) if (x[n] !== y[n]) return x[n] < y[n] ? -1 : 1; return 0; };
  const none = a => value && value(a) == null ? 1 : 0;
  return [...apps].sort((a, b) => none(a) - none(b) || (none(a) ? 0 : cmp(key(a), key(b)) * by.dir));
}

function appTable(rows, d, redraw, cols, by) {
  const head = h("tr", {}, cols.map(([k, label, cls, tip]) => k
    ? h("th", { class: cls, title: tip, "aria-sort": by.sort === k ? (by.dir > 0 ? "ascending" : "descending") : null },
      h("button", { class: "sort" + (by.sort === k ? " on" : ""), onclick: () => {
        appView.dir = by.sort === k ? -by.dir : DOWN_FIRST.includes(k) ? -1 : 1; appView.sort = k; appView.order = "";
        remember("apps.order", ""); redraw(); } },
        headLabel(k, label), h("span", { class: "arrow" }, by.sort === k ? (by.dir > 0 ? "↑" : "↓") : "")))
    : h("th", { class: cls }, headLabel(label, label))));
  return h("div", { class: "table-wrap apps-wrap" },
    h("table", { class: "apps" + (rows.every(a => isEndedStatus(a.status)) ? " all-ended" : "") },
      h("thead", {}, head), h("tbody", {}, rows.map(a => appRow(a, d, cols, redraw)))));
}
// The head row stays under the nav while the page scrolls; a table wider than its box scrolls inside it instead (as the
// Comps table does).
function stickAppsHead() {
  const wrap = document.querySelector(".apps-wrap");
  if (!wrap) return;
  // where the nav ends on screen: lower than its height where a strip sits over it (a demo, the dev page)
  wrap.style.setProperty("--under-nav", Math.round(document.querySelector("header").getBoundingClientRect().bottom) + "px");
  wrap.classList.toggle("hscroll", wrap.querySelector("table").offsetWidth > wrap.clientWidth + 1);
  pinHead();
}
addEventListener("resize", () => requestAnimationFrame(stickAppsHead));

// The keyword pass of one application, worked out on this computer (no model) and kept with the job.
async function checkKeywords(a) {
  const r = await api("/api/ats?key=" + encodeURIComponent(a.key));
  a.ats = { ...r, at: new Date().toISOString(), older: false };
  if (r.score == null) a.gaps = { ...a.gaps, ats: { why: "The posting names no keywords." } };
  showAts(a.key, a.ats);
}
// A number the table doesn't have: a dash that says why, and the button for what can work it out (never run by itself).
function noNumber(gap, label, tip, run) {
  const why = gap?.why || "Not recorded.";
  const dash = h("span", { class: "tn none", title: why, "aria-label": why }, "–");
  if (gap?.offer && run) {
    const b = h("button", { class: "btn ghost small tn-do", type: "button", title: tip }, label);
    const err = h("div", { class: "small error tn-err", role: "alert" });
    b.onclick = async () => {
      const was = [...b.childNodes];
      b.disabled = true; fill(err);
      const stop = buttonBusy(b, "");
      try { await run(); stop(true); }
      catch (e) { stop(false); fill(err, e.message); }
      b.disabled = false; fill(b, was);
    };
    return [b, dash, err];  // the dash stays in line with the numbers above and below
  }
  return [dash];
}
// One of an application's three numbers as a table cell. The resume and keyword cells take a new result as the badges do
// (showAts, showResumeScore find them by data-docs).
function scoreCell(kind, a, d, redraw) {
  const box = h("span", { class: "tcell" + (kind === "fit" ? "" : " docscores"), "data-docs": kind === "fit" ? null : a.key });
  const fit = () => {
    if (a.fit == null) return noNumber(a.gaps?.fit, "Score", "Opens Score again, where you pick the model. Nothing is scored until you press the button there.",
      () => openRescore(a.key));
    const s = Math.round(a.fit);
    return h("span", { class: "tn " + fitClass(s), title: `Fit score ${s} out of 100` + (a.fit_info?.stale ? " (stale: made with an earlier resume or scorer)" : "") }, String(s));
  };
  const resume = () => {
    const rs = a.resume_score, gap = a.gaps?.resume;
    if (rs) return h("button", { class: "tn " + fitClass(rs.score), type: "button", "data-rscore": a.key,
      title: `Resume score ${rs.score}/100: ${rs.met} of ${rs.total} must-haves seen` + (rs.date ? `, scored ${fmtDay(rs.date)}` : "") +
        (rs.by ? ` by ${scorerName(rs.by)}` : "") + (rs.older ? ". Older: the resume was rebuilt since" : "") + ". Click for the details.",
      onclick: () => openDetails(a.key) }, String(rs.score), rs.older ? h("small", {}, " older") : null);
    if (gap?.running) {
      const clock = h("span", {});
      spinnerClock(clock, { short: true, key: "rscore:" + a.key, say: "Scoring", since: Date.parse(gap.since || "") || Date.now() });
      return h("span", { class: "tn-run", title: gap.why }, h("span", { class: "busy-spin", "aria-hidden": "true" }), clock);
    }
    return noNumber(gap, "Score", "Start resume-kit's score of the resume kept with this job, in the background: ten minutes or more, " +
      "with the scorer resume-kit uses, which may be a paid one.", async () => {
      await api("/api/resume-score", { key: a.key });
      a.gaps = { ...a.gaps, resume: { why: "Being scored now: it records itself when done. Reload to see it.", running: true, since: new Date().toISOString() } };
      redraw();
    });
  };
  const keywords = () => {
    if (keywordShare(a) == null) return noNumber(a.gaps?.ats, "Check", "Check the resume's text for the posting's keywords: on this computer, no model, nothing paid.",
      async () => { await checkKeywords(a); redraw(); });
    const f = atsFigures(a.ats), day = String(a.ats.at || "").slice(0, 10);
    return h("button", { class: "tn " + fitClass(a.ats.score), type: "button", "data-atsb": a.key,
      title: `Keyword pass: ${f.found} of the posting's ${f.total} real keywords in the resume's text` + (f.must[1] ? `, must-haves ${f.must[0]} of ${f.must[1]}` : "") +
        (day ? `, checked ${fmtDay(day)}` : "") + (a.ats.tailored === false ? ". It read your general resume: none is kept for this job" : "") +
        (a.ats.older ? ". Older: the posting or the resume has changed since" : "") + ". Click for the keyword pass.",
      onclick: () => { seenJob(a); openAts(a.key, a.ats); } },
      `${f.found} of ${f.total}`, a.ats.older ? h("small", {}, " older") : null);
  };
  const draw = () => fill(box, { fit, resume, keywords }[kind]());
  box.setAts = now => { if (kind === "keywords") { a.ats = now; draw(); } };
  box.setScore = now => { if (kind === "resume") { a.resume_score = now; draw(); } };
  draw();
  return box;
}

// The line above the table: how many are listed, the median of each number and how many lack it, and the keyword pass
// for all that can have one (on this computer, one after another, with a Stop).
const KEYWORD_RUN = { on: false, done: 0, total: 0, failed: 0, error: "", stop: false, since: 0, redraw: null, say: null };
function median(list) {
  const s = [...list].sort((x, y) => x - y), n = s.length;
  return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null;
}
async function runKeywordChecks(list) {
  Object.assign(KEYWORD_RUN, { on: true, done: 0, total: list.length, failed: 0, error: "", stop: false, since: Date.now() });
  KEYWORD_RUN.redraw();
  for (const a of list) {
    if (KEYWORD_RUN.stop) break;
    try { await checkKeywords(a); }
    catch (e) { KEYWORD_RUN.failed++; KEYWORD_RUN.error ||= `${a.company}: ${e.message}`; a.gaps = { ...a.gaps, ats: { why: e.message, offer: "check" } }; }
    KEYWORD_RUN.done++;
    KEYWORD_RUN.say?.();
  }
  KEYWORD_RUN.on = false;
  KEYWORD_RUN.redraw();
}
function appSummary(list, d, redraw) {
  KEYWORD_RUN.redraw = redraw;  // the list now on the page: a run going on reports there
  const part = (name, values, unit, lack) => {
    const have = values.filter(v => v != null), mid = median(have);
    return h("span", { class: "as-part" }, `Median ${name} `, h("b", {}, mid == null ? "–" : `${Math.round(mid)}${unit}`),
      lack && have.length < values.length ? h("span", { class: "muted" }, ` · ${values.length - have.length} lack it`) : null);
  };
  const rejected = list.filter(a => a.status === "rejected"), days = rejected.map(daysToReject);
  const can = list.filter(a => a.gaps?.ats?.offer === "check" && keywordShare(a) == null);
  let run = null;
  if (KEYWORD_RUN.on) {
    const words = h("span", {}), clock = h("span", {});
    KEYWORD_RUN.say = () => fill(words, `Checking keywords: ${KEYWORD_RUN.done} of ${KEYWORD_RUN.total} done`);
    KEYWORD_RUN.say();
    spinnerClock(clock, { short: true, key: "keyword-run", say: "Checking keywords", since: KEYWORD_RUN.since });
    run = h("span", { class: "as-run", role: "status" }, h("span", { class: "busy-spin", "aria-hidden": "true" }), words, clock,
      h("button", { class: "btn ghost small", type: "button", onclick: e => { KEYWORD_RUN.stop = true; e.currentTarget.disabled = true; } }, "Stop"));
  } else if (can.length) {
    run = h("button", { class: "btn small as-check", type: "button", onclick: () => runKeywordChecks(can),
      title: "Reads each resume's text for its posting's keywords, one after another: on this computer, no model, nothing paid. " +
        "Only jobs with a resume built for them: your general resume is never read here." },
      icon("search", 13), `Check keywords for ${can.length}`);
  }
  return h("div", { class: "app-sum" },
    h("span", { class: "as-part" }, h("b", {}, String(list.length)), list.length === 1 ? " application" : " applications"),
    part("fit", list.map(a => a.fit ?? null), "", true),
    part("resume score", list.map(a => a.resume_score?.score ?? null), "", true),
    part("keywords found", list.map(a => { const s = keywordShare(a); return s == null ? null : 100 * s; }), "%", true),
    rejected.length ? part("days to rejection", days, "", false) : null,
    run,
    !KEYWORD_RUN.on && KEYWORD_RUN.failed ? h("span", { class: "small error", role: "alert" },
      `${KEYWORD_RUN.failed} couldn't be checked. ${KEYWORD_RUN.error}`) : null);
}

function appRow(a, d, cols = appColumns([a]), redraw = render) {
  const tr = h("tr", { id: "job-" + a.key, class: (isEndedStatus(a.status) ? "ended" : "") + (freshDue(a) ? " due" : ""), style: `--sc:var(--s-${a.status})` });
  const stage = stageSelect(a.status, d.stages);
  stage.className = "stage";
  stage.onchange = () => changeStage(a, d, stage);
  const reach = showsReach() && a.reached ? (d.reach_stages || []).find(s => s.id === a.reached.stage) : null;
  const dash = why => h("span", { class: "tn none", title: why, "aria-label": why }, "–");
  const cells = {
    company: () => h("td", { class: "co" }, h("div", { class: "co-cell" }, monogram(a.company, true), h("b", {}, a.company))),
    title: () => h("td", { class: "role" }, [a.url ? jobTitleLink(a, null) : a.title, " ", altLink(a)], postedAs(a), h("div", { class: "small" }, cardPay(a))),
    status: () => h("td", {}, stage, reach ? h("div", { class: "muted small", title: a.reached.evidence.join("\n") }, `Furthest: ${reach.label}`) : null),
    fit: () => h("td", { class: "num" }, scoreCell("fit", a, d, redraw)),
    resume: () => h("td", { class: "num" }, scoreCell("resume", a, d, redraw)),
    keywords: () => h("td", { class: "num" }, scoreCell("keywords", a, d, redraw)),
    source: () => h("td", { class: "src-cell" }, originLine(a) || dash("Where it came from isn't recorded.")),
    applied_at: () => h("td", { class: "nowrap" }, a.applied_at ? [fmtDay(a.applied_at, d.today), h("div", { class: "muted small" }, relDay(a.applied_at, d.today))]
      : dash("No application day is recorded.")),
    rejected_at: () => h("td", { class: "nowrap" }, rejectedDay(a) ? fmtDay(rejectedDay(a), d.today)
      : dash(a.status === "rejected" ? "No day is recorded for the rejection." : "Not rejected.")),
    days: () => h("td", { class: "num" }, daysToReject(a) != null ? h("span", { class: "tn plain", title: "Days from applying to the day it was marked Rejected" }, String(daysToReject(a)))
      : dash(a.status !== "rejected" ? "Not rejected." : !a.applied_at ? "No application day is recorded."
        : !rejectedDay(a) ? "No day is recorded for the rejection." : "The rejection is dated before the application.")),
    next: () => h("td", { class: "next-cell" }, nextLine(a, d.today) || h("span", { class: "muted" }, "—"),
      roundsChip(a.rounds, { open: () => openDetails(a.key), hint: "Click for the details and timeline" }),
      a.quiet ? h("div", { class: "muted small" }, `quiet ${a.quiet.days} days`) : null),
    Sent: () => h("td", { class: "col-sent" }, sentChip(a)),
    "": () => h("td", { class: "acts nowrap" }, h("div", { class: "app-acts" },
      d.reminders && !isOverStatus(a.status) ? bellButton(a) : null,
      h("button", { class: "btn ghost app-edit", onclick: edit, title: "Edit next step, follow-up and notes" }, icon("pencil", 13)),
      detailsButton(a))),
  };
  const view = () => fill(tr, cols.map(([k, label]) => cells[k ?? label]()));
  const edit = () => {
    const f = trackFields(a, d);
    fill(tr, h("td", { colspan: cols.length, class: "editing" },
      h("h3", {}, `${a.company}: ${a.title}`), f.el,
      h("div", { class: "row actions" },
        h("button", { class: "btn primary", onclick: async () => {
          try { await api("/api/track", { key: a.key, ...f.values() }); render(); } catch (e) { toast(e.message); }
        } }, "Save"),
        h("button", { class: "btn", onclick: view }, "Cancel"))));
  };
  view();
  return tr;
}

function isEndedStatus(s) { return s === "rejected" || s === "withdrawn" || s === "closed"; }
// Over for good (rejected, withdrawn): no next step, follow-up day, bell or rounds to come. Closed by company isn't: its interview can still stand.
function isOverStatus(s) { return s === "rejected" || s === "withdrawn"; }

// A job's card on the page being shown (a Today or Queue card, an Applications card), scrolled to and pinged; false
// when there is none on this page.
function jumpToCard(key) {
  const card = document.getElementById("job-" + key) || [...document.querySelectorAll(".card.app")].find(c => c.dataset.key === key);
  if (!card) return false;
  card.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "center" });
  card.classList.remove("ping"); void card.offsetWidth; card.classList.add("ping");
  return true;
}

// Which tab a job's card is on, by its status: Today (new, shown), Queue, Applications (every stage and the ended
// ones). A skipped or snoozed job has no card: its details open.
const CARD_TAB = { new: "today", shown: "today", queued: "queue", applied: "applied", screening: "applied",
  interviewing: "applied", offer: "applied", rejected: "applied", withdrawn: "applied", closed: "applied" };
const TAB_NAMES = { today: "Today", queue: "Queue", applied: "Applications" };

// Open a job from where it is named (an Activity row: {key, status}): its card on its tab, scrolled to and pinged;
// its details when it has no card, or the tab doesn't list it (Today's filters hide it, say).
async function openJobCard(ref) {
  const name = CARD_TAB[ref.status];
  if (!name) return openDetails(ref.key);
  if (tab !== name) await go(name);
  for (let i = 0; i < 15; i++) {  // a tab draws its cards a moment after its data arrives
    if (jumpToCard(ref.key)) return;
    await new Promise(r => setTimeout(r, 100));
  }
  openDetails(ref.key);
}

// Postings of your applications and queued jobs that were taken down, kept until cleared (see closed_notice.py):
// each links to its card (or its details when the card isn't on this page), with a Got it button that only hides
// the notice, and a "live" marker on an application still in process.
function closedStrip(d) {
  const list = d.closed_notices || [];
  if (!list.length) return null;
  const go = n => { if (!jumpToCard(n.key)) openDetails(n.key); };
  const clear = async body => { try { await api("/api/closed/dismiss", body); render(); } catch (e) { toast(e.message); } };
  // Closed by company (an applied application) and Skip (a queued job) change the status, so each asks inline first
  // and is undoable for 8 seconds; a live application (screening, interviewing, offer) only gets "Got it".
  const act = async (action, body) => {
    try {
      const r = await api("/api/closed/act", { action, ...body });
      toast(action === "skip" ? "Skipped." : `${r.done === 1 ? "1 application" : r.done + " applications"} marked closed by the company.`,
        async () => { await api("/api/closed/undo", { undo: r.undo }); render(); }, "onward", "Undo", 8000);
      render();
    } catch (e) { toast(e.message); }
  };
  const BUTTON = { close: "Closed by company", skip: "Skip" };
  const ASK = { close: "Mark this application Closed by company? You can change the status back.",
    skip: "Skip this job? You can change the status back." };
  const applied = list.filter(n => n.action === "close");
  const el = h("div", { class: "closed-strip", role: "region", "aria-label": "Closed postings" });
  let asking = null;  // a row's key, or "all", waiting on its inline confirm
  const confirm = (text, yes, no) => h("span", { class: "cs-confirm" }, h("span", { class: "small" }, text),
    h("button", { class: "btn primary", onclick: yes }, "Yes"), h("button", { class: "btn ghost", onclick: no }, "Cancel"));
  const draw = () => fill(el,
    h("div", { class: "cs-head" }, h("b", {}, `Closed postings (${list.length})`),
      h("span", { class: "small muted" }, "taken down by the company since you last looked"), h("span", { class: "spacer" }),
      asking === "all" ? confirm(`Mark ${applied.length} application${applied.length === 1 ? "" : "s"} Closed by company? You can change the status back.`,
        () => act("close", { all: true }), () => { asking = null; draw(); })
        : applied.length > 1 ? h("button", { class: "btn ghost", onclick: () => { asking = "all"; draw(); },
          title: "Marks every applied application in this list Closed by company. Screening and interviewing ones are left alone." },
          "Closed by company, all applied") : null,
      list.length > 1 && asking !== "all" ? h("button", { class: "btn ghost", title: "Clears these notices. Your applications stay tracked.",
        onclick: () => clear({ all: true }) }, "Got it, all") : null),
    h("div", { class: "small muted cs-note" }, "Clearing a notice only hides it here. Nothing is removed or changed in your applications."),
    list.map(n => h("div", { class: "cs-row" },
      h("span", { class: "cs-what", title: `${n.company}: ${n.title}` },
        h("a", { onclick: () => go(n) }, `${n.company}: ${n.title}`)),
      LIVE_STAGES.includes(n.status) ? h("span", { class: "cs-live", title: "This application is still in process: a closed posting is not a rejection." }, "live") : null,
      h("span", { class: "cs-meta" }, `${n.application ? STAGE_NAMES[n.status] || n.status : "queued"} · closed ${fmtDay(n.day, d.today)}`),
      originLine(n),
      asking === n.key ? confirm(ASK[n.action], () => act(n.action, { key: n.key }), () => { asking = null; draw(); }) : [
        n.action ? h("button", { class: "btn ghost", onclick: () => { asking = n.key; draw(); },
          title: n.action === "skip" ? "Skip this queued job: its posting is gone." : "The company took the posting down: mark the application Closed by company." },
          BUTTON[n.action]) : null,
        h("button", { class: "btn ghost", title: "Clears this notice. The application stays tracked.",
          onclick: () => clear({ key: n.key }) }, "Got it")])));
  draw();
  return el;
}
const LIVE_STAGES = ["screening", "interviewing"];

// A stage picked on a card or a table row: save it, cheer the good news, offer an undo.
async function changeStage(a, d, stage) {
  const before = a.status;
  try {
    const to = stage.value;
    await api("/api/track", { key: a.key, status: to });
    const forward = d.stages.indexOf(to) > d.stages.indexOf(before) && !isEndedStatus(to);
    toast(stageWords(a.company, to), async () => { await api("/api/track", { key: a.key, status: before }); render(); },
      TONES[to]);
    if (to === "offer") { confetti(null, { count: 220, power: 1.4 }); setTimeout(() => confetti(stage, { count: 80 }), 350); }
    else if (forward) confetti(stage, { count: 70, power: .8 });
    render();
  } catch (e) { toast(e.message); stage.value = before; }
}

function stageSelect(value, stages) {
  const sel = h("select", {}, stages.map(s => h("option", { value: s }, STAGE_NAMES[s])));
  sel.value = value;
  return sel;
}

