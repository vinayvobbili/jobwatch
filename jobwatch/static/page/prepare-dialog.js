"use strict";
// "Prepare" ("Review" once the job has a resume built): what can be made for one job before applying. The card has the
// button alone; it starts nothing and opens a dialog (openPrepare) that lists each action with where it stands, holds
// each step's result (the resume, the keyword check, the cover letter to edit), and is the only place work starts. A
// step that can't run (resume-kit isn't set up, no model, no posting text) says why in its own row, and the steps after
// it still run. What a list of cards must not hide, the button carries as a dot (prepState): ready, how many results
// need a decision, or failed. The same job object gets the same button back when its card is drawn again (a re-sort, a
// score arriving); so does a job whose work is still running, and a letter being edited is never lost to a redraw.
const prepared = new WeakMap();
let preparedHeard = null;  // preparedHeard(key): the open Quick apply reads again what is ready for that job
const PREP_RUNNING = new Map();  // job key -> that job's button, while a step of it runs
const PREP_EDITS = new Map();    // job key -> its cover letter panel, kept while it holds an unsaved edit
const PREP_FAILED = new Map();   // job key -> {step: why it failed}, since the page loaded (only successes are saved)
const PREP_WORDS = { tailor: "resume", ats: "ATS check", gate: "ready bar", cover: "cover letter", score: "resume score",
  check: "final check" };
const PREP_NO_RESUME = "The resume failed.";  // why a resume score asked for alongside a failed build wasn't started
// How long a step takes: this browser's last runs of it, else what to expect the first time.
const PREP_USUAL = { tailor: "a few seconds", ats: "a few seconds", cover: "a minute or two (the local model)",
  score: "10 minutes or more, in the background", check: "a minute or two (one model call and a rebuild)" };
function prepTakes(step) {
  const s = step === "score" ? null : usualSeconds(`prep-${step}`);
  if (s != null) return `Usually about ${elapsedWords(Math.max(s, 1))}.`;
  const usual = `Takes ${PREP_USUAL[step]}.`;
  return step === "cover" ? orderText(usual, () => "Takes a minute or two.") : usual;
}
const firstSentence = t => {
  const s = String(t || "").replace(/\s+/g, " ").trim(), m = s.match(/^.*?[.!?](?=\s|$)/);
  const one = m ? m[0] : s;
  return one.length > 140 ? one.slice(0, 137).trimEnd() + "…" : one;
};
// What the button says about the job without opening anything: {tone: "ok" | "warn" | "bad" | "", asks: how many
// results need a decision, lines: one per result, the ones to act on first}. From what is saved with the job and how
// the runs since the page loaded ended (`ran`: step -> {state, text, detail}).
function prepState(job, ran) {
  const failed = PREP_FAILED.get(job.key) || {}, saved = job.prepare || {}, bad = [], asks = [], fine = [];
  const claims = n => `${n} claim${n === 1 ? "" : "s"} to check against your resume`;
  for (const id of ["tailor", "ats", "cover", "check", "score"]) {
    const r = ran[id];
    if (id === "check" && !failed[id]) {
      const n = saved.check?.counts;
      if (n?.open) asks.push(`Final check: ${n.open} to look at beside the resume and the letter`);
      else if (n) fine.push("Final check: nothing left to look at");
      continue;
    }
    if (failed[id]) {
      (r?.state === "skip" ? asks : bad).push(`${r?.text || `${PREP_WORDS[id]} failed`}: ${firstSentence(failed[id])}`);
    } else if (id === "tailor") {
      const name = job.resume || saved.resume?.name;
      if (saved.resume?.auto_draft) asks.push("Resume not ready: approve or edit its headline and summary in Review");
      else if (r?.state === "warn" && !/^Not ready to send/.test(r.detail || "")) {
        asks.push(`Resume needs a look: ${firstSentence(r.detail)}`);
      } else if (name) fine.push(`Resume: ${name}`);
    } else if (id === "ats" && saved.ats && saved.ats.tailored !== false) {
      const a = saved.ats, f = a.score == null ? null : atsFigures(a);
      const why = [a.older ? "the posting or the resume changed since" : "", f?.todo ? `${f.todo} missing to decide on` : "",
        f?.short ? `${f.short} hard requirement${f.short === 1 ? "" : "s"} short` : "", a.checks?.length ? "the file needs a look" : ""]
        .filter(Boolean).join(", ");
      (why ? asks : fine).push(`ATS check: ${why || "nothing to decide"}`);
    } else if (id === "cover") {
      const c = saved.cover;
      if (r?.state === "warn") asks.push(`${r.text}: ${firstSentence(r.detail)}`);
      else if (r?.state === "ok") fine.push(r.text);
      else if (c) (c.flags ? asks : fine).push(`Cover letter v${c.version}${c.flags ? `: ${claims(c.flags)}` : ""}`);
    } else if (id === "score" && r?.state === "err") bad.push(`Resume score failed: ${firstSentence(r.detail)}`);
  }
  return { tone: bad.length ? "bad" : asks.length ? "warn" : fine.length ? "ok" : "", asks: asks.length,
    lines: [...bad, ...asks, ...fine] };
}
function prepareButton(job) {
  if (prepared.has(job)) return prepared.get(job);
  if (PREP_RUNNING.has(job.key)) { const made = PREP_RUNNING.get(job.key); prepared.set(job, made); return made; }
  const edited = PREP_EDITS.get(job.key);
  const steps = [["tailor", "Resume", tailorPanel(job)], ["ats", "ATS check", atsPanel(job)],
    ["cover", "Cover letter", edited?.dirty() ? edited : coverPanel(job)], ["check", "Final check", checkPanel(job)]];
  for (const [, name, p] of steps) {
    p.el.setAttribute("role", "region");
    p.el.setAttribute("aria-label", `${name} result`);
  }
  const b = actButton("prepare", { class: "prepare-go", type: "button", "data-prep": job.key, "aria-haspopup": "dialog" });
  const status = h("span", { class: "sr-only", role: "status", "aria-live": "polite" });
  const box = h("span", { class: "prep-go-box" }, b, status);
  // What the dialog needs: the steps' panels, what is running, and how to start it. `watch` is the open dialog's redraw.
  const ctl = { job, button: b, busy: null, watch: null, ran: {},
    panels: Object.fromEntries(steps.map(([id, , p]) => [id, p])),
    word: () => job.resume || job.prepare?.resume ? "Review" : "Prepare",
    mark: () => {
      if (ctl.busy) return;
      const word = ctl.word();
      let { tone, asks, lines } = prepState(job, ctl.ran);
      if (ctl.gate) { tone = "bad"; lines = [`Nothing built: ${ctl.gate.say}`, ...lines]; }
      b.replaceChildren(...actLabel("prepare", word), ...(tone
        ? [h("span", { class: "prep-dot", "data-state": tone, "aria-hidden": "true" }, tone === "ok" ? "✓" : tone === "bad" ? "!" : asks)]
        : []));
      b.dataset.tone = tone;
      // "no": preparing is the next step, so this button takes Apply's fill. Left unset when that can't be told (the
      // company page's cards, the second call not in yet) or there's nothing to build (no resume-kit, posting closed).
      if (job.can_tailor && !job.extraPending && closedState(job) !== "closed") {
        b.dataset.prepared = word === "Review" && !job.prepare?.resume?.auto_draft ? "yes" : "no";
      }
      b.title = [...lines, (word === "Review" ? "Opens what is prepared for this job: " : "Lists what can be prepared for this job: ") +
        "the tailored resume, the ATS keyword check, the resume score and an optional cover letter, each with where it stands. " +
        "Nothing starts until you press a button there."].join("\n");
      preparedHeard?.(job.key);
    } };
  b.mark = ctl.mark;
  // an approved or edited headline and summary: the button and the open dialog say so at once
  ctl.panels.tailor.changed = () => { ctl.mark(); if (!ctl.busy) ctl.watch?.(); };
  const failed = () => PREP_FAILED.get(job.key) || PREP_FAILED.set(job.key, {}).get(job.key);
  // Runs the steps asked for, in the order given; each says how it ended in the dialog and on the button's dot. The
  // resume score (`score`) is only started here: it runs by itself and records its result.
  ctl.run = async (ids, opts = {}) => {
    // a new resume or letter is read again by the final check before you review it
    if (ids.some(id => id === "tailor" || id === "cover") && !ids.includes("check")) {
      const at = ids.indexOf("score");
      ids = at < 0 ? [...ids, "check"] : [...ids.slice(0, at), "check", ...ids.slice(at)];
    }
    if (ctl.busy || !ids.length || !(await openGate(ctl, ids, opts))) return;
    ctl.busy = { ids, step: ids[0], since: Date.now() };
    PREP_RUNNING.set(job.key, prepared.get(job));
    b.classList.add("spin"); b.setAttribute("aria-busy", "true");  // while it runs, it says which step and how long
    b.title = "Working. Press to watch.";
    const done = [], ended = [];
    const tick = h("span", {});  // one clock for the whole run, moved to each step's label
    const stop = spinnerClock(tick, { say: "Preparing", owner: b, usual: ids.length > 2 ? "prepare" : null });
    for (const id of ids) {
      ctl.busy = { ids, step: id, since: Date.now() };
      const panel = ctl.panels[id], name = steps.find(([sid]) => sid === id)?.[1] || "Resume score";
      delete failed()[id];
      b.replaceChildren(icon("refresh", 14), `Preparing: ${PREP_WORDS[id]}… `, tick);
      ctl.watch?.();
      let state, text, detail;
      try {
        if (panel) [state, text, detail] = await panel.run(opts);
        else if (ended.includes("tailor:err")) [state, text, detail] = ["skip", "Resume score not started", PREP_NO_RESUME];
        else { await api("/api/resume-score", { key: job.key }); [state, text] = ["ok", "Resume score started"]; ctl.scoreStarted = Date.now(); }
      } catch (e) { [state, text, detail] = ["err", `${name} failed`, e.message]; }
      ctl.ran[id] = { state, text, detail };
      if (state === "err" || state === "skip") failed()[id] = detail || text;
      else {
        delete failed()[id];
        // a resume that builds now: the score held back for want of one is no longer a failure
        if (id === "tailor" && failed().score === PREP_NO_RESUME) { delete failed().score; delete ctl.ran.score; }
        if (panel) rememberUsual(`prep-${id}`, Math.round((Date.now() - ctl.busy.since) / 1000));
      }
      ended.push(`${id}:${state}`);
      done.push(text);
    }
    const clean = ended.every(e => e.endsWith(":ok"));
    stop(clean);  // a failed step's time isn't a usual one
    ctl.busy = null;
    PREP_RUNNING.delete(job.key);
    b.classList.remove("spin"); b.removeAttribute("aria-busy");
    ctl.mark();
    status.textContent = `Prepared: ${done.join(", ")}.`;
    toast(`✨ Prepared ${job.company}: ${done.join(", ")}. Review before you apply.`, null, clean ? "win" : "");
    ctl.watch?.();
  };
  b.onclick = () => openPrepare(ctl);
  // Saved results are drawn into the same panels a live run fills; none of this runs a step or reads a letter.
  for (const [, , panel] of steps) panel.restore?.();
  ctl.mark();
  box.ctl = ctl;  // the morning review opens this same dialog (prepare-many.js)
  prepared.set(job, box);
  return box;
}

// The Prepare dialog (Review, once the resume is built), headed by its job (jobHead): one row per action (resume, ATS
// check, resume score, cover letter) with what it does, where it stands, how long it takes, what it would replace and
// that step's own result, and "Do what's missing" for all that has no result or an outdated one (never a cover letter:
// few forms ask for one, so the extension drafts it when a form does; its own button here drafts one on request). Esc, the backdrop and Close shut it; work already started goes on, and the card's button says how
// it ends. `ctl` is prepareButton's: the job's panels, what is running, and run(). `review`: the morning review's
// place in the packets to step through (prepare-many.js), shown above the rows.
function openPrepare(ctl, review = null) {
  const { job } = ctl, key = job.key, back = document.activeElement;
  let state = null, error = "", timer = 0, gone = false, scoreWasRunning = false, unwatch = () => {};
  const shade = h("div", { class: "overlay story-shade prep-shade", style: "display:flex",
    onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog prep-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": ctl.word(), tabindex: "-1" });
  const body = h("div", { class: "sd-body" });
  // back from the application's tab: it may be marked applied by now (prepare-applied.js)
  const flow = prepAppliedFlow({ job, refresh: () => refresh(), redraw: () => draw() });
  const onReturn = () => { if (!document.hidden && state) flow.back(); };
  const onShut = () => { if (state) refresh(); };
  const close = (refocus = true) => {
    gone = true; clearTimeout(timer); flow.stop(); ctl.watch = null; unwatch();
    document.removeEventListener("visibilitychange", onReturn);
    window.removeEventListener("focus", onReturn);
    document.removeEventListener("jw-posting-closed", onShut);
    if (ctl.panels.cover.dirty()) PREP_EDITS.set(key, ctl.panels.cover); else PREP_EDITS.delete(key);
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (refocus) (back?.isConnected ? back : document.querySelector(`[data-prep="${CSS.escape(key)}"]`))?.focus();
  };
  const head = jobHead(job, ctl.word(), () => close());
  const keys = e => {
    if (document.querySelector(".ats-shade")) return;  // the dialog opened over this one answers first
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e);
  };
  const tone = h("select", { "aria-label": "Tone of the new letter" });
  const emphasis = h("input", { type: "text", "aria-label": "What the new letter leans on", maxlength: 300,
    placeholder: "Lean on… (optional)" });
  ctl.toneNow = () => tone.value;
  // "What should change?" under the resume and the letter (prepare-note.js), kept across redraws like the fields above
  const notes = { resume: prepNoteBox(ctl, "resume", () => refresh()), cover: prepNoteBox(ctl, "cover", () => refresh()) };
  // The score's state, the page's own start counted until the background run has said it is running.
  const scoring = () => state.score.running
    || (Date.now() - (ctl.scoreStarted || 0) < 15000 && !state.score.score && !state.score.error);
  const busyOn = id => ctl.busy?.step === id || (id === "score" && !!state && scoring());
  // What has no result, or an outdated one: the steps "Do what's missing" runs.
  const missing = () => {
    const s = state, ids = [], builds = s.can_tailor && !s.resume;
    if (builds) ids.push("tailor");
    if (builds || (s.resume && (!s.ats || s.ats.older))) ids.push("ats");  // never a check of the general resume
    if (builds || ((s.resume || s.cover) && (!s.check || s.check.older))) ids.push("check");
    if ((builds || (s.resume && !s.score.score)) && !scoring()) ids.push("score");
    return ids;
  };
  const clock = (id, since) => {
    const tick = h("span", {});
    spinnerClock(tick, { since, say: `Preparing the ${PREP_WORDS[id]}`, key: `prep:${key}:${id}` });
    return h("span", { class: "busy-note" }, h("span", { class: "busy-spin", "aria-hidden": "true" }),
      ctl.busy?.step === id ? "Working…" : "Running in the background…", " ", tick);
  };
  const runButton = (id, label, title, opts) => h("button", { class: "btn primary", type: "button", "data-run": id, title,
    disabled: !!ctl.busy || (id === "score" && scoring()), onclick: () => ctl.run([id], opts?.()) }, label);
  const openButton = (id, label, title, onclick) =>
    h("button", { class: "btn", type: "button", "data-open": id, title, onclick }, label);
  const row = (id, ico, name, what, [tone_, now], notes, controls, checked) => {
    const working = busyOn(id), why = !working && (PREP_FAILED.get(key) || {})[id], panel = ctl.panels[id]?.el;
    // a failure is said once, by the row; a panel with nothing but that same failure stays out
    const result = panel && (!why || panel.querySelector("textarea")) ? panel : null;
    const when = working ? { made: "", stale: "" } : preparedWhen(id, state);
    const shade = working ? "run" : why ? "bad" : when.stale && tone_ !== "review" ? "old" : tone_;
    return h("section", { class: "prep-act", "data-act": id, "data-tone": shade, "aria-label": name },
      h("div", { class: "pa-ico", "aria-hidden": "true" }, icon(ico, 20)),
      h("div", { class: "pa-main" },
        h("h3", {}, name),
        h("p", { class: "pa-what" }, what),
        h("p", { class: "pa-now" }, working ? clock(id, ctl.busy?.step === id ? ctl.busy.since
          : Date.parse(state.score.since || "") || ctl.scoreStarted) : h("span", { class: "pa-pill" }, now)),
        when.made ? h("p", { class: "pa-made muted small" }, icon("clock", 12), ` ${when.made}`) : null,
        when.stale ? h("p", { class: "pa-stale small" }, `⚠️ ${when.stale}`) : null,
        why ? h("p", { class: "pa-why" }, `Failed: ${why}`) : null,
        h("p", { class: "pa-notes muted small" }, notes.filter(Boolean).join(" "), " ", prepTakes(id)),
        h("div", { class: "row pa-controls" }, controls),
        checked || null,
        result));
  };
  const rows = () => {
    const s = state, r = s.resume, a = s.ats, c = s.cover, sc = s.score.score, old = s.score.older_score;
    const af = a && a.score != null && a.tailored !== false ? atsFigures(a) : null, held = r && s.resume_review?.auto_draft;
    return [
      row("tailor", "file", "Tailored resume",
        "resume-kit picks and orders your confirmed facts by what this posting asks for, and builds the PDF.",
        held ? ["review", `Built: ${r} · not ready: approve or edit its headline and summary below`]
          : r ? ["ok", `Built: ${r}`] : s.can_tailor ? ["none", "Not built: your general resume is used"] : ["off", "resume-kit isn't set up"],
        [!s.can_tailor ? "Tailoring needs resume-kit: set it up, then give its command in Settings > Applying (the button's tip " +
          "says how)." : r ?`Rebuilding replaces ${r} with a fresh build (the earlier PDF is moved aside, ` +
          "not deleted). Your edits to the version in resume-kit are kept; the ATS check and score then read older."
          : "Replaces nothing."],
        [runButton("tailor", r ? "Rebuild resume" : "Build resume", s.can_tailor ? "Build it with resume-kit" : s.tailor_setup),
          r ? openButton("tailor", "Open PDF", `Open ${r} in a new tab to review it`, () => openStored(key, r)) : null],
        [checkBlock(s.check, "resume"), s.can_tailor && r ? notes.resume : null]),
      row("ats", "search", "ATS check",
        "Which of the posting's keywords the resume's text shows, the way an applicant tracking system reads it.",
        !a ? ["none", "Not checked"] : a.score == null ? ["ok", "The posting names no keywords"]
          : a.tailored === false ? ["none", "General resume, not this job's. Build the resume first"]
          : [a.older ? "old" : fitClass(a.score) === "lo" ? "low" : "ok",
            `${af.found} of ${af.total} real keywords` + (af.todo ? ` · ${af.todo} to decide on` : "") +
            (a.older ? " · older" : "")],
        [a ? "A new check replaces this result." : "Replaces nothing.", r ? "" : "With no tailored resume it reads your general one."],
        [runButton("ats", a ? "Check again" : "Check keywords", "Read the resume and check it; nothing is changed"),
          af ? openButton("ats", "Keyword pass", "The missing keywords, and what to do about each: add one your facts show, " +
            "confirm one in your words, or mark it a gap or no requirement", () => openAts(key, a)) : null]),
      row("score", "gauge", "Resume score",
        "A screener's judgement of the built resume against the posting: a score and the must-haves it doesn't see.",
        sc ? ["ok", `Resume ${sc.score}/100 · ${sc.met} of ${sc.total} must-haves`]
          // with no resume kept here, a score is of a resume-kit version: nothing newer makes it an earlier build
          : old ? r ? ["old", `Resume ${old.score}/100 of an earlier build`]
            : ["ok", `Resume ${old.score}/100${old.version ? ` · resume-kit version ${old.version}` : ""}`]
          : s.score.error ? ["bad", s.score.error] : ["none", r ? "Not scored" : "Build the resume first"],
        [sc || old ? "A new score replaces the kept one." : "Replaces nothing.", "You can close this: it records itself."],
        [h("button", { class: "btn primary", type: "button", "data-run": "score",
          disabled: !!ctl.busy || (!r && !old) || scoring(), title: r || old ? "Start it in the background" : "Build the resume first",
          onclick: () => ctl.run(["score"]) }, sc || old ? "Score again" : "Score resume"),
          sc || old ? openButton("score", "What it says is missing", "Open the job's details",
            () => { close(false); openDetails(key); }) : null]),
      row("cover", "note", "Cover letter",
        orderText("Optional: the extension drafts one while it fills a form that asks for a letter. A draft from the " +
          "posting, your resume and stories, written by the local model. Nothing is sent.",
          i => "Optional: the extension drafts one while it fills a form that asks for a letter. A draft from the " +
            `posting, your resume and stories, written by the first of your llm.order that answers (${i.label}). No letter is sent.`),
        c ? ["ok", `v${c.version} · ${c.tone || "letter"} · ${c.words} words${c.edited ? " · edited by you" : ""}`] : ["none", "No draft"],
        [!c ? "Replaces nothing." : `A new draft is added as a new version and becomes the one shown; v${c.version}` +
          `${c.edited ? ", with your edits," : ""} stays saved as it is.`,
          ctl.panels.cover.dirty() ? "Your unsaved edit in the open letter is kept as a version first." : ""],
        [tone, emphasis, runButton("cover", c ? "Draft a new version" : "Draft a cover letter", "Draft with the tone and emphasis chosen",
          () => ({ tone: tone.value, emphasis: emphasis.value }))],
        [checkBlock(s.check, "cover"), c ? notes.cover : null]),
      row("check", "search", "Final check",
        "Reads the resume and the letter before you apply: duplicates, repeated phrases, page fill, keywords your facts " +
          "don't back, claims stronger than your facts, and what the posting asks for that is left off. It fixes what it " +
          "safely can in the resume and builds it again; the rest is listed beside each document.",
        checkNow(s.check),
        [s.check ? "A new check replaces this result." : "Replaces nothing.",
          "It never adds a fact you haven't confirmed; a letter is only read, never changed."],
        [runButton("check", s.check ? "Check both again" : "Check both", "Read both documents and fix what it safely can")])];
  };
  // The next step: the card's own Apply (applyButton: the application form in a new tab, the dialog and what's typed in
  // it left open). The filled, primary button once the package is ready; before that a quiet "Apply anyway" (a card
  // still offers Apply then) beside why. Gone, with the reason, where it can't work. `ready`: it is the next step.
  const applyNext = () => {
    const s = state, now = { ...job, ...s.job };
    const applied = APPLIED.includes(now.status);
    if (applied) return appliedFoot();
    const done = now.status === "skipped" ? "You skipped this job. Queue it again to apply." : "";
    const shut = ctl.gate?.state === "closed";  // just found closed: nothing to apply to, whatever the card said
    const b = done || shut ? null : applyButton(now, () => { flow.opened(); draw(); }), hold = jobHold(now.note);
    const waits = hold ? `This job is on hold: ${hold.text}` : ctl.busy?.step === "open" ? "Checking the job is still open first."
      : ctl.gate ? "jobwatch couldn't confirm it's still open: see above."
      : ctl.busy ? `Still preparing the ${PREP_WORDS[ctl.busy.step]}. Wait for it, or apply with what's saved so far.`
      : s.resume && s.resume_review?.auto_draft ? "The resume isn't ready: its headline and summary weren't written for this " +
        "job. Approve or edit them above. Apply anyway, and the extension won't attach it unless you tell it to."
      : !s.resume && s.can_tailor ? "No tailored resume yet. Build it above first." : "";
    const why = done || (!b ? (shut || closedState(now) === "closed" ? "The posting is closed: there's nothing to apply to."
      : "This job has no link to apply at.") : waits || `Ready: ${s.resume || "your general resume"}. ` +
      "The form opens in a new tab; you review it and submit it there." + (scoring() ? " No need to wait for the score." : ""));
    const ready = !!b && !waits && !flow.asking();
    if (flow.asking()) {
      return { ready: false, el: h("div", { class: "prep-next pn-ask", "data-ready": "ask", role: "group", "aria-label": "Next step" },
        h("div", { class: "pn-say" }, h("b", {}, "Did you submit it?"),
          h("span", { class: "small" }, "Yes records it as applied, as Mark applied does, with Undo. Not yet leaves it queued. " +
            "If the extension saw the Submit, it is recorded already.")), flow.buttons(), b) };
    }
    if (b) {
      b.dataset.open = "apply";  // a redraw gives it the focus back
      if (!ready) {
        b.classList.add("later");
        b.querySelector(".label").textContent = "Apply anyway";
        b.setAttribute("aria-label", "Apply anyway (opens the application form in a new tab)");
      }
    }
    return { ready, el: h("div", { class: "prep-next", "data-ready": ready ? "yes" : "no", role: "group", "aria-label": "Next step" },
      h("div", { class: "pn-say" }, h("b", {}, ready ? "Next: apply" : b ? (hold ? "On hold" : "Not ready to apply yet") : "Apply"),
        h("span", { class: "small" }, why)), done ? null : flow.buttons(), b) };
  };
  // Applied (the extension saw the Submit, or a click here): said, and in the morning review the next packet offered.
  const appliedFoot = () => {
    const more = review && review.at + 1 < review.n;
    return { ready: false, el: h("div", { class: "prep-next pn-applied", "data-ready": "applied", role: "group", "aria-label": "Next step" },
      h("div", { class: "pn-say" }, h("b", {}, icon("check", 15), " Applied"),
        h("span", { class: "small" }, "jobwatch has this job as applied: it has left Ready to Apply." +
          (more ? " On to the next packet when you're ready." : ""))),
      more ? h("button", { class: "btn primary", type: "button", "data-open": "next-packet",
        onclick: () => { close(false); review.go(1, true); } }, `Next: packet ${review.at + 2} of ${review.n}`) : null) };
  };
  const draw = () => {
    head.setLabel(ctl.word()); box.setAttribute("aria-label", ctl.word());
    const on = box.contains(document.activeElement) ? document.activeElement : null;
    const typed = on?.closest(".prep-act .tailor") || on?.matches(".prep-note :is(textarea, input)") ? [on, on.scrollTop] : null;  // moved to its new row: focus goes with it
    const again = on?.dataset.run ? `[data-run="${on.dataset.run}"]` : on?.dataset.open ? `[data-open="${on.dataset.open}"]` : "";
    if (!state) fill(body, error ? h("p", { class: "error" }, error) : loadingNote("Reading what's prepared…"));
    else {
      const ids = missing(), words = ids.map(id => PREP_WORDS[id]), next = applyNext();
      fill(body,
        review ? prepReviewBar(review, () => close(false)) : null,
        h("p", { class: "muted small" }, "Nothing starts until you press a button here. You review and you submit!"),
        error ? h("p", { class: "error" }, error) : null,
        openNotice(ctl, close),
        h("div", { class: "prep-all" },
          h("button", { class: next.ready ? "btn" : "btn primary", type: "button", "data-run": "all", disabled: !!ctl.busy || !ids.length,
            onclick: () => ctl.run(missing(), { tone: tone.value, emphasis: emphasis.value }) },
            icon("sparkle", 15), "Do what's missing"),
          h("span", { class: "small" }, ids.length ? `Runs, in order: ${words.join(", ")}. Only what has no result or an ` +
            "outdated one; never a letter (the extension drafts one when a form asks for it)." : "Everything is prepared. Redo one with its own button below.")),
        h("div", { class: "prep-acts" }, rows()),
        madeSection(state.made, () => close(false)),
        next.el);
    }
    // a button that went away or can't be pressed now leaves the focus in the dialog
    const target = again && box.querySelector(`${again}:not(:disabled)`);
    if (typed?.[0].isConnected) { typed[0].focus({ preventScroll: true }); typed[0].scrollTop = typed[1]; }
    else if (target) target.focus();
    else if (on && !on.isConnected) box.focus();
  };
  // What is saved, read again: after each step, and every few seconds while a score runs by itself.
  const refresh = async () => {
    clearTimeout(timer);
    try {
      const s = await api("/api/prepare?key=" + encodeURIComponent(key));
      if (gone) return;
      state = s; error = "";
      flow.seen(s.job.status);
    } catch (e) { if (gone) return; error = e.message; }
    if (state) {
      if (!tone.options.length) {
        for (const t of state.tones) tone.append(h("option", { value: t }, t[0].toUpperCase() + t.slice(1)));
        tone.value = state.cover?.tone && state.tones.includes(state.cover.tone) ? state.cover.tone : "direct";
      }
      // the card behind shows the same
      if (state.cover) job.prepare = { ...job.prepare, cover: state.cover };
      if (state.ats) { job.prepare = { ...job.prepare, ats: state.ats }; showAts(key, state.ats); }
      if (state.score.score) {
        job.resume_score = state.score.score; showResumeScore(key, state.score.score);
        if (scoreWasRunning) announce(`Resume score ${state.score.score.score}`);
        ctl.scoreStarted = 0;
      }
      if (state.score.error) ctl.scoreStarted = 0;
      scoreWasRunning = scoring();
      if (scoreWasRunning) timer = setTimeout(refresh, 3000);
      if (state.score.error && !scoreWasRunning) ctl.ran.score = { state: "err", detail: state.score.error };
      else delete ctl.ran.score;
      if (!ctl.busy) {
        job.resume = state.resume || job.resume;
        const rv = state.resume_review;  // approved or edited elsewhere (the card behind, another tab): the panel follows
        if (state.resume && rv && JSON.stringify(rv.wording) !== JSON.stringify(job.prepare?.resume?.wording)) {
          job.prepare = { ...job.prepare, resume: { ...(job.prepare?.resume || {}), name: state.resume,
            state: rv.auto_draft ? "review" : "ok", auto_draft: !!rv.auto_draft, wording: rv.wording } };
          ctl.panels.tailor.restore();
        }
        const letter = ctl.panels.cover;
        if (state.cover && letter.el.hidden) letter.restore();  // made elsewhere since the card was drawn
        letter.opened();
      }
      ctl.mark();
      notes.resume.update(state); notes.cover.update(state);
    }
    draw();
  };
  ctl.watch = () => { draw(); refresh(); };
  box.append(head, body);
  shade.append(box);
  box.addEventListener("input", e => { e.target.dataset.typed = "1"; });
  unwatch = watchDialog(box, body, { busy: () => !!ctl.busy, refresh,
    typing: () => ctl.panels.cover.dirty() || !!document.activeElement?.matches(".prep-dialog :is(textarea, input[type=text])")
      || [...box.querySelectorAll("input[data-typed]")].some(el => el.value) });
  document.addEventListener("keydown", keys, true);
  document.addEventListener("visibilitychange", onReturn);
  window.addEventListener("focus", onReturn);  // the form opened in another window: no visibilitychange here
  document.addEventListener("jw-posting-closed", onShut);  // its Apply's look found it closed (apply-check.js)
  document.body.append(shade);
  box.focus();
  draw();
  refresh();
}

// Two letter versions side by side, a row per sentence: changed ones are marked, added and removed ones too.
function coverCompare(c) {
  const cell = (text, tag, side) => h("div", { class: "cc " + (text ? tag : "empty") + " " + side }, text);
  return h("div", { class: "cover-compare" },
    h("div", { class: "small muted" }, `Side by side: v${c.a} and v${c.b}`),
    h("div", { class: "cc-grid" }, h("b", {}, `v${c.a}`), h("b", {}, `v${c.b}`),
      c.rows.map(r => r.left || r.right ? [cell(r.left, r.tag, "l"), cell(r.right, r.tag, "r")] : [h("div"), h("div")])));
}

// "Written by ...", with where it was written (and, with llm.order, what was kept back) on hover.
function writtenBy(r) {
  const el = h("span", { class: "small muted", title: r.local ? "Written on this computer" :
    `Written by ${r.model} from an allowlist of fields` }, "Written by " + r.written_by);
  getChatInfo().then(i => { if (isOrder(i) && !r.local) el.title = `Written by ${r.written_by}, ${ORDER_KEPT}`; });
  return el;
}
// "Draft follow-up" on an application: the email to send a week after applying, or (for a stage with a call
// behind it) a thank-you, written by Claude (or agy) from a few allowed fields of the tracker, or by the local model
// when neither can answer, or with llm.order by its first step that answers (see followup.py). A draft to edit and copy:
// nothing is sent or saved. Returns [button, panel].
function followupButton(a) {
  const out = h("div", { class: "tailor followup", hidden: true });
  const b = h("button", { class: "btn ghost", title: "Draft a follow-up or thank-you email from what's tracked " +
    "(written by Claude, or agy if you turned it on, from the company, title, stage, day applied, a first name and " +
    "safe note lines; pay, employer, visa, health and contact lines stay on this computer; Settings → AI & fit " +
    "scores shows the order; no email is sent)" }, icon("pencil", 13), "Draft follow-up");
  getChatInfo().then(i => {
    if (isOrder(i)) b.title = "Draft a follow-up or thank-you email from what's tracked, with your notes (written by the " +
      `first of your llm.order that answers: ${i.label}; ${ORDER_KEPT}; no email is sent)`;
  });
  const kind = h("select", { "aria-label": "Kind of email" },
    h("option", { value: "followup" }, "Follow-up"), h("option", { value: "thanks" }, "Thank-you"));
  kind.value = ["screening", "interviewing"].includes(a.status) ? "thanks" : "followup";
  const draft = async () => {
    b.disabled = true; kind.disabled = true;
    const stop = buttonBusy(b, "Drafting…", { usual: "followup" });
    out.hidden = false;
    try {
      const r = await api("/api/followup", { key: a.key, thanks: kind.value === "thanks" });
      stop(r.drafted);
      const body = h("textarea", { rows: 8, "aria-label": "Email body" }); body.value = r.body;
      const subject = h("input", { type: "text", "aria-label": "Subject" }); subject.value = r.subject;
      out.dataset.tone = r.drafted && !r.warnings.length ? "ok" : "warn";
      fill(out,
        h("div", { class: "fu-head" }, kind,
          r.to.length ? h("span", { class: "small" }, "To: " + r.to.join(", ")) : null,
          r.written_by ? writtenBy(r) : null),
        r.drafted ? [subject, body,
          h("div", { class: "row" },
            h("button", { class: "btn", onclick: async () => {
              try { await navigator.clipboard.writeText(`Subject: ${subject.value}\n\n${body.value}`); toast("Copied the draft"); }
              catch { body.select(); }
            } }, "Copy"),
            h("button", { class: "btn ghost", onclick: draft }, "Redraft"),
            h("span", { class: "small muted" }, "A draft: read it and send it yourself."))] : null,
        r.warnings.length ? h("div", { class: "problems" }, r.warnings.join("\n")) : null,
        // nobody to write to: no letter, but the way to find someone is one click away
        r.no_contact ? whoToContact(a) : null);
    } catch (e) {
      fill(out, h("div", { class: "fu-head" }, kind), h("div", { class: "problems" }, e.message));
      out.dataset.tone = "warn";
    }
    stop();
    fill(b, icon("pencil", 13), "Draft follow-up");
    b.disabled = false; kind.disabled = false;
  };
  kind.onchange = draft;
  b.onclick = draft;
  return [b, out];
}

