"use strict";
// "Why this rank": a large dialog over the page (Esc, the backdrop and the Close chip shut it; the arrow keys step through
// the ranked jobs; focus goes back to the card's button). ctx: {s, byKey, scale, buttons} from suggestionPanel.
function openRankWhy(ctx, n) {
  const total = ctx.s.ranking.length;
  const shade = h("div", { class: "overlay rank-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog", role: "dialog", "aria-modal": "true", "aria-label": "Why this rank", tabindex: "-1" });
  let at = n;
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    const back = ctx.buttons[at];
    if (back) back.focus();
  };
  const show = i => { at = i; fill(box, rankWhyBody(ctx.s.ranking[i], i, ctx, { go: show, close })); box.scrollTop = 0; box.focus(); };
  const keys = e => {
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      const to = rankStep(at, total, e.key);
      if (to !== at) { e.preventDefault(); show(to); }
    } else if (e.key === "Tab") trapTab(box, e);
  };
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  show(n);
}
function suggestCard(r, n, ctx) {
  const { s, byKey, scale } = ctx, opp = byKey.get(r.key), assumed = r.assumed || [];
  const sub = r.url ? link(r.url, r.title) : h("span", { class: "ttl" }, r.title);
  // no stage on the card: how far along a job is plays no part in its rank (it is in the table, under "Where it stands")
  return h("li", { class: "cmp-card" + (MEDALS[n] ? " m-" + MEDALS[n] : ""), style: `--i:${n}` },
    h("div", { class: "cmp-top" }, rankMedal(n), monogram(r.company), h("div", { class: "cmp-who" }, h("b", { title: r.company }, r.company), sub,
      opp && postedAs(opp), staffingBadge(opp)), scoreRing(r)),
    assumed.length ? h("div", { class: "cmp-meta" }, h("span", { class: "asm-badge" + (r.mostly_assumed ? " heavy" : ""),
      title: "Parts with no real value, scored by the default 50: " + assumed.map(k => SUGGEST_PARTS[k]).join(", ") },
    r.mostly_assumed ? `mostly assumed (${assumed.length})` : `${assumed.length} assumed`)) : null,
    h("p", { class: "cmp-head" }, rankHeadline(r)),
    h("div", { class: "pbars" }, Object.entries(r.parts).map(([k, p]) => partBar(k, p))),
    assumed.length ? h("div", { class: "nudges" }, "Not found, default 50 assumed:", assumed.map(k => nudge(k, r))) : null,
    payGauge(payMarker(r, opp), scale, s.target_low, s.target_high),
    (ctx.buttons[n] = h("button", { class: "why-btn", type: "button", "aria-haspopup": "dialog",
      title: "The full reasoning behind this rank", onclick: () => openRankWhy(ctx, n) }, "Why this rank")));
}
function suggestionPanel(s, opps) {
  if (!s.ranking.length) return null;
  const byKey = new Map(opps.map(o => [o.key, o])), band = s.target_low ? [s.target_low, s.target_high] : null;
  const scale = gaugeScale(s.ranking.map(r => payMarker(r, byKey.get(r.key))).filter(Boolean).map(m => m.figure), band);
  const ctx = { s, byKey, scale, buttons: [] };  // buttons: each card's "Why this rank", for focus to return to
  return h("section", { class: "cmp-suggest" },
    h("div", { class: "cmp-title" }, h("h3", {}, "Suggestion"), h("span", { class: "mono-cap muted" }, "best first")),
    h("div", { class: "cmp-stats" }, suggestStats(s).map(statTile)),
    h("details", { class: "cmp-how" }, h("summary", {}, "How ranks are worked out"),
      h("div", { class: "cmp-weights" }, Object.entries(s.weights).map(([k, v]) => h("span", { class: "wchip" }, SUGGEST_PARTS[k], h("b", {}, Math.round(v * 100) + "%")))),
      h("p", { class: "small" }, "Rules, no model. Pay is measured against " + (s.target ? `your ${s.target} target` : "the best of these (set pay.target in the watchlist for yours)") +
        ". A part with no real value takes a default of 50, flagged on its card until you supply it.")),
    h("ol", { class: "cmp-cards" }, s.ranking.map((r, n) => suggestCard(r, n, ctx))));
}
// Choose what to compare: chips to take out, a box to add a tracked job or any company by name.
function comparePicker(d) {
  const selected = d.opportunities.map(o => ({ kind: o.kind, id: o.kind === "job" ? o.key : o.company, label: o.kind === "job" ? `${o.company}: ${o.title}` : o.company }));
  const change = list => { pickSave(list.map(({ kind, id }) => ({ kind, id }))); render(); };
  const input = h("input", { type: "text", list: "comp-choices", placeholder: "To add a job or company, type its name here, then click Add", "aria-label": "Add to the comparison",
    style: "flex:1 1 34em;min-width:0;max-width:100%" });  // wide enough to show the whole hint; it shrinks on a phone
  const options = h("datalist", { id: "comp-choices" }, d.choices.map(c => h("option", { value: c.label })));
  const chipRow = h("div", { class: "chips cmp-picked" }, selected.map(s => h("span", { class: "chip" }, s.label, " ",
    h("button", { style: "border:0;background:none;cursor:pointer;color:inherit", title: "Take out", "aria-label": "Take " + s.label + " out",
      onclick: () => change(selected.filter(x => x !== s)) }, "×"))));
  const add = () => {
    const text = input.value.trim();
    if (!text) return;  // the button is off while the box is empty; Enter does nothing there
    const hit = d.choices.find(c => c.label.toLowerCase() === text.toLowerCase());
    const item = hit ? { kind: hit.kind, id: hit.id } : { kind: "company", id: text };
    const have = selected.findIndex(s => s.kind === item.kind && s.id.toLowerCase() === item.id.toLowerCase());
    if (have < 0) { change([...selected, item]); return; }
    toast("Already in the comparison");
    const chip = chipRow.children[have];  // the one it matches lights up for a moment
    chip.classList.add("flash");
    chip.scrollIntoView({ block: "nearest" });
    setTimeout(() => chip.classList.remove("flash"), 1600);
  };
  const addBtn = h("button", { class: "btn", onclick: add, disabled: true, title: "Type a job or company first" }, "Add");
  const sync = () => {  // a typed letter or a picked suggestion turns Add on; an empty box turns it off
    const empty = !input.value.trim();
    addBtn.disabled = empty;
    addBtn.title = empty ? "Type a job or company first" : "";
  };
  input.oninput = sync;
  input.onchange = sync;
  input.onkeydown = e => { if (e.key === "Enter") add(); };
  return panel("Compare", chipRow,
    h("div", { style: "display:flex;gap:8px;margin-top:8px;flex-wrap:wrap" }, input, options, addBtn,
      compView.picked ? h("button", { class: "btn ghost", onclick: () => { pickSave(null); render(); } }, "Back to the live ones") : null));
}
async function renderComps() {
  const picked = compView.picked;
  const query = picked ? picked.map(p => `${p.kind === "job" ? "key" : "company"}=${encodeURIComponent(p.id)}`).join("&")
    : "stages=" + (compView.applied ? "screening,interviewing,offer,applied" : "screening,interviewing,offer");
  const ctx = loadCtx();
  const head = compsHead();
  const host = h("div", {}, skelRows(2), skelRows(5));
  const path = "/api/comps?" + query;
  const wait = ctx.wait("Loading the comparison", { kind: "comps", path });  // the loading panel, if it is slow
  const place = ctx.shell(head, wait?.node, host);
  try { await ctx.swr(path, d => { place(); drawComps(d); }); wait?.finish(true); }
  catch (e) {
    wait?.finish(false);
    if (isAbort(e)) throw e;
    if (picked) { pickSave(null); toast("Something picked is gone: back to the live ones"); return renderComps(); }
    place();
    head.pipSay({ phase: "failed" });
    fill(host, partError(e, () => render(), "the comparison"));
  }
}
const compsHead = state => pipHead("comps", pagehead("Comps", "Opportunities and companies side by side. Pay as posted comes from the job; what recruiters told you " +
  "and what you know of a company you add with Pay details and Company health (or `jobwatch comp` and `jobwatch health`)."), state);

// One calm line at the top when two live processes decide more than two weeks apart (comps.decision_gap words it, so the
// text report and the tool say the same). It is worked out from your dates, and says so; it is not part of the ranking.
function timingNote(t) {
  if (!t) return null;
  return h("div", { class: "timing-note", role: "note" }, icon("clock", 18),
    h("div", {}, h("div", { class: "tn-k" }, "Timing", h("span", {}, " · worked out from your dates, not part of the ranking")),
      h("p", {}, t.line)));
}

function drawComps(d) {
  const rows = d.opportunities, editing = rows.find(o => o.key === compView.editing);
  const picked = compView.picked;
  compView.ranks = new Map(d.suggestion.ranking.map((r, n) => [r.key, { n, r }]));
  const include = checkLine(compView.applied, "Include applications still at applied");
  include.box.onchange = () => { compView.applied = include.box.checked; remember("comps.applied", compView.applied ? "1" : ""); render(); };
  compView.odds = new Map();  // each job's likelihood controls (the table's and the phone card's), kept in step
  const colour = () => "--sc:var(--accent)";  // one accent for every column: the stage no longer colours it
  const table = h("div", { class: "table-wrap comp-table" }, h("table", { class: "comps" },
    h("thead", {}, h("tr", { class: "hd" }, h("th", { class: "lbl" }, ""), rows.map(o => h("th", { style: colour(o) }, compHead(o, false)))),
      h("tr", { class: "acts" }, h("th", { class: "lbl" }, ""), rows.map(o => h("th", { style: colour(o) }, compActions(o))))),
    h("tbody", {}, COMP_ROWS.map((r, i) => [opensStand(i) ? h("tr", { class: "sect" }, h("th", { class: "lbl" }, "Where it stands"),
      h("td", { colspan: rows.length }, STAND_NOTE)) : null,
    h("tr", { class: compRowClass(i) }, h("th", { class: "lbl" }, compLabel(r[0])), rows.map(o => h("td", {}, compValue(o, d, r))))]))));
  const cards = h("div", { class: "comp-cards" }, rows.map(o => h("div", { class: "panel", style: colour(o) },
    compHead(o), h("dl", {}, COMP_ROWS.map((r, i) => [opensStand(i) ? h("dt", { class: "sect" }, h("b", {}, "Where it stands"), h("span", {}, STAND_NOTE)) : null,
      h("dt", {}, compLabel(r[0])), h("dd", {}, compValue(o, d, r))])))));
  const company = compView.health && rows.find(o => o.company === compView.health);
  const form = editing ? compForm(editing) : company ? healthForm(company.company, company.health) : null;
  put(compsHead({ rows: rows.length, offers: rows.filter(o => o.status === "offer").length }),
    timingNote(d.timing), suggestionPanel(d.suggestion, rows), comparePicker(d),
    picked ? null : h("div", { style: "margin:10px 0" }, include.el),
    form,
    rows.length ? [table, cards] : emptyState("Nothing to compare yet: add a job or a company above."));
  if (form && compView.reveal) form.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "center" });
  compView.reveal = false;
  stickCompHead();
}

