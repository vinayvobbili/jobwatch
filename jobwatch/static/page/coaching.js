"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: the Coaching tab's frame. Four sections, picked from glossy tiles under the header: Resume (checks on your own
// resume, coach-resume.js), Profile (a checklist for GitHub and LinkedIn, coach-profile.js), Skills (what your jobs
// ask for, with a practice project per gap, coach-skills.js and coach-practice.js; the old Skills tab, whose #skills
// address lands here) and Roles (which kinds of role fit you, coach-roles.js). Its words come from the server
// (data/coaching/*.yaml): [[Term]] in them is a word explained on hover, and the longer reading opens in a large window.

// id, label, icon, colour, the tile's one line, its data (for the tile's badge)
const COACH_SECTIONS = [
  { id: "resume", label: "Resume", icon: "file", color: "--tip-sky", line: "Is your resume ready to send?", path: "/api/coaching/resume" },
  { id: "profile", label: "Profile", icon: "user", color: "--tip-rose", line: "What people find when they look you up", path: "/api/coaching/profile" },
  { id: "skills", label: "Skills", icon: "award", color: "--tip-violet", line: "What your jobs ask for, and how to build it", path: "/api/skills" },
  { id: "roles", label: "Roles", icon: "target", color: "--tip-teal", line: "Which kinds of role fit you, and what they pay", path: "/api/coaching/roles" },
];
const coachSection = id => COACH_SECTIONS.find(s => s.id === id) || COACH_SECTIONS[0];
const coachView = { section: coachSection(remembered("coach.section", "resume")).id };

// Opens a section (from a tile, a link or an old #skills address).
function coachGo(id) {
  coachView.section = coachSection(id).id;
  remember("coach.section", coachView.section);
  return go("coaching");
}

async function renderCoaching() {
  const sec = coachSection(coachView.section);
  const head = coachHead();
  head.pipSay({ phase: "loading", section: sec.id });
  const draw = { resume: renderCoachResume, profile: renderCoachProfile, skills: renderCoachSkills, roles: renderCoachRoles }[sec.id];
  await draw(loadCtx(), head, coachNav(sec.id));
}
const coachHead = () => pipHead("coaching", pagehead("Coaching",
  "Get ready for the hunt: a resume that shows your impact, a profile worth finding, the skills your jobs ask for, and the roles that fit you."));

// The tiles: one per section, the open one lit in its colour, each with what's known of it (a badge, once its data has
// been read in this page).
function coachNav(on) {
  const nav = h("div", { class: "coach-nav", role: "tablist", "aria-label": "Coaching sections" });
  for (const s of COACH_SECTIONS) {
    const tile = h("button", { class: "coach-tile", type: "button", role: "tab", "aria-selected": String(s.id === on),
      "data-sec": s.id, style: `--c: var(${s.color})`, onclick: () => { if (s.id !== coachView.section) coachGo(s.id); } },
    h("span", { class: "ct-ico" }, icon(s.icon, 22)),
    h("span", { class: "ct-text" }, h("b", {}, s.label), h("small", {}, s.line)),
    coachBadge(s));
    nav.append(tile);
  }
  nav.addEventListener("keydown", e => {  // arrows step between the tiles, as tabs do
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const at = COACH_SECTIONS.findIndex(s => s.id === coachView.section);
    const to = COACH_SECTIONS[(at + (e.key === "ArrowRight" ? 1 : COACH_SECTIONS.length - 1)) % COACH_SECTIONS.length];
    e.preventDefault();
    coachGo(to.id).then(() => document.querySelector(`.coach-tile[data-sec="${to.id}"]`)?.focus());
  });
  return nav;
}
// What a tile's badge says, from the section's last data: [text, tone] or null when nothing is known yet.
function coachBadgeOf(id, d) {
  if (!d) return null;
  if (id === "resume") return !d.has_resume ? ["Add one", "info"] : !d.total ? null
    : d.passed === d.total ? [`All ${d.total} pass`, "pass"] : [`${d.total - d.passed} to fix`, "fix"];
  if (id === "profile") return d.total ? [`${d.done} of ${d.total}`, d.done === d.total ? "pass" : "info"] : null;
  if (id === "roles") return d.kinds?.length ? [`${d.kinds.length} kind${d.kinds.length === 1 ? "" : "s"}`, "info"] : null;
  const gaps = d.skills.filter(s => !s.on_resume).length;
  return d.jobs ? (gaps ? [`${gaps} to build`, "fix"] : ["Covered", "pass"]) : null;
}
function coachBadge(s, data) {
  const said = coachBadgeOf(s.id, data || memo.get(s.path)?.data);
  return h("span", { class: "ct-badge", "data-tone": said ? said[1] : "", hidden: !said }, said ? said[0] : "");
}
// A section's data arrived: its tile's badge says so.
function coachBadgeNow(id, data) {
  const old = document.querySelector(`.coach-tile[data-sec="${id}"] .ct-badge`);
  if (old) old.replaceWith(coachBadge(coachSection(id), data));
}
// A section's own title line, under the tiles.
function coachIntro(id, title, sub, ...right) {
  const s = coachSection(id);
  return h("div", { class: "coach-intro", style: `--c: var(${s.color})` }, h("span", { class: "ci-ico" }, icon(s.icon, 18)),
    h("div", {}, h("h2", {}, title), sub ? h("p", { class: "small muted" }, sub) : null), h("div", { class: "ci-acts" }, right));
}

// -- the words: [[Term]] explained on hover (and focus), paragraphs and "- " bullets
function coachText(text, terms = {}) {
  const lower = Object.fromEntries(Object.entries(terms).map(([k, v]) => [k.toLowerCase(), v]));
  return String(text || "").split(/(\[\[[^\]]+\]\])/).filter(Boolean).map(part => {
    const m = /^\[\[([^\]]+)\]\]$/.exec(part);
    if (!m) return part;
    const meaning = lower[m[1].toLowerCase()];
    return meaning ? h("abbr", { class: "coach-term", title: meaning, tabindex: "0" }, m[1]) : m[1];
  });
}
function coachRich(text, terms) {
  return String(text || "").split(/\n\s*\n/).map(block => {
    const lines = block.split("\n").map(l => l.trim()).filter(Boolean);
    if (lines.length && lines.every(l => l.startsWith("- ")))
      return h("ul", { class: "coach-list" }, lines.map(l => h("li", {}, coachText(l.slice(2), terms))));
    return h("p", {}, coachText(lines.join(" "), terms));
  });
}

// The longer reading, in a large window: `items` [{title, icon, color, state, says, why, extra}] and the one to show
// first. The arrows step between them ("2 of 6"), Esc and the backdrop close it, focus goes back to what opened it.
function openCoachRead(items, start, terms) {
  const opener = document.activeElement;
  const shade = h("div", { class: "overlay rank-shade coach-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog coach-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1" });
  let at = start;
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (opener?.isConnected && opener !== document.body) opener.focus();
  };
  const step = d => { const to = at + d; if (to >= 0 && to < items.length) show(to); };
  const show = i => {
    at = i;
    const it = items[i];
    box.setAttribute("aria-label", it.title);
    const count = items.length > 1 ? h("div", { class: "rk-step" },
      h("button", { class: "btn ghost rk-arrow", type: "button", "aria-label": "Previous", disabled: !i, onclick: () => step(-1) }, "‹"),
      h("span", { class: "rk-count" }, `${i + 1} of ${items.length}`),
      h("button", { class: "btn ghost rk-arrow", type: "button", "aria-label": "Next", disabled: i === items.length - 1, onclick: () => step(1) }, "›")) : null;
    fill(box, h("div", { class: "rk-head coach-read-head", style: `--c: var(${it.color || "--accent"})` },
      h("span", { class: "ci-ico" }, icon(it.icon || "bulb", 20)),
      h("div", { class: "rk-title" }, h("h2", {}, it.title), it.says ? h("div", { class: "small muted" }, it.says) : null),
      count, closeButton(close)),
    h("div", { class: "rk-body coach-read-body" },
      h("div", { class: "rk-col coach-why" }, h("h4", { class: "rk-h" }, "Why it matters, and how"), coachRich(it.why, terms)),
      h("div", { class: "rk-col" }, it.extra || coachPipSays(it))));
    box.scrollTop = 0;
    box.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); step(e.key === "ArrowRight" ? 1 : -1); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  show(start);
}
// The window's right column when a check has nothing more of its own: Pip with a word of encouragement.
function coachPipSays(it) {
  const good = it.state === "pass";
  return h("div", { class: "coach-pip-card" }, pipButton(good ? "celebrating" : "bookish", 110),
    h("p", {}, good ? "This one's in good shape. Keep it that way as your resume grows."
      : "One small change at a time. Fix this one, then come back and press Check again."));
}
