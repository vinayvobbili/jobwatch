"use strict";
// The labeled rows of a job card, always in this order, each with its icon. The first five are on every card (a dash
// when there's nothing), so each sits in the same place; Check and Note come last, only when there is one.
const CARD_ROWS = [["pay", "Pay", "dollar"], ["why", "Why", "bulb"], ["gaps", "Gaps", "target"],
  ["skills", "Skills", "zap"], ["people", "People", "users"], ["check", "Check", "alert", true], ["note", "Note", "pencil", true]];
const hasKids = c => [c].flat(Infinity).some(k => k !== null && k !== undefined && k !== false);
const none = () => h("span", { class: "kv-none" }, "—");
function cardRows(parts, left = []) {  // `left`: rows this card leaves out (the Company tab's, for people shown beside it)
  return CARD_ROWS.filter(([key, , , optional]) => !left.includes(key) && (!optional || hasKids(parts[key]))).map(([key, label, ic]) =>
    h("div", { class: "krow", "data-row": key }, h("div", { class: "klabel" }, icon(ic, 13), label),
      h("div", { class: "kv" }, hasKids(parts[key]) ? parts[key] : none())));
}
// Where the advice goes once the pay is known (see the pay poll), a dash until then.
const noAdvice = job => h("span", { class: "kv-none", "data-advice": job.key }, "—");
// The card's bottom line, in plain words (advice.verdict): apply, apply as a stretch, hold off, skip it, score it
// first (a job never scored, with only its pay to go on), or applied (your application already has this opening).
const VERDICT_ICON = { apply: "check", stretch: "zap", hold: "pause", skip: "x", score: "gauge", applied: "check" };
// The verdict's words; a verdict that counts jobs (`keys`) has its "N role(s)" or "N application(s)" as a link to them (countLink),
// and one that names an application (`named`: "your Detection Engineer application") has those words as the link.
function verdictNodes(job, v) {
  const at = v.keys?.length && v.named ? v.text.indexOf(v.named) : -1;
  if (at >= 0) return [v.text.slice(0, at), countLink(job, [v.named_key || v.keys[0]], v.named), v.text.slice(at + v.named.length)];
  const m = v.keys?.length && /^([\s\S]*?)(\d+ (?:other )?(?:roles?|applications?))([\s\S]*)$/.exec(v.text);
  return m ? [m[1], countLink(job, v.keys, m[2]), m[3]] : cityLinked(v.text, v.link);
}
function verdictLine(job) {
  const v = job.verdict, held = heldVerdict(job);
  if (held) return held;
  if (!v || NO_BOTTOM_LINE.includes(job.status)) return h("span", { "data-verdict": job.key, hidden: true });  // already decided
  return h("div", { class: `verdict ${v.call}`, "data-verdict": job.key, title: v.text },
    h("span", { class: "vic" }, icon(VERDICT_ICON[v.call] || "check", 14)), h("span", { class: "vtext" }, verdictNodes(job, v)));
}
// Who you know there, one person to a line (a card's three, then "+N more", which opens Details; the Company tab's panel
// passes more), or the way to find an introduction (see peopleList).
function peopleRow(job, most = 3, full = false) {
  const [whoButton, whoPanel] = job.key && job.title ? whoToContact(job) : [null, null];
  return [peopleList(job, { most, full, inPlace: full, extra: [whoButton] }), whoPanel];
}

// "Who to contact": who the posting and your notes name for the job, the people you know there and LinkedIn searches to
// open yourself, then a note to one of them (a LinkedIn note of 300 characters or less, and an email), written when
// asked (see outreach.py). Nothing is sent or saved. Returns [button, panel].
const WHO_LABEL = { manager: "Hiring manager", recruiter: "Recruiter", interviewer: "Interviewer", lead: "Team lead",
  contact: "Contact", connection: "Someone you know there" };
function whoToContact(job) {
  const out = h("div", { class: "who", hidden: true });
  const b = h("button", { class: "btn ghost who-btn", title: "Whom to contact about this job: who its posting and your notes " +
    "name, people you know there and LinkedIn searches to open. A note to one of them is drafted only when you ask; " +
    "nothing is sent." }, icon("users", 13), "Who to contact");
  let found = null;
  const show = async () => {
    out.hidden = !out.hidden;
    if (out.hidden || found) return;
    fill(out, loadingNote("Looking…"));
    try { found = await api(`/api/contact?key=${encodeURIComponent(job.key)}`); render(); }
    catch (e) { fill(out, h("div", { class: "problems" }, e.message)); }
  };
  const write = async index => {
    out.classList.add("spin");
    out.prepend(h("div", { class: "muted small" }, busyNote("Writing the note…")));  // render() replaces it with the note
    try { render(await api("/api/contact", { key: job.key, index }), index); }
    catch (e) { render(null, null, e.message); }
    out.classList.remove("spin");
  };
  const note = (r, index) => {
    const li = h("textarea", { class: "who-linkedin", rows: 4, "aria-label": "LinkedIn note" }); li.value = r.linkedin;
    const count = h("div", { class: "who-count" });
    const tally = () => { count.textContent = `${li.value.length}/300`; count.classList.toggle("over", li.value.length > 300); };
    li.oninput = tally; tally();
    const subject = h("input", { class: "who-subject", type: "text", "aria-label": "Subject" }); subject.value = r.subject;
    const body = h("textarea", { class: "who-body", rows: 7, "aria-label": "Email body" }); body.value = r.body;
    const copy = (text, what) => async () => {
      try { await navigator.clipboard.writeText(text()); toast(`Copied the ${what}`); } catch { /* the text is on the page to select */ }
    };
    return h("div", { class: "who-note" },
      h("div", { class: "small muted" }, r.person ? ["To ", contactName(r.person), r.written_by ? ` · written by ${r.written_by}` : null] : "No one chosen"),
      li, count, h("div", { class: "row" }, h("button", { class: "btn", onclick: copy(() => li.value, "LinkedIn note") }, "Copy note")),
      subject, body,
      h("div", { class: "row" },
        h("button", { class: "btn", onclick: copy(() => `Subject: ${subject.value}\n\n${body.value}`, "email") }, "Copy email"),
        h("button", { class: "btn ghost", onclick: () => write(index) }, "Redraft"),
        h("span", { class: "small muted" }, "A draft: read it and send it yourself.")),
      r.warnings.length ? h("div", { class: "problems" }, r.warnings.join("\n")) : null);
  };
  const render = (r = null, index = null, error = "") => {
    fill(out,
      found.existing ? h("div", { class: "who-existing" }, found.existing) : null,
      found.people.length ? found.people.map((p, n) => h("div", { class: "who-person" },
        h("b", { class: "who-name" }, contactName(p)),
        h("span", { class: `who-role ${p.source === "connection" ? "connection" : ""}` }, WHO_LABEL[p.role] || "Contact"),
        p.title ? h("span", { class: "small" }, p.title) : null,
        h("span", { class: "who-why" }, p.why),
        h("button", { class: "btn ghost", onclick: () => write(n) }, `Write a note to ${p.name.split(" ")[0]}`)))
        : h("div", { class: "muted" }, "No one is named in the posting or your notes" +
          (found.has_connections ? ", and you know no one there" : "") + ". Search for someone below."),
      h("div", { class: "who-search" }, found.search.map(s => link(s.url, s.label))),
      error ? h("div", { class: "problems" }, error) : null,
      r ? note(r, index) : null);
  };
  b.onclick = show;
  return [b, out];
}

// Every job card has this skeleton: the header (logo, title, company · place · age; the ring top right), the labeled
// rows, `above` (the queue's note box) and the actions at the bottom. `stage` is a chip before the title, on the
// company page, where a job can be at any status. The company's name opens that page.
// A posting's state: "closed" (found closed twice, a second look at least hours later), "checking" (found closed
// once) or "" (open). The server sends closed_state; an older one sends only `closed`.
const closedState = j => j.closed_state !== undefined ? j.closed_state || "" : j.closed ? "closed" : "";
// How a closed mark was confirmed (closed_how; store.CLOSED_HOW says the same): what the second look was.
const CLOSED_HOW = { page: "its page says so", listing: "gone from its board's listing", unreachable: "listing gone, page unreachable" };
function closedBadge(job) {
  const on = localDay(job.closed), state = closedState(job);
  return state === "closed" ? h("span", { class: "badge closed", title: "The posting was taken down: found closed on two looks." +
      (CLOSED_HOW[job.closed_how] ? ` (${CLOSED_HOW[job.closed_how]})` : "") },
      `closed ${fmtDay(on)}`)
    : state === "checking" ? h("span", { class: "badge checking", title: "Found closed once. jobwatch looks again before calling it closed." },
      "checking") : null;
}
// A score a job kept from before its posting was found closed: said calmly next to the Closed chip, never removed
// (nothing automatic scores a closed job any more; Score on its card still does). Only for a job now known closed.
const scoredWhileClosed = job => job.fit && closedState(job) === "closed"
  ? h("div", { class: "muted small scored-closed", title: "This job has a score, and its posting is closed now: nobody can apply." },
    "Scored while closed") : null;
// opts.people false: no People row (the Company tab lists the company's people once, in its left panel); opts.after is
// drawn under the rows (the "Who to contact" panel its action row opens).
// The quiet placeholder a card keeps for a part still to come (`kind`: pay, why, verdict).
const lateSkel = kind => h("div", { class: "skel late-skel " + kind, "aria-hidden": "true" });
// The Why row before the second call lands: what the fit rests on (the requirements the resume shows, else the lead of
// the scorer's summary, both of which come with the job in the first call), so the card has real bullets at once; the
// server's own replace them (whyRow). A job with neither has its place held.
function earlyWhy(job) {
  const fit = job.fit || {}, summary = (fit.summary || "").trim();
  const lead = summary.split(/(?<=[.!?])\s|;|,?\s+(?:but|though|however|while|although)\b/)[0].replace(/[.!?, ]+$/, "");
  const points = fit.score >= 60 && fit.strengths?.length  // advice.CLOSE
    ? fit.strengths.map(s => ({ sign: "favor", text: `Resume shows ${s}` }))
    : lead ? [{ sign: "note", text: lead, title: summary }] : [];
  return whyList({ key: job.key }, points) || lateSkel("why");
}
// A tab whose cards come first and their pay and advice after draws them again when those land: `drawLate(list, draw)`
// runs `draw` for that, with no rise-in, the new values fading in, and what was typed in a card (a note) kept.
let fadeLate = false;
function drawLate(list, draw) {
  const typed = [...list.querySelectorAll("input, textarea")].map(el => {
    const card = el.closest(".card.job");
    return { id: card?.id, n: [...card?.querySelectorAll("input, textarea") || []].indexOf(el), value: el.value,
      focus: el === document.activeElement ? [el.selectionStart, el.selectionEnd] : null };
  }).filter(t => t.id);
  fadeLate = true;
  try { draw(); } finally { fadeLate = false; }
  for (const t of typed) {
    const el = document.getElementById(t.id)?.querySelectorAll("input, textarea")[t.n];
    if (!el) continue;
    if (el.value !== t.value) el.value = t.value;
    if (t.focus) { el.focus(); try { el.setSelectionRange(...t.focus); } catch { /* not a text box */ } }
  }
}
function jobCard(job, actions, i = 0, above = null, stage = null, opts = {}) {
  const sep = () => h("span", { class: "sep" }, "·");
  const meta = [h("b", { class: "co", title: `See everything at ${job.company}`, role: "link", tabindex: 0,
    onclick: () => openCompany(job.company),
    onkeydown: e => { if (e.key === "Enter") openCompany(job.company); } }, job.company), placeItem(job.locations),
    age(job.age_days) ? h("span", { class: "posted", title: age(job.age_days, job.posted_approx) }, age(job.age_days, job.posted_approx).replace(/^posted /, "")) : undated(job),
    postedAs(job), altLink(job)]
    .filter(Boolean);
  // The title always leads its line, at the same spot on every card (muscle memory): the chips (the company page's stage,
  // new, closed, duplicate, staffing firm, same-title count) follow the company, place and age on the meta line.
  const tags = [stage, job.status === "new" ? h("span", { class: "badge new" }, "new") : null, closedBadge(job),
    dupeBadge(job.duplicate_of), knockoutBadge(job), travelBadge(job), staffingBadge(job), limitChip(job), returnshipBadge(job),
    job.same_title ? h("span", { class: "chip", title: `${job.same_title} more posting${job.same_title > 1 ? "s" : ""} with this title` },
      `+${job.same_title}`) : null].filter(Boolean);
  // An unscored job's "Score" button (scoreButton) has a twin that sits in the score slot, where the dash was.
  const scorer = job.fit ? null : actions.flat(Infinity).find(a => a && a.corner), corner = scorer?.corner;
  const late = !!job.extraPending;  // the tab's second call (pay, advice) hasn't landed: those places are held (lateSkel)
  CARD_NOTES.set(job.key, job.note);  // note-hold.js: the bottom line, when the advice is asked again
  const held = !!jobHold(job.note);
  const parts = {
    pay: late && !job.pay ? lateSkel("pay") : paySources(job),
    why: late ? earlyWhy(job) : whyRow(job),
    check: [knockoutLine(job), travelLine(job), linkNote(job),scoredWhileClosed(job), warnsLine(job)],
    gaps: gapsLine(job.fit, true, job.key),
    skills: job.keywords.length ? h("div", { class: "chips", title: job.keywords.join(", ") },
      job.keywords.map(k => h("span", { class: "chip hit" }, k))) : null,
    people: opts.people === false ? null : peopleRow(job),
    note: [dupeNote(job.duplicate_of),
      noteBlock(job.note, { open: job.key })],
  };
  const stay = stayingCut(job.key);  // kept on Today after a score under the fit filter, until the next refresh
  const docs = jobDocs(job);
  return h("div", { class: `card job fit-${job.fit ? fitClass(job.fit.score) : "none"}${fadeLate ? " late-in" : ""}`, id: "job-" + job.key,
    "data-stay": stay ? "1" : null, style: `--i:${Math.min(i, 12)}` },
    monogram(job.company, true),
    h("div", { class: "jc-id" },
      h("div", { class: "jc-title" }, jobTitleLink(job, "title")),
      h("div", { class: "meta jc-meta" }, meta.flatMap((m, n) => n ? [sep(), m] : [m]), tags),
      originLine(job),
      applyNextLine(job)),
    h("div", { class: "jc-rows" }, cardRows(parts, opts.people === false ? ["people"] : []), opts.after),
    // (a job with no score has a bottom line only for a special reason, so no place is held for it)
    held ? verdictLine(job) : late && job.fit ? lateSkel("verdict") : late ? null : verdictLine(job),
    above ? h("div", { class: "jc-note" }, above) : null,
    h("div", { class: "row jc-foot" }, corner ? actions.flat(Infinity).filter(a => a !== scorer) : actions),
    fitBox(job.fit, job.key, stay, job.worth, docs) || noFitBox(job, corner, docs));
}

// The same opening (or maybe) as a job already applied to, queued or skipped: flagged, never hidden. The pill is in the
// meta line (after the title, never before it); the warning itself is the first line of the card's Note row (dupeNote), in plain words.
function dupeBadge(d) {
  if (!d) return null;
  return h("span", { class: "badge dupe" + (d.strong ? "" : " maybe"), title: d.text },
    d.strong ? d.label : "Possible duplicate");
}
// The duplicate warning in plain words (no job key or posting id): its tooltip has the whole line, with them.
function dupeNote(d) {
  return d ? h("div", { class: "dupe-note", title: d.text }, d.note || d.text) : null;
}
// A job from a staffing firm: a calm neutral tag on the card's meta line (and in Comps and Details). Its tooltip says who
// decided: the person marked the company, or jobwatch guessed from the posting (filters.STAFFING_WHY). The card's Check
// row says what to do about it (ask the client's name), so the tag itself doesn't warn.
const STAFFING_TIPS = {
  marked: "Marked by you as a staffing firm.",
  via: "Found through a staffing firm: the end client is named, the firm is in the title (via ...).",
  guessed: "Guessed from the posting (the company's name, or wording such as “our client” or C2C). " +
    "Mark the company as a staffing firm to be sure." };
function staffingBadge(job) {
  return job?.staffing ? h("span", { class: "badge staffing", "data-staffing": job.staffing,
    title: STAFFING_TIPS[job.staffing] || "" },
    job.staffing === "via" && job.agency ? `via ${job.agency}` : "Staffing firm") : null;  // the client is named: the firm only
}
// A return-to-work program (a returnship: a paid role for people coming back after a career break), from its title or
// posting (returnship.py). `job.returnship` is the words that said so, quoted in the tooltip.
function returnshipBadge(job) {
  return job?.returnship ? h("span", { class: "badge returnship",
    title: `A return-to-work program: a paid role for people coming back after a career break. The posting says “${job.returnship}”.` },
    icon("refresh", 12), "Returnship") : null;
}
// The toggle in the job's details: marks the company (as the card shows it) a staffing firm, or takes the mark off. It
// saves at once; a failed save puts it back and says why; the toast undoes it. `onChange(job)` redraws the details.
function staffingToggle(j, onChange) {
  if (j.staffing === "via") return null;  // the client is named: the firm is in the title, and the client is no staffing firm
  const on = j.staffing === "marked";
  const b = h("button", { class: "btn small staff-toggle", type: "button", "aria-pressed": String(on),
    title: on ? "Take the staffing firm mark off this company" : "Mark this company as a staffing firm: its jobs go after other companies' in Apply next, never left out" },
    on ? "Marked as a staffing firm" : "Mark as a staffing firm");
  b.onclick = async () => {
    const to = !on, company = j.company;
    b.disabled = true;
    b.setAttribute("aria-pressed", String(to));
    b.textContent = to ? "Marked as a staffing firm" : "Mark as a staffing firm";
    let r;
    try { r = await api("/api/company/staffing", { company, staffing: to }); }
    catch (e) {
      b.disabled = false;
      b.setAttribute("aria-pressed", String(on));
      b.textContent = on ? "Marked as a staffing firm" : "Mark as a staffing firm";
      toast(`Not saved: ${e.message}`);
      return;
    }
    detailsDirty = true;
    toast(r.changed ? (to ? `Marked ${company} as a staffing firm` : `${company} is no longer marked as a staffing firm`)
      : r.line, r.changed ? async () => {
      try { await api("/api/company/staffing", { company, staffing: r.was }); } catch (e) { toast(`Not undone: ${e.message}`); return; }
      detailsDirty = true;
      onChange();
    } : null);
    onChange();
  };
  return b;
}
// A must-have the posting states that your own files say you'd answer No to (knockout.py): left out of the picks, Apply
// next and the digest, never hidden. The tag says so on the meta line; the Check row quotes the posting and your files,
// with Apply anyway (back in the picks for good) or, once kept, Flag again.
const koTip = k => k.hits.map(x => `${x.label}: “${x.quote}” (${x.you})`).join("\n");
// The tag names what you'd fail ("Missing must-have: AWS"), never a bare "No" that reads as "there is no must-have".
function knockoutBadge(job) {
  const k = job.knockout;
  const hits = (k?.hits || []).filter(x => x.kind !== "travel");  // travel has its own badge (travelBadge)
  if (!k || !hits.length) return null;
  const x = hits[0], more = hits.length > 1 ? ` +${hits.length - 1}` : "";
  const what = `Missing must-have: ${x.what || x.label || "see Check"}${more}`;
  return h("span", { class: "badge knockout" + (k.kept ? " kept" : ""), title: (k.kept ? "Kept in the picks anyway.\n" :
    "Left out of the picks: a must-have you'd answer No to.\n") + koTip(k) }, k.kept ? `${what} (kept)` : what);
}
function knockoutLine(job) {
  const k = job.knockout;
  if (!k) return null;
  const x = k.hits[0], more = k.hits.length > 1 ? ` +${k.hits.length - 1} more` : "";
  const b = h("button", { class: "btn small ghost", type: "button", title: k.kept
    ? "Leave it out of today's picks, Apply next and the digest again"
    : "Keep it in today's picks, Apply next and the digest for good, whatever the posting asks" },
    k.kept ? "Flag again" : "Apply anyway");
  const keep = to => api("/api/knockout/keep", { key: job.key, keep: to }).then(() => redrawInPlace(true));
  b.onclick = async () => {
    b.disabled = true;
    try { await keep(!k.kept); }
    catch (e) { b.disabled = false; toast(`Not saved: ${e.message}`); return; }
    toast(k.kept ? "Flagged again: left out of the picks" : "Kept: back in the picks for good", async () => {
      try { await keep(k.kept); } catch (e) { toast(`Not undone: ${e.message}`); }
    });
  };
  return h("div", { class: "ko-line", title: koTip(k) }, h("b", {}, `${x.label}:`), h("q", {}, x.quote),
    h("span", { class: "ko-you" }, `${x.you}${more}`), b);
}
// The card's Check row warnings: all but the duplicate one, which the Note row says (dupeNote).
function warnsLine(job) {
  const rest = (job.warnings || []).filter(w => !(job.duplicate_of && w === job.duplicate_of.text));
  return rest.length ? h("div", { class: "warns" }, rest.flatMap((w, i) => [i ? " · " : "", historyNodes(job, w)])) : null;
}
// The company-history warning ("at X before: 1 rejected (9/16), 2 open (applied 10/30, 11/2)") with its "2 open" a link to
// those applications (countLink); any other warning as it is.
function historyNodes(job, w) {
  const m = job.history?.keys.length && w === job.history.text && /^([\s\S]*\b)(\d+ open)\b([\s\S]*)$/.exec(w);
  return m ? [m[1], countLink(job, job.history.keys, m[2]), m[3]] : w;
}

