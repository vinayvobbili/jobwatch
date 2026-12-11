"use strict";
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

