"use strict";
// The travel a posting asks for (travel.py, `job.travel`) against the most you'll accept (filters.max_travel): its badge
// on a card's meta line, the Check row's question about an "up to" figure, and Settings' chips for the limit. A stated
// requirement above the limit is also a must-have you'd answer No to (knockoutLine quotes it, with Apply anyway).
function travelBadge(job) {
  const t = job?.travel;
  if (!t) return null;
  const kept = t.over && job.knockout?.kept;
  const note = t.over ? `Requires more than your ${t.limit}% limit` + (kept ? ", kept in the picks anyway." : ".")
    : t.ask ? `Above your ${t.limit}% limit, but only “up to”: ask how much it really is.` : "";
  return h("span", { class: "badge travel" + (t.over && !kept ? " over" : t.ask ? " ask" : ""),
    title: [note, `The posting says: “${t.quote}”`, t.by === "ai" ? "Read by the fit scorer's model." : ""]
      .filter(Boolean).join("\n") },
    icon("plane", 12), t.label + (t.over ? (kept ? " (kept)" : ": over your limit") : ""));
}
// The Check row, for a ceiling above the limit: a flag, never a reason to leave the job out.
function travelLine(job) {
  const t = job.travel;
  return t?.ask ? h("div", { class: "travel-ask", title: `The posting says: “${t.quote}”` },
    `${t.label}, above your ${t.limit}% limit: ask how much it really is.`) : null;
}

// Settings: the most travel you'll accept, as chips. A figure written in the watchlist by hand gets a chip of its own.
const TRAVEL_STEPS = [0, 10, 25, 50, 75];
function travelChips(value) {
  const set = value === null || value === undefined || value === "off" || value === false ? null : parseInt(value, 10);
  const steps = [...new Set([...TRAVEL_STEPS, ...(set === null ? [] : [set])])].sort((a, b) => a - b);
  const out = { value: set };
  out.el = segmented([[null, "Off"], ...steps.map(n => [n, n ? `${n}%` : "None"])], set, k => {
    out.value = k;
    out.el.dispatchEvent(new Event("change", { bubbles: true }));  // Settings' "Unsaved changes"
  });
  return out;
}
