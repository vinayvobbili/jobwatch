"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: job cards, scores, cloud models and quick triage.

// -- A scored card stays on Today until the next refresh. A score that arrives for a card on Today (the Score button,
// Read posting's automatic score, the background scorer's event) can put the job under the fit filter, the saved
// minimum or the Fit chip, and the list would drop the card before it was read. The card is kept in STAYING instead,
// with its new score and the place it stood; Today puts it back at that place whenever it is drawn again, with a
// chip saying why. The next refresh forgets it: Today opened again (a tab switch, Check for new jobs, a reload), or a
// filter, search, sort or page changed. Skip is not a score: that card leaves at once, with its Undo.
const STAYING = new Map();  // key -> { job: the job with its new score, at: its place in the list, cut: the fit it fell under }
const staying = { keep: false };  // redrawInPlace(true): this redraw of Today is a score's own, not a refresh
// The fit filter a score falls under (the higher of the saved minimum and the Fit chip); 0 if it passes both
function stayCut(fit, minFit, chip) {
  if (!fit) return 0;
  const s = fitValue(fit);
  return Math.max(minFit && s < minFit ? minFit : 0, chip && s < chip ? chip : 0);
}
// Keeps `job` staying when its new `fit` falls under a cut, at place `at` (one already staying keeps its place); a
// score that passes now lets it go. True if it stays.
function stayAdd(pins, job, fit, at, minFit, chip) {
  const cut = stayCut(fit, minFit, chip);
  if (!cut) { pins.delete(job.key); return false; }
  const was = pins.get(job.key);
  // saved: under the watchlist's minimum, which the server applied to the list (a client-side refresh must drop it too)
  pins.set(job.key, { job: { ...job, fit, unscored: null }, at: was ? was.at : at, cut,
    saved: !!minFit && fitValue(fit) < minFit });
  return true;
}
// The cards to draw with each staying job back at its place (the list's own copy of it, if it has one, replaced)
function stayInsert(items, pins) {
  if (!pins.size) return items;
  const out = items.filter(j => !pins.has(j.key));
  [...pins.values()].sort((a, b) => a.at - b.at).forEach(p => out.splice(Math.min(p.at, out.length), 0, p.job));
  return out;
}
// A refresh forgets every staying card, unless it is the redraw a score itself asks for; the ones forgotten are returned
function stayClear(pins, keep = false) {
  const gone = keep ? [] : [...pins.values()];
  if (!keep) pins.clear();
  return gone;
}
// The cut a card is staying under (0: it isn't); only Today's cards stay
const stayingCut = key => (tab === "today" && STAYING.get(key)?.cut) || 0;
// `fit` has come for `key`'s card on Today: it stays if the score would drop it. True: it does (draw it with stayRedraw).
function stayHold(key, fit) {
  if (tab !== "today") return false;
  const card = document.getElementById("job-" + key), job = todayJobs.find(j => j.key === key) || STAYING.get(key)?.job;
  if (!card || !job) return false;
  const held = stayAdd(STAYING, job, fit, [...card.parentNode.children].indexOf(card), (settings.filters || {}).min_fit, todayView.fit);
  if (held && todayJobs.includes(job)) job.fit = fit;  // the list's own copy knows the score: a filter change then hides it
  return held;
}
// The staying card drawn again where it stands, with its chip: no new animation, the focus kept on the same control
function stayRedraw(key) {
  const old = document.getElementById("job-" + key), pin = STAYING.get(key);
  if (!old || !pin || POSTING_HELD.has(key)) return;  // held: releasePosting draws it
  const focusable = el => [...el.querySelectorAll("a[href], button, input, select, textarea, [tabindex]")];
  const at = old.contains(document.activeElement) ? focusable(old).indexOf(document.activeElement) : -1;
  const card = todayCard(pin.job, todayCanScore, parseInt(old.style.getPropertyValue("--i"), 10) || 0);
  old.replaceWith(card);
  if (at >= 0) focusable(card)[at]?.focus({ preventScroll: true });
}
// A card on Today with no score yet (a posting just read, the scorer's turn) gets its score from the "score" event: that
// card is drawn again where it stands, with its new fit, and nothing else on the page is touched (the list, its order,
// the scroll, the filters and open cards stay until the next refresh; the job takes its rank then). True: drawn.
function scoredInPlace(key, fit) {
  const job = todayJobs.find(j => j.key === key);
  if (tab !== "today" || !job || document.querySelector(`#job-${CSS.escape(key)} [data-fit="${CSS.escape(key)}"]`)) return false;
  return drawTodayCard(job, { fit, unscored: null });
}
// Keys of the cards whose Read posting is working or showing its answer ("Reading… 4s", then "Saved: now scoring"). The
// score can arrive before the read's own answer does (the server scores as it reads): that card is not drawn until the
// read lets go of it (holdPosting / releasePosting), or the button would vanish mid-spinner. The job keeps what came.
const POSTING_HELD = new Set();
const holdPosting = key => POSTING_HELD.add(key);
// The read is done with the card: `done` draws it as always, then again if a score held back is staying
async function releasePosting(key, done) {
  POSTING_HELD.delete(key);
  await done();
  if (STAYING.has(key)) stayRedraw(key);
}
// The card of `job` (the list's own copy) drawn again with what `changed`
function drawTodayCard(job, changed) {
  const old = document.getElementById("job-" + job.key);
  if (!old) return false;
  Object.assign(job, changed);
  if (POSTING_HELD.has(job.key)) return true;  // held: its read draws it when it is done
  const focusable = el => [...el.querySelectorAll("a[href], button, input, select, textarea, [tabindex]")];
  const at = old.contains(document.activeElement) ? focusable(old).indexOf(document.activeElement) : -1;
  const card = todayCard(job, todayCanScore, parseInt(old.style.getPropertyValue("--i"), 10) || 0);
  old.replaceWith(card);
  if (at >= 0) focusable(card)[at]?.focus({ preventScroll: true });
  return true;
}
// What happened to a card on Today without a score (a read that ended, a score that failed or was skipped, a score that
// came in) is asked of the server for that one job (its score, or the reason it has none; `then.unscored`, what the
// event itself said, comes first), and the card alone is drawn again where it stands. The list, its order and the scroll are left be.
async function refreshTodayCard(key, then = {}) {
  const mine = todayJobs.find(j => j.key === key);
  try {
    const d = await api(`/api/job?key=${encodeURIComponent(key)}`);
    if (tab !== "today") return;
    const unscored = d.fit ? null : then.unscored || d.unscored || null, changed = { fit: d.fit, unscored };
    // a posting found closed shows its badge, as the card's own read says it (postingControls)
    if (["closed", "checking"].includes(unscored?.code))
      Object.assign(changed, { closed_state: unscored.code, closed: mine.closed || new Date().toISOString() });
    if (!drawTodayCard(mine, changed)) return;
    const said = await fetchAdvice([key]);
    Object.assign(mine, said[key] || {});
    showAdvice(said);
  } catch { redrawInPlace(true); }
}
// Back from a posting opened in front (an extension without background reads): what the read did to that card. Elsewhere
// than Today the page is drawn again where it was.
function readCardAfterFocus(job) {
  triageHeard?.([job.key]);
  if (tab === "today" && todayJobs.some(j => j.key === job.key) && document.getElementById("job-" + job.key))
    return refreshTodayCard(job.key);
  return redrawInPlace();
}
const stayChip = (score, cut) => h("span", { class: "fitchip stay",
  title: `This job scored ${score}, under your fit filter of ${cut}. It stays here so you can read its score, gaps and ` +
    "reasons, and leaves Today the next time the list refreshes: Today opened again, a filter, search or sort changed, " +
    "Check for new jobs, or a reload." }, icon("clock", 11), `Below your fit filter (${cut}): leaves Today on refresh`);
// /events: a rescore's new score (or why it failed) takes the place of the job's rings on the page
function listenForEvents() {
  if (typeof EventSource === "undefined") return;
  const es = new EventSource(`/events?t=${encodeURIComponent(TOKEN)}`);
  es.addEventListener("score", e => {
    const d = JSON.parse(e.data), keys = d.keys || [d.key];
    RESCORING.delete(d.key);
    RESCORE_HEARD.get(d.key)?.({ kind: "score", data: d });
    triageHeard?.(keys);
    // A card on Today the score would drop stays, drawn again where it stands; the others are drawn as before.
    const held = keys.filter(k => stayHold(k, d.fit)), rest = keys.filter(k => !held.includes(k));
    held.forEach(stayRedraw);
    redrawUnscored(rest.filter(k => !scoredInPlace(k, d.fit)));
    for (const k of rest)
      document.querySelectorAll(`[data-fit="${CSS.escape(k)}"]`).forEach(el =>
        el.replaceWith(fitBox(d.fit, k, 0, null, el.querySelector(".docscores"))));
    toast(`New score: ${Math.round(d.fit.score)} by ${scorerLabel(d.fit.scored_by || "")}` + (d.note ? `. ${d.note}` : ""),
      null, d.note ? "" : "win");
    if (d.note) for (const k of keys) cardNote(k, d.note);
    fetchAdvice(keys).then(said => {
      for (const k of held) if (STAYING.has(k) && said[k]) Object.assign(STAYING.get(k).job, said[k]);  // a later redraw has them
      for (const k of rest) { const j = todayJobs.find(x => x.key === k); if (j && said[k]) Object.assign(j, said[k]); }
      showAdvice(said);
    });
  });
  es.addEventListener("score-failed", e => {
    const d = JSON.parse(e.data);
    RESCORING.delete(d.key);
    const heard = RESCORE_HEARD.get(d.key);  // the Score again dialog is open on it: it says why, with the list
    heard?.({ kind: "score-failed", data: d });
    const again = document.querySelector(`[data-fit="${CSS.escape(d.key)}"]`) !== null;  // else its first score
    document.querySelectorAll(`[data-fit="${CSS.escape(d.key)}"]`).forEach(el => el.classList.remove("rescoring"));
    // a pick in Score again names itself ("Sonnet 5.5 (Claude API) failed: ..."), and nothing else was tried
    const said = d.asked ? `${d.error}. Try again, or pick another model` : `Scoring${again ? " again" : ""} failed: ${d.error}`;
    if (!heard) toast(said);
    cardNote(d.key, said, true);  // stays on the card: a toast is easy to miss
    // an unscored card now says why, and offers Score
    const failed = { unscored: { code: "failed", text: `Scoring failed: ${d.error}` } };
    redrawUnscored([d.key], { [d.key]: failed });
    triageHeard?.([d.key], failed);
  });
  // A read that ended with no score coming (the posting is closed, no text, nothing lined up): the card's "scoring now"
  // spinner stops and the server's reason shows. No toast: the read's own answer has said it.
  es.addEventListener("read-finished", e => {
    const d = JSON.parse(e.data);
    READ_FINISHED.set(d.key, { ...d, at: Date.now() });
    RESCORING.delete(d.key);
    const ended = d.code ? { unscored: { code: d.code, text: d.said ? `Read: ${d.said}` : d.text } } : {};
    redrawUnscored([d.key], { [d.key]: ended });
    triageHeard?.([d.key], ended);
  });
  // A job found closed while it waited its turn is dropped from scoring, not failed: say so, and leave Score on the card
  es.addEventListener("score-skipped", e => {
    const d = JSON.parse(e.data);
    RESCORING.delete(d.key);
    toast(`Not scored: ${d.said}.`);
    cardNote(d.key, d.text);
    redrawUnscored([d.key], { [d.key]: { unscored: { code: d.code, text: d.text } } });
  });
  // A posting the extension's Save this posting sent from the person's own browser: a card waiting on it (it met a bot
  // check, botCheckPass) takes the answer
  es.addEventListener("posting-saved", e => {
    const d = JSON.parse(e.data);
    POSTING_WAITERS.get(d.key)?.(d);
  });
}
// Under the ring: the model that made the score and where it ran ("Sonnet 5.5 · agy", "Qwen3.5-9B · local"). A score
// is never made again on its own, a fallback's included: `jobwatch score --rescore` does that when asked.
function scorerTag(fit) {
  if (!fit.scored_by) return null;
  const [backend, ...rest] = fit.scored_by.split(":"), model = rest.join(":");
  const where = backend === "claude" ? "API" : backend;
  return h("span", { class: "scorer" + (backend === "claude" ? "" : " local"), title: `Scored by ${scorerLabel(fit.scored_by)}` },
    model ? `${shortModel(model)} · ${where}` : backend === "claude" ? "Claude API" : backend);
}
// -- llm.order's cloud models (GET /api/cloud, cloudcredits.py): whether they are out and the model here answers,
// "Check now" (a tiny made-up question to each, whatever pause a run left), what each said, and once they're back the
// offer to rescore what the local model stood in for. In Ask Pip (`quiet`: only while they're out), Settings, and a
// dialog on any score the local model made (`run`: checks at once). Nothing at all without llm.order.
function cloudPanel({ quiet = false, offer = false, run = false } = {}) {
  const el = h("div", { class: "cloud-panel", hidden: true });
  let asked = false, busy = false;
  const ICONS = { back: "check", out: "alert", held: "pause" };
  const draw = (c, error) => {
    el.hidden = !c.ordered || (quiet && c.available && !asked);
    el.classList.toggle("out", !c.available);
    const status = h("span", { class: "small muted", role: "status" });
    const go = h("button", { type: "button", class: "btn small cloud-now", onclick: () => check(c, go, status) },
      icon("refresh", 12), "Check now");
    const when = [c.next_check ? `Next daily check ${backAt(c.next_check)}` : null,
      c.checked ? `Last checked ${backAt(c.checked)}` : null].filter(Boolean).join(" · ");
    const rescore = c.local_scored ? h("button", { type: "button", class: "btn small primary cloud-rescore" },
      icon("refresh", 12), `Rescore ${plural(c.local_scored, "job")} scored on this computer`) : null;
    if (rescore) rescore.onclick = async () => {
      rescore.disabled = true;
      try {
        const r = await api("/api/cloud/rescore", {});
        rescore.replaceWith(h("span", { class: "small", role: "status" }, `Marked ${plural(r.marked, "score")} to be made again` +
          (r.background ? ": the background scorer is on them." : ". Press Score on a job, or run jobwatch score --rescore.")));
      } catch (e) { rescore.disabled = false; fill(status, e.message); status.className = "small error"; }
    };
    fill(el, h("div", { class: "cloud-head" }, icon("cloud", 15),
        h("b", {}, c.available ? "Cloud models are available" : "Cloud credits are out: this computer answers"), go),
      when ? h("div", { class: "small muted" }, when) : null,
      !quiet || asked ? (c.result || []).map(r => h("div", { class: `small cloud-row ${r.state}` }, icon(ICONS[r.state] || "info", 13),
        h("span", {}, r.line))) : null,
      rescore, status, error ? h("div", { class: "small error", role: "alert" }, error) : null);
  };
  async function check(was, go, status) {
    if (busy) return;
    busy = true; if (go) go.disabled = true;
    if (status) fill(status, busyNote("Asking each cloud model…"));
    try { const c = await api("/api/cloud/check", {}); asked = true; draw(c); }
    catch (e) { draw(was, e.message); }
    busy = false;
  }
  el.load = async () => {
    if (busy) return;
    try { draw(await api("/api/cloud" + (offer ? "?offer=1" : ""))); }
    catch (e) { if (!quiet) { el.hidden = false; fill(el, h("div", { class: "small error" }, e.message)); } }
  };
  el.load().then(() => {
    if (!run || el.hidden) return;
    check({ ordered: true, available: true, result: [] }, el.querySelector(".cloud-now"), el.querySelector("[role=status]"));
  });
  return el;
}
function openCloudCheck(from) {
  const shade = h("div", { class: "overlay rescore-shade cloud-shade", style: "display:flex" });
  const close = () => { shade.remove(); document.removeEventListener("keydown", esc, true); from?.focus(); };
  const esc = e => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  shade.onclick = e => { e.stopPropagation(); if (e.target === shade) close(); };
  document.addEventListener("keydown", esc, true);
  const x = closeButton(close, true);
  shade.append(h("div", { class: "dialog rescore-dialog", role: "dialog", "aria-modal": "true", "aria-label": "Cloud models" },
    h("div", { class: "row", style: "align-items:center" }, h("h2", { style: "flex:1;margin:0" }, "Are the cloud models back?"), x),
    h("p", { class: "small muted" }, "Each cloud model of your order gets one tiny made-up question. Nothing of yours is sent."),
    cloudPanel({ offer: true, run: true })));
  document.body.append(shade);
  x.focus();
}
// On a score the local model made: "Check now", shown only with an llm.order (asked once, when the first one is drawn).
let cloudAsked = null;
function localCheck(fit) {
  if (!String(fit?.scored_by || "").startsWith("local:")) return null;
  cloudAsked ??= api("/api/cloud").then(c => { if (c.ordered) document.documentElement.dataset.cloud = "1"; })
    .catch(() => { cloudAsked = null; });
  const b = h("button", { type: "button", class: "cloud-go", title: "Scored on this computer. Check now whether the cloud " +
    "models are back" }, icon("cloud", 11), "Check now");
  b.onclick = e => { e.stopPropagation(); openCloudCheck(b); };
  return b;
}
// A model id as people say it: claude-sonnet-5-5-medium is "Sonnet 5.5", gemini-3.8-flash-medium "Gemini 3.8 Flash",
// mlx-community/Qwen3.5-9B-MLX-4bit "Qwen3.5-9B"; anything else as it is.
function shortModel(model) {
  const m = model.split("/").pop(), cap = w => w.charAt(0).toUpperCase() + w.slice(1);
  let x;
  if ((x = m.match(/^claude-(opus|sonnet|haiku|fable)-(\d+)(?:-(\d{1,2}))?(?!\d)/))) return `${cap(x[1])} ${x[2]}${x[3] ? "." + x[3] : ""}`;
  if ((x = m.match(/^gemini-([\d.]+)-([a-z]+)/))) return `Gemini ${x[1]} ${cap(x[2])}`;
  return m.replace(/-MLX.*$/i, "");
}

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

// A pay that is a rate worked out as a year's ("$40–$80/hr, about $83K–$166K a year": Job.pay in models.py) is
// an hourly contract wage, not a salary: amber, never the green of a figure that meets a target.
function isRate(s) { return /\/(?:hr|day|wk|mo), about /.test(s || ""); }
function payClass(base, s) { return isRate(s) ? `${base} rate` : base; }
// The base a recruiter told, for a job that lists no pay (comps.told_pay): a dashed "told" chip, so it never reads as a
// posted range. A posted pay always wins: null when the job has one.
function toldPay(j) {
  return !j.pay && j.told_pay ? h("span", { class: "pay told", "data-told": j.key || "",
    title: "From the recruiter, not a posted range" }, h("b", {}, "told"), j.told_pay) : null;
}
// The pay on an application's or an interview's card, the first there is: the posted range, the base a recruiter told,
// an estimate (estimate.py: marked est., its basis on hover); with none it says no pay is posted, never leaves a hole.
function cardPay(j) {
  if (j.pay) return h("span", { class: payClass("pay", j.pay) }, j.pay);
  if (j.told_pay) return toldPay(j);
  const e = j.est_pay;
  return e ? h("span", { class: "pay est", "data-est": j.key || "", title: `${e.detail} An estimate, not a posted figure.` },
    h("b", {}, "est."), e.label.replace(/^Est\. /, ""))
    : h("span", { class: "pay none", title: "The posting lists no pay, and nothing is kept to estimate it from" }, "pay not posted");
}

// A job's pay, one small chip per source in a fixed order (Posted, Levels, LCA, Recruiter, Glassdoor, Ask; see
// paysources.py). A source with nothing is a dimmed chip and its reason shows on hover, so a blank is never a mystery.
// A chip with a source address (paysources.py: Posted, Levels, LCA, Glassdoor) is the link itself: the chip's look plus a
// small external-link icon, opening the page where the figure can be checked in a new tab. The chip has no click of its
// own, so link and chip never compete. Without an address (Recruiter and Ask, from your notes; a job added by hand) it
// is a plain chip: never an empty or "#" link. Rendering a link sends nothing anywhere.
// In a job's details (`edit`: a function that opens the Pay details dialog, given the button to give focus back to) the chips
// for what you were told, Recruiter, Glassdoor and Ask, are the way to type it in: a chip that is not a link, with a value
// or dimmed without one, is a button for that dialog; a chip that is a link stays a link.
const PAY_TOLD = ["recruiter", "glassdoor", "ask"];
const PAY_ADD = "Add what the recruiter said";
function payChip(s, edit) {
  const cls = `psrc psrc-${s.key}${s.rate ? " rate" : ""}`, title = s.tip || s.detail || s.value, text = s.short || s.value;
  if (!/^https?:\/\/\S+$/i.test(s.href || "")) {
    if (edit && PAY_TOLD.includes(s.key)) return payEditChip(s, cls, `${title}. Click to change what the recruiter said`, text, edit);
    return h("span", { class: cls, title }, h("b", {}, s.label), text);
  }
  return h("a", { class: cls, href: s.href, target: "_blank", rel: "noopener noreferrer", title, "data-src": s.key,
    onclick: e => e.stopPropagation() }, h("b", {}, s.label), text, icon("external", 11));
}
function payEditChip(s, cls, title, text, edit) {
  return h("button", { class: cls, type: "button", title, "data-src": s.key, "data-edit": "1",
    onclick: e => { e.stopPropagation(); edit(e.currentTarget, s.value ? null : PAY_ADD); } },
    h("b", {}, s.label), text, icon("pencil", 11));
}
function paySources(job, edit) {
  const items = job.pay_sources;
  if (!items) return job.pay ? h("span", { class: payClass("paychip", job.pay) }, job.pay) : null;
  return h("div", { class: "psrcs", "data-pay": job.key }, [...items.map(s => s.value
    ? payChip(s, edit)
    : edit && PAY_TOLD.includes(s.key)
      ? payEditChip(s, "psrc psrc-none", `${PAY_ADD}. ${s.reason}`, s.blank, edit)
      : h("span", { class: "psrc psrc-none", title: s.reason }, h("b", {}, s.label), s.blank)),
    // A guess for a posting with no pay (estimate.py): always marked Est., with its basis on hover.
    job.est_pay ? h("span", { class: "psrc psrc-est", title: `${job.est_pay.detail} An estimate, not a posted figure.`,
      "data-est": job.key }, h("b", {}, "Est."), job.est_pay.label.replace(/^Est\. /, "")) : null,
    payTop(job) == null && !items.some(s => s.value && !s.market) && !job.est_pay ? h("span", { class: "psrc psrc-unknown",
      title: "No source has a pay figure for this job yet" }, "pay unknown") : null]);
}
// The best pay clue a job carries, as a top figure to compare with Today's pay chip: the posted top (the job's own, or
// the Posted chip's), else the Levels figure, else the H-1B (LCA) one (other employers' filings are no clue to this
// job's pay). null: no clue at all.
function payTop(job) {
  if (job.salary_max != null) return job.salary_max;
  const by = Object.fromEntries((job.pay_sources || []).map(s => [s.key, s]));
  if (by.posted && by.posted.amount != null) return by.posted.amount;
  if (by.posted ? by.posted.value : job.pay) return null;  // posted pay hides the estimates (paysources.py): never lead with a Levels or H-1B figure
  for (const k of ["levels", "lca"]) if (by[k] && by[k].amount != null && !by[k].market) return by[k].amount;
  return null;
}

// How the Levels.fyi and H-1B (U.S. DOL LCA, base only, not total compensation) figures were worked out, with
// their credit, folded away under the chips in a job's details.
function payWhy(job) {
  const own = (job.pay_sources || []).find(s => s.key === "posted");
  const posted = own ? !!own.value : !!job.pay;  // posted pay hides the estimates: no Levels or H-1B working for such a job
  const p = !posted && job.expected_pay && !job.expected_pay.pending && !job.expected_pay.refused ? job.expected_pay : null;
  const l = posted ? null : job.lca_pay;
  if (!p && !l) return h("span", { "data-paywhy": job.key });
  const srcs = (job.pay_sources || []).filter(s => s.value && /^https?:\/\/\S+$/i.test(s.href || ""));
  return h("details", { class: "whyfit", "data-paywhy": job.key }, h("summary", {}, "How the pay was worked out"),
    h("ul", {},
      // every chip that links, in one line, so a figure can be checked from here too
      srcs.length ? h("li", { class: "paysrcs" }, h("b", {}, "Sources: "),
        srcs.map((s, i) => [i ? " · " : null, link(s.href, `${s.label} ↗`)])) : null,
      p ? [p.why.map(w => h("li", {}, w)), h("li", {}, link(p.url, p.credit + " ↗"))] : null,
      l ? lcaWhy(l, (job.pay_sources || []).find(s => s.key === "lca")) : null));
}
// The H-1B (LCA) figure's working: the reasons, then the example filings by case number and the file they are in (the
// DOL has no page per filing, so the case number is what finds one in the file's CASE_NUMBER column). Links to
// h1bdata.info, an independent site that republishes the DOL's files (the LCA chip itself opens its search), are marked
// as third-party; they are only addresses: nothing is fetched until one is clicked. The DOL's own files are 100 MB+
// Excel ones no browser opens, so they are a labelled download at the end, never what a chip or a source link opens.
function lcaWhy(l, src) {
  const ok = u => /^https?:\/\/\S+$/i.test(u || ""), ex = (l.examples || []).filter(e => e.case);
  const files = (l.files || []).filter(f => ok(f.url) && !/\/foreign-labor\/performance\/?(?:[?#]|$)/i.test(f.url));
  const copy = text => h("button", { class: "btn ghost casecopy", type: "button", title: "Copy the case number", "aria-label": `Copy case number ${text}`,
    onclick: async e => { e.preventDefault(); try { await navigator.clipboard.writeText(text); toast("Copied the case number"); } catch { /* it is on the page to select */ } } },
    icon("copy", 11));
  return [h("li", {}, h("b", {}, l.line)),
    l.market && l.note ? h("li", { class: "lcamarket" }, l.note) : null,  // the chip's hover sentence (lca.py MARKET_NOTE)
    l.why.filter(w => !(ex.length && w.startsWith("Examples: "))).map(w => h("li", {}, w)),
    ex.length ? h("li", { class: "lcaex" }, h("b", {}, "Example filings: "), h("ol", { class: "lcacases" }, ex.map(e =>
      h("li", { "data-case": e.case }, h("code", {}, e.case), " ", copy(e.case), " ",
        `${e.employer} · ${e.title} · ${e.city.replace(/\w\S*/g, w => w[0].toUpperCase() + w.slice(1).toLowerCase())} ${e.state} · $${e.wage.toLocaleString("en-US")}`
          + (e.level ? ` · level ${e.level}` : "") + (e.year ? ` · starts ${e.year}` : "") + (e.file ? ` · ${e.file} file` : ""),
        ok(e.case_url) ? [" · ", link(e.case_url, "this case on h1bdata.info ↗ (third-party site)", "third")] : null)))) : null,
    h("li", {}, l.label + ". ",
      // the figure's source in words, always; the DOL's files are 100 MB+ Excel ones, so they are a labelled download below, never a link to open
      h("b", {}, "Source: "), `U.S. DOL LCA disclosure data${files.length ? " " + files.map(f => f.label).join(", ") : ""}`,
      files.length ? null : [" (no single page shows it; ", h("code", {}, "jobwatch lca update --links"), " finds the file each filing is in)"]),
    ok(l.search_url) ? h("li", {}, link(l.search_url, "Browse these filings on h1bdata.info ↗", "third"),
      " (a third-party site that republishes the DOL's data, not the DOL: it may lag the newest filings", l.search_city ? `; every employer's filings for this title in ${l.search_city}` : null,
      ")") : null,
    // the company's own page on a second third-party site, when its address was pasted into the company's health
    (src && src.also || []).filter(a => ok(a.href)).map(a => h("li", { class: "lcaalso" }, h("b", {}, "Also: "),
      link(a.href, `${a.label} ↗`, "third"), " (a third-party site that republishes the DOL's data, not the DOL)")),
    files.length ? h("li", { class: "lcadl" }, h("b", {}, "Download the DOL file: "), files.map((f, i) => [i ? " · " : null,
      h("a", { href: f.url, download: "", target: "_blank", rel: "noopener noreferrer", class: "dl" }, `${f.label} ↓ (Excel, 100 MB+)`)]),
      " too large for a browser to open: save it, then find a case number in its CASE_NUMBER column") : null];
}

// A job's pay chips and their working drawn again wherever they are on the page (its card, its details), from `j`.
// The ones in the details dialog keep their way to the Pay details dialog.
function repay(j) {
  const key = CSS.escape(j.key);
  document.querySelectorAll(`[data-pay="${key}"]`).forEach(el => el.replaceWith(paySources(j, el.closest("#dialog") ? payEditor(j) : null)));
  document.querySelectorAll(`[data-paywhy="${key}"]`).forEach(el => el.replaceWith(payWhy(j)));
}
// What the details' pay chips and button call: the Pay details dialog for this job.
const payEditor = j => (opener, title) => openPayDetails(j, opener, title);
// The details' pay row: the chips, and the "Pay details" button that opens the dialog to type in what a recruiter said.
function payRow(j) {
  return h("div", { class: "payrow" }, paySources(j, payEditor(j)),
    h("button", { class: "btn payedit", type: "button", "data-payedit": j.key,
      title: "What a recruiter said about pay: the base, bonus, equity, what you asked for and what they offered",
      onclick: e => payEditor(j)(e.currentTarget) }, icon("pencil", 13), " Pay details"));
}
// The Pay details form (the Comps tab's own: compForm) as a dialog above the details, for one job `j` (its details, with
// the `comp` kept): Esc or a click outside closes only it, and focus goes back to `opener` (the button or chip that
// opened it, else the details' button). Saving keeps it as the Comps tab's form does (/api/comp), draws the job's pay
// chips again, and offers Undo.
async function openPayDetails(j, opener, title) {
  const heading = title || `Pay details: ${j.company}`;
  const shade = h("div", { class: "overlay story-shade pay-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog pay-dialog", role: "dialog", "aria-modal": "true", "aria-label": heading, tabindex: "-1" });
  const back = () => {
    const to = opener && opener.isConnected ? opener : document.querySelector(`#dialog [data-payedit="${CSS.escape(j.key)}"]`);
    if (to) to.focus();
  };
  const close = () => { shade.remove(); document.removeEventListener("keydown", keys, true); back(); };
  const keys = e => { if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e); };
  document.addEventListener("keydown", keys, true);
  const body = h("div", { class: "sd-body" });
  let before = {};  // what was kept when the dialog opened: what Undo puts back
  box.append(h("div", { class: "sd-head" }, icon("pencil", 18), h("h2", {}, heading), closeButton(close)), body);
  shade.append(box);
  document.body.append(shade);
  box.focus();
  const form = () => compForm({ key: j.key, company: j.company, comp: j.comp }, {
    untitled: true, close,
    saved: async () => {
      close();
      try { await refreshPay(j); } catch (e) { toast(`Saved, but the chips did not refresh: ${e.message}`); return; }
      back();  // the chip that opened the dialog was drawn anew: the button takes the focus
      toast(`Kept what the recruiter said about ${j.company}`, async () => {
        try {
          await api("/api/comp", { key: j.key, ...Object.fromEntries(COMP_FORM_FIELDS.map(k => [k, before[k] || ""])), note: before.note || "" });
          await refreshPay(j);
        } catch (e) { toast(`Not undone: ${e.message}`); }
      }, null, "Undo", 8000);
    },
  });
  try {
    if (j.comp === undefined) j.comp = (await api("/api/job?key=" + encodeURIComponent(j.key))).comp;  // details drawn before the page kept it
    before = { ...(j.comp || {}) };
    fill(body, form());
  } catch (e) { fill(body, h("p", { class: "error" }, e.message)); }
  const first = box.querySelector("input");
  if (first) first.focus();
}
// The job's details read again, after its pay details changed: its pay chips and working are drawn again on the page.
async function refreshPay(j) {
  const fresh = await api("/api/job?key=" + encodeURIComponent(j.key));
  for (const k of ["comp", "pay_sources", "est_pay", "expected_pay", "lca_pay"]) j[k] = fresh[k];
  detailsDirty = true;  // closing the details draws the cards behind them again, with their advice
  repay(j);
  watchPay([j], "details");
}

// Fills in expected pay that's still being looked up in the background, until none is left. One poll per
// `scope`, so the Details dialog doesn't stop the page's.
const payTimers = {};
function watchPay(jobs, scope = "page") {
  clearTimeout(payTimers[scope]);
  let tries = 0;
  const poll = async () => {
    const waiting = jobs.filter(j => j.expected_pay && j.expected_pay.pending);
    if (!waiting.length || ++tries > 60) return;
    try {
      const r = await api("/api/pay", { keys: waiting.map(j => j.key) });
      for (const j of waiting) {
        if (!(j.key in r.pay) || (r.pay[j.key] && r.pay[j.key].pending)) continue;
        j.expected_pay = r.pay[j.key];
        if (r.sources && r.sources[j.key]) j.pay_sources = r.sources[j.key];
        repay(j);
        // the advice and the bottom line again, now that the pay is known (a job applied to is past advice)
        if (r.advice && j.key in r.advice && !APPLIED.includes(j.status)) {
          Object.assign(j, r.advice[j.key]);
          document.querySelectorAll(`[data-advice="${CSS.escape(j.key)}"]`).forEach(el =>
            el.replaceWith(whyRow(j)));
          document.querySelectorAll(`[data-verdict="${CSS.escape(j.key)}"]`).forEach(el => el.replaceWith(verdictLine(j)));
        }
      }
      if (r.running) payTimers[scope] = setTimeout(poll, 5000);
    } catch { /* the page may be restarting: the next render tries again */ }
  };
  payTimers[scope] = setTimeout(poll, 3000);
}

// -- job cards

// One short place for the meta line: the first, "+N more" after it, the whole list on hover.
function placeSummary(locations) {
  return { first: locations[0] || "", more: Math.max(0, locations.length - 1), full: locations.join("; ") };
}
function placeItem(locations) {
  const p = placeSummary(locations);
  return p.first ? h("span", { class: "place", title: p.full }, h("span", { class: "pl" }, p.first),
    p.more ? h("span", { class: "more" }, `+${p.more} more`) : null) : null;
}

// The labeled rows of a job card, always in this order, each with its icon. The first five are on every card (a dash
// when there's nothing), so each sits in the same place; Check and Note come last, only when there is one.
const CARD_ROWS = [["pay", "Pay", "dollar"], ["why", "Why", "bulb"], ["gaps", "Gaps", "target"],
  ["skills", "Skills", "zap"], ["people", "People", "users"], ["check", "Check", "alert", true], ["note", "Note", "pencil", true]];
const hasKids = c => [c].flat(Infinity).some(k => k !== null && k !== undefined && k !== false);
const none = () => h("span", { class: "kv-none" }, "—");
function cardRows(parts, left = []) {  // `left`: rows this card leaves out (the Company tab's, for people shown beside it)
  return CARD_ROWS.filter(([key, , , optional]) => !left.includes(key) && (!optional || hasKids(parts[key]))).map(([key, label, ic]) =>
    h("div", { class: "krow", "data-row": key }, h("div", { class: "klabel" }, icon(ic, 13), label),
      h("div", { class: "kv" }, hasKids(parts[key]) ? parts[key] : none())));
}
// Where the advice goes once the pay is known (see the pay poll), a dash until then.
const noAdvice = job => h("span", { class: "kv-none", "data-advice": job.key }, "—");
// The card's bottom line, in plain words (advice.verdict): apply, apply as a stretch, hold off, skip it, score it
// first (a job never scored, with only its pay to go on), or applied (your application already has this opening).
const VERDICT_ICON = { apply: "check", stretch: "zap", hold: "pause", skip: "x", score: "gauge", applied: "check" };
function verdictLine(job) {
  const v = job.verdict;
  if (!v || NO_BOTTOM_LINE.includes(job.status)) return h("span", { "data-verdict": job.key, hidden: true });  // already decided
  return h("div", { class: `verdict ${v.call}`, "data-verdict": job.key, title: v.text },
    h("span", { class: "vic" }, icon(VERDICT_ICON[v.call] || "check", 14)), h("span", { class: "vtext" }, cityLinked(v.text, v.link)));
}
// Who you know there, one person to a line (a card's three, then "+N more", which opens Details; the Company tab's panel
// passes more), or the way to find an introduction (see peopleList).
function peopleRow(job, most = 3, full = false) {
  const [whoButton, whoPanel] = job.key && job.title ? whoToContact(job) : [null, null];
  return [peopleList(job, { most, full, inPlace: full, extra: [whoButton] }), whoPanel];
}

// "Who to contact": who the posting and your notes name for the job, the people you know there and LinkedIn searches to
// open yourself, then a note to one of them (a LinkedIn note of 300 characters or less, and an email), written when
// asked (see outreach.py). Nothing is sent or saved. Returns [button, panel].
const WHO_LABEL = { manager: "Hiring manager", recruiter: "Recruiter", interviewer: "Interviewer", lead: "Team lead",
  contact: "Contact", connection: "Someone you know there" };
function whoToContact(job) {
  const out = h("div", { class: "who", hidden: true });
  const b = h("button", { class: "btn ghost who-btn", title: "Whom to contact about this job: who its posting and your notes " +
    "name, people you know there and LinkedIn searches to open. A note to one of them is drafted only when you ask; " +
    "nothing is sent." }, icon("users", 13), "Who to contact");
  let found = null;
  const show = async () => {
    out.hidden = !out.hidden;
    if (out.hidden || found) return;
    fill(out, loadingNote("Looking…"));
    try { found = await api(`/api/contact?key=${encodeURIComponent(job.key)}`); render(); }
    catch (e) { fill(out, h("div", { class: "problems" }, e.message)); }
  };
  const write = async index => {
    out.classList.add("spin");
    out.prepend(h("div", { class: "muted small" }, busyNote("Writing the note…")));  // render() replaces it with the note
    try { render(await api("/api/contact", { key: job.key, index }), index); }
    catch (e) { render(null, null, e.message); }
    out.classList.remove("spin");
  };
  const note = (r, index) => {
    const li = h("textarea", { class: "who-linkedin", rows: 4, "aria-label": "LinkedIn note" }); li.value = r.linkedin;
    const count = h("div", { class: "who-count" });
    const tally = () => { count.textContent = `${li.value.length}/300`; count.classList.toggle("over", li.value.length > 300); };
    li.oninput = tally; tally();
    const subject = h("input", { class: "who-subject", type: "text", "aria-label": "Subject" }); subject.value = r.subject;
    const body = h("textarea", { class: "who-body", rows: 7, "aria-label": "Email body" }); body.value = r.body;
    const copy = (text, what) => async () => {
      try { await navigator.clipboard.writeText(text()); toast(`Copied the ${what}`); } catch { /* the text is on the page to select */ }
    };
    return h("div", { class: "who-note" },
      h("div", { class: "small muted" }, r.person ? `To ${r.person.name}` + (r.written_by ? ` · written by ${r.written_by}` : "") : "No one chosen"),
      li, count, h("div", { class: "row" }, h("button", { class: "btn", onclick: copy(() => li.value, "LinkedIn note") }, "Copy note")),
      subject, body,
      h("div", { class: "row" },
        h("button", { class: "btn", onclick: copy(() => `Subject: ${subject.value}\n\n${body.value}`, "email") }, "Copy email"),
        h("button", { class: "btn ghost", onclick: () => write(index) }, "Redraft"),
        h("span", { class: "small muted" }, "A draft: read it and send it yourself.")),
      r.warnings.length ? h("div", { class: "problems" }, r.warnings.join("\n")) : null);
  };
  const render = (r = null, index = null, error = "") => {
    fill(out,
      found.existing ? h("div", { class: "who-existing" }, found.existing) : null,
      found.people.length ? found.people.map((p, n) => h("div", { class: "who-person" },
        h("b", { class: "who-name" }, p.url ? link(p.url, p.name) : p.name),
        h("span", { class: `who-role ${p.source === "connection" ? "connection" : ""}` }, WHO_LABEL[p.role] || "Contact"),
        p.title ? h("span", { class: "small" }, p.title) : null,
        h("span", { class: "who-why" }, p.why),
        h("button", { class: "btn ghost", onclick: () => write(n) }, `Write a note to ${p.name.split(" ")[0]}`)))
        : h("div", { class: "muted" }, "No one is named in the posting or your notes" +
          (found.has_connections ? ", and you know no one there" : "") + ". Search for someone below."),
      h("div", { class: "who-search" }, found.search.map(s => link(s.url, s.label))),
      error ? h("div", { class: "problems" }, error) : null,
      r ? note(r, index) : null);
  };
  b.onclick = show;
  return [b, out];
}

// Every job card has this skeleton: the header (logo, title, company · place · age; the ring top right), the labeled
// rows, `above` (the queue's note box) and the actions at the bottom. `stage` is a chip before the title, on the
// company page, where a job can be at any status. The company's name opens that page.
// A posting's state: "closed" (found closed twice, a second look at least hours later), "checking" (found closed
// once) or "" (open). The server sends closed_state; an older one sends only `closed`.
const closedState = j => j.closed_state !== undefined ? j.closed_state || "" : j.closed ? "closed" : "";
// How a closed mark was confirmed (closed_how; store.CLOSED_HOW says the same): what the second look was.
const CLOSED_HOW = { page: "its page says so", listing: "gone from its board's listing", unreachable: "listing gone, page unreachable" };
function closedBadge(job) {
  const on = localDay(job.closed), state = closedState(job);
  return state === "closed" ? h("span", { class: "badge closed", title: "The posting was taken down: found closed on two looks." +
      (CLOSED_HOW[job.closed_how] ? ` (${CLOSED_HOW[job.closed_how]})` : "") },
      `closed ${fmtDay(on)}`)
    : state === "checking" ? h("span", { class: "badge checking", title: "Found closed once. jobwatch looks again before calling it closed." },
      "checking") : null;
}
// A score a job kept from before its posting was found closed: said calmly next to the Closed chip, never removed
// (nothing automatic scores a closed job any more; Score on its card still does). Only for a job now known closed.
const scoredWhileClosed = job => job.fit && closedState(job) === "closed"
  ? h("div", { class: "muted small scored-closed", title: "This job has a score, and its posting is closed now: nobody can apply." },
    "Scored while closed") : null;
// opts.people false: no People row (the Company tab lists the company's people once, in its left panel); opts.after is
// drawn under the rows (the "Who to contact" panel its action row opens).
// The quiet placeholder a card keeps for a part still to come (`kind`: pay, why, verdict).
const lateSkel = kind => h("div", { class: "skel late-skel " + kind, "aria-hidden": "true" });
// The Why row before the second call lands: what the fit rests on (the requirements the resume shows, else the lead of
// the scorer's summary, both of which come with the job in the first call), so the card has real bullets at once; the
// server's own replace them (whyRow). A job with neither has its place held.
function earlyWhy(job) {
  const fit = job.fit || {}, summary = (fit.summary || "").trim();
  const lead = summary.split(/(?<=[.!?])\s|;|,?\s+(?:but|though|however|while|although)\b/)[0].replace(/[.!?, ]+$/, "");
  const points = fit.score >= 60 && fit.strengths?.length  // advice.CLOSE
    ? fit.strengths.map(s => ({ sign: "favor", text: `Resume shows ${s}` }))
    : lead ? [{ sign: "note", text: lead, title: summary }] : [];
  return whyList({ key: job.key }, points) || lateSkel("why");
}
// A tab whose cards come first and their pay and advice after draws them again when those land: `drawLate(list, draw)`
// runs `draw` for that, with no rise-in, the new values fading in, and what was typed in a card (a note) kept.
let fadeLate = false;
function drawLate(list, draw) {
  const typed = [...list.querySelectorAll("input, textarea")].map(el => {
    const card = el.closest(".card.job");
    return { id: card?.id, n: [...card?.querySelectorAll("input, textarea") || []].indexOf(el), value: el.value,
      focus: el === document.activeElement ? [el.selectionStart, el.selectionEnd] : null };
  }).filter(t => t.id);
  fadeLate = true;
  try { draw(); } finally { fadeLate = false; }
  for (const t of typed) {
    const el = document.getElementById(t.id)?.querySelectorAll("input, textarea")[t.n];
    if (!el) continue;
    if (el.value !== t.value) el.value = t.value;
    if (t.focus) { el.focus(); try { el.setSelectionRange(...t.focus); } catch { /* not a text box */ } }
  }
}
function jobCard(job, actions, i = 0, above = null, stage = null, opts = {}) {
  const sep = () => h("span", { class: "sep" }, "·");
  const meta = [h("b", { class: "co", title: `See everything at ${job.company}`, role: "link", tabindex: 0,
    onclick: () => openCompany(job.company),
    onkeydown: e => { if (e.key === "Enter") openCompany(job.company); } }, job.company), placeItem(job.locations),
    age(job.age_days) ? h("span", { class: "posted", title: age(job.age_days, job.posted_approx) }, age(job.age_days, job.posted_approx).replace(/^posted /, "")) : undated(job),
    postedAs(job), altLink(job)]
    .filter(Boolean);
  // The title always leads its line, at the same spot on every card (muscle memory): the chips (the company page's stage,
  // new, closed, duplicate, staffing firm, same-title count) follow the company, place and age on the meta line.
  const tags = [stage, job.status === "new" ? h("span", { class: "badge new" }, "new") : null, closedBadge(job),
    dupeBadge(job.duplicate_of), knockoutBadge(job), staffingBadge(job), returnshipBadge(job),
    job.same_title ? h("span", { class: "chip", title: `${job.same_title} more posting${job.same_title > 1 ? "s" : ""} with this title` },
      `+${job.same_title}`) : null].filter(Boolean);
  // An unscored job's "Score" button (scoreButton) has a twin that sits in the score slot, where the dash was.
  const scorer = job.fit ? null : actions.flat(Infinity).find(a => a && a.corner), corner = scorer?.corner;
  const late = !!job.extraPending;  // the tab's second call (pay, advice) hasn't landed: those places are held (lateSkel)
  const parts = {
    pay: late && !job.pay ? lateSkel("pay") : paySources(job),
    why: late ? earlyWhy(job) : whyRow(job),
    check: [knockoutLine(job), linkNote(job), scoredWhileClosed(job), warnsLine(job)],
    gaps: gapsLine(job.fit, true, job.key),
    skills: job.keywords.length ? h("div", { class: "chips", title: job.keywords.join(", ") },
      job.keywords.map(k => h("span", { class: "chip hit" }, k))) : null,
    people: opts.people === false ? null : peopleRow(job),
    note: [dupeNote(job.duplicate_of),
      job.note ? h("div", { class: "note clamp", title: job.note }, job.note) : null],
  };
  const stay = stayingCut(job.key);  // kept on Today after a score under the fit filter, until the next refresh
  const docs = jobDocs(job);
  return h("div", { class: `card job fit-${job.fit ? fitClass(job.fit.score) : "none"}${fadeLate ? " late-in" : ""}`, id: "job-" + job.key,
    "data-stay": stay ? "1" : null, style: `--i:${Math.min(i, 12)}` },
    monogram(job.company, true),
    h("div", { class: "jc-id" },
      h("div", { class: "jc-title" }, jobTitleLink(job, "title")),
      h("div", { class: "meta jc-meta" }, meta.flatMap((m, n) => n ? [sep(), m] : [m]), tags),
      originLine(job),
      applyNextLine(job)),
    h("div", { class: "jc-rows" }, cardRows(parts, opts.people === false ? ["people"] : []), opts.after),
    // (a job with no score has a bottom line only for a special reason, so no place is held for it)
    late && job.fit ? lateSkel("verdict") : late ? null : verdictLine(job),
    above ? h("div", { class: "jc-note" }, above) : null,
    h("div", { class: "row jc-foot" }, corner ? actions.flat(Infinity).filter(a => a !== scorer) : actions),
    fitBox(job.fit, job.key, stay, job.worth, docs) || noFitBox(job, corner, docs));
}

// The same opening (or maybe) as a job already applied to, queued or skipped: flagged, never hidden. The pill is in the
// meta line (after the title, never before it); the warning itself is the first line of the card's Note row (dupeNote), in plain words.
function dupeBadge(d) {
  if (!d) return null;
  return h("span", { class: "badge dupe" + (d.strong ? "" : " maybe"), title: d.text },
    d.strong ? d.label : "Possible duplicate");
}
// The duplicate warning in plain words (no job key or posting id): its tooltip has the whole line, with them.
function dupeNote(d) {
  return d ? h("div", { class: "dupe-note", title: d.text }, d.note || d.text) : null;
}
// A job from a staffing firm: a calm neutral tag on the card's meta line (and in Comps and Details). Its tooltip says who
// decided: the person marked the company, or jobwatch guessed from the posting (filters.STAFFING_WHY). The card's Check
// row says what to do about it (ask the client's name), so the tag itself doesn't warn.
const STAFFING_TIPS = {
  marked: "Marked by you as a staffing firm.",
  via: "Found through a staffing firm: the end client is named, the firm is in the title (via ...).",
  guessed: "Guessed from the posting (the company's name, or wording such as “our client” or C2C). " +
    "Mark the company as a staffing firm to be sure." };
function staffingBadge(job) {
  return job?.staffing ? h("span", { class: "badge staffing", "data-staffing": job.staffing,
    title: STAFFING_TIPS[job.staffing] || "" },
    job.staffing === "via" && job.agency ? `via ${job.agency}` : "Staffing firm") : null;  // the client is named: the firm only
}
// A return-to-work program (a returnship: a paid role for people coming back after a career break), from its title or
// posting (returnship.py). `job.returnship` is the words that said so, quoted in the tooltip.
function returnshipBadge(job) {
  return job?.returnship ? h("span", { class: "badge returnship",
    title: `A return-to-work program: a paid role for people coming back after a career break. The posting says “${job.returnship}”.` },
    icon("refresh", 12), "Returnship") : null;
}
// The toggle in the job's details: marks the company (as the card shows it) a staffing firm, or takes the mark off. It
// saves at once; a failed save puts it back and says why; the toast undoes it. `onChange(job)` redraws the details.
function staffingToggle(j, onChange) {
  if (j.staffing === "via") return null;  // the client is named: the firm is in the title, and the client is no staffing firm
  const on = j.staffing === "marked";
  const b = h("button", { class: "btn small staff-toggle", type: "button", "aria-pressed": String(on),
    title: on ? "Take the staffing firm mark off this company" : "Mark this company as a staffing firm: its jobs go after other companies' in Apply next, never left out" },
    on ? "Marked as a staffing firm" : "Mark as a staffing firm");
  b.onclick = async () => {
    const to = !on, company = j.company;
    b.disabled = true;
    b.setAttribute("aria-pressed", String(to));
    b.textContent = to ? "Marked as a staffing firm" : "Mark as a staffing firm";
    let r;
    try { r = await api("/api/company/staffing", { company, staffing: to }); }
    catch (e) {
      b.disabled = false;
      b.setAttribute("aria-pressed", String(on));
      b.textContent = on ? "Marked as a staffing firm" : "Mark as a staffing firm";
      toast(`Not saved: ${e.message}`);
      return;
    }
    detailsDirty = true;
    toast(r.changed ? (to ? `Marked ${company} as a staffing firm` : `${company} is no longer marked as a staffing firm`)
      : r.line, r.changed ? async () => {
      try { await api("/api/company/staffing", { company, staffing: r.was }); } catch (e) { toast(`Not undone: ${e.message}`); return; }
      detailsDirty = true;
      onChange();
    } : null);
    onChange();
  };
  return b;
}
// A must-have the posting states that your own files say you'd answer No to (knockout.py): left out of the picks, Apply
// next and the digest, never hidden. The tag says so on the meta line; the Check row quotes the posting and your files,
// with Apply anyway (back in the picks for good) or, once kept, Flag again.
const koTip = k => k.hits.map(x => `${x.label}: “${x.quote}” (${x.you})`).join("\n");
// The tag names what you'd fail ("Missing must-have: AWS"), never a bare "No" that reads as "there is no must-have".
function knockoutBadge(job) {
  const k = job.knockout;
  if (!k) return null;
  const x = k.hits[0] || {}, more = k.hits.length > 1 ? ` +${k.hits.length - 1}` : "";
  const what = `Missing must-have: ${x.what || x.label || "see Check"}${more}`;
  return h("span", { class: "badge knockout" + (k.kept ? " kept" : ""), title: (k.kept ? "Kept in the picks anyway.\n" :
    "Left out of the picks: a must-have you'd answer No to.\n") + koTip(k) }, k.kept ? `${what} (kept)` : what);
}
function knockoutLine(job) {
  const k = job.knockout;
  if (!k) return null;
  const x = k.hits[0], more = k.hits.length > 1 ? ` +${k.hits.length - 1} more` : "";
  const b = h("button", { class: "btn small ghost", type: "button", title: k.kept
    ? "Leave it out of today's picks, Apply next and the digest again"
    : "Keep it in today's picks, Apply next and the digest for good, whatever the posting asks" },
    k.kept ? "Flag again" : "Apply anyway");
  const keep = to => api("/api/knockout/keep", { key: job.key, keep: to }).then(() => redrawInPlace(true));
  b.onclick = async () => {
    b.disabled = true;
    try { await keep(!k.kept); }
    catch (e) { b.disabled = false; toast(`Not saved: ${e.message}`); return; }
    toast(k.kept ? "Flagged again: left out of the picks" : "Kept: back in the picks for good", async () => {
      try { await keep(k.kept); } catch (e) { toast(`Not undone: ${e.message}`); }
    });
  };
  return h("div", { class: "ko-line", title: koTip(k) }, h("b", {}, `${x.label}:`), h("q", {}, x.quote),
    h("span", { class: "ko-you" }, `${x.you}${more}`), b);
}
// The card's Check row warnings: all but the duplicate one, which the Note row says (dupeNote).
function warnsLine(job) {
  const rest = (job.warnings || []).filter(w => !(job.duplicate_of && w === job.duplicate_of.text));
  return rest.length ? h("div", { class: "warns" }, rest.flatMap((w, i) => [i ? " · " : "", historyNodes(job, w)])) : null;
}
// The company-history warning ("at X before: 1 rejected (9/16), 2 open (applied 10/30, 11/2)") with its "2 open" a link to
// those applications (countLink); any other warning as it is.
function historyNodes(job, w) {
  const m = job.history?.keys.length && w === job.history.text && /^([\s\S]*\b)(\d+ open)\b([\s\S]*)$/.exec(w);
  return m ? [m[1], countLink(job, job.history.keys, m[2]), m[3]] : w;
}

// The server can take a moment to answer a button on a card (Queue checks for a duplicate, an application keeps its
// posting), so the click shows at once: the card dims and pulses, its buttons are off (no second click) and the one
// pressed turns into a spinner with a word for what's happening. pending() returns the function that undoes it all,
// for when the request fails.
let lastAct = null;  // the button being clicked: handlers don't get the event, but this sees it first
document.addEventListener("click", e => {
  lastAct = e.target.closest?.(".btn") || null;
  setTimeout(() => { lastAct = null; });  // after the click's handlers have run (they read it before their first await)
}, true);
const BUSY = { queue: "Queuing…", apply: "Queuing…", skip: "Skipping…", snooze: "Snoozing…", applied: "Saving…",
  remove: "Removing…" };
const SLOW_MS = 30000;  // a request that takes this long is called failed, so the card isn't stuck dimmed for good
const JOB_ROWS = ".card.job, tr.jrow";  // a job on Today or the Queue, as a card or a table row
function pending(card, btn = lastAct, text = "") {
  const buttons = card ? [...card.querySelectorAll("button, a.btn")] : btn ? [btn] : [];
  if (btn && !buttons.includes(btn)) btn = null;
  const was = buttons.map(b => [b, b.disabled]);
  card?.classList.add("pending");
  card?.setAttribute("aria-busy", "true");
  for (const b of buttons) {
    if (b.tagName === "BUTTON") b.disabled = true; else { b.setAttribute("aria-disabled", "true"); b.tabIndex = -1; }
  }
  let spin, label, before, tick, stop;
  if (btn) {
    const kind = [...btn.classList].find(c => c.startsWith("act-"))?.slice(4);
    label = btn.querySelector(".label") || btn;
    before = label.textContent;
    label.textContent = (text || BUSY[kind] || "Working…") + " ";  // a space, then the seconds
    spin = h("span", { class: "busy-spin", "aria-hidden": "true" });
    tick = h("span", {});  // the seconds, after the word (spinnerClock)
    btn.classList.add("busy");
    btn.prepend(spin);
    btn.append(tick);
    stop = spinnerClock(tick, { say: label.textContent.replace(/[….\s]+$/, ""), owner: btn });
  }
  return () => {
    card?.classList.remove("pending");
    card?.removeAttribute("aria-busy");
    for (const [b, off] of was) {
      if (b.tagName === "BUTTON") b.disabled = off; else { b.removeAttribute("aria-disabled"); b.removeAttribute("tabindex"); }
    }
    if (btn) { stop(); spin.remove(); tick.remove(); label.textContent = before; btn.classList.remove("busy"); }
  };
}
// api() that gives up after SLOW_MS (the request itself can't be taken back; the message says to look again).
const slowGuard = (call) => Promise.race([call, new Promise((_, no) => setTimeout(() => no(new Error(
  "The server didn't answer in time. Reload to see whether it went through.")), SLOW_MS))]);

async function mark(job, status, note, label, undoStatus) {
  const origin = document.activeElement;
  const row = document.getElementById("job-" + job.key);
  // a table row acted on from itself: the focus goes to the row that takes its place
  const beside = row?.tagName === "TR" && row.contains(origin) ? (row.nextElementSibling || row.previousElementSibling)?.id : null;
  const done = pending(row);
  let r;
  try { r = await slowGuard(api("/api/mark", { keys: job.keys || [job.key], status, note })); }
  catch (e) { done(); toast(e.message); return; }
  if (r.warning) label = `${label}. ${r.warning}`;
  const card = document.getElementById("job-" + job.key);
  if (status === "applied") { confetti(origin); label = `🎉 Applied: ${job.title}. ${cheer()}`; drawPace(); }
  await leave(card, status === "skipped" ? -1 : 1);
  STAYING.delete(job.key);  // a card kept after its score goes like any other: at once
  if (tab === "today") {
    todayJobs = todayJobs.filter(j => j.key !== job.key);
    if (todayJobs.length && !main.querySelector(JOB_ROWS)) drawToday();
    else sayToday();  // (one card fewer, or none left)
  }
  if (tab === "queue") {
    queueJobs = queueJobs.filter(j => j.key !== job.key);
    queueRefresh();  // the numbers and the order's note: this job is gone
    if (queueJobs.length && (jobsView() === "table" || !main.querySelector(JOB_ROWS))) drawQueue();  // (a table renumbers)
  }
  refreshQueueCount();
  if (beside) document.getElementById(beside)?.querySelector(".sh-open")?.focus({ preventScroll: true });
  toast(label, undoStatus ? async () => {
    await api("/api/mark", { keys: job.keys || [job.key], status: undoStatus });
    render();
  } : null, TONES[status]);
  if (!main.querySelector(JOB_ROWS) && (tab === "today" || tab === "queue")) {
    const [title, text] = tab === "today"
      ? ["All caught up", "You've been through every match. New roles show up here when you check again."]
      : ["Queue cleared", "Every job you picked has been handled. Nicely done."];
    fill(main.querySelector(".cards") || main, tab === "queue"
      ? livelyEmpty("celebrating", title, text, findJobsButton())
      : h("div", { class: "empty done" }, h("div", { class: "big" }, "✨"), h("h2", {}, title), text));
    confetti(null, { count: 60, power: .8 });
  }
}

// The recurring actions (Queue, Apply, Skip, Details, Score, Prepare, Snooze, Remove) each keep one
// icon and one color on every view, so a hand finds them without reading. Every one is built here: icon + label, the
// classes `act act-<kind>` (the page's CSS gives each kind its look); its name for a screen reader is its label (the icon
// is aria-hidden), or the `aria-label` a caller gives. An `href` makes it a link. A third word is the name (and
// tooltip) of a button whose label is shorter than what it does.
const ACT = { queue: ["bookmark", "Queue"], apply: ["external", "Apply"], skip: ["x", "Skip"], details: ["info", "Details"],
  score: ["gauge", "Score"], prepare: ["sparkle", "Prepare"], snooze: ["pause", "Snooze"],
  remove: ["minus", "Remove", "Remove from queue"] };
const actLabel = (kind, label = ACT[kind][1]) => [icon(ACT[kind][0], 14), h("span", { class: "label" }, label)];
// An action as its icon alone (its look kept): the words stay as its name, and lead its tooltip.
function iconOnly(b) {
  if (!b?.classList?.contains("act")) return b;
  const name = b.getAttribute("aria-label") || b.querySelector(".label")?.textContent || "";
  b.classList.add("icon-only");
  b.setAttribute("aria-label", name);
  if (!b.title.startsWith(name)) b.title = b.title ? `${name}. ${b.title}` : name;
  return b;
}
// The foot of a queued job's card, one row where the card has the room: the actions that move it on (prepareButton's
// Prepare or Review, then Apply), and the rest as icons at the right.
function preparedFoot(main, side) {
  return [h("div", { class: "f-main" }, main), h("div", { class: "f-side" }, side.filter(Boolean).map(iconOnly))];
}
function actButton(kind, attrs = {}, label = ACT[kind][1]) {
  const { class: more, ...rest } = attrs;
  const name = ACT[kind][2] && label === ACT[kind][1] ? { title: ACT[kind][2], "aria-label": ACT[kind][2] } : {};
  return h(attrs.href ? "a" : "button", { ...name, ...rest, class: `btn act act-${kind}` + (more ? ` ${more}` : "") },
    actLabel(kind, label));
}
function detailsButton(job) { return actButton("details", { onclick: () => openDetails(job.key) }); }

// Why a job has no fit score yet (the server's `unscored`: in line, no posting text, failed...).
// No Score button while it's being scored, or for a post listing several roles (never scored).
const NO_SCORE_BUTTON = ["scoring", "many_roles", "no_addon"];
const SCORING_WORD = "Scoring…";
const scoringNow = job => job.unscored?.code === "scoring";
function unscoredNote(job) {
  if (scoringNow(job)) return null;  // the card's ring spot shows a spinner instead (noFitBox)
  return job.unscored ? h("span", { class: "muted small", title: job.unscored.text }, job.unscored.text) : null;
}
// A job with no posting text gets it here. What a card offers depends on where the job came from (postingOffer):
//  - a job from a board has its link set by the board, so a link is only ever READ for its text: when the board's link
//    is the company's posting, "Read posting" reads it; when it only lists the job (an aggregator, the VC fund's own
//    board), a link box asks for the company's own page; either way the text can be pasted
//  - a job added by hand (or from an alert email) can have its link set too: the form is "Add the posting"
//  - a LinkedIn or Indeed link is read by the browser extension (readButton), unchanged.
// Hosts that list jobs without being the company's posting: a link there says where the job was found, not what it says.
const LISTING_HOST = /(^|\.)(theladders|ziprecruiter|glassdoor|simplyhired|builtin|builtinsf|wellfound|monster|dice|jooble|adzuna|careerbuilder|lensa|workatastartup|ycombinator)\.(com|org)$/i;
const isManual = job => job.manual ?? String(job.key).startsWith("manual:");
// Whether a board job's own link goes to the company's posting, not to a page that lists jobs: an aggregator, or the VC
// fund's own portfolio board (its key names the board: vc:<host/path>:<id>).
function linkIsPosting(job) {
  let host;
  try { host = new URL(job.url).hostname.toLowerCase().replace(/^www\./, ""); } catch { return false; }
  if (LISTING_HOST.test(host)) return false;
  if (String(job.key).startsWith("vc:")) {
    const board = job.key.slice(3).split("/")[0].toLowerCase().replace(/^www\./, "");
    if (board && (host === board || host.endsWith("." + board))) return false;
  }
  return true;
}
function postingOffer(job) {
  const manual = isManual(job), browser = BROWSER_POSTING.test(job.url || "");
  const direct = !!job.url && !browser && (manual || linkIsPosting(job));  // a link to read now
  const linkBox = manual || (!browser && !direct);  // a board's own link can't be replaced: a box only when it isn't the posting
  return { manual, browser, direct, linkBox,
    open: manual ? "Add the posting" : linkBox ? "Read posting" : "Paste the text instead" };
}
// An error from this form in plain words: the job's company and title (never its key) with what the server said.
function postingFailure(job, message) {
  const who = `${job.company}: ${job.title}`;
  const text = String(message || "Something went wrong").split(job.key).join(who);
  return text.includes(job.title) ? text : `${who}: ${text}`;
}
const SAVED_SHOWN_MS = 900;  // how long "Saved: now scoring" stays up before the card changes
function postingControls(job, done) {
  const offer = postingOffer(job);
  // Under the buttons, until the next try: what went wrong, in words (also a toast, which is gone in seconds)
  const msg = h("div", { class: "post-msg", role: "alert", hidden: true });
  const say = (text, tone) => { msg.textContent = text || ""; msg.dataset.tone = tone || ""; msg.hidden = !text; };
  const offerBox = h("div", { class: "post-offer" });  // "Watch <company>'s board", after a link was read
  // The one call every button of this form makes: spinner while it works, the answer shown, then the card changes.
  const send = async (body, button, idle, working) => {
    button.disabled = true;
    const stop = buttonBusy(button, working, { usual: "posting" });  // the seconds say it is running, not stuck
    say("");
    holdPosting(job.key);  // the score may come first: the card stays as it is until this lets go of it
    const finish = r => releasePosting(job.key, () => done(r, "form"));
    try {
      const r = await api("/api/posting", { key: job.key, ...body });
      stop(!!r.has_text);  // a read that got text teaches the estimate for the next one
      const saved = r.has_text ? (r.scoring === false || r.not_scored ? "Saved" : "Saved: now scoring") : "Saved";
      button.replaceChildren(saved);
      say(`${saved}. ${r.said}`, "ok");
      toast(readToast(r));
      if (r.bot_check) {  // the link was kept, but its site asks visitors to prove they are human: offer to get past it
        POSTING_HELD.delete(job.key);
        if (body.url) job.url = body.url.trim();
        return botCheckPass(job, offerBox, done, say);
      }
      if (!r.board_offer) return void setTimeout(() => finish(r), SAVED_SHOWN_MS);
      // The link names the company's unwatched board: offer to watch it here, and change the card when they're done
      fill(offerBox, ...watchOffer(r.board_offer, () => finish(r)));
    } catch (e) {
      POSTING_HELD.delete(job.key);
      stop();
      const text = postingFailure(job, e.message);
      say(text, "error");
      toast(text);
      button.disabled = false;
      button.replaceChildren(...idle);
      if (e.code === "bot_check") botCheckPass(job, offerBox, done, say, body.url);
    }
  };
  const read = !offer.direct ? null : h("button", { class: "btn primary", title: `Read the posting at ${new URL(job.url).hostname.replace(/^www\./, "")}` +
      ", save its text and score the job (the job's link is not changed)" }, "Read posting");
  if (read) read.onclick = () => send({ url: job.url }, read, ["Read posting"], "Reading…");
  const open = h("button", { class: offer.linkBox && !offer.manual ? "btn primary" : "btn",
    title: offer.manual ? "Add a link to the company's posting, or paste its text, so it can be scored"
      : offer.linkBox ? "Give the company's own page for this job, or paste its text, so it can be scored"
      : "Paste the posting's text instead of reading it" }, offer.open);
  open.onclick = () => {
    const id = `post-url-${job.key.replace(/\W/g, "-")}`;
    const url = !offer.linkBox ? null : h("input", { type: "url", id, placeholder: "https://…" });
    const text = h("textarea", { rows: 4, placeholder: offer.linkBox ? "…or paste the posting's text" : "Paste the posting's text" });
    const label = offer.manual ? "Link to the company's posting"
      : "Link to the company's own posting (only used to read the text)";
    const save = h("button", { class: "btn primary" }, offer.linkBox && !offer.manual ? "Read posting" : "Save");
    const idle = [save.textContent];
    save.onclick = () => send({ ...(url ? { url: url.value } : {}), text: text.value }, save, idle,
      !offer.manual && url?.value.trim() && !text.value.trim() ? "Reading…" : "Saving…");
    // Where a read button is also there, the form is only for pasting; the box only when a link can be given
    const form = h("div", { class: "post-form" }, url ? h("label", { for: id }, label) : null, url, text, h("div", {}, save));
    open.replaceWith(form);
    (url || text).focus();
  };
  return [offer.browser ? readButton(job, (r) => done(r, "extension")) : read, open, msg, offerBox];
}

// Read posting met a bot check ("prove you are human"): the card offers to get past it, and reads the posting then.
// jobwatch never answers a check itself: the person does, in one of two places.
//  - Their own browser, where the posting usually opens without a fuss (a real browser passes most checks unseen). The
//    extension can't read a company's page by itself (it has no access to other sites), so the person clicks its icon
//    there and presses Save this posting; the server's "posting-saved" event fills this card in. Needs the extension,
//    and the job's own link (the page is matched to the job by it).
//  - A browser window of jobwatch's own (POST /api/posting/solve, asked how it goes each second): the way without the
//    extension, or when the person prefers it. Some sites' checks don't let a program-driven browser through.
// One window at a time (the server's Solver): many blocked cards never open a stream of windows. Paste the text stays.
const POSTING_WAITERS = new Map();  // job key -> what to do when its posting comes from the person's own browser
const OWN_BROWSER_WAIT_S = 300;     // as long as jobwatch's own window waits (challenge.WAIT)
function botCheckPass(job, box, done, say, given = "") {
  const url = (given || "").trim() || job.url;
  let host;
  try { host = new URL(url).hostname.replace(/^www\./, ""); } catch { return; }
  // the person's browser can send the text back only through the extension, and only for the job's own link
  const bridge = document.documentElement.dataset.jobwatchBridge === "1" && url === job.url;
  const status = h("div", { class: "bot-wait", role: "status", hidden: true });
  const mine = h("button", { class: bridge ? "btn primary" : "btn", type: "button",
    title: bridge ? "Opens the posting in a new tab of your browser. Pass the check there if it asks, then click the jobwatch " +
      "extension's icon and press Save this posting: this card fills in and the job is scored."
      : "Opens the posting in a new tab of your browser. With the jobwatch browser extension its text comes back by itself; " +
      "without it, copy the text from there into Paste the text instead." }, icon("external", 13), "Open in my browser");
  const own = h("button", { class: bridge ? "btn" : "btn primary", type: "button",
    title: "Opens the posting in a browser window of jobwatch's own (not your browser). Pass the check there, then jobwatch " +
      "reads the posting, closes the window and scores the job." }, icon("lock", 13), "Use a jobwatch window");
  const acts = h("div", { class: "bot-acts" }, bridge ? [mine, own] : [own, mine]);
  const panel = h("div", { class: "bot-pass" },
    h("div", { class: "bot-head" }, h("span", { class: "bot-ico" }, icon("lock", 16)),
      h("span", {}, h("b", {}, host), " asks visitors to prove they are human. Pass its check yourself and jobwatch reads the posting then.")),
    acts, status);
  fill(box, panel);
  // the waiting line: a spinner, the words and the seconds, a hint under it, and Cancel
  const waiting = (line, hint, cancel) => {
    acts.hidden = true;
    say("");
    const note = typeof line === "string" ? busyNote(line, { since: Date.now() }) : line;
    fill(status, h("div", { class: "bot-line" }, typeof line === "string" ? h("span", { class: "busy-spin", "aria-hidden": "true" }) : null, note), hint ? h("div", { class: "bot-hint" }, hint) : null,
      h("div", {}, h("button", { class: "btn ghost", type: "button", onclick: cancel }, icon("x", 13), "Cancel")));
    status.hidden = false;
    return note;
  };
  const back = (error) => {  // to the offer again, with what went wrong under it until the next try
    POSTING_HELD.delete(job.key);
    status.hidden = true;
    fill(status);
    acts.hidden = false;
    if (error) say(error, "error");
  };
  const read = (r, how) => {  // the posting is saved: the card changes as after any Read posting
    toast(readToast(r));
    releasePosting(job.key, () => done(r, how));
  };
  mine.onclick = () => {
    window.open(safeUrl(url), "_blank", "noopener");
    if (!bridge) return say(`Opened ${host} in a new tab. Copy the posting's text from there into Paste the text instead.`, "ok");
    holdPosting(job.key);
    let timer = 0;
    // the server tells this page when the posting comes (a "posting-saved" event) only while it is asked to wait
    api("/api/posting/await", { key: job.key }).catch(e => { end(true); back(e.message); });
    const end = (quiet = false) => {
      POSTING_WAITERS.delete(job.key); clearTimeout(timer); note.stop?.();
      if (!quiet) api("/api/posting/await", { key: job.key, stop: true }).catch(() => {});
    };
    const note = waiting("Waiting for the posting from your browser…",
      `On ${host}'s tab: pass the check if it asks, then click the jobwatch icon and press Save this posting.`,
      () => { end(); back(""); });
    timer = setTimeout(() => { end(); back(`Nothing came from your browser in ${OWN_BROWSER_WAIT_S / 60} minutes, so nothing was read. Try again, or paste the text instead.`); },
      OWN_BROWSER_WAIT_S * 1000);
    POSTING_WAITERS.set(job.key, r => { end(true); read(closedRead(r), "extension"); });
  };
  own.onclick = async () => {
    let s;
    try { s = await api("/api/posting/solve", { key: job.key, ...(url !== job.url ? { url } : {}) }); }
    catch (e) { return back(e.message); }
    holdPosting(job.key);
    const line = h("span", { class: "bot-progress" }, s.line);
    waiting(h("span", { class: "busy-note" }, h("span", { class: "busy-spin", "aria-hidden": "true" }), line),
      "jobwatch only watches the window: whatever the check asks, you do it there.",
      () => api("/api/posting/solve/cancel", { key: job.key }).catch(() => {}));
    try {
      while (s.stage !== "done") {
        await new Promise(r => setTimeout(r, 1000));
        s = await api(`/api/posting/solve?key=${encodeURIComponent(job.key)}`);
        line.textContent = s.line;
      }
    } catch (e) { return back(e.message); }
    if (!s.ok) return back(s.said);
    read(s, "window");
  };
}

// A job from a LinkedIn alert: opens its LinkedIn page in a new tab (jobwatch never reads linkedin.com itself). There,
// the extension's "Open the company's posting" presses LinkedIn's Apply button, and the company's page fills the job in.
function linkedinButton(job) {
  if (!/^https?:\/\/([\w-]+\.)?linkedin\.com\/jobs\//i.test(job.url || "")) return null;
  return h("a", { class: "btn", href: job.url, target: "_blank", rel: "noopener",
    title: "Open the job on LinkedIn. With the jobwatch browser extension, click its icon there and choose \"Open the " +
      "company's posting\" to get to the company's own page for it." }, "Open on LinkedIn ↗");
}

// A job from a LinkedIn or Indeed alert: those sites show a posting only to a signed-in browser, so jobwatch can't read it.
// This opens it in a new tab with #rp-read (readMarker) in the address; the jobwatch browser extension (which reads nothing
// there otherwise) copies the posting's text to jobwatch and closes the tab. Back here, the card fills in.
const BROWSER_POSTING = /^https?:\/\/([\w-]+\.)?(linkedin\.com\/jobs\/view\/|indeed\.com\/(m\/)?(viewjob|rc\/clk))/i;
// With the extension's page bridge (chrome-extension/page-bridge.js marks <html data-jobwatch-bridge>) the posting opens
// in a tab behind this one, so the person keeps their place, and `done(answer)` updates just this card when it is read.
// Without it the tab opens in front, and coming back redraws the page where it was. This page is served by the latest
// jobwatch and must work with any extension version (a Web Store release lags): the bridge also says what the extension
// can do (<html data-jobwatch-caps="readInBackground">, set once it answers a ping; an older extension answers with an
// empty list), and an extension that still says "unknown message" to the request is treated the same way. Both end in
// the tab opening in front, with a one-time hint to update or reload the extension.
const readWaiting = new Map(); // job key -> what to do with the extension's answer
window.addEventListener("message", e => {
  if (e.source === window && e.data?.type === "jobwatch:read-posting-done") readWaiting.get(e.data.key)?.(e.data);
});
const OLD_EXTENSION = /unknown message/i; // what an extension without the request answers
const EXTENSION_HINT = "Update or reload the jobwatch extension to read in the background.";
// The address marker the extension reads by: a neutral one (LinkedIn's and Indeed's scripts can read the address) when
// the extension says it knows it, else the older one, which every extension version reads
function readMarker() {
  const caps = document.documentElement.dataset.jobwatchCaps;
  return caps && caps.split(" ").includes("neutralMarker") ? "#rp-read" : "#jobwatch-read";
}
function readsInBackground() {
  const d = document.documentElement.dataset;
  if (d.jobwatchBridge !== "1") return false;
  return d.jobwatchCaps === undefined || d.jobwatchCaps.split(" ").includes("readInBackground"); // no answer yet: try it
}
function extensionHintOnce() {  // the hint, once per browser session: "" after that
  try {
    if (sessionStorage.getItem("readHintShown")) return "";
    sessionStorage.setItem("readHintShown", "1");
  } catch { /* no storage: say it each time */ }
  return " " + EXTENSION_HINT;
}
// keepStaying: a score's own redraw, not a refresh, so the cards staying on Today stay (renderToday reads it, before
// its first await).
async function redrawInPlace(keepStaying = false) {
  const y = window.scrollY;
  staying.keep = keepStaying === true;
  const drawn = render();
  staying.keep = false;
  await drawn;
  window.scrollTo(0, y);
}
// What Read posting says when it's done. A posting found closed (the site's banner, a 404 or 410, the board's mark) is
// not scored: the server says so in not_scored ({code, text, said}), and the toast leads with it.
const readToast = r => r.not_scored ? `Read it: ${r.not_scored.said}.` : r.said;
// An extension from before 0.13.3 reports `closed` but drops not_scored on its way to this page: a posting it found
// closed was still not scored (the server never does), so say so the same way instead of "scoring it now".
const closedRead = r => r.not_scored || !r.closed ? r : { ...r, not_scored: { code: "closed",
  text: "Closed: not scored. Press Score to score it anyway.",
  said: `the posting is closed (${new Date().toLocaleDateString("en-US", { month: "short", day: "numeric" })}), so it was not scored` } };
// A read that scores (the job is open) leaves the card "scoring now"; one that found it closed leaves the reason, and
// the card's Score button, which scores it anyway
// job key -> the server's "read-finished" for it, with when the page heard it
const READ_FINISHED = new Map();
function afterRead(job, r, how = "") {
  // the server said this read ended with no score coming (it can arrive before the extension's own answer)
  const fin = READ_FINISHED.get(job.key);
  if (!r.not_scored && fin && Date.now() - fin.at < 60000 && fin.code) r = { ...r, not_scored: fin };
  READ_FINISHED.delete(job.key);
  if (r.not_scored) job.unscored = { code: r.not_scored.code,
    text: r.not_scored.said ? `Read: ${r.not_scored.said}` : r.not_scored.text };
  else if (job.fit && !job.fit.stale) job.unscored = null;  // its score came first (a card held while it read)
  else if (r.has_text && r.scoring === false && how !== "form" && !job.fit)
    job.unscored = { code: "unscored", text: "Read: the posting was saved but not scored. Press Score to score it." };
  else if (r.has_text) job.unscored = how === "form" && !r.scoring ? { code: "queued", text: "Posting added: in line to score" }
    : { code: "scoring", text: "Posting read: scoring it now…" };
}
function readButton(job, done) {
  if (!BROWSER_POSTING.test(job.url || "")) return null;
  const site = /indeed/i.test(job.url) ? "Indeed" : "LinkedIn";
  const b = h("button", { class: "btn primary", title: `Open the posting on ${site} in a new tab (you need to be signed in). ` +
      "The jobwatch browser extension reads its text, gives it to jobwatch and closes the tab." }, "Read posting ↗");
  // The way every extension version reads: the tab opens in front, reads itself and closes; coming back redraws in place.
  const openInFront = (hint = false) => {
    window.open(safeUrl(job.url.split("#")[0] + readMarker()), "_blank", "noopener");
    toast(`Opened on ${site}. The extension reads the posting and closes the tab: come back here.` + (hint ? extensionHintOnce() : ""));
    window.addEventListener("focus", () => setTimeout(() => readCardAfterFocus(job), 1500), { once: true });
  };
  b.onclick = () => {
    if (!done || !readsInBackground()) return openInFront(document.documentElement.dataset.jobwatchBridge === "1" && !!done);
    b.disabled = true;
    const stop = buttonBusy(b, "Reading…", { usual: "read" });
    holdPosting(job.key);  // the score can come before the extension's answer: the card waits for it
    readWaiting.set(job.key, r => {
      readWaiting.delete(job.key);
      stop(r.ok);
      b.disabled = false;
      b.textContent = "Read posting ↗";
      if (!r.ok) {
        POSTING_HELD.delete(job.key);
        if (OLD_EXTENSION.test(r.error || "")) return openInFront(true);
        return toast(`Couldn't read the posting: ${r.error}`);
      }
      r = closedRead(r);
      toast(readToast(r));
      releasePosting(job.key, () => done(r));
    });
    window.postMessage({ type: "jobwatch:read-posting", key: job.key, url: job.url.split("#")[0] }, location.origin);
  };
  return b;
}

// `drawn(job)`: told as well after a read or a score, by a view that shows the job beside its card (Quick triage)
function scoreButton(job, canScore, card = j => todayCard(j, canScore, 0), drawn = null) {
  if (job.fit && !job.fit.stale) return null;
  const redraw = j => {
    document.getElementById("job-" + j.key)?.replaceWith(card(j));  // (gone if its tab was left)
    drawn?.(j);
  };
  if (job.unscored?.code === "no_text")
    return [postingControls(job, async (r, how) => {  // read in the background: this card alone changes
      // jobwatch scores a job as soon as its posting is read (whatever scoring.auto says): the card waits for the
      // "score" event (listenForEvents), or "score-failed". A text added by hand waits in the scorer's line. A posting
      // found closed is not scored: afterRead leaves the reason, and the card's advice is asked for again (it was
      // drawn before the read: "Score it first" is not what a closed posting's card says).
      afterRead(job, r, how);
      const code = job.unscored?.code, closedRead = ["closed", "checking"].includes(code);
      if (r.closed) Object.assign(job, { closed_state: "closed", closed: new Date().toISOString() });
      else if (closedRead) Object.assign(job, { closed_state: code, closed: job.closed || new Date().toISOString() });
      if (closedRead) Object.assign(job, (await fetchAdvice([job.key]))[job.key] || {});
      redraw(job);
    }), linkedinButton(job), unscoredNote(job)];
  if (!canScore || NO_SCORE_BUTTON.includes(job.unscored?.code)) return unscoredNote(job);
  // Two buttons, one handler and one label: the bottom row's "Score" and the card's corner one (jobCard puts that one
  // where the empty score slot was and drops the bottom one). A press on a card turns the score's place into the
  // scoring ring; with no card around it the button itself says "Scoring…".
  const title = "Compare this posting with your resume (can take a while)";
  // A closed posting is not scored on its own: Score is a small secondary "Score anyway" (it forces the one call)
  const anyway = ["closed", "checking"].includes(job.unscored?.code), word = anyway ? "Score anyway" : undefined;
  const idle = () => actLabel("score", word);
  const b = actButton("score", { title, ...(anyway ? { class: "small secondary" } : {}) }, word);
  const corner = actButton("score", { class: "score-corner" + (anyway ? " small secondary" : ""), title }, word);
  const run = async () => {
    // one clock for the run, so a score that comes back teaches the estimate for the next one once
    b.disabled = corner.disabled = true;
    const key = "score-button:" + job.key;
    const stop = corner.isConnected ? ringInPlace(corner.parentElement, key)
      : buttonBusy(b, SCORING_WORD, { key, usual: "score", short: true });
    try {
      job.fit = await api("/api/score", { key: job.key });
      stop(true);
      Object.assign(job, (await fetchAdvice([job.key]))[job.key] || {});  // the card is drawn again from `job`
      stayHold(job.key, job.fit);  // on Today, a score under the fit filter keeps the card (drawn with its chip)
      redraw(job);
    } catch (e) {
      stop();
      b.disabled = corner.disabled = false;
      b.replaceChildren(...idle()); toast(e.message);
    }
  };
  b.onclick = corner.onclick = run;
  b.corner = corner;
  return [b, unscoredNote(job)];
}

// "Snooze": not a no, only not while another role at the same company is unsettled. The job comes back to the queue
// when those settle, or after store.SNOOZE_DAYS (many companies never say no). `act(status, label)` marks it. Offered
// when an application there is in progress, and on every card whose bottom line says to hold off (that one may wait
// on roles you only queued). No button when there's nothing to wait for.
const SNOOZE_LIMIT = "3 weeks";
function waitingWords(on) {
  const queued = on.filter(a => a.status === "queued").length;
  if (on.length === 1) return queued ? `the ${on[0].title} role you queued there` : `your ${on[0].title} application`;
  if (queued === on.length) return `the ${on.length} roles you queued there`;
  return queued ? `the ${on.length} other roles there you queued or applied to` : `your ${on.length} applications there`;
}
function snoozeButton(job, act) {
  const on = job.waiting_on || [];
  const wanted = job.verdict?.call === "hold" || on.some(a => a.status !== "queued");
  if (!on.length || !wanted || closedState(job) === "closed" || job.status === "snoozed") return null;
  const what = waitingWords(on), settled = on.length === 1 ? "is settled" : "are settled";
  return actButton("snooze", { title: `Set it aside until ${what} ${settled}. It comes back to your queue ` +
      `then, or in ${SNOOZE_LIMIT} if there's no news.`,
    onclick: () => act("snoozed", `😴 Snoozed: ${job.title}. Back in your queue when ${what} ${settled}, or in ${SNOOZE_LIMIT}.`) });
}
// A card for an opening your application already has (the same req or posting id, not posted again since): nothing
// on it queues, applies or skips. The next check folds the two into one entry.
function appliedAlready(job) {
  const d = job.duplicate_of;
  return !!d && d.strong && !d.reposted && !d.back && APPLIED.includes(d.status) && !APPLIED.includes(job.status);
}

// Opens the application form in a new tab (a link, so the browser lets it open); `then` runs alongside, e.g.
// queueing the job. The jobwatch browser extension fills the form there and records it when it's submitted.
function applyButton(job, then) {
  if (closedState(job) === "closed" || !(job.apply_url || job.url)) return null;
  return actButton("apply", { href: job.apply_url || job.url, target: "_blank", rel: "noopener",
    "aria-label": "Apply (opens the application form in a new tab)",
    title: "Open the application form. With the jobwatch browser extension, click its icon there to fill " +
      "the form; it marks the job applied when you submit.", onclick: () => then && then() });
}

// The steps "Prepare" offers on a queued job, each keeping its result with the job: a tailored resume, the ATS
// check of that resume against the posting, and a cover letter draft. Each step is a panel that draws its own
// result ({ el, run }: run() does the step and answers [state, text, detail], the state being ok, warn, err or skip),
// shown in that step's row of the Prepare dialog. Nothing is sent or submitted: you review all three, then apply.
//
// The resume step: resume-kit drafts a version from the posting and builds its PDF (seconds), kept as this job's
// resume, which the extension attaches. Updates in place, and says to review the PDF before applying. When
// resume-kit isn't set up, the panel says how to (job.tailor_setup). `job.resume` is the name kept so far.
function tailorResultLine(r) {
  const pages = r.pages == null ? "" : `${r.pages} page${r.pages === 1 ? "" : "s"}`;
  return [r.new ? "new" : "rebuilt", pages, r.ok ? "ok" : "needs a look"].filter(Boolean).join(" · ");
}
// The resume's headline and summary (tailor.py's `wording`): whose they are, and, until they were written for this job or
// you approved them, the resume isn't ready: "They fit" approves them as they are, "Edit" puts your own words in (only a
// fact guardrail refuses them) and builds the resume again. `done(r)`: what the server answered, to redraw with.
const WORDING_TAG = { model: "Written for this job", person: "Yours", general: "Your general resume's", inherited: "Another job's" };
function wordingBox(job, w, done) {
  const ready = !!w.ready, box = h("div", { class: "wording", "data-ready": ready ? "yes" : "no", role: "group",
    "aria-label": "Headline and summary" });
  const err = h("div", { class: "wd-err", role: "alert" });
  const send = async (btn, body, word) => {
    box.querySelectorAll("button, input, textarea").forEach(b => { b.disabled = true; });
    const stop = buttonBusy(btn, word);
    try { const r = await api("/api/tailor/wording", { key: job.key, ...body }); stop(true); done(r); }
    catch (e) {
      stop(false); btn.textContent = body.approve ? "They fit this job" : "Save and rebuild";
      box.querySelectorAll("button, input, textarea").forEach(b => { b.disabled = false; });
      err.textContent = e.message;
    }
  };
  const edit = () => {
    const head = h("input", { type: "text", value: w.headline || "", maxlength: 200, "aria-label": "Headline" });
    const sum = h("textarea", { "aria-label": "Summary", maxlength: 1500 }, w.summary || "");
    const save = h("button", { class: "btn primary", type: "button" }, "Save and rebuild");
    save.onclick = () => send(save, { headline: head.value, summary: sum.value }, "Rebuilding…");
    const cancel = h("button", { class: "btn ghost", type: "button", onclick: () => fill(box, ...view()) }, "Cancel");
    fill(box, h("div", { class: "wd-top" }, h("b", {}, "Your headline and summary"),
      h("span", { class: "wd-why" }, "Your own words: a fact guardrail is the only thing that refuses them.")),
      head, sum, h("div", { class: "wd-acts" }, save, cancel), err);
    head.focus();
  };
  const view = () => {
    const approve = h("button", { class: "btn primary", type: "button", title: "You read them and they fit this job: the " +
      "resume becomes ready to send (nothing is rebuilt)" }, icon("check", 13), "They fit this job");
    approve.onclick = () => send(approve, { approve: true }, "Saving…");
    const tried = (w.tried || []).length;
    return [h("div", { class: "wd-top" }, h("b", {}, "Headline and summary"),
        h("span", { class: "wd-tag" }, ready ? (w.reviewed ? "Approved by you" : WORDING_TAG[w.source] || "Ready")
          : `Not ready · ${WORDING_TAG[w.source] || "not written for this job"}`)),
      h("div", { class: "wd-why" }, w.why || ""),
      h("div", { class: "wd-head" }, w.headline || ""), h("div", { class: "wd-sum" }, w.summary || ""),
      tried ? h("div", { class: "wd-tried" }, `The model's ${tried} tr${tried === 1 ? "y" : "ies"} didn't hold up against ` +
        `your facts (${firstSentence(w.tried[0])}), so these stay until you approve or edit them.`) : null,
      h("div", { class: "wd-acts" }, ready ? null : approve,
        h("button", { class: "btn", type: "button", onclick: edit }, icon("pencil", 13), "Edit")), err];
  };
  fill(box, ...view());
  return box;
}
function tailorPanel(job) {
  const out = h("div", { class: "tailor", "data-step": "tailor" });
  const panel = { el: out, changed: () => {} };
  // after an approval or an edit: the card's saved state, the panel, then the dialog and the button
  const settle = r => {
    const words = r.wording ? Object.fromEntries(Object.entries(r.wording).filter(([k]) => k !== "tried")) : null;
    job.prepare = { ...job.prepare, resume: { ...(job.prepare?.resume || {}), name: r.pdf || job.resume,
      state: r.auto_draft ? "review" : "ok", auto_draft: !!r.auto_draft, wording: words } };
    if (r.pdf) job.resume = r.pdf;
    draw("version" in r && "ok" in r ? r : null);
    panel.changed();
  };
  const draw = r => {
    const words = r?.wording || job.prepare?.resume?.wording;
    out.hidden = !(r || job.tailor_help || words);  // the row itself names the kept resume and opens it
    const notReady = words ? !words.ready : !!r?.auto_draft;
    out.dataset.tone = r ? (r.ok && !notReady ? "ok" : "warn") : job.tailor_help || notReady ? "warn" : "ok";
    fill(out,
      job.tailor_help ? h("span", { class: "problems" }, job.tailor_help) : null,
      r ? h("span", { class: "badge" + (r.ok ? "" : " warn") }, tailorResultLine(r)) : null,
      r ? h("span", { class: "small" }, `version ${r.version}`) : null,
      r && r.problems.length ? h("div", { class: "problems" }, r.problems.join("\n")) : null,
      r?.fitted?.added?.length ? h("div", { class: "review small" }, `Filled the page with ${r.fitted.added.length} more of ` +
        "your confirmed facts, the ones closest to this posting.") : null,
      words ? wordingBox(job, words, settle)
        : r ? h("div", { class: "review small" }, "Review this PDF before you apply: the page picks your confirmed facts " +
          "by what the posting asks for, but the headline and summary are the ones your version already had.") : null);
  };
  panel.run = async () => {
    if (!job.can_tailor) { job.tailor_help = job.tailor_setup; draw(); return ["skip", "Resume: set up resume-kit", job.tailor_help]; }
    try {
      const r = await api("/api/tailor", { key: job.key });
      job.resume = r.pdf; job.tailor_help = null;
      settle(r);
      const review = r.auto_draft ? `Not ready to send: ${r.wording?.why || "its headline and summary weren't written for this job."}` : "";
      return [r.ok && !r.auto_draft ? "ok" : "warn", `Resume ${r.new ? "drafted" : "rebuilt"}`,
        [review, ...r.problems].filter(Boolean).join(" ")];
    } catch (e) { job.tailor_help = e.message; draw(); return ["err", "Resume failed", e.message]; }
  };
  panel.restore = () => draw();
  draw();
  return panel;
}

// The ATS step: the keyword pass of this job's resume (ats.py, atsterms.py, hardreqs.py), read from the PDF's text the
// way a parser reads it. "x of y real keywords" (and where it started), the hard requirements a form screens on, and
// each missing keyword by what to do about it: one your facts show is added with a click (resume-kit puts it on a
// skills line and rebuilds, within the page target); one nothing shows asks whether it's true of you, and only your
// own words add it; or it's a real gap, or no real requirement (ignored, and remembered). Never a pass or a fail:
// there's no keyword score to pass. `full` (the keyword pass dialog) shows all of it; the Prepare step what was read.
const ATS_HARD = { meets: ["ok", "good"], short: ["short", "bad"], check: ["check", "warn"] };
const ATS_KIND = { must: "asked for", nice: "nice to have", mentioned: "mentioned" };
// {found, total, must: [found, total], todo: missing keywords to decide on, short: hard requirements you fall short of}
function atsFigures(r) {
  const real = [...(r.found || []), ...(r.missing || [])], musts = real.filter(m => m.kind === "must");
  return { found: r.found_n ?? (r.found || []).length, total: r.total ?? real.length,
    must: [musts.filter(m => (r.found || []).includes(m)).length, musts.length],
    todo: (r.missing || []).filter(m => m.sort === "supported" || m.sort === "ask" || !m.sort).length,
    short: (r.hard || []).filter(x => x.status === "short").length };
}
function atsPanel(job, full = false) {
  const out = h("div", { class: "tailor ats" + (full ? " ats-full" : ""), hidden: true, "data-step": "ats" });
  const keep = r => {
    job.prepare = { ...job.prepare, ats: { ...r, at: new Date().toISOString(), older: false } };
    delete PREP_FAILED.get(job.key)?.ats;  // a check that went through settles an earlier failure
    showAts(job.key, job.prepare.ats);
  };
  // one choice about one keyword, then the check again; an error stays on the keyword's row until the next try
  const choose = async (btn, row, action, term, said = "", word = "Saving…") => {
    const label = [...btn.childNodes], err = row.querySelector(".ats-err");
    out.querySelectorAll("button, input").forEach(b => { b.disabled = true; });
    const stop = buttonBusy(btn, word, action === "add" || action === "confirm" ? { usual: "ats-add" } : {});
    try {
      const r = await api("/api/ats/term", { key: job.key, action, term, said });
      stop(true); keep(r); draw(r);
      const back = { add: "remove", confirm: "remove", ignore: "undo", gap: "undo" }[action];
      const said_ = { add: `Added ${r.did.term}: the resume was rebuilt`, confirm: `Added ${term} in your words: the resume was rebuilt`,
        ignore: `${term} no longer counts at this job`, gap: `${term} is marked a real gap`,
        remove: `Took ${term} off the resume`, undo: `${term} counts again` }[action];
      toast(said_, back ? async () => {
        try { const again = await api("/api/ats/term", { key: job.key, action: back, term: r.did.term || term }); keep(again); draw(again); }
        catch (e) { toast(e.message, null, "bad"); }
      } : null, "", "Undo", 8000);
    } catch (e) {
      stop(false); fill(btn, ...label);
      out.querySelectorAll("button, input").forEach(b => { b.disabled = false; });
      if (err) err.textContent = e.message;
    }
  };
  const figure = r => {
    const f = atsFigures(r), was = r.before || (r.first && (r.first.found !== f.found || r.first.total !== f.total) ? r.first : null);
    return h("div", { class: "ats-fig" },
      h("span", { class: "ats-num" }, h("b", {}, f.found), ` of ${f.total}`),
      h("span", {}, "real keywords in the resume's text",
        was ? h("span", { class: "muted" }, ` · ${r.before ? "before" : "first check"}: ${was.found} of ${was.total}`) : null),
      f.must[1] ? h("span", { class: "ats-must" + (f.must[0] < f.must[1] ? " short" : ""),
        title: "Keywords the posting's requirement lines ask for" }, `must-haves ${f.must[0]} of ${f.must[1]}`) : null);
  };
  const hard = r => (r.hard || []).length ? h("div", { class: "ats-group ats-hard" },
    h("h5", {}, "Hard requirements a form can screen on", h("span", { class: "muted small" }, " · answer these truthfully on the form")),
    r.hard.map(x => h("div", { class: "ats-hrow" }, h("span", { class: `ats-pill ${ATS_HARD[x.status][1]}` }, ATS_HARD[x.status][0]),
      h("span", {}, h("b", {}, x.what), `: asks ${x.asks}`, h("span", { class: "muted" }, ` · you: ${x.you}`))))) : null;
  const evidence = m => (m.evidence || []).map(e => h("div", { class: "ats-ev small" },
    h("span", { class: "ats-how", title: { "same words": "The fact says it in these words; the version left it out",
      "other words": "The fact shows it in other words: narrower work that implies it", confirmed: "You confirmed it before" }[e.how] || "" }, e.how),
    e.where ? h("b", {}, e.where + ": ") : null, e.text));
  const supported = m => {
    const row = h("div", { class: "ats-row" });
    const add = h("button", { class: "btn primary", type: "button", title: `Put ${m.add} on the version's skills line and rebuild the PDF ` +
      "(resume-kit; it stays within the page target or comes off again)" }, icon("plus", 13), `Add ${m.add}`);
    add.onclick = () => choose(add, row, "add", m.term, "", "Adding…");
    fill(row, h("div", { class: "ats-term" }, h("span", { class: "ats-miss" }, m.term), h("span", { class: "muted small" }, ATS_KIND[m.kind])),
      evidence(m),
      m.plan ? h("div", { class: "ats-plan small" }, h("span", { class: "muted" }, "would print: "), m.plan.after) : null,
      h("div", { class: "ats-acts" }, add, ignoreBtn(row, m)), h("div", { class: "ats-err problems" }));
    return row;
  };
  const ignoreBtn = (row, m) => {
    const b = h("button", { class: "btn ghost", type: "button", title: "It's no real requirement of this posting (a team's name, a word " +
      "the counter got wrong): stop counting it here, and remember it" }, "Not a requirement");
    b.onclick = () => choose(b, row, "ignore", m.term);
    return b;
  };
  const ask = m => {
    const row = h("div", { class: "ats-row" });
    const words = h("input", { type: "text", maxlength: 300, "aria-label": `Where and how ${m.term} is true of you`,
      placeholder: "If it's true of you: where and how, in your own words" });
    const yes = h("button", { class: "btn", type: "button", title: "Your words become the fact that backs it, and it goes on the " +
      "version's skills line; nothing is added without them" }, "Add with my words");
    yes.onclick = () => {
      if (words.value.trim().split(/\s+/).length < 3) { row.querySelector(".ats-err").textContent = "Say where and how, in a few words."; return words.focus(); }
      choose(yes, row, "confirm", m.add || m.term, words.value.trim(), "Adding…");
    };
    words.onkeydown = e => { if (e.key === "Enter") yes.click(); };
    const no = h("button", { class: "btn ghost", type: "button", title: "Not true of you: a real gap, kept apart (for every job)" }, "Not true of me");
    no.onclick = () => choose(no, row, "gap", m.term);
    fill(row, h("div", { class: "ats-term" }, h("span", { class: "ats-miss" }, m.term),
      h("span", { class: "muted small" }, `${ATS_KIND[m.kind]} · ${m.count}× in the posting`)),
      h("div", { class: "ats-acts" }, words, yes, no, ignoreBtn(row, m)), h("div", { class: "ats-err problems" }));
    return row;
  };
  const undoList = (title, rows) => rows.length ? h("div", { class: "ats-group ats-quiet" }, h("h5", {}, title),
    rows.map(m => {
      const row = h("span", { class: "ats-chip" }), b = h("button", { class: "ats-undo", type: "button", title: "Count it again" }, "undo");
      b.onclick = () => choose(b, row, "undo", m.term);
      fill(row, m.term, " ", b, h("span", { class: "ats-err problems" }));
      return row;
    })) : null;
  const draw = r => {
    out.hidden = false;
    const f = r.error ? null : atsFigures(r);
    out.dataset.tone = r.error || r.checks?.length || f.todo || f.short ? "warn" : "ok";
    if (r.error) return fill(out, h("span", { class: "problems" }, r.error));
    const by = s => (r.missing || []).filter(m => (m.sort || "ask") === s);
    const stale = r.older ? h("div", { class: "small muted" }, `Checked ${String(r.at || "").slice(0, 10)}. The posting or the resume has ` +
      "changed since: check it again.") : null;
    const file = h("span", { class: "small" }, `${r.file}${r.tailored ? "" : " (general resume, not tailored)"}`);
    const parser = r.checks.length ? h("div", { class: "problems" }, r.checks.join("\n")) : null;
    if (r.score == null) return fill(out, stale, h("span", { class: "badge" }, "no keywords"), file, parser);
    if (!full) {
      const counts = [[by("supported").length, "your facts show"], [by("ask").length, "to ask you"],
        [f.short, "hard requirement" + (f.short === 1 ? "" : "s") + " short"]].filter(([n]) => n).map(([n, w]) => `${n} ${w}`);
      return fill(out, stale, file, counts.length ? h("span", { class: "small" }, counts.join(" · ")) : null, parser);
    }
    const sup = by("supported"), asks = by("ask");
    fill(out, stale, h("div", { class: "ats-groups" }, figure(r), file, hard(r),
      sup.length ? h("div", { class: "ats-group" }, h("h5", {}, "Missing, but your facts show it"), sup.map(supported)) : null,
      asks.length ? h("div", { class: "ats-group" }, h("h5", {}, "Missing, and nothing in your facts shows it: is it true of you?"),
        asks.map(ask)) : null,
      !sup.length && !asks.length && (r.missing || []).length === by("gap").length ?
        h("p", { class: "small" }, "Nothing left to decide: every keyword is in the resume, a real gap or ignored.") : null,
      undoList("Real gaps (not true of you)", by("gap")), undoList("Not counted (no real requirement)", r.ignored || []),
      r.found.length ? h("div", { class: "ats-group ats-quiet" }, h("h5", {}, "In the resume"),
        h("div", { class: "small" }, r.found.map(x => x.term).join(", "))) : null,
      parser,
      h("p", { class: "muted small" }, "Application systems screen people out on the form's questions (the hard requirements); " +
        "keywords decide where a recruiter's search ranks you. There's no keyword score to pass. Add a keyword only where it's true of you.")));
  };
  const run = async () => {
    try {
      const r = await api("/api/ats?key=" + encodeURIComponent(job.key));
      keep(r);
      draw(r);
      return [out.dataset.tone, r.score == null ? "ATS: no keywords" : "ATS check", r.checks.join(" ")];
    } catch (e) { draw({ error: e.message }); return ["err", "ATS check failed", e.message]; }
  };
  // The last check saved with the job (job.prepare.ats), drawn again after a reload: no check is run.
  const restore = () => { const r = job.prepare && job.prepare.ats; if (r) draw(r); };
  return { el: out, run, restore };
}

// The cover letter step: a draft in a tone you pick, leaning on what you say (both chosen in the dialog's row), from
// the posting, resume and stories by the local model (see cover.py). Each draft is kept as a version; with two or more,
// the last two show side by side. A draft to edit and copy: nothing is sent. A letter you edited here is kept as a
// version of its own first, so a new draft never takes its place unsaved.
function coverPanel(job) {
  let box = null, shown = "";  // the letter's textarea and the text drawn into it
  const dirty = () => !!box && !!box.value.trim() && box.value.trim() !== shown.trim();
  const out = h("div", { class: "tailor cover", hidden: true, "data-step": "cover" });
  const draw = state => {
    // A fresh draft's warnings, else what the checks found when the shown version was drafted (kept with it).
    const v = (state.versions || []).at(-1), warn = state.warnings || (v && v.warnings) || [];
    out.hidden = !(v || state.error || warn.length);
    out.dataset.tone = state.error || warn.length ? "warn" : "ok";
    const body = h("textarea", { rows: 12, "aria-label": "Cover letter" }); body.value = v ? v.letter : "";
    box = v ? body : null; shown = body.value;
    fill(out,
      v ? h("div", { class: "small muted" }, `v${v.version} · ${v.tone} · ${v.words} words`) : null,
      state.error ? h("div", { class: "problems" }, state.error) : null,
      v ? [body, h("div", { class: "row" },
        h("button", { class: "btn", type: "button", onclick: async () => {
          try { await navigator.clipboard.writeText(body.value); toast("Copied the letter"); } catch { body.select(); }
        } }, "Copy"),
        h("span", { class: "small muted" }, "A draft: edit it and send it yourself. Draft a new version after editing and " +
          "your edit is kept as a version of its own first.")) ] : null,
      warn.length ? h("div", { class: "problems" }, warn.join("\n")) : null,
      state.compare ? coverCompare(state.compare) : null);
  };
  const load = async (extra = {}) => {
    const s = await api("/api/cover?key=" + encodeURIComponent(job.key));
    const compare = s.versions.length > 1 ? await api("/api/cover/compare?key=" + encodeURIComponent(job.key)) : null;
    draw({ ...s, compare, ...extra });
  };
  async function draft(opts = {}) {
    const [t, e] = [opts.tone || "direct", opts.emphasis || ""];
    if (dirty()) {
      try {
        const kept = await api("/api/cover/keep", { key: job.key, letter: box.value });
        shown = box.value;
        toast(`Kept your edit as v${kept.version}.`);
      } catch (err) {  // nothing is drafted over an edit that couldn't be kept
        return ["err", "Cover letter failed", `Your edit couldn't be kept, so no new draft was made: ${err.message}`];
      }
    }
    unread = false;
    draw({ versions: [], warnings: [] });
    let result;
    try {
      const r = await api("/api/cover", { key: job.key, tone: t, emphasis: e });
      await load({ warnings: r.warnings });
      result = r.drafted ? [r.warnings.length ? "warn" : "ok", `Cover letter v${r.version}`, r.warnings.join(" ")]
        : ["warn", "Cover letter: no draft", r.warnings.join(" ")];
    } catch (err) {
      try { await load({ error: err.message }); } catch { draw({ versions: [], error: err.message }); }
      result = ["err", "Cover letter failed", err.message];
    }
    return result;
  }
  // Versions saved with the job (job.prepare.cover) are read from disk (GET, no model) when the dialog first shows them.
  let unread = false;
  const restore = () => { if (job.prepare?.cover) unread = true; };
  const opened = async () => {
    if (!unread) return;
    unread = false;
    out.hidden = false;
    fill(out, h("span", { class: "small muted" }, busyNote("Loading the letter…")));
    try { await load(); } catch (e) { draw({ versions: [], error: e.message }); }
  };
  return { el: out, run: draft, restore, opened, dirty };
}

// "Prepare" ("Review" once the job has a resume built): what can be made for one job before applying. The card has the
// button alone; it starts nothing and opens a dialog (openPrepare) that lists each action with where it stands, holds
// each step's result (the resume, the keyword check, the cover letter to edit), and is the only place work starts. A
// step that can't run (resume-kit isn't set up, no model, no posting text) says why in its own row, and the steps after
// it still run. What a list of cards must not hide, the button carries as a dot (prepState): ready, how many results
// need a decision, or failed. The same job object gets the same button back when its card is drawn again (a re-sort, a
// score arriving); so does a job whose work is still running, and a letter being edited is never lost to a redraw.
const prepared = new WeakMap();
const PREP_RUNNING = new Map();  // job key -> that job's button, while a step of it runs
const PREP_EDITS = new Map();    // job key -> its cover letter panel, kept while it holds an unsaved edit
const PREP_FAILED = new Map();   // job key -> {step: why it failed}, since the page loaded (only successes are saved)
const PREP_WORDS = { tailor: "resume", ats: "ATS check", cover: "cover letter", score: "resume score" };
const PREP_NO_RESUME = "The resume failed.";  // why a resume score asked for alongside a failed build wasn't started
// How long a step takes: this browser's last runs of it, else what to expect the first time.
const PREP_USUAL = { tailor: "a few seconds", ats: "a few seconds", cover: "a minute or two (the local model)",
  score: "10 minutes or more, in the background" };
function prepTakes(step) {
  const s = step === "score" ? null : usualSeconds(`prep-${step}`);
  if (s != null) return `Usually about ${elapsedWords(Math.max(s, 1))}.`;
  const usual = `Takes ${PREP_USUAL[step]}.`;
  return step === "cover" ? orderText(usual, () => "Takes a minute or two.") : usual;
}
const firstSentence = t => {
  const s = String(t || "").replace(/\s+/g, " ").trim(), m = s.match(/^.*?[.!?](?=\s|$)/);
  const one = m ? m[0] : s;
  return one.length > 140 ? one.slice(0, 137).trimEnd() + "…" : one;
};
// What the button says about the job without opening anything: {tone: "ok" | "warn" | "bad" | "", asks: how many
// results need a decision, lines: one per result, the ones to act on first}. From what is saved with the job and how
// the runs since the page loaded ended (`ran`: step -> {state, text, detail}).
function prepState(job, ran) {
  const failed = PREP_FAILED.get(job.key) || {}, saved = job.prepare || {}, bad = [], asks = [], fine = [];
  const claims = n => `${n} claim${n === 1 ? "" : "s"} to check against your resume`;
  for (const id of ["tailor", "ats", "cover", "score"]) {
    const r = ran[id];
    if (failed[id]) {
      (r?.state === "skip" ? asks : bad).push(`${r?.text || `${PREP_WORDS[id]} failed`}: ${firstSentence(failed[id])}`);
    } else if (id === "tailor") {
      const name = job.resume || saved.resume?.name;
      if (saved.resume?.auto_draft) asks.push("Resume not ready: approve or edit its headline and summary in Review");
      else if (r?.state === "warn" && !/^Not ready to send/.test(r.detail || "")) {
        asks.push(`Resume needs a look: ${firstSentence(r.detail)}`);
      } else if (name) fine.push(`Resume: ${name}`);
    } else if (id === "ats" && saved.ats) {
      const a = saved.ats, f = a.score == null ? null : atsFigures(a);
      const why = [a.older ? "the posting or the resume changed since" : "", f?.todo ? `${f.todo} missing to decide on` : "",
        f?.short ? `${f.short} hard requirement${f.short === 1 ? "" : "s"} short` : "", a.checks?.length ? "the file needs a look" : ""]
        .filter(Boolean).join(", ");
      (why ? asks : fine).push(`ATS check: ${why || "nothing to decide"}`);
    } else if (id === "cover") {
      const c = saved.cover;
      if (r?.state === "warn") asks.push(`${r.text}: ${firstSentence(r.detail)}`);
      else if (r?.state === "ok") fine.push(r.text);
      else if (c) (c.flags ? asks : fine).push(`Cover letter v${c.version}${c.flags ? `: ${claims(c.flags)}` : ""}`);
    } else if (id === "score" && r?.state === "err") bad.push(`Resume score failed: ${firstSentence(r.detail)}`);
  }
  return { tone: bad.length ? "bad" : asks.length ? "warn" : fine.length ? "ok" : "", asks: asks.length,
    lines: [...bad, ...asks, ...fine] };
}
function prepareButton(job) {
  if (prepared.has(job)) return prepared.get(job);
  if (PREP_RUNNING.has(job.key)) { const made = PREP_RUNNING.get(job.key); prepared.set(job, made); return made; }
  const edited = PREP_EDITS.get(job.key);
  const steps = [["tailor", "Resume", tailorPanel(job)], ["ats", "ATS check", atsPanel(job)],
    ["cover", "Cover letter", edited?.dirty() ? edited : coverPanel(job)]];
  for (const [, name, p] of steps) {
    p.el.setAttribute("role", "region");
    p.el.setAttribute("aria-label", `${name} result`);
  }
  const b = actButton("prepare", { class: "prepare-go", type: "button", "data-prep": job.key, "aria-haspopup": "dialog" });
  const status = h("span", { class: "sr-only", role: "status", "aria-live": "polite" });
  const box = h("span", { class: "prep-go-box" }, b, status);
  // What the dialog needs: the steps' panels, what is running, and how to start it. `watch` is the open dialog's redraw.
  const ctl = { job, button: b, busy: null, watch: null, ran: {},
    panels: Object.fromEntries(steps.map(([id, , p]) => [id, p])),
    word: () => job.resume || job.prepare?.resume ? "Review" : "Prepare",
    mark: () => {
      if (ctl.busy) return;
      const word = ctl.word(), { tone, asks, lines } = prepState(job, ctl.ran);
      b.replaceChildren(...actLabel("prepare", word), ...(tone
        ? [h("span", { class: "prep-dot", "data-state": tone, "aria-hidden": "true" }, tone === "ok" ? "✓" : tone === "bad" ? "!" : asks)]
        : []));
      b.dataset.tone = tone;
      // "no": preparing is the next step, so this button takes Apply's fill. Left unset when that can't be told (the
      // company page's cards, the second call not in yet) or there's nothing to build (no resume-kit, posting closed).
      if (job.can_tailor && !job.extraPending && closedState(job) !== "closed") {
        b.dataset.prepared = word === "Review" && !job.prepare?.resume?.auto_draft ? "yes" : "no";
      }
      b.title = [...lines, (word === "Review" ? "Opens what is prepared for this job: " : "Lists what can be prepared for this job: ") +
        "the tailored resume, the ATS keyword check, the resume score and the cover letter, each with where it stands. " +
        "Nothing starts until you press a button there."].join("\n");
    } };
  b.mark = ctl.mark;
  // an approved or edited headline and summary: the button and the open dialog say so at once
  ctl.panels.tailor.changed = () => { ctl.mark(); if (!ctl.busy) ctl.watch?.(); };
  const failed = () => PREP_FAILED.get(job.key) || PREP_FAILED.set(job.key, {}).get(job.key);
  // Runs the steps asked for, in the order given; each says how it ended in the dialog and on the button's dot. The
  // resume score (`score`) is only started here: it runs by itself and records its result.
  ctl.run = async (ids, opts = {}) => {
    if (ctl.busy || !ids.length) return;
    ctl.busy = { ids, step: ids[0], since: Date.now() };
    PREP_RUNNING.set(job.key, prepared.get(job));
    b.classList.add("spin"); b.setAttribute("aria-busy", "true");  // while it runs, it says which step and how long
    b.title = "Working. Press to watch.";
    const done = [], ended = [];
    const tick = h("span", {});  // one clock for the whole run, moved to each step's label
    const stop = spinnerClock(tick, { say: "Preparing", owner: b, usual: ids.length > 2 ? "prepare" : null });
    for (const id of ids) {
      ctl.busy = { ids, step: id, since: Date.now() };
      const panel = ctl.panels[id], name = steps.find(([sid]) => sid === id)?.[1] || "Resume score";
      delete failed()[id];
      b.replaceChildren(icon("refresh", 14), `Preparing: ${PREP_WORDS[id]}… `, tick);
      ctl.watch?.();
      let state, text, detail;
      try {
        if (panel) [state, text, detail] = await panel.run(opts);
        else if (ended.includes("tailor:err")) [state, text, detail] = ["skip", "Resume score not started", PREP_NO_RESUME];
        else { await api("/api/resume-score", { key: job.key }); [state, text] = ["ok", "Resume score started"]; ctl.scoreStarted = Date.now(); }
      } catch (e) { [state, text, detail] = ["err", `${name} failed`, e.message]; }
      ctl.ran[id] = { state, text, detail };
      if (state === "err" || state === "skip") failed()[id] = detail || text;
      else {
        delete failed()[id];
        // a resume that builds now: the score held back for want of one is no longer a failure
        if (id === "tailor" && failed().score === PREP_NO_RESUME) { delete failed().score; delete ctl.ran.score; }
        if (panel) rememberUsual(`prep-${id}`, Math.round((Date.now() - ctl.busy.since) / 1000));
      }
      ended.push(`${id}:${state}`);
      done.push(text);
    }
    const clean = ended.every(e => e.endsWith(":ok"));
    stop(clean);  // a failed step's time isn't a usual one
    ctl.busy = null;
    PREP_RUNNING.delete(job.key);
    b.classList.remove("spin"); b.removeAttribute("aria-busy");
    ctl.mark();
    status.textContent = `Prepared: ${done.join(", ")}.`;
    toast(`✨ Prepared ${job.company}: ${done.join(", ")}. Review before you apply.`, null, clean ? "win" : "");
    ctl.watch?.();
  };
  b.onclick = () => openPrepare(ctl);
  // Saved results are drawn into the same panels a live run fills; none of this runs a step or reads a letter.
  for (const [, , panel] of steps) panel.restore?.();
  ctl.mark();
  prepared.set(job, box);
  return box;
}

// The Prepare dialog (Review, once the resume is built), headed by its job (jobHead): one row per action (resume, ATS
// check, resume score, cover letter) with what it does, where it stands, how long it takes, what it would replace and
// that step's own result, and "Do what's missing" for all that has no result or an outdated one (never a new letter
// over one you have). Esc, the backdrop and Close shut it; work already started goes on, and the card's button says how
// it ends. `ctl` is prepareButton's: the job's panels, what is running, and run().
function openPrepare(ctl) {
  const { job } = ctl, key = job.key, back = document.activeElement;
  let state = null, error = "", timer = 0, gone = false, scoreWasRunning = false;
  const shade = h("div", { class: "overlay story-shade prep-shade", style: "display:flex",
    onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog prep-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": ctl.word(), tabindex: "-1" });
  const body = h("div", { class: "sd-body" });
  // back from the application's tab: it may be marked applied by now
  const onReturn = () => { if (!document.hidden && state) refresh(); };
  const close = (refocus = true) => {
    gone = true; clearTimeout(timer); ctl.watch = null;
    document.removeEventListener("visibilitychange", onReturn);
    if (ctl.panels.cover.dirty()) PREP_EDITS.set(key, ctl.panels.cover); else PREP_EDITS.delete(key);
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (refocus) (back?.isConnected ? back : document.querySelector(`[data-prep="${CSS.escape(key)}"]`))?.focus();
  };
  const head = jobHead(job, ctl.word(), () => close());
  const keys = e => {
    if (document.querySelector(".ats-shade")) return;  // the dialog opened over this one answers first
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e);
  };
  const tone = h("select", { "aria-label": "Tone of the new letter" });
  const emphasis = h("input", { type: "text", "aria-label": "What the new letter leans on", maxlength: 300,
    placeholder: "Lean on… (optional)" });
  const day = stamp => stamp ? fmtDay(String(stamp).slice(0, 10)) : "";
  // The score's state, the page's own start counted until the background run has said it is running.
  const scoring = () => state.score.running
    || (Date.now() - (ctl.scoreStarted || 0) < 15000 && !state.score.score && !state.score.error);
  const busyOn = id => ctl.busy?.step === id || (id === "score" && !!state && scoring());
  // What has no result, or an outdated one: the steps "Do what's missing" runs.
  const missing = () => {
    const s = state, ids = [], builds = s.can_tailor && !s.resume;
    if (builds) ids.push("tailor");
    if (builds || !s.ats || s.ats.older) ids.push("ats");
    if (!s.cover) ids.push("cover");
    if ((builds || (s.resume && !s.score.score)) && !scoring()) ids.push("score");
    return ids;
  };
  const clock = (id, since) => {
    const tick = h("span", {});
    spinnerClock(tick, { since, say: `Preparing the ${PREP_WORDS[id]}`, key: `prep:${key}:${id}` });
    return h("span", { class: "busy-note" }, h("span", { class: "busy-spin", "aria-hidden": "true" }),
      ctl.busy?.step === id ? "Working…" : "Running in the background…", " ", tick);
  };
  const runButton = (id, label, title, opts) => h("button", { class: "btn primary", type: "button", "data-run": id, title,
    disabled: !!ctl.busy || (id === "score" && scoring()), onclick: () => ctl.run([id], opts?.()) }, label);
  const openButton = (id, label, title, onclick) =>
    h("button", { class: "btn", type: "button", "data-open": id, title, onclick }, label);
  const row = (id, ico, name, what, [tone_, now], notes, controls) => {
    const working = busyOn(id), why = !working && (PREP_FAILED.get(key) || {})[id], panel = ctl.panels[id]?.el;
    // a failure is said once, by the row; a panel with nothing but that same failure stays out
    const result = panel && (!why || panel.querySelector("textarea")) ? panel : null;
    return h("section", { class: "prep-act", "data-act": id, "data-tone": working ? "run" : why ? "bad" : tone_, "aria-label": name },
      h("div", { class: "pa-ico", "aria-hidden": "true" }, icon(ico, 20)),
      h("div", { class: "pa-main" },
        h("h3", {}, name),
        h("p", { class: "pa-what" }, what),
        h("p", { class: "pa-now" }, working ? clock(id, ctl.busy?.step === id ? ctl.busy.since
          : Date.parse(state.score.since || "") || ctl.scoreStarted) : h("span", { class: "pa-pill" }, now)),
        why ? h("p", { class: "pa-why" }, `Failed: ${why}`) : null,
        h("p", { class: "pa-notes muted small" }, notes.filter(Boolean).join(" "), " ", prepTakes(id)),
        h("div", { class: "row pa-controls" }, controls),
        result));
  };
  const rows = () => {
    const s = state, r = s.resume, a = s.ats, c = s.cover, sc = s.score.score, old = s.score.older_score;
    const af = a && a.score != null ? atsFigures(a) : null, held = r && s.resume_review?.auto_draft;
    return [
      row("tailor", "file", "Tailored resume",
        "resume-kit picks and orders your confirmed facts by what this posting asks for, and builds the PDF.",
        held ? ["review", `Built: ${r} · not ready: approve or edit its headline and summary below`]
          : r ? ["ok", `Built: ${r}`] : s.can_tailor ? ["none", "Not built: your general resume is used"] : ["off", "resume-kit isn't set up"],
        [!s.can_tailor ? "Tailoring needs resume-kit: set it up, then give its command in Settings > Applying (the button's tip " +
          "says how)." : r ?`Rebuilding replaces ${r} with a fresh build (the earlier PDF is moved aside, ` +
          "not deleted). Your edits to the version in resume-kit are kept; the ATS check and score then read older."
          : "Replaces nothing."],
        [runButton("tailor", r ? "Rebuild resume" : "Build resume", s.can_tailor ? "Build it with resume-kit" : s.tailor_setup),
          r ? openButton("tailor", "Open PDF", `Open ${r} in a new tab to review it`, () => openStored(key, r)) : null]),
      row("ats", "search", "ATS check",
        "Which of the posting's keywords the resume's text shows, the way an applicant tracking system reads it.",
        !a ? ["none", "Not checked"] : a.score == null ? ["ok", "The posting names no keywords"]
          : [a.older ? "old" : fitClass(a.score) === "lo" ? "low" : "ok",
            `${af.found} of ${af.total} real keywords` + (af.todo ? ` · ${af.todo} to decide on` : "") +
            ` · ${a.older ? "older: the posting or resume changed" : `checked ${day(a.at)}`}`],
        [a ? "A new check replaces this result." : "Replaces nothing.", r ? "" : "With no tailored resume it reads your general one."],
        [runButton("ats", a ? "Check again" : "Check keywords", "Read the resume and check it; nothing is changed"),
          af ? openButton("ats", "Keyword pass", "The missing keywords, and what to do about each: add one your facts show, " +
            "confirm one in your words, or mark it a gap or no requirement", () => openAts(key, a)) : null]),
      row("score", "gauge", "Resume score",
        "A screener's judgement of the built resume against the posting: a score and the must-haves it doesn't see.",
        sc ? ["ok", `Resume ${sc.score}/100 · ${sc.met} of ${sc.total} must-haves${sc.date ? ` · scored ${fmtDay(sc.date)}` : ""}`]
          // with no resume kept here, a score is of a resume-kit version: nothing newer makes it an earlier build
          : old ? r ? ["old", `Resume ${old.score}/100 of an earlier build`]
            : ["ok", `Resume ${old.score}/100${old.date ? ` · scored ${fmtDay(old.date)}` : ""}` +
              `${old.version ? ` · resume-kit version ${old.version}` : ""}`]
          : s.score.error ? ["bad", s.score.error] : ["none", r ? "Not scored" : "Build the resume first"],
        [sc || old ? "A new score replaces the kept one." : "Replaces nothing.", "You can close this: it records itself."],
        [h("button", { class: "btn primary", type: "button", "data-run": "score",
          disabled: !!ctl.busy || (!r && !old) || scoring(), title: r || old ? "Start it in the background" : "Build the resume first",
          onclick: () => ctl.run(["score"]) }, sc || old ? "Score again" : "Score resume"),
          sc || old ? openButton("score", "What it says is missing", "Open the job's details",
            () => { close(false); openDetails(key); }) : null]),
      row("cover", "note", "Cover letter",
        orderText("A draft from the posting, your resume and stories, written by the local model. Nothing is sent.",
          i => `A draft from the posting, your resume and stories, written by the first of your llm.order that answers (${i.label}). ` +
            "No letter is sent."),
        c ? ["ok", `v${c.version} · ${c.tone || "letter"} · ${c.words} words${c.edited ? " · edited by you" : ""}`] : ["none", "No draft"],
        [!c ? "Replaces nothing." : `A new draft is added as a new version and becomes the one shown; v${c.version}` +
          `${c.edited ? ", with your edits," : ""} stays saved as it is.`,
          ctl.panels.cover.dirty() ? "Your unsaved edit in the open letter is kept as a version first." : ""],
        [tone, emphasis, runButton("cover", c ? "Draft a new version" : "Draft letter", "Draft with the tone and emphasis chosen",
          () => ({ tone: tone.value, emphasis: emphasis.value }))])];
  };
  // The next step: the card's own Apply (applyButton: the application form in a new tab, the dialog and what's typed in
  // it left open). The filled, primary button once the package is ready; before that a quiet "Apply anyway" (a card
  // still offers Apply then) beside why. Gone, with the reason, where it can't work. `ready`: it is the next step.
  const applyNext = () => {
    const s = state, now = { ...job, ...s.job };
    const done = APPLIED.includes(now.status) ? "Marked applied: nothing left to open."
      : now.status === "skipped" ? "You skipped this job. Queue it again to apply." : "";
    const b = done ? null : applyButton(now);
    const waits = ctl.busy ? `Still preparing the ${PREP_WORDS[ctl.busy.step]}. Wait for it, or apply with what's saved so far.`
      : s.resume && s.resume_review?.auto_draft ? "The resume isn't ready: its headline and summary weren't written for this " +
        "job. Approve or edit them above. Apply anyway, and the extension won't attach it unless you tell it to."
      : !s.resume && s.can_tailor ? "No tailored resume yet. Build it above first." : "";
    const why = done || (!b ? (closedState(now) === "closed" ? "The posting is closed: there's nothing to apply to."
      : "This job has no link to apply at.") : waits || `Ready: ${s.resume || "your general resume"}. ` +
      "The form opens in a new tab; you review it and submit it there." + (scoring() ? " No need to wait for the score." : ""));
    const ready = !!b && !waits;
    if (b) {
      b.dataset.open = "apply";  // a redraw gives it the focus back
      if (!ready) {
        b.classList.add("later");
        b.querySelector(".label").textContent = "Apply anyway";
        b.setAttribute("aria-label", "Apply anyway (opens the application form in a new tab)");
      }
    }
    return { ready, el: h("div", { class: "prep-next", "data-ready": ready ? "yes" : "no", role: "group", "aria-label": "Next step" },
      h("div", { class: "pn-say" }, h("b", {}, ready ? "Next: apply" : b ? "Not ready to apply yet" : "Apply"),
        h("span", { class: "small" }, why)), b) };
  };
  const draw = () => {
    head.setLabel(ctl.word()); box.setAttribute("aria-label", ctl.word());
    const on = box.contains(document.activeElement) ? document.activeElement : null;
    const typed = on?.closest(".prep-act .tailor") ? [on, on.scrollTop] : null;  // moved to its new row: focus goes with it
    const again = on?.dataset.run ? `[data-run="${on.dataset.run}"]` : on?.dataset.open ? `[data-open="${on.dataset.open}"]` : "";
    if (!state) fill(body, error ? h("p", { class: "error" }, error) : loadingNote("Reading what's prepared…"));
    else {
      const ids = missing(), words = ids.map(id => PREP_WORDS[id]), next = applyNext();
      fill(body,
        h("p", { class: "muted small" }, "Nothing starts until you press a button here, and nothing is sent or submitted."),
        error ? h("p", { class: "error" }, error) : null,
        h("div", { class: "prep-all" },
          h("button", { class: next.ready ? "btn" : "btn primary", type: "button", "data-run": "all", disabled: !!ctl.busy || !ids.length,
            onclick: () => ctl.run(missing(), { tone: tone.value, emphasis: emphasis.value }) },
            icon("sparkle", 15), "Do what's missing"),
          h("span", { class: "small" }, ids.length ? `Runs, in order: ${words.join(", ")}. Only what has no result or an ` +
            "outdated one; a letter you have is left alone." : "Everything is prepared. Redo one with its own button below.")),
        h("div", { class: "prep-acts" }, rows()),
        next.el);
    }
    // a button that went away or can't be pressed now leaves the focus in the dialog
    const target = again && box.querySelector(`${again}:not(:disabled)`);
    if (typed?.[0].isConnected) { typed[0].focus({ preventScroll: true }); typed[0].scrollTop = typed[1]; }
    else if (target) target.focus();
    else if (on && !on.isConnected) box.focus();
  };
  // What is saved, read again: after each step, and every few seconds while a score runs by itself.
  const refresh = async () => {
    clearTimeout(timer);
    try {
      const s = await api("/api/prepare?key=" + encodeURIComponent(key));
      if (gone) return;
      state = s; error = "";
    } catch (e) { if (gone) return; error = e.message; }
    if (state) {
      if (!tone.options.length) {
        for (const t of state.tones) tone.append(h("option", { value: t }, t[0].toUpperCase() + t.slice(1)));
        tone.value = state.cover?.tone && state.tones.includes(state.cover.tone) ? state.cover.tone : "direct";
      }
      // the card behind shows the same
      if (state.cover) job.prepare = { ...job.prepare, cover: state.cover };
      if (state.ats) { job.prepare = { ...job.prepare, ats: state.ats }; showAts(key, state.ats); }
      if (state.score.score) {
        job.resume_score = state.score.score; showResumeScore(key, state.score.score);
        if (scoreWasRunning) announce(`Resume score ${state.score.score.score}`);
        ctl.scoreStarted = 0;
      }
      if (state.score.error) ctl.scoreStarted = 0;
      scoreWasRunning = scoring();
      if (scoreWasRunning) timer = setTimeout(refresh, 3000);
      if (state.score.error && !scoreWasRunning) ctl.ran.score = { state: "err", detail: state.score.error };
      else delete ctl.ran.score;
      if (!ctl.busy) {
        job.resume = state.resume || job.resume;
        const rv = state.resume_review;  // approved or edited elsewhere (the card behind, another tab): the panel follows
        if (state.resume && rv && JSON.stringify(rv.wording) !== JSON.stringify(job.prepare?.resume?.wording)) {
          job.prepare = { ...job.prepare, resume: { ...(job.prepare?.resume || {}), name: state.resume,
            state: rv.auto_draft ? "review" : "ok", auto_draft: !!rv.auto_draft, wording: rv.wording } };
          ctl.panels.tailor.restore();
        }
        const letter = ctl.panels.cover;
        if (state.cover && letter.el.hidden) letter.restore();  // made elsewhere since the card was drawn
        letter.opened();
      }
      ctl.mark();
    }
    draw();
  };
  ctl.watch = () => { draw(); refresh(); };
  box.append(head, body);
  shade.append(box);
  document.addEventListener("keydown", keys, true);
  document.addEventListener("visibilitychange", onReturn);
  document.body.append(shade);
  box.focus();
  draw();
  refresh();
}

// Two letter versions side by side, a row per sentence: changed ones are marked, added and removed ones too.
function coverCompare(c) {
  const cell = (text, tag, side) => h("div", { class: "cc " + (text ? tag : "empty") + " " + side }, text);
  return h("div", { class: "cover-compare" },
    h("div", { class: "small muted" }, `Side by side: v${c.a} and v${c.b}`),
    h("div", { class: "cc-grid" }, h("b", {}, `v${c.a}`), h("b", {}, `v${c.b}`),
      c.rows.map(r => r.left || r.right ? [cell(r.left, r.tag, "l"), cell(r.right, r.tag, "r")] : [h("div"), h("div")])));
}

// "Written by ...", with where it was written (and, with llm.order, what was kept back) on hover.
function writtenBy(r) {
  const el = h("span", { class: "small muted", title: r.local ? "Written on this computer" :
    `Written by ${r.model} from an allowlist of fields` }, "Written by " + r.written_by);
  getChatInfo().then(i => { if (isOrder(i) && !r.local) el.title = `Written by ${r.written_by}, ${ORDER_KEPT}`; });
  return el;
}
// "Draft follow-up" on an application: the email to send a week after applying, or (for a stage with a call
// behind it) a thank-you, written by Claude (or agy) from a few allowed fields of the tracker, or by the local model
// when neither can answer, or with llm.order by its first step that answers (see followup.py). A draft to edit and copy:
// nothing is sent or saved. Returns [button, panel].
function followupButton(a) {
  const out = h("div", { class: "tailor followup", hidden: true });
  const b = h("button", { class: "btn ghost", title: "Draft a follow-up or thank-you email from what's tracked " +
    "(written by Claude, or agy if you turned it on, from the company, title, stage, day applied, a first name and " +
    "safe note lines; pay, employer, visa, health and contact lines stay on this computer; Settings → AI & fit " +
    "scores shows the order; no email is sent)" }, icon("pencil", 13), "Draft follow-up");
  getChatInfo().then(i => {
    if (isOrder(i)) b.title = "Draft a follow-up or thank-you email from what's tracked, with your notes (written by the " +
      `first of your llm.order that answers: ${i.label}; ${ORDER_KEPT}; no email is sent)`;
  });
  const kind = h("select", { "aria-label": "Kind of email" },
    h("option", { value: "followup" }, "Follow-up"), h("option", { value: "thanks" }, "Thank-you"));
  kind.value = ["screening", "interviewing"].includes(a.status) ? "thanks" : "followup";
  const draft = async () => {
    b.disabled = true; kind.disabled = true;
    const stop = buttonBusy(b, "Drafting…", { usual: "followup" });
    out.hidden = false;
    try {
      const r = await api("/api/followup", { key: a.key, thanks: kind.value === "thanks" });
      stop(r.drafted);
      const body = h("textarea", { rows: 8, "aria-label": "Email body" }); body.value = r.body;
      const subject = h("input", { type: "text", "aria-label": "Subject" }); subject.value = r.subject;
      out.dataset.tone = r.drafted && !r.warnings.length ? "ok" : "warn";
      fill(out,
        h("div", { class: "fu-head" }, kind,
          r.to.length ? h("span", { class: "small" }, "To: " + r.to.join(", ")) : null,
          r.written_by ? writtenBy(r) : null),
        r.drafted ? [subject, body,
          h("div", { class: "row" },
            h("button", { class: "btn", onclick: async () => {
              try { await navigator.clipboard.writeText(`Subject: ${subject.value}\n\n${body.value}`); toast("Copied the draft"); }
              catch { body.select(); }
            } }, "Copy"),
            h("button", { class: "btn ghost", onclick: draft }, "Redraft"),
            h("span", { class: "small muted" }, "A draft: read it and send it yourself."))] : null,
        r.warnings.length ? h("div", { class: "problems" }, r.warnings.join("\n")) : null,
        // nobody to write to: no letter, but the way to find someone is one click away
        r.no_contact ? whoToContact(a) : null);
    } catch (e) {
      fill(out, h("div", { class: "fu-head" }, kind), h("div", { class: "problems" }, e.message));
      out.dataset.tone = "warn";
    }
    stop();
    fill(b, icon("pencil", 13), "Draft follow-up");
    b.disabled = false; kind.disabled = false;
  };
  kind.onchange = draft;
  b.onclick = draft;
  return [b, out];
}

// The calls on a Today job (its card, its table row): Queue, Apply, Snooze and Skip, each with Undo.
function todayDecisions(job) {
  return [
    actButton("queue", {
      onclick: () => mark(job, "queued", null, `📌 Queued: ${job.title}. ${pick(QUEUED)}`, job.status) }),
    applyButton(job, () => mark(job, "queued", null, `📌 Queued and opened: ${job.title}. Submit it there.`,
      job.status)),
    snoozeButton(job, (status, label) => mark(job, status, null, label, job.status)),
    actButton("skip", {
      onclick: () => mark(job, "skipped", null, `Skipped: ${job.title}. ${pick(SKIPPED)}`, job.status) }),
  ];
}
// A job on Today: its card, or with the list shown as a table its row (every redraw of one goes through here).
function todayCard(job, canScore, i) {
  if (jobsView() === "table") return todayRow(job);
  if (appliedAlready(job)) return jobCard(job, [detailsButton(job)], i);
  return jobCard(job, [...todayDecisions(job), detailsButton(job), scoreButton(job, canScore)], i);
}

// -- Quick triage: Today's jobs one at a time, large, decided from the keyboard. Q queues, S skips, U takes the last
// call back (or Put back on a decided card), the arrows step without deciding, D opens the details and O the posting.
// What decides a quick call is on the one card: title and company where every card has them, pay, the place and its
// office days, the fit and its gaps, who you know there and the must-haves a form could screen on (the job's `must`
// from /api/job: hardreqs.py reads them from the posting with patterns, never a model). It takes the jobs Today shows,
// in its order and under its filters (todayOrder). Queue and Skip are the cards' own marks (/api/mark), each with
// Undo; nothing is applied, submitted or sent. Pip cheers along. Closing it draws Today again, without the decided ones.
let todayOrder = null, triageLive = null;  // triageLive: the open triage's redraw, when Today's pay and advice land
let triageHeard = null;  // triageHeard(keys, then): the open triage asks again for jobs a score or a read changed
const TRIAGE_STAMP = { queued: ["bookmark", "Queued"], skipped: ["x", "Skipped"] };
// How the job can be done, as one phrase: ["remote", "onsite"] reads "Remote, on-site or hybrid".
const TRIAGE_WHERE = { remote: ["remote"], onsite: ["on-site", "hybrid"] };
function triageWays(where) {
  const s = listed((where || []).flatMap(w => TRIAGE_WHERE[w] || []), "or");
  return s && s[0].toUpperCase() + s.slice(1);
}
function triageButton() {
  return h("button", { class: "btn tri-open", type: "button", onclick: e => openTriage(e.currentTarget),
    title: "Go through these jobs one at a time, large: Q queues, S skips, U takes the last call back and the arrows " +
      "step. Nothing is applied or sent." }, icon("zap", 13), "Quick triage");
}
// Today's two buttons, side by side at the status row's right end. Until the list is in there is nothing to triage.
function todayActs(ready = true, addJob = null) {
  const triage = triageButton();
  triage.disabled = !ready;
  const add = h("button", { class: "btn add-job", type: "button", disabled: !ready, onclick: addJob,
    title: "Found a job somewhere else? Add it with a link, or the company and the title, and it goes on your queue." },
    icon("plus", 13), "Add a job");
  return h("div", { class: "today-acts" }, add, briefButton(), triage);
}
// What Pip says after a call: [mood, line], from how many are decided (`done`) of `total`. Lines stay short.
function triageSay(event, done, total) {
  const left = total - done, togo = left === 1 ? "1 to go." : `${left} to go.`;
  if (event === "start") return ["ready", total === 1 ? "One to look at. Q or S?" : `${total} to sort. Q queues, S skips!`];
  if (event === "undo") return ["curious", "Taken back. Your call again!"];
  if (event === "error") return ["worried", "That didn't save. See the card."];
  if (event === "end") return left ? ["curious", `${left} still open. ← to go back.`] : ["celebrating", "All sorted. Nicely done!"];
  if (!left) return ["celebrating", "All sorted. Nicely done!"];
  if (left === 1) return ["eager", "Last one. Finish strong!"];
  if (total >= 6 && done === Math.ceil(total / 2)) return ["celebrating", `Halfway there! ${togo}`];
  if (done % 10 === 0) return ["celebrating", `${done} sorted. You're flying!`];
  return event === "queued" ? ["cheering", `${pick(QUEUED)} ${togo}`] : ["ready", `${pick(SKIPPED)} ${togo}`];
}
function openTriage(opener) {
  const jobs = (todayOrder || todayJobs).filter(j => !["queued", "skipped", ...APPLIED].includes(j.status)
    && !appliedAlready(j));  // nothing to decide about those
  if (!jobs.length) { toast("Nothing to triage: no job on Today matches these filters."); return; }
  // done: each decided job's status; log: the calls in order, for Undo ({job, to, from, prev}); info: /api/job's answer
  const st = { at: 0, dir: 1, done: new Map(), log: [], info: new Map(), busy: false, error: "", marked: false };
  const live = job => todayJobs.find(j => j.key === job.key) || job;  // with its pay and advice, once they have come
  const shade = h("div", { class: "overlay tri-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog tri-dialog", role: "dialog", "aria-modal": "true", "aria-label": "Quick triage", tabindex: "-1" });
  const count = h("span", { class: "tri-count" }), fillBar = h("i"), tally = h("div", { class: "tri-tally" });
  const stage = h("div", { class: "tri-stage" }), line = h("div", { class: "tri-line" });
  const acts = h("div", { class: "tri-acts" }), actsFor = new Map();  // key -> { node, state }: see actionsFor
  const pip = pipButton("ready", 128, PIP_HEAD_BOX), say = h("div", { class: "tri-say", role: "status" }, line);
  const kbd = k => h("kbd", { class: "tri-kbd" }, k);
  const keyed = (b, k) => { b.append(kbd(k)); b.setAttribute("aria-keyshortcuts", k); return b; };
  const back = keyed(h("button", { class: "btn tri-step", type: "button", onclick: () => step(-1), title: "The one before" },
    icon("chevron", 14), "Back"), "←");
  const next = keyed(h("button", { class: "btn tri-step next", type: "button", onclick: () => step(1), title: "The next one, deciding nothing" },
    "Next", icon("chevron", 14)), "→");
  const skip = keyed(actButton("skip", { onclick: () => decide("skipped"), title: "Skip it: it leaves Today (Undo brings it back)" }), "S");
  const queue = keyed(actButton("queue", { onclick: () => decide("queued"), title: "Queue it to apply later: nothing is applied or sent" }), "Q");
  const undoBtn = keyed(h("button", { class: "btn tri-undo", type: "button", onclick: () => undo(), title: "Take the last call back" },
    icon("refresh", 13), "Undo"), "U");
  const details = keyed(actButton("details", { onclick: () => openDetails(jobs[st.at].key) }), "D");
  const posting = keyed(h("a", { class: "btn tri-posting", target: "_blank", rel: "noopener noreferrer",
    title: "Read the posting on its own site, in a new tab (nothing is applied)" }, icon("external", 13), "Posting"), "O");
  const legend = h("div", { class: "tri-keys", "aria-label": "Keys" }, [["Q", "Queue"], ["S", "Skip"], ["U", "Undo"],
    ["← →", "Step"], ["R", "Read posting"], ["F", "Fit score"], ["D", "Details"], ["O", "Posting"], ["Esc", "Close"]]
    .map(([k, w]) => h("div", { "data-k": k.toLowerCase() }, kbd(k), h("span", {}, w))));
  const legendKey = k => legend.querySelector(`[data-k="${k}"]`);  // R and F show only while they do something
  box.append(
    h("div", { class: "tri-head" }, h("h2", {}, icon("zap", 18), "Quick triage"), count,
      h("div", { class: "tri-bar", "aria-hidden": "true" }, fillBar), tally, closeButton(close)),
    h("div", { class: "tri-body" }, h("div", { class: "tri-main" }, stage, acts),
      h("aside", { class: "tri-side" }, h("div", { class: "tri-pip" }, say, pip), legend)),
    h("div", { class: "tri-foot" }, back, h("div", { class: "tri-calls" }, skip, queue), h("div", { class: "tri-more" }, undoBtn, details, posting), next));
  shade.append(box);
  document.body.append(shade);
  box.focus();

  const talk = ([mood, words]) => {
    if (pip.firstElementChild.dataset.anchor !== mood) { pip.firstElementChild.replaceWith(pipArt(mood, 128, PIP_HEAD_BOX)); pipDress(pip); }
    line.textContent = words;
    bump(say);
  };
  // The must-haves and the rest /api/job knows, for the job in view and the next one (read ahead, so a step is at once).
  const learn = job => {
    if (!job || st.info.has(job.key)) return;
    st.info.set(job.key, null);
    api("/api/job?key=" + encodeURIComponent(job.key))
      .then(j => st.info.set(job.key, { must: j.must || [], text: j.has_text }), e => st.info.set(job.key, { error: e.message }))
      .then(() => { if (jobs[st.at]?.key === job.key && shade.isConnected) draw(false); });
  };
  const tile = (kind, ic, label, ...kids) => h("section", { class: `tri-tile t-${kind}` },
    h("h4", {}, icon(ic, 14), label), h("div", { class: "tri-val" }, hasKids(kids) ? kids : none()));
  const pill = r => h("span", { class: `ats-pill ${ATS_HARD[r.status]?.[1] || "warn"}` }, ATS_HARD[r.status]?.[0] || r.status);
  const mustRow = r => h("div", { class: "tri-must", title: `You: ${r.you}` }, pill(r),
    h("span", {}, h("b", {}, r.what), " ", r.asks, h("span", { class: "muted" }, ` · you: ${r.you}`)));
  const musts = (info, where, job) => {
    if (info === undefined || info === null) return h("div", { class: "skel late-skel why", "aria-hidden": "true" });
    if (info.error) return h("div", { class: "error small" }, `Couldn't read them: ${info.error}`);
    const rows = info.must.filter(r => (r.what === "Location") === where);
    if (rows.length || where) return rows.map(mustRow);
    const unread = info.text === false || job.unscored?.code === "no_text";
    return h("span", { class: "muted" }, unread ? "Not known yet: no posting text" : "The posting lists none");
  };
  const fitTile = job => {
    if (!job.fit) return scoringNow(job) ? noFitBox(job) : h("span", { class: "muted" }, job.unscored?.text || "No fit score yet");
    const s = Math.round(job.fit.score);
    return [h("div", { class: "tri-fitword" }, h("b", {}, `${s}/100`), ` ${fitWord(s)}`,
      job.fit.must_haves_total ? h("span", { class: "muted" }, ` · must-haves ${job.fit.must_haves_met}/${job.fit.must_haves_total}`) : null),
      RESCORING.has(job.key) ? busyNote("Scoring again…", { key: "rescore:" + job.key, usual: "score" }) : null,
      gapsLine(job.fit, true, job.key)];
  };
  // Read posting (with its paste and bot-check follow-ups) and Score, the card's own (scoreButton): one block a job,
  // kept in the dialog while it is open, so a read or a score under way keeps its spinner and its form while you step to
  // other jobs. A block is made again when its job's state changes, never while it is at work.
  const stateOf = j => [j.unscored?.code, j.fit?.score, j.fit?.stale, j.closed_state, todayCanScore].join("|");
  const drawnAgain = job => {  // the card's code read or scored it: its block and what /api/job said are old
    actsFor.get(job.key)?.node.remove(); actsFor.delete(job.key); st.info.delete(job.key); st.marked = true;
    if (shade.isConnected) draw(false);
  };
  const actionsFor = job => {
    const kept = actsFor.get(job.key);
    if (kept && (kept.state === stateOf(job) || POSTING_HELD.has(job.key) || kept.node.querySelector(".busy-spin"))) return kept.node;
    kept?.node.remove();
    const made = scoreButton(job, todayCanScore, undefined, drawnAgain);  // [what it offers..., the note the tile says]
    const again = job.fit && !job.fit.stale && todayCanScore ? actButton("score", { class: "small secondary",
      title: "Score again with a model you pick", onclick: () => openRescore(job.key) }, "Score again") : null;
    const node = h("div", { class: "tri-act" }, Array.isArray(made) ? made.slice(0, -1) : null, again);
    actsFor.set(job.key, { node, state: stateOf(job) });
    acts.append(node);
    return node;
  };
  const card = job => {
    const done = st.done.get(job.key), info = st.info.get(job.key), sep = () => h("span", { class: "sep" }, "·");
    const meta = [h("b", { class: "co" }, job.company), placeItem(job.locations),
      age(job.age_days) ? h("span", { class: "posted" }, age(job.age_days, job.posted_approx).replace(/^posted /, "")) : undated(job)].filter(Boolean);
    const tags = [job.status === "new" ? h("span", { class: "badge new" }, "new") : null, closedBadge(job),
      dupeBadge(job.duplicate_of), staffingBadge(job), returnshipBadge(job)].filter(Boolean);
    const ways = triageWays(job.where);
    const [ic, word] = TRIAGE_STAMP[done] || [];
    return h("article", { class: `tri-card fit-${job.fit ? fitClass(job.fit.score) : "none"}`, "data-key": job.key, "data-done": done || null },
      h("div", { class: "tri-id" }, monogram(job.company),
        h("div", { class: "tri-names" }, h("h3", { class: "tri-title" }, jobTitleLink(job, "title")),
          h("div", { class: "meta" }, meta.flatMap((m, n) => n ? [sep(), m] : [m]), tags)),
        job.fit ? h("div", { class: "tri-ring" }, h("div", { class: `ring ${fitClass(Math.round(job.fit.score))}`, style: `--p:${Math.round(job.fit.score)}` },
          h("span", { role: "img", "aria-label": `Fit ${Math.round(job.fit.score)} out of 100` }, Math.round(job.fit.score))))
          : h("div", { class: "tri-ring" }, h("div", { class: "ring", style: "--p:0" }, h("span", { "aria-label": "No fit score yet" }, "–")))),
      done ? h("div", { class: `tri-stamp ${done}` }, icon(ic, 15), h("b", {}, word), " in this run",
        h("button", { class: "btn small", type: "button", onclick: () => undo(st.log.findLast(e => e.job.key === job.key)) }, "Put back")) : null,
      st.error && !done ? h("div", { class: "error tri-error", role: "alert" }, st.error) : null,
      h("div", { class: "tri-grid" },
        tile("pay", "dollar", "Pay", job.extraPending && !job.pay ? lateSkel("pay") : paySources(job)),
        tile("where", "pin", "Where", ways ? h("div", { class: "tri-ways" }, ways) : null,
          job.locations.length ? h("div", {}, job.locations.slice(0, 4).join(" · ") + (job.locations.length > 4 ? ` +${job.locations.length - 4} more` : "")) : null,
          musts(info, true, job)),
        tile("fit", "target", "Fit and gaps", fitTile(job)),
        tile("people", "users", "People you know", peopleList(job, { most: 3 })),
        tile("must", "alert", "Must-haves it states", musts(info, false, job))),
      job.extraPending ? null : verdictLine(job), warnsLine(job), dupeNote(job.duplicate_of));
  };
  const finish = () => {
    const n = k => [...st.done.values()].filter(v => v === k).length, left = jobs.length - st.done.size;
    return h("div", { class: "tri-end" }, h("h3", {}, left ? `${left} still to decide` : "All sorted!"),
      h("p", {}, `${n("queued")} queued · ${n("skipped")} skipped` + (left ? ". ← goes back to them." : ". The queued ones wait on the Queue tab.")),
      h("div", { class: "row" }, h("button", { class: "btn primary", type: "button", onclick: () => { close(); go("queue"); } }, icon("bookmark", 14), "Open the Queue"),
        h("button", { class: "btn", type: "button", onclick: close }, "Back to Today")));
  };
  function draw(moved = true) {
    const at = Math.min(st.at, jobs.length), job = jobs[at] ? live(jobs[at]) : null, done = st.done.size;
    count.textContent = job ? `${at + 1} of ${jobs.length}` : `${jobs.length} of ${jobs.length}`;
    fillBar.style.width = `${Math.round(done / jobs.length * 100)}%`;
    const n = k => [...st.done.values()].filter(v => v === k).length;
    fill(tally, h("span", { class: "q", title: "Queued in this run" }, icon("bookmark", 13), n("queued")),
      h("span", { class: "s", title: "Skipped in this run" }, icon("x", 13), n("skipped")));
    const view = job ? card(job) : finish();
    if (moved) view.classList.add(st.dir < 0 ? "from-left" : "from-right");
    fill(stage, view);
    for (const b of [skip, queue, details]) b.disabled = !job || st.busy;
    back.disabled = at === 0; next.disabled = !job; undoBtn.disabled = !st.log.length || st.busy;
    posting.hidden = !job?.url;
    if (job?.url) posting.href = safeUrl(job.url);
    showActs(job);
    if (job) { learn(jobs[at]); learn(jobs[at + 1]); }
  }
  // The block for the job in view is shown and the others are hidden, never taken out
  function showActs(job) {
    const node = job ? actionsFor(job) : null;
    for (const el of acts.children) el.hidden = el !== node;
    acts.hidden = !node || !node.childElementCount;
    if (document.activeElement?.closest(".tri-act[hidden]")) box.focus();
    legendKey("r").hidden = !(job && job.unscored?.code === "no_text" && node.querySelector("button"));
    legendKey("f").hidden = !(job && node.querySelector("button.act-score"));
  }
  function readNow() {
    const job = jobs[st.at] && live(jobs[st.at]);
    if (job?.unscored?.code === "no_text") actionsFor(job).querySelector("button")?.click();
  }
  function scoreNow() {
    if (jobs[st.at]) actionsFor(live(jobs[st.at])).querySelector("button.act-score")?.click();
  }
  // the next job not decided yet, after this one and then from the start; past the end when every one is decided
  const nextOpen = () => {
    for (const i of [...jobs.keys()].slice(st.at + 1).concat([...jobs.keys()].slice(0, st.at + 1)))
      if (!st.done.has(jobs[i].key)) return i;
    return jobs.length;
  };
  function step(by) {
    const to = Math.max(0, Math.min(jobs.length, st.at + by));
    if (to === st.at) return;
    st.dir = by; st.at = to; st.error = "";
    if (to === jobs.length) talk(triageSay("end", st.done.size, jobs.length));
    draw();
  }
  async function decide(to) {
    const job = jobs[st.at];
    if (!job || st.busy) return;
    const prev = st.done.get(job.key);
    if (prev === to) { step(1); return; }
    st.busy = true; st.error = "";
    draw(false);
    let r;
    try { r = await slowGuard(api("/api/mark", { keys: job.keys || [job.key], status: to })); }
    catch (e) { st.busy = false; st.error = `Not saved: ${e.message}`; talk(triageSay("error")); draw(false); return; }
    st.busy = false; st.marked = true;
    const entry = { job, to, from: prev || job.status, prev };
    st.done.set(job.key, to); st.log.push(entry);
    toast(`${to === "queued" ? "📌 Queued" : "Skipped"}: ${job.title}` + (r.warning ? `. ${r.warning}` : ""),
      () => undo(entry), TONES[to], "Undo", 8000);
    const said = triageSay(to, st.done.size, jobs.length);
    talk(said);
    if (st.done.size === jobs.length || said[0] === "celebrating") confetti(pip, { count: st.done.size === jobs.length ? 90 : 40, power: .8 });
    st.dir = 1; st.at = nextOpen();
    draw();
  }
  async function undo(entry = st.log[st.log.length - 1]) {
    if (!entry || !st.log.includes(entry) || st.busy) return;
    st.busy = true;
    try { await slowGuard(api("/api/mark", { keys: entry.job.keys || [entry.job.key], status: entry.from })); }
    catch (e) { st.busy = false; toast(`Not undone: ${e.message}`); draw(false); return; }
    st.busy = false;
    st.log.splice(st.log.indexOf(entry), 1);
    if (entry.prev) st.done.set(entry.job.key, entry.prev); else st.done.delete(entry.job.key);
    document.getElementById("toast").style.display = "none";  // its Undo is spent
    const at = jobs.indexOf(entry.job);
    st.dir = at < st.at ? -1 : 1; st.at = at;
    talk(triageSay("undo"));
    draw();
  }
  const keys = e => {
    if (topDialog() !== shade) return;  // a dialog over it (Details) has the keys
    if (e.key === "Tab") { trapTab(box, e); return; }
    if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); close(); return; }
    if (e.target.closest?.("input, textarea, select, [contenteditable]") || e.altKey) return;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key, mod = e.metaKey || e.ctrlKey;
    if (mod && k !== "z") return;
    const act = mod ? undo : { q: () => decide("queued"), s: () => decide("skipped"), x: () => decide("skipped"), u: undo,
      ArrowRight: () => step(1), ArrowLeft: () => step(-1), j: () => step(1), k: () => step(-1),
      d: () => jobs[st.at] && openDetails(jobs[st.at].key), o: () => jobs[st.at]?.url && posting.click(),
      r: readNow, f: scoreNow, "/": () => {} }[k];
    if (!act) return;
    e.preventDefault(); e.stopPropagation();
    if (!e.repeat || k.startsWith("Arrow")) act();  // a held Q or S makes one call; a held arrow keeps stepping
  };
  document.addEventListener("keydown", keys, true);
  triageLive = () => { if (shade.isConnected && !st.busy) draw(false); };
  // A score or a read the server tells of (the background scorer, the extension): that job is asked for again
  triageHeard = async (wanted, then = {}) => {
    for (const job of jobs.filter(j => wanted.includes(j.key))) {
      try {
        const d = await api(`/api/job?key=${encodeURIComponent(job.key)}`), mine = live(job);
        Object.assign(mine, { fit: d.fit, unscored: d.fit ? null : then.unscored || d.unscored || null });
        Object.assign(mine, (await fetchAdvice([job.key]))[job.key] || {});
        st.info.set(job.key, { must: d.must || [], text: d.has_text });
      } catch { st.info.delete(job.key); }
      if (shade.isConnected) draw(false);
    }
  };
  function close() {
    document.removeEventListener("keydown", keys, true);
    triageLive = triageHeard = null;
    // a "watch their board?" offer left open: its card on Today is free to be drawn again
    for (const [key, a] of actsFor) if (a.node.querySelector(".post-offer:not(:empty) .btn") && !a.node.querySelector(".bot-pass")) POSTING_HELD.delete(key);
    shade.remove();
    if (opener?.isConnected) opener.focus();
    if (st.marked) render();  // Today without the jobs decided here
  }
  talk(triageSay("start", 0, jobs.length));
  draw();
}

