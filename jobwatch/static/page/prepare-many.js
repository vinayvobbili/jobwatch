"use strict";
// What "Batch Prepare" (prepare-batch.js; prepmany.py, prepnight.py) shows in its modal: the packets ready to review at
// the top (each job's own Prepare dialog, one after the other), what each job's Prepare is doing (waiting, running with
// its seconds, waiting on the batch, ready, or failed with why and a retry at the normal price), the notes kept for
// tonight and last night's summary. Everything runs on the server: a reload or a restart finds the same states. Nothing
// here marks a job applied or submits anything.
const PM_STATE = { waiting: "Waiting", running: "Running", asking: "At the batch service", ready: "Ready to review",
  failed: "Failed" };
const PM_ACTIVE = ["waiting", "running", "asking"];
const pmMoney = usd => usd < 0.01 ? "under 1¢" : `$${usd.toFixed(2)}`;
const pmTime = iso => {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
};
function pmItemRow(i, data, act) {
  const where = i.state === "running" ? PREP_WORDS[i.step] || i.step : "";
  const chip = h("span", { class: "pm-chip", "data-state": i.state }, PM_STATE[i.state] || i.state);
  let now = null;
  if (i.state === "running" || i.state === "asking") {
    const tick = h("span", {});
    spinnerClock(tick, { since: Date.now() - i.seconds * 1000, say: `Preparing ${i.company}`, key: `pm:${i.key}:${i.state}`, short: true });
    now = h("span", { class: "busy-note small" }, h("span", { class: "busy-spin", "aria-hidden": "true" }),
      i.state === "running" ? `${where} ` : `batch round ${i.rounds}, usually minutes, up to a day `, tick);
  } else if (i.state === "waiting") {
    now = h("span", { class: "small muted" }, i.mode === "batch" ? "Next batch round" : `Starts when one of the ${data.at_once} running ends`);
  }
  const done = (i.done || []).filter(s => s !== "open").map(s => PREP_WORDS[s] || s);
  return h("li", { class: "pm-item", "data-state": i.state },
    h("div", { class: "pm-what" }, h("b", {}, i.company), " ", h("span", {}, i.title),
      h("span", { class: "small muted" }, i.mode === "batch" ? " · half price" : " · now", i.by === "night" ? " · overnight" : "",
        i.usd ? ` · ${pmMoney(i.usd)} so far` : ""), limitChip(i)),
    h("div", { class: "row pm-acts" },
      // a packet whose company's limit is used up (card-limit.js) still opens, but never reads as a go-ahead
      i.state === "ready" && limitFull(i) ? limitReviewButton(i, () => openPrepReview([i.key], 0, batchLoad))
        : i.state === "ready" ? h("button", { class: "btn primary", type: "button", "data-k": `review:${i.key}`,
        onclick: () => openPrepReview([i.key], 0, batchLoad) }, icon("eye", 13), i.reviewed ? "Open again" : "Review") : null,
      i.state === "failed" ? h("button", { class: "btn", type: "button", "data-k": `retry:${i.key}`,
        title: "Run it again now, at the normal price", onclick: act("/api/prepare/many/retry", i.key) },
        icon("refresh", 13), "Retry at normal price") : null,
      i.state === "running" ? null : h("button", { class: "btn", type: "button", "data-k": `dismiss:${i.key}`,
        title: "Take it off this list. What was made stays with the job.", onclick: act("/api/prepare/many/dismiss", i.key) },
        icon("x", 13), "Dismiss")),
    h("div", { class: "pm-now" }, chip, now,
      done.length && i.state !== "failed" ? h("span", { class: "small muted" }, `Done: ${done.join(", ")}`) : null),
    // under the row, the width of it: why it stopped, and the notes that shaped it
    i.state === "failed" ? h("p", { class: "pm-why small" }, i.why || "It stopped.") : null,
    i.state === "ready" ? prepGateLine(i.gate) : null,
    i.notes?.length ? h("p", { class: "small muted" }, "Shaped by: ", i.notes.map((n, k) => [k ? "; " : "", h("q", {}, n.text)])) : null);
}
function pmNight(data) {
  const n = data.night, s = n.summary;
  if (!n.on) {
    return h("p", { class: "small muted" }, "Overnight packets are off. Turn them on in Settings > Prepare to have your " +
      "best queued jobs prepared each night at half price.");
  }
  return h("div", { class: "pm-night small" },
    h("p", {}, `The best ${n.ready} queued jobs at fit ${n.min_fit} or more, each night at ${n.at}` +
      (n.next ? `. Next: ${fmtDay(n.next.slice(0, 10))} ${pmTime(n.next)}.` : ".")),
    s ? h("p", {}, `Last night (${fmtDay(s.at.slice(0, 10))}): ${s.picked.length} picked` +
      (s.redo?.length ? `, ${s.redo.length} redone with your notes` : "") +
      `, ${s.shelf} already on the shelf` + (s.usd != null ? `, about ${pmMoney(s.usd)}` : "") + ".") : null,
    s?.left_n ? h("details", { class: "pm-left" }, h("summary", { "data-k": "left" }, `${s.left_n} left out`),
      h("ul", {}, s.left.map(l => h("li", {}, h("b", {}, l.company), ` ${l.title}: ${l.why}`)),
        s.left_n > s.left.length ? h("li", { class: "muted" }, `and ${s.left_n - s.left.length} more`) : null)) : null);
}
function pmNotes(data) {
  const kept = data.notes.filter(n => n.scope === "night");
  if (!kept.length) return null;
  return h("section", { class: "pm-card pm-notes small" }, h("h3", {}, "📝 Notes for tonight's batch"),
    h("ul", {}, kept.map(n => h("li", {}, h("span", { class: "pn-scope" }, n.keep ? "Every night" : "Tonight"), " ",
      h("q", {}, `${n.text}`), h("span", { class: "muted" }, ` (${NOTE_WHAT[n.what]})`),
      h("button", { class: "btn small", type: "button", "data-k": `note:${n.id}`, "aria-label": `Remove the note: ${n.text}`,
        onclick: async () => {
          try { await api("/api/prepare/note/remove", { id: n.id }); batchLoad(); } catch (e) { toast(e.message); }
        } }, "Remove")))));
}
// The modal's first view: what needs you on the left, how it works and the nightly run beside it.
function prepBatchView(data, { act, pick }) {
  // ready to review first, then failed, then what is still moving
  const rank = s => ["ready", "failed", "running", "asking", "waiting"].indexOf(s);
  const items = [...data.items].sort((a, b) => rank(a.state) - rank(b.state)), review = data.review;
  // ready, not reviewed, but its company's limit is used up: left out of the run of reviews (prepmanyweb.view)
  const waiting = items.filter(i => i.state === "ready" && !i.reviewed && !i.applied && limitFull(i)).length;
  return h("div", { class: "pm-cols" },
    h("div", { class: "pm-col" },
      review.length ? h("button", { class: "pm-ready", type: "button", "data-k": "ready",
        onclick: () => openPrepReview(review, 0, batchLoad) },
        icon("sparkle", 18), h("b", {}, `${review.length} packet${review.length === 1 ? "" : "s"} ready to review`),
        h("span", { class: "small" }, "Opens each one in turn: read the resume and the letter, redo what should change, then apply.")) : null,
      waiting ? h("p", { class: "pm-waiting small muted" }, icon("lock", 13),
        ` ${waiting} more ${waiting === 1 ? "waits" : "wait"} for a company's application limit: see the row for the day it opens.`) : null,
      data.hold?.why ? h("p", { class: "pm-hold small" }, `⏸ The next batch round waits: ${data.hold.why}` +
        (data.hold.until ? `, until ${fmtDay(data.hold.until.slice(0, 10))} ${pmTime(data.hold.until)}.` : ".")) : null,
      items.length ? h("ul", { class: "pm-items" }, items.map(i => pmItemRow(i, data, act)))
        : livelyEmpty("waiting", "Nothing being prepared", "Pick a few queued jobs and come back to packets ready to read.")),
    h("div", { class: "pm-col" },
      h("section", { class: "pm-card pm-start" }, h("h3", {}, "✨ Start a batch"),
        h("p", { class: "small muted" }, "Tick several queued jobs and they are prepared in the background: the resume, " +
          "the keyword check and the final check, as Prepare makes them. A cover letter is drafted only when a form asks for one."),
        h("button", { class: "btn primary", type: "button", "data-k": "pick", onclick: pick },
          icon("sparkle", 14), "Pick jobs to prepare")),
      h("section", { class: "pm-card" }, h("h3", {}, "🌙 Overnight"), pmNight(data)),
      pmNotes(data)));
}

// The morning review: each packet's own Prepare dialog, one after the other, with its place and a way on.
function openPrepReview(keys, at, done) {
  const key = keys[at], job = (queueJobs || []).find(j => j.key === key);
  if (!job) {  // left the Queue since: the next one
    if (at + 1 < keys.length) openPrepReview(keys, at + 1, done); else done?.();
    return;
  }
  const ctl = prepareButton(job).ctl;
  openPrepare(ctl, { at, n: keys.length, key,
    go: async (step, seen) => {
      if (seen) await api("/api/prepare/many/reviewed", { key }).catch(e => toast(e.message));
      const next = at + step;
      if (next >= 0 && next < keys.length) openPrepReview(keys, next, done);
      else { if (seen) toast(`✨ Reviewed ${keys.length === 1 ? "the packet" : `all ${keys.length}`}. Apply from each card when you're ready.`, null, "win"); done?.(); }
    } });
}
// The bar at the top of the dialog in the review: which packet, previous, and "Reviewed, next".
function prepReviewBar(r, close) {
  const go = (step, seen) => () => { close(); r.go(step, seen); };
  return h("div", { class: "pm-review-bar", role: "group", "aria-label": "Morning review" },
    h("b", {}, `Packet ${r.at + 1} of ${r.n}`),
    h("span", { class: "small muted" }, "Read both documents. Not right? Write what should change under it."),
    h("span", { class: "row" },
      r.at > 0 ? h("button", { class: "btn ghost", type: "button", onclick: go(-1, false) }, "Previous") : null,
      h("button", { class: "btn primary", type: "button", onclick: go(1, true) }, r.at + 1 < r.n ? "Reviewed, next" : "Reviewed, done")));
}
