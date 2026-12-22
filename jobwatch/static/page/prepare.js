"use strict";
// The steps "Prepare" offers on a queued job, each keeping its result with the job: a tailored resume, the ATS
// check of that resume against the posting, and a cover letter draft. Each step is a panel that draws its own
// result ({ el, run }: run() does the step and answers [state, text, detail], the state being ok, warn, err or skip),
// shown in that step's row of the Prepare dialog. Nothing is sent or submitted: you review all three, then apply.
//
// The resume step: resume-kit drafts a version from the posting and builds its PDF (seconds), kept as this job's
// resume, which the extension attaches. Updates in place, and says to review the PDF before applying. When
// resume-kit isn't set up, the panel says how to (job.tailor_setup). `job.resume` is the name kept so far.
function tailorResultLine(r) {
  const pages = r.pages == null ? "" : `${r.pages} page${r.pages === 1 ? "" : "s"}`;
  return [r.new ? "new" : "rebuilt", pages, r.ok ? "ok" : "needs a look"].filter(Boolean).join(" · ");
}
// The resume's headline and summary (tailor.py's `wording`): whose they are, and, until they were written for this job or
// you approved them, the resume isn't ready: "They fit" approves them as they are, "Edit" puts your own words in (only a
// fact guardrail refuses them) and builds the resume again. `done(r)`: what the server answered, to redraw with.
const WORDING_TAG = { model: "Written for this job", person: "Yours", general: "Your general resume's", inherited: "Another job's" };
function wordingBox(job, w, done) {
  const ready = !!w.ready, box = h("div", { class: "wording", "data-ready": ready ? "yes" : "no", role: "group",
    "aria-label": "Headline and summary" });
  const err = h("div", { class: "wd-err", role: "alert" });
  const send = async (btn, body, word) => {
    box.querySelectorAll("button, input, textarea").forEach(b => { b.disabled = true; });
    const stop = buttonBusy(btn, word);
    try { const r = await api("/api/tailor/wording", { key: job.key, ...body }); stop(true); done(r); }
    catch (e) {
      stop(false); btn.textContent = body.approve ? "They fit this job" : "Save and rebuild";
      box.querySelectorAll("button, input, textarea").forEach(b => { b.disabled = false; });
      err.textContent = e.message;
    }
  };
  const edit = () => {
    const head = h("input", { type: "text", value: w.headline || "", maxlength: 200, "aria-label": "Headline" });
    const sum = h("textarea", { "aria-label": "Summary", maxlength: 1500 }, w.summary || "");
    const save = h("button", { class: "btn primary", type: "button" }, "Save and rebuild");
    save.onclick = () => send(save, { headline: head.value, summary: sum.value }, "Rebuilding…");
    const cancel = h("button", { class: "btn ghost", type: "button", onclick: () => fill(box, ...view()) }, "Cancel");
    fill(box, h("div", { class: "wd-top" }, h("b", {}, "Your headline and summary"),
      h("span", { class: "wd-why" }, "Your own words: a fact guardrail is the only thing that refuses them.")),
      head, sum, h("div", { class: "wd-acts" }, save, cancel), err);
    head.focus();
  };
  const view = () => {
    const approve = h("button", { class: "btn primary", type: "button", title: "You read them and they fit this job: the " +
      "resume becomes ready to send (nothing is rebuilt)" }, icon("check", 13), "They fit this job");
    approve.onclick = () => send(approve, { approve: true }, "Saving…");
    const tried = (w.tried || []).length;
    return [h("div", { class: "wd-top" }, h("b", {}, "Headline and summary"),
        h("span", { class: "wd-tag" }, ready ? (w.reviewed ? "Approved by you" : WORDING_TAG[w.source] || "Ready")
          : `Not ready · ${WORDING_TAG[w.source] || "not written for this job"}`)),
      h("div", { class: "wd-why" }, w.why || ""),
      h("div", { class: "wd-head" }, w.headline || ""), h("div", { class: "wd-sum" }, w.summary || ""),
      tried ? h("div", { class: "wd-tried" }, `The model's ${tried} tr${tried === 1 ? "y" : "ies"} didn't hold up against ` +
        `your facts (${firstSentence(w.tried[0])}), so these stay until you approve or edit them.`) : null,
      h("div", { class: "wd-acts" }, ready ? null : approve,
        h("button", { class: "btn", type: "button", onclick: edit }, icon("pencil", 13), "Edit")), err];
  };
  fill(box, ...view());
  return box;
}
function tailorPanel(job) {
  const out = h("div", { class: "tailor", "data-step": "tailor" });
  const panel = { el: out, changed: () => {} };
  // after an approval or an edit: the card's saved state, the panel, then the dialog and the button
  const settle = r => {
    const words = r.wording ? Object.fromEntries(Object.entries(r.wording).filter(([k]) => k !== "tried")) : null;
    job.prepare = { ...job.prepare, resume: { ...(job.prepare?.resume || {}), name: r.pdf || job.resume,
      state: r.auto_draft ? "review" : "ok", auto_draft: !!r.auto_draft, wording: words } };
    if (r.pdf) job.resume = r.pdf;
    draw("version" in r && "ok" in r ? r : null);
    panel.changed();
  };
  const draw = r => {
    const words = r?.wording || job.prepare?.resume?.wording;
    out.hidden = !(r || job.tailor_help || words);  // the row itself names the kept resume and opens it
    const notReady = words ? !words.ready : !!r?.auto_draft;
    out.dataset.tone = r ? (r.ok && !notReady ? "ok" : "warn") : job.tailor_help || notReady ? "warn" : "ok";
    fill(out,
      job.tailor_help ? h("span", { class: "problems" }, job.tailor_help) : null,
      r ? h("span", { class: "badge" + (r.ok ? "" : " warn") }, tailorResultLine(r)) : null,
      r ? h("span", { class: "small" }, `version ${r.version}`) : null,
      r && r.problems.length ? h("div", { class: "problems" }, r.problems.join("\n")) : null,
      r?.added?.length ? h("div", { class: "review small", "data-added-terms": "1" },
        `Added by themselves, keywords you confirmed that this posting asks for: ${r.added.join(", ")}.`) : null,
      r?.fitted?.added?.length ? h("div", { class: "review small" }, `Filled the page with ${r.fitted.added.length} more of ` +
        "your confirmed facts, the ones closest to this posting.") : null,
      words ? wordingBox(job, words, settle)
        : r ? h("div", { class: "review small" }, "Review this PDF before you apply: the page picks your confirmed facts " +
          "by what the posting asks for, but the headline and summary are the ones your version already had.") : null);
  };
  panel.run = async (opts = {}) => {
    if (!job.can_tailor) { job.tailor_help = job.tailor_setup; draw(); return ["skip", "Resume: set up resume-kit", job.tailor_help]; }
    try {
      // a note ("What should change?", prepare-note.js) redoes the resume with it
      const r = await api("/api/tailor", { key: job.key, ...(opts.note ? { note: opts.note } : {}) });
      job.resume = r.pdf; job.tailor_help = null;
      settle(r);
      const review = r.auto_draft ? `Not ready to send: ${r.wording?.why || "its headline and summary weren't written for this job."}` : "";
      return [r.ok && !r.auto_draft ? "ok" : "warn", `Resume ${r.new ? "drafted" : "rebuilt"}`,
        [review, ...r.problems].filter(Boolean).join(" ")];
    } catch (e) { job.tailor_help = e.message; draw(); return ["err", "Resume failed", e.message]; }
  };
  panel.restore = () => draw();
  draw();
  return panel;
}

// The ATS step: the keyword pass of this job's resume (ats.py, atsterms.py, hardreqs.py), read from the PDF's text the
// way a parser reads it. "x of y real keywords" (and where it started), the hard requirements a form screens on, and
// each missing keyword by what to do about it: one your facts show is added with a click (resume-kit puts it on a
// skills line and rebuilds, within the page target); one nothing shows asks whether it's true of you, and only your
// own words add it; or it's a real gap, or no real requirement (ignored, and remembered). Never a pass or a fail:
// there's no keyword score to pass. `full` (the keyword pass dialog) shows all of it; the Prepare step what was read.
const ATS_HARD = { meets: ["ok", "good"], short: ["short", "bad"], check: ["check", "warn"] };
const ATS_KIND = { must: "asked for", nice: "nice to have", mentioned: "mentioned" };
const ATS_FACTS_V = 2;  // the kind of verdict on your facts a check carries (atsjudgekeep.VERSION): older ones are judged again
// {found, total, must: [found, total], todo: missing keywords to decide on, short: hard requirements you fall short of}
function atsFigures(r) {
  const real = [...(r.found || []), ...(r.missing || [])], musts = real.filter(m => m.kind === "must");
  return { found: r.found_n ?? (r.found || []).length, total: r.total ?? real.length,
    must: [musts.filter(m => (r.found || []).includes(m)).length, musts.length],
    // one your facts say in its own words waits for a click too: only a keyword you confirmed is added by itself
    todo: (r.missing || []).filter(m => ["supported", "judged", "ask"].includes(m.sort) || !m.sort).length,
    short: (r.hard || []).filter(x => x.status === "short").length };
}
function atsPanel(job, full = false) {
  const out = h("div", { class: "tailor ats" + (full ? " ats-full" : ""), hidden: true, "data-step": "ats" });
  const keep = r => {
    job.prepare = { ...job.prepare, ats: { ...r, at: new Date().toISOString(), older: false } };
    delete PREP_FAILED.get(job.key)?.ats;  // a check that went through settles an earlier failure
    showAts(job.key, job.prepare.ats);
  };
  // one choice about one keyword, then the check again; an error stays on the keyword's row until the next try
  const choose = async (btn, row, action, term, said = "", word = "Saving…", terms = null) => {
    const label = [...btn.childNodes], err = row.querySelector(".ats-err");
    out.querySelectorAll("button, input").forEach(b => { b.disabled = true; });
    const stop = buttonBusy(btn, word, action === "add" || action === "confirm" ? { usual: "ats-add" } : {});
    try {
      const r = await api("/api/ats/term", terms ? { key: job.key, action, terms } : { key: job.key, action, term, said });
      stop(true); keep(r); draw(r);
      const back = { add: "remove", confirm: "remove", ignore: "undo", gap: "undo" }[action];
      const done = (r.done || [r.did]).map(d => d.term || term);
      const already = r.already?.length ? ` (already on it: ${r.already.join(", ")})` : "";
      const noted = (r.done || [r.did]).flatMap(d => [d.line?.note, d.line?.limit && `${d.term} limit: ${d.line.limit}`])
        .filter(Boolean).map(x => ` · ${x}`).join("");
      const said_ = { add: done.length ? `Added ${done.join(", ")}: the resume was rebuilt${already}${noted}`
          : `Already on the resume: ${(r.already || []).join(", ")}`, confirm: `Added ${term} in your words: the resume was rebuilt${noted}`,
        ignore: `${term} no longer counts at this job`, gap: `${term} is marked a real gap`,
        remove: `Took ${term} off the resume`, undo: `${term} counts again` }[action];
      toast(said_, back ? async () => {
        try { const again = await api("/api/ats/term", { key: job.key, action: back, terms: done }); keep(again); draw(again); }
        catch (e) { toast(e.message, null, "bad"); }
      } : null, "", "Undo", 8000);
    } catch (e) {
      stop(false); fill(btn, ...label);
      out.querySelectorAll("button, input").forEach(b => { b.disabled = false; });
      if (err) err.textContent = e.message;
    }
  };
  // the whole group's choice at once ("Add all"): an error shows on the group's first row
  const chooseAll = (btn, action, terms, word) => choose(btn, btn.closest(".ats-group"), action, terms[0], "", word, terms);
  const figure = r => {
    const f = atsFigures(r), was = r.before || (r.first && (r.first.found !== f.found || r.first.total !== f.total) ? r.first : null);
    const shown = r.covered_n || 0, miss = (r.missing || []).length;
    return h("div", { class: "ats-fig" },
      h("span", { class: "ats-num" }, h("b", {}, f.found), ` of ${f.total}`),
      h("span", {}, "real keywords in the resume's text",
        was ? h("span", { class: "muted" }, ` · ${r.before ? "before" : "first check"}: ${was.found} of ${was.total}`) : null),
      f.must[1] ? h("span", { class: "ats-must" + (f.must[0] < f.must[1] ? " short" : ""),
        title: "Keywords the posting's requirement lines ask for" }, `must-haves ${f.must[0]} of ${f.must[1]}`) : null,
      shown ? h("span", { class: "ats-must", title: "The count is the words in the resume's text; these are missing from it, " +
        "but one of your facts shows them: add them below" }, `your facts show ${shown} of the ${miss} missing`) : null);
  };
  const hard = r => (r.hard || []).length ? h("div", { class: "ats-group ats-hard" },
    h("h5", {}, "Hard requirements a form can screen on", h("span", { class: "muted small" }, " · answer these truthfully on the form")),
    r.hard.map(x => h("div", { class: "ats-hrow" }, h("span", { class: `ats-pill ${ATS_HARD[x.status][1]}` }, ATS_HARD[x.status][0]),
      h("span", {}, h("b", {}, x.what), `: asks ${x.asks}`, h("span", { class: "muted" }, ` · you: ${x.you}`))))) : null;
  const evidence = m => (m.evidence || []).map(e => h("div", { class: "ats-ev small" },
    h("span", { class: "ats-how", title: { "same words": "The fact says it in these words; the version left it out",
      "other words": "The fact shows it in other words: narrower work that implies it", confirmed: "You confirmed it before" }[e.how] || "" }, e.how),
    e.where ? h("b", {}, e.where + ": ") : null, e.text));
  const supported = m => {
    const row = h("div", { class: "ats-row" });
    const add = h("button", { class: "btn primary", type: "button", title: `Put ${m.add} on the version's Key skills line and rebuild the PDF` +
      "(resume-kit; it stays within the page target or comes off again)" }, icon("plus", 13), `Add ${m.add}`);
    add.onclick = () => choose(add, row, "add", m.term, "", "Adding…");
    fill(row, h("div", { class: "ats-term" }, h("span", { class: "ats-miss" }, m.term), h("span", { class: "muted small" }, ATS_KIND[m.kind])),
      evidence(m),
      atsPlan(m),
      h("div", { class: "ats-acts" }, add, ignoreBtn(row, m)), h("div", { class: "ats-err problems" }));
    return row;
  };
  const ignoreBtn = (row, m) => {
    const b = h("button", { class: "btn ghost", type: "button", title: "It's no real requirement of this posting (a team's name, a word " +
      "the counter got wrong): stop counting it here, and remember it" }, "Not a requirement");
    b.onclick = () => choose(b, row, "ignore", m.term);
    return b;
  };
  // A model unsure of it, but naming the fact that comes closest: the box starts from that fact's words, to edit
  const ask = m => {
    const row = h("div", { class: "ats-row" }), near = m.near;
    const words = h("input", { type: "text", maxlength: 300, "aria-label": `Where and how ${m.term} is true of you`,
      placeholder: "If it's true of you: where and how, in your own words" });
    if (near?.text) words.value = near.text;
    const yes = h("button", { class: "btn", type: "button", title: "Your words become the fact that backs it, and it goes on the " +
      "version's Key skills line; nothing is added without them" }, "Add with my words");
    yes.onclick = () => {
      if (words.value.trim().split(/\s+/).length < 3) { row.querySelector(".ats-err").textContent = "Say where and how, in a few words."; return words.focus(); }
      choose(yes, row, "confirm", m.add || m.term, words.value.trim(), "Adding…");
    };
    words.onkeydown = e => { if (e.key === "Enter") yes.click(); };
    const no = h("button", { class: "btn ghost", type: "button", title: "Not true of you: a real gap, kept apart (for every job)" }, "Not true of me");
    no.onclick = () => choose(no, row, "gap", m.term);
    fill(row, h("div", { class: "ats-term" }, h("span", { class: "ats-miss" }, m.term),
      h("span", { class: "muted small" }, `${ATS_KIND[m.kind]} · ${m.count}× in the posting`)),
      near?.text ? h("div", { class: "ats-near small muted", title: "The fact that comes closest, as a model read it: not enough on " +
        "its own, so the box starts from its words for you to edit" }, "closest fact", near.where ? ` (${near.where})` : "",
        ": edit the box to say how it shows this") : null,
      h("div", { class: "ats-acts" }, words, yes, no, ignoreBtn(row, m)), h("div", { class: "ats-err problems" }));
    return row;
  };
  const undoList = (title, rows) => rows.length ? h("div", { class: "ats-group ats-quiet" }, h("h5", {}, title),
    rows.map(m => {
      const row = h("span", { class: "ats-chip" }), b = h("button", { class: "ats-undo", type: "button", title: "Count it again" }, "undo");
      b.onclick = () => choose(b, row, "undo", m.term);
      fill(row, m.term, " ", b, h("span", { class: "ats-err problems" }));
      return row;
    })) : null;
  const draw = r => {
    out.hidden = false;
    const f = r.error ? null : atsFigures(r);
    out.dataset.tone = r.error || r.checks?.length || f.todo || f.short ? "warn" : "ok";
    if (r.error) return fill(out, h("span", { class: "problems" }, r.error));
    const by = s => (r.missing || []).filter(m => (m.sort || "ask") === s);
    const stale = r.older ? h("div", { class: "small muted" }, `Checked ${String(r.at || "").slice(0, 10)}. The posting or the resume has ` +
      "changed since: check it again.") : null;
    const file = h("span", { class: "small" }, `${r.file}${r.tailored ? "" : " (general resume, not tailored)"}`);
    const parser = r.checks.length ? h("div", { class: "problems" }, r.checks.join("\n")) : null;
    if (r.score == null) return fill(out, stale, h("span", { class: "badge" }, "no keywords"), file, parser);
    if (r.tailored === false) {  // a count of the general resume is not this job's result: said so, greyed, no headline
      out.dataset.tone = "";
      return fill(out, h("div", { class: "ats-general small muted" }, h("strong", {}, "General resume, not this job's. Build the resume first."),
        ` ${r.file} was read, so ${f.found} of ${f.total} keywords says nothing about this job.`), parser);
    }
    if (!full) {
      const counts = [[(r.auto_added || []).length, "added that you confirmed before"],[by("supported").length + by("judged").length, "your facts show"], [by("ask").length, "to ask you"],
        [by("absent").length, "not in your facts"], [f.short, "hard requirement" + (f.short === 1 ? "" : "s") + " short"]].filter(([n]) => n).map(([n, w]) => `${n} ${w}`);
      return fill(out, stale, file, counts.length ? h("span", { class: "small" }, counts.join(" · ")) : null, parser);
    }
    // same words in a fact: offered with its fact for your click (and Add all); other words or a model's reading: one
    // collapsed block that needs a glance; nothing behind it: the questions
    const sup = by("supported").filter(m => m.literal), glance = [...by("supported").filter(m => !m.literal), ...by("judged")];
    const judged = glance, asks = by("ask"), absent = by("absent"), auto = r.auto_added || [];
    const addAll = sup.length > 1 ? (() => {
      const b = h("button", { class: "btn", type: "button", title: "Add every keyword in this group, each confirmed by the fact " +
        "shown with it, and rebuild the PDF" }, icon("plus", 13), `Add all ${sup.length}`);
      b.onclick = () => chooseAll(b, "add", sup.map(m => m.add), "Adding…");
      return b;
    })() : null;
    // the facts are still being judged (behind the check, or for one kept from before): shown as it comes
    const judging = full && asks.length && !r.older && (r.facts_pending || r.facts_v !== ATS_FACTS_V);
    const askHead = judging ? "Missing, and no fact uses its words: is it true of you?"
      : r.facts_by ? `Missing, and your facts don't clearly show it (as ${r.facts_by} read them): is it true of you?`
      : "Missing, and no fact uses its words: is it true of you?";
    const askNote = asks.some(m => m.near) ? "Where a fact comes close, the box starts from its words: edit them to say how, " +
      "or mark it not true. Nothing is added until you press Add." : "Real gaps for now: none of your facts says them. Add one only if it's true; nothing is invented.";
    fill(out, stale, h("div", { class: "ats-groups" }, figure(r), file, hard(r),
      auto.length ? atsAutoGroup(auto, { choose }) : null,
      sup.length ? h("div", { class: "ats-group" }, h("div", { class: "ats-ghead" },
        h("h5", {}, "Missing, but your facts say it in the same words"), addAll),
        h("p", { class: "muted small" }, "Needs a glance: check the fact means the same thing (a product's name can hold " +
          "the word). Your click is the confirmation."), sup.map(supported)) : null,
      judged.length ? atsJudgedGroup(judged, r.facts_by, { choose, chooseAll, ignoreBtn, ATS_KIND }) : null,
      asks.length ? h("div", { class: "ats-group" }, h("h5", {}, askHead,
        judging ? h("span", { class: "small" }, " ", busyNote("Checking your facts for these in other words…")) : null),
        h("p", { class: "muted small" }, askNote),
        asks.map(ask)) : null,
      absent.length ? atsAbsentGroup(absent, r.facts_by, { choose, ATS_KIND }) : null,
      !sup.length && !judged.length && !asks.length && !absent.length && (r.missing || []).length === by("gap").length ?
        h("p", { class: "small" }, "Nothing left to decide: every keyword is in the resume, a real gap or ignored.") : null,
      undoList("Real gaps (not true of you)", by("gap")), undoList("Not counted (no real requirement)", r.ignored || []),
      r.found.length ? h("div", { class: "ats-group ats-quiet" }, h("h5", {}, "In the resume"),
        h("div", { class: "small" }, r.found.map(x => x.term).join(", "))) : null,
      parser,
      h("p", { class: "muted small" }, "Application systems screen people out on the form's questions (the hard requirements); " +
        "keywords decide where a recruiter's search ranks you. There's no keyword score to pass. Add a keyword only where it's true of you.")));
  };
  // The check answers at once; a model judging the missing keywords against your facts may still be at work behind
  // it (facts_pending). The page waits for that on one long request (/api/ats/facts holds until it's done), then
  // checks again, which is cached by then. The word match shows meanwhile.
  let awaiting = false, general = false;  // general: the last check was pressed for a job with no resume of its own
  const afterFacts = async r => {
    if (!full || !r.facts_pending || awaiting) return;
    awaiting = true;
    try {
      for (let i = 0; i < 3; i++) {
        const w = await api("/api/ats/facts?wait=1&key=" + encodeURIComponent(job.key));
        if (!w.pending) { await check(general); break; }
      }
    } catch (e) { /* the word match stands; the next check asks again */ }
    finally { awaiting = false; }
  };
  // A press on a check button reads the general resume when the job has none of its own (general=1); a re-check the page
  // starts by itself (restore, after the facts) never does: the server refuses it.
  const check = async asked => {
    general = asked;
    try {
      const r = await api("/api/ats?key=" + encodeURIComponent(job.key) + (asked ? "&general=1" : ""));
      keep(r);
      draw(r);
      afterFacts(r);
      return [out.dataset.tone, r.score == null ? "ATS: no keywords" : "ATS check", r.checks.join(" ")];
    } catch (e) { draw({ error: e.message }); return ["err", "ATS check failed", e.message]; }
  };
  const run = () => check(true);
  // The last check saved with the job (job.prepare.ats), drawn again after a reload: no check is run.
  // In the keyword pass, one kept from before facts were judged (or judged the older way) is checked again at once.
  const restore = () => {
    const r = job.prepare && job.prepare.ats;
    if (!r) return;
    draw(r);
    if (full && !r.error && !r.older && (r.facts_pending || r.facts_v !== ATS_FACTS_V)
        && r.tailored !== false && (r.missing || []).some(m => (m.sort || "ask") === "ask")) check(false);
  };
  return { el: out, run, restore };
}

// The cover letter step: a draft in a tone you pick, leaning on what you say (both chosen in the dialog's row), from
// the posting, resume and stories by the local model (see cover.py). Each draft is kept as a version; with two or more,
// the last two show side by side. A draft to edit and copy: nothing is sent. A letter you edited here is kept as a
// version of its own first, so a new draft never takes its place unsaved.
function coverPanel(job) {
  let box = null, shown = "";  // the letter's textarea and the text drawn into it
  const dirty = () => !!box && !!box.value.trim() && box.value.trim() !== shown.trim();
  const out = h("div", { class: "tailor cover", hidden: true, "data-step": "cover" });
  const draw = state => {
    // A fresh draft's warnings, else what the checks found when the shown version was drafted (kept with it).
    const v = (state.versions || []).at(-1), warn = state.warnings || (v && v.warnings) || [];
    out.hidden = !(v || state.error || warn.length);
    out.dataset.tone = state.error || warn.length ? "warn" : "ok";
    const body = h("textarea", { rows: 12, "aria-label": "Cover letter" }); body.value = v ? v.letter : "";
    box = v ? body : null; shown = body.value;
    fill(out,
      v ? h("div", { class: "small muted" }, `v${v.version} · ${v.tone} · ${v.words} words`) : null,
      state.error ? h("div", { class: "problems" }, state.error) : null,
      v ? [body, h("div", { class: "row" },
        h("button", { class: "btn", type: "button", onclick: async () => {
          try { await navigator.clipboard.writeText(body.value); toast("Copied the letter"); } catch { body.select(); }
        } }, "Copy"),
        h("span", { class: "small muted" }, "A draft: edit it and send it yourself. Draft a new version after editing and " +
          "your edit is kept as a version of its own first.")) ] : null,
      warn.length ? h("div", { class: "problems" }, warn.join("\n")) : null,
      state.compare ? coverCompare(state.compare) : null);
  };
  const load = async (extra = {}) => {
    const s = await api("/api/cover?key=" + encodeURIComponent(job.key));
    const compare = s.versions.length > 1 ? await api("/api/cover/compare?key=" + encodeURIComponent(job.key)) : null;
    draw({ ...s, compare, ...extra });
  };
  async function draft(opts = {}) {
    const [t, e] = [opts.tone || "direct", opts.emphasis || ""];
    if (dirty()) {
      try {
        const kept = await api("/api/cover/keep", { key: job.key, letter: box.value });
        shown = box.value;
        toast(`Kept your edit as v${kept.version}.`);
      } catch (err) {  // nothing is drafted over an edit that couldn't be kept
        return ["err", "Cover letter failed", `Your edit couldn't be kept, so no new draft was made: ${err.message}`];
      }
    }
    unread = false;
    draw({ versions: [], warnings: [] });
    let result;
    try {
      const r = await api("/api/cover", { key: job.key, tone: t, emphasis: e });
      await load({ warnings: r.warnings });
      result = r.drafted ? [r.warnings.length ? "warn" : "ok", `Cover letter v${r.version}`, r.warnings.join(" ")]
        : ["warn", "Cover letter: no draft", r.warnings.join(" ")];
    } catch (err) {
      try { await load({ error: err.message }); } catch { draw({ versions: [], error: err.message }); }
      result = ["err", "Cover letter failed", err.message];
    }
    return result;
  }
  // Versions saved with the job (job.prepare.cover) are read from disk (GET, no model) when the dialog first shows them.
  let unread = false;
  const restore = () => { if (job.prepare?.cover) unread = true; };
  const opened = async () => {
    if (!unread) return;
    unread = false;
    out.hidden = false;
    fill(out, h("span", { class: "small muted" }, busyNote("Loading the letter…")));
    try { await load(); } catch (e) { draw({ versions: [], error: e.message }); }
  };
  return { el: out, run: draft, restore, opened, dirty };
}

