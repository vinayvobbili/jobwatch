"use strict";
// -- Coaching > Roles: which kinds of role fit you (rolefit.py). Your scored jobs grouped by kind of role, each a
// glossy card: its average fit in a ring, how many are strong fits, the middle of the pay their postings list, the gaps
// their scores found most, and the best-fitting jobs. Every number comes from the scores already stored; only the
// naming of kinds may ask a model (once per title), and the chip at the top says who named them. Group again names
// them afresh.
const ROLE_TONES = ["--tip-teal", "--tip-violet", "--tip-sky", "--tip-orange", "--tip-rose", "--tip-indigo", "--tip-green"];

async function renderCoachRoles(ctx, head, nav) {
  const skeleton = layout([skelPanel(), skelPanel()], skelCards(4));
  await dataTab(ctx, "/api/coaching/roles", { what: "how your roles fit", kind: "coaching-roles", head, bar: nav, skeleton,
    draw: d => drawCoachRoles(d, head, nav) });
}

function drawCoachRoles(d, head, nav) {
  memo.set("/api/coaching/roles", { data: d, json: JSON.stringify(d) });
  const told = d.kinds.filter(k => k.jobs >= 3), few = d.kinds.filter(k => k.jobs < 3);
  const best = told[0] || d.kinds[0];
  head.pipSay({ section: "roles", jobs: d.jobs, best: best?.name, strong: best && best.average >= d.strong_at });
  const intro = coachIntro("roles", "Which roles fit you",
    d.jobs ? `Your ${d.jobs} scored jobs, grouped by kind of role: how well each fits your resume, what it pays and what holds you back.`
      : "How well each kind of role fits your resume, once some jobs are scored.", d.jobs ? rolesReader(d, head, nav) : null);
  if (!d.jobs) {
    put(head, nav, intro, livelyEmpty("studying", "No scored jobs yet",
      "Once a few jobs have fit scores, I'll group them by kind of role and show which kinds fit you best.",
      h("button", { class: "btn primary", type: "button", onclick: () => go("today") }, icon("search", 14), "Find jobs on Today")));
    return coachBadgeNow("roles", d);
  }
  put(head, nav, intro, layout(rolesSide(d, best),
    h("div", {},
      told.length ? h("div", { class: "role-kinds" }, told.map((k, i) => roleCard(k, i, d))) : null,
      few.length ? h("div", {}, section("Too few jobs to tell yet", few.length),
        h("div", { class: "role-kinds few" }, few.map((k, i) => roleCard(k, told.length + i, d)))) : null)));
  coachBadgeNow("roles", d);
}

// Who named the kinds (a model, title patterns, or both), and Group again.
function rolesReader(d, head, nav) {
  const ai = d.reader.kind === "ai", mixed = d.reader.kind === "mixed";
  const by = d.reader.by ? ` (${d.reader.by})` : "";
  const chip = h("span", { class: "coach-chip" + (ai || mixed ? " ai" : ""), title: ai || mixed
    ? `Your AI${by} named the kinds of role from your job titles (only the titles were sent)${mixed ? "; title patterns named the newest" : ""}. The numbers come from your stored scores.`
    : "Title patterns named the kinds of role. Set up AI in Settings for kinds named from your own titles." },
  ai || mixed ? icon("sparkle", 12) : icon("filter", 12), ai ? "Grouped by AI" : mixed ? "Mostly grouped by AI" : "Grouped by title patterns");
  const again = h("button", { class: "btn coach-again", type: "button", title: "Name the kinds of role afresh" }, icon("refresh", 14), "Group again");
  again.onclick = async () => {
    const label = [...again.childNodes];
    again.disabled = true;
    const stop = buttonBusy(again, "Grouping…", { usual: "coach-roles" });
    try {
      const got = await api("/api/coaching/roles", {});
      stop(true);
      if (tab === "coaching" && coachView.section === "roles") drawCoachRoles(got, head, nav);
    } catch (e) {
      stop();
      again.replaceChildren(...label);
      again.disabled = false;
      again.after(h("span", { class: "small error coach-err", role: "alert" }, e.message));
    }
  };
  return h("div", { class: "row roles-acts" }, chip, again);
}

function rolesSide(d, best) {
  const strong = d.kinds.reduce((n, k) => n + k.strong, 0);
  return h("div", {},
    hero([[d.kinds.length, "kinds of role"], [strong, "strong fits", "lead", `Jobs scored ${d.strong_at} or more`]]),
    best ? h("div", { class: "panel role-best", style: `--c: var(${ROLE_TONES[0]})` },
      h("span", { class: "coach-ph" }, icon("star", 14), "Your best fit"),
      h("b", {}, best.name),
      h("p", { class: "small muted" }, `Averages ${best.average} across ${best.jobs} job${best.jobs === 1 ? "" : "s"}`,
        best.pay ? `, typically ${best.pay.span}.` : ".")) : null,
    panel(h("span", { class: "coach-ph" }, icon("info", 14), "How it's worked out"),
      h("ul", { class: "coach-list small" },
        h("li", {}, "Fit: the average of the fit scores you already have. Nothing is scored again."),
        h("li", {}, "Pay: the middle of the ranges the postings list, where they list one."),
        h("li", {}, "Gaps: what those scores found missing most often."))),
    h("p", { class: "small muted coach-private" }, icon("lock", 13),
      h("span", {}, "Only your job titles go to your AI, to name the kinds. Your resume and scores stay here.")));
}

// One stat tile: an icon and its label over the value.
const roleStat = (ico, label, value, tip, extra) => h("div", { class: "rk2-stat", title: tip },
  h("span", { class: "rk2-top" }, h("span", { class: "rk2-ico" }, icon(ico, 12)), h("small", {}, label)), h("b", {}, value), extra);

function roleCard(k, i, d) {
  const tone = ROLE_TONES[i % ROLE_TONES.length];
  const pct = Math.round(100 * k.strong / k.jobs);
  return h("section", { class: "card role-kind", style: `--c: var(${tone}); --i:${i}` },
    h("div", { class: "rk2-head" },
      h("div", {}, h("h3", {}, k.name), h("p", { class: "small muted" },
        `${k.jobs} scored job${k.jobs === 1 ? "" : "s"}` + (k.titles > 1 ? ` · ${k.titles} titles` : ""))),
      h("div", { class: `ring ${fitClass(k.average)}`, style: `--p:${k.average}`, title: `${fitWord(k.average)}: the average of ${k.jobs} scores` },
        h("span", { role: "img", "aria-label": `Average fit ${k.average} out of 100` }, k.average))),
    h("div", { class: "rk2-stats" },
      roleStat("target", "Strong fits", `${k.strong} of ${k.jobs}`, `Scored ${d.strong_at} or more`,
        h("span", { class: "rk2-bar", "aria-hidden": "true" }, h("i", { style: `width:${pct}%` }))),
      roleStat("dollar", k.pay ? `Typical pay · ${k.pay.jobs}` : "Pay", k.pay ? k.pay.span : "Not listed",
        k.pay ? `The middle of the ${k.pay.jobs} posted range${k.pay.jobs === 1 ? "" : "s"}` : "None of these postings lists pay"),
      roleStat("trendup", "Best fit", k.best, "The best score of the kind")),
    k.gaps.length ? h("div", { class: "rk2-gaps" }, h("span", { class: "rk2-label" }, icon("alert", 12), "Main gaps"),
      h("div", { class: "chips" }, k.gaps.map(g => h("span", { class: "chip gap", title: `Missing in ${g.jobs} of these jobs' scores` },
        g.name, h("small", {}, ` ${g.jobs}`))))) : h("p", { class: "small muted rk2-gaps" }, plain("No gaps found in these scores. 💪")),
    h("div", { class: "rk2-jobs" }, h("span", { class: "rk2-label" }, icon("briefcase", 12), "Best matches"),
      h("ul", {}, k.examples.map(j => h("li", {},
        h("button", { class: "rk2-job", type: "button", title: "Open this job", onclick: () => openDetails(j.key) },
          h("span", { class: `rk2-score ${fitClass(j.score)}` }, j.score), h("span", { class: "rk2-title" }, j.title),
          h("span", { class: "small muted" }, j.company)))))),
    k.gaps.length ? h("a", { href: "#coaching/skills", class: "small cc-link rk2-more", onclick: e => { e.preventDefault(); coachGo("skills"); } },
      "Practice projects for these gaps in Skills →") : null);
}
