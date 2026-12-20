"use strict";
// "Suggest times" on an application's interview rounds (slots.py, GET /api/rounds/suggest): free times for the next
// round from your other rounds and, when you set one up, your own calendar's busy times, said in the recruiter's time
// zone. The text goes into your reply; you send it. Also the clash warning shown after a round is set at a time
// something else holds. Nothing here sends, books or accepts anything.
const SUGGEST_ZONES = [["", "My time zone"], ["ET", "Eastern"], ["CT", "Central"], ["MT", "Mountain"], ["PT", "Pacific"]];
const SUGGEST_LENGTHS = [["", "As the round says"], ["30", "30 min"], ["45", "45 min"], ["60", "1 hour"]];
const SUGGEST_CAL = {
  read: "Checked against your other rounds and your calendar.",
  none: "Checked against your other rounds. Add your calendar's private iCal address to also avoid its busy times (see the guide).",
};
function suggestTimesButton(j) {
  return h("button", { class: "btn small rsuggest", type: "button",
    title: "Free times for the next round, from your other rounds and your calendar, ready for your reply",
    onclick: () => openSuggestTimes(j) }, icon("calendar", 13), "Suggest times");
}
function openSuggestTimes(j) {
  const { box, close } = roundShade("Suggest interview times", "suggest-dialog");
  let zone = localStorage.getItem("jw-suggest-zone") || "", length = "";
  const result = h("div", { class: "sg-result", "aria-live": "polite" });
  const load = async () => {
    const tick = h("span", {});
    fill(result, h("p", { class: "busy-note" }, h("span", { class: "busy-spin", "aria-hidden": "true" }), "Finding free times ", tick));
    spinnerClock(tick, { say: "Finding free times", short: true });
    try {
      const q = new URLSearchParams({ key: j.key, zone, length });
      draw(await api("/api/rounds/suggest?" + q));
    } catch (e) { fill(result, h("p", { class: "small error" }, e.message)); }
  };
  const draw = d => {
    const text = h("textarea", { class: "sg-text", rows: 8, "aria-label": "Text for your reply" });
    text.value = d.text;
    const copy = h("button", { class: "btn primary", type: "button", onclick: async () => {
      try { await navigator.clipboard.writeText(text.value); toast("Copied: paste it into your reply"); }
      catch { text.select(); }
    } }, icon("copy", 14), "Copy for my reply");
    const cal = SUGGEST_CAL[d.calendar] || `Checked against your other rounds; your calendar wasn't read: ${d.calendar}.`;
    fill(result,
      d.times.length ? h("ul", { class: "sg-times" }, d.times.map(t => h("li", { class: "sg-time" }, icon("clock", 13), t.said)))
        : h("div", { class: "sg-none" }, icon("calendar", 22), h("p", {}, "No free time in the next week inside your working " +
          "hours. Try another length, or widen calendar.hours in your watchlist.")),
      d.times.length ? [h("label", { class: "sg-label small muted" }, "Your reply (edit it as you like):"), text,
        h("div", { class: "row actions" }, copy, h("span", { class: "small muted" }, "You send it yourself."))] : null,
      h("p", { class: "small muted sg-cal" }, icon("check", 12), " ", cal, ` ${d.busy} busy time${d.busy === 1 ? "" : "s"} avoided.`),
      roundClashRow(d.clashes || []));
  };
  const pick = (opts, now, set) => segmented(opts, now, v => { set(v); load(); });
  fill(box,
    h("div", { class: "d-head" }, icon("calendar", 16), h("h2", {}, "Suggest interview times"), h("span", { style: "flex:1" }),
      closeButton(close, true)),
    h("p", { class: "muted" }, h("b", {}, j.company), ` · ${j.title}`),
    h("div", { class: "sg-pick" },
      field("Recruiter's time zone", pick(SUGGEST_ZONES, zone, v => { zone = v; localStorage.setItem("jw-suggest-zone", v); }),
        "The times are said in their zone, with yours beside them."),
      field("Length", pick(SUGGEST_LENGTHS, length, v => { length = v; }), "")),
    result);
  load();
}
// What a round just set overlaps: another application's round, or a busy time on your calendar.
function roundClashRow(clashes, dismiss = null) {
  if (!clashes?.length) return null;
  return h("div", { class: "rclash", role: "alert" }, icon("alert", 15),
    h("div", {}, h("b", {}, clashes.length === 1 ? "This round clashes" : `${clashes.length} clashes`),
      h("ul", {}, clashes.map(c => h("li", {}, c.said)))),
    dismiss ? h("button", { class: "btn ghost small", type: "button", onclick: dismiss }, "OK") : null);
}
