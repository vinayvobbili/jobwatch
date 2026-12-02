"""The fields on an application card (cardfields.py): Next event (what, when, how, who), With, Prep, Last round, Follow
up, Pay, each left out when it has no data, built from the structured rounds and never from the free text; and the
note splitter (notelog.py) behind the Notes dialog: a dated timeline, newest first, every character kept."""

from datetime import date, datetime

import pytest

from jobwatch import cardfields, notelog, timeline

TODAY = date(2026, 12, 2)
NOW = datetime(2026, 12, 2, 9, 0)  # timeline.build reads the clock for "held"


def tl_of(rec, stored=(), text=None):
    return timeline.build(rec, list(stored), text, TODAY, NOW)


def rec(status="interviewing", **kw):
    return {"status": status, "next_step": None, "follow_up": None, "round": None, "length": None, "note": None, **kw}


def rnd(kind="panel", state="scheduled", day="2026-12-07", time="15:00", **kw):
    return {"id": 1, "kind": kind, "state": state, "day": day, "time": time, "length": 45, "who": "", "mode": "",
            "outcome": "", "note": "", "source": "you", **kw}


def build(r, stored=(), follow="", sheet=None, comp=None):
    return cardfields.build(r, tl_of(r, stored), follow, TODAY, sheet, comp)


def test_a_scheduled_round_is_the_next_event_with_what_when_how_and_who():
    got = build(rec(), [rnd(who="Dana Lee (SVP Engineering), Sam Ortiz", mode="Zoom")])
    assert got["event"] == {"what": "Panel / onsite loop", "day": "2026-12-07", "time": "15:00", "length": 45,
                            "how": "Zoom", "kind": "panel", "final": False}
    assert got["with"] == ["Dana Lee (SVP Engineering)", "Sam Ortiz"]  # a title's comma stays inside its parentheses
    assert got["step"] == ""  # the structured round says it all


def test_the_final_badge_comes_from_the_flag_not_from_the_words():
    words = rec(next_step="FINAL round with the CEO")
    assert build(words, [rnd()])["event"]["final"] is False  # the step says final; the round is not flagged
    assert build(rec(), [rnd(final=1)])["event"]["final"] is True


def test_an_undated_round_is_still_the_event_with_no_day():
    got = build(rec(), [rnd(day=None, time="", kind="executive")])
    assert got["event"]["what"] == "VP / exec round" and got["event"]["day"] is None


def test_only_free_text_shows_as_a_next_step_line_and_nothing_is_parsed_out_of_it():
    got = build(rec(next_step="Waiting to hear from the recruiter"))
    assert got["event"] is None and got["step"] == "Waiting to hear from the recruiter"
    assert got["with"] == [] and got["prep"] is None


def test_a_prep_instruction_in_the_next_step_is_the_prep_note_not_a_next_step():
    got = build(rec(next_step="Prepare a 10 minute system design walk-through"), [rnd()])
    assert got["prep"] == {"sheet": None, "title": None, "why": "", "choices": [],
                           "note": "Prepare a 10 minute system design walk-through"}
    assert got["step"] == ""


def test_the_prep_sheet_joins_the_prep_note():
    got = build(rec(next_step="Review the team's roadmap post"), [rnd()],
                sheet={"sheet": "initech-platform.html", "sheet_title": "Initech: Platform"})
    assert got["prep"] == {"sheet": "initech-platform.html", "title": "Initech: Platform", "why": "", "choices": [],
                           "note": "Review the team's roadmap post"}
    assert build(rec(), [rnd()], sheet={"sheet": "a.html", "sheet_title": None})["prep"]["note"] == ""


def test_a_menu_of_sheets_is_a_prep_field_with_no_sheet_picked():
    choices = [{"name": "b.html", "title": "Initech prep B", "modified": "2026-12-01"},
               {"name": "a.html", "title": "Initech prep A", "modified": "2026-11-20"}]
    got = build(rec(), [rnd()], sheet={"sheet": None, "sheet_title": None, "sheet_choices": choices})
    assert got["prep"]["sheet"] is None and got["prep"]["choices"] == choices and "prep" in got["fields"]
    assert build(rec("rejected"), [rnd()], sheet={"sheet_choices": choices})["prep"] is None  # nothing on an ended card


def test_the_last_round_is_the_latest_done_one_with_its_outcome():
    done = [rnd("recruiter_screen", "done", "2026-11-12", "10:00", outcome="Went well"),
            rnd("hiring_manager", "done", "2026-11-20", "11:00", outcome="Strong; asked about scale"),
            rnd()]
    got = build(rec(), done)
    assert got["last"] == {"what": "Hiring manager", "day": "2026-11-20", "outcome": "Strong; asked about scale"}
    assert build(rec(), [rnd("technical", "done", "2026-11-20", "11:00")])["last"]["outcome"] == ""
    assert build(rec(), [rnd()])["last"] is None


def test_a_long_outcome_is_cut_to_a_few_words():
    got = build(rec(), [rnd("technical", "done", "2026-11-20", outcome="word " * 60)])
    assert len(got["last"]["outcome"]) <= cardfields.OUTCOME_MAX and got["last"]["outcome"].endswith("…")


def test_the_follow_up_field_follows_its_kind():
    base = rec(follow_up="2026-12-14")
    assert build(base, follow="plain")["follow"] == {"kind": "plain", "day": "2026-12-14",
                                                     "text": "Follow up Dec 14 · in 12 days"}
    assert build(base, [rnd()], follow="after_round")["follow"]["text"] == "Follow up Dec 14 · after the round"
    assert build(rec(follow_up="2026-12-03"), [rnd()], follow="hidden")["follow"] is None
    assert build(rec(), follow="")["follow"] is None


def test_pay_lists_what_was_asked_and_offered_only():
    comp = {"base": "$180K", "asked": "$190K", "offered": "", "bonus": "10%"}
    assert build(rec(), comp=comp)["pay"] == [["Asked", "$190K"], ["Bonus", "10%"]]
    assert build(rec(), comp={"base": "$180K"})["pay"] == []
    assert build(rec())["pay"] == []


def test_no_data_at_all_is_an_empty_card():
    got = build(rec("applied"))
    assert got == {"event": None, "step": "", "with": [], "prep": None, "last": None, "follow": None, "pay": [],
                   "fields": []}


def test_an_ended_application_has_no_event_but_keeps_its_last_round():
    stored = [rnd("technical", "done", "2026-11-20", outcome="Not moving forward"), rnd()]
    got = build(rec("rejected", next_step="call Dana"), stored)
    assert got["event"] is None and got["step"] == "" and got["with"] == []
    assert got["last"]["what"] == "Tech interview"


def test_the_present_fields_in_card_order():
    got = build(rec(next_step="Prepare slides", follow_up="2026-12-14"),
                [rnd("recruiter_screen", "done", "2026-11-12", outcome="Went well"), rnd(who="Dana Lee")],
                follow="after_round", comp={"asked": "$190K"})
    assert got["fields"] == ["with", "prep", "last", "follow", "pay"]


# -- the notes dialog: a dated timeline, newest first

def test_dated_entries_split_newest_first():
    note = "2026-11-12: Applied through the site. 2026-11-20: Recruiter screen done, went well. 2026-12-01: Panel set."
    got = notelog.entries(note)
    assert [e["day"] for e in got] == ["2026-12-01", "2026-11-20", "2026-11-12"]
    assert got[0] == {"day": "2026-12-01", "label": "2026-12-01", "text": "Panel set."}


def test_month_day_prefixes_are_entries_too_and_keep_their_own_label():
    note = "11/12: applied\n11/20: screen done. 12/1: panel booked"
    got = notelog.entries(note)
    assert [(e["day"], e["label"], e["text"]) for e in got] == [
        ("", "12/1", "panel booked"), ("", "11/20", "screen done."), ("", "11/12", "applied")]


def test_mixed_prefixes_and_undated_leading_text():
    note = "Referred by a friend at Globex. 2026-11-12: applied. 11/20: screen done"
    got = notelog.entries(note)
    assert [e["label"] for e in got] == ["11/20", "2026-11-12", ""]
    assert got[-1]["text"] == "Referred by a friend at Globex." and got[-1]["day"] == ""


def test_a_note_with_no_dates_is_one_undated_entry():
    assert notelog.entries("Just a thought.\nOn two lines.") == [
        {"day": "", "label": "", "text": "Just a thought.\nOn two lines."}]
    assert notelog.entries("") == [] and notelog.entries(None) == [] and notelog.entries("  \n ") == []


def test_a_date_in_the_middle_of_a_sentence_is_not_an_entry():
    note = "2026-11-12: moved the call from 11/20 to 11/21: fine"
    got = notelog.entries(note)
    assert len(got) == 1 and got[0]["text"] == "moved the call from 11/20 to 11/21: fine"


@pytest.mark.parametrize("note", [
    "2026-11-12: a 2026-11-20: b\n\nloose line\n12/1: c",
    "x 11/2: y. 11/3: z  tail",
    "2026-11-12:no space after the colon 2026-11-13: ok",
    "unicode ✓ 2026-11-12: café — naïve",
])
def test_nothing_is_lost_or_reordered(note):
    got = notelog.entries(note)
    rebuilt = " ".join(f"{e['label']}: {e['text']}" if e["label"] else e["text"] for e in reversed(got))
    assert "".join(rebuilt.split()) == "".join(note.split())
    assert notelog.count(note) == sum(1 for e in got if e["label"])
