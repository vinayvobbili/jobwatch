"use strict";
// Step 2: the jobs you want: titles, places, remote, and a pay target. "Suggest titles from my resume" is offered
// only when a model can run (/api/onboarding); the suggestions are clearly marked and nothing is added until clicked.
function onboardJobs(ctx) {
  const s = settings, f = s.filters || {}, places0 = f.locations || [], pal = obPal(1);
  const titles = ruleList("titles", f.titles || [], (s.rules || {}).titles, { labels: f.labels || {}, code: false });
  const places = areaInput(places0.filter(l => l.toLowerCase() !== "remote"), "Boulder, CO\nDenver");
  places.rows = 3;
  places.setAttribute("aria-label", "Where: a city or state a line");
  let how = workStyle(places0), howSaid = places0.length > 0;
  const saidCountry = String(f.remote_country || "US").trim().toLowerCase();
  const elsewhere = countrySelect(f.remote_country, true);
  const country = chipPick([["US", "Open in the US"], ["any", "Anywhere"], ["other", "Another country"]],
    saidCountry === "any" ? "any" : US_NAMES.has(saidCountry) ? "US" : "other", { US: "flag", any: "cloud", other: "pin" },
    v => { elsewhere.hidden = v !== "other"; });
  elsewhere.hidden = country.value() !== "other";
  const remoteCountry = () => country.value() === "other" ? elsewhere.value : country.value();
  const placesBox = h("div", { class: "ob-sub" }, h("label", { class: "ob-sub-label" }, icon("pin", 13), "Where? A city or state a line"),
    places, h("p", { class: "ob-note" }, "Hybrid jobs count as jobs in their city: most boards don't say which are hybrid."));
  const countryBox = h("div", { class: "ob-sub" }, h("span", { class: "ob-sub-label" }, icon("cloud", 13), "Remote jobs"), country.el,
    elsewhere);
  const sync = () => {
    placesBox.hidden = how === "remote";
    countryBox.hidden = how === "near";
  };
  const howCtl = chipPick(WORK_STYLES, how, { remote: "cloud", near: "pin", either: "layers" }, v => { how = v; howSaid = true; sync(); });
  sync();
  const target = textInput(targetText(s.pay || {}), "e.g. 180000, or 170000-190000");
  const keywords = new Set();
  const ideas = h("div", { class: "ob-ideas" });
  const chips = (title, list, add) => h("div", { class: "ob-sub" }, h("span", { class: "ob-sub-label" }, icon("sparkle", 13), title),
    h("div", { class: "ob-chips" }, list.map(t => h("button", { class: "ob-chip", type: "button", "aria-pressed": "false",
      onclick: e => { add(t); e.currentTarget.setAttribute("aria-pressed", "true"); } }, h("span", {}, t)))));
  const addTitle = t => titles.add(t);
  const draw = o => {
    if (!o.ready) return fill(ideas, o.why ? h("p", { class: "ob-note" }, `Title ideas need a model: ${o.why}`) : null);
    const ask = h("button", { class: "btn", type: "button" }, icon("sparkle", 14), "Suggest titles from my resume");
    const note = h("p", { class: "ob-note" }, o.where.local
      ? "Optional. Your resume and what you told me go to the model on this computer, only when you press this."
      : isOrder(o.where) ? "Optional. Only when you press this, your resume and what you told me go to the first of your " +
        `llm.order that can answer (${o.where.label}), ${ORDER_KEPT}.`
      : `Optional. Your resume and what you told me go to ${o.where.label} (not this computer) only when you press this.`);
    const out = h("div", {});
    ask.onclick = async () => {
      ask.disabled = true; fill(out, h("div", { class: "muted small" }, busyNote("Thinking…")));
      try {
        const r = await api("/api/onboarding/titles", {});
        fill(out, h("div", { class: "help" }, `Suggestions from ${r.where.local ? "the model on this computer" : r.where.label}, not facts about you. Click the ones you want.`),
          chips("Titles:", r.titles, addTitle),
          r.keywords.length ? chips("Keywords:", r.keywords, k => keywords.add(k)) : null);
      } catch (e) { fill(out, h("div", { class: "error small" }, e.message)); }
      ask.disabled = false;
    };
    fill(ideas, ask, note, out);
  };
  api("/api/onboarding").then(draw).catch(() => fill(ideas));
  return h("div", { class: "card" },
    obIntro("The jobs you want", "What should jobwatch look for? Rough is fine: you can sharpen it any time."),
    h("div", { class: "ob-grid" },
      obCard(pal, { ic: "target", ac: "var(--accent)", title: "Job titles",
        why: "Type one and press Enter. A job matches when its title has the words, in any order.", cheer: "Good. I'll look for those." },
        h("div", { class: "ob-stack" }, titles.el, ideas), () => titles.values().length > 0),
      obCard(pal, { ic: "pin", ac: "var(--good)", title: "How do you want to work?",
        why: "Remote, near you, or either.", cheer: "Okay. I'll keep to that." },
        h("div", { class: "ob-stack" }, howCtl.el, placesBox, countryBox), () => howSaid),
      obCard(pal, { ic: "dollar", ac: "var(--warn)", title: "Pay you'd like",
        why: "Per year: a number, or a range like 170000-190000. A rough guess is fine: it helps rank jobs by pay.",
        cheer: "Noted. A guide, not a rule." }, target, () => !!target.value.trim())),
    onboardActions(ctx, async () => {
      const locations = workLocations(how, placeLines(places.value));
      await titles.flush();
      // The example watchlist's $150K floor is no answer of theirs: with the pay card empty it would hide jobs unseen.
      const floor = f.min_salary === 150000 && !target.value.trim() ? { min_salary: null } : {};
      const body = { filters: mergeFilters(f, { titles: titles.values(), locations, remote_country: remoteCountry(), ...floor }),
        pay: merged(s.pay, targetValues(target.value)) };
      if (keywords.size) body.keywords = { ...(s.keywords || {}), ...Object.fromEntries([...keywords].map(k => [k, 1])) };
      await api("/api/settings", body);
    }, pal));
}

// "How do you want to work?" and filters.locations, both ways: remote only is ["remote"]; hybrid or on-site is the
// places alone (it needs one: no places would let every place through); either is the places and remote.
const WORK_STYLES = [["remote", "Remote only"], ["near", "Hybrid or on-site near me"], ["either", "Either"]];
function workStyle(locations) {
  const remote = locations.some(l => l.toLowerCase() === "remote"), places = locations.length - (remote ? 1 : 0);
  return remote && !places ? "remote" : !remote && places ? "near" : "either";
}
function workLocations(how, places) {
  if (how === "near" && !places.length) throw new Error("Name a city or state for hybrid or on-site jobs.");
  return [...(how === "remote" ? [] : places), ...(how === "near" ? [] : ["remote"])];
}

// Where should jobwatch look (discover.py): a run's state from /api/discover, asked again every DISCOVER_POLL_MS while it
// goes. What it's doing and the seconds, a bar of the boards read, the companies and matching jobs found so far, the
// companies as they come in, and a job-hunt tip that changes every 10 seconds. The run is the server's: leaving the page
// leaves it going, and coming back shows it where it is. start: begin a run when none has been made (the step's first
// visit); else one that isn't running shows only once it has a result. back: a way to the titles, when there are none.
// on.found(n, latest) hears each time the count of companies grows; on.done(state) once, at the end; on.near(near,
// looking) the health systems near the places named (a clinical title's run), while they're looked up and after.
const DISCOVER_POLL_MS = 1500, DISCOVER_SHOWN = 12;
function discoverLive({ start = true, back = null, on = {} } = {}) {
  const status = h("div", { class: "ob-find-top", role: "status" });
  const fillEl = h("i");
  const bar = h("div", { class: "ob-find-bar", role: "progressbar", "aria-label": "Job boards read", "aria-valuemin": "0" }, fillEl);
  const nCo = h("b"), nJobs = h("b"), nBoards = h("b");
  const tile = (ic, color, num, label) => h("div", { class: "ob-find-tile", style: `--tc:${color}` },
    h("span", { class: "ob-find-ico" }, icon(ic, 18)), num, h("span", {}, label));
  const tiles = h("div", { class: "ob-find-tiles" }, tile("building", "var(--accent)", nCo, "companies hiring"),
    tile("target", "var(--good)", nJobs, "matching jobs"), tile("search", "var(--tip-sky)", nBoards, "job boards read"));
  const found = h("div", { class: "ob-found", "aria-label": "Companies found" });
  const tip = h("p", { class: "ob-find-tip", hidden: true });
  const end = h("p", { class: "ob-find-end", hidden: true });
  const err = h("p", { class: "error small", role: "alert", hidden: true });
  const el = h("div", { class: "ob-find" }, status, bar, tiles, found, end, tip, err);
  let timer = 0, busy = null, slot = -1, shownTip = lastWaitLine, count = 0, over = false;
  const rotate = s => {
    if (Math.floor(s / WAIT_ROTATE_S) === slot) return;
    slot = Math.floor(s / WAIT_ROTATE_S);
    shownTip = lastWaitLine = nextWaitLine(shownTip);
    const t = WAIT_LINES[shownTip];
    tip.dataset.accent = t.accent;
    tip.replaceChildren(...waitTip(t));
  };
  const draw = st => {
    const p = st.progress || { total: 0, done: 0, companies: 0, matching: 0, found: [], skipped: 0, failed: 0 };
    steadyNumbers(nCo, String(p.companies)); steadyNumbers(nJobs, String(p.matching));
    steadyNumbers(nBoards, p.total ? `${p.done} of ${p.total}` : "0");
    fillEl.style.width = `${p.total ? Math.round(p.done / p.total * 100) : 0}%`;
    bar.setAttribute("aria-valuemax", String(p.total)); bar.setAttribute("aria-valuenow", String(p.done));
    fill(found, p.found.slice(-DISCOVER_SHOWN).map(f => h("span", { class: "ob-co", title: `${plural(f.jobs, "matching job")}` },
      monogram(f.company), f.company, h("span", { class: "ob-co-n" }, String(f.jobs)))),
      p.companies > Math.min(p.found.length, DISCOVER_SHOWN) ? h("span", { class: "ob-find-more" }, `and ${p.companies - Math.min(p.found.length, DISCOVER_SHOWN)} more`) : null);
    if (p.near) on.near?.(p.near, p.phase === "nearby" && st.running);
    if (st.running) {
      // the first part: the employers near the places named (nearby.py), from the registries for these titles
      const doing = p.phase === "nearby" ? `Looking up employers near ${p.near?.place || "you"}…` : "Looking for companies hiring for your titles…";
      if (!busy || busy.doing !== doing) {
        busy?.stop();
        busy = busyNote(doing, { since: Date.now() - (st.seconds || 0) * 1000, onTick: rotate });
        busy.doing = doing;
        fill(status, busy);
        tip.hidden = false;
      }
    } else {
      busy?.stop(true); busy = null;
      tip.hidden = true;
      if (st.progress) {
        fill(status, h("span", { class: "ob-find-done" }, icon("check", 15), `Done in ${elapsedWords(st.seconds || 0)}`));
        end.hidden = false;
        end.textContent = p.companies
          ? `Found ${plural(p.companies, "company", "companies")} with ${plural(p.matching, "matching job")}. jobwatch watches them now, ` +
            "and their jobs are on Today. It keeps finding more as new jobs come in."
          : "Nothing matched your titles and places on these boards today. Try a broader title, or another place; " +
            "your job-alert emails bring in the rest, and their companies are watched too.";
      }
    }
    err.hidden = !st.error; err.textContent = st.error || "";
    if (p.companies > count) { count = p.companies; on.found?.(count, p.found.at(-1)); }
    if (!st.running && st.progress && !over) { over = true; on.done?.(st); }
  };
  const poll = async () => {
    timer = 0;
    if (!el.isConnected) return busy?.stop();  // the page moved on: the run goes on without it
    try {
      const st = await api("/api/discover");
      draw(st);
      if (st.running) timer = setTimeout(poll, DISCOVER_POLL_MS);
    } catch (e) {
      err.textContent = e.message; err.hidden = false;
      timer = setTimeout(poll, DISCOVER_POLL_MS * 4);
    }
  };
  const go = async fresh => {
    try {
      let st = await api("/api/discover");
      if (st.why && !st.running) {
        el.hidden = false;
        fill(status, h("span", {}, st.why));
        if (back) status.append(h("button", { class: "btn small", type: "button", onclick: back }, "Add a title"));
        bar.hidden = tiles.hidden = true;
        return;
      }
      if (fresh || (start && !st.running && !st.progress)) { st = await api("/api/discover", {}); over = false; count = 0; }
      el.hidden = !st.running && !st.progress;
      bar.hidden = tiles.hidden = false;
      draw(st);
      clearTimeout(timer);
      if (st.running) timer = setTimeout(poll, DISCOVER_POLL_MS);
    } catch (e) { el.hidden = false; err.textContent = e.message; err.hidden = false; }
  };
  el.hidden = !start;
  el.again = () => go(true);  // look again (a button's), with what's saved now
  go(false);
  return el;
}

// Employers near you (nearby.py's registries, such as Medicare's list of hospitals, through discoverLive's on.near):
// the employers near the places named, for the titles given, each a chip to tap. One whose board has a matching job is
// watched already (filled, ticked); a tap stops watching it, with Undo, and a tap on one not watched watches it. Those
// jobwatch can't read (no board found, a system it doesn't read, USAJOBS) are grouped in one quiet list, each with why:
// nothing to tap there. show(near, looking) draws what the run says; redraw() after the watchlist changes. onChange
// hears each tap's change. extra: what goes at the card's foot (the "Add one yourself" box).
function employersNear(pal, onChange, extra = null) {
  const note = h("p", { class: "ob-note" }), chips = h("div", { class: "ob-nears", "aria-label": "Employers near you" });
  const rest = h("ul", { class: "ob-near-rest" }), err = h("p", { class: "error small", role: "alert", hidden: true });
  const restWrap = h("div", { class: "ob-sub" }, h("span", { class: "ob-sub-label" }, icon("info", 13), "Can't read these yet"), rest);
  const card = obCard(pal, { ic: "building", ac: "var(--tip-rose)", span: true, label: "Near you", title: "Employers near you",
    why: "From public lists of local employers (such as Medicare's list of hospitals), for the titles you gave. jobwatch " +
      "looks up each one's job board and watches the ones with jobs for your titles. Tap one to watch it or stop." },
    h("div", { class: "ob-stack" }, note, chips, restWrap, err, extra), null);
  const empty = h("p", { class: "ob-note" }, "No public list of employers near you covers these titles yet. Add any you know below.");
  card.querySelector(".ob-stack").prepend(empty);
  let near = null, looking = false, greeted = false;
  const parts = b => { const i = b.indexOf(":"); return [b.slice(0, i), b.slice(i + 1)]; };
  const sites = s => plural(s.sites, s.unit || "site");
  const watched = s => { const [source, board] = parts(s.board); return settings.companies.some(c => c.source === source && c.board === board); };
  const toggle = async (s, on) => {
    const [source, board] = parts(s.board);
    err.hidden = true;
    try {
      const keep = settings.companies.filter(c => !(c.source === source && c.board === board)).map(c => ({ ...c }));
      await api("/api/settings", { companies: on ? [...keep, { source, board, name: s.name }] : keep });
      settings = await api("/api/settings");
      draw(); onChange?.();
      if (on) pal.say(`Watching ${s.name} too.`, "cheering");
      else toast(`Stopped watching ${s.name}.`, () => toggle(s, true));
    } catch (e) { err.textContent = e.message; err.hidden = false; }
  };
  const chip = s => {
    const on = watched(s);
    return h("button", { class: "ob-co ob-near", type: "button", "aria-pressed": String(on),
      title: on ? `Watching ${s.name} (${s.board}): tap to stop` : `Not watched yet (no jobs for your titles there today): tap to watch ${s.name}`,
      onclick: () => toggle(s, !on) },
      monogram(s.name), s.name, h("span", { class: "ob-near-n" }, sites(s)),
      h("span", { class: "ob-near-mark" + (on ? "" : " off"), "aria-hidden": "true" }, on ? icon("check", 11) : null));
  };
  const lookingChip = s => h("span", { class: "ob-co ob-near", title: "Looking up its job board…" },
    monogram(s.name), s.name, h("span", { class: "ob-near-n" }, sites(s)),
    h("span", { class: "busy-spin", "aria-hidden": "true" }));
  const draw = () => {
    const all = near?.employers || [];
    empty.hidden = !!(all.length || near?.note || looking);
    card.querySelector("h3").textContent = near?.place ? `Employers near ${near.place}` : "Employers near you";
    note.textContent = near?.note || "";
    note.hidden = !near?.note;
    fill(chips, ...all.filter(s => s.board).map(chip),
      ...(looking ? all.filter(s => !s.board && !s.why).map(lookingChip) : []),
      near?.more ? h("span", { class: "ob-find-more" }, `and ${near.more} more further out`) : null);
    const out = all.filter(s => !s.board && s.why);
    fill(rest, ...out.map(s => h("li", {}, h("b", {}, s.name), ` (${sites(s)}): ${s.why}`)));
    restWrap.hidden = !out.length;
  };
  draw();
  return {
    card,
    redraw: draw,
    show: (n, isLooking) => {
      near = n; looking = isLooking;
      if (!greeted && (n.employers || []).length) {
        greeted = true;
        pal.say(`${plural(n.employers.length, "employer")} near you. Let's see who's hiring.`, "hopeful");
      }
      draw();
    },
  };
}

// Step 3: where to look. jobwatch finds the companies itself (discoverLive, discover.py): the look starts as the step
// opens and shows as it goes, and never holds the person up (it carries on when they move on; Today fills as companies
// are found). The words say what it reads and what it can't, and how the rest comes in (alert emails). Employers near
// the person (employersNear) come as chips, and "Add one yourself" takes a careers link or a name: a board found is
// watched, and one jobwatch can't read can be kept, link only. None at all is fine.
function onboardWhere(ctx) {
  const pal = obPal(2), watching = h("div", { class: "ob-watching" });
  const mine = () => settings.companies.filter(c => !["hn", "vc"].includes(c.source));
  const kept = () => (settings.suggestions || {}).watch_always || [];
  const drawWatching = () => {
    const n = settings.companies.length;
    fill(watching, mine().length || kept().length
      ? [...mine().map(c => h("span", { class: "ob-co", title: `${c.source}:${c.board}` }, monogram(c.name || c.board), c.name || c.board)),
        ...kept().map(name => h("span", { class: "ob-co ob-linkonly", title: "Link only: add its jobs with a link or the pasted text. jobwatch keeps looking for its board." },
          monogram(name), name, h("span", { class: "ob-near-n" }, "link only")))]
      : h("p", { class: "ob-note" }, "None named. That's fine: jobwatch finds them for you."));
    pal.tally(n ? `Watching ${plural(n, "board")}` : "");
  };
  const added = name => { drawWatching(); pal.say(`Added ${name}. I'll watch it too.`); };
  drawWatching();
  const live = discoverLive({ back: ctx.back, on: {
    found: (n, latest) => {
      pal.say(n === 1 ? `Found one: ${latest.company}!` : `${n} companies so far. ${latest.company} too!`, "cheering");
      api("/api/settings").then(s => { settings = s; drawWatching(); nearby.redraw(); }).catch(() => {});
    },
    near: (n, looking) => nearby.show(n, looking),  // (nearby is made below, with the box it holds; the run answers later)
    done: st => pal.say(st.progress.companies ? "All done. They're on Today." : "Nothing yet. Alerts can fill the gaps.",
      st.progress.companies ? "cheering" : "hopeful"),
  } });
  const again = h("button", { class: "btn ghost small", type: "button", onclick: () => live.again() }, icon("refresh", 13), "Look again");
  const finder = companyFinder(hit => settings.companies.some(c => c.source === hit.source && c.board === hit.board),
    async (hit, typed) => {
      await api("/api/settings", { companies: [...settings.companies.map(c => ({ ...c })),
        { source: hit.source, board: hit.board, name: hit.name || typed }] });
      settings = await api("/api/settings");
      added(hit.name || typed);
    },
    async name => {
      await api("/api/companies/keep", { company: name });
      settings = await api("/api/settings");
      drawWatching();
      pal.say(`Kept ${name}. Add its jobs by link, and I'll keep looking for its board.`, "hopeful");
    });
  const dream = h("details", { class: "ob-open" },
    h("summary", {}, icon("plus", 14), h("span", { class: "when-shut" }, "Add one yourself"), h("span", { class: "when-open" }, "Done adding")),
    h("div", { class: "ob-stack" },
      h("p", { class: "ob-note" }, "Paste a link to a careers page or a job, or type the employer's name."),
      h("div", { class: "row find" }, h("div", { style: "flex:1" }, finder.input), finder.button),
      finder.out, h("span", { class: "ob-sub-label" }, icon("building", 13), "Named by you"), watching));
  const nearby = employersNear(pal, drawWatching, dream);
  return h("div", { class: "card" },
    obIntro("Where should jobwatch look?", "Leave it to jobwatch: it finds companies hiring for your titles and places, " +
      "and keeps watching them. Go on whenever you like; it carries on."),
    h("div", { class: "ob-grid" },
      obCard(pal, { ic: "search", ac: "var(--accent)", span: true, label: "Automatic", title: "Finding companies for you",
        why: "It reads public job boards, large employers' careers pages and investors' portfolio boards, for your " +
          "titles and places. It never reads LinkedIn or Indeed, and nothing about you is sent beyond those searches." },
        h("div", { class: "ob-stack" }, live, h("div", { class: "row" }, again)), null),
      nearby.card,
      obCard(pal, { ic: "inbox", ac: "var(--tip-sky)", span: true, label: "Next step", title: "The rest come by email",
        why: "Jobs posted only on LinkedIn or Indeed reach jobwatch through your job-alert emails, and their companies " +
          "are watched too." },
        h("p", { class: "ob-note" }, "The next step sets that up, or Settings → Alerts & skills any time."), null)),
    onboardActions(ctx, async () => {}, pal));  // nothing to save: what's found, or named, is saved as it comes
}

