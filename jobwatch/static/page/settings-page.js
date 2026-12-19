"use strict";
const STAR_URL = "https://github.com/vinayvobbili/jobwatch", TIP_URL = "https://ko-fi.com/vinayvobbili";
// How much a keyword matters (keywords: word -> 1, 2 or 3), as three stars: a click on one sets it, arrow keys too.
// The choice is kept in the element's data-value; changed() says it moved.
const KW_WEIGHTS = ["matters", "matters more", "matters most"];
function kwWeight(value, changed) {
  const el = h("div", { class: "kww", role: "radiogroup", "aria-label": "How much it matters" });
  const show = n => {
    el.dataset.value = n;
    el.title = KW_WEIGHTS[n - 1];
    stars.forEach((b, i) => {
      b.classList.toggle("on", i < n);
      b.setAttribute("aria-checked", String(i === n - 1));
      b.tabIndex = i === n - 1 ? 0 : -1;
    });
  };
  const pick = n => { show(n); changed(); };
  const stars = KW_WEIGHTS.map((label, i) => h("button", { type: "button", role: "radio", title: label, "aria-label": label,
    onclick: () => pick(i + 1) }, "★"));
  el.addEventListener("keydown", e => {
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    pick(Math.min(3, Math.max(1, Number(el.dataset.value) + step)));
    stars[el.dataset.value - 1].focus();
  });
  el.append(...stars);
  show(Math.min(3, Math.max(1, Math.round(value))));
  return el;
}
function renderSettings() {
  const s = settings, f = s.filters || {};
  const companies = s.companies.map(c => ({ ...c }));
  const companyList = h("div", { class: "companies" });
  const watching = h("span", { class: "muted small" });
  let companiesFold = null;  // settings-fold.js: redraws the Companies card's count in its header
  let editing = null;  // the company whose name, careers link and search words are being edited
  // Its name as shown; careers: the company's own site, where its jobs link while its board's hosted pages are
  // offline; and, for a board with a search of its own, words that search is asked for too (search_words), for a
  // company with more openings than one check reads. Edited in place; saved with the rest.
  const editRow = c => {
    const name = textInput(c.name, c.board), careers = textInput(c.careers, "https://… (only if its board's pages are offline)");
    name.oninput = () => { c.name = name.value.trim(); };
    careers.oninput = () => { c.careers = careers.value.trim(); };
    let words = null;
    if ((s.word_search || []).includes(c.source)) {
      words = textInput((c.search_words || []).join(", "), "Search words, e.g. robotics, compiler engineer");
      words.setAttribute("aria-label", "Search words");
      words.oninput = () => { c.search_words = words.value.split(",").map(w => w.trim()).filter(Boolean); };
    }
    queueMicrotask(() => name.focus());  // once the row is in the page; a timer's turn could come after another box's
    return h("div", { class: "company editing" }, h("div", { class: "who" },
      h("span", {}, `${c.source}:${c.board}`), name, careers, words,
      words ? h("span", { class: "words-hint" }, "Search words, separated by commas: this company's own search is " +
        `asked for each too, for one with more openings than a check reads (at most ${s.max_search_words}).`) : null),
      h("button", { class: "btn", onclick: () => { editing = null; drawCompanies(); } }, "Done"));
  };
  // A board that fails or is paused (c.health, see failures.py) says so in plain words under its name, with Retry now,
  // Resume and Remove. Those act at once (on the watchlist file and the store); the rest of this card saves with Save.
  const refreshHealth = async () => {
    settings = await api("/api/settings");
    for (const c of companies) {
      c.health = (settings.companies.find(x => x.source === c.source && x.board === c.board) || {}).health;
    }
    drawCompanies();
  };
  const healthAfter = async r => {
    if (r.removed) {
      const i = companies.findIndex(x => `${x.source}:${x.board}` === r.entry);
      if (i >= 0) companies.splice(i, 1);
      editing = null;
    } else if (r.restored) {
      settings = await api("/api/settings");
      for (const c of settings.companies) {
        if (!companies.some(x => x.source === c.source && x.board === c.board)) companies.splice(Math.min(r.at, companies.length), 0, { ...c });
      }
    }
    try { await refreshHealth(); } catch { drawCompanies(); }
  };
  const drawCompanies = () => (watching.textContent = `Watching ${companies.length} ${companies.length === 1 ? "company" : "companies"}`,
    companiesFold && companiesFold(),
    companyList.replaceChildren(...(companies.length ? companies.map((c, i) => i === editing ? editRow(c) :
    // c.error: a source this version can't read (a newer jobwatch's). It's skipped; remove it or update jobwatch.
    h("div", { class: "company" + (c.error ? " bad" : "") + (c.health || HEALTH_SOLVED.has(`${c.source}:${c.board}`) ? " health" : ""), title: c.error || null }, monogram(c.name || c.board),
      h("div", { class: "who" }, h("b", {}, c.name || c.board), h("span", {}, `${c.source}:${c.board}`),
        c.careers ? h("span", { title: "Its jobs link to the company's own careers site" }, link(c.careers, "careers site ↗")) : null,
        c.search_words && c.search_words.length ? h("span", { class: "also",
          title: `Its own search is also asked for: ${c.search_words.join(", ")}` }, icon("search", 11), c.search_words.join(", ")) : null,
        c.error ? h("span", { class: "err" }, "Unknown source: update jobwatch or remove") : null),
      h("button", { class: "x", title: `Edit ${c.name || c.board}'s ${(s.word_search || []).includes(c.source) ? "name, careers link or search words" : "name or careers link"}`, "aria-label": "Edit",
        onclick: () => { editing = i; drawCompanies(); } }, icon("pencil", 13)),
      h("button", { class: "x", title: `Stop watching ${c.name || c.board}`, "aria-label": "Remove",
        onclick: () => { companies.splice(i, 1); editing = null; drawCompanies(); } }, "✕"),
      c.health ? healthRow(c.health, healthAfter)
      : HEALTH_SOLVED.has(`${c.source}:${c.board}`) ? solvedRow(HEALTH_SOLVED.get(`${c.source}:${c.board}`), drawCompanies) : null))
    : [h("div", { class: "muted small" }, "No companies yet.")])));
  drawCompanies();

  const finder = companyFinder(hit => companies.some(c => c.source === hit.source && c.board === hit.board),
    (hit, typed) => { companies.push({ source: hit.source, board: hit.board, name: hit.name || typed }); drawCompanies(); },
    // kept at once (the file's version comes back with it), and in what Save sends, so Save doesn't take it off
    async name => { sug.watch_always = (await api("/api/companies/keep", { company: name })).kept; });

  const inp = filterInputs(f);
  const { locations, country, minPay, requirePay } = inp;
  const departments = areaInput(f.exclude_departments, "sales\nrecruiting");

  // filters.flags: not filters, warnings on queued jobs whose posting says this (words, and why it matters)
  const flags = ruleList("flags", Object.keys(f.flags || {}), (s.rules || {}).flags, { warnings: f.flags || {} });

  // Keywords, several to a row: the word, how much it matters (kwWeight) and ✕. Enter in a word starts the next one.
  const kwRows = h("div", { class: "kws" });
  const addKw = (k = "", w = 1) => {
    const word = h("input", { type: "text", placeholder: "e.g. Python", "aria-label": "Keyword" }); word.value = k;
    const weight = kwWeight(w, () => kwRows.dispatchEvent(new Event("change", { bubbles: true })));
    const row = h("div", { class: "kwi" }, word, weight,
      h("button", { type: "button", class: "kwx", title: "Remove this keyword", "aria-label": "Remove this keyword",
        onclick: () => row.remove() }, "✕"));
    word.addEventListener("keydown", e => {
      if (e.key !== "Enter" || e.isComposing || !word.value.trim()) return;
      e.preventDefault();
      addKw().focus();
    });
    kwRows.append(row);
    return word;
  };
  Object.entries(s.keywords || {}).forEach(([k, w]) => addKw(k, w));
  if (!Object.keys(s.keywords || {}).length) addKw();

  // How often the page checks the boards by itself (fetch_every). A value written by hand that isn't one of these
  // shows as itself, and is kept.
  const EVERY = [["1h", "every hour"], ["3h", "every 3 hours"], ["6h", "every 6 hours"], ["12h", "every 12 hours"],
    ["1d", "once a day"], ["8am, 2pm, 8pm", "at 8 AM, 2 PM and 8 PM"],
    ["off", "only when I ask for a check"]];
  const everyNow = s.fetch_every === null || s.fetch_every === undefined ? "6h"
    : ["0", "false", "no", "never"].includes(String(s.fetch_every).toLowerCase()) ? "off" : String(s.fetch_every);
  const every = h("select", {}, EVERY.some(([v]) => v === everyNow) ? null : h("option", { value: everyNow }, everyNow),
    EVERY.map(([v, label]) => h("option", { value: v }, label)));
  every.value = everyNow;

  // Today's picks (display.today) and the pace (pace.daily, pace.max). Blank: the default, shown greyed.
  const D = s.defaults, pace = s.pace || {};
  const picksN = numInput((s.display || {}).today, D.display.today), daily = numInput(pace.daily, D.pace.daily),
    most = numInput(pace.max, D.pace.max);
  // Today's Posted within chip (display.today_defaults.posted) and how age lowers Best fit's order (display.age_decay).
  const decayNow = (s.display || {}).age_decay || {};
  const postedN = numInput(((s.display || {}).today_defaults || {}).posted, D.display.today_defaults.posted),
    grace = numInput(decayNow.grace_days, D.display.age_decay.grace_days),
    perDay = numInput(decayNow.per_day, D.display.age_decay.per_day, { step: 0.1 }),
    cutoff = numInput(decayNow.cutoff_days, D.display.age_decay.cutoff_days);

  // Fit scores: where the model runs and what's tried when it can't (aiSetup), which model, and when it scores by
  // itself (on for the local model unless set).
  const scoring = s.scoring || {};
  const aiS = aiSetup(s), backend = aiS.select;
  aiS.showUsage();  // each backend's counts and cost, on its card
  const autoDefault = () => backend.value === "local";
  const auto = checkLine(scoring.auto ?? autoDefault(), "Score new jobs by themselves while the page is open");
  backend.addEventListener("change", () => { if (scoring.auto === undefined) auto.box.checked = autoDefault(); });
  // Background scoring through the Message Batches API, half price, landing in minutes to hours, while Claude scores
  // first in the chain as shown above (scoring.backend, or a dated Claude step ahead of it); the Score button and
  // every other score asked for in the page stay one instant call. With another scorer first it shows, switched
  // off, saying why (hidden, it looked like a setting left off).
  const batchApi = checkLine(scoring.batch_api, "Half price for background scoring: Claude through the Batches API " +
    "(scores land in minutes to hours). The Score button stays instant");
  const batchWhy = h("span", { class: "muted small" });
  batchApi.el.append(batchWhy);
  const showBatch = () => {
    const claude = aiS.first() === "claude";
    batchApi.box.disabled = !claude;
    if (!claude) batchApi.box.checked = false;
    batchApi.el.classList.toggle("off", !claude);
    batchWhy.textContent = claude ? "" : " · only when Claude API scores first";
  };
  aiS.onChain(showBatch); showBatch();
  const top = numInput(scoring.top, D.scoring.top);
  const perCompany = numInput(scoring.per_company, 0);
  // every prompt, edited and versioned in its own dialog (prompts.js); an older watchlist's scoring.prompts and
  // chat.prompt are kept as they are by the save below
  const prompts = promptsCard();
  const scoringValues = () => merged(scoring, { ...aiS.values(), top: numberOf(top), auto: auto.box.checked === autoDefault() ? null : auto.box.checked,
    batch_api: aiS.first() === "claude" && batchApi.box.checked ? true : null,
    per_company: numberOf(perCompany) || null });
  const chatC = chatCard(s), payC = payCard(s), alertsC = alertsCard(s), goalsC = goalsCard(s);
  const applicantC = applicantCard(s), extensionC = extensionCard(), incomingC = incomingCard(s), autoreadC = autoreadCard(s);
  const resumeKit = textInput(s.resume_kit, "resume");
  const tailorC = setCard("tailor", "Tailor resumes", "optional",
    h("p", { class: "small muted lead" }, "Prepare on a queued job can draft a resume for it with resume-kit " +
      "and keeps the PDF with the application, so Apply and the extension attach it. " +
      (s.tailor_ready ? "resume-kit is ready." : s.tailor_setup)),
    h("div", { class: "fields" },
      field("resume-kit command", resumeKit, "Blank: the `resume` command on your PATH. Otherwise its full path, " +
        "e.g. ~/tools/resume-kit/.venv/bin/resume.", "span3")));
  tailorC.classList.add("full");

  // Companies to watch (suggestions) and Skills to build (learning)
  const sug = s.suggestions || {}, learning = s.learning || {};
  const halfLife = numInput(sug.half_life, D.suggestions.half_life, { min: 1, max: 3650 });
  const sugLimit = numInput(sug.limit, D.suggestions.limit, { min: 1, max: 50 });
  const timeline = choice(TIMELINES.map(([v, label]) => [v, v === "any" ? "Any time" : `Within a ${label.toLowerCase()}`]),
    learning.timeline || D.learning.timeline);
  const near = textInput(learning.near, "e.g. Boulder, CO");
  const exampleJobs = numInput(learning.jobs, D.learning.jobs);

  const saveMsg = h("span", { class: "small muted", role: "status" });
  const head = pipHead("settings", pagehead("Settings", h("span", {}, "Your watchlist, saved to ", h("code", {}, s.path), ...watchFileTools())),
    { companies: companies.length });
  const pipNote = now => head.pipSay({ companies: companies.length, ...now });
  const save = async () => {
    const keywords = {};
    for (const row of kwRows.children) {
      const word = row.querySelector("input");
      if (word.value.trim()) keywords[word.value.trim()] = Number(row.querySelector(".kww").dataset.value);
    }
    if (!inp.maxAgeCheck()) {  // the error shows under the box
      saveMsg.textContent = `Not saved: ${AGE_LIMIT_LABEL.toLowerCase()} needs a whole number from 1 to ${AGE_LIMIT_MAX}, or blank.`;
      saveMsg.className = "small error"; inp.maxAge.focus(); return;
    }
    await Promise.all([flushRules(inp), flags.flush()]);
    const filters = mergeFilters(f, { ...filterValues(inp), exclude_departments: unlines(departments.value),
      flags: flags.warnings() });
    // theme and width save on their own
    const shown = settings.display || {};
    const display = merged(settings.display, {
      today: numberOf(picksN),
      today_defaults: merged(shown.today_defaults, { posted: numberOf(postedN) }),
      age_decay: merged(shown.age_decay, { grace_days: numberOf(grace), per_day: numberOf(perDay), cutoff_days: numberOf(cutoff) }) });
    fill(saveMsg, busyNote("Saving…")); saveMsg.className = "small muted";
    pipNote({ saving: true });
    try {
      await api("/api/settings", { companies: companies.map(c => ({ ...c, careers: c.careers || null })),
        filters, keywords, scoring: scoringValues(), chat: chatC.values(),
        learning: merged(learning, { timeline: timeline.value === D.learning.timeline && !learning.timeline ? null
          : timeline.value, near: textOf(near), jobs: numberOf(exampleJobs) }),
        display, pace: merged(pace, { daily: numberOf(daily), max: numberOf(most) }),
        pay: merged(payC.values(), goalsC.payValues()), alerts: alertsC.values(), incoming: incomingC.values(),
        goals: goalsC.goals(), comps: goalsC.weights(), applicant: applicantC.values(), autoread: autoreadC.values(),
        resume_kit: textOf(resumeKit),
        suggestions: merged(sug, { half_life: numberOf(halfLife), limit: numberOf(sugLimit) }),
        fetch_every: every.value === everyNow && (s.fetch_every === null || s.fetch_every === undefined) ? null : every.value });
      settings = await api("/api/settings");
      saveMsg.textContent = "Saved."; saveMsg.className = "small muted";
      pipNote({ saved: true });
      summed(); showGroup(remembered("settings.tab", SET_GROUPS[0].id), { hash: false });  // the rail's lines say what's saved
      if (companies.length) toast("Saved. Look at the boards now?", startCheck, null, "Check now", 8000);
    } catch (e) { saveMsg.textContent = e.message; saveMsg.className = "small error"; pipNote({ error: true }); }
  };

  const companiesCard = setCard("companies", "Companies you watch", null,
    h("div", { class: "row find" }, h("div", { style: "flex:1" }, finder.input), finder.button),
    finder.out,
    h("div", { class: "row between" }, watching,
      h("div", { class: "row every" }, h("span", { class: "small muted" }, "Check for new jobs"), every,
        checkNowButton("Check boards now", "btn ghost"))),
    companyList);
  companiesCard.classList.add("full");
  companiesFold = foldSettingsCard(companiesCard, "companies", () => companies.length);

  const filtersCard = setCard("filters", "What you're looking for", "a job must pass these to show",
    // rows that can grow long (titles, words left out, flags) take the card's whole width, their chips and rule
    // cards flowing across it; the short parts (companies, places, limits) sit three abreast between them
    h("div", { class: "fields set-full" },
      h("div", { class: "field wide tr-field" }, inp.titles.el)),  // its own heading (title-rules.js)
    h("div", { class: "fields set-full" },
      setGroupHead("x", "Leave out"),
      field(withIcon("briefcase", "Leave out titles with"), inp.exclude.el, "Whole words: “intern” leaves out Intern, not Internal Tools. " +
        "End a word with … for its endings (recruit… is recruiter and recruiting).", "wide"),
      field(withIcon("file", "Leave out postings that mention"), inp.excludeText.el,
        "Matched in the whole posting, as whole words; jobs listed without their text still show.", "wide")),
    h("div", { class: "set-cols" }, h("div", { class: "fields" },
      setGroupHead("building", "Companies"),
      field(withIcon("building", "Leave out companies"), inp.excludeCompanies,
        "One per line, by name. A lasting rule for companies you never want: their jobs aren't shown, scored, notified " +
        "or put in digests (their boards are still checked). To only hide one from Today, untick it in Today's Companies list."),
      field(withIcon("users", "Leave out departments"), departments, "One per line, for boards that list a department.")),
    h("div", { class: "fields" },
      setGroupHead("pin", "Where"),
      field(withIcon("pin", "Places"), h("div", { class: "stack" }, locations, h("span", { class: "small muted" }, PLACES_BUTTON_HELP), country),
        "“remote”, or a city or state, one per line."),
      field(withIcon("flag", "Your state"), inp.home, "US only: remote jobs open only in other states are left out."),
      field(withIcon("building", "Companies with an office near you"), inp.nearOffices,
        "One per line. Their jobs anywhere show, to ask the recruiter about working from that office; " +
        "`jobwatch offices` finds the ones that have posted jobs in your places.")),
    h("div", { class: "fields" },
      setGroupHead("gauge", "Limits"),
      field(withIcon("plane", "Most travel you'll accept"), inp.travel.el, "A job that requires more is left out of your picks, with " +
        "Apply anyway on its card. “Up to” more is only flagged, so you can ask.", "wide"),
      field(withIcon("dollar", "Minimum pay per year" + payIn()), h("div", { class: "stack" }, minPay,
        h("label", { class: "check" }, requirePay, h("span", {}, "Only jobs that list pay")), floorPreview(minPay, requirePay)),
        "Jobs that don't list pay still show, unless ticked."),
      field(withIcon("clock", AGE_LIMIT_LABEL), inp.maxAgeEl, AGE_LIMIT_HELP),
      field(withIcon("target", "Minimum fit score"), h("div", { class: "fitrange" }, inp.minFit, inp.fitOut),
        "Hides jobs scored below it; jobs not scored yet still show."))),
    h("div", { class: "fields set-full" },
      setGroupHead("flag", "Flags on queued jobs"),
      field(withIcon("alert", "Warnings"), flags.el,
        "Not filters: a queued job whose posting says this is flagged, with why it matters (the name on each card).", "wide")));

  const keywordsCard = setCard("keywords", "Keywords", "jobs mentioning these rank higher; a title match counts double",
    kwRows, h("div", { class: "row kw-foot" },
      h("button", { type: "button", class: "btn", onclick: () => addKw().focus() }, "Add keyword"),
      h("span", { class: "small muted" }, KW_WEIGHTS.map((w, i) => `${"★".repeat(i + 1)} ${w}`).join(" · "),
        " · Enter in a keyword starts the next one")));
  const keywordsFold = foldSettingsCard(keywordsCard, "keywords", () => kwRows.children.length);
  new MutationObserver(keywordsFold).observe(kwRows, { childList: true });

  const cards = [
    goalsC,
    companiesCard,
    filtersCard,
    keywordsCard,
    setCard("today", "Today's picks and your pace", null,
      h("div", { class: "set-cols" }, h("div", { class: "fields one" },
        setGroupHead("star", "Today's picks"),
        field(withIcon("star", "Today shows the top"), picksN, "In the order you sort by; 0 shows every match."),
        field(withIcon("calendar", "Today opens on posted within (days)"), postedN, "The Posted within chip Today starts on: 7 days unless " +
          "you set it; 0 starts on Any. A choice you make there is kept in this browser.")), h("div", { class: "fields one" },
        setGroupHead("trenddown", "Best fit and a posting's age"),
        field(withIcon("clock", "Best fit: days before older postings rank lower"), grace, "A posting this new or newer isn't marked down."),
        field(withIcon("trenddown", "Best fit: points lost a day after that"), perDay, "Taken off the posting's rank score, never its fit " +
          "score or badge, so a month-old posting needs a clearly better fit than a fresh one. 0 turns this off."),
        field(withIcon("stop", "Best fit: days after which a posting sorts last"), cutoff, "Older than this, a posting is listed below " +
          "every younger one. 0: no cutoff.")), h("div", { class: "fields one" },
        setGroupHead("send", "Your pace"),
        field(withIcon("send", "Applications a day"), daily, "Today and the queue count them; 0 turns this off."),
        field(withIcon("gauge", "At most"), most, "Past this, a note says the rest can wait. Nothing is ever blocked.")))),
    writersCard(),
    prepareCard(),
    setCard("resume", "Your resume and fit scores", "optional",
      uploadField("resume", ".pdf,.docx,.txt,.md", s.resume, "Fit scores compare a posting's requirements with your resume. " +
        `They need the scoring add-on: ${s.install_score || "pip install 'jobwatch[score]'"}.`),
      aiS.el,
      h("div", { class: "fields" },
        contextField(s),
        field("Score per digest", top, "jobwatch digest scores this many new jobs; 0 none."),
        field("Per company a day", perCompany, "The most jobs from one company the page scores by itself a day; " +
          "Score still scores any. 0: no cap.")),
      auto.el, batchApi.el),
    setCard("providers", "Cloud providers", null, providersCard(s, aiS)),
    setCard("people", "People you know", "optional",
      uploadField("connections", ".zip,.csv", s.connections, "On LinkedIn: Settings → Data privacy → Get a copy of your " +
        "data. Upload the archive (.zip) LinkedIn emails you, and each job shows who you know there, the people you " +
        "actually talk to first (from how often you've messaged, recommended or endorsed each other). Only those " +
        "counts are kept, never your messages. Connections.csv on its own works too. Everything stays on this " +
        "computer.")),
    interviewerCard(),
    scoresCard(),
    prompts,
    chatC,
    payC,
    alertsC,
    incomingC,
    setCard("suggestions", "Companies to watch", "suggested from alerts, jobs you add and HN posts",
      h("div", { class: "fields" },
        field(withIcon("clock", "Recent counts more"), halfLife, "Days: a job this old counts half as much as today's."),
        field(withIcon("building", "Companies listed"), sugLimit, "Today's panel shows up to 5 of them."))),
    setCard("skills", "Skills to build", null,
      h("div", { class: "fields" },
        field(withIcon("clock", "How soon"), timeline, "Courses longer than this are greyed."),
        field(withIcon("pin", "Programs near"), near, "A city, for certificate programs nearby. Blank: your first place."),
        field(withIcon("briefcase", "Example jobs"), exampleJobs, "Jobs listed with each skill."))),
    displayCard(s),
    uiCard(),
    updatesCard(),
    applicantC,
    tailorC,
    extensionC,
    autoreadC,
  ].filter(Boolean);

  // Sub tabs on a rail beside the cards (settings-rail.js): one group of cards at a time, in the group's order, each
  // with its place on the grid. Every card stays in the page (just hidden), so Save reads all of them.
  const order = id => SET_GROUPS.findIndex(g => g.cards.includes(id)) * 100 + SET_GROUPS.flatMap(g => g.cards).indexOf(id);
  cards.sort((a, b) => order(a.id.slice(4)) - order(b.id.slice(4)));
  settingsDecorate(cards);
  const rail = settingsRail(id => showGroup(id), saveMsg, save);
  const summed = () => rail.summaries(settingsSummaries(settings, { companies: () => companies.length,
    keywords: () => [...kwRows.querySelectorAll("input")].filter(i => i.value.trim()).length, first: () => aiS.first() }));
  summed();
  const banner = settingsBanner();
  const grid = h("div", { class: "settings-grid", id: "set-panel", role: "tabpanel" }, cards);
  rangeFill(grid);
  function showGroup(id, { card = null, hash = true } = {}) {
    const g = SET_GROUPS.find(x => x.id === id) || SET_GROUPS[0];
    let i = 0;
    for (const c of cards) {
      c.hidden = !g.cards.includes(c.id.slice(4));
      if (!c.hidden) c.style.setProperty("--i", i++);  // they rise in one after another
    }
    rail.mark(g.id);
    summed();
    banner.show(g, rail.said(g.id));
    grid.setAttribute("aria-labelledby", "set-tab-" + g.id);
    remember("settings.tab", g.id);
    if (hash) history.replaceState(null, "", "#settings/" + g.id);
    if (card) setTimeout(() => document.getElementById(card)?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }
  renderSettings.show = showGroup;
  const wanted = pageOfHash(location.hash, TABS);
  showGroup(wanted && wanted.tab === "settings" && wanted.sub ? wanted.sub : remembered("settings.tab", SET_GROUPS[0].id),
    { card: wanted && wanted.card });
  const dirty = e => {
    if (e.target.closest("#set-display, #set-ui")) return;  // these save at once
    saveMsg.textContent = "Unsaved changes"; saveMsg.className = "small unsaved";
    pipNote({ dirty: true });
  };
  grid.addEventListener("input", dirty);
  grid.addEventListener("change", dirty);
  grid.addEventListener("click", e => { if (e.target.closest(".company .x, .kw .btn, .kwx, .list-item .btn")) dirty(e); });
  put(head, h("div", { class: "set-layout" }, rail, h("div", { class: "set-main" }, banner, grid)),
    // jobwatch has no usage tracking, so a star is the only way its author learns anyone uses it
    h("p", { class: "small muted set-star" }, icon("star", 13), "Does jobwatch help your search? ",
      h("a", { href: STAR_URL, target: "_blank", rel: "noopener" }, "Star it on GitHub"),
      ": jobwatch has no usage tracking, so a star is the only way I know it helps. Landed an interview? ",
      h("a", { href: TIP_URL, target: "_blank", rel: "noopener" }, "Buy me a $1 coffee"), "."));
}

