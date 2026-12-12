"use strict";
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
  // the refresh icon ("Check for new jobs") leads the row; it is one button for the page, moved in here each time Today draws
  const row = h("div", { class: "today-acts" }, fetchBtn, add, briefButton(), triage);
  syncCheckBar();
  return row;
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

