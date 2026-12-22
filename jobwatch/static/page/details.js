"use strict";
async function openDetails(key) {
  const overlay = document.getElementById("overlay"), dialog = document.getElementById("dialog");
  dialog.classList.remove("with-chat");
  detailSiblings.begin(key, overlay.style.display === "flex");
  overlay.dataset.job = key;
  overlay.style.display = "flex";
  try {
    // the job first; why it has no score comes after (part=extra), as it reads the scorer's whole line
    const j = await dialogLoad(dialog, "Opening the job", () => api("/api/job?part=list&key=" + encodeURIComponent(key)), { kind: "details" });
    dialog.classList.add("with-chat");
    const alt = altLink(j);
    const fitSlot = h("div", { style: "display:contents" }, fitBox(j.fit, j.key) || noFitBox(j));
    const scoreSlot = h("span", { style: "display:contents" }, detailsScore(j));
    const sheetSlot = h("div", { style: "display:contents" }, sheetChip(j, j.sheets_base));
    // a round added, moved or finished changes which sheet is the one to start with
    const sheetAfter = async () => {
      try {
        const now = await api("/api/job?key=" + encodeURIComponent(j.key));
        fill(sheetSlot, sheetChip(now, now.sheets_base));
      } catch (e) { toast(e.message); }
    };
    // Top: the title, company, place, pay and the fit. Then what an applied job is waiting on, Why and Gaps to read, the
    // skills it asks for, the facts around the job in a quiet strip, and the posting folded at the end (job-dialog.js).
    // Pip is the round button at the dialog's corner (job-pip.js), not a pane.
    const actions = h("div", { class: "row actions jd-actions" }, j.url ? jobTitleLink(j, null, "Open the posting ↗") : h("span", { class: "small muted no-url" }, "This posting has no link of its own."), scoreSlot,
      j.candidate_home ? h("span", { title: "This company's own Workday account: sign in to see where your application stands" },
        link(j.candidate_home, "Your applications there ↗")) : null,
      APPLIED.includes(j.status) ? [j.sheets?.length && j.sheets_base
        ? h("a", { class: "btn", href: j.sheets_base + encodeURIComponent(j.sheets[0]), target: "_blank", rel: "noopener",
          title: `Your prep sheet, ${j.sheets[0]}, in a new tab` }, "Prep sheet ↗")
        : h("button", { class: "btn", onclick: () => openPrepPage(j.key),
          title: "Their asks next to your resume, gaps, what you sent, questions to expect, in a new tab" }, "Prep sheet ↗"),
        h("button", { class: "btn", onclick: () => openPrep(j.key),
          title: "Find a story, a mock interview and drafted answers for this job" }, "Practice")] : null,
      h("span", { class: "muted small" }, "· key "), h("code", { class: "small" }, j.key));
    fill(dialog,
      h("div", { class: "jd" },
        h("div", { class: "row jd-title", style: "align-items:flex-start" }, h("h2", { style: "flex:1" }, j.title), fitSlot,
          detailSiblings.nav(j.key), closeButton(closeDetails)),
        fallbackNote(j.fit, j.key),
        // the "·" before the link stays on the text's last line, so a wrapped link never starts a line with a dot
        h("div", { class: "meta" }, [j.company, j.locations.join("; "), j.pay || (j.told_pay ? `${j.told_pay} told by the recruiter`
          : j.est_pay ? j.est_pay.label.replace(/^Est\. /, "est. ") : "pay not posted")].filter(Boolean).join(" · ") + (alt ? " ·" : ""), alt),
        j.posted_as ? h("div", { class: "meta" }, postedAs(j)) : null,
        h("div", { class: "staff-row" }, travelBadge(j), staffingBadge(j), staffingToggle(j, () => openDetails(j.key)), limitChip(j), returnshipBadge(j)),
        travelLine(j),
        actions,
        relinkBox(j, () => { openDetails(j.key); redrawInPlace(); }),
        j.meeting ? h("div", { class: "iv-banner" },
          h("b", {}, `${j.meeting.round_label || j.meeting.label} · ${fmtDay(j.meeting.day)} · ${meetingTime(j.meeting)} · ${relDay(j.meeting.day, todayIso())}`),
          j.next_step) : j.next_step || j.follow_up ? nextLine(j, todayIso()) : null,
        sheetSlot,
        APPLIED.includes(j.status) || j.rounds?.items.length ? roundsSection(j, sheetAfter) : null,
        j.note ? [h("div", { class: "d-head" }, icon("calendar", 14), "History"),
          h("div", { class: "note-full", title: "The whole note, newest first" }, noteTimeline(j.note))] : null,
        linkNote(j),
        j.duplicate_of ? h("div", { class: "warns" }, dupeBadge(j.duplicate_of), " ", dupeNote(j.duplicate_of)) : null,
        // Why on the left; Gaps, the skills it asks for and the quiet strip stacked in the right column (under Why when narrow)
        h("div", { class: "jd-read" }, jobWhy(j), h("div", { class: "jd-side" }, gapsLine(j.fit), storyNote(j.fit), whyScore(j.fit),
          gapChips(j.skills), jobStrip(detailsFacts(j), appliedElsewhere(j), payRow(j), payWhy(j)))),
        resumeScoreSection(j),
        atsSection(j),
        peopleList(j, { full: true, head: true }),
        APPLIED.includes(j.status) || hasPackage(j.package) ? sentSection(j) : null,
        postingFold(j),
        jobPipDock({
          key: j.key, about: ` about ${j.company}`, intro: `Ask anything about ${j.title}: how you fit, what to lead with, how to prepare.`,
          suggestions: APPLIED.includes(j.status)
            ? ["Prep me for a recruiter call about this role", "What did I tell them? Sum up what I sent",
              "What are they likely to ask in interviews?", "Draft a short follow-up note to the recruiter"]
            : ["How well do I fit this role, honestly?", "What should my resume lead with for this one?",
              "What are they likely to ask in interviews?", "Draft a short note to a recruiter here"],
        })));
    watchPay([j], "details");
    if (j.unscored_pending) lateReason(j, fitSlot, scoreSlot);
  } catch (e) { dialog.classList.remove("with-chat"); showError(dialog, e); }
}
// Why a job has no score, asked for after the dialog is up: the score box and the Score button are drawn again with it.
async function lateReason(j, fitSlot, scoreSlot) {
  try {
    const { unscored } = await api("/api/job?part=extra&key=" + encodeURIComponent(j.key));
    if (!fitSlot.isConnected) return;  // closed, or another job opened since
    j.unscored = unscored; j.unscored_pending = false;
    fill(fitSlot, noFitBox(j));
    fill(scoreSlot, detailsScore(j));
  } catch (e) { /* the box keeps saying "not scored yet" and Score still works */ }
}
// Every stage a job can be put at from its details, in the order a search goes.
const DETAIL_STAGES = ["queued", "applied", "screening", "interviewing", "offer", "rejected", "withdrawn", "closed", "skipped", "snoozed"];
// The details' top strip: the stage, as a picker (the one place to mark a job rejected, withdrawn...), then the days.
function detailsFacts(j) {
  const names = { ...STAGE_NAMES, queued: "Queued", skipped: "Skipped", snoozed: "Snoozed", new: "Not acted on", shown: "Not acted on" };
  const stages = DETAIL_STAGES.includes(j.status) ? DETAIL_STAGES : [j.status, ...DETAIL_STAGES];
  const sel = h("select", { class: "stage", "aria-label": "Stage", title: "Move this job to another stage" },
    stages.map(s => h("option", { value: s }, names[s] || s)));
  sel.value = j.status;
  sel.onchange = async () => {
    const to = sel.value, before = j.status;
    try {
      await api("/api/track", { key: j.key, status: to });
      detailsDirty = true;
      toast(stageWords(j.company, to), async () => {
        await api("/api/track", { key: j.key, status: before }); openDetails(j.key); render();
      }, TONES[to]);
      openDetails(j.key);
    } catch (e) { toast(e.message); sel.value = before; }
  };
  const day = s => s ? fmtDay(localDay(s)) : null;
  const tile = (lbl, val) => val ? h("div", { class: "d-fact" }, h("div", { class: "lbl" }, lbl), h("div", { class: "val" }, val)) : null;
  return h("div", { class: "d-facts" },
    h("div", { class: "d-fact stage", style: `--sc:var(--s-${j.status}, var(--accent))` }, h("div", { class: "lbl" }, "Stage"), sel),
    tile("Applied", day(j.applied_at)), tile("💲 You asked", j.you_asked), tile(closedState(j) === "checking" ? "Posting closed? (checking)" : "Posting closed",
      j.closed && CLOSED_HOW[j.closed_how] ? `${day(j.closed)} · ${CLOSED_HOW[j.closed_how]}` : day(j.closed)),
    tile("Ingested", exactTime(j.ingested || j.first_seen) || null),
    // every way it was seen, with when, and the link it came with
    j.sources?.length ? h("div", { class: "d-fact seen-from" }, h("div", { class: "lbl" }, "Seen from"),
      j.sources.map(s => h("div", { class: "val" }, sourceChips({ sources: [s] }), " ",
        h("span", { class: "muted small" }, exactTime(s.at) || "time not kept"),
        s.url && s.url !== j.url ? [" ", link(s.url, "link ↗")] : null))) : null);
}
// A queued job applied to without jobwatch (the extension records the others on Submit). Quiet on purpose: a link in a
// sentence, not a button beside Apply, with an optional note. Marked as from the Queue's card: the same Undo.
function appliedElsewhere(j) {
  if (j.status !== "queued" || appliedAlready(j)) return null;
  const note = h("input", { type: "text", "aria-label": "Note (optional)", placeholder: "Note (optional): referred by…, applied with…" });
  // (empty: the job's whole note is shown in History; this one is only for what you add as you mark it applied)
  const markIt = async () => {
    const listed = [...queueJobs, ...todayJobs].find(x => x.key === j.key);  // (its keys: one opening, several postings)
    closeDetails();
    await mark(listed || j, "applied", note.value || null, `Marked applied: ${j.title}`, "queued");
    if (tab !== "queue" && tab !== "today") render();
  };
  note.onkeydown = e => { if (e.key === "Enter") markIt(); };
  return h("div", { class: "applied-elsewhere" }, h("span", {}, "Applied without jobwatch?"),
    h("button", { class: "inlink", type: "button", onclick: markIt }, "Mark it as applied"), note);
}
function detailsScore(j) {
  if (j.fit && !j.fit.stale) return null;
  if (j.unscored?.code === "no_text") return [postingControls(j, () => openDetails(j.key)), unscoredNote(j)];
  if (!j.can_score || NO_SCORE_BUTTON.includes(j.unscored?.code)) return unscoredNote(j);
  const b = actButton("score", { title: "Compare this posting with your resume (can take a while)" });
  b.onclick = async () => {
    b.disabled = true;
    const stop = buttonBusy(b, SCORING_WORD, { key: "score-button:" + j.key, usual: "score" });
    try { await api("/api/score", { key: j.key }); stop(true); openDetails(j.key); }
    catch (e) { stop(); b.disabled = false; b.replaceChildren(...actLabel("score")); toast(e.message); }
  };
  return [b, unscoredNote(j)];
}
// A note's dated lines (noteLines), latest date first (noteOrder); the entry holding the job is marked.
function noteEntries(note) { const lines = noteLines(note); return noteOrder(note).map(i => lines[i]); }
function noteTimeline(note) {
  const hold = jobHold(note), order = noteOrder(note);
  return h("ul", { class: "timeline" }, ...noteEntries(note).map(([day, text], n) => {
    const held = order[n] === hold?.index;
    // an undated line has no date column, so its text starts at the left edge
    return h("li", { class: held ? "tl-hold" : day ? null : "undated" }, day ? h("span", { class: "day" }, day) : null,
      h("span", {}, held ? [holdBadge(), hold.text] : text));
  }));
}
// The prep sheet at a glance: fit, must-haves and the days that matter, as the stat tiles Today uses.
function prepTiles(p) {
  const tiles = [p.fit && [Math.round(p.fit.score || 0), "Fit score", "lead"],
    p.fit && [`${p.fit.must_haves_met || 0}/${p.fit.must_haves_total || 0}`, "Must-haves met", ""],
    p.applied_at && [p.applied_at, "Applied", ""], p.follow_up && [p.follow_up, "Follow up", ""]].filter(Boolean);
  return tiles.length ? h("div", { class: "hero" }, ...tiles.map(([num, lbl, cls]) =>
    h("div", { class: "stat " + cls }, h("div", { class: "num" }, String(num)), h("div", { class: "lbl" }, lbl)))) : null;
}
// The built prep sheet as its own page, in a new tab, for a job with no sheet you wrote. The tab opens on the click,
// since one opened after waiting for the sheet would be blocked, and shows the sheet once it's built.
async function openPrepPage(key) {
  const tab = window.open("", "_blank");
  if (!tab) return toast("Couldn't open a new tab: your browser blocked it");
  tab.document.title = "Prep sheet…";
  try {
    const p = await api("/api/prep?key=" + encodeURIComponent(key));
    const url = URL.createObjectURL(new Blob([p.html], { type: "text/html" }));
    tab.location.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) { tab.close(); toast(e.message); }
}
// A prep sheet for a call: the posting's asks next to the closest resume line, gaps, what was sent, questions.
// draft: the chat's model drafts likely questions with answers from the story file (slow the first time, then kept).
async function openPrep(key, draft = false, questions = false) {
  const dialog = document.getElementById("dialog");
  dialog.classList.remove("with-chat");
  try {
    const p = await dialogLoad(dialog, draft ? "Drafting questions and answers from your stories" : "Opening the prep sheet",
      () => api("/api/prep?key=" + encodeURIComponent(key) + (draft ? "&draft=1" : "") + (questions ? "&questions=1" : "")),
      draft ? { kind: "prep-draft", expected: 90, note: "The first time can take a minute or two." } : { kind: "prep" });
    const list = items => h("ul", {}, ...items.map(i => h("li", {}, i)));
    const KIND = { need: "They ask for", do: "You'd be doing", nice: "Nice to have" };
    const which = { sent: "the resume you sent", base: "your resume" }[p.resume_used];
    const gaps = [...gapRows(p.fit, p.fit?.gaps || []).map(gapSay), ...p.gaps.filter(g => g.must_have).map(g => g.name + " (a must-have)"),
      ...p.gaps.filter(g => !g.must_have).map(g => g.name)];
    const sent = p.sent.files.length || p.sent.answers.length || p.sent.note;
    const copy = h("button", { class: "btn" }, "Copy as text");
    copy.onclick = async () => {
      try { await navigator.clipboard.writeText(p.markdown); toast("Copied the prep sheet"); }
      catch { toast("Couldn't copy: your browser blocked it"); }
    };
    // The standalone page, in a new tab: it prints cleanly and can be saved or sent as it is.
    const page = h("button", { class: "btn", title: "The same sheet as its own page, to print or save" }, "Open as page");
    page.onclick = () => {
      const url = URL.createObjectURL(new Blob([p.html], { type: "text/html" }));
      if (!window.open(url, "_blank")) toast("Couldn't open a new tab: your browser blocked it");
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    };
    fill(dialog, h("div", { class: "prep" },
      h("div", { class: "row no-print" }, h("button", { class: "btn ghost", onclick: () => openDetails(key) }, "← Details"),
        h("span", { style: "flex:1" }), h("button", { class: "btn", onclick: () => openStoryFind(key),
          title: "Answer a few questions about something this job asks for, and save the story to your story file" },
          "Find a story"),
        h("button", { class: "btn", onclick: () => openMock(key),
          title: "Practice the likely questions one at a time, with feedback on each answer" }, "Mock interview"),
        h("button", { class: "btn", onclick: () => openMock(key, true),
          title: "The same questions read aloud: answer out loud, then get a report on what you said and how" },
          icon("mic", 14), " Voice interview"),
        copy, page, h("button", { class: "btn", onclick: () => print() }, "Print"),
        closeButton(closeDetails)),
      h("h2", {}, `Prep: ${p.title}`),
      h("div", { class: "meta" }, [p.company, `Stage: ${p.status}`, p.applied_at && `applied ${p.applied_at}`,
        p.next_step && `next: ${p.next_step}`, p.follow_up && `follow up ${p.follow_up}`].filter(Boolean).join(" · ")),
      p.url ? h("div", { class: "small", style: "margin-top:6px" }, link(p.url, "The posting ↗"),
        p.posting_key ? h("span", { class: "muted" }, " · found on a watched board by its requisition id") : null) : null,
      prepTiles(p),
      p.note ? [h("h3", {}, "Your notes, newest first"), h("div", { class: "note-full" }, noteTimeline(p.note))] : null,
      p.fit ? [h("h3", {}, "Fit"), h("div", {}, `${Math.round(p.fit.score || 0)}/100, ${p.fit.must_haves_met || 0} of ` +
        `${p.fit.must_haves_total || 0} must-haves.`), p.fit.summary ? h("p", { class: "small muted" }, p.fit.summary) : null] : null,
      // the brief's notes are the job's note, shown above
      p.brief.source && (p.brief.about.length || p.brief.facts.length || p.brief.contacts.length)
        ? [h("h3", {}, "Company brief"), h("div", { class: "small muted" }, p.brief.source),
        list([...p.brief.about, ...p.brief.facts.map(f => `${f.label}: ${f.value}`)]),
        p.brief.contacts.length ? peopleList({ contacts: p.brief.contacts }, { full: true, head: true }) : null] : null,
      p.matches.length ? [h("h3", {}, "Their asks and your closest line" + (which ? ` (${which})` : "")),
        ...p.matches.map(m => h("div", { class: "ask" }, h("div", { class: "kind" }, KIND[m.kind]), h("div", {}, m.ask),
          m.resume ? h("div", { class: "you" }, m.resume)
            : h("div", { class: "none" }, "Nothing close on the resume: have a story, or say plainly how you'd get there. ",
              m.kind === "nice" ? null : h("a", { href: "#", class: "no-print", onclick: e => { e.preventDefault(); openStoryFind(key, m.ask); } },
                "Find a story"))))]
        : h("p", { class: "muted" }, "No requirements found in the posting text."),
      gaps.length ? [h("h3", {}, "Be ready to be honest about"),
        h("div", { class: "small muted" }, "Say what's closest and how you'd ramp up. Don't claim what you haven't done."),
        list(gaps)] : null,
      p.pay.posted !== undefined ? [h("h3", {}, "Pay"), h("ul", {},
        h("li", {}, h("b", {}, "Posted range: "), p.pay.posted ? p.pay.posted + " (from the posting)" : "not in the posting"),
        p.pay.target ? h("li", {}, h("b", {}, "Your target: "), (p.pay.target_text || money(p.pay.target)) + (p.pay.target_note ? ", " + p.pay.target_note : "")) : null,
        p.pay.floor ? h("li", {}, h("b", {}, "Your floor (private): "), money(p.pay.floor) +
          (p.pay.floor_note ? ", " + p.pay.floor_note : "") + ". ",
          p.pay.floor_ordered ? "Goes to your llm.order with drafted answers" : "Never sent to Claude") : null)] : null,
      sent ? [h("h3", {}, "What you sent"), p.sent.files.length ? h("div", { class: "small" }, "Files: " + p.sent.files.join(", ")) : null,
        p.sent.answers.length ? list(p.sent.answers.map(a => h("span", {}, h("b", {}, a.question + " "), a.answer))) : null,
        p.sent.note ? h("div", { class: "posting", style: "max-height:none" }, p.sent.note) : null] : null,
      p.drafted.length ? [h("h3", {}, "Likely questions for this role, with drafted answers"),
        h("div", { class: "small muted" }, p.draft_note),
        ...p.drafted.map(d => h("div", { class: "ask" }, d.probes ? h("div", { class: "kind" }, "Probes: " + d.probes) : null,
          h("div", {}, h("b", {}, d.question)),
          d.no_story ? h("div", { class: "none" }, "No story yet. " + d.angle + " ",
            h("a", { href: "#", class: "no-print", onclick: e => { e.preventDefault(); openStoryFind(key, d.probes || d.question); } },
              "Find a story"))
            : [h("div", { class: "small muted", style: "margin-top:4px" }, "From: " + d.stories.map(s => s.title).join(", ")),
              h("div", { class: "you" }, list(d.outline))]))]
        : [h("h3", {}, "They'll likely ask"), p.draft_note ? h("div", { class: "small muted" }, p.draft_note) : null,
          p.questions_note ? h("div", { class: "small muted" }, p.questions_note) : null,
          list(p.role_questions.length ? p.role_questions : p.expect),
          p.role_questions.length || questions || draft ? null : h("button", { class: "btn no-print", style: "margin:6px 6px 0 0",
            onclick: () => openPrep(key, false, true),
            title: "Questions for this role, written from the posting's asks (only the posting is sent to the model)" },
            "Write questions for this role"),
          draft ? null : h("button", { class: "btn no-print", style: "margin-top:6px", onclick: () => openPrep(key, true),
            title: "Questions this role is likely to bring up, with answer outlines from your story file and resume only" },
            "Draft answers from my stories")],
      p.practised.length ? [h("h3", {}, "Practised answers"),
        h("div", { class: "small muted" }, "Tightened in mock interviews, from what you said and your stories."),
        ...p.practised.map(a => h("div", { class: "ask" }, h("div", {}, h("b", {}, a.question)),
          h("div", { class: "you", style: "white-space:pre-wrap" }, a.improved)))] : null,
      h("h3", {}, "Ask them"), list(p.ask)));
  } catch (e) { showError(dialog, e); }
}
// A mock interview for one job: its likely questions one at a time, your answer, the chat model's feedback (streamed)
// and a tightened answer built only from what you said and your stories, which you can keep on the prep sheet.
async function openMock(key, voice = false) {
  const dialog = document.getElementById("dialog");
  dialog.classList.remove("with-chat");
  let m;
  try { m = await dialogLoad(dialog, "Getting the mock interview ready", () => api("/api/mock?key=" + encodeURIComponent(key)), { kind: "mock" }); }
  catch (e) { return showError(dialog, e); }
  if (voice) return openVoice(key, m);
  let n = 0, kept = 0, answered = 0, busy = null;
  const cut = t => { const f = [...t.matchAll(/^[\s#*_>]*tightened answer[\s*_:]*/gim)].pop(); return f ? t.slice(0, f.index) : t; };
  const top = (...more) => h("div", { class: "row no-print" }, h("button", { class: "btn ghost", onclick: () => openPrep(key) }, "← Prep sheet"),
    h("span", { style: "flex:1" }), ...more);
  const done = () => fill(dialog, h("div", { class: "prep" }, top(closeButton(closeDetails)),
    h("h2", {}, "Mock interview done"),
    h("p", {}, `${answered} answered, ${kept} saved to the prep sheet.`),
    h("button", { class: "btn", onclick: () => openPrep(key) }, "Back to the prep sheet")));
  const next = () => { n++; n < m.questions.length ? ask() : done(); };
  function ask() {
    const q = m.questions[n], box = h("textarea", { class: "mock-a", placeholder: "Your answer, as you'd say it", "aria-label": "Your answer" });
    const out = h("div", { class: "mock-fb" });
    const go = h("button", { class: "btn primary" }, "Get feedback");
    const skip = h("button", { class: "btn" }, "Skip");
    go.onclick = async () => {
      const answer = box.value.trim();
      if (!answer) return toast("Type an answer first");
      busy = new AbortController();
      go.disabled = box.disabled = skip.disabled = true;
      let reply = "", improved = "", note = "", stats = null, failed = null;
      fill(out, h("div", { class: "muted" }, busyNote(`Thinking… (${m.where.label}: ${m.where.model})`)));
      try {
        const r = await fetch("/api/mock/feedback", { method: "POST", signal: busy.signal,
          body: JSON.stringify({ key, question: q.question, answer }),
          headers: { "X-Jobwatch-Token": TOKEN, "Content-Type": "application/json" } });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
        const reader = r.body.getReader(), dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { value, done: end } = await reader.read();
          if (end) break;
          buf += dec.decode(value, { stream: true });
          let nl;
          while ((nl = buf.indexOf("\n")) >= 0) {
            const msg = JSON.parse(buf.slice(0, nl));
            buf = buf.slice(nl + 1);
            if (msg.text) { reply += msg.text; fill(out, h("div", { class: "msg bot" }, md(cut(reply)))); }
            if (msg.stats) { stats = msg.stats; improved = stats.improved || ""; note = stats.note || ""; }
            if (msg.error) failed = msg.error;
          }
        }
      } catch (e) { failed = e.name === "AbortError" ? "stopped" : e.message; }
      busy = null;
      if (failed && !reply) { go.disabled = box.disabled = skip.disabled = false; return fill(out, h("div", { class: "msg bot err" }, failed)); }
      answered++;
      const save = h("button", { class: "btn primary" }, "Save to the prep sheet");
      save.onclick = async () => {
        try {
          await api("/api/mock/save", { key, question: q.question, answer, improved });
          kept++; save.disabled = true; save.textContent = "Saved"; toast("Saved to the prep sheet");
        } catch (e) { toast(e.message); }
      };
      fill(out, h("div", { class: "msg bot" }, md(cut(reply))), answeredBy(stats, true),
        failed ? h("p", { class: "stopped" }, `Cut off: ${failed}`) : null,
        note ? h("div", { class: "small muted", style: "margin-top:6px" }, note) : null,
        improved ? h("div", { class: "ask", style: "margin-top:10px" }, h("div", { class: "kind" }, "Tightened answer"),
          h("div", { class: "you", style: "white-space:pre-wrap" }, improved), h("div", { class: "row", style: "margin-top:8px" }, save)) : null,
        h("div", { class: "row", style: "margin-top:10px" }, h("button", { class: "btn", onclick: next },
          n + 1 < m.questions.length ? "Next question" : "Finish")));
    };
    skip.onclick = next;
    fill(dialog, h("div", { class: "prep" }, top(h("button", { class: "btn", onclick: () => openVoice(key, m),
        title: "Hear the questions and answer out loud" }, icon("mic", 14), " Voice mode"), h("button", { class: "btn", onclick: done }, "End")),
      h("h2", {}, "Mock interview"),
      h("div", { class: "small muted" }, `Question ${n + 1} of ${m.questions.length} · ${m.where.local ? "private, runs on this computer"
        : isOrder(m.where) ? `answered by the first of your llm.order that can: ${m.where.label}` : m.where.label + " (cloud)"}`),
      q.probes ? h("div", { class: "kind", style: "margin-top:10px" }, "Probes: " + q.probes) : null,
      h("div", { class: "mock-q" }, q.question), box,
      h("div", { class: "row", style: "margin-top:8px" }, go, skip), out));
    box.focus();
  }
  m.questions.length ? ask() : done();
}
// The mock interview by voice, as a chat. The interviewer's question is read aloud (speechSynthesis, with a voice that
// runs on this computer; the speaker button mutes it), you answer into the microphone (MediaRecorder; the mic button or space starts and stops) and the recording
// goes to /api/mock/transcribe, the local speech-to-text server, and comes back as text you can correct. Never the
// browser's SpeechRecognition, which sends audio to a cloud service. Nothing is kept as audio. The questions come one at
// a time from /api/mock/next, so a follow-up model can choose them later. Finish gives the report (voiceReport).
const mmss = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
