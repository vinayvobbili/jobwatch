"use strict";
// Insights' Funnel card: centred stages that narrow from Applied to Offer, each a trapezoid from its own width to the
// next one's. Widths are to scale: each step's share of Applied, with only a hairline minimum (INS_FUNNEL_HAIR px) so a
// step with anyone in it never vanishes; an empty step is a thin dashed stub. The name sits left of the shape and the
// count with the percent of the step before right of it, so a thin stage still reads. A stage is a button: it opens
// the applications that got at least that far.
const INS_FUNNEL_HAIR = 3;  // px: the narrowest a step with anyone in it is drawn

function insFunnel(steps, colors, open, rows) {
  const all = steps[0]?.n || 0;
  const half = s => `max(${INS_FUNNEL_HAIR / 2}px, ${all ? 50 * s.n / all : 0}%)`;  // half the width, from the centre
  const stages = steps.map((s, i) => {
    const next = steps[i + 1], top = half(s);
    const bottom = !next ? `calc(${top} * .8)` : next.n ? half(next) : `${INS_FUNNEL_HAIR / 2}px`;
    const tip = `${s.label}: ${s.n}` + (s.of_previous !== null ? ` (${s.of_previous}% of the step before)` : "") +
      (i ? `; ${s.of_applied || 0}% of Applied. Widths are to scale.` : "");
    const shape = s.n
      ? h("span", { class: "ins-fshape", style: `clip-path:polygon(calc(50% - ${top}) 0, calc(50% + ${top}) 0, ` +
          `calc(50% + ${bottom}) 100%, calc(50% - ${bottom}) 100%)` })
      : h("span", { class: "ins-fstub" });
    return h("button", { type: "button", class: "ins-fstage" + (s.n ? "" : " zero"), title: tip, style: `--fc:${colors[i]};--i:${i}`,
        onclick: () => open(i ? `Got to: ${s.label}` : "Applied", rows.filter(r => r.step >= i)) },
      h("span", { class: "ins-fname" }, s.label),
      h("span", { class: "ins-flane" }, shape),
      h("span", { class: "ins-fn" }, String(s.n),
        h("small", {}, !i ? "all applied" : s.of_previous !== null ? `${s.of_previous}% of step before` : "none at the step before")));
  });
  return h("div", { class: "ins-ffunnel" }, stages);
}
