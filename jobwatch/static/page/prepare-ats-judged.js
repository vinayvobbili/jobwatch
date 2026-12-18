"use strict";
// What adding a missing keyword would print (resume-kit's Key skills line), and what that line would not say.
function atsPlan(m) {
  const p = m.plan || {};
  return [m.plan ? h("div", { class: "ats-plan small" }, h("span", { class: "muted" }, "would print: "), p.after) : null,
    p.note ? h("div", { class: "muted small" }, `Note: ${p.note}`) : null,
    m.limit ? h("div", { class: "muted small" }, h("b", {}, `Limit: ${m.limit}. `),
      "The line prints the keyword alone, so it is never added by itself.") : null];
}

// The keyword pass's "needs a glance" group: missing keywords no fact names in their own words, which narrower work
// (data/related.yaml) or a model (atsjudge.py) read one of your facts as showing, quoting it. Never added by itself.
// Each is a suggestion: one click adds it, that
// fact being your confirmation; "Add all" adds the group. Nothing is added without a click, and "Not true of me" and
// "Not a requirement" still answer it. `p` is what atsPanel lends: choose(btn, row, action, term, said, word),
// ignoreBtn(row, m), chooseAll(btn, action, terms, word) and ATS_KIND.
// A model's "implied" reading (the fact shows the work, not by its name) is marked as such, and the line it proposed
// from the fact, which the click confirms, shows under it when it says more than the quote.
function atsJudgedGroup(rows, by, p) {
  const one = m => {
    const row = h("div", { class: "ats-row" }), e = (m.evidence || [])[0] || {}, implied = e.how === "implied";
    const add = h("button", { class: "btn primary", type: "button", title: `Put ${m.add} on the version's Key skills line and rebuild the ` +
      "PDF; this fact and the line under it are kept as what confirms it (resume-kit; it stays within the page target or comes off again)" },
      icon("plus", 13), `Add ${m.add}`);
    add.onclick = () => p.choose(add, row, "add", m.term, "", "Adding…");
    const no = h("button", { class: "btn ghost", type: "button", title: "The fact doesn't really show it: a real gap, kept apart " +
      "(for every job)" }, "Not true of me");
    no.onclick = () => p.choose(no, row, "gap", m.term);
    fill(row, h("div", { class: "ats-term" }, h("span", { class: "ats-miss" }, m.term), h("span", { class: "muted small" }, p.ATS_KIND[m.kind])),
      h("div", { class: "ats-ev small" }, h("span", { class: "ats-how" + (implied ? " implied" : ""), title: implied
        ? `${by || "A model"} read this fact as showing the work ${m.term} names, though not by that name. Check it does: your click is the confirmation.`
        : `${by || "A model"} read this fact as showing it. Check it does: your click is the confirmation.` }, implied ? "implied by" : "your fact"),
        e.where ? h("b", {}, e.where + ": ") : null, h("q", {}, e.text || "")),
      m.said && m.said !== e.text ? h("div", { class: "ats-said small", title: "Kept with the keyword as your words for it: drawn only " +
        "from the fact above" }, h("span", { class: "muted" }, "confirms it as: "), m.said) : null,
      atsPlan(m),
      h("div", { class: "ats-acts" }, add, no, p.ignoreBtn(row, m)), h("div", { class: "ats-err problems" }));
    return row;
  };
  const all = rows.length > 1 ? h("button", { class: "btn", type: "button", title: "Add every keyword in this group, each confirmed " +
    "by the fact shown with it, and rebuild the PDF" }, icon("plus", 13), `Add all ${rows.length}`) : null;
  if (all) all.onclick = () => p.chooseAll(all, "add", rows.map(m => m.add), "Adding…");
  // one collapsed block: not added by itself, because a reading of a fact is not the fact's own words
  return h("details", { class: "ats-group ats-judged ats-glance" },
    h("summary", {}, h("span", { class: "ats-pill warn" }, "glance"), h("b", {}, ` Needs a glance (${rows.length})`),
      h("span", { class: "muted small" }, ` · your facts show these in other words${by ? `, as ${by} read them` : ""}; ` +
        "check each, your click is the confirmation")),
    all ? h("div", { class: "ats-ghead" }, h("span", {}), all) : null,
    rows.map(one));
}
