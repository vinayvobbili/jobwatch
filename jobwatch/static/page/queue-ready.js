"use strict";
// The Queue's first jobs: those whose packet (tailored resume, ATS check) is finished, from Batch Prepare, the
// overnight run or a Prepare (prepready.py; the server decides what is ready and sends it as `job.ready`). They come first,
// best fit first and then the newest packet, with no heading, each marked by a "Ready to apply" badge; their main action opens the morning review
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
// The green badge on a ready card's meta line (after the company, never before the title): every artifact is built.
// Its tooltip lists what is ready (resume, a letter when there is one, ATS) so the card itself stays compact.
function readyBadge(job) {
  const r = job.ready, ats = r.ats == null ? "ATS checked" : `ATS ${r.ats}%`;
  return h("span", { class: "badge ready", "data-ready": job.key,
    title: `Everything is built: tailored resume (${r.resume}), ${r.letter ? `cover letter v${r.letter}, ` : ""}${ats}. ` +
      "Review it, then apply from the site." + (r.letter ? "" : " The extension drafts a cover letter if the form asks for one.") },
  icon("check", 12), "Ready to apply");
}
// The quiet line under a ready card: when the packet was finished, and the one thing worth a look.
function readyStrip(job) {
  const r = job.ready, when = readyWhen(r.at);
  return h("div", { class: "rd-strip" },
    r.auto_draft ? h("span", { class: "rd-chip warn", title: "Its headline and summary were not written for this job: read them in the review" },
      icon("alert", 13), "Check the summary") : null,
    r.reviewed ? h("span", { class: "rd-chip done", title: "You went through this packet" }, icon("check", 13), "Reviewed") : null,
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
