"use strict";
// Prepare's final check (prepcheck.py, POST /api/prepare/check): the resume and the newest cover letter read the way a
// careful reader would before you apply. What it put right in the resume (built again), what it checked and found fine,
// and what still needs your eye, said beside each document in the dialog (checkBlock) and in the check's own row.
const CHECK_MARK = { fixed: ["check", "Fixed"], open: ["alert", "Needs your eye"], ok: ["check", "Checked"],
  skipped: ["clock", "Not checked"] };
// One document's part of the check: what needs your eye first, then what was put right, then what was fine, folded.
function checkBlock(check, which) {
  const part = check?.[which];
  if (!part) return null;
  const items = part.items || [], by = s => items.filter(i => i.state === s);
  const open = by("open"), fixed = by("fixed"), fine = by("ok"), skipped = by("skipped");
  const list = (state, rows) => rows.length ? h("ul", { class: "pc-list", "data-state": state },
    rows.map(i => h("li", {}, icon(CHECK_MARK[state][0], 13), h("span", {}, i.say)))) : null;
  const head = open.length ? `${open.length} to look at` : items.length ? "Nothing left to look at" : "";
  return h("div", { class: "prep-check", "data-state": open.length ? "open" : "ok", role: "group",
    "aria-label": `Final check of the ${which === "cover" ? "cover letter" : "resume"}` },
    h("div", { class: "pc-top" }, icon("search", 14), h("b", {}, "Final check"),
      head ? h("span", { class: "pc-pill" }, head) : null,
      fixed.length ? h("span", { class: "pc-pill fixed" }, `${fixed.length} fixed`) : null,
      check.older ? h("span", { class: "pc-old" }, "older: run it again") : null),
    part.note ? h("p", { class: "small muted" }, part.note) : null,
    list("open", open), list("fixed", fixed), list("skipped", skipped),
    fine.length ? h("details", { class: "pc-fine" }, h("summary", {}, `${fine.length} checked and fine`), list("ok", fine)) : null);
}
// The check's own panel: run() asks for it; its result is drawn beside each document by the dialog.
function checkPanel(job) {
  const out = h("div", { class: "tailor check", hidden: true, "data-step": "check" });
  return { el: out,
    run: async () => {
      const c = await api("/api/prepare/check", { key: job.key });
      job.prepare = { ...job.prepare, check: c };
      const n = c.counts || { fixed: 0, open: 0 };
      const said = [n.fixed ? `${n.fixed} fixed` : "", n.open ? `${n.open} to look at` : "nothing to look at"].filter(Boolean);
      return [n.open ? "warn" : "ok", `Final check: ${said.join(", ")}`,
        n.open ? "See what needs your eye beside the resume and the cover letter." : ""];
    } };
}
// The check row's status line: what it found, in a few words.
function checkNow(c) {
  if (!c) return ["none", "Not checked"];
  const n = c.counts || { fixed: 0, open: 0 };
  return [c.older ? "old" : n.open ? "review" : "ok",
    [n.fixed ? `${n.fixed} fixed` : "", n.open ? `${n.open} to look at` : "Nothing left to look at", c.older ? "older" : ""]
      .filter(Boolean).join(" · ")];
}
