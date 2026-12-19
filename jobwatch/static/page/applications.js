"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: the Applications and Interviews tabs, and the lists as tables.

// -- applications: everything applied to, how it's going, and what to do next

const STAGE_NAMES = { applied: "Applied", screening: "Screening", interviewing: "Interviewing", offer: "Offer",
  rejected: "Rejected", withdrawn: "Withdrawn", closed: "Closed by company" };
// Kept in step with rounds.ROUNDS (a test checks).
const ROUND_NAMES = { recruiter_screen: "Recruiter screen", coding_assessment: "Coding assignment", hiring_manager: "Hiring manager", technical: "Tech interview",
  system_design: "System design", panel: "Panel / onsite loop", executive: "VP / exec round", hr: "HR round",
  informal: "Informal chat", offer_call: "Offer call" };

function daysAgo(day, today) {
  if (!day) return "";
  const n = Math.round((Date.parse(today) - Date.parse(day)) / 86400000);
  return n <= 0 ? "today" : n === 1 ? "yesterday" : `${n} days ago`;
}

// A follow-up to act on now. The server decides (report.follow_up_due): the day has come and the application isn't
// parked, meaning cold (no reply for quiet.cold days, nobody involved) or quiet for so long that chasing it is pointless.
const freshDue = a => !!a.due;
// An application the server parked (see quiet.parked): it is under Gone quiet, never a follow-up.
const parked = a => !!(a.quiet && (a.quiet.cold || a.quiet.long));

// Three rows of chips over the list, from the server's `layout` (appstatus.py) and each application's `place`: the top
// row (All, Open, Closed, and Your move), the chips under the top picked, and sub-chips under a chip that has them.
// Every application is in exactly one leaf, so each row adds up to its parent: Open + Closed = All. Your move is the one
// highlight across Open (a round to prep, a follow-up due, a reply to send): an application on it is also counted once
// in its chip, so it stands apart from the sums. The bare "applied" status is called "Awaiting reply" wherever the tab
// names a status; the status dropdown keeps the real names.
const TOP_COLORS = { open: "var(--s-interviewing)", closed: "var(--s-rejected)", move: "var(--warn)" };
const CHIP_COLORS = { in_progress: "var(--s-screening)", awaiting: "#14b8a6", offer: "var(--s-offer)", rejected: "var(--s-rejected)",
  withdrawn: "var(--s-withdrawn)", position_closed: "var(--s-closed)" };
const SUB_COLORS = { your_move: "var(--warn)", verdict: "var(--s-screening)", recent: "#14b8a6", quiet: "var(--muted)" };
const MOVE_COLORS = { round: "var(--s-interviewing)", followup: "var(--warn)", reply: "var(--s-screening)" };
const SUB_LABELS = { in_progress: "In progress, whose turn it is", awaiting: "Awaiting reply, by age", rejected: "Rejected, by how far it got" };
// Zero-count chips that stay hidden until they have one: Offer, and each furthest stage under Rejected.
const HIDDEN_AT_ZERO = ["offer"];
// Where an old link (#applied/needs) or a choice kept in this browser goes now (mirrors appstatus.OLD_GROUPS; a test checks).
const OLD_GROUPS = { needs: ["move", "", ""], waiting: ["open", "awaiting", "recent"], quiet: ["open", "awaiting", "quiet"],
  closed: ["closed", "", ""] };
const stageLabel = s => s === "applied" ? "Awaiting reply" : STAGE_NAMES[s] || s;
// A path like "open/awaiting/quiet", "move/followup" or an old "needs" as a view, or null for one that isn't.
function viewOfPath(path) {
  const [a = "", b = "", c = ""] = String(path || "").split("/");
  if (OLD_GROUPS[a] && a !== "closed") { const [top, chip, sub] = OLD_GROUPS[a]; return { top, chip, sub }; }  // "closed" is a top now too
  if (a === "move") return { top: "move", chip: "", sub: b };
  return a === "open" || a === "closed" ? { top: a, chip: b, sub: c } : null;
}
const pathOfView = v => [v.top, v.top === "move" ? v.sub : v.chip, v.top === "move" ? "" : v.sub].filter(Boolean).join("/");

// The filter (a top, a chip and a sub-chip; the pipeline picks a status alone), the search, cards or a table, and the
// table's sort. The place is kept in the URL (#applied/open/awaiting/quiet) and in this browser. open: which folds the
// person opened.
function startView() {
  const m = /^#applied\/([\w/]+)/.exec(location.hash);
  return viewOfPath(m ? m[1] : remembered("apps.place", remembered("apps.group", ""))) || { top: "", chip: "", sub: "" };
}
// view: "" until picked on this tab, which then follows the list setting (jobsView)
const appView = { ...startView(), status: "", q: "", view: remembered("apps.view", ""), sort: "next",
  dir: 1, page: 1, open: {}, order: ["fit", "pay"].includes(remembered("apps.order", "")) ? remembered("apps.order", "") : "" };
// The list's order beside the default one (groups, then the follow-up day): best fit first, or the top of the posted
// pay band first; an application with no score or no posted pay goes last. Each group keeps its place, and the table is
// flat. Picking a table column's head gives the order back to the table's own sort.
const APP_ORDERS = [["", "Current order"], ["fit", "Fit score"], ["pay", "Posted pay"]];
const orderValue = { fit: a => a.fit == null ? -1 : a.fit, pay: a => a.salary_max || -1 };
const byOrder = apps => orderValue[appView.order] ? [...apps].sort((x, y) => orderValue[appView.order](y) - orderValue[appView.order](x)) : apps;
// How far an ended application got: a round kind (the furthest held), "other" (a round of no kind), "unknown" (evidence
// of an interview but no round held) or "none" (nothing recorded). The server's `reached`, see reached.py.
const reachedStage = a => a.reached ? a.reached.stage : "none";
// Whether an application is in what is picked: the status picked on the pipeline, and its place (top, chip, sub-chip;
// under Your move the sub is what is owed: a round, a follow-up or a reply).
function appMatch(a, v) {
  const p = a.place;
  if (v.status && a.status !== v.status) return false;
  if (v.top === "move") return !!p.move && (!v.sub || p.move.kind === v.sub);
  return (!v.top || p.top === v.top) && (!v.chip || p.chip === v.chip) && (!v.sub || p.sub === v.sub);
}

// How many are at each place, in one pass: the numbers on every row and the tiles. Open + Closed = all, the chips under a
// top add up to it, the sub-chips to their chip. move counts Your move on its own, and moves splits it by reason.
function placeCounts(all) {
  const n = { all: all.length, open: 0, closed: 0, move: 0, chips: {}, subs: {}, moves: {} };
  for (const { place: p } of all) {
    n[p.top]++;
    n.chips[p.chip] = (n.chips[p.chip] || 0) + 1;
    if (p.sub) (n.subs[p.chip] = n.subs[p.chip] || {})[p.sub] = (n.subs[p.chip][p.sub] || 0) + 1;
    if (p.move) { n.move++; n.moves[p.move.kind] = (n.moves[p.move.kind] || 0) + 1; }
  }
  return n;
}
// The top a chip belongs to, from the layout.
const topOfChip = (layout, chip) => Object.keys(layout.chips).find(t => layout.chips[t].some(c => c.id === chip)) || "";
// A view with only what the layout knows (an old link or a kept choice may name a chip that is gone).
function sane(v, layout) {
  const chips = v.top === "move" ? [] : layout.chips[v.top] || (v.top ? [] : Object.values(layout.chips).flat());
  const chip = chips.some(c => c.id === v.chip) ? v.chip : "";
  const subs = v.top === "move" ? layout.moves : layout.subs[chip] || [];
  return { top: ["open", "closed", "move"].includes(v.top) ? v.top : "", chip, sub: subs.some(s => s.id === v.sub) ? v.sub : "" };
}
// The leaf an application sits in, to group the cards: In progress and Awaiting reply by their sub-chip, the closed ones by chip.
const leafOf = a => ["in_progress", "awaiting"].includes(a.place.chip) ? `${a.place.chip}/${a.place.sub}` : a.place.chip;
const LEAVES = [["in_progress/your_move", "Your move", "hot"], ["in_progress/verdict", "Awaiting their verdict", "live"],
  ["awaiting/recent", "Recent", null], ["awaiting/quiet", "Gone quiet", "quiet"], ["offer", "Offer", "live"],
  ["rejected", "Rejected", null], ["withdrawn", "Withdrawn by you", null], ["position_closed", "Position closed", null]];
// Your move's own order: a round soonest first, then follow-ups, then replies.
const MOVE_RANK = { round: 0, followup: 1, reply: 2 };
const byMove = (x, y) => MOVE_RANK[x.place.move.kind] - MOVE_RANK[y.place.move.kind] || (x.place.move.day || "").localeCompare(y.place.move.day || "");

// Settings is split into sub tabs; every card stays in the page (hidden, not removed) so Save reads them all. A tab's
// cards show in this order; ids stay put so old links ("#settings/people", "#set-pay") keep working.
const SET_GROUPS = [
  { id: "search", label: "Your search", cards: ["companies", "filters", "keywords", "suggestions"] },
  { id: "goals", label: "Goals & pay", cards: ["goals", "pay", "skills"] },
  { id: "today", label: "Today & display", cards: ["today", "display"] },
  { id: "ai", label: "AI & fit scores", cards: ["resume", "stale", "writers", "providers", "chat", "prepare", "prompts"] },
  { id: "people", label: "People", cards: ["people", "interviewer"] },
  { id: "alerts", label: "Alerts & inbox", cards: ["alerts", "incoming"] },
  { id: "apply", label: "Applying", cards: ["applicant", "extension", "tailor", "autoread"] },
  { id: "ui", label: "Look & updates", cards: ["ui", "updates"] },
];
// The sub tab a name points at: a tab id ("ai"), a card id ("pay") or a card's anchor ("set-pay"); null if none.
function settingsGroupOf(name) {
  const key = String(name || "").replace(/^set-/, "");
  const g = SET_GROUPS.find(g => g.id === key || g.cards.includes(key));
  return g ? g.id : null;
}
// Where a URL hash goes: "#settings/ai" is Settings on its AI tab, and an old card anchor ("#set-pay") opens the tab holding it.
function pageOfHash(hash, tabs) {
  const parts = String(hash || "").replace(/^#/, "").split("/"), [base, sub] = parts;
  // "#coaching/profile" is that section of Coaching; "#skills", the old Skills tab's address, is its Skills section
  if ((base === "coaching" || base === "skills") && tabs.includes("coaching"))
    return { tab: "coaching", sub: base === "skills" ? "skills" : COACH_SECTIONS.some(s => s.id === sub) ? sub : null };
  if (base === "company" && tabs.includes(base)) {  // "#company/Globex%20Inc" is that company's page
    try { return { tab: base, sub: sub ? decodeURIComponent(sub) : null }; } catch { return { tab: base, sub: null }; }
  }
  if (tabs.includes(base)) {  // "#applied/open/awaiting/quiet" is the Applications tab on its Gone quiet chip (an old "#applied/quiet" still works)
    return { tab: base, sub: base === "settings" ? settingsGroupOf(sub) : base === "applied" && viewOfPath(parts.slice(1).join("/"))
      ? pathOfView(viewOfPath(parts.slice(1).join("/"))) : null };
  }
  if (base.startsWith("set-") && settingsGroupOf(base)) return { tab: "settings", sub: settingsGroupOf(base), card: base };
  return null;
}

// One page of a long list, and the controls to move between pages. `state.page` survives redraws; a new
// `filterKey` (the search, filters and sort in use) starts again at page 1. How many per page is kept per browser.
const PER_PAGE = [12, 24, 48, 96];
function paged(items, state, filterKey, redraw) {
  const per = PER_PAGE.includes(Number(remembered("perPage", ""))) ? Number(remembered("perPage", "")) : PER_PAGE[0];
  if (state.filterKey !== filterKey) { state.filterKey = filterKey; state.page = 1; }
  const pages = Math.max(1, Math.ceil(items.length / per));
  state.page = Math.min(Math.max(1, state.page || 1), pages);
  const start = (state.page - 1) * per, end = Math.min(start + per, items.length);
  const go = n => { state.page = n; redraw(); scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" }); };
  const nums = [];
  for (let n = 1; n <= pages; n++) {
    if (n === 1 || n === pages || Math.abs(n - state.page) <= 2) nums.push(n);
    else if (nums[nums.length - 1] !== "…") nums.push("…");
  }
  const perSelect = h("select", { "aria-label": "Per page" }, PER_PAGE.map(n => h("option", { value: n }, n)));
  perSelect.value = per;
  perSelect.onchange = () => { remember("perPage", perSelect.value); state.page = Math.floor(start / Number(perSelect.value)) + 1; redraw(); };
  return {
    items: items.slice(start, end),
    range: items.length > per ? `${start + 1}–${end} of ${items.length}` : null,
    nav: items.length <= PER_PAGE[0] ? null : h("div", { class: "pager", role: "navigation", "aria-label": "Pages" },
      pages > 1 ? [
        h("button", { class: "btn ghost", disabled: state.page === 1, onclick: () => go(state.page - 1) }, "← Previous"),
        nums.map(n => n === "…" ? h("span", { class: "gap" }, "…")
          : h("button", { class: "pg" + (n === state.page ? " on" : ""), "aria-current": n === state.page ? "page" : null,
            onclick: () => go(n) }, n)),
        h("button", { class: "btn ghost", disabled: state.page === pages, onclick: () => go(state.page + 1) }, "Next →"),
      ] : null,
      h("label", { class: "per" }, "Per page", perSelect)),
  };
}

