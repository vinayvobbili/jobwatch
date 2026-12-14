"use strict";
// Queue it or skip it, and why (advice.py). A queued job only shows a reason to hold off.
// Settings > Scoring: closed postings are never scored on their own, and how many scores that spared (scorestats.closed_skipped)
function closedSavedNote(k) {
  const spared = k && k.total ? ` ${k.month} spared this month, ${k.total} in all${k.saved_usd ? `, about $${k.saved_usd.toFixed(2)} at your Claude cost per score` : ""}.` : "";
  return h("div", { class: "small muted closed-saved", style: "grid-column:1 / -1" },
    `A job whose posting is closed (or found closed once) is never scored on its own; Score on its card still scores it.${spared}`);
}
// A line of advice with its link ({city, url}, from the server) set on the city it names: "Initech has an office near
// Denver" shows Denver as a link to the company's jobs there, in a new tab. The text itself is unchanged; a line that
// doesn't name the city (the Why row beside a bottom line that does) stays plain.
function cityLinked(text, link) {
  const parts = link && link.city ? text.split(link.city) : [text];
  return parts.flatMap((part, i) => i ? [h("a", { class: "citylink", href: link.url, target: "_blank", rel: "noopener noreferrer",
    title: `${link.city} jobs at this company, in a new tab` }, link.city), part] : [part]);
}
// A job card's Why row, one bullet a point in the Gaps row's style. The server writes them (advice.why_points): what
// speaks against the job or says ask first, then what the fit rests on, then the rest in its favor, pay among them.
// Beside the card's bottom line (verdictLine) they leave out what it says (why_points.beside); with that line hidden (a
// snoozed job) they are all there (.alone). A skipped job is past advice (advice.past_advice): none, even on a card
// drawn before it was skipped.
const NO_BOTTOM_LINE = ["snoozed", "skipped"];  // already decided: the card's bottom line is hidden
// Each sign's mark (none: the dot) and the words its hover starts with.
const WHY_SIGNS = { favor: ["", "In its favor"], note: ["", "From the score"], skip: ["x", "Against"],
  ask: ["alert", "Ask first"], score: ["gauge", "Score first"] };
function whyBullets(points, link) {
  return h("ul", { class: "gaplist whylist" }, points.map(p => {
    const [mark, says] = WHY_SIGNS[p.sign];
    return h("li", { class: "why-" + p.sign, title: `${says}: ${p.title || p.text}` },
      mark ? [icon(mark, 11), h("span", { class: "sr-only" }, `${says}: `)] : null,
      h("span", { class: "wtext" }, cityLinked(p.text, link)));
  }));
}
// The row's bullets; a long list folds as Gaps does, to its first few and a "+N more" that opens Details.
function whyList(job, points) {
  if (!points.length) return null;
  const fold = job.key && points.length > GAPS_FOLD_AT;
  return h("div", { class: "whybox", "data-advice": job.key },
    whyBullets(fold ? points.slice(0, GAPS_SHOWN) : points, job.advice?.link),
    fold ? h("button", { type: "button", class: "gaps-more", title: "Open the details to read every reason",
      onclick: e => { e.stopPropagation(); openDetails(job.key); } }, `+${points.length - GAPS_SHOWN} more`) : null);
}
function whyPoints(job) {
  if (!job.why_points || job.status === "skipped") return [];
  return job.why_points[job.verdict && job.status !== "snoozed" ? "beside" : "alone"];
}
const whyRow = job => whyList(job, whyPoints(job)) || noAdvice(job);
// A score that comes in changes the suggestion and the bottom line (a job judged on pay alone, then scored 40, is no
// "Queue it"): ask for them again, as {key: {advice, verdict, why_points}} ({} when the page can't be reached: the next render
// has them).
async function fetchAdvice(keys) {
  try { return (await api("/api/advice", { keys })).advice || {}; } catch { return {}; }
}
// Queuing a role (or taking that back) changes what the company's other cards say (hold off, with Snooze): ask for them
// again and set the answers on `jobs`. Returns those cards' jobs, [] when there are none to draw again.
async function refreshSiblings(job, jobs) {
  const others = jobs.filter(j => j.key !== job.key && j.company === job.company);
  if (!others.length) return [];
  const said = await fetchAdvice(others.map(j => j.key));
  return others.filter(j => said[j.key] && Object.assign(j, said[j.key]));
}
function showAdvice(said) {
  for (const [key, a] of Object.entries(said)) {
    const j = { ...(typeof todayJobs !== "undefined" && todayJobs.find(x => x.key === key)), key, ...a };  // its status says if the bottom line shows
    document.querySelectorAll(`[data-advice="${CSS.escape(key)}"]`).forEach(el => el.replaceWith(whyRow(j)));
    document.querySelectorAll(`[data-verdict="${CSS.escape(key)}"]`).forEach(el => el.replaceWith(verdictLine(j)));
  }
}
// In a job's details, where the ring would be: why there's no score yet (no posting text, still in line, ...).
// On a job card, `corner` is its Score button (scoreButton's): the button takes the place of the dash, with the
// "not scored yet" note beneath it.
// seconds: a card's scoring ring never runs longer than this (or three times a score's usual) without an answer
const SCORING_CEILING_MIN = 90;
function giveUpScoring(job, box, s) {
  if (!box.isConnected) return;
  RESCORING.delete(job.key);
  const text = `No answer after ${elapsedWords(s)}, so jobwatch stopped waiting. Press Score to try again.`;
  job.unscored = { code: "stalled", text };
  const again = h("button", { class: "btn small secondary", type: "button", onclick: async e => {
    e.currentTarget.disabled = true;
    try { await api("/api/score", { key: job.key }); } catch (err) { toast(err.message); }
    redrawInPlace();
  } }, "Score");
  box.replaceWith(h("div", { class: "fitbox noscore stalled", role: "status", title: text }, again, h("small", {}, "no answer")));
  toast(`${job.company}: ${text}`);
}
// A score being worked out, in the score's place: a ring spinner with the seconds inside it (the spinner clock) and no
// small print: "Scoring…" is its tooltip and name, and "taking longer than usual" appears beneath only when it is.
// `tick(box, seconds)` watches the wait. Returns the box and the clock's stop(ok).
function scoringRing(key, docs = null, tick = null) {
  const clock = h("span", {}), note = h("small", { class: "spin-note" });
  const box = h("div", { class: "fitbox noscore scoring-now", role: "status", title: SCORING_WORD, "aria-label": SCORING_WORD },
    h("div", { class: "score-spin-wrap" }, h("div", { class: "score-spin", "aria-hidden": "true" }), clock), note, docs);
  const stop = spinnerClock(clock, { short: true, key, usual: "score", say: "Scoring", owner: box, slowNote: note,
    onTick: tick && (s => tick(box, s)) });
  return { box, stop };
}
// A card whose Score was pressed: the ring takes the score's place (`slot`, the box holding the button), as tall as it
// was so nothing moves. Returns stop(ok); without ok the button comes back.
function ringInPlace(slot, key) {
  const docs = slot.querySelector(".docscores"), height = slot.offsetHeight;
  const { box, stop } = scoringRing(key, docs);
  box.style.minHeight = height + "px";
  slot.replaceWith(box);
  return ok => {
    stop(ok);
    if (ok) return;  // the card is drawn again with its score
    if (docs) slot.append(docs);
    box.replaceWith(slot);
  };
}
function noFitBox(job, corner = null, docs = null) {  // `docs`: a job card's badges (jobDocs), under the score's place
  // Being scored right now (Read posting just read it, or the background scorer has it): the ring (scoringRing). The
  // score (or a failure) redraws the card.
  if (scoringNow(job)) {
    // Never spin for minutes: past three times the usual (at least 90s) with no event, the ring gives up in plain words
    // and offers Score again (the server may have lost the job, or an extension may have dropped its answer)
    const ceiling = Math.max(SCORING_CEILING_MIN, 3 * (usualSeconds("score") || 0));
    return scoringRing("scoring:" + job.key, docs, (box, s) => { if (s > ceiling) giveUpScoring(job, box, s); }).box;
  }
  const why = job.unscored?.code === "no_text" ? "no posting text" : "not scored yet";
  // a job with no fit can still have an ATS check kept: its badge goes under the dash, in the score's column
  if (corner) return h("div", { class: "fitbox noscore", title: job.unscored?.text || "Not scored yet" },
    corner, h("small", {}, why), docs);
  return h("div", { class: "fitbox", title: job.unscored?.text || "Not scored yet" },
    h("div", { class: "ring", style: "--p:0" }, h("span", {}, "–")), h("small", {}, why), docs);
}

// A fit with no gaps of its own (a posting with only a "what an ideal candidate has" list has no must-haves) lists
// what it judged missing or partly shown instead (fit.soft_gaps, from the server), so a weak score says why.
function fitGaps(fit) {
  return fit && fit.gaps && fit.gaps.length ? fit.gaps : (fit && fit.soft_gaps) || [];
}
// One gap string can join several requirements with " · " (gaplist.py does the same split): each is a bullet. Only a
// " · " outside brackets splits, so "Kafka (nice to have, partly)" stays whole.
function splitGap(gap) {
  const text = String(gap ?? ""), out = [];
  let depth = 0, start = 0;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if ("([{".includes(c)) depth++;
    else if (")]}".includes(c)) depth = Math.max(0, depth - 1);
    else if (!depth && text.startsWith(" · ", i)) { out.push(text.slice(start, i)); i += 2; start = i + 1; }
  }
  out.push(text.slice(start));
  return out.map(p => p.trim()).filter(Boolean);
}
// How honestly you could answer for a gap (fit.gap_tiers, from the scorer and your guardrails: gaptier.py), hard first.
// A gap the scorer didn't place has no tier and reads as it always did.
const GAP_TIERS = {
  hard: ["Hard", "A hard gap: a specific hands-on tool, skill or credential your profile doesn't show. Years of experience can't stand in for it."],
  soft: ["Soft", "A soft gap: not stated outright, but something your profile shows would honestly cover it (years of experience, seniority, the scale or kind of your past work)."],
  close: ["Close", "Nearly met: your profile shows it, but not in the posting's words or with weaker evidence. A wording fix may close it."],
};
const gapRank = t => t ? Object.keys(GAP_TIERS).indexOf(t) : Object.keys(GAP_TIERS).length;
// Every gap as one bullet's text, joined entries split, without repeats, the hard ones first; `chip`: the story that
// partly covers it; `tier` and `why`: its tier and what covers it.
function gapRows(fit, gaps) {
  const seen = new Set(), rows = [], tiers = new Map((fit?.gap_tiers || []).map(t => [t.gap, t]));
  for (const g of gaps) {
    const parts = splitGap(g), partly = fit?.story ? storyFor(fit, g, "partly") : null;
    parts.forEach((text, n) => {
      if (seen.has(text)) return;
      seen.add(text);
      const t = tiers.get(text);
      rows.push({ text, chip: n === parts.length - 1 ? partly : null, tier: t?.tier || null, why: t?.covered_by || "" });
    });
  }
  return rows.map((r, i) => [r, i]).sort((a, b) => gapRank(a[0].tier) - gapRank(b[0].tier) || a[1] - b[1]).map(x => x[0]);
}
// A gap as a line of plain text (the prep sheet's): "Kafka (hard gap)".
const gapSay = r => r.tier ? `${r.text} (${r.tier} gap${r.why ? ": " + r.why.replace(/\.$/, "").replace(/^./, c => c.toLowerCase()) : ""})` : r.text;
// `full`: Details lists what covers a soft gap beside it; a card has it in the tag's hover.
const gapBullets = (rows, full = false) => h("ul", { class: "gaplist" }, rows.map(r => h("li", { class: r.tier ? "gap-" + r.tier : null },
  r.tier ? h("span", { class: "gtier", title: GAP_TIERS[r.tier][1] + (r.why ? "\n" + (r.tier === "soft" ? "Covered by: " : "") + r.why : "") },
    GAP_TIERS[r.tier][0]) : null,
  r.text, full && r.tier === "soft" && r.why ? h("span", { class: "gwhy" }, ` · covered by ${r.why.replace(/\.$/, "")}`) : null,
  r.chip ? [" ", storyChip(r.chip, true)] : null)));
// A card with more than 4 gaps shows 3 and "+N more", which opens Details.
const GAPS_FOLD_AT = 4, GAPS_SHOWN = 3;
// `bare` is for a job card's Gaps row (the row says what it is): bullets only, and with a `key`, a long list folds to
// its first few and a "+N more" button that opens the Details dialog, where every gap is listed.
function gapsLine(fit, bare = false, key = null) {
  const gaps = openGaps(fit), covered = storyCovered(fit, bare);
  if (!gaps.length) return covered;
  const rows = gapRows(fit, gaps), fold = bare && key && rows.length > GAPS_FOLD_AT;
  const el = h("div", { class: "gaps" + (bare ? "" : " full") }, bare ? null : h("b", { class: "gaps-head" }, "Gaps"),
    gapBullets(fold ? rows.slice(0, GAPS_SHOWN) : rows, !bare),
    fold ? h("button", { type: "button", class: "gaps-more", title: "Open the details to read every gap",
      onclick: e => { e.stopPropagation(); openDetails(key); } }, `+${rows.length - GAPS_SHOWN} more`) : null);
  return covered ? [el, covered] : el;
}

// Your stories against the fit's gaps (storyfit.py, from what `jobwatch scores --story-check --apply` kept; the score
// itself is never changed). A gap a story covers leaves the Gaps line for "Covered by your stories"; one a story only
// partly covers keeps its place with an amber "partly" chip. Each chip opens the story in a large dialog.
const normGap = s => String(s || "").toLowerCase().split(/\s+/).filter(Boolean).join(" ");
function storyFor(fit, gap, kind) {
  const g = normGap(gap);  // a soft gap reads "<requirement> (must-have, missing)"
  return (fit?.story?.[kind] || []).find(r => { const q = normGap(r.requirement); return g === q || g.startsWith(q + " ("); }) || null;
}
function openGaps(fit) { return fitGaps(fit).filter(g => !storyFor(fit, g, "covered")); }
const storyHow = s => ({ local: "checked by the local model", order: "checked by a model of your llm.order" })[s.by]
  || "checked by tags only";
// bare: the title alone, on the "Covered by your stories" line that already says what it is
// A requirement that asks for years (r.years) is never covered: the chip says what a story can show, the title under it.
const YEARS_NOTE = "a story shows the work, not the years";
function storyChip(r, partly = false, bare = false) {
  const years = partly && r.years;
  const b = h("button", { type: "button", class: "storychip" + (partly ? " partly" : "") + (years ? " years" : ""), "data-story": r.story,
    title: `${r.requirement}\n${years ? "Partly: " + YEARS_NOTE + "." : (partly ? "Partly shown" : "Shown")} by your story "${r.title}": ${r.reason}. Click to read it.` },
    icon(partly ? "minus" : "check", 11),
    years ? [h("span", { class: "sc-line" }, "Partly: " + YEARS_NOTE), h("span", { class: "sc-title" }, r.title)]
      : bare ? r.title : partly ? `partly: ${r.title}` : `Covered by your story: ${r.title}`);
  b.onclick = e => { e.stopPropagation(); openStory(r); };
  return b;
}
function storyCovered(fit, bare = false) {
  const s = fit?.story;
  if (!s || !s.covered.length) return null;
  return h("div", { class: "storyline", "data-story-covered": "1", title: `Your stories, ${storyHow(s)}; the fit score was not changed` },
    h("b", {}, "Covered by your stories: "),
    bare ? s.covered.map(r => storyChip(r, false, true))
      : s.covered.map(r => h("span", { class: "storygap" }, r.requirement, " ", storyChip(r, false, true))));
}
// The ring's must-haves with your stories beside the resume's, and the fit with them when Settings counts them.
function storyMust(fit) {
  const s = fit?.story;
  if (!s || s.must_met === fit.must_haves_met && !fit.story_score) return null;
  return [s.must_met !== fit.must_haves_met ? h("small", { class: "story-must", "data-story-must": "1",
      title: `${fit.must_haves_met}/${fit.must_haves_total} from the resume · ${s.must_met}/${s.must_total} with your stories (${storyHow(s)})` },
    `${s.must_met}/${s.must_total} with stories`) : null,
    fit.story_score ? h("span", { class: "story-score", "data-story-score": "1",
      title: `Fit ${Math.round(fit.score)} from the resume; ${Math.round(fit.story_score)} with your stories (Settings > Display counts them toward the fit minimum)` },
      `${Math.round(fit.score)} · ${Math.round(fit.story_score)} with stories`) : null];
}
// The Details dialog's summary: must-haves and fit from the resume and with your stories, side by side.
function storyNote(fit) {
  const s = fit?.story;
  if (!s) return null;
  const tile = (num, lbl, cls = "") => h("div", { class: "tile " + cls }, h("b", {}, num), h("span", { class: "small muted" }, lbl));
  return h("div", { class: "storyfit-note", "data-story-note": "1" },
    h("div", { class: "tiles" },
      tile(`${fit.must_haves_met}/${fit.must_haves_total}`, "must-haves from the resume"),
      tile(`${s.must_met}/${s.must_total}`, "with your stories", "with"),
      fit.story_score ? [tile(Math.round(fit.score), "fit from the resume"), tile(Math.round(fit.story_score), "fit with your stories", "with")] : null),
    h("div", { class: "small muted" }, `Must-haves: ${fit.must_haves_met}/${fit.must_haves_total} from the resume · ` +
      `${s.must_met}/${s.must_total} with your stories. ${storyHow(s)[0].toUpperCase() + storyHow(s).slice(1)}` +
      (s.note ? ` (${s.note})` : "") + "; the fit score itself was not changed" +
      (fit.story_score ? ", and the fit minimum compares the one with your stories (Settings > Display)." : ".")));
}
// The fit the Fit chip compares: the one with your stories when Settings counts them (fit.story_score), else the score.
const fitValue = fit => fit.story_score ?? fit.score;
async function openStory(r) {
  const shade = h("div", { class: "overlay story-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog", role: "dialog", "aria-modal": "true", "aria-label": r.title, tabindex: "-1" });
  const close = () => { shade.remove(); document.removeEventListener("keydown", keys, true); };
  const keys = e => { if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e); };
  document.addEventListener("keydown", keys, true);
  const head = h("div", { class: "sd-head" }, icon("award", 18), h("h2", {}, r.title), closeButton(close));
  const why = h("div", { class: "sd-why" }, h("b", {}, r.verdict === "partly" ? "Partly shows: " : "Shows: "), r.requirement,
    h("div", { class: "small muted" }, `Why: ${r.reason} (${{ local: "the local model", order: "a model of your llm.order" }[r.how] || "by tags"}).`),
    r.years ? h("div", { class: "small muted" }, "Partly, not covered: " + YEARS_NOTE + ".") : null);
  const body = h("div", { class: "sd-body" }, why, h("p", { class: "muted" }, busyNote("Loading the story…")));
  box.append(head, body);
  shade.append(box);
  document.body.append(shade);
  box.focus();
  try {
    const { story } = await api("/api/story?id=" + encodeURIComponent(r.story));
    const part = (t, v) => v ? h("div", { class: "sd-part" }, h("h3", {}, t), h("div", {}, v)) : null;
    fill(body, why, part("What you did", story.did), part("The hard part", story.hard), part("What came of it", story.result),
      story.skills?.length ? part("Skills", h("div", { class: "chips" }, story.skills.map(k => h("span", { class: "chip hit" }, k)))) : null);
  } catch (e) { fill(body, why, h("p", { class: "error" }, e.message)); }
}

// "#cite/<kind>/<id>/<quote>/<question>", opened by the extension from a "From you" tag on a form: that story, resume
// or earlier answer in a reading dialog, the quoted words marked. The hash is dropped, so a reload doesn't reopen it.
async function openCite(hash) {
  if (!hash.startsWith("#cite/")) return;
  const [kind, id, quote, at] = hash.split("/").slice(1).map(decodeURIComponent);
  history.replaceState(null, "", location.pathname + location.search);
  const shade = h("div", { class: "overlay story-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog", role: "dialog", "aria-modal": "true", "aria-label": "What the answer cites", tabindex: "-1" });
  const close = () => { shade.remove(); document.removeEventListener("keydown", keys, true); };
  const keys = e => { if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e); };
  document.addEventListener("keydown", keys, true);
  const title = h("h2", {}, "What the answer cites");
  const body = h("div", { class: "sd-body" }, h("p", { class: "muted" }, busyNote("Loading…")));
  box.append(h("div", { class: "sd-head" }, icon("award", 18), title, closeButton(close)), body);
  shade.append(box);
  document.body.append(shade);
  box.focus();
  // the quote's words, whatever punctuation or line breaks sit between them in the source
  const words = (quote || "").match(/[\p{L}\p{N}_]+/gu);
  const find = words && new RegExp(words.join("[^\\p{L}\\p{N}_]+"), "iu");
  const marked = text => {
    const m = find && find.exec(text);
    return m ? [text.slice(0, m.index), h("mark", {}, m[0]), text.slice(m.index + m[0].length)] : text;
  };
  try {
    const got = await api("/api/cite?" + new URLSearchParams({ kind, id: id || "", at: at || "" }));
    title.textContent = got.title;
    fill(body, got.parts.map(([head, text]) => h("div", { class: "sd-part" }, h("h3", {}, head),
      h("div", { style: "white-space:pre-wrap" }, marked(text)))));
    body.querySelector("mark")?.scrollIntoView({ block: "center" });
  } catch (e) { fill(body, h("p", { class: "error" }, e.message)); }
}

// What a score's scorer read about you (fit.context, scoring.context when it was made): a score made before the
// setting read the resume alone.
function contextRead(fit) {
  const c = fit && fit.context, mode = c && c.mode || "resume";
  const label = (CONTEXT_MODES.find(([k]) => k === mode) || [mode, mode])[1].replace(/^\+ /, "the resume and ");
  if (mode === "resume") return c && c.id ? "the resume and where you are based and may work" : "the resume only";
  return label.toLowerCase() + (c.id ? ` (context ${c.id})` : "");
}
// Each requirement the fit score judged: its verdict and the resume's words behind it.
const VERDICT = { met: "met", partial: "partly", not_met: "missing" };
function whyScore(fit) {
  if (!fit || !fit.requirements || !fit.requirements.length) return null;
  return h("details", { class: "whyfit" }, h("summary", {}, "Why this score"),
    h("p", { class: "muted small", "data-context-read": "1" }, `How this was scored: ${fit.scored_by ? scorerLabel(fit.scored_by) + " read " : "the scorer read "}` +
      `${contextRead(fit)}.`),
    fit.reconciled ? h("p", { class: "muted small", "data-reconciled-note": "1" },
      "Reconciled with your profile (the score itself was not made again): " + fit.reconciled.join("; ") + ".") : null,
    fit.soft_traits ? h("p", { class: "muted small", "data-soft-traits-note": "1" },
      "Left out as personality traits a resume can't show (the score itself was not made again, so it still holds them): " +
      fit.soft_traits.join("; ") + ".") : null,
    h("ul", {}, fit.requirements.map(r => h("li", {},
      h("span", { class: `v ${r.verdict}` }, VERDICT[r.verdict] || r.verdict),
      r.requirement, r.kind === "must_have" ? h("span", { class: "muted small" }, " · must-have") : null,
      r.core ? h("span", { class: "muted small", "data-core": "1",
        title: "The role's central skill: when it is missing or partly shown, it caps the score" }, " · ★ core") : null,
      r.reconciled ? h("span", { class: "muted small" }, ` · ${r.reconciled}`) : null,
      storyRowChip(fit, r),
      (r.evidence || []).slice(0, 2).map(q => h("q", {}, q))))));
}
// A requirement row's story chip in "Why this score", when a story covers or partly covers it.
function storyRowChip(fit, r) {
  if (r.verdict === "met") return null;
  const c = storyFor(fit, r.requirement, "covered"), p = c ? null : storyFor(fit, r.requirement, "partly");
  return c ? storyChip(c) : p ? storyChip(p, true) : null;
}

