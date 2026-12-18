"""Applications that reached an interview stage and then ended (reached.py), the status history that backs it
(store.status_history), and `jobwatch applications --status ... --reached interview`. Invented companies only."""

import sqlite3
from datetime import date, timedelta

import pytest

from jobwatch import cli, config, reached, rounds
from jobwatch.store import Store


def ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def md(days: int) -> str:
    """A day `days` ago as reached.day_text words it: with its year once that was last year (early January)."""
    d = date.today() - timedelta(days=days)
    return f"{d.month}/{d.day}" + (f"/{d:%y}" if d.year != date.today().year else "")


@pytest.fixture
def store(watchlist):
    s = Store(config.load(watchlist).state)
    yield s
    s.close()


@pytest.fixture
def seeded(store):
    """Invented applications: two that interviewed and were rejected or withdrew, one that never got past the form,
    one whose rounds are only in the notes, and one with a round scheduled that was never marked done."""
    a = store.add("Initech", "Staff Engineer", status="applied")
    store.set_status([a.key], "screening")
    store.set_status([a.key], "interviewing")
    for days, kind in ((12, "recruiter_screen"), (8, "hiring_manager"), (5, "technical")):
        store.add_round(a.key, kind=kind, state="done", day=ago(days))
    store.set_status([a.key], "rejected")
    b = store.add("Globex", "Data Analyst", status="applied")
    store.set_status([b.key], "rejected")
    c = store.add("Umbrella", "Platform Engineer", status="applied")
    store.set_status([c.key], "screening")
    store.set_status([c.key], "withdrawn")
    d = store.add("Globex", "Support Lead", status="applied", note=f"{ago(9)}: Recruiter call went well.")
    store.set_status([d.key], "rejected")
    e = store.add("Umbrella", "Sales Engineer", status="applied")
    store.add_round(e.key, kind="panel", state="scheduled", day=ago(4))
    store.set_status([e.key], "rejected")
    return {"initech": a.key, "globex_form": b.key, "umbrella": c.key, "globex_notes": d.key, "umbrella_sched": e.key}


def ended(store):
    return [(j, r) for j, r in store.applications() if r["status"] in ("rejected", "withdrawn")]


def test_set_status_keeps_each_change_and_skips_a_repeat(store):
    job = store.add("Initech", "Field Engineer", status="applied")
    for status in ("screening", "screening", "interviewing", "rejected"):
        store.set_status([job.key], status)
    seen = [h["status"] for h in store.status_history()[job.key]]
    assert seen == ["applied", "screening", "interviewing", "rejected"]
    assert store.status_history([job.key]).keys() == {job.key}


def test_rejected_after_rounds_is_listed_with_its_evidence(store, seeded):
    found = reached.find(store, ended(store))
    e = found[seeded["initech"]]
    assert (e["stage"], e["rounds"], e["status"]) == ("technical", 3, "rejected")  # the furthest round held
    assert e["evidence"] == [f"screening {md(0)}", f"interviewing {md(0)}",
                             f"rounds done: recruiter screen {md(12)}, hiring manager {md(8)}, tech interview {md(5)}"]
    assert e["last"] == date.today().isoformat() and e["ended"] == date.today().isoformat()


def test_rejected_with_no_interview_is_left_out(store, seeded):
    assert seeded["globex_form"] not in reached.find(store, ended(store))


def test_withdrawn_after_screening_is_listed(store, seeded):
    e = reached.find(store, ended(store))[seeded["umbrella"]]
    # a screening status but no round held: it got somewhere, how far isn't known, so it is not filed under a round
    assert (e["stage"], e["status"], e["rounds"]) == ("unknown", "withdrawn", 0)
    assert e["evidence"] == [f"screening {md(0)}"]


def test_rounds_the_notes_say_were_held_count_and_say_so(store, seeded):
    e = reached.find(store, ended(store))[seeded["globex_notes"]]
    assert e["stage"] == "recruiter_screen" and e["rounds"] == 1
    assert e["evidence"] == [f"notes say held: Recruiter screen {md(9)}"]


def test_a_round_scheduled_and_never_marked_done_is_shown_as_that(store, seeded):
    e = reached.find(store, ended(store))[seeded["umbrella_sched"]]
    assert e["stage"] == "unknown" and e["rounds"] == 0  # it may never have been held: not filed under panel
    assert e["evidence"] == [f"Panel / onsite loop scheduled {md(4)}, not marked done (its time had passed)"]


def test_a_stage_the_history_never_saw_is_not_made_up(store):
    """An application from before history was kept has only the stage it was at then, and no rounds: nothing to show."""
    job = store.add("Initech", "Old One", status="rejected")
    store.db.execute("DELETE FROM status_history")
    store.db.commit()
    assert reached.find(store, ended(store)) == {}
    assert job.key not in store.status_history()


def test_history_starts_from_the_stage_an_older_file_was_at(tmp_path):
    path = tmp_path / "state.db"
    s = Store(path)
    job = s.add("Initech", "Old One", status="interviewing")
    s.db.execute("DELETE FROM status_history")
    s.db.execute("PRAGMA user_version=1")
    s.db.commit()
    s.close()
    s = Store(path)
    try:
        assert [h["status"] for h in s.status_history()[job.key]] == ["interviewing"]
        assert s.db.execute("PRAGMA user_version").fetchone()[0] == 4  # the last step: notes entries
    finally:
        s.close()
    s = Store(path)  # opened again: not seeded twice
    try:
        assert len(s.status_history()[job.key]) == 1
    finally:
        s.close()


def test_a_read_only_open_of_a_file_without_history_still_reads(tmp_path):
    path = tmp_path / "state.db"
    s = Store(path)
    s.add("Initech", "Old One", status="rejected")
    s.db.execute("DROP TABLE status_history")
    s.db.commit()
    s.close()
    ro = Store(path, read_only=True)
    try:
        assert ro.status_history() == {}
        assert reached.find(ro, ended(ro)) == {}
    finally:
        ro.close()
    still = sqlite3.connect(path).execute("SELECT name FROM sqlite_master WHERE name='status_history'").fetchone()
    assert still is None  # the read-only open did not make the table


@pytest.fixture
def run(watchlist, seeded, store, capsys):
    store.close()

    def go(*args):
        cli.main(["-c", str(watchlist), "applications", *args])
        return capsys.readouterr().out.splitlines()
    return go


def test_command_lists_who_interviewed_then_ended_newest_first(run):
    out = run("--status", "rejected", "--status", "withdrawn", "--reached", "interview")
    assert len(out) == 4
    text = "\n".join(out)
    assert "Initech: Staff Engineer" in text and "Umbrella: Platform Engineer" in text
    assert "Globex: Data Analyst" not in text
    initech = next(line for line in out if "Staff Engineer" in line)
    assert "rejected" in initech and "Tech interview" in initech and "3 rounds" in initech
    assert f"tech interview {md(5)}" in initech and f"screening {md(0)}" in initech
    umbrella = next(line for line in out if "Platform Engineer" in line)
    assert "withdrawn" in umbrella and "Unknown stage" in umbrella and "no rounds" in umbrella


def test_command_without_status_looks_at_every_ended_one(run):
    assert len(run("--reached", "interview")) == 4


def test_command_with_only_one_status(run):
    out = run("--status", "withdrawn", "--reached", "interview")
    assert len(out) == 1 and "Umbrella: Platform Engineer" in out[0]


def test_status_alone_lists_those_without_an_interview_too(run):
    out = run("--status", "rejected")
    assert len(out) == 4
    assert "no interview recorded" in next(line for line in out if "Data Analyst" in line)


def test_count_and_width(run):
    assert run("--status", "rejected", "--status", "withdrawn", "--reached", "interview", "--count") == ["4"]
    out = run("--reached", "interview", "--width", "50")
    assert len(out) == 4 and all(len(line) <= 50 for line in out) and out[0].endswith("…")


def test_stage_keeps_the_ones_whose_furthest_round_is_that_kind(run):
    out = run("--status", "rejected", "--stage", "technical")
    assert len(out) == 1 and "Initech: Staff Engineer" in out[0]
    out = run("--stage", "recruiter_screen")  # alone it looks at the ended ones
    assert len(out) == 1 and "Globex: Support Lead" in out[0] and "notes say held" in out[0]
    assert len(run("--stage", "unknown")) == 2  # a screening status alone, and a round never marked done
    out = run("--status", "rejected", "--stage", "none")
    assert len(out) == 1 and "Globex: Data Analyst" in out[0] and "no interview recorded" in out[0]
    assert run("--stage", "panel", "--count") == ["0"]


def test_by_stage_counts_each_furthest_stage(run):
    out = run("--status", "rejected", "--by-stage")
    assert [line.split() for line in out] == [["Recruiter", "screen", "1"], ["Tech", "interview", "1"],
                                              ["Unknown", "stage", "1"], ["No", "interview", "yet", "1"]]


def test_the_stages_are_ordered_by_a_list_with_the_coding_assignment_after_the_recruiter_screen():
    assert reached.RANK.index("recruiter_screen") + 1 == reached.RANK.index("coding_assessment") \
        == reached.RANK.index("hiring_manager") - 1
    assert set(reached.RANK) == {*rounds.ROUNDS, reached.OTHER}
    assert [s["id"] for s in reached.stages()][:5] == ["other", "informal", "recruiter_screen", "coding_assessment",
                                                      "hiring_manager"]
    assert next(s for s in reached.stages() if s["id"] == "coding_assessment")["label"] == "Coding assignment"


def test_the_furthest_stage_is_the_latest_in_the_list(store):
    a = store.add("Initech", "Staff Engineer", status="applied")
    for kind in ("coding_assessment", "recruiter_screen"):
        store.add_round(a.key, kind=kind, state="done", day=ago(5))
    b = store.add("Globex", "Data Analyst", status="applied")
    for kind in ("recruiter_screen", "coding_assessment", "hiring_manager"):
        store.add_round(b.key, kind=kind, state="done", day=ago(5))
    store.set_status([a.key, b.key], "rejected")
    found = reached.find(store, ended(store))
    assert found[a.key]["stage"] == "coding_assessment" and found[b.key]["stage"] == "hiring_manager"


def test_a_coding_assignment_is_listed_by_stage_and_counted(watchlist, store, capsys):
    a = store.add("Initech", "Staff Engineer", status="applied")
    store.add_round(a.key, kind="coding_assessment", state="done", day=ago(5))
    b = store.add("Umbrella", "Platform Engineer", status="applied")
    store.add_round(b.key, kind="recruiter_screen", state="done", day=ago(5))
    store.set_status([a.key, b.key], "rejected")
    store.close()

    def go(*args):
        cli.main(["-c", str(watchlist), "applications", *args])
        return capsys.readouterr().out.splitlines()
    out = go("--stage", "coding_assessment")
    assert len(out) == 1 and "Initech: Staff Engineer" in out[0] and "Coding assignment" in out[0]
    assert [line.split() for line in go("--status", "rejected", "--by-stage")] == [
        ["Recruiter", "screen", "1"], ["Coding", "assignment", "1"]]


def test_nothing_found_says_so(run):
    assert run("--status", "offer", "--reached", "interview") == ["No applications that reached an interview at offer."]
    assert run("--stage", "panel") == ["No applications at stage panel at rejected/withdrawn/closed."]


def test_the_listing_does_not_mix_with_due_or_out(watchlist, seeded, store):
    store.close()
    with pytest.raises(SystemExit, match="one to a line"):
        cli.main(["-c", str(watchlist), "applications", "--reached", "interview", "--due"])
