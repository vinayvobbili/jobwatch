"use strict";
// "What should change?" in the Prepare dialog (prepare-dialog.js), under the resume and under the cover letter: a line
// that redoes that document now, or waits for tonight's batch (prepnotes.py), for this job or for every job in it, with
// "keep for later nights too" for a note that should shape every night after. The model may only pick, order and reword
// the facts the resume already shows: a request no confirmed fact supports is named back, never written in. Below the
// box: what the last redo changed, what it couldn't show, the notes waiting for tonight (each removable) and which
// notes shaped the packet made for this job. The box is made once per dialog, so a redraw never loses what's typed;
// `update(state)` redraws the rest from what /api/prepare says.
const NOTE_WHAT = { resume: "resume", cover: "cover letter" };
function prepNoteBox(ctl, what, refresh) {
  const job = ctl.job;
  let state = null, scope = "job", when = "now", sending = false;
  const text = h("textarea", { rows: 2, maxlength: 600, class: "pn-text", "aria-label": `What should change in the ${NOTE_WHAT[what]}?`,
    placeholder: what === "resume" ? "For example: lead with the detection work, keep it to one page"
      : "For example: shorter, and open with why this team" });
  const keep = h("input", { type: "checkbox" });
  const keepLabel = h("label", { class: "pn-keep small", title: "Off: the note is used once, in tonight's batch. On: every " +
    "night's batch uses it until you remove it (Settings and the Queue list it)." }, keep, " Keep for later nights too");
  const go = h("button", { class: "btn", type: "button", "data-run": `note-${what}` });
  const msg = h("span", { class: "small muted", role: "status", "aria-live": "polite" });
  const after = h("div", { class: "pn-after" });
  const scopes = segmented([["job", "This job"], ["night", "Every job in tonight's batch"]], scope, v => { scope = v; drawChoices(); });
  const whens = segmented([["now", "Now"], ["night", "Tonight's batch"]], when, v => { when = v; drawChoices(); });
  const whenHost = h("div", { class: "pn-when" }, whens);
  const drawChoices = () => {
    // every job tonight can't be redone now: it is a note for the batch
    whenHost.hidden = scope === "night";
    keepLabel.hidden = scope !== "night";
    const now = scope === "job" && when === "now";
    go.textContent = now ? (what === "resume" ? "Rebuild with this note" : "Redraft with this note") : "Save for tonight";
    go.title = now ? `Redo the ${NOTE_WHAT[what]} now with this note, at the normal price. The earlier version is kept.`
      : `Kept for tonight's batch (half price). Nothing runs now.`;
    go.disabled = sending || (now && !!ctl.busy);
  };
  go.onclick = async () => {
    const note = text.value.trim();
    if (!note) { msg.textContent = "Write what should change first."; text.focus(); return; }
    if (scope === "job" && when === "now") {
      msg.textContent = "";
      text.value = ""; delete text.dataset.typed;
      if (what === "resume") await ctl.run(["tailor"], { note });
      else await ctl.run(["cover"], { tone: ctl.toneNow?.() || "direct", emphasis: note });
      return;
    }
    sending = true; drawChoices();
    try {
      const r = await api("/api/prepare/note", { text: note, what, scope, key: job.key, keep: keep.checked });
      text.value = ""; delete text.dataset.typed; keep.checked = false;
      msg.textContent = r.night_on ? "Saved for tonight's batch." : "Saved. Overnight packets are off: turn them on in " +
        "Settings > Prepare, or the note waits until you do.";
      if (state) state.notes = r.notes.filter(n => n.scope === "night" || n.key === job.key);
      update(state);
      refresh?.();
    } catch (e) { msg.textContent = e.message; }
    sending = false; drawChoices();
  };
  const remove = async n => {
    try {
      const r = await api("/api/prepare/note/remove", { id: n.id });
      if (state) state.notes = r.notes.filter(x => x.scope === "night" || x.key === job.key);
      update(state);
    } catch (e) { msg.textContent = e.message; }
  };
  const noteLine = (n, removable) => h("li", {}, h("span", { class: "pn-scope" }, n.scope === "night"
      ? (n.keep ? "Every night" : "Tonight, every job") : "Tonight, this job"), " ", h("q", {}, n.text),
    removable ? h("button", { class: "btn ghost small", type: "button", title: "Remove this note", "aria-label": `Remove the note: ${n.text}`,
      onclick: () => remove(n) }, "Remove") : null);
  // What the last redo changed: the lines added and taken out, and what the note asked that no confirmed fact shows.
  const redoBlock = r => {
    if (!r || what !== "resume") return null;
    const lines = (list, sign, cls) => list.map(t => h("li", { class: cls }, h("span", { "aria-hidden": "true" }, sign), " ", t));
    return h("div", { class: "pn-redo" },
      h("p", { class: "small" }, h("b", {}, `Redone ${r.at ? fmtDay(r.at.slice(0, 10)) + " " : ""}with: `), h("q", {}, r.note),
        r.version ? h("span", { class: "muted" }, ` · version ${r.version}, the earlier PDF kept aside`) : null),
      r.not_shown?.length ? h("p", { class: "pn-unshown small" }, "⚠️ No confirmed fact shows: ", r.not_shown.join("; "),
        ". Nothing was added for it; confirm it in resume-kit first if it is true.") : null,
      r.added?.length || r.removed?.length ? h("ul", { class: "pn-diff small" },
        lines(r.added || [], "+", "add"), lines(r.removed || [], "−", "del"))
        : h("p", { class: "small muted" }, "Only the order changed, or nothing did."));
  };
  const update = s => {
    state = s;
    if (!s) return;
    const mine = (s.notes || []).filter(n => n.what === what);
    const shaped = (s.packet?.notes || []).filter(n => n.what === what);
    fill(after,
      redoBlock(s.redo),
      shaped.length ? h("p", { class: "small pn-shaped" }, "The overnight packet was made with: ",
        shaped.map((n, i) => [i ? "; " : "", h("q", {}, n.text)])) : null,
      mine.length ? [h("p", { class: "small muted" }, s.night_on ? "Waiting for tonight's batch:"
        : "Waiting for tonight's batch (overnight packets are off in Settings > Prepare, so they wait until you turn them on):"),
      h("ul", { class: "pn-notes small" }, mine.map(n => noteLine(n, true)))] : null);
    drawChoices();
  };
  drawChoices();
  const el = h("div", { class: "prep-note", "data-what": what },
    h("p", { class: "pn-head small" }, h("b", {}, "What should change?"), " ",
      h("span", { class: "muted" }, "Optional. It only picks, orders and rewords facts your resume already shows; " +
        "anything none of them supports is named back to you, never added.")),
    text,
    h("div", { class: "pn-choices" }, h("div", { class: "pn-scope-pick" }, scopes), whenHost, keepLabel, go),
    msg, after);
  el.update = update;
  el.redraw = drawChoices;
  return el;
}
