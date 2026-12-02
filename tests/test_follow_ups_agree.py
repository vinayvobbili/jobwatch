"""One definition of "follow up now" and of an application's group (your move, recent, gone quiet, closed): the
Applications tab, the tab bar's count, the CLI, the MCP tools, the markdown list and the reminders all agree on the
same set, and an application cold for two weeks is quiet, never a follow-up."""

import pytest

from jobwatch import cli, config, reminders, report, watch
from jobwatch.store import Store
from jobwatch.web import App

from .test_quiet import TODAY, Frozen, frozen, put  # noqa: F401 (frozen: the autouse fixture that freezes the day)

TODAY_ISO = TODAY.isoformat()


@pytest.fixture
def apps(watchlist, tmp_path):
    """One application of every kind, by the key of what it is (the default rules: cold after 14 days)."""
    s = Store(tmp_path / "state.db")
    keys = {
        "cold": put(s, "Initech", "Cold Role", news="2026-09-25", follow_up="2026-10-01"),  # 19 days, a stale follow-up
        "long": put(s, "Umbrella", "Long Role", news="2026-07-01", follow_up="2026-07-15"),
        "due": put(s, "Globex", "Due Role", news="2026-10-08", follow_up="2026-10-10"),  # 6 days: a real follow-up
        "talking": put(s, "Hooli", "Live Role", status="interviewing", news="2026-10-10"),
        "waiting": put(s, "Acme Robotics", "Waiting Role", news="2026-10-10", follow_up="2026-10-20"),
        "ahead": put(s, "Soylent", "Ahead Role", news="2026-09-25", follow_up="2026-10-25"),  # a day you set ahead
        "asleep": put(s, "Stark Labs", "Asleep Role", news="2026-09-01"),
        "ended": put(s, "Vehement", "Ended Role", "rejected", news="2026-09-01", follow_up="2026-09-05"),
    }
    for kind in ("cold", "long", "due", "waiting", "ahead"):  # a step to take, so a reminder would be worth making
        s.track(keys[kind], next_step="email the recruiter")
    s.snooze(keys["asleep"], 30)
    s.close()
    return keys


GROUPS = {"cold": "quiet", "long": "quiet", "due": "needs", "talking": "needs", "waiting": "waiting",
          "ahead": "waiting", "asleep": "quiet", "ended": "closed"}
DUE = {"due"}


def test_the_applications_tab_and_the_tab_bar_agree(watchlist, apps):
    app = App(watchlist)
    got = {a["key"]: a for a in app.get_applications({})["applications"]}
    assert {k: got[key]["group"] for k, key in apps.items()} == GROUPS
    assert {k for k, key in apps.items() if got[key]["due"]} == DUE
    assert app.get_counts({})["due"] == len(DUE)
    assert app.get_applications({})["cold_days"] == 14


def test_the_cli_the_markdown_and_the_mcp_tools_agree(watchlist, apps, capsys, monkeypatch):
    mcp_server = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    monkeypatch.setattr(mcp_server.quiet, "date", Frozen)
    cli.main(["-c", str(watchlist), "apps", "--due"])
    out = capsys.readouterr().out
    assert "Globex" in out and not any(c in out for c in ("Initech", "Umbrella", "Soylent", "Stark", "Vehement"))
    cli.main(["-c", str(watchlist), "apps"])
    assert ("Open 7: in progress 1 (your move 0, awaiting their verdict 1), awaiting reply 6 (recent 3, gone quiet 3 "
            "(1 snoozed; `jobwatch quiet`)). Closed 1 (1 rejected). Your move 1 in all." in capsys.readouterr().out)
    rows = mcp_server.list_applications()
    assert {r["key"]: r["group"] for r in rows} == {key: GROUPS[k] for k, key in apps.items()}
    assert {r["key"] for r in mcp_server.list_applications(due_only=True)} == {apps[k] for k in DUE}


def test_the_groups_add_up_to_all_and_the_markdown_says_so(watchlist, apps):
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    rows = s.applications()
    found = watch.quiet_applications(cfg, s, rows, TODAY)
    s.close()
    counts = [report.group_of(rec, found.get(job.key), TODAY_ISO) for job, rec in rows]
    assert sorted(set(counts)) == sorted(report.GROUPS) and len(counts) == len(rows) == len(apps)
    assert {k: counts[[j.key for j, _ in rows].index(key)] for k, key in apps.items()} == GROUPS
    assert "1 to follow up on now." in report.applications_markdown(rows, TODAY_ISO, quiet=found)


def test_a_cold_one_has_no_reminder_but_a_real_follow_up_has(watchlist, apps):
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    rows = s.applications()
    found = watch.quiet_applications(cfg, s, rows, TODAY)
    s.close()
    made = {k for k, key in apps.items()
            for job, rec in rows if job.key == key and reminders.item(job, rec, q=found.get(key))}
    assert made == {"due", "waiting", "ahead"}
