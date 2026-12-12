"use strict";
// The tooltip the Insights cards share (flow's steps and branches, the race's bars): a short heading with the count,
// then WHICH applications are behind it, newest first: the company in bold with its role in a lighter weight, and
// "and N more, click to see all" when the list was cut. Whoever uses it keeps its own `tip` element, positioned
// inside the card (position: relative) so it can never leave it.
const INS_TIP_GAP = 20;  // px between the pointer and the tooltip, so a label beside the pointed-at bar stays readable

// who: [[company, title]] newest first; n: how many there are in all. roles: list the role alone (the company is the
// heading's own subject, as when the race is grouped by company). click: the thing opens the full list when clicked.
// sub: a lighter line under the heading (the race's "2 this week").
function insTipFill(tip, head, who, n, roles = false, click = true, sub = "") {
  const more = n - who.length;
  fill(tip, h("div", { class: "ins-tip-head" }, head), sub ? h("div", { class: "ins-tip-sub" }, sub) : null,
    who.length ? h("ul", { class: "ins-tip-list" }, who.map(([company, title]) => roles
      ? h("li", {}, h("span", { class: "ins-tip-title own" }, title || company))
      : h("li", {}, h("b", { class: "ins-tip-co" }, company), title ? h("span", { class: "ins-tip-title" }, title) : null))) : null,
    more > 0 ? h("div", { class: "ins-tip-more" }, `and ${more} more${click ? ", click to see all" : ""}`) : null);
}

// Shows `tip` inside `box` (its offset parent's rect) beside the point (x, y) in the viewport: above it when there is
// room, else below, and pulled back inside the box either way.
function insTipPlace(tip, box, x, y) {
  tip.hidden = false;
  const w = tip.offsetWidth, hh = tip.offsetHeight, px = x - box.left, py = y - box.top;
  const left = Math.min(Math.max(8, px + 14), Math.max(8, box.width - w - 8));
  const above = py - hh - INS_TIP_GAP;
  const top = above >= 4 ? above : Math.min(py + INS_TIP_GAP + 8, Math.max(4, box.height - hh - 4));
  tip.style.left = `${left}px`;
  tip.style.top = `${Math.max(4, top)}px`;
}
