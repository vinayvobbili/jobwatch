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
    if (version) liveDialog?.changed(version);  // an open Prepare dialog reads its own job (prepare-live.js)
    if (!version || version === was) return;
    const calls = LIVE_CALLS[at];
    if (!calls) { listVersion = version; return; }
    if (main.getAttribute("aria-busy") || inUse()) return;  // the next look tries again
    // (Today's second call goes with the first one's token: the server then reads the jobs from what it kept)
    const first = api(calls[0] + (at === "today" ? "&peek=1" : ""));
    const got = await Promise.all(calls.map((p, i) => !i ? first : at === "today" && p.includes("part=extra")
      ? first.then(l => api(p + "&peek=1&token=" + encodeURIComponent(l.token || ""))) : api(p)));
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

