"use strict";
// The Queue's first group: jobs whose packet (tailored resume, cover letter, ATS check) is finished, from Batch Prepare, the
// overnight run or a Prepare (prepready.py; the server decides what is ready and sends it as `job.ready`). They come first,
// best fit first and then the newest packet, under "Ready to review and apply"; their main action opens the morning review
// (openPrepReview, prepare-many.js) and Apply opens the site. jobwatch never applies: the person presses Submit there.
let queueReady = [];  // the ready jobs as drawn, in order: what "Review" steps through

const readyFit = j => j.fit?.score ?? -1;
const readyStamp = j => Date.parse(j.ready.at) || 0;
// The ready jobs first (best fit, then the newest packet), the others after them in the order they came in.
function readyFirst(jobs) {
  const ready = jobs.filter(j => j.ready).sort((a, b) => readyFit(b) - readyFit(a) || readyStamp(b) - readyStamp(a));
  return { ordered: [...ready, ...jobs.filter(j => !j.ready)], ready };
}
// "last night 11:12 PM", "today 6:02 AM", "yesterday 3:40 PM", "Dec 19 9:00 AM": when the packet was finished.
function readyWhen(iso) {
  const at = new Date(iso);
  if (!iso || isNaN(at)) return "";
  const time = at.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(at).setHours(0, 0, 0, 0)) / 86400000);
  const hour = at.getHours();
  if (days === 0) return `${hour < 5 ? "last night" : "today"} ${time}`;
  if (days === 1) return `${hour >= 18 ? "last night" : "yesterday"} ${time}`;
  return `${at.toLocaleDateString([], { month: "short", day: "numeric" })} ${time}`;
}
// The strip on a ready card: what is ready (the same icons as the Prepare dialog: file, search, note) and when it was made.
function readyStrip(job) {
  const r = job.ready, when = readyWhen(r.at);
  const chip = (ico, text, title, cls = "") => h("span", { class: "rd-chip " + cls, title }, icon(ico, 13), text);
  return h("div", { class: "rd-strip", "data-ready": job.key },
    chip("file", "Resume", `Tailored resume: ${r.resume}`),
    chip("note", `Letter v${r.letter}`, "Cover letter drafted"),
    chip("search", r.ats == null ? "ATS" : `ATS ${r.ats}%`, "Keywords the posting asks for that the resume shows"),
    r.auto_draft ? chip("alert", "Check the summary", "Its headline and summary were not written for this job: read them in the review", "warn") : null,
    r.reviewed ? chip("check", "Reviewed", "You went through this packet", "done") : null,
    when ? h("span", { class: "rd-when", title: "When the packet was finished" }, icon("clock", 12),
      `${r.by === "night" ? "Prepared" : "Made"} ${when}`) : null);
}
// The Review button of a ready card: the morning review at this job, stepping through the group in its order.
function readyReviewButton(job) {
  return h("button", { class: "btn primary act act-review", type: "button", "data-review": job.key,
    title: "Read the resume and the letter, change what should change, then apply from the site. Nothing is sent.",
    onclick: () => openPrepReview(queueReady.map(j => j.key), Math.max(0, queueReady.findIndex(j => j.key === job.key)), () => render()) },
  icon("eye", 14), h("span", { class: "label" }, "Review"));
}
// The headings: before the first ready card, and before the first card still to prepare.
function readyHeading(n) {
  return h("div", { class: "rd-head an-sep", "data-ready-head": "" },
    h("span", { class: "rd-bar", "aria-hidden": "true" }),
    h("div", { class: "rd-title" }, icon("sparkle", 18), h("h3", {}, "Ready to Apply"), h("span", { class: "rd-count" }, n),
      h("button", { class: "btn small", type: "button", "data-review-all": "",
        onclick: () => openPrepReview(queueReady.map(j => j.key), 0, () => render()) }, icon("eye", 13), "Review all")),
    h("p", {}, "Packets built for you, best fit first. Read each, then press Submit on the site yourself."));
}
const readyRest = () => h("div", { class: "an-sep rd-rest" }, h("h3", {}, "Still to prepare"),
  h("p", {}, "No finished packet yet."));
// The heading to put before job `j`, after `prev` (null at the top of a page), or null.
function readyBreak(j, prev) {
  if (!queueReady.length) return null;
  if (j.ready && !prev?.ready) return readyHeading(queueReady.length);
  if (!j.ready && (!prev || prev.ready)) return readyRest();
  return null;
}
