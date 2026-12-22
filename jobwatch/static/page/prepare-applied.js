"use strict";
// The Prepare dialog's way back from the application's tab (openPrepare's foot, prepare-dialog.js). The extension records
// a Submit it sees by itself; this reads the job again when the page is shown again and every 20 s while the form is
// open, so the dialog, the Queue and its Ready to Apply group follow. "I applied" is always there beside Apply, and once
// the page is back after Apply it asks "Did you submit it?": only a click marks the job applied (Mark applied's own
// path, with its Undo), never a guess. `refresh` reads /api/prepare again and calls seen() with the job's status.
const PREP_LOOK_MS = 20000;

function prepAppliedFlow({ job, refresh, redraw }) {
  let opened = false, asking = false, applied = null, timer = 0, lastBack = 0;
  const look = () => {
    clearTimeout(timer);
    if (opened && !applied) timer = setTimeout(refresh, PREP_LOOK_MS);
  };
  // gone from the Queue, and from its Ready to Apply group and count (a redraw: mark() only takes the card out)
  const leaveQueue = () => {
    queueJobs = (queueJobs || []).filter(j => j.key !== job.key);
    if (tab === "queue") render();
    refreshQueueCount();
  };
  const markIt = async () => {
    asking = false;
    const listed = (queueJobs || []).find(j => j.key === job.key) || job;
    if (await mark(listed, "applied", null, `Marked applied: ${job.title}`, "queued", () => refresh())) {
      applied = true;
      leaveQueue();
      refresh();
    }
    else redraw();
  };
  const flow = {
    // Apply pressed: the form is open in its own tab now
    opened: () => { opened = true; asking = false; applied = false; look(); },
    // the page shown again (visibilitychange, window focus): read the job; after Apply, ask
    back: () => {
      if (Date.now() - lastBack < 1000) return;  // (focus and visibilitychange together are one return)
      lastBack = Date.now();
      if (opened && !applied) asking = true;
      refresh();
    },
    // each /api/prepare answer: an application recorded meanwhile (the extension, another tab) leaves the Queue's lists
    seen(status) {
      const now = APPLIED.includes(status);
      if (now && applied === false) {
        asking = false;
        leaveQueue();
      }
      applied = now;
      look();
    },
    stop: () => clearTimeout(timer),
    asking: () => asking && !applied,
    // the foot's buttons before Apply: "I applied", or Yes and Not yet while asking
    buttons() {
      if (flow.asking()) {
        return [h("button", { class: "btn primary pa-yes", type: "button", "data-applied": "yes", onclick: markIt,
          title: "Record it as applied, as Mark applied does. Undo takes it back." }, icon("check", 14), "Yes, applied"),
        h("button", { class: "btn pa-not", type: "button", "data-applied": "not-yet",
          onclick: () => { asking = false; redraw(); } }, "Not yet")];
      }
      return [h("button", { class: "btn pa-mark", type: "button", "data-applied": "mark", onclick: markIt,
        title: "You submitted the form: record it as applied, as Mark applied does. Undo takes it back." },
        icon("check", 14), "I applied")];
    },
  };
  return flow;
}
