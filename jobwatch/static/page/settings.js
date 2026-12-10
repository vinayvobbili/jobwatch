"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: Settings, your goals, your details for application forms, and fit scoring's cost.

// -- settings

function lines(v) { return (v || []).join("\n"); }
// One per line, or comma-separated; a comma inside brackets or after a backslash is a pattern's own (`{0,40}`, `[,;]`).
function unlines(v) {
  const out = [];
  for (const line of v.split("\n")) {
    let depth = 0, from = 0;
    for (let i = 0; i < line.length; i++) {
      const c = line[i];
      if (c === "\\") i++;
      else if ("([{".includes(c)) depth++;
      else if (")]}".includes(c)) depth = Math.max(0, depth - 1);
      else if (c === "," && !depth) { out.push(line.slice(from, i)); from = i + 1; }
    }
    out.push(line.slice(from));
  }
  return out.map(s => s.trim()).filter(Boolean);
}
// Places and company names, one per line: "Boulder, CO" is one place, "Initech, Inc." one company.
function placeLines(v) { return v.split("\n").map(s => s.trim()).filter(Boolean); }

// A setting in Settings: a short label, its input, and a line of help under it (so inputs side by side line up).
function field(label, input, help, cls) {
  const f = h("div", { class: "field" + (cls ? " " + cls : "") + (help ? " has-help" : "") }, h("label", {}, label,
    help ? h("span", { class: "qm", role: "button", tabindex: "0", title: help, "aria-label": "Help",
      onclick: e => { e.preventDefault(); f.classList.toggle("open"); e.currentTarget.classList.toggle("on"); },
      onkeydown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.click(); } } }, "?") : null),
    input, help ? h("div", { class: "help" }, help) : null);
  return f;
}
// Inputs for settings that may be left blank: blank is the default, shown as the placeholder.
function numInput(value, placeholder, { min = 0, max, step = 1 } = {}) {
  const i = h("input", { type: "number", min, max, step, placeholder: placeholder ?? "" });
  i.value = value ?? "";
  return i;
}
function textInput(value, placeholder) {
  const i = h("input", { type: "text", placeholder: placeholder ?? "" });
  i.value = value ?? "";
  return i;
}
function areaInput(list, placeholder) {
  const t = h("textarea", { placeholder: placeholder ?? "" });
  t.value = lines(list);
  return t;
}
function choice(options, value) {
  const s = h("select", {}, options.map(([v, label]) => h("option", { value: v }, label)));
  s.value = value ?? "";
  return s;
}
function checkLine(on, text) {
  const box = h("input", { type: "checkbox" });
  box.checked = !!on;
  return { box, el: h("label", { class: "check" }, box, h("span", {}, text)) };
}
function numberOf(i) { return i.value.trim() === "" ? null : Number(i.value); }
function textOf(i) { return i.value.trim() || null; }
// A watchlist section as saved, with these settings set; one left blank (null) is left out, for its default.
// Settings in it that the page doesn't edit are kept. null when nothing's left.
function merged(base, values) {
  const out = { ...(base || {}) };
  for (const [k, v] of Object.entries(values)) {
    if (v === null || v === undefined || v === "" || (Array.isArray(v) && !v.length)) delete out[k];
    else out[k] = v;
  }
  return Object.keys(out).length ? out : null;
}
// A Settings card, with an id for the bar's links to it
// Each card has an icon, a hue shift for its tile, and a one-line subtitle (used when the card gives no hint).
const SET_LOOK = {
  writers: ["layers", 100, "Which model writes what"],
  goals: ["sparkle", 0, "What you want next"], companies: ["cloud", -30, "The job boards jobwatch checks"],
  filters: ["check", 25, "A job must pass these to show"], keywords: ["pencil", 50, "Words that rank a job higher"],
  today: ["calendar", -50, "How much Today shows and your pace"], resume: ["file", 15, "Your resume and fit scores"],
  people: ["users", 40, "Who you know at companies"], usage: ["dollar", 35, "Which backend scores, and what it cost"],
  prompts: ["pencil", -20, "What the model is told"],
  providers: ["cloud", 75, "A free or paid API (OpenRouter, Groq, Google or any OpenAI-compatible one) for fit scores"],
  chat: ["send", 30, "The chat about your jobs"],pay: ["dollar", -60, "Expected pay"], alerts: ["inbox", 10, "Job-alert emails"],
  incoming: ["inbox", 80, "Texts, WhatsApp, Gmail and LinkedIn"],
  suggestions: ["plus", -10, "Companies worth watching"], skills: ["arrow", 55, "What to learn next"],
  display: ["refresh", -40, "Company pages, stories and files"], ui: ["sparkle", -90, "How the page looks and moves"],
  applicant: ["users", 70, "Your details for application forms"],
  extension: ["send", -70, "Fill application forms from jobwatch"],
  updates: ["zap", 20, "What this page runs, and what is waiting"],
};
// A card's header: an icon orb, the title (plus anything in extra), and a one-line subtitle.
function setHead(id, title, hint, extra) {
  const [ic, hue, dflt] = SET_LOOK[id] || ["sparkle", 0, ""];
  return h("div", { class: "set-head" }, h("div", { class: "set-orb", style: `--hue:${hue}deg` }, icon(ic, 19)),
    h("div", { class: "t" }, h("h3", {}, title, extra || null), h("p", { class: "set-sub" }, hint || dflt)));
}
function setCard(id, title, hint, ...kids) {
  return h("div", { class: "card", id: "set-" + id }, setHead(id, title, hint), kids);
}

// Which model writes what (GET /api/writers, writers.py), read-only: each task's writers in the order tried, what
// leaves this computer when one off it writes, and the API credit's spend against its caps.
const WRITER_GROUPS = [["scores", "Scores"], ["drafts", "Drafts from a short allowlist"], ["chat", "These follow the chat setting"],
  ["private", "Letters, replies and checks"]];
const WRITER_ICONS = { claude: "cloud", agy: "sparkle", local: "lock", template: "note" };
function writerChain(steps) {
  return h("div", { class: "wr-chain" }, steps.map((s, i) => [i ? h("span", { class: "wr-then", "aria-hidden": "true" }, "›") : null,
    h("span", { class: `wr-step k-${WRITER_ICONS[s.kind] ? s.kind : "claude"}` + (s.off ? " off" : ""),
      title: [s.model, s.note, s.off ? "Skipped now: " + s.off : ""].filter(Boolean).join("\n") || null },
      icon(WRITER_ICONS[s.kind] || "cloud", 13), h("b", {}, s.label),
      s.model ? h("em", {}, writerModel(s.model)) : null,
      s.off ? h("em", {}, "· skipped now") : s.note && s.note.startsWith("on the credit") ? h("em", {}, "· " + s.note.replace("on the credit, ", "")) : null)]));
}
// A model's name as its chip shows it: without a repository's folder or the vendor's prefix (the tooltip has it whole).
function writerModel(id) {
  return id.split("/").pop().replace(/^(claude|gemini-\d+)-/, "");
}
function writerRow(t) {
  return h("div", { class: `wr-row g-${t.group}`, "data-writer": t.id },
    h("div", { class: "wr-task", title: "Set by " + t.setting }, h("span", { class: "wr-ico" }, icon(t.icon, 15)), h("b", {}, t.name)),
    writerChain(t.steps),
    t.sends.length ? h("div", { class: "wr-sends" }, h("span", { class: "wr-tag away" }, icon("cloud", 12), "May leave this computer"),
      t.sends.map(f => h("span", { class: "wr-field" }, f)))
    : h("div", { class: "wr-sends" }, h("span", { class: "wr-tag here" }, icon("lock", 12), "Stays on this computer")));
}
function writerMeter(label, spent, cap) {
  const share = cap > 0 ? Math.min(100, 100 * spent / cap) : 100;
  return h("div", { class: "wr-meter" }, h("div", { class: "row between" }, h("span", { class: "small muted" }, label),
    h("span", { class: "wr-money" }, `$${spent.toFixed(2)} of $${cap.toFixed(2)}`)),
    h("div", { class: "wr-bar", role: "meter", "aria-label": label, "aria-valuemin": 0, "aria-valuemax": cap, "aria-valuenow": spent },
      h("i", { style: `width:${share}%` })));
}
function writerCredit(c) {
  const when = c.days_left ? `${c.renews ? "renews" : "ends"} ${c.ends} · ${plural(c.days_left, "day")} left` : `ended ${c.ends}`;
  return h("div", { class: "wr-credit", "data-writer-credit": "1" },
    h("div", { class: "wr-credit-head" }, h("span", { class: "wr-ico" }, icon("dollar", 15)), h("b", {}, "Claude API credit"),
      h("span", { class: "wr-ends" }, icon("calendar", 12), when)),
    writerMeter(c.monthly ? `Spent this cycle, since ${c.since} (jobwatch's ledger)` : "Spent in all (jobwatch's ledger)",
      c.spent_total, c.total_cap),
    writerMeter("Spent today (Eastern)", c.spent_today, c.daily_cap),
    c.monthly ? h("p", { class: "small muted" }, "What a cycle leaves unspent expires, so today's cap rises as the renewal nears.") : null,
    c.skipped ? h("p", { class: "small wr-why" }, "Skipped now: " + c.skipped) : null);
}
function writersCard() {
  const body = h("div", {}, h("p", { class: "small muted lead" }, busyNote("Loading…")));
  const el = setCard("writers", "Which model writes what", "In the order tried, and what leaves this computer",
    cloudPanel({ offer: true }), body);
  el.classList.add("full");
  api("/api/writers").then(w => fill(body,
    w.credit.map(writerCredit),
    WRITER_GROUPS.map(([id, label]) => [h("h4", { class: "wr-group" }, label),
      h("div", { class: "wr-rows" }, w.tasks.filter(t => t.group === id).map(writerRow))]),
    h("p", { class: "small muted" }, "Read-only: these come from your watchlist. Point at a task to see the setting that decides it. ",
      "A writer further down is tried only when the ones before it can't.")),
    e => fill(body, h("p", { class: "small error" }, e.message)));
  return el;
}

function uploadField(kind, accept, current, help) {
  const input = h("input", { type: "file", accept });
  const status = h("span", { class: "muted small" }, current ? `Using ${current}` : "Not set");
  input.onchange = async () => {
    const file = input.files[0]; if (!file) return;
    fill(status, busyNote("Uploading…"));
    try {
      const r = await api(`/api/upload?kind=${kind}&name=${encodeURIComponent(file.name)}`, undefined, file);
      settings[kind] = r[kind];
      status.textContent = `Saved as ${r[kind]}` + (r.people !== undefined ? ` (${r.people} people` +
        (r.known !== undefined ? `, ${r.known} you've been in touch with` : "") + ")" : "");
    } catch (e) { status.textContent = e.message; status.className = "error small"; }
  };
  return h("div", {}, h("div", { class: "row upload" }, input, status),
    h("details", { class: "howto" }, h("summary", {}, "How does this work?"), h("div", { class: "help" }, help)));
}

// Watching a company's board, in place. The button looks for the board under the company's name. Many boards
// (Workday, Oracle, Jibe, Avature, an iCIMS or careers-site one on the company's own address) can't be found that way:
// the name doesn't give their address. Then, where the button was, a box asks for a link to the company's careers page
// or to one of its jobs, and what that finds is shown (the kind of board, how many roles, a few job titles to check it
// is the right company) before "Watch this board". Every message, errors included, stays in place until the next try;
// the only toast is the Undo after adding. opts: label, title, ghost (a quieter button); link: a link just given for a
// job there (the box opens with it and looks at once); entry: the board that link names outright, so one click adds it;
// onWatched(): after it is added, and after Undo; onClose(): after Cancel.
function boardWatch(company, { label = "Watch its board", title = "", ghost = false, link: jobLink = "", entry = "",
    onWatched = () => {}, onClose = null } = {}) {
  const root = h("div", { class: "board-watch" });
  const button = h("button", { class: ghost ? "btn ghost" : "btn", title }, label);
  const problem = h("div", { class: "bw-err", role: "alert", hidden: true });
  const say = (text, el = problem) => { el.textContent = text || ""; el.hidden = !text; };
  let stopButton = () => {};  // ends the seconds on the main button
  const home = () => { stopButton(); button.disabled = false; button.replaceChildren(label); fill(root, button, problem); };
  // r: what the server added ({entry, added}); what: the kind of board, when known ("Workday board")
  const watched = async (r, what) => {
    try { settings = await api("/api/settings"); } catch { /* the next page read will */ }
    if (r.already) {  // watched under another spelling of the name: nothing was added, so nothing to undo
      fill(root, h("div", { class: "bw-note", role: "status" }, `Already watched, as ${r.watched_as}. Nothing was added.`));
      return onWatched();
    }
    fill(root, h("div", { class: "bw-note", role: "status" },
      `Watching ${company}${what ? `'s ${what}` : ""}. Its roles come with the next check. `, checkNowButton()));
    const undo = async () => {
      try {
        await api("/api/boards/unwatch", { entry: r.entry });
        settings = await api("/api/settings");
        home();
        onWatched();
      } catch (e) { toast(e.message); }
    };
    if (r.added === false) toast(`Watching ${company}.`, startCheck, null, "Check now", 8000);
    else toast(`Watching ${company}. “Check for new jobs” on Today shows its roles.`, undo, null, "Undo", 8000);
    onWatched();
  };
  const hitBox = (hit, drop) => {
    const watch = h("button", { class: "btn primary" }, "Watch this board");
    const err = h("div", { class: "bw-err", role: "alert", hidden: true });
    watch.onclick = async () => {
      watch.disabled = true; say("", err);
      const stop = buttonBusy(watch, "Adding…");
      try { await watched(await api("/api/boards/watch", { entry: hit.entry, name: company }), hit.what); }
      catch (e) { stop(); watch.disabled = false; watch.replaceChildren("Watch this board"); say(e.message, err); }
    };
    const no = h("button", { class: "btn ghost", onclick: drop }, "Not this one");
    return h("div", { class: "bw-box" },
      h("div", {}, h("b", {}, `${hit.what}, ${hit.open_roles} open role${hit.open_roles === "1" ? "" : "s"}`), " · ",
        link(hit.careers, "see its careers page")),
      hit.sample_titles.length
        ? [h("div", { class: "bw-note" }, "A few of its jobs, to check it's the right company:"),
          h("ul", { class: "bw-titles" }, hit.sample_titles.map(t => h("li", {}, t)))]
        : h("div", { class: "bw-note" }, "It lists no open roles right now, so there's nothing to check it by."),
      h("div", { class: "bw-row" }, watch, no),
      h("div", { class: "bw-note" }, "Watching adds it to your watchlist file. Comments and layout in the file are kept, and the old file is saved next to it with .bak added."),
      err);
  };
  const showHits = hits => {
    const left = [...hits];
    const draw = () => left.length ? fill(root, left.map(hit => hitBox(hit, () => { left.splice(left.indexOf(hit), 1); draw(); })))
      : askLink("Okay. Paste a different link, and I'll look again.");
    draw();
  };
  const askLink = (intro, auto = false, given = "") => {
    const id = "bw-" + Math.random().toString(36).slice(2, 8);
    const input = h("input", { type: "url", id, placeholder: "https://…" });
    input.value = given;
    const go = h("button", { class: "btn primary" }, "Find board");
    const err = h("div", { class: "bw-err", role: "alert", hidden: true });
    const lookup = async () => {
      const url = input.value.trim();
      if (!url) { say("Paste a link first.", err); input.focus(); return; }
      go.disabled = true; say("", err);
      const stop = buttonBusy(go, "Looking…");
      try {
        const hits = await api("/api/find", { company: url }, undefined, undefined, lookupTimeout);
        if (hits.length) return showHits(hits);
        say(`I couldn't find a job board at that link. Try the link to ${company}'s careers page, or to one of its job postings. Some companies use a system jobwatch can't read yet.`, err);
      } catch (e) { say(`I couldn't read that link: ${e.message}`, err); }
      stop();
      go.disabled = false; go.replaceChildren("Find board");
    };
    go.onclick = lookup;
    input.addEventListener("keydown", e => { if (e.key === "Enter") lookup(); });
    fill(root, h("div", { class: "bw-box" },
      h("div", {}, intro),
      h("div", {}, h("label", { for: id }, `Link to ${company}'s careers page or to one of its jobs`),
        h("div", { class: "bw-row" }, input, go,
          h("button", { class: "btn ghost", onclick: () => { home(); onClose?.(); } }, "Cancel"))),
      err,
      h("div", { class: "bw-why" }, "Why: a board's address can be guessed from the company's name for some systems (Greenhouse, Lever, Ashby and a few more). " +
        "Others (Workday, Oracle, Jibe, Avature, and careers sites a company runs itself) put a code in the address that the name doesn't give, " +
        "but a link to any of their pages does.")));
    if (auto) lookup(); else input.focus();
  };
  button.onclick = async () => {
    say("");
    if (jobLink && !entry) return askLink(`Looking at the link you gave for ${company}'s job…`, true, jobLink);
    button.disabled = true;
    stopButton = buttonBusy(button, entry ? "Adding…" : "Looking…");
    try {
      if (entry) await watched(await api("/api/boards/watch", { entry, name: company }));
      else {
        const r = await api("/api/suggestions/add", { company }, undefined, undefined, lookupTimeout);
        await watched({ ...r, entry: r.added, added: !r.already });
      }
    } catch (e) {
      home();
      if (e.code === "board_not_found_by_name") askLink(e.message);
      else if (e.code === "timeout") askLink(`Looking for ${company}'s board by its name took over ${timeoutWords(lookupTimeout)}, so I stopped waiting. Paste a link to its careers page or to one of its jobs instead.`);
      else say(e.message);
    }
  };
  fill(root, button, problem);
  return root;
}

// After a job was added by hand: "Watch {company} for new roles?" (o: the board_offer the server sent, see
// suggest.watch_offer). One button finds the board from the job's link, or by the company's name, and watches it; No
// thanks remembers the answer, so the company isn't offered again. done(): close the offer.
function watchOffer(o, done) {
  const no = h("button", { class: "btn ghost" }, "No thanks");
  no.onclick = async () => {
    no.disabled = true;
    try { await api("/api/boards/decline", { company: o.company }); } catch { /* asked again next time: no harm */ }
    done();
  };
  return [h("p", {}, h("b", {}, `Watch ${o.company} for new roles?`), " ",
      h("span", { class: "small muted" }, "jobwatch would check its job board with yours, so its next openings, and a repost of this one, come in on their own.")),
    boardWatch(o.company, { label: "Watch for new roles", link: o.link, entry: o.entry || "" }),
    h("div", { class: "row actions" }, no, h("button", { class: "btn primary", onclick: () => done() }, "Done"))];
}

// Looking up a company's board by name or job link (/api/find), with an Add button on each board found. has(hit):
// already added; add(hit, typed): add it (may be async; if it throws, the error shows in place of the button).
// keep(name), when given: on a miss, the company can be kept anyway, its jobs added by link or pasted text while jobwatch
// keeps looking for its board (config.keep_looking). {input, button, out} for the caller to lay out.
function companyFinder(has, add, keep = null) {
  const input = h("input", { type: "text", placeholder: "Company name, or paste a link to its careers page or a job" });
  const out = h("div", {});
  const button = h("button", { class: "btn" }, "Find");
  // a miss: what couldn't be read, in words, and the offer to keep the company as link-only
  const missed = said => {
    if (!keep) return [h("div", { class: "muted small" }, said)];
    const typed = input.value.trim();
    let guess = typed;
    try { if (/^https?:\/\//.test(typed)) guess = new URL(typed).hostname.replace(/^(www|careers|jobs)\./, "").split(".")[0]; } catch { /* as typed */ }
    const name = h("input", { type: "text", "aria-label": "Company name", placeholder: "Company name" });
    name.value = /[:/]/.test(guess) ? "" : guess.replace(/^./, c => c.toUpperCase());
    const go = h("button", { class: "btn" }, "Keep it, link only");
    const err = h("div", { class: "error small", role: "alert", hidden: true });
    go.onclick = async () => {
      if (!name.value.trim()) { name.focus(); return; }
      go.disabled = true; err.hidden = true;
      try {
        await keep(name.value.trim());
        out.replaceChildren(h("div", { class: "muted small", role: "status" }, `Kept ${name.value.trim()}. Add its jobs with “Add a job” (a link or the pasted text), and jobwatch keeps looking for a board it can read.`));
      } catch (e) { go.disabled = false; err.textContent = e.message; err.hidden = false; }
    };
    return [h("div", { class: "muted small" }, said),
      h("div", { class: "row find" }, h("div", { style: "flex:1" }, name), go), err];
  };
  const find = async () => {
    button.disabled = true; out.replaceChildren(h("div", { class: "muted small" }, busyNote("Looking…")));
    try {
      const hits = await api("/api/find", { company: input.value }, undefined, undefined, lookupTimeout);
      out.replaceChildren(...(hits.length ? hits.map(hit => h("div", { class: "list-item" },
        h("div", { style: "flex:1" },
          h("div", {}, h("b", {}, hit.name || hit.board), ` · ${hit.open_roles} open jobs · `, link(hit.careers, "careers page")),
          h("div", { class: "muted small" }, "e.g. " + hit.sample_titles.slice(0, 3).join(" · "))),
        has(hit) ? h("span", { class: "muted small" }, "added")
          : h("button", { class: "btn primary", onclick: async e => {
              const b = e.target;
              b.disabled = true;
              // a pasted link or source:board isn't the company's name: the board's own name (or slug) shows instead
              const typed = input.value.trim();
              try { await add(hit, /[:/]/.test(typed) ? "" : typed); b.replaceWith(h("span", { class: "muted small" }, "added")); }
              catch (err) { b.disabled = false; b.replaceWith(h("span", { class: "error small" }, err.message)); }
            } }, "Add")))
        : missed("No Greenhouse, Lever, Ashby, Workable, Workday, Eightfold, Rippling, SmartRecruiters, Avature, iCIMS, Jobvite, Taleo, Gem or Recruitee board found, nor one linked from their own careers page. Try a link to their " +
            "careers page or one of their job postings. Some companies use other systems that jobwatch can't read yet.")));
    } catch (e) {
      out.replaceChildren(...(e.code === "link_unreadable" ? missed(e.message) : [h("div", { class: "error small" }, e.message)]));
    }
    button.disabled = false;
  };
  button.onclick = find;
  input.addEventListener("keydown", e => { if (e.key === "Enter") find(); });
  return { input, button, out };
}

// -- goals: what you want next (goals), your pay target and the Comps weights. Settings' first card and the first
// steps of onboarding share these.

const GOAL_KINDS = [["tech", "A tech company"], ["consulting", "A consultancy"], ["enterprise", "A large enterprise"]];
const GOAL_ROLES = [["product", "Building the product"], ["customer", "Working with customers"], ["internal", "Building internal tools"]];
const GOAL_STAGES = [["startup", "A startup (seed to Series B)"], ["growth", "Growth stage (Series C and later)"], ["public", "A large or public company"]];
const CHOICES = ["1st", "2nd", "3rd", "4th"];

// The pay target as written ("180000" or "170000-190000"), and back: {target, target_max} for the watchlist.
function targetText(p) { return p.target_max ? `${p.target}-${p.target_max}` : String(p.target ?? ""); }
function targetValues(text) {
  const t = text.trim();
  return { target: t === "" ? null : /^\d+$/.test(t) ? Number(t) : t, target_max: null };
}

// "Tell me about yourself" and the questions after it. values() is `goals` as the watchlist keeps it (null when
// nothing is said); what the page doesn't edit is kept.
function goalsForm(s) {
  const g = s.goals || {};
  const about = h("textarea", { rows: 5, placeholder: "e.g. Staff engineer, ten years in security tooling. I want to build a product again, " +
    "and I'd rather join a company that sells software than one that uses it." });
  about.value = g.about || "";
  const kinds = chipRank(GOAL_KINDS, g.company_kinds || [], GOAL_ICONS), roles = chipRank(GOAL_ROLES, g.roles || [], GOAL_ICONS);
  const stages = chipRank(GOAL_STAGES, g.stages || [], GOAL_ICONS);
  let track = g.track || "either";
  const trackCtl = segmented([["ic", "Individual contributor"], ["manager", "Manager"], ["either", "Either"]], track, v => {
    track = v;
    trackCtl.dispatchEvent(new Event("change", { bubbles: true }));  // Settings marks it unsaved
  });
  const horizon = textInput(g.horizon, "e.g. take risks for the next 3-5 years");
  const back = checkLine(g.returning, "Yes, I'm coming back after a career break");
  return {
    // coming back after a break (goals.returning): return-to-work programs show whatever their title
    returning: field("Coming back after time away?", h("div", { class: "row rtw-row" }, back.el,
      h("button", { class: "btn small", type: "button", onclick: openReturnships }, icon("refresh", 14), "See return-to-work programs")),
      "Time off to raise a family, care for someone, study or get well? " +
      "Turn this on and return-to-work programs (returnships: paid roles for people coming back) show up with a " +
      "Returnship badge, even when their title isn't one of yours."),
    // the free-text box, and the questions after it (onboarding puts the resume between them)
    aboutField: field("Tell me about yourself", about, "Who you are and what you want next, in your own words. It stays on this computer; " +
      "it goes to a model only if you ask for title suggestions."),
    questions: [
      h("div", { class: "field" }, h("label", {}, "What kind of company do you want to work for?"),
        h("div", { class: "help" }, "Tap them best first. The Comps tab scores a job's career value from this."), kinds.el),
      h("div", { class: "field" }, h("label", {}, "What would you rather be doing?"),
        h("div", { class: "help" }, "What the job builds. Tap them best first."), roles.el),
      h("div", { class: "field" }, h("label", {}, "A startup or an established company?"),
        h("div", { class: "help" }, "Tap them best first. Comps counts it for a company whose stage it knows (from its Company health)."),
        stages.el),
      field("Which track?", trackCtl, "Individual contributor, people manager, or either."),
      field("How far ahead are you thinking?", horizon, "In your own words: how much risk you will take, and for how long.")],
    values: () => merged(g, { about: textOf(about), company_kinds: kinds.value(), roles: roles.value(), stages: stages.value(),
      track: track === "either" ? null : track, horizon: textOf(horizon), returning: back.box.checked || null }),
  };
}

// Return-to-work programs (/api/returnships, from data/returnships.yaml): real programs, each a card with who it is for,
// how long it runs, where, a link to the company's own page and the day that page was last read. A large dialog on the
// stack (Esc and the backdrop close it, focus goes back to the button).
function openReturnships() {
  const opener = document.activeElement;
  const shade = h("div", { class: "overlay rank-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog rtw-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Return-to-work programs", tabindex: "-1" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (opener?.isConnected && opener !== document.body) opener.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const body = h("div", { class: "rtw-body" }, h("div", { class: "muted small" }, busyNote("Loading…")));
  box.append(h("div", { class: "rk-head" }, h("span", { class: "rtw-mark" }, icon("refresh", 20)),
      h("div", { class: "rk-title" }, h("h2", {}, "Return-to-work programs"),
        h("div", { class: "small muted" }, "Paid programs for people coming back after a career break, often with a mentor and a " +
          "cohort. Each link opens the company's own page: dates and rules change, so check there before you apply.")),
      closeButton(close)),
    body);
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
  api("/api/returnships").then(r => fill(body, r.programs.length ? h("ul", { class: "rtw-grid" }, r.programs.map((p, i) =>
    h("li", { class: "rtw-card", style: `--i:${i}` },
      h("div", { class: "rtw-name" }, h("b", {}, p.program), h("span", { class: "muted" }, p.company)),
      p.who ? h("p", {}, p.who) : null,
      h("div", { class: "rtw-facts" }, p.length ? h("span", { class: "chip" }, icon("clock", 12), p.length) : null,
        p.where ? h("span", { class: "chip" }, icon("pin", 12), p.where) : null),
      h("div", { class: "rtw-foot" },
        h("a", { href: p.url, target: "_blank", rel: "noopener" }, "Open the program's page", icon("external", 12)),
        p.verified ? h("span", { class: "small muted", title: "The day jobwatch last read this page and it still described the program" },
          `Checked ${fmtDay(p.verified, todayIso())}`) : null))))
    : emptyState("No programs listed yet.")))
    .catch(e => fill(body, h("div", { class: "error" }, `Couldn't load the programs: ${e.message}`)));
}

// The four parts of the Comps suggestion as sliders, each showing its share of the whole. values() is
// comps.weights (null while they are all the defaults). How far along an application is has no slider: it never
// changes how jobs compare.
const COMP_PARTS = { career: ["Career value", "What the company and role are worth to you (from your goals)."],
  pay: ["Pay", "Against your target."], fit: ["Fit score", "How well your resume matches."],
  health: ["Company health", "Funding, layoffs, ratings."] };
function weightSliders(s) {
  const dflt = s.defaults.comps.weights, saved = (s.comps || {}).weights || {};
  const raw = Object.fromEntries(Object.keys(dflt).map(k => [k, saved[k] ?? dflt[k]]));
  const sum = Object.values(raw).reduce((a, b) => a + b, 0) || 1;
  const rows = Object.keys(dflt).map(k => {
    const input = h("input", { type: "range", min: 0, max: 100, step: 1, "aria-label": COMP_PARTS[k][0] });
    input.value = Math.round(raw[k] / sum * 100);
    return { k, input, out: h("output", {}) };
  });
  const show = () => {
    const total = rows.reduce((a, r) => a + Number(r.input.value), 0);
    for (const r of rows) r.out.textContent = total ? `${Math.round(Number(r.input.value) / total * 100)}%` : "0%";
  };
  for (const r of rows) r.input.addEventListener("input", show);
  show();
  return {
    el: h("div", { class: "fields" }, rows.map(r => field(COMP_PARTS[r.k][0], h("div", { class: "fitrange" }, r.input, r.out),
      COMP_PARTS[r.k][1]))),
    values: () => {
      const given = Object.fromEntries(rows.map(r => [r.k, Number(r.input.value)]));
      if (!Object.values(given).some(Boolean)) throw new Error("The Comps weights can't all be 0: the suggestion would weigh nothing.");
      const isDefault = !Object.keys(saved).length && rows.every(r => given[r.k] === Math.round(dflt[r.k] * 100));
      return isDefault ? null : given;
    },
  };
}

// Onboarding's plain-words way to set the Comps weights: what matters most in a company, best first. 1st 35, 2nd 25,
// 3rd 20, 4th 10; parts left out share what's left. "I don't mind" or nothing picked keeps the
// defaults (null). Settings' sliders fine-tune the same weights.
const MATTERS = [["pay", "Pay"], ["career", "What it adds to my career"], ["health", "A stable, healthy company"],
  ["fit", "A job that fits what I've done"]];
const MATTER_SHARE = [35, 25, 20, 10];
function mattersWeights(order) {
  if (!order.length || order[0] === "any") return null;
  const left = MATTERS.map(([k]) => k).filter(k => !order.includes(k));
  const spare = MATTER_SHARE.slice(order.length).reduce((a, b) => a + b, 0);
  return { ...Object.fromEntries(order.map((k, n) => [k, MATTER_SHARE[n]])),
    ...Object.fromEntries(left.map(k => [k, Math.round(spare / left.length)])) };
}
// The saved weights as that order (heaviest first), or [] while they are the defaults.
function mattersOrder(s) {
  const saved = (s.comps || {}).weights || {};
  if (!Object.keys(saved).length) return [];
  return MATTERS.map(([k]) => k).sort((a, b) => (saved[b] ?? 0) - (saved[a] ?? 0));
}

// The pay floor's field. With llm.order the floor does go out (with drafted answers), and its help says so.
function floorField(input) {
  const f = field("Lowest you'd accept (private)", input, "Private: kept in your watchlist file, never shown anywhere else " +
    "on the page and never sent to Claude.");
  getChatInfo().then(i => {
    if (!isOrder(i)) return;
    const help = "Kept in your watchlist file and on your prep sheets. With llm.order set, it goes to those models when " +
      "you ask for drafted answers.";
    f.querySelector(".qm").title = help;
    f.querySelector(".help").textContent = help;
  });
  return f;
}
// Settings' first card: goals, pay target and floor, and the Comps weights.
function goalsCard(s) {
  const p = s.pay || {}, form = goalsForm(s), weights = weightSliders(s);
  const target = textInput(targetText(p), "e.g. 180000, or 170000-190000"), floor = numInput(p.floor, "e.g. 150000", { step: 5000 });
  const el = setCard("goals", "Your goals", "what you want next: it shapes how Comps scores a job's career value",
    form.aboutField, form.returning, form.questions,
    h("div", { class: "fields" },
      field("Pay target (per year)", target, "What you'd like to be offered: a number, or a range like 170000-190000. Comps scores pay against it."),
      floorField(floor)),
    h("h3", { style: "margin-top:18px" }, "How Comps weighs a job", " ", h("span", { class: "hint" }, "each share of the whole")),
    weights.el);
  el.classList.add("full");
  el.goals = () => form.values();
  el.weights = () => merged(s.comps, { weights: weights.values() });
  el.payValues = () => ({ ...targetValues(target.value), floor: numberOf(floor) });
  return el;
}

// The display settings on the UI and Display cards change the page at once and are saved right away, apart from
// "Save settings" (display.today is saved with the rest of Settings: what's saved now is kept). msg says how it went.
// A pick counts at once, so a second one made while the first is still saving keeps it; the saves go one at a time.
function displaySetter(msg) {
  let waiting = 0;
  return (k, v) => {
    const before = (settings.display || {})[k];
    settings.display = { ...(settings.display || {}), [k]: v };
    applyDisplay(settings.display);
    waiting++;
    fill(msg, busyNote("Saving…")); msg.className = "small muted";
    return settingsSaves =settingsSaves.then(async () => {  // one watchlist save at a time
      try {
        await api("/api/settings", { display: { ...settings.display } });
        if (waiting === 1) { msg.textContent = "Saved."; msg.className = "small muted"; }
      } catch (e) {
        if (settings.display[k] === v) settings.display = { ...settings.display, [k]: before };  // not sent again
        msg.textContent = e.message; msg.className = "small error";
      }
      waiting--;
    }).catch(() => {});
  };
}

// Settings → UI: how the page looks and moves, each user's own pick. Style, theme and width, then the look (LOOK: Pip,
// gloss, animations, loading tips), all on by default. The computer's reduced-motion setting stills the page whatever
// Animations says. display.mascot is the one the Chrome extension reads too (/ext/ping's look).
function uiCard() {
  const d = { theme: "system", width: "standard", style: "vivid", list: "cards", ...(settings.display || {}) };
  const msg = h("span", { class: "small muted" }), set = displaySetter(msg);
  const onOff = (k, on = "On", off = "Off") => segmented([["on", on], ["off", off]], d[k] === false ? "off" : "on", v => set(k, v === "on"));
  const c = h("div", { class: "card full", id: "set-ui" }, setHead("ui", "Look and feel", null, msg),
    h("div", { class: "fields" },
      field("Style", segmented([["vivid", "Vivid"], ["calm", "Calm"], ["mono", "Mono"]], d.style, v => set("style", v)),
        "Vivid is full colour. Calm is soft and muted. Mono is a plain black-and-white page without Pip or pictures, " +
        "with shapes and marks where colour carried the meaning. Saved at once."),
      field("Theme", segmented([["system", "System"], ["light", "Light"], ["dark", "Dark"]], d.theme, v => set("theme", v)),
        "System follows your computer. Saved at once."),
      field("Page width", segmented([["standard", "Standard"], ["wide", "Wide"], ["full", "Full"]], d.width, v => set("width", v)),
        "Wider fits more on a big monitor."),
      field("Lists", segmented(LIST_VIEWS, d.list, v => {
        appView.view = ""; remember("apps.view", "");  // Applications follows again, until its own switch is used
        set("list", v);
      }), "Jobs as cards, or as a plain table you can sort, pick columns of and download as CSV. Today, the Queue and " +
        "Applications; each has the same switch over its list. Saved at once."),
      field("Mascot", onOff("mascot", "Show", "Hide"),
        "Pip, the little bird at the top right of each tab and on empty pages. Click it for a trick, or hide it for a quieter page."),
      field("Mascot sounds", soundsControl(),
        "Soft chirps and coos when you click Pip. Remembered in this browser. A hidden mascot makes no sound."),
      field("Gloss", onOff("gloss"), "The soft shine on buttons, chips, tiles and cards. Off: flat surfaces."),
      field("Animations", onOff("animations"), "Cards rising in, Pip's tricks, confetti and the shine sweeping a button. " +
        "Off: a still page. " + (stillQuery.matches ? "Your computer asks for reduced motion, so the page stays still either way."
          : "Your computer's reduce-motion setting stills it too.")),
      field("Loading tips", onOff("tips"), "The job-hunt tips that rotate while a tab loads. Off: the bar and seconds only.")));
  return c;
}

// Which roles a company's page lists and whether stories count: saved at once, like the UI card.
// Where the history and cache are kept is shown, not edited: a new path would start an empty history.
function displayCard(s) {
  const d = { company: "matches", ...(settings.display || {}) };
  const msg = h("span", { class: "small muted" }), set = displaySetter(msg);
  const path = (v, dflt) => h("code", { class: "path" }, v || dflt);
  const c = h("div", { class: "card full", id: "set-display" }, setHead("display", "Display and files", null, msg),
    h("div", { class: "fields" },
      field("Company page", segmented([["matches", "Your matches"], ["all", "Every role"]], d.company, v => set("company", v)),
        "Which open roles a company's page lists: the ones your filters pass (place, pay, title, text), or all of them."),
      storyFitField(d, set),
      field("History", path(s.state, s.defaults.state), "Jobs seen, applied to and scored (state: in the watchlist file)."),
      field("Cache", path(s.cache, s.defaults.cache), "Posting text kept for fit scores (cache: in the file).")));
  return c;
}

// display.story_fit: whether your stories' evidence (storyfit.py) counts toward the fit minimum and Today's Fit chip.
// Off (the default), it is shown only: chips on the gaps and the must-haves with your stories beside the resume's.
function storyFitField(d, set) {
  return field("Count your stories toward must-haves",
    segmented([["off", "Show only"], ["on", "Count them"]], d.story_fit ? "on" : "off", v => set("story_fit", v === "on")),
    "What `jobwatch scores --story-check --apply` found in your stories, checked on this computer only. Show only: the " +
    "gaps a story covers are marked and the fit stays the resume's. Count them: the fit with your stories shows beside " +
    "the score (\"68 · 74 with stories\") and is what the fit minimum and Today's Fit chip compare. The score itself never changes.");
}

// One prompt in a fold, closed until opened: its text to edit, "edited" while it isn't the default, "Reset to
// default", and the placeholders it must keep. p: {name, about, text, default, placeholders}. {fold, text, changed}.
function promptFold(p, editable = true) {
  const text = h("textarea", { spellcheck: "false", readonly: !editable, "aria-label": p.name,
    rows: Math.min(20, p.text.split("\n").length + 1) });
  text.value = p.text;
  const mark = h("span", { class: "chip hit" }, "edited");
  const reset = h("button", { class: "btn", onclick: () => { text.value = p.default; sync(); } }, "Reset to default");
  const changed = () => text.value.trim() !== p.default.trim();
  const sync = () => { mark.style.display = changed() ? "" : "none"; reset.disabled = !changed(); };
  text.addEventListener("input", sync);
  sync();
  const keep = p.placeholders.length ? h("span", { class: "hint" }, "Keep ",
    p.placeholders.map((x, i) => [i ? ", " : "", h("code", {}, `{${x}}`)]), ": the data goes there.") : h("span");
  const fold = h("details", { class: "prompt" },
    h("summary", {}, h("code", {}, p.name), mark, h("span", { class: "hint" }, p.about)),
    text, editable ? h("div", { class: "row" }, keep, reset) : null);
  return { text, changed, fold };
}

// The prompts fit scoring sends (shortlist-ai's), one fold each. Only the edited ones are saved (scoring.prompts),
// with the rest of Settings; "Reset to default" puts one back. Read-only, with a note, when the installed
// shortlist-ai can't take edited prompts; no card when fit scoring isn't installed. card.edited() gives what to save.
function fitPromptsCard(info) {
  if (!info || !info.installed) return null;
  const boxes = info.prompts.map(p => ({ p, ...promptFold(p, info.editable) }));
  const c = setCard("prompts", "Fit score prompt", "what the model is told when it scores a job",
    h("p", { class: "small muted lead" }, "An edited prompt changes fit scores from the next one on. The scores you have " +
      "were made with the prompts as they were: saving an edit sets them aside and Today's jobs are scored again " +
      "(putting the prompts back brings those scores back)."),
    info.note ? h("p", { class: "small error" }, info.note) : null,
    boxes.map(b => b.fold));
  c.classList.add("full");
  c.editable = info.editable;
  c.edited = () => Object.fromEntries(boxes.filter(b => b.changed()).map(b => [b.p.name, b.text.value]));
  return c;
}

// The chat (Ask jobwatch): where its model runs, which model, how long it goes on, and its instructions (chat.prompt,
// saved only when edited). card.values() gives the chat section to save.
function chatCard(s) {
  const c = s.chat || {}, d = s.defaults.chat;
  const backend = choice([["", "Same as fit scores"], ["claude", "Claude API (needs ANTHROPIC_API_KEY)"],
    ["local", "On this Mac (Apple Silicon)"]], c.backend);
  const claude = textInput(c.claude_model, d.claude_model);
  const tokens = numInput(c.max_tokens, d.max_tokens, { min: 1, max: 64000, step: 100 });
  const turns = numInput(c.max_turns, d.max_turns, { min: 1, max: 200 });
  const prompt = promptFold({ name: "chat prompt", about: "what the assistant is told before every question: its " +
    "rules, then today's date and the jobs, applications and resume it reads", ...s.chat_prompt });
  const el = setCard("chat", "Chat", [askName(), ", on every tab and beside each job"],
    h("div", { class: "fields" },
      field("Runs on", backend, "Claude gets your question, resume and the jobs; this Mac keeps them here."),
      field("Claude model", claude, "When it runs on Claude."),
      field("Longest reply", tokens, "In tokens, about ¾ of a word each."),
      field("Messages sent", turns, "The latest messages of a conversation sent with each question.")),
    prompt.fold);
  el.classList.add("full");
  el.values = () => merged(c, { backend: backend.value || null, claude_model: textOf(claude),
    max_tokens: numberOf(tokens), max_turns: numberOf(turns), prompt: prompt.changed() ? prompt.text.value : null });
  return el;
}

// Expected pay from Levels.fyi (pay): off unless turned on. card.values() gives the pay section.
function payCard(s) {
  const p = s.pay || {}, d = s.defaults.pay;
  const on = checkLine(p.levels, "Look up what a job's level pays on Levels.fyi");
  const years = numInput(p.years, "e.g. 10"), region = textInput(p.region, "e.g. new-york-city-area");
  const over = numInput(p.ask_over, d.ask_over, { max: 100, step: 1 });
  const round = numInput(p.round, d.round, { step: 1000 }), today = numInput(p.today, d.today);
  const el = setCard("pay", "Expected pay", "from Levels.fyi, on queued and opened jobs",
    on.el, h("div", { class: "help" }, "Off, nothing is asked of Levels.fyi. For personal use: check its terms."),
    h("div", { class: "fields" },
      field("Your years", years, "For a title with no seniority word: the level your years fit."),
      field("Region", region, "A Levels.fyi location, as in its links: remote jobs and ones near you."),
      field("Ask over the median", over, "Percent over the level's median base salary."),
      field("Round the ask up to", round, "In dollars; 0 doesn't round."),
      field("Looked up on Today", today, "How many of Today's jobs, most relevant first.")));
  el.values = () => merged(p, { levels: on.box.checked || null, years: numberOf(years), region: textOf(region),
    ask_over: numberOf(over), round: numberOf(round), today: numberOf(today) });
  el.classList.add("full");  // its short fields fit one row
  return el;
}

// Job-alert emails read from a mailbox (alerts.imap): off unless set. The password is never here: the name of an
// environment variable or a keychain item that holds it. card.values() gives alerts.
function alertsCard(s) {
  const m = (s.alerts || {}).imap || {}, d = s.defaults.alerts.imap;
  const host = textInput(m.host, "e.g. imap.gmail.com"), user = textInput(m.user, "e.g. you@example.com");
  const env = textInput(m.password_env, "e.g. JOBWATCH_IMAP_PASSWORD"), keychain = textInput(m.keychain, "e.g. jobwatch-imap");
  const port = numInput(m.port, d.port, { min: 1, max: 65535 }), folder = textInput(m.folder, d.folder);
  const days = numInput(m.days, d.days, { min: 1 });
  const senders = areaInput(m.senders, d.senders.join("\n"));
  senders.rows = d.senders.length;
  const markRead = checkLine(m.mark_read ?? d.mark_read, "Mark the alert emails read once jobwatch has read them");
  const el = setCard("alerts", "Job-alert emails", "LinkedIn, Built In, Indeed and others",
    h("p", { class: "small muted lead" }, "Save alert emails and run jobwatch alerts, or have it read them from your " +
      "mailbox (IMAP): nothing is moved or deleted, or marked read unless you tick that. Off until a server is set."),
    h("div", { class: "fields" },
      field("Server", host), field("User", user),
      field("Password variable", env, "An environment variable holding the password."),
      field("or keychain item", keychain, "A macOS keychain item holding it."),
      field("Port", port), field("Folder", folder), field("Days back", days, "Emails from the last few days."),
      field("Senders", senders, "Whose emails are job alerts: an address or a domain, one per line.", "span3"),
      h("div", { class: "span3" }, markRead.el)));
  el.values = () => {
    const imap = merged(m, { host: textOf(host), user: textOf(user), password_env: textOf(env), keychain: textOf(keychain),
      port: numberOf(port), folder: textOf(folder), days: numberOf(days), senders: unlines(senders.value),
      mark_read: markRead.box.checked || null });
    return imap ? { imap } : null;
  };
  el.classList.add("full");
  return el;
}

// Which sources jw-incoming polls (incoming): a switch for each, and the Gmail address. The app password is never
// here: it lives in the Keychain. card.values() gives incoming.
const INCOMING_LABELS = { texts: "Texts (Messages)", whatsapp: "WhatsApp", gmail: "Gmail",
  linkedin: "LinkedIn message emails (read from Gmail)" };
function incomingCard(s) {
  const cur = s.incoming || {}, d = s.defaults.incoming;
  const boxes = Object.keys(d.sources).map(n => [n, checkLine((cur.sources || {})[n] ?? d.sources[n], INCOMING_LABELS[n] || n)]);
  const account = textInput(cur.gmail_account, "e.g. you@example.com");
  const el = setCard("incoming", "Incoming messages", "which sources jw-incoming polls",
    h("p", { class: "small muted lead" }, "jw-incoming queues new texts, WhatsApp messages and Gmail for your agent to " +
      "act on. A source switched off isn't polled at all. LinkedIn messages arrive as Gmail, so they need Gmail's address."),
    h("div", { class: "fields" },
      ...boxes.map(([, b]) => h("div", { class: "span3" }, b.el)),
      field("Gmail address", account, "The mailbox jw-incoming reads (read only).", "span3"),
      h("p", { class: "small muted span3" }, "The Gmail app password lives in the Keychain: set it in a terminal with " +
        "`jw-incoming --set-password you@example.com`. It is never shown or typed here.")));
  el.values = () => {
    const off = boxes.some(([, b]) => !b.box.checked);
    // all on is the default, left out; otherwise every source is written, so the file says what is on
    const sources = off ? Object.fromEntries(boxes.map(([n, b]) => [n, b.box.checked])) : null;
    return merged({ ...cur, sources: undefined }, { sources, gmail_account: textOf(account) });
  };
  return el;
}

// -- applying: your details as application forms ask for them (applicant), for the browser extension to fill.
const APPLICANT_TEXT = [["first_name", "First name"], ["last_name", "Last name"], ["preferred_name", "Preferred name"],
  ["email", "Email"], ["phone", "Phone"], ["city", "City"], ["state", "State or region"], ["country", "Country"],
  ["postal_code", "Postal code"], ["linkedin", "LinkedIn"], ["github", "GitHub"], ["website", "Website"],
  ["notice_period", "Notice period"]];
const APPLICANT_YES_NO = [["work_authorized", "Allowed to work in your country"],
  ["needs_sponsorship", "Needs visa sponsorship"], ["relocate", "Willing to relocate"]];
const APPLICANT_EEO = [["gender", "Gender"], ["race", "Race"], ["hispanic", "Hispanic or Latino"],
  ["veteran", "Veteran status"], ["disability", "Disability"]];
function applicantCard(s) {
  const a = s.applicant || {}, pay = s.pay || {};
  const text = Object.fromEntries(APPLICANT_TEXT.map(([k]) => [k, textInput(a[k], "")]));
  const yesNo = Object.fromEntries(APPLICANT_YES_NO.map(([k]) => [k,
    choice([["", "Not set"], ["yes", "Yes"], ["no", "No"]], a[k] === true ? "yes" : a[k] === false ? "no" : a[k])]));
  const target = pay.target ? String(pay.target) + (pay.target_max ? `-${pay.target_max}` : "") : "";
  const salary = textInput(a.salary, target || "e.g. 180000");
  const eeo = Object.fromEntries(APPLICANT_EEO.map(([k]) => [k, textInput(a[k], "decline")]));
  const el = setCard("applicant", "Your details", "what application forms ask for, filled in by the browser extension",
    h("p", { class: "small muted lead" }, "Only what you enter is filled in; a field left blank is left for you. " +
      "Nothing here leaves this computer except into a form you're filling."),
    h("div", { class: "fields" },
      APPLICANT_TEXT.map(([k, label]) => field(label, text[k])),
      field("Salary", salary, target ? "Left blank, your pay target (Settings > People & pay)." : "What to answer when asked."),
      APPLICANT_YES_NO.map(([k, label]) => field(label, yesNo[k])),
      APPLICANT_EEO.map(([k, label]) => field(label, eeo[k],
        "Voluntary self-identification. Left blank: decline, the form's “I don't wish to answer”."))));
  el.values = () => merged(a, {
    ...Object.fromEntries(APPLICANT_TEXT.map(([k]) => [k, textOf(text[k])])), salary: textOf(salary),
    ...Object.fromEntries(APPLICANT_YES_NO.map(([k]) => [k, yesNo[k].value || null])),
    ...Object.fromEntries(APPLICANT_EEO.map(([k]) => [k, textOf(eeo[k])])) });
  el.classList.add("full");
  return el;
}
// -- fit scoring's cost, shown on the AI tab's cards (aiSetup, from /api/scoring/usage, see scorestats.py)
const USD = n => n > 0 && n < 0.01 ? "under $0.01" : "$" + Number(n || 0).toFixed(2);
// The Claude cost this month as {main, notes}: recorded dollars (tokens kept from the API replies) plus an
// estimate for scores made before tokens were recorded; "not recorded" when there's nothing to average from.
function claudeCostText(c) {
  const notes = [];
  const scores = (n, what = "score") => `${n} ${what}${n === 1 ? "" : "s"}`;
  if (c.recorded_jobs) notes.push(`${USD(c.recorded_usd)} recorded for ${scores(c.recorded_jobs)}`);
  if (c.estimated_jobs) notes.push(`${USD(c.estimated_usd)} estimated for ${scores(c.estimated_jobs, "earlier score")}, at ${USD(c.average_usd)} each`);
  if (c.not_recorded_jobs) notes.push(`${scores(c.not_recorded_jobs)} made before tokens were recorded: cost not recorded`);
  if (c.unpriced && c.unpriced.length) notes.push(`no price known for ${c.unpriced.join(", ")}`);
  const main = !c.recorded_jobs && !c.estimated_jobs && !c.not_recorded_jobs ? "$0.00"
    : !c.recorded_jobs && !c.estimated_jobs ? "not recorded"
    : USD(c.total_usd) + (c.estimated_jobs ? " (partly estimated)" : "");
  return { main, notes };
}

// The browser extension's token: pasted into the extension once, it lets the extension ask jobwatch for your
// details, past answers and resume, and record an application when you submit it.
function extensionCard() {
  const token = h("input", { type: "text", readonly: true, "aria-label": "Extension token", value: "Loading…" });
  const where = `http://127.0.0.1:${location.port || 80}`;
  const show = d => { token.value = d.token; };
  api("/api/extension").then(show, e => { token.value = e.message; });
  const copy = h("button", { class: "btn primary", onclick: async () => {
    try { await navigator.clipboard.writeText(token.value); toast("Copied the token"); } catch { token.select(); }
  } }, "Copy");
  const renew = h("button", { class: "btn", title: "The extension stops working until you paste the new one",
    onclick: async () => { try { show(await api("/api/extension/token", {})); toast("New token: paste it into the extension"); }
      catch (e) { toast(e.message); } } }, "New token");
  const el = setCard("extension", "Browser extension", "fill application forms from jobwatch",
    h("p", { class: "small muted lead" }, "The jobwatch extension for Chrome fills an application form from your details, " +
      "answers you gave on earlier forms and drafted answers to new questions, attaches the resume, and records the " +
      "application here when you submit it. You review everything first; it never submits for you."),
    h("div", { class: "fields" },
      field("Token", h("div", { class: "row" }, token, copy, renew),
        "Paste it into the extension's options, once.", "span3"),
      // the extension starts on 8765; a page on another port (opened from Claude beside another jobwatch) says so
      field("Server", textInput(where, ""), location.port === "8765" ? "The extension's options already have this address."
        : "Put this address in the extension's options too: it starts with port 8765.")));
  el.classList.add("full");
  return el;
}

// The limits of reading postings by itself in plain words, from the numbers in the fields (the same words in the guide).
function autoreadWords(perDay, low, high) {
  const mins = s => (s % 60 ? (s / 60).toFixed(1).replace(/\.0$/, "") : String(s / 60));
  return `One job at a time, a random ${mins(low)} to ${mins(high)} minutes apart. At most ${perDay} pages a day for each site, ` +
    "reads and re-checks together, and never more than 50 a day in all, whatever you set. It reads only jobs that pass your filters " +
    "and have no text, and re-checks for a closed posting (open applications and queued jobs first, then Today's best, each at most " +
    "once a day). Never while you are using LinkedIn or Indeed. It stops for the rest of the day at the first sign of trouble " +
    "(a sign-in or security page, an error, an account notice, two pages in a row with no posting).";
}
// The day's count on the Settings card, from the extension's status: "Reading postings: 7 of 50 today (5 reads, 2 re-checks)".
// '' when there is no extension (or its answer has no count yet), so the card shows nothing rather than a guess.
function autoReadCount(st) {
  if (!st || st.state === "disabled" || !st.cap) return "";
  const n = (k, one, many) => `${st[k]} ${st[k] === 1 ? one : many}`;
  return `Reading postings: ${st.done} of ${st.cap} today (${n("reads", "read", "reads")}, ${n("rechecks", "re-check", "re-checks")})`;
}
// Read postings automatically (autoread): off until you turn it on after reading the risk note. The extension does the
// reading (chrome-extension/auto-reader.js); the limits here can be tightened freely and loosened only up to the ceilings.
function autoreadCard(s) {
  const a = s.autoread || {}, d = s.defaults.autoread;
  const on = checkLine(a.enabled, "Read postings automatically");
  const perDay = numInput(a.per_day, d.per_day, { min: 1, max: 50 });
  const low = numInput(a.pause_min, d.pause_min, { min: 60, max: 3600 }), high = numInput(a.pause_max, d.pause_max, { min: 90, max: 7200 });
  const words = h("p", { class: "small muted", id: "autoread-words" });
  const redraw = () => { words.textContent = autoreadWords(Number(perDay.value) || d.per_day, Number(low.value) || d.pause_min, Number(high.value) || d.pause_max); };
  for (const i of [perDay, low, high]) i.addEventListener("input", redraw);
  redraw();
  // today's count, from the extension (asked every 15 seconds while the card is on screen)
  const count = h("p", { class: "small", id: "autoread-count", role: "status", hidden: true });
  const hear = st => { const t = autoReadCount(st); count.textContent = t; count.hidden = !t; };
  const ask = () => window.postMessage({ type: "jobwatch:auto-read", command: "status" }, location.origin);
  autoReadHearers.add(hear);
  const timer = setInterval(() => { if (!el.isConnected) { clearInterval(timer); autoReadHearers.delete(hear); } else ask(); }, 15000);
  if (document.documentElement.dataset.jobwatchBridge === "1") ask(); else setTimeout(() => document.documentElement.dataset.jobwatchBridge === "1" && ask(), 1500);
  const el = setCard("autoread", "Read postings automatically", "LinkedIn and Indeed jobs, read and re-checked slowly by the extension",
    h("p", { class: "small muted lead" }, "For a job that came from a LinkedIn or Indeed alert or list and has no text, the jobwatch " +
      "extension opens the job's page in a tab behind your others, copies the posting to jobwatch and closes the tab: what the Read " +
      "posting button does, without pressing it. Nothing but the posting's text goes to jobwatch, which keeps it on this computer."),
    h("p", { class: "small muted lead", id: "autoread-board-first" }, "jobwatch first looks for the job on the company's own board; " +
      "only the rest is read from LinkedIn/Indeed. A job found there gets the company's own posting (its text, and its link to " +
      "apply through), and the board's check notices when it closes."),
    h("p", { class: "small muted lead" }, "It also re-checks the LinkedIn and Indeed jobs you already have, for a posting taken down, " +
      "because jobwatch's own daily check can't read those pages: your open applications and queued jobs first, then the jobs on " +
      "Today you are most likely to act on, each at most once a day and never one already marked closed. A re-check only looks for the " +
      "closed notice: it never saves the posting again or changes its score. It shares the daily budget with reading, in one count."),
    h("p", { class: "autoread-risk" }, "LinkedIn may restrict accounts that look automated. These limits keep reading slow and small; " +
      "you can turn it off anytime."),
    on.el, count, words,
    h("div", { class: "fields" },
      field("Pages a day for each site", perDay, "25 unless you change it, reads and re-checks together. LinkedIn and Indeed count apart; both together never pass 50."),
      field("Shortest pause (seconds)", low, "Never under 60. Each pause is a random time between this and the longest."),
      field("Longest pause (seconds)", high, "At least 30 more than the shortest, so it is never a fixed interval.")),
    h("p", { class: "small muted" }, "It also needs the browser extension (0.13.4 or newer for re-checks) open in Chrome, and it can be paused or turned " +
      "off there, in the side panel and on Today."));
  el.values = () => merged(a, { enabled: on.box.checked || null, per_day: numberOf(perDay), pause_min: numberOf(low), pause_max: numberOf(high) });
  el.classList.add("full");
  return el;
}

