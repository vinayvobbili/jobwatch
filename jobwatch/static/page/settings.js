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
// A field's label with an icon before it, so a hand finds it without reading: field(withIcon("dollar", "Pay"), ...)
function withIcon(name, text) { return [icon(name, 14), text]; }
// A small heading inside a card's fields, over the ones that belong together; it takes the whole row.
function setGroupHead(name, text) { return h("h4", { class: "set-group wide" }, icon(name, 14), text); }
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
  prepare: ["file", 60, "Which model writes and checks Prepare's documents"],
  goals: ["sparkle", 0, "What you want next"], companies: ["cloud", -30, "The job boards jobwatch checks"],
  filters: ["check", 25, "A job must pass these to show"], keywords: ["pencil", 50, "Words that rank a job higher"],
  today: ["calendar", -50, "How much Today shows and your pace"], resume: ["file", 15, "Your resume and fit scores"],
  people: ["users", 40, "Who you know at companies"], usage: ["dollar", 35, "Which backend scores, and what it cost"],
  prompts: ["pencil", -20, "What the model is told"],
  providers: ["cloud", 75, "A free or paid API (OpenRouter, Groq, Google or any OpenAI-compatible one) for fit scores"],
  chat: ["send", 30, "The chat about your jobs"],pay: ["dollar", -60, "Expected pay"], alerts: ["inbox", 10, "Job-alert emails"],
  incoming: ["inbox", -100,"Texts, WhatsApp, Gmail and LinkedIn"],
  suggestions: ["plus", -10, "Companies worth watching"], skills: ["arrow", 55, "What to learn next"],
  display: ["refresh", -40, "Company pages, stories and files"], ui: ["sparkle", -90, "How the page looks and moves"],
  applicant: ["users", -130,"Your details for application forms"],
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
      "Returnship badge, even when their title isn't one of yours.", "to-side"),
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
      // to-side: Settings puts these short ones beside the chips, in the card's side panel (splitCard)
      field("Which track?", trackCtl, "Individual contributor, people manager, or either.", "to-side"),
      field("How far ahead are you thinking?", horizon, "In your own words: how much risk you will take, and for how long.", "to-side")],
    values: () => merged(g, { about: textOf(about), company_kinds: kinds.value(), roles: roles.value(), stages: stages.value(),
      track: track === "either" ? null : track, horizon: textOf(horizon), returning: back.box.checked || null }),
  };
}

