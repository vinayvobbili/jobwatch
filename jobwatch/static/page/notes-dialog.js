"use strict";
// The Notes button of an application card: a large dialog (the Referrals dialogs' frame) with the notes as a timeline.
// Two columns on a wide screen: add a note, search, and the entries newest first on the left; the chosen entry in full on
// the right (paragraphs kept, Edit and Delete). The arrow keys step between entries ("3 of 12"), Esc and a click outside
// close it and focus goes back to the button. The entries are stored one by one (notestore.py); see notes-timeline.js.
const noteButtons = new Map();  // application key: its Notes button (the dialog's way back, and its count)

function notesButton(a, d) {
  const b = h("button", { class: "btn ghost notes-btn", type: "button", "aria-haspopup": "dialog",
    title: "Read and add notes, newest first", onclick: () => openNotes(a, d) }, icon("note", 14), "Notes",
    a.note_count ? h("span", { class: "nb", "aria-label": `${a.note_count} dated entries` }, String(a.note_count)) : null);
  noteButtons.set(a.key, b);
  return b;
}

function openNotes(a, d) {
  let query = "", editing = false, leftTop = 0, frame;
  const entries = () => a.note_entries || [];
  const draw = (i, put, head) => {
    const all = entries(), e = all[i];
    const keepOn = () => { editing = false; frame.redraw(); };
    const search = noteSearch(v => {
      query = v;
      left.querySelectorAll(".nd-list li").forEach((li, n) => { li.hidden = !noteMatches(all[n], query); });
      none.hidden = !all.length || left.querySelector(".nd-list li:not([hidden])") !== null;
    });
    search.value = query; search.hidden = all.length < 3;
    const none = h("p", { class: "muted small", hidden: true }, "No note matches.");
    const list = h("ol", { class: "nd-list" }, all.map((x, n) => h("li", { hidden: !noteMatches(x, query) },
      h("button", { class: "nd-item" + (n === i ? " on" : ""), type: "button", "aria-current": n === i ? "true" : null,
        onclick: () => { editing = false; frame.show(n); } },
      h("div", { class: "nt-head" }, noteWhen(x, d), noteTag(x)), h("div", { class: "nd-snip" }, x.text.replace(/\s+/g, " "))))));
    const left = h("div", { class: "rk-col nd-left" }, h("div", { class: "rk-card" },
      h("h4", { class: "rk-h" }, icon("note", 13), " Notes, newest first"),
      noteAddBox(a, () => { editing = false; query = ""; frame.show(0); }), search,
      all.length ? null : h("p", { class: "muted" }, "No notes yet. What happens next goes here."), none, list));
    left.onscroll = () => { leftTop = left.scrollTop; };
    const view = e && (editing ? noteEditor(a, d, e, keepOn, () => { editing = false; frame.redraw(); })
      : h("div", {}, noteBody(e.text)));
    const right = h("div", { class: "rk-col nd-right" }, h("div", { class: "rk-card nd-view" },
      e ? h("div", { class: "nt-head" }, noteWhen(e, d), noteTag(e), editing ? null : h("span", { class: "nt-acts" },
        h("button", { class: "btn ghost small", type: "button", onclick: () => { editing = true; frame.redraw(); } }, icon("pencil", 12), "Edit"),
        h("button", { class: "btn ghost small", type: "button", onclick: () => noteDelete(a, e, keepOn) }, icon("x", 12), "Delete")))
        : null,
      view || h("p", { class: "muted" }, "Pick a note on the left to read it here.")));
    put(`Notes: ${a.company}, ${a.title}`, head(monogram(a.company), a.company, `${a.title} · ${stageLabel(a.status)}`),
      h("div", { class: "rk-body notes-body" }, left, right));
    left.scrollTop = leftTop;
    setTimeout(() => left.querySelector(".nd-item.on")?.scrollIntoView({ block: "nearest" }), 0);
  };
  frame = refFrame(0, 0, { noun: "note", count: () => entries().length, back: () => noteButtons.get(a.key), draw });
}
