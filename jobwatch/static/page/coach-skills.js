"use strict";
// -- Coaching > Skills (the Skills tab before it moved here): what the matching jobs ask for that the resume doesn't
// show, and where to learn it. Each gap also gets a practice project (coach-practice.js).
const skillsView = { timeline: null, covered: false };
// A gap that asks for years of something (learn.py's YEARS): no project gives years, so it gets none.
const YEARS_GAP = /\b\d+\+?\s*(?:or more\s+)?(?:years?|yrs)\b/i;
const TIMELINES = [["week", "Week"], ["month", "Month"], ["quarter", "Quarter"], ["any", "Any"]];

async function renderCoachSkills(ctx, head, nav) {
  const q = skillsView.timeline ? "?timeline=" + skillsView.timeline : "";
  await dataTab(ctx, "/api/skills" + q, { what: "your skills", kind: "skills", draw: d => drawSkills(d, head, nav),
    head, bar: nav, skeleton: layout([skelHero(2), skelPanel()], skelCards(4)) });
}

function drawSkills(d, head, nav) {
  skillsView.timeline = d.timeline;
  const gaps = d.skills.filter(s => !s.on_resume), shown = skillsView.covered ? d.skills : gaps;
  const jobChip = j => h("button", { class: "chip", style: "border:0;cursor:pointer", title: "Open this job",
    onclick: () => openDetails(j.key) }, `${j.company}: ${j.title}`);
  const card = sk => h("div", { class: "card skill" + (sk.gap_count ? " must" : "") },
    h("h2", {}, sk.name, sk.on_resume ? h("span", { class: "chip hit", style: "margin-left:8px" }, "on your resume") : null),
    h("div", { class: "small muted" }, `Asked for in ${sk.count} of ${sk.of} jobs`,
      sk.gap_count ? h("b", { style: "color:var(--warn)" }, ` · a missing must-have in ${sk.gap_count} scored job${sk.gap_count === 1 ? "" : "s"}`) : null),
    sk.years ? h("div", { class: "small muted", style: "margin-top:4px" },
      "Some ask for years of it: a course gives you something concrete to point to, not the years.") : null,
    sk.options.length ? h("ul", { class: "opts" }, sk.options.map(o =>
      h("li", { class: o.fits ? null : "later", title: o.fits ? null : "Takes longer than your timeline" },
        link(o.url, o.name), h("span", { class: "small muted" }, o.provider),
        h("span", { class: "chip" }, o.kind), h("span", { class: "chip" + (o.cost === "free" ? " hit" : "") }, o.cost),
        h("span", { class: "chip" }, o.time_label)))) : null,
    sk.more.length ? h("div", { class: "small more" }, h("span", { class: "muted" }, "More: "), sk.more.map(m => link(m.url, m.provider))) : null,
    sk.jobs.length ? h("div", { class: "chips", style: "margin-top:10px" }, sk.jobs.map(jobChip)) : null,
    sk.on_resume ? null : practiceSlot(sk.id, sk.name));
  const side = h("div", {},
    hero([[d.jobs, "matching jobs"], [gaps.length, "skills to build", "lead"]]),
    panel("How soon", segmented(TIMELINES, d.timeline, t => { skillsView.timeline = t; render(); })),
    panel(null, h("label", { class: "small" }, (() => {
      const c = h("input", { type: "checkbox" });
      c.checked = skillsView.covered;
      c.onchange = () => { skillsView.covered = c.checked; render(); };
      return c;
    })(), " Include skills you already have")),
    d.has_resume ? null : panel(null, h("p", { class: "small muted" }, "Add your resume in ",
      h("a", { href: "#settings", onclick: e => { e.preventDefault(); go("settings"); } }, "Settings"),
      " to see which of these you already have.")));
  const other = d.other_gaps.length ? h("div", {}, section("Other gaps from fit scores", d.other_gaps.length),
    h("div", { class: "card" }, h("ul", { class: "opts" }, d.other_gaps.map(g =>
      h("li", {}, link(g.search, g.gap), h("span", { class: "small muted" }, `${g.company}: ${g.title}`), YEARS_GAP.test(g.gap) ? null : practiceButton(g.gap)))))) : null;
  const blockers = d.blockers.length ? h("div", {}, section("Gaps no course closes", d.blockers.length),
    h("div", { class: "card" }, h("ul", { class: "opts" }, d.blockers.map(b =>
      h("li", {}, h("b", {}, b.label), h("span", { class: "small muted" },
        b.gaps.map(g => `${g.company}: ${g.gap}`).join(" · "))))))) : null;
  head.pipSay({ section: "skills", jobs: d.jobs, resume: d.has_resume, gaps: gaps.length });
  put(head, nav, coachIntro("skills", "Skills to build", `What your matching jobs ask for that your resume doesn't show, and where to learn it. From ${d.jobs} jobs${d.scored ? `, ${d.scored} with fit scores` : ""}.`),
    layout(side, h("div", {},
      h("div", { class: "cards grid-cards" }, shown.length ? shown.map(card)
        : d.jobs ? emptyState(plain("Your resume covers what your matching jobs ask for. 💪"))
        : emptyState("No matching jobs yet.", h("div", { class: "row", style: "justify-content:center;margin-top:10px" }, checkNowButton()))),
      other, blockers)));
  coachBadgeNow("skills", d);
  fillPractice(shown.filter(s => !s.on_resume).map(s => ({ id: s.id, name: s.name })));
}
