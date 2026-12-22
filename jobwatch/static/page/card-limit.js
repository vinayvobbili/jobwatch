"use strict";
// A company's limit on applications (applylimit.py: "2 applications per 60 days", set with `jobwatch limit set`): how
// many are used and when the next one opens, wherever a job is offered for applying. One lock icon and one colour on
// every view: the card's meta line (after the company, never before the title), the Queue's picker for Batch Prepare
// and its "ready to review" rows. With all used the job still opens, prepares and fills: it only says when.

// The limit as the server said it for this job: from the card's advice (Today, Queue, a company's page, Details), from
// Apply next (the Queue's list, at once), or from a Batch Prepare row. Null when the company has none.
function limitOf(j) {
  return j?.apply_limit || j?.apply_next?.limit || j?.limit || null;
}
function limitFull(j) {
  return !!limitOf(j)?.full;
}
// "Nov 4, Dec 1" from the days applied (YYYY-MM-DD)
const limitDays = days => days.map(d => fmtDay(d)).join(", ");
function limitTip(l) {
  const sent = l.used.length ? ` Sent: ${limitDays(l.used)}.` : "";
  const how = l.source === "detected" ? "Read from the company's form." : "Set by you (jobwatch limit set).";
  const now = l.full ? ` Every one is used: the next one opens ${fmtDay(l.opens)}.`
    : ` ${l.left} left in the window.`;
  return `${l.company} takes ${l.rule}, rejected and withdrawn ones included.${sent}${now} ${how}`;
}
// The chip: "2 of 2 used, opens Jan 3" (amber: not now) or "1 of 2 used, 1 left" (calm). Null with no limit.
function limitChip(j) {
  const l = limitOf(j);
  if (!l) return null;
  return h("span", { class: "badge applimit", "data-full": l.full ? "1" : null, title: limitTip(l) },
    icon("lock", 11), l.full && l.opens ? `${l.used_n} of ${l.max} used, opens ${fmtDay(l.opens)}` : l.chip);
}
// A Batch Prepare row's review button for a packet that can't be sent yet: still opens the packet, calm, with the day.
function limitReviewButton(i, open) {
  const l = limitOf(i);
  return h("button", { class: "btn applimit-btn", type: "button", "data-k": `review:${i.key}`, title: limitTip(l),
    onclick: open }, icon("lock", 13), `Limit reached, opens ${fmtDay(l.opens)}`);
}
