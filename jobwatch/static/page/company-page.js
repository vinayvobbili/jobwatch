"use strict";
// A company's job's status word. "New" means not acted on yet, so a role still open from long ago (all of a
// board's open roles arrive as new when it's first watched) says how old it is instead of looking fresh.
function companyStatus(j, today, maxAge) {
  const age = j.posted ? -dayDiff(j.posted.slice(0, 10), today) : null;
  if ((j.status === "new" || j.status === "shown") && age != null && age > (maxAge || 30))
    return [age >= 365 ? `Posted ${Math.floor(age / 365)}y+ ago` : `Posted ${Math.round(age / 30)}mo ago`,
      `Still open, but posted ${age} days ago: older than Today shows (${maxAge || 30} days), so it isn't new`];
  return [STAGE_NAMES[j.status] || j.status[0].toUpperCase() + j.status.slice(1),
    j.status === "new" ? "Not acted on yet" : null];
}
// The chip before a job's title on the company page: its status, unless it's simply open to act on.
function stageChip(j, today) {
  const [word, why] = companyStatus(j, today, (settings.filters || {}).max_age_days);
  if ((j.status === "new" || j.status === "shown") && word === (STAGE_NAMES[j.status] || j.status[0].toUpperCase() + j.status.slice(1))) return null;
  return h("span", { class: "chip stage-chip", title: why,
    style: `background:color-mix(in srgb, var(--s-${j.status}) 15%, transparent);color:var(--s-${j.status})` }, word);
}
// What only the company page says about a job: the day applied, what's next, what a snoozed job waits for.
function companyFacts(j, today) {
  const waiting = j.status === "snoozed" && (j.waiting_on || []).length;
  const lines = [
    j.applied_at ? `Applied ${fmtDay(j.applied_at, today)}` : null,
    closedState(j) === "closed" ? `Posting closed ${fmtDay(localDay(j.closed), today)}` + (CLOSED_HOW[j.closed_how] ? `: ${CLOSED_HOW[j.closed_how]}` : "")
      : closedState(j) === "checking" ? `Posting may have closed ${fmtDay(localDay(j.closed), today)}: checking` : null,
    waiting ? `Waiting on ${j.waiting_on.map(a => a.title).join(", ")}` + (j.follow_up ? `; back by ${fmtDay(j.follow_up, today)}` : "") : null,
    j.status !== "snoozed" && (j.next_step || (j.follow_up && followOf(j) !== "hidden")) ? (j.due ? "Due: " : "Next: ") +
      [j.next_step, j.follow_up && followOf(j) !== "hidden" && followWords(j, today)].filter(Boolean).join(" · ") : null,
    roundsLine(j),
  ].filter(Boolean);
  return lines.length ? h("div", { class: "facts" }, lines.map(l => h("div", {}, l))) : null;
}
// A job card as on Today and the Queue, with the buttons its status calls for. Marking one keeps it on the page,
// now at its new status, with a way back; the counts above follow.
function companyCard(j, i, c) {
  const today = todayIso();
  const redraw = () => document.getElementById("job-" + j.key)?.replaceWith(companyCard(j, i, c));
  const move = async (to, note) => {
    const r = await api("/api/mark", { keys: [j.key], status: to, note });
    c.counts[j.status] = Math.max(0, (c.counts[j.status] || 0) - 1);
    c.counts[to] = (c.counts[to] || 0) + 1;
    j.status = to;
    j.follow_up = r.follow_up;
    refreshQueueCount();
    refreshSiblings(j, c.jobs).then(changed => changed.forEach(x =>
      document.getElementById("job-" + x.key)?.replaceWith(companyCard(x, c.jobs.indexOf(x), c))));
    return r;
  };
  const act = async (status, label) => {
    const was = j.status;
    const done = pending(document.getElementById("job-" + j.key));
    try {
      const r = await slowGuard(move(status));
      redraw(); drawCompanyTiles();
      toast(r.warning ? `${label}. ${r.warning}` : label, async () => { await move(was); redraw(); drawCompanyTiles(); }, TONES[status]);
    } catch (e) { done(); toast(e.message); }
  };
  const queueIt = (label = "Queue") => closedState(j) === "closed" ? null : actButton("queue", {
    onclick: () => act("queued", `📌 Queued: ${j.title}. ${pick(QUEUED)}`) }, label);
  const skipIt = () => actButton("skip", { onclick: () => act("skipped", `Skipped: ${j.title}. ${pick(SKIPPED)}`) });
  const posting = () => [jobTitleLink(j, null, "Posting ↗"), altLink(j)];
  const score = () => scoreButton(j, j.can_score, x => companyCard(x, i, c));
  // The company's people are listed once, in the page's left panel; "Who to contact" is per job, so it sits by Details.
  const [whoButton, whoPanel] = whoToContact(j);
  const details = () => [detailsButton(j), whoButton];
  const actions = APPLIED.includes(j.status) ? [details(), posting(),
      j.has_package ? h("span", { class: "sent-chip", title: "What you sent is saved with this job" }, icon("clip", 13), "package saved") : null]
    : appliedAlready(j) ? [details(), posting()]
    : j.status === "queued" ? [preparedFoot([prepareButton(j), applyButton(j)], [snoozeButton(j, act), skipIt(), detailsButton(j), whoButton]), score()]
    : j.status === "snoozed" ? [queueIt("Queue now"), applyButton(j), skipIt(), details(), score()]
    // skipped: Queue is the way back, no Apply beside it; a closed posting: nothing to apply to
    : j.status === "skipped" ? [queueIt(), details(), score()]
    : closedState(j) === "closed" ? [details(), score()]
    : [queueIt(), applyButton(j, () => act("queued", `📌 Queued and opened: ${j.title}. Submit it there.`)),
      snoozeButton(j, act), skipIt(), details(), score()];
  const card = jobCard(j, actions, i, companyFacts(j, today), j.hidden ? hiddenChip(j) : stageChip(j, today), { people: false, after: whoPanel });
  if (j.hidden) card.classList.add("filtered-out");  // listed on request, though your filters hide it
  return card;
}

// The jobs a company's page folds away: skipped ones, and postings found closed (their buttons stay on the cards). An
// application in progress stays among the live cards whatever its posting does.
const inClosedGroup = j => j.status === "skipped"
  || (closedState(j) === "closed" && !["applied", "screening", "interviewing", "offer"].includes(j.status));
// "Closed (N)" under the live cards: collapsed, dimmed, and a click opens it. Whether it is open is kept in this browser.
// o: another such group ("May have closed, checking (N)"): the key it is remembered by, its label and its tooltip.
const CLOSED_GROUP = { key: "company.closedOpen", label: "Closed", tip: "Skipped jobs and closed postings", kind: "closed" };
const CHECKING_GROUP = { key: "company.checkingOpen", label: "May have closed, checking", kind: "checking",
  tip: "Jobs you never acted on that left the company's board once: not counted as open until a later look settles it" };
function closedGroup(jobs, c, redraw, o = CLOSED_GROUP) {
  if (!jobs.length) return null;
  const open = remembered(o.key, "") === "1";
  return h("section", { class: "closed-group" + (open ? " open" : ""), "data-closed-group": jobs.length, "data-group": o.kind },
    h("button", { class: "closed-head", "aria-expanded": String(open), title: open ? "Fold them away" : o.tip,
      onclick: () => { remember(o.key, open ? "" : "1"); redraw(); } },
      icon("chevron", 14), h("span", {}, `${o.label} (${jobs.length})`)),
    open ? h("div", { class: "cards grid-cards top-aligned closed-cards" }, jobs.map((j, i) => companyCard(j, i, c))) : null);
}

// Tiles across the top of a company's page: how many jobs at each status, jobs not acted on as one.
function companyTiles(c) {
  const open = (c.counts.new || 0) + (c.counts.shown || 0);
  const order = ["applied", "screening", "interviewing", "offer", "queued", "snoozed", "rejected", "withdrawn", "closed", "skipped"];
  const tiles = order.filter(s => c.counts[s]).map(s => [c.counts[s], s]);
  return hero([open ? [open, "open to act on", "lead"] : null, ...tiles].filter(Boolean));
}
const companyView = { q: remembered("company.q", ""), every: false, page: 1 };
let drawCompanyTiles = () => {};
function openCompany(q, every = false) {
  jump.value = ""; jumpClose(); jump.blur();
  document.getElementById("overlay").style.display = "none";
  Object.assign(companyView, { q, every, page: 1 });
  remember("company.q", q);
  tab = "company";
  history.replaceState(null, "", "#company/" + encodeURIComponent(q));
  render();
}
let jumpNext = false;  // `/` pressed on another tab: the box gets the keys once it's drawn
// Draws the page with the search box at its top, keeping the cursor in the box if it's there.
function putCompany(head, ...kids) {
  const typing = document.activeElement === jump || jumpNext;
  put(head, ...kids);
  if (typing) jump.focus();
  jumpNext = false;
}
async function renderCompany() {
  const v = companyView, sub = "Everything tracked at one company, whatever its status.";
  if (!v.q) {
    jumpNext = true;  // nothing to read here yet: straight to the box
    return putCompany(pipHead("company", pagehead("Company", sub, jumpBox), { none: true }),
      emptyState("Type a company's name in the search box above to see its jobs here."));
  }
  const ctx = loadCtx(), path = "/api/company?q=" + encodeURIComponent(v.q) + (v.every ? "&all=1" : "");
  // the head, the box and placeholders at once while the jobs load (a refresh of the open page keeps what's drawn)
  const head = pipHead("company", pagehead("Company", `Looking up ${v.q}…`, jumpBox));
  const wait = ctx.wait(`Loading ${v.q}`, { kind: "company", path });  // the loading panel, if it is slow
  if (!ctx.has(path) && !main.classList.contains("quiet")) {
    putCompany(head, wait?.node, layout([skelHero(2), skelPanel()], [skelRows(1), skelCards(4)]));
    main.dataset.shell = "1";
  }
  try { await ctx.swr(path, drawCompany); wait?.finish(true); }
  catch (e) {
    wait?.finish(false);
    if (isAbort(e)) throw e;
    head.pipSay({ phase: "failed" });
    putCompany(head, partError(e, () => render(), "this company"));
  }
}

// The open roles your filters hide from a company's page ("Your matches"): a box beside the page counts them by the
// filter that hid them, and a button lists them below the other roles, HIDDEN_PAGE at a time (a bank's board has
// thousands), best fit first, with a title search. What is open and searched is kept for this visit, never saved.
const HIDDEN_PAGE = 25;
const HIDDEN_KINDS = { company: "company", client: "client not named", title: "title", excluded: "words you exclude",
  department: "department", place: "place", pay: "pay", age: "age", fit: "fit" };
const hiddenState = new Map();  // company key -> { open, search, jobs, matching, more, loaded, loading, error, seq, left }
function hiddenOf(c) {
  let st = hiddenState.get(c.key);
  // view: the box and list drawn last for it (a redraw of the page, or a fresh copy of it, makes new ones): a load
  // that lands paints that one, not the one it was asked from, which may be off the page by then
  if (!st) hiddenState.set(c.key, st = { open: false, search: "", jobs: [], matching: 0, more: 0, loaded: false, loading: false, error: "", seq: 0, left: c.left_out, view: null });
  if (st.left !== c.left_out) Object.assign(st, { left: c.left_out, jobs: [], matching: 0, more: 0, loaded: false, error: "" });  // the roles changed: read them again
  return st;
}
const hiddenWhy = by => Object.entries(by).map(([k, n]) => [k, `${n.toLocaleString()} by ${HIDDEN_KINDS[k] || k}`]);
// Why a listed role is hidden, on its card where the stage chip goes; the tooltip is the sentence `jobwatch show` prints.
function hiddenChip(j) {
  const { label, detail, short, line } = j.hidden;
  return h("span", { class: "hidden-why" },
    h("span", { class: "chip hidden-chip", title: line }, icon("eyeoff", 12), `Hidden: ${label || short}`),
    detail ? h("span", { class: "hidden-detail small muted" }, detail) : null);
}
// The box and the list for one company's hidden roles: { side, section }, both kept up to date by one paint().
function hiddenControl(c) {
  const st = hiddenOf(c), n = c.left_out;
  const side = h("div", {}), head = h("div", { class: "hidden-head" }), tools = h("div", { class: "hidden-tools" });
  const list = h("div", { class: "cards grid-cards top-aligned hidden-cards" }), foot = h("div", { class: "hidden-foot" });
  const section = h("section", { class: "closed-group hidden-group", "data-group": "hidden", "data-hidden-group": n }, head, tools, list, foot);
  let timer = 0, drawn = 0;
  const search = h("input", { type: "search", placeholder: "Search these roles by title", "aria-label": "Search the hidden roles by title", value: st.search,
    oninput: () => { clearTimeout(timer); timer = setTimeout(() => { st.search = search.value.trim(); load(false); }, 250); } });
  const count = h("span", { class: "hidden-count", "aria-live": "polite" });
  tools.append(search, count);
  const toggle = (on, from) => {
    st.open = on;
    if (on && !st.loaded && !st.loading) load(false);
    paint();
    (from || head).querySelector("button")?.focus({ preventScroll: true });
    if (on) section.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
  };
  async function load(more) {
    const seq = ++st.seq;
    if (!more) Object.assign(st, { jobs: [], matching: 0, more: 0 });
    Object.assign(st, { loading: true, error: "", more: more ? st.more : 0 });
    paint();
    try {
      const r = await api(`/api/company/hidden?key=${encodeURIComponent(c.key)}&offset=${st.jobs.length}&limit=${HIDDEN_PAGE}&search=${encodeURIComponent(st.search)}`,
        undefined, false, tabCtl?.signal, partReadTimeout);
      if (seq !== st.seq) return;
      st.jobs.push(...r.jobs);
      Object.assign(st, { matching: r.matching, more: r.more, loaded: true });
      watchPay(st.jobs, "hidden");
    } catch (e) {
      if (seq !== st.seq) return;
      if (isAbort(e)) {  // the page was drawn again (or the tab left): the list drawn now asks again, if it's open
        Object.assign(st, { loading: false, loaded: false });
        if (st.view !== view && st.view?.section.isConnected) st.view.ask();
        return;
      }
      st.error = e.message;
    }
    st.loading = false;
    st.view.paint();
  }
  function paint() {
    fill(side, panel("Hidden by your filters",
      h("div", { class: "hb-lead" }, icon("eyeoff", 16), h("b", {}, n.toLocaleString()), ` open role${n === 1 ? "" : "s"} your filters hide`),
      h("div", { class: "chips hb-why" }, hiddenWhy(c.left_out_by).map(([k, text]) =>
        h("span", { class: "chip hb-kind", "data-kind": k, title: `Hidden by your ${HIDDEN_KINDS[k] || k} filter` }, text))),
      h("div", { class: "pmore" }, "Not counted as open on this page."),
      h("button", { class: "btn ghost hb-toggle", "aria-expanded": String(st.open), onclick: () => toggle(!st.open, side),
        title: st.open ? "List only the roles your filters pass again" : "List them here, 25 at a time. Settings → Display and files → Company page lists them every time" },
        st.open ? "Hide them again" : "Show them here")));
    fill(head, h("button", { class: "closed-head", "aria-expanded": String(st.open), onclick: () => toggle(!st.open),
      title: st.open ? "Fold them away" : "Open roles your filters hide, listed 25 at a time" },
      icon("chevron", 14), h("span", {}, `Hidden by your filters (${n.toLocaleString()})`)),
      st.open ? h("button", { class: "btn ghost", onclick: () => toggle(false) }, "Hide them again") : null);
    section.classList.toggle("open", st.open);
    tools.hidden = !st.open;  // (the box stays in place, so it keeps the cursor while a search is typed)
    count.textContent = !st.loaded ? "" : st.search ? `${st.matching.toLocaleString()} match “${st.search}”: showing ${st.jobs.length.toLocaleString()}`
      : `Showing ${st.jobs.length.toLocaleString()} of ${st.matching.toLocaleString()}, best fit first`;
    if (!st.open || st.jobs.length < drawn) { list.replaceChildren(); drawn = 0; }  // (a new search starts the list again)
    for (; st.open && drawn < st.jobs.length; drawn++) list.append(companyCard(st.jobs[drawn], drawn % HIDDEN_PAGE, c));
    fill(foot, !st.open ? null
      : st.loading ? [st.jobs.length ? null : skelCards(3), loadingNote(st.jobs.length ? "Loading more…" : "Loading the hidden roles…")]
      : st.error ? h("div", { class: "warns", role: "alert" }, `Couldn't load them: ${st.error} `, h("button", { class: "btn ghost", onclick: () => load(st.jobs.length > 0) }, "Try again"))
      : !st.jobs.length ? h("div", { class: "muted hidden-none" }, st.search ? `No hidden role has “${st.search}” in its title.` : "Nothing to list: they were acted on or closed since.")
      : st.more ? h("button", { class: "btn ghost hidden-more", onclick: () => load(true) },
        `Show ${Math.min(HIDDEN_PAGE, st.more)} more`, h("span", { class: "muted" }, ` (${st.more.toLocaleString()} left)`))
      : null);
  }
  const ask = () => { if (st.open && !st.loaded && !st.loading) load(false); else paint(); };
  const view = st.view = { paint, ask, section };
  paint();
  ask();
  return { side, section };
}

function drawCompany(c) {
  const v = companyView;
  const w = c.watch;
  const tiles = h("div", {}), list = h("div", { class: "cards grid-cards top-aligned" }), showing = h("div", { class: "showing" }), pager = h("div", {});
  const closedBox = h("div", {}), checkingBox = h("div", {});
  const hiddenBox = c.left_out ? hiddenControl(c) : null;
  const maybe = c.may_have_closed || [], checking = c.checking_unacted || 0;
  const pipFacts = () => ({ jobs: c.jobs.length, inProgress: ["screening", "interviewing", "offer"].reduce((n, s) => n + (c.counts[s] || 0), 0),
    people: c.contacts.length, open: (c.counts.new || 0) + (c.counts.shown || 0), watched: !!w.watched });
  let head = null;
  drawCompanyTiles = () => { fill(tiles, companyTiles(c)); head?.pipSay(pipFacts()); };
  const draw = () => {
    const closed = c.jobs.filter(inClosedGroup), live = c.jobs.filter(j => !inClosedGroup(j));
    const pg = paged(live, v, c.company, draw);
    fill(showing, pg.range ? `Showing ${pg.range}` : null);
    fill(list, live.length ? pg.items.map((j, i) => companyCard(j, i, c))
      : closed.length || maybe.length ? null : emptyState("Nothing to list here: every role is hidden by your filters or closed."));
    fill(pager, pg.nav);
    fill(checkingBox, closedGroup(maybe, c, draw, CHECKING_GROUP));
    fill(closedBox, closedGroup(closed, c, draw));
  };
  // "3 may have closed, checking": opens their group and goes to it (the ones your filters leave out are only counted)
  const showChecking = () => { remember(CHECKING_GROUP.key, "1"); draw(); checkingBox.scrollIntoView({ behavior: "smooth", block: "start" }); };
  const more = [
    c.more_open ? h("div", { class: "small muted" }, `${c.more_open} more open role${c.more_open === 1 ? "" : "s"} you haven't acted on: see Today`) : null,
    c.closed_unacted ? h("div", { class: "small muted" }, `${c.closed_unacted} closed posting${c.closed_unacted === 1 ? "" : "s"} you never acted on, not listed`) : null,
    checking ? h("div", { class: "small muted", "data-checking": checking }, `${checking} may have closed, checking: not counted as open` +
      (maybe.length ? ". " : (checking ? ` (your filters leave ${checking === 1 ? "it" : "them all"} out)` : "")),
      maybe.length ? h("button", { class: "btn ghost", onclick: showChecking, title: CHECKING_GROUP.tip },
        `Show the ${(c.checking_passing || maybe.length) === 1 ? "one" : c.checking_passing || maybe.length} your filters pass`) : null) : null,
  ].filter(Boolean);
  head = pipHead("company", pagehead(c.company, "Everything tracked here, whatever its status.", careersChip(c.company, c.careers), jumpBox), pipFacts());
  putCompany(
    head,
    layout([
      tiles,
      c.contacts.length || c.find_referral ? panel("People you know", peopleRow(c, 8, true), h("div", { class: "pmore" }, addPersonButton(c.company))) : null,
      w.watched ? null : panel("Not watched", h("div", { class: "warns" }, "Its board isn't on your watchlist, so new roles there aren't checked. "),
        boardWatch(c.company, { title: w.entry ? `Watch ${w.entry}` : "Look for its board by name and watch it",
          onWatched: () => render() })),
      more.length ? panel("Not listed", more) : null,
      hiddenBox?.side,
      c.also.length ? panel("Also matches", h("div", { class: "chips" },
        c.also.map(n => h("button", { class: "chip toggle", onclick: () => openCompany(n) }, n)))) : null,
    ], [h("div", { class: "status-row" }, showing), list, pager, checkingBox, closedBox, hiddenBox?.section]));
  drawCompanyTiles();
  draw();
  watchPay(c.jobs);
}

