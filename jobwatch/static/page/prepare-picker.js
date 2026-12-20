"use strict";
// "Prepare several…" (prepare-many.js): tick queued jobs, choose now (the normal price, a few at a time) or the batch
// service (half price, back within a day and usually much sooner), see what it should cost and what the credit's caps
// leave, then start. Each job gets what one Prepare makes; nothing is applied to or sent.
function openPrepPicker(done) {
  const back = document.activeElement;
  const jobs = (queueJobs || []).filter(j => !onHold(j) && !appliedAlready(j) && closedState(j) !== "closed");
  const fitOf = j => { const f = (j.fit_info || (typeof j.fit === "object" ? j.fit : null))?.score; return f == null ? null : Math.round(f); };
  const ranked = [...jobs].sort((a, b) => (fitOf(b) ?? -1) - (fitOf(a) ?? -1));
  const picked = new Set();
  let mode = "batch", quoteAsk = 0;
  const shade = h("div", { class: "overlay story-shade pm-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog pm-dialog", role: "dialog", "aria-modal": "true", "aria-label": "Prepare several", tabindex: "-1" });
  const close = () => { shade.remove(); document.removeEventListener("keydown", keys, true); back?.focus?.(); };
  const keys = e => { if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e); };
  const cost = h("p", { class: "pm-cost", role: "status", "aria-live": "polite" });
  const start = h("button", { class: "btn primary", type: "button" });
  const count = h("span", { class: "small muted" });
  const list = h("ul", { class: "pm-pick" });
  const ticks = new Map();
  const drawList = () => fill(list, ranked.map(j => {
    const box_ = h("input", { type: "checkbox", checked: picked.has(j.key), onchange: e => { e.target.checked ? picked.add(j.key) : picked.delete(j.key); changed(); } });
    ticks.set(j.key, box_);
    const f = fitOf(j), made = j.resume || j.prepare?.resume;
    return h("li", {}, h("label", {}, box_,
      h("span", { class: "pm-fit", "data-band": f == null ? "none" : fitClass(f) }, f == null ? "–" : f),
      h("span", { class: "pm-job" }, h("b", {}, j.company), " ", j.title),
      made ? h("span", { class: "small muted" }, "Has a resume: the rest is made, the resume kept") : null));
  }));
  const quote = async () => {
    const ask = ++quoteAsk;
    if (!picked.size) { fill(cost, h("span", { class: "muted" }, "Tick the jobs to prepare.")); return; }
    fill(cost, busyNote("Working out the cost…"));
    try {
      const q = await api("/api/prepare/many/quote", { keys: [...picked], mode });
      if (ask !== quoteAsk) return;
      const short = q.left < q.usd;
      fill(cost, h("b", {}, `About ${pmMoney(q.usd)}`),
        ` for ${picked.size} job${picked.size === 1 ? "" : "s"} (${pmMoney(q.each)} each, ` +
          (q.from_n ? `from your last ${q.from_n} Prepares` : "a first guess until a few have run") + `${q.batch ? ", at half price" : ""}). ` +
          (q.batch ? `About ${q.minutes} minutes, as many jobs as you tick. ` : ""),
        h("span", { class: short ? "error" : "muted" }, q.why ? `The caps stop it: ${q.why}.` : short
          ? `The caps leave ${pmMoney(q.left)} today: the ones that don't fit wait` + (q.lifts ? ` until ${fmtDay(q.lifts.slice(0, 10))}.` : ".")
          : `The caps leave ${pmMoney(q.left)}.`));
    } catch (e) { if (ask === quoteAsk) fill(cost, h("span", { class: "error" }, e.message)); }
  };
  const changed = () => {
    count.textContent = `${picked.size} of ${ranked.length} ticked`;
    start.disabled = !picked.size;
    fill(start, icon("sparkle", 14), mode === "batch" ? `Prepare ${picked.size || ""} at half price` : `Prepare ${picked.size || ""} now`);
    quote();
  };
  const top = n => { picked.clear(); ranked.slice(0, n).forEach(j => picked.add(j.key)); drawList(); changed(); };
  start.onclick = async () => {
    start.disabled = true;
    try {
      const r = await api("/api/prepare/many", { keys: [...picked], mode });
      const skipped = r.skipped?.length ? ` ${r.skipped.length} skipped: ${r.skipped.map(s => s.why).join(", ")}.` : "";
      toast(`✨ Preparing ${r.added.length} in the background.${skipped} You can leave this page.`, null, "win");
      close(); done?.();
    } catch (e) { toast(e.message); start.disabled = false; }
  };
  box.append(h("div", { class: "sd-head pm-dhead" }, h("h2", {}, "Prepare several"), closeButton(close)),
    h("div", { class: "sd-body" },
      h("p", { class: "small muted" }, "Each ticked job gets what Prepare makes: the tailored resume, the keyword check, the " +
        "cover letter, the final check, the score and how each was made. Nothing is applied to or sent."),
      h("div", { class: "pm-mode" }, segmented([["batch", "Overnight · half price"], ["live", "Now · normal price"]], mode,
        v => { mode = v; changed(); }),
      h("p", { class: "small muted" }, "Half price goes through the batch service, one question at a time: usually under an hour, at most a day. " +
        "Now runs three at a time at the normal price.")),
      h("div", { class: "row pm-quick" }, h("button", { class: "btn ghost", type: "button", onclick: () => top(5) }, "Best 5 by fit"),
        h("button", { class: "btn ghost", type: "button", onclick: () => top(10) }, "Best 10"),
        h("button", { class: "btn ghost", type: "button", onclick: () => top(0) }, "None"), count),
      ranked.length ? list : h("p", { class: "muted" }, "Nothing queued to prepare."),
      h("div", { class: "pm-go" }, cost, start)));
  shade.append(box);
  document.body.append(shade);
  document.addEventListener("keydown", keys, true);
  drawList(); changed();
  box.focus();
}
