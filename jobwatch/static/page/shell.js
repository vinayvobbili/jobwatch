"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part, the last, starts the page: the shell (header, live refresh, notices, find a company, prod updates).

// -- shell

// --head is the sticky header's height (it wraps taller on a narrow screen): what sticks under it (Settings' bar, the
// comparison table's head, the loading panel) leaves room for it. Kept on every page by watching the header itself.
new ResizeObserver(() => document.documentElement.style.setProperty("--head", document.querySelector("header").offsetHeight + "px"))
  .observe(document.querySelector("header"));

// listVersion: /api/counts' `version` that what's on the page goes with. keep: leave it (refreshLive, which has the
// list still to read). Returns the version asked for.
let listVersion = null;
async function refreshQueueCount(keep) {
  try {
    const ready = settings && settings.exists;
    // One small call for the three numbers: reading the queue, the applications and the interviews in full after
    // every click made each tab wait behind them (the queue alone is seconds of work).
    const { queue: n, due, interviews: iv, version } = ready ? await api("/api/counts") : { queue: 0, due: 0, interviews: 0 };
    const q = document.getElementById("qcount");
    q.replaceChildren(n ? h("span", { class: "count" }, n) : "");
    if (n > (refreshQueueCount.last ?? n)) bump(q.firstChild);
    refreshQueueCount.last = n;
    // the Queue's own total says the same as the badge, also after a card leaves or while the list waits to be redrawn
    const total = ready && tab === "queue" && main.querySelector(".an-layout .stat.lead");
    if (total) {
      // a new element, not new text: a count-up still rolling on the old one would write the old total back
      total.querySelector(".num").replaceWith(h("div", { class: "num" }, n.toLocaleString()));
      total.querySelector(".lbl").textContent = n === 1 ? "job queued" : "jobs queued";
    }
    document.getElementById("duecount").replaceChildren(due ? h("span", { class: "count", title: "follow-ups due" }, due) : "");
    document.getElementById("ivcount").replaceChildren(iv ? h("span", { class: "count", title: "interviews today" }, iv) : "");
    if (keep !== true) listVersion = version;
    return version;
  } catch { /* the page still works without the counts */ }
}

// -- changes from elsewhere (the command line, MCP, the extension): when the page is looked at again, and every minute
// while it's visible, the counts are asked for; if the jobs changed, the open list is read and then drawn in place.
const LIVE_CALLS = { queue: ["/api/queue?part=list", "/api/queue?part=extra"], applied: ["/api/applications"],
  today: ["/api/digest?part=list", "/api/digest?part=extra", "/api/hidden"] };
// A redraw would lose something: a dialog or pop-up is open, or something is being typed or filled in.
const inUse = () => [...document.querySelectorAll(".dialog, .bell-pop")].some(el => el.checkVisibility({ visibilityProperty: true }))
  || !!document.activeElement?.matches("input:not([type=checkbox]):not([type=radio]), textarea, select")
  || [...main.querySelectorAll("textarea, [data-typed]")].some(el => el.checkVisibility() && (el.dataset.typed ? el.value : true));
main.addEventListener("input", e => { if (e.target.type !== "search") e.target.dataset.typed = "1"; });
let liveBusy = false;
async function refreshLive() {
  if (document.hidden || liveBusy || !settings?.exists) return;
  liveBusy = true;
  try {
    const version = await refreshQueueCount(true), at = tab, was = listVersion, ctl = tabCtl;
    if (!version || version === was) return;
    const calls = LIVE_CALLS[at];
    if (!calls) { listVersion = version; return; }
    if (main.getAttribute("aria-busy") || inUse()) return;  // the next look tries again
    const got = await Promise.all(calls.map(p => api(p.startsWith("/api/digest") ? p + "&peek=1" : p)));
    // left, redrawn or acted on while it was read: what came may be older than what's shown
    if (tab !== at || tabCtl !== ctl || listVersion !== was || inUse()) return;
    // a card shown as New stays so until the tab is opened again, though the first look marked it
    const fresh = new Set(at === "today" ? memo.get(calls[0])?.data.jobs.filter(j => j.status === "new").map(j => j.key) : []);
    for (const j of at === "today" ? got[0].jobs : []) if (fresh.has(j.key) && j.status === "shown") j.status = "new";
    calls.forEach((p, i) => memo.set(p, { data: got[i], json: JSON.stringify(got[i]), fresh: true }));
    listVersion = version;
    await redrawInPlace(true);
  } catch { /* jobwatch may be restarting: the next look tries again */ }
  finally { liveBusy = false; }
}
document.addEventListener("visibilitychange", refreshLive);
window.addEventListener("focus", refreshLive);
setInterval(refreshLive, 60000);

// -- notices: what's worth a look (a new strong fit for a job Today shows, the mailbox couldn't be read, no board
// could be read, scoring stopped; the server marks them notable: see watch.news). The page asks every minute, on any tab: one that comes in
// while it's open shows as a toast; no count on the Activity tab or the browser tab's title, since they pulled for
// attention they don't need. Opening Activity marks them seen. "Seen" is the newest one's time, kept per browser; the first
// time on a browser, what came before counts as seen (it's all on the tab).
const notices = { newest: null, timer: null, list: null };
async function watchNotices() {
  clearTimeout(notices.timer);
  try {
    if (settings && settings.exists) {
      const seen = remembered("activity.seen", "");
      const d = await api("/api/activity?notable=1&limit=50&since=" + encodeURIComponent(seen || "0"));
      if (!seen) remember("activity.seen", d.events[0]?.at || "0");
      const unseen = !seen || tab === "activity" ? [] : d.events;
      const fresh = notices.newest === null ? [] : unseen.filter(e => e.at > notices.newest);
      notices.newest = d.events[0]?.at ?? notices.newest ?? "0";
      notices.list = unseen.length ? actListFor(unseen[0].kind) : null;
      if (fresh.length) toast(fresh.length === 1 ? `Worth a look: ${fresh[0].text}` : `${fresh.length} things worth a look`,
        () => go("activity"), "win", "Show");
    }
  } catch { /* the page may be restarting: try again next minute */ }
  notices.timer = setTimeout(watchNotices, 60000);
}

// -- find a company: any status, open or closed. The box in the header suggests matches as you type; `/` focuses it.

function companyBlurb(c) {
  const n = (k, what) => c[k] ? `${c[k]} ${what}` : null;
  return [n("applications", c.applications === 1 ? "application" : "applications"), n("queued", "queued"), n("skipped", "skipped"),
    n("open", c.open === 1 ? "open role" : "open roles")].filter(Boolean).join(" · ") || "closed postings";
}
// When a tab's own search finds nothing: say so if tracked jobs at a matching company are somewhere else.
function elsewhere(q) {
  const el = h("div", { class: "elsewhere" });
  if (q.trim().length >= 2) api("/api/companies?q=" + encodeURIComponent(q.trim())).then(hits => {
    if (!hits.length) return;
    fill(el, `${companyBlurb(hits[0])} at ${hits[0].name} (matches “${q.trim()}”): `,
      h("a", { href: "#", onclick: e => { e.preventDefault(); openCompany(hits[0].name); } }, "open →"),
      hits.length > 1 ? ` (and ${hits.length - 1} more compan${hits.length === 2 ? "y" : "ies"})` : null);
  }).catch(() => { /* a hint, not the page */ });
  return el;
}

// The box lives at the top of the Company tab, kept between redraws so what's typed stays.
const jump = h("input", { type: "search", id: "jump", placeholder: "Find a company", "aria-label": "Find a company",
  autocomplete: "off", title: "Look a company up under any status: press / from anywhere" });
const jumpList = h("div", { id: "jumpList", class: "jump-list", role: "listbox" });
const jumpBox = h("div", { class: "jump" }, jump, h("kbd", {}, "/"), jumpList);
let jumpHits = [], jumpAt = -1, jumpSeq = 0, jumpTimer;
function jumpClose() { jumpList.style.display = "none"; jumpAt = -1; }
function jumpDraw() {
  fill(jumpList, jumpHits.length ? jumpHits.map((c, i) => h("button", { class: i === jumpAt ? "on" : "", role: "option",
    onmousedown: e => { e.preventDefault(); openCompany(c.name); } }, c.name, h("span", { class: "small muted" }, companyBlurb(c))))
    : h("div", { class: "none" }, "No tracked job at a company with that name"));
  jumpList.style.display = "block";
}
async function jumpFind() {
  const q = jump.value.trim(), seq = ++jumpSeq;
  if (q.length < 2) return jumpClose();
  try {
    const hits = await api("/api/companies?q=" + encodeURIComponent(q));
    if (seq !== jumpSeq) return;
    jumpHits = hits; jumpAt = hits.length ? 0 : -1; jumpDraw();
  } catch { jumpClose(); }
}
jump.addEventListener("input", () => { clearTimeout(jumpTimer); jumpTimer = setTimeout(jumpFind, 120); });
jump.addEventListener("focus", () => { if (jump.value.trim().length >= 2) jumpFind(); });
jump.addEventListener("blur", jumpClose);
jump.addEventListener("keydown", e => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    if (!jumpHits.length) return;
    e.preventDefault();
    jumpAt = (jumpAt + (e.key === "ArrowDown" ? 1 : -1) + jumpHits.length) % jumpHits.length; jumpDraw();
  } else if (e.key === "Enter" && jump.value.trim() && !e.isComposing) {
    e.preventDefault();
    openCompany(jumpHits[jumpAt]?.name || jump.value.trim());
  } else if (e.key === "Escape") { jump.value = ""; jumpClose(); jump.blur(); }
});
document.addEventListener("keydown", e => {
  const t = e.target;
  if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || t.closest?.("input, textarea, select, [contenteditable]") ||
    document.getElementById("overlay").style.display === "flex") return;
  e.preventDefault();
  if (tab === "referrals" && refSearchBox && refSearchBox.isConnected) { refSearchBox.focus(); refSearchBox.select(); return; }  // its own box
  if (tab === "company") { jump.focus(); jump.select(); return; }
  jumpNext = true;  // once the Company tab has drawn its box
  go("company");
});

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
    j.status === "queued" && j.note ? `Note: ${j.note}` : null,  // other statuses have the card's Note row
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
  return h("span", { class: "chip hidden-chip", title: j.hidden.line }, icon("eyeoff", 12), `Hidden: ${j.hidden.short}`);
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

let lastTab = null;
async function render() {
  main.classList.toggle("quiet", tab === lastTab);  // entrance animations only when a tab opens
  lastTab = tab;
  abortTab();  // the tab before this one stops waiting: a late answer of its can't draw over this one
  if (tab !== "today") briefClose();  // its text and Pip leave with Today: so does its voice
  for (const b of document.querySelectorAll("#tabs button")) b.classList.toggle("on", b.dataset.tab === tab);
  syncCheckBar();
  const ready = !!settings.exists && settings.companies.length > 0;  // not during the first run
  pipDock.show(ready);
  document.documentElement.classList.toggle("has-fab", ready);
  document.documentElement.classList.toggle("on-settings", tab === "settings");
  pipDock.box?.rehello();
  try {
    if (tab === "settings") {
      // read again, so a board that failed since (its health) is shown as it is now
      const ctx = loadCtx(), wait = ctx.wait("Loading your settings", { kind: "settings" });  // the loading panel, if it is slow
      ctx.shell(pipHead("settings", pagehead("Settings", h("span", {}, "Your watchlist, saved to ", h("code", {}, settings.path || "your watchlist file")))), wait?.node);
      try { settings = await api("/api/settings"); } catch { /* the last copy will do */ }
      await wait?.settle();
      wait?.finish(true);
      if (tab === "settings") renderSettings();
    } else if (!settings.exists || (!settings.companies.length && tab !== "applied")) renderWelcome();
    else await loading(document.querySelector(`#tabs button[data-tab="${tab}"]`),
      { today: renderToday, interviews: renderInterviews, queue: renderQueue, applied: renderApplied, insights: renderInsights, company: renderCompany, comps: renderComps, referrals: renderReferrals, skills: renderSkills,
        activity: renderActivity }[tab]);
  } catch (e) {
    if (isAbort(e)) return;  // this tab was left while it loaded
    main.replaceChildren(partError(e, () => render(), "this page"));
  }
  refreshQueueCount();
}

// A tab that takes a moment to load says so: after a beat (so quick ones don't flicker) its button gets a
// spinning ring and the page it's replacing dims. Only the latest one clears it, so a slow tab that finishes
// after another was clicked can't stop that one's spinner.
let loads = 0, endLoading = () => {};
async function loading(button, work, delay = 150) {
  const n = ++loads;
  for (const b of document.querySelectorAll("#tabs button.loading")) b.classList.remove("loading");
  let tick = null, stop = null, ended = false;  // the seconds beside the ring, once it shows (the spinner clock)
  const timer = setTimeout(() => {
    if (n !== loads) return;
    button?.classList.add("loading");
    main.setAttribute("aria-busy", "true");
    if (button) {
      tick = h("span", { class: "tab-clock" });
      button.append(tick);
      stop = spinnerClock(tick, { short: true, say: `Loading ${button.textContent.trim()}`.replace(/\s*\d+$/, "") });
    }
  }, delay);
  // The ring and seconds go when the tab is drawn, or earlier, when its cards are (ctx.drawn: a tab that fills in behind
  // them, like Today's pay and advice, has nothing left to wait for; the ring widens the tab's button, and the header
  // under it changes height with it, so the page under would jump if it stayed up while a person reads the cards).
  const end = () => {
    if (ended) return;
    ended = true;
    clearTimeout(timer);
    stop?.(); tick?.remove();
    if (n === loads) {
      button?.classList.remove("loading");
      main.removeAttribute("aria-busy");
    }
  };
  endLoading = end;
  try { return await work(); }
  finally {
    end();
    if (n === loads) abortWaits();  // the tab is drawn (or failed): no loading panel outlives it
  }
}

function go(name) {
  tab = name;
  history.replaceState(null, "", "#" + name + (name === "company" && companyView.q ? "/" + encodeURIComponent(companyView.q)
    : name === "applied" && pathOfView(appView) ? "/" + pathOfView(appView) : ""));
  return render();
}
// Each tab's icon and colour, before its name (decorative: icon() is aria-hidden). Queue, Interviews, Referrals and Company
// reuse the icon their tab's actions have elsewhere (Open the Queue, the brief's interviews, people you know, the company).
const TAB_ICONS = { today: ["sun", "--tip-orange"], queue: ["bookmark", "--tip-teal"], applied: ["note", "--tip-sky"],
  interviews: ["calendar", "--tip-violet"], referrals: ["users", "--tip-rose"], company: ["building", "--tip-indigo"],
  comps: ["dollar", "--tip-green"], skills: ["award", "--warn"], insights: ["pie", "--accent-2"], activity: ["pulse", ""],
  settings: ["sliders", ""] };
for (const b of document.querySelectorAll("#tabs button")) {
  const [name, color] = TAB_ICONS[b.dataset.tab] || [];
  if (name) b.prepend(icon(name, 15));
  if (color) b.style.setProperty("--tab-ico", `var(${color})`);
  b.onclick = () => go(b.dataset.tab);
}
listenForEvents();
const TABS = ["today", "queue", "applied", "interviews", "referrals", "company", "comps", "skills", "insights", "activity", "settings"];
window.addEventListener("hashchange", () => {
  openCite(location.hash);
  const to = pageOfHash(location.hash, TABS);
  if (!to || !settings) return;
  if (to.tab === "company" && to.sub && to.sub !== companyView.q) return openCompany(to.sub);
  if (to.tab === "applied" && to.sub && to.sub !== pathOfView(appView)) {
    Object.assign(appView, viewOfPath(to.sub), { status: "" });
    tab = to.tab; render();
  }
  else if (to.tab !== tab) { tab = to.tab; render(); }
  else if (tab === "settings" && to.sub && renderSettings.show) renderSettings.show(to.sub, { card: to.card, hash: false });
});

const fetchLabel = () => [icon("refresh", 14), "Check for new jobs"];
fill(document.getElementById("fetchBtn"), fetchLabel());
// The top bar's button and the line beside it belong to Today; while a check runs they stay on every tab. Hidden, the
// button keeps its room, so nothing in the bar moves from tab to tab. Elsewhere a Check now (checkNowButton) starts one.
let checkRunning = false;
function syncCheckBar() {
  const btn = document.getElementById("fetchBtn"), shown = tab === "today" || checkRunning;
  btn.style.display = settings.companies.length ? "" : "none";
  btn.style.visibility = shown ? "" : "hidden";
  document.getElementById("fetchStatus").hidden = !shown;
}
function checkNowButton(label = "Check now", cls = "btn") {
  return h("button", { type: "button", class: `${cls} check-now`, title: "Check every board for new jobs now",
    onclick: () => startCheck() }, icon("refresh", 13), label);
}
async function startCheck() {
  if (checkRunning) return toast("A check is already running. The top bar shows how far along it is.");
  const btn = document.getElementById("fetchBtn"), status = document.getElementById("fetchStatus"), from = tab;
  checkRunning = true;
  syncCheckBar();
  btn.disabled = true; btn.classList.add("spin");
  // The button's icon turns and its label counts ("Checking… 12s"); the line beside it says what's happening and
  // how long a check usually takes in this browser. The button holds its width while its words change.
  btn.style.minWidth = btn.offsetWidth + "px";
  const tick = h("span", {});
  fill(btn, icon("refresh", 14), "Checking… ", tick);
  const stopBtn = spinnerClock(tick, { usual: "check", say: "Checking every company", owner: btn });
  fill(status, busyNote("Checking every company…", { expected: usualSeconds("check"), say: "" }));  // the button speaks
  try {
    const r = await api("/api/fetch", {});
    stopBtn(true);
    const failed = Object.keys(r.errors).length, warned = Object.keys(r.warnings || {}).length;
    status.textContent = `${r.new} new of ${r.jobs.toLocaleString()} open jobs` + (failed ? ` · ${failed} failed` : "") +
      (warned ? ` · ${warned} to look at` : "");
    status.title = [...Object.entries(r.errors), ...Object.entries(r.warnings || {}), ...Object.entries(r.cut || {})]
      .map(([b, e]) => `${b}: ${e}`).join("\n");
    // Drawn again: Today, or the tab that asked for the check. Whoever has moved on is left where they are, and Settings
    // is never redrawn under what is being typed.
    const here = tab === "today" || (tab === from && tab !== "settings");
    done();
    if (here) { lastTab = null; await render(); }
    else syncCheckBar();
    const see = tab === "today" ? [null] : [() => go("today"), "See Today"];
    if (r.new) { toast(`✨ ${r.new} new job${r.new === 1 ? "" : "s"} to look at`, see[0], "win", see[1]); confetti(btn, { count: 40, power: .6 }); }
    else toast("No new jobs since the last check. Fresh ones land every day.", null, "onward");
  } catch (e) { stopBtn(); status.textContent = e.message; done(); }  // (the error stays in the bar until the next tab)
  function done() {
    checkRunning = false;
    fill(btn, fetchLabel());
    btn.disabled = false; btn.classList.remove("spin"); btn.style.minWidth = "";
  }
}
document.getElementById("fetchBtn").onclick = () => startCheck();

// -- prod: whether you are here. Only your own input (mouse, keys, wheel, touch) says the page is in use, so that the
// daily `jobwatch deploy --if-idle` waits for tomorrow. What the page asks on its own (the notices every minute, the
// polls) never does: a tab left open overnight is idle. Events a script makes up (not isTrusted) don't count either.
const USED_SAY_MS = 30 * 1000;
let usedSaid = -Infinity;
function sayUsed(e) {
  if (!e.isTrusted || Date.now() - usedSaid < USED_SAY_MS) return;
  // a browser may send a move of its own as a page opens, at the corner and having gone nowhere: nobody moved it
  if (e.type === "pointermove" && !(e.clientX || e.clientY || e.movementX || e.movementY)) return;
  usedSaid = Date.now();
  // not api(): this changes nothing a tab shows, and a page gone stale learns it from the calls that do. The answer is
  // read to its end: Chromium can hold open a request whose body nobody reads.
  fetch("/api/used", { method: "POST", headers: { "X-Jobwatch-Token": TOKEN } })
    .then((r) => r.arrayBuffer()).catch(() => {});
}
if (ROLE === "prod") for (const type of ["pointerdown", "pointermove", "keydown", "wheel", "touchstart"])
  addEventListener(type, sayUsed, { capture: true, passive: true });

// -- prod: the updates waiting on origin/main (docs/guide/prod-and-dev.md). Only those whose tests passed are offered:
// the header gets a pill, "2 new updates", which only opens a window of the changes, whose own Deploy runs
// `jobwatch deploy` (the safety gate first) up to the newest one that passed. While nothing has passed there is no pill,
// whatever is waiting. What isn't verified shows only in Settings > UI > Updates, with "Update anyway" under plain
// words. Every other page (dev, or one not run as prod) shows nothing of this.
let deployInfo = null, deployAsked = 0, deployTimer = 0, deployRepaint = null, deployCard = null;
const DEPLOY_RECHECK_MS = 10 * 60 * 1000;
async function checkDeploy() {
  if (ROLE !== "prod") return;
  clearTimeout(deployTimer);
  deployAsked = Date.now();
  const watched = () => deployRepaint || (deployCard && deployCard.el.isConnected && !deployCard.el.hidden);
  try { deployInfo = await api(watched() ? "/api/deploy?fresh=1" : "/api/deploy"); } catch { return; }
  deployInfo.at = Date.now();  // the test runs' seconds are as of now: the page counts on from here
  drawDeployChip();
  if (deployRepaint) deployRepaint();
  if (deployCard && deployCard.el.isConnected) deployCard.paint();
  // again soon while GitHub hasn't answered or a test run is going; an open dialog or card looks more often
  const t = deployState(deployInfo);
  const wait = t.mode === "checking" || t.reading ? 2000 : watched() ? 15000 : t.waiting ? 60000 : DEPLOY_RECHECK_MS;
  clearTimeout(deployTimer);
  deployTimer = setTimeout(() => { if (!document.hidden) checkDeploy(); }, wait);
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && ROLE === "prod" && Date.now() - deployAsked > (deployInfo && deployState(deployInfo).waiting ? 60000 : DEPLOY_RECHECK_MS))
    checkDeploy();
});
// What can be installed: `ready` changes up to `tested` that passed (all of them where there are no tests to wait
// for), and `newer`, the ones that haven't, newest first.
function deployState(d) {
  const t = d.tests || { mode: "checking", changes: [] };
  const newer = t.mode === "ci" ? t.changes.filter(c => c.newer) : t.mode === "unknown" ? t.changes : [];
  const ready = t.mode === "ci" ? t.ready : t.mode === "none" ? d.behind : 0;
  return { ...t, newer, ready, waiting: newer.some(c => c.state === "testing" || c.state === "untested") };
}
const DEPLOY_STATES = { passed: ["check", "Tests passed"], failed: ["x", "Tests failed"], testing: ["clock", "Being tested"],
  cancelled: ["stop", "Not tested: run cancelled"], untested: ["question", "No test run"], unknown: ["question", "Test state unknown"] };
// A test run's seconds so far, ticking ("7m 12s of about 16m 00s"), from when the page was told them.
function testClock(c, info, usual) {
  const el = h("span", {});
  spinnerClock(el, { since: info.at - Math.round((c.elapsed || 0) * 1000), expected: usual ? Math.round(usual) : null,
    key: `tests-${c.commit}` });
  return el;
}
function deployBadge(c, t, info) {
  const [ico, words] = DEPLOY_STATES[c.state] || DEPLOY_STATES.unknown;
  const took = c.state !== "testing" && c.elapsed ? ` in ${elapsedWords(c.elapsed)}` : "";
  return h("span", { class: `deploy-state ${c.state}` }, icon(ico, 12), words + (c.state === "passed" || c.state === "failed" ? took : ""),
    c.state === "testing" ? testClock(c, info, t.usual) : null);
}
const changesWord = n => `${n} change${n === 1 ? "" : "s"}`;
const newUpdates = n => `${n} new update${n === 1 ? "" : "s"}`;
// The pill only says what is there and opens the window; the action is inside it, after the release notes.
// How many of the updates ready to install change what the page shows (`page`): only those raise the pill. The others
// come with the daily deploy, or with the next one that does.
function pageUpdates(d) {
  const t = deployState(d);
  if (!d.page || !t.ready) return t.ready;
  return t.mode === "ci" ? t.changes.filter(c => !c.newer && d.page.includes(c.commit)).length : d.page.length;
}
function drawDeployChip() {
  let chip = document.getElementById("deployChip");
  const n = deployInfo ? pageUpdates(deployInfo) : 0;
  if (!n) { if (chip) chip.remove(); return; }
  if (!chip) {
    const what = h("button", { class: "deploy-what", type: "button", title: "See what's new", "aria-haspopup": "dialog",
      onclick: () => openDeploy(what) });
    chip = h("div", { id: "deployChip", class: "deploy-chip" }, what);
    document.querySelector("header .bar").append(chip);
  }
  fill(chip.firstChild, icon("sparkle", 13), newUpdates(n));
}
// What a change is about, read from its commit subject: [pattern, label, icon, accent]. The first that matches wins.
const UPDATE_KINDS = [
  [/\bfix(es|ed)?\b|\bbug|\bbroke|no longer|\bcrash/i, "Fix", "check", "green"],
  [/\bfast(er)?\b|\bspeed|\bquick(er)?\b/i, "Faster", "zap", "amber"],
  [/\bdocs?\b|\bguide\b|readme|changelog/i, "Docs", "file", "blue"],
  [/\btests?\b|\bci\b/i, "Tests", "badge", "teal"],
  [/^add\b|\badds\b|\bnew\b/i, "New", "sparkle", "violet"],
  [/colou?r|livel|calm|design|\blooks?\b|\bshows?\b|\bpill\b|\bheader\b|\bcards?\b|\bwindow\b|\bpage\b/i, "Page", "eye", "rose"],
];
// A commit subject made readable: a "slug: " in front names the area, and a later colon parts the headline from the rest.
function updateWords(subject) {
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const slug = /^([a-z0-9][a-z0-9_./-]*):\s+(.+)$/.exec(subject);
  const text = slug ? cap(slug[2]) : subject;
  const parts = /^(.{8,}?):\s+(.+)$/.exec(text);
  return { area: slug ? slug[1] : "", head: parts ? parts[1] : text, rest: parts ? cap(parts[2]) : "" };
}
// One release note: its kind's icon and colour, the headline, the rest under it.
function updateNote(change, newest, badge) {
  const [, label, ico, accent] = UPDATE_KINDS.find(k => k[0].test(change.title)) || [null, "Update", "trendup", "indigo"];
  const words = updateWords(change.title);
  return h("li", { class: "dp-note", "data-accent": accent },
    h("span", { class: "dp-ico" }, icon(ico, 19)),
    h("div", {},
      h("div", { class: "dp-meta" }, h("span", { class: "dp-kind" }, label), words.area ? h("span", { class: "dp-area" }, words.area) : null,
        newest ? h("span", { class: "dp-newest" }, "Newest") : null, badge),
      h("b", { class: "deploy-title" }, words.head), words.rest ? h("span", { class: "dp-rest" }, words.rest) : null));
}
// What "Update anyway" would install unverified, in plain words.
function deployRisk(t, d) {
  if (t.mode === "unknown")
    return [`jobwatch can't read the test results: ${t.reason}. `, `Nothing here is verified.`];
  const count = s => t.newer.filter(c => s.includes(c.state)).length;
  const parts = [[count(["failed"]), "failed the tests"], [count(["testing"]), "still being tested"],
    [count(["cancelled", "untested", "unknown"]), "never tested"]].filter(([k]) => k).map(([k, w]) => `${k} ${w}`);
  const k = t.newer.length;
  return [`${changesWord(k)}${t.ready ? " newer than the verified ones" : ""} ${k === 1 ? "hasn't" : "haven't"} passed the tests: ${parts.join(", ")}. `,
    `Updating anyway installs ${d.behind === 1 ? "it" : `all ${d.behind}`}.`];
}
// Why the last deploy from here stopped, shown where it was started until the next try.
function sayTrouble(msg, out, trouble) {
  if (!trouble) return;
  msg.className = "small error"; msg.textContent = trouble.text;
  if (trouble.lines && trouble.lines.length) { out.textContent = trouble.lines.join("\n"); out.hidden = false; }
}
// Starts a deploy from `btn`, which spins with the seconds: when prod is back, `done` has its small moment and the page
// reloads; otherwise `stopped` gets why it didn't, with the buttons as they were.
async function runDeploy(btn, body, msg, out, buttons, stopped, done = async () => {
    toast("Updated! Reloading the page…", null, "win");
    confetti(btn, { count: 40, power: .6 });
    await new Promise(r => setTimeout(r, 1500));
  }) {
  const was = buttons.map(b => b.disabled);
  for (const b of buttons) b.disabled = true;
  out.hidden = true;
  msg.className = "small muted";
  msg.textContent = "Running the safety gate, then restarting the page…";
  const label = [...btn.childNodes];
  const stop = buttonBusy(btn, "Deploying…", { usual: "deploy" });
  const failed = (text, lines) => {
    stop();
    btn.replaceChildren(...label);
    buttons.forEach((b, i) => { b.disabled = was[i]; });
    const trouble = { text, lines };
    sayTrouble(msg, out, trouble);
    stopped(trouble);
  };
  try { await api("/api/deploy", body); } catch (e) { return failed(e.message); }
  await deployWait(stop, failed, done);
}
// The update window's head: Pip in the mood of what's happening, the title and one line; `close` where it can be closed.
function deployHead(mood, title, sub, close) {
  return h("div", { class: "dp-head" }, h("span", { class: "dp-pip" }, pipButton(mood, 96)),
    h("div", { class: "dp-title" }, h("h3", {}, title), h("p", {}, sub)), close ? closeButton(close, true) : null);
}
// The window of the updates that can be installed (their tests passed). Opening it starts nothing: its own Deploy does.
function openDeploy(from) {
  const shade = h("div", { class: "overlay deploy-shade", style: "display:flex" });
  let busy = false, trouble = null;  // deploying: the dialog stays until the page reloads or the deploy fails
  const close = () => {
    if (busy) return;
    deployRepaint = null;
    shade.remove(); document.removeEventListener("keydown", esc); if (from && from.isConnected) from.focus();
  };
  const esc = e => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  shade.onclick = e => { if (e.target === shade) close(); };
  document.addEventListener("keydown", esc);
  const box = h("div", { class: "dialog deploy-dialog", role: "dialog", "aria-modal": "true", "aria-label": "New updates" });
  let drawn = "";
  const paint = () => {
    const d = deployInfo || { behind: 0, changes: [] }, t = deployState(d), n = t.ready;
    const shape = JSON.stringify([d.commit, d.error, d.exit, d.running, t.mode, n, t.tested, t.newer.length]);
    if (busy || shape === drawn) return;
    drawn = shape;
    const held = document.activeElement && box.contains(document.activeElement) ? document.activeElement.dataset.act : "go";
    const go = n ? h("button", { class: "btn deploy-now", type: "button", "data-act": "go" }, icon("zap", 16), "Deploy") : null;
    const later = h("button", { class: "btn", type: "button", "data-act": "later", onclick: close }, n ? "Later" : "Close");
    // why the last try stopped: this window's own, or the page's last deploy as the server tells it
    const bad = trouble || (d.exit && !d.running ? { text: "The deploy stopped: this page runs what it ran before.", lines: d.output } : null);
    const msg = h("p", { class: "small", role: "status" }), out = h("pre", { class: "deploy-out", hidden: true });
    const alarm = bad ? h("div", { class: "dp-trouble" }, h("b", {}, icon("alert", 17), "The update didn't go in"), msg, out) : null;
    sayTrouble(msg, out, bad);
    const runs = `This page runs ${d.commit || "an older commit"}${d.title ? `: ${d.title}` : ""}.`;
    const quiet = (title, ...kids) => h("div", { class: "dp-quiet" }, h("b", {}, title), ...kids);
    let mood = "excited", title = newUpdates(n), notes;
    if (n) {
      // only what Deploy installs: nothing newer than the newest change that passed
      const rows = t.mode === "ci" ? t.changes.filter(c => !c.newer) : t.mode === "none" ? d.changes.map(title => ({ title })) : [];
      const shown = rows.slice(0, 50), more = n - shown.length;
      const badge = c => t.mode !== "ci" ? null : c.state === "passed" ? deployBadge(c, t, d)
        : h("span", { class: "deploy-state covered" }, icon("check", 12), "In the tested version");
      notes = [h("ol", { class: "deploy-list dp-notes" }, shown.map((c, i) => updateNote(c, !i && shown.length > 1, badge(c)))),
        more > 0 ? h("p", { class: "small muted" }, `… and ${more} more`) : null,
        h("p", { class: "small muted dp-info" }, icon("lock", 14), h("span", {},
          (t.mode === "none" ? `No tests to wait for here (${t.reason}). ` : "")
          + "A quick safety gate runs first; if it fails, nothing changes. The page restarts once, then reloads by itself."))];
    } else if (d.error) {
      mood = "worried"; title = "Can't look for updates"; notes = quiet("The check for updates failed", h("p", { class: "error" }, d.error));
    } else if (t.mode === "checking") {
      mood = "detective"; title = "Looking for updates";
      notes = quiet("One moment", h("p", { class: "muted" }, busyNote("Reading the test results from GitHub…", { key: "tests-read" })));
    } else {
      mood = "relaxed"; title = "Nothing to deploy";
      notes = t.newer.length
        ? quiet("No tested update yet", h("p", { class: "muted" },
          `${changesWord(t.newer.length)} on origin/main ${t.newer.length === 1 ? "hasn't" : "haven't"} passed the tests. Settings, UI, Updates lists them.`))
        : quiet("You're up to date", h("p", { class: "muted" }, "There is nothing newer to install."));
    }
    const state = bad || d.error ? "failed" : n ? "ready" : "none";
    box.dataset.state = state;
    const body = h("div", { class: "dp-body" }, alarm, notes);
    fill(box, deployHead(bad ? "worried" : mood, title, n ? `${runs} Newest first.` : runs, close), body,
      h("div", { class: "dp-foot" }, h("div", { class: "deploy-actions" }, go, later)));
    if (go) go.onclick = () => {
      busy = true; trouble = null;
      const commit = t.mode === "ci" ? t.tested : t.target;
      const wait = waitScreen("deploy", { title: "Installing and restarting", inline: true, expected: usualSeconds("deploy") || 45 });
      const said = h("p", { class: "small muted", role: "status" }), log = h("pre", { class: "deploy-out", hidden: true });
      box.dataset.state = "busy";
      box.querySelector(".dp-head").replaceWith(deployHead("tinkering", `Deploying ${newUpdates(n)}`,
        "Hang tight: the page reloads by itself when it's ready."));
      fill(body, wait.node, said, log);
      runDeploy(go, commit ? { commit } : {}, said, log, [go, later], why => {
        wait.finish(false);
        busy = false; trouble = why; drawn = "";
        paint();
      }, async () => {
        wait.finish(true);
        box.dataset.state = "done";
        box.querySelector(".dp-head").replaceWith(deployHead("celebrating", "Updated!", "The new version is up."));
        fill(body, h("div", { class: "dp-done", role: "status" }, h("span", { class: "dp-bigcheck" }, icon("check", 34)),
          h("b", {}, `${newUpdates(n)} installed`), h("p", { class: "muted" }, busyNote("Reloading the page…"))));
        confetti(body, { count: 80, power: .8 });
        await new Promise(r => setTimeout(r, 2200));
      });
    };
    (box.querySelector(`[data-act="${held}"]:not(:disabled)`) || go || later).focus();
  };
  shade.append(box);
  document.body.append(shade);
  paint();
  deployRepaint = paint;
  checkDeploy();
}
// Settings > UI > Updates (prod only): what this page runs, and the changes that aren't verified (their tests failed,
// are still going or can't be read), folded away, with "Update anyway" under plain words on what that means.
function updatesCard() {
  if (ROLE !== "prod") return null;
  const body = h("div", { class: "deploy-card" });
  const el = setCard("updates", "Updates to this page", null, body);
  el.classList.add("full");
  let drawn = "", busy = false, trouble = null, open = false;
  const paint = () => {
    const d = deployInfo;
    if (!d) return fill(body, h("p", { class: "small muted" }, busyNote("Looking for updates…", { key: "updates-read" })));
    const t = deployState(d);
    const shape = JSON.stringify([d.behind, d.commit, d.error, t.mode, t.ready, t.changes.map(c => [c.commit, c.state])]);
    if (busy || shape === drawn) return;  // the clocks tick by themselves: nothing else changed
    drawn = shape;
    const runs = h("p", { class: "small" }, `This page runs ${d.commit || "an older commit"}${d.title ? `: ${d.title}` : ""}.`);
    const say = (...kids) => fill(body, runs, ...kids);
    if (d.error) return say(h("p", { class: "small error" }, `Can't look for updates: ${d.error}`));
    if (!d.behind) return say(h("p", { class: "small muted" }, "Nothing to install from origin/main."));
    if (t.mode === "checking")
      return say(h("p", { class: "small muted" }, busyNote("Reading the test results from GitHub…", { key: "tests-read" })));
    const ready = h("p", { class: "small muted" },
      t.ready ? `${newUpdates(t.ready)}: open the pill under the header to read them and deploy.`
        : t.mode === "unknown" ? `The test results can't be read: ${t.reason}.` : "No verified update to install.");
    if (!t.newer.length) return say(ready);
    const anyway = h("button", { class: "btn deploy-anyway", type: "button" }, icon("alert", 13), "Update anyway");
    const msg = h("p", { class: "small muted", role: "status" });
    const out = h("pre", { class: "deploy-out", hidden: true });
    const more = t.newer.length - 50;
    const details = h("details", { class: "deploy-more" },
      h("summary", {}, `${changesWord(t.newer.length)} not verified`),
      h("ol", { class: "deploy-list" }, t.newer.slice(0, 50).map(c =>
        h("li", {}, h("span", { class: "deploy-title" }, c.title), deployBadge(c, t, d)))),
      more > 0 ? h("p", { class: "small muted" }, `… and ${more} more`) : null,
      h("div", { class: "deploy-risk" }, icon("alert", 18),
        h("p", {}, h("b", {}, "Not verified. "), ...deployRisk(t, d),
          " The safety gate only checks that the page starts. If something breaks, ", h("code", {}, "jobwatch deploy --rollback"), " goes back."),
        anyway),
      msg, out);
    details.open = open;
    details.addEventListener("toggle", () => { open = details.open; });
    anyway.onclick = () => {
      busy = true; trouble = null;
      runDeploy(anyway, { commit: t.target, untested: true }, msg, out, [anyway], why => { busy = false; trouble = why; });
    };
    say(ready, details);
    sayTrouble(msg, out, trouble);
  };
  deployCard = { el, paint };
  paint();
  setTimeout(checkDeploy);  // once the card is in the page, so it asks for a fresh look
  return el;
}
// After the deploy was started: waits for it, and reloads once prod is back; `failed` says why it stopped.
async function deployWait(stop, failed, done) {
  const deadline = Date.now() + 5 * 60 * 1000;
  while (Date.now() < deadline) {
    await new Promise(r => setTimeout(r, 1500));
    let s = null;
    try {
      const r = await fetch("/api/deploy", { headers: { "X-Jobwatch-Token": TOKEN }, cache: "no-store" });
      if (r.ok) s = await r.json();
    } catch { /* the page is restarting */ }
    if (s && s.running) continue;
    if (s && s.exit) return failed("The deploy stopped: this page runs what it ran before.", s.output);
    // done (the page restarted, so this one's token is stale) or not answering yet: reload once it serves the page
    let back = false;
    try { back = (await fetch("/", { cache: "no-store" })).ok && (!s || s.exit === 0); } catch { /* not back yet */ }
    if (back) { stop(true); await done(); location.reload(); return; }
  }
  failed("The page hasn't come back after five minutes: see ~/Library/Logs/jobwatch-deploy.log.");
}

(async () => {
  // The page is served the moment the server listens; the API may need a few seconds more after a restart. The shell
  // in the HTML says so, with the seconds, and the page tries again until the server answers.
  const note = document.getElementById("startNote"), tick = h("span", {});
  note.replaceChildren("Starting… ", tick);
  const stopStarting = spinnerClock(tick, { say: "Starting" });  // the shared spinner clock
  for (;;) {
    try { settings = await api("/api/settings"); break; }
    catch (e) {
      if (e instanceof TypeError || /^HTTP 50[234]/.test(e.message)) { await new Promise(r => setTimeout(r, 1000)); continue; }  // not up yet
      stopStarting();
      return main.replaceChildren(partError(e, () => location.reload(), "jobwatch"));
    }
  }
  stopStarting();
  applyDisplay(settings.display);
  const start = pageOfHash(location.hash, TABS);
  tab = start?.tab || "today";
  if (tab === "company" && start.sub) companyView.q = start.sub;
  render();
  openCite(location.hash);
  watchNotices();
  checkDeploy();
})();
