"""A cold application (still at applied, no recruiter contact on record: no stored round) is never a follow-up: it is
not under Your move or Follow up now, has no reminder or calendar day, and the assistant is told not to offer a draft
for it. An explicit draft still works, and anything past applied, or with a recorded round, behaves as before."""

import pytest

from jobwatch import cli, ics, quiet, reminders, report
from jobwatch.store import Store
from jobwatch.web import App

from .test_quiet import TODAY, Frozen, frozen, put  # noqa: F401 (frozen: the autouse fixture that freezes the day)

TODAY_ISO = TODAY.isoformat()


@pytest.fixture
def apps(watchlist, tmp_path):
    """Applications whose follow-up day has passed, by what is on record for each."""
    s = Store(tmp_path / "state.db")
    keys = {
        "cold": put(s, "Initech", "Cold Role", news="2026-10-08", follow_up="2026-10-10", called=False),
        "called": put(s, "Globex", "Called Role", news="2026-10-08", follow_up="2026-10-10"),  # a recorded round
        "screening": put(s, "Hooli", "Screen Role", status="screening", news="2026-10-08", follow_up="2026-10-10",
                         called=False),
        "old": put(s, "Umbrella", "Old Role", news="2026-08-01", follow_up="2026-08-08", called=False),
    }
    s.close()
    return keys


def test_the_store_says_whether_a_round_is_recorded(apps, tmp_path):
    s = Store(tmp_path / "state.db")
    assert {k: bool(s.find(key)[1]["has_rounds"]) for k, key in apps.items()} == {
        "cold": False, "called": True, "screening": False, "old": False}
    s.add_round(apps["cold"], kind="recruiter_screen", day="2026-10-20")  # one booked is contact too
    assert s.find(apps["cold"])[1]["has_rounds"]
    s.close()


def test_a_cold_application_is_no_follow_up_and_waits():
    rec = {"status": "applied", "follow_up": "2026-10-10", "has_rounds": 0}
    assert quiet.uncontacted(rec)
    assert report.due(rec, TODAY_ISO) and not report.follow_up_due(rec, None, TODAY_ISO)
    assert report.group_of(rec, None, TODAY_ISO) == "waiting"
    assert report.group_of(rec, {"cold": False, "long": False}, TODAY_ISO) == "quiet"  # old enough to be quiet
    called = {**rec, "has_rounds": 1}
    assert not quiet.uncontacted(called)
    assert report.follow_up_due(called, None, TODAY_ISO) and report.group_of(called, None, TODAY_ISO) == "needs"


@pytest.mark.parametrize("status", ["screening", "interviewing", "offer"])
def test_a_stage_past_applied_is_never_cold(status):
    rec = {"status": status, "follow_up": "2026-10-10", "has_rounds": 0}
    assert not quiet.uncontacted(rec) and report.follow_up_due(rec, None, TODAY_ISO)
    assert report.group_of(rec, None, TODAY_ISO) == "needs"


def test_the_tab_the_count_and_the_tools_leave_a_cold_one_out(watchlist, apps, capsys, monkeypatch):
    mcp_server = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    monkeypatch.setattr(mcp_server.quiet, "date", Frozen)
    app = App(watchlist)
    got = {a["key"]: a for a in app.get_applications({})["applications"]}
    assert {k: got[key]["group"] for k, key in apps.items()} == {
        "cold": "waiting", "called": "needs", "screening": "needs", "old": "quiet"}
    assert {k for k, key in apps.items() if got[key]["due"]} == {"called", "screening"}
    assert {k for k, key in apps.items() if got[key]["no_contact"]} == {"cold", "old"}
    assert app.get_counts({})["due"] == 2
    assert {r["key"] for r in mcp_server.list_applications(due_only=True)} == {apps["called"], apps["screening"]}
    cli.main(["-c", str(watchlist), "apps", "--due"])
    out = capsys.readouterr().out
    assert "Globex" in out and "Hooli" in out and "Initech" not in out and "Umbrella" not in out


def test_apps_cold_lists_the_cold_ones_and_counts_those_that_left_your_move(watchlist, apps, capsys):
    cli.main(["-c", str(watchlist), "apps", "--cold"])
    out = capsys.readouterr().out
    assert out.startswith("2 cold applications (applied, no recruiter call or round on record). 1 would be under "
                          "Your move without the rule.")
    lines = {name: next(x for x in out.splitlines() if name in x) for name in ("Initech", "Umbrella")}
    assert "Globex" not in out and "Hooli" not in out
    assert "was under Your move" in lines["Initech"]  # its follow-up day is past and it is young
    assert "was under Your move" not in lines["Umbrella"]  # long quiet already: parked before the rule
    assert "Open, awaiting reply, recent" in lines["Initech"] and "gone quiet" in lines["Umbrella"]


def test_apps_cold_says_so_when_there_are_none(watchlist, tmp_path, capsys):
    s = Store(tmp_path / "state.db")
    put(s, "Globex", "Called Role", news="2026-10-08")  # a recorded round: not cold
    s.close()
    cli.main(["-c", str(watchlist), "apps", "--cold"])
    assert capsys.readouterr().out == "No cold applications.\n"


def test_a_cold_one_has_no_reminder_or_calendar_day_but_a_called_one_has(watchlist, apps, tmp_path):
    s = Store(tmp_path / "state.db")
    for key in apps.values():
        s.track(key, next_step="email the recruiter")  # something to do, so only the rule decides
    rows = {k: s.find(key) for k, key in apps.items()}
    assert {k for k, (job, rec) in rows.items() if reminders.item(job, rec)} == {"called", "screening"}
    days = ics.calendar(list(rows.values()), today=TODAY)
    assert "Follow up: Globex" in days and "Follow up: Hooli" in days
    assert "Follow up: Initech" not in days and "Follow up: Umbrella" not in days
    s.close()


def test_an_explicit_draft_for_a_cold_one_still_works(watchlist, apps, monkeypatch):
    from jobwatch import config, followup
    monkeypatch.setattr(followup, "write", lambda cfg, prompt, warnings, store=None: (
        "SUBJECT:\nFollowing up\nBODY:\nHello, where does my application stand?", {"model": "m", "local": True,
                                                                                      "label": "m"}))
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    got = followup.draft(cfg, s, apps["cold"], interviewers=["Sam Okafor"], today=TODAY)
    assert got["key"] == apps["cold"] and got["drafted"] and got["kind"] == "followup"
    assert not followup.draft(cfg, s, apps["cold"], today=TODAY)["drafted"]  # nobody named: see test_followup
    s.close()


def test_the_assistant_is_told_not_to_offer_a_draft_for_a_cold_one():
    mcp_server = pytest.importorskip("jobwatch.mcp_server")
    tool = next(t for t in mcp_server.server._tool_manager.list_tools() if t.name == "draft_followup")
    assert "never offer" in tool.description.lower() and "recruiter" in tool.description.lower()
