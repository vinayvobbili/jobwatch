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
    else if (d.closed_state) Object.assign(changed, { closed_state: d.closed_state, closed: d.closed });
    if (mine && changed.closed_state && leaveIfShut(Object.assign(mine, changed))) return;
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
    readStanding(true);  // a new score moves where the others stand
    RESCORING.delete(d.key);
    RESCORE_HEARD.get(d.key)?.({ kind: "score", data: d });
    triageHeard?.(keys);
    decidingHeard(keys);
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
  es.addEventListener("office-boards", e => officeBoardsHeard(JSON.parse(e.data)));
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
    decidingHeard([d.key], said);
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
      icon("refresh", 12), c.local_scored === 1 ? "Rescore the job the local model scored"
        : `Rescore the ${c.local_scored} jobs the local model scored`) : null;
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

