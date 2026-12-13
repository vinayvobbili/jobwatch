"use strict";
// -- activity: what jobwatch has been doing (checking the boards, reading job-alert mail, scoring, pay), newest
// first, and what it's doing now. It asks again every 10 seconds while it's open; details left open stay open.
// One list at a time (the kinds each shows), so the hundreds of jobs scored don't bury the board checks and emails.
const ACT_KINDS = [["boards", "Job Boards"], ["mail", "Gmail"], ["score,pay,logos", "Scored"], ["prep", "Prep sheets"]];
// the list an event's kind is shown in ("score" → "score,pay,logos"), so a notice opens Activity where it is
function actListFor(kind) { return (ACT_KINDS.find(([k]) => k.split(",").includes(kind)) || ACT_KINDS[0])[0]; }
const activityView = { kind: remembered("activity.kind", "boards"), open: new Set(), timer: null, seen: "0" };
const ACT_ICON = { boards: "refresh", mail: "inbox", score: "sparkle", pay: "dollar", logos: "cloud", prep: "file" };
// what started it, said only when it was you: the schedule and the background are what jobwatch always does
// A backfill's rows (resumescore.BACKFILL*) are about applications already sent: each says nothing was reopened, and
// looks apart from what happened today (a stack for an icon, a dashed edge).
const ACT_BY = { page: "You asked for a check",
  "resume-backfill": "Past application, for analysis only. Nothing was reopened.",
  "resume-backfill-skipped": "Past applications, left as they were sent. Nothing was reopened; nothing to do." };
const actBackfill = e => (e.by || "").startsWith("resume-backfill");

// A link to a job a row is about: its card on its tab (see openJobCard), its details when it has no card.
function actJobLink(ref, label) {
  const where = CARD_TAB[ref.status] ? `its card in ${TAB_NAMES[CARD_TAB[ref.status]]}` : "its details";
  return h("a", { class: "act-job", href: "#", title: `${ref.company}: ${ref.title}. Opens ${where}`,
    onclick: e => { e.preventDefault(); openJobCard(ref); } }, label || `${ref.company}: ${ref.title}`);
}

// A row's line, with the job it names a link when exactly one job is meant and its "Company: Title" is in the line.
// The rows that name several jobs list them (see actJobsList); one whose line doesn't name its job says "About".
function actWhat(e) {
  const refs = e.jobs || [];
  const one = refs.length === 1 ? refs[0] : null;
  const name = one && `${one.company}: ${one.title}`;
  const at = name ? e.text.indexOf(name) : -1;
  if (at < 0) return [e.text];
  return [e.text.slice(0, at), actJobLink(one), e.text.slice(at + name.length)];
}

function actAbout(e) {
  const one = (e.jobs || []).length === 1 ? e.jobs[0] : null;
  return one && !e.text.includes(`${one.company}: ${one.title}`)
    ? h("div", { class: "small act-about" }, "About ", actJobLink(one)) : null;
}

// The jobs of a row that is about several, each a link, folded like the details.
function actJobsList(e, open) {
  const refs = e.jobs || [];
  if (refs.length < 2) return null;
  const more = h("details", { class: "act-jobs" }, h("summary", {}, `${refs.length} jobs`),
    h("ul", {}, refs.map(r => h("li", {}, actJobLink(r)))));
  more.open = open.has(e.at + "#jobs");
  more.ontoggle = () => more.open ? open.add(e.at + "#jobs") : open.delete(e.at + "#jobs");
  return more;
}

function activityTick() {
  clearTimeout(activityView.timer);
  activityView.timer = setTimeout(() => {
    if (tab !== "activity") return;
    if (document.hidden || healthBusy) activityTick(); else render();
  }, 10000);
}

async function renderActivity() {
  // a notice not seen yet (a strong fit, say) opens the list it's in, not the one picked last time; the pick stays
  if (notices.list) { activityView.kind = notices.list; notices.list = null; }
  // what's worth a look and new since you last looked stands out; looking marks it seen (see watchNotices)
  // (what was new when the tab opened stays marked while it refreshes itself)
  if (!main.classList.contains("quiet")) activityView.seen = remembered("activity.seen", "0");
  // the list's own calls (the logs the watchlist names, and the events of the list shown) are made together, and the
  // page is drawn once both are here (a log's lines come with its list of logs)
  const ctx = loadCtx();
  const host = h("div", {}, layout([skelPanel(), skelPanel()], skelRows(8)));
  const evPath = "/api/activity?kind=" + (activityView.kind.startsWith("log:") ? ACT_KINDS[0][0] : activityView.kind);
  const wait = ctx.wait("Loading the activity", { kind: "activity", path: evPath });  // the loading panel, if it is slow
  wait?.parts(2);  // the logs, and the events
  const head = activityHead();
  const place = ctx.shell(head, wait?.node, host);
  // The events are what the page is for: it is drawn as they land, and the panel goes with it. The other programs' logs
  // only add their chips (and are the page itself when one of them is shown, which waits for them): they are drawn in
  // when they land, and a failure of them is a note with Retry, the events staying.
  let logsData = null, events = null, logsError = null;
  const needsLogs = () => activityView.kind.startsWith("log:");
  const maybe = () => {
    if (!events || (needsLogs() && !logsData)) return;
    place();
    drawActivity(logsData?.logs || [], events, logsError);
    wait?.finish(true);
    ctx.drawn();
  };
  try {
    await Promise.all([
      ctx.swr("/api/activity-logs", x => { logsData = x; maybe(); }).then(() => wait?.part(), e => {
        if (isAbort(e) || needsLogs()) throw e;
        logsError = e;
        maybe();
      }),
      ctx.swr(evPath, x => { events = x; maybe(); }).then(() => wait?.part())]);
    wait?.finish(true);
  } catch (e) {
    wait?.finish(false);
    if (isAbort(e)) throw e;
    place();
    head.pipSay({ phase: "failed" });
    fill(host, partError(e, () => render(), "the activity list"));
  }
  activityTick();
}
const activityHead = state => pipHead("activity", pagehead("Activity",
  "What jobwatch has been doing: checking the boards, reading your job-alert emails, scoring jobs and looking up pay. It updates by itself."), state);

function drawActivity(logs, d, logsError = null) {
  // other programs' logs the watchlist names (ui.activity_logs) get a chip each, beside jobwatch's own lists
  const kinds = [...ACT_KINDS, ...logs.map(l => ["log:" + l.name, l.name])];
  if (!kinds.some(([k]) => k === activityView.kind)) activityView.kind = ACT_KINDS[0][0];
  const log = logs.find(l => "log:" + l.name === activityView.kind);
  const seen = activityView.seen, newest = d.events.find(e => e.notable)?.at;
  if (newest && newest > remembered("activity.seen", "0")) remember("activity.seen", newest);
  const s = d.now.score;
  const now = [d.now.boards && "Checking the boards for new jobs",
    s.running && `Scoring ${s.current || "jobs"}` + (s.left ? ` · ${s.left} left` : ""),
    d.now.pay && "Looking up expected pay on Levels.fyi"].filter(Boolean);
  const line = (text, idle) => h("div", { class: "now-line" + (idle ? " idle" : "") }, h("span", { class: "dot" }), text);
  const side = h("div", {},
    panel("Now", now.length ? now.map(t => line(t)) : line("Nothing running", true)),
    panel("Show", segmented(kinds, activityView.kind, k => {
      activityView.kind = k;
      remember("activity.kind", k);
      render();
    })),
    logsError ? partError(logsError, () => render(), "the other programs' logs") : null);
  const rows = [];
  let day = "";
  for (const e of log ? [] : d.events) {
    const at = new Date(e.at);
    const label = at.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" });
    if (label !== day) rows.push(h("div", { class: "acts-day" }, day = label));
    let more = null;
    if (e.detail.length && e.by !== "resume-backfill-skipped") {  // its details name the jobs it links already
      more = h("details", {}, h("summary", {}, `${e.detail.length} detail${e.detail.length === 1 ? "" : "s"}`),
        h("ul", {}, e.detail.map(x => h("li", {}, x))));
      more.open = activityView.open.has(e.at);
      more.ontoggle = () => more.open ? activityView.open.add(e.at) : activityView.open.delete(e.at);
    }
    const one = (e.jobs || []).length === 1 ? e.jobs[0] : null;
    rows.push(h("div", { class: "act" + (e.ok ? "" : " fail") + (e.notable ? " notable" : "") + (e.notable && e.at > seen ? " unseen" : "")
        + (actBackfill(e) ? " backfill" : ""),
      title: e.notable ? "Worth a look" : null },
      // the time first, so a day's list reads down the clock
      h("span", { class: "when", title: `${at.toLocaleString()} (${ago(e.at)})` },
        at.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })),
      icon(actBackfill(e) ? "layers" : ACT_ICON[e.kind] || "file", 16),
      h("div", { class: "body" }, h("div", { class: "what" }, actWhat(e)), actAbout(e),
        ACT_BY[e.by] ? h("div", { class: "small muted" }, ACT_BY[e.by]) : null, actJobsList(e, activityView.open), more),
      // for the keyboard and the hover: a button to the one job's card, beside the link in the line
      one ? h("button", { class: "btn ghost act-open", title: `Open ${one.company}: ${one.title}`,
        onclick: () => openJobCard(one) }, "open card", icon("arrow", 12)) : null));
  }
  if (log) {
    // a log's last lines, newest first; a line with no time of its own sits under the day above it
    if (!log.exists) rows.push(h("div", { class: "quiet-note" }, "No log yet"));
    else if (!log.lines.length) rows.push(h("div", { class: "quiet-note" }, "Nothing in this log yet"));
    for (const e of log.lines) {
      const at = e.at ? new Date(e.at) : null;
      const label = at ? at.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" }) : day;
      if (label && label !== day) rows.push(h("div", { class: "acts-day" }, day = label));
      rows.push(h("div", { class: "act" },
        h("span", { class: "when sec", title: at ? `${at.toLocaleString()} (${ago(at.toISOString())})` : null },
          at ? at.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" }) : ""),
        icon("file", 16),
        h("div", { class: "body" }, h("div", { class: "what logline" }, actWhat(e)), actAbout(e)),
        h("span", { class: "src-badge" }, log.name)));
    }
  }
  radarChecking("background", d.now.boards, RADAR_STALE_MS);
  put(activityHead({ boards: d.now.boards, scoring: s.running, left: s.left, pay: d.now.pay, attention: (d.attention || []).length,
      logsError: !!logsError }),
    layout(side, h("div", {}, activityView.kind === ACT_KINDS[0][0] ? boardsNeedingAttention(d.attention) : null,
      rows.length ? rows
      : emptyState("Nothing yet. What jobwatch does shows up here as it happens."))));
}

