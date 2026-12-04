"""One meeting is counted once: rounds read from one application's notes are weighed against the other applications at
the same company, and `jobwatch rounds --recheck` lists the ones already counted twice."""

from datetime import date

import pytest

from jobwatch import reached, timeline
from jobwatch.store import Store
from jobwatch.web import App

from .test_cli import run

TODAY = date(2026, 11, 27)
RECAP = "2026-11-20: Intro call with Dana 11/02, HM round 11/09."


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "state.db")


def add(store, title, company="Initech", status="interviewing", **kw):
    return store.add(company, title, status=status, **{"applied": "2026-10-01", **kw}).key


def offered(store, key):
    [(_, _, props)] = timeline.proposals(store, [key], TODAY)
    return [(p["day"], p["kind"], p.get("unsure", "")) for p in props]


def done(store, key, kind, day, who=""):
    return store.add_round(key, kind=kind, state="done", day=day, who=who)


@pytest.mark.parametrize("a, b, how", [
    (("recruiter_screen", "Dana"), ("recruiter_screen", "Dana Lee"), "same"),  # a first name counts
    (("", "Sam Ortiz, Dana Lee"), ("recruiter_screen", "dana"), "same"),
    (("informal", "Dana"), ("recruiter_screen", "Dana Lee"), "maybe"),  # one person, two kinds
    (("recruiter_screen", ""), ("recruiter_screen", "Dana Lee"), "maybe"),  # one names nobody
    (("recruiter_screen", ""), ("", ""), "maybe"),
    (("recruiter_screen", "Pat Kim"), ("recruiter_screen", "Dana Lee"), ""),  # two people, two calls
    (("recruiter_screen", "Dana Kim"), ("recruiter_screen", "Dana Lee"), ""),
    (("panel", ""), ("recruiter_screen", "Dana Lee"), ""),
])
def test_when_two_rounds_are_one_meeting(a, b, how):
    one, two = ({"day": "2026-11-02", "kind": kind, "who": who} for kind, who in (a, b))
    assert timeline.match(one, two) == timeline.match(two, one) == how
    assert timeline.match(one, {**two, "day": "2026-11-03"}) == ""


@pytest.mark.parametrize("company", ["Initech", "Initech, Inc."])
def test_a_call_recorded_on_another_application_at_the_company_is_not_proposed(store, company):
    first = add(store, "Staff Engineer", status="rejected")
    done(store, first, "recruiter_screen", "2026-11-02", "Dana Lee")
    later = add(store, "Senior Engineer", company)
    done(store, later, "hiring_manager", "2026-11-09")
    store.add_note(later, RECAP)
    assert offered(store, later) == []
    assert timeline.payload(store, *store.find(later))["from_notes"] is True
    assert timeline.apply(store, timeline.proposals(store, [later], TODAY), unsure=True) == 0


def test_another_companys_call_that_day_changes_nothing(store):
    done(store, add(store, "Staff Engineer", "Globex"), "recruiter_screen", "2026-11-02", "Dana Lee")
    key = add(store, "Senior Engineer")
    store.add_note(key, "2026-11-02: Recruiter screen with Dana done.")
    assert offered(store, key) == [("2026-11-02", "recruiter_screen", "")]


def test_a_call_that_may_be_recorded_elsewhere_says_where_and_is_not_written_unasked(store):
    first = add(store, "Staff Engineer", status="rejected")
    done(store, first, "recruiter_screen", "2026-11-02")  # names nobody
    later = add(store, "Senior Engineer")
    store.add_note(later, "2026-11-02: Recruiter screen with Dana done.")
    [(_, _, why)] = offered(store, later)
    assert why == ("May already be recorded: Recruiter screen that day on your other Initech application, "
                   "Staff Engineer (rejected)")
    assert timeline.apply(store, timeline.proposals(store, [later], TODAY)) == 0
    assert timeline.apply(store, timeline.proposals(store, [later], TODAY), unsure=True) == 1
    assert "unsure" not in store.rounds_for([later])[later][0]


def test_one_call_in_two_applications_notes_is_sure_on_the_one_that_wrote_it_first(store):
    later = add(store, "Senior Engineer")  # listed in either order: the line written that day keeps it
    store.add_note(later, "2026-11-20: Intro call with Dana 11/02, HM round 11/09.")
    first = add(store, "Staff Engineer")
    store.add_note(first, "2026-11-02: Recruiter screen with Dana Lee done.")
    assert offered(store, first) == [("2026-11-02", "recruiter_screen", "")]
    screen, manager = offered(store, later)
    assert screen[2] == ("May be the same as the round your notes give on your other Initech application, "
                         "Staff Engineer (interviewing): add it once")
    assert manager == ("2026-11-09", "hiring_manager", "")
    assert timeline.apply(store, timeline.proposals(store, today=TODAY)) == 2  # the one call once
    assert offered(store, later) == []  # recorded now, with the same person


def test_a_kind_the_application_already_had_starts_unsure(store):
    key = add(store, "Senior Engineer")
    done(store, key, "recruiter_screen", "2026-11-04", "Pat Kim")
    store.add_note(key, "2026-11-02: Recruiter screen with Dana done.")
    store.add_note(key, "2026-11-12: Technical interview done.")
    screen, technical = offered(store, key)
    assert screen[2] == ("This application already has a done round of this kind: Recruiter screen, Wed Nov 4 "
                         "with Pat Kim")
    assert technical[2] == ""
    done(store, key, "technical", "2026-11-05")  # more than one of these is usual
    assert offered(store, key)[1][2] == ""


def test_a_call_from_before_you_applied_is_unsure_only_beside_another_application(store):
    key = add(store, "Senior Engineer", applied="2026-11-05")
    store.add_note(key, "2026-11-10: Intro call with Dana 11/02, HM round 11/10.")
    store.add_note(key, "2026-11-02: Recruiter screen with Dana done.")
    assert offered(store, key)[0][2] == ""  # a recruiter's call before applying is ordinary
    add(store, "Staff Engineer", status="rejected")
    assert offered(store, key)[0][2] == ("Dated before you applied for this role (Thu Nov 5), and you have another "
                                         "application at Initech")


def test_reached_does_not_count_the_call_on_both(store):
    first = add(store, "Staff Engineer", status="rejected")
    done(store, first, "recruiter_screen", "2026-11-02", "Dana Lee")
    later = add(store, "Senior Engineer", status="rejected")
    store.add_note(later, "2026-11-02: Recruiter screen with Dana done.")
    rows = [(j, r) for j, r in store.applications() if j.key == later]
    found = reached.find(store, rows, TODAY)
    assert later not in found or not any("notes say held" in e for e in found[later]["evidence"])


def test_rounds_already_counted_twice_are_listed_and_nothing_changes(store):
    first = add(store, "Staff Engineer", status="rejected")
    done(store, first, "recruiter_screen", "2026-11-02", "Dana Lee")
    later = add(store, "Senior Engineer")
    assert timeline.recorded_twice(store) == [] and timeline.twice_text([]) == ""
    store.add_round(later, source="inferred", kind="recruiter_screen", state="done", day="2026-11-02", who="Dana")
    [(how, a, b)] = timeline.recorded_twice(store, [later])
    assert how == "same" and {a[0].key, b[0].key} == {first, later}
    text = timeline.twice_text([(how, a, b)])
    assert "Initech, Mon Nov 2: the same meeting" in text and "1 pair. Nothing is changed" in text
    assert len(store.rounds_for([first, later])) == 2


def test_the_command_and_the_page_leave_the_unsure_one_out_unless_asked(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Staff Engineer", "--status", "interviewing")
    run(capsys, *c, "rounds", "staff-engineer", "--add", "recruiter_screen", "--date", "2026-11-02", "--done")
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing", "--note",
        "2026-11-02: Recruiter screen with Dana done.")
    out = run(capsys, *c, "rounds", "--backfill").out
    assert "not written without --unsure: May already be recorded" in out
    out = run(capsys, *c, "rounds", "--backfill", "--apply", "--only", "field-engineer").out
    assert "0 round(s) in 0 of 1 application(s) written" in out
    app, key = App(watchlist), "manual:initech:field-engineer"
    [found] = app.get_rounds_found({"key": [key]})["rounds"]
    assert found["unsure"]
    assert app.post_rounds_found({"key": key, "rounds": [found]}) == {"added": 1}  # ticked by the person
    assert "Counted twice?" in run(capsys, *c, "rounds", "--recheck").out
