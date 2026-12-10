"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: the first run's questions.

// -- first run: "Tell me about yourself", then the jobs you want, where to look (found for you) and the optional rest.
// Each step saves as you go and can be skipped; the last one ends on Today. A watchlist with no companies opens
// here (renderWelcome); once finished or skipped, Today offers to find companies, or a way back to the step.

const ONBOARD_STEPS = ["About you", "Jobs you want", "Where to look", "The rest"];
const onboarding = { step: 0 };

// After the first run, with nothing watched yet: a look for companies going on shows here as it goes, and Today takes
// over once one is watched; else a button starts one.
function renderWelcome() {
  if (remembered("onboarded", "")) {
    const toToday = async () => {
      try { settings = await api("/api/settings"); } catch { return; }
      if (settings.companies.length && tab === "today" && main.querySelector(".welcome.empty-watch")) render();
    };
    const live = discoverLive({ start: false, on: { found: toToday, done: () => { find.disabled = false; toToday(); } } });
    const find = h("button", { class: "btn primary", onclick: () => { live.again(); find.disabled = true; } }, icon("search", 14), "Find companies for me");
    const card = welcomeCard({ empty: true },
      h("h2", {}, "Nothing to watch yet"),
      h("p", {}, "jobwatch reads the job boards of the companies it watches. Let it find companies hiring for your " +
        "titles and places, or name your own."),
      h("div", { class: "row" }, find,
        h("button", { class: "btn", onclick: () => { onboarding.step = 2; renderOnboarding(); } }, "Add companies", icon("arrow", 14)),
        h("button", { class: "btn", onclick: () => go("settings") }, "Open Settings")), live);
    card.classList.add("empty-watch");
    return put(card);
  }
  renderOnboarding();
}

function renderOnboarding() {
  const steps = [onboardAbout, onboardJobs, onboardWhere, onboardRest], n = onboarding.step, last = steps.length - 1;
  const move = to => {
    onboarding.justDone = to > n ? n : null;  // its tick pops on the track
    onboarding.step = Math.max(0, Math.min(last, to)); renderOnboarding(); scrollTo({ top: 0 });
  };
  obCardCount = 0;
  const finish = async () => {
    remember("onboarded", "1");
    try { settings = await api("/api/settings"); } catch { /* the tabs read it again */ }
    go("today");
  };
  const ctx = { step: n, last: n === last, back: () => move(n - 1), next: () => n === last ? finish() : move(n + 1) };
  const form = classed(steps[n](ctx), "ob-form");
  // the foot sticks once a question is being answered; not on a press of its own buttons, which it would move from
  // under the pointer between press and release (the click lost)
  const working = e => {
    if (e.target.closest(".actions")) return;
    form.classList.add("working");
    form.removeEventListener("focusin", working);
  };
  form.addEventListener("focusin", working);
  const start = () => {
    form.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
    form.querySelector("textarea, input, select")?.focus({ preventScroll: true });
  };
  const welcome = welcomeCard({ step: n },
    h("h2", {}, n === 0 ? "Welcome to jobwatch" : ONBOARD_STEPS[n]),
    h("p", {}, n === 0 ? "jobwatch finds companies hiring for the jobs you want, checks their careers pages and shows you the new jobs that match " +
      "what you're looking for. It runs on your computer, and it never applies for you. A few questions first; " +
      "every one can wait." : `Step ${n + 1} of ${steps.length}. Everything is saved as you go, and you can change it later in Settings.`),
    n ? null : h("div", { class: "row ob-go" },
      h("button", { class: "btn primary", type: "button", onclick: start }, "Let's start", icon("arrow", 15)),
      h("span", {}, `${steps.length} short steps. Skip any of them.`)));
  if (!n) { welcome.classList.add("has-sky"); welcome.append(drawn(WELCOME_SKY)); }
  put(h("div", { class: "onboard" }, welcome, n ? null : howItWorks(), onboardTrack(n), form));
}

// Where you are in the first run's steps: done ones ticked, this one lit. It shows the way and moves nothing (Back and
// Skip under the step do that, knowing what's typed).
const ONBOARD_ICONS = ["users", "target", "search", "sparkle"];
function onboardTrack(n) {
  const just = onboarding.justDone;
  onboarding.justDone = null;
  return h("ol", { class: "ob-track", "aria-label": `Setup steps: step ${n + 1} of ${ONBOARD_STEPS.length}` }, ONBOARD_STEPS.map((name, i) =>
    h("li", { class: i < n ? "done" + (i === just ? " just" : "") : i === n ? "on" : null, "aria-current": i === n ? "step" : null },
      h("span", { class: "dot" }, icon(i < n ? "check" : ONBOARD_ICONS[i], 18)), h("span", {}, name))));
}

// -- the first run's questions, a bite each. Pip sits in the step's foot (beside Save, so always in sight) and answers
// each answer with a short line; dots there show how many are answered. Every card says it's optional, and nothing
// is held against a skip. Settings keeps its own fields (goalsForm); these store the same values.
const OB_MOODS = ["hopeful", "detective", "eager", "tinkering"];
const OB_HELLO = ["Answer what you like. Skip the rest.", "A title or two is plenty to start.",
  "I'm looking for you. Go on any time.", "Both optional. Later is fine too."];
const OB_NODS = ["Noted.", "Good to know.", "Got it, thanks.", "That helps."];
function obPal(step) {
  const base = OB_MOODS[step] || "hopeful";
  const spot = h("div", { class: "ob-pal-pip" }, pipButton(base, 52, PIP_HEAD_BOX));
  const line = h("span", { class: "ob-pal-line", role: "status" }, OB_HELLO[step] || "");
  const dots = h("span", { class: "ob-dots", "aria-hidden": "true" }), tally = h("span", { class: "ob-tally" });
  const done = [];
  let nods = 0, later = 0;
  const pose = m => spot.replaceChildren(pipButton(m, 52, PIP_HEAD_BOX));
  const pal = {
    el: h("div", { class: "ob-pal" }, spot, h("div", { class: "ob-pal-say" }, line, h("span", { class: "ob-pal-count" }, dots, tally))),
    track: fn => { done.push(fn); pal.refresh(); },
    say: (text, mood = "cheering") => {
      line.textContent = text;
      pose(mood);
      clearTimeout(later);
      later = setTimeout(() => { if (spot.isConnected) pose(base); }, 3600);
    },
    tally: text => { tally.textContent = text; },
    // dots and "N of M answered"; true when every card is
    refresh: () => {
      if (!done.length) return false;
      const got = done.map(f => !!f()), n = got.filter(Boolean).length;
      fill(dots, got.map(on => h("i", { class: on ? "on" : null })));
      tally.textContent = `${n} of ${got.length} answered`;
      return n === got.length;
    },
    // a card's answer came in (now) or went (not now)
    landed: (now, line) => {
      const all = pal.refresh();
      if (!now) return pal.say("No problem. It can stay blank.", base);
      pal.say(all ? "That's all of them. Thank you!" : line || OB_NODS[nods++ % OB_NODS.length]);
    },
  };
  return pal;
}

// One question on a card of its own: an icon in its accent (--ac), the question and why it's asked, then the answer.
// done() says whether it's answered: the card's "Optional" tag turns into a tick and Pip says `cheer` (a line, a
// function giving one, or nothing for a plain nod). Answers report in with a bubbling "change". done null: not a
// question to count (the where-to-look step counts what's watched instead). label: the tag's word, when the card
// isn't a question ("Automatic").
let obCardCount = 0;
function obCard(pal, { ic, ac, title, why, cheer, span, label = "Optional" }, body, done) {
  const tag = h("span", { class: "ob-q-tag" }, label), id = `ob-q-${obCardCount}`;
  const card = h("section", { class: "ob-q" + (span ? " span" : ""), style: `--ac:${ac}; --i:${obCardCount++ % 9}`, "aria-labelledby": id },
    h("div", { class: "ob-q-head" }, h("span", { class: "ob-q-ico" }, icon(ic, 20)),
      h("div", {}, h("h3", { id }, title), why ? h("p", {}, why) : null), tag), body);
  // its first box to type in is named by the question (the rest name themselves)
  card.querySelector("textarea:not([aria-label]), input:not([type=file]):not([aria-label])")?.setAttribute("aria-labelledby", id);
  if (!done) return card;
  let was = !!done();
  const show = () => { card.classList.toggle("answered", was); fill(tag, was ? [icon("check", 12), "Answered"] : "Optional"); };
  show();
  pal.track(done);
  card.addEventListener("change", () => {
    const now = !!done();
    if (now === was) return pal.refresh();  // a choice moved, or text changed: no new line
    was = now;
    show();
    pal.landed(now, typeof cheer === "function" ? cheer() : cheer);
  });
  return card;
}
const changed = el => el.dispatchEvent(new Event("change", { bubbles: true }));

// Preference by tapping: a tap puts a choice next in line, a second tap takes it out (the rest close up); "any" ("I
// don't mind") stands alone, clearing the others, and any choice clears it. Returns the new order.
function rankTap(order, key) {
  if (key === "any") return order[0] === "any" ? [] : ["any"];
  const rest = order.filter(k => k !== "any");
  return rest.includes(key) ? rest.filter(k => k !== key) : [...rest, key];
}
// Chips tapped in order of preference, each showing its place (1st, 2nd...), and "I don't mind" as a chip of its own.
// value() is the list as the watchlist keeps it:["any"] for no preference, [] for none said.
function chipRank(options, saved, icons = {}) {
  let order = saved.filter(k => k === "any" || options.some(([v]) => v === k));
  if (order.includes("any")) order = ["any"];
  const all = [...options, ["any", "I don't mind"]];
  const said = h("span", { class: "sr-only", "aria-live": "polite" });
  const el = h("div", { class: "ob-chips", role: "group" });
  const chips = all.map(([v, label]) => h("button", { type: "button", class: "ob-chip" + (v === "any" ? " any" : ""), "data-v": v,
    onclick: () => {
      order = rankTap(order, v);
      draw();
      const n = order.indexOf(v);
      said.textContent = n < 0 ? `${label}: taken out` : v === "any" ? "No preference" : `${label}: ${CHOICES[n]} choice`;
      changed(el);
    } },
    h("span", { class: "ob-chip-ico" }, icon(icons[v] || (v === "any" ? "badge" : "sparkle"), 15)), h("span", {}, label),
    h("b", { class: "ob-rank", "aria-hidden": "true" })));
  const draw = () => chips.forEach((c, i) => {
    const [v, label] = all[i], n = order.indexOf(v), ranked = n >= 0 && v !== "any";
    c.setAttribute("aria-pressed", String(n >= 0));
    c.lastChild.textContent = ranked ? CHOICES[n] : "";
    c.setAttribute("aria-label", ranked ? `${label}, ${CHOICES[n]} choice` : label);
  });
  draw();
  el.append(...chips, said);
  return { el, value: () => [...order] };
}
// One of a few, as chips. value() is the one picked; onpick(v) on a tap.
function chipPick(options, value, icons = {}, onpick = () => {}) {
  let picked = value;
  const el = h("div", { class: "ob-chips", role: "group" });
  const chips = options.map(([v, label]) => h("button", { type: "button", class: "ob-chip", "data-v": v,
    onclick: () => { picked = v; draw(); onpick(v); changed(el); } },
    h("span", { class: "ob-chip-ico" }, icon(icons[v] || "sparkle", 15)), h("span", {}, label)));
  const draw = () => chips.forEach((c, i) => c.setAttribute("aria-pressed", String(options[i][0] === picked)));
  draw();
  el.append(...chips);
  return { el, value: () => picked };
}

// The resume as a drop zone: drop a file on it, or click (or Enter) to choose one; pasting the text is the other way.
// Each is saved at once (as the upload in Settings), and the zone then says which file is used.
const OB_PAPER = `<svg class="ob-drop-art" viewBox="0 0 64 64" aria-hidden="true"><rect class="od-sheet" x="12" y="6" width="36" height="46" rx="6"/>
  <path class="od-line" d="M20 18 H40 M20 26 H36 M20 34 H38"/><circle class="od-badge" cx="46" cy="46" r="12"/>
  <path class="od-arrow" d="M46 52 V40 M41 45 L46 40 L51 45"/></svg>`;
function resumeDrop(current) {
  const input = h("input", { type: "file", accept: ".pdf,.docx,.txt,.md", class: "ob-file" });
  const state = h("span", { class: "ob-drop-state", role: "status" });
  const zone = h("label", { class: "ob-drop" }, input, drawn(OB_PAPER),
    h("b", {}, "Drop your resume here"), h("span", { class: "ob-drop-sub" }, "or click to choose a file: PDF, Word or text"), state);
  const using = name => {
    zone.classList.toggle("has", !!name);
    fill(state, name ? [icon("check", 13), `Using ${name}`] : "");
    state.classList.remove("error");
  };
  const send = async (file, name) => {
    fill(state, busyNote("Saving…")); state.classList.remove("error");
    try {
      const r = await api(`/api/upload?kind=resume&name=${encodeURIComponent(name)}`, undefined, file);
      settings.resume = r.resume; settings.exists = true;
      using(r.resume);
      changed(zone);
    } catch (e) { state.textContent = e.message; state.classList.add("error"); }
  };
  input.onchange = () => { if (input.files[0]) send(input.files[0], input.files[0].name); };
  zone.addEventListener("dragover", e => { e.preventDefault(); zone.classList.add("over"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("over"));
  zone.addEventListener("drop", e => {
    e.preventDefault(); zone.classList.remove("over");
    const file = e.dataTransfer.files[0];
    if (file) send(file, file.name);
  });
  using(current);
  const pasted = h("textarea", { rows: 4, placeholder: "Paste the text of your resume here", "aria-label": "Your resume's text" });
  const use = h("button", { class: "btn", type: "button", onclick: () => {
    if (pasted.value.trim()) send(new Blob([pasted.value], { type: "text/plain" }), "resume.txt");
  } }, "Use this text");
  return h("div", { class: "ob-resume" }, zone,
    h("details", { class: "ob-paste" }, h("summary", {}, icon("clip", 13), "Paste the text instead"), pasted, h("div", { class: "row" }, use)),
    // only where they can't be read: the Claude Desktop extension (opened from the chat, no terminal) reads them
    settings.reads_documents ? null
      : h("p", { class: "ob-note" }, `PDF and Word files need: ${settings.install_score || "pip install 'jobwatch[score]'"}. Text always works.`));
}

// The step's opening lines, over its cards
function obIntro(title, text) {
  return h("div", { class: "ob-intro" }, h("h3", {}, title), h("p", {}, text));
}
const obGroup = (label, ...cards) => [h("h4", { class: "ob-group" }, label), h("div", { class: "ob-grid" }, cards)];

// The first run's pictures, drawn here (original art). drawn() turns one into an element.
function drawn(svg) {
  const t = document.createElement("template");
  t.innerHTML = svg;
  return t.content.firstElementChild;
}
const HW_SPARK = (x, y, r) => `<path class="hw-spark" d="M${x} ${y - r} Q${x} ${y} ${x + r} ${y} Q${x} ${y} ${x} ${y + r} Q${x} ${y} ${x - r} ${y} Q${x} ${y} ${x} ${y - r}Z"/>`;
// job cards drifting about and a paper plane, beside the welcome's words (on its gradient, in both themes)
const WELCOME_SKY = `<svg class="welcome-sky" viewBox="0 0 260 180" aria-hidden="true">
  <path class="sk-trail" d="M18 150 C70 176 118 128 96 98 C80 74 120 44 190 38"/>
  <g class="sk-float"><g transform="rotate(-8 82 56)"><rect class="sk-card" x="20" y="30" width="124" height="52" rx="11"/>
    <circle class="sk-pink" cx="42" cy="56" r="11"/><path class="sk-line sk-title" d="M62 49 H122"/><path class="sk-line" d="M62 64 H104"/></g></g>
  <g class="sk-float"><g transform="rotate(7 176 122)"><rect class="sk-card" x="112" y="96" width="132" height="54" rx="11"/>
    <circle class="sk-gold" cx="135" cy="123" r="11"/><path class="sk-line sk-title" d="M155 116 H206"/><path class="sk-line" d="M155 131 H194"/>
    <circle class="sk-mint" cx="238" cy="99" r="14"/><path class="sk-tick" d="M231 99 L236 104 L245 94"/></g></g>
  <g class="sk-fly"><path class="sk-plane" d="M190 40 L246 8 L222 58 L213 44 Z"/><path class="sk-plane" d="M213 44 L246 8"/></g>
  <path class="sk-spark sk-gold" d="M172 66 Q172 76 182 76 Q172 76 172 86 Q172 76 162 76 Q172 76 172 66Z"/>
  <path class="sk-spark sk-mint" d="M44 108 Q44 115 51 115 Q44 115 44 122 Q44 115 37 115 Q44 115 44 108Z"/>
  <path class="sk-spark sk-pink" d="M154 10 Q154 16 160 16 Q154 16 154 22 Q154 16 148 16 Q154 16 154 10Z"/></svg>`;
// How it works, a panel each: Pip's pose, the panel's colour and icon, a title, a line and the scene behind Pip
const HOW_SCENES = [
  { mood: "detective", color: "var(--accent)", icon: "building", title: "Say what you want",
    text: "Your job titles and places. jobwatch finds companies hiring for them and reads their job boards for you.", art: `
    <g class="hw-cloud"><path class="hw-paper" d="M22 34 q3 -10 14 -8 q6 -11 18 -4 q13 -1 13 9 q0 8 -11 8 H30 q-9 0 -8 -5Z"/></g>
    <path class="hw-wall2" d="M24 119 V72 q0 -6 6 -6 h30 q6 0 6 6 V119Z"/><path class="hw-wall" d="M66 119 V46 q0 -6 6 -6 h44 q6 0 6 6 V119Z"/>
    <path class="hw-wall2" d="M122 119 V80 q0 -6 6 -6 h34 q6 0 6 6 V119Z"/>
    ${[[32, 76, 1], [48, 76], [32, 92], [48, 92, 1], [76, 50], [92, 50, 1], [106, 50], [76, 66, 1], [92, 66], [106, 66, 1], [76, 82], [92, 82],
      [106, 82, 1], [131, 84], [149, 84, 1], [131, 100, 1], [149, 100]].map(([x, y, lit]) =>
      `<rect class="${lit ? "hw-lit" : "hw-win"}" x="${x}" y="${y}" width="9" height="10" rx="2"/>`).join("")}
    <path class="hw-door" d="M86 119 V104 q0 -7 8 -7 t8 7 V119Z"/>
    <path class="hw-pole" d="M94 40 V16"/><path class="hw-flag" d="M95 17 q9 -4 16 0 t15 0 v11 q-8 4 -15 0 t-16 0Z"/>
    <path class="hw-ping" d="M196 54 q-13 15 0 32"/><path class="hw-ping" d="M184 44 q-24 26 0 54"/>` },
  { mood: "ready", color: "var(--good)", icon: "sparkle", title: "See what matches",
    text: "New roles that fit your titles, places and pay turn up on Today, best first.", art: `
    <path class="hw-trail" d="M40 6 V22 M112 4 V16 M160 12 V40"/>
    <g class="hw-float"><g transform="rotate(-9 78 40)"><rect class="hw-paper" x="30" y="24" width="96" height="34" rx="8"/>
      <circle class="hw-dot" cx="46" cy="41" r="8"/><path class="hw-line" d="M62 36 H110"/><path class="hw-line" d="M62 47 H94"/></g></g>
    <g class="hw-float late"><g transform="rotate(7 116 74)"><rect class="hw-paper" x="70" y="58" width="100" height="34" rx="8"/>
      <circle class="hw-dot2" cx="86" cy="75" r="8"/><path class="hw-line" d="M102 70 H152"/><path class="hw-line" d="M102 81 H134"/></g></g>
    <g class="hw-float later"><rect class="hw-paper" x="24" y="85" width="118" height="30" rx="8"/><path class="hw-line hw-strong" d="M36 95 H96"/>
      <path class="hw-line" d="M36 106 H78"/><circle class="hw-ok" cx="124" cy="100" r="10"/><path class="hw-tick" d="M119 100 L123 104 L130 96"/></g>
    ${HW_SPARK(184, 28, 8)}${HW_SPARK(20, 68, 6)}${HW_SPARK(150, 46, 5)}` },
  { mood: "cheering", color: "var(--warn)", icon: "badge", title: "You press Submit",
    text: "Queue the good ones and apply on each company's site. jobwatch never applies for you.", art: `
    <rect class="hw-ring" x="30" y="56" width="132" height="40" rx="20"/>
    <rect class="hw-btn" x="30" y="56" width="132" height="40" rx="20"/><rect class="hw-gloss" x="40" y="60" width="112" height="12" rx="6"/>
    <text class="hw-label" x="88" y="82">Submit</text>
    <g class="hw-tap"><path class="hw-cursor" d="M132 80 V111 L140 104 L146 117 L155 113 L149 101 L160 100Z"/></g>
    <g class="hw-pop"><circle class="hw-ok" cx="156" cy="30" r="14"/><path class="hw-tick" d="M149 30 L154 35 L163 25"/></g>
    ${HW_SPARK(38, 30, 8)}${HW_SPARK(98, 22, 5)}${HW_SPARK(16, 88, 5)}` },
];
function howItWorks() {
  return h("ol", { class: "how", "aria-label": "How jobwatch works" }, HOW_SCENES.map((s, i) =>
    h("li", { class: "how-card", style: `--ac:${s.color}; --i:${i}` },
      h("div", { class: "how-scene" }, h("div", { class: "how-stage" },
        drawn(`<svg class="how-art" viewBox="0 0 300 130" aria-hidden="true"><circle class="hw-blob" cx="100" cy="66" r="60"/>
          <circle class="hw-blob" cx="238" cy="74" r="48"/>${s.art}<path class="hw-ground" d="M14 120 H286"/></svg>`),
        h("div", { class: "how-pip" }, pipButton(s.mood, 102)))),
      h("div", { class: "how-text" }, h("span", { class: "how-n" }, icon(s.icon, 18)), h("h3", {}, `${i + 1}. ${s.title}`), h("p", {}, s.text)))));
}

// The step's foot: Pip and the answered dots, then Back, Skip for now and Save and continue. save() writes what the step
// asked; a failure shows beside the buttons and stays on the step. The next step says the rest (the track's tick pops,
// Pip's line moves on; the last step a little confetti), and a skip is never remarked on.
function onboardActions(ctx, save, pal) {
  const msg = h("span", { class: "small muted", role: "status" });
  const next = h("button", { class: "btn primary" }, ctx.last ? "Save and go to Today" : "Save and continue", icon("arrow", 14));
  next.onclick = async () => {
    next.disabled = true; fill(msg, busyNote("Saving…")); msg.className = "small muted";
    try {
      await save(); settings = await api("/api/settings");
      if (ctx.last) confetti(next, { count: 50, power: .7 });
      ctx.next();
    } catch (e) { msg.textContent = e.message; msg.className = "small error"; next.disabled = false; }
  };
  return h("div", { class: "row actions ob-foot" }, pal ? pal.el : h("span", { class: "ob-foot-gap" }), msg,
    ctx.step ? h("button", { class: "btn", onclick: ctx.back }, "Back") : null,
    h("button", { class: "btn", onclick: ctx.next }, ctx.last ? "Later" : "Skip for now"), next);
}

const GOAL_ICONS = { tech: "zap", consulting: "chat", enterprise: "briefcase", product: "layers", customer: "users",
  internal: "sliders", startup: "sparkle", growth: "trendup", public: "building" };
const TRACKS = [["ic", "Individual contributor"], ["manager", "Manager"], ["either", "Either"]];
const TRACK_ICONS = { ic: "pencil", manager: "users", either: "layers" };
const MATTER_ICONS = { pay: "dollar", career: "award", health: "pulse", fit: "target" };

// Step 1: Tell me about yourself: in your own words, your resume, and what you want next.
// It stores `goals` and the Comps weights as goalsForm and mattersField do.
function onboardAbout(ctx) {
  const s = settings, g = s.goals || {}, pal = obPal(0);
  const about = h("textarea", { rows: 4, placeholder: "e.g. Eight years in clinic operations. I'd like steadier hours " +
    "and a team that looks out for each other." });
  about.value = g.about || "";
  let back = !!g.returning;
  const backBtn = h("button", { type: "button", class: "ob-chip", "aria-pressed": String(back), onclick: () => {
    back = !back; backBtn.setAttribute("aria-pressed", String(back)); changed(backBtn);
  } }, h("span", { class: "ob-chip-ico" }, icon("refresh", 15)), h("span", {}, "Yes, I'm coming back after a break"));
  const kinds = chipRank(GOAL_KINDS, g.company_kinds || [], GOAL_ICONS), roles = chipRank(GOAL_ROLES, g.roles || [], GOAL_ICONS);
  const stages = chipRank(GOAL_STAGES, g.stages || [], GOAL_ICONS), matters = chipRank(MATTERS, mattersOrder(s), MATTER_ICONS);
  let track = g.track || "either", trackSaid = !!g.track;
  const trackCtl = chipPick(TRACKS, track, TRACK_ICONS, v => { track = v; trackSaid = true; });
  const horizon = textInput(g.horizon, "e.g. open to a risk for the next few years");
  const said = list => () => list.value().length > 0;
  const values = () => merged(g, { about: textOf(about), company_kinds: kinds.value(), roles: roles.value(), stages: stages.value(),
    track: track === "either" ? null : track, horizon: textOf(horizon), returning: back || null });
  return h("div", { class: "card" },
    obIntro("A little about you", "Small questions, one at a time. Every card is optional, and you can change any answer later in Settings."),
    obGroup("You",
      obCard(pal, { ic: "pencil", ac: "var(--accent)", span: true, title: "In your own words",
        why: "Who you are and what you'd like next. A line or two is plenty. It stays on this computer; it goes to a " +
          "model only if you ask for title suggestions.", cheer: "Thank you. That helps me look." }, about, () => !!about.value.trim()),
      obCard(pal, { ic: "file", ac: "var(--accent-2)", title: "Your resume",
        why: "Fit scores and title ideas read it. It stays on this computer.", cheer: "Got it. It stays right here." },
        resumeDrop(s.resume), () => !!settings.resume),
      obCard(pal, { ic: "refresh", ac: "var(--good)", title: "Coming back after time away?",
        why: "Raising a family, caring for someone, studying or getting well: time away is part of a working life. " +
          "If that's you, paid return-to-work programs (returnships) get a badge, whatever their title.",
        cheer: "Welcome back. I'll flag returnships." },
        h("div", { class: "ob-chips" }, backBtn,
          h("button", { class: "btn ghost small", type: "button", onclick: openReturnships }, icon("external", 13), "See return-to-work programs")),
        () => back)),
    obGroup("What you'd like next",
      obCard(pal, { ic: "building", ac: "var(--tip-sky)", title: "What kind of company?",
        why: "Tap in order of preference; tap again to take one out." }, kinds.el, said(kinds)),
      obCard(pal, { ic: "bulb", ac: "var(--tip-violet)", title: "What would you rather be doing?",
        why: "What the job builds, in order of preference." }, roles.el, said(roles)),
      obCard(pal, { ic: "trendup", ac: "var(--tip-teal)", title: "A startup or an established company?",
        why: "In order. Comps uses it where it knows a company's stage." }, stages.el, said(stages)),
      obCard(pal, { ic: "users", ac: "var(--tip-orange)", title: "Which track?",
        why: "Hands-on work, leading people, or open to both." }, trackCtl.el, () => trackSaid),
      obCard(pal, { ic: "clock", ac: "var(--tip-indigo)", title: "How far ahead are you thinking?",
        why: "In your own words: how much risk feels right, and for how long.", cheer: "Thanks. No wrong answer there." },
        horizon, () => !!horizon.value.trim()),
      obCard(pal, { ic: "star", ac: "var(--tip-rose)", title: "What matters most in a company?",
        why: "In order. Comps weighs jobs by it; Settings can fine-tune it later.",
        cheer: "Helpful. I'll weigh jobs that way." }, matters.el, said(matters))),
    onboardActions(ctx, async () => {
      const weights = mattersWeights(matters.value());
      await api("/api/settings", { goals: values(), ...(weights ? { comps: merged(s.comps, { weights }) } : {}) });
    }, pal));
}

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

// Where the AI runs (fit scores; the chat and title suggestions too, except on agy): each choice with what it
// still needs on this computer (from /api/ai), a test call, and for Claude an API key kept in the macOS keychain.
// Below the tiles, the scoring chain: the steps tried in order, each a backend and its model (one backend can be in
// it twice, on two models: agy's Sonnet, then agy's Gemini). The first scores; the rest are tried when the one
// before can't. ← and → move a step (moving one to the front makes it the one that scores first), × takes it out,
// and "Add a step" puts one at the end. values() gives scoring's backend, model and fallback.
const AI_ORDER = ["claude", "agy", "local"];
// a quota pool (watch.POOLS) in words; a scoring.providers API goes by its own name
const POOL_NAMES = { claude_api: "Claude API", agy_claude_gpt: "Antigravity: Claude and GPT",
  agy_gemini: "Antigravity: Gemini", local: "On this Mac" };
// when a paused step or pool is tried again: "Tue, Dec 1, 9:50 PM", or "when resumed" (the credit's total cap)
const backAt = until => new Date(until).getUTCFullYear() >= 9999 ? "when resumed"
  : new Date(until).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
function aiSetup(s) {
  const scoring = s.scoring || {};
  // a step is {b, m}: m "" is the backend's default model; agy_model (agy as a bare fallback) becomes its step's model
  const steps = [{ b: scoring.backend || s.defaults.scoring.backend, m: scoring.model || "" },
    ...[].concat(scoring.fallback || []).map(e => {
      const [b, ...m] = e.split(":");
      return { b, m: m.join(":") || (b === "agy" ? scoring.agy_model || "" : "") };
    })];
  // A credit step (claude:MODEL until DAY, or monthly DAY: an API credit that ends or renews, see credit.py) scores
  // first while it lasts, wherever the watchlist lists it (in fallback, after scoring.backend), so it's shown first and
  // pinned there: the chain reads in the order a job meets it, as `jobwatch scorers` lists it. scoring.backend is the
  // first step that isn't one.
  const dated = st => / (until \d{4}-\d{2}-\d{2}|monthly \d{1,2})$/.test(st.m);
  const bare = m => m.split(/ (?:until|monthly) /)[0];  // a step's model without its credit's days
  const lasts = m => {
    const day = / monthly (\d{1,2})/.exec(m), end = / until (\S+)$/.exec(m);
    return [day ? `its credit renews on day ${day[1]} of each month` : null, end ? `until ${end[1]}` : null].filter(Boolean).join(", ");
  };
  steps.sort((x, y) => Number(dated(y)) - Number(dated(x)));
  const pinned = () => steps.filter(dated).length;
  const primary = () => steps.find(st => !dated(st)) || steps[0];
  // the first step's backend lives in a select that isn't shown, so Settings can read and watch it like any other input
  // an API from scoring.providers has no tile: it can be in the chain (set in the watchlist file), not added here
  const look = b => AI_LOOK[b] || { name: b };
  const backend = choice([...AI_ORDER, ...(AI_ORDER.includes(primary().b) ? [] : [primary().b])]
    .map(b => [b, look(b).name]), primary().b);
  const sync = () => {
    if (backend.value !== primary().b) { backend.value = primary().b; backend.dispatchEvent(new Event("change")); }
    else draw();
  };
  const same = (x, y) => x.b === y.b && (x.m || def(x.b)) === (y.m || def(y.b));
  // a tile picked: its backend's first step goes to the front (behind a dated one), or a new step on its default model
  const pick = b => {
    const at = steps.findIndex(st => st.b === b);
    if (at >= 0 && dated(steps[at])) { toast(`${look(b).name} scores first while its credit lasts`); return; }
    steps.splice(pinned(), 0, ...(at >= 0 ? steps.splice(at, 1) : [{ b, m: "" }]));
    sync();
  };
  const tiles = h("div", { class: "ai-tiles", role: "radiogroup", "aria-label": "Where fit scores run" });
  const chain = h("div", { class: "ai-chain" });
  const strip = h("div", { class: "use-strip", hidden: true, "aria-label": "Scoring status" });
  let info = null, usage = null;  // usage: /api/scoring/usage (scorestats.py), loaded by Settings only
  const listeners = [];  // called whenever the chain is drawn again (its first step may have changed)
  const ready = b => !info || !info[b] || info[b].ready;
  const def = b => (info && info[b] && info[b].default_model) || "";
  const models = b => (info && info[b] && info[b].models) || [];

  const modelMenu = st => {
    const known = models(st.b);
    const opts = [["", `default${def(st.b) ? ` (${shortModel(def(st.b))})` : ""}`],
      ...known.map(m => [m.id, m.name === m.id ? shortModel(m.id) : m.name])];
    if (st.m && !known.some(m => m.id === st.m)) opts.push([st.m, shortModel(st.m)]);
    const sel = h("select", { class: "step-model", "aria-label": `${look(st.b).name} model` },
      opts.map(([v, label]) => h("option", { value: v }, label)));
    sel.value = st.m;
    sel.onchange = () => {
      const was = st.m;
      st.m = sel.value;
      if (steps.filter(x => same(x, st)).length > 1) { st.m = was; sel.value = was; toast("That one's in the chain already"); }
      else drawChain();
    };
    return sel;
  };
  const drawChain = () => {
    const step = (st, i) => {
      const move = (to, label, glyph) => {
        const b = h("button", { type: "button", class: "step-btn", title: label, "aria-label": label }, glyph);
        b.disabled = dated(st) || to < pinned() || to >= steps.length;  // a dated step stays first
        b.onclick = () => { steps.splice(to, 0, steps.splice(i, 1)[0]); sync(); };
        return b;
      };
      const drop = h("button", { type: "button", class: "step-btn", title: "Take it out", "aria-label": "Take it out" },
        icon("x", 11));
      drop.disabled = steps.length === 1 || (!dated(st) && steps.filter(x => !dated(x)).length === 1);  // one is scoring.backend
      drop.onclick = () => { steps.splice(i, 1); sync(); };
      // paused (out of credit or quota): kept in its place, dimmed, skipped until the time it's tried again
      const p = info && info.paused && info.paused[`${st.b}:${bare(st.m)}`];
      const back = p && backAt(p.until);
      return h("div", { class: "link step" + (i ? "" : " main") + (p ? " paused" : ""),
        title: p ? `Skipped: ${p.reason} since ${new Date(p.since).toLocaleString()}; tried again ${back}`
          : dated(st) ? `Scores first while its credit lasts (${lasts(st.m)}); then the next one`
            : i ? "Tried when the one before can't score" : "Scores first" },
        h("span", { class: "n" }, String(i + 1)), look(st.b).name, modelMenu(st),
        !ready(st.b) ? h("span", { class: "unset" }, "· not set up") : null,
        p ? h("span", { class: "pause-tag" }, icon("clock", 11), `${p.reason} · back ${back}`) : null,
        h("span", { class: "step-tools" }, move(i - 1, "Try it earlier", "←"), move(i + 1, "Try it later", "→"), drop));
    };
    // what can be added: each backend on its default, and agy's other models
    const addable = [...AI_ORDER.map(b => ({ b, m: "" })), ...models("agy").map(m => ({ b: "agy", m: m.id }))]
      .filter(c => !steps.some(st => same(st, c)));
    const add = addable.length ? h("select", { class: "step-add", "aria-label": "Add a step" },
      h("option", { value: "" }, "+ Add a step…"),
      addable.map((c, k) => h("option", { value: String(k) },
        `${AI_LOOK[c.b].name}${c.m ? ` · ${shortModel(c.m)}` : def(c.b) ? ` · ${shortModel(def(c.b))}` : ""}`))) : null;
    if (add) add.onchange = () => { if (add.value !== "") { steps.push(addable[Number(add.value)]); drawChain(); } };
    // each quota pool as a flag: green while it can score, amber while paused, with when it's back
    const flags = ((info && info.pools) || []).map(p => h("span", {
      class: "pool-flag" + (p.available ? "" : " off"),
      title: p.available ? "Available" : `Paused: ${p.reason}; back ${backAt(p.until)}` },
      h("i", { class: "dot" }), POOL_NAMES[p.name] || AI_LOOK[p.name]?.name || p.name,
      p.available ? null : ` · back ${backAt(p.until)}`));
    fill(chain, h("div", { class: "title" }, "Scores with the first; if it can't, tries the next"),
      flags.length ? h("div", { class: "pool-flags" }, flags) : null,
      steps.map((st, i) => [i ? h("span", { class: "then" }, icon("arrow", 14)) : null, step(st, i)]),
      add,
      h("div", { class: "cap" }, "When one has no key, no credit or no quota left, the next one scores. ← → change the " +
        "order (the first one scores first); one backend can be in it twice on two models. Each score says which " +
        "model made it, and none is made again on its own (the ↻ on a score, or `jobwatch score --rescore`). The " +
        "chat and title suggestions use Claude or this Mac (Settings › Chat)."));
    drawStrip();  // the order line follows an edit to the chain
    listeners.forEach(f => f());
  };

  const keyForm = st => {
    const key = h("input", { type: "password", placeholder: "Paste your API key (sk-ant-…)", autocomplete: "off",
      "aria-label": "Anthropic API key" });
    const msg = h("span", { class: "small muted", role: "status" });
    const save = h("button", { class: "btn primary", type: "button" }, icon("lock", 13), "Save");
    save.onclick = async () => {
      save.disabled = true; msg.className = "small muted"; fill(msg, busyNote("Saving to your keychain…"));
      try {
        const r = await api("/api/ai/key", { key: key.value, keychain: st.keychain });
        key.value = ""; scoring.keychain = r.keychain;
        settings.scoring = { ...(settings.scoring || {}), keychain: r.keychain };
        await refresh();
      } catch (e) { msg.className = "small error"; msg.textContent = e.message; save.disabled = false; }
    };
    return h("div", { class: "ai-key" }, h("div", { class: "pair" }, key, save), msg,
      h("div", { class: "help" }, `Kept in your macOS keychain (${st.keychain}), never in the settings file.`));
  };
  const setupSteps = (b, st) => {
    const items = st.steps.map(p => h("li", {}, h("div", {}, p.text,
      p.link ? [" ", h("a", { href: p.link, target: "_blank", rel: "noopener" }, "Open ↗")] : null,
      p.command ? h("div", { class: "cmd" }, h("code", {}, p.command), copyButton(() => p.command)) : null)));
    if (b === "claude" && st.can_save_key && !st.key) items.push(h("li", {}, keyForm(st)));
    return items.length ? h("ol", { class: "ai-steps" }, items) : null;
  };
  const meters = b => h("div", { class: "meters" }, AI_METERS.map(([label, k]) => [h("span", {}, label),
    h("span", { class: "bars", title: `${AI_LOOK[b][k]} of 3` }, [1, 2, 3].map(i => h("i", { class: i <= AI_LOOK[b][k] ? "f" : "" })))]));

  // What a backend has scored and cost, on its card: counts, the cost line and its place in the chain (the chain
  // editor's order, so a dated step reads "main" as it runs). Claude's card also holds its cost since the month began.
  const roleOf = b => { const i = steps.findIndex(st => st.b === b); return i < 0 ? "not used" : i ? "fallback" : "main"; };
  const stepName = st => look(st.b).name + ((st.m || def(st.b)) ? ` · ${shortModel(bare(st.m || def(st.b)))}` : "");
  const useBlock = b => {
    const u = usage && usage.backends.find(x => x.backend === b);
    if (!u) return null;
    const role = roleOf(b), cost = b === "claude" ? claudeCostText(usage.claude) : null;
    const price = u.cost || (cost ? `${cost.main} this month` : "cost not tracked here");
    return h("div", { class: "use", "data-backend": b },
      h("div", { class: "use-head" }, "Scored by it", h("span", { class: "chip" + (role === "main" ? " on" : "") }, role)),
      h("div", { class: "use-counts" }, [["Today", u.today], ["Last 7 days", u.week], ["This month", u.month]]
        .map(([label, n]) => h("div", {}, h("b", {}, String(n)), h("span", {}, label)))),
      h("div", { class: "use-price" }, price),
      cost ? h("div", { class: "use-notes" }, h("span", {}, `Since ${usage.claude.since}`), cost.notes.map(n => h("span", {}, n)),
        h("span", {}, "Batch runs are priced at half.")) : null);
  };
  // the slim strip above the cards: the order a job meets them, the daily cap and the background scorer
  const drawStrip = () => {
    strip.hidden = !usage;
    if (!usage) return;
    const sc = usage.scoring || {}, cap = usage.daily;
    const on = (yes, label) => h("span", { class: "chip" + (yes ? " on" : "") }, label + (yes ? ": on" : ": off"));
    fill(strip,
      h("div", { class: "use-order" }, h("span", { class: "lbl" }, "Scores in this order"),
        h("span", { class: "val" }, steps.map(stepName).join(" → "))),
      h("div", {}, h("span", { class: "lbl" }, cap ? `Daily cap with ${look(usage.backend.backend).name}` : "Scored today"),
        h("span", { class: "val" }, cap ? `${usage.used_today} of ${cap}` : `${usage.used_today} today, no daily cap`),
        cap ? h("div", { class: "use-bar" }, h("i", { style: `width:${Math.min(100, usage.used_today / cap * 100)}%` })) : null),
      h("div", {}, h("span", { class: "lbl" }, "Background scoring"),
        h("span", { class: "val" }, sc.error ? "stopped: " + sc.error : sc.running ? `${sc.left} to go` : "idle")),
      h("div", { class: "chips" }, on(usage.batch_api, "Batches API (half price)"), on(usage.auto, "Auto")),
      closedSavedNote(usage.closed_skipped));
  };
  // a scoring.providers backend has no tile to pick, but its counts and cost still show: a compact card
  const compact = u => {
    const chosen = steps[0].b === u.backend;
    return h("div", { class: "ai-tile compact" + (chosen ? " on" : ""), role: "group", "data-backend": u.backend,
      "aria-label": look(u.backend).name },
      chosen ? h("span", { class: "main-tag" }, "Scores first") : null,
      h("div", { class: "top" }, h("span", { class: "orb" }, icon("cloud", 18)),
        h("div", {}, h("div", { class: "name" }, look(u.backend).name), h("div", { class: "muted small" }, "Cloud provider"))),
      useBlock(u.backend));
  };

  const tile = b => {
    const st = info && info[b], chosen = steps[0].b === b;  // the step a job meets first, a dated one included
    const state = !st ? h("span", { class: "state wait" }, busyNote("Checking…"))
      : st.ready ? h("span", { class: "state ready" }, icon("check", 12), "Ready")
        : h("span", { class: "state setup" }, "Set up");
    const result = h("span", { class: "muted", role: "status" });
    const test = h("button", { class: "btn", type: "button" }, icon("sparkle", 13), "Test");
    test.disabled = !st || !st.ready;
    test.onclick = async () => {
      test.disabled = true; result.className = "muted";
      fill(result, busyNote(b === "local" ? "Loading the model (a minute or more the first time)…" : "Asking the model…"));
      try {
        const r = await api("/api/ai/test", { backend: b, model: bare((steps.find(st => st.b === b) || {}).m || "") });
        result.className = r.ok ? "done-ok" : "error";
        result.textContent = r.ok ? `Answered in ${r.seconds}s · ${r.model.split("/").pop()}` : r.error;
      } catch (e) { result.className = "error"; result.textContent = e.message; }
      test.disabled = false;
    };
    let key = null;
    if (st && b === "claude" && st.key) {
      const holder = h("div", {});
      const replace = h("button", { class: "btn ghost", type: "button" }, "Replace");
      replace.onclick = () => { fill(holder, keyForm(st)); replace.remove(); };
      key = h("div", {}, h("div", { class: "foot" }, icon("lock", 13), h("span", { class: "muted" },
        st.key === "keychain" ? `Key in your keychain (${st.keychain})`
          : st.key === "command" ? "Key from scoring.key_command" : "Key from ANTHROPIC_API_KEY"),
        st.can_save_key ? replace : null), holder);
    }
    const el = h("div", { class: "ai-tile" + (chosen ? " on" : ""), role: "radio", tabindex: "0",
      "aria-checked": String(chosen) },
      chosen ? h("span", { class: "main-tag" }, "Scores first") : null,
      h("div", { class: "top" }, h("span", { class: "orb" }, icon(AI_LOOK[b].icon, 20)),
        h("div", {}, h("div", { class: "name" }, AI_LOOK[b].name), h("div", { class: "muted small" }, AI_LOOK[b].tag)), state),
      meters(b),
      h("div", { class: "about" }, st ? st.about : ""),
      b === "local" && st ? localSuggest(st.recommend) : null,
      st ? setupSteps(b, st) : null,
      key,
      useBlock(b),
      h("div", { class: "foot" }, test, result));
    // a click on the tile picks it; one on its buttons, links or the key box doesn't
    el.onclick = e => { if (!e.target.closest("button, a, input, code, details")) pick(b); };
    el.onkeydown = e => { if ((e.key === "Enter" || e.key === " ") && e.target === el) { e.preventDefault(); pick(b); } };
    return el;
  };
  const draw = () => {
    fill(tiles, [...AI_ORDER.map(tile), ...(usage ? usage.backends.filter(u => !AI_ORDER.includes(u.backend)).map(compact) : [])]);
    drawChain();
  };
  // Settings only: what each backend scored and cost, drawn on its card (a failed fetch leaves the cards as they were)
  const showUsage = async () => {
    try { usage = await api("/api/scoring/usage"); } catch { return; }
    draw();
  };
  const refresh = async () => {
    try { info = await api("/api/ai"); }
    catch (e) { fill(tiles, h("p", { class: "small error" }, e.message)); return; }
    draw();
  };
  backend.addEventListener("change", () => {  // set elsewhere too (onboarding): the chain's front follows it
    if (primary().b !== backend.value) {
      const at = steps.findIndex(st => st.b === backend.value && !dated(st));
      steps.splice(pinned(), 0, ...(at >= 0 ? steps.splice(at, 1) : [{ b: backend.value, m: "" }]));
    }
    draw();
  });
  draw(); refresh();
  // for the Cloud providers card: put a step at the end of the chain, take a removed provider's steps out, and
  // look again at what's ready (a provider just got its key)
  const addStep = (b, m) => {
    if (steps.some(st => same(st, { b, m }))) { toast("That one's in the chain already"); return false; }
    steps.push({ b, m }); drawChain(); return true;
  };
  const drop = name => { for (let i = steps.length - 1; i > 0; i--) if (steps[i].b === name) steps.splice(i, 1); sync(); };
  return { el: h("div", {}, strip, tiles, chain), select: backend, addStep, drop, refresh, showUsage,
    first: () => steps[0].b, onChain: f => listeners.push(f),  // the backend a job meets first, a dated one included
    inChain: name => steps.some(st => st.b === name),
    values: () => {  // backend and model: the first step that isn't dated; a dated one goes first in fallback, as it runs
      const main = primary(), rest = steps.filter(st => st !== main);
      return { backend: main.b, model: main.m || null, agy_model: null,  // agy_model: in its step now
        keychain: scoring.keychain || null,  // a key saved here names its item
        fallback: [...rest.filter(dated), ...rest.filter(st => !dated(st))].map(st => st.m ? `${st.b}:${st.m}` : st.b) };
    } };
}
// Settings › Cloud providers: OpenAI-compatible APIs (scoring.providers) set up without touching the watchlist file.
// Each provider gets its key (saved to the macOS keychain, never shown again), a model (listed by the API, or typed),
// a one-call test and "Add to chain", which puts a name:model step in the chain editor above (Save keeps it).
// Adding and removing a provider write the watchlist at once; the key never comes back from the server.
function providersCard(s, aiS) {
  const list = h("div", { class: "prov-list" }), add = h("div", { class: "prov-add" });
  const scoring = s.scoring || (s.scoring = {});
  let info = { presets: [], providers: [], keychain: true };
  // the server's scoring section replaces the page's, in place: the Save at the bottom merges into this object
  const take = r => { for (const k of Object.keys(scoring)) delete scoring[k]; Object.assign(scoring, r.scoring); };

  const tile = (p, i) => {
    const m = h("input", { type: "text", placeholder: "model id, e.g. the one the provider lists", autocomplete: "off",
      spellcheck: "false", "aria-label": `${p.name} model` });
    m.value = (scoring.fallback || []).concat(scoring.backend === p.name ? [`${p.name}:${scoring.model || ""}`] : [])
      .map(e => e.split(":")).filter(([b]) => b === p.name).map(([, ...id]) => id.join(":"))[0] || "";
    // The list comes grouped by the server (providers.group_models): large to small, then the ones that can't score.
    const picker = h("select", { "aria-label": `${p.name} models` }), found = h("span", { class: "help" });
    const search = h("input", { type: "search", placeholder: "Filter by name…", autocomplete: "off", spellcheck: "false",
      "aria-label": `Filter ${p.name} models` });
    const freeBox = h("input", { type: "checkbox" }), skipBox = h("input", { type: "checkbox" });
    const freeLbl = h("label", {}, freeBox, " Free only"), skipLbl = h("label", {}, skipBox, " ");
    const pick = h("div", { class: "pick", hidden: true }, search, picker,
      h("div", { class: "row-btns" }, freeLbl, skipLbl),
      h("div", { class: "help" }, "Larger models usually score closer to Claude; anything under ~10B is unlikely to beat a local model."));
    let listed = null;
    const drawPicker = () => {
      const q = search.value.trim().toLowerCase();
      const groups = listed.groups.filter(g => g.id !== "skip" || skipBox.checked).map(g => ({ ...g,
        models: g.models.filter(x => !q || x.id.toLowerCase().includes(q)) })).filter(g => g.models.length);
      const n = groups.reduce((a, g) => a + g.models.length, 0);
      fill(picker, h("option", { value: "" }, `${n} model${n === 1 ? "" : "s"}: pick one…`),
        groups.map(g => h("optgroup", { label: `${g.label} (${g.models.length})` },
          g.models.map(x => h("option", { value: x.id }, x.detail ? `${x.id} · ${x.detail}` : x.id)))));
    };
    const skipped = () => (listed.groups.find(g => g.id === "skip") || { models: [] }).models.length;
    const loadList = async () => {
      listed = await api("/api/ai/providers/models", { name: p.name, free: freeBox.checked });
      freeLbl.hidden = !listed.free && !freeBox.checked;
      skipLbl.hidden = !skipped(); fill(skipLbl, skipBox, ` Show ${skipped()} not for fit scoring (embedding, safety, vision, code…)`);
      drawPicker(); pick.hidden = false;
    };
    picker.onchange = () => { if (picker.value) m.value = picker.value; };
    search.oninput = () => listed && drawPicker();
    skipBox.onchange = () => listed && drawPicker();
    freeBox.onchange = async () => {
      try { await loadList(); } catch (e) { found.className = "help error"; found.textContent = e.message; }
    };
    const load = h("button", { class: "btn", type: "button" }, icon("refresh", 13), "Load models");
    load.onclick = async () => {
      load.disabled = true; found.className = "help"; fill(found, busyNote("Asking the API…"));
      try { await loadList(); found.textContent = ""; }
      catch (e) { found.className = "help error"; found.textContent = e.message + " You can type the model's id instead."; }
      load.disabled = false;
    };
    const result = h("span", { role: "status" });
    const test = h("button", { class: "btn", type: "button" }, icon("sparkle", 13), "Test");
    test.onclick = async () => {
      if (!m.value.trim()) { result.className = "error"; result.textContent = "Pick or type a model first."; return; }
      test.disabled = true; result.className = "muted"; fill(result, busyNote("Asking the model…"));
      try {
        const r = await api("/api/ai/providers/test", { name: p.name, model: m.value.trim() });
        result.className = r.status === "ok" ? "done-ok" : "error";
        result.textContent = r.status === "ok" ? `OK, answered in ${r.seconds}s`
          : r.status === "auth" ? "Auth failed: the key was refused"
            : r.status === "rate" ? "Rate limited: the key works, but it's out of quota for now" : r.message;
      } catch (e) { result.className = "error"; result.textContent = e.message; }
      test.disabled = false;
    };
    const put = h("button", { class: "btn primary", type: "button" }, icon("plus", 13), "Add to chain");
    put.onclick = () => {
      if (!m.value.trim()) { toast("Pick or type a model first"); return; }
      if (aiS.addStep(p.name, m.value.trim())) toast(`Added ${p.name}:${m.value.trim()} to the chain. Press Save to keep it.`);
    };
    const drop = h("button", { class: "btn ghost", type: "button", title: "Take this provider out of the settings" },
      icon("x", 13), "Remove");
    drop.onclick = async () => {
      if (!confirm(`Remove ${p.name} and its steps in the chain? Its key stays in your keychain (${p.item}).`)) return;
      drop.disabled = true;
      try {
        take(await api("/api/ai/providers/remove", { name: p.name }));
        aiS.drop(p.name); await draw(); aiS.refresh();
        toast(`Removed ${p.name}. Its key is still in your keychain (${p.item}); delete it in Keychain Access if you want it gone.`);
      } catch (e) { toast(e.message); drop.disabled = false; }
    };
    // the key: a password box that saves to the keychain and forgets what was typed
    let keyBox;
    if (!info.keychain) {
      keyBox = h("div", { class: "help" }, icon("lock", 12), ` This computer has no macOS keychain. Set the `,
        h("code", { class: "env" }, p.env), ` environment variable to the key before starting jobwatch${p.key ? " (it is set now)" : ""}.`);
    } else {
      const key = h("input", { type: "password", placeholder: "Paste the API key", autocomplete: "off",
        "aria-label": `${p.name} API key` });
      const msg = h("span", { class: "help", role: "status" });
      const save = h("button", { class: "btn", type: "button" }, icon("lock", 13), p.key ? "Replace" : "Save key");
      save.onclick = async () => {
        save.disabled = true; msg.className = "help"; fill(msg, busyNote("Saving to your keychain…"));
        try {
          await api("/api/ai/providers/key", { name: p.name, key: key.value });
          key.value = ""; await draw(); aiS.refresh();
        } catch (e) { msg.className = "help error"; msg.textContent = e.message; save.disabled = false; }
      };
      keyBox = h("div", {}, h("div", { class: "lbl" }, "API key"), h("div", { class: "pair" }, key, save), msg,
        h("div", { class: "help" }, p.key === "environment" ? `Also set in the environment (${p.env}), which is read first. `
          : "", `Kept in your macOS keychain (${p.item}), never in the settings file. Once saved it is not shown again.`));
    }
    return h("div", { class: "prov", style: `--i:${i}` },
      h("div", { class: "top" }, h("span", { class: "orb" }, icon("cloud", 20)),
        h("div", {}, h("div", { class: "name" }, p.name), h("div", { class: "url" }, p.url),
          (p.links || []).length ? h("div", { class: "links" }, p.links.map(l =>
            h("a", { href: l.url, target: "_blank", rel: "noopener" }, l.label, " ↗"))) : null),
        p.key ? h("span", { class: "state ready" }, icon("check", 12), "Key saved")
          : h("span", { class: "state setup" }, "No key yet")),
      keyBox,
      h("div", {}, h("div", { class: "lbl" }, "Model"), m,
        h("div", { class: "row-btns", style: "margin-top:6px" }, load, found), pick),
      h("div", { class: "row-btns" }, test, result),
      h("div", { class: "row-btns" }, put, h("span", { class: "spacer" }), drop));
  };

  const draw = async () => {
    try { info = await api("/api/ai/providers"); }
    catch (e) { fill(list, h("p", { class: "small error" }, e.message)); return; }
    fill(list, info.providers.length ? info.providers.map(tile)
      : h("p", { class: "small muted" }, "No cloud provider yet. Add one below: a free tier is enough for fit scores."));
  };

  // the add form: a preset fills in the base url (Custom leaves it for you), then the name it goes by
  const preset = h("select", { "aria-label": "Provider" }), name = textInput("", "acme"), url = textInput("", "https://api.example.com/v1");
  const fillFrom = () => {
    const p = info.presets.find(x => x.id === preset.value) || {};
    name.value = p.name || ""; url.value = p.url || "";
  };
  preset.onchange = fillFrom;
  const go = h("button", { class: "btn primary", type: "button" }, icon("plus", 13), "Add provider");
  go.onclick = async () => {
    go.disabled = true;
    try {
      take(await api("/api/ai/providers/add", { name: name.value, url: url.value }));
      name.value = ""; url.value = ""; await draw(); aiS.refresh();
      toast("Provider added. Paste its key to finish.");
    } catch (e) { toast(e.message); }
    go.disabled = false;
  };
  fill(add, h("div", { class: "title" }, "Add a provider"),
    h("div", { class: "fields" }, field("Provider", preset), field("Name", name, "Lowercase letters, digits and dashes. It becomes the step's name in the chain (name:model) and the keychain item jobwatch-<name>."),
      field("Base URL", url, "The API's /v1 base: jobwatch adds /chat/completions and /models.")),
    h("div", { class: "row-btns" }, go),
    h("div", { class: "help" }, "Any API that speaks the OpenAI chat protocol works. Your postings and resume go to the provider you pick."));
  api("/api/ai/providers").then(r => {
    info = r; fill(preset, [h("option", { value: "" }, "Pick a provider…"), r.presets.map(p => h("option", { value: p.id }, p.label))]);
  }).catch(() => { /* draw() shows the error */ });
  draw();
  return h("div", {}, list, add,
    h("p", { class: "small muted" }, "Its key stays in your keychain (jobwatch-<name>); removing a provider here leaves that item alone."));
}
// How each choice looks: its tile's name, tagline and icon, and the meters (3 is best: better scores, cheaper,
// more private, quicker).
const AI_LOOK = {
  claude: { name: "Claude API", tag: "Anthropic's models", icon: "sparkle", quality: 3, cost: 1, privacy: 1, speed: 3 },
  agy: { name: "Antigravity", tag: "Your Google AI subscription", icon: "cloud", quality: 3, cost: 2, privacy: 1, speed: 2 },
  local: { name: "On this Mac", tag: "Apple Silicon, offline", icon: "lock", quality: 2, cost: 3, privacy: 3, speed: 1 },
};
// The local model suggested for this computer's memory (localmodel.recommend, from /api/ai): the suggestion with a
// copy button for the command that serves it, what is set already (only noted when it's bigger than the suggestion),
// and every size behind "See all sizes". Only the 16 GB row is tested; the rest are sized by memory.
function localSuggest(r) {
  if (!r || !r.rows) return null;
  const s = r.suggested, c = r.configured;
  const runtime = r.apple ? "MLX" : "Ollama";
  const where = s ? `${s.gb} GB, ${r.system}, ${runtime}` : r.system;
  const alsoGood = a => h("a", { href: a.link, target: "_blank", rel: "noopener noreferrer" }, a.model + " ↗");
  const table = h("table", { class: "lm-table" },
    h("tr", {}, h("th", {}, "Memory"), h("th", {}, r.apple ? "Model (MLX, on the GPU)" : "Model (Ollama)"), h("th", {}, "Also good"), h("th", {}, "Status")),
    r.rows.map(row => h("tr", { class: s && s.row === row.ram ? "me" : "" },
      h("td", { "data-l": "Memory" }, row.ram),
      h("td", { "data-l": "Model" }, row.model, h("div", {}, h("code", {}, row.id))),
      h("td", { "data-l": "Also good" }, row.alt ? [alsoGood(row.alt), h("div", {}, h("code", {}, row.alt.id)),
        row.alt.note ? h("div", { class: "muted" }, row.alt.note) : null] : null),
      h("td", { "data-l": "Status" }, row.tested ? "tested" : "suggested, sized by memory"))));
  const run = r.running, tail = m => String(m || "").split("/").pop().toLowerCase();
  const runs = a => !!run && !!a && tail(a.id) === tail(run);  // the server already serves it: don't suggest it
  const alt = s && s.alt && !runs(s.alt) ? s.alt : null;
  const sug = s && !runs(s) ? s : null;
  return h("div", { class: "lm-suggest" },
    h("div", { class: "lm-running" + (run ? " on" : "") }, h("span", { class: "dot" }),
      run ? ["Running now: ", h("b", {}, run.split("/").pop())] : "Local server not reachable"),
    sug ? h("div", {}, h("div", {}, `Suggested for this computer (${where}):`),
      h("div", { class: "lm-model" }, s.model, h("span", { class: "lm-tag" + (s.tested ? "" : " soft") },
        s.tested ? "tested" : "sized by memory")))
      : s ? null : h("div", {}, "Couldn't read this computer's memory; every size is below."),
    c ? h("div", {}, `Set now: ${c.model}. `, c.larger ? h("span", { class: "lm-warn" },
      "That's larger than suggested for this memory, so it may be slow or swap.") : null) : null,
    sug ? h("div", { class: "cmd" }, h("code", {}, sug.command), copyButton(() => sug.command)) : null,
    alt ? h("div", { class: "lm-alt" },
      h("div", {}, "Also good: ", alsoGood(alt)),
      alt.note ? h("div", { class: "muted" }, alt.note) : null,
      h("div", { class: "cmd" }, h("code", {}, alt.command), copyButton(() => alt.command))) : null,
    r.note ? h("div", { class: "muted" }, r.note) : null,
    h("details", {}, h("summary", {}, "See all sizes"), table,
      h("div", { class: "muted" }, "On an Apple Silicon Mac, use MLX: it's built for Apple's chips and runs " +
        "faster than Ollama there. Ollama is for computers MLX doesn't run on.")));
}
const AI_METERS = [["Scores", "quality"], ["Low cost", "cost"], ["Privacy", "privacy"], ["Speed", "speed"]];

// Step 4: optional extras, each closed until opened: where the AI runs and job-alert emails. "Later" leaves both
// for Settings.
function onboardRest(ctx) {
  const s = settings, scoring = s.scoring || {}, pal = obPal(3);
  const aiS = aiSetup(s);
  const alertsC = alertsCard(s);
  const open = (body, line) => {
    const d = h("details", { class: "ob-open" }, h("summary", {}, icon("plus", 14), h("span", { class: "when-shut" }, "Set it up now"),
      h("span", { class: "when-open" }, "Leave it for later")), body);
    d.addEventListener("toggle", () => pal.say(d.open ? line : "Sure. It's in Settings any time.", d.open ? "tinkering" : "hopeful"));
    return d;
  };
  const fit = open(h("div", {}, h("p", { class: "ob-note" }, "Pick where the model runs: Claude's API, your Antigravity " +
    "subscription, or this Mac. Each one says what it still needs. More in Settings."), aiS.el), "Take your time with this one.");
  const alerts = open(alertsC, "Okay. Each part says what it needs.");
  alertsC.classList.remove("full");
  return h("div", { class: "card" },
    obIntro("Two extras", "Both are optional, and both can wait. Open one to set it up, or press Later."),
    h("div", { class: "ob-grid" },
      obCard(pal, { ic: "sparkle", ac: "var(--accent)", span: true, title: "Fit scores and the chat",
        why: "A model reads each job against your resume and says how well it fits. It can also answer questions about your search." },
        fit, null),
      obCard(pal, { ic: "inbox", ac: "var(--tip-sky)", span: true, title: "Job-alert emails",
        why: "jobwatch can read the LinkedIn, Built In and Indeed alerts in your mailbox and add their jobs." }, alerts, null)),
    onboardActions(ctx, async () => {
      const body = {};
      if (fit.open) body.scoring = merged(scoring, aiS.values());
      const imap = alerts.open ? alertsC.values() : null;
      if (imap) body.alerts = imap;
      if (Object.keys(body).length) await api("/api/settings", body);
    }, pal));
}

const queueView = { page: 1, sort: remembered("queue.sort", "next") };
let queueJobs = [], queuePlace = new Map(), drawQueue = () => {}, queueRefresh = () => {};

// Apply next (applynext.py): the server ranks every queued job and says why; `apply_next` is {rank, not_now, line, reasons,
// flags} on each job. A job that leaves the queue leaves a gap, so the page numbers what is left again, in the same order.
function applyOrder(jobs) {
  const said = jobs.filter(j => j.apply_next);
  const ranked = said.filter(j => j.apply_next.rank != null).sort((a, b) => a.apply_next.rank - b.apply_next.rank);
  const left = said.filter(j => j.apply_next.rank == null);
  return { ranked, left, place: new Map(ranked.map((j, i) => [j.key, i + 1])), any: said.length > 0 };
}
const upFirst = s => s.charAt(0).toUpperCase() + s.slice(1);
const classed = (el, name) => { el.classList.add(name); return el; };
// Why a job is where it is, as one muted line: the reasons, then (in the normal text colour) what to look at first.
// On a card (`card`) the server's card_reasons leave out the posting's age (the meta line right above shows it) and the
// fit number (the score ring shows it). Nothing (null) when that leaves no reason and no flag: no empty line.
function applyWhy(job, card = false) {
  const a = job.apply_next;
  const why = (card && a.card_reasons) || a.reasons || [], flags = a.flags || [];
  if (a.rank == null) return h("span", { class: "an-why" }, a.not_now);
  if (!why.length && !flags.length) return null;
  if (!why.length) return h("span", { class: "an-why" }, h("span", { class: "an-flag" }, reasonNodes(job, flags, true)));
  return h("span", { class: "an-why" }, reasonNodes(job, why, true),
    flags.length ? ["; ", h("span", { class: "an-flag" }, reasonNodes(job, flags))] : null);
}
// The reasons as one line's nodes, joined by "; ". A reason that counts jobs (`keys`, the in-flight applications) has its
// leading number as a link to them; its words are the same plain ones the CLI and the JSON say.
function reasonNodes(job, list, capital = false) {
  return list.flatMap((r, i) => {
    const text = capital && !i ? upFirst(r.text) : r.text, m = r.keys?.length && /^(\d+)([\s\S]*)$/.exec(text);
    return [i ? "; " : "", m ? [countLink(job, r.keys, m[1]), m[2]] : text];
  });
}
// A count in a card's text ("1" in "1 application already in flight at X") as a link to what it counts: one job opens its
// details dialog (the one the Details button opens), several open the company's page, which lists them. A real link
// (the company page has an address) or button, so Tab reaches it, and its click never reaches the card's own handlers.
function countLink(job, keys, text) {
  const one = keys.length === 1, name = job.company;
  const go = e => { e.preventDefault(); e.stopPropagation(); if (one) openDetails(keys[0]); else openCompany(name); };
  return h(one ? "button" : "a", { class: "inlink", type: one ? "button" : null, href: one ? null : "#company/" + encodeURIComponent(name),
    "aria-label": `Open the application${one ? "" : "s"} at ${name}`, onclick: go }, text);
}
// The card's line: its place in the order (a small neutral number) and why. Nothing for a job the server did not rank,
// or for one with nothing left to say.
function applyNextLine(job) {
  if (!job.apply_next) return null;
  const why = applyWhy(job, true);
  if (!why) return null;
  const place = queuePlace.get(job.key);
  return h("div", { class: "an-line", "data-apply-next": job.key },
    place ? h("span", { class: "an-rank", title: `Apply next: number ${place} in the order` }, place)
      : h("span", { class: "an-rank", title: "Not now: left out of the order" }, "–"),
    why);
}
// The line under the Queue's title: what orders the cards, and a button (the same "i" as the tab's, in words) for the rules.
const applyNote = () => h("span", { class: "an-note" }, "Ordered by Apply next. Open ",
  h("button", { type: "button", "aria-label": "Open the Apply next rules", "aria-haspopup": "dialog",
    onclick: () => openTabInfo("queue") }, "(i)"), " for the rules.");

// The Queue draws its head, the steps and placeholders at once. The list (what's queued) and what takes longer to work
// out (pay, advice, what's kept for each job) are two calls made together: the cards appear with the list and their pay,
// advice and chips fill in when the second arrives. The pace line and snoozed jobs fill in on their own.
async function renderQueue() {
  const ctx = loadCtx();
  const listPath = "/api/queue?part=list", extraPath = "/api/queue?part=extra";
  const heroHost = h("div", { style: "display:contents" }, skelHero(1)), sortHost = h("div", { style: "display:contents" });
  const listHost = h("div", { class: "an-list-host" }, skelCards(3)), extraNote = h("div", { class: "an-extra" });
  const paceEl = paceLine(h("div", { class: "pace" }), null);
  const list = h("div", { class: "cards grid-cards top-aligned" }), showing = h("div", { class: "showing" }), pager = h("div", {});
  let rows = null, extra = null;  // the list, and the rest of each card once it has come
  // The title's second line: which order the cards are in, and the note that opens its rules (only in the Apply next order,
  // and not for a queue with nothing in it: there is no order to claim).
  const subText = h("span"), noteHost = h("span", { style: "display:contents" });
  const drawHead = (ao) => {
    fill(subText, "Jobs you picked to apply to, " + ({ next: "in the order to apply to them.", worth: "most worth it first." }[queueView.sort] || "oldest first."));
    fill(noteHost, queueView.sort === "next" && (!ao || ao.ranked.length) ? applyNote() : null);
  };
  const head = pipHead("queue", pagehead("Apply queue", [subText, noteHost]));
  // The numbers on the cards, from what is queued now (a job that left leaves a gap).
  const drawNext = () => {
    const ao = applyOrder(queueJobs);
    queuePlace = ao.place;
    if (rows) head.pipSay({ n: queueJobs.length, cleared: rows.length > 0 && !queueJobs.length, extraFailed });
    drawHead(rows ? ao : null);
    for (const el of list.querySelectorAll(".an-line[data-apply-next]")) {
      const n = queuePlace.get(el.dataset.applyNext), rank = el.querySelector(".an-rank");
      if (n && rank) rank.textContent = n;
    }
    return ao;
  };
  queueRefresh = drawNext;
  // The order "Worth it" is the second call's (worth): until it's here the list is placeholders, not a wrong order. (The
  // order "Apply next" is in the list itself.) A second call that can't come leaves the cards in the list's order.
  const needsExtra = () => queueView.sort === "worth" && !extra && !extraFailed;
  drawQueue = () => {
    list.classList.toggle("settled", fadeLate);  // (the cards drawn again for the second call don't rise in again)
    const ao = drawNext();
    if (needsExtra()) {
      fill(showing, h("span", { class: "muted" }, "Working out what each is worth…"));
      fill(list, [...skelCards(Math.min(queueJobs.length, 6)).children]);
      fill(pager, null);
      return;
    }
    const ordered = queueView.sort === "next" && ao.any ? [...ao.ranked, ...ao.left]
      : queueView.sort === "worth" ? [...queueJobs].sort(byWorth) : queueJobs;
    const table = jobsView() === "table";
    list.classList.toggle("sheet-host", table);
    list.classList.toggle("grid-cards", !table);
    if (table) {
      fill(showing, null);
      fill(list, jobSheet("queue", ordered, drawQueue, () => queueJobs));
      fill(pager, null);
      return;
    }
    const pg = paged(ordered, queueView, queueView.sort, drawQueue);
    fill(showing, pg.range ? `Showing ${pg.range}` : null);
    let parted = false;  // in the order, the jobs that are not now come last, under their own heading
    fill(list, pg.items.flatMap((j, i) => {
      const apart = queueView.sort === "next" && j.apply_next && j.apply_next.rank == null && !parted;
      parted = parted || apart;
      return [apart ? h("div", { class: "an-sep" }, h("h3", {}, "Not now"),
        h("p", {}, "Left out of the order, each with its reason.")) : null, queueCard(j, i)];
    }));
    fill(pager, pg.nav);
  };
  const step = (n, title, text) => h("div", { class: "step" }, h("span", { class: "n" }, n), h("div", {}, h("b", {}, title), h("div", {}, text)));
  const wait = ctx.wait("Loading your queue", { kind: "queue", path: listPath });  // the loading panel, if it is slow
  wait?.parts(2);  // the list, then the pay and advice
  const place = ctx.shell(
    head,
    wait?.node,
    classed(layout([
      heroHost, sortHost,
      classed(panel("For each job",
        step(1, "Ask for a referral", "Anyone you know there? A referral gets read first."),
        step(2, "Tailor your resume", "Match it to the posting, from things you've really done."),
        step(3, "Apply on their site", "Answer honestly and press Submit yourself."),
        step(4, "It’s recorded for you", "The jobwatch extension moves it to Applications when you press Submit. " +
          "Applied without it? Open the job and mark it as applied.")), "an-steps"),
      classed(snoozedPanel(), "an-snoozed"),
    ], [h("div", { class: "status-row" }, paceEl, showing, listSwitch(() => drawQueue())), extraNote, listHost]), "an-layout"));
  drawHead(null);  // before the list has come: the order's note shows at once, so the title does not jump
  // (until the second call has landed or failed, a card holds the places of its pay and advice: extraPending, see jobCard)
  const merge = () => rows.map(j => extra ? (extra[j.key] ? { ...j, ...extra[j.key] } : j) : extraFailed ? j : { ...j, extraPending: true });
  const paint = (heads) => {  // the head only when the list itself changed: its tile counts up
    place();
    queueJobs = merge();
    if (heads) {
      const n = queueJobs.length;
      fill(heroHost, hero([[n, n === 1 ? "job queued" : "jobs queued", "lead"]]));
      fill(sortHost, n > 1 ? classed(panel(null, segmented([["next", "Apply next"], ["queued", "Oldest first"], ["worth", "Worth it"]], queueView.sort,
        k => { queueView.sort = k; remember("queue.sort", k); remember("sheet.sort.queue", ""); drawQueue(); })), "an-sort") : null);
      fill(listHost, n ? [list, pager] : livelyEmpty("waiting", "Your queue is ready when you are",
        "Open Today, press Queue on the jobs worth a shot, and they land here in the order to apply to them.", findJobsButton()));
    }
    if (heads) drawQueue(); else drawLate(list, drawQueue);  // (the second call: the cards again, in place)
    watchPay(queueJobs);
  };
  // The panel goes as soon as the cards are drawn (the list), and the second call fills in their pay and advice behind it;
  // it waits for that call only when the order shown needs it (Worth it).
  let listDone = false, extraDone = false, failed = false;
  const settled = () => { if (listDone && (extraDone || !needsExtra())) { wait?.finish(!failed); ctx.drawn(); } };
  const loadExtra = () => {
    fill(extraNote, null);
    return ctx.swr(extraPath, d => { extra = d; extraFailed = false; if (rows) paint(false); }).then(() => { wait?.part(); extraDone = true; settled(); }, e => {
      failed = true;
      if (isAbort(e)) return;
      extraFailed = true;
      fill(extraNote, partError(e, loadExtra, "each job's pay and advice"));
      if (rows) paint(false);  // (the cards stop holding places for what can't come)
      extraDone = true; settled();
    });
  };
  drawPace();  // the pace line, on its own
  let extraFailed = false;
  await Promise.all([
    ctx.swr(listPath, d => { rows = d; paint(true); }).then(() => { wait?.part(); listDone = true; settled(); }, e => {
      failed = true;
      if (isAbort(e)) throw e;
      wait?.finish(false);
      place();
      head.pipSay({ phase: "failed" });
      fill(listHost, partError(e, () => render(), "the queue"));
    }),
    loadExtra(),
  ]);
  wait?.finish(!failed);  // (a safety: the panel is gone with the last call, whatever came of it)
}

// The jobs set aside until an application at their company ends: which one, the day they come back at the latest,
// and a way to bring one back now. It fills in after the Queue is drawn, and stays out of the way when there are none.
function snoozedPanel() {
  const body = h("div", {}), el = panel("Snoozed", body);
  el.style.display = "none";
  api("/api/snoozed").then(list => {
    el.style.display = list.length ? "" : "none";
    fill(body, list.map(j => h("div", { class: "snoozed-row" },
      h("a", { href: "#", title: `See everything at ${j.company}`,
        onclick: e => { e.preventDefault(); openCompany(j.company); } }, `${j.company}: ${j.title}`),
      h("div", { class: "hint" }, `Waiting on ${j.waiting_on.map(a => a.title).join(", ")}` +
        (j.back_by ? `; back by ${fmtDay(j.back_by)}` : "")),
      originLine(j),
      h("div", {}, actButton("queue", { onclick: async () => {
        const done = pending(null);
        try {
          await slowGuard(api("/api/mark", { keys: [j.key], status: "queued" }));
          render();
        } catch (e) { done(); toast(e.message); }
      } }, "Queue now")))));
  }).catch(() => { /* a side panel, not the page */ });
  return el;
}

// A closed posting on the Queue: Skip, as in the Closed postings strip: one click, an inline question (no browser
// dialog), then Undo for 8 seconds (status, dated note and notice all come back).
function skipClosedButton(job) {
  const box = h("span", { class: "cs-confirm" });
  const ask = () => fill(box, iconOnly(actButton("skip", { title: "The posting is closed: skip this job.",
    onclick: () => fill(box, h("span", { class: "small" }, "Skip this job? You can change the status back."),
      h("button", { class: "btn primary", onclick: go }, "Yes"), h("button", { class: "btn ghost", onclick: ask }, "Cancel")) })));
  const go = async () => {
    const done = pending(document.getElementById("job-" + job.key), box.querySelector(".btn.primary"), "Skipping…");
    try {
      const r = await slowGuard(api("/api/closed/act", { action: "skip", key: job.key }));
      await leave(document.getElementById("job-" + job.key), -1);
      toast(`Skipped: ${job.title}.`, async () => { await api("/api/closed/undo", { undo: r.undo }); render(); }, "onward", "Undo", 8000);
      render();
    } catch (e) { done(); toast(e.message); ask(); }
  };
  ask();
  return box;
}

const queueRemove = job => actButton("remove", { onclick: () => mark(job, "shown", null, `Removed from the queue: ${job.title}`, "queued") });
function queueCard(job, i) {
  if (jobsView() === "table") return queueRow(job);
  const remove = () => queueRemove(job);
  if (appliedAlready(job)) return jobCard(job, [remove(), detailsButton(job)], i);
  return jobCard(job, [
    ...preparedFoot([prepareButton(job), applyButton(job)],
    [snoozeButton(job, (status, label) => mark(job, status, null, label, "queued")),
      closedState(job) === "closed" ? skipClosedButton(job) : null,
      remove(),
      detailsButton(job)]),
    scoreButton(job, job.can_score, j => queueCard({ apply_next: job.apply_next, ...j }, 0)),
  ], i);
}

