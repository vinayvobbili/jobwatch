"use strict";
// -- Coaching > Profile: a checklist for what people find when they look you up (GitHub, LinkedIn), from
// data/coaching/profile.yaml. You tick what you've done; the ticks are kept on this computer (coachweb.py). jobwatch
// never opens LinkedIn or GitHub. Beside it, the skills your matching jobs ask for most (the Skills section's data):
// the ones your resume doesn't show yet, and your strengths worth featuring.
const COACH_GROUP_TONES = { github: "--tip-indigo", linkedin: "--tip-sky" };

async function renderCoachProfile(ctx, head, nav) {
  const skeleton = layout([skelPanel(), skelPanel()], skelCards(2));
  let skills = memo.get("/api/skills")?.data || null, drawn = null;
  const draw = d => { drawn = d; drawCoachProfile(d, skills, head, nav); };
  // the skills come after, from their own call (slower: it reads every matching job); the checklist doesn't wait
  // (the checklist as it stands now: a tick made before the skills land is saved in memo, which `drawn` doesn't see)
  const latest = () => memo.get("/api/coaching/profile")?.data || drawn;
  const more = skills ? null : ctx.get("/api/skills").then(s => {
    skills = s;
    memo.set("/api/skills", { data: s, json: JSON.stringify(s) });
    if (drawn && ctx.live() && coachView.section === "profile") drawCoachProfile(latest(), skills, head, nav);
  }, e => { if (!isAbort(e)) skills = { failed: true }; if (drawn && ctx.live()) drawCoachProfile(latest(), skills, head, nav); });
  await dataTab(ctx, "/api/coaching/profile", { what: "your profile checklist", kind: "coaching-profile", head, bar: nav,
    skeleton, draw });
  await more;
}

function drawCoachProfile(d, skills, head, nav) {
  head.pipSay({ section: "profile", done: d.done, total: d.total });
  const intro = coachIntro("profile", "Your public profile",
    "Recruiters look you up before they call. Tick what you've done; it stays on this computer.");
  const open = (items, n) => openCoachRead(items, n, d.terms);
  put(head, nav, intro, layout(coachProfileSide(d, skills),
    h("div", { class: "coach-groups" }, d.groups.map((g, gi) => coachGroup(g, gi, d, open)))));
  coachBadgeNow("profile", d);
}

function coachProfileSide(d, skills) {
  const pct = d.total ? Math.round(100 * d.done / d.total) : 0;
  const gaps = skills?.skills ? skills.skills.filter(s => !s.on_resume).slice(0, 6) : [];
  const strengths = skills?.skills ? skills.skills.filter(s => s.on_resume).sort((a, b) => b.count - a.count).slice(0, 5) : [];
  const chips = (list, cls) => h("div", { class: "chips" }, list.map(s =>
    h("span", { class: "chip " + cls, title: `Asked for in ${s.count} of ${s.of} matching jobs` }, s.name, h("small", {}, ` ${s.count}`))));
  return h("div", {},
    h("div", { class: "panel coach-progress" },
      h("div", { class: "coach-ring small", style: `--p:${pct}`, role: "img", "aria-label": `${d.done} of ${d.total} done` },
        h("b", {}, d.done), h("small", {}, `of ${d.total}`)),
      h("div", {}, h("b", {}, d.done === d.total ? plain("All done! 🎉") : d.done ? "Nice momentum" : "Start anywhere"),
        h("p", { class: "small muted" }, d.done === d.total ? "Check back now and then: a profile stays fresh when it's kept current."
          : "Each tick takes a few minutes. Skip any that don't fit you."))),
    panel(h("span", { class: "coach-ph" }, icon("target", 14), "Show these, if they're true of you"),
      skills === null ? h("p", { class: "small muted" }, busyNote("Reading what your jobs ask for…"))
      : skills.failed ? h("p", { class: "small muted" }, "Couldn't read your jobs' skills just now.")
      : gaps.length ? [chips(gaps, "gap"), h("p", { class: "small muted" }, "The skills your matching jobs ask for most that your resume doesn't show yet.")]
      : h("p", { class: "small muted" }, skills.jobs ? "Your resume shows what your jobs ask for most. 💪" : "Check for new jobs and I'll suggest what to show.")),
    strengths.length ? panel(h("span", { class: "coach-ph" }, icon("star", 14), "Your strengths to feature"), chips(strengths, "hit"),
      h("p", { class: "small muted" }, "Already on your resume and asked for often: lead your headline and skills list with them.")) : null,
    h("p", { class: "small muted coach-private" }, icon("lock", 13),
      h("span", {}, "jobwatch never opens LinkedIn or GitHub. Your ticks are kept on this computer only.")));
}

function coachGroup(g, gi, d, open) {
  const done = g.items.filter(i => i.done).length;
  const items = g.items.map(i => ({ title: i.title, icon: i.done ? "check" : g.icon, color: COACH_GROUP_TONES[g.id], says: i.how,
    state: i.done ? "pass" : "fix", why: i.why }));
  return h("section", { class: "card coach-group", style: `--c: var(${COACH_GROUP_TONES[g.id] || "--accent"}); --i:${gi}` },
    h("div", { class: "cg-head" }, h("span", { class: "ci-ico" }, icon(g.icon, 20)),
      h("div", {}, h("h3", {}, g.title), h("p", { class: "small muted" }, g.blurb)),
      h("span", { class: "cg-count", "data-done": String(done === g.items.length) }, `${done} of ${g.items.length}`)),
    h("ul", { class: "coach-items" }, g.items.map((it, n) => coachItem(it, () => open(items, n), d))));
}

function coachItem(it, read, d) {
  const box = h("button", { class: "coach-tick", type: "button", role: "checkbox", "aria-checked": String(!!it.done),
    "aria-label": it.title, title: it.done ? `Done on ${fmtDay(it.done, localDay(new Date().toISOString()))}. Click to untick.` : "Tick when it's done" },
  icon("check", 16));
  box.onclick = async () => {
    const want = !it.done;
    box.setAttribute("aria-checked", String(want));  // at once; put back if the save fails
    box.disabled = true;
    try {
      const got = await api("/api/coaching/profile", { id: it.id, done: want });
      memo.set("/api/coaching/profile", { data: got, json: JSON.stringify(got) });
      if (want && !REDUCED) confetti(box, { count: got.done === got.total ? 90 : 18, power: got.done === got.total ? .9 : .35 });
      if (want && got.done === got.total) toast(plain("Profile checklist complete! 🎉"), null, "win");
      if (tab === "coaching" && coachView.section === "profile") drawCoachProfile(got, memo.get("/api/skills")?.data || null,
        document.querySelector("main .pagehead.pip-head"), document.querySelector("main .coach-nav"));
      document.querySelector(`.coach-tick[aria-label="${CSS.escape(it.title)}"]`)?.focus();
    } catch (e) {
      box.setAttribute("aria-checked", String(!want));
      box.disabled = false;
      box.closest("li")?.append(h("div", { class: "small error", role: "alert" }, e.message));
    }
  };
  return h("li", { class: "coach-item", "data-done": String(!!it.done) }, box,
    h("div", { class: "ci-body" }, h("b", {}, coachText(it.title, d.terms)), h("span", { class: "small muted" }, coachText(it.how, d.terms))),
    h("button", { class: "btn ghost cc-more", type: "button", onclick: read, "aria-label": `Why: ${it.title}` }, icon("bulb", 13), "Why"));
}
