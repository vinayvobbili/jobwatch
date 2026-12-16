"""A dated round added to an application replaces a next step that only says the person is waiting; a step the person
wrote, or one that can't be told apart, is left (and offered)."""

import json
from datetime import date, timedelta

import pytest

from jobwatch import ics, nextstep, timeline
from jobwatch import mcp_server as mcp
from jobwatch.models import Job
from jobwatch.store import Store

from .test_cli import run

KEY = "lever:initech:eng"
DAY = date.today() + timedelta(days=9)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    s.sync("lever", "initech", [Job(source="lever", company="initech", id="eng", title="Field Engineer", url="")])
    s.set_status([KEY], "interviewing")
    return s


def verdict(monkeypatch, word):
    """The model's fake reply to "is this only a waiting line?"."""
    monkeypatch.setattr(nextstep, "ask", lambda cfg, step: json.dumps({"verdict": word}))


def step_of(store):
    return store.find(KEY)[1]["next_step"]


def add(store, **kw):
    return timeline.change(store, KEY, "add", cfg=object(), **{"kind": "coding_assessment", "day": DAY.isoformat(),
                                                               "time": "15:30", "length": "90m", **kw})


def test_the_line_for_a_round_reads_back_as_the_same_meeting():
    r = {"kind": "coding_assessment", "day": "2026-12-22", "time": "15:30", "length": 90}
    assert nextstep.line(r) == "Coding interview Tue 12/22 3:30-5:00 PM"
    m = ics.meeting(nextstep.line(r), date(2026, 12, 1))
    assert (m.start.date().isoformat(), m.start.strftime("%H:%M")) == ("2026-12-22", "15:30")
    assert nextstep.line({"kind": "", "day": "2026-12-22", "time": "11:30", "length": 60}) \
        == "Interview Tue 12/22 11:30 AM-12:30 PM"
    assert nextstep.line({"kind": "hr", "day": "2026-12-22", "time": "", "length": None}) == "HR round Tue 12/22"


def test_a_step_the_model_calls_waiting_becomes_the_round(store, monkeypatch):
    store.track(KEY, next_step="Wait for a time")
    verdict(monkeypatch, "waiting")
    made = add(store)
    assert step_of(store) == made["next_step"] == nextstep.line(store.get_round(KEY, made["id"]))
    assert len(store.rounds_for([KEY])[KEY]) == 1  # the new step's meeting didn't add a second round


def test_a_step_the_model_calls_other_is_the_persons_and_stays(store, monkeypatch):
    store.track(KEY, next_step="Prep system design with Sam before the call")
    verdict(monkeypatch, "other")
    made = add(store)
    assert step_of(store) == "Prep system design with Sam before the call"
    assert "next_step" not in made and "next_step_offer" not in made


def test_with_no_model_clear_waiting_words_decide_and_the_rest_is_offered(store):
    store.track(KEY, next_step="Waiting to hear back on a time")
    assert add(store)["next_step"] == step_of(store)
    store.track(KEY, next_step="Send Sam my availability")
    sooner = DAY - timedelta(days=3)
    made = add(store, kind="hr", day=sooner.isoformat(), time="10:00", length=None)
    assert step_of(store) == "Send Sam my availability"  # left as it is, and the new line offered
    assert made["next_step_offer"] == f"HR round {sooner:%a} {sooner.month}/{sooner.day} 10:00 AM"


def test_only_the_next_dated_round_may_set_the_step(store, monkeypatch):
    verdict(monkeypatch, "waiting")
    add(store)
    store.track(KEY, next_step="Waiting for a time")
    later = add(store, kind="hr", day=(DAY + timedelta(days=5)).isoformat(), time="10:00")
    assert step_of(store) == "Waiting for a time" and "next_step" not in later


def test_the_command_and_the_tool_do_it_too(watchlist, capsys, monkeypatch):
    monkeypatch.setattr(mcp, "_changed_since_start", lambda: None)
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    verdict(monkeypatch, "waiting")
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Initech", "Field Engineer", "--status", "interviewing", "--next", "Waiting for a reply")
    out = run(capsys, *c, "rounds", "field-engineer", "--add", "technical", "--date", DAY.isoformat(),
              "--time", "2pm").out
    assert "next step is now: Tech interview" in out
    run(capsys, *c, "mark", "field-engineer", "--next", "Wait for a time")
    done = mcp.set_round("initech", "add", kind="hr", day=(DAY - timedelta(days=2)).isoformat(), time="10:00")
    assert done["next_step"].startswith("HR round")
