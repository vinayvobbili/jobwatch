"""Comps keeps how far along an application is apart from what a job is worth: the order and the suggestion never
read the stage; the stage and dates are shown on their own, the person's own likelihood (low, medium, high) is kept by
hand, and two live processes deciding more than 14 days apart get one plain notice. No network: made-up jobs."""

# ruff: noqa: F811  (a test's `tracked` argument is the fixture imported from test_comps)
import asyncio
import json
from datetime import date, timedelta

import pytest

from jobwatch import cli, comps, config
from jobwatch.store import Store
from jobwatch.web import ApiError, App

from .test_comps import tracked  # noqa: F401  (the fixture, by name)

ACME, GLOBEX, INITECH = "manual:acme:platform-engineer", "manual:globex:data-lead", "manual:initech:ml-engineer"


def days(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def md(n: int) -> str:
    d = date.today() + timedelta(days=n)
    return f"{d.month}/{d.day}"


def order(cfg, store, stages=(*comps.LIVE, "applied")):
    v = comps.view(cfg, store, stages)
    return [o["key"] for o in v["opportunities"]], {r["key"]: r["total"] for r in v["suggestion"]["ranking"]}


# -- the order reads value, never the stage

def test_a_later_stage_does_not_change_the_order_or_the_scores(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.set_comp("acme", offered="190K")
    store.set_comp("globex", offered="150K")
    keys, totals = order(cfg, store)
    assert keys[0] == ACME  # the best offer is first, at interviewing
    for key in (ACME, GLOBEX, "manual:hooli:sre", INITECH):  # each in turn moves on, to the furthest stage
        store.set_status([key], "offer")
        assert order(cfg, store) == (keys, totals), key
    store.set_status([ACME], "screening")  # and back: still the same
    assert order(cfg, store) == (keys, totals)
    store.close()


def test_jobs_equal_in_value_keep_their_applied_order_whatever_their_stage(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.add("Soylent", "SRE", status="applied", applied="2026-10-05", location="Remote")
    store.add("Vandelay", "SRE", status="applied", applied="2026-10-02", location="Remote")
    keys, _ = order(cfg, store)
    ties = [k for k in keys if k in ("manual:soylent:sre", "manual:vandelay:sre", "manual:hooli:sre")]
    assert ties == ["manual:hooli:sre", "manual:vandelay:sre", "manual:soylent:sre"]  # Hooli applied 10/1
    store.set_status(["manual:soylent:sre"], "offer")  # the furthest along of the three: no better place
    store.set_status(["manual:hooli:sre"], "screening")
    after, _ = order(cfg, store)
    assert [k for k in after if k in ties] == ties
    store.close()


def test_the_suggestion_has_no_stage_part(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    s = comps.view(cfg, store)["suggestion"]
    assert list(s["weights"]) == ["career", "pay", "fit", "health"] and sum(s["weights"].values()) == pytest.approx(1)
    assert all(set(r["parts"]) == {"career", "pay", "fit", "health"} for r in s["ranking"])
    assert not any(step["part"] == "progress" for r in s["ranking"] for step in r["fill"])
    assert "progress" not in comps.suggestion_text(s)
    store.close()


def test_a_named_set_keeps_the_order_it_was_asked_in(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    v = comps.view(cfg, store, keys=["initech", "globex", "acme"])
    assert [o["key"] for o in v["opportunities"]] == [INITECH, GLOBEX, ACME]
    store.close()


# -- the likelihood is the person's own

def test_the_likelihood_is_kept_by_hand_cleared_and_checked(tracked):
    store = Store(config.load(tracked).state)
    assert store.comp(ACME) is None
    store.set_comp("acme", likelihood=" High ")
    assert store.comp(ACME)["likelihood"] == "high" and list(store.comps()) == [ACME]  # it alone keeps a row
    store.set_comp("acme", base="165K")
    assert store.comp(ACME)["likelihood"] == "high"  # the rest changing leaves it
    store.set_comp("acme", likelihood="")
    assert store.comp(ACME)["likelihood"] is None and store.comp(ACME)["base"] == "165K"
    with pytest.raises(ValueError, match="likelihood must be low, medium or high"):
        store.set_comp("acme", likelihood="certain")
    store.set_comp("acme", base="")
    assert store.comp(ACME) is None
    store.close()


def test_the_likelihood_never_changes_the_order_or_the_scores(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    before = order(cfg, store)
    for key, level in ((INITECH, "high"), (ACME, "low"), (GLOBEX, "medium")):
        store.set_comp(key, likelihood=level)
    assert order(cfg, store) == before
    rows = {o["key"]: o for o in comps.view(cfg, store)["opportunities"]}
    assert [rows[k]["comp"]["likelihood"] for k in (INITECH, ACME, GLOBEX)] == ["high", "low", "medium"]
    store.close()


def test_cli_sets_and_clears_the_likelihood_and_the_report_shows_it(tracked, capsys):
    c = ["-c", str(tracked)]
    cli.main([*c, "comp", "acme", "--likelihood", "medium"])
    assert capsys.readouterr().out == "manual:acme:platform-engineer: likelihood medium\n"
    cli.main([*c, "comps"])
    out = capsys.readouterr().out
    acme = out.split("Acme: Platform Engineer\n")[1].split("\n\n")[0]
    assert "  where it stands (not part of the order):" in acme and "    likelihood: medium (your own estimate)" in acme
    assert "likelihood" not in out.split("Globex: Data Lead\n")[1]  # unset: nothing shown
    cli.main([*c, "comp", "acme", "--likelihood", ""])
    assert "no compensation kept" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main([*c, "comp", "acme", "--likelihood", "certain"])
    capsys.readouterr()


def test_the_page_api_and_the_tool_set_the_likelihood(tracked, monkeypatch):
    app = App(tracked)
    assert app.post_comp({"key": "globex", "likelihood": "low"}) == {"key": GLOBEX}
    got = {o["key"]: o["comp"]["likelihood"] for o in app.get_comps({})["opportunities"]}
    assert got[GLOBEX] == "low" and got[ACME] is None
    with pytest.raises(ApiError, match="likelihood must be"):
        app.post_comp({"key": "globex", "likelihood": "sure"})
    assert app.post_comp({"key": "globex", "likelihood": ""}) == {"key": GLOBEX}
    assert app.get_comps({})["opportunities"][1]["comp"]["likelihood"] is None

    mcp = pytest.importorskip("jobwatch.mcp_server")
    ToolError = pytest.importorskip("mcp.server.mcpserver.exceptions").ToolError
    monkeypatch.setenv("JOBWATCH_CONFIG", str(tracked))
    assert mcp.set_comp("initech", likelihood="high")["comp"]["likelihood"] == "high"
    said = {o["key"]: o["likelihood"] for o in mcp.get_comps()["opportunities"]}
    assert said[INITECH] == "high (the person's own estimate)" and said[ACME] == "not set"
    assert mcp.set_comp("initech", likelihood="")["comp"] is None
    with pytest.raises(ToolError):
        mcp.set_comp("initech", likelihood="sure")  # a Literal: refused before it is kept
    tool = next(t for t in asyncio.run(mcp.server.list_tools()) if t.name == "set_comp")
    assert tool.input_schema["properties"]["likelihood"]["description"]


# -- the next decision date, and the notice when two are far apart

def test_a_jobs_next_date_is_its_next_round_else_its_follow_up_day(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.add_round(ACME, kind="technical", day=days(-3), time="10:00", state="done")  # held: not ahead
    store.add_round(ACME, kind="panel", day=days(9), time="14:00")
    store.add_round(ACME, kind="hr", day=days(20), time="14:00")
    store.track(ACME, follow_up=days(40))  # the round wins
    store.track(GLOBEX, follow_up=days(12))
    store.track(INITECH, follow_up=days(-2))  # past: unknown, never a date to wait for
    rows = {o["key"]: o for o in comps.view(cfg, store)["opportunities"]}
    assert (rows[ACME]["next_date"], rows[ACME]["next_date_from"]) == (days(9), "round")
    assert (rows[GLOBEX]["next_date"], rows[GLOBEX]["next_date_from"]) == (days(12), "next step")
    assert (rows[INITECH]["next_date"], rows[INITECH]["next_date_from"]) == (None, None)
    store.close()


def test_two_processes_more_than_two_weeks_apart_get_one_notice(tracked, capsys):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.track(ACME, follow_up=days(5))
    store.track(GLOBEX, follow_up=days(24))
    store.track(INITECH, follow_up=days(10))  # in between: only the two ends are named
    v = comps.view(cfg, store)
    assert v["timing"] == {
        "gap_days": 19, "earliest": {"key": ACME, "company": "Acme", "date": days(5)},
        "latest": {"key": GLOBEX, "company": "Globex", "date": days(24)},
        "line": f"Acme decides about {md(5)}; Globex about {md(24)}: 19 days apart. You may need to ask the later "
                "one to move faster, or the earlier one for more time."}
    out = comps.text(v)
    assert out.startswith(f"Timing: {v['timing']['line']}\n\nSuggestion (")
    store.close()
    cli.main(["-c", str(tracked), "comps"])
    assert f"Timing: Acme decides about {md(5)}; Globex about {md(24)}: 19 days apart." in capsys.readouterr().out


def test_no_notice_when_the_dates_are_close_or_too_few(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    assert comps.view(cfg, store)["timing"] is None and "Timing:" not in comps.text(comps.view(cfg, store))
    store.track(ACME, follow_up=days(5))
    assert comps.view(cfg, store)["timing"] is None  # one date: nothing to compare it with
    store.track(GLOBEX, follow_up=days(19))  # exactly 14 days apart: still fine
    assert comps.view(cfg, store)["timing"] is None
    store.track(GLOBEX, follow_up=days(20))  # 15
    assert comps.view(cfg, store)["timing"]["gap_days"] == 15
    store.close()


def test_rejected_withdrawn_and_dateless_jobs_never_count(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.track(ACME, follow_up=days(5))
    store.track("manual:umbrella:architect", follow_up=days(60))  # rejected
    v = comps.view(cfg, store, keys=["acme", "umbrella", "initech"])
    assert v["timing"] is None  # Umbrella ended; Initech has no date
    store.set_status([GLOBEX], "withdrawn")
    store.track(GLOBEX, follow_up=days(50))
    assert comps.view(cfg, store, keys=["acme", "globex"])["timing"] is None
    store.close()


def test_two_jobs_at_one_company_are_not_two_processes(tracked):
    cfg = config.load(tracked)
    store = Store(cfg.state)
    store.add("Acme", "Staff Engineer", status="interviewing", applied="2026-10-02", location="Remote")
    store.track(ACME, follow_up=days(3))
    store.track("manual:acme:staff-engineer", follow_up=days(40))
    assert comps.view(cfg, store)["timing"] is None
    store.track(GLOBEX, follow_up=days(30))  # Acme counts by its soonest date, day 3
    assert comps.view(cfg, store)["timing"]["gap_days"] == 27
    store.close()


def test_the_notice_is_plain_json_for_the_tool_and_the_page(tracked):
    app = App(tracked)
    store = Store(config.load(tracked).state)
    store.track(ACME, follow_up=days(2))
    store.track(INITECH, follow_up=days(30))
    store.close()
    got = app.get_comps({})["timing"]
    assert got["earliest"]["company"] == "Acme" and got["latest"]["company"] == "Initech" and got["gap_days"] == 28
    json.dumps(got)
