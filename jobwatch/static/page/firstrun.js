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
        h("button", { class: "btn", onclick: () => go("settings") }, "Open Settings"), demoButton()), live);
    card.classList.add("empty-watch");
    if (!artOff()) card.append(watchArt());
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
      "what you're looking for. It runs on your computer, and you review and submit every application. A few questions first; " +
      "every one can wait." : `Step ${n + 1} of ${steps.length}. Everything is saved as you go, and you can change it later in Settings.`),
    n ? null : h("div", { class: "row ob-go" },
      h("button", { class: "btn primary", type: "button", onclick: start }, "Let's start", icon("arrow", 15)),
      demoButton(),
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
  { mood: "cheering", color: "var(--warn)", icon: "badge", title: "You review and submit!",
    text: "Queue the good ones and apply on each company's site. You're in charge of what goes out.", art: `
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

