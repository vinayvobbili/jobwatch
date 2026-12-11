"use strict";
// Insights' Funnel card: centred stages that narrow from Applied to Offer, each a trapezoid from its own width to the
// next one's. Widths follow each step's share of Applied on top of a floor of INS_FUNNEL_MIN percent, so a small or
// empty step still reads as a stage, not a sliver, and each step is still narrower than the one before; the note
// under it says the widths are not to scale. The name sits left of the shape and the count with the percent of the
// step before right of it, so neither is ever clipped inside a narrow stage. A stage is a button: it opens the
// applications that got at least that far.
const INS_FUNNEL_MIN = 18;  // percent of the lane an empty step is drawn at

function insFunnel(steps, colors, open, rows) {
  const width = s => INS_FUNNEL_MIN + (100 - INS_FUNNEL_MIN) * (s.of_applied || 0) / 100;
  const floored = steps.some(s => (s.of_applied || 0) < 100);
  const stages = steps.map((s, i) => {
    const top = width(s), next = steps[i + 1], bottom = next ? width(next) : top * 0.8;
    const tip = `${s.label}: ${s.n}` + (s.of_previous !== null ? ` (${s.of_previous}% of the step before)` : "") +
      (i ? `; ${s.of_applied || 0}% of Applied. Widths start from a floor so small steps stay visible: not to scale.` : "");
    const l1 = (100 - top) / 2, l2 = (100 - bottom) / 2;
    return h("button", { type: "button", class: "ins-fstage", title: tip, style: `--fc:${colors[i]};--i:${i}`,
        onclick: () => open(i ? `Got to: ${s.label}` : "Applied", rows.filter(r => r.step >= i)) },
      h("span", { class: "ins-fname" }, s.label),
      h("span", { class: "ins-flane" }, h("span", { class: "ins-fshape",
        style: `clip-path:polygon(${l1}% 0, ${100 - l1}% 0, ${100 - l2}% 100%, ${l2}% 100%)` })),
      h("span", { class: "ins-fn" }, String(s.n),
        s.of_previous !== null ? h("small", {}, `${s.of_previous}% of step before`) : h("small", {}, "all applied")));
  });
  return h("div", { class: "ins-ffunnel" + (floored ? " floored" : "") }, stages,
    floored ? h("p", { class: "ins-note ins-fscale" }, "Widths follow the counts from a floor, so a small step stays " +
      "visible: they are not to scale.") : null);
}
