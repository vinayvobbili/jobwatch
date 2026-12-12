"use strict";
// Insights' race card: a bar chart race. Running totals per week (insightsrace.py) for each board or source, kind of
// work or company, the top INS_RACE_TOP shown, bars growing and overtaking each other week by week. It opens on the
// last week's standings; Replay plays it from the first week. Play or pause, restart, a scrubber and a speed. Under
// reduced motion (the computer's setting, or Settings' animations off) nothing moves: the scrubber and the step
// buttons go week by week. The tab's date range picks the applications, so the race follows it.
const INS_RACE_STEP_MS = 1000;  // one week at 1×
const INS_RACE_ROW = 40;  // px per bar's lane
const INS_RACE_SPEEDS = [0.5, 1, 2, 4];
const INS_RACE_NAMES = 8;  // applications named in a bar's tooltip
const INS_RACE_MIN_WEEKS = 3, INS_RACE_MIN_GROUPS = 2;
// a colour per group, kept by its place in the final standings, so a bar keeps its colour as it moves
const INS_RACE_COLORS = ["var(--accent)", "var(--ins-reached)", "var(--s-interviewing)", "var(--ins-open)", "var(--accent-2)",
  "var(--ins-unseen)", "#0891b2", "#db2777", "#65a30d", "#64748b"];
// how many bars are shown: the picked Top, else the data's default (8)
const insRaceTop = race => race.tops.includes(Number(insRaceView.top)) ? Number(insRaceView.top) : race.show;
const insRaceView = { what: remembered("insights.race.what", "applied"), by: remembered("insights.race.by", "found"),
  top: remembered("insights.race.top", "8"),
  speed: Number(remembered("insights.race.speed", "1")) || 1 };
const insRaceStill = () => stillQuery.matches || document.documentElement.dataset.animations === "off";
const INS_RACE_ICONS = { found: "search", domain: "briefcase", company: "building" };  // beside each bar's name
// Plays a one-shot CSS animation (a class) again on an element that already has it.
const insRaceReplay = (el, cls) => { el.classList.remove(cls); void el.offsetWidth; el.classList.add(cls); };
const insRaceWeek = day => { const [y, m, d] = day.split("-").map(Number); return [`${MONTHS[m - 1]} ${d}`, String(y)]; };

function insRace(race) {
  const card = h("div", { class: "panel ins-race" });
  const draw = () => fill(card, insRaceBody(race, card, draw));
  draw();
  return card;
}

// A row of chips that picks one of `items` ({id, label}) into insRaceView[key].
function insRaceChips(items, key, label, redraw, hover = null) {
  return h("div", { class: "datebar-chips", role: "group", "aria-label": label }, items.map(it => h("button", { type: "button",
    class: "datebar-chip", "aria-pressed": String(insRaceView[key] === it.id), title: hover ? hover(it) : null,
    onclick: () => { insRaceView[key] = it.id; remember("insights.race." + key, it.id); redraw(); } }, it.label)));
}

function insRaceBody(race, card, redraw) {
  const what = race.counts.some(c => c.id === insRaceView.what) ? insRaceView.what : race.counts[0].id;
  const by = race.groups.some(g => g.id === insRaceView.by) ? insRaceView.by : race.groups[0].id;
  const series = race.series[what][by], weeks = race.weeks;
  const groupLabel = race.groups.find(g => g.id === by).label, countLabel = race.counts.find(c => c.id === what).label;
  const head = h("div", { class: "ins-race-head" },
    h("div", { class: "ins-race-title" }, h("i", { class: "ins-race-ic" }, icon("trendup", 17)),
      h("div", {}, h("h4", {}, "Who leads, week by week"),
        h("div", { class: "ins-race-sub" }, "Your boards, kinds of work or companies racing to the top, one week at a time."),
        weeks.length ? h("div", { class: "ins-race-sub run" }, h("b", {}, "Running totals:"),
          ` each bar is everything so far, from ${insRaceWeek(weeks[0])[0]} through the week shown.`) : null)),
    h("div", { class: "ins-race-picks" },
      h("span", { class: "ins-race-lbl" }, "Count"),
      insRaceChips(race.counts, "what", "What is counted", redraw, it => `${it.label}, running total`),
      h("span", { class: "ins-race-lbl" }, "By"), insRaceChips(race.groups, "by", "How it is grouped", redraw),
      h("span", { class: "ins-race-lbl" }, "Top"),
      insRaceChips(race.tops.map(t => ({ id: String(t), label: String(t) })), "top", "How many bars to show", redraw,
        it => `Show the top ${it.label} bars; the rest are combined in Others`)));
  if (weeks.length < INS_RACE_MIN_WEEKS || series.length < INS_RACE_MIN_GROUPS) {
    const why = weeks.length < INS_RACE_MIN_WEEKS
      ? `It needs applications across at least ${INS_RACE_MIN_WEEKS} weeks; these dates cover ${insPlural(weeks.length, "week")}.`
      : series.length ? `Only one ${groupLabel.toLowerCase()} so far (${series[0].name}): a race needs two.`
        : `Nothing counted as “${countLabel.toLowerCase()}” in these dates yet.`;
    return [head, h("div", { class: "ins-race-few" }, pipHidden() ? h("i", { class: "ins-race-ic" }, icon("flag", 18)) : mascot("curious", 76),
      h("div", {}, h("b", {}, "Not much of a race yet"), h("p", {}, why + " Try another grouping or a wider date range, " +
        "or come back once a few more weeks are in."))), null];
  }
  return [head, ...insRaceStage(race, series, card, { what, by, groupLabel })];
}

// The stage (bars and the big week) and its controls.
function insRaceStage(race, series, card, { what, by, groupLabel }) {
  const weeks = race.weeks, top = insRaceTop(race), last = weeks.length - 1, still = insRaceStill();
  const rest = race.rest[what][by], restGroups = insRaceRestGroups(rest, weeks.length);
  const hasOthers = series.length > top || restGroups.length > 0;
  const color = new Map(series.map((s, i) => [s.name, INS_RACE_COLORS[i % INS_RACE_COLORS.length]]));
  const bars = series.map((s, i) => {
    const n = h("span", { class: "ins-race-n" }, "0"), track = h("span", { class: "ins-race-track" }, h("span", { class: "ins-race-fill" }), n);
    const el = h("div", { class: "ins-race-bar", style: `--c:${color.get(s.name)};--i:${i}` },
      h("span", { class: "ins-race-name", title: s.name }, h("span", {}, s.name), icon(INS_RACE_ICONS[by] || "flag", 14)), track);
    return { s, el, n, track, shown: 0 };
  });
  // Others: the last row, never ranked against the named bars; its count per week is worked out below
  const othersN = new Array(weeks.length).fill(0);
  const other = (() => {
    const n = h("span", { class: "ins-race-n" }, "0"), track = h("span", { class: "ins-race-track" }, h("span", { class: "ins-race-fill" }), n);
    const el = h("div", { class: "ins-race-bar other", style: "--i:" + series.length },
      h("span", { class: "ins-race-name", title: "Everything outside the bars shown" }, h("span", {}, "Others"), icon("layers", 14)), track);
    return { s: { name: "Others", n: othersN }, el, n, track, shown: 0 };
  })();
  const rankAt = i => bars.filter(b => b.s.n[i] > 0).sort((x, y) => y.s.n[i] - x.s.n[i] || x.s.name.localeCompare(y.s.name)).slice(0, top);
  const othersAt = weeks.map((_, i) => insRaceOthersAt(i, rankAt(i), bars, restGroups, rest.total));
  othersAt.forEach((o, i) => { othersN[i] = o.v; });
  const all = hasOthers ? [...bars, other] : bars;  // everything drawn on the stage
  // Pip cheers whoever leads (a trophy when Pip is hidden in Settings), and hops when the lead changes hands
  const cheer = h("span", { class: "ins-race-cheer", title: "In the lead" },
    pipHidden() ? icon("award", 18) : mascot("cheering", 34, "16 18 128 112"));
  let leader = null;
  const weekBig = h("b", {}, ""), weekSmall = h("small", {}, ""), caption = h("span", {});
  const stage = h("div", { class: "ins-race-stage" + (still ? " still" : ""), role: "img", style: `height:${(Math.max(4, Math.min(top, series.length)) + (hasOthers ? 1 : 0)) * INS_RACE_ROW + 8}px` },
    h("div", { class: "ins-race-week", "aria-hidden": "true" }, h("span", {}, "Week of"), weekBig, weekSmall,
      h("em", {}, "running total through this week")), all.map(b => b.el));
  const scrub = h("input", { type: "range", min: "0", max: String(last), step: "1", "aria-label": "Week" });
  let at = last, timer = 0, playing = false, tween = 0;
  const stepMs = () => INS_RACE_STEP_MS / insRaceView.speed;

  // a bar's tooltip: its count for the week on show, and the newest applications behind it (the company's roles when
  // grouped by company); insights-tip.js
  const tip = h("div", { class: "ins-race-tip", role: "tooltip", hidden: true });
  let said = "";
  for (const b of bars) {
    b.el.addEventListener("pointermove", e => {
      if (b.el.getAttribute("aria-hidden") === "true") return void (tip.hidden = true);
      const n = b.s.n[at], key = `${b.s.name}|${at}`;
      if (said !== key) {
        const who = b.s.who.filter(([w]) => w <= at).reverse().slice(0, INS_RACE_NAMES).map(([, company, title]) => [company, title]);
        const week = n - (at ? b.s.n[at - 1] : 0);  // the running total is cumulative: this week's own is the step
        insTipFill(tip, `${b.s.name}: ${n} so far`, who, n, by === "company", false, `${week} this week`);
        said = key;
      }
      insTipPlace(tip, card.getBoundingClientRect(), e.clientX, e.clientY);
    });
    b.el.addEventListener("pointerleave", () => { tip.hidden = true; });
  }
  // Others' tooltip: how many groups it combines and its count so far, then the newest of them with their counts
  other.el.addEventListener("pointermove", e => {
    if (other.el.getAttribute("aria-hidden") === "true") return void (tip.hidden = true);
    const o = othersAt[at], key = `others|${at}`;
    if (said !== key) {
      const names = o.members.slice(0, INS_RACE_NAMES).map(m => [m.name, String(m.n)]);
      insTipFill(tip, `Others: ${o.members.length} ${insRaceNoun(by, o.members.length)}, ${o.v} so far`, names, o.members.length, false, false);
      said = key;
    }
    insTipPlace(tip, card.getBoundingClientRect(), e.clientX, e.clientY);
  });
  other.el.addEventListener("pointerleave", () => { tip.hidden = true; });

  const show = (i, animate) => {
    at = i;
    scrub.value = String(i);
    const ranked = rankAt(i), o = othersAt[i];
    // one scale for the named bars and Others, strictly proportional (the CSS keeps a nonzero bar 3 px wide)
    const most = Math.max(1, ranked.length ? ranked[0].s.n[i] : 1, o.v);
    stage.style.setProperty("--race-ms", animate ? `${Math.round(stepMs() * .9)}ms` : "0ms");
    for (const b of bars) {
      const rank = ranked.indexOf(b), v = b.s.n[i];
      b.el.style.transform = `translateY(${(rank < 0 ? top : rank) * INS_RACE_ROW}px)`;
      b.el.style.opacity = rank < 0 ? "0" : "1";
      b.el.style.setProperty("--w", String(v / most));
      b.el.setAttribute("aria-hidden", rank < 0 ? "true" : "false");
    }
    // Others is always the row after the last named bar; with nothing outside the bars it is not drawn
    other.el.style.transform = `translateY(${ranked.length * INS_RACE_ROW}px)`;
    other.el.style.opacity = o.v > 0 ? "1" : "0";
    other.el.style.setProperty("--w", String(o.v / most));
    other.el.setAttribute("aria-hidden", o.v > 0 ? "false" : "true");
    const groupsNow = ranked.length + o.members.length, nouns = insRaceNoun(by, groupsNow);
    const bigger = INS_RACE_TOPS.find(t => t > top);  // a larger Top, when Others outweighs every named bar
    fill(caption, o.v > 0 ? `Showing the top ${ranked.length} of ${groupsNow} ${nouns}; Others combines the other ${o.members.length}.` +
        (ranked.length && o.v > ranked[0].s.n[i] && bigger ? ` Others is bigger than any named bar: Top ${bigger} shows more of them.` : "")
      : `Showing all ${groupsNow} ${nouns}.`);
    const lead = ranked[0] || null;
    if (lead) lead.track.append(cheer);
    for (const b of bars) b.el.classList.toggle("lead", b === lead);
    if (lead !== leader && leader && animate) insRaceReplay(cheer, "hop");
    leader = lead;
    const [day, year] = insRaceWeek(weeks[i]);
    if (animate && weekBig.textContent !== day) insRaceReplay(weekBig.parentElement, "tick");
    weekBig.textContent = day;
    weekSmall.textContent = `${year} · week ${i + 1} of ${weeks.length}`;
    stage.setAttribute("aria-label", `${groupLabel}, running total through the week of ${day}, ${year}: ` +
      [...ranked.map(b => `${b.s.name} ${b.s.n[i]}`), ...(o.v > 0 ? [`Others ${o.v}`] : [])].join(", "));
    countTo(animate);
  };
  // the counts on the bars run up with them while playing; otherwise they jump
  const countTo = animate => {
    cancelAnimationFrame(tween);
    const from = all.map(b => b.shown), start = performance.now(), ms = stepMs() * .9;
    const frame = now => {
      const k = animate ? Math.min(1, (now - start) / ms) : 1;
      all.forEach((b, j) => { b.shown = Math.round(from[j] + (b.s.n[at] - from[j]) * k); b.n.textContent = String(b.shown); });
      if (k < 1 && card.isConnected) tween = requestAnimationFrame(frame);
    };
    frame(start);
  };

  const ctl = (ic, label, tip) => h("button", { type: "button", class: "btn ins-race-btn", title: tip }, icon(ic, 15), h("span", {}, label));
  const playBtn = ctl("play", "Replay", "Play the race from the first week"), restart = ctl("refresh", "Restart", "Back to the first week and play");
  playBtn.classList.add("primary");
  const setPlay = () => {
    const [ic, label] = playing ? ["pause", "Pause"] : at >= last ? ["play", "Replay"] : ["play", "Play"];
    fill(playBtn, icon(ic, 15), h("span", {}, label));
    playBtn.setAttribute("aria-pressed", String(playing));
  };
  const stop = () => { clearTimeout(timer); playing = false; setPlay(); };
  const tick = () => {
    if (!card.isConnected) return stop();
    if (at >= last) return stop();
    show(at + 1, true);
    if (at >= last) return stop();
    timer = setTimeout(tick, stepMs());
  };
  const play = () => {
    if (at >= last) show(0, false);
    playing = true; setPlay();
    timer = setTimeout(tick, Math.min(400, stepMs()));
  };
  playBtn.onclick = () => playing ? stop() : play();
  restart.onclick = () => { stop(); show(0, false); play(); };
  scrub.oninput = () => { stop(); show(Number(scrub.value), !still); };
  const speed = h("select", { "aria-label": "Speed", title: "How fast the weeks go by" },
    INS_RACE_SPEEDS.map(s => h("option", { value: String(s) }, `${s}×`)));
  speed.value = String(insRaceView.speed);
  speed.onchange = () => { insRaceView.speed = Number(speed.value) || 1; remember("insights.race.speed", speed.value); };
  const stepBtn = (d, ic, tip) => h("button", { type: "button", class: "btn ins-race-btn", title: tip, "aria-label": tip,
    onclick: () => show(Math.max(0, Math.min(last, at + d)), false) }, icon(ic, 15));
  const back = stepBtn(-1, "chevron", "Week before"), next = stepBtn(1, "chevron", "Week after");
  back.classList.add("flip");
  const controls = h("div", { class: "ins-race-ctl" },
    still ? [back, next] : [playBtn, restart],
    h("label", { class: "ins-race-scrub" }, h("span", { class: "small muted" }, insRaceWeek(weeks[0]).join(", ")), scrub,
      h("span", { class: "small muted" }, insRaceWeek(weeks[last]).join(", "))),
    still ? null : h("label", { class: "ins-race-speed" }, h("span", { class: "small muted" }, "Speed"), speed));
  const left = race.left_out[what][by];
  const note = h("p", { class: "ins-note" }, "Running totals by the week applied. ", caption,
    (left ? ` ${insPlural(left, "application")} with no ${groupLabel.toLowerCase()} recorded ${left === 1 ? "is" : "are"} left out.` : "") +
    (still ? " Motion is reduced, so the scrubber steps week by week." : ""));
  show(last, false);
  setPlay();
  return [stage, controls, note, tip];
}
