"""The interview rounds timeline: rounds as structured records, written when the next step moves, the timeline the
Details dialog, the lists and the MCP tools show, and the backfill that proposes done rounds from the History."""

import sqlite3
import time
from datetime import date, datetime, timedelta

import pytest

from jobwatch import cli, rounds, timeline
from jobwatch import mcp_server as mcp
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.web import ApiError, App

from .test_cli import run
from .test_mcp_tools import TOOLS

TODAY = date(2026, 11, 27)  # a Friday
NOW = datetime(2026, 11, 27, 9, 0)
KEY = "lever:initech:eng"


def at(days, clock="14:00"):
    """An ISO meeting time `days` from the real today (a next step the parser reads without a year)."""
    return f"{date.today() + timedelta(days=days):%Y-%m-%d}T{clock}"


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    s.sync("lever", "initech", [Job(source="lever", company="initech", id="eng", title="Field Engineer", url="",
                                    description="Our four-round interview process is short.")])
    s.set_status([KEY], "interviewing")
    return s


def rec(next_step=None, round=None, status="interviewing", note=None, length=None):
    return {"status": status, "next_step": next_step, "round": round, "length": length, "note": note,
            "follow_up": None}


def stored(**kw):
    return {"id": 1, "kind": "", "state": "done", "day": "2026-11-18", "time": "", "length": None, "who": "",
            "mode": "", "outcome": "", "note": "", "source": "you", **kw}


# -- reading words

@pytest.mark.parametrize("text, kind", [
    ("System design interview", "system_design"), ("panel interview", "panel"), ("onsite loop", "panel"),
    ("HM round", "hiring_manager"), ("call with the hiring manager", "hiring_manager"),
    ("recruiter intro call", "recruiter_screen"), ("coding interview", "technical"), ("VP chat", "executive"),
    ("HR round", "hr"), ("coffee with Sam", "informal"), ("offer call", "offer_call"),
    ("the hm said", ""), ("Interview Tuesday", ""), ("", ""), (None, ""),
])
def test_the_kind_a_text_names(text, kind):
    assert timeline.kind_from_text(text) == kind


def test_who_and_where():
    assert timeline.who_from_text("Panel with Dana Lee and Sam Ortiz on Zoom") == "Dana Lee, Sam Ortiz"
    assert timeline.who_from_text("call with the recruiter") == ""
    assert timeline.who_from_text("call with Teams link, Tue") == ""  # not a name
    assert timeline.mode_from_text("Intro call on Zoom") == "Zoom"
    assert timeline.mode_from_text("phone screen") == "Phone" and timeline.mode_from_text("Tuesday") == ""


@pytest.mark.parametrize("given, shown", [("14:30", "14:30"), ("2:30 PM", "14:30"), ("2pm", "14:00"),
                                          ("12 AM", "00:00"), ("", ""), ("none", "")])
def test_times(given, shown):
    assert timeline.clock(given) == shown


@pytest.mark.parametrize("bad", ["soon", "25:00", "13 PM", "14"])
def test_a_time_that_isnt(bad):
    with pytest.raises(ValueError, match="isn't a time"):
        timeline.clock(bad)


def test_a_posting_that_names_its_process():
    assert timeline.typical_rounds("We run a four-round interview process.") == 4
    assert timeline.typical_rounds("The interview process has 3 stages.") == 3
    assert timeline.typical_rounds("Expect 5 rounds of interviews") == 5
    assert timeline.typical_rounds("Round 2 of the contest") is None and timeline.typical_rounds(None) is None


# -- the timeline

def test_no_rounds_is_an_empty_timeline():
    tl = timeline.build(rec(), [], today=TODAY, now=NOW)
    assert tl["items"] == [] and tl["chip"] is None and tl["number"] is None and tl["next"] is None


def test_done_rounds_then_the_next_one_then_nothing_invented():
    step = "Panel with Dana Lee on Zoom 2026-11-30T12:00"
    tl = timeline.build(rec(step, "panel", length="60"), [stored(kind="recruiter_screen", who="Pat Kim"),
                                                       stored(id=2, kind="hiring_manager", day="2026-11-24")],
                        "A four-round interview process", TODAY, NOW)
    assert [(r["number"], r["state"], r["label"]) for r in tl["items"]] == [
        (1, "done", "Recruiter screen"), (2, "done", "Hiring manager"), (3, "next", "Panel / onsite loop")]
    nxt = tl["next"]
    assert (nxt["day"], nxt["time"], nxt["length"], nxt["who"], nxt["mode"]) == (
        "2026-11-30", "12:00", 60, "Dana Lee", "Zoom")
    assert tl["done"] == 2 and tl["number"] == 3 and tl["typical"] == 4
    assert tl["chip"] == "Round 3 of ~4 · next: Panel / onsite loop Mon Nov 30 12 PM"
    assert len(tl["items"]) == 3  # no fourth round is made up from the posting's four


def test_the_chip_says_of_question_mark_when_nothing_says_how_many():
    tl = timeline.build(rec("Panel 2026-11-30T12:00", "panel"), [stored()], None, TODAY, NOW)
    assert tl["chip"] == "Round 2 of ? · next: Panel / onsite loop Mon Nov 30 12 PM"


def test_a_round_whose_time_passed_is_held_until_its_outcome_is_recorded():
    tl = timeline.build(rec("Intro call 2026-11-26T14:00", "recruiter_screen"), [], None, TODAY, NOW)
    [r] = tl["items"]
    assert r["state"] == "held" and tl["next"] is None and tl["held"] == 1
    assert tl["chip"] == "Round 1 held · how did it go?"


def test_when_nothing_is_scheduled():
    tl = timeline.build(rec(), [stored(), stored(id=2, day="2026-11-20")], None, TODAY, NOW)
    assert tl["chip"] == "2 rounds done · none scheduled" and tl["next"] is None


def test_a_next_step_with_no_time_is_a_round_with_no_day():
    tl = timeline.build(rec("Panel interview, the recruiter will schedule", "panel"), [], None, TODAY, NOW)
    [r] = tl["items"]
    assert (r["state"], r["day"], r["time"]) == ("next", None, "")
    assert tl["chip"] == "Round 1 of ? · next: Panel / onsite loop, not dated yet"
    # not past applied: "wait for a recruiter screen" is a hope, not a round
    assert timeline.build(rec("wait for a recruiter screen", status="applied"), [], None, TODAY, NOW)["items"] == []


def test_two_meetings_in_one_step_are_two_rounds():
    step = "Sync with Pat Kim 2026-11-30T09:30; final round 2026-12-02T17:00"
    tl = timeline.build(rec(step), [], None, TODAY, NOW)
    assert [(r["state"], r["day"], r["kind"]) for r in tl["items"]] == [
        ("next", "2026-11-30", ""), ("scheduled", "2026-12-02", "panel")]


def test_an_ended_application_shows_only_what_was_held():
    tl = timeline.build(rec("Panel 2026-11-30T12:00", "panel", status="rejected"), [stored()], None, TODAY, NOW)
    assert [r["state"] for r in tl["items"]] == ["done"] and tl["next"] is None


def test_the_stored_round_for_the_next_step_is_not_listed_twice():
    mine = stored(id=3, state="scheduled", day="2026-11-30", time="12:00", length=60, kind="panel", source="next_step")
    tl = timeline.build(rec("Panel 2026-11-30T12:00", "panel", length="60"), [mine], None, TODAY, NOW)
    assert [r["id"] for r in tl["items"]] == [3]


# -- rounds written when the next step moves

def rows(store):
    return [(r["day"][5:], r["state"], r["kind"], r["source"]) for r in store.rounds_for([KEY]).get(KEY, [])]


def test_setting_the_next_step_records_the_round(store):
    store.track(KEY, next_step=f"Intro call with Pat Kim on Zoom {at(3)}", round="recruiter_screen", length="30m")
    [r] = store.rounds_for([KEY])[KEY]
    assert (r["kind"], r["state"], r["length"], r["who"], r["mode"], r["source"], r["time"]) == (
        "recruiter_screen", "scheduled", 30, "Pat Kim", "Zoom", "next_step", "14:00")
    store.track(KEY, next_step=f"Intro call with Pat Kim on Zoom {at(3)}")  # again: still one
    assert len(store.rounds_for([KEY])[KEY]) == 1


def test_moving_the_step_before_it_happened_moves_the_round(store):
    store.track(KEY, next_step=f"Intro call {at(3)}", round="recruiter_screen")
    store.track(KEY, next_step=f"Intro call {at(5)}")
    assert rows(store) == [((date.today() + timedelta(days=5)).strftime("%m-%d"), "scheduled",
                            "recruiter_screen", "next_step")]


def test_replacing_a_step_whose_time_passed_makes_the_round_done(store):
    store.track(KEY, next_step=f"Hiring manager call {at(-2)}", round="hiring_manager")
    assert rows(store)[0][1] == "scheduled"
    store.track(KEY, next_step=f"Technical interview {at(4)}", round="technical")
    assert [(r[1], r[2]) for r in rows(store)] == [("done", "hiring_manager"), ("scheduled", "technical")]
    store.track(KEY, next_step="wait for their decision", round="")  # one still ahead, dropped: it won't happen
    assert [(r[1], r[2]) for r in rows(store)] == [("done", "hiring_manager")]


def test_an_application_with_a_step_from_before_gets_its_round_when_the_step_changes(store):
    store.db.execute("UPDATE jobs SET next_step=?, round='panel' WHERE key=?", (f"Panel {at(-1)}", KEY))
    assert rows(store) == []  # nothing recorded yet: the timeline reads the step itself
    store.track(KEY, next_step="check in with the recruiter", round="")
    assert [(r[1], r[2]) for r in rows(store)] == [("done", "panel")]


def test_a_rejection_drops_the_rounds_still_ahead(store):
    store.track(KEY, next_step=f"Panel {at(4)}", round="panel")
    store.set_status([KEY], "rejected")
    store.track(KEY, next_step=f"Panel {at(4)}")
    assert rows(store) == []


# -- by hand

def test_add_edit_done_delete(store):
    first = store.add_round(KEY, kind="recruiter_screen", day="2026-11-10", who="Pat Kim", length="30m")
    [r] = store.rounds_for([KEY])[KEY]
    assert (r["state"], r["source"], r["length"]) == ("done", "you", 30)  # a day that has passed: done
    soon = store.add_round(KEY, kind="panel", day=at(4)[:10], time="2:30 PM")
    assert store.get_round(KEY, soon)["state"] == "scheduled" and store.get_round(KEY, soon)["time"] == "14:30"
    store.finish_round(KEY, soon, "Went well", "Asked about on-call")
    assert (store.get_round(KEY, soon)["state"], store.get_round(KEY, soon)["outcome"]) == ("done", "Went well")
    store.edit_round(KEY, first, who="Pat Kim, Lee Cho", mode="Phone")
    assert store.get_round(KEY, first)["who"] == "Pat Kim, Lee Cho"
    store.delete_round(KEY, first)
    assert [r["id"] for r in store.rounds_for([KEY])[KEY]] == [soon]
    with pytest.raises(ValueError, match="no round"):
        store.get_round(KEY, first)


@pytest.mark.parametrize("fields, message", [
    ({"kind": "chat"}, "round must be one of"), ({"day": "soonish"}, "isn't a date"),
    ({"time": "later"}, "isn't a time"), ({"state": "done"}, "needs the day"), ({"length": "x"}, "length must be"),
    ({"mood": "x"}, "unknown round field"),
])
def test_a_round_that_isnt_valid(store, fields, message):
    with pytest.raises(ValueError, match=message):
        store.add_round(KEY, **fields)


def test_the_final_flag_is_stored_set_and_cleared(store):
    plain = store.add_round(KEY, kind="technical", day="2026-11-10")
    assert store.get_round(KEY, plain)["final"] == 0 and timeline.public(store.get_round(KEY, plain))["final"] is False
    last = store.add_round(KEY, kind="panel", day=at(4)[:10], final=True)
    assert store.get_round(KEY, last)["final"] == 1 and timeline.public(store.get_round(KEY, last))["final"] is True
    store.edit_round(KEY, last, who="Sam Ortiz")  # an edit that leaves it out keeps it
    assert store.get_round(KEY, last)["final"] == 1
    store.edit_round(KEY, last, final=False)
    assert store.get_round(KEY, last)["final"] == 0
    store.edit_round(KEY, plain, final="yes")
    assert store.get_round(KEY, plain)["final"] == 1


def test_a_state_file_from_before_the_flag_gets_the_column(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE interview_rounds (id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, "
                "kind TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT 'scheduled', day TEXT, "
                "time TEXT NOT NULL DEFAULT '', length INTEGER, who TEXT NOT NULL DEFAULT '', "
                "mode TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', "
                "source TEXT NOT NULL DEFAULT 'you', created_at TEXT NOT NULL)")
    old.execute("INSERT INTO interview_rounds (key, kind, state, day, created_at) VALUES "
                "('lever:initech:eng', 'hr', 'done', '2026-11-02', '2026-11-02T10:00:00')")
    old.commit()
    old.close()
    s = Store(path)
    [r] = s.rounds_for(["lever:initech:eng"])["lever:initech:eng"]
    assert (r["kind"], r["final"]) == ("hr", 0)  # the row that was there is not final
    s.edit_round("lever:initech:eng", r["id"], final=True)
    assert s.get_round("lever:initech:eng", r["id"])["final"] == 1
    s.close()


@pytest.mark.parametrize("rows, chip, total", [
    # the next round is flagged: the total is the rounds there are
    ([{}, {"id": 2, "kind": "hiring_manager", "day": "2026-11-24"},
      {"id": 3, "kind": "panel", "state": "scheduled", "day": "2026-11-30", "time": "12:00", "final": 1}],
     "Round 3 of 3 · final · next: Panel / onsite loop Mon Nov 30 12 PM", 3),
    # nothing flagged: still "of ?"
    ([{}, {"id": 2, "kind": "panel", "state": "scheduled", "day": "2026-11-30", "time": "12:00"}],
     "Round 2 of ? · next: Panel / onsite loop Mon Nov 30 12 PM", None),
    # the flagged round is later than the next one: the total is known, the next is not the last
    ([{}, {"id": 2, "kind": "technical", "state": "scheduled", "day": "2026-11-30", "time": "12:00"},
      {"id": 3, "kind": "executive", "state": "scheduled", "day": "2026-12-04", "final": 1}],
     "Round 2 of 3 · next: Tech interview Mon Nov 30 12 PM", 3),
    # the flagged round was held: nothing to come, and the count is known
    ([{}, {"id": 2, "kind": "executive", "day": "2026-11-24", "final": 1}], "2 rounds done · none scheduled", 2),
    # a round after the flagged one: the data disagrees, so "?"
    ([{}, {"id": 2, "kind": "panel", "state": "scheduled", "day": "2026-11-30", "time": "12:00", "final": 1},
      {"id": 3, "kind": "hr", "state": "scheduled", "day": "2026-12-04"}],
     "Round 2 of ? · next: Panel / onsite loop Mon Nov 30 12 PM", None),
    # two flagged: also not known
    ([{"final": 1}, {"id": 2, "kind": "panel", "state": "scheduled", "day": "2026-11-30", "final": 1}],
     "Round 2 of ? · next: Panel / onsite loop Mon Nov 30", None),
])
def test_the_chip_knows_the_total_when_the_last_round_is_flagged(rows, chip, total):
    tl = timeline.build(rec(), [stored(**r) for r in rows], None, TODAY, NOW)
    assert (tl["chip"], tl["total"]) == (chip, total)
    assert timeline.known_total(tl["items"]) == total


def test_the_lists_get_the_flag_dot_and_never_a_trailing_unknown(store):
    store.add_round(KEY, kind="recruiter_screen", day="2026-11-02")
    store.add_round(KEY, kind="panel", day=at(4)[:10], final=True)
    [row] = [(j, r) for j, r in store.applications() if j.key == KEY]
    got = timeline.summaries(store, [row])[KEY]
    assert (got["total"], got["dots"], got["final_dot"], got["next"]["final"]) == (2, ["done", "next"], 1, True)
    assert got["chip"].startswith("Round 2 of 2 · final")
    store.edit_round(KEY, store.rounds_for([KEY])[KEY][1]["id"], final=False)
    [row] = [(j, r) for j, r in store.applications() if j.key == KEY]
    got = timeline.summaries(store, [row])[KEY]
    assert (got["total"], got["final_dot"], got["next"]["final"]) == (None, None, False)
    assert got["chip"].startswith("Round 2 of ~4")  # the posting's four rounds: a hint, not the flagged total


def test_a_round_from_the_next_step_keeps_its_day_but_takes_its_kind_and_length(store):
    store.track(KEY, next_step=f"Call {at(3)}", round="panel")
    [r] = store.rounds_for([KEY])[KEY]
    with pytest.raises(ValueError, match="change the step"):
        timeline.change(store, KEY, "edit", r["id"], day="2030-01-01")
    timeline.change(store, KEY, "edit", r["id"], kind="executive", length="45m", who="Sam Ortiz")
    assert store.find(KEY)[1]["round"] == "executive" and store.find(KEY)[1]["length"] == "45"
    assert [(x["kind"], x["length"], x["who"], x["source"]) for x in store.rounds_for([KEY])[KEY]] == [
        ("executive", 45, "Sam Ortiz", "next_step")]


def test_editing_an_inferred_round_makes_it_yours(store):
    rid = store.add_round(KEY, source="inferred", kind="", day="2026-11-10")
    assert store.get_round(KEY, rid)["source"] == "inferred"
    store.edit_round(KEY, rid, kind="technical")
    assert store.get_round(KEY, rid)["source"] == "you"


# -- the backfill

HISTORY = ("2026-11-10: Applied online. "
           "2026-11-12: Recruiter screen with Dana Lee done, went well. Moved to the hiring manager. "
           "2026-11-16: Hiring manager round scheduled for Thu 11/19, invite sent. "
           "2026-11-19: 11/19 HM round: Sam Ortiz asked about on-call. "
           "2026-11-20: Waiting to hear. Reply drafted to the recruiter. "
           "2026-11-24: System design interview with Pat Kim and Lee Cho done, did well on it. "
           "2026-11-25: Thank-you note sent after the loop.")


def test_infer_reads_done_rounds_from_the_history_and_skips_scheduling_lines():
    found = timeline.infer(rec(note=HISTORY), TODAY)
    assert [(r["day"], r["kind"], r["who"], r["outcome"]) for r in found] == [
        ("2026-11-12", "recruiter_screen", "Dana Lee", "Went well"),
        ("2026-11-19", "hiring_manager", "", ""),
        ("2026-11-24", "system_design", "Pat Kim, Lee Cho", "Went well"),
    ]  # the thank-you of 11/25 is a message, not a round
    assert all(r["state"] == "done" and r["source"] == "inferred" for r in found)
    assert "scheduled" not in found[1]["note"] and found[0]["note"].startswith("Recruiter screen with Dana Lee")


@pytest.mark.parametrize("note", [
    "2026-11-12: The form had no pay question; say it in the recruiter screen.",
    "2026-11-12: The 11/12 call did not happen, he cited technical issues.",
    "2026-11-12: Next if passed: technical round with two engineers.",
    "2026-11-12: Asked for availability for the system design interview.",
    "2026-11-12: Intro call went well. 2026-11-30: Intro call done.",  # the second is in the future
    "Intro call done.",  # no day anywhere
])
def test_infer_leaves_out_what_isnt_a_held_round(note):
    found = timeline.infer(rec(note=note), date(2026, 11, 20))
    assert [r["day"] for r in found] in ([], ["2026-11-12"])
    assert not any(r["day"] > "2026-11-20" for r in found)


@pytest.mark.parametrize("line", [
    "2026-11-10: Took the CodeSignal assessment.",
    "2026-11-10: Finished the HackerRank test, felt fine.",
    "2026-11-10: Submitted the coding assignment (take-home).",
    "2026-11-10: Did the online assessment tonight.",
    "2026-11-10: Completed the coding assessment, went well.",
])
def test_infer_proposes_a_coding_assignment_from_a_line_that_mentions_one(line):
    [r] = timeline.infer(rec(note=line), TODAY)
    assert (r["day"], r["kind"], r["state"], r["source"]) == ("2026-11-10", "coding_assessment", "done", "inferred")


@pytest.mark.parametrize("line", [
    "2026-11-10: Recruiter sent a CodeSignal link, due Friday.",
    "2026-11-10: Waiting for feedback on the HackerRank test.",
    "2026-11-10: Received the take-home, deadline next week.",
    "2026-11-10: Scheduled the online assessment for Monday.",
    "2026-11-10: Expecting a coding assignment soon.",
    "2026-11-30: Took the CodeSignal assessment.",  # a day ahead is never a held round
])
def test_infer_leaves_out_a_coding_assignment_that_was_only_sent_or_awaited(line):
    assert timeline.infer(rec(note=line), TODAY) == []


def test_a_coding_assignment_is_not_mistaken_for_a_live_technical_round():
    assert timeline.kind_from_text("coding assessment on CodeSignal") == "coding_assessment"
    assert timeline.kind_from_text("Take-home project") == "coding_assessment"
    assert timeline.kind_from_text("live coding interview") == "technical"
    note = "2026-11-10: Live coding interview done. 2026-11-12: HackerRank done."
    [tech, test] = timeline.infer(rec(note=note), TODAY)
    assert (tech["kind"], test["kind"]) == ("technical", "coding_assessment")


def test_an_undated_first_line_can_start_with_its_day():
    [r] = timeline.infer(rec(note="11/13 HM round: Sam asked about caching. 2026-11-16: Waiting."), TODAY)
    assert (r["day"], r["kind"]) == ("2026-11-13", "hiring_manager")


def test_new_proposals_leave_out_rounds_you_already_have(store):
    r = rec(note=HISTORY)
    have = [stored(day="2026-11-12", kind="recruiter_screen")]
    assert [p["day"] for p in timeline.new_proposals(r, have, TODAY)] == ["2026-11-19", "2026-11-24"]


@pytest.mark.parametrize("line", [
    "2026-11-12: 11/12: a second thank-you sent to the panel, this time with Dana Lee copied.",
    "2026-11-12: Thank-you note sent after the loop.",
    "2026-11-12: Sent a thank-you to everyone I met on the panel.",
    "2026-11-12: Thanks email to the panel done.",
    "2026-11-12: Follow-up email sent to the panel.",
    "2026-11-12: Resent my follow-up to the people I met in the loop.",
    "2026-11-12: Dana texted: the panel went well.",
    "2026-11-12: Emailed Pat Kim, who I spoke with in the screen.",
    "2026-11-12: Sent to the interviewers I talked with in the technical round.",
    "2026-11-12: Emailed the recruiter about the take-home.",
    "2026-11-12: Sent a thank-you for the coding assessment.",
])
def test_a_message_about_a_round_is_not_a_round_that_was_held(line):
    assert timeline.infer(rec(note=line), TODAY) == []


@pytest.mark.parametrize("line, kind", [
    ("2026-11-12: Panel done, thank-you sent.", "panel"),
    ("2026-11-12: Recruiter screen done and sent a thank-you to Dana.", "recruiter_screen"),
    ("2026-11-12: 11/12 HM round: Sam asked how we sent alerts.", "hiring_manager"),
    ("2026-11-12: Technical interview done after Sam sent the problem.", "technical"),
    ("2026-11-12: Follow-up interview with Dana Lee done.", ""),
    ("2026-11-12: Took the CodeSignal test, sent a thank-you.", "coding_assessment"),
    ("2026-11-12: Sent the take-home solution to Dana.", "coding_assessment"),
])
def test_a_round_that_was_held_still_counts_when_the_line_mentions_a_message(line, kind):
    [r] = timeline.infer(rec(note=line), TODAY)
    assert (r["day"], r["kind"]) == ("2026-11-12", kind)


@pytest.mark.parametrize("line", [
    "2026-11-19: Spoke with Dana Lee after the panel.",
    "2026-11-19: Debriefed with Dana about the panel.",
    "2026-11-19: Spoke with Dana after the 11/17 panel, an answer comes next week.",
    "2026-11-19: Where it stands: 11/17 panel done, Sam Ortiz is lined up for 11/27.",
    "2026-11-19: Talked with Dana about the interview.",
])
def test_a_line_that_points_back_at_a_round_you_have_proposes_no_second_one(line):
    assert timeline.new_proposals(rec(note=line), [stored(day="2026-11-17", kind="panel")], TODAY) == []
    both = rec(note=f"2026-11-17: Panel done. {line}")  # the round is only proposed itself: still one
    assert [p["day"] for p in timeline.new_proposals(both, [], TODAY)] == ["2026-11-17"]


@pytest.mark.parametrize("line, kind", [
    ("2026-11-19: Second technical round done.", "technical"),
    ("2026-11-19: Technical round done after the screen.", "technical"),
    ("2026-11-19: Second panel done, they asked about the panel before it.", "panel"),
    ("2026-11-19: System design done, we talked about the call center.", "system_design"),
])
def test_a_later_round_of_its_own_is_still_proposed(line, kind):
    have = [stored(day="2026-11-10", kind="technical"), stored(day="2026-11-11", kind="recruiter_screen"),
            stored(day="2026-11-12", kind="panel")]
    assert [(p["day"], p["kind"]) for p in timeline.new_proposals(rec(note=line), have, TODAY)] == [
        ("2026-11-19", kind)]


@pytest.mark.parametrize("line", ["2026-11-12: Technical interview with Will Park done.",
                                  "2026-11-12: Will Park ran the technical interview: done."])
def test_someone_named_will_does_not_make_a_held_round_sound_like_one_to_come(line):
    assert [p["kind"] for p in timeline.infer(rec(note=line), TODAY)] == ["technical"]


def test_what_will_happen_is_still_not_a_round():
    assert timeline.infer(rec(note="2026-11-12: Dana will call when the technical round is done."), TODAY) == []


def test_a_line_pointing_back_with_no_such_round_on_record_is_proposed():
    [p] = timeline.new_proposals(rec(note="2026-11-19: Spoke with Dana after the panel."), [], TODAY)
    assert (p["day"], p["kind"]) == ("2026-11-19", "panel")


@pytest.mark.parametrize("line", [
    "2026-11-19: Dana Lee wrote this evening: did fine in the system design interview; a take-home comes next.",
    "2026-11-19: Dana Lee said the system design interview went well.",
    "2026-11-19: Heard from Dana: did fine on the system design round.",
    "2026-11-19: Portal updated. Did great on the system design interview.",
])
def test_news_of_how_a_round_went_is_not_a_second_one(line):
    assert timeline.new_proposals(rec(note=line), [stored(day="2026-11-10", kind="system_design")], TODAY) == []
    both = rec(note=f"2026-11-10: System design round done with Pat Kim. {line}")
    assert [p["day"] for p in timeline.new_proposals(both, [], TODAY)] == ["2026-11-10"]
    assert [p["kind"] for p in timeline.new_proposals(rec(note=line), [], TODAY)] == ["system_design"]  # the only word


@pytest.mark.parametrize("line", [
    "2026-11-19: Second system design round done; Dana said it was the last.",
    "2026-11-19: System design interview done, Dana said it went well.",
    "2026-11-19: Did well on the system design round.",
])
def test_a_second_round_told_first_hand_is_still_one(line):
    have = [stored(day="2026-11-10", kind="system_design")]
    assert [p["day"] for p in timeline.new_proposals(rec(note=line), have, TODAY)] == ["2026-11-19"]


@pytest.mark.parametrize("line", [
    "2026-11-10: Chose to defer the HackerRank test until after the holidays.",
    "2026-11-10: Pushed the take-home back a week.",
    "2026-11-10: Pushing out the HackerRank test until after the move.",
    "2026-11-10: The online assessment was moved to next week.",
    "2026-11-10: Putting off the coding test.",
    "2026-11-10: Plan to take the CodeSignal test this weekend.",
    "2026-11-10: Have not taken the online assessment.",
    "2026-11-10: Take-home rules from Dana: two hours, any editor.",
    "2026-11-10: Any language is fine for the take-home.",
    "2026-11-10: Hardly any questions on the take-home.",
    "2026-11-10: Dana says the team liked the take-home.",
    "2026-11-10: Still to come, a HackerRank test of 45 minutes.",
])
def test_an_assessment_put_off_still_to_take_or_only_named_is_not_done(line):
    assert timeline.infer(rec(note=line), TODAY) == []


@pytest.mark.parametrize("line", [
    "2026-11-10: Pushed the take-home to GitHub.",
    "2026-11-10: Took the CodeSignal test after pushing the other test a week.",
    "2026-11-10: Finished the coding assignment, decided to take the rest of the day off.",
])
def test_an_assessment_that_was_taken_still_counts(line):
    assert [r["kind"] for r in timeline.infer(rec(note=line), TODAY)] == ["coding_assessment"]


def test_a_line_listing_rounds_with_their_days_gives_each():
    note = "2026-11-20: Tidied the history. Screening call with Sam 11/03, intro with Dana Lee 11/05, HM round 11/10."
    assert [(r["day"], r["kind"], r["who"]) for r in timeline.infer(rec(note=note), TODAY)] == [
        ("2026-11-03", "recruiter_screen", "Sam"), ("2026-11-05", "recruiter_screen", "Dana Lee"),
        ("2026-11-10", "hiring_manager", "")]
    have = [stored(day="2026-11-05", kind="recruiter_screen"), stored(day="2026-11-10", kind="hiring_manager")]
    assert [p["day"] for p in timeline.new_proposals(rec(note=note), have, TODAY)] == ["2026-11-03"]


@pytest.mark.parametrize("line", [
    "2026-11-12: Intro call with Sam 11/02.",                      # one alone says nothing of being had
    "2026-11-12: Intro call 11/16, HM round 11/18.",                # still ahead
    "2026-11-12: Times offered: intro call 11/02, HM round 11/06.",
    "2026-11-12: Intro call 11/02, form sent 11/06.",
    "2026-11-12: Cancelled: intro call 11/02, HM round 11/06.",
])
def test_other_lines_with_days_list_no_rounds(line):
    assert timeline.infer(rec(note=line), TODAY) == []


def test_recheck_lists_written_rounds_the_notes_no_longer_say(tmp_path, capsys):
    watch = tmp_path / "jobwatch.yaml"
    watch.write_text("companies:\n  - greenhouse:example\nstate: state.db\ncache: cache\n")
    s = Store(tmp_path / "state.db")
    job = s.add("Initech", "Field Engineer", status="interviewing")
    s.add_note(job.key, "Deferred the take-home a week. Recruiter screen done.")
    today = date.today().isoformat()
    for kind in ("coding_assessment", "recruiter_screen"):
        s.add_round(job.key, source="inferred", kind=kind, state="done", day=today)
    s.add_round(job.key, kind="panel", state="done", day="2026-01-05")  # yours: never listed
    [(key, _, gone)] = timeline.unsupported(s)
    assert key == job.key and [r["kind"] for r in gone] == ["coding_assessment"]
    s.close()
    out = run(capsys, "-c", str(watch), "rounds", "--recheck").out
    assert "1 round(s) in 1 application(s)" in out and "Coding assignment" in out and "Recruiter screen" not in out
    s = Store(tmp_path / "state.db")
    assert len(s.rounds_for([job.key])[job.key]) == 3  # read-only
    s.close()


SCREEN = "Recruiter screen with Dana Lee done, went well."


def test_a_round_you_deleted_is_not_proposed_again(store):
    store.add_note(KEY, SCREEN)
    timeline.apply(store, timeline.proposals(store, [KEY]))
    [r] = store.rounds_for([KEY])[KEY]
    timeline.change(store, KEY, "delete", r["id"])
    assert timeline.proposals(store, [KEY])[0][2] == []  # the line is still in the note
    assert timeline.payload(store, *store.find(KEY))["proposed"] == []
    assert timeline.found_counts(store, store.applications())["rounds"] == 0
    store.add_note(KEY, "2026-11-12: Technical interview done.")  # another day, another round: offered
    assert [p["kind"] for p in timeline.proposals(store, [KEY])[0][2]] == ["technical"]


def test_offers_put_away_stay_away_until_the_notes_say_something_new(store):
    store.add_note(KEY, f"2026-11-10: {SCREEN}")
    found = timeline.found_counts(store, store.applications())
    assert (found["rounds"], found["applications"]) == (1, 1)
    assert timeline.dismiss(store, found["proposals"]) == 1
    assert timeline.found_counts(store, store.applications()) == {"rounds": 0, "applications": 0, "proposals": []}
    assert timeline.payload(store, *store.find(KEY))["proposed"] == []
    assert timeline.proposals(store, [KEY], offered=True)[0][2] == []
    assert len(timeline.proposals(store, [KEY])[0][2]) == 1  # asked for by name (`rounds --backfill`), still there
    store.add_note(KEY, "2026-11-12: Technical interview done.")
    assert [p["day"] for p in timeline.found_counts(store, store.applications())["proposals"]] == ["2026-11-12"]


def test_putting_an_offer_away_does_not_undo_that_the_round_was_deleted(store):
    store.add_note(KEY, f"2026-11-10: {SCREEN}")
    timeline.apply(store, timeline.proposals(store, [KEY]))
    timeline.change(store, KEY, "delete", store.rounds_for([KEY])[KEY][0]["id"])
    timeline.dismiss(store, [{"key": KEY, "day": "2026-11-10", "kind": "recruiter_screen"}])
    assert timeline.proposals(store, [KEY])[0][2] == []


@pytest.mark.parametrize("bad", [None, [], "x", [{}], [{"key": KEY}], [{"key": KEY, "day": "soon", "kind": ""}],
                                 [{"key": KEY, "day": "2026-11-10", "kind": "lunch"}]])
def test_putting_offers_away_needs_each_ones_job_day_and_kind(store, bad):
    with pytest.raises(ValueError):
        timeline.dismiss(store, bad)


def test_the_backfill_proposes_and_applies_only_for_the_keys_named(store, watchlist, capsys):
    store.add_note(KEY, "Recruiter screen with Dana Lee done, went well.")  # dated today
    other = Job(source="lever", company="initech", id="two", title="Analyst", url="")
    store.sync("lever", "initech", [store.job(KEY), other])
    store.set_status(["lever:initech:two"], "applied", "2026-11-01: Call with Pat Kim done.")
    found = timeline.proposals(store)
    assert {k: [p["kind"] for p in props] for k, _, props in found} == {
        KEY: ["recruiter_screen"], "lever:initech:two": [""]}
    assert store.rounds_for() == {}  # proposing writes nothing
    timeline.apply(store, timeline.proposals(store, [KEY]))
    assert list(store.rounds_for()) == [KEY]
    assert store.rounds_for([KEY])[KEY][0]["source"] == "inferred"
    assert timeline.proposals(store, [KEY])[0][2] == []  # a second time adds nothing


# -- the command

@pytest.fixture
def eastern(monkeypatch):
    """This computer on New York's clock: the steps below name their times in ET."""
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


CODING = "Coding interview Fri 12/11 3:00-4:30 PM ET on Zoom"
TAIL = " Hand coding in Python, AI-assisted part in Ruby. Prep starts 12/1"


@pytest.mark.parametrize("step", [
    CODING + " (invite on calendar, moved from 12/7), with Jane Doe and John Roe; CoderPad (link comes in Zoom chat)."
    + TAIL,
    CODING + ", with Jane Doe and John Roe. CoderPad link comes in Zoom chat." + TAIL,
    CODING + " (invite on calendar), with Jane Doe and John Roe; practice with handcode",
    CODING + ", with Jane Doe and John Roe. Moved from Mon 12/7, follow up 12/14.",
])
def test_a_step_with_later_dates_is_one_round_on_its_first_day_and_time(eastern, step):
    tl = timeline.build(rec(step, "technical"), [], None, TODAY, NOW)
    [r] = tl["items"]
    assert (r["day"], r["time"], r["length"], r["state"]) == ("2026-12-11", "15:00", 90, "next")
    assert r["who"] == "Jane Doe, John Roe"
    assert tl["chip"] == "Round 1 of ? · next: Tech interview Fri Dec 11 3 PM"


@pytest.mark.parametrize("step", [
    "Coding interview Fri 12/11 on Zoom, with Jane Doe; moved from 12/7",   # a day, no time
    "Coding interview on Zoom, with Jane Doe; prep starts 12/1",            # only a later date
    "Coding interview 12/11 or 12/14 at 3 PM ET; prep starts 12/1",         # two days to choose from
])
def test_a_step_that_gives_no_one_day_and_time_stays_a_round_with_no_day(eastern, step):
    [r] = timeline.build(rec(step, "technical"), [], None, TODAY, NOW)["items"]
    assert (r["day"], r["time"]) == (None, "")


def test_the_command_reads_the_day_and_time_from_a_step_with_later_dates(watchlist, capsys, eastern):
    c = ("-c", str(watchlist))
    soon = date.today() + timedelta(days=6)
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing")
    run(capsys, *c, "mark", "field-engineer", "--next", f"Coding interview {soon:%a} {soon.month}/{soon.day} "
        f"3:00-4:30 PM ET on Zoom (invite on calendar, moved from {soon - timedelta(days=4):%-m/%-d}), with Jane Doe "
        f"and John Roe; CoderPad (link comes in Zoom chat). Prep starts {soon - timedelta(days=10):%-m/%-d}",
        "--round", "technical")
    out = run(capsys, *c, "rounds", "field-engineer").out
    assert "no day yet" not in out and f"{soon:%a %b} {soon.day} 3 PM" in out and "90 min" in out


def test_a_next_step_that_cannot_be_read_matches_the_dated_round_instead_of_adding_a_phantom(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing")
    soon = date.today() + timedelta(days=4)
    run(capsys, *c, "rounds", "field-engineer", "--add", "technical", "--date", f"{soon:%Y-%m-%d}", "--time", "3pm")
    run(capsys, *c, "mark", "field-engineer", "--next", "Coding interview, the link comes by email", "--round",
        "technical")
    out = run(capsys, *c, "rounds", "field-engineer").out
    assert "no day yet" not in out and out.count("Tech interview") == 1 and "3 PM" in out
    # a round of another kind, or one with no day, is not it
    run(capsys, *c, "mark", "field-engineer", "--next", "Panel to schedule", "--round", "panel")
    out = run(capsys, *c, "rounds", "field-engineer").out
    assert out.count("no day yet") == 1 and "Panel / onsite loop" in out


def test_a_dated_round_of_another_state_does_not_hide_the_undated_one():
    held = stored(id=2, kind="technical", state="scheduled", day="2026-11-20", time="10:00")  # its time passed
    tl = timeline.build(rec("Coding interview, the link comes by email", "technical"), [held], None, TODAY, NOW)
    assert [(r["state"], r["day"]) for r in tl["items"]] == [("held", "2026-11-20"), ("next", None)]
    done = stored(id=3, kind="technical", state="done", day="2026-12-02")
    tl = timeline.build(rec("Coding interview, the link comes by email", "technical"), [done], None, TODAY, NOW)
    assert len(tl["items"]) == 2


def test_the_interviews_tab_and_the_details_show_the_rounds_day_and_time(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing", "--next",
        "Coding interview, the link comes by email", "--round", "technical", "--follow-up", "+1")
    soon = date.today() + timedelta(days=4)
    run(capsys, *c, "rounds", "field-engineer", "--add", "technical", "--date", f"{soon:%Y-%m-%d}", "--time", "3pm")
    app = App(watchlist)
    [row] = [i for i in app.get_interviews({})["interviews"] if i["company"] == "Initech"]
    assert row["scheduled"] and row["day"] == f"{soon:%Y-%m-%d}" and row["start"].endswith("T15:00:00")
    assert row["end"].endswith("T16:00:00")
    key = row["key"]
    assert app.get_job({"key": [key]})["meeting"]["day"] == f"{soon:%Y-%m-%d}"
    assert app.get_job({"key": [key]})["meeting"]["start"].endswith("T15:00:00")
    # a round with a day and no time: that day, and the page says the time isn't set
    app.post_rounds({"key": key, "action": "edit", "id": app.get_job({"key": [key]})["rounds"]["items"][0]["id"],
                     "fields": {"time": ""}})
    [row] = [i for i in app.get_interviews({})["interviews"] if i["company"] == "Initech"]
    assert not row["scheduled"] and row["day"] == f"{soon:%Y-%m-%d}" and row["start"] is None
    meeting = app.get_job({"key": [key]})["meeting"]
    assert meeting["day"] == f"{soon:%Y-%m-%d}" and meeting["start"] is None


def test_the_command_lists_adds_finishes_and_deletes(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing")
    out = run(capsys, *c, "rounds", "field-engineer").out
    assert "No rounds yet" in out
    out = run(capsys, *c, "rounds", "field-engineer", "--add", "recruiter_screen", "--date", "2026-11-10", "--done",
              "--with", "Pat Kim", "--length", "30m", "--outcome", "Went well").out
    assert "added round #1" in out and "done" in out and "with Pat Kim" in out and "30 min" in out
    assert "Later rounds: not scheduled yet" in out
    out = run(capsys, *c, "rounds", "field-engineer", "--add", "panel", "--date", "+4", "--time", "2pm").out
    assert "scheduled" in out and "2 PM" in out
    out = run(capsys, *c, "rounds", "field-engineer", "--done", "2", "--outcome", "Passed").out
    assert "round #2: done" in out and "Passed" in out
    out = run(capsys, *c, "rounds", "field-engineer", "--edit", "1", "--kind", "technical", "--mode", "Zoom").out
    assert "Tech interview" in out and "Zoom" in out
    assert "deleted round #1" in run(capsys, *c, "rounds", "field-engineer", "--delete", "1").out
    with pytest.raises(SystemExit, match="--done ID"):
        cli.main([*c, "rounds", "field-engineer", "--done"])


def test_the_command_flags_the_final_round(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing")
    run(capsys, *c, "rounds", "field-engineer", "--add", "technical", "--date", "2026-11-10", "--done")
    out = run(capsys, *c, "rounds", "field-engineer", "--add", "panel", "--date", "+4", "--time", "2pm", "--final").out
    assert "added round #2 (final)" in out
    out = run(capsys, *c, "rounds", "field-engineer").out
    assert "(final)" in out and "no later rounds" in out and "not scheduled yet" not in out
    out = run(capsys, *c, "rounds", "field-engineer", "--edit", "2", "--no-final").out
    assert "round #2: changed, no longer the final round" in out and "(final)" not in out.split("\n", 1)[1]
    assert "Later rounds: not scheduled yet" in out
    out = run(capsys, *c, "rounds", "field-engineer", "--edit", "1", "--final").out
    assert "round #1: changed, now the final round" in out
    for bad in (["--final"], ["--add", "hr", "--final", "--no-final"]):
        with pytest.raises(SystemExit, match="final"):
            cli.main([*c, "rounds", "field-engineer", *bad])


def test_mark_flags_the_round_its_next_step_makes(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing")
    out = run(capsys, *c, "mark", "field-engineer", "--next", f"Panel with Dana Lee {at(4)}", "--round", "panel",
              "--final").out
    assert "round #1 is now the final round" in out
    assert "(final)" in run(capsys, *c, "rounds", "field-engineer").out
    assert "no longer the final round" in run(capsys, *c, "mark", "field-engineer", "--no-final").out
    run(capsys, *c, "add", "Globex", "Analyst", "--status", "interviewing")
    with pytest.raises(SystemExit, match="no scheduled round"):
        cli.main([*c, "mark", "analyst", "--final"])


def test_the_command_records_a_round_when_the_next_step_is_set(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing", "--next",
        f"Panel with Dana Lee {at(4)}", "--round", "panel")
    out = run(capsys, *c, "rounds", "field-engineer").out
    assert "Panel / onsite loop" in out and "with Dana Lee" in out and "next" in out


def test_the_backfill_command_is_a_dry_run_until_apply_with_only(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing",
        "--note", "2026-11-12: Recruiter screen with Dana Lee done, went well.")
    out = run(capsys, *c, "rounds", "--backfill").out
    assert "inferred from your notes" in out and "1 round(s) in 1 of 1 application(s) proposed" in out
    assert Store(watchlist.parent / "state.db").rounds_for() == {}
    with pytest.raises(SystemExit, match="--apply --only"):
        cli.main([*c, "rounds", "--backfill", "--apply"])
    out = run(capsys, *c, "rounds", "--backfill", "--apply", "--dry-run", "--only", "field-engineer").out
    assert "proposed" in out and Store(watchlist.parent / "state.db").rounds_for() == {}
    out = run(capsys, *c, "rounds", "--backfill", "--apply", "--only", "field-engineer").out
    assert "written" in out
    assert [r["source"] for r in Store(watchlist.parent / "state.db").rounds_for()["manual:initech:field-engineer"]
            ] == ["inferred"]
    with pytest.raises(SystemExit, match="not keys"):
        cli.main([*c, "rounds", "--backfill", "field-engineer"])


# -- the page's data

def test_the_details_rounds_and_the_lists_chip(watchlist, server):
    app = App(watchlist)
    key = app.post_add({"company": "Initech", "title": "Field Engineer", "status": "interviewing",
                        "next_step": f"Panel with Dana Lee {at(4)}", "round": "panel",
                        "note": "2026-11-12: Recruiter screen with Pat Kim done, went well."})["key"]
    r = app.get_job({"key": [key]})["rounds"]
    assert r["next"] == 1 and [i["state"] for i in r["items"]] == ["next"]
    assert r["items"][0]["id"] and r["items"][0]["who"] == "Dana Lee"  # the step's meeting has a row to edit
    assert [k["id"] for k in r["kinds"]][:3] == ["recruiter_screen", "coding_assessment", "hiring_manager"]
    assert r["kinds"][-1]["id"] == ""
    assert all(k["help"] for k in r["kinds"])
    assert [p["kind"] for p in r["proposed"]] == ["recruiter_screen"]
    [row] = [a for a in app.get_applications({})["applications"] if a["key"] == key]
    assert row["rounds"]["chip"].startswith("Round 1 of ? · next: Panel / onsite loop") and row["rounds"]["dots"] == [
        "next"]


def test_the_page_adds_and_changes_rounds_and_offers_the_backfill(watchlist, server):
    app = App(watchlist)
    key = app.post_add({"company": "Initech", "title": "Field Engineer", "status": "applied",
                        "note": "2026-11-12: Recruiter screen with Pat Kim done."})["key"]
    assert app.get_job({"key": [key]})["rounds"]["items"] == []  # a new application starts with none
    assert [a["key"] for a in app.get_rounds_found({})["applications"]] == [key]
    got = app.post_rounds({"key": key, "action": "add", "fields": {"kind": "other", "day": "2026-11-12",
                                                                     "who": "Pat Kim"}})
    [item] = got["items"]
    assert (item["label"], item["state"], item["who"]) == ("Interview", "done", "Pat Kim")
    assert got["proposed"] == []  # it is there now
    got = app.post_rounds({"key": key, "action": "edit", "id": item["id"], "fields": {"kind": "technical"}})
    assert got["items"][0]["label"] == "Tech interview"
    with pytest.raises(ApiError, match="needs the round's id"):
        app.post_rounds({"key": key, "action": "delete"})
    with pytest.raises(ApiError, match="no round"):
        app.post_rounds({"key": key, "action": "delete", "id": 99})
    assert app.post_rounds({"key": key, "action": "delete", "id": item["id"]})["items"] == []
    assert app.post_rounds_found({"keys": [key]}) == {"added": 1}
    assert app.get_job({"key": [key]})["rounds"]["items"][0]["inferred"] is True
    with pytest.raises(ApiError, match="send the keys"):
        app.post_rounds_found({})


def test_the_page_puts_an_offer_away(watchlist, server):
    app = App(watchlist)
    key = app.post_add({"company": "Initech", "title": "Field Engineer", "status": "applied",
                        "note": "2026-11-12: Recruiter screen with Pat Kim done."})["key"]
    offered = app.get_applications({})["rounds_found"]["proposals"]
    assert offered == [{"key": key, "day": "2026-11-12", "kind": "recruiter_screen"}]
    assert app.post_rounds_dismiss({"proposals": offered}) == {"dismissed": 1}
    assert app.get_applications({})["rounds_found"]["rounds"] == 0
    assert app.get_rounds_found({}) == {"applications": []}
    assert app.get_job({"key": [key]})["rounds"]["proposed"] == []
    assert app.post_rounds_found({"keys": [key]}) == {"added": 0}  # what was put away is never written by a click
    with pytest.raises(ApiError, match="proposals"):
        app.post_rounds_dismiss({})


def test_the_company_view_carries_each_jobs_summary(watchlist, server):
    app = App(watchlist)
    app.post_add({"company": "Initech", "title": "Field Engineer", "status": "interviewing",
                  "next_step": f"Panel {at(4)}", "round": "panel"})
    app.post_add({"company": "Initech", "title": "Analyst", "status": "applied"})
    jobs = {j["title"]: j for j in app.get_company({"q": ["Initech"]})["jobs"]}
    assert jobs["Field Engineer"]["rounds"]["chip"].startswith("Round 1 of ?")
    assert jobs["Analyst"]["rounds"] is None


# -- the MCP tools

def test_the_tools_describe_themselves():
    assert {"get_rounds", "set_round"} <= TOOLS.keys() and "set_round" in TOOLS["get_rounds"].description
    assert "get_rounds" in TOOLS["list_applications"].description and "rounds" in TOOLS["mark_job"].description


def test_get_and_set_round(watchlist, monkeypatch):
    monkeypatch.setattr(mcp, "_changed_since_start", lambda: None)
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    mcp.add_application("Initech", "Field Engineer", status="interviewing")
    assert mcp.get_rounds("initech")["items"] == []
    mcp.mark_job("initech", next_step=f"Intro call {at(3)}", round="recruiter_screen")
    got = mcp.get_rounds("initech")
    assert [i["state"] for i in got["items"]] == ["next"] and got["chip"].startswith("Round 1 of ?")
    done = mcp.set_round("initech", "add", kind="technical", day="2026-11-01", who="Sam Ortiz", outcome="Went well")
    assert [i["state"] for i in done["items"]] == ["done", "next"]
    assert done["items"][0]["who"] == "Sam Ortiz" and done["chip"].startswith("Round 2 of ?")
    [listed] = [a for a in mcp.list_applications() if a["key"].endswith("field-engineer")]
    assert listed["rounds"]["dots"] == ["done", "next"]
    with pytest.raises(mcp.ToolError, match="needs the round's id"):
        mcp.set_round("initech", "delete")
    with pytest.raises(mcp.ToolError, match="round must be"):
        mcp.set_round("initech", "add", kind="chat")  # type: ignore[arg-type]
    assert "kind" in TOOLS["set_round"].input_schema["properties"] and rounds.ROUNDS


def test_the_mcp_tool_sets_and_clears_the_final_flag(watchlist, monkeypatch):
    monkeypatch.setattr(mcp, "_changed_since_start", lambda: None)
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    mcp.add_application("Initech", "Field Engineer", status="interviewing")
    mcp.set_round("initech", "add", kind="technical", day="2026-11-01", outcome="Went well")
    made = mcp.set_round("initech", "add", kind="panel", day=at(4)[:10], final=True)
    assert made["chip"].startswith("Round 2 of 2 · final · next: ") and made["total"] == 2
    assert [i["final"] for i in made["items"]] == [False, True]
    [listed] = [a for a in mcp.list_applications() if a["key"].endswith("field-engineer")]
    assert listed["rounds"]["total"] == 2 and listed["rounds"]["final_dot"] == 1 and listed["rounds"]["next"]["final"]
    rid = made["items"][1]["id"]
    kept = mcp.set_round("initech", "edit", round_id=rid, who="Sam Ortiz")  # leaving it out keeps it
    assert kept["items"][1]["final"] is True
    cleared = mcp.set_round("initech", "edit", round_id=rid, final=False)
    assert cleared["chip"].startswith("Round 2 of ? · next: ") and cleared["total"] is None
    assert "final" in TOOLS["set_round"].input_schema["properties"]


def test_every_kind_has_its_help():
    assert set(timeline.KIND_HELP) == {*rounds.ROUNDS, ""}
