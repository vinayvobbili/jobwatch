"use strict";
// Quick apply: the Queue's jobs one at a time, large, in the Queue's order (closed ones left out), in Quick triage's
// shell (deck.js). P opens the card's Prepare dialog, then A is the card's own Apply (applyButton: the form in a new
// tab, submitted there by the person) and "Did you submit it?": only Yes marks it applied. S skips it off the queue, N
// and the arrows step without changing anything, U undoes. Nothing is built, scored or sent unless one of those is
// pressed; what is ready for a job comes from /api/prepare, which reads files only.
let queueOrder = null, quickLive = null;  // queueOrder: the Queue's jobs as drawn (queue.js); quickLive: the open run's redraw
function quickApplyButton() {
  return h("button", { class: "btn tri-open qa-open", type: "button", onclick: e => openQuickApply(e.currentTarget),
    title: "Apply to your queued jobs one at a time, large: P prepares, A opens the form, S skips, N steps and U " +
      "undoes. You review and submit each form!" }, icon("zap", 13), "Quick apply");
}
// The jobs a run goes through, and how many queued ones it leaves out as closed.
function quickJobs(queued) {
  const open = queued.filter(j => j.status === "queued" && !appliedAlready(j));
  const jobs = open.filter(j => closedState(j) !== "closed");
  return { jobs, closed: open.length - jobs.length };
}
// What is ready for a job, from /api/prepare's answer: [{id, ic, name, tone: "ok" | "warn" | "none", text, when}]
function quickReadiness(s) {
  const when = id => preparedWhen(id, s);
  const item = (id, ic, name, tone, text) => {
    const w = when(id);
    return { id, ic, name, tone: w.stale ? "warn" : tone, text, when: [w.made, w.stale].filter(Boolean).join(". ") };
  };
  const a = s.ats, f = a && a.score != null ? atsFigures(a) : null, c = s.cover, sc = s.score.score, old = s.score.older_score;
  return [
    item("tailor", "file", "Tailored resume", ...!s.resume ? ["none", "Not built: your general resume"]
      : s.resume_review?.auto_draft ? ["warn", "Built: approve its headline"] : ["ok", "Built"]),
    item("ats", "search", "ATS keywords", ...!a ? ["none", "Not checked"] : !f ? ["ok", "The posting names none"]
      : [fitClass(a.score) === "lo" ? "warn" : "ok", `${f.found} of ${f.total}`]),
    item("cover", "note", "Cover letter", ...!c ? ["none", "None yet"]
      : c.flags ? ["warn", `v${c.version}: ${c.flags} claim${c.flags === 1 ? "" : "s"} to check`] : ["ok", `Drafted, v${c.version}`]),
    item("score", "gauge", "Resume score", ...sc ? ["ok", `${sc.score}/100`] : s.score.running ? ["none", "Score on its way"]
      : old ? ["warn", `${old.score}/100, earlier build`] : ["none", "Not scored"]),
  ];
}
// What Pip says: [mood, line], from how many are dealt with (`done`) of `total`.
function quickSay(event, done, total) {
  const left = total - done, togo = left === 1 ? "1 to go." : `${left} to go.`;
  if (event === "empty") return ["waiting", "Queue a few on Today first."];
  if (event === "start") return ["ready", total === 1 ? "One in the queue. Let's go!" : `${total} queued. One at a time!`];
  if (event === "asked") return ["curious", "Did it go through?"];
  if (event === "undo") return ["curious", "Taken back. Your call again!"];
  if (event === "error") return ["worried", "That didn't save. See the card."];
  if (event === "end" && left) return ["curious", `${left} still queued. ← to go back.`];
  if (!left) return ["celebrating", "Queue cleared. Nicely done!"];
  if (event === "applied") return ["celebrating", `${pick(CHEERS)} ${togo}`];
  return ["ready", `${pick(SKIPPED)} ${togo}`];
}
const QUICK_STAMP = { applied: ["check", "Applied"], skipped: ["x", "Skipped"] };

function openQuickApply(opener) {
  // copies: the Prepare button made here is this run's own, and the card behind keeps its own
  const { jobs: found, closed } = quickJobs(queueOrder || queueJobs);
  const jobs = found.map(j => ({ ...j }));
  // info: /api/prepare's answers; ask: the job whose "Did you submit it?" is up; version: counts our own marks, so an
  // answer asked for before one of them can't undo it
  const st = { ...deckState(), info: new Map(), ask: null, version: 0, touched: false };
  const controls = new Map();  // key -> { prep, apply, state }: the card's own Prepare and Apply, made once a job
  const deck = openDeck({ name: "Quick apply", cls: "qa-dialog", opener, undo: () => undo(),
    legend: [["P", "Prepare"], ["A", "Apply"], ["S", "Skip"], ["Y", "Submitted"], ["N →", "Next"], ["←", "Back"],
      ["U", "Undo"], ["Esc", "Close"]],
    tallies: [{ cls: "q", icon: "check", title: "Applied in this run" }, { cls: "s", icon: "x", title: "Skipped in this run" }],
    keymap: k => ({ a: applyNow, p: prepareNow, s: skipIt, y: confirmApplied, n: () => st.ask ? notYet() : step(1),
      ArrowRight: () => st.ask ? notYet() : step(1), ArrowLeft: () => step(-1), "/": () => {} })[k],
    closed: () => {
      quickLive = preparedHeard = null;
      document.removeEventListener("visibilitychange", onReturn);
      document.removeEventListener("jw-posting-closed", onShut);
      if (st.marked || st.touched) render(); else drawQueue();  // (drawQueue: a running Prepare's button goes back to its card)
    } });
  const current = () => jobs[st.at];
  const back = deckKeyed(h("button", { class: "btn tri-step", type: "button", onclick: () => step(-1), title: "The one before" },
    icon("chevron", 14), "Back"), "←");
  const next = deckKeyed(h("button", { class: "btn tri-step next", type: "button", onclick: () => st.ask ? notYet() : step(1),
    title: "The next one, changing nothing" }, "Next", icon("chevron", 14)), "N");
  const skip = deckKeyed(actButton("skip", { onclick: () => skipIt(), title: "Skip it: it leaves the queue (Undo brings it back)" }), "S");
  const applySlot = h("span", { class: "qa-slot" }), prepSlot = h("span", { class: "qa-slot" });
  const undoBtn = deckKeyed(h("button", { class: "btn tri-undo", type: "button", onclick: () => undo(), title: "Take the last change back" },
    icon("refresh", 13), "Undo"), "U");
  // Prepare then Apply, side by side as on the cards (.tri-calls is also what tints Apply until a resume is ready)
  deck.foot.append(back, h("div", { class: "tri-calls" }, skip, prepSlot, applySlot), h("div", { class: "tri-more" }, undoBtn), next);
  deck.mount();

  // What is ready for a job (and whether it was applied to or closed meanwhile), for the job in view and the next one.
  const learn = (job, again = false) => {
    if (!job || (!again && st.info.has(job.key))) return;
    if (!st.info.has(job.key)) st.info.set(job.key, null);  // asked: a draw meanwhile doesn't ask twice
    const asked = st.version;
    api("/api/prepare?key=" + encodeURIComponent(job.key))
      .then(s => { st.info.set(job.key, s); if (asked === st.version) heard(job, s); },
        e => st.info.set(job.key, { error: e.message }))
      .then(() => { if (deck.open && current()?.key === job.key) draw(false); });
  };
  // A status that changed elsewhere: the extension recorded the Submit, or the Prepare dialog skipped or closed it.
  const heard = (job, s) => {
    job.closed_state = s.job.closed_state; job.closed = s.job.closed;
    if (st.log.some(e => e.job === job)) return;  // our own mark, with its own Undo
    const to = s.job.status === "queued" ? null : APPLIED.includes(s.job.status) ? "applied" : "skipped";
    if (!to) { st.done.delete(job.key); return; }
    if (st.done.get(job.key) === to) return;
    st.done.set(job.key, to); st.marked = true;
    if (st.ask === job.key) st.ask = null;
    if (to === "applied") { toast(`jobwatch has ${job.title} as applied.`, null, "win"); deck.talk(quickSay("applied", st.done.size, jobs.length)); }
  };

  // The card's own Prepare and Apply for a job; Apply is made again if the job's state (closed, a note) changes.
  const controlsFor = job => {
    const state = [closedState(job), job.note, job.apply_url, job.url].join("|");
    let c = controls.get(job.key);
    if (c?.state === state) return c;
    const link = applyButton(job, () => setTimeout(() => asked(job)));  // (after the click has opened the tab)
    const apply = link ? deckKeyed(link, "A") : h("span", { class: "muted small" },
      closedState(job) === "closed" ? "The posting is closed" : "No link to apply at");
    const prep = c?.prep || h("span", { class: "qa-prep" }, prepareButton(job), deckKbd("P"));
    c = { state, apply, prep };
    controls.set(job.key, c);
    return c;
  };
  const asked = job => {
    if (!deck.open || current() !== job || st.done.has(job.key)) return;
    st.ask = job.key;
    deck.talk(quickSay("asked"));
    draw(false);
    deck.acts.querySelector(".qa-not")?.focus();  // never on Yes: a stray Enter must not mark it
  };

  const readiness = job => {
    const s = st.info.get(job.key);
    if (!s) return h("div", { class: "qa-ready" }, h("div", { class: "skel late-skel why", "aria-label": "Reading what's prepared" }));
    if (s.error) return h("div", { class: "qa-ready" }, h("div", { class: "error small" }, `Couldn't read what's prepared: ${s.error}`));
    return h("div", { class: "qa-ready", role: "list", "aria-label": "Ready to apply?" }, quickReadiness(s).map(r =>
      h("div", { class: "qa-chip", role: "listitem", "data-id": r.id, "data-tone": r.tone },
        h("span", { class: "qa-ico", "aria-hidden": "true" }, icon(r.ic, 18)),
        h("div", {}, h("h4", {}, r.name), h("b", {}, r.text), r.when ? h("small", {}, r.when) : null))));
  };
  const tile = (kind, ic, label, ...kids) => h("section", { class: `tri-tile t-${kind}` },
    h("h4", {}, icon(ic, 14), label), h("div", { class: "tri-val" }, hasKids(kids) ? kids : none()));
  const card = job => {
    const done = st.done.get(job.key), sep = () => h("span", { class: "sep" }, "·");
    const meta = [h("b", { class: "co" }, job.company), placeItem(job.locations),
      age(job.age_days) ? h("span", { class: "posted" }, age(job.age_days, job.posted_approx).replace(/^posted /, "")) : undated(job)].filter(Boolean);
    const tags = [closedBadge(job), dupeBadge(job.duplicate_of), knockoutBadge(job), travelBadge(job), staffingBadge(job),
      limitChip(job), returnshipBadge(job)].filter(Boolean);
    const score = job.fit ? Math.round(job.fit.score) : null, ways = triageWays(job.where);
    const [ic, word] = QUICK_STAMP[done] || [], entry = st.log.findLast(e => e.job === job);
    return h("article", { class: `tri-card qa-card fit-${job.fit ? fitClass(job.fit.score) : "none"}`, "data-key": job.key, "data-done": done || null },
      h("div", { class: "tri-id" }, monogram(job.company),
        h("div", { class: "tri-names" }, h("h3", { class: "tri-title" }, jobTitleLink(job, "title")),
          h("div", { class: "meta" }, meta.flatMap((m, n) => n ? [sep(), m] : [m]), tags), applyNextLine(job)),
        h("div", { class: "tri-ring" }, h("div", { class: score == null ? "ring" : `ring ${fitClass(score)}`, style: `--p:${score || 0}` },
          h("span", { role: "img", "aria-label": score == null ? "No fit score yet" : `Fit ${score} out of 100` }, score ?? "–")))),
      done ? h("div", { class: `tri-stamp ${done}` }, icon(ic, 15), h("b", {}, word),
        entry ? h("button", { class: "btn small", type: "button", onclick: () => undo(entry) }, "Put back") : null) : null,
      st.error && !done ? h("div", { class: "error tri-error", role: "alert" }, st.error) : null,
      job.extraPending && !jobHold(job.note) ? null : verdictLine(job),  // a hold shows at once
      readiness(job),
      h("div", { class: "tri-grid" },
        tile("pay", "dollar", "Pay", job.extraPending && !job.pay ? lateSkel("pay") : paySources(job)),
        tile("where", "pin", "Place", ways ? h("div", { class: "tri-ways" }, ways) : null,
          job.locations.length ? h("div", {}, job.locations.slice(0, 4).join(" · ")) : null),
        tile("people", "users", "People you know", peopleList(job, { most: 3 })),
        tile("why", "star", "Why it fits", job.extraPending ? earlyWhy(job) : whyRow(job)),
        tile("fit", "target", "Gaps", gapsLine(job.fit, true, job.key) || (job.fit ? null
          : h("span", { class: "muted" }, job.unscored?.text || "No fit score yet"))),
        job.note ? tile("note", "note", "Your note", noteBlock(job.note, { most: 6, open: job.key })) : null),
      knockoutLine(job), travelLine(job), warnsLine(job), linkNote(job), dupeNote(job.duplicate_of));
  };
  const finish = () => {
    const n = k => [...st.done.values()].filter(v => v === k).length, left = jobs.length - st.done.size;
    const count = (cls, ic, num, word) => h("div", { class: `qa-count ${cls}` }, icon(ic, 18), h("b", {}, num), h("span", {}, word));
    return h("div", { class: "tri-end qa-end" },
      h("h3", {}, !jobs.length ? "Nothing to apply to right now" : left ? `${left} still in the queue` : "That's the whole queue!"),
      h("div", { class: "qa-counts" }, count("a", "check", n("applied"), "applied"), count("s", "x", n("skipped"), "skipped"),
        count("l", "bookmark", left, "left")),
      h("p", {}, !jobs.length ? "Queue jobs on Today and they line up here." : left ? "← goes back to them."
        : "Every one has had its turn."),
      closed ? h("p", { class: "muted small" }, `${closed} closed posting${closed === 1 ? " was" : "s were"} left out: skip ` +
        `${closed === 1 ? "it" : "them"} from the Queue.`) : null,
      h("div", { class: "row" }, h("button", { class: "btn primary", type: "button", onclick: deck.close }, icon("bookmark", 14), "Back to the Queue"),
        h("button", { class: "btn", type: "button", onclick: () => { deck.close(); go("today"); } }, icon("search", 14), "Find jobs on Today")));
  };
  const askPanel = () => h("div", { class: "tri-act qa-ask", role: "group", "aria-label": "Did you submit it?" },
    h("span", { class: "qa-ask-say" }, h("b", {}, "Did you submit it?"),
      h("span", { class: "muted small" }, "The form opened in a new tab. Only Yes marks it applied.")),
    deckKeyed(h("button", { class: "btn primary qa-yes", type: "button", disabled: st.busy, onclick: confirmApplied },
      icon("check", 14), "Yes, mark applied"), "Y"),
    deckKeyed(h("button", { class: "btn qa-not", type: "button", onclick: notYet }, icon("clock", 14), "Not yet"), "N"));

  function draw(moved = true) {
    const job = current(), done = job && st.done.get(job.key);
    const n = k => [...st.done.values()].filter(v => v === k).length;
    deck.progress(st.at, jobs.length, st.done.size, [n("applied"), n("skipped")]);
    deck.show(job ? card(job) : finish(), moved, st.dir);
    const c = job ? controlsFor(job) : null;
    if (applySlot.firstChild !== c?.apply) fill(applySlot, c?.apply);
    if (prepSlot.firstChild !== c?.prep) fill(prepSlot, c?.prep);
    applySlot.hidden = !job || !!done;
    prepSlot.hidden = !job || !!done;
    skip.disabled = !job || !!done || st.busy;
    back.disabled = st.at === 0; next.disabled = !job; undoBtn.disabled = !st.log.length || st.busy;
    const asking = !!job && st.ask === job.key;
    deck.acts.hidden = !asking;
    if (!asking) fill(deck.acts, null);
    else if (!deck.acts.firstChild) fill(deck.acts, askPanel());
    if (!deck.box.contains(document.activeElement) && topDialog() === deck.shade) deck.box.focus();
    if (job) { learn(job); learn(jobs[st.at + 1]); }
  }
  function step(by) {
    const to = Math.max(0, Math.min(jobs.length, st.at + by));
    if (to === st.at || st.busy) return;
    st.dir = by; st.at = to; st.error = ""; st.ask = null;
    fill(deck.acts, null);
    if (to === jobs.length) deck.talk(quickSay("end", st.done.size, jobs.length));
    draw();
  }
  const onJob = () => { const job = current(); return job && !st.done.has(job.key) ? job : null; };
  function applyNow() {
    if (onJob()) applySlot.querySelector("a.act-apply")?.click();
  }
  function prepareNow() {
    if (!onJob()) return;
    st.touched = true;
    prepSlot.querySelector("button")?.click();
  }
  function notYet() {
    st.ask = null;
    fill(deck.acts, null);
    step(1);
  }
  // The one way this view records an application: Yes (or Y) to "Did you submit it?" for the job in view.
  function confirmApplied() {
    const job = onJob();
    if (job && st.ask === job.key) decide(job, "applied");
  }
  function skipIt() {
    const job = onJob();
    if (job) decide(job, "skipped");
  }
  async function decide(job, to) {
    if (st.busy) return;
    st.version++;
    const made = await deckMark(st, job, to, () => draw(false));
    fill(deck.acts, null);
    if (!made) { deck.talk(quickSay("error")); draw(false); return; }
    st.ask = null;
    toast(`${to === "applied" ? "🎉 Applied" : "Skipped"}: ${job.title}`, () => undo(made.entry), TONES[to], "Undo", 8000);
    deck.talk(quickSay(to, st.done.size, jobs.length));
    if (to === "applied") confetti(deck.pip, { count: st.done.size === jobs.length ? 90 : 40, power: .8 });
    refreshQueueCount();
    if (!deck.open) { render(); return; }
    st.dir = 1; st.at = deckNext(st, jobs);
    draw();
  }
  async function undo(entry = st.log[st.log.length - 1]) {
    st.version++;
    if (!await deckUnmark(st, entry, () => draw(false))) return;
    refreshQueueCount();
    if (!deck.open) { render(); return; }  // the toast's Undo, after closing
    st.dir = jobs.indexOf(entry.job) < st.at ? -1 : 1; st.at = jobs.indexOf(entry.job); st.ask = null;
    fill(deck.acts, null);
    deck.talk(quickSay("undo"));
    draw();
  }
  const onReturn = () => { if (!document.hidden && current()) learn(current(), true); };  // back from the form's tab
  document.addEventListener("visibilitychange", onReturn);
  // Apply's look found a posting closed (apply-check.js): this run's copy of the job says so too
  const onShut = e => {
    const job = jobs.find(j => j.key === e.detail.key);
    if (!job) return;
    Object.assign(job, { closed_state: "closed", closed: job.closed || new Date().toISOString() });
    st.touched = true;
    draw(false);
  };
  document.addEventListener("jw-posting-closed", onShut);
  preparedHeard = key => { const job = jobs.find(j => j.key === key); if (job && deck.open) learn(job, true); };
  // the Queue's second call (pay, advice) landed, or the list was read again
  quickLive = () => {
    for (const job of jobs.filter(j => j.extraPending)) {
      const now = queueJobs.find(j => j.key === job.key);
      if (now && !now.extraPending) { Object.assign(job, now); delete job.extraPending; }
    }
    if (deck.open && !st.busy) draw(false);
  };
  deck.talk(quickSay(jobs.length ? "start" : "empty", 0, jobs.length));
  draw();
}
