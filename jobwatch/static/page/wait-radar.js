"use strict";
// -- the loading panel's radar: the centrepiece of a wait. A sweep turns over a dial, rings ping out from it, and a few
// blips light up as the sweep passes them, like jobs being found. All the movement is CSS (page/wait-radar.css); this
// only builds the nodes and tells each blip where it sits and when the sweep reaches it.
const RADAR_TURN_S = 2.4;  // one turn of the sweep (--radar-turn in the sheet says the same)
// [degrees clockwise from the top, distance from the centre as % of the dial's radius, colour: a class of the sheet]
const RADAR_BLIPS = [[38, 66, "a"], [104, 34, "b"], [152, 74, "c"], [221, 52, "a"], [287, 72, "b"], [334, 40, "c"]];

function waitRadar() {
  const blips = RADAR_BLIPS.map(([deg, far, tone]) => {
    const rad = deg * Math.PI / 180, x = 50 + Math.sin(rad) * far / 2, y = 50 - Math.cos(rad) * far / 2;
    // a negative delay: the blip is already in step with the sweep on its first turn
    const delay = (deg / 360 - 1) * RADAR_TURN_S;
    return h("i", { class: `radar-blip ${tone}`, style: `left:${x.toFixed(1)}%;top:${y.toFixed(1)}%;animation-delay:${delay.toFixed(2)}s` });
  });
  return h("div", { class: "wait-radar", "aria-hidden": "true" },
    h("span", { class: "radar-ping" }), h("span", { class: "radar-ping" }), h("span", { class: "radar-ping" }),
    h("div", { class: "radar-dial" }, h("span", { class: "radar-beam" }), blips, h("span", { class: "radar-hub" })));
}
