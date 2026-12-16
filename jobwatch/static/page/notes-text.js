"use strict";
// The words of an application's note entries, as the timeline shows them (notes-timeline.js, notes-dialog.js). Pure
// functions, nothing here reads the page. The entries themselves are stored by jobwatch (notestore.py): this is only how
// they are said.

// Who wrote an entry, as the tag says it (the icon is one of core.js's). "" is an older entry nobody can tell.
const NOTE_SOURCES = {
  you: { label: "You", icon: "user", tip: "Written by you" },
  email: { label: "Email", icon: "inbox", tip: "From a status email" },
  round: { label: "Round", icon: "calendar", tip: "About an interview round" },
  jobwatch: { label: "jobwatch", icon: "sparkle", tip: "Recorded by jobwatch itself" },
};

// How long ago a day was, short: "today", "yesterday", "5d ago", "3w ago", "4mo ago", "2y ago"; "in 2d" for a day to come.
function noteAgo(day, today) {
  if (!day || !today) return "";
  const n = Math.round((Date.parse(today) - Date.parse(day)) / 86400000);
  if (Number.isNaN(n)) return "";
  if (n < 0) return `in ${-n}d`;
  if (n === 0) return "today";
  if (n === 1) return "yesterday";
  if (n < 14) return `${n}d ago`;
  if (n < 60) return `${Math.floor(n / 7)}w ago`;
  if (n < 700) return `${Math.floor(n / 30)}mo ago`;
  return `${Math.floor(n / 365)}y ago`;
}

// An entry's text as paragraphs: its own line breaks and blank lines kept, and a long unbroken run (an email pasted as
// one line) cut after a sentence so no paragraph is longer than about 300 characters.
function notePieces(text, most = 300) {
  const out = [];
  for (const block of String(text || "").split(/\n+/).map(s => s.trim()).filter(Boolean)) {
    if (block.length <= most) { out.push(block); continue; }
    let run = "";
    for (const sentence of block.split(/(?<=[.!?])\s+/)) {
      if (run && (run + " " + sentence).length > most) { out.push(run); run = ""; }
      run = run ? `${run} ${sentence}` : sentence;
    }
    if (run) out.push(run);
  }
  return out;
}

// Does an entry match what was typed in the search box: every word of it is in the entry's text, day or source.
function noteMatches(entry, query) {
  const words = String(query || "").toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const hay = `${entry.text} ${entry.day || entry.label || ""} ${NOTE_SOURCES[entry.source]?.label || ""}`.toLowerCase();
  return words.every(w => hay.includes(w));
}

// Is the text long enough that a three-line clamp is likely to cut it (so "Show more" is offered).
function noteIsLong(text) { return String(text || "").length > 220 || String(text || "").split("\n").length > 3; }
