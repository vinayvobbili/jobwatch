"use strict";
// "Where jobs went": the layout and drawing of the flow from ingested jobs to what became of them (insightsjobs.py
// gives the graph). Unlike "Where they went" this is a real Sankey, not a tree: several bands lead to the same outcome.
// Widths are strictly proportional (a link is exactly as wide as its count). The only floor is INS_JOBS.HAIR px for a
// stage that has anyone in it, so it never vanishes; the card says so. It borrows the helpers, the classes (sk-*) and
// the dots of insights-flow.js and the tooltip of insights-tip.js.
const INS_JOBS = { NODE: 14, HAIR: 3, ROOM: 32, ABOVE: 34, GAP: 12, TOP: 12, PAD: 4, RIGHT: 176, ICON: 15 };
// a colour and an icon per stage; the fit bands run from green (a strong fit) to red
const INS_JOBS_KIND = { ingested: "var(--accent)", scored: "var(--accent)", filtered: "var(--ins-other)", passed: "var(--accent-2)",
  "band-80-100": "var(--ins-reached)", "band-65-79": "var(--ins-open)", "band-50-64": "var(--s-interviewing)",
  "band-0-49": "var(--ins-unseen)", unscored: "var(--ins-other)", applied: "var(--ins-reached)", queued: "var(--accent-2)",
  skipped: "var(--ins-other)", closed: "var(--ins-unseen)", open: "var(--ins-open)" };
const INS_JOBS_ICON = { ingested: "inbox", scored: "gauge", filtered: "filter", passed: "check", "band-80-100": "star",
  "band-65-79": "star", "band-50-64": "star", "band-0-49": "star", unscored: "clock", applied: "send", queued: "bookmark",
  skipped: "minus", closed: "x", open: "clock" };
Object.assign(INS_FLOW_KIND, INS_JOBS_KIND);  // insFlowColor (and the dots) read a node's colour by its kind
let insJobsSeq = 0;

// Where everything goes in a box `width` by `height`: nodes get x, y, h; links get sy, ty, w. A node's height is its
// count at the scale, or what its links need (a link on a hairline stays 3 px), and a node with a label above it, or
// beside it, takes the room for it. The scale is the largest that fits every column.
function insJobsLayout(g, width, height) {
  const { NODE, HAIR, ROOM, ABOVE, GAP, TOP, PAD, RIGHT } = INS_JOBS;
  const nodes = g.nodes.map(n => ({ ...n, kind: n.kind === "band" ? n.id : n.kind, from: [], to: [] }));
  const byId = new Map(nodes.map(n => [n.id, n]));
  const links = g.links.filter(l => l.n > 0).map(l => ({ ...l, source: byId.get(l.source), target: byId.get(l.target) }));
  for (const l of links) { l.source.to.push(l); l.target.from.push(l); }
  const cols = Math.max(...nodes.map(n => n.col)) + 1, room = height - TOP - 8;
  const slot = n => n.to.length ? n.h + ABOVE : Math.max(n.h, ROOM);
  const fit = k => {
    for (const l of links) l.w = Math.max(HAIR, l.n * k);
    for (const n of nodes) {
      const through = Math.max(n.from.reduce((s, l) => s + l.w, 0), n.to.reduce((s, l) => s + l.w, 0));
      n.h = Math.max(HAIR, n.n * k, through);  // an empty stage is a dashed hairline
    }
    let worst = 0;
    for (let c = 0; c < cols; c++) {
      const col = nodes.filter(n => n.col === c);
      worst = Math.max(worst, col.reduce((s, n) => s + slot(n), 0) + GAP * (col.length - 1));
    }
    return worst;
  };
  let lo = 0, hi = room / Math.max(1, g.total);
  for (let i = 0; i < 40; i++) { const mid = (lo + hi) / 2; if (fit(mid) <= room) lo = mid; else hi = mid; }
  fit(lo);
  const step = (width - PAD - RIGHT - NODE) / Math.max(1, cols - 1);
  for (let c = 0; c < cols; c++) {
    let y = TOP;
    for (const n of nodes.filter(n => n.col === c)) {
      n.x = PAD + c * step;
      n.y = y + (n.to.length ? ABOVE : (slot(n) - n.h) / 2);
      y += slot(n) + GAP;
    }
  }
  for (const n of nodes) {  // links leave and arrive in the order of the nodes at the other end, so none cross needlessly
    let sy = n.y;
    for (const l of [...n.to].sort((a, b) => a.target.y - b.target.y)) { l.sy = sy; sy += l.w; }
    let ty = n.y;
    for (const l of [...n.from].sort((a, b) => a.source.y - b.source.y)) { l.ty = ty; ty += l.w; }
  }
  return { nodes, links, byId, step };
}

// The diagram in an svg, with the shared tooltip. g: a graph; open(title, node, zoom) opens the jobs behind a click.
function insJobsDraw(g, width, height, tip, open) {
  const { NODE, ICON } = INS_JOBS, id = ++insJobsSeq, total = g.total || 0;
  const L = insJobsLayout(g, width, height), root = L.nodes[0];
  const pct = (a, b) => !b ? "0" : a / b < .01 && a ? "<1" : String(Math.round(100 * a / b));
  const say = n => `${n.label}: ${n.n}` + (n !== root ? ` · ${pct(n.n, total)}% of ${root.label}` : "");
  const svg = insFlowSvg("svg", { class: "ins-flow-svg", viewBox: `0 0 ${width} ${height}`, width, height, role: "group",
    "aria-label": `Where ${total} jobs went` }, insFlowSvg("defs"));
  const defs = svg.firstChild, linkG = insFlowSvg("g", { class: "sk-links" });
  const dotG = insFlowSvg("g", { class: "sk-dots", "aria-hidden": "true" });
  const nodeG = insFlowSvg("g", { class: "sk-nodes" }), textG = insFlowSvg("g", { class: "sk-text", "aria-hidden": "true" });
  let said = "";
  const place = (e, head, who, n) => {
    if (said !== head) { insTipFill(tip, head, who || [], n); said = head; }
    const box = tip.parentElement.getBoundingClientRect();
    insTipPlace(tip, box, e.clientX ?? box.left, e.clientY ?? box.top);
  };
  const parts = new Map(L.nodes.map(n => [n.id, []]));
  // light a node, everything that flows into it and out of it, and the nodes at the far ends; dim the rest
  const focus = (n, only) => {
    svg.classList.add("focus");
    const lit = only ? [only] : [...n.from, ...n.to];
    const hot = new Set(only ? [only.source, only.target] : [n, ...n.from.map(l => l.source), ...n.to.map(l => l.target)]);
    for (const l of lit) for (const el of l.els) el.classList.add("hot");
    for (const x of hot) for (const el of parts.get(x.id)) el.classList.add("hot");
  };
  const calm = () => { tip.hidden = true; svg.classList.remove("focus"); svg.querySelectorAll(".hot").forEach(el => el.classList.remove("hot")); };
  L.links.forEach((l, i) => {
    const c0 = insFlowColor(l.source), c1 = insFlowColor(l.target), x0 = l.source.x + NODE, x1 = l.target.x;
    const d = insFlowRibbon(x0, l.sy, x1, l.ty, l.w), key = `${l.source.id}>${l.target.id}`;
    defs.append(insFlowSvg("linearGradient", { id: `jl${id}-${i}`, gradientUnits: "userSpaceOnUse", x1: x0, x2: x1, y1: 0, y2: 0 },
      insFlowSvg("stop", { offset: 0, style: `stop-color:${c0}` }), insFlowSvg("stop", { offset: 1, style: `stop-color:${c1}` })));
    const head = `${l.source.label} → ${l.target.label}: ${l.n} (${pct(l.n, l.source.n)}% of ${l.source.label})`;
    const el = insFlowSvg("g", { class: "sk-link", style: `--c:${l.target.col};--fc:${c1}` },
      insFlowSvg("path", { class: "sk-ribbon", d, fill: `url(#jl${id}-${i})` }),
      l.w > 6 ? insFlowSvg("path", { class: "sk-sheen", d, fill: "url(#jlsheen)" }) : null);
    l.els = [el];
    el.addEventListener("pointermove", e => { if (!svg.classList.contains("focus")) focus(null, l); place(e, head, l.who, l.n); });
    el.addEventListener("pointerleave", calm);
    el.addEventListener("click", () => open(`${l.source.label} to ${l.target.label}`, key));
    linkG.append(el);
  });
  defs.append(insFlowSvg("linearGradient", { id: "jlsheen", x1: 0, y1: 0, x2: 0, y2: 1 },
    insFlowSvg("stop", { offset: 0, "stop-color": "#fff", "stop-opacity": .38 }), insFlowSvg("stop", { offset: .45, "stop-color": "#fff", "stop-opacity": 0 })));
  for (const n of L.nodes) n.els = [];
  for (const n of L.nodes) {
    const c = insFlowColor(n), head = say(n), none = n.n === 0;
    const el = insFlowSvg("g", { class: "sk-node" + (none ? " zero" : ""), tabindex: 0, role: "button", "aria-label": `${head}. Show them`,
      style: `--fc:${c};--c:${n.col}` },
      insFlowSvg("rect", { x: n.x, y: n.y, width: NODE, height: n.h, rx: Math.min(4, n.h / 2), class: "sk-bar" }),
      n.h > 8 ? insFlowSvg("rect", { x: n.x, y: n.y, width: NODE, height: Math.min(n.h, 40), rx: 4, fill: "url(#jlgloss)", class: "sk-gloss" }) : null,
      insFlowSvg("rect", { x: n.x - 4, y: n.y + n.h / 2 - Math.max(n.h, 24) / 2, width: NODE + 8, height: Math.max(n.h, 24), class: "sk-hit" }));
    el.addEventListener("pointermove", e => { if (!svg.classList.contains("focus")) focus(n); place(e, head, n.who, n.n); });
    el.addEventListener("pointerleave", calm);
    el.addEventListener("focus", () => { focus(n); const r = el.getBoundingClientRect(); place({ clientX: r.right, clientY: r.top }, head, n.who, n.n); });
    el.addEventListener("blur", calm);
    el.addEventListener("click", () => open(n.label, n.id));
    el.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(n.label, n.id); } });
    parts.get(n.id).push(el);
    nodeG.append(el);
    // a stage with branches out of it has its label above it; one where nothing flows on, to its right
    const above = n.to.length > 0, tx = above ? n.x : n.x + NODE + 7, ty = above ? n.y - 24 : n.y + n.h / 2 - 3;
    const mark = icon(INS_JOBS_ICON[n.kind] || "circle", ICON);
    for (const [k, v] of Object.entries({ x: tx, y: ty - 12, class: "sk-ico" })) mark.setAttribute(k, v);
    mark.style.color = c;
    const label = insFlowSvg("g", { class: "sk-label", style: `--c:${n.col}` }, mark,
      insFlowSvg("text", { x: tx + ICON + 5, y: ty, class: "sk-name" }, n.label),
      insFlowSvg("text", { x: tx + ICON + 5, y: ty + 15, class: "sk-n" }, n === root ? `${n.n}` : `${n.n} · ${pct(n.n, total)}%`));
    parts.get(n.id).push(label);
    textG.append(label);
  }
  defs.append(insFlowSvg("linearGradient", { id: "jlgloss", x1: 0, y1: 0, x2: 0, y2: 1 },
    insFlowSvg("stop", { offset: 0, "stop-color": "#fff", "stop-opacity": .6 }), insFlowSvg("stop", { offset: .5, "stop-color": "#fff", "stop-opacity": 0 })));
  svg.append(linkG, dotG, nodeG, textG);
  return { svg, halt: insFlowDots(L, dotG, null, total) };
}
