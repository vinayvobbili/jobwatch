"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: interview rounds, what you sent, and the chat.

// -- interview rounds: one application's rounds as a timeline (timeline.py). The server says each round's state: done,
// held (its time passed and no outcome yet), next, or scheduled (later ones). Nothing here makes a round up: what
// isn't scheduled is one dashed "Later rounds" node. Shown in the Details dialog and on the Company tab, as a chip
// and a strip of dots on the lists.
Object.assign(ICONS, {
  phone: "M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z",
  user: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  code: "M16 18l6-6-6-6M8 6l-6 6 6 6",
  clipboard: "M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2M9 2h6a1 1 0 0 1 1 1v2a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1zM9 13l2 2 4-4",
  layers: "M12 2 2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5",
  star: "M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z",
  heart: "M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z",
  coffee: "M18 8h1a4 4 0 0 1 0 8h-1M2 8h16v9a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V8zM6 1v3M10 1v3M14 1v3",
  gift: "M20 12v10H4V12M2 7h20v5H2zM12 22V7M12 7H7.5a2.5 2.5 0 0 1 0-5C11 2 12 7 12 7zM12 7h4.5a2.5 2.5 0 0 0 0-5C13 2 12 7 12 7z",
  chat: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z",
  trash: "M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6",
  expand: "M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7",
});
// The icon and colour of each kind of round.
const ROUND_LOOK = {
  recruiter_screen: ["phone", "#06b6d4"], coding_assessment: ["clipboard", "#84cc16"], hiring_manager: ["user", "#8b5cf6"], technical: ["code", "#f59e0b"],
  system_design: ["layers", "#ec4899"], panel: ["users", "#5a5cf2"], executive: ["star", "#f43f5e"],
  hr: ["heart", "#10b981"], informal: ["coffee", "#14b8a6"], offer_call: ["gift", "#22c55e"], "": ["chat", "#64748b"] };
const roundLook = kind => ROUND_LOOK[kind] || ROUND_LOOK[""];
const ROUND_MODES = ["Teams", "Zoom", "Google Meet", "Phone", "Onsite", "Video"];
const ROUND_OUTCOMES = ["Went well", "Mixed", "Went badly", "Moved forward", "Not moving forward"];
const ROUND_NEEDS_STEP = "This round comes from the next step: change the next step to move it";
function hhmm12(t) {
  if (!t) return "";
  const [hh, mm] = t.split(":").map(Number);
  return `${hh % 12 || 12}${mm ? ":" + String(mm).padStart(2, "0") : ""} ${hh < 12 ? "AM" : "PM"}`;
}
// "12 PM–1 PM" from a start and a length in minutes, just the start with no length, "" with no time.
function roundTimes(r) {
  if (!r.time) return "";
  if (!r.length) return hhmm12(r.time);
  const [hh, mm] = r.time.split(":").map(Number), end = hh * 60 + mm + r.length, p = n => String(n).padStart(2, "0");
  return `${hhmm12(r.time)}–${hhmm12(`${p(Math.floor(end / 60) % 24)}:${p(end % 60)}`)}`;
}
function roundDayName(day, today) {
  return new Date(day + "T12:00:00").toLocaleDateString("en-US", { weekday: "short" }) + " " + fmtDay(day, today);
}
// "Mon Nov 30 · 12 PM–1 PM · in 3 days": when a round is or was, `rel` adding how far off.
function roundWhen(r, today, rel = true) {
  if (!r.day) return "Date not set yet";
  return [roundDayName(r.day, today), roundTimes(r), rel ? relDay(r.day, today) : ""].filter(Boolean).join(" · ");
}
const roundClass = state => state === "next" ? "upnext" : state;  // .next is the Applications row's next-step line
const roundWord = r => r.state === "done" ? "Done" : r.state === "held" ? "Held" : r.state === "next" ? "Next" : "Later";
// The rounds of a summary (the lists' `rounds`) or of a timeline (the Details dialog's), one entry for each dot.
function roundMarks(rs) {
  return rs.marks || rs.items || (rs.dots || []).map((state, i) => ({ state, number: i + 1 }));
}
// How a round's dot looks, by where it stands: done, held (its time passed, no outcome recorded), upnext (the next one
// booked), scheduled (booked for later) or unbooked (no day yet). Each has a colour and a shape of its own.
const dotClass = m => (m.state === "next" || m.state === "scheduled") && "day" in m && !m.day ? "unbooked" : roundClass(m.state);
const DOT_WORDS = { done: "done", held: "time passed, no outcome recorded", upnext: "next", scheduled: "booked, later", unbooked: "not scheduled yet" };
const DOT_GLYPH = { done: "check", held: "question" };
// A dot's name, said on hover and by a screen reader: "Round 2: Panel · Mon Nov 30 12 PM · next".
function dotName(m, i, final) {
  const when = m.day ? [roundDayName(m.day, todayIso()), hhmm12(m.time)].filter(Boolean).join(" ") : "";
  return [`Round ${m.number || i + 1}` + (m.label ? `: ${m.label}` : ""), final ? "final round" : "", when, DOT_WORDS[dotClass(m)]]
    .filter(Boolean).join(" · ");
}
// The strip of dots: one for each round by its state, then the dashed one for what isn't scheduled (none once it is over).
// When the last round is flagged final (`finalAt` = its dot) the total is known: that dot is a flag, in its round's
// state colour, and no dashed "?" dot follows.
function roundDots(marks, over = false, finalAt = -1) {
  const dot = (cls, name, attrs, ...kids) => h("i", { class: "rd " + cls, role: "listitem", "data-more": name, "aria-label": name, ...attrs }, ...kids);
  return h("span", { class: "rdots", role: "list", "aria-label": "Interview rounds" },
    marks.map((m, i) => {
      const cls = dotClass(m), final = i === finalAt;
      return dot((final ? "flag " : "") + cls, dotName(m, i, final), final ? { "data-final": "1" } : {},
        final ? icon("flag", 10) : DOT_GLYPH[cls] ? icon(DOT_GLYPH[cls], 10) : null);
    }),
    over || finalAt >= 0 ? null : dot("later", "Later rounds: not scheduled yet", {}));
}
// The dots of a rounds summary or timeline, the final round's dot a flag.
function roundsDots(rs) {
  const marks = roundMarks(rs);
  const at = !rs.total ? -1 : rs.final_dot ?? marks.findIndex(i => i.final);
  return roundDots(marks, rs.over, at);
}
// The rounds in words: "2 done · next: round 3, final". `when` adds the next round's kind and day, for the places that
// don't show them beside it. An application that is over keeps the server's words ("2 rounds done").
function roundsWords(rs, { when = false } = {}) {
  if (rs.over) return rs.chip;
  const marks = roundMarks(rs), count = state => marks.filter(m => m.state === state);
  const done = count("done").length, held = count("held"), at = marks.findIndex(m => m.state === "next"), next = marks[at];
  if (!next && rs.total && done === rs.total) return done === 1 ? "the only round is done" : `all ${done} done`;
  const parts = [done ? `${done} done` : "none done yet"];
  if (held.length) parts.push((held.length === 1 ? `round ${held[0].number || marks.indexOf(held[0]) + 1}` : `${held.length} rounds`) + " passed: how did it go?");
  if (next) {
    const n = next.number || at + 1, final = rs.total && at === (rs.final_dot ?? marks.findIndex(i => i.final));
    const of = final ? ", final" : rs.total ? ` of ${rs.total}` : rs.typical ? ` of ~${rs.typical}` : "";
    if (dotClass(next) === "unbooked") parts.push(`round ${n}${of} not scheduled yet`);
    else {
      const detail = when ? [next.label, next.day && roundDayName(next.day, todayIso()), hhmm12(next.time)].filter(Boolean).join(" ") : "";
      parts.push(`next: round ${n}${of}` + (detail ? ` (${detail})` : ""));
    }
  } else if (!held.length) parts.push("none scheduled");
  return parts.join(" · ");
}
// The compact pill on the lists: only the dots. The rounds in words are its name and its bubble (on hover or the
// keyboard's focus), with the line of the dot the pointer is on under them. With `open` it is a button, `hint` saying
// what a click does. Null with no rounds.
function roundsChip(rs, { when = true, open = null, hint = "" } = {}) {
  if (!rs || !rs.chip) return null;
  const words = roundsWords(rs, { when }), marks = roundMarks(rs);
  const final = !rs.total ? -1 : rs.final_dot ?? marks.findIndex(m => m.final);
  const attrs = { class: "rchip" + (open ? " go" : ""), "data-bubble": words, "data-hint": hint,
    "aria-label": `Interview rounds: ${words}`, "aria-description": marks.map((m, i) => dotName(m, i, i === final)).join("; ") };
  return open ? h("button", { ...attrs, type: "button", onclick: open }, roundsDots(rs), icon("chevron", 12))
    : h("span", { ...attrs, role: "group", tabindex: "0" }, roundsDots(rs));
}
// One bubble for the page, for whatever carries data-bubble: its words, and under them the line of the part the
// pointer is on (data-more) or what a click does (data-hint). A native title shows neither for the keyboard nor both.
let bubbleEl = null, bubbleAt = null;
function bubbleHide() { bubbleEl?.remove(); bubbleEl = bubbleAt = null; }
function bubblePlace() {
  const r = bubbleAt.getBoundingClientRect();
  bubbleEl.style.left = bubbleEl.style.top = "0px";  // measured clear of the edges, so it takes its natural width
  const b = bubbleEl.getBoundingClientRect(), mid = r.left + r.width / 2;
  const x = Math.max(8, Math.min(mid - b.width / 2, document.documentElement.clientWidth - b.width - 8));
  const below = r.top - b.height - 10 < 8;
  bubbleEl.classList.toggle("below", below);
  bubbleEl.style.left = `${x}px`;
  bubbleEl.style.top = `${below ? r.bottom + 10 : r.top - b.height - 10}px`;
  bubbleEl.style.setProperty("--tail", `${mid - x}px`);
}
function bubbleShow(at, more = "") {
  if (bubbleAt !== at || !bubbleEl?.isConnected) {
    bubbleHide();
    bubbleAt = at;
    bubbleEl = h("div", { class: "bubble", role: "tooltip" });
    document.body.append(bubbleEl);
  }
  const under = more || at.dataset.hint;
  fill(bubbleEl, h("b", {}, at.dataset.bubble), under ? h("span", { class: more ? "bubble-more" : "bubble-hint" }, under) : null);
  bubblePlace();
}
document.addEventListener("pointerover", e => {
  const at = e.target.closest?.("[data-bubble]");
  if (!at) return bubbleHide();
  const part = e.target.closest("[data-more]");
  if (!part && bubbleAt === at && e.target.closest(".rdots")) return;  // between two dots: nothing flickers
  bubbleShow(at, part?.dataset.more);
});
document.addEventListener("pointerout", e => { if (!e.relatedTarget) bubbleHide(); });  // the pointer left the window
document.addEventListener("focusin", e => {
  if (e.target.matches?.("[data-bubble]:focus-visible")) bubbleShow(e.target);
});
document.addEventListener("focusout", bubbleHide);
document.addEventListener("click", bubbleHide, true);
document.addEventListener("keydown", e => { if (e.key === "Escape") bubbleHide(); }, true);
// the page moved under it: it follows what still has the focus (Tab scrolls to what it reaches) or the pointer, else goes
addEventListener("scroll", () => {
  if (bubbleAt) bubbleAt === document.activeElement || bubbleAt.matches(":hover") ? bubblePlace() : bubbleHide();
}, true);

// A dialog on top of the Details dialog (or the page): the app's dialog stack. One Esc closes the top one only.
const roundShades = [];
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || !roundShades.length) return;
  e.stopImmediatePropagation(); e.preventDefault();
  const top = roundShades[roundShades.length - 1];
  top.close();
}, true);
function roundShade(label, extra = "") {
  const shade = h("div", { class: "overlay rescore-shade rounds-shade", style: "display:flex" });
  const box = h("div", { class: "dialog rounds-dialog " + extra, role: "dialog", "aria-modal": "true", "aria-label": label });
  const was = document.activeElement;
  const entry = { close: () => {
    const at = roundShades.indexOf(entry);
    if (at < 0) return;
    roundShades.splice(at, 1); shade.remove(); was?.focus?.();
  } };
  shade.onclick = e => { if (e.target === shade) entry.close(); };
  shade.append(box);
  document.body.append(shade);
  roundShades.push(entry);
  return { box, close: entry.close };
}

// The form to add a round or change one: kind (with what each kind is), date, time, how long, who, where, outcome and
// a note. Enter saves, Esc cancels. A round the next step names can't be moved here: its day and time stay as the step says.
function roundForm(rs, r, { label, submit, cancel }) {
  const kind = h("select", { "aria-label": "Kind of round" }, rs.kinds.map(k => h("option", { value: k.id, title: k.help }, k.label)));
  kind.value = r.kind || "";
  const help = h("div", { class: "rhelp muted small" });
  const showHelp = () => { help.textContent = (rs.kinds.find(k => k.id === kind.value) || {}).help || ""; };
  kind.onchange = showHelp; showHelp();
  const locked = r.source === "next_step" && r.state !== "done";
  const day = h("input", { type: "date", "aria-label": "Date", title: locked ? ROUND_NEEDS_STEP : "The day it is or was", disabled: locked }),
    time = h("input", { type: "time", "aria-label": "Time", title: locked ? ROUND_NEEDS_STEP : "When it starts", disabled: locked }),
    length = h("input", { type: "text", placeholder: "45m", "aria-label": "How long", title: "How long it lasts: 30m, 1h" }),
    who = h("input", { type: "text", placeholder: "Dana Lee, Sam Ortiz", "aria-label": "Who you met or will meet" }),
    mode = h("select", { "aria-label": "Where" }, ["", ...ROUND_MODES, ...(r.mode && !ROUND_MODES.includes(r.mode) ? [r.mode] : [])]
      .map(m => h("option", { value: m }, m || "Where: not set"))),
    outcome = h("input", { type: "text", placeholder: "How did it go?", "aria-label": "How it went", list: "round-outcomes" }),
    note = h("textarea", { rows: 2, placeholder: "What to remember about it", "aria-label": "Note" });
  day.value = r.day || ""; time.value = r.time || ""; length.value = r.length ? `${r.length}m` : "";
  who.value = r.who || ""; mode.value = r.mode || ""; outcome.value = r.outcome || ""; note.value = r.note || "";
  const f = (text, el, cls = "") => h("label", { class: "rf " + cls }, h("span", {}, text), el);
  const form = h("form", { class: "rform", novalidate: true },
    f("Kind", kind), help, f("Date", day), f("Time", time), f("Length", length), f("With", who, "wide"), f("Where", mode),
    f("How it went", outcome, "wide"), f("Note", note, "wide"),
    h("datalist", { id: "round-outcomes" }, ROUND_OUTCOMES.map(o => h("option", { value: o }))),
    h("div", { class: "row actions wide" }, h("button", { class: "btn primary", type: "submit" }, label),
      h("button", { class: "btn", type: "button", onclick: cancel }, "Cancel"), h("span", { class: "muted small" }, "Enter saves, Esc cancels")));
  form.onsubmit = e => { e.preventDefault(); submit({ kind: kind.value, day: day.value, time: time.value, length: length.value,
    who: who.value, mode: mode.value, outcome: outcome.value, note: note.value }); };
  form.onkeydown = e => { if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); cancel(); } };
  form.focusFirst = () => kind.focus();
  return form;
}

// The Prep sheet button of one round: the sheet written for that round (the server matched its date, interviewer or
// kind; the tooltip names it, so a wrong match shows before the click), or a menu of the sheets that could be its,
// newest first. The next round (or one just held) with neither says it has none; any other shows nothing.
function roundSheet(r, rs, base) {
  if (!base) return null;
  const href = name => base + encodeURIComponent(name);
  if (r.sheet) return h("a", { class: "btn small", href: href(r.sheet), target: "_blank", rel: "noopener",
    title: `Opens "${r.sheet_title || r.sheet}" in a new tab (${r.sheet_why})` }, icon("file", 12), "Prep sheet");
  const choices = r.sheet_choices || [];
  if (r.sheet_menu && choices.length) return sheetMenu(choices, base, { cls: "btn small", label: "Prep sheet ▾", withIcon: true,
    title: `${choices.length} prep sheets could be this round's and nothing tells them apart: pick one` });
  if (!r.sheet_missing || !(r.state === "next" || r.state === "held") || !rs.sheet_choices?.length) return null;
  return h("span", { class: "rnone", title: sheetHow(r.sheet_hint) }, icon("file", 12), "No prep sheet for this round yet");
}
// A small menu of prep sheets ({name, title, modified}, newest first), opened by a button: the round's Prep sheet button
// and the card's Prep field share it. Esc closes the menu only (not a dialog under it), a click away or a pick closes it.
function sheetMenu(choices, base, { cls, label, title, withIcon }) {
  const href = name => base + encodeURIComponent(name);
  const wrap = h("span", { class: "sheet-pick" });
  const list = h("div", { class: "sheet-menu", role: "menu", "aria-label": "Prep sheets of this application" },
    choices.map(c => h("a", { role: "menuitem", href: href(c.name), target: "_blank", rel: "noopener",
      onclick: e => { e.stopPropagation(); close(); } },
      h("b", {}, c.title), h("small", {}, `modified ${fmtDay(c.modified)}`))));
  const button = h("button", { class: cls, type: "button", "aria-haspopup": "menu", "aria-expanded": "false", title,
    onclick: e => { e.stopPropagation(); wrap.classList.contains("open") ? close() : open(); } },
    withIcon ? icon("file", 12) : null, label);
  const away = e => { if (!wrap.contains(e.target)) close(); };
  const keys = e => { if (e.key === "Escape") { e.stopPropagation(); close(); button.focus(); } };  // not the dialog's Esc
  const close = () => {
    wrap.classList.remove("open"); button.setAttribute("aria-expanded", "false");
    document.removeEventListener("click", away, true); window.removeEventListener("keydown", keys, true);
  };
  // under the button, moved left as far as it takes to end inside its card (or the window): the Prep field sits in the
  // card's right column, which a smaller window or a scrollbar that takes room leaves narrower than the menu
  const fit = () => {
    list.style.left = "";
    const card = wrap.closest(".card, .rk-card");
    const edge = card ? card.getBoundingClientRect().right : document.documentElement.clientWidth;
    const over = wrap.getBoundingClientRect().left + list.offsetWidth + 10 - edge;  // offsetWidth: not the pop-in's scale
    if (over > 0) list.style.left = `${-Math.ceil(over)}px`;
  };
  const open = () => {
    wrap.classList.add("open"); button.setAttribute("aria-expanded", "true");
    fit();
    document.addEventListener("click", away, true); window.addEventListener("keydown", keys, true);
    list.querySelector("a")?.focus();
  };
  wrap.append(button, list);
  return wrap;
}
// One round of the timeline: its dot, kind, when, who and where, how it went (done), or what to do (next).
function roundNode(r, rs, ctx) {
  const [ic, color] = roundLook(r.kind), today = ctx.today, j = ctx.j;
  const open = mode => ctx.open(r, mode);
  const pieces = [r.who ? h("span", { class: "rwho" }, icon("users", 12), `with ${r.who}`) : null,
    r.mode ? h("span", { class: "rmode" }, r.mode) : null,
    r.length && !r.time ? h("span", { class: "rmode" }, `${r.length} min`) : null].filter(Boolean);
  const sheet = roundSheet(r, rs, j.sheets_base);
  const looks = dotClass(r) === "unbooked" ? " unbooked" : "";
  const li = h("li", { class: `rnode ${roundClass(r.state)}${looks}`, style: `--rc:${color};--n:${Math.min(r.number, 10)}`,
    "aria-current": r.state === "next" ? "step" : null, "data-round": r.id ?? "", "data-state": r.state },
    h("span", { class: "rdot", title: dotName(r, r.number - 1, r.final) }, icon(DOT_GLYPH[dotClass(r)] || ic, r.state === "done" ? 15 : 14)),
    h("div", { class: "rbody" },
      h("div", { class: "rtop" }, h("span", { class: "rnum" }, `Round ${r.number}`),
        h("b", { class: "rkind", title: (rs.kinds.find(k => k.id === r.kind) || {}).help || "" }, icon(ic, 13), r.label),
        h("span", { class: "rstate" }, roundWord(r)),
        r.final ? h("span", { class: "rtag final", title: "Flagged as the last round of the process" }, icon("flag", 11), "Final round") : null,
        r.inferred ? h("span", { class: "rtag", title: "Proposed from the dated lines of your notes, and added when you said so. Edit it to make it yours." },
          "inferred from your notes") : null),
      h("div", { class: "rwhen" }, roundWhen(r, today, r.state !== "done")),
      pieces.length ? h("div", { class: "rmeta" }, pieces) : null,
      r.state === "done" && (r.outcome || r.note) ? h("div", { class: "rnote" },
        r.outcome ? h("span", { class: "rout" }, icon("check", 11), r.outcome) : null, r.note ? h("span", {}, r.note) : null) : null,
      r.state === "next" && r.text ? h("div", { class: "rtext" }, icon("arrow", 12), h("span", {}, r.text)) : null,
      r.state === "held" ? h("div", { class: "rtext" }, icon("clock", 12), "That time has passed. Record how it went.") : null,
      h("div", { class: "racts" },
        r.state === "held" || r.state === "next" ? h("button", { class: "btn small" + (r.state === "held" ? " primary" : ""), type: "button",
          onclick: () => open("done") }, icon("check", 12), r.state === "held" ? "How did it go?" : "Mark done") : null,
        sheet,
        h("button", { class: "btn ghost small", type: "button", onclick: () => open(), title: "The whole round: notes, people, links",
          "aria-label": `Open round ${r.number}, ${r.label}` }, icon("expand", 12), "Open"))));
  return li;
}
// The rounds in order, then the dashed node for what isn't scheduled yet. A posting that names its process is a quiet hint.
function roundsList(rs, ctx) {
  const later = h("li", { class: "rnode later", style: "--rc:var(--muted)" },
    h("span", { class: "rdot" }, icon("plus", 13)),
    h("div", { class: "rbody" }, h("div", { class: "rtop" }, h("b", { class: "rkind" }, "Later rounds: not scheduled yet")),
      rs.typical ? h("div", { class: "rhint", title: "Read from the posting's words. jobwatch doesn't know which rounds you'll get." },
        `Typical, not confirmed: the posting says about ${rs.typical} rounds.`) : null));
  return h("ol", { class: "rtl", "aria-label": "Interview rounds, in order" }, rs.items.map(r => roundNode(r, rs, ctx)), rs.over || rs.total ? null : later);  // a flagged final round: nothing comes after
}
function roundsEmpty() {
  return h("div", { class: "rempty" }, icon("calendar", 26), h("div", {}, h("b", {}, "No rounds yet"),
    h("div", { class: "muted" }, "Add the first round when you have an interview, or set a next step.")));
}
// The rounds one application's dated notes say were held, shown only when the person asks (From notes): nothing offers
// them on its own. Each has its own box; one that may be counted already starts unticked and says why. Nothing is
// written until Add is pressed, and Cancel, Close or Esc leave everything as it was.
const countRounds = n => `${n} round${n === 1 ? "" : "s"}`;
function openFoundRounds(j, found, done) {
  const { box, close } = roundShade("Rounds in your notes");
  const ticked = new Set(found.filter(r => !r.unsure)), one = found.length === 1;
  const unsure = found.length - ticked.size;
  const add = h("button", { class: "btn primary", type: "button" });
  const problem = h("p", { class: "error", role: "alert", hidden: true });
  const sync = () => { add.disabled = !ticked.size; add.replaceChildren(ticked.size ? `Add ${countRounds(ticked.size)}` : "Add rounds"); };
  add.onclick = async () => {
    add.disabled = true;
    try {
      const r = await api("/api/rounds/found", { key: j.key, rounds: [...ticked].map(p => ({ day: p.day, kind: p.kind })) });
      close(); toast(`Added ${countRounds(r.added)} to the timeline. You can edit or delete ${r.added === 1 ? "it" : "them"} there.`);
      done(r);
    } catch (e) { sync(); problem.textContent = e.message; problem.hidden = false; }
  };
  fill(box, h("div", { class: "row", style: "align-items:flex-start" }, h("h2", { style: "flex:1" }, "Rounds in your notes"), closeButton(close)),
    h("p", { class: "muted" }, `${j.company}: ${j.title}. Your notes say ${countRounds(found.length)} ${one ? "was" : "were"} held that ${one ? "isn't" : "aren't"} on this timeline. `
      + (one ? "It is a guess from your words: read it first. Nothing is added until you press the button, and it is marked \"inferred\" so you can edit it."
        : "They are guesses from your words: read them first. Nothing is added until you press the button, and each is marked \"inferred\" so you can edit it.")),
    unsure ? h("p", { class: "muted" }, unsure === 1 ? "A round that may be counted already starts unticked, with the reason under it."
      : "Rounds that may be counted already start unticked, each with its reason.") : null,
    h("div", { class: "rfound" }, found.map(r => h("label", { class: "rfgroup" + (r.unsure ? " unsure" : "") },
      h("input", { type: "checkbox", checked: !r.unsure, onchange: e => { e.target.checked ? ticked.add(r) : ticked.delete(r); sync(); } }),
      h("div", {}, h("b", {}, r.label), ` · ${roundWhen(r, todayIso(), false)}`, r.who ? ` · with ${r.who}` : "",
        r.note ? h("div", { class: "muted small" }, `“${r.note}”`) : null,
        r.unsure ? h("div", { class: "rfwhy small" }, icon("alert", 12), h("span", {}, r.unsure)) : null)))),
    problem,
    h("div", { class: "row actions" }, add, h("button", { class: "btn", type: "button", onclick: close }, "Cancel")));
  sync();
}
// A button that runs once at a time: a second press while it waits does nothing (two presses once opened two dialogs,
// one behind the other). What goes wrong is said.
function onceButton(attrs, label, run) {
  const button = h("button", { type: "button", ...attrs }, ...[label].flat());
  button.onclick = async () => {
    button.disabled = true;
    try { await run(); } catch (e) { toast(e.message); }
    button.disabled = false;
  };
  return button;
}
// A round in full, in a large dialog: when, how long, where, who, the next step's words, how it went and the note, with
// edit, mark done and delete. Closing it (the button or Esc) leaves the Details dialog under it as it was.
function openRoundDialog(r0, rs, ctx, mode) {
  const { box, close } = roundShade("Interview round");
  let r = r0;
  const [, color] = roundLook(r.kind), j = ctx.j;
  const reload = rsNew => { rs = rsNew; r = rsNew.items.find(x => x.id === r.id); if (!r) return close(); show(); };
  const run = async body => { try { reload(await ctx.act({ ...body, id: r.id })); } catch { /* ctx.act told the person */ } };
  const show = (form) => {
    const [ic] = roundLook(r.kind), tile = (lbl, val) => val ? h("div", { class: "d-fact" }, h("div", { class: "lbl" }, lbl), h("div", { class: "val" }, val)) : null;
    const head = h("div", { class: "row", style: "align-items:flex-start;gap:14px" },
      h("span", { class: "rbig", style: `--rc:${color}` }, icon(r.state === "done" ? "check" : ic, 24)),
      h("div", { style: "flex:1" }, h("h2", { style: "margin:0" }, `Round ${r.number} · ${r.label}`),
        h("div", { class: "muted" }, `${roundWord(r)} · ${(rs.kinds.find(k => k.id === r.kind) || {}).help || ""}`)),
      closeButton(close));
    if (form) return fill(box, head, form);
    const del = h("button", { class: "btn ghost", type: "button", title: "Delete this round" }, icon("trash", 13), "Delete");
    del.onclick = () => {
      if (!del.dataset.sure) { del.dataset.sure = "1"; del.replaceChildren("Really delete?"); del.classList.add("danger"); return; }
      run({ action: "delete" });
    };
    fill(box, head,
      h("div", { class: "d-facts" }, tile("When", r.day ? roundDayName(r.day, ctx.today) + (r.state === "done" ? "" : ` · ${relDay(r.day, ctx.today)}`) : "Date not set yet"),
        tile("Time", roundTimes(r) || null), tile("Length", r.length ? `${r.length} min` : null), tile("Where", r.mode || null), tile("With", r.who || null)),
      r.text ? h("div", { class: "iv-banner" }, h("b", {}, "The next step says"), r.text) : null,
      r.outcome ? h("div", { class: "rbigout" }, icon("check", 14), r.outcome) : null,
      r.note ? h("div", { class: "rnote-full" }, r.note) : null,
      !r.outcome && !r.note && r.state === "done" ? h("p", { class: "muted" }, "No outcome or note yet. Edit the round to add how it went.") : null,
      h("div", { class: "row" },
        r.sheet ? sheetChip({ sheet: r.sheet, sheet_title: r.sheet_title }, j.sheets_base) : roundSheet(r, rs, j.sheets_base),
        j.url ? jobTitleLink(j, null, "Open the posting ↗") : null, altLink(j),
        h("span", { class: "muted small" }, r.source === "inferred" ? "Proposed from your notes (inferred). Edit it to make it yours."
          : r.source === "next_step" ? "Kept from your next step." : "Added by you.")),
      h("div", { class: "row actions" },
        r.state !== "done" ? h("button", { class: "btn primary", type: "button", onclick: () => form2("done") }, icon("check", 13), "Mark done") : null,
        h("button", { class: "btn", type: "button", onclick: () => form2("edit") }, icon("pencil", 13), "Edit"), del));
  };
  const form2 = how => {
    const f = roundForm(rs, how === "done" ? { ...r, day: r.day || ctx.today } : r, {
      label: how === "done" ? "Mark done" : "Save",
      submit: v => run({ action: how, fields: v }), cancel: () => show() });
    show(f); f.focusFirst();
  };
  show();
  if (mode === "done") form2("done");
}

// The Details dialog's section (and the Company tab's): a primary Add round button, the timeline or its empty state,
// and a quiet From notes button for rounds that were never recorded. `onChange(rs)` tells the caller (a list's chip,
// the page behind it) changed.
function roundsSection(j, onChange = () => {}) {
  const box = h("section", { class: "rounds", "aria-label": "Interview rounds" });
  const ctx = { j, today: todayIso() };
  let adding = false, said = "";  // said: what looking in the notes came to, when there is nothing to show
  ctx.act = async body => {
    try {
      const rs = await api("/api/rounds", { key: j.key, ...body });
      j.rounds = rs; detailsDirty = true; onChange(rs); draw();
      return rs;
    } catch (e) { toast(e.message); throw e; }
  };
  ctx.open = (r, mode) => openRoundDialog(r, j.rounds, ctx, mode);
  const draw = () => {
    const rs = j.rounds, n = rs.items.length;
    const addBtn = h("button", { class: "btn primary small radd", type: "button", "aria-expanded": String(adding),
      title: "Record an interview you have, had or are waiting to schedule", onclick: () => { adding = !adding; draw(); } }, icon("plus", 13), "Add round");
    const form = adding ? roundForm(rs, { state: "scheduled" }, { label: "Add round", cancel: () => { adding = false; draw(); },
      submit: async v => { try { await ctx.act({ action: "add", fields: v }); adding = false; draw(); toast("Round added."); } catch { /* told */ } } }) : null;
    const reread = async () => {
      try { j.rounds = (await api("/api/job?key=" + encodeURIComponent(j.key))).rounds; detailsDirty = true; onChange(j.rounds); draw(); }
      catch (e) { toast(e.message); }
    };
    const fromNotes = rs.from_notes ? onceButton({ class: "btn ghost small rnotes",
      title: "Look in your dated notes for rounds that were held and aren't here. Nothing is added until you say so." },
      [icon("note", 13), "From notes"], async () => {
        const found = (await api("/api/rounds/found?key=" + encodeURIComponent(j.key))).rounds;
        said = found.length ? "" : "Your notes name no round that isn't recorded already.";
        draw();
        if (found.length) openFoundRounds(j, found, reread);
      }) : null;
    fill(box, h("div", { class: "d-head rhead" }, icon("users", 14), "Interview rounds",
      n ? roundsChip(rs) : null,
      h("span", { style: "flex:1" }), addBtn), form, n ? roundsList(rs, ctx) : roundsEmpty(),
      // under the timeline, out of the way: it is for what was never recorded, and only when asked
      fromNotes ? h("div", { class: "rfoot" }, fromNotes, said ? h("span", { class: "muted small rsaid", role: "status" }, said) : null) : null);
    if (form) form.focusFirst();
  };
  draw();
  return box;
}
// On the Company tab: the chip and dots for an application, and a button that opens its whole timeline right there.
function roundsLine(j) {
  if (!j.rounds && !APPLIED.includes(j.status)) return null;
  const chipBox = h("span", {}), body = h("div", { class: "rbox" });
  const drawChip = () => fill(chipBox, roundsChip(j.rounds, { open: () => btn.click(), hint: "Click to show or hide the timeline" })
    || h("span", { class: "rchip none" }, "No rounds yet"));
  let open = false;
  const btn = h("button", { class: "btn ghost small rtoggle", type: "button", "aria-expanded": "false" });
  const label = () => btn.replaceChildren(icon("chevron", 12), open ? "Hide timeline" : j.rounds ? "Timeline" : "Add a round");
  btn.onclick = async () => {
    open = !open; btn.setAttribute("aria-expanded", String(open)); label();
    if (!open) return body.replaceChildren();
    try {
      const full = await api("/api/job?key=" + encodeURIComponent(j.key));
      body.replaceChildren(roundsSection(full, rs => {
        j.rounds = rs.items.length ? rs : null; drawChip(); }));
    } catch (e) { toast(e.message); open = false; label(); }
  };
  drawChip(); label();
  return h("div", { class: "rline" }, chipBox, btn, body);
}

async function openDetails(key) {
  const overlay = document.getElementById("overlay"), dialog = document.getElementById("dialog");
  dialog.classList.remove("with-chat");
  overlay.style.display = "flex";
  try {
    const j = await dialogLoad(dialog, "Opening the job", () => api("/api/job?key=" + encodeURIComponent(key)), { kind: "details" });
    dialog.classList.add("with-chat");
    const alt = altLink(j);
    const sheetSlot = h("div", { style: "display:contents" }, sheetChip(j, j.sheets_base));
    // a round added, moved or finished changes which sheet is the one to start with
    const sheetAfter = async () => {
      try {
        const now = await api("/api/job?key=" + encodeURIComponent(j.key));
        fill(sheetSlot, sheetChip(now, now.sheets_base));
      } catch (e) { toast(e.message); }
    };
    fill(dialog,
      h("div", {},
        h("div", { class: "row", style: "align-items:flex-start" }, h("h2", { style: "flex:1" }, j.title), fitBox(j.fit, j.key) || noFitBox(j),
          closeButton(closeDetails)),
        fallbackNote(j.fit, j.key),
        // the "·" before the link stays on the text's last line, so a wrapped link never starts a line with a dot
        h("div", { class: "meta" }, [j.company, j.locations.join("; "), j.pay || (j.told_pay ? `${j.told_pay} told by the recruiter`
          : j.est_pay ? j.est_pay.label.replace(/^Est\. /, "est. ") : "pay not posted")].filter(Boolean).join(" · ") + (alt ? " ·" : ""), alt),
        j.posted_as ? h("div", { class: "meta" }, postedAs(j)) : null,
        h("div", { class: "staff-row" }, staffingBadge(j), staffingToggle(j, () => openDetails(j.key)), returnshipBadge(j)),
        detailsFacts(j),
        appliedElsewhere(j),
        j.meeting ? h("div", { class: "iv-banner" },
          h("b", {}, `${j.meeting.round_label || j.meeting.label} · ${fmtDay(j.meeting.day)} · ${meetingTime(j.meeting)} · ${relDay(j.meeting.day, todayIso())}`),
          j.next_step) : j.next_step || j.follow_up ? nextLine(j, todayIso()) : null,
        sheetSlot,
        APPLIED.includes(j.status) || j.rounds?.items.length ? roundsSection(j, sheetAfter) : null,
        j.note ? [h("div", { class: "d-head" }, icon("calendar", 14), "History"),
          h("div", { class: "note-full", title: "The whole note, newest first" }, noteTimeline(j.note))] : null,
        linkNote(j),
        j.duplicate_of ? h("div", { class: "warns" }, dupeBadge(j.duplicate_of), " ", dupeNote(j.duplicate_of)) : null,
        payRow(j),
        payWhy(j),
        j.why_points?.length ? h("div", { class: "gaps full whybox" }, h("b", { class: "gaps-head" }, "Why"),
          whyBullets(j.why_points)) : null,
        gapsLine(j.fit),
        storyNote(j.fit),
        whyScore(j.fit),
        resumeScoreSection(j),
        atsSection(j),
        peopleList(j, { full: true, head: true }),
        h("div", { class: "row actions" }, j.url ? jobTitleLink(j, null, "Open the posting ↗") : h("span", { class: "small muted no-url" }, "This posting has no link of its own."), detailsScore(j),
          j.candidate_home ? h("span", { title: "This company's own Workday account: sign in to see where your application stands" },
            link(j.candidate_home, "Your applications there ↗")) : null,
          APPLIED.includes(j.status) ? [j.sheets?.length && j.sheets_base
            ? h("a", { class: "btn", href: j.sheets_base + encodeURIComponent(j.sheets[0]), target: "_blank", rel: "noopener",
              title: `Your prep sheet, ${j.sheets[0]}, in a new tab` }, "Prep sheet ↗")
            : h("button", { class: "btn", onclick: () => openPrepPage(j.key),
              title: "Their asks next to your resume, gaps, what you sent, questions to expect, in a new tab" }, "Prep sheet ↗"),
            h("button", { class: "btn", onclick: () => openPrep(j.key),
              title: "Find a story, a mock interview and drafted answers for this job" }, "Practice")] : null,
          h("span", { class: "muted small" }, "· key "), h("code", { class: "small" }, j.key)),
        APPLIED.includes(j.status) || hasPackage(j.package) ? sentSection(j) : null,
        gapChips(j.skills),
        j.text ? [h("div", { class: "d-head" }, icon("file", 14), "The posting"), h("div", { class: "posting" }, j.text)] : null),
      h("div", { class: "job-chat" }, chatBox({
        key: j.key, about: ` about ${j.company}`, intro: `Ask anything about ${j.title}: how you fit, what to lead with, how to prepare.`,
        suggestions: APPLIED.includes(j.status)
          ? ["Prep me for a recruiter call about this role", "What did I tell them? Sum up what I sent",
            "What are they likely to ask in interviews?", "Draft a short follow-up note to the recruiter"]
          : ["How well do I fit this role, honestly?", "What should my resume lead with for this one?",
            "What are they likely to ask in interviews?", "Draft a short note to a recruiter here"],
      })));
    watchPay([j], "details");
  } catch (e) { dialog.classList.remove("with-chat"); showError(dialog, e); }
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
  note.value = j.note || "";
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
// A note's dated lines, newest first, as [day, text]: notes grow a dated line at a time (prep.note_entries does
// the same for the standalone page). Text before the first dated line has no day.
function noteEntries(note) {
  return String(note || "").trim().split(/\s+/).join(" ").split(/\s(?=\d{4}-\d{2}-\d{2}: )/)
    .map(p => { const m = p.match(/^(\d{4}-\d{2}-\d{2}): (.*)$/); return m ? [m[1], m[2]] : ["", p]; })
    .filter(e => e[1]).reverse();
}
function noteTimeline(note) {
  return h("ul", { class: "timeline" }, ...noteEntries(note).map(([day, text]) =>
    h("li", {}, h("span", { class: "day" }, day), h("span", {}, text))));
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
async function openVoice(key, m, among = null) {
  const dialog = document.getElementById("dialog");
  dialog.classList.remove("with-chat");
  const transcript = [];   // {question, answer, seconds}: a skipped question has no answer
  const synth = window.speechSynthesis;
  const canRecord = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  let current = null, rec = null, pending = null, working = true, voiceOn = remembered("mock.voice", "on") === "on", total = 0, over = false;
  const log = h("div", { class: "vm-log", "aria-live": "polite" });
  const mic = h("button", { class: "mic", type: "button", "aria-label": "Start answering", title: "Start and stop answering (space)" }, icon("mic", 28));
  const time = h("div", { class: "vm-time" }, "0:00");
  const levels = Array.from({ length: 28 }, () => h("i"));
  const hint = h("div", { class: "vm-hint" });
  const count = h("div", { class: "small muted" });
  const replay = h("button", { class: "btn", type: "button" }, "Hear it again");
  const typed = h("button", { class: "btn", type: "button" }, "Type instead");
  const skip = h("button", { class: "btn", type: "button" }, "Skip");
  const speaker = h("button", { class: "btn", type: "button" });
  const finish = h("button", { class: "btn primary", type: "button" }, "Finish");
  const alive = () => log.isConnected;
  const bubble = (cls, ...kids) => { const b = h("div", { class: "vb " + cls }, ...kids); log.append(b); log.scrollTop = log.scrollHeight; return b; };
  const note = (text, cls = "") => bubble("sys " + cls, text);
  // read aloud only by a voice that runs on this computer (whenLocalVoice): the default one may send the words away
  let saying = 0, toldNoVoice = false;
  const hush = () => { saying++; if (synth) synth.cancel(); };
  async function say(text) {
    if (!voiceOn || !synth || !text) return;
    hush();
    const mine = saying, voice = await whenLocalVoice();
    if (mine !== saying || !alive()) return;
    if (voice) return synth.speak(localUtterance(text, voice));
    if (!toldNoVoice) { toldNoVoice = true; note("No voice runs on this computer in this browser (only online ones, which would send the questions away, or none), so they aren't read aloud."); }
  }
  function paint() {
    const on = !!rec;
    mic.classList.toggle("rec", on);
    mic.disabled = !on && (!current || working);
    mic.setAttribute("aria-label", on ? "Stop answering" : "Start answering");
    for (const b of [replay, typed, skip]) b.disabled = !current || working || on;
    finish.disabled = on;
    fill(speaker, icon(voiceOn ? "volume" : "mute", 14), voiceOn ? " Voice on" : " Voice off");
    hint.textContent = on ? "Recording. Press the mic again (or space) to stop." : working ? "Working…"
      : current ? "Press the mic (or space) and answer out loud. Aim for 1:00 to 1:30." : over ? "That was the last question. Press Finish." : "";
    count.textContent = total ? `Question ${Math.min(transcript.length + (current ? 1 : 0), total)} of ${total}` : "";
  }
  async function next() {
    working = true; current = null; paint();
    try {
      const r = await api("/api/mock/next", { key, asked: transcript, among });
      total = r.total;
      if (!r.question) { over = true; working = false; note("That was the last question."); return paint(); }
      current = r.question; working = false;
      bubble("them", h("span", { class: "who" }, "Interviewer"), current.question);
      say(current.question);
    } catch (e) { working = false; note(e.message, "err"); }
    paint();
  }
  function answerBubble(text, seconds, why) {
    if (pending) pending.remove();
    const box = h("textarea", { "aria-label": "Your answer: edit it if speech-to-text misheard", placeholder: "Type your answer" });
    box.value = text;
    const send = h("button", { class: "btn", type: "button" }, "Send answer");
    const again = h("button", { class: "btn", type: "button" }, canRecord ? "Record again" : "Clear");
    const words = text.trim() ? text.trim().split(/\s+/).length : 0;
    const meta = h("div", { class: "meta" }, why || `${mmss(seconds)} · ${words} words · edit anything speech-to-text misheard`);
    const b = pending = bubble("me", h("span", { class: "who" }, "You"), box, meta, h("div", { class: "row", style: "margin-top:8px" }, send, again));
    again.onclick = () => { b.remove(); pending = null; if (!canRecord) typeAnswer(""); };
    send.onclick = () => {
      const answer = box.value.trim();
      if (!answer) return toast("Say or type an answer first");
      transcript.push({ question: current.question, answer, seconds });
      b.replaceChildren(h("span", { class: "who" }, "You"), h("div", { style: "white-space:pre-wrap" }, answer), h("div", { class: "meta" }, seconds ? mmss(seconds) : "typed"));
      pending = null;
      next();
    };
    box.focus();
  }
  const typeAnswer = why => { if (current) answerBubble("", 0, why || "Typed, so it isn't timed."); };
  async function startRec() {
    if (!current || working || rec) return;
    if (!canRecord) return typeAnswer("This browser can't record. Type your answer.");
    hush();
    if (pending) { pending.remove(); pending = null; }
    let stream;
    working = true; paint();  // the browser may be asking for the microphone
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { working = false; paint(); return typeAnswer("The microphone isn't available (allow it for this page), so type your answer."); }
    working = false;
    const chunks = [], mr = new MediaRecorder(stream), started = performance.now();
    let ctx = null, analyser = null, buf = null;
    rec = { stop: () => { if (mr.state !== "inactive") mr.stop(); }, discard: false };
    try {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      analyser = ctx.createAnalyser(); analyser.fftSize = 512; buf = new Uint8Array(analyser.fftSize);
      ctx.createMediaStreamSource(stream).connect(analyser);
    } catch { analyser = null; }  // no level meter: the recording still works
    const history = levels.map(() => 0);
    const tick = setInterval(() => {
      if (!alive()) { rec && (rec.discard = true); return rec && rec.stop(); }
      const s = (performance.now() - started) / 1000;
      time.textContent = mmss(s); time.classList.toggle("over", s > 90);
      if (analyser) {
        analyser.getByteTimeDomainData(buf);
        let sum = 0; for (const v of buf) sum += ((v - 128) / 128) ** 2;
        history.push(Math.min(1, Math.sqrt(sum / buf.length) * 4)); history.shift();
        levels.forEach((el, i) => { el.style.height = (3 + history[i] * 30) + "px"; el.style.opacity = .45 + history[i] * .55; });
      }
    }, 70);
    mr.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    mr.onstop = () => {
      clearInterval(tick);
      stream.getTracks().forEach(t => t.stop());
      if (ctx) ctx.close().catch(() => {});
      const discard = rec && rec.discard, seconds = (performance.now() - started) / 1000;
      rec = null;
      levels.forEach(el => { el.style.height = ""; el.style.opacity = ""; });
      time.classList.remove("over");
      if (!discard && alive()) sendAudio(new Blob(chunks, { type: mr.mimeType || "audio/webm" }), seconds);
      else if (alive()) paint();
    };
    mr.start();
    paint();
  }
  async function sendAudio(blob, spoken) {
    working = true; paint();
    const wait = note(busyNote("Transcribing on this computer…"));
    try {
      const r = await api("/api/mock/transcribe?name=answer.webm", undefined, blob);
      wait.remove(); working = false;
      if (!alive()) return;
      if (!r.text) typeAnswer("Nothing was picked up. Try again, or type your answer.");
      else answerBubble(r.text, r.duration > 0 ? r.duration : spoken);
    } catch (e) {
      wait.remove(); working = false;
      if (alive()) { note(e.message, "err"); typeAnswer("Typed, so it isn't timed."); }
    }
    paint();
  }
  const toggleMic = () => rec ? rec.stop() : startRec();
  mic.onclick = toggleMic;
  const onKey = e => {
    if (!alive()) return document.removeEventListener("keydown", onKey);
    if (e.code !== "Space" || e.repeat || e.ctrlKey || e.metaKey || e.altKey || /^(TEXTAREA|INPUT|BUTTON|SELECT|A)$/.test(e.target.tagName)) return;
    e.preventDefault();
    toggleMic();
  };
  document.addEventListener("keydown", onKey);
  replay.onclick = () => current && say(current.question);
  typed.onclick = () => typeAnswer("");
  skip.onclick = () => {
    if (!current) return;
    hush();
    if (pending) { pending.remove(); pending = null; }
    transcript.push({ question: current.question, answer: "", seconds: 0 });
    next();
  };
  speaker.onclick = () => { voiceOn = !voiceOn; remember("mock.voice", voiceOn ? "on" : "off"); if (!voiceOn) hush(); paint(); };
  const leave = () => { if (rec) { rec.discard = true; rec.stop(); } hush(); };
  finish.onclick = () => {
    const answers = transcript.filter(a => a.answer);
    if (!answers.length) return toast("Answer at least one question first");
    leave();
    voiceReport(key, m, answers);
  };
  const back = h("button", { class: "btn ghost", onclick: () => { leave(); openPrep(key); } }, "← Prep sheet");
  const typedMode = h("button", { class: "btn", onclick: () => { leave(); openMock(key); }, title: "Answer by typing, with feedback on each answer" }, "Typed mode");
  fill(dialog, h("div", { class: "prep vm" },
    h("div", { class: "row no-print" }, back, h("span", { style: "flex:1" }), typedMode, speaker, finish),
    h("h2", {}, "Voice interview"),
    h("div", { class: "small muted" }, (m.sheet ? `Questions from your prep sheet ${m.sheet} · ` : "") +
      (m.where.local ? "private, runs on this computer"
        : isOrder(m.where) ? `speech runs on this computer; the report is written by the first of your llm.order that can: ${m.where.label}`
        : `speech runs on this computer; the report goes to ${m.where.label} (cloud)`)),
    log,
    h("div", { class: "vm-dock" }, mic, time, h("div", { class: "vm-meter", "aria-hidden": "true" }, levels), hint),
    h("div", { class: "row", style: "margin-top:10px" }, replay, typed, skip, h("span", { style: "flex:1" }), count)));
  note("I'll ask each question out loud. Answer out loud too: press the mic (or space) to start and again to stop. " +
    "You can correct the text before sending it, or type instead.");
  paint();
  next();
}
// The voice interview's report. Delivery (length, pace, filler words) is counted in code and shown at once; what you
// said, against the posting and your reference answers, is the chat model's, vetted for invented numbers, and arrives
// after. Saving it with the job is a choice.
async function voiceReport(key, m, answers) {
  const dialog = document.getElementById("dialog");
  let d = null, content = null, wrote = null, why = "", failed = "", saved = false;
  const out = h("div", {});
  const top = (...more) => h("div", { class: "row no-print" }, h("button", { class: "btn ghost", onclick: () => openPrep(key) }, "← Prep sheet"),
    h("span", { style: "flex:1" }), ...more, closeButton(closeDetails));
  const list = items => h("ul", {}, items.map(t => h("li", {}, t)));
  function row(r, i) {
    const scale = Math.max(120, Math.ceil(r.seconds / 30) * 30), c = content && content.answers[i] || {};
    return h("div", { class: "vr-card", style: `animation-delay:${i * 50}ms` },
      h("div", { class: "q" }, `${i + 1}. ${r.question}`),
      r.length === "untimed" ? null : h("div", { class: "vr-track", title: `Aim for ${d.target[0]} to ${d.target[1]} seconds` },
        h("div", { class: "vr-zone", style: `left:${d.target[0] / scale * 100}%;width:${(d.target[1] - d.target[0]) / scale * 100}%` }),
        h("div", { class: "vr-dot", style: `left:${Math.min(100, r.seconds / scale * 100)}%` })),
      h("div", { class: "vr-chips" },
        r.length === "untimed" ? h("span", { class: "chip" }, "typed, not timed")
          : h("span", { class: "chip " + (r.length === "ok" ? "vr-ok" : "vr-flag") }, `${mmss(r.seconds)} · ${r.length === "ok" ? "on target" : r.length === "short" ? "too short" : "too long"}`),
        r.wpm ? h("span", { class: "chip" }, `${r.wpm} words a minute`) : null,
        h("span", { class: "chip" }, `${r.words} words`),
        h("span", { class: "chip " + (r.filler_count ? "vr-flag" : "vr-ok") },
          r.filler_count ? "fillers: " + Object.entries(r.fillers).map(([w, n]) => `${w} ×${n}`).join(", ") : "no filler words")),
      c.strong ? h("div", { class: "vr-line" }, h("b", {}, "Strong: "), c.strong) : null,
      c.missing ? h("div", { class: "vr-line" }, h("b", {}, "Missing: "), c.missing) : null);
  }
  function draw() {
    if (!d) return fill(out, loadingNote("Counting how you spoke…", { key: "vr-count" }));
    const waiting = !content && !failed;
    const again = d.practise.map(i => d.answers[i]);
    const save = h("button", { class: "btn primary", disabled: !content || saved }, saved ? "Saved" : "Save transcripts and report to this job");
    save.onclick = async () => {
      try {
        await api("/api/mock/report/save", { key, answers, report: { delivery: d, content, note: why } });
        saved = true; toast("Saved with the job"); draw();
      } catch (e) { toast(e.message); }
    };
    fill(out,
      h("div", { class: "vr-tiles" },
        h("div", { class: "vr-tile" }, h("b", {}, d.answers.length), h("small", {}, "answers given")),
        h("div", { class: "vr-tile t2" }, h("b", {}, mmss(d.seconds)), h("small", {}, "speaking time")),
        h("div", { class: "vr-tile t3" }, h("b", {}, d.wpm || "–"), h("small", {}, "words a minute (about 110 to 180 sounds natural)")),
        h("div", { class: "vr-tile t4" }, h("b", {}, d.filler_count), h("small", {}, "filler words"))),
      content ? [
        h("div", { class: "vr-glow" }, h("h3", { style: "margin-top:0" }, "What landed"), list(content.landed.length ? content.landed : ["–"])),
        h("h3", {}, "Gaps"), list(content.gaps.length ? content.gaps : ["–"]),
        h("h3", {}, "Top opportunities to improve"),
        h("ol", { class: "vr-ops" }, content.opportunities.map((t, i) => h("li", { style: `animation-delay:${i * 60}ms` }, t))),
        why ? h("div", { class: "small muted" }, why) : null, answeredBy(wrote, true)]
        : h("div", { class: "vr-glow" }, waiting ? [h("span", { class: "vb" }, h("span", { class: "dots" }, h("span"), h("span"), h("span"))), " ", busyNote(`Reading your answers (${m.where.label}: ${m.where.model})…`, { key: "vr-feedback" })]
          : `The written feedback isn't available: ${failed}. The delivery numbers below are still yours.`),
      h("h3", {}, "How you delivered each answer"), d.answers.map(row),
      h("h3", {}, "What to rehearse next"),
      again.length ? [h("ul", {}, again.map(r => h("li", {}, h("b", {}, r.question), r.flag ? ` · ${r.flag}` : ""))),
        h("button", { class: "btn primary", onclick: () => openVoice(key, m, again.map(r => r.question)) }, icon("mic", 14), " Practice these again")]
        : h("p", { class: "muted" }, "Nothing stands out in how you delivered these. Read the opportunities above."),
      h("div", { class: "row", style: "margin-top:16px" }, save, h("span", { class: "small muted" }, "Only the text is kept, never the audio.")));
  }
  fill(dialog, h("div", { class: "prep vm" }, top(), h("h2", {}, "Voice interview report"), out));
  draw();
  try {
    const r = await fetch("/api/mock/report", { method: "POST", body: JSON.stringify({ key, answers }),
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
        if (msg.info && msg.info.delivery) { d = msg.info.delivery; draw(); }
        if (msg.stats && msg.stats.report) { content = msg.stats.report; why = msg.stats.note || ""; wrote = msg.stats; }
        if (msg.error) failed = msg.error;
      }
    }
  } catch (e) { failed = e.message; }
  if (!d) return fill(out, h("div", { class: "msg bot err" }, failed || "No report."));
  if (!content && !failed) failed = "the model sent nothing";
  draw();
}
// A reply as the model writes it, without the ```story block it proposes (that becomes the card to check and save).
function storyShown(text) {
  return text.replace(/```story[ \t]*\n[\s\S]*?(\n[ \t]*```|$)/gi, "").trim();
}
// The story card's fields back into a story: skills split on commas, the details to avoid one per line.
function storyFromForm(f) {
  const lines = (t, by) => t.split(by).map(s => s.trim()).filter(Boolean);
  return { id: f.id.trim(), title: f.title.trim(), did: f.did.trim(), hard: f.hard.trim(), result: f.result.trim(),
    skills: lines(f.skills, ","), avoid: lines(f.avoid, "\n") };
}
// Find a story for one job: pick a gap from its prep sheet (or name your own), answer the chat model's questions
// one at a time, then check the story it writes up (every field editable) and save it to your story file. Nothing
// is saved until you press Save.
async function openStoryFind(key, gap = null) {
  const dialog = document.getElementById("dialog");
  dialog.classList.remove("with-chat");
  let s;
  try { s = await dialogLoad(dialog, "Getting the story questions ready", () => api("/api/storyfind?key=" + encodeURIComponent(key)), { kind: "storyfind" }); }
  catch (e) { return showError(dialog, e); }
  const top = (...more) => h("div", { class: "row no-print" }, h("button", { class: "btn ghost", onclick: () => openPrep(key) }, "← Prep sheet"),
    h("span", { style: "flex:1" }), ...more, closeButton(closeDetails));
  const where = s.where.local ? "private, runs on this computer"
    : isOrder(s.where) ? `what you type goes to the first of your llm.order that can answer (${s.where.label}), ${ORDER_KEPT}`
    : `${s.where.label} (cloud): what you type goes to Anthropic`;
  if (!gap) {
    const own = h("input", { type: "text", placeholder: "Or in your own words: e.g. running a migration", "aria-label": "What the story should show" });
    const start = () => own.value.trim() ? openStoryFind(key, own.value.trim()) : toast("Type what the story should show");
    own.onkeydown = e => { if (e.key === "Enter") start(); };
    return fill(dialog, h("div", { class: "prep" }, top(),
      h("h2", {}, "Find a story"),
      h("div", { class: "small muted" }, `${s.company}: ${s.title} · ${where}`),
      h("p", {}, "Pick something this job asks for. You'll get a few questions, one at a time, and a story written from your answers only, to check before it's saved."),
      s.gaps.length ? h("div", {}, ...s.gaps.map(g => h("div", { class: "ask" }, h("div", { class: "kind" }, g.why),
        h("a", { href: "#", onclick: e => { e.preventDefault(); openStoryFind(key, g.ask); } }, g.ask))))
        : h("p", { class: "muted" }, s.nothing),
      h("div", { class: "row", style: "margin-top:10px" }, own, h("button", { class: "btn primary", onclick: start }, "Start"))));
  }
  const messages = [], log = h("div", { class: "story-log" }), out = h("div", {});
  const box = h("textarea", { class: "mock-a", placeholder: "Your answer: only what you actually remember", "aria-label": "Your answer" });
  const send = h("button", { class: "btn primary" }, "Send");
  const writeUp = h("button", { class: "btn", title: "Ask for the story now, from what you've said so far" }, "Write it up");
  let busy = null;
  const show = () => fill(log, ...messages.map(m => m.role === "user" ? h("div", { class: "msg user", style: "white-space:pre-wrap" }, m.content)
    : h("div", { class: "msg bot" }, md(storyShown(m.content)))));
  function card(story) {
    const field = (name, label, value, rows = 3) => h("label", { class: "small", style: "display:block;margin-top:8px" }, h("b", {}, label),
      rows ? h("textarea", { name, rows, style: "width:100%;box-sizing:border-box" }, value) : h("input", { name, type: "text", value, style: "width:100%;box-sizing:border-box" }));
    const form = h("form", { class: "ask", style: "margin-top:12px" }, h("div", { class: "kind" }, "Check every line: it's what you'll say on a call"),
      field("title", "Title", story.title, 0), field("did", "What you did", story.did), field("hard", "The hard part", story.hard),
      field("result", "How it ended", story.result), field("skills", "Skills (commas)", (story.skills || []).join(", "), 0),
      field("avoid", "Don't say: details you're not sure of, one per line", (story.avoid || []).join("\n"), 2),
      field("id", "Short name", story.id, 0));
    const save = h("button", { class: "btn primary", type: "submit" }, "Save to my stories");
    form.append(h("div", { class: "row", style: "margin-top:8px" }, save, h("span", { class: "small muted" }, "Saved to " + s.file)));
    form.onsubmit = async e => {
      e.preventDefault();
      const f = Object.fromEntries(new FormData(form));
      try {
        const r = await api("/api/stories/add", { story: storyFromForm(f) });
        save.disabled = true; save.textContent = "Saved";
        toast(`📖 Saved “${r.story.title}”: drafted answers can use it now`, null, "win");
        confetti(save, { count: 60, power: .8 });
      } catch (err) { toast(err.message); }
    };
    return form;
  }
  async function turn(text) {
    if (text) messages.push({ role: "user", content: text });
    show();
    busy = new AbortController();
    send.disabled = writeUp.disabled = box.disabled = true;
    const bot = { role: "assistant", content: "" };
    const live = h("div", { class: "msg bot" }, h("span", { class: "muted" }, busyNote(`Thinking… (${s.where.label}: ${s.where.model})`)));
    log.append(live);
    let stats = {}, failed = null;
    try {
      const r = await fetch("/api/storyfind", { method: "POST", signal: busy.signal,
        body: JSON.stringify({ key, gap, messages }), headers: { "X-Jobwatch-Token": TOKEN, "Content-Type": "application/json" } });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
      const reader = r.body.getReader(), dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const msg = JSON.parse(buf.slice(0, nl));
          buf = buf.slice(nl + 1);
          if (msg.status && !bot.content) fill(live, h("span", { class: "muted" }, msg.status + "…"));
          if (msg.text) { bot.content += msg.text; fill(live, md(storyShown(bot.content))); }
          if (msg.stats) stats = msg.stats;
          if (msg.error) failed = msg.error;
        }
      }
    } catch (e) { failed = e.name === "AbortError" ? "stopped" : e.message; }
    busy = null;
    send.disabled = writeUp.disabled = box.disabled = false;
    if (!bot.content) {
      if (text) { messages.pop(); box.value = text; }
      return fill(out, h("div", { class: "msg bot err" }, failed || "No reply. Try again."));
    }
    messages.push(bot);
    show();
    fill(out, answeredBy(stats, true), failed ? h("p", { class: "stopped" }, `Cut off: ${failed}`) : null,
      stats.note ? h("div", { class: "small muted", style: "margin-top:6px" }, stats.note) : null,
      stats.story ? card(stats.story) : null);
    box.focus();
  }
  send.onclick = () => { const t = box.value.trim(); if (!t) return toast("Type an answer first"); box.value = ""; turn(t); };
  box.onkeydown = e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send.click(); };
  writeUp.onclick = () => turn("Please write up the story now, from what I've told you so far.");
  fill(dialog, h("div", { class: "prep" }, top(h("button", { class: "btn", onclick: () => openStoryFind(key) }, "Pick another")),
    h("h2", {}, "Find a story"),
    h("div", { class: "small muted" }, `${s.company}: ${s.title} · ${where} · your story file has ${s.stories}`),
    h("div", { class: "kind", style: "margin-top:10px" }, "For: " + gap),
    h("div", { class: "small muted" }, "Say only what you remember. Typical details it offers are common patterns, not your case: confirm one only if it's true."),
    log, out, box, h("div", { class: "row", style: "margin-top:8px" }, send, writeUp)));
  turn("");
}
// Skills this posting asks for that the resume doesn't show; solid = a must-have a fit score found missing.
function gapChips(skills) {
  if (!skills || !skills.length) return null;
  return h("div", {},
    h("div", { class: "small muted", style: "margin-top:10px" }, "Asks for, not on your resume",
      " · ", h("a", { href: "#skills", onclick: e => { e.preventDefault(); closeDetails(); go("skills"); } },
        "where to learn them")),
    h("div", { class: "chips" }, ...skills.map(s => h("span", {
      class: "chip gap" + (s.must_have ? " must" : ""),
      title: s.must_have ? "A must-have the fit score found missing" + (s.years ? " (asks for years of it)" : "")
        : "Mentioned in the posting",
    }, s.name))));
}
let sentChanged = false;  // the Applications cards show counts from the package
let detailsDirty = false;  // a stage changed in the job details: the page behind redraws on close
function closeDetails() {
  document.getElementById("overlay").style.display = "none";
  if ((sentChanged && tab === "applied") || detailsDirty) render();
  sentChanged = false; detailsDirty = false;
  sheetFocusBack();
}
document.getElementById("overlay").addEventListener("click", e => { if (e.target.id === "overlay") closeDetails(); });
// Stacked dialogs: an overlay dialog is lifted above every one already open as it opens (so a job's details are never behind
// the list they were opened from), its backdrop covers everything below, and only it is live: the mouse can't reach what is
// under it, focus is held inside it (a Tab, or a click on a toast, cannot leave it) and it alone takes Esc; closing it hands
// all of that back to the one below. Dialogs only have to show themselves (display: flex, or be added to the body) and go
// away; this watches for both.
let dialogLevel = 40;  // above the highest z-index the stylesheet gives an overlay
const allDialogs = () => [...document.querySelectorAll(".overlay")];
const openDialogs = () => allDialogs().filter(o => o.style.display === "flex");
const levelOf = o => +o.dataset.level || 0;
const topDialog = () => { syncDialogs(); return openDialogs().reduce((top, o) => !top || levelOf(o) >= levelOf(top) ? o : top, null); };
const watchedDialogs = new WeakSet();
function syncDialogs() {
  const open = openDialogs();
  for (const o of allDialogs()) {
    // one shown or hidden by its style, without leaving the body, is seen too
    if (!watchedDialogs.has(o)) { watchedDialogs.add(o); dialogWatch.observe(o, { attributes: true, attributeFilter: ["style"] }); }
    if (!open.includes(o)) { delete o.dataset.level; o.style.zIndex = ""; }
    else if (!o.dataset.level) { o.dataset.level = String(++dialogLevel); o.style.zIndex = o.dataset.level; }
  }
  // the page behind is locked from the first dialog's opening until the last one closes
  document.documentElement.classList.toggle("dialog-open", open.length > 0);
}
// The wheel over a part of the top dialog that doesn't scroll (its header or footer, or its backdrop) scrolls the
// dialog's own scroll area, the tallest pane in it that scrolls; the page behind never moves (html.dialog-open).
const scrollsY = el => el.scrollHeight > el.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(el).overflowY);
const dialogPane = new WeakMap();
document.addEventListener("wheel", e => {
  const top = !e.ctrlKey && e.deltaY && topDialog();
  if (!top) return;
  for (let el = e.target; el instanceof Element; el = el.parentElement) {
    if (scrollsY(el)) return;  // it scrolls itself
    if (el === top) break;
  }
  let pane = dialogPane.get(top);
  if (!pane || !top.contains(pane) || !scrollsY(pane)) {
    pane = [...top.querySelectorAll("*")].filter(scrollsY).sort((a, b) => b.clientHeight - a.clientHeight)[0];
    if (pane) dialogPane.set(top, pane);
  }
  if (!pane) return;
  pane.scrollTop += e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? pane.clientHeight : 1);
  e.preventDefault();
}, { passive: false });
const dialogWatch = new MutationObserver(syncDialogs);
dialogWatch.observe(document.body, { childList: true });
dialogWatch.observe(document.getElementById("overlay"), { attributes: true, attributeFilter: ["style"] });
document.addEventListener("focusin", e => {
  const top = topDialog(), box = top && top.firstElementChild;
  if (!top || top.contains(e.target) || !box) return;
  if (box.tabIndex < 0 && !box.hasAttribute("tabindex")) box.tabIndex = -1;
  box.focus({ preventScroll: true });
});
document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  const top = topDialog();
  if (top && top.id === "overlay") closeDetails();
  else if (top?.classList.contains("cd-zoom")) pipDock.zoom(false);
  else if (!top) pipDock.close();
});

// -- what you sent: copies of the resume, letter and form answers for an application, kept with the job

const APPLIED = ["applied", "screening", "interviewing", "offer", "rejected", "withdrawn", "closed"];
function hasPackage(p) { return !!p && (p.files.length || p.answers.length || p.note); }
function fmtSize(n) { return n < 1024 ? `${n} B` : n < 1048576 ? `${Math.round(n / 1024)} KB` : `${(n / 1048576).toFixed(1)} MB`; }

// Stored files come back with the token header, so open them from a blob: PDFs and images in a tab, the rest saved.
async function openStored(key, name) {
  try {
    const r = await fetch(`/api/package/file?key=${encodeURIComponent(key)}&name=${encodeURIComponent(name)}`,
      { headers: { "X-Jobwatch-Token": TOKEN } });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
    const blob = await r.blob(), url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    if (/^(application\/pdf|image\/|text\/plain)/.test(blob.type)) { a.target = "_blank"; a.rel = "noopener"; }
    else a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) { toast(e.message); }
}

function sentSection(j) {
  const el = h("div", { class: "sent" });
  let pkg = j.package, editing = false;
  const picker = h("input", { type: "file", multiple: true, style: "display:none" });
  const upload = async files => {
    for (const f of files) {
      try { pkg = await api(`/api/package/file?key=${encodeURIComponent(j.key)}&name=${encodeURIComponent(f.name)}`, undefined, f); }
      catch (e) { toast(`${f.name}: ${e.message}`); }
    }
    if (files.length) { toast(`📎 Kept ${files.length === 1 ? files[0].name : files.length + " files"} with this application`); sentChanged = true; draw(); }
  };
  picker.onchange = () => { upload([...picker.files]); picker.value = ""; };
  el.ondragover = e => { e.preventDefault(); el.classList.add("drag"); };
  el.ondragleave = () => el.classList.remove("drag");
  el.ondrop = e => { e.preventDefault(); el.classList.remove("drag"); upload([...e.dataTransfer.files]); };

  const fileChip = f => h("div", { class: "file" },
    h("button", { class: "open", title: `Open ${f.name}`, onclick: () => openStored(j.key, f.name) },
      icon("file", 15), h("b", {}, f.name)),
    f.kind !== "other" ? h("span", { class: "tag " + f.kind }, f.kind) : null,
    h("small", {}, `${fmtSize(f.size)} · ${fmtDay(localDay(f.added))}`),
    h("button", { class: "x", title: "Remove (it's moved aside, not deleted)", "aria-label": `Remove ${f.name}`, onclick: async () => {
      try { pkg = await api("/api/package/remove", { key: j.key, name: f.name }); sentChanged = true; draw(); toast(`Removed ${f.name}`); }
      catch (e) { toast(e.message); }
    } }, icon("x", 13)));

  const editor = () => {
    const rows = h("div", {});
    const row = (qa = {}) => {
      const q = h("input", { type: "text", placeholder: "Question on the form" }); q.value = qa.question || "";
      const a = h("textarea", { placeholder: "What you answered" }); a.value = qa.answer || "";
      const r = h("div", { class: "qa-edit" }, q, a,
        h("button", { class: "icon-btn", title: "Remove", "aria-label": "Remove this answer", onclick: () => r.remove() }, icon("x", 14)));
      r.values = () => ({ question: q.value, answer: a.value });
      return r;
    };
    fill(rows, (pkg.answers.length ? pkg.answers : [{}]).map(row));
    const note = h("textarea", { placeholder: "A cover letter or message you pasted in (optional)", style: "min-height:90px" });
    note.value = pkg.note || "";
    return h("div", {},
      h("label", {}, "Answers you gave ", h("span", { class: "hint" }, "salary expectation, why this company, visa, notice period…")),
      rows,
      h("button", { class: "btn ghost", onclick: () => rows.append(row()) }, icon("plus", 13), "Add a question"),
      h("label", {}, "Cover letter or message"), note,
      h("div", { class: "row actions" },
        h("button", { class: "btn primary", onclick: async () => {
          try {
            pkg = await api("/api/package", { key: j.key, answers: [...rows.children].map(r => r.values()), note: note.value });
            editing = false; sentChanged = true; draw(); toast("Saved what you sent");
            if ((pkg.you_asked || null) !== (j.you_asked || null)) {  // the facts and the Ask chip above say it, in place
              j.you_asked = pkg.you_asked;
              document.querySelector("#dialog .d-facts").replaceWith(detailsFacts(j));
              await refreshPay(j);
            }
          } catch (e) { toast(e.message); }
        } }, "Save"),
        h("button", { class: "btn", onclick: () => { editing = false; draw(); } }, "Cancel")));
  };

  const draw = () => fill(el,
    h("div", { class: "sent-head" },
      h("h4", {}, icon("clip", 15), "What you sent"),
      h("button", { class: "btn ghost", onclick: () => { editing = !editing; draw(); } }, icon("pencil", 13),
        pkg.answers.length || pkg.note ? "Edit answers" : "Add answers")),
    h("div", { class: "files" }, pkg.files.map(fileChip),
      h("button", { class: "drop", onclick: () => picker.click() }, icon("plus", 13),
        pkg.files.length ? "Add a file" : "Drop the resume or cover letter you sent")),
    editing ? editor() : [
      pkg.answers.length ? h("dl", { class: "qa" }, pkg.answers.map(a => h("div", {}, h("dt", {}, a.question), h("dd", {}, a.answer)))) : null,
      pkg.note ? h("dl", { class: "qa" }, h("div", {}, h("dt", {}, "Cover letter or message"), h("dd", {}, pkg.note))) : null],
    pkg.posting_saved ? h("div", { class: "saved-posting" }, `The posting as it read on ${fmtDay(pkg.posting_saved)} is kept too · `,
      h("button", { onclick: () => openStored(j.key, "posting.md") }, "open it")) : null,
    picker);
  draw();
  return el;
}

// -- chat: ask the model from scoring.backend (Claude, or the one on this computer) about the search or one job

// Read again after a few seconds, so a key or resume added in Settings shows up; the open chat is greeted again when
// what it can do changes (chatNow: the last answer, for the greeting that is drawn without waiting).
let chatInfo = null, chatInfoAt = 0, chatNow = null;
function getChatInfo() {
  if (chatInfo && Date.now() - chatInfoAt < CHAT_INFO_MS) return chatInfo;
  chatInfoAt = Date.now();
  return chatInfo = api("/api/chat").catch(e => ({ error: e.message })).then(i => {
    const moved = chatNow?.ready !== i.ready || chatNow?.resume !== i.resume;
    chatNow = i;
    if (moved) pipDock.box?.rehello();
    return i;
  });
}
const CHAT_INFO_MS = 15000;
// Offers only what can work: with no model to ask, why; with no resume, no question about it.
const RESUME_ASK = /resume|\bgaps?\b|skills?\b|keyword|\bfit\b/i;
function chatHonest({ intro, suggestions = [] }) {
  if (chatNow?.ready === false) return { intro: `I can't answer questions yet. ${chatNow.problem.replace(/[.!?]?$/, ".")}`, suggestions: [] };
  if (chatNow?.resume === false) return { intro, suggestions: suggestions.filter(s => !RESUME_ASK.test(s)) };
  return { intro, suggestions };
}
// With llm.order the page's words about where text goes come from it: `usual` until /api/chat says so.
const isOrder = w => w?.backend === "order";
const ORDER_KEPT = "with passwords, keys, ID and account numbers taken out";
function orderText(usual, ordered) {
  const s = h("span", {}, usual);
  getChatInfo().then(i => { if (isOrder(i)) s.textContent = ordered(i); });
  return s;
}

// A safe subset of Markdown (paragraphs, lists, headings, bold, code, links; no images), from chatdock: a reply's
// link is clickable only when the model can't have made its address up: it is one jobwatch's own data held, whole
// (`known`: the reply's info.links, never one from a posting's text), or this page's. Any other shows as text with its
// address in full: a posting can talk a model into a link that carries your notes off in its address.
const md = (text, known) => ChatDock.md(text, known);
function copyButton(text) {
  const b = h("button", { class: "icon-btn", title: "Copy", "aria-label": "Copy the reply" }, icon("copy", 13));
  b.onclick = async () => {
    try {
      await navigator.clipboard.writeText(text());
      fill(b, icon("check", 13)); b.classList.add("copied");
      setTimeout(() => { fill(b, icon("copy", 13)); b.classList.remove("copied"); }, 1500);
    } catch { toast("Couldn't copy: your browser blocked it"); }
  };
  return b;
}
// With llm.order, when there's more to say than the stats line's model name: what was kept back from the model
// that answered, and why each one before it didn't. `always`: where no stats line names the model (mock, stories).
function answeredBy(s, always = false) {
  if (!s?.answered || !(always || s.removed || s.skipped?.length)) return null;
  const kept = s.removed ? ` · ${s.removed} private ${s.removed === 1 ? "item" : "items"} left out` : "";
  return h("div", { class: "msg-by" }, "Answered by ", h("b", {}, s.answered),
    s.local ? ", nothing left this computer" : kept,
    (s.skipped || []).map(why => h("span", { class: "msg-skip" }, why)));
}
// The chat's name: Ask Pip, with Pip's face, or Ask jobwatch with the plain icon where Pip is hidden (Settings,
// Mascot). Both are drawn and the stylesheet shows one, so the switch takes at once.
const pipHidden = () => document.documentElement.dataset.mascot === "off";
const askWho = () => pipHidden() ? "jobwatch" : "Pip";
const askName = (about = "") => [h("span", { class: "if-pip" }, `Ask Pip${about}`), h("span", { class: "no-pip" }, `Ask jobwatch${about}`)];
const askTip = () => `${pipHidden() ? "Ask jobwatch" : "Ask Pip, jobwatch's helper,"} about your jobs and applications. ` +
  "It can't apply or send anything.";
// How Pip looks at the top of a chat: [mood, the part of the drawing that is its face]
const CHAT_FACES = { idle: ["peeking", "24 10 112 98"], thinking: ["focused", "24 24 112 98"], happy: ["cheering", "16 18 128 112"] };
function pipFace(how, size) {
  const [mood, box] = CHAT_FACES[how] || CHAT_FACES.idle;
  return mascot(mood, size, box);
}
// A suggested question's icon and colour, by what it asks about (the first that matches).
const SUGGEST_LOOKS = [[/\bknow\b|referr/i, "users", "--tip-rose"], [/follow-?up|draft/i, "send", "--tip-sky"],
  [/interview|prep|next step|recruiter/i, "calendar", "--tip-violet"], [/\bpay\b|paid/i, "dollar", "--tip-green"],
  [/gap|learn|keyword|resume|skill/i, "award", "--tip-orange"], [/stand|rejection|differently/i, "pie", "--tip-indigo"],
  [/apply|queue|fit/i, "target", "--tip-teal"]];
function suggestLook(text) {
  const [, name, tone] = SUGGEST_LOOKS.find(([re]) => re.test(text)) || [null, "sparkle", "--tip-indigo"];
  return { icon: icon(name, 15), color: `var(${tone})` };
}
// The reply's waiting bubble rotates the loading panel's tips, in the same mix (nextWaitLine) and colours.
const TIP_TONES = { indigo: "--tip-indigo", violet: "--tip-violet", green: "--tip-green", amber: "--tip-orange", rose: "--tip-rose",
  blue: "--tip-sky", teal: "--tip-teal" };
function chatTip() {
  const tip = WAIT_LINES[lastWaitLine = nextWaitLine(lastWaitLine)];
  return { icon: icon(tip.icon, 24), color: `var(${TIP_TONES[tip.accent]})`, label: KIND_LABEL[tip.kind], text: tip.text, em: tip.em };
}
// The line under the chat's name: where its model runs.
function chatWhere(where) {
  where.textContent = "…";
  getChatInfo().then(i => {
    if (i.error) return fill(where, i.error);
    if (i.ready === false) {
      where.classList.remove("private");
      where.title = i.problem;
      return fill(where, icon("alert", 12), "Not set up yet");
    }
    where.classList.toggle("private", i.local);
    where.title = i.local ? `${i.model} runs on this computer. Nothing you ask leaves it.`
      : i.backend === "order" ? `Each question goes to the first that can answer: ${i.model}. Claude (Anthropic) and ` +
        "agy (Google) get your question, resume and the job data, with passwords, keys, ID and account numbers taken out."
      : `Sent to Anthropic's ${i.model}, with your resume and the job data shown here.`;
    fill(where, icon(i.local ? "lock" : "cloud", 12), i.local ? "Private · runs on this computer"
      : i.backend === "order" ? i.label : `${i.label} · cloud`);
  });
}
// jobwatch's side of chatdock's window (static/chatdock/chatdock.js): Pip, the tips, the cloud models' panel and
// /api/chat, which decides what goes to which model (chat.py). `o`: the conversation's own (key, about, hello, extra).
// A conversation's history is kept per key ("home" or a job's) while the page is open.
function pipChat(o = {}) {
  let cloud = null;
  return {
    names: { mascot: "Pip", plain: "jobwatch" }, store: { get: remembered, set: remember }, mascotHidden: pipHidden,
    face: pipFace, greetArt: () => mascot("waving", 96), titleTip: askTip, fabTip: askTip,
    chip: suggestLook, tip: chatTip, where: chatWhere,
    words: { late: "Taking longer than expected: the model may be busy with another job…" },
    meta: m => answeredBy(m.stats),
    banner: () => cloud = cloudPanel({ quiet: true }),
    afterReply: () => cloud?.load(),  // a reply from this computer may be what showed the cloud models are out
    request: ({ messages, extra, signal }) => fetch("/api/chat", { method: "POST", signal,
      body: JSON.stringify({ key: o.key || null, ...extra, messages }),
      headers: { "X-Jobwatch-Token": TOKEN, "Content-Type": "application/json" } }),
    ...o,
  };
}
// A job's own chat, beside its posting in the details.
function chatBox({ key, about = "", intro, suggestions }) {
  return ChatDock.box(pipChat({ key, about, hello: () => chatHonest({ intro, suggestions }) }));
}

// What the floating chat greets you with on each tab. Every question is one its data answers (chat.home_context):
// today's matching jobs, your queue, your applications, the skill gaps and your resume. Not your settings or activity.
const CHAT_TABS = {
  today: ["Ask about today's jobs and your applications.", ["Which 3 jobs should I apply to first, and why?",
    "What follow-ups are due this week?", "Which gaps come up most across these jobs?", "Where do my applications stand?"]],
  queue: ["Ask about the jobs in your queue.", ["Which queued job should I apply to first, and why?",
    "How well do my queued jobs fit my resume?", "Do I know anyone at the companies in my queue?"]],
  applied: ["Ask about your applications.", ["Where do my applications stand?", "What follow-ups are due this week?",
    "Which application should I chase first, and why?", "Draft a short follow-up for the one that has waited longest"]],
  interviews: ["Ask about your interviews and next steps.", ["What interviews and next steps do I have coming up?",
    "What should I prepare for first?", "Which of my interviews need a follow-up?"]],
  referrals: ["Ask where the people you know can help.", ["At which of today's and queued jobs do I know someone?",
    "Where would a referral help me most?", "Draft a short referral request I can adapt, for my best fit where I know someone"]],
  comps: ["Ask about the pay on today's jobs.", ["Which of today's jobs post the highest pay?",
    "Which well-paid jobs here fit me best?", "Which of the best fits don't post their pay?"]],
  skills: ["Ask about the skills these jobs want.", ["Which gaps come up most across these jobs?",
    "What should I learn first, given my timeline?", "Which gaps can I close with experience already on my resume?"]],
  insights: ["Ask how your search is going.", ["Where do my applications stand?", "What should I do differently this week?",
    "Do my rejections have anything in common?"]],
  activity: ["Ask about your jobs and applications.", ["Which 3 jobs should I apply to first, and why?",
    "What follow-ups are due this week?", "Where do my applications stand?"]],
  settings: ["Ask what your resume and today's jobs suggest for your search. I can't read or change these settings.", [
    "Which keywords describe my resume best?", "What do today's jobs ask for that my resume doesn't show?",
    "What kinds of role do I fit best among today's jobs?"]],
};
const chatCompany = () => tab === "company" ? companyView.q : "";
function chatHello() {
  const company = chatCompany();
  const [intro, suggestions] = company ? [`Ask about ${company}: its roles, your applications there and how you fit.`,
    [`Which roles at ${company} fit me best?`, `Where do I stand with ${company}?`,
      `What should my resume lead with for ${company}?`]] : CHAT_TABS[tab] || CHAT_TABS.today;
  return chatHonest({ intro: `${intro} ${chatNow?.resume === false ? "I can't apply or send anything. Add your resume in Settings and I can read it too."
    : "I can read your resume, but I can't apply or send anything."}`, suggestions });
}

// The floating "Ask" button, on every tab once the watchlist is set up, and the panel it opens (the shared chatdock
// window: drag, resize, expand, place and size kept in this browser). A job's details have their own chat, and their
// backdrop covers this one. Escape is jobwatch's own handler below, so it closes the top dialog first.
const pipDock = ChatDock.dock(pipChat({ hello: chatHello, extra: () => ({ company: chatCompany() }),
  zoomClass: "overlay", escape: false }));
pipDock.show(false);

