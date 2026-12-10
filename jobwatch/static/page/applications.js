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

// Settings is split into sub tabs; every card stays in the page (hidden, not removed) so Save reads them all.
const SET_GROUPS = [
  { id: "search", label: "Your search", cards: ["goals", "companies", "filters", "keywords"] },
  { id: "today", label: "Today & display", cards: ["today", "display"] },
  { id: "ui", label: "UI", cards: ["ui", "updates"] },
  { id: "ai", label: "AI & fit scores", cards: ["writers", "resume", "stale", "providers", "prompts", "chat"] },
  { id: "people", label: "People & pay", cards: ["people", "pay"] },
  { id: "alerts", label: "Alerts & skills", cards: ["alerts", "incoming", "suggestions", "skills"] },
  { id: "apply", label: "Applying", cards: ["applicant", "tailor", "extension", "autoread"] },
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

// -- the list as a plain table: Today's and the Queue's jobs as spreadsheet rows instead of cards (display.list in the
// watchlist; the Cards/Table switch over the list, and Settings → UI → Lists). The rows are the same jobs the cards would
// be, after the same filters and search (Today shows every match, not only the picks), with the cards' own actions and
// Undo. A column's head sorts (first press its natural way, again the other, a third gives the page's order back);
// Columns picks what shows; CSV downloads what's listed. Columns and sort are kept in this browser. The Applications
// table takes the column picker and the CSV too. A row is the job's card to the rest of the page (id "job-KEY").
const LIST_VIEWS = [["cards", "Cards"], ["table", "Table"]];
const jobsView = () => (settings?.display || {}).list === "table" ? "table" : "cards";
let listError = "";  // why the last Cards/Table choice wasn't saved, said beside the switch
function setListView(v, redraw) {
  settings.display = { ...(settings.display || {}), list: v };
  listError = "";
  redraw();
  settingsSaves = settingsSaves.then(async () => {  // one watchlist save at a time
    const display = { ...(settings.display || {}), list: v };
    try { await api("/api/settings", { display }); settings.display = display; }
    catch (e) {
      listError = `This choice isn't saved: ${e.message}`;
      document.querySelectorAll(".list-switch .error").forEach(el => { el.textContent = listError; });
    }
  }).catch(() => {});
}
function listSwitch(redraw) {
  const seg = segmented(LIST_VIEWS, jobsView(), v => setListView(v, redraw));
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", "Show the jobs as");
  return h("div", { class: "list-switch" }, seg, h("span", { class: "small error", role: "alert" }, listError));
}

const sheetDash = why => h("span", { class: "tn none", title: why, "aria-label": why }, "–");
function sheetStatus(j) {
  return closedState(j) === "closed" ? "Closed" : closedState(j) === "checking" ? "Checking" : appliedAlready(j) ? "Applied already"
    : ({ new: "New", shown: "Seen", queued: "Queued", skipped: "Skipped", snoozed: "Snoozed" })[j.status]
    || STAGE_NAMES[j.status] || j.status || "";
}
function sheetFit(j, ctx) {
  if (j.fit) {
    const s = Math.round(fitValue(j.fit));
    return h("span", { class: "tn " + fitClass(s), title: `Fit score ${s} out of 100` + (j.fit.summary ? `\n${j.fit.summary}` : "") +
      (j.fit.stale ? "\nStale: made with an earlier resume or scorer" : "") }, String(s));
  }
  if (scoringNow(j)) {
    const tick = h("span", {});
    spinnerClock(tick, { short: true, key: "sheet:" + j.key, say: "Scoring" });
    return h("span", { class: "tn-run", title: j.unscored.text }, h("span", { class: "busy-spin", "aria-hidden": "true" }), tick);
  }
  if (ctx.canScore && j.unscored?.code !== "no_text" && !NO_SCORE_BUTTON.includes(j.unscored?.code))
    return classed(scoreButton(j, true, ctx.card)[0], "small");
  return sheetDash(j.unscored?.text || "No fit score yet. Open the job for what it needs.");
}
function sheetTitle(j) {
  const stay = stayingCut(j.key), warns = j.warnings || [];
  return [h("div", { class: "sh-line" },
    h("button", { class: "sh-open", type: "button", title: `${j.title}\nOpen the job's details`,
      onclick: () => { sheetOpened = j.key; openDetails(j.key); } }, j.title),
    j.url ? h("a", { class: "sh-ext", href: j.url, target: "_blank", rel: "noopener noreferrer", title: titleLinkTip(j),
      "aria-label": "Open the posting in a new tab" }, icon("external", 12)) : null,
    warns.length ? h("span", { class: "sh-warn", title: warns.join("\n"), role: "img", "aria-label": warns.join(". ") },
      icon("alert", 13)) : null),
    h("div", { class: "sh-tags" }, dupeBadge(j.duplicate_of), knockoutBadge(j), staffingBadge(j), returnshipBadge(j),
      j.same_title ? h("span", { class: "chip", title: `${j.same_title} more posting${j.same_title > 1 ? "s" : ""} with this title` },
        `+${j.same_title}`) : null,
      stay && j.fit ? stayChip(Math.round(fitValue(j.fit)), stay) : null, postedAs(j))];
}
// The cards' actions, as icons (their words stay as names and tooltips). `lists` is "today" or "queue". No Details
// button: the title opens them, and the row needs the room.
function sheetActions(j, lists) {
  const buttons = lists === "queue"
    ? appliedAlready(j) ? [queueRemove(j)]
      : [prepareButton(j), applyButton(j), snoozeButton(j, (status, label) => mark(j, status, null, label, "queued")),
        closedState(j) === "closed" ? skipClosedButton(j) : null, queueRemove(j)]
    : appliedAlready(j) ? [] : todayDecisions(j);
  return h("div", { class: "sh-btns" }, buttons.filter(Boolean).map(iconOnly));
}
// A column: k (kept in this browser), label, how it sorts (null goes last either way), its text in the CSV and its cell.
// fixed: always shown. off: hidden until picked. on: only on these lists.
const JOB_COLUMNS = [
  { k: "rank", label: "#", cls: "num", on: ["queue"], tip: "Its place in the Apply next order", sort: j => queuePlace.get(j.key) ?? null,
    text: j => queuePlace.get(j.key) ?? "", cell: j => queuePlace.get(j.key) ?? sheetDash("Not now: left out of the order") },
  { k: "title", label: "Title", cls: "sh-t", fixed: true, sort: j => j.title.toLowerCase(), text: j => j.title, cell: sheetTitle },
  { k: "company", label: "Company", cls: "sh-co", sort: j => j.company.toLowerCase(), text: j => j.company,
    cell: j => h("div", { class: "co-cell" }, monogram(j.company), h("button", { class: "sh-company", type: "button",
      title: `See everything at ${j.company}`, onclick: () => openCompany(j.company) }, j.company)) },
  { k: "fit", label: "Fit", cls: "num", down: true, tip: "How well you match the posting, 0 to 100",
    sort: j => j.fit ? fitValue(j.fit) : null, text: j => j.fit ? Math.round(fitValue(j.fit)) : "", cell: sheetFit },
  { k: "pay", label: "Pay", cls: "sh-pay", down: true, tip: "The posted pay, else an estimate; sorts by the top figure", sort: payTop,
    text: j => j.pay || (j.told_pay ? `told ${j.told_pay}` : j.est_pay?.label || ""),
    cell: j => j.extraPending && !j.pay ? lateSkel("pay") : cardPay(j) },
  { k: "location", label: "Location", cls: "sh-loc", sort: j => j.locations?.[0]?.toLowerCase() || null,
    text: j => (j.locations || []).join("; "), cell: j => placeItem(j.locations || []) || sheetDash("No location given") },
  { k: "where", label: "Where", off: true, tip: "Remote, on-site or hybrid", sort: j => triageWays(j.where) || null,
    text: j => triageWays(j.where) || "", cell: j => triageWays(j.where) || sheetDash("Not said") },
  { k: "posted", label: "Age", cls: "num", tip: "Days since it was posted (or since jobwatch first saw it, when it gives no date)",
    sort: leastAge, text: j => j.age_days ?? "",
    cell: j => j.age_days != null ? h("span", { title: age(j.age_days, j.posted_approx) }, `${j.posted_approx ? "~" : ""}${j.age_days}d`)
      : leastAge(j) == null ? sheetDash("Posting date unknown")
      : h("span", { class: "muted", title: "Posting date unknown: this counts from when jobwatch first saw it" }, `seen ${leastAge(j)}d`) },
  { k: "status", label: "Status", cls: "sh-st", offOn: ["queue"], sort: sheetStatus, text: sheetStatus,
    cell: j => closedBadge(j) || h("span", { class: "sh-status", "data-s": j.status }, sheetStatus(j)) },
  { k: "worth", label: "Worth it", cls: "num", off: true, down: true, tip: "The Comps tab's weighted score of the whole job",
    sort: j => j.worth?.score ?? null, text: j => j.worth?.score ?? "", cell: j => worthLine(j.worth) || sheetDash("Not worked out") },
  { k: "source", label: "Source", off: true, tip: "Where jobwatch saw the job", sort: j => j.sources?.[0]?.label.toLowerCase() || null,
    text: j => (j.sources || []).map(s => s.label).join("; "), cell: j => originLine(j) || sheetDash("Where it came from isn't recorded.") },
  { k: "people", label: "People", cls: "num", off: true, down: true, tip: "People you know there",
    sort: j => j.contacts?.length || null, text: j => (j.contacts || []).map(p => p.name).join("; "),
    cell: j => j.contacts?.length ? h("span", { title: people(j.contacts, 8) }, icon("users", 13), ` ${j.contacts.length}`)
      : sheetDash("No one you know there, as far as jobwatch knows") },
  { k: "department", label: "Department", off: true, sort: j => j.department?.toLowerCase() || null, text: j => j.department || "",
    cell: j => j.department || sheetDash("Not given") },
  { k: "skills", label: "Skills", off: true, tip: "Your keywords the posting names", down: true, sort: j => j.keywords?.length || null,
    text: j => (j.keywords || []).join("; "), cell: j => j.keywords?.length ? j.keywords.join(", ") : sheetDash("None of your keywords") },
  { k: "note", label: "Note", cls: "sh-note", off: true, sort: j => j.note?.toLowerCase() || null, text: j => j.note || "",
    cell: j => j.note ? h("div", { class: "clamp", title: j.note }, j.note) : sheetDash("No note") },
  { k: "acts", label: "Actions", cls: "sh-acts", fixed: true, cell: (j, ctx) => sheetActions(j, ctx.lists) },
];
// offOn: hidden until picked on these lists only (every queued job's status says the same, and its actions need the room).
const jobColumns = lists => JOB_COLUMNS.filter(c => !c.on || c.on.includes(lists))
  .map(c => c.offOn?.includes(lists) ? { ...c, off: true } : c);
function sheetPicks(id) { try { return JSON.parse(remembered("sheet.cols." + id, "{}")); } catch { return {}; } }
const shownColumns = (id, cols) => { const picked = sheetPicks(id); return cols.filter(c => c.fixed || (picked[c.k] ?? !c.off)); };
function sheetSort(id) {
  const [k, dir] = remembered("sheet.sort." + id, "").split(":");
  return k ? { k, dir: dir === "-1" ? -1 : 1 } : null;
}
// The rows in the column sort's order (the page's own when none is picked, or its column is hidden); a row with nothing
// in that column goes last whichever way it's sorted.
function sheetOrder(id, cols, rows) {
  const by = sheetSort(id), col = by && cols.find(c => c.k === by.k && c.sort);
  if (!col) return rows;
  return rows.map(r => [r, col.sort(r)]).sort(([, x], [, y]) => (x == null) - (y == null) ||
    (x == null || x === y ? 0 : (x < y ? -1 : 1) * by.dir)).map(([r]) => r);
}
function nextSort(id, col) {
  const by = sheetSort(id), first = col.down ? -1 : 1;
  remember("sheet.sort." + id, by?.k !== col.k ? `${col.k}:${first}` : by.dir === first ? `${col.k}:${-first}` : "");
}
// The CSV of `rows`: the columns shown that have text, then `extra` ones ([head, text]) a file wants besides.
function sheetCsv(cols, rows, extra = []) {
  const parts = [...cols.filter(c => c.text).map(c => [c.label, c.text]), ...extra];
  return { columns: parts.map(p => p[0]), rows: rows.map(r => parts.map(([, text]) => text(r) ?? "")) };
}
// Saves a blob as a file (a blob: address of this page's own making, not a link from the data).
function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob), a = h("a", { download: name });
  a.href = url;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}
async function sheetDownload(btn, name, table) {
  const label = [...btn.childNodes], err = btn.parentElement.querySelector(".sh-err");
  fill(err);
  const stop = buttonBusy(btn, "Preparing…");
  btn.disabled = true;
  try {
    const r = await api("/api/table/csv", { name, ...table });
    const bom = String.fromCharCode(0xFEFF);  // the mark that tells Excel the file is UTF-8
    saveBlob(new Blob([bom + r.csv], { type: "text/csv;charset=utf-8" }), r.name);
    stop(true);
  } catch (e) { stop(false); fill(err, e.message); }
  btn.disabled = false;
  btn.replaceChildren(...label);
}
let colsOpen = "", sheetOpened = "";  // the table whose Columns menu is open; the row whose details were opened
// Over a table: Columns, CSV (`table()` answers what's listed now) and the keys.
function sheetTools(id, name, cols, table, redraw, keys = "") {
  const picked = sheetPicks(id);
  const menu = h("details", { class: "sh-cols" }, h("summary", { class: "btn", title: "Pick the columns shown" }, icon("layers", 13), "Columns"),
    h("div", { class: "sh-menu", role: "group", "aria-label": "Columns shown" }, cols.filter(c => !c.fixed).map(c => {
      const box = h("input", { type: "checkbox", "data-col": c.k });
      box.checked = picked[c.k] ?? !c.off;
      box.onchange = () => {
        remember("sheet.cols." + id, JSON.stringify({ ...sheetPicks(id), [c.k]: box.checked }));
        redraw();
        document.querySelector(`.sh-cols input[data-col="${c.k}"]`)?.focus();
      };
      return h("label", { title: c.tip || null }, box, c.label === "#" ? "Order (#)" : c.label);
    })));
  menu.open = colsOpen === id;
  menu.addEventListener("toggle", () => { if (menu.isConnected) colsOpen = menu.open ? id : ""; });
  menu.addEventListener("keydown", e => {
    if (e.key !== "Escape" || !menu.open) return;
    e.stopPropagation(); menu.open = false; colsOpen = ""; menu.firstChild.focus();
  });
  const csv = h("button", { class: "btn ghost sh-csv", type: "button", title: "The rows listed, in this order, with the columns shown, for a spreadsheet" },
    icon("download", 14), "CSV");
  csv.onclick = () => sheetDownload(csv, name, table());
  return h("div", { class: "sheet-tools" }, menu, csv, h("span", { class: "small error sh-err", role: "alert" }),
    keys ? h("span", { class: "small muted sh-keys" }, keys) : null);
}
document.addEventListener("click", e => {
  if (e.target.closest?.(".sh-cols")) return;
  document.querySelectorAll(".sh-cols[open]").forEach(m => { m.open = false; colsOpen = ""; });
});
const SHEET_KEYS = { q: ".act-queue", s: ".act-skip", z: ".act-snooze", r: ".act-remove" };
// Up and Down (or K and J), Home and End move between rows; a letter presses that row's own button.
function sheetKeydown(e) {
  const row = e.target.closest("tr.jrow");
  if (!row || e.ctrlKey || e.metaKey || e.altKey || e.target.closest("input, textarea, select")) return;
  const k = e.key.toLowerCase(), body = row.parentElement;
  const to = { arrowdown: () => row.nextElementSibling, j: () => row.nextElementSibling, arrowup: () => row.previousElementSibling,
    k: () => row.previousElementSibling, home: () => body.firstElementChild, end: () => body.lastElementChild }[k];
  const press = SHEET_KEYS[k] && row.querySelector(SHEET_KEYS[k]);
  if (!to && !press) return;
  e.preventDefault();
  if (to) to()?.querySelector(".sh-open")?.focus();
  else press.click();
}
const SHEET_STEP = 200;  // rows drawn at a time; the CSV has them all
const sheetMore = {};
function jobRow(job, cols, ctx) {
  return h("tr", { id: "job-" + job.key, class: "jrow" + (job.status === "new" ? " new" : ""),
    "data-stay": ctx.lists === "today" && stayingCut(job.key) ? "1" : null },
    cols.map(c => h("td", { class: c.cls, "data-col": c.k }, c.cell(job, ctx))));
}
const todayRow = job => jobRow(job, shownColumns("today", jobColumns("today")),
  { lists: "today", canScore: todayCanScore, card: j => todayCard(j, todayCanScore, 0) });
const queueRow = job => jobRow(job, shownColumns("queue", jobColumns("queue")),
  { lists: "queue", canScore: job.can_score, card: j => queueCard({ apply_next: job.apply_next, ...j }, 0) });
// The table of `jobs` (already filtered, in the page's order) for `lists` ("today" or "queue"). `current()`: the list as
// it is now, so a row acted on since is out of the CSV and a score that came since is in it.
function jobSheet(lists, jobs, redraw, current) {
  const all = jobColumns(lists), cols = shownColumns(lists, all), by = sheetSort(lists);
  const rows = sheetOrder(lists, cols, jobs), limit = sheetMore[lists] || SHEET_STEP;
  const csv = () => {
    const now = new Map(current().map(j => [j.key, j]));
    return sheetCsv(cols, rows.filter(j => now.has(j.key)).map(j => now.get(j.key)), [["Posting link", j => j.url || ""]]);
  };
  const head = h("tr", {}, cols.map(c => !c.sort ? h("th", { class: c.cls }, c.label)
    : h("th", { class: c.cls, title: c.tip || null, "aria-sort": by?.k === c.k ? (by.dir > 0 ? "ascending" : "descending") : null },
      h("button", { class: "sort" + (by?.k === c.k ? " on" : ""), type: "button", "data-sort": c.k, onclick: () => {
        nextSort(lists, c); redraw(); document.querySelector(`.jobs-sheet [data-sort="${c.k}"]`)?.focus();
      } }, c.label, h("span", { class: "arrow" }, by?.k === c.k ? (by.dir > 0 ? "↑" : "↓") : "")))));
  requestAnimationFrame(stickAppsHead);
  return [sheetTools(lists, lists, all, csv, redraw, lists === "queue" ? "↑ ↓ move · Enter opens · Z snooze · R remove"
      : "↑ ↓ move · Enter opens · Q queue · S skip · Z snooze"),
    h("div", { class: "table-wrap apps-wrap sheet-wrap" }, h("table", { class: "apps jobs-sheet" }, h("thead", {}, head),
      h("tbody", { onkeydown: sheetKeydown }, rows.slice(0, limit).map(j => (lists === "queue" ? queueRow : todayRow)(j))))),
    rows.length > limit ? h("div", { class: "more-all" }, h("button", { class: "btn", type: "button",
      onclick: () => { sheetMore[lists] = limit + SHEET_STEP; redraw(); } }, `Show more rows (${rows.length - limit} left)`)) : null];
}
// Back from a job's details opened on a row: the focus is on that row's title again.
function sheetFocusBack() {
  const key = sheetOpened;
  sheetOpened = "";
  if (key) document.querySelector(`#job-${CSS.escape(key)} .sh-open`)?.focus({ preventScroll: true });
}

// The Applications table's columns for the picker and the CSV: [key, label] as in APP_COLUMNS.
const APP_TEXT = { company: a => a.company, title: a => a.title, status: a => STAGE_NAMES[a.status] || a.status,
  fit: a => a.fit == null ? "" : Math.round(a.fit), resume: a => a.resume_score?.score ?? "",
  keywords: a => { if (keywordShare(a) == null) return ""; const f = atsFigures(a.ats); return `${f.found} of ${f.total}`; },
  source: a => (a.sources || []).map(s => s.label).join("; "), applied_at: a => (a.applied_at || "").slice(0, 10),
  rejected_at: a => rejectedDay(a), days: a => daysToReject(a) ?? "", next: a => a.next_step || "" };
const appSheetColumns = cols => cols.map(([k, label]) => ({ k: k ?? label, label, text: APP_TEXT[k],
  fixed: ["company", "title", ""].includes(k ?? label) }));
// The picker and CSV over the Applications table, and the columns left showing. `listed`: every application in the order
// shown, not only this page.
function appSheet(listed, redraw) {
  const all = appColumns(listed), kept = shownColumns("applications", appSheetColumns(all));
  const keys = new Set(kept.map(c => c.k));
  return { cols: all.filter(([k, label]) => keys.has(k ?? label)),
    tools: sheetTools("applications", "applications", appSheetColumns(all), () => sheetCsv(kept, listed, [["Follow up", a => a.follow_up || ""],
      ["Pay", a => a.pay || a.told_pay || ""], ["Posting link", a => a.url || ""]]), redraw) };
}

// -- Interviews: the interviews and calls your open applications' next steps name, today's first, then the next two
// weeks (see interviews.py). A card opens the job's details: the whole note, what you sent, and the prep sheets.
function todayIso() { const t = new Date(); return new Date(t - t.getTimezoneOffset() * 60000).toISOString().slice(0, 10); }
function meetingTime(m) { return m.start ? `${clock(m.start)}–${clock(m.end)}` : "time not set"; }

async function renderInterviews() {
  await dataTab(loadCtx(), "/api/interviews", { what: "your interviews", kind: "interviews", skeleton: skelCards(3),
    head: pipHead("interviews", pagehead("Interviews", "Today's calls and the next two weeks.")), draw: drawInterviews });
}

// What Pip goes by on Interviews: a call on now, today's still ahead (or all done), later ones, ones with no time yet.
function interviewsState(timed, today, unset, now = new Date()) {
  const ahead = today.filter(i => new Date(i.end) >= now);
  return { live: timed.filter(i => new Date(i.start) <= now && new Date(i.end) >= now).length, today: ahead.length,
    done: ahead.length ? 0 : today.length, later: timed.length - today.length, unset: unset.length };
}

function drawInterviews(d) {
  const timed = d.interviews.filter(i => i.scheduled);
  const today = timed.filter(i => i.day === d.today), later = timed.filter(i => i.day !== d.today);
  const unset = d.interviews.filter(i => !i.scheduled);
  let n = 0;
  const group = (title, list, cls) => list.length
    ? [section(title, list.length, cls), h("div", { class: "grid-cards" }, list.map(iv => interviewCard(iv, d, n++)))] : null;
  put(pipHead("interviews", pagehead("Interviews", [today.length ? `${today.length} today` : "Nothing today",
    later.length ? `${later.length} more in the next two weeks` : null].filter(Boolean).join(" · ")),
    interviewsState(timed, today, unset)),
    d.interviews.length ? null : livelyEmpty("waiting", "No interviews or calls coming up", "Put one in an application's next " +
      "step, like “Interview with Sam Tue 3/10 2:00 PM ET”, and it shows here.",
      h("button", { class: "btn primary", type: "button", onclick: () => go("applied") }, icon("briefcase", 14), "Open Applications")),
    group("Today", today), group("Coming up", later),
    group("Not scheduled yet", unset, "muted"),
    d.waiting?.length ? [section("Waiting to hear back", d.waiting.length, "muted"),
      h("div", { class: "grid-cards" }, d.waiting.map(a => waitingCard(a, d.today, n++)))] : null,
    d.sheets_folder ? null : h("p", { class: "small muted", style: "margin-top:16px" },
      "jobwatch can build a prep sheet from a job's posting. To link sheets you write yourself too, see ",
      sheetsGuide(), "."));
}

function interviewCard(iv, d, i = 0) {
  const now = new Date(), done = iv.scheduled && new Date(iv.end) < now;
  const live = iv.scheduled && new Date(iv.start) <= now && !done;
  const card = h("div", { class: "card app interview" + (done ? " ended" : ""), tabindex: "0", role: "button",
    style: `--sc:var(--s-${iv.status});--i:${Math.min(i, 12)}`, title: "Open everything about it" });
  card.onclick = e => { if (!e.target.closest("button, a")) openDetails(iv.key); };
  card.onkeydown = e => { if (e.key === "Enter" && e.target === card) openDetails(iv.key); };
  const on = iv.day === d.today ? (live ? "now" : done ? "done" : "today") : `${fmtDay(iv.day, d.today)} · ${relDay(iv.day, d.today)}`;
  const when = iv.follow_only ? `follow up ${on}` : on;  // nothing booked: never read as the interview's date
  fill(card, monogram(iv.company, true),
    h("div", {},
      h("div", { class: "app-head" },
        h("div", {},
          h("span", { class: "title", style: "font-weight:700;font-size:17px" }, iv.title),
          // the kind of round goes after the company line, never beside the title (it would push or crowd it)
          h("div", { class: "meta" }, h("b", {}, iv.company), h("span", { class: "sep" }, "·"), STAGE_NAMES[iv.status] || iv.status,
            h("span", { class: "sep" }, "·"), cardPay(iv),
            iv.round_label ? h("span", { class: "badge round", title: "The kind of round: set on the next step, else that of the round booked" }, iv.round_label) : null),
          iv.posted_as ? h("div", { class: "posted-line" }, postedAs(iv)) : null,
          originLine(iv)),
        h("div", { class: "iv-when" + (live ? " now" : "") }, h("b", {}, meetingTime(iv)), h("span", {}, iv.follow_only ? when : `${iv.label} · ${when}`))),
      h("div", { class: "next" }, h("span", { class: "what" }, iv.next_step)),
      sheetChip(iv, d.sheets_base)));
  return card;
}

// How near a follow-up day is, for its chip's colour and icon: overdue, today, soon (within three days) or later.
function followHeat(day, today) {
  const n = dayDiff(day, today);
  return n < 0 ? ["over", "alert"] : n === 0 ? ["now", "bell"] : n <= 3 ? ["soon", "clock"] : ["later", "calendar"];
}

function followChip(day, today) {
  const [heat, mark] = followHeat(day, today);
  return h("div", { class: "follow " + heat }, icon(mark, 14),
    h("b", {}, heat === "over" ? "Follow up overdue" : "Follow up"),
    h("span", {}, `${fmtDay(day, today)} · ${relDay(day, today)}`));
}

// An application in screening or interviewing with no meeting listed: nothing to turn up to, so no time, no round
// badge and no prep sheet. Its accent is its status's colour.
function waitingCard(a, today, i = 0) {
  const card = h("div", { class: "card app waiting", tabindex: "0", role: "button",
    style: `--sc:var(--s-${a.status});--i:${Math.min(i, 12)}`, title: "Open everything about it",
    onclick: () => openDetails(a.key), onkeydown: e => { if (e.key === "Enter" && e.target === card) openDetails(a.key); } },
    monogram(a.company, true),
    h("div", { class: "wait-body" },
      h("div", { class: "title" }, a.title),
      h("div", { class: "meta" }, h("b", {}, a.company), h("span", { class: "sep" }, "·"),
        h("span", { class: "stagebadge" }, h("span", { class: "dot" }), STAGE_NAMES[a.status] || a.status),
        h("span", { class: "sep" }, "·"), cardPay(a)),
      a.next_step ? h("div", { class: "next" }, h("span", { class: "step-ico" }, icon("arrow", 13)),
        h("span", { class: "what" }, a.next_step)) : null,
      a.follow_up ? followChip(a.follow_up, today) : null));
  return card;
}

// The one prep sheet to start with: the one written for the round ahead (the server matched it; the playlist, practice
// page and clips are reached from inside it), opened in a new tab from the sheets folder the server shares at `base` (a
// secret address, sandboxed), so the stylesheet and drill video next to it load too. With none for this round it says
// so and how to make one, never offering another round's sheet as the start: those are in a small menu beside it.
function sheetChip(item, base) {
  const earlier = base ? earlierSheets(item.sheet_earlier, item.sheet_earlier_label, base, "btn ghost small") : null;
  if (item.sheet && base) {
    const title = item.sheet_title || item.sheet.replace(/\.html?$/i, "");
    return h("div", { class: "row sheets" },
      h("a", { class: "sheet-chip", href: base + encodeURIComponent(item.sheet), target: "_blank", rel: "noopener",
        title: `Open ${item.sheet} in a new tab` + (item.sheet_why ? ` (${item.sheet_why})` : "") + ": the drill clips and the practice page are linked at its top",
        onclick: e => e.stopPropagation() },
        h("span", { class: "badge-ico" }, icon("file", 18)),
        h("span", { class: "txt" }, h("b", {}, title), h("small", {}, "Prep sheet · read, watch the clips, practise")),
        h("span", { class: "start" }, "Start here")),
      earlier);
  }
  const several = Boolean(item.sheet_menu && item.sheet_choices?.length && base);
  if (!several && !item.sheet_missing) return null;
  const pick = several ? sheetMenu(item.sheet_choices, base, { cls: "btn primary small", label: "Choose a sheet ▾", withIcon: true,
    title: "Sheets that could be this round's: nothing tells them apart" }) : null;
  const build = !several && item.key ? h("button", { class: "btn primary small", type: "button",
    title: "A sheet jobwatch builds on this computer: their asks next to your resume, gaps, what you sent, questions to expect",
    onclick: e => { e.stopPropagation(); openPrepPage(item.key); } }, icon("sparkle", 12), "Build one from the posting") : null;
  return h("div", { class: "row sheets" },
    h("div", { class: "sheet-none" },
      h("span", { class: "badge-ico" }, icon(several ? "layers" : "file", 18)),
      h("div", { class: "txt" },
        h("b", {}, several ? `${item.sheet_choices.length} sheets could be this round's` : "No prep sheet for this round yet"),
        h("small", {}, several ? "Put the round's date or the interviewer's name in one's title and it becomes Start here."
          : item.sheet_hint ? sheetHow(item.sheet_hint) : ["A sheet you wrote can be linked too: see ", sheetsGuide(), "."]),
        h("div", { class: "row acts" }, pick, build, earlier))));
}
// How to write the sheet a round is missing: the file name and title that link it.
function sheetHow(hint) {
  return hint ? `To use your own, save ${hint.file} in your prep sheets folder with the title “${hint.title}”.`
    : "A sheet you wrote can be linked too: see prep sheets in the guide.";
}
const sheetsGuide = () => h("a", { href: TAB_INFO_DOCS + "interview-prep.md#prep-sheets", target: "_blank", rel: "noopener",
  onclick: e => e.stopPropagation() }, "prep sheets in the guide ↗");
// The sheets written for other rounds, behind a button of their own so none passes for the one to start with.
function earlierSheets(list, label, base, cls) {
  return list?.length ? sheetMenu(list, base, { cls, label: `${label || "Earlier sheets"} (${list.length}) ▾`,
    title: "Sheets written for other rounds of this application" }) : null;
}

async function renderApplied() {
  const ctx = loadCtx();
  await dataTab(ctx, "/api/applications", {
    what: "your applications", kind: "applied", skeleton: [skelHero(4), skelCards(4)],
    head: pipHead("applied", pagehead("Applications", APPS_SUBTITLE,  // (both buttons from the start: nothing moves)
      h("button", { class: "btn ghost", disabled: true }, icon("calendar", 14), "Add to calendar"),
      h("button", { class: "btn primary", disabled: true }, icon("plus", 14), "Add an application"))),
    draw: drawApplied });
}
const APPS_SUBTITLE = "Your move comes first, then what is in progress and what is waiting for a reply. Gone quiet and closed ones are folded away below.";
// The pipeline's closed statuses are chips of their own under Closed; the others cut across the chips by status.
const STATUS_CHIP = { offer: "offer", rejected: "rejected", withdrawn: "withdrawn", closed: "position_closed" };

function drawApplied(d) {
  const all = d.applications, lay = d.layout;
  Object.assign(appView, sane(appView, lay));  // an old link or kept choice may name a chip that is gone
  const counts = {}, placeN = placeCounts(all);
  for (const a of all) counts[a.status] = (counts[a.status] || 0) + 1;
  const addArea = h("div", {}), body = h("div", {}), showing = h("div", { class: "showing" }), pager = h("div", {});
  const filters = h("div", { class: "status-filter group-filter", role: "group", "aria-label": "Filter by Open, Closed or Your move" });
  const stageFilters = h("div", { class: "status-filter sub-filter stage-filter", role: "group", "aria-label": "Filter by status" });
  const search = h("input", { type: "search", placeholder: "Search companies, roles, notes" });
  search.value = appView.q;
  search.oninput = () => { appView.q = search.value; draw(); };
  const orderSel = h("select", { class: "apps-order", "aria-label": "Sort applications", title: "Sort the list by fit score or by the top of the posted pay" },
    APP_ORDERS.map(([v, label]) => h("option", { value: v }, v ? `Sort: ${label}` : label)));
  orderSel.onchange = () => { appView.order = orderSel.value; remember("apps.order", appView.order); draw(); };
  // The place picked is kept in the address (#applied/open/awaiting/quiet) and in this browser.
  const keep = () => {
    remember("apps.place", pathOfView(appView));
    try { history.replaceState(null, "", "#applied" + (pathOfView(appView) ? "/" + pathOfView(appView) : "")); } catch { /* not kept: fine */ }
    redraw();
  };
  // A top (Open, Closed, Your move), or "" for All. Picking the one that is on goes back to All.
  const setTop = t => {
    const again = appView.top === t && !appView.chip && !appView.sub && !appView.status;
    Object.assign(appView, { top: again ? "" : t, chip: "", sub: "", status: "" });
    keep();
  };
  // A chip under the top (its own top comes with it when All was picked), then a sub-chip, or what is owed under Your move.
  const setChip = c => {
    const again = appView.chip === c;
    Object.assign(appView, { chip: again ? "" : c, sub: "", status: "" });
    if (!again) appView.top = topOfChip(lay, c);
    keep();
  };
  const setSub = s => { appView.sub = appView.sub === s ? "" : s; keep(); };
  // The pipeline picks by the real status: a closed one is its chip under Closed, any other cuts across the chips.
  const pick = s => {
    const chip = STATUS_CHIP[s];
    if (appView.status === s || (chip && appView.chip === chip)) Object.assign(appView, { top: "", chip: "", sub: "", status: "" });
    else if (chip) Object.assign(appView, { top: "closed", chip, sub: "", status: "" });
    else Object.assign(appView, { top: "", chip: "", sub: "", status: s });
    keep();
  };
  const chipBtn = (cls, label, n, color, tip, on, click) => h("button", { class: "sf" + cls + (on ? " on" : ""),
    style: color ? `--sc:${color}` : null, title: tip, "aria-pressed": on ? "true" : "false", onclick: click },
    color ? h("i", { class: "dot" }) : null, label, h("span", { class: "c" }, n));
  const subFilters = h("div", { class: "status-filter sub-filter reach-filter", role: "group", "aria-label": "Filter by where it stands" });
  // The third row, under In progress, Awaiting reply or Rejected: In progress by whose turn it is, Awaiting reply by age
  // (with the snoozed ones said), Rejected by how far it got, in the order of a process. A furthest stage nobody
  // reached has no chip until somebody does; the rest always show, so each row adds up to its chip.
  const drawSubs = () => {
    const chip = appView.chip, subs = appView.top === "move" ? [] : lay.subs[chip] || [];
    const items = subs.map(s => [s, (placeN.subs[chip] || {})[s.id] || 0]).filter(([s, n]) => chip !== "rejected" || n || appView.sub === s.id);
    const asleep = chip === "awaiting" ? all.filter(a => a.snoozed_until && a.place.sub === "quiet") : [];
    const wake = asleep.map(a => a.snoozed_until).sort()[0];
    subFilters.hidden = !subs.length;
    fill(subFilters, subs.length ? [h("span", { class: "sub-label small muted" }, SUB_LABELS[chip] || chip,
      asleep.length ? ` · ${asleep.length} snoozed, next back ${fmtDay(wake, d.today)}` : ""),
      items.map(([s, n]) => chipBtn(" small", s.label, n, chip === "rejected" ? (["unknown", "none"].includes(s.id) ? "var(--muted)"
        : roundLook(s.id === "other" ? "" : s.id)[1]) : SUB_COLORS[s.id], s.tip, appView.sub === s.id, () => setSub(s.id)))] : null);
  };
  const stages = h("div", {});
  const drawStages = () => fill(stages, d.stages.filter(s => counts[s]).map(s =>
    h("button", { class: "facet" + (appView.status === s || (STATUS_CHIP[s] && appView.chip === STATUS_CHIP[s]) ? " on" : ""),
      style: `--sc:var(--s-${s})`, onclick: () => pick(s) },
      h("span", {}, h("i", { class: "dot" }), stageLabel(s)), h("span", { class: "c" }, counts[s]))));
  // The top row: All, Open and Closed (Open + Closed = All), then Your move apart from them: a shortcut across Open,
  // whose applications are counted in the Open chips too. Picking the one that is on goes back to All.
  const drawFilters = () => fill(filters,
    chipBtn("", "All", placeN.all, null, "Everything you applied to: Open and Closed.", !appView.top && !appView.status, () => setTop("")),
    lay.tops.map(t => chipBtn("", t.label, placeN[t.id], TOP_COLORS[t.id], t.tip, appView.top === t.id, () => setTop(t.id))),
    h("span", { class: "sf-gap", "aria-hidden": "true" }),
    chipBtn(" move", "Your move", placeN.move, TOP_COLORS.move, lay.move_tip, appView.top === "move", () => setTop("move")));
  // The second row: the chips under the top picked (Open and Closed both under All), each with its count, which add up
  // to the top; under Your move, what is owed instead. Offer shows only while there is one.
  const drawStageRow = () => {
    const moving = appView.top === "move", tops = appView.top && !moving ? [appView.top] : lay.tops.map(t => t.id);
    const items = moving
      ? lay.moves.map(m => [m, placeN.moves[m.id] || 0, MOVE_COLORS[m.id], appView.sub === m.id, () => setSub(m.id)])
      : tops.flatMap(t => lay.chips[t]).map(c => [c, placeN.chips[c.id] || 0, CHIP_COLORS[c.id], appView.chip === c.id, () => setChip(c.id)])
        .filter(([c, n, , on]) => n || on || !HIDDEN_AT_ZERO.includes(c.id));
    fill(stageFilters, h("span", { class: "sub-label small muted" }, moving ? "Your move, by what is owed"
      : appView.top ? `${lay.tops.find(t => t.id === appView.top).label}, by status` : "By status"),
      items.map(([c, n, color, on, click]) => chipBtn(" small", c.label, n, color, c.tip, on, click)));
  };
  const redraw = () => { drawStages(); drawFilters(); drawStageRow(); drawSubs(); draw(); };

  const draw = () => {
    const q = appView.q.trim().toLowerCase();
    const apps = byOrder(all.filter(a => appMatch(a, appView) &&
      (!q || `${a.company} ${a.title} ${a.posted_as || ""} ${a.note || ""} ${a.next_step || ""}`.toLowerCase().includes(q))));
    orderSel.value = appView.order;
    // With a furthest stage picked under Rejected the list is flat, the latest ending first, and each says what got it
    // that far. Cards or the table, as picked: every view takes both.
    const interviewed = appView.chip === "rejected" && !!appView.sub;
    const table = (appView.view || jobsView()) === "table";
    const moving = appView.top === "move";
    // Open (or All) with nothing narrower picked is the overview: Your move first, then what is in progress and recent,
    // with Gone quiet and Closed folded away below. Anything narrower lists its own chips, unfolded, each application
    // once, so a section's number is its chip's. The table is sorted, and a page is a slice of the order.
    const overview = !moving && !appView.chip && !appView.status && appView.top !== "closed";
    const leaf = id => apps.filter(a => leafOf(a) === id);
    const moves = apps.filter(a => a.place.move).sort(byMove), rest = id => leaf(id).filter(a => !a.place.move);
    const verdict = rest("in_progress/verdict"), recent = rest("awaiting/recent");
    const ordered = table ? (appView.order ? apps : sortApps(apps, d, tableSort(interviewed)))
      : interviewed ? [...apps].sort((x, y) => (y.status_at || "").localeCompare(x.status_at || ""))
      : moving ? moves : overview ? [...moves, ...verdict, ...recent] : LEAVES.flatMap(([id]) => leaf(id));
    const pg = paged(ordered, appView, JSON.stringify([appView.top, appView.chip, appView.sub, appView.status, q, appView.view, appView.sort, appView.dir, appView.order]), draw);
    const page = pg.items;
    noteShown = ordered.filter(a => a.note);  // the arrows of a card's Notes dialog step through these
    const inPage = list => page.filter(a => list.includes(a));
    const closed = apps.filter(a => a.place.top === "closed"), gone = rest("awaiting/quiet");
    // A fold opens by itself when what you searched for is inside it.
    const wanted = name => appView.open[name] || (q && { closed, quiet: gone }[name].length > 0);
    let i = 0;
    const group = (title, list, cls, n) => list.length
      ? [section(title, n, cls), h("div", { class: "grid-cards" }, list.map(a => appCard(a, d, i++)))] : null;
    // A collapsed section: its cards are built only when it is opened (73 closed ones would slow every redraw).
    const fold = (name, title, list, hint) => {
      if (!list.length) return null;
      const body = h("div", { class: "fold-body" }), el = h("details", { class: "fold " + name },
        h("summary", {}, title, h("span", { class: "n" }, list.length), hint ? h("span", { class: "hint" }, hint) : null), body);
      const build = () => { if (!body.childNodes.length) fill(body, h("div", { class: "grid-cards" }, list.map(a => appCard(a, d, 0)))); };
      el.addEventListener("toggle", () => { appView.open[name] = el.open; if (el.open) build(); });
      if (wanted(name)) { el.open = true; build(); }
      return el;
    };
    const asleep = gone.filter(a => a.snoozed_until), nextWake = asleep.map(a => a.snoozed_until).sort()[0];
    fill(showing, (apps.length === all.length ? `${all.length} applications` : `Showing ${apps.length} of ${all.length}`) +
      (pg.range ? ` · ${pg.range}` : ""),
      apps.length !== all.length || appView.top || appView.status ? h("button", { class: "btn ghost", onclick: () => {
        appView.q = ""; search.value = ""; setTop(""); } }, "Clear filters") : null,
      h("span", { class: "spacer" }), all.length ? [orderSel,  // (nothing to order or switch with no applications)
        segmented(LIST_VIEWS, appView.view || jobsView(), v => { appView.view = v; remember("apps.view", v); draw(); })] : null);
    const sheet = table && apps.length ? appSheet(ordered, draw) : null;
    fill(body, all.length ? null : livelyEmpty("waiting", "No applications yet", "Apply to a queued job and the " +
        "jobwatch extension records it here, or add one you applied to somewhere else. The first one is the hardest.", findJobsButton()),
      all.length && !apps.length ? emptyState("No applications match.", appView.q.trim() ? elsewhere(appView.q) : null) : null,
      !apps.length || !interviewed ? null
        : appView.sub === "none" ? h("p", { class: "small muted reached-note" }, "Nothing is recorded for these: no interview " +
          "status, round or note. If one did interview, open Details and add its round in the timeline, and it moves to its stage.")
        : appView.sub === "unknown" ? h("p", { class: "small muted reached-note" }, "These show an interview stage (a status, or a " +
          "round never marked done) but no round held, so how far they got isn't known. Add the rounds in the timeline.") : null,
      !apps.length ? null : table ? [appSummary(apps, d, draw), sheet.tools, appTable(page, d, draw, sheet.cols, tableSort(interviewed))]
        : interviewed ? h("div", { class: "grid-cards" }, page.map(a => appCard(a, d, i++)))
        : moving ? group("Your move", inPage(moves), "hot", moves.length)
        : overview ? [group("Your move", inPage(moves), "hot", moves.length),
          group("Awaiting their verdict", inPage(verdict), "live", verdict.length),
          group("Awaiting reply: recent", inPage(recent), null, recent.length),
          fold("quiet", "Gone quiet", gone, [d.cold_days ? `cold after ${d.cold_days} days with no reply` : "",
            asleep.length ? `${asleep.length} snoozed, next back ${fmtDay(nextWake, d.today)}` : ""].filter(Boolean).join(" · ")),
          fold("closed", "Closed", closed, "rejected, withdrawn by you and position closed")]
        : LEAVES.map(([id, title, cls]) => group(title, inPage(leaf(id)), cls, leaf(id).length)));
    fill(pager, pg.nav);
    requestAnimationFrame(stickAppsHead);
  };

  put(
    pipHead("applied", pagehead("Applications", APPS_SUBTITLE,
      // the feed's address is asked for when it's wanted: follow-ups and interviews, for a calendar app on this computer
      h("button", { class: "btn ghost", onclick: async () => {
          try { location.href = `webcal://${location.host}${(await api("/api/calendar")).path}`; } catch (e) { toast(e.message); } },
        title: "Subscribe your calendar app to your follow-up days and interviews. jobwatch gives your calendar app nothing but this link, which only works on this computer." },
        icon("calendar", 14), "Add to calendar"),
      h("button", { class: "btn primary", onclick: () => fill(addArea, addForm(d)) }, icon("plus", 14), "Add an application")),
      { total: all.length, offers: counts.offer || 0, move: placeN.move, inProgress: placeN.chips.in_progress || 0,
        awaiting: placeN.chips.awaiting || 0 }),
    layout([
      // the tiles are the same numbers as the chips; Your move is the shortcut across Open, so it is also inside the next two
      hero([[placeN.move, "your move", "lead", lay.move_tip],
        [placeN.chips.in_progress || 0, "in progress", "", "Screening or interviewing: a company is talking to you."],
        [placeN.chips.awaiting || 0, "awaiting reply", "", "Applied, and nobody has answered yet."],
        [placeN.closed, "closed", "", "Rejected, withdrawn by you, position closed, or an offer in hand."]]),
      all.length ? h("div", { class: "pipeline panel" }, h("h4", {}, "Pipeline"),
        h("div", { class: "bar-track" }, d.stages.filter(s => counts[s]).map((s, n) =>
          h("button", { class: "seg", style: `flex:${counts[s]};--sc:var(--s-${s});animation-delay:${n * 90}ms`,
            title: `${stageLabel(s)}: ${counts[s]}`, "aria-label": `Show ${stageLabel(s)} (${counts[s]})`,
            onclick: () => pick(s) }))),
        h("div", { style: "margin-top:10px" }, stages)) : null,
      panel(null, search),
    ], [closedStrip(d), addArea,all.length ? filters : null, all.length ? stageFilters : null,
      all.length ? subFilters : null, showing, body, pager]));
  drawFilters();
  drawStageRow();
  drawSubs();
  draw();
}

// Every application as one row: sort by a column's header, change a stage in place, open the details. The fit score, the
// resume score and the keyword pass are columns of their own, so a pattern shows in a sort; a rejection's day and the
// days it took are two more, there when a listed application was rejected.
const APP_COLUMNS = [
  ["company", "Company"], ["title", "Role"], ["status", "Stage"],
  ["fit", "Fit", "num", "How well you match the posting, 0 to 100"],
  ["resume", "Resume", "num", "The resume score: a screener's read of the resume built for the job, 0 to 100"],
  ["keywords", "Keywords", "num", "The ATS check's keyword pass: how many of the posting's real keywords the resume's text shows"],
  ["source", "Source", "", "Where jobwatch saw the job"], ["applied_at", "Applied"],
  ["rejected_at", "Rejected", "", "The day it was marked Rejected in jobwatch: the email may have come earlier"],
  ["days", "Days", "num", "Days from applying to the day it was marked Rejected"],
  ["next", "Next step"], [null, "Sent", "col-sent"], [null, ""]];
// The columns for the applications listed: the rejection's two when one was rejected, and no Next step in a list where
// every one is over with no step or round to show.
function appColumns(listed) {
  const rejected = listed.some(a => a.status === "rejected");
  const next = !listed.every(a => isOverStatus(a.status) && !a.next_step && !a.rounds);
  return APP_COLUMNS.filter(([k]) => (rejected || k !== "rejected_at" && k !== "days") && (next || k !== "next"));
}
// A column picked for the first time starts with what is looked for first: the best score, the latest rejection.
const DOWN_FIRST = ["fit", "resume", "keywords", "rejected_at"];
// The column the table is ordered by. With a furthest stage under Rejected and no column picked: the latest ending first.
const tableSort = ended => ended && appView.sort === "next" ? { sort: "rejected_at", dir: -1 }
  : { sort: appView.sort, dir: appView.dir };

const rejectedDay = a => a.status === "rejected" ? localDay(a.status_at) : "";
function daysToReject(a) {
  const on = rejectedDay(a), n = on && a.applied_at ? dayDiff(on, a.applied_at.slice(0, 10)) : -1;
  return n >= 0 ? n : null;
}
// The share of the posting's keywords found, 0 to 1; null with no check or a posting that names none.
function keywordShare(a) {
  const f = a.ats && a.ats.score != null ? atsFigures(a.ats) : null;
  return f && f.total ? f.found / f.total : null;
}
// What a column sorts by for one application; null (no number) goes last whichever way the column is sorted.
const APP_VALUES = { fit: a => a.fit ?? null, resume: a => a.resume_score?.score ?? null, keywords: keywordShare,
  source: a => a.sources?.[0]?.label.toLowerCase() || null, rejected_at: a => a.status === "rejected" && a.status_at || null,
  days: daysToReject };

// The table's order: the column picked, either way (see tableSort).
function sortApps(apps, d, by = { sort: appView.sort, dir: appView.dir }) {
  const byNext = a => [a.place.move ? 0 : isEndedStatus(a.status) ? 2 : 1, (followOf(a) !== "hidden" && a.follow_up) || "9999", a.applied_at ? -Date.parse(a.applied_at) : 0];
  const value = APP_VALUES[by.sort];
  const key = {
    company: a => [a.company.toLowerCase()], title: a => [a.title.toLowerCase()],
    status: a => [d.stages.indexOf(a.status)], applied_at: a => [a.applied_at || ""], next: byNext }[by.sort]
    || (a => [value(a)]);
  const cmp = (x, y) => { for (let n = 0; n < x.length; n++) if (x[n] !== y[n]) return x[n] < y[n] ? -1 : 1; return 0; };
  const none = a => value && value(a) == null ? 1 : 0;
  return [...apps].sort((a, b) => none(a) - none(b) || (none(a) ? 0 : cmp(key(a), key(b)) * by.dir));
}

function appTable(rows, d, redraw, cols, by) {
  const head = h("tr", {}, cols.map(([k, label, cls, tip]) => k
    ? h("th", { class: cls, title: tip, "aria-sort": by.sort === k ? (by.dir > 0 ? "ascending" : "descending") : null },
      h("button", { class: "sort" + (by.sort === k ? " on" : ""), onclick: () => {
        appView.dir = by.sort === k ? -by.dir : DOWN_FIRST.includes(k) ? -1 : 1; appView.sort = k; appView.order = "";
        remember("apps.order", ""); redraw(); } },
        label, h("span", { class: "arrow" }, by.sort === k ? (by.dir > 0 ? "↑" : "↓") : "")))
    : h("th", { class: cls }, label)));
  return h("div", { class: "table-wrap apps-wrap" },
    h("table", { class: "apps" + (rows.every(a => isEndedStatus(a.status)) ? " all-ended" : "") },
      h("thead", {}, head), h("tbody", {}, rows.map(a => appRow(a, d, cols, redraw)))));
}
// The head row stays under the nav while the page scrolls; a table wider than its box scrolls inside it instead (as the
// Comps table does).
function stickAppsHead() {
  const wrap = document.querySelector(".apps-wrap");
  if (!wrap) return;
  // where the nav ends on screen: lower than its height where a strip sits over it (a demo, the dev page)
  wrap.style.setProperty("--under-nav", Math.round(document.querySelector("header").getBoundingClientRect().bottom) + "px");
  wrap.classList.toggle("hscroll", wrap.querySelector("table").offsetWidth > wrap.clientWidth + 1);
}
addEventListener("resize", () => requestAnimationFrame(stickAppsHead));

// The keyword pass of one application, worked out on this computer (no model) and kept with the job.
async function checkKeywords(a) {
  const r = await api("/api/ats?key=" + encodeURIComponent(a.key));
  a.ats = { ...r, at: new Date().toISOString(), older: false };
  if (r.score == null) a.gaps = { ...a.gaps, ats: { why: "The posting names no keywords." } };
  showAts(a.key, a.ats);
}
// A number the table doesn't have: a dash that says why, and the button for what can work it out (never run by itself).
function noNumber(gap, label, tip, run) {
  const why = gap?.why || "Not recorded.";
  const dash = h("span", { class: "tn none", title: why, "aria-label": why }, "–");
  if (gap?.offer && run) {
    const b = h("button", { class: "btn ghost small tn-do", type: "button", title: tip }, label);
    const err = h("div", { class: "small error tn-err", role: "alert" });
    b.onclick = async () => {
      const was = [...b.childNodes];
      b.disabled = true; fill(err);
      const stop = buttonBusy(b, "");
      try { await run(); stop(true); }
      catch (e) { stop(false); fill(err, e.message); }
      b.disabled = false; fill(b, was);
    };
    return [b, dash, err];  // the dash stays in line with the numbers above and below
  }
  return [dash];
}
// One of an application's three numbers as a table cell. The resume and keyword cells take a new result as the badges do
// (showAts, showResumeScore find them by data-docs).
function scoreCell(kind, a, d, redraw) {
  const box = h("span", { class: "tcell" + (kind === "fit" ? "" : " docscores"), "data-docs": kind === "fit" ? null : a.key });
  const fit = () => {
    if (a.fit == null) return noNumber(a.gaps?.fit, "Score", "Opens Score again, where you pick the model. Nothing is scored until you press the button there.",
      () => openRescore(a.key));
    const s = Math.round(a.fit);
    return h("span", { class: "tn " + fitClass(s), title: `Fit score ${s} out of 100` + (a.fit_info?.stale ? " (stale: made with an earlier resume or scorer)" : "") }, String(s));
  };
  const resume = () => {
    const rs = a.resume_score, gap = a.gaps?.resume;
    if (rs) return h("button", { class: "tn " + fitClass(rs.score), type: "button", "data-rscore": a.key,
      title: `Resume score ${rs.score}/100: ${rs.met} of ${rs.total} must-haves seen` + (rs.date ? `, scored ${fmtDay(rs.date)}` : "") +
        (rs.by ? ` by ${scorerName(rs.by)}` : "") + ". Click for the details.", onclick: () => openDetails(a.key) }, String(rs.score));
    if (gap?.running) {
      const clock = h("span", {});
      spinnerClock(clock, { short: true, key: "rscore:" + a.key, say: "Scoring", since: Date.parse(gap.since || "") || Date.now() });
      return h("span", { class: "tn-run", title: gap.why }, h("span", { class: "busy-spin", "aria-hidden": "true" }), clock);
    }
    return noNumber(gap, "Score", "Start resume-kit's score of the resume kept with this job, in the background: ten minutes or more, " +
      "with the scorer resume-kit uses, which may be a paid one.", async () => {
      await api("/api/resume-score", { key: a.key });
      a.gaps = { ...a.gaps, resume: { why: "Being scored now: it records itself when done. Reload to see it.", running: true, since: new Date().toISOString() } };
      redraw();
    });
  };
  const keywords = () => {
    if (keywordShare(a) == null) return noNumber(a.gaps?.ats, "Check", "Check the resume's text for the posting's keywords: on this computer, no model, nothing paid.",
      async () => { await checkKeywords(a); redraw(); });
    const f = atsFigures(a.ats), day = String(a.ats.at || "").slice(0, 10);
    return h("button", { class: "tn " + fitClass(a.ats.score), type: "button", "data-atsb": a.key,
      title: `Keyword pass: ${f.found} of the posting's ${f.total} real keywords in the resume's text` + (f.must[1] ? `, must-haves ${f.must[0]} of ${f.must[1]}` : "") +
        (day ? `, checked ${fmtDay(day)}` : "") + (a.ats.tailored === false ? ". It read your general resume: none is kept for this job" : "") +
        (a.ats.older ? ". Older: the posting or the resume has changed since" : "") + ". Click for the keyword pass.",
      onclick: () => { seenJob(a); openAts(a.key, a.ats); } },
      `${f.found} of ${f.total}`, a.ats.older ? h("small", {}, " older") : null);
  };
  const draw = () => fill(box, { fit, resume, keywords }[kind]());
  box.setAts = now => { if (kind === "keywords") { a.ats = now; draw(); } };
  box.setScore = now => { if (kind === "resume") { a.resume_score = now; draw(); } };
  draw();
  return box;
}

// The line above the table: how many are listed, the median of each number and how many lack it, and the keyword pass
// for all that can have one (on this computer, one after another, with a Stop).
const KEYWORD_RUN = { on: false, done: 0, total: 0, failed: 0, error: "", stop: false, since: 0, redraw: null, say: null };
function median(list) {
  const s = [...list].sort((x, y) => x - y), n = s.length;
  return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null;
}
async function runKeywordChecks(list) {
  Object.assign(KEYWORD_RUN, { on: true, done: 0, total: list.length, failed: 0, error: "", stop: false, since: Date.now() });
  KEYWORD_RUN.redraw();
  for (const a of list) {
    if (KEYWORD_RUN.stop) break;
    try { await checkKeywords(a); }
    catch (e) { KEYWORD_RUN.failed++; KEYWORD_RUN.error ||= `${a.company}: ${e.message}`; a.gaps = { ...a.gaps, ats: { why: e.message, offer: "check" } }; }
    KEYWORD_RUN.done++;
    KEYWORD_RUN.say?.();
  }
  KEYWORD_RUN.on = false;
  KEYWORD_RUN.redraw();
}
function appSummary(list, d, redraw) {
  KEYWORD_RUN.redraw = redraw;  // the list now on the page: a run going on reports there
  const part = (name, values, unit, lack) => {
    const have = values.filter(v => v != null), mid = median(have);
    return h("span", { class: "as-part" }, `Median ${name} `, h("b", {}, mid == null ? "–" : `${Math.round(mid)}${unit}`),
      lack && have.length < values.length ? h("span", { class: "muted" }, ` · ${values.length - have.length} lack it`) : null);
  };
  const rejected = list.filter(a => a.status === "rejected"), days = rejected.map(daysToReject);
  const can = list.filter(a => a.gaps?.ats?.offer === "check" && keywordShare(a) == null);
  let run = null;
  if (KEYWORD_RUN.on) {
    const words = h("span", {}), clock = h("span", {});
    KEYWORD_RUN.say = () => fill(words, `Checking keywords: ${KEYWORD_RUN.done} of ${KEYWORD_RUN.total} done`);
    KEYWORD_RUN.say();
    spinnerClock(clock, { short: true, key: "keyword-run", say: "Checking keywords", since: KEYWORD_RUN.since });
    run = h("span", { class: "as-run", role: "status" }, h("span", { class: "busy-spin", "aria-hidden": "true" }), words, clock,
      h("button", { class: "btn ghost small", type: "button", onclick: e => { KEYWORD_RUN.stop = true; e.currentTarget.disabled = true; } }, "Stop"));
  } else if (can.length) {
    run = h("button", { class: "btn small as-check", type: "button", onclick: () => runKeywordChecks(can),
      title: "Reads each resume's text for its posting's keywords, one after another: on this computer, no model, nothing paid. " +
        "Where no resume is kept for a job, your general one is read, and the cell says so." },
      icon("search", 13), `Check keywords for ${can.length}`);
  }
  return h("div", { class: "app-sum" },
    h("span", { class: "as-part" }, h("b", {}, String(list.length)), list.length === 1 ? " application" : " applications"),
    part("fit", list.map(a => a.fit ?? null), "", true),
    part("resume score", list.map(a => a.resume_score?.score ?? null), "", true),
    part("keywords found", list.map(a => { const s = keywordShare(a); return s == null ? null : 100 * s; }), "%", true),
    rejected.length ? part("days to rejection", days, "", false) : null,
    run,
    !KEYWORD_RUN.on && KEYWORD_RUN.failed ? h("span", { class: "small error", role: "alert" },
      `${KEYWORD_RUN.failed} couldn't be checked. ${KEYWORD_RUN.error}`) : null);
}

function appRow(a, d, cols = appColumns([a]), redraw = render) {
  const tr = h("tr", { id: "job-" + a.key, class: (isEndedStatus(a.status) ? "ended" : "") + (freshDue(a) ? " due" : ""), style: `--sc:var(--s-${a.status})` });
  const stage = stageSelect(a.status, d.stages);
  stage.className = "stage";
  stage.onchange = () => changeStage(a, d, stage);
  const reach = showsReach() && a.reached ? (d.reach_stages || []).find(s => s.id === a.reached.stage) : null;
  const dash = why => h("span", { class: "tn none", title: why, "aria-label": why }, "–");
  const cells = {
    company: () => h("td", { class: "co" }, h("div", { class: "co-cell" }, monogram(a.company, true), h("b", {}, a.company))),
    title: () => h("td", { class: "role" }, [a.url ? jobTitleLink(a, null) : a.title, " ", altLink(a)], postedAs(a), h("div", { class: "small" }, cardPay(a))),
    status: () => h("td", {}, stage, reach ? h("div", { class: "muted small", title: a.reached.evidence.join("\n") }, `Furthest: ${reach.label}`) : null),
    fit: () => h("td", { class: "num" }, scoreCell("fit", a, d, redraw)),
    resume: () => h("td", { class: "num" }, scoreCell("resume", a, d, redraw)),
    keywords: () => h("td", { class: "num" }, scoreCell("keywords", a, d, redraw)),
    source: () => h("td", { class: "src-cell" }, originLine(a) || dash("Where it came from isn't recorded.")),
    applied_at: () => h("td", { class: "nowrap" }, a.applied_at ? [fmtDay(a.applied_at, d.today), h("div", { class: "muted small" }, relDay(a.applied_at, d.today))]
      : dash("No application day is recorded.")),
    rejected_at: () => h("td", { class: "nowrap" }, rejectedDay(a) ? fmtDay(rejectedDay(a), d.today)
      : dash(a.status === "rejected" ? "No day is recorded for the rejection." : "Not rejected.")),
    days: () => h("td", { class: "num" }, daysToReject(a) != null ? h("span", { class: "tn plain", title: "Days from applying to the day it was marked Rejected" }, String(daysToReject(a)))
      : dash(a.status !== "rejected" ? "Not rejected." : !a.applied_at ? "No application day is recorded."
        : !rejectedDay(a) ? "No day is recorded for the rejection." : "The rejection is dated before the application.")),
    next: () => h("td", { class: "next-cell" }, nextLine(a, d.today) || h("span", { class: "muted" }, "—"),
      roundsChip(a.rounds, { open: () => openDetails(a.key), hint: "Click for the details and timeline" }),
      a.quiet ? h("div", { class: "muted small" }, `quiet ${a.quiet.days} days`) : null),
    Sent: () => h("td", { class: "col-sent" }, sentChip(a)),
    "": () => h("td", { class: "acts nowrap" }, d.reminders && !isOverStatus(a.status) ? bellButton(a) : null,
      h("button", { class: "btn ghost", onclick: edit, title: "Edit next step, follow-up and notes" }, icon("pencil", 13)),
      detailsButton(a)),
  };
  const view = () => fill(tr, cols.map(([k, label]) => cells[k ?? label]()));
  const edit = () => {
    const f = trackFields(a);
    fill(tr, h("td", { colspan: cols.length, class: "editing" },
      h("h3", {}, `${a.company}: ${a.title}`), f.el,
      h("div", { class: "row actions" },
        h("button", { class: "btn primary", onclick: async () => {
          try { await api("/api/track", { key: a.key, ...f.values() }); render(); } catch (e) { toast(e.message); }
        } }, "Save"),
        h("button", { class: "btn", onclick: view }, "Cancel"))));
  };
  view();
  return tr;
}

function isEndedStatus(s) { return s === "rejected" || s === "withdrawn" || s === "closed"; }
// Over for good (rejected, withdrawn): no next step, follow-up day, bell or rounds to come. Closed by company isn't: its interview can still stand.
function isOverStatus(s) { return s === "rejected" || s === "withdrawn"; }

// A job's card on the page being shown (a Today or Queue card, an Applications card), scrolled to and pinged; false
// when there is none on this page.
function jumpToCard(key) {
  const card = document.getElementById("job-" + key) || [...document.querySelectorAll(".card.app")].find(c => c.dataset.key === key);
  if (!card) return false;
  card.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "center" });
  card.classList.remove("ping"); void card.offsetWidth; card.classList.add("ping");
  return true;
}

// Which tab a job's card is on, by its status: Today (new, shown), Queue, Applications (every stage and the ended
// ones). A skipped or snoozed job has no card: its details open.
const CARD_TAB = { new: "today", shown: "today", queued: "queue", applied: "applied", screening: "applied",
  interviewing: "applied", offer: "applied", rejected: "applied", withdrawn: "applied", closed: "applied" };
const TAB_NAMES = { today: "Today", queue: "Queue", applied: "Applications" };

// Open a job from where it is named (an Activity row: {key, status}): its card on its tab, scrolled to and pinged;
// its details when it has no card, or the tab doesn't list it (Today's filters hide it, say).
async function openJobCard(ref) {
  const name = CARD_TAB[ref.status];
  if (!name) return openDetails(ref.key);
  if (tab !== name) await go(name);
  for (let i = 0; i < 15; i++) {  // a tab draws its cards a moment after its data arrives
    if (jumpToCard(ref.key)) return;
    await new Promise(r => setTimeout(r, 100));
  }
  openDetails(ref.key);
}

// Postings of your applications and queued jobs that were taken down, kept until cleared (see closed_notice.py):
// each links to its card (or its details when the card isn't on this page), with a Got it button that only hides
// the notice, and a "live" marker on an application still in process.
function closedStrip(d) {
  const list = d.closed_notices || [];
  if (!list.length) return null;
  const go = n => { if (!jumpToCard(n.key)) openDetails(n.key); };
  const clear = async body => { try { await api("/api/closed/dismiss", body); render(); } catch (e) { toast(e.message); } };
  // Closed by company (an applied application) and Skip (a queued job) change the status, so each asks inline first
  // and is undoable for 8 seconds; a live application (screening, interviewing, offer) only gets "Got it".
  const act = async (action, body) => {
    try {
      const r = await api("/api/closed/act", { action, ...body });
      toast(action === "skip" ? "Skipped." : `${r.done === 1 ? "1 application" : r.done + " applications"} marked closed by the company.`,
        async () => { await api("/api/closed/undo", { undo: r.undo }); render(); }, "onward", "Undo", 8000);
      render();
    } catch (e) { toast(e.message); }
  };
  const BUTTON = { close: "Closed by company", skip: "Skip" };
  const ASK = { close: "Mark this application Closed by company? You can change the status back.",
    skip: "Skip this job? You can change the status back." };
  const applied = list.filter(n => n.action === "close");
  const el = h("div", { class: "closed-strip", role: "region", "aria-label": "Closed postings" });
  let asking = null;  // a row's key, or "all", waiting on its inline confirm
  const confirm = (text, yes, no) => h("span", { class: "cs-confirm" }, h("span", { class: "small" }, text),
    h("button", { class: "btn primary", onclick: yes }, "Yes"), h("button", { class: "btn ghost", onclick: no }, "Cancel"));
  const draw = () => fill(el,
    h("div", { class: "cs-head" }, h("b", {}, `Closed postings (${list.length})`),
      h("span", { class: "small muted" }, "taken down by the company since you last looked"), h("span", { class: "spacer" }),
      asking === "all" ? confirm(`Mark ${applied.length} application${applied.length === 1 ? "" : "s"} Closed by company? You can change the status back.`,
        () => act("close", { all: true }), () => { asking = null; draw(); })
        : applied.length > 1 ? h("button", { class: "btn ghost", onclick: () => { asking = "all"; draw(); },
          title: "Marks every applied application in this list Closed by company. Screening and interviewing ones are left alone." },
          "Closed by company, all applied") : null,
      list.length > 1 && asking !== "all" ? h("button", { class: "btn ghost", title: "Clears these notices. Your applications stay tracked.",
        onclick: () => clear({ all: true }) }, "Got it, all") : null),
    h("div", { class: "small muted cs-note" }, "Clearing a notice only hides it here. Nothing is removed or changed in your applications."),
    list.map(n => h("div", { class: "cs-row" },
      h("span", { class: "cs-what", title: `${n.company}: ${n.title}` },
        h("a", { onclick: () => go(n) }, `${n.company}: ${n.title}`)),
      LIVE_STAGES.includes(n.status) ? h("span", { class: "cs-live", title: "This application is still in process: a closed posting is not a rejection." }, "live") : null,
      h("span", { class: "cs-meta" }, `${n.application ? STAGE_NAMES[n.status] || n.status : "queued"} · closed ${fmtDay(n.day, d.today)}`),
      originLine(n),
      asking === n.key ? confirm(ASK[n.action], () => act(n.action, { key: n.key }), () => { asking = null; draw(); }) : [
        n.action ? h("button", { class: "btn ghost", onclick: () => { asking = n.key; draw(); },
          title: n.action === "skip" ? "Skip this queued job: its posting is gone." : "The company took the posting down: mark the application Closed by company." },
          BUTTON[n.action]) : null,
        h("button", { class: "btn ghost", title: "Clears this notice. The application stays tracked.",
          onclick: () => clear({ key: n.key }) }, "Got it")])));
  draw();
  return el;
}
const LIVE_STAGES = ["screening", "interviewing"];

// A stage picked on a card or a table row: save it, cheer the good news, offer an undo.
async function changeStage(a, d, stage) {
  const before = a.status;
  try {
    const to = stage.value;
    await api("/api/track", { key: a.key, status: to });
    const forward = d.stages.indexOf(to) > d.stages.indexOf(before) && !isEndedStatus(to);
    toast(stageWords(a.company, to), async () => { await api("/api/track", { key: a.key, status: before }); render(); },
      TONES[to]);
    if (to === "offer") { confetti(null, { count: 220, power: 1.4 }); setTimeout(() => confetti(stage, { count: 80 }), 350); }
    else if (forward) confetti(stage, { count: 70, power: .8 });
    render();
  } catch (e) { toast(e.message); stage.value = before; }
}

function stageSelect(value, stages) {
  const sel = h("select", {}, stages.map(s => h("option", { value: s }, STAGE_NAMES[s])));
  sel.value = value;
  return sel;
}

// How an application's follow-up day relates to its next scheduled round (report.follow_kind, said by the server): "" for
// none, "hidden" before the round (shown nowhere: you are about to meet them), "after_round" after it, "plain" otherwise.
const followOf = a => a.place?.follow ?? a.follow ?? (a.follow_up ? "plain" : "");
const FOLLOW_TIP = "The day to check in if you haven't heard back.";
const FOLLOW_AFTER_TIP = "The day to check in after the round, if you haven't heard back.";
// The follow-up day's words, never a bare date: "Follow up Dec 3 · tomorrow" or "Follow up Dec 14 · after the round"
// (appstatus.follow_text says the same on the server). The card's field says the part after "Follow up".
const followWhen = (a, today) => `${fmtDay(a.follow_up, today)} · ${followOf(a) === "after_round" ? "after the round" : relDay(a.follow_up, today)}`;
const followWords = (a, today) => `Follow up ${followWhen(a, today)}`;
const followTip = a => followOf(a) === "after_round" ? FOLLOW_AFTER_TIP : FOLLOW_TIP;
function nextLine(a, today) {
  if (isOverStatus(a.status) || (!a.next_step && !a.follow_up)) return null;  // a rejected or withdrawn application has no next step or follow-up day
  const shown = a.follow_up && followOf(a) !== "hidden";  // a follow-up day before the next round is not shown at all
  if (!a.next_step && !shown) return null;
  const n = shown ? dayDiff(a.follow_up, today) : null;
  const urgency = n === null || parked(a) ? "" : n < 0 ? "late" : n === 0 ? "now" : n <= 3 && followOf(a) !== "after_round" ? "soon" : "";  // a parked one has no prompt
  return h("div", { class: "next " + urgency },
    a.next_step ? h("span", { class: "what" }, a.next_step) : null,
    shown ? h("span", { class: "when-chip", title: followTip(a) }, icon("calendar", 12), followWords(a, today)) : null);
}

// Whether the application cards show how far each got: a furthest stage is picked under Rejected.
function showsReach() { return appView.chip === "rejected" && !!appView.sub && appView.sub !== "none"; }

// Why an application is on you, in one line (the server's place.move): a round to prep, a follow-up due, a reply to send.
function moveLine(a) {
  const m = a.place && a.place.move;
  return m ? h("div", { class: "move-line", style: `--sc:${MOVE_COLORS[m.kind]}`,
    title: "Your move. It is also counted once in its Open chip." }, h("i", { class: "dot" }), h("b", {}, "Your move"), h("span", {}, m.text)) : null;
}

// Under an ended application when a furthest stage is picked under Rejected: the furthest stage, when it ended, the
// evidence as small chips ("rounds done: recruiter screen 11/12, technical 11/20"), and a button to its rounds
// timeline (the Details dialog).
function reachedBlock(a, d) {
  const r = a.reached;
  if (!r) return null;
  const known = !["unknown"].includes(r.stage), stage = (d.reach_stages || []).find(s => s.id === r.stage);
  return h("div", { class: "reached", style: `--sc:${known ? roundLook(r.stage === "other" ? "" : r.stage)[1] : "var(--muted)"}` },
    h("span", { class: "sp", title: stage ? stage.help : "The furthest stage the evidence below names" }, h("i", { class: "dot" }),
      `Furthest: ${stage ? stage.label : r.stage}`),
    a.status_at ? h("span", { class: "ev when", title: "The day it was marked " + (STAGE_NAMES[a.status] || a.status) },
      `${STAGE_NAMES[a.status] || a.status} ${fmtDay(localDay(a.status_at), d.today)}`) : null,
    r.evidence.map(e => h("span", { class: "ev" }, e)),
    h("button", { class: "btn ghost small", title: "Open the rounds timeline: add or fix a round", onclick: () => openDetails(a.key) },
      icon("calendar", 13), "Timeline"));
}
// -- The fields of an application card (cardfields.py builds them on the server from the structured rounds): the NEXT EVENT
// block (what, when, how, and a live "tomorrow" chip), then a grid of labelled fields (With, Prep, Previous round, Follow up, Pay,
// Progress), each with its own icon and colour and left out when it has no data. The notes are not on the card: a Notes button
// opens them as a dated timeline in a large dialog (openNotes).
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
function weekdayOf(day) { const [y, m, d] = day.split("-").map(Number); return WEEKDAYS[new Date(y, m - 1, d).getDay()]; }
// 15:00 as "3:00 PM"; meridiem false leaves the AM/PM off ("3:00").
function clock12(t, meridiem = true) {
  const [hh, mm] = t.split(":").map(Number);
  return `${hh % 12 || 12}:${String(mm).padStart(2, "0")}` + (meridiem ? (hh < 12 ? " AM" : " PM") : "");
}
// "3:00–3:45 PM" (the AM/PM said once when both ends share it), or "3:00 PM" when the length is unknown.
function timeRange(t, minutes) {
  if (!t) return "";
  if (!minutes) return clock12(t);
  const [hh, mm] = t.split(":").map(Number), end = (hh * 60 + mm + minutes) % 1440;
  const stop = `${String(Math.floor(end / 60)).padStart(2, "0")}:${String(end % 60).padStart(2, "0")}`;
  return (hh < 12) === (Math.floor(end / 60) < 12) ? `${clock12(t, false)}–${clock12(stop)}` : `${clock12(t)}–${clock12(stop)}`;
}
const HOW_ICON = { Phone: "phone", Onsite: "pin" };  // every other way is a video call
const howIcon = how => HOW_ICON[how] || "video";
// How far off an event is, in words, and whether it is close: today and tomorrow pulse, up to two days out is amber.
function eventRel(ev, today) {
  if (!ev.day) return { text: "date not set", n: null };
  const n = dayDiff(ev.day, today);
  const text = n === 0 ? (ev.time ? `today ${clock12(ev.time)}` : "today") : relDay(ev.day, today);
  return { text, n };
}
function eventBlock(a, d) {
  const c = a.card || {}, ev = c.event;
  if (!ev && !c.step) return null;
  if (!ev) return h("div", { class: "ev plain", "data-field": "step" }, h("span", { class: "ev-ico" }, icon("arrow", 20)),
    h("div", { class: "ev-main" }, h("div", { class: "ev-label" }, "Next step"),
      h("div", { class: "ev-what clamp2", title: c.step }, c.step)));
  const { text, n } = eventRel(ev, d.today), close = n !== null && n >= 0 && n <= 2;
  return h("div", { class: "ev" + (close ? " close" : ""), "data-field": "event" }, h("span", { class: "ev-ico" }, icon("calendar", 20)),
    h("div", { class: "ev-main" }, h("div", { class: "ev-label" }, "Next event"),
      h("div", { class: "ev-what" }, h("b", {}, ev.what),
        ev.final ? h("span", { class: "ev-final" + (ev.day ? "" : " unbooked"), "data-final": "1", title: "Flagged as the last round of the process" }, icon("flag", 12), "Final round") : null,
        ev.how ? h("span", { class: "ev-how", title: `Held by ${ev.how.toLowerCase()}` }, icon(howIcon(ev.how), 13), ev.how) : null),
      h("div", { class: "ev-when" },
        ev.day ? h("span", { class: "ev-day" }, `${weekdayOf(ev.day)} ${fmtDay(ev.day, d.today)}` + (ev.time ? ` · ${timeRange(ev.time, ev.length)}` : ""))
          : h("span", { class: "ev-day muted" }, "Date not set yet"),
        n !== null ? h("span", { class: "ev-rel" + (close ? " soon" : "") + (n === 0 || n === 1 ? " pulse" : ""),
          title: ev.day ? `${weekdayOf(ev.day)} ${fmtDay(ev.day, d.today)}` : "" }, text) : null),
      c.step ? h("div", { class: "ev-sub clamp2", title: c.step }, h("b", {}, "Next step "), c.step) : null));
}
// One person at the next event, on a line of their own (cardfields.who_list): the name linked to their LinkedIn profile when
// jobwatch knows it, else to a LinkedIn people search for the name and company (the tooltip says which), the role muted after the
// name and a trailing tag ("coordinating") as a small muted chip. Text that is no name is shown as it was written, unlinked.
function personLine(p) {
  const rest = [p.role ? h("span", { class: "cpl-role" }, p.role) : null, p.tag ? h("span", { class: "cpl-tag" }, p.tag) : null];
  if (!p.name) return h("div", { class: "cpl", "data-person": "" }, h("span", { class: "cpl-name" }, p.text));
  const profile = p.kind === "profile";
  return h("div", { class: "cpl", "data-person": p.name }, h("a", { class: "cpl-name fl-link", href: p.url, target: "_blank", rel: "noopener noreferrer",
    "data-link": p.kind, onclick: e => e.stopPropagation(),
    title: profile ? `Open ${p.name}'s LinkedIn profile in a new tab` : `Search LinkedIn for ${p.name} in a new tab: no profile link is saved for them` },
    p.name, h("span", { class: "cpl-li" }, icon("linkedin", 12))), ...rest);
}
// The pay on a card, one fact a line (cardfields.pay_lines): a small icon and label chip, then the figure. Only the lines that have
// a figure come from the server; the by-the-year lines end in the bold total a year. What was typed stays in Comps.
// Cash first: at a private company the bold line is Cash a year, the equity under it is paper (it can't be sold yet) and
// With paper equity is quieter still. Where nobody said whether the company is public or private, its equity line asks once.
const PAY_ICONS = { published: "building", told: "chat", asked: "target", offered: "badge", base: "banknote", bonus: "award",
  equity: "pie", signon: "gift", total: "trendup", paper: "layers" };
function payLines(lines, a) {
  const yearly = lines.findIndex(l => ["base", "bonus", "equity", "signon", "total"].includes(l.key));
  return h("div", { class: "cpay fl-val" }, lines.flatMap((l, i) => [h("div", { class: "cpay-line" + (l.bold ? " total" : "") +
    (l.paper ? " paper" : "") + (l.quiet ? " quiet" : "") + (i === yearly && i > 0 ? " first-year" : ""),
    "data-line": l.key }, h("span", { class: "cpay-chip", title: l.tip || l.label }, icon(PAY_ICONS[l.key] || "dollar", 12), l.label),
    h("span", { class: "cpay-val", title: l.tip || "" }, l.text, l.paper ? h("span", { class: "cpay-why" }, "paper: can't sell yet") : null)),
    l.ask && a ? listingAsk(a) : null]));
}
// Public or private? Set once for the company (its health), so its equity is counted as cash or kept apart as paper.
function listingAsk(a) {
  const set = listing => async () => {
    await api("/api/health", { company: a.company, listing });
    toast(`${a.company}: kept as ${listing}.`, async () => {
      try { await api("/api/health", { company: a.company, listing: "" }); render(); } catch (e) { toast(e.message); }
    }, "win", "Undo", 8000);
    render();
  };
  return h("div", { class: "cpay-ask", "data-ask": "listing",
    title: "A private company's equity is paper: its shares can't be sold yet, so it stays out of the cash a year. Set once per company." },
    icon("info", 12), "Public or private?",
    onceButton({ class: "btn small", title: `${a.company} is a public company: its equity counts in the total` }, "Public", set("public")),
    onceButton({ class: "btn small", title: `${a.company} is a private company: its equity is shown apart, as paper` }, "Private", set("private")));
}
// One labelled field: a tinted icon chip, a small label over the value. The pay spans the card's whole width.
const fieldBox = (id, ico, label, ...value) => h("div", { class: "fld" + (id === "pay" ? " wide" : ""), "data-field": id },
  h("span", { class: "fl-ico" }, icon(ico, 14)), h("div", { class: "fl-body" }, h("div", { class: "fl-label" }, label), ...value));
// A follow-up that is due, finished in a click: a dated line in the notes, then, in the field itself, when to check in
// next (in a week, a day you pick, or not at all). Undo (there and in the toast) takes the whole thing back.
function followDone(a) {
  // an action, not a status: an empty circle and a neutral outline until it is done; the green tick comes after
  const button = onceButton({ class: "btn small follow-done", title: "Mark done: notes that you followed up today, then asks when to check in again" },
    [icon("circle", 12), "Mark done"], async () => {
      const done = await api("/api/followup/done", { key: a.key });
      const undo = async () => {
        try { await api("/api/followup/undo", { key: a.key, ...done }); render(); } catch (e) { toast(e.message); }
      };
      const next = async (follow_up, words) => {
        await api("/api/track", { key: a.key, follow_up });
        toast(`${a.company}: ${words}.`, undo, "win", "Undo", 8000);
        render();
      };
      const body = button.closest(".fl-body");
      body.parentElement.classList.add("wide");  // the question and its answers get the card's whole width
      const choose =() => fill(body, h("div", { class: "fl-label" }, "Follow up"),
        h("div", { class: "fl-val follow-noted", role: "status" }, icon("check", 13), "Done, noted today. Next one?"),
        h("div", { class: "follow-next" },
          onceButton({ class: "btn small primary" }, "In a week", () => next("+7", "next follow-up in a week")),
          h("button", { class: "btn small", type: "button", onclick: pick }, "Pick a date…"),
          h("button", { class: "btn small ghost", type: "button", title: "No next follow-up",
            onclick: () => { toast(`${a.company}: follow-up done, none next.`, undo, "win", "Undo", 8000); render(); } }, "None"),
          onceButton({ class: "btn small ghost", title: "Not done after all: put the follow-up back" }, "Undo", undo)));
      const pick = () => {
        const when = h("input", { type: "date", "aria-label": "Next follow-up day" }), pad = n => String(n).padStart(2, "0");
        const iso = x => `${x.getFullYear()}-${pad(x.getMonth() + 1)}-${pad(x.getDate())}`;
        when.min = iso(new Date()); when.value = iso(new Date(Date.now() + 7 * 86400000));
        const set = onceButton({ class: "btn small primary" }, "Set", async () => {
          if (!when.value) return toast("Pick a day first.");
          await next(when.value, `next follow-up ${fmtDay(when.value, todayIso())}`);
        });
        when.onkeydown = e => { if (e.key === "Enter") set.click(); if (e.key === "Escape") choose(); };
        fill(body.querySelector(".follow-next"), when, set, h("button", { class: "btn small ghost", type: "button", onclick: choose }, "Back"));
        when.focus();
      };
      choose();
      body.querySelector(".follow-next button").focus({ preventScroll: true });
      toast(`${a.company}: follow-up done, noted today.`, undo, "win", "Undo", 8000);
      refreshQueueCount();
    });
  return button;
}
// `finish`: a due follow-up gets its Done button (the cards; the notes dialog only shows it).
function fieldGrid(a, d, { finish = false } = {}) {
  const c = a.card || {}, boxes = [];
  if (c.with?.length) boxes.push(fieldBox("with", "users", "With", h("div", { class: "fl-val fl-people" }, c.with.map(personLine))));
  if (c.prep) boxes.push(fieldBox("prep", "file", "Prep", h("div", { class: "fl-val" },
    // the sheet written for the next round (the Next event's), a menu of those that could be its, or that it has none yet
    // (then the other rounds' sheets sit in a menu of their own, never as the field's link)
    c.prep.sheet && d.sheets_base ? h("a", { class: "fl-link", href: d.sheets_base + encodeURIComponent(c.prep.sheet), target: "_blank", rel: "noopener",
      title: `Opens "${c.prep.title || c.prep.sheet}" in a new tab` + (c.prep.why ? ` (${c.prep.why})` : "") + ": the drill clips and the practice page are linked at its top",
      onclick: e => e.stopPropagation() }, c.prep.title || c.prep.sheet.replace(/\.html?$/i, ""))
      : !c.prep.sheet && c.prep.choices?.length && d.sheets_base ? sheetMenu(c.prep.choices, d.sheets_base, { cls: "fl-link fl-menu", label: "Choose a sheet ▾",
        title: `${c.prep.choices.length} prep sheets could be the next round's and nothing tells them apart: "${c.prep.choices.map(s => s.title).join('", "')}"` })
      : c.prep.missing ? [h("div", { class: "fl-none", title: sheetHow(c.prep.hint) }, "No prep sheet for this round yet"),
        d.sheets_base ? earlierSheets(c.prep.earlier, c.prep.earlier_label, d.sheets_base, "fl-link fl-menu") : null]
      : null,
    c.prep.note ? h("div", { class: "fl-sub clamp2", title: c.prep.note }, c.prep.note) : null)));
  if (c.last) boxes.push(fieldBox("last", "check", "Previous round", h("div", { class: "fl-val" }, h("b", {}, c.last.what),
    c.last.day ? ` · ${fmtDay(c.last.day, d.today)}` : "", c.last.outcome ? h("div", { class: "fl-sub clamp2", title: c.last.outcome }, c.last.outcome) : null)));
  if (c.follow) {
    const n = dayDiff(c.follow.day, d.today), late = n < 0 && !parked(a) ? " late" : n === 0 && !parked(a) ? " now" : "";
    boxes.push(fieldBox("follow", "clock", "Follow up", h("div", { class: "follow-row" },
      h("div", { class: "fl-val" + late, title: `${followWords(a, d.today)}. ${followTip(a)}` },
        followWhen({ ...a, follow_up: c.follow.day, place: { follow: c.follow.kind } }, d.today)),
      finish && n <= 0 ? followDone(a) : null)));
  }
  if (c.pay?.length) boxes.push(fieldBox("pay", "dollar", "Pay", payLines(c.pay, a)));
  if (a.rounds?.chip) boxes.push(h("div", { class: "fld wide", "data-field": "progress" }, h("span", { class: "fl-ico" }, icon("layers", 14)),
    h("div", { class: "fl-body" }, h("div", { class: "fl-label" }, "Progress"),
      // the bubble says "2 done · next: round 3": what and when it is are the Next event block's
      roundsChip(a.rounds, { when: false, open: () => openDetails(a.key), hint: "Click for the details and timeline" }))));
  return boxes.length ? h("div", { class: "cfields" }, boxes) : null;
}
// Notes: hidden on the card. The button (with the number of dated entries) opens a large dialog with the note as a dated timeline,
// newest first; the arrows step to the next application with a note ("3 of 12"), Esc closes and focus returns to the button.
const noteButtons = new Map();
let noteShown = [];  // the applications with notes in the list now: what the dialog's arrows step through
function notesButton(a, d) {
  if (!a.note) return null;
  const b = h("button", { class: "btn ghost notes-btn", type: "button", "aria-haspopup": "dialog",
    title: "Read the notes as a timeline, newest first", onclick: () => openNotes(a, d) }, icon("note", 14), "Notes",
    a.note_count ? h("span", { class: "nb", "aria-label": `${a.note_count} dated entries` }, String(a.note_count)) : null);
  noteButtons.set(a.key, b);
  return b;
}
function notesTimeline(a, d) {
  const entries = a.note_entries || [];
  return entries.length ? h("ol", { class: "note-tl" }, entries.map(e => h("li", { class: "nt" },
    h("span", { class: "nd" + (e.label ? "" : " undated"), title: e.day ? relDay(e.day, d.today) : "" }, e.day ? fmtDay(e.day, d.today) : e.label || "Undated"),
    h("div", { class: "nt-text" }, e.text))))
    : h("p", { class: "muted" }, "No notes yet.");
}
function openNotes(a, d) {
  const list = noteShown.some(x => x.key === a.key) ? noteShown : [a];
  refFrame(list.length, list.findIndex(x => x.key === a.key), { noun: "application", back: i => noteButtons.get(list[i].key),
    draw: (i, put, head) => {
      const x = list[i], ev = eventBlock(x, d), fl = fieldGrid(x, d);
      put(`Notes: ${x.company}, ${x.title}`, head(monogram(x.company), x.company, `${x.title} · ${stageLabel(x.status)}`),
        h("div", { class: "rk-body notes-body" },
          h("div", { class: "rk-col" }, h("div", { class: "rk-card" }, h("h4", { class: "rk-h" }, "Where it stands"),
            ev, fl, ev || fl ? null : h("p", { class: "muted small" }, "Nothing scheduled."))),
          h("div", { class: "rk-col" }, h("div", { class: "rk-card" }, h("h4", { class: "rk-h" }, "Notes, newest first"), notesTimeline(x, d)))));
    } });
}
function appCard(a, d, i = 0) {
  const card = h("div", { class: "card app" + (isEndedStatus(a.status) ? " ended" : "") + (showsReach() ? " reached-card" : ""), "data-key": a.key,
    style: `--sc:var(--s-${a.status});--i:${Math.min(i, 12)}` });
  const stage = stageSelect(a.status, d.stages);
  stage.className = "stage";
  stage.onchange = () => changeStage(a, d, stage);
  const closedOn = a.closed ? fmtDay(a.closed_day || localDay(a.closed), d.today) : "";
  const facts = [a.snoozed_until ? h("span", { class: "badge snooze", title: "Not counted as quiet until then" },
      `Snoozed until ${fmtDay(a.snoozed_until, d.today)}`) : null,
    a.closed_new ? h("button", { class: "badge closed-new", title: "The posting was taken down since you last looked. Click to clear this notice: the application stays tracked.",
      onclick: async () => { try { await api("/api/closed/dismiss", { key: a.key }); render(); } catch (e) { toast(e.message); } } },
      `closed ${closedOn}`) : null,
    cardPay(a),
    closedState(a) === "closed" ? `posting closed ${closedOn}` : closedState(a) === "checking" ? h("span", { class: "badge checking",
      title: "Found closed once. jobwatch looks again before calling it closed." }, "checking") : null].filter(Boolean);
  const view = () => { const [draftBtn, draftBox] = isEndedStatus(a.status) ? [null, null] : followupButton(a); fill(card,
    monogram(a.company, true),
    h("div", { class: "app-body" },
      h("div", { class: "app-head" },
        h("div", {},
          a.url ? jobTitleLink(a, "title") : h("span", { class: "title", style: "font-weight:700;font-size:17px" }, a.title),
          h("div", { class: "meta" }, h("b", {}, a.company), facts.map(f => [h("span", { class: "sep" }, "·"), f]),
            altLink(a) ? [h("span", { class: "sep" }, "·"), altLink(a)] : null),
          a.posted_as ? h("div", { class: "posted-line" }, postedAs(a)) : null,
          originLine(a)),
        stage,
        // the same fit ring a job card has (fitBox: tooltip, stale mark, score again), or its empty ring when not scored
        fitBox(a.fit_info, a.key) || noFitBox(a)),
      moveLine(a), eventBlock(a, d), fieldGrid(a, d, { finish: true }), showsReach() ? reachedBlock(a, d) : null,
      a.quiet ? quietBar(a, d) : null,
      h("div", { class: "app-foot" },
        h("span", { class: "when" }, a.applied_at ? `Applied ${fmtDay(a.applied_at, d.today)} · ${relDay(a.applied_at, d.today)}` : ""),
        h("div", { class: "acts" }, notesButton(a, d), sentChip(a), appDocs(a), d.reminders && !isOverStatus(a.status) ? bellButton(a) : null, draftBtn,
          // an application whose posting text was never read (or is gone) can read it from its link, as Today's cards do
          a.url && a.has_text === false ? postingControls(a, () => render()) : null,
          h("button", { class: "btn ghost", onclick: edit }, icon("pencil", 13), "Edit"),
          detailsButton(a))),
      draftBox)); };
  const edit = () => {
    const f = trackFields(a);
    fill(card, h("div", { class: "full" },
      h("h3", {}, `${a.company}: ${a.title}`), f.el,
      h("div", { class: "row actions" },
        h("button", { class: "btn primary", onclick: async () => {
          try { await api("/api/track", { key: a.key, ...f.values() }); render(); } catch (e) { toast(e.message); }
        } }, "Save"),
        h("button", { class: "btn", onclick: view }, "Cancel"))));
  };
  view();
  return card;
}

// The bell on an application card (only when the watchlist has follow_ups: reminders): a popover for a one-off
// Apple Reminders reminder, with a title ("Company: "), a day and time and an optional note.
function bellButton(a) {
  const wrap = h("span", { class: "bell-wrap" });
  const close = () => { wrap.querySelector(".bell-pop")?.remove(); document.removeEventListener("click", away, true); };
  const away = e => { if (!wrap.contains(e.target)) close(); };
  const open = () => {
    if (wrap.querySelector(".bell-pop")) return close();
    const title = h("input", { type: "text" }); title.value = `${a.company}: `;
    const soon = new Date(Date.now() + 86400000), pad = n => String(n).padStart(2, "0");
    const when = h("input", { type: "datetime-local" });
    when.value = `${soon.getFullYear()}-${pad(soon.getMonth() + 1)}-${pad(soon.getDate())}T09:00`;
    const note = h("textarea", { rows: 2, placeholder: "Optional note" });
    const save = async () => {
      try {
        await api("/api/remind", { key: a.key, title: title.value, due: when.value, note: note.value });
        close(); toast(`Reminder set for ${when.value.replace("T", " ")}: ${title.value.trim()}`);
      } catch (e) { toast(e.message); }
    };
    title.onkeydown = e => { if (e.key === "Enter") save(); if (e.key === "Escape") close(); };
    wrap.append(h("div", { class: "bell-pop", role: "dialog", "aria-label": "Remind me" },
      h("div", {}, h("label", {}, "Title"), title), h("div", {}, h("label", {}, "When"), when),
      h("div", {}, h("label", {}, "Note"), note),
      h("div", { class: "row" }, h("button", { class: "btn", onclick: close }, "Cancel"),
        h("button", { class: "btn primary", onclick: save }, "Remind me"))));
    document.addEventListener("click", away, true);
    title.focus(); title.setSelectionRange(title.value.length, title.value.length);
  };
  wrap.append(h("button", { class: "btn ghost", onclick: open, title: "Remind me about this (Apple Reminders)",
    "aria-label": "Remind me" }, icon("bell", 14)));
  return wrap;
}

// Under a quiet application: how long, what to do next (never done for you), and one-click ways to do it.
function quietBar(a, d) {
  const q = a.quiet, bar = h("div", { class: "quiet-bar" });
  const end = status => async () => {
    try {
      await api("/api/track", { key: a.key, status });
      toast(stageWords(a.company, status), async () => { await api("/api/track", { key: a.key, status: a.status }); render(); },
        TONES[status]);
      render();
    } catch (e) { toast(e.message); }
  };
  const snooze = async () => {
    try {
      const r = await api("/api/snooze", { key: a.key, days: 7 });
      toast(`${a.company}: follow up ${fmtDay(r.follow_up, d.today)}. A little patience goes a long way.`,
        async () => { await api("/api/track", { key: a.key, follow_up: a.follow_up || "" }); render(); });
      render();
    } catch (e) { toast(e.message); }
  };
  const view = () => fill(bar,
    h("div", {}, h("b", {}, `Quiet ${q.days} days`), h("span", { class: "why" },
      ` · posting ${q.posting_open ? "open" : "closed"} · ${q.advice}`)),
    q.contacts.length ? peopleList({ key: a.key, contacts: q.contacts }, { most: 3, head: true }) : null,
    h("div", { class: "acts" },
      h("button", { class: "btn ghost", onclick: snooze, title: "Push the follow-up a week out" }, "Snooze 7 days"),
      h("button", { class: "btn ghost", onclick: end("withdrawn") }, "Mark withdrawn"),
      h("button", { class: "btn ghost", onclick: end("rejected") }, "Mark rejected"),
      h("button", { class: "btn ghost", onclick: add }, "Add note")));
  const add = () => {
    const text = h("input", { type: "text", placeholder: "What happened? (dated for you)" });
    const save = async () => {
      try { await api("/api/track", { key: a.key, add_note: text.value }); render(); } catch (e) { toast(e.message); }
    };
    text.onkeydown = e => { if (e.key === "Enter") save(); };
    fill(bar, h("div", { class: "acts" }, text, h("button", { class: "btn primary", onclick: save }, "Save"),
      h("button", { class: "btn", onclick: view }, "Cancel")));
    text.focus();
  };
  view();
  return bar;
}

// "2 files · 3 answers", or a nudge to keep what was sent while it's fresh.
function sentChip(a) {
  const p = a.package || { files: 0, answers: 0, note: false };
  const parts = [p.files && `${p.files} file${p.files === 1 ? "" : "s"}`, p.answers && `${p.answers} answer${p.answers === 1 ? "" : "s"}`,
    p.note && "letter"].filter(Boolean);
  return h("button", { class: "sent-chip" + (parts.length ? "" : " empty-pkg"), onclick: () => openDetails(a.key),
    title: parts.length ? "What you sent with this application" : "Keep the resume and answers you sent, for when they call" },
    icon("clip", 13), parts.length ? parts.join(" · ") : "Add what you sent");
}

// Next step, follow-up day, day applied and note: shared by the edit and add forms. Editing a saved job (one with a
// key) has its title too, sent only when changed, so a save never retitles by itself.
function trackFields(a) {
  const title = a.key ? h("input", { type: "text", class: "own-title", "aria-label": "Title" }) : null;
  if (title) { title.value = a.title; title.placeholder = a.posted_as || a.title; }
  const nextStep = h("input", { type: "text", placeholder: "e.g. check in with the recruiter" }); nextStep.value = a.next_step || "";
  const round = h("select", {}, h("option", { value: "" }, "None"),
    Object.entries(ROUND_NAMES).map(([id, name]) => h("option", { value: id }, name)));
  round.value = a.round || "";
  const followUp = h("input", { type: "date" }); followUp.value = a.follow_up || "";
  const applied = h("input", { type: "date" }); applied.value = a.applied_at || "";
  const note = h("textarea", { placeholder: "Recruiter, referral, pay range, what you answered…" }); note.value = a.note || "";
  return {
    el: h("div", {},
      title ? h("div", {}, h("label", {}, "Title ", h("span", { class: "hint" }, a.posted_as
        ? `yours; posted as ${a.posted_as}. Empty goes back to it`
        : "change it if the role changed; the posting's stays shown as “posted as”")), title) : null,
      h("div", { class: "grid" },
      h("div", {}, h("label", {}, "Next step"), nextStep),
      h("div", {}, h("label", {}, "Round ", h("span", { class: "hint" }, "makes the next step a meeting")), round),
      h("div", {}, h("label", {}, "Follow up by ", h("span", { class: "hint" }, "shows under Your move on that day")), followUp),
      h("div", {}, h("label", {}, "Applied on"), applied)),
      h("label", {}, "Notes"), note),
    values: () => ({ next_step: nextStep.value, round: round.value, follow_up: followUp.value, applied_at: applied.value, note: note.value,
      ...(title && title.value.trim() !== a.title ? { title: title.value } : {}) }),
  };
}

// A job found somewhere else. A link to one job on a board jobwatch reads fills in the rest; for anything else
// (LinkedIn, a company's own site) give the company and title, and paste the posting so it can be scored.
// d: the Applications data (stages, today), or null to add a job to the queue, to consider.
function addForm(d) {
  const queued = !d;
  const url = h("input", { type: "text", placeholder: "https://…" });
  const company = h("input", { type: "text", placeholder: "Company" });
  const title = h("input", { type: "text", placeholder: "Job title" });
  const text = h("textarea", { rows: 5, placeholder: "Paste the posting here to score it and prep for it (not needed for a Greenhouse, Lever, Ashby, Workable, Workday, Rippling, Amazon, Oracle, SmartRecruiters, Avature, iCIMS, Jobvite or Taleo job link; a LinkedIn link needs it, since LinkedIn doesn't allow reading its postings)" });
  const stage = queued ? null : stageSelect("applied", d.stages);
  const f = queued ? null : trackFields({ applied_at: d.today });
  const msg = h("span", { class: "small error" });
  const add = h("button", { class: "btn primary" }, queued ? "Add to the queue" : "Add");
  add.onclick = async () => {
    add.disabled = true; msg.textContent = "";
    try {
      const r = await api("/api/add", { url: url.value, company: company.value, title: title.value, text: text.value,
        status: queued ? "queued" : stage.value, ...(f ? f.values() : {}) });
      confetti(add, { count: 60, power: .8 });
      const said = `${queued ? "📌 Queued" : "🎉 Added"} ${r.company}: ${r.title}${r.read ? " (read from the link)" : ""}`;
      toast(said);
      if (!r.board_offer) return render();
      // Its company's board isn't watched: offer to watch it, here, until Done or No thanks
      fill(card, h("h3", {}, said), ...watchOffer(r.board_offer, () => render()));
    } catch (e) { msg.textContent = e.message; add.disabled = false; }
  };
  const card = h("div", { class: "card" },
    h("h3", {}, queued ? "Add a job " : "Add an application ", h("span", { class: "hint" },
      queued ? "you found somewhere else, to look at before applying: LinkedIn, a referral, a recruiter"
        : "for a job you found somewhere else: a referral, a recruiter, LinkedIn")),
    h("label", {}, "Link to the posting ", h("span", { class: "hint" }, "on its own is enough for a board jobwatch reads")), url,
    h("div", { class: "grid" },
      h("div", {}, h("label", {}, "Company"), company), h("div", {}, h("label", {}, "Job title"), title),
      stage ? h("div", {}, h("label", {}, "Stage"), stage) : null),
    h("label", {}, "The posting ", h("span", { class: "hint" }, "(optional)")), text,
    f ? f.el : null,
    h("div", { class: "row actions" }, add, h("button", { class: "btn", onclick: () => card.remove() }, "Cancel"), msg));
  setTimeout(() => url.focus(), 0);
  return card;
}

