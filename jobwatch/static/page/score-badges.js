"use strict";
// Whom to ask for a referral, or not to: use/skip/clear, with a few words about the person (the Referrals tab, and
// "Don't use" on a job card). `who` is the person's key.
async function rateContact(who, verdict, note) {
  return api("/api/referrals/rate", { who, verdict, note: note || "" });
}
// "Won't suggest NAME. Undo", for 8 seconds, every time someone is set to Don't use: Undo puts them back as they were
// (before: { verdict, note }); then(): what to redraw.
function skippedToast(p, before, then) {
  toast(`Won't suggest ${p.name}.`, async () => {
    try { await rateContact(p.key, before.verdict || "clear", before.note); } catch (e) { toast(e.message); return; }
    await then();
  }, "onward", "Undo", 8000);
}

// Whom to look for when you know nobody there (known: how many people you know there now).
const referralLink = (job, known = job.contacts.length) =>
  link(job.find_referral, known ? "more on LinkedIn ↗" : "Find someone who can refer you ↗");
// The people you know at a company, ONE PERSON TO A LINE (people you chose to ask first, then the strongest ties): name,
// role, why, the note you gave them (muted, quoted), and at the line's end a ★ for someone you chose to ask first and
// "Don't use" to stop suggesting them. Under the list: "+N more" and the way to find someone else, on a line of their own.
// The same list everywhere. `owner`: a job (key, contacts, find_referral) or the Company tab's view (no key). `most`: the
// rows shown before "+N more" (a card shows three, Details all); "+N more" opens the job's Details, or with `inPlace` (the
// Company tab, which has the room, and any list without a job) shows the rest there. `full`: rows that wrap and breathe (Details, the Company tab), else a card's slim rows,
// each cut at the line's end with the whole text on hover. `head`: a "You know 3 people here" line, for where nothing else
// says who they are. `extra`: more for the line under the list ("Who to contact" on a card).
// "Don't use" takes the row out in place: the next person takes its place, the count follows, nothing else is drawn
// again, and Undo puts the row back where it was.
function peopleList(owner, { most = Infinity, full = false, head = false, inPlace = false, extra = [] } = {}) {
  const gone = new Set();
  let cap = most;
  const root = h("div", { class: "know" });
  const dontUse = (p, row) => h("button", { class: "dont", type: "button", "aria-label": `Don't use ${p.name}`,
    title: "Never suggest this person: hidden from \"You know\" lines and referral drafts (undo right after, or in the Referrals tab under Not suggested)",
    onclick: async () => {
      try { await rateContact(p.key, "skip", p.note); } catch (e) { toast(e.message); return; }
      const at = owner.contacts.filter(c => !gone.has(c)).indexOf(p), held = row.contains(document.activeElement);
      gone.add(p);
      draw(held ? at : null);
      if (root.closest("#dialog")) detailsDirty = true;  // closing Details draws the page behind it again
      skippedToast(p, { verdict: p.verdict, note: p.note }, () => { gone.delete(p); draw(); });
    } }, "Don't use");
  const person = p => {
    const text = (p.position ? `${p.name} (${p.position})` : p.name) + (p.why ? ` — ${p.why}` : "");
    const row = h("div", { class: "person", role: "listitem", "data-who": p.key || null },
      h("span", { class: "ptext", title: text + (p.note ? ` “${p.note}”` : "") },
        contactName(p, "pname"),
        p.position ? h("span", { class: "prole" }, ` (${p.position})`) : null,
        p.why ? h("span", { class: "pwhy" }, ` — ${p.why}`) : null,
        p.note && !full ? h("span", { class: "pnote" }, ` “${p.note}”`) : null));
    const star = p.verdict === "use" ? h("span", { class: "pstar", title: "You chose to ask this person first", "aria-label": "Ask first" },
      "★", h("span", { class: "pstar-w" }, " Ask first")) : null;
    if (star || p.key) row.append(h("span", { class: "pctl" }, star, p.key ? dontUse(p, row) : null));
    // a full row's note has the row's whole width, under the name and the controls
    if (p.note && full) row.append(h("span", { class: "pnote" }, `“${p.note}”`));
    return row;
  };
  // `focusAt`: the place in the list to hand the keyboard to after a row went (the one now in its place, else the last)
  function draw(focusAt = null) {
    const live = owner.contacts.filter(p => !gone.has(p)), rows = live.slice(0, cap), rest = live.length - rows.length;
    const here = inPlace || !owner.key, open = here ? () => { cap = Infinity; draw(); } : () => openDetails(owner.key);
    const bits = [rest > 0 ? h("button", { class: "pmore-open", type: "button", onclick: open,
        title: here ? "Show everyone you know there" : "Everyone you know there, in the job's details" }, `+${rest} more`) : null,
      owner.find_referral !== undefined ? referralLink(owner, live.length) : null, ...extra].filter(Boolean);
    root.className = "know" + (full ? " full" : "");
    fill(root,
      head && live.length ? h("div", { class: "know-head" }, icon("users", 14), `You know ${plural(live.length, "person", "people")} here`) : null,
      rows.length ? h("div", { class: "plist" + (full ? " full" : ""), role: "list" }, rows.map(person)) : null,
      bits.length ? h("div", { class: "pmore know-more" }, rows.length ? null : icon("users", 14),
        bits.flatMap((b, i) => i ? [" · ", b] : [b])) : null);
    if (focusAt !== null) {
      const buttons = root.querySelectorAll("button.dont");
      (buttons[Math.min(focusAt, buttons.length - 1)] || root.querySelector(".know-more a, .know-more button"))?.focus();
    }
  }
  draw();
  return root;
}

function fitClass(score) { return score >= 75 ? "hi" : score >= 50 ? "mid" : "lo"; }
function fitWord(score) { return score >= 85 ? "Excellent fit" : score >= 75 ? "Strong fit" : score >= 50 ? "Fair fit" : "Weak fit"; }

// Who made a score (score.scorer_label): "claude-sonnet-5-5", or "Qwen3.5-9B-MLX-4bit (local)".
function scorerLabel(by) {
  const [backend, ...rest] = by.split(":"), model = rest.join(":");
  return backend === "local" && model ? `${model.split("/").pop()} (local)` : model || backend;
}
// Why a score is stale, for a tooltip: it was made under an older resume (stale_why "older_resume": it stays as made
// until you decide, see the scores note), or you marked it stale (it is scored again). Same words as scorestate.wording.
function staleNote(fit) {
  if (!fit || !fit.stale) return "";
  if (fit.stale_why !== "marked") return "scored under an older resume";
  return "marked stale" + (fit.stale_at ? ` on ${String(fit.stale_at).slice(0, 10)}` : "") + (fit.stale_reason ? `: ${fit.stale_reason}` : "");
}
// key: the job's, for its Rescore button and so a new score from /events can take this one's place. `stay`: the fit
// filter a card kept on Today fell under (see STAYING): a chip says so beside the ring. The ring carries the number
// and the colour; the fit word ("Excellent fit") is its title and aria-label, so colour is never the only signal.
// worth: the job's Worth it score (comps.worth, once the list's extra part has come), a muted line under must-haves.
// resume: the job's resume score (once the list's extra part has come), a second small badge beside must-haves.
// What changed the must-haves count since the score was made: degrees your profile meets (fit.reconciled) and
// personality traits a resume can't show (fit.soft_traits, softtraits.py), both left to the server. The ring's number is
// the score as made: it still holds the traits.
function countNote(fit) {
  const notes = [fit.must_haves_total === 0 ? "The posting lists no must-haves: every requirement it names is a nice-to-have, " +
      "so the fit score rests on those alone, and a high one does not mean every required skill is met. Read the posting." : null,
    fit.reconciled ? `Reconciled with your profile: ${fit.reconciled.join("; ")}` : null,
    fit.soft_traits ? `Not counted, a trait a resume can't show: ${fit.soft_traits.join("; ")} (the fit score was made with it)` : null];
  return notes.filter(Boolean).join(". ") || null;
}
function fitBox(fit, key, stay = 0, worth = null, docs = null) {
  if (!fit) return null;
  // A posting that lists no must-haves (every requirement it names is a nice-to-have) scores on those alone: a 100 there is
  // not "every required skill met", so the card says so in words instead of "must-haves 0/0" and "Excellent fit".
  const s = Math.round(fit.score), none = fit.must_haves_total === 0, word = none ? "No must-haves found" : fitWord(s);
  // Two parts: .fitring (the ring and the model that scored it, the card header's right-most column) and .fitstats
  // (must-haves, Worth it and the notes: light lines a job card puts under its title, with the chips)
  return h("div", { class: "fitbox scored" + (fit.stale ? " stale" : "") + (key && RESCORING.has(key) ? " rescoring" : ""),
                    "data-fit": key || null,
                    title: `${none ? `${s}/100 on nice-to-haves only` : `${word}: ${s}/100`}` +
                      (fit.stale ? ` (stale: ${staleNote(fit)})` : "") +
                      (fit.scored_by ? `, scored by ${scorerLabel(fit.scored_by)}` : "") +
                      (fit.fallback ? ` as a fallback (${fit.fallback})` : "") + `, read: ${contextRead(fit)}` },
    h("div", { class: "fitring" },
      h("div", { class: `ring ${fitClass(s)}`, style: `--p:${s}` },
        h("span", { role: "img", "aria-label": `Fit ${s} out of 100, ${word}` }, s),
        fit.stale ? h("i", { class: "stale-badge" + (fit.stale_why === "marked" ? " marked" : ""), title: staleNote(fit),
                             role: "img", "aria-label": staleNote(fit) }, icon("clock", 12)) : null,
        key ? rescoreButton(key) : null),
      standingChip(s), scorerTag(fit), localCheck(fit)),
    h("div", { class: "fitstats" },
      stay ? stayChip(s, stay) : null,
      h("small", { class: fit.reconciled || fit.soft_traits ? "reconciled" : null, "data-reconciled": fit.reconciled ? "1" : null,
                   "data-soft-traits": fit.soft_traits ? "1" : null, "data-no-must-haves": none ? "1" : null,
                   title: countNote(fit) },
        // in words when the posting lists none: a bare 0/0 reads as a failure, or as nothing to check
        none ? "no must-haves found" : `must-haves ${fit.must_haves_met}/${fit.must_haves_total}`),
      worthLine(worth),
      docs,
      storyMust(fit)));
}

// The badges of what is kept for a job: its resume score and its last ATS check, side by side. A job card keeps the
// place even while it is empty (:empty hides it), so a check run on the page puts its badge there at once (setAts;
// `keep` puts the new check on the record the card is drawn from, so a redraw shows it too).
function docBadges(rs, ats, key, compact = false, keep = null, gate = null) {
  const box = h("span", { class: "docscores" + (compact ? " compact" : ""), "data-docs": key });
  // the ready bar's "needs work" (prep-gate.js) holds only for the check it was found on: a new check redraws without it
  const draw = () => fill(box, resumeBadge(rs, key, compact), atsBadge(ats, key), prepGateBadge(gate));
  box.setAts = now => { keep?.(now); if (now !== ats) gate = null; ats = now; draw(); };
  box.setScore = now => { rs = now; draw(); };
  draw();
  return box;
}
const jobDocs = job => docBadges(seenJob(job).resume_score, job.prepare?.ats, job.key, false,
  now => { job.prepare = { ...job.prepare, ats: now }; }, job.prepare?.gate);
const appDocs = a => docBadges(seenJob(a).resume_score, a.ats, a.key, true, now => { a.ats = now; });
// A new ATS result goes to every place on the page that shows this job's badges, and to its Prepare button's dot.
function showAts(key, now) {
  document.querySelectorAll(`.docscores[data-docs="${CSS.escape(key)}"]`).forEach(el => el.setAts(now));
  document.querySelectorAll(`.prepare-go[data-prep="${CSS.escape(key)}"]`).forEach(el => el.mark?.());
}
// The record each job's badges were last drawn from, by key: what a dialog opened by key alone heads itself with.
const JOB_HEADS = new Map();
function seenJob(job) {
  if (job?.key && job.title) JOB_HEADS.set(job.key, job);
  return job;
}
// A dialog about one job is headed by that job, laid out like its card: logo, title at top left, company under it, then
// place, pay and the posting's link; at the right the dialog's own name as a small label, the fit ring and Close.
function jobHead(job, label, close) {
  const fit = job.fit_info || (typeof job.fit === "object" ? job.fit : null), s = fit?.score == null ? null : Math.round(fit.score);
  const tag = h("span", { class: "jh-label" }, label);
  const el = h("div", { class: "sd-head job-head" },
    monogram(job.company),
    h("div", { class: "jh-id" },
      h("h2", {}, job.title),
      h("div", { class: "jh-meta" }, h("b", {}, job.company), placeItem(job.locations || []),
        job.pay || job.told_pay || job.est_pay ? cardPay(job) : null,
        job.url ? link(job.url, "Posting ↗") : null)),
    tag,
    s == null ? null : h("div", { class: "jh-fit" }, h("div", { class: `ring ${fitClass(s)}`, style: `--p:${s}` },
      h("span", { role: "img", "aria-label": `Fit ${s} out of 100` }, s)), "fit"),
    closeButton(close));
  el.setLabel = word => { tag.textContent = word; };
  return el;
}
// A resume score that has just come in goes to the same places.
function showResumeScore(key, now) {
  document.querySelectorAll(`.docscores[data-docs="${CSS.escape(key)}"]`).forEach(el => el.setScore(now));
}
// The last ATS check kept for a job (prepare.saved_ats): "Keywords 7/12" (x of y real keywords; its color from the score,
// must-haves counting double), "older" once the posting or the resume has changed since. Nothing without a check or for
// a posting that names no keywords. It opens the keyword pass. Never a percentage to pass: no ATS has one.
function atsBadge(ats, key) {
  if (!ats || ats.score == null) return null;
  const f = atsFigures(ats), day = String(ats.at || "").slice(0, 10);
  return h("button", { class: `rscore ats ${fitClass(ats.score)}` + (ats.older ? " older" : ""), type: "button", "data-atsb": key,
    title: `Keyword pass: ${f.found} of the posting's ${f.total} real keywords in the resume's text` +
      (f.must[1] ? `, must-haves ${f.must[0]} of ${f.must[1]}` : "") + (day ? `, checked ${fmtDay(day)}` : "") +
      (f.todo ? `; ${f.todo} missing to decide on` : "") + (f.short ? `; ${f.short} hard requirement(s) you fall short of` : "") +
      ". It looks for the words the way an applicant tracking system's parser does; recruiters search by them, and there's " +
      "no score to pass. The resume score is a screener's judgement of what the resume shows." +
      (ats.older ? " Older: the posting or the resume has changed since." : "") + " Click for the keyword pass.",
    onclick: e => { e.stopPropagation(); openAts(key, ats); } },
    icon("search", 12), `Keywords ${f.found}/${f.total}`, ats.older ? h("small", {}, "older") : null);
}
// The kept check in a large dialog: the missing words, what would trip a parser, and Check again. Esc closes it.
function openAts(key, ats) {
  const back = document.activeElement;
  const shade = h("div", { class: "overlay story-shade ats-shade", style: "display:flex",
    onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog ats-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Keyword pass", tabindex: "-1" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    // back to the badge it was opened from (drawn again if the check was)
    (back?.isConnected ? back : document.querySelector(`[data-atsb="${CSS.escape(key)}"]`))?.focus();
  };
  const keys = e => { if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e); };
  document.addEventListener("keydown", keys, true);
  const panel = atsPanel({ key, prepare: { ats } }, true);
  panel.restore();
  const again = h("button", { class: "btn", type: "button", title: "Read the job's resume again and check it against the posting. " +
    "On this computer; nothing is changed." }, icon("refresh", 13), "Check again");
  again.onclick = async () => {
    const stop = buttonBusy(again, "Checking…", { usual: "ats" });
    again.disabled = true;
    const [state] = await panel.run();
    stop(state !== "err");
    again.disabled = false;
    fill(again, icon("refresh", 13), "Check again");
  };
  const job = JOB_HEADS.get(key);
  box.append(job ? jobHead(job, "Keyword pass", close)
    : h("div", { class: "sd-head" }, icon("search", 18), h("h2", {}, "Keyword pass"), closeButton(close)),
    h("div", { class: "sd-body" },
      h("p", { class: "muted small" }, "Which of the posting's real keywords the resume's text shows, read the way an applicant " +
        "tracking system's parser reads it, and what to do about each missing one."),
      panel.el, h("div", { class: "row", style: "margin-top:14px" }, again)));
  shade.append(box);
  document.body.append(shade);
  box.focus();
}

// A job's resume score (resumescore.py: a screener's read of the resume built for the job, kept with it): a small badge,
// "Resume 87" and the day. Nothing before one is kept, never a zero. It opens the job's details, where what the screener
// says is missing is listed (resumeScoreSection). `compact`: no day (an application's row).
function resumeBadge(rs, key, compact = false) {
  if (!rs || rs.score == null) return null;
  return h("button", { class: `rscore ${fitClass(rs.score)}` + (rs.older ? " older" : ""), type: "button", "data-rscore": key,
    title: `Resume score ${rs.score}/100: ${rs.met} of ${rs.total} must-haves seen` + (rs.date ? `, scored ${fmtDay(rs.date)}` : "") +
      (rs.by ? ` by ${scorerName(rs.by)}` : "") + "." + (rs.older ? " Older: the resume was rebuilt since." : "") +
      " Open the details to see what it says is missing.",
    onclick: e => { e.stopPropagation(); openDetails(key); } },
    icon("file", 12), `Resume ${rs.score}`,
    rs.older ? h("small", {}, "older") : !compact && rs.date ? h("small", {}, fmtDay(rs.date)) : null);
}
// The Resume score section of a job's details: the score, who made it and when, the screener's summary, the must-haves
// it says the resume doesn't show (a real gap, one a guardrail says is true, is marked: don't add it) and the other
// requirements it only partly meets. Nothing when no score is kept.
function resumeScoreSection(j) {
  const r = j.package && j.package.resume_score;
  if (!r) return null;
  const s = Math.round(r.score), gaps = r.gaps || [], unmet = r.unmet || [];
  return h("div", { class: "rs-sec", "data-resume-score": s },
    h("div", { class: "d-head" }, icon("file", 14), "Resume score"),
    h("div", { class: "rs-top" },
      h("div", { class: `ring ${fitClass(s)}`, style: `--p:${s}` }, h("span", { role: "img", "aria-label": `Resume score ${s} out of 100` }, s)),
      h("div", { class: "rs-facts" },
        h("div", {}, h("b", {}, `${r.must_haves_met} of ${r.must_haves_total}`), " must-haves seen in the resume"),
        h("div", { class: "muted small" }, `Scored ${fmtDay(localDay(r.scored_at))}` + (r.scored_by ? ` by ${scorerName(r.scored_by)}` : "") +
          (r.version ? ` · version ${r.version}` : "")),
        r.older ? h("div", { class: "muted small" }, h("b", {}, "Older:"), " the resume was rebuilt since this score.") : null)),
    // why a scorer ahead of that one was left out or failed (resumechain.py)
    (r.passed_over || []).map(p => h("p", { class: "small rs-passed" }, icon("info", 13),
      h("span", {}, h("b", {}, `${p.scorer.startsWith("claude") ? "Claude" : scorerName(p.scorer)} didn't score it: `), p.why))),
    r.summary ? h("p", { class: "small muted" }, r.summary) : null,
    (r.flags || []).map(f => h("p", { class: "small error" }, f)),
    h("h5", {}, gaps.length ? "What the screener says is missing" : "The screener found every must-have"),
    gaps.length ? h("ul", {}, gaps.map(g => h("li", {}, g.gap,
      g.real ? h("span", { class: "rs-real", title: `A real gap, so don't add it to the resume: ${g.real}` }, "real gap") : null))) : null,
    unmet.length ? [h("h5", {}, "Requirements not fully met"),
      h("ul", {}, unmet.map(u => h("li", {}, h("span", { class: `rs-v ${u.verdict}` }, VERDICT[u.verdict] || u.verdict),
        u.id.replace(/_/g, " "), u.kind === "must_have" ? h("span", { class: "muted small" }, " · must-have") : null)))] : null);
}

// The kept ATS check in a job's details: its badge under a heading of its own. Nothing without one.
function atsSection(j) {
  if (!j.ats || j.ats.score == null) return null;
  return h("div", { class: "rs-sec ats-sec" }, h("div", { class: "d-head" }, icon("search", 14), "ATS check"),
    docBadges(null, j.ats, seenJob(j).key));
}

// Rescore: a small button on the ring opens a dialog of the models the score can be made again with (the scoring
// chain first). The job is scored in the background with the one picked and no other: the person chose it, so a
// failure is never handed to another scorer. While it runs the dialog shows the shared wait panel, naming the model,
// with its seconds; a failure is said there in plain words with the list again, to try again or pick another model
// (the score the job had stays). A model that can't score now (paused, or past a credit cap) says so on its row and
// can't be picked. Closing the dialog leaves the run going: its new score arrives on /events and takes the ring's place.
const RESCORING = new Set();  // jobs being scored again: their ring spins until the event comes
const RESCORE_HEARD = new Map();  // key -> the open dialog's ear for that job's score event, ({ kind, data })
const RESCORE_WHERE = { claude: "Claude API", agy: "agy", local: "this Mac" };
const RESCORE_EXPECT = { claude: 60, agy: 90, local: 120 };  // a run's seconds on the first visit, by backend
// A model in the dialog's words. agy lists a model once per effort level, so the level is kept ("Sonnet 5.5
// (Medium)"): shortModel alone would name four rows alike. An id shortModel leaves as it is goes by agy's own name.
const rescoreModel = c => {
  const short = shortModel(c.model), effort = c.model.match(/-(low|medium|high|xhigh)$/i)?.[1].toLowerCase();
  if (short === c.model) return c.name || c.model;
  return effort ? `${short} (${effort === "xhigh" ? "XHigh" : effort[0].toUpperCase() + effort.slice(1)})` : short;
};
const rescoreName = c => c.model ? `${rescoreModel(c)} · ${RESCORE_WHERE[c.backend] || c.backend}` : RESCORE_WHERE[c.backend] || c.backend;
// a "backend:model" scored_by in the same words: "Sonnet 5.5 (Medium) · agy"
const scorerName = by => { const [backend, ...rest] = (by || "").split(":"); return rescoreName({ backend, model: rest.join(":") }); };
function rescoreButton(key) {
  const b = h("button", { type: "button", class: "rescore-btn", title: "Score again with a model you pick",
    "aria-label": "Score again" }, icon("refresh", 12));
  b.onclick = e => { e.stopPropagation(); openRescore(key); };
  return b;
}
async function openRescore(key) {
  const shade = h("div", { class: "overlay rescore-shade", style: "display:flex" });
  const box = h("div", { class: "dialog rescore-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Score again" }, h("p", { class: "muted" }, busyNote("Loading the models…")));
  let wait = null;
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", esc);
    wait?.finish(false); RESCORE_HEARD.delete(key);  // the run goes on: the page hears its score all the same
    triageLive?.();  // Quick triage, under this dialog, says a run is on
  };
  const esc = e => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  shade.onclick = e => { if (e.target === shade) close(); };
  document.addEventListener("keydown", esc);
  shade.append(box);
  document.body.append(shade);
  let d;
  try { d = await api(`/api/rescore?key=${encodeURIComponent(key)}`); }
  catch (e) { fill(box, h("p", { class: "small error" }, e.message)); return; }
  const usable = c => c.ready && !c.paused;
  let picked = d.choices.find(usable);  // the chain's order: the main scorer, even when it made this score
  const list = h("div", { class: "rescore-list", role: "radiogroup", "aria-label": "Model" });
  const draw = () => fill(list, d.choices.map(c => {
    const on = picked === c, now = `${c.backend}:${c.model}` === d.scored_by;
    const row = h("button", { type: "button", class: "rescore-pick" + (on ? " on" : "") + (c.paused ? " paused" : ""), role: "radio",
      "aria-checked": String(on), disabled: !usable(c),
      title: !c.ready ? `${c.backend} isn't set up here` : c.paused ? `Can't score now: ${c.paused}` : c.model },
      h("span", { class: "dot" }),
      h("span", { class: "pick-who" }, h("b", {}, rescoreModel(c)), h("span", { class: "muted small" }, ` · ${RESCORE_WHERE[c.backend] || c.backend}`),
        c.paused ? h("span", { class: "paused-why" }, icon("pause", 11), `Can't score now: ${c.paused}`) : null),
      h("span", { class: "tags" },
        c.role ? h("span", { class: "chip" }, c.role) : null,
        now ? h("span", { class: "chip on" }, "scored this") : null,
        h("span", { class: "cost " + c.backend }, c.cost)));
    row.onclick = () => { picked = c; draw(); };
    return row;
  }));
  draw();
  const head = h("div", { class: "row", style: "align-items:center" }, h("h2", { style: "flex:1;margin:0" }, "Score again"),
    closeButton(close, true));
  const failed = h("div", { class: "rescore-failed", role: "alert", hidden: true });
  const go = h("button", { class: "btn primary", type: "button" }, icon("refresh", 13), "Score again");
  const msg = h("span", { class: "small muted", role: "status" });
  go.disabled = d.running || !picked;
  const showList = () => fill(box, head,
    h("p", { class: "small muted" }, d.scored_by ? `Scored now by ${scorerName(d.scored_by)}${d.stale ? ` (stale: ${d.stale_note})` : ""}. ` +
      "Pick the model to score it again with; the new score replaces it." : "Pick the model to score it with."),
    failed, list,
    h("div", { class: "row", style: "margin-top:14px;align-items:center" }, go, msg));
  // The run, as the shared wait panel: the model's name, the seconds (since it began, for a dialog opened on a run
  // going on), a tip; then the dialog closes on its score, or shows why it failed above the list.
  const running = (c, since) => {
    const name = rescoreName(c);
    wait = waitScreen(`rescore-${c.backend}`, { title: `Scoring with ${name}`, inline: true, since,
      expected: RESCORE_EXPECT[c.backend] || 60, note: `Each call to the model gets up to ${d.timeout || 120} seconds.` });
    fill(box, head, h("p", { class: "small muted rescore-only" }, icon("lock", 12),
      `Only ${name} scores it. If it can't, this says why, and you pick again.`), wait.node,
      h("div", { class: "row", style: "margin-top:12px;align-items:center" },
        h("button", { class: "btn", type: "button", onclick: close }, "Close, keep it running"),
        h("span", { class: "small muted" }, "The new score shows on the page when it's done.")));
    RESCORE_HEARD.set(key, ({ kind, data }) => {
      RESCORE_HEARD.delete(key);
      wait.finish(kind === "score"); wait = null;
      if (kind === "score") return close();  // the ring, its toast and its note say the rest
      fill(failed, icon("alert", 15), h("span", {}, h("b", {}, data.why ? `${name} failed: ${data.why}.` : `${data.error}.`),
        d.scored_by ? " Try again, or pick another model; the score it had stays." : " Try again, or pick another model."));
      failed.hidden = false;
      picked = d.choices.find(x => x.backend === c.backend && x.model === c.model && usable(x)) || picked;
      d.running = false; go.disabled = !picked; fill(msg); draw(); showList();
      go.focus();
    });
  };
  go.onclick = async () => {
    go.disabled = true; msg.className = "small muted"; fill(msg, busyNote("Starting…"));
    try {
      await api("/api/rescore", { key, backend: picked.backend, model: picked.model });
      RESCORING.add(key);
      document.querySelectorAll(`[data-fit="${CSS.escape(key)}"]`).forEach(el => el.classList.add("rescoring"));
      failed.hidden = true;
      running(picked, Date.now());
    } catch (e) { msg.className = "small error"; msg.textContent = e.message; go.disabled = false; }
  };
  if (d.run) running(d.choices.find(c => c.backend === d.run.backend && c.model === d.run.model) || d.run, d.run.since * 1000);
  else showList();
}
// A line under the job's score on every card showing it (why a rescore failed, or which scorer made the score
// instead): muted, with an × to put it away. It stays until then, or the card is drawn again: a toast is easy to miss.
function cardNote(key, text, bad) {
  document.querySelectorAll(`[data-fit="${CSS.escape(key)}"]`).forEach(el => {
    el.querySelectorAll(".fit-note").forEach(n => n.remove());
    const note = h("div", { class: "small fit-note" + (bad ? " error" : ""), role: "status" }, h("span", {}, text),
      h("button", { type: "button", class: "note-x", title: "Dismiss", "aria-label": "Dismiss this note",
        onclick: e => { e.stopPropagation(); note.remove(); } }, icon("x", 11)));
    (el.querySelector(":scope > .fitstats") || el).append(note);
  });
}
// In Details, beside the score: why a fallback made it ("Sonnet 5.5 · agy was out of quota..."), kept with the score
// itself so it is there whenever Details opens, muted, with an × that puts it away for that score in this browser.
function fallbackNote(fit, key) {
  if (!fit?.fallback || !key) return null;
  const seen = `fallback-seen.${key}`, said = `${fit.scored_by}|${fit.fallback}`;
  if (remembered(seen, "") === said) return null;
  const note = h("div", { class: "small fallback-note", role: "note" }, icon("info", 13),
    h("span", {}, h("b", {}, `${scorerName(fit.scored_by)} stood in.`), ` The scorer before it couldn't: ${fit.fallback}`,
      localCheck(fit)),
    h("button", { type: "button", class: "note-x", title: "Dismiss", "aria-label": "Dismiss this note",
      onclick: () => { remember(seen, said); note.remove(); } }, icon("x", 11)));
  return note;
}
// A card with no score yet (a posting just read, being scored) has no rings to swap. On Today that card alone is drawn
// again (refreshTodayCard; `then[key]` is what the event itself said, for a server with no reason of its own yet).
// Elsewhere the page is drawn again, once for a burst of events, where it is.
let redrawTimer = 0;
function redrawUnscored(keys, then = {}) {
  const here = keys.filter(k => document.getElementById("job-" + k) && !document.querySelector(`[data-fit="${CSS.escape(k)}"]`));
  const alone = here.filter(k => tab === "today" && todayJobs.some(j => j.key === k));
  alone.forEach(k => refreshTodayCard(k, then[k]));
  if (here.length === alone.length) return;
  clearTimeout(redrawTimer);
  redrawTimer = setTimeout(() => redrawInPlace(true), 300);  // a score's own redraw: cards staying on Today stay
}

