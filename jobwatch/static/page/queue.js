"use strict";
// Apply next (applynext.py): the server ranks every queued job and says why; `apply_next` is {rank, not_now, line, reasons,
// flags} on each job. A job that leaves the queue leaves a gap, so the page numbers what is left again, in the same order.
function applyOrder(jobs) {
  const said = jobs.filter(j => j.apply_next);
  const ranked = said.filter(j => j.apply_next.rank != null).sort((a, b) => a.apply_next.rank - b.apply_next.rank);
  const left = said.filter(j => j.apply_next.rank == null);
  return { ranked, left, place: new Map(ranked.map((j, i) => [j.key, i + 1])), any: said.length > 0 };
}
const upFirst = s => s.charAt(0).toUpperCase() + s.slice(1);
const classed = (el, name) => { el.classList.add(name); return el; };
// Why a job is where it is, as one muted line: the reasons, then (in the normal text colour) what to look at first.
// On a card (`card`) the server's card_reasons leave out the posting's age (the meta line right above shows it) and the
// fit number (the score ring shows it). Nothing (null) when that leaves no reason and no flag: no empty line.
function applyWhy(job, card = false) {
  const a = job.apply_next;
  const why = (card && a.card_reasons) || a.reasons || [], flags = a.flags || [];
  if (a.rank == null) return h("span", { class: "an-why" }, a.not_now);
  if (!why.length && !flags.length) return null;
  if (!why.length) return h("span", { class: "an-why" }, h("span", { class: "an-flag" }, reasonNodes(job, flags, true)));
  return h("span", { class: "an-why" }, reasonNodes(job, why, true),
    flags.length ? ["; ", h("span", { class: "an-flag" }, reasonNodes(job, flags))] : null);
}
// The reasons as one line's nodes, joined by "; ". A reason that counts jobs (`keys`) has its leading number as a link to
// them, and one that names an application (`named`) has those words as a link to it; its words are the same plain ones
// the CLI and the JSON say.
function reasonNodes(job, list, capital = false) {
  return list.flatMap((r, i) => {
    const text = capital && !i ? upFirst(r.text) : r.text, m = r.keys?.length && /^(\d+)([\s\S]*)$/.exec(text);
    const at = r.named ? text.indexOf(r.named) : -1;
    if (at >= 0) return [i ? "; " : "", text.slice(0, at), countLink(job, [r.named_key], r.named), text.slice(at + r.named.length)];
    return [i ? "; " : "", m ? [countLink(job, r.keys, m[1]), m[2]] : text];
  });
}
// A count in a card's text ("1" in "1 application already in flight at X") as a link to what it counts: one job opens its
// details dialog (the one the Details button opens), several open the company's page, which lists them. A real link
// (the company page has an address) or button, so Tab reaches it, and its click never reaches the card's own handlers.
function countLink(job, keys, text) {
  const one = keys.length === 1, name = job.company;
  const go = e => { e.preventDefault(); e.stopPropagation(); if (one) openDetails(keys[0]); else openCompany(name); };
  return h(one ? "button" : "a", { class: "inlink", type: one ? "button" : null, href: one ? null : "#company/" + encodeURIComponent(name),
    "aria-label": `Open the application${one ? "" : "s"} at ${name}`, onclick: go }, text);
}
// The card's line: its place in the order (a small neutral number) and why. Nothing for a job the server did not rank,
// or for one with nothing left to say.
function applyNextLine(job) {
  if (!job.apply_next || jobHold(job.note)) return null;  // on hold: the card's bottom line says why it is left out
  const why = applyWhy(job, true);
  if (!why) return null;
  const place = queuePlace.get(job.key);
  return h("div", { class: "an-line", "data-apply-next": job.key },
    place ? h("span", { class: "an-rank", title: `Apply next: number ${place} in the order` }, place)
      : h("span", { class: "an-rank", title: "Not now: left out of the order" }, "–"),
    why);
}
// The line under the Queue's title: what orders the cards, and a button (the same "i" as the tab's, in words) for the rules.
const applyNote = () => h("span", { class: "an-note" }, "Ordered by Apply next. Open ",
  h("button", { type: "button", "aria-label": "Open the Apply next rules", "aria-haspopup": "dialog",
    onclick: () => openTabInfo("queue") }, "(i)"), " for the rules.");

// The Queue draws its head, the steps and placeholders at once. The list (what's queued) and what takes longer to work
// out (pay, advice, what's kept for each job) are two calls made together: the cards appear with the list and their pay,
// advice and chips fill in when the second arrives. The pace line and snoozed jobs fill in on their own.
async function renderQueue() {
  const ctx = loadCtx();
  const listPath = "/api/queue?part=list", extraPath = "/api/queue?part=extra";
  const heroHost = h("div", { style: "display:contents" }, skelHero(1)), sortHost = h("div", { style: "display:contents" });
  const listHost = h("div", { class: "an-list-host" }, skelCards(3)), extraNote = h("div", { class: "an-extra" });
  const paceEl = paceLine(h("div", { class: "pace" }), null);
  const list = h("div", { class: "cards grid-cards top-aligned" }), showing = h("div", { class: "showing" }), pager = h("div", {});
  let rows = null, extra = null;  // the list, and the rest of each card once it has come
  const heldHost = h("div", {});
  // A hold made or lifted here: the list read (and so the one kept for the next visit) and the cards both learn it.
  queueHeld = (key, patch) => {
    for (const j of [...(rows || []), ...queueJobs]) if (j.key === key) Object.assign(j, patch);
    drawQueue();
  };
  // The title's second line: which order the cards are in, and the note that opens its rules (only in the Apply next order,
  // and not for a queue with nothing in it: there is no order to claim).
  const subText = h("span"), noteHost = h("span", { style: "display:contents" });
  const drawHead = (ao) => {
    fill(subText, "Jobs you picked to apply to, " + ({ next: "in the order to apply to them.", worth: "most worth it first." }[queueView.sort] || "oldest first."));
    fill(noteHost, queueView.sort === "next" && (!ao || ao.ranked.length) ? applyNote() : null);
  };
  const head = pipHead("queue", pagehead("Apply queue", [subText, noteHost]));
  // The numbers on the cards, from what is queued now (a job that left leaves a gap).
  const drawNext = () => {
    const ao = applyOrder(queueJobs);
    queuePlace = ao.place;
    if (rows) head.pipSay({ n: queueJobs.length, cleared: rows.length > 0 && !queueJobs.length, extraFailed });
    drawHead(rows ? ao : null);
    for (const el of list.querySelectorAll(".an-line[data-apply-next]")) {
      const n = queuePlace.get(el.dataset.applyNext), rank = el.querySelector(".an-rank");
      if (n && rank) rank.textContent = n;
    }
    return ao;
  };
  queueRefresh = drawNext;
  // The order "Worth it" is the second call's (worth): until it's here the list is placeholders, not a wrong order. (The
  // order "Apply next" is in the list itself.) A second call that can't come leaves the cards in the list's order.
  const needsExtra = () => queueView.sort === "worth" && !extra && !extraFailed;
  drawQueue = () => {
    list.classList.toggle("settled", fadeLate);  // (the cards drawn again for the second call don't rise in again)
    const ao = drawNext();
    if (needsExtra()) {
      fill(showing, h("span", { class: "muted" }, "Working out what each is worth…"));
      fill(list, [...skelCards(Math.min(queueJobs.length, 6)).children]);
      fill(pager, null);
      return;
    }
    const sorted = queueView.sort === "next" && ao.any ? [...ao.ranked, ...ao.left]
      : queueView.sort === "worth" ? [...queueJobs].sort(byWorth) : queueJobs;
    const live = sorted.filter(j => !onHold(j));  // held jobs have their own list, under this one (queue-hold.js)
    const held = sorted.filter(onHold);
    const table = jobsView() === "table";
    // finished packets first (queue-ready.js); the sheet keeps the columns' own order
    const first = table ? { ordered: live, ready: [] } : readyFirst(live), ordered = first.ordered;
    queueReady = first.ready;
    fill(heldHost, onHoldList(held));
    // what Quick apply goes through: the cards as shown, then the held jobs (it asks before applying to one)
    queueOrder = [...(table ? sheetOrder("queue", shownColumns("queue", jobColumns("queue")), ordered) : ordered), ...held];
    list.classList.toggle("sheet-host", table);
    list.classList.toggle("grid-cards", !table);
    if (!ordered.length && queueJobs.length) {
      list.classList.remove("sheet-host");
      fill(showing, null);
      fill(list, h("p", { class: "muted held-all" }, "Every queued job is on hold. Bring one back from the list below."));
      fill(pager, null);
      return;
    }
    if (table) {
      fill(showing, null);
      fill(list, jobSheet("queue", ordered, drawQueue, () => queueJobs));
      fill(pager, null);
      return;
    }
    const pg = paged(ordered, queueView, queueView.sort, drawQueue);
    fill(showing, pg.range ? `Showing ${pg.range}` : null);
    let parted = false;  // in the order, the jobs that are not now come last, under their own heading
    fill(list, pg.items.flatMap((j, i) => {
      const apart = queueView.sort === "next" && j.apply_next && j.apply_next.rank == null && !parted;
      parted = parted || apart;
      return [readyBreak(j, pg.items[i - 1]),
        apart ? h("div", { class: "an-sep" }, h("h3", {}, "Not now"),
          h("p", {}, "Left out of the order, each with its reason.")) : null, queueCard(j, i)];
    }));
    fill(pager, pg.nav);
  };
  queueOrder = null;  // not the last visit's order, until this one has drawn
  const quick = quickApplyButton();
  quick.disabled = true;  // until the list is in
  const batch = batchPrepareButton();  // its modal holds the batch, the overnight run and the picker (prepare-batch.js)
  batch.disabled = true;  // the picker and the review read the list
  const step = (n, title, text) => h("div", { class: "step" }, h("span", { class: "n" }, n), h("div", {}, h("b", {}, title), h("div", {}, text)));
  const wait = ctx.wait("Loading your queue", { kind: "queue", path: listPath });  // the loading panel, if it is slow
  wait?.parts(2);  // the list, then the pay and advice
  const place = ctx.shell(
    head,
    wait?.node,
    classed(layout([
      heroHost, sortHost,
      classed(panel("For each job",
        step(1, "Ask for a referral", "Anyone you know there? A referral gets read first."),
        step(2, "Tailor your resume", "Match it to the posting, from things you've really done."),
        step(3, "Apply on their site", "Answer honestly, then you review and submit!"),
        step(4, "It’s recorded for you", "The jobwatch extension moves it to Applications when you press Submit. " +
          "Applied without it? Open the job and mark it as applied.")), "an-steps"),
      classed(snoozedPanel(), "an-snoozed"),
    ], [h("div", { class: "status-row" }, paceEl, showing, listSwitch(() => drawQueue()), h("div", { class: "today-acts" }, batch, quick)),
      extraNote, listHost]), "an-layout"));
  drawHead(null);  // before the list has come: the order's note shows at once, so the title does not jump
  // (until the second call has landed or failed, a card holds the places of its pay and advice: extraPending, see jobCard)
  const merge = () => rows.map(j => extra ? (extra[j.key] ? { ...j, ...extra[j.key] } : j) : extraFailed ? j : { ...j, extraPending: true });
  const paint = (heads) => {  // the head only when the list itself changed: its tile counts up
    place();
    queueJobs = merge();
    if (heads) {
      const n = queueJobs.length;
      fill(heroHost, hero([[n, n === 1 ? "job queued" : "jobs queued", "lead"]]));
      fill(sortHost, n > 1 ? classed(panel(null, segmented([["next", "Apply next"], ["queued", "Oldest first"], ["worth", "Worth it"]], queueView.sort,
        k => { queueView.sort = k; remember("queue.sort", k); remember("sheet.sort.queue", ""); drawQueue(); })), "an-sort") : null);
      fill(listHost, n ? [list, pager, heldHost] : queueEmpty());
    }
    if (heads) drawQueue(); else drawLate(list, drawQueue);  // (the second call: the cards again, in place)
    quick.disabled = false;
    batch.disabled = false;
    quickLive?.();
    watchPay(queueJobs);
  };
  // The panel goes as soon as the cards are drawn (the list), and the second call fills in their pay and advice behind it;
  // it waits for that call only when the order shown needs it (Worth it).
  let listDone = false, extraDone = false, failed = false;
  const settled = () => { if (listDone && (extraDone || !needsExtra())) { wait?.finish(!failed); ctx.drawn(); } };
  const loadExtra = () => {
    fill(extraNote, null);
    return ctx.swr(extraPath, d => { extra = d; extraFailed = false; if (rows) paint(false); }).then(() => { wait?.part(); extraDone = true; settled(); }, e => {
      failed = true;
      if (isAbort(e)) return;
      extraFailed = true;
      fill(extraNote, partError(e, loadExtra, "each job's pay and advice"));
      if (rows) paint(false);  // (the cards stop holding places for what can't come)
      extraDone = true; settled();
    });
  };
  drawPace();  // the pace line, on its own
  let extraFailed = false;
  await Promise.all([
    ctx.swr(listPath, d => { rows = d; paint(true); }).then(() => { wait?.part(); listDone = true; settled(); }, e => {
      failed = true;
      if (isAbort(e)) throw e;
      wait?.finish(false);
      place();
      head.pipSay({ phase: "failed" });
      fill(listHost, partError(e, () => render(), "the queue"));
    }),
    loadExtra(),
  ]);
  wait?.finish(!failed);  // (a safety: the panel is gone with the last call, whatever came of it)
}

// The jobs set aside until an application at their company ends: which one, the day they come back at the latest,
// and a way to bring one back now. It fills in after the Queue is drawn, and stays out of the way when there are none.
function snoozedPanel() {
  const body = h("div", {}), el = panel("Snoozed", body);
  el.style.display = "none";
  api("/api/snoozed").then(list => {
    el.style.display = list.length ? "" : "none";
    fill(body, list.map(j => h("div", { class: "snoozed-row" },
      h("a", { href: "#", title: `See everything at ${j.company}`,
        onclick: e => { e.preventDefault(); openCompany(j.company); } }, `${j.company}: ${j.title}`),
      h("div", { class: "hint" }, `Waiting on ${j.waiting_on.map(a => a.title).join(", ")}` +
        (j.back_by ? `; back by ${fmtDay(j.back_by)}` : "")),
      originLine(j),
      h("div", {}, actButton("queue", { onclick: async () => {
        const done = pending(null);
        try {
          await slowGuard(api("/api/mark", { keys: [j.key], status: "queued" }));
          render();
        } catch (e) { done(); toast(e.message); }
      } }, "Queue now")))));
  }).catch(() => { /* a side panel, not the page */ });
  return el;
}

// A closed posting on the Queue: Skip, as in the Closed postings strip: one click, an inline question (no browser
// dialog), then Undo for 8 seconds (status, dated note and notice all come back).
function skipClosedButton(job) {
  const box = h("span", { class: "cs-confirm" });
  const ask = () => fill(box, iconOnly(actButton("skip", { title: "The posting is closed: skip this job.",
    onclick: () => fill(box, h("span", { class: "small" }, "Skip this job? You can change the status back."),
      h("button", { class: "btn primary", onclick: go }, "Yes"), h("button", { class: "btn ghost", onclick: ask }, "Cancel")) })));
  const go = async () => {
    const done = pending(document.getElementById("job-" + job.key), box.querySelector(".btn.primary"), "Skipping…");
    try {
      const r = await slowGuard(api("/api/closed/act", { action: "skip", key: job.key }));
      await leave(document.getElementById("job-" + job.key), -1);
      toast(`Skipped: ${job.title}.`, async () => { await api("/api/closed/undo", { undo: r.undo }); render(); }, "onward", "Undo", 8000);
      render();
    } catch (e) { done(); toast(e.message); ask(); }
  };
  ask();
  return box;
}

const queueRemove = job => actButton("remove", { onclick: () => mark(job, "shown", null, `Removed from the queue: ${job.title}`, "queued") });
function queueCard(job, i) {
  if (jobsView() === "table") return queueRow(job);
  const remove = () => queueRemove(job);
  if (appliedAlready(job)) return jobCard(job, [remove(), detailsButton(job)], i);
  const ready = !!job.ready && queueReady.some(j => j.key === job.key);  // a finished packet: Review leads, then Apply
  return jobCard(job, [
    ...preparedFoot([ready ? readyReviewButton(job) : prepareButton(job), applyButton(job)],
    [snoozeButton(job, (status, label) => mark(job, status, null, label, "queued")),  // only some have it: first
      closedState(job) === "closed" ? skipClosedButton(job) : holdButton(job),
      remove(),
      detailsButton(job)]),
    scoreButton(job, job.can_score, j => queueCard({ apply_next: job.apply_next, ready: job.ready, ...j }, 0)),
  ], i, ready ? readyStrip(job) : null);
}

