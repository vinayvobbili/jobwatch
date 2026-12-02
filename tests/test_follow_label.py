"""The follow-up day on an application: always labelled ("Follow up Dec 3 · tomorrow", never a bare date), never shown,
counted or listed when it falls before a scheduled round (you are about to meet them), "Follow up Dec 14 · after the
round" when it falls after one, and `jobwatch mark --follow-up` says so when it saves one that is before a round."""

from datetime import datetime

import pytest

from jobwatch import appstatus, cli, config, report, timeline, watch
from jobwatch.store import Store
from jobwatch.web import App

from .test_quiet import TODAY, Frozen, frozen, put  # noqa: F401 (frozen: the autouse fixture that freezes the day)

TODAY_ISO = TODAY.isoformat()  # 2026-10-14
CALLED = {"has_rounds": 1}


def rec(status="interviewing", **kw):
    return {"status": status, "follow_up": None, "note": None, **CALLED, **kw}


# One made-up application of every kind: name -> (record, first scheduled round day, the words, the kind)
CASES = {
    "no_round": (rec(follow_up="2026-10-15"), None, "Follow up Oct 15 · tomorrow", "plain"),
    "overdue": (rec(follow_up="2026-10-10"), None, "Follow up Oct 10 · 4 days ago", "plain"),
    "today": (rec(follow_up="2026-10-14"), None, "Follow up Oct 14 · today", "plain"),
    "next_year": (rec(follow_up="2027-01-05"), None, "Follow up Jan 5, 2027 · in 83 days", "plain"),
    "before_round": (rec(follow_up="2026-10-15"), "2026-10-20", "", "hidden"),
    "overdue_before_round": (rec(follow_up="2026-10-10"), "2026-10-20", "", "hidden"),
    "after_round": (rec(follow_up="2026-10-28"), "2026-10-20", "Follow up Oct 28 · after the round", "after_round"),
    "on_the_round_day": (rec(follow_up="2026-10-20"), "2026-10-20", "Follow up Oct 20 · in 6 days", "plain"),
    "none": (rec(), "2026-10-20", "", ""),
    "ended": (rec("rejected", follow_up="2026-10-15"), None, "", ""),
}


@pytest.mark.parametrize("name", CASES)
def test_the_words_and_the_kind(name):
    r, round_day, words, kind = CASES[name]
    assert report.follow_kind(r, round_day) == kind
    assert appstatus.follow_text(r["follow_up"], kind, TODAY) == words
    assert appstatus.place(r, None, TODAY_ISO, round_day)["follow"] == kind


def test_a_follow_up_is_never_a_bare_date():
    for _, _, words, _ in CASES.values():
        assert not words or (words.startswith("Follow up ") and " · " in words)


@pytest.mark.parametrize("name, is_due", [("no_round", False), ("overdue", True), ("today", True),
                                          ("before_round", False), ("overdue_before_round", False),
                                          ("after_round", False), ("on_the_round_day", False)])
def test_only_a_follow_up_that_has_come_and_is_not_before_a_round_is_due(name, is_due):
    r, round_day, _, _ = CASES[name]
    assert report.follow_up_due(r, None, TODAY_ISO, round_day) is is_due


def test_a_follow_up_before_the_round_is_not_your_move_but_the_round_is():
    r, round_day, _, _ = CASES["overdue_before_round"]
    move = appstatus.place(r, None, TODAY_ISO, round_day)["move"]
    assert move["kind"] == "round"  # the one reason is the round to prep, never the chase
    # without a round the same overdue day is the chase
    assert appstatus.place(r, None, TODAY_ISO, None)["move"]["kind"] == "followup"


def test_a_record_carrying_its_next_round_needs_no_other_help():
    r = {**rec(follow_up="2026-10-12"), "next_round": "2026-10-20"}
    assert not report.follow_up_due(r, None, TODAY_ISO)
    assert report.follow_kind(r) == "hidden"


@pytest.fixture
def stored(watchlist, tmp_path):
    s = Store(tmp_path / "state.db")
    keys = {
        "before": put(s, "Initech", "Before Role", status="interviewing", news="2026-10-12", follow_up="2026-10-11"),
        "after": put(s, "Globex", "After Role", status="interviewing", news="2026-10-12", follow_up="2026-10-28"),
        "plain": put(s, "Umbrella", "Plain Role", status="interviewing", news="2026-10-12", follow_up="2026-10-13"),
    }
    s.add_round(keys["before"], kind="panel", day="2026-10-20")
    s.add_round(keys["after"], kind="panel", day="2026-10-20")
    s.close()
    return keys


def test_the_store_carries_the_next_round_and_the_page_hides_the_follow_up(watchlist, stored):
    got = {a["key"]: a for a in App(watchlist).get_applications({})["applications"]}
    assert got[stored["before"]]["place"]["follow"] == "hidden" and not got[stored["before"]]["due"]
    assert got[stored["after"]]["place"]["follow"] == "after_round"
    assert got[stored["plain"]]["place"]["follow"] == "plain" and got[stored["plain"]]["due"]
    assert got[stored["before"]]["place"]["move"]["kind"] == "round"
    assert App(watchlist).get_counts({})["due"] == 1  # only the plain one is a follow-up to chase


def test_the_list_response_carries_each_cards_fields_and_notes(watchlist, stored, tmp_path, monkeypatch):
    class Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 10, 14, 9, 0)

    monkeypatch.setattr(timeline, "date", Frozen)  # the rounds' timeline reads the day and the time too
    monkeypatch.setattr(timeline, "datetime", Now)
    s = Store(tmp_path / "state.db")
    s.track(stored["after"], note="10/1: Applied.\n10/9: Screen went well.")
    s.close()
    data = App(watchlist).get_applications({})
    got = {a["key"]: a for a in data["applications"]}
    after = got[stored["after"]]
    assert after["card"]["event"]["what"] == "Panel / onsite loop" and after["card"]["event"]["day"] == "2026-10-20"
    assert after["card"]["follow"]["text"] == "Follow up Oct 28 · after the round"
    assert after["note_count"] == 2 and [e["label"] for e in after["note_entries"]] == ["10/9", "10/1"]
    assert got[stored["before"]]["card"]["follow"] is None  # hidden: not on the card
    assert got[stored["before"]]["note_count"] == 0 and got[stored["before"]]["note_entries"] == []
    assert "sheets_base" in data


def test_the_cli_list_leaves_out_a_hidden_follow_up_and_labels_the_late_one(watchlist, stored, capsys):
    cli.main(["-c", str(watchlist), "apps"])
    out = capsys.readouterr().out
    section = {k: out.split(f"`{key}`")[0].rsplit("###", 1)[1] for k, key in stored.items()}
    assert "2026-10-11" not in section["before"] and "follow up" not in section["before"].lower()
    assert "follow up 2026-10-28 (after the round)" in section["after"]
    assert "**Due:**" in section["plain"] and "follow up 2026-10-13" in section["plain"]


def test_marking_a_follow_up_before_a_round_warns_and_still_saves(watchlist, stored, capsys, tmp_path):
    key = stored["after"]
    cli.main(["-c", str(watchlist), "mark", key, "--follow-up", "2026-10-16"])
    out = capsys.readouterr().out
    assert "before the round on Tue Oct 20" in out and "saved" in out
    s = Store(tmp_path / "state.db")
    assert s.find(key)[1]["follow_up"] == "2026-10-16"
    s.close()
    cli.main(["-c", str(watchlist), "mark", key, "--follow-up", "2026-10-30"])
    assert "before the round" not in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "mark", key, "--add-note", "no follow-up given here"])
    assert "before the round" not in capsys.readouterr().out


def test_the_assistants_tool_warns_too(watchlist, stored, monkeypatch):
    mcp_server = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    said = mcp_server.mark_job(stored["after"], follow_up="2026-10-15")
    assert "before the round on Tue Oct 20" in said
    assert "before the round" not in mcp_server.mark_job(stored["after"], follow_up="2026-10-29")


def test_the_tab_count_agrees_with_the_list(watchlist, stored):
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    rows = s.applications()
    found = watch.quiet_applications(cfg, s, rows, TODAY)
    assert [j.title for j, r in rows if report.follow_up_due(r, found.get(j.key), TODAY_ISO)] == ["Plain Role"]
    s.close()
