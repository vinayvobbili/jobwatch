"use strict";
// Insights' "Where they went" card: where the applications went, as a Sankey diagram in hand-written SVG.
// insightsflow.py gives the tree (Applied, then reached a person, rejected unseen, still open; then each step on to an
// offer, with the ones that stopped there as their own branches); this part lays it out and draws it.
// Widths are to scale: a branch is exactly as wide as its count, with only a hairline minimum (INS_FLOW.HAIR px) so one
// with anyone on it never vanishes, and an empty one is a dashed hairline. A thin branch is carried by its label and
// its dots instead: each branch's label gets the room it needs from the spacing between branches, never from its width.
// Small glowing dots travel along each branch, more and quicker on the bigger ones; they stand still under reduced
// motion. Hovering a step or branch lifts it, lights its whole path and dims the rest, and says its count and share;
// clicking opens the applications behind it (openInsRows). Pip sits in the corner: cheering an offer, or hopeful.
const INS_FLOW = { NODE: 14, HAIR: 3, ROOM: 32, GAP: 10, TOP: 50, PAD: 4, RIGHT: 176, DOTS: 96, ICON: 15 };
const INS_FLOW_KIND = { applied: "var(--accent)", unseen: "var(--ins-unseen)", open: "var(--ins-open)", other: "var(--ins-other)",
  rejected: "var(--ins-unseen)", withdrawn: "var(--ins-other)", waiting: "var(--ins-open)" };
// one icon per stage and per way out, the same wherever it shows
const INS_FLOW_ICON = { applied: "send", screen: "users", interview: "chat", final: "award", offer: "gift",
  unseen: "eyeoff", open: "clock", other: "minus", rejected: "x", withdrawn: "minus", waiting: "clock" };
// a way out past the first split, as written on the diagram (its column says where): the full name is in the tooltip
const INS_FLOW_SHORT = { rejected: "Rejected", withdrawn: "Withdrew", waiting: "In progress" };
let insFlowSeq = 0;  // gradient ids, one set per drawing

function insFlowSvg(tag, attrs = {}, ...kids) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v);
  el.append(...kids.flat().filter(Boolean));
  return el;
}

// Where everything goes in a box `width` wide and `height` tall: nodes get x, y, h; links get sy (top at the source),
// ty (top at the target) and w. A branch's slot is its width or the room its label needs, whichever is more, and the
// scale is the largest that fits every column's slots and gaps.
function insFlowLayout(flow, width, height) {
  const { NODE, HAIR, ROOM, GAP, TOP, PAD, RIGHT } = INS_FLOW;
  const nodes = flow.nodes.map(n => ({ ...n, kids: [] })), byId = new Map(nodes.map(n => [n.id, n]));
  for (const n of nodes) if (n.parent) byId.get(n.parent).kids.push(n);
  const cols = Math.max(...nodes.map(n => n.col)) + 1, room = height - TOP - 8;
  const labelled = n => n.kind !== "applied" && n.kind !== "step";  // a branch's label sits beside it, a step's above
  const slot = n => labelled(n) ? Math.max(n.h, ROOM) : n.h;
  const fit = k => {
    const sized = n => { n.h = n.kids.length ? n.kids.reduce((s, c) => s + sized(c), 0) : Math.max(HAIR, n.n * k); return n.h; };
    sized(byId.get("applied"));
    let worst = 0;
    for (let c = 0; c < cols; c++) {
      const col = nodes.filter(n => n.col === c);
      worst = Math.max(worst, col.reduce((s, n) => s + slot(n), 0) + GAP * (col.length - 1));
    }
    return worst;
  };
  let lo = 0, hi = room / Math.max(1, flow.total);
  for (let i = 0; i < 40; i++) { const mid = (lo + hi) / 2; if (fit(mid) <= room) lo = mid; else hi = mid; }
  fit(lo);
  const step = (width - PAD - RIGHT - NODE) / Math.max(1, cols - 1);
  for (let c = 0; c < cols; c++) {
    let y = TOP;
    for (const n of nodes.filter(n => n.col === c)) { n.x = PAD + c * step; n.y = y + (slot(n) - n.h) / 2; y += slot(n) + GAP; }
  }
  const links = [];
  for (const n of nodes) {
    let sy = n.y;
    for (const kid of n.kids) { links.push({ source: n, target: kid, n: kid.n, sy, ty: kid.y, w: kid.h }); sy += kid.h; }
  }
  return { nodes, links, byId, step };
}

// A ribbon from (x0, y0) to (x1, y1), w tall, as one closed path of two cubic curves.
function insFlowRibbon(x0, y0, x1, y1, w) {
  const m = (x0 + x1) / 2;
  return `M${x0},${y0}C${m},${y0} ${m},${y1} ${x1},${y1}L${x1},${y1 + w}C${m},${y1 + w} ${m},${y0 + w} ${x0},${y0 + w}Z`;
}

// The point at t (0 to 1) on a ribbon's middle curve, moved `off` pixels across it.
function insFlowAt(l, t, off) {
  const x0 = l.source.x + INS_FLOW.NODE, x1 = l.target.x, m = (x0 + x1) / 2, u = 1 - t;
  const y0 = l.sy + l.w / 2 + off, y1 = l.ty + l.w / 2 + off;
  return [u * u * u * x0 + 3 * u * u * t * m + 3 * u * t * t * m + t * t * t * x1,
    u * u * u * y0 + 3 * u * u * t * y0 + 3 * u * t * t * y1 + t * t * t * y1];
}

function insFlowColor(n, colors) {
  return n.kind === "step" ? colors[INS_STEPS.indexOf(n.label)] || "var(--accent)" : INS_FLOW_KIND[n.kind] || "var(--accent)";
}
const insFlowIcon = n => INS_FLOW_ICON[n.kind === "step" || n.kind === "applied" ? n.id : n.kind] || "circle";

// The whole card: a header with its icon and a line under it, Pip in the corner, the diagram and the note.
function insFlowPanel(flow, colors, open, rows) {
  const offers = flow.nodes.find(n => n.id === "offer")?.n || 0;
  const pip = h("div", { class: "sk-pip", title: offers ? "An offer! That's the one that counts." :
    "No offer yet: every one still in play is a way there." },
    pipArt(offers ? "cheering" : "hopeful", 64), h("span", {}, offers ? `${insPlural(offers, "offer")}!` : "Keep going"));
  return h("div", { class: "panel ins-fpanel" },
    h("div", { class: "sk-head" }, h("i", { class: "sk-badge" }, icon("layers", 17)),
      h("div", {}, h("h4", {}, "Where they went"), h("div", { class: "sk-sub" }, "From applied to offer, and where each one stopped")),
      pip),
    insFlow(flow, colors, open, rows),
    h("p", { class: "ins-note" }, "Widths are to scale; the percent is of the step before. Hover a step or branch for its figures, " +
      "click it to see the applications."));
}

function insFlow(flow, colors, open, rows) {
  const tip = h("div", { class: "ins-flow-tip", role: "tooltip", hidden: true });
  const wrap = h("div", { class: "ins-flow" + (main.classList.contains("quiet") ? " still" : "") }, tip);
  let drawn = "", stop = null;
  // as wide as the card and as tall as the room beside "What this suggests" (within reason): drawn again on a resize
  const redraw = () => {
    const width = Math.round(wrap.clientWidth), height = Math.round(Math.max(320, Math.min(600, wrap.clientHeight)));
    if (!width || `${width}x${height}` === drawn) return;
    drawn = `${width}x${height}`;
    stop?.();
    wrap.querySelector("svg")?.remove();
    const { svg, halt } = insFlowDraw(flow, colors, open, rows, width, height, tip);
    stop = halt;
    wrap.prepend(svg);
  };
  const seen = new ResizeObserver(() => { if (!wrap.isConnected) { seen.disconnect(); stop?.(); } else redraw(); });
  seen.observe(wrap);
  return wrap;
}

function insFlowDraw(flow, colors, open, rows, width, height, tip) {
  const { NODE, ICON } = INS_FLOW, id = ++insFlowSeq, total = flow.total || 0;
  const L = insFlowLayout(flow, width, height);
  const pct = (a, b) => b ? Math.round(100 * a / b) : 0;
  const parentOf = n => n.parent ? L.byId.get(n.parent) : null;
  const say = n => {
    const p = parentOf(n);
    return `${n.label}: ${n.n}` + (p ? ` · ${pct(n.n, p.n)}% of ${p.label}` : "") + (p && p.id !== "applied" ? ` · ${pct(n.n, total)}% of Applied` : "");
  };
  const show = n => open(n.kind === "step" ? `Got to: ${n.label}` : n.label, rows.filter(r => (r.path || []).includes(n.id)));
  const defs = insFlowSvg("defs", {},
    insFlowSvg("linearGradient", { id: `flg${id}`, x1: 0, y1: 0, x2: 0, y2: 1 },
      insFlowSvg("stop", { offset: 0, "stop-color": "#fff", "stop-opacity": .6 }), insFlowSvg("stop", { offset: .5, "stop-color": "#fff", "stop-opacity": 0 })),
    insFlowSvg("linearGradient", { id: `fls${id}`, x1: 0, y1: 0, x2: 0, y2: 1 },
      insFlowSvg("stop", { offset: 0, "stop-color": "#fff", "stop-opacity": .38 }), insFlowSvg("stop", { offset: .45, "stop-color": "#fff", "stop-opacity": 0 })));
  const svg = insFlowSvg("svg", { class: "ins-flow-svg", viewBox: `0 0 ${width} ${height}`, width, height, role: "group",
    "aria-label": `Where your ${total} applications went` }, defs);
  const linkG = insFlowSvg("g", { class: "sk-links" }), dotG = insFlowSvg("g", { class: "sk-dots", "aria-hidden": "true" });
  const nodeG = insFlowSvg("g", { class: "sk-nodes" }), textG = insFlowSvg("g", { class: "sk-text", "aria-hidden": "true" });
  const place = (e, text) => {
    tip.textContent = text;
    tip.hidden = false;
    const box = tip.parentElement.getBoundingClientRect();
    const x = (e.clientX ?? box.left) - box.left, y = (e.clientY ?? box.top) - box.top;
    tip.style.left = `${Math.min(Math.max(8, x + 14), box.width - tip.offsetWidth - 8)}px`;
    tip.style.top = `${Math.max(4, y - tip.offsetHeight - 12)}px`;
  };
  const parts = new Map();  // node id: [its node, its ribbon in, its label]
  // light a node's whole path from Applied, and the branches out of it; dim everything else
  const focus = n => {
    svg.classList.add("focus");
    const lit = [...n.kids];
    for (let at = n; at; at = parentOf(at)) lit.push(at);
    for (const x of lit) for (const el of parts.get(x.id) || []) el?.classList.add("hot");
  };
  const calm = () => { tip.hidden = true; svg.classList.remove("focus"); svg.querySelectorAll(".hot").forEach(el => el.classList.remove("hot")); };
  for (const n of L.nodes) parts.set(n.id, []);
  L.links.forEach((l, i) => {
    const c0 = insFlowColor(l.source, colors), c1 = insFlowColor(l.target, colors);
    const x0 = l.source.x + NODE, x1 = l.target.x, d = insFlowRibbon(x0, l.sy, x1, l.ty, l.w);
    defs.append(insFlowSvg("linearGradient", { id: `fl${id}-${i}`, gradientUnits: "userSpaceOnUse", x1: x0, x2: x1, y1: 0, y2: 0 },
      insFlowSvg("stop", { offset: 0, style: `stop-color:${c0}` }), insFlowSvg("stop", { offset: 1, style: `stop-color:${c1}` })));
    const text = `${l.source.label} → ${l.target.label}: ${l.n} (${pct(l.n, l.source.n)}% of ${l.source.label})`;
    const g = insFlowSvg("g", { class: "sk-link" + (l.n ? "" : " zero"), style: `--c:${l.target.col};--fc:${c1}` },
      insFlowSvg("path", { class: "sk-ribbon", d, fill: `url(#fl${id}-${i})` }, insFlowSvg("title", {}, text)),
      l.w > 6 ? insFlowSvg("path", { class: "sk-sheen", d, fill: `url(#fls${id})` }) : null);
    g.addEventListener("pointermove", e => { if (!svg.classList.contains("focus")) focus(l.target); place(e, text); });
    g.addEventListener("pointerleave", calm);
    g.addEventListener("click", () => show(l.target));
    parts.get(l.target.id).push(g);
    linkG.append(g);
  });
  for (const n of L.nodes) {
    const c = insFlowColor(n, colors), text = say(n);
    const g = insFlowSvg("g", { class: "sk-node" + (n.n ? "" : " zero"), tabindex: 0, role: "button", "aria-label": `${text}. Show them`,
      style: `--fc:${c};--c:${n.col}` },
      insFlowSvg("rect", { x: n.x, y: n.y, width: NODE, height: n.h, rx: Math.min(4, n.h / 2), class: "sk-bar" }),
      n.h > 8 ? insFlowSvg("rect", { x: n.x, y: n.y, width: NODE, height: Math.min(n.h, 40), rx: 4, fill: `url(#flg${id})`, class: "sk-gloss" }) : null,
      // a thin node keeps a hit area its label's height, so it is as easy to point at as a big one
      insFlowSvg("rect", { x: n.x - 4, y: n.y + n.h / 2 - Math.max(n.h, 24) / 2, width: NODE + 8, height: Math.max(n.h, 24), class: "sk-hit" }));
    g.addEventListener("pointermove", e => { if (!svg.classList.contains("focus")) focus(n); place(e, text); });
    g.addEventListener("pointerleave", calm);
    g.addEventListener("focus", () => { focus(n); const r = g.getBoundingClientRect(); place({ clientX: r.right, clientY: r.top }, text); });
    g.addEventListener("blur", calm);
    g.addEventListener("click", () => show(n));
    g.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); show(n); } });
    parts.get(n.id).push(g);
    nodeG.append(g);
    // a step's icon and name sit above it; a branch's to its right, where nothing flows on
    const p = parentOf(n), share = p ? ` · ${pct(n.n, p.n)}%` : "";
    const above = n.kind === "applied" || n.kind === "step";
    const tx = above ? n.x : n.x + NODE + 7, ty = above ? n.y - 24 : n.y + n.h / 2 - 3;
    const mark = icon(insFlowIcon(n), ICON);
    for (const [k, v] of Object.entries({ x: tx, y: ty - 12, class: "sk-ico" })) mark.setAttribute(k, v);
    mark.style.color = c;
    const label = insFlowSvg("g", { class: "sk-label", style: `--c:${n.col}` }, mark,
      insFlowSvg("text", { x: tx + ICON + 5, y: ty, class: "sk-name" },
        INS_FLOW_SHORT[n.kind] || (n.id === "screen" && L.step < 150 ? "Reached" : n.label)),
      insFlowSvg("text", { x: tx + ICON + 5, y: ty + 15, class: "sk-n" }, `${n.n}${share}`));
    parts.get(n.id).push(label);
    textG.append(label);
  }
  svg.append(linkG, dotG, nodeG, textG);
  return { svg, halt: insFlowDots(L, dotG, colors, total) };
}

// The dots: each branch with anyone on it gets dots by its count (a share of INS_FLOW.DOTS, at most three an
// application, one at least), spread along it and across it; the bigger the branch, the quicker its dots. They fade
// in once the diagram has risen in. Returns a function that stops them.
function insFlowDots(L, g, colors, total) {
  const dots = [], each = Math.min(3, INS_FLOW.DOTS / Math.max(1, total));
  for (const l of L.links) {
    if (!l.n) continue;
    const share = l.n / Math.max(1, total), count = Math.max(1, Math.min(28, Math.round(l.n * each)));
    const ms = 7000 - 3200 * Math.sqrt(share), c = insFlowColor(l.target, colors);
    for (let i = 0; i < count; i++) {
      const el = insFlowSvg("circle", { r: l.w < 6 ? 2 : Math.min(2.8, Math.max(1.8, l.w / 6)), class: "sk-dot", style: `fill:${c}` });
      dots.push({ el, l, ms, phase: (i + Math.random() * .6) / count, off: (Math.random() - .5) * Math.max(0, l.w - 6) * .8 });
      g.append(el);
    }
  }
  const start = performance.now();
  const at = (now, fade) => {
    const shown = fade ? Math.min(1, Math.max(0, (now - start - 600) / 600)) : 1;
    for (const d of dots) {
      const t = ((now / d.ms) + d.phase) % 1, [x, y] = insFlowAt(d.l, t, d.off);
      d.el.setAttribute("cx", x.toFixed(1));
      d.el.setAttribute("cy", y.toFixed(1));
      d.el.style.opacity = (shown * Math.min(1, Math.sin(Math.PI * t) * 2.2)).toFixed(2);
    }
  };
  if (REDUCED) { at(0, false); return () => {}; }
  let frame = 0, live = true;
  const tick = now => {
    if (!live || !g.isConnected) return;
    at(now, true);
    frame = requestAnimationFrame(tick);
  };
  frame = requestAnimationFrame(tick);
  return () => { live = false; cancelAnimationFrame(frame); };
}
