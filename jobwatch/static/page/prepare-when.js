"use strict";
// When each thing in the Prepare dialog was made, and whether it is older than what it was made from: one line under a
// row's pill, and a plain warning where the server says it reads older. Only times the files and records carry.

// "Dec 13, 1:02 PM" (the year when it isn't this one), with "· 3 days ago" once it is a day old; "" with no time.
function madeAt(iso) {
  const d = new Date(iso || "");
  if (!iso || isNaN(d)) return "";
  const day = fmtDay(localDay(iso), localDay(new Date().toISOString()));
  const time = d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  return `${day}, ${time}` + (Date.now() - d.getTime() >= 86400000 ? ` · ${ago(iso)}` : "");
}

// {made: the line saying when, stale: why it reads older ("" when it doesn't)} for the row `id`, from GET /api/prepare.
function preparedWhen(id, s) {
  const at = (words, iso) => madeAt(iso) ? `${words} ${madeAt(iso)}` : "";
  if (id === "tailor") {
    const what = s.resume_review?.wording ? "Resume, headline and summary built" : "Built";
    return { made: s.resume ? at(what, s.resume_made) : "", stale: "" };
  }
  if (id === "ats") {
    return { made: s.ats ? at("Checked", s.ats.at) : "",
      stale: s.ats?.older ? "Older than the posting or the resume as they are now: check again." : "" };
  }
  if (id === "score") {
    const sc = s.score.score, old = s.score.older_score;
    return { made: at("Scored", (sc || old)?.at),
      stale: !sc && old && s.resume ? "Older than the current resume PDF: score it again." : "" };
  }
  if (id === "check") {
    return { made: s.check ? at("Checked", s.check.at) : "",
      stale: s.check?.older ? "The resume or the letter changed since: check again." : "" };
  }
  const c = s.cover;
  return { made: c ? at(c.edited ? "Saved" : "Drafted", c.made) : "",
    stale: c?.behind_resume ? "Older than the current resume PDF: draft a new version if it should match it." : "" };
}
