"use strict";
// The job dialog's reading layout (details.js lays the pieces out): the place warning as a callout at the top of Why,
// Why and Gaps as the main reading area, the quiet facts under it, and the posting folded away until asked for.

// "~900 words": the posting's length to the nearest 50 words (the exact count under 100), so a long read is no surprise.
function wordsHint(text) {
  const n = String(text || "").trim().split(/\s+/).filter(Boolean).length;
  return `~${n < 100 ? n : Math.round(n / 50) * 50} words`;
}

// The Why block: what asks you to check first or speaks against the job (the place warning among it: the server's
// "ask" and "skip" points) as a callout, amber or red, then the other reasons as bullets. Null when there are none.
const WHY_CALLOUT = ["ask", "skip"];
function jobWhy(j) {
  const points = j.why_points || [];
  if (!points.length) return null;
  const callouts = points.filter(p => WHY_CALLOUT.includes(p.sign)), rest = points.filter(p => !WHY_CALLOUT.includes(p.sign));
  return h("section", { class: "jd-why" }, h("h3", { class: "jd-h" }, icon("sparkle", 16), "Why"),
    callouts.map(p => h("div", { class: "jd-callout " + p.sign, role: "note" }, icon(p.sign === "skip" ? "x" : "alert", 18),
      h("div", {}, cityLinked(p.text, j.advice?.link)))),
    rest.length ? whyBullets(rest, j.advice?.link) : null);
}

// The quiet strip: stage, dates and where it was seen, the pay chips, the pay details: the facts around the job, smaller
// and calmer than what is to read above them.
function jobStrip(...parts) {
  const shown = parts.flat().filter(Boolean);
  return shown.length ? h("section", { class: "jd-strip" }, ...shown) : null;
}

// The posting, shut until asked for (a native <details>, never remembered from one job to the next).
function postingFold(j) {
  if (!j.text) return null;
  return h("details", { class: "jd-posting" },
    h("summary", {}, icon("file", 16), h("b", {}, "Read the posting"), h("span", { class: "jd-len" }, wordsHint(j.text)),
      h("span", { class: "jd-chev" }, icon("chevron", 16))),
    h("div", { class: "jd-posting-text" }, j.text));
}
