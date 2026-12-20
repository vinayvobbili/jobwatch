"use strict";
// -- the head row of the job tables (Today, Queue, Applications): each column's icon and colour, the ones the page uses for
// that thing elsewhere (the tabs' icons, pay in green, fit's gauge). By the column's key; the looks are in table-head.css.
const HEAD_LOOKS = {
  rank: ["bookmark", "--tip-teal"], title: ["briefcase", "--accent"], company: ["building", "--tip-indigo"],
  status: ["flag", "--tip-violet"], fit: ["gauge", "--accent"], pay: ["dollar", "--good"], location: ["pin", "--tip-sky"],
  where: ["pin", "--tip-sky"], posted: ["clock", "--tip-orange"], worth: ["trendup", "--tip-green"],
  source: ["link", "--tip-teal"], people: ["users", "--tip-rose"], department: ["layers", "--tip-violet"],
  skills: ["badge", "--tip-green"], note: ["note", "--warn"], acts: ["zap", "--accent-2"], resume: ["file", "--tip-violet"],
  keywords: ["search", "--tip-teal"], applied_at: ["datecheck", "--tip-sky"], rejected_at: ["x", "--bad"],
  days: ["clock", "--tip-orange"], next: ["arrow", "--accent-2"], Sent: ["send", "--tip-indigo"],
  outcome: ["flag", "--tip-violet"], reached: ["arrow", "--accent-2"], channel: ["link", "--tip-teal"],
  system: ["layers", "--tip-violet"], day: ["clock", "--tip-orange"],
};
// The head row of an Insights pop-up table: columns [key, label, isNumber]. A number's head ends where its numbers do.
function insHead(columns) {
  return h("thead", {}, h("tr", {}, columns.map(([key, label, num]) =>
    h("th", { class: num ? "num" : null }, headLabel(key, label)))));
}
// A table wider than its box scrolls inside it, so its head is sticky to the box, not to the page: once the page takes
// the box's top under the nav, the head is moved down by as much, and so stays in sight.
function pinHead() {
  for (const wrap of document.querySelectorAll(".apps-wrap")) {
    const nav = parseFloat(wrap.style.getPropertyValue("--under-nav")) || 0;
    const head = wrap.querySelector("thead")?.offsetHeight || 0;
    const under = wrap.classList.contains("hscroll") ? nav - wrap.getBoundingClientRect().top : 0;
    wrap.style.setProperty("--head-shift", Math.max(0, Math.min(under, wrap.clientHeight - 2 * head)) + "px");
  }
}
addEventListener("scroll", pinHead, { passive: true });
// What a head's cell holds: the icon and the column's word, kept together so the sort arrow sits beside the pair.
function headLabel(key, label) {
  const look = HEAD_LOOKS[key];
  return !look ? label : h("span", { class: "th-label", style: `--hc:var(${look[1]})` }, icon(look[0], 13), label);
}
