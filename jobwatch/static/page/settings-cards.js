"use strict";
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

