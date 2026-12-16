"use strict";
// An application's notes as a timeline: one entry to a row, newest first, each with its day, who wrote it, its words, and
// Edit and Delete (Undo for eight seconds). It is the Notes field of the Edit form (notesTimeline) and the pieces of the
// Notes dialog (notes-dialog.js). The entries are stored by jobwatch (notestore.py); every change goes to /api/note and
// the application takes the answer (its entries, how many, its text), so what is drawn is what is kept.

// One change to the note. `a` takes the answer, and the card's Notes button its new count.
async function noteCall(a, body) {
  const r = await api("/api/note", { key: a.key, ...body });
  a.note_entries = r.entries; a.note_count = r.count; a.note = r.note;
  const button = noteButtons.get(a.key);
  if (button?.isConnected) {
    button.querySelector(".nb")?.remove();
    if (a.note_count) button.append(h("span", { class: "nb", "aria-label": `${a.note_count} dated entries` }, String(a.note_count)));
  }
  return r;
}

// The day chip ("Dec 3" and how long ago) and the source tag of an entry.
function noteWhen(e, d) {
  const ago = noteAgo(e.day, d.today);
  return h("span", { class: "nt-when" + (e.day ? "" : " undated"), title: e.day || "" },
    h("b", {}, e.day ? fmtDay(e.day, d.today) : e.label || "Earlier notes"), ago ? h("i", {}, ago) : null);
}
function noteTag(e) {
  const s = NOTE_SOURCES[e.source];
  return s ? h("span", { class: `nt-src src-${e.source}`, title: s.tip }, icon(s.icon, 11), s.label) : null;
}
// An entry's words, a paragraph to each piece (an email's lines and breaks are kept; never one long line).
const noteBody = text => h("div", { class: "nt-text" }, notePieces(text).map(p => h("p", {}, p)));

// Delete an entry; its Undo (8 s) puts it back where it was. done() redraws whatever shows the entries.
async function noteDelete(a, e, done) {
  try {
    const r = await noteCall(a, { action: "delete", id: e.id });
    done();
    toast("Note deleted", async () => {
      try { await noteCall(a, { action: "restore", entry: r.removed }); done(); } catch (x) { toast(x.message); }
    }, null, "Undo", 8000);
  } catch (x) { toast(x.message); }
}

// The box that changes one entry's words (and its day when it has one): Save or Ctrl+Enter, Cancel; a refusal shows
// beside the buttons.
function noteEditor(a, d, e, done, cancel) {
  const text = h("textarea", { rows: 5, "aria-label": "The note's words" }); text.value = e.text;
  const day = e.day ? h("input", { type: "date", "aria-label": "Day" }) : null;
  if (day) day.value = e.day;
  const msg = h("span", { class: "small error", role: "alert" });
  const save = async () => {
    msg.textContent = "";
    try { await noteCall(a, { action: "edit", id: e.id, text: text.value, ...(day && day.value ? { day: day.value } : {}) }); done(); }
    catch (x) { msg.textContent = x.message; }
  };
  text.onkeydown = ev => { if (ev.key === "Enter" && (ev.metaKey || ev.ctrlKey)) { ev.preventDefault(); save(); } };
  setTimeout(() => text.focus(), 0);
  return h("div", { class: "nt-edit" }, text, h("div", { class: "row" }, day,
    h("button", { class: "btn primary", type: "button", onclick: save }, "Save"),
    h("button", { class: "btn", type: "button", onclick: cancel }, "Cancel"), msg));
}

// The box that adds an entry (dated today): Enter or the button; Shift+Enter is a new line.
function noteAddBox(a, done) {
  const text = h("textarea", { rows: 2, placeholder: "Add a note: what happened, who said what… (dated today)", "aria-label": "Add a note" });
  const msg = h("span", { class: "small error", role: "alert" });
  const button = h("button", { class: "btn primary", type: "button" }, icon("plus", 13), "Add note");
  // The box empties at once, so the next note can be typed while this one is saved; saves go one after another, in
  // the order typed, so the entries are written in that order.
  let saving = Promise.resolve();
  const add = () => {
    const words = text.value;
    if (!words.trim()) return;
    text.value = ""; msg.textContent = "";
    saving = saving.then(async () => {
      try { await noteCall(a, { action: "add", text: words }); done(); }
      catch (x) { msg.textContent = x.message; if (!text.value) text.value = words; }
    });
  };
  text.onkeydown = ev => { if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); add(); } };
  button.onclick = add;
  return h("div", { class: "nt-add" }, text, h("div", { class: "row" }, button, msg));
}

// The search box over the entries: calls onType(query) as it is typed.
function noteSearch(onType) {
  const q = h("input", { type: "search", class: "nt-search", placeholder: "Search the notes", "aria-label": "Search the notes" });
  q.oninput = () => onType(q.value);
  return q;
}

// One entry of the Edit form's timeline: its day and source, its words cut to three lines (Show more), Edit and Delete.
function noteRow(a, d, e, refresh) {
  const li = h("li", { class: "nt", "data-id": e.id });
  const view = () => {
    const body = noteBody(e.text); body.classList.add("clamp3");
    const more = noteIsLong(e.text) ? h("button", { class: "nt-more", type: "button", "aria-expanded": "false", onclick: () => {
      const open = body.classList.toggle("clamp3") === false;
      more.textContent = open ? "Show less" : "Show more"; more.setAttribute("aria-expanded", String(open));
    } }, "Show more") : null;
    fill(li, h("div", { class: "nt-head" }, noteWhen(e, d), noteTag(e), h("span", { class: "nt-acts" },
      h("button", { class: "btn ghost small", type: "button", title: "Change this note", onclick: edit }, icon("pencil", 12), "Edit"),
      h("button", { class: "btn ghost small", type: "button", title: "Delete this note (Undo for 8 seconds)",
        onclick: () => noteDelete(a, e, refresh) }, icon("x", 12), "Delete"))), body, more);
  };
  const edit = () => fill(li, h("div", { class: "nt-head" }, noteWhen(e, d), noteTag(e)), noteEditor(a, d, e, refresh, view));
  view();
  return li;
}

// The Notes field of the Edit form: add a note, search, the entries, and "Edit all as text" for the raw text. Changes to
// entries are saved at once (each has its Undo), so Cancel leaves them; only the raw text waits for Save: values() gives
// `note` when it was changed, else nothing.
function notesTimeline(a, d) {
  const list = h("ol", { class: "note-tl form" }), count = h("span", { class: "nb" });
  let query = "", raw = false;
  const rawText = h("textarea", { class: "notes-raw", rows: 9, "aria-label": "All the notes as text" });
  const rawHint = h("p", { class: "muted small" }, "The notes as one text. Each entry starts with its day (2026-11-20: …). Save stores it.");
  const toggle = h("button", { class: "btn ghost small", type: "button" });
  const search = noteSearch(v => { query = v; drawList(); });
  const empty = h("p", { class: "muted small" });
  const refresh = () => { drawList(); };
  const drawList = () => {
    const entries = a.note_entries || [], shown = entries.filter(e => noteMatches(e, query));
    count.textContent = String(entries.length); count.hidden = !entries.length;
    search.hidden = entries.length < 5;
    empty.textContent = entries.length ? (shown.length ? "" : "No note matches.") : "No notes yet.";
    fill(list, shown.map(e => noteRow(a, d, e, refresh)));
  };
  const pane = h("div", { class: "nt-pane" });
  const drawMode = () => {
    toggle.replaceChildren(raw ? icon("arrow", 12) : icon("file", 12), raw ? "Back to the timeline" : "Edit all as text");
    if (raw) { rawText.value = a.note || ""; fill(pane, rawHint, rawText); }
    else { fill(pane, noteAddBox(a, refresh), search, empty, h("div", { class: "nt-scroll" }, list)); drawList(); }
  };
  toggle.onclick = () => { raw = !raw; drawMode(); if (raw) rawText.focus(); };
  drawMode();
  return {
    el: h("div", { class: "notes-field" }, h("div", { class: "nt-top" }, h("label", {}, "Notes ", count), toggle), pane),
    value: () => (raw && rawText.value !== (a.note || "") ? rawText.value : undefined),
  };
}
