"use strict";
// How an application's follow-up day relates to its next scheduled round (report.follow_kind, said by the server): "" for
// none, "hidden" before the round (shown nowhere: you are about to meet them), "after_round" after it, "plain" otherwise.
const followOf = a => a.place?.follow ?? a.follow ?? (a.follow_up ? "plain" : "");
const FOLLOW_TIP = "The day to check in if you haven't heard back.";
const FOLLOW_AFTER_TIP = "The day to check in after the round, if you haven't heard back.";
// The follow-up day's words, never a bare date: "Follow up Dec 3 · tomorrow" or "Follow up Dec 14 · after the round"
// (appstatus.follow_text says the same on the server). The card's field says the part after "Follow up".
const followWhen = (a, today) => `${fmtDay(a.follow_up, today)} · ${followOf(a) === "after_round" ? "after the round" : relDay(a.follow_up, today)}`;
const followWords = (a, today) => `Follow up ${followWhen(a, today)}`;
const followTip = a => followOf(a) === "after_round" ? FOLLOW_AFTER_TIP : FOLLOW_TIP;
function nextLine(a, today) {
  if (isOverStatus(a.status) || (!a.next_step && !a.follow_up)) return null;  // a rejected or withdrawn application has no next step or follow-up day
  const shown = a.follow_up && followOf(a) !== "hidden";  // a follow-up day before the next round is not shown at all
  if (!a.next_step && !shown) return null;
  const n = shown ? dayDiff(a.follow_up, today) : null;
  const urgency = n === null || parked(a) ? "" : n < 0 ? "late" : n === 0 ? "now" : n <= 3 && followOf(a) !== "after_round" ? "soon" : "";  // a parked one has no prompt
  return h("div", { class: "next " + urgency },
    a.next_step ? h("span", { class: "what" }, a.next_step) : null,
    shown ? h("span", { class: "when-chip", title: followTip(a) }, icon("calendar", 12), followWords(a, today)) : null);
}

// Whether the application cards show how far each got: a furthest stage is picked under Rejected.
function showsReach() { return appView.chip === "rejected" && !!appView.sub && appView.sub !== "none"; }

// Why an application is on you, in one line (the server's place.move): a round to prep, a follow-up due, a reply to send.
function moveLine(a) {
  const m = a.place && a.place.move;
  return m ? h("div", { class: "move-line", style: `--sc:${MOVE_COLORS[m.kind]}`,
    title: "Your move. It is also counted once in its Open chip." }, h("i", { class: "dot" }), h("b", {}, "Your move"), h("span", {}, m.text)) : null;
}

// Under an ended application when a furthest stage is picked under Rejected: the furthest stage, when it ended, the
// evidence as small chips ("rounds done: recruiter screen 11/12, technical 11/20"), and a button to its rounds
// timeline (the Details dialog).
function reachedBlock(a, d) {
  const r = a.reached;
  if (!r) return null;
  const known = !["unknown"].includes(r.stage), stage = (d.reach_stages || []).find(s => s.id === r.stage);
  return h("div", { class: "reached", style: `--sc:${known ? roundLook(r.stage === "other" ? "" : r.stage)[1] : "var(--muted)"}` },
    h("span", { class: "sp", title: stage ? stage.help : "The furthest stage the evidence below names" }, h("i", { class: "dot" }),
      `Furthest: ${stage ? stage.label : r.stage}`),
    a.status_at ? h("span", { class: "ev when", title: "The day it was marked " + (STAGE_NAMES[a.status] || a.status) },
      `${STAGE_NAMES[a.status] || a.status} ${fmtDay(localDay(a.status_at), d.today)}`) : null,
    r.evidence.map(e => h("span", { class: "ev" }, e)),
    h("button", { class: "btn ghost small", title: "Open the rounds timeline: add or fix a round", onclick: () => openDetails(a.key) },
      icon("calendar", 13), "Timeline"));
}
// -- The fields of an application card (cardfields.py builds them on the server from the structured rounds): the NEXT EVENT
// block (what, when, how, and a live "tomorrow" chip), then a grid of labelled fields (With, Prep, Previous round, Follow up, Pay,
// Progress), each with its own icon and colour and left out when it has no data. The notes are not on the card: a Notes button
// opens them as a dated timeline in a large dialog (openNotes).
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
function weekdayOf(day) { const [y, m, d] = day.split("-").map(Number); return WEEKDAYS[new Date(y, m - 1, d).getDay()]; }
// 15:00 as "3:00 PM"; meridiem false leaves the AM/PM off ("3:00").
function clock12(t, meridiem = true) {
  const [hh, mm] = t.split(":").map(Number);
  return `${hh % 12 || 12}:${String(mm).padStart(2, "0")}` + (meridiem ? (hh < 12 ? " AM" : " PM") : "");
}
// "3:00–3:45 PM" (the AM/PM said once when both ends share it), or "3:00 PM" when the length is unknown.
function timeRange(t, minutes) {
  if (!t) return "";
  if (!minutes) return clock12(t);
  const [hh, mm] = t.split(":").map(Number), end = (hh * 60 + mm + minutes) % 1440;
  const stop = `${String(Math.floor(end / 60)).padStart(2, "0")}:${String(end % 60).padStart(2, "0")}`;
  return (hh < 12) === (Math.floor(end / 60) < 12) ? `${clock12(t, false)}–${clock12(stop)}` : `${clock12(t)}–${clock12(stop)}`;
}
const HOW_ICON = { Phone: "phone", Onsite: "pin" };  // every other way is a video call
const howIcon = how => HOW_ICON[how] || "video";
// How far off an event is, in words, and whether it is close: today and tomorrow pulse, up to two days out is amber.
function eventRel(ev, today) {
  if (!ev.day) return { text: "date not set", n: null };
  const n = dayDiff(ev.day, today);
  const text = n === 0 ? (ev.time ? `today ${clock12(ev.time)}` : "today") : relDay(ev.day, today);
  return { text, n };
}
function eventBlock(a, d) {
  const c = a.card || {}, ev = c.event;
  if (!ev && !c.step) return null;
  if (!ev) return h("div", { class: "ev plain", "data-field": "step" }, h("span", { class: "ev-ico" }, icon("arrow", 20)),
    h("div", { class: "ev-main" }, h("div", { class: "ev-label" }, "Next step"),
      h("div", { class: "ev-what clamp2", title: c.step }, c.step)));
  const { text, n } = eventRel(ev, d.today), close = n !== null && n >= 0 && n <= 2;
  return h("div", { class: "ev" + (close ? " close" : ""), "data-field": "event" }, h("span", { class: "ev-ico" }, icon("calendar", 20)),
    h("div", { class: "ev-main" }, h("div", { class: "ev-label" }, "Next event"),
      h("div", { class: "ev-what" }, h("b", {}, ev.what),
        ev.final ? h("span", { class: "ev-final" + (ev.day ? "" : " unbooked"), "data-final": "1", title: "Flagged as the last round of the process" }, icon("flag", 12), "Final round") : null,
        ev.how ? h("span", { class: "ev-how", title: `Held by ${ev.how.toLowerCase()}` }, icon(howIcon(ev.how), 13), ev.how) : null),
      h("div", { class: "ev-when" },
        ev.day ? h("span", { class: "ev-day" }, `${weekdayOf(ev.day)} ${fmtDay(ev.day, d.today)}` + (ev.time ? ` · ${timeRange(ev.time, ev.length)}` : ""))
          : h("span", { class: "ev-day muted" }, "Date not set yet"),
        n !== null ? h("span", { class: "ev-rel" + (close ? " soon" : "") + (n === 0 || n === 1 ? " pulse" : ""),
          title: ev.day ? `${weekdayOf(ev.day)} ${fmtDay(ev.day, d.today)}` : "" }, text) : null),
      c.step ? h("div", { class: "ev-sub clamp2", title: c.step }, h("b", {}, "Next step "), c.step) : null));
}
// One person at the next event, on a line of their own (cardfields.who_list): the name linked to your LinkedIn conversation
// with them or their profile when jobwatch knows it, else to a LinkedIn people search for the name and company (the tooltip says which), the role muted after the
// name and a trailing tag ("coordinating") as a small muted chip. Text that is no name is shown as it was written, unlinked.
function personLine(p) {
  const rest = [p.role ? h("span", { class: "cpl-role" }, p.role) : null, p.tag ? h("span", { class: "cpl-tag" }, p.tag) : null];
  if (!p.name) return h("div", { class: "cpl", "data-person": "" }, h("span", { class: "cpl-name" }, p.text));
  const profile = p.kind === "profile", message = p.kind === "message";
  return h("div", { class: "cpl", "data-person": p.name }, h("a", { class: "cpl-name fl-link", href: p.url, target: "_blank", rel: "noopener noreferrer",
    "data-link": p.kind, onclick: e => e.stopPropagation(),
    title: message ? `Open your LinkedIn conversation with ${p.name} in a new tab`
      : profile ? `Open ${p.name}'s LinkedIn profile in a new tab` : `Search LinkedIn for ${p.name} in a new tab: no profile link is saved for them` },
    p.name, h("span", { class: "cpl-li" }, icon(message ? "chat" : "linkedin", 12))), ...rest);
}
// The pay on a card, one fact a line (cardfields.pay_lines): a small icon and label chip, then the figure. Only the lines that have
// a figure come from the server; the by-the-year lines end in the bold total a year. What was typed stays in Comps.
// Cash first: at a private company the bold line is Cash a year, the equity under it is paper (it can't be sold yet) and
// With paper equity is quieter still. Where nobody said whether the company is public or private, its equity line asks once.
const PAY_ICONS = { published: "building", told: "chat", asked: "target", offered: "badge", base: "banknote", bonus: "award",
  equity: "pie", signon: "gift", total: "trendup", paper: "layers" };
function payLines(lines, a) {
  const yearly = lines.findIndex(l => ["base", "bonus", "equity", "signon", "total"].includes(l.key));
  return h("div", { class: "cpay fl-val" }, lines.flatMap((l, i) => [h("div", { class: "cpay-line" + (l.bold ? " total" : "") +
    (l.paper ? " paper" : "") + (l.quiet ? " quiet" : "") + (i === yearly && i > 0 ? " first-year" : ""),
    "data-line": l.key }, h("span", { class: "cpay-chip", title: l.tip || l.label }, icon(PAY_ICONS[l.key] || "dollar", 12), l.label),
    h("span", { class: "cpay-val", title: l.tip || "" }, l.text, l.paper ? h("span", { class: "cpay-why" }, "paper: can't sell yet") : null)),
    l.ask && a ? listingAsk(a) : null]));
}
// Public or private? Set once for the company (its health), so its equity is counted as cash or kept apart as paper.
function listingAsk(a) {
  const set = listing => async () => {
    await api("/api/health", { company: a.company, listing });
    toast(`${a.company}: kept as ${listing}.`, async () => {
      try { await api("/api/health", { company: a.company, listing: "" }); render(); } catch (e) { toast(e.message); }
    }, "win", "Undo", 8000);
    render();
  };
  return h("div", { class: "cpay-ask", "data-ask": "listing",
    title: "A private company's equity is paper: its shares can't be sold yet, so it stays out of the cash a year. Set once per company." },
    icon("info", 12), "Public or private?",
    onceButton({ class: "btn small", title: `${a.company} is a public company: its equity counts in the total` }, "Public", set("public")),
    onceButton({ class: "btn small", title: `${a.company} is a private company: its equity is shown apart, as paper` }, "Private", set("private")));
}
// One labelled field: a tinted icon chip, a small label over the value. The pay spans the card's whole width.
const fieldBox = (id, ico, label, ...value) => h("div", { class: "fld" + (id === "pay" ? " wide" : ""), "data-field": id },
  h("span", { class: "fl-ico" }, icon(ico, 14)), h("div", { class: "fl-body" }, h("div", { class: "fl-label" }, label), ...value));
// A follow-up that is due, finished in a click: a dated line in the notes, then, in the field itself, when to check in
// next (in a week, a day you pick, or not at all). Undo (there and in the toast) takes the whole thing back.
function followDone(a) {
  // an action, not a status: an empty circle and a neutral outline until it is done; the green tick comes after
  const button = onceButton({ class: "btn small follow-done", title: "Mark done: notes that you followed up today, then asks when to check in again" },
    [icon("circle", 12), "Mark done"], async () => {
      const done = await api("/api/followup/done", { key: a.key });
      const undo = async () => {
        try { await api("/api/followup/undo", { key: a.key, ...done }); render(); } catch (e) { toast(e.message); }
      };
      const next = async (follow_up, words) => {
        await api("/api/track", { key: a.key, follow_up });
        toast(`${a.company}: ${words}.`, undo, "win", "Undo", 8000);
        render();
      };
      const body = button.closest(".fl-body");
      body.parentElement.classList.add("wide");  // the question and its answers get the card's whole width
      const choose =() => fill(body, h("div", { class: "fl-label" }, "Follow up"),
        h("div", { class: "fl-val follow-noted", role: "status" }, icon("check", 13), "Done, noted today. Next one?"),
        h("div", { class: "follow-next" },
          onceButton({ class: "btn small primary" }, "In a week", () => next("+7", "next follow-up in a week")),
          h("button", { class: "btn small", type: "button", onclick: pick }, "Pick a date…"),
          h("button", { class: "btn small ghost", type: "button", title: "No next follow-up",
            onclick: () => { toast(`${a.company}: follow-up done, none next.`, undo, "win", "Undo", 8000); render(); } }, "None"),
          onceButton({ class: "btn small ghost", title: "Not done after all: put the follow-up back" }, "Undo", undo)));
      const pick = () => {
        const when = h("input", { type: "date", "aria-label": "Next follow-up day" }), pad = n => String(n).padStart(2, "0");
        const iso = x => `${x.getFullYear()}-${pad(x.getMonth() + 1)}-${pad(x.getDate())}`;
        when.min = iso(new Date()); when.value = iso(new Date(Date.now() + 7 * 86400000));
        const set = onceButton({ class: "btn small primary" }, "Set", async () => {
          if (!when.value) return toast("Pick a day first.");
          await next(when.value, `next follow-up ${fmtDay(when.value, todayIso())}`);
        });
        when.onkeydown = e => { if (e.key === "Enter") set.click(); if (e.key === "Escape") choose(); };
        fill(body.querySelector(".follow-next"), when, set, h("button", { class: "btn small ghost", type: "button", onclick: choose }, "Back"));
        when.focus();
      };
      choose();
      body.querySelector(".follow-next button").focus({ preventScroll: true });
      toast(`${a.company}: follow-up done, noted today.`, undo, "win", "Undo", 8000);
      refreshQueueCount();
    });
  return button;
}
// `finish`: a due follow-up gets its Done button (the cards; the notes dialog only shows it).
function fieldGrid(a, d, { finish = false } = {}) {
  const c = a.card || {}, boxes = [];
  if (c.with?.length) boxes.push(fieldBox("with", "users", "With", h("div", { class: "fl-val fl-people" }, c.with.map(personLine))));
  if (c.prep) boxes.push(fieldBox("prep", "file", "Prep", h("div", { class: "fl-val" },
    // the sheet written for the next round (the Next event's), a menu of those that could be its, or that it has none yet
    // (then the other rounds' sheets sit in a menu of their own, never as the field's link)
    c.prep.sheet && d.sheets_base ? h("a", { class: "fl-link", href: d.sheets_base + encodeURIComponent(c.prep.sheet), target: "_blank", rel: "noopener",
      title: `Opens "${c.prep.title || c.prep.sheet}" in a new tab` + (c.prep.why ? ` (${c.prep.why})` : "") + ": the drill clips and the practice page are linked at its top",
      onclick: e => e.stopPropagation() }, c.prep.title || c.prep.sheet.replace(/\.html?$/i, ""))
      : !c.prep.sheet && c.prep.choices?.length && d.sheets_base ? sheetMenu(c.prep.choices, d.sheets_base, { cls: "fl-link fl-menu", label: "Choose a sheet ▾",
        title: `${c.prep.choices.length} prep sheets could be the next round's and nothing tells them apart: "${c.prep.choices.map(s => s.title).join('", "')}"` })
      : c.prep.missing ? [h("div", { class: "fl-none", title: sheetHow(c.prep.hint) }, "No prep sheet for this round yet"),
        d.sheets_base ? earlierSheets(c.prep.earlier, c.prep.earlier_label, d.sheets_base, "fl-link fl-menu") : null]
      : null,
    c.prep.note ? h("div", { class: "fl-sub clamp2", title: c.prep.note }, c.prep.note) : null)));
  if (c.last) boxes.push(fieldBox("last", "check", "Previous round", h("div", { class: "fl-val" }, h("b", {}, c.last.what),
    c.last.day ? ` · ${fmtDay(c.last.day, d.today)}` : "", c.last.outcome ? h("div", { class: "fl-sub clamp2", title: c.last.outcome }, c.last.outcome) : null)));
  if (c.follow) {
    const n = dayDiff(c.follow.day, d.today), late = n < 0 && !parked(a) ? " late" : n === 0 && !parked(a) ? " now" : "";
    boxes.push(fieldBox("follow", "clock", "Follow up", h("div", { class: "follow-row" },
      h("div", { class: "fl-val" + late, title: `${followWords(a, d.today)}. ${followTip(a)}` },
        followWhen({ ...a, follow_up: c.follow.day, place: { follow: c.follow.kind } }, d.today)),
      finish && n <= 0 ? followDone(a) : null)));
  }
  if (c.pay?.length) boxes.push(fieldBox("pay", "dollar", "Pay", payLines(c.pay, a)));
  if (a.rounds?.chip) boxes.push(h("div", { class: "fld wide", "data-field": "progress" }, h("span", { class: "fl-ico" }, icon("layers", 14)),
    h("div", { class: "fl-body" }, h("div", { class: "fl-label" }, "Progress"),
      // the bubble says "2 done · next: round 3": what and when it is are the Next event block's
      roundsChip(a.rounds, { when: false, open: () => openDetails(a.key), hint: "Click for the details and timeline" }))));
  return boxes.length ? h("div", { class: "cfields" }, boxes) : null;
}
// Notes: hidden on the card. The button (with the number of dated entries) opens a large dialog with the note as a dated timeline,
// newest first; the arrows step to the next application with a note ("3 of 12"), Esc closes and focus returns to the button.
const noteButtons = new Map();
let noteShown = [];  // the applications with notes in the list now: what the dialog's arrows step through
function notesButton(a, d) {
  if (!a.note) return null;
  const b = h("button", { class: "btn ghost notes-btn", type: "button", "aria-haspopup": "dialog",
    title: "Read the notes as a timeline, newest first", onclick: () => openNotes(a, d) }, icon("note", 14), "Notes",
    a.note_count ? h("span", { class: "nb", "aria-label": `${a.note_count} dated entries` }, String(a.note_count)) : null);
  noteButtons.set(a.key, b);
  return b;
}
function notesTimeline(a, d) {
  const entries = a.note_entries || [];
  return entries.length ? h("ol", { class: "note-tl" }, entries.map(e => h("li", { class: "nt" },
    h("span", { class: "nd" + (e.label ? "" : " undated"), title: e.day ? relDay(e.day, d.today) : "" }, e.day ? fmtDay(e.day, d.today) : e.label || "Undated"),
    h("div", { class: "nt-text" }, e.text))))
    : h("p", { class: "muted" }, "No notes yet.");
}
function openNotes(a, d) {
  const list = noteShown.some(x => x.key === a.key) ? noteShown : [a];
  refFrame(list.length, list.findIndex(x => x.key === a.key), { noun: "application", back: i => noteButtons.get(list[i].key),
    draw: (i, put, head) => {
      const x = list[i], ev = eventBlock(x, d), fl = fieldGrid(x, d);
      put(`Notes: ${x.company}, ${x.title}`, head(monogram(x.company), x.company, `${x.title} · ${stageLabel(x.status)}`),
        h("div", { class: "rk-body notes-body" },
          h("div", { class: "rk-col" }, h("div", { class: "rk-card" }, h("h4", { class: "rk-h" }, "Where it stands"),
            ev, fl, ev || fl ? null : h("p", { class: "muted small" }, "Nothing scheduled."))),
          h("div", { class: "rk-col" }, h("div", { class: "rk-card" }, h("h4", { class: "rk-h" }, "Notes, newest first"), notesTimeline(x, d)))));
    } });
}
function appCard(a, d, i = 0) {
  const card = h("div", { class: "card app" + (isEndedStatus(a.status) ? " ended" : "") + (showsReach() ? " reached-card" : ""), "data-key": a.key,
    style: `--sc:var(--s-${a.status});--i:${Math.min(i, 12)}` });
  const stage = stageSelect(a.status, d.stages);
  stage.className = "stage";
  stage.onchange = () => changeStage(a, d, stage);
  const closedOn = a.closed ? fmtDay(a.closed_day || localDay(a.closed), d.today) : "";
  const facts = [a.snoozed_until ? h("span", { class: "badge snooze", title: "Not counted as quiet until then" },
      `Snoozed until ${fmtDay(a.snoozed_until, d.today)}`) : null,
    a.closed_new ? h("button", { class: "badge closed-new", title: "The posting was taken down since you last looked. Click to clear this notice: the application stays tracked.",
      onclick: async () => { try { await api("/api/closed/dismiss", { key: a.key }); render(); } catch (e) { toast(e.message); } } },
      `closed ${closedOn}`) : null,
    cardPay(a),
    closedState(a) === "closed" ? `posting closed ${closedOn}` : closedState(a) === "checking" ? h("span", { class: "badge checking",
      title: "Found closed once. jobwatch looks again before calling it closed." }, "checking") : null].filter(Boolean);
  const view = () => { const [draftBtn, draftBox] = isEndedStatus(a.status) ? [null, null] : followupButton(a); fill(card,
    monogram(a.company, true),
    h("div", { class: "app-body" },
      h("div", { class: "app-head" },
        h("div", {},
          a.url ? jobTitleLink(a, "title") : h("span", { class: "title", style: "font-weight:700;font-size:17px" }, a.title),
          h("div", { class: "meta" }, h("b", {}, a.company), facts.map(f => [h("span", { class: "sep" }, "·"), f]),
            altLink(a) ? [h("span", { class: "sep" }, "·"), altLink(a)] : null),
          a.posted_as ? h("div", { class: "posted-line" }, postedAs(a)) : null,
          originLine(a)),
        stage,
        // the same fit ring a job card has (fitBox: tooltip, stale mark, score again), or its empty ring when not scored
        fitBox(a.fit_info, a.key) || noFitBox(a)),
      moveLine(a), eventBlock(a, d), fieldGrid(a, d, { finish: true }), showsReach() ? reachedBlock(a, d) : null,
      a.quiet ? quietBar(a, d) : null,
      h("div", { class: "app-foot" },
        h("span", { class: "when" }, a.applied_at ? `Applied ${fmtDay(a.applied_at, d.today)} · ${relDay(a.applied_at, d.today)}` : ""),
        h("div", { class: "acts" }, notesButton(a, d), sentChip(a), appDocs(a), d.reminders && !isOverStatus(a.status) ? bellButton(a) : null, draftBtn,
          // an application whose posting text was never read (or is gone) can read it from its link, as Today's cards do
          a.url && a.has_text === false ? postingControls(a, () => render()) : null,
          h("button", { class: "btn ghost", onclick: edit }, icon("pencil", 13), "Edit"),
          detailsButton(a))),
      draftBox)); };
  const edit = () => {
    const f = trackFields(a);
    fill(card, h("div", { class: "full" },
      h("h3", {}, `${a.company}: ${a.title}`), f.el,
      h("div", { class: "row actions" },
        h("button", { class: "btn primary", onclick: async () => {
          try { await api("/api/track", { key: a.key, ...f.values() }); render(); } catch (e) { toast(e.message); }
        } }, "Save"),
        h("button", { class: "btn", onclick: view }, "Cancel"))));
  };
  view();
  return card;
}

// The bell on an application card (only when the watchlist has follow_ups: reminders): a popover for a one-off
// Apple Reminders reminder, with a title ("Company: "), a day and time and an optional note.
function bellButton(a) {
  const wrap = h("span", { class: "bell-wrap" });
  const close = () => { wrap.querySelector(".bell-pop")?.remove(); document.removeEventListener("click", away, true); };
  const away = e => { if (!wrap.contains(e.target)) close(); };
  const open = () => {
    if (wrap.querySelector(".bell-pop")) return close();
    const title = h("input", { type: "text" }); title.value = `${a.company}: `;
    const soon = new Date(Date.now() + 86400000), pad = n => String(n).padStart(2, "0");
    const when = h("input", { type: "datetime-local" });
    when.value = `${soon.getFullYear()}-${pad(soon.getMonth() + 1)}-${pad(soon.getDate())}T09:00`;
    const note = h("textarea", { rows: 2, placeholder: "Optional note" });
    const save = async () => {
      try {
        await api("/api/remind", { key: a.key, title: title.value, due: when.value, note: note.value });
        close(); toast(`Reminder set for ${when.value.replace("T", " ")}: ${title.value.trim()}`);
      } catch (e) { toast(e.message); }
    };
    title.onkeydown = e => { if (e.key === "Enter") save(); if (e.key === "Escape") close(); };
    wrap.append(h("div", { class: "bell-pop", role: "dialog", "aria-label": "Remind me" },
      h("div", {}, h("label", {}, "Title"), title), h("div", {}, h("label", {}, "When"), when),
      h("div", {}, h("label", {}, "Note"), note),
      h("div", { class: "row" }, h("button", { class: "btn", onclick: close }, "Cancel"),
        h("button", { class: "btn primary", onclick: save }, "Remind me"))));
    document.addEventListener("click", away, true);
    title.focus(); title.setSelectionRange(title.value.length, title.value.length);
  };
  wrap.append(h("button", { class: "btn ghost", onclick: open, title: "Remind me about this (Apple Reminders)",
    "aria-label": "Remind me" }, icon("bell", 14)));
  return wrap;
}

// Under a quiet application: how long, what to do next (never done for you), and one-click ways to do it.
function quietBar(a, d) {
  const q = a.quiet, bar = h("div", { class: "quiet-bar" });
  const end = status => async () => {
    try {
      await api("/api/track", { key: a.key, status });
      toast(stageWords(a.company, status), async () => { await api("/api/track", { key: a.key, status: a.status }); render(); },
        TONES[status]);
      render();
    } catch (e) { toast(e.message); }
  };
  const snooze = async () => {
    try {
      const r = await api("/api/snooze", { key: a.key, days: 7 });
      toast(`${a.company}: follow up ${fmtDay(r.follow_up, d.today)}. A little patience goes a long way.`,
        async () => { await api("/api/track", { key: a.key, follow_up: a.follow_up || "" }); render(); });
      render();
    } catch (e) { toast(e.message); }
  };
  const view = () => fill(bar,
    h("div", {}, h("b", {}, `Quiet ${q.days} days`), h("span", { class: "why" },
      ` · posting ${q.posting_open ? "open" : "closed"} · ${q.advice}`)),
    q.contacts.length ? peopleList({ key: a.key, contacts: q.contacts }, { most: 3, head: true }) : null,
    h("div", { class: "acts" },
      h("button", { class: "btn ghost", onclick: snooze, title: "Push the follow-up a week out" }, "Snooze 7 days"),
      h("button", { class: "btn ghost", onclick: end("withdrawn") }, "Mark withdrawn"),
      h("button", { class: "btn ghost", onclick: end("rejected") }, "Mark rejected"),
      h("button", { class: "btn ghost", onclick: add }, "Add note")));
  const add = () => {
    const text = h("input", { type: "text", placeholder: "What happened? (dated for you)" });
    const save = async () => {
      try { await api("/api/track", { key: a.key, add_note: text.value }); render(); } catch (e) { toast(e.message); }
    };
    text.onkeydown = e => { if (e.key === "Enter") save(); };
    fill(bar, h("div", { class: "acts" }, text, h("button", { class: "btn primary", onclick: save }, "Save"),
      h("button", { class: "btn", onclick: view }, "Cancel")));
    text.focus();
  };
  view();
  return bar;
}

// "2 files · 3 answers", or a nudge to keep what was sent while it's fresh.
function sentChip(a) {
  const p = a.package || { files: 0, answers: 0, note: false };
  const parts = [p.files && `${p.files} file${p.files === 1 ? "" : "s"}`, p.answers && `${p.answers} answer${p.answers === 1 ? "" : "s"}`,
    p.note && "letter"].filter(Boolean);
  return h("button", { class: "sent-chip" + (parts.length ? "" : " empty-pkg"), onclick: () => openDetails(a.key),
    title: parts.length ? "What you sent with this application" : "Keep the resume and answers you sent, for when they call" },
    icon("clip", 13), parts.length ? parts.join(" · ") : "Add what you sent");
}

// Next step, follow-up day, day applied and note: shared by the edit and add forms. Editing a saved job (one with a
// key) has its title too, sent only when changed, so a save never retitles by itself.
function trackFields(a) {
  const title = a.key ? h("input", { type: "text", class: "own-title", "aria-label": "Title" }) : null;
  if (title) { title.value = a.title; title.placeholder = a.posted_as || a.title; }
  const nextStep = h("input", { type: "text", placeholder: "e.g. check in with the recruiter" }); nextStep.value = a.next_step || "";
  const round = h("select", {}, h("option", { value: "" }, "None"),
    Object.entries(ROUND_NAMES).map(([id, name]) => h("option", { value: id }, name)));
  round.value = a.round || "";
  const followUp = h("input", { type: "date" }); followUp.value = a.follow_up || "";
  const applied = h("input", { type: "date" }); applied.value = a.applied_at || "";
  const note = h("textarea", { placeholder: "Recruiter, referral, pay range, what you answered…" }); note.value = a.note || "";
  return {
    el: h("div", {},
      title ? h("div", {}, h("label", {}, "Title ", h("span", { class: "hint" }, a.posted_as
        ? `yours; posted as ${a.posted_as}. Empty goes back to it`
        : "change it if the role changed; the posting's stays shown as “posted as”")), title) : null,
      h("div", { class: "grid" },
      h("div", {}, h("label", {}, "Next step"), nextStep),
      h("div", {}, h("label", {}, "Round ", h("span", { class: "hint" }, "makes the next step a meeting")), round),
      h("div", {}, h("label", {}, "Follow up by ", h("span", { class: "hint" }, "shows under Your move on that day")), followUp),
      h("div", {}, h("label", {}, "Applied on"), applied)),
      h("label", {}, "Notes"), note),
    values: () => ({ next_step: nextStep.value, round: round.value, follow_up: followUp.value, applied_at: applied.value, note: note.value,
      ...(title && title.value.trim() !== a.title ? { title: title.value } : {}) }),
  };
}

// A job found somewhere else. A link to one job on a board jobwatch reads fills in the rest; for anything else
// (LinkedIn, a company's own site) give the company and title, and paste the posting so it can be scored.
// d: the Applications data (stages, today), or null to add a job to consider: scored first ("Score it", score-first.js),
// or straight to the queue.
function addForm(d) {
  const queued = !d;
  const url = h("input", { type: "text", placeholder: "https://…" });
  const company = h("input", { type: "text", placeholder: "Company" });
  const title = h("input", { type: "text", placeholder: "Job title" });
  const text = h("textarea", { rows: 5, placeholder: "Paste the posting here to score it and prep for it (not needed for a Greenhouse, Lever, Ashby, Workable, Workday, Rippling, Amazon, Oracle, SmartRecruiters, Avature, iCIMS, Jobvite or Taleo job link; a LinkedIn link needs it, since LinkedIn doesn't allow reading its postings)" });
  const stage = queued ? null : stageSelect("applied", d.stages);
  const f = queued ? null : trackFields({ applied_at: d.today });
  const msg = h("span", { class: "small error" });
  const add = h("button", { class: queued ? "btn" : "btn primary" }, queued ? "Add to the queue" : "Add");
  const score = queued ? h("button", { class: "btn primary", title: "Save it and score it now, without queueing it: you decide after" },
    icon("gauge", 14), "Score it") : null;
  const save = async (button, status) => {
    const buttons = [score, add].filter(Boolean), idle = [...button.childNodes];
    buttons.forEach(b => { b.disabled = true; });
    msg.textContent = "";
    const stop = buttonBusy(button, button === score ? "Saving it…" : "Adding…", { usual: "posting" });  // a link is read here
    try {
      const r = await api("/api/add", { url: url.value, company: company.value, title: title.value, text: text.value,
        status, ...(f ? f.values() : {}) });
      stop(true);
      const read = r.read ? " (read from the link)" : "";
      let said;
      if (button === score) {
        said = `Saved ${r.company}: ${r.title}${read}. Not queued.`;
        pinDeciding(r.key, "new");
        scoreFirst(r.key);
      } else {
        confetti(button, { count: 60, power: .8 });
        said = `${queued ? "📌 Queued" : "🎉 Added"} ${r.company}: ${r.title}${read}`;
        stopDeciding(r.key);
      }
      toast(said);
      if (!r.board_offer) return render();
      // Its company's board isn't watched: offer to watch it, here, until Done or No thanks
      fill(card, h("h3", {}, said), ...watchOffer(r.board_offer, () => render()));
    } catch (e) {
      stop();
      button.replaceChildren(...idle);
      msg.textContent = e.message;
      buttons.forEach(b => { b.disabled = false; });
    }
  };
  if (score) score.onclick = () => save(score, "new");
  add.onclick = () => save(add, queued ? "queued" : stage.value);
  const card = h("div", { class: "card" },
    h("h3", {}, queued ? "Add a job " : "Add an application ", h("span", { class: "hint" },
      queued ? "you found somewhere else (LinkedIn, a referral, a recruiter): score it, then decide whether to queue it"
        : "for a job you found somewhere else: a referral, a recruiter, LinkedIn")),
    h("label", {}, "Link to the posting ", h("span", { class: "hint" }, "on its own is enough for a board jobwatch reads")), url,
    h("div", { class: "grid" },
      h("div", {}, h("label", {}, "Company"), company), h("div", {}, h("label", {}, "Job title"), title),
      stage ? h("div", {}, h("label", {}, "Stage"), stage) : null),
    h("label", {}, "The posting ", h("span", { class: "hint" }, "(optional)")), text,
    f ? f.el : null,
    h("div", { class: "row actions" }, score, add, h("button", { class: "btn", onclick: () => card.remove() }, "Cancel"), msg));
  setTimeout(() => url.focus(), 0);
  return card;
}

