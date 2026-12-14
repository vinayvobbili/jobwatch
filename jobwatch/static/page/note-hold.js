"use strict";
// A job's note, one dated entry to a line, and the hold an entry puts on the job. An entry that starts with HOLD
// ("2026-12-13: HOLD: ...") holds the job until a later one starts with UNHOLD or HOLD LIFTED: the card's Note row
// highlights it, the bottom line says "On hold", and Apply asks first. applynext.held reads the same words for the order.

// The note's entries, oldest first (as stored: Store.add_note appends), as [day, text]. A line starts at a newline or
// at a date with a colon; a dated HOLD or UNHOLD needs no colon. Text before the first date has no day.
function noteLines(note) {
  return String(note || "").split(/\n+|\s+(?=\d{4}-\d{2}-\d{2}(?::\s|\s+(?:un-?)?hold\b))/i)
    .map(p => p.trim().replace(/\s+/g, " "))
    .map(p => { const m = p.match(/^(\d{4}-\d{2}-\d{2})(?!\d)\s*[:–—-]?\s*(.*)$/); return m ? [m[1], m[2]] : ["", p]; })
    .filter(e => e[1]);
}
// The order they are shown in, as indexes into noteLines: latest date on top, and on one date the later-added first.
// An undated line stays under the entry it follows. The stored note keeps its own order.
function noteOrder(note) {
  const groups = [];
  noteLines(note).forEach(([day], i) => {
    if (day || !groups.length) groups.push({ day, at: [i] }); else groups[groups.length - 1].at.push(i);
  });
  return groups.reverse().sort((a, b) => b.day.localeCompare(a.day)).flatMap(g => g.at);
}
const HOLD_LIFTED =/^(?:un-?hold\b|hold\s+lifted\b)/i;
const HOLD_STARTS = /^hold\b\s*[:,.–—-]*\s*/i;
// The hold in force, as { day, text (without the word HOLD), index (in noteLines) }, or null.
function jobHold(note) {
  let hold = null;
  noteLines(note).forEach(([day, text], index) => {
    if (HOLD_LIFTED.test(text)) hold = null;
    else if (HOLD_STARTS.test(text)) hold = { day, index, text: text.replace(HOLD_STARTS, "") };
  });
  return hold;
}
// Held jobs after all the others, each group in the order given: what a sort by worth or by age does with a hold
// ("Apply next" leaves them out of its order itself).
function heldLast(jobs) { return [...jobs.filter(j => !jobHold(j.note)), ...jobs.filter(j => jobHold(j.note))]; }
function noteTitle(note) {
  const lines = noteLines(note);
  return noteOrder(note).map(i => lines[i]).map(([day, text]) => day ? `${day}: ${text}` : text).join("\n");
}
const holdBadge = () => h("span", { class: "hold-badge" }, icon("pause", 10), "HOLD");

// The card's Note row: the latest `most` lines (and the hold, however old), latest on top, each cut to one line.
// `open` (a job's key): the earlier ones are a button that opens its details, which have every entry in full.
function noteBlock(note, { open = null, most = 3 } = {}) {
  const lines = noteLines(note);
  if (!lines.length) return null;
  const hold = jobHold(note);
  const shown = noteOrder(note).filter((i, n) => n < most || i === hold?.index);
  const more = lines.length - shown.length;
  return h("div", { class: "note note-lines", title: noteTitle(note) },
    shown.map(i => {
      const [day, text] = lines[i], held = i === hold?.index;
      return h("div", { class: held ? "nl nl-hold" : "nl" }, held ? holdBadge() : null,
        day ? [h("span", { class: "nl-day" }, `${day}:`), " "] : null, held ? hold.text : text);
    }),
    more && open ? h("button", { class: "nl-more", type: "button", onclick: () => openDetails(open) }, `+${more} earlier`) : null);
}

// The bottom line of a job on hold, in place of its advice; null when nothing holds it, or nothing is left to hold
// (skipped, snoozed, applied or closed).
const CARD_NOTES = new Map();  // key: the note each card was last drawn with (advice asked again comes without it)
function heldVerdict(job) {
  if (NO_BOTTOM_LINE.includes(job.status) || APPLIED.includes(job.status) || closedState(job) === "closed") return null;
  const hold = jobHold("note" in job ? job.note : CARD_NOTES.get(job.key));
  if (!hold) return null;
  const text = hold.text ? `On hold: ${hold.text}` : "On hold";
  return h("div", { class: "verdict onhold", "data-verdict": job.key, title: text },
    h("span", { class: "vic" }, icon("pause", 14)), h("span", { class: "vtext" }, text));
}

// A small question over whatever is open: Esc and the backdrop close it, focus goes back after. Its keys are read at
// the window, ahead of the dialog it may be opened over. Returns close().
function askOver(box, first) {
  const back = document.activeElement;
  const close = () => { shade.remove(); window.removeEventListener("keydown", keys, true); back?.focus?.(); };
  const keys = e => {
    if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") { e.stopImmediatePropagation(); trapTab(box, e); }
  };
  const shade = h("div", { class: "overlay hold-shade", style: "display:flex",
    onclick: e => { if (e.target === shade) close(); } }, box);
  window.addEventListener("keydown", keys, true);
  document.body.append(shade);
  first.focus();
  return close;
}

// Asked before Apply opens the form of a job on hold. "Apply anyway" is a link (it opens even where no script could);
// `then` gets its click.
function askHold(hold, href, then) {
  const why = hold.text.replace(/[.\s]+$/, "");
  const say = `This job is on hold${why ? `: ${why}` : ""}. Apply anyway?`;
  const keep = h("button", { class: "btn primary", type: "button", onclick: () => close() }, "Keep it on hold");
  const go = h("a", { class: "btn hold-go", href, target: "_blank", rel: "noopener",
    onclick: e => { close(); then?.(e); } }, "Apply anyway");
  const box = h("div", { class: "dialog hold-dialog", role: "alertdialog", "aria-modal": "true", "aria-label": say },
    h("div", { class: "hd-head" }, holdBadge(), h("h2", {}, "Held")), h("p", {}, say),
    h("div", { class: "row hd-acts" }, go, keep));
  const close = askOver(box, keep);
}
