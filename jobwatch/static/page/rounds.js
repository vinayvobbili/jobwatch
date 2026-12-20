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
  let offer = "";  // a next step built from the round just added, when the one there may be the person's own words
  let clashes = [];  // what the round just set overlaps (rounds-suggest.js)
  ctx.act = async body => {
    try {
      const rs = await api("/api/rounds", { key: j.key, ...body });
      j.rounds = rs; detailsDirty = true; offer = rs.next_step_offer || ""; clashes = rs.clashes || [];
      if (typeof rs.next_step === "string") j.next_step = rs.next_step;  // a waiting line was replaced by the round
      onChange(rs); draw();
      return rs;
    } catch (e) { toast(e.message); throw e; }
  };
  ctx.open = (r, mode) => openRoundDialog(r, j.rounds, ctx, mode);
  const who = whoCard(j, ctx);  // Who's interviewing you (interviewer.js)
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
    const offerRow = offer ? h("div", { class: "row actions rnext", role: "status" },
      h("span", {}, "Update the next step too? ", h("b", {}, offer)),
      h("button", { class: "btn primary small", type: "button", onclick: async () => {
        try {
          await api("/api/track", { key: j.key, next_step: offer });
          j.next_step = offer; detailsDirty = true; offer = ""; draw(); toast("Next step updated.");
        } catch (e) { toast(e.message); }
      } }, "Update"),
      h("button", { class: "btn ghost small", type: "button", onclick: () => { offer = ""; draw(); } }, "No thanks")) : null;
    fill(box, h("div", { class: "d-head rhead" }, icon("users", 14), "Interview rounds",
      n ? roundsChip(rs) : null,
      h("span", { style: "flex:1" }), suggestTimesButton(j), addBtn), form, offerRow,
      roundClashRow(clashes, () => { clashes = []; draw(); }), n ? roundsList(rs, ctx) : roundsEmpty(), who,
      // under the timeline, out of the way: it is for what was never recorded, and only when asked
      fromNotes ? h("div", { class: "rfoot" }, fromNotes, said ? h("span", { class: "muted small rsaid", role: "status" }, said) : null) : null);
    who.refresh();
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

