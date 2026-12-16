"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: "Score it" on an application's card. An application added by link, or marked applied or screening, is not on
// Today, so the background scorer reaches it last; until then (or with automatic scoring off) its card says "not
// scored yet" beside a button. One press is one job and one model call, through the same /api/score the Score button
// on Today's cards uses (a cached score is returned as it is; the scorer, daily limit and credit settings are the same).

// The corner button of an application's fit box, or null when it has a score or the server offers none (no resume, no
// posting text, a post listing several roles: appscores.py says which, in `gaps.fit.offer`).
function appScoreButton(a) {
  if (a.fit_info || a.gaps?.fit?.offer !== "score") return null;
  const b = actButton("score", { class: "score-corner", title: "Compare this posting with your resume (can take a while)" }, "Score it");
  b.onclick = async () => {
    b.disabled = true;
    const stop = ringInPlace(b.parentElement, "score-button:" + a.key);  // the ring, with its seconds, takes the score's place
    try {
      await api("/api/score", { key: a.key });
      stop(true);
      render();
    } catch (e) {
      stop();
      b.disabled = false;
      toast(e.message);
    }
  };
  return b;
}
