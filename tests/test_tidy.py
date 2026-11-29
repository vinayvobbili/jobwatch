"""An application that is over (rejected or withdrawn) keeps no live next step, follow-up day, meeting length or
unfinished round, whichever way it was marked; its history stays. Closed by company is not over (its interview can still
stand), so it keeps them. `jobwatch tidy` cleans the over ones that ended before this was so."""

import json
from datetime import date, timedelta

import pytest

from jobwatch import cli, config, inbox, timeline
from jobwatch.store import OVER, Store
from jobwatch.web import App

from .test_cli import run

TODAY = date.today()
TOMORROW = (TODAY + timedelta(days=1)).isoformat()
LAST_WEEK = (TODAY - timedelta(days=7)).isoformat()
NOTE = f"{LAST_WEEK}: recruiter screen with Pat Kim done, went well."


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    yield s
    s.close()


def live(store, company="Initech", title="Field Engineer"):
    """An interviewing application with everything live: a next step naming a call tomorrow, a follow-up day, the
    round kind and length, one done round, and one scheduled for tomorrow."""
    job = store.add(company, title, status="interviewing", applied=LAST_WEEK, note=NOTE,
                    next_step=f"Panel interview {TOMORROW}T14:00 with Dana Lee", follow_up=TOMORROW)
    store.track(job.key, round="panel", length="45m")
    store.add_round(job.key, kind="recruiter_screen", state="done", day=LAST_WEEK, who="Pat Kim", outcome="went well")
    return job.key


def rec_of(store, key):
    return store.find(key)[1]


def live_items(rec):
    return {k: rec[k] for k in ("next_step", "follow_up", "round", "length") if rec[k]}


def test_the_fixture_is_live(store):
    key = live(store)
    rec = rec_of(store, key)
    assert set(live_items(rec)) == {"next_step", "follow_up", "round", "length"}
    assert [r["state"] for r in store.rounds_for([key])[key]] == ["done", "scheduled"]


@pytest.mark.parametrize("status", OVER)
def test_ending_an_application_clears_what_belongs_to_a_live_one(store, status):
    key = live(store)
    store.set_status([key], status)
    rec = rec_of(store, key)
    assert live_items(rec) == {}
    assert [(r["state"], r["kind"]) for r in store.rounds_for([key])[key]] == [("done", "recruiter_screen")]
    assert rec["status"] == status and rec["status_at"] and rec["applied_at"] == LAST_WEEK


def test_the_note_the_done_rounds_and_the_status_history_stay(store):
    key = live(store)
    store.set_status([key], "rejected", note=f"{NOTE} {TODAY.isoformat()}: rejection email.")
    rec = rec_of(store, key)
    assert NOTE in rec["note"] and "rejection email" in rec["note"]
    [done] = store.rounds_for([key])[key]
    assert (done["who"], done["outcome"]) == ("Pat Kim", "went well")
    assert [h["status"] for h in store.status_history([key])[key]] == ["interviewing", "rejected"]


def test_a_round_dated_in_the_past_is_history_and_stays_as_it_was(store):
    """It may or may not have been held (the history shows it as "not marked done"), so it is neither dropped nor made
    done; only the rounds still ahead go."""
    key = live(store)
    store.add_round(key, kind="technical", state="scheduled", day=(TODAY - timedelta(days=2)).isoformat())
    store.set_status([key], "rejected")
    assert [(r["kind"], r["state"]) for r in store.rounds_for([key])[key]] == [
        ("recruiter_screen", "done"), ("technical", "scheduled")]
    assert store.live_items(key) == {}


def test_moving_back_out_of_rejected_brings_nothing_back_and_loses_no_history(store):
    key = live(store)
    store.set_status([key], "rejected")
    store.set_status([key], "interviewing")
    rec = rec_of(store, key)
    assert live_items(rec) == {} and NOTE in rec["note"]
    assert [r["state"] for r in store.rounds_for([key])[key]] == ["done"]
    assert [h["status"] for h in store.status_history([key])[key]] == ["interviewing", "rejected", "interviewing"]


def test_marking_the_same_end_twice_changes_nothing_more(store):
    key = live(store)
    store.set_status([key], "rejected")
    first = (dict(rec_of(store, key)), store.rounds_for([key]))
    store.set_status([key], "withdrawn")
    after = rec_of(store, key)
    assert live_items(after) == {} and store.rounds_for([key]) == first[1] and after["note"] == first[0]["note"]


def test_a_sibling_at_the_same_company_keeps_everything(store):
    a, b = live(store, title="Field Engineer"), live(store, title="Platform Engineer")
    before = (live_items(rec_of(store, b)), store.rounds_for([b])[b])
    store.set_status([a], "rejected")
    assert live_items(rec_of(store, a)) == {}
    assert (live_items(rec_of(store, b)), store.rounds_for([b])[b]) == before


@pytest.mark.parametrize("status", ["offer", "screening", "closed"])
def test_only_rejecting_or_withdrawing_clears_other_moves_keep_the_live_items(store, status):
    key = live(store)
    store.set_status([key], status)
    assert set(live_items(rec_of(store, key))) == {"next_step", "follow_up", "round", "length"}
    assert [r["state"] for r in store.rounds_for([key])[key]] == ["done", "scheduled"]


# -- every way of marking

def test_the_cli_mark_clears_it(watchlist, capsys):
    s = Store(config.load(watchlist).state)
    key = live(s)
    s.close()
    run(capsys, "-c", str(watchlist), "mark", "rejected", key)
    s = Store(config.load(watchlist).state)
    try:
        assert live_items(rec_of(s, key)) == {} and [r["state"] for r in s.rounds_for([key])[key]] == ["done"]
    finally:
        s.close()


def test_the_mcp_mark_job_clears_it(watchlist, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setattr(mcp, "_changed_since_start", lambda: None)
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    s = Store(config.load(watchlist).state)
    key = live(s)
    s.close()
    mcp.mark_job(key, "withdrawn")
    s = Store(config.load(watchlist).state)
    try:
        assert live_items(rec_of(s, key)) == {} and [r["state"] for r in s.rounds_for([key])[key]] == ["done"]
    finally:
        s.close()


def test_the_page_status_select_and_mark_clear_it(watchlist):
    s = Store(config.load(watchlist).state)
    a, b = live(s, title="Field Engineer"), live(s, title="Platform Engineer")
    s.close()
    app = App(watchlist)
    app.post_track({"key": a, "status": "rejected"})  # the select on a card
    app.post_mark({"keys": [b], "status": "withdrawn"})
    s = Store(config.load(watchlist).state)
    try:
        for key in (a, b):
            assert live_items(rec_of(s, key)) == {} and [r["state"] for r in s.rounds_for([key])[key]] == ["done"]
    finally:
        s.close()


def test_mark_company_with_include_active_clears_it(watchlist, capsys):
    s = Store(config.load(watchlist).state)
    key = live(s)
    s.close()
    run(capsys, "-c", str(watchlist), "mark", "rejected", "--company", "initech", "--include-active")
    s = Store(config.load(watchlist).state)
    try:
        assert rec_of(s, key)["status"] == "rejected" and live_items(rec_of(s, key)) == {}
    finally:
        s.close()


def test_the_mcp_mark_company_jobs_clears_it(watchlist, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setattr(mcp, "_changed_since_start", lambda: None)
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    s = Store(config.load(watchlist).state)
    key = live(s)
    s.close()
    mcp.mark_company_jobs("Initech", "withdrawn", include_active=True)
    s = Store(config.load(watchlist).state)
    try:
        assert live_items(rec_of(s, key)) == {}
    finally:
        s.close()


def test_a_status_email_that_proposes_a_rejection_clears_it(store):
    key = live(store)
    mail = inbox.Email("rejection", "Rejection", "rejected", "not moving forward", TODAY.isoformat(),
                       "Pat Example <pat@initech.example>", "Your application", [], "", set())
    p = inbox.Proposal(key, "Field Engineer", "Initech", "interviewing", "rejected", "rejection",
                       f"{TODAY.isoformat()}: rejection email.", "", mail, "high", "test")
    inbox.apply(store, p)
    assert live_items(rec_of(store, key)) == {} and [r["state"] for r in store.rounds_for([key])[key]] == ["done"]


# -- what the card shows

def test_the_rounds_chip_of_an_ended_application_says_what_was_done_and_nothing_to_come(store):
    key = live(store)
    store.set_status([key], "rejected")
    tl = timeline.build(rec_of(store, key), store.rounds_for([key])[key])
    assert tl["chip"] == "1 round done" and "scheduled" not in tl["chip"]
    store.set_status([key], "interviewing")
    tl = timeline.build(rec_of(store, key), store.rounds_for([key])[key])
    assert tl["chip"] == "1 round done · none scheduled"


def test_the_applications_list_marks_an_ended_one_with_no_later_dot(watchlist):
    s = Store(config.load(watchlist).state)
    key = live(s)
    s.set_status([key], "rejected")
    s.close()
    [row] = [a for a in App(watchlist).get_applications({})["applications"] if a["key"] == key]
    assert row["rounds"]["chip"] == "1 round done" and row["rounds"]["over"] is True
    assert row["next_step"] is None and row["follow_up"] is None


# -- jobwatch tidy: the same cleanup for applications that ended before it was done on marking

def end_the_old_way(store, key, status="rejected"):
    """What an older jobwatch left: the status changed and nothing else touched."""
    with store.db:
        store.db.execute("UPDATE jobs SET status=?, status_at=? WHERE key=?", (status, "2026-11-25T10:00:00", key))


@pytest.fixture
def old_state(watchlist):
    s = Store(config.load(watchlist).state)
    dead = live(s, title="Field Engineer")
    gone = live(s, title="Support Engineer")
    open_ = live(s, title="Platform Engineer")
    shut = live(s, title="Data Engineer")
    end_the_old_way(s, dead)
    end_the_old_way(s, gone, "withdrawn")
    end_the_old_way(s, shut, "closed")  # the posting was taken down: the application can still be going
    s.close()
    return watchlist, dead, gone, open_, shut


def snapshot(watchlist):
    s = Store(config.load(watchlist).state)
    try:
        return {j.key: (dict(r), s.rounds_for([j.key]).get(j.key, [])) for j, r in s.jobs(None, include_closed=True)}
    finally:
        s.close()


def test_tidy_dry_run_says_what_it_would_change_and_changes_nothing(old_state, capsys):
    watchlist, dead, gone, open_, shut = old_state
    before = snapshot(watchlist)
    out = run(capsys, "-c", str(watchlist), "tidy", "--dry-run").out
    assert snapshot(watchlist) == before
    assert dead in out and gone in out and open_ not in out and shut not in out
    assert "next step" in out and "follow-up" in out and "1 unfinished round" in out
    assert "Would tidy 2 ended applications" in out and "Nothing changed" in out


def test_tidy_cleans_the_rejected_and_withdrawn_and_only_those(old_state, capsys):
    watchlist, dead, gone, open_, shut = old_state
    before = snapshot(watchlist)
    out = run(capsys, "-c", str(watchlist), "tidy").out
    after = snapshot(watchlist)
    for key in (dead, gone):
        rec, rounds = after[key]
        assert live_items(rec) == {} and [r["state"] for r in rounds] == ["done"]
        assert rec["note"] == before[key][0]["note"] and rec["status"] == before[key][0]["status"]
    for key in (open_, shut):  # a sibling at the same company, and a closed-by-company one: all kept
        assert after[key] == before[key]
        assert live_items(after[key][0]) and [r["state"] for r in after[key][1]] == ["done", "scheduled"]
    assert "Tidied 2" in out


def test_tidy_twice_has_nothing_more_to_do(old_state, capsys):
    watchlist, *_ = old_state
    run(capsys, "-c", str(watchlist), "tidy")
    once = snapshot(watchlist)
    out = run(capsys, "-c", str(watchlist), "tidy").out
    assert snapshot(watchlist) == once and "Nothing to tidy" in out


def test_tidy_dry_run_works_on_a_read_only_open(old_state, capsys, monkeypatch):
    """The real state is only looked at: the dry run opens it read-only."""
    watchlist, *_ = old_state
    opened = []
    real = Store.__init__

    def spy(self, *a, **kw):
        opened.append(kw.get("read_only"))
        real(self, *a, **kw)
    monkeypatch.setattr(Store, "__init__", spy)
    run(capsys, "-c", str(watchlist), "tidy", "--dry-run")
    assert opened == [True]


def test_tidy_can_print_json(old_state, capsys):
    watchlist, dead, gone, *_ = old_state
    out = run(capsys, "-c", str(watchlist), "tidy", "--dry-run", "--format", "json").out
    found = json.loads(out)
    assert sorted(j["key"] for j in found["jobs"]) == sorted([dead, gone]) and found["dry_run"] is True
    assert cli.build_parser().parse_args(["tidy"]).func is cli.cmd_tidy
