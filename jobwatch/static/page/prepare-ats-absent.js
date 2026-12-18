"use strict";
// The keyword pass's "not in your facts" group: missing keywords a model found no fact shows and that name a product,
// platform or credential none of your facts names (a data platform you never used, a cloud certification), or that trip one of your
// guardrails (atsjudge.py). Collapsed and out of the way, one compact line each, never counted as a question; still
// overridable: "It's true of me" opens a box for your own words (only they can add it), "Not true of me" puts it with
// the real gaps. `p` is what atsPanel lends: choose(btn, row, action, term, said, word) and ATS_KIND.
function atsAbsentGroup(rows, by, p) {
  const one = m => {
    const row = h("div", { class: "ats-row ats-absent-row" });
    const words = h("input", { type: "text", maxlength: 300, hidden: true, "aria-label": `Where and how ${m.term} is true of you`,
      placeholder: "Where and how, in your own words" });
    const add = h("button", { class: "btn", type: "button", hidden: true, title: "Your words become the fact that backs it, and it " +
      "goes on the version's Key skills line" }, "Add with my words");
    const open = h("button", { class: "btn ghost", type: "button", title: "None of your facts names it, but it is true of you: " +
      "say where and how" }, "It's true of me");
    open.onclick = () => { open.hidden = true; words.hidden = add.hidden = false; words.focus(); };
    add.onclick = () => {
      if (words.value.trim().split(/\s+/).length < 3) { row.querySelector(".ats-err").textContent = "Say where and how, in a few words."; return words.focus(); }
      p.choose(add, row, "confirm", m.add || m.term, words.value.trim(), "Adding…");
    };
    words.onkeydown = e => { if (e.key === "Enter") add.click(); };
    const no = h("button", { class: "btn ghost", type: "button", title: "A real gap, kept apart (for every job)" }, "Not true of me");
    no.onclick = () => p.choose(no, row, "gap", m.term);
    fill(row, h("div", { class: "ats-term" }, h("span", { class: "ats-miss" }, m.term),
      h("span", { class: "muted small" }, p.ATS_KIND[m.kind] + (m.why ? ` · ${m.why}` : "")),
      h("span", { class: "ats-acts ats-inline" }, open, no)),
      h("div", { class: "ats-acts" }, words, add), h("div", { class: "ats-err problems" }));
    return row;
  };
  return h("details", { class: "ats-group ats-absent" },
    h("summary", {}, h("span", { class: "ats-pill bad" }, "gap"), h("b", {}, ` Not in your facts (${rows.length})`),
      h("span", { class: "muted small" }, ` · products or credentials none of your facts names${by ? `, as ${by} read them` : ""}`)),
    rows.map(one));
}
