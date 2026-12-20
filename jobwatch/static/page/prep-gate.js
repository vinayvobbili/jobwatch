"use strict";
// The ready bar (prepgate.py, `prepare.ats_floor`): a tailored resume that shows less than the bar's share of the
// posting's real keywords "needs work". Its badge sits beside the keyword badge on a Queue card and on a packet in
// "Prepare several"; a click opens the keyword pass, where a click on a keyword you have lifts it. Nothing is drawn
// when the packet meets the bar or no bar is set.
function prepGateBadge(gate, key = "") {
  if (!gate || gate.passed !== false) return null;
  const figure = gate.percent == null ? `bar ${gate.floor}%` : `${gate.percent}% of ${gate.floor}%`;
  const miss = (gate.missing || []).slice(0, 6);
  const title = `Needs work before it counts as ready: the resume shows ${gate.percent ?? "too few"}% of the posting's ` +
    `real keywords, and your bar is ${gate.floor}%.` + (miss.length ? ` Missing: ${miss.join(", ")}.` : "") +
    (gate.why ? ` (${gate.why})` : "") + " Add the ones that are true of you in the keyword pass, or redo the resume " +
    "with a note; you review and submit every application.";
  return h("span", { class: "gate-badge", "data-gate": key || null, title, role: "note" },
    icon("alert", 12), "Needs work", h("small", {}, figure));
}
// The line under a packet in "Prepare several": what it misses, in words, with the bar.
function prepGateLine(gate) {
  if (!gate || gate.passed !== false) return null;
  const miss = (gate.missing || []).slice(0, 6);
  return h("p", { class: "gate-line small" }, prepGateBadge(gate), " ",
    miss.length ? ["Missing: ", miss.map((m, i) => [i ? ", " : "", h("b", {}, m)])] : "Too few of the posting's keywords",
    gate.why ? h("span", { class: "muted" }, ` · ${gate.why}`) : null);
}
