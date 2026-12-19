"use strict";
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
    h("div", { class: "sh-tags" }, dupeBadge(j.duplicate_of), knockoutBadge(j), travelBadge(j), staffingBadge(j), returnshipBadge(j),
      j.same_title ? h("span", { class: "chip", title: `${j.same_title} more posting${j.same_title > 1 ? "s" : ""} with this title` },
        `+${j.same_title}`) : null,
      stay && j.fit ? stayChip(Math.round(fitValue(j.fit)), stay) : null, postedAs(j))];
}
// The cards' actions, as icons (their words stay as names and tooltips). `lists` is "today" or "queue". No Details
// button: the title opens them, and the row needs the room.
function sheetActions(j, lists) {
  const buttons = lists === "queue"
    ? appliedAlready(j) ? [queueRemove(j)]
      : [prepareButton(j), applyButton(j), closedState(j) === "closed" ? null : holdButton(j),
        snoozeButton(j, (status, label) => mark(j, status, null, label, "queued")),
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
    cell: j => noteBlock(j.note, { most: 1 }) || sheetDash("No note") },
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

