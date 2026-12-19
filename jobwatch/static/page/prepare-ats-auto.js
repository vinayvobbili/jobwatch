"use strict";
// The keyword pass's "Added, confirmed before" block (atsauto.py, setting ats.auto_add: facts): keywords you already
// confirmed, put on the tailored resume by themselves because a scanner matches words literally. Collapsed, with each
// keyword's evidence and an Undo; nothing here needs a click.
// `p` is what atsPanel lends: choose(btn, row, action, term, said, word).
function atsAutoGroup(rows, p) {
  const one = a => {
    const row = h("div", { class: "ats-row" }), undo = h("button", { class: "btn ghost", type: "button",
      title: `Take ${a.term} off the resume again; it is not added by itself on this job again` }, "Undo");
    undo.onclick = () => p.choose(undo, row, "remove", a.term, "", "Removing…");
    fill(row, h("div", { class: "ats-term" }, h("span", { class: "ats-miss" }, a.term),
        h("span", { class: "muted small" }, a.for && a.for !== a.term ? `for ${a.for}` : "")),
      (a.evidence || []).map(e => h("div", { class: "ats-ev small" }, h("span", { class: "ats-how" }, e.how),
        e.where ? h("b", {}, e.where + ": ") : null, e.text)),
      h("div", { class: "ats-acts" }, undo), h("div", { class: "ats-err problems" }));
    return row;
  };
  return h("details", { class: "ats-group ats-auto" },
    h("summary", {}, h("span", { class: "ats-pill good" }, "added"), h("b", {}, ` Added, confirmed before (${rows.length})`),
      h("span", { class: "muted small" }, " · you confirmed these keywords yourself; nothing to click")),
    rows.map(one));
}
