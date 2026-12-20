"use strict";
// Today opens on its head, its filters and placeholders, and fills in as three calls come back, none waiting for another:
// the matching jobs themselves (the quick one), what takes longer to work out for each (pay, advice, worth it, why it
// has no score) and what the filters hide (a hint, not the page). A part that can't come says so where it goes.
async function renderToday() {
  stayClear(STAYING, staying.keep);  // opening Today (again) is a refresh: the cards kept after a score go
  if (!settings.companies.length) return renderWelcome();
  adoptSavedHidden();
  const ctx = loadCtx();
  const listPath = "/api/digest?part=list", extraPath = "/api/digest?part=extra";
  // built: what the page drawn from the list answers to (see drawTodayPage). extra starts as the last visit's, if any.
  let built = null, extra = ctx.kept(extraPath)?.jobs || null, hidden = null;
  const pip = todayHead();  // one header for the visit: Pip's line follows what the page learns
  const barHost = h("div", {}, filterBar(null));
  // With nothing kept from an earlier visit there is nothing to look at until the list lands: a loading panel keeps
  // the wait company (its time is kept for the next visit's estimate). A revisit draws the last list at once.
  const wait = ctx.wait("Getting today's jobs ready", { kind: "today", path: listPath, expected: WAIT_DEFAULT_S });
  wait?.parts(2);  // the list, then the pay and advice: the bar moves as each lands
  // (the brief opens under the buttons that play it, so they stay where they were pressed)
  const waitingRow = () => h("div", { class: "status-row" }, todayActs(false));
  const listHost = h("div", {}, waitingRow(), briefBox(), skelCards(6)), extraNote = h("div");
  // (the loading panel is above the layout, not in the list: on a narrow screen the side column's placeholders come
  // first, and the panel would sit below the fold)
  const place = ctx.shell(pip.el, barHost, wait?.node, layout([skelHero(5), skelPanel(), skelPanel(), skelPanel()], [extraNote, listHost]));
  // The panel goes as soon as the cards are drawn: the list draws them (each holding the place of its pay and advice) and
  // the second call fills those in behind the panel's back, in whatever order the list alone can give (Top pay and Worth
  // it re-order once their figures are here). It goes at once when the list can't come (nothing more is on its way).
  const stages = { list: false, extra: false, failed: false };
  const stageDone = (name, ok = true) => {
    stages[name] = true; stages.failed ||= !ok;
    if (ok) wait?.part();
    if (stages.list) { wait?.finish(!stages.failed); ctx.drawn(); }
  };
  const onList = d => { place(); built = drawTodayPage(d, { extra, hidden, bar: barHost, note: extraNote, wait: wait?.node, pip }); };
  // The second call goes with the list's token, so the server reads the jobs the list gave from what it kept (without
  // it, it works the whole day out again), so it starts when the list's answer is here.
  const loadExtra = token => {
    fill(extraNote, null);
    return ctx.swr(extraPath, x => { extra = x.jobs; built?.setExtra(extra); },
      extraPath + (token ? "&token=" + encodeURIComponent(token) : "")).then(() => stageDone("extra"), e => {  // ({jobs: {key: its extra}})
      if (!isAbort(e)) { fill(extraNote, partError(e, () => loadExtra(token), "each job's pay and advice")); built?.setExtraFailed(); }
      stageDone("extra", false);
    });
  };
  await Promise.all([
    ctx.swr(listPath, onList, listPath + unseenQuery()).then(d => { stageDone("list"); return loadExtra(d?.token); }, e => {
      wait?.finish(false);
      if (isAbort(e)) throw e;
      place();
      pip.say({ phase: "failed" });
      fill(listHost, waitingRow(), briefBox(), partError(e, () => render(), "today's jobs"));
    }),
    // What the filters hide: a hint, so Today opens without it if it can't be counted.
    ctx.swr("/api/hidden", x => { hidden = x; built?.setHidden(x); }).catch(e => { if (isAbort(e)) throw e; }),
  ]);
}

function drawTodayPage(d, state) {
  const addArea = h("div", {});  // the Add a job form, opened from the button beside Play brief
  const deciding = decidingPanel();  // jobs added with "Score it", pinned until queued or skipped (score-first.js)
  let hidden = state.hidden, extraObj = state.extra, extraFailed = false;  // extraObj: the rest of each job's data, once it has come
  // (until it has, a card holds the places of its pay and advice: extraPending, see jobCard)
  const merge = ({ extraPending, ...j }) => extraObj ? (extraObj[j.key] ? { ...j, ...extraObj[j.key] } : j)
    : extraFailed ? j : { ...j, extraPending: true };
  // Top pay and Worth it (as the order) and a pay chip need what the second call brings: until it's here the list is placeholders
  const needsExtra = () => !extraObj && !extraFailed && (v.pay || v.sort === "pay" || v.sort === "worth");
  // The jobs of companies unticked in the Companies list are set aside, not dropped: ticking one shows its cards at once,
  // each back in its place in the server's order. listed: the jobs the page counts (the ones not set aside).
  const place = new Map(d.jobs.map((j, i) => [j.key, i]));
  const hiddenSig = () => viewHidden().join("\n");
  let aside = [], listed = [], splitFor = hiddenSig();
  const applyHidden = () => {
    [todayJobs, aside] = splitHidden([...todayJobs, ...aside].sort((a, b) => place.get(a.key) - place.get(b.key)));
    [listed] = splitHidden(d.jobs);
  };
  todayJobs = d.jobs.map(merge);
  applyHidden();
  state.pip.matching(listed.length);
  todayCanScore = d.can_score;
  if (!todayView.seeded) {  // the chips Today opens on (display.today_defaults), once; Any is a click away
    todayView.seeded = true;
    Object.assign(todayView, { fit: (d.defaults || {}).fit || 0, pay: (d.defaults || {}).pay || 0,
      posted: postedStart((d.defaults || {}).posted || 0) });
  }
  const postedDefault = (d.defaults || {}).posted || 0;
  const out = Object.values(d.rejected).reduce((a, b) => a + b, 0);
  const drawTiles = () => {
    const fresh = listed.filter(j => j.status === "new").length, strong = listed.filter(j => j.fit && j.fit.score >= 75).length;
    const picks = d.picks && listed.length > d.picks ? d.picks : 0;  // Today's picks lead when there are more matches
    return hero([picks ? [picks, "picks for today", "lead wide"] : null, [listed.length, picks ? "matching" : "matching jobs", picks ? "" : "lead"],
      [fresh, "new since last look"], [strong, "strong fits (75+)", strong ? "good" : ""], [out, "hidden by filters"]].filter(Boolean));
  };
  let tiles = null;
  todayView.where = keptWhere(todayView.where);
  const byCompany = companyCounts(todayJobs, todayView);
  const v = todayView;
  const list = h("div", { class: "cards grid-cards" }), showing = h("div", { class: "showing" }), pager = h("div", {});
  const scoring = h("div", { class: "scoring" }), checked = h("div", { class: "scoring checked" });
  const staleScores = h("div", { class: "scoring stale-scores" }), hiddenNote = h("div", {});
  const search = h("input", { type: "search", placeholder: "Search titles and companies" });
  search.value = v.q;
  search.oninput = () => { v.q = search.value; drawToday(); };
  const companies = facetList(byCompany, () => v.company, name => { v.company = name; drawToday(); }, 12, {
    onhide: hideCompany, onshow: showCompany, onhideall: hideCompanies, onshowall: showCompanies,
    // (the unticked names, each with the jobs ticking it would show under the other filters)
    hidden: () => {
      const n = companyCounts(aside, { ...v, company: "" });
      return Object.fromEntries(viewHidden().map(name =>
        [name, Object.entries(n).reduce((sum, [c, k]) => sum + (sameName(c, name) ? k : 0), 0)]));
    } });
  const narrow = h("div", {});
  // Offered once there is something to choose between: the kinds of source among Today's jobs.
  const sourceFilter = () => {
    const there = SOURCE_KINDS.filter(([k]) => k === v.source || todayJobs.some(j => j.sources?.length && fromSource(j, k)));
    return there.length < 2 && v.source === "any" ? null : [
      h("div", { class: "hint", style: "margin-top:8px", title: "Where jobwatch saw the job: a company's own board, a " +
        "job-alert email, a job list, a link or paste of yours, Hacker News or a VC portfolio board" }, "Source"),
      segmented([["any", "Any"], ...there.map(([k, label]) => [k, label])], v.source, k => { v.source = k; drawToday(); })];
  };
  const drawNarrow = () => fill(narrow,
    h("div", { class: "hint", title: localPlaces().length
      ? `${localPlaces()[0]}: jobs that name one of your places (${localPlaces().join(", ")}), on-site, hybrid or remote` : null }, "Where"),
    segmented(whereChoices(), v.where, k => { v.where = k; remember("today.where", k); drawToday(); }),
    h("div", { class: "hint", style: "margin-top:8px", title: "The lowest fit score a scored job may have" }, "Fit score"),
    segmented([[0, "Any"], [60, "60+"], [70, "70+"], [80, "80+"]], v.fit, k => { setFit(v, k); drawNarrow(); drawToday(); }),
    h("div", { class: "hint", style: "margin-top:8px",
      title: "Jobs with no fit score yet (some can't be scored: no posting text): hidden while a fit chip is on (Hide, until you pick Show), or shown after the scored ones" }, "No score yet"),
    segmented([["show", "Show"], ["hide", "Hide"]], v.noScore, k => {
      v.noScore = k;
      if (!v.fit) remember("today.noscore", k);  // with a fit chip on, the choice lasts until the fit changes
      drawToday();
    }),
    h("div", { class: "hint", style: "margin-top:8px",
      title: "The top of the posted range; with no posted pay, the Levels.fyi figure, else the H-1B filings'" }, "Top pay"),
    segmented(payChips(d.pay_floor), v.pay, k => { v.pay = k; drawToday(); }),
    h("div", { class: "hint", style: "margin-top:8px",
      title: "Jobs no source has any pay figure for: hidden while a pay chip is on (Hide, the default), or shown after the ones with a figure (Show)" }, "No pay clue"),
    segmented([["show", "Show"], ["hide", "Hide"]], v.noClue, k => { v.noClue = k; remember("today.noclue", k); drawToday(); }),
    h("div", { class: "hint", style: "margin-top:8px",
      title: "A job with no posting date counts from the day jobwatch first saw it (it can't be newer than that): it shows only while that is within the window" }, "Posted within"),
    segmented(POSTED.some(([n]) => n === v.posted) ? POSTED
      : [...POSTED, [v.posted, `${v.posted}d`]].sort((a, b) => a[0] - b[0]), v.posted, k => setPosted(k, false)),
    sourceFilter());
  const setPosted = (k, redrawChips = true) => {
    v.posted = k; remember("today.posted", k);
    if (redrawChips) drawNarrow();
    drawToday();
  };
  drawNarrow();
  const inRoles = [...todayJobs];  // refilled in place when companies are hidden or shown: the Roles list keeps reading it
  const roles = rolesList(d.role_kinds || [], inRoles, v, () => drawToday());
  // What Pip says in the header: from the cards in view and what the board check, the scorer and the pace last said.
  let inView = [], asPicks = false, pending = null, scorer = d.scoring, checks = d.checked, pace = d.pace, arrived = 0;
  const sayPip = () => {
    if (!list.isConnected) return;  // (a page drawn over this one says its own)
    const there = new Set(todayJobs.map(j => j.key)), shown = inView.filter(j => there.has(j.key));
    state.pip.say({ had: listed.length, total: todayJobs.length, shown: shown.length, picks: asPicks,
      fresh: shown.filter(j => j.status === "new").length, pending, extraFailed, arrived, scoring: scorer,
      checking: checks?.running, checkError: checks?.error, unchecked: !!checks && !checks.at, paceMet: !!pace?.met });
  };
  sayToday = sayPip;
  const clear = () => {
    Object.assign(v, { q: "", company: "", where: "any", source: "any", pay: 0, posted: postedDefault });
    setFit(v, 0);
    remember("today.posted", "");  // forget the choice: back to the watchlist's default
    remember("today.where", "any");
    search.value = ""; drawNarrow(); companies.redraw(); drawToday();
  };

  // A call from a filter, search, sort or page is a refresh: the cards kept after a score go. The page's own draws
  // (drawToday({ keepStaying: true })) leave them be.
  drawToday = ({ keepStaying } = {}) => {
    list.classList.toggle("settled", fadeLate);  // (the cards drawn again for the second call don't rise in again)
    // (the list the server filtered by the saved minimum still has them: they go from it too)
    for (const p of stayClear(STAYING, keepStaying === true))
      if (p.saved) todayJobs = todayJobs.filter(j => j.key !== p.job.key);
    applyHidden();
    for (const [k, p] of STAYING) if (splitHidden([p.job])[1].length) {  // a kept card's company is hidden too
      STAYING.delete(k);
      if (p.saved) aside = aside.filter(j => j.key !== k);
    }
    fill(hiddenNote, viewHiddenNote(viewHidden(), aside.length));
    if (splitFor !== hiddenSig()) {  // a company hidden or shown: what counts the jobs counts them again
      splitFor = hiddenSig();
      state.pip.matching(listed.length);
      const next = drawTiles();
      tiles.replaceWith(next);
      tiles = next;
      inRoles.splice(0, inRoles.length, ...todayJobs);
      drawNarrow();
      watchPay(todayJobs);
    }
    companyCounts(todayJobs, v, byCompany);
    companies.redraw();
    roles.redraw();
    // Top pay and Worth it (and a pay chip) need what the second call brings (pay, worth): the cards are drawn at once
    // in the order the list alone gives (the server's, best fit; Top pay by the pay posted), and re-ordered when it is
    // here. A pay chip keeps the jobs with no posted pay meanwhile (a Levels figure may qualify them): a longer list that
    // shrinks, not a short one that grows.
    pending = !needsExtra() ? null : v.sort === "worth" ? "worth" : "pay";
    const lateNote = !pending ? "" : v.sort === "worth" ? ", in best-fit order until each job's worth is worked out"
      : v.sort === "pay" ? ", by posted pay until the other pay figures are looked up" : ", more pay figures are being looked up";
    const q = v.q.trim().toLowerCase();
    const through = (j, posted) => (!q || `${j.title} ${j.posted_as || ""} ${j.company}`.toLowerCase().includes(q)) &&
      (!v.company || j.company === v.company) && quickNarrow(j, { ...v, posted });
    const pool = todayJobs.filter(j => !isDeciding(j.key));  // a pinned one has its own card above the list
    let jobs = pool.filter(j => through(j, v.posted));
    // How many only Posted within hides: every other filter lets them through.
    const older = v.posted ? pool.filter(j => through(j, 0)).length - jobs.length : 0;
    const olderNote = older ? ` (${older} posted over ${dayCount(v.posted)} ago hidden)` : "";
    if (v.sort === "new") jobs = [...jobs].sort((a, b) => (a.age_days ?? 1e4) - (b.age_days ?? 1e4));
    if (v.sort === "pay") jobs = [...jobs].sort((a, b) => (payTop(b) ?? -1) - (payTop(a) ?? -1));
    if (v.sort === "worth") jobs = [...jobs].sort(byWorth);
    jobs = scoredFirst(cluesFirst(focusFirst(jobs, v), v), v);
    if (v.sort === "fit") jobs = skipLast(jobs);
    if (v.sort === "worth") jobs = heldLast(jobs);  // on hold: at the end, whatever it would be worth
    // a must-have you'd answer No to: after the rest in any sort, and never among the picks
    jobs = [...jobs.filter(j => !j.knockout?.out), ...jobs.filter(j => j.knockout?.out)];
    const leftOut = jobs.filter(j => j.knockout?.out).length;
    const why = jobs.some(j => j.knockout?.out && j.travel?.over) ? "a must-have you'd answer No to or too much travel"
      : "a must-have you'd answer No to";
    const leftNote = leftOut ? `, ${leftOut} left out for ${why}` : "";
    const lastNote = leftOut ? `, ${leftOut} with ${why} last` : "";
    const table = jobsView() === "table";  // every match as rows: no picks, no pages
    list.classList.toggle("sheet-host", table);
    list.classList.toggle("grid-cards", !table);
    todayOrder = table ? sheetOrder("today", shownColumns("today", jobColumns("today")), jobs) : jobs;  // what Quick triage goes through
    triageLive?.();
    // Posted within at the watchlist's default isn't narrowing: the picks still lead (a changed one, Any too, is).
    const narrowed = v.q || v.company || v.where !== "any" || v.source !== "any" || v.fit || v.pay ||
      v.posted !== postedDefault;
    // Today's picks: the top few in this order. A search, company or quick narrowing looks through every match.
    const top = !table && d.picks && jobs.length > d.picks;
    asPicks = !!(top && !narrowed && !v.all);
    inView = asPicks ? stayInsert(spreadPicks(jobs.filter(j => !j.knockout?.out), d.picks), STAYING) : jobs;
    if (asPicks) {
      fill(showing, `Today's ${d.picks} picks, ${SORTED[v.sort]}, of ${jobs.length} matching jobs${leftNote}${olderNote}${lateNote}`);
      fill(list, inView.map((j, i) => todayCard(j, d.can_score, i)));
      fill(pager, h("div", { class: "more-all" }, h("button", { class: "btn", onclick: () => { v.all = true; drawToday(); } },
        `Show all ${jobs.length} matching jobs`)));
      sayPip();
      return;
    }
    const pg = table ? { items: jobs, range: null, nav: null } : paged(jobs, v, JSON.stringify([v.q, v.company, v.where, v.source,
      v.fit, v.pay, v.posted, v.sort, v.noClue, v.noScore, [...v.rolesOff]]), drawToday);
    const back = top && !narrowed ? h("button", { class: "btn ghost", onclick: () => {
      v.all = false; drawToday(); scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" }); } }, `Back to today's ${d.picks} picks`) : null;
    fill(showing, (pg.range ? `Showing ${pg.range}` + (narrowed ? ` (${todayJobs.length} in all)` : "")
      : `Showing ${jobs.length} of ${todayJobs.length}`) + lastNote + olderNote + lateNote,
      narrowed ? h("button", { class: "btn ghost", onclick: clear }, "Clear filters") : back);
    // Posted within hides everything left: say so, with the way to widen it (14 days, or any age).
    const widen = !jobs.length && older ? [
      v.posted < 14 ? h("button", { class: "btn", onclick: () => setPosted(14) }, "Widen to 14 days") : null,
      h("button", { class: "btn ghost", onclick: () => setPosted(0) }, "Show any age")] : null;
    const shown = stayInsert(pg.items, STAYING);  // the cards kept after a score, back where they stood
    // Nothing matches, mostly for its title: a first search's titles are often too specific to be in a board's ("Backend
    // Engineer" finds "Software Engineer, Backend", not "Backend Developer"), and the general advice doesn't say which
    // filter to loosen.
    const byTitle = !todayJobs.length && !aside.length && hidden?.by?.title && hidden.by.title * 2 >= hidden.total ? hidden.by.title : 0;
    fill(list, shown.length ? table ? jobSheet("today", shown, () => drawToday({ keepStaying: true }), () => [...todayJobs, ...[...STAYING.values()].map(p => p.job)])
        : shown.map((j, i) => todayCard(j, d.can_score, i))
      : !jobs.length && aside.some(j => through(j, v.posted)) ? emptyState("Every job that matches is at a company you've hidden from this view.",
          h("div", { class: "row", style: "justify-content:center;margin-top:10px" },
            h("button", { class: "btn", onclick: () => showCompanies(viewHidden()) }, "Show them all")))
      : byTitle ? emptyState(`None of the ${byTitle.toLocaleString()} role${byTitle === 1 ? "" : "s"} at your companies has one of your job titles in its own. ` +
          "A title has to hold every word of yours, in any order: “Backend Engineer” finds “Software Engineer, Backend”, not “Backend Developer”. Fewer words (“Backend”) find more.",
          h("div", { class: "row", style: "justify-content:center;margin-top:10px" },
            h("button", { class: "btn", onclick: () => openFilters("titles") }, "Change your titles"),
            h("button", { class: "btn ghost", onclick: () => openHidden("title") }, `See the ${byTitle.toLocaleString()} titles`)))
      : emptyState(!jobs.length && older
        ? `Nothing posted in the last ${dayCount(v.posted)} matches your filters, and ${older} older posting${older === 1 ? " is" : "s are"} hidden by Posted within. Widen it to 14 days or Any to see ${older === 1 ? "it" : "them"}.`
        : todayJobs.length ? "No jobs match these filters. Loosen one and see what turns up."
        : "Nothing to review right now. Press “Check for new jobs”, or loosen your filters (the Filters button above): new roles open every day.",
        widen || (v.q.trim() ? elsewhere(v.q) : null)));
    fill(pager, pg.nav);
    sayPip();
  };

  fill(state.bar, filterBar(hidden));
  tiles = drawTiles();
  put(
    state.pip.el,
    state.bar,
    state.wait,  // (the loading panel, if the page has one: it floats over the cards until their last part is drawn)
    layout([
      tiles,
      panel(null, search, h("div", { style: "margin-top:10px" },
        segmented([["fit", "Best fit"], ["new", "Newest"], ["pay", "Top pay"], ["worth", "Worth it"]], v.sort,
          k => { v.sort = k; remember("today.sort", k); remember("sheet.sort.today", ""); drawToday(); }))),
      panel("Narrow down", narrow),
      // the kinds are kinds of tech work: where no job is any of them (a nurse's), there is nothing to tick
      (d.role_kinds || []).length && (v.rolesOff.size || d.jobs.some(j => (j.roles || []).some(r => r !== "other")))
        ? panel("Roles", roles) : null,
      panel("Companies", companies),
      toWatchPanel(),
    ], [state.note, h("div", { class: "status-row" }, paceLine(h("div", { class: "pace" }), d.pace, p => { pace = p; sayPip(); }), autoReadChip(), checked, scoring, staleScores, showing, listSwitch(() => drawToday({ keepStaying: true })), todayActs(true, () => fill(addArea, addForm(null)))), addArea, deciding, briefBox(), hiddenNote, list, pager]));
  drawToday({ keepStaying: true });
  if (d.checked) watchChecked(d.checked, checked, c => {
    checks = c; arrived = c.running ? 0 : newSince(d.checked, c); sayPip();
  });
  if (d.scoring) watchScoring(d.scoring, scoring, s => { scorer = s; sayPip(); });
  watchScoreState(staleScores);
  watchPay(todayJobs);
  return {
    // the second call's answer: each job gets its pay, advice and the rest, in the cards where they stand
    setExtra(x) { extraObj = x; todayJobs = todayJobs.map(merge); aside = aside.map(merge); drawLate(list, () => drawToday({ keepStaying: true })); watchPay(todayJobs); },
    // it can't come: the cards stop holding places for it (what they have stays; the note says what's missing)
    setExtraFailed() { extraFailed = true; todayJobs = todayJobs.map(merge); aside = aside.map(merge); drawLate(list, () => drawToday({ keepStaying: true })); },
    // what the filters hide: the filter line and the Companies list know it now
    setHidden(x) { hidden = x; fill(state.bar, filterBar(hidden)); companies.redraw(); if (!todayJobs.length) drawToday(); },
  };
}

// Companies whose jobs come in from alerts (or Add a job, or HN posts) while their board isn't watched: watch one, or
// dismiss it.
// It fills in after Today is drawn: what's known first, then again once any boards not looked for yet are.
function toWatchPanel() {
  const body = h("div", {}), el = panel("Companies to watch", body);
  el.style.display = "none";
  const draw = list => {
    el.style.display = list.length ? "" : "none";
    fill(body, list.map(s => {
      const row = h("div", { class: "to-watch" },
        h("div", { class: "top" }, h("b", {}, s.company),
          h("span", { class: "c", title: `last one ${s.last_seen}` }, `${s.matching_jobs} job${s.matching_jobs === 1 ? "" : "s"}`)),
        h("div", { class: "hint" }, "e.g. " + s.sample_titles.slice(0, 2).join(" · ")),
        h("div", { class: "hint" }, s.board
          ? [link(s.careers, s.board), s.board_found === "name" ? " (found by name: check it's theirs)" : null]
          : s.looked_up ? "I couldn't find its board from its name." : "Looking for its board…"),
        s.board || !s.looked_up ? null : boardWatch(s.company, { label: "Find it from a link", ghost: true,
          onWatched: async () => { try { draw(await load(false)); } catch { /* the next visit will */ } } }),
        h("div", { class: "acts" },
          s.board ? h("button", { class: "btn primary", title: `Watch ${s.board}`, onclick: () => act("add", s, row) }, "Add") : null,
          h("button", { class: "btn ghost", title: "Don't suggest it again", onclick: () => act("dismiss", s, row) }, "Dismiss")),
        h("div", { class: "error small err", role: "alert", hidden: true }));
      return row;
    }));
  };
  const act = async (what, s, row) => {
    for (const b of row.querySelectorAll("button")) b.disabled = true;
    try {
      await api("/api/suggestions/" + what, { company: s.company });
      if (what === "add") {
        settings = await api("/api/settings");
        toast(`Watching ${s.company}. Check to see its roles.`, startCheck, null, "Check now", 8000);
      } else toast(`${s.company} won't be suggested again.`);
      draw(await load(false));
    } catch (e) {
      const err = row.querySelector(".err");  // in the row, until the next try
      err.textContent = e.message; err.hidden = false;
      for (const b of row.querySelectorAll("button")) b.disabled = false;
    }
  };
  const load = async lookup => (await api("/api/suggestions" + (lookup ? "?lookup=1" : ""))).companies;
  (async () => {
    try {
      const list = await load(false);
      draw(list);
      if (list.some(s => !s.looked_up)) draw(await load(true));
    } catch { /* a suggestion, not the page: Today works without it */ }
  })();
  return el;
}

