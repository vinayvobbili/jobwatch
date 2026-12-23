"use strict";
// Settings > Prepare > Overnight packets (prepnight.py), `prepare.overnight` in the watchlist: each night at a clock time
// the best queued jobs with no packet get one through the Message Batches API, at half price, ready to review in the
// morning. Off unless turned on here. Also the notes kept for every night, each removable. `save` is prepareCard's.
function overnightFields(save) {
  const o = { on: false, at: "22:00", ready: 5, min_fit: 80, ...(settings.prepare?.overnight || {}) };
  const put = values => save({ overnight: { ...o, ...values } });
  const times = [];
  for (let hr = 18; hr <= 26; hr++) for (const m of ["00", "30"]) times.push(`${String(hr % 24).padStart(2, "0")}:${m}`);
  if (!times.includes(o.at)) times.unshift(o.at);
  const at = h("select", { "aria-label": "Time each night", onchange: e => put({ at: e.target.value }) },
    times.map(t => h("option", { value: t, selected: t === o.at }, t)));
  const num = (k, low, high, label) => h("input", { type: "number", min: low, max: high, value: o[k], "aria-label": label,
    style: "width:6em", onchange: e => {
      const v = Math.round(Number(e.target.value));
      if (v >= low && v <= high) put({ [k]: v }); else e.target.value = o[k];
    } });
  const kept = h("div", {}), price = h("span", {}, "Each job costs what one Prepare does, at half price.");
  api("/api/prepare/many").then(d => {
    const e = d.each, a = e.usd * o.ready;
    fill(price, `Each job costs about ${pmMoney(e.usd)} at half price (` + (e.from_n ? `from your last ${e.from_n} Prepares` :
      "a first guess until a few have run") + `), so ${o.ready} a night is about ${pmMoney(a)}, about ${pmMoney(a * 30)} a month.`);
    const notes = d.notes.filter(n => n.scope === "night");
    fill(kept, notes.length ? h("ul", { class: "pn-notes small" }, notes.map(n => h("li", {},
      h("span", { class: "pn-scope" }, n.keep ? "Every night" : "Tonight"), " ", h("q", {}, n.text),
      h("span", { class: "muted" }, ` (${NOTE_WHAT[n.what]})`),
      h("button", { class: "btn ghost small", type: "button", "aria-label": `Remove the note: ${n.text}`, onclick: async e => {
        e.target.disabled = true;
        try { await api("/api/prepare/note/remove", { id: n.id }); e.target.closest("li").remove(); }
        catch (err) { toast(err.message); e.target.disabled = false; }
      } }, "Remove"))))
      : h("p", { class: "small muted" }, "No notes for tonight. Add one with \"What should change?\" in a job's Prepare."));
  }).catch(() => {});
  return h("div", { class: "overnight-set" },
    h("h4", {}, "Overnight packets"), h("div", { class: "fields one" },
    field("Each night", segmented([["off", "Off"], ["on", "On"]], o.on ? "on" : "off", v => put({ on: v === "on" })),
      "On: at the time below, your best queued jobs with no packet yet get one (the tailored resume, keyword check " +
      "and final check; a cover letter only when a form asks, drafted as you fill it) through Claude's batch service, at half the normal price, ready to review in the " +
      "morning. It needs your Claude API key (AI & fit scores) and spends its credit. ", price, " Your credit's daily and monthly caps still hold; what " +
      "they leave out is listed on the Queue. You review and submit every application. Closed, on-hold, applied and possible " +
      "duplicate jobs are skipped. A night the computer was asleep runs once when jobwatch next starts."),
    o.on ? [
      field("Time", at, "On the hour or half hour."),
      field("Ready to review", num("ready", 1, 50, "Packets kept ready"), "How many unreviewed packets to keep ready. " +
        "Ones already waiting count, so a night only tops the shelf up."),
      field("Lowest fit", num("min_fit", 0, 100, "Lowest fit score"), "Jobs under this fit score are left out.")] : null,
    field("Notes for tonight's batch", kept, "Kept notes shape every night's packets until you remove them.")));
}
