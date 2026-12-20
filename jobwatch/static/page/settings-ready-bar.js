"use strict";
// Settings > Prepare > Ready bar (prepgate.py, `prepare.ats_floor`): the share of a posting's real keywords a tailored
// resume shows before its packet counts as ready. Chips for the usual bars, Off for none. `save` is prepareCard's.
const READY_BARS = [["0", "Off"], ["60", "60%"], ["70", "70%"], ["80", "80%"]];
function readyBarField(save) {
  const now = String(settings.prepare?.ats_floor ?? 70);
  const chips = READY_BARS.some(([v]) => v === now) ? READY_BARS : [...READY_BARS, [now, `${now}%`]];
  return h("div", { class: "ready-bar-set" },
    h("h4", {}, "Ready bar"),
    h("div", { class: "fields one" },
      field("Keywords a ready packet shows", segmented(chips, now, v => save({ ats_floor: Number(v) })),
        "A packet counts as ready once its resume shows this share of the posting's real keywords. Under it, Prepare " +
        "adds the keywords you already confirmed, then rebuilds the resume once around the facts that show the rest " +
        "(only while your Claude caps leave room). Still under: the packet says \"Needs work\" with what it misses, " +
        "and the overnight run doesn't count it. It never adds a keyword you haven't confirmed.")));
}
