"use strict";
// -- Coaching > Resume: checks on the resume set in Settings (coaching.py). A score ring of the checks that pass, who
// read the bullets (a model, or patterns where none is set up), and one glossy card per check: pass or one thing to
// fix, with a concrete step; "Why it matters" opens the longer reading. Check again asks the model afresh.
const COACH_STATES = { pass: ["check", "Looks good"], fix: ["pencil", "To fix"], none: ["clock", "Not yet"] };
const COACH_TONES = { length: "--tip-sky", impact: "--tip-green", recent: "--tip-violet", keywords: "--tip-orange",
  format: "--tip-teal", screener: "--tip-indigo" };

async function renderCoachResume(ctx, head, nav) {
  const skeleton = h("div", {}, h("div", { class: "coach-score skel-card", "aria-hidden": "true" }, h("div", { class: "skel" })), skelCards(6));
  await dataTab(ctx, "/api/coaching/resume", { what: "your resume check", kind: "coaching", head, bar: nav, skeleton,
    draw: d => drawCoachResume(d, head, nav) });
}

function drawCoachResume(d, head, nav) {
  memo.set("/api/coaching/resume", { data: d, json: JSON.stringify(d) });
  const fixes = d.total - d.passed;
  head.pipSay({ section: "resume", resume: d.has_resume, fix: fixes, total: d.total });
  const intro = coachIntro("resume", "Your resume check-up",
    "What a recruiter and their software notice first, checked on the resume you set in Settings.");
  if (!d.has_resume) {
    put(head, nav, intro, livelyEmpty("bookish", "Let's look at your resume",
      "Add your resume in Settings and I'll check its length, its bullets and how well it matches the jobs you want.",
      h("button", { class: "btn primary", type: "button", onclick: () => openResumeSettings() }, icon("file", 14), "Add your resume")));
    return coachBadgeNow("resume", d);
  }
  if (d.error) {
    put(head, nav, intro, h("div", { class: "card part-error", role: "alert" }, h("b", {}, `Couldn't read ${d.file}.`),
      h("span", { class: "small muted" }, d.error), h("button", { class: "btn", onclick: () => render() }, "Retry")));
    return;
  }
  const items = d.checks.map(c => ({ ...c, color: COACH_TONES[c.id], extra: coachExtra(c, d) }));
  const read = n => openCoachRead(items, n, d.terms);
  put(head, nav, intro, coachScore(d, fixes, got => drawCoachResume(got, head, nav)),
    h("div", { class: "coach-checks" }, d.checks.map((c, n) => coachCheckCard(c, d, () => read(n), n))));
  coachBadgeNow("resume", d);
}

// The ring of checks passed, who read the bullets, the file and Check again.
function coachScore(d, fixes, redraw) {
  const pct = d.total ? Math.round(100 * d.passed / d.total) : 0;
  const ai = d.reader.kind === "ai";
  const again = h("button", { class: "btn coach-again", type: "button", title: "Read the resume again, asking the model afresh" },
    icon("refresh", 14), "Check again");
  again.onclick = async () => {
    const label = [...again.childNodes];
    again.disabled = true;
    const stop = buttonBusy(again, "Checking…", { usual: "coach-check" });
    try {
      const got = await api("/api/coaching/resume", {});
      stop(true);
      if (tab === "coaching" && coachView.section === "resume") redraw(got);
      toast(got.passed === got.total ? "All checks pass. Your resume is ready to go!" : "Checked again. The cards say what changed.", null, got.passed === got.total ? "win" : "onward");
    } catch (e) {
      stop();
      again.replaceChildren(...label);
      again.disabled = false;
      again.after(h("span", { class: "small error coach-err", role: "alert" }, e.message));
    }
  };
  return h("div", { class: "coach-score" },
    h("div", { class: "coach-ring", style: `--p:${pct}`, role: "img", "aria-label": `${d.passed} of ${d.total} checks pass` },
      h("b", {}, d.passed), h("small", {}, `of ${d.total}`)),
    h("div", { class: "cs-text" },
      h("h3", {}, fixes ? plain(`${fixes} thing${fixes === 1 ? "" : "s"} to polish ✨`) : plain("Ready to send 🎉")),
      h("p", { class: "muted" }, fixes ? "Each card below says what to change, one concrete step at a time."
        : "Every check passes. Tailor it for each job from the Queue."),
      h("div", { class: "cs-chips" },
        h("span", { class: "coach-chip" + (ai ? " ai" : ""), "data-tip": ai
          ? "A model read your bullets and the order of your roles, through the AI you set up in Settings."
          : "No AI answered, so simple patterns read your bullets: a number or a result counts as impact. They can miss things. Settings, AI sets one up.",
        title: ai ? `Read by ${d.reader.by}` : "Read by pattern matching" },
        icon(ai ? "sparkle" : "search", 13), ai ? `Read by ${d.reader.by || "your AI"}` : "Read by pattern matching"),
        h("span", { class: "coach-chip", title: `Read with ${d.read_with}` }, icon("file", 13), d.file))),
    h("div", { class: "cs-acts" }, again));
}

function coachCheckCard(c, d, read, n) {
  const [ico, word] = COACH_STATES[c.state] || COACH_STATES.none;
  return h("article", { class: "card coach-check", "data-state": c.state, style: `--c: var(${COACH_TONES[c.id] || "--accent"}); --i:${n}` },
    h("div", { class: "cc-top" }, h("span", { class: "ci-ico" }, icon(c.icon, 18)), h("h3", {}, c.title),
      h("span", { class: "cc-state", "data-state": c.state }, icon(ico, 12), word)),
    h("p", { class: "cc-says" }, c.says),
    coachDetail(c, d),
    h("button", { class: "btn ghost cc-more", type: "button", onclick: read }, icon("bulb", 13), "Why it matters"));
}

// What a card shows under its line: the duty bullets with a rewrite tip, the missing skills, the parser's problems.
function coachDetail(c, d) {
  if (c.id === "impact" && c.state === "fix") {
    const vague = d.bullets.filter(b => !b.impact).slice(0, 2);
    return h("div", { class: "cc-detail" }, vague.map(b => h("div", { class: "cc-bullet" }, h("q", {}, b.text),
      b.fix ? h("div", { class: "small cc-try" }, h("b", {}, "Try: "), b.fix) : null)),
    h("button", { class: "btn ghost small cc-all", type: "button", onclick: () => openCoachRead([{ ...c, color: COACH_TONES.impact,
      extra: coachBullets(d) }], 0, d.terms) }, `See all ${d.bullets.length} bullets`));
  }
  if (c.id === "keywords" && c.missing?.length)
    return h("div", { class: "cc-detail chips" }, c.missing.map(m => h("span", { class: "chip gap", title: `Asked for in ${m.count} of ${c.jobs} jobs` }, m.name)),
      h("a", { href: "#coaching/skills", class: "small cc-link", onclick: e => { e.preventDefault(); coachGo("skills"); } }, "Courses in Skills →"));
  return null;
}

// The window's right column for a check: everything it found.
function coachExtra(c, d) {
  if (c.id === "impact") return coachBullets(d);
  if (c.id === "format" && c.problems?.length)
    return h("div", {}, h("h4", { class: "rk-h" }, "What the reading found"), h("ul", { class: "coach-list" }, c.problems.map(p => h("li", {}, p))));
  if (c.id === "keywords" && c.missing?.length)
    return h("div", {}, h("h4", { class: "rk-h" }, "Asked for most, not on your resume"),
      h("ul", { class: "coach-list" }, c.missing.map(m => h("li", {}, h("b", {}, m.name), ` in ${m.count} of ${c.jobs} jobs`))));
  return null;
}
function coachBullets(d) {
  return h("div", {}, h("h4", { class: "rk-h" }, `Your bullets, as read by ${d.reader.kind === "ai" ? d.reader.by || "your AI" : "pattern matching"}`),
    h("ol", { class: "coach-bullets" }, d.bullets.map(b => h("li", { "data-impact": String(b.impact) },
      h("span", { class: "cb-tag" }, icon(b.impact ? "trendup" : "pencil", 12), b.impact ? "Impact" : "Duty"),
      h("span", {}, b.text, b.fix ? h("div", { class: "small cc-try" }, h("b", {}, "Try: "), b.fix) : null)))));
}

// Settings, on the card where the resume is set.
function openResumeSettings() {
  go("settings").then(() => renderSettings.show?.("ai", { card: "set-resume" }));
}
