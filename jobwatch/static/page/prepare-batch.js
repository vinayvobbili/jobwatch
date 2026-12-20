"use strict";
// "Batch Prepare" on the Queue: the button in the status row and its modal. The modal holds what is being prepared
// (prepare-many.js) and, in the same box, the picker that starts a batch (prepare-picker.js). Closed, the button still
// says how a run is going ("3 of 9" and its seconds) and how many packets wait for review.
const BATCH = { data: null, error: "", timer: 0, button: null, placed: false, dialog: null, seq: 0 };

// The run that is going: what is still moving and what was asked for since its oldest; null when nothing moves.
function pmRun(items) {
  const active = items.filter(i => PM_ACTIVE.includes(i.state));
  if (!active.length) return null;
  const since = active.map(i => i.added || i.since || "").sort()[0];
  const n = Math.max(items.filter(i => (i.added || i.since || "") >= since).length, active.length);
  return { n, done: n - active.length, since: Date.parse(since) || Date.now() };
}

function batchPaint() {
  const b = BATCH.button, items = BATCH.data?.items || [], run = pmRun(items), ready = BATCH.data?.review.length || 0;
  const said = JSON.stringify([run, ready]);
  if (b && b.dataset.said !== said) {
    b.dataset.said = said;
    const tick = h("span", { class: "bp-tick" });
    if (run) spinnerClock(tick, { since: run.since, key: `pm-batch:${run.since}`, short: true });
    fill(b, icon("sparkle", 13), "Batch Prepare",
      run ? h("span", { class: "bp-run" }, h("span", { class: "busy-spin", "aria-hidden": "true" }),
        h("span", { class: "bp-count" }, `${run.done} of ${run.n}`), tick) : null,
      ready ? h("span", { class: "bp-ready" }, `${ready} ready`) : null);
  }
  BATCH.dialog?.draw();
}

// What the server says now; asked again while something moves and there is someone to tell.
async function batchLoad() {
  clearTimeout(BATCH.timer);
  const ask = ++BATCH.seq;
  try {
    const data = await api("/api/prepare/many");
    if (ask === BATCH.seq) batchShow(data);
  } catch (e) {
    if (ask !== BATCH.seq) return;
    BATCH.error = e.message;
    batchPaint();
  }
}
function batchShow(data) {
  BATCH.data = data;
  BATCH.error = "";
  batchPaint();
  clearTimeout(BATCH.timer);
  if (data.items.some(i => PM_ACTIVE.includes(i.state))) BATCH.timer = setTimeout(batchTick, 4000);
}
function batchTick() {
  BATCH.placed = BATCH.placed || !!BATCH.button?.isConnected;
  if (BATCH.dialog || !BATCH.placed || BATCH.button.isConnected) batchLoad();  // else the Queue was left
}

function batchPrepareButton() {
  const b = h("button", { class: "btn batch-open", type: "button", "aria-haspopup": "dialog", onclick: openBatchPrepare,
    title: "Prepare several queued jobs in the background, now or overnight at half price" });
  BATCH.button = b;
  BATCH.placed = false;
  batchPaint();
  batchLoad();
  return b;
}

function openBatchPrepare() {
  const back = document.activeElement;
  let picker = null, leftOpen = false;
  const shade = h("div", { class: "overlay story-shade pm-shade", style: "display:flex",
    onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog pm-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Batch Prepare", tabindex: "-1" });
  const body = h("div", { class: "sd-body" });
  const close = () => {
    BATCH.dialog = null;
    shade.remove(); document.removeEventListener("keydown", keys, true);
    (back?.isConnected ? back : BATCH.button)?.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a packet's Prepare dialog is over this one: it answers first
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e);
  };
  const act = (path, key) => async () => {
    try { batchShow(await api(path, { key })); } catch (e) { toast(e.message); }
  };
  const list = () => {
    picker = null;
    BATCH.dialog.draw();
    body.querySelector("[data-k=pick]")?.focus();
  };
  const pick = () => {
    picker = prepPickerView({ back: list, started: data => { list(); batchShow(data); } });
    fill(body, picker);
    box.scrollTop = 0;
    box.focus();
  };
  const draw = () => {
    if (picker) return;  // the ticks stay as they are while the run behind moves on
    const on = body.contains(document.activeElement) ? document.activeElement.dataset.k : null;
    const left = body.querySelector("details.pm-left");
    if (left) leftOpen = left.open;
    fill(body, BATCH.error ? h("p", { class: "small error" }, BATCH.error) : null,
      BATCH.data ? prepBatchView(BATCH.data, { act, pick }) : BATCH.error ? null : loadingNote("Reading what's being prepared…"));
    const now = body.querySelector("details.pm-left");
    if (now) now.open = leftOpen;
    if (on) (body.querySelector(`[data-k="${CSS.escape(on)}"]`) || box).focus({ preventScroll: true });
  };
  box.append(h("div", { class: "sd-head" }, icon("sparkle", 18), h("h2", {}, "Batch Prepare"), closeButton(close)), body);
  shade.append(box);
  document.body.append(shade);
  document.addEventListener("keydown", keys, true);
  BATCH.dialog = { draw };
  draw();
  box.focus();
  batchLoad();
}
