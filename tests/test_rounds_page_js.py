"""The rounds timeline's page script, run in node with a stand-in for the DOM helpers: how a round's time and day read,
the chip on the lists, and the markup of the timeline (done, next and later nodes, the empty state)."""

import json
import shutil
import subprocess

import pytest

from .test_page_js import page_const, page_function

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

PRELUDE = """
const h = (tag, attrs, ...kids) => ({ tag, attrs: attrs || {},
  kids: kids.flat(Infinity).filter(k => k != null && k !== false) });
const icon = name => ({ tag: "svg", name });
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const fmtDay = (day, today) => { const [y, m, d] = day.split("-").map(Number); return `${MONTHS[m - 1]} ${d}`; };
const relDay = (day, today) => { const n = Math.round((Date.parse(day) - Date.parse(today)) / 86400000);
  return n === 0 ? "today" : n === 1 ? "tomorrow" : n > 0 ? `in ${n} days` : `${-n} days ago`; };
const text = n => typeof n === "string" ? n : [n.attrs?.class || "", ...(n.kids || []).map(text)].join(" ");
"""


def run_js(tmp_path, body):
    fns = "".join(page_function(n) for n in ("hhmm12", "roundTimes", "roundDayName", "roundWhen", "roundMarks",
                                              "dotName", "roundDots", "roundsDots", "roundsWords", "roundsChip",
                                              "roundSheet", "sheetMenu", "roundNode", "roundsList", "roundsEmpty"))
    consts = "const ROUND_LOOK = {panel: ['users', '#5a5cf2'], '': ['chat', '#64748b']};" \
             "const roundLook = k => ROUND_LOOK[k] || ROUND_LOOK[''];" \
             "const roundClass = s => s === 'next' ? 'upnext' : s;" \
             "const roundWord = r => ({done: 'Done', held: 'Held', next: 'Next'}[r.state] || 'Later');" \
             "const todayIso = () => '2026-11-27';" + "".join(
                 page_const(n) for n in ("dotClass", "DOT_WORDS", "DOT_GLYPH"))
    js = tmp_path / "rounds.js"
    js.write_text(PRELUDE + consts + fns + body, encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_times_and_days_read_plainly(tmp_path):
    got = run_js(tmp_path, """
console.log(JSON.stringify([hhmm12("00:00"), hhmm12("12:00"), hhmm12("14:30"), hhmm12(""),
  roundTimes({ time: "12:00", length: 60 }), roundTimes({ time: "23:30", length: 60 }), roundTimes({ time: "09:15" }),
  roundTimes({}), roundWhen({ day: "2026-11-30", time: "12:00", length: 60 }, "2026-11-27"),
  roundWhen({ day: "2026-11-18", time: "" }, "2026-11-27", false), roundWhen({ day: null }, "2026-11-27")]));
""")
    assert got == ["12 AM", "12 PM", "2:30 PM", "", "12 PM–1 PM", "11:30 PM–12:30 AM", "9:15 AM", "",
                   "Mon Nov 30 · 12 PM–1 PM · in 3 days", "Wed Nov 18", "Date not set yet"]


def test_the_chip_and_the_dots(tmp_path):
    got = run_js(tmp_path, """
const chip = roundsChip({ chip: "Round 3 of ? · next: Panel Mon Nov 30", dots: ["done", "done", "next"] });
const button = roundsChip({ chip: "x", dots: ["done"] }, { open: () => 1, hint: "Click for more" });
console.log(JSON.stringify({ none: roundsChip(null), blank: roundsChip({ chip: null }),
  dots: chip.kids[0].kids.map(k => k.attrs.class), only: chip.kids.length, words: chip.attrs["data-bubble"],
  name: chip.attrs["aria-label"], title: chip.attrs.title || null, focus: [chip.tag, chip.attrs.tabindex],
  described: chip.attrs["aria-description"], button: [button.tag, button.attrs.type, button.attrs["data-hint"],
    typeof button.attrs.onclick] }));
""")
    assert got["none"] is None and got["blank"] is None
    assert got["dots"] == ["rd done", "rd done", "rd upnext", "rd later"]  # the dashed one is always last
    # only the dots show; the words are the pill's name and bubble, never a native title beside the bubble
    assert got["only"] == 1 and got["words"] == "2 done · next: round 3" and got["title"] is None
    assert got["name"] == "Interview rounds: 2 done · next: round 3" and got["focus"] == ["span", "0"]
    assert got["described"] == "Round 1 · done; Round 2 · done; Round 3 · next"
    assert got["button"] == ["button", "button", "Click for more", "function"]


def test_a_flagged_final_round_is_a_flag_dot_and_nothing_follows_it(tmp_path):
    got = run_js(tmp_path, """
const final = roundsChip({ chip: "Round 3 of 3 · final · next: Panel Mon Nov 30", dots: ["done", "done", "next"],
                           total: 3, final_dot: 2 });
// a conflict (a round after the flagged one) has no total: the dashed "?" dot stays, no flag
const conflict = roundsChip({ chip: "Round 2 of ? · next: Panel Mon Nov 30", dots: ["done", "next", "scheduled"],
                              total: null });
// the Details dialog's timeline has no dots list: they come from its items
const dialog = roundsChip({ chip: "Round 2 of 2 · final", total: 2,
                            items: [{ state: "done" }, { state: "next", final: true }] });
const dots = c => c.kids[0].kids.map(k => k.attrs.class + (k.attrs["data-final"] ? " FLAG" : ""));
console.log(JSON.stringify({ final: dots(final), conflict: dots(conflict), dialog: dots(dialog),
  named: final.attrs["aria-description"], words: final.attrs["data-bubble"] }));
""")
    assert got["final"] == ["rd done", "rd done", "rd flag upnext FLAG"]  # no trailing "?" dot
    assert got["conflict"] == ["rd done", "rd upnext", "rd scheduled", "rd later"]
    assert got["dialog"] == ["rd done", "rd flag upnext FLAG"]
    assert got["named"] == "Round 1 · done; Round 2 · done; Round 3 · final round · next"
    assert got["words"] == "2 done · next: round 3, final"


def test_the_words_say_what_is_done_and_what_comes_next(tmp_path):
    got = run_js(tmp_path, """
const m = (number, state, day = "2026-11-30", label = "Panel", time = "") => ({ number, state, day, label, time });
const words = (marks, more = {}, opts = {}) => roundsWords({ chip: "server words", marks, ...more }, opts);
console.log(JSON.stringify([
  words([m(1, "done"), m(2, "done"), m(3, "next")], { total: 3, final_dot: 2 }),
  words([m(1, "next"), m(2, "scheduled")]),
  words([m(1, "done"), m(2, "next")], { total: 3 }),
  words([m(1, "done"), m(2, "next")], { typical: 4 }),
  words([m(1, "done"), m(2, "next", "2026-11-30", "Panel", "12:00")], {}, { when: true }),
  words([m(1, "done"), m(2, "next", null)]),
  words([m(1, "done"), m(2, "done")]),
  words([m(1, "done"), m(2, "done")], { total: 2, final_dot: 1 }),
  words([m(1, "done")], { total: 1, final_dot: 0 }),
  words([m(1, "held")]),
  words([m(1, "done"), m(2, "held"), m(3, "held")]),
  words([m(1, "done")], { over: true }),
]));
""")
    assert got == [
        "2 done · next: round 3, final",
        "none done yet · next: round 1",
        "1 done · next: round 2 of 3",
        "1 done · next: round 2 of ~4",
        "1 done · next: round 2 (Panel Mon Nov 30 12 PM)",
        "1 done · round 2 not scheduled yet",
        "2 done · none scheduled",
        "all 2 done",
        "the only round is done",
        "none done yet · round 1 passed: how did it go?",
        "1 done · 2 rounds passed: how did it go?",
        "server words",
    ]


def test_every_dot_is_named_and_looks_like_its_state(tmp_path):
    got = run_js(tmp_path, """
const marks = [{ number: 1, state: "done", day: "2026-11-18", label: "Panel", time: "" },
  { number: 2, state: "held", day: "2026-11-20", label: "Panel", time: "" },
  { number: 3, state: "next", day: "2026-11-30", label: "Panel", time: "12:00" },
  { number: 4, state: "scheduled", day: "2026-12-07", label: "Panel", time: "" },
  { number: 5, state: "scheduled", day: null, label: "Panel", time: "" }];
const strip = roundDots(marks);
const flag = roundDots([marks[0], marks[4]], false, 1).kids[1];
const label = k => k.attrs["aria-label"];
console.log(JSON.stringify({ role: strip.attrs.role, classes: strip.kids.map(k => k.attrs.class),
  names: strip.kids.map(label), hovered: strip.kids.every(k => k.attrs["data-more"] === label(k) && !k.attrs.title),
  glyphs: strip.kids.map(k => k.kids[0]?.name || null),
  flag: [flag.attrs.class, flag.attrs["data-more"], flag.kids[0].name] }));
""")
    assert got["role"] == "list" and got["hovered"]
    assert got["classes"] == ["rd done", "rd held", "rd upnext", "rd scheduled", "rd unbooked", "rd later"]
    assert got["glyphs"] == ["check", "question", None, None, None, None]  # shape as well as colour
    assert got["names"] == [
        "Round 1: Panel · Wed Nov 18 · done",
        "Round 2: Panel · Fri Nov 20 · time passed, no outcome recorded",
        "Round 3: Panel · Mon Nov 30 12 PM · next",
        "Round 4: Panel · Mon Dec 7 · booked, later",
        "Round 5: Panel · not scheduled yet",
        "Later rounds: not scheduled yet",
    ]
    # a final round that has no day is not drawn as done or booked
    assert got["flag"] == ["rd flag unbooked", "Round 5: Panel · final round · not scheduled yet", "flag"]


def test_the_timeline_marks_the_final_round_and_drops_the_later_node(tmp_path):
    got = run_js(tmp_path, """
const rs = { kinds: [], total: 2, items: [
  { id: 1, number: 1, kind: "panel", label: "Panel", state: "done", day: "2026-11-18", time: "" },
  { id: 2, number: 2, kind: "panel", label: "Panel", state: "next", day: "2026-11-30", time: "12:00", final: true }] };
const lis = roundsList(rs, { today: "2026-11-27", j: {}, open: () => {} }).kids;
const isFinal = li => text(li).includes("Final round");
console.log(JSON.stringify({ n: lis.length, first: isFinal(lis[0]), last: isFinal(lis[1]) }));
""")
    assert got == {"n": 2, "first": False, "last": True}


def test_the_timeline_has_done_next_and_the_later_node(tmp_path):
    got = run_js(tmp_path, """
const rs = { kinds: [{ id: "panel", help: "Several interviews in a row" }], typical: 4, items: [
  { id: 1, number: 1, kind: "panel", label: "Panel", state: "done", day: "2026-11-18", time: "", who: "Dana Lee",
    outcome: "Went well", inferred: true },
  { id: 2, number: 2, kind: "panel", label: "Panel", state: "next", day: "2026-11-30", time: "12:00", length: 60,
    text: "Bring a laptop" }] };
const ol = roundsList(rs, { today: "2026-11-27", j: {}, open: () => {} });
const lis = ol.kids;
console.log(JSON.stringify({ tag: ol.tag, label: ol.attrs["aria-label"], classes: lis.map(l => l.attrs.class),
  current: lis.map(l => l.attrs["aria-current"] || null), inferred: text(lis[0]).includes("inferred from your notes"),
  hint: text(lis[2]).includes("Typical, not confirmed: the posting says about 4 rounds"),
  later: text(lis[2]).includes("Later rounds: not scheduled yet"), nextText: text(lis[1]).includes("Bring a laptop"),
  empty: text(roundsEmpty()) }));
""")
    assert got["tag"] == "ol" and got["classes"] == ["rnode done", "rnode upnext", "rnode later"]
    assert got["current"] == [None, "step", None]  # the next one is the current step
    assert got["inferred"] and got["hint"] and got["later"] and got["nextText"]
    assert "Add the first round when you have an interview, or set a next step." in got["empty"]
