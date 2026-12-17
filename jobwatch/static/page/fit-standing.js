"use strict";
// Where a fit score stands among your own scored jobs: a small "Top 4%" chip under the ring, for the top quarter only.
// The AI scorer's numbers run high (several jobs tie at 100), so the number alone can't rank the top; the chip says how
// the score ranks among your own, and the number stays as the scorer made it. GET /api/fit-standing (fitstanding.py)
// answers { n, top: { "92": 4 } }: empty until you have about twenty scored jobs. The table is read when a card is
// drawn, at most once a minute; a new score from /events asks for it afresh.
const STANDING_WORDS = "Where this score ranks among your scored jobs. Scores from the AI run high; the ranking is what counts.";
let FIT_STANDING = null, standingRead = 0, standingAsk = null;

function paintOneStanding(el) {
  const s = el.dataset.score, pct = FIT_STANDING?.top?.[s];
  el.hidden = !pct;
  if (!pct) return;
  el.title = `${s}/100, top ${pct}% of your ${FIT_STANDING.n.toLocaleString()} scored jobs. ${STANDING_WORDS}`;
  el.replaceChildren(icon("star", 10), `Top ${pct}%`);
}
const paintStanding = () => document.querySelectorAll(".standing[data-score]").forEach(paintOneStanding);

function readStanding(force = false) {
  if (standingAsk) return standingAsk;
  if (!force && FIT_STANDING && Date.now() - standingRead < 60000) return Promise.resolve();
  standingAsk = api("/api/fit-standing").then(t => { FIT_STANDING = t; standingRead = Date.now(); paintStanding(); },
    () => { /* a hint, not the page: no chip */ }).finally(() => { standingAsk = null; });
  return standingAsk;
}
// The chip for a whole-number score: hidden until the table says it is in the top quarter.
function standingChip(score) {
  const el = h("span", { class: "standing", "data-score": String(score), hidden: true });
  paintOneStanding(el);
  readStanding();
  return el;
}
