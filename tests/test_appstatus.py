"""Where an application sits on the Applications tab (appstatus.py): Open or Closed, a chip, a sub-chip, and Your move
across Open. Every application is in exactly one leaf, so each row of chips adds up to its parent and Open + Closed =
All; Your move is a highlight counted once more on its own and never subtracted from a leaf."""

from types import SimpleNamespace

import pytest

from jobwatch import appstatus, cli, config, reached, watch
from jobwatch.store import Store
from jobwatch.web import App

from .test_quiet import TODAY, Frozen, frozen, put  # noqa: F401 (frozen: the autouse fixture that freezes the day)

TODAY_ISO = TODAY.isoformat()  # 2026-10-14
CALLED = {"has_rounds": 1}
SNOOZE = "2026-10-12: Snoozed, follow up 2026-10-30"


def rec(status="applied", **kw):
    return {"status": status, "follow_up": None, "note": None, **kw}


# One made-up application of every kind: name -> (record, quiet.assess, first scheduled round day, furthest stage)
CASES = {
    "verdict": (rec("screening", follow_up="2026-10-30", **CALLED), None, None, "none"),
    "round": (rec("interviewing", follow_up="2026-10-30", **CALLED), None, "2026-10-20", "none"),
    "chase": (rec("interviewing", follow_up="2026-10-10", **CALLED), None, None, "none"),
    "reply": (rec("screening", next_step="Reply to Dana with times", **CALLED), None, None, "none"),
    "recent": (rec(follow_up="2026-10-30", **CALLED), None, None, "none"),
    "recent_due": (rec(follow_up="2026-10-10", **CALLED), None, None, "none"),
    "recent_round": (rec(follow_up="2026-10-30", **CALLED), None, "2026-10-17", "none"),
    "cold": (rec(follow_up="2026-10-10", has_rounds=0), {"cold": True, "long": False}, None, "none"),
    "long": (rec(follow_up="2026-10-10", **CALLED), {"cold": False, "long": True}, None, "none"),
    "quiet_due": (rec(follow_up="2026-10-10", **CALLED), {"cold": False, "long": False}, None, "none"),
    "asleep": (rec(follow_up="2026-10-30", note=SNOOZE, **CALLED), None, None, "none"),
    "offer": (rec("offer", **CALLED), None, None, "none"),
    "rej_none_1": (rec("rejected"), None, None, "none"),
    "rej_none_2": (rec("rejected"), None, None, "none"),
    "rej_screen": (rec("rejected"), None, None, "recruiter_screen"),
    "rej_tech_1": (rec("rejected"), None, None, "technical"),
    "rej_tech_2": (rec("rejected"), None, None, "technical"),
    "rej_chat": (rec("rejected"), None, None, "informal"),
    "rej_other": (rec("rejected"), None, None, "other"),
    "rej_exec": (rec("rejected"), None, None, "executive"),
    "rej_unknown": (rec("rejected"), None, None, "unknown"),
    "withdrawn_1": (rec("withdrawn"), None, None, "none"),
    "withdrawn_2": (rec("withdrawn"), None, None, "recruiter_screen"),
    "position": (rec("closed"), None, None, "none"),
}


@pytest.fixture
def placed():
    return {k: appstatus.place(r, q, TODAY_ISO, day, reach) for k, (r, q, day, reach) in CASES.items()}


def where(p):
    return p["top"], p["chip"], p["sub"], p["move"]["kind"] if p["move"] else None


def test_every_kind_lands_in_one_leaf(placed):
    assert {k: where(p) for k, p in placed.items()} == {
        "verdict": ("open", "in_progress", "verdict", None),
        "round": ("open", "in_progress", "your_move", "round"),
        "chase": ("open", "in_progress", "your_move", "followup"),
        "reply": ("open", "in_progress", "your_move", "reply"),
        "recent": ("open", "awaiting", "recent", None),
        "recent_due": ("open", "awaiting", "recent", "followup"),
        "recent_round": ("open", "awaiting", "recent", "round"),
        "cold": ("open", "awaiting", "quiet", None),  # cold: parked, never a follow-up
        "long": ("open", "awaiting", "quiet", None),
        "quiet_due": ("open", "awaiting", "quiet", "followup"),  # quiet a while, not parked: the day still counts
        "asleep": ("open", "awaiting", "quiet", None),
        "offer": ("closed", "offer", "", None),
        "rej_none_1": ("closed", "rejected", "none", None),
        "rej_none_2": ("closed", "rejected", "none", None),
        "rej_screen": ("closed", "rejected", "recruiter_screen", None),
        "rej_tech_1": ("closed", "rejected", "technical", None),
        "rej_tech_2": ("closed", "rejected", "technical", None),
        "rej_chat": ("closed", "rejected", "other", None),  # an informal chat and a call of no kind are "another call"
        "rej_other": ("closed", "rejected", "other", None),
        "rej_exec": ("closed", "rejected", "executive", None),
        "rej_unknown": ("closed", "rejected", "unknown", None),
        "withdrawn_1": ("closed", "withdrawn", "", None),
        "withdrawn_2": ("closed", "withdrawn", "", None),  # how far a withdrawn one got is not a chip
        "position": ("closed", "position_closed", "", None),
    }


def test_a_scheduled_round_beats_a_due_follow_up_and_says_when(placed):
    both = appstatus.place(rec("interviewing", follow_up="2026-10-10", **CALLED), None, TODAY_ISO, "2026-12-07")
    assert both["move"] == {"kind": "round", "text": "Round to prep on 12/7", "day": "2026-12-07"}
    assert placed["chase"]["move"]["text"] == "Follow-up due 10/10"
    assert placed["reply"]["move"]["text"] == "Reply to send: Reply to Dana with times"


def test_the_rules_that_park_a_follow_up_still_hold(placed):
    assert placed["cold"]["move"] is None and placed["long"]["move"] is None  # report.follow_up_due says no
    assert placed["asleep"]["move"] is None  # snoozed: its day is ahead
    assert placed["recent"]["move"] is None  # a day ahead is not due
    uncalled = appstatus.place(rec(follow_up="2026-10-10", has_rounds=0), None, TODAY_ISO)
    assert uncalled["move"] is None  # applied with no round on record is cold even before it is quiet


def test_the_counts_reconcile(placed):
    t = appstatus.tally(placed)
    assert (t["all"], t["open"], t["closed"]) == (len(CASES), 11, 13)
    assert t["open"] + t["closed"] == t["all"]
    top_chips = {top: sum(t["chips"].get(c, 0) for c, *_ in appstatus.CHIPS[top]) for top in ("open", "closed")}
    assert top_chips == {"open": t["open"], "closed": t["closed"]}
    assert t["chips"] == {"in_progress": 4, "awaiting": 7, "offer": 1, "rejected": 9, "withdrawn": 2,
                          "position_closed": 1}
    for chip, subs in t["subs"].items():  # each sub-chip row sums to its chip
        assert sum(subs.values()) == t["chips"][chip], chip
    assert t["subs"]["in_progress"] == {"your_move": 3, "verdict": 1}
    assert t["subs"]["awaiting"] == {"recent": 3, "quiet": 4}
    assert t["subs"]["rejected"] == {"none": 2, "recruiter_screen": 1, "technical": 2, "other": 2, "executive": 1,
                                     "unknown": 1}
    assert set(t["subs"]) == {"in_progress", "awaiting", "rejected"}  # the others have no sub-chips


def test_a_stage_with_nobody_has_no_count_so_its_chip_stays_hidden(placed):
    t = appstatus.tally(placed)
    known = {i for i, *_ in appstatus.SUBS["rejected"]}
    for gone in ("coding_assessment", "hiring_manager", "system_design", "panel", "hr", "offer_call"):
        assert gone in known  # a chip the page knows about
        assert gone not in t["subs"]["rejected"]  # but with nobody it has no count: the page draws chips that have one
    assert appstatus.tally([])["chips"] == {} and appstatus.tally([])["all"] == 0


def test_your_move_is_a_highlight_counted_once_and_never_a_leaf(placed):
    t = appstatus.tally(placed)
    assert t["move"] == 6 and t["moves"] == {"round": 2, "followup": 3, "reply": 1}
    assert sum(t["moves"].values()) == t["move"]  # the reasons are exclusive, so they add up
    moving = [k for k, p in placed.items() if p["move"]]
    assert moving == ["round", "chase", "reply", "recent_due", "recent_round", "quiet_due"]
    assert all(placed[k]["top"] == "open" for k in moving)  # only what is open is ever on you
    assert appstatus.YOUR_MOVE not in {p["chip"] for p in placed.values()}  # never a leaf: nothing is counted twice
    assert t["open"] == 11  # the three apps on you from Awaiting reply are still in Awaiting reply's 7


def test_every_stage_reached_has_a_sub_chip_or_folds_into_one():
    known = {i for i, *_ in appstatus.SUBS["rejected"]}
    for stage in (*reached.RANK, reached.UNKNOWN, reached.NONE):
        p = appstatus.place(rec("rejected"), None, TODAY_ISO, None, stage)
        assert p["sub"] in known, stage


def test_the_layout_names_every_chip_for_the_page():
    lay = appstatus.layout()
    assert [t["label"] for t in lay["tops"]] == ["Open", "Closed"]
    assert [c["label"] for c in lay["chips"]["open"]] == ["In progress", "Awaiting reply"]
    assert [c["label"] for c in lay["chips"]["closed"]] == ["Offer", "Rejected", "Withdrawn by you", "Position closed"]
    assert [c["label"] for c in lay["subs"]["in_progress"]] == ["Your move", "Awaiting their verdict"]
    assert [c["label"] for c in lay["subs"]["awaiting"]] == ["Recent", "Gone quiet"]
    assert lay["subs"]["rejected"][0]["label"] == "Rejected without an interview"
    assert [m["label"] for m in lay["moves"]] == ["Round to prep", "Follow-up due", "Reply to send"]
    words = " ".join(str(v) for v in (lay["chips"], lay["subs"])).lower()
    assert "someone else" not in words  # jobwatch can't tell filled from pulled
    assert "shortcut" in lay["move_tip"] and "counted once" in lay["move_tip"]


def test_old_links_go_to_the_new_chips():
    assert appstatus.OLD_GROUPS == {"needs": ("move", "", ""), "waiting": ("open", "awaiting", "recent"),
                                    "quiet": ("open", "awaiting", "quiet"), "closed": ("closed", "", "")}


def test_scheduled_rounds_takes_the_first_day_from_today_on():
    stored = {"a": [{"state": "done", "day": "2026-10-20"}, {"state": "scheduled", "day": "2026-10-13"},
                    {"state": "scheduled", "day": "2026-10-22"}, {"state": "scheduled", "day": "2026-10-18"}],
              "b": [{"state": "scheduled", "day": None}]}
    meeting = SimpleNamespace(job=SimpleNamespace(key="a"), meeting=object(), day=TODAY.replace(day=16))
    unscheduled = SimpleNamespace(job=SimpleNamespace(key="c"), meeting=None, day=TODAY.replace(day=16))
    assert appstatus.scheduled_rounds(stored, [meeting, unscheduled], TODAY_ISO) == {"a": "2026-10-16"}
    assert appstatus.scheduled_rounds(stored, [], TODAY_ISO) == {"a": "2026-10-18"}


def test_the_summary_line_and_the_label(placed):
    t = appstatus.tally(placed)
    assert appstatus.summary(t, asleep=1) == (
        "Open 11: in progress 4 (your move 3, awaiting their verdict 1), awaiting reply 7 (recent 3, gone quiet 4 "
        "(1 snoozed; `jobwatch quiet`)). Closed 13 (1 offer, 9 rejected, 2 withdrawn by you, 1 position closed). "
        "Your move 6 in all.")
    assert appstatus.summary(appstatus.tally([placed["position"]])).startswith("Open 0: in progress 0 (your move 0")
    assert appstatus.label(placed["rej_screen"]) == "Closed, rejected, after recruiter screen"
    assert appstatus.label(placed["asleep"]) == "Open, awaiting reply, gone quiet"
    assert appstatus.label(placed["position"]) == "Closed, position closed"


# The same kinds through the real store, the page's API, the CLI and the MCP tool: one pass, the same places everywhere.

@pytest.fixture
def stored(watchlist, tmp_path):
    s = Store(tmp_path / "state.db")
    keys = {
        "verdict": put(s, "Initech", "Verdict Role", status="screening", news="2026-10-12", follow_up="2026-10-30"),
        "round": put(s, "Globex", "Round Role", status="interviewing", news="2026-10-12", follow_up="2026-10-30"),
        "due": put(s, "Umbrella", "Due Role", news="2026-10-10", follow_up="2026-10-11"),
        "fresh": put(s, "Hooli", "Fresh Role", news="2026-10-12", follow_up="2026-10-30"),
        "rej": put(s, "Soylent", "Rejected Role", status="rejected", news="2026-09-01"),
        "rej_screen": put(s, "Stark Labs", "Screened Role", status="rejected", news="2026-09-01"),
        "withdrawn": put(s, "Vehement", "Withdrawn Role", status="withdrawn", news="2026-09-01"),
    }
    s.db.execute("DELETE FROM interview_rounds WHERE key=?", (keys["rej"],))  # nothing recorded: no interview
    s.add_round(keys["round"], kind="panel", day="2026-10-20")
    s.add_round(keys["rej_screen"], kind="recruiter_screen", state="done", day="2026-09-01")
    s.db.commit()
    s.close()
    return keys


def test_the_page_gets_each_place_the_layout_and_counts_that_reconcile(watchlist, stored):
    got = App(watchlist).get_applications({})
    by_key = {a["key"]: a["place"] for a in got["applications"]}
    assert {k: where(by_key[key]) for k, key in stored.items()} == {
        "verdict": ("open", "in_progress", "verdict", None),
        "round": ("open", "in_progress", "your_move", "round"),
        "due": ("open", "awaiting", "recent", "followup"),
        "fresh": ("open", "awaiting", "recent", None),
        "rej": ("closed", "rejected", "none", None),
        "rej_screen": ("closed", "rejected", "recruiter_screen", None),
        "withdrawn": ("closed", "withdrawn", "", None),
    }
    assert by_key[stored["round"]]["move"]["text"] == "Round to prep on 10/20"
    assert got["layout"] == appstatus.layout()
    t = appstatus.tally(by_key)
    assert t["open"] + t["closed"] == t["all"] == 7 and t["move"] == 2
    assert "group" in got["applications"][0]  # the old group stays for the assistant's tool


def test_the_cli_header_and_the_tool_use_the_new_words(watchlist, stored, capsys, monkeypatch):
    mcp_server = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    monkeypatch.setattr(mcp_server.quiet, "date", Frozen)
    cli.main(["-c", str(watchlist), "apps"])
    out = capsys.readouterr().out
    assert ("Open 4: in progress 2 (your move 1, awaiting their verdict 1), awaiting reply 2 (recent 2, gone quiet 0). "
            "Closed 3 (2 rejected, 1 withdrawn by you). Your move 2 in all.") in out
    assert "Needs you" not in out
    rows = {r["key"]: r for r in mcp_server.list_applications()}
    assert rows[stored["round"]]["place"]["sub"] == "your_move"
    assert rows[stored["due"]]["place"]["move"]["kind"] == "followup"
    assert rows[stored["rej_screen"]]["place"]["sub"] == "recruiter_screen"
    assert set(rows[stored["fresh"]]) >= {"group", "place"}


def test_every_place_is_computed_from_data_already_loaded(watchlist, stored):
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    rows = s.applications()
    found = watch.quiet_applications(cfg, s, rows, TODAY)
    queries = []
    s.db.set_trace_callback(queries.append)
    placed = appstatus.for_store(s, rows, found, TODAY_ISO)
    assert len(placed) == len(rows) == 7
    assert len(queries) < 12, queries  # a fixed handful, however many applications there are
    s.db.set_trace_callback(None)
    more = [put(s, "Globex", f"Extra {n}", news="2026-10-12", follow_up="2026-10-30") for n in range(30)]
    rows = s.applications()
    queries.clear()
    s.db.set_trace_callback(queries.append)
    assert len(appstatus.for_store(s, rows, found, TODAY_ISO)) == 7 + len(more)
    assert len(queries) < 12, queries  # 30 more applications, the same queries
    s.close()
