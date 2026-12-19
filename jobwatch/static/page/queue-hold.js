"use strict";
// Holding a queued job from its card, and the Queue's "On hold (N)" list. The job's note stays the only record: Hold
// adds a "HOLD: reason" line and Back to queue an "UNHOLD" one, so holds typed by hand work the same. The server says
// which hold is in force (`job.hold` {day, text}: applynext.hold, which also reads older wordings).
const HOLD_SUGGESTION = "waiting for a referral";
const HOLD_UNDO_MS = 8000;
// A posting that closed, or one already applied to, stays with the other cards: there is nothing left to hold.
const onHold = job => !!job.hold && closedState(job) !== "closed" && !appliedAlready(job);
let queueHeld = () => {};  // (key, {hold, note}): queue.js redraws its list with them

const holdButton = job => actButton("hold", { title: "Set this job aside for now, with a reason if you like.",
  onclick: () => askHoldReason(job) });

// Add one line to the note; returns the entry it made (the newest), for Undo to take out again.
async function addHoldLine(job, text) {
  const r = await slowGuard(api("/api/note", { key: job.key, action: "add", text }));
  return { entry: r.entries.reduce((a, b) => (b.id > a.id ? b : a)), note: r.note };
}
const undoHoldLine = (job, id, was) => async () => {
  try {
    const r = await api("/api/note", { key: job.key, action: "delete", id });
    queueHeld(job.key, { hold: was, note: r.note });
  } catch (e) { toast(e.message); }
};

async function holdJob(job, reason) {
  // one line of the note: no line breaks, and nothing that reads as a new dated entry
  const why = reason.replace(/\s+/g, " ").replace(/(\d{4}-\d{2}-\d{2}):/g, "$1").trim();
  const done = pending(document.getElementById("job-" + job.key));
  let added;
  try { added = await addHoldLine(job, why ? `HOLD: ${why}` : "HOLD"); }
  catch (e) { done(); toast(e.message); return; }
  queueHeld(job.key, { hold: { day: added.entry.day, text: why }, note: added.note });
  toast(`On hold: ${job.title}`, undoHoldLine(job, added.entry.id, null), "onward", "Undo", HOLD_UNDO_MS);
}

async function releaseJob(job, button) {
  const was = job.hold, done = pending(null, button, "Bringing back…");
  let added;
  try { added = await addHoldLine(job, "UNHOLD"); }
  catch (e) { done(); toast(e.message); return; }
  queueHeld(job.key, { hold: null, note: added.note });
  toast(`Back in the queue: ${job.title}`, undoHoldLine(job, added.entry.id, was), "onward", "Undo", HOLD_UNDO_MS);
}

// The question the Hold button asks. Enter holds with no reason; the suggestion holds with it in one click.
function askHoldReason(job) {
  const input = h("input", { type: "text", class: "hold-why", maxlength: 200, "aria-label": "Reason (optional)",
    placeholder: "Reason (optional)" });
  const go = reason => { close(); holdJob(job, reason); };
  const form = h("form", { onsubmit: e => { e.preventDefault(); go(input.value); } },
    input,
    h("button", { class: "hold-suggest", type: "button", onclick: () => go(HOLD_SUGGESTION) },
      icon("pause", 12), upFirst(HOLD_SUGGESTION)),
    h("div", { class: "row hd-acts" },
      h("button", { class: "btn", type: "button", onclick: () => close() }, "Cancel"),
      h("button", { class: "btn primary", type: "submit" }, "Hold")));
  const box = h("div", { class: "dialog hold-dialog hold-ask", role: "dialog", "aria-modal": "true",
    "aria-label": `Hold ${job.title} at ${job.company}` },
    h("div", { class: "hd-head" }, h("span", { class: "hold-mark" }, icon("pause", 18)), h("h2", {}, "Hold this job")),
    h("p", { class: "muted" }, `${job.title} · ${job.company}`), form);
  const close = askOver(box, input);
}

// The list under the Queue's cards; null when nothing is held.
function onHoldList(jobs) {
  if (!jobs.length) return null;
  const row = job => h("article", { class: "held-job", "data-held": job.key },
    h("button", { type: "button", class: "held-title", title: "See the job's details",
      onclick: () => openDetails(job.key) }, job.title),
    h("div", { class: "held-co" }, job.company, h("span", { class: "hold-badge" }, icon("pause", 10), "On hold")),
    h("p", { class: job.hold.text ? "held-why" : "held-why muted" }, job.hold.text || "No reason given"),
    h("div", { class: "held-foot" },
      h("span", { class: "muted small" }, job.hold.day ? `Held ${fmtDay(job.hold.day, localDay(new Date().toISOString()))}` : ""),
      actButton("queue", { onclick: e => releaseJob(job, e.currentTarget) }, "Back to queue")));
  return h("section", { class: "held-list", "aria-label": "Jobs on hold" },
    h("h3", {}, icon("pause", 15), `On hold (${jobs.length})`),
    h("p", { class: "muted" }, "Left out of the order until you bring them back."),
    h("div", { class: "held-grid" }, jobs.map(row)));
}
