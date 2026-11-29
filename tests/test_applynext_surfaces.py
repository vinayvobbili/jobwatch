"""Apply next where it is read (applynext.py has its own tests): `jobwatch queue`, the MCP tool list_queued_jobs and the
page's /api/queue give the same order and the same reason lines. Made-up boards (conftest)."""

import json

import pytest

from jobwatch import applynext, cli, config
from jobwatch.store import Store

from .conftest import TOKEN, request

KEYS = ["aaaa-1111", "c1", "101"]  # Globex's ML Engineer (10 days), Initech's Staff Data Engineer (today), Acme's (3)
ORDER = ["ashby:initech:c1", "greenhouse:acme:101", "lever:globex:aaaa-1111"]


@pytest.fixture
def queued(watchlist, web):
    watchlist.write_text(watchlist.read_text() + "pay: {floor: 180000}\n")
    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "queue", *KEYS])
    return watchlist


def hold(watchlist, key, note):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    store.add_note(key, note)
    store.close()


def test_the_command_lists_the_top_then_every_job_in_that_order_then_not_now(queued, tmp_path):
    hold(queued, "lever:globex:aaaa-1111", "Out of the queue: Globex takes 2 applications per 60 days.")
    out = tmp_path / "queue.md"
    cli.main(["-c", str(queued), "queue", "-o", str(out)])
    text = out.read_text()
    top = text.split("## Apply next")[1].split("## In that order")[0]
    assert top.splitlines()[4].startswith("1. Staff Data Engineer, Initech: Posted today; pay above your floor")
    assert top.splitlines()[5].startswith("2. Senior Software Engineer, Platform, Acme: Posted 3 days ago")
    assert "Globex" not in top
    ranked = text.split("## In that order")[1].split("## Not now")[0]
    assert ranked.index("**Apply next, no. 1:**") < ranked.index("**Apply next, no. 2:**")
    assert "**Not now:** On hold: Out of the queue: Globex takes 2 applications per 60 days." in text
    assert "## Not now (1)" in text


def test_the_empty_queue_says_so(watchlist, tmp_path, capsys):
    cli.main(["-c", str(watchlist), "queue"])
    assert "The queue is empty" in capsys.readouterr().out


def test_the_mcp_tool_gives_the_same_order_with_each_reason(queued, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(queued))
    got = mcp.list_queued_jobs()
    assert [q["key"] for q in got] == ORDER
    first = got[0]["apply_next"]
    assert first["rank"] == 1 and first["line"].startswith("Posted today; pay above your floor")
    assert [r["rule"] for r in first["reasons"]][:2] == ["fresh", "pay"]
    assert [q["apply_next"]["rank"] for q in got] == [1, 2, 3]
    assert "order" in mcp.list_queued_jobs.__doc__


def test_the_mcp_tool_ends_with_the_jobs_that_are_not_now(queued, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(queued))
    hold(queued, "ashby:initech:c1", "2026-11-02: Out of the queue until January")
    got = mcp.list_queued_jobs()
    assert [q["key"] for q in got] == ["greenhouse:acme:101", "lever:globex:aaaa-1111", "ashby:initech:c1"]
    assert got[-1]["apply_next"]["rank"] is None
    assert got[-1]["apply_next"]["not_now"] == "On hold: Out of the queue until January"


def test_the_page_gets_each_jobs_place_and_the_same_line(queued, server):
    ok = {"X-Jobwatch-Token": TOKEN}
    status, data = request(server, "GET", "/api/queue?part=list", headers=ok)
    assert status == 200
    said = {c["key"]: c["apply_next"] for c in json.loads(data)}
    assert [k for k, v in sorted(said.items(), key=lambda kv: kv[1]["rank"])] == ORDER
    assert said["ashby:initech:c1"]["line"].startswith("Posted today; pay above your floor")
    status, data = request(server, "GET", "/api/queue?part=extra", headers=ok)
    assert status == 200 and "apply_next" not in next(iter(json.loads(data).values()))  # the slow part has none
    status, data = request(server, "GET", "/api/queue", headers=ok)
    assert [c["apply_next"]["rank"] for c in json.loads(data)] and "apply_next" in json.loads(data)[0]


def test_the_page_gets_the_rules_in_plain_words_from_the_apps_own_numbers(queued, server):
    status, data = request(server, "GET", "/api/apply-next/rules", headers={"X-Jobwatch-Token": TOKEN})
    assert status == 200
    got = json.loads(data)
    assert got == applynext.rules(config.load(queued)).to_dict()
    assert len(got["steps"]) == 9 and "365 days" in got["steps"][0]
    assert [s["heading"] for s in got["sections"]] == ["Held back, and postings to check", "Not now",
                                                       "An order, not a go"]


def test_nothing_changes_who_is_queued_or_any_status(queued, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(queued))
    cfg = config.load(queued)
    store = Store(cfg.state)
    before = {j.key: r["status"] for j, r in store.jobs(("queued",))}
    store.close()
    mcp.list_queued_jobs()
    store = Store(cfg.state)
    assert {j.key: r["status"] for j, r in store.jobs(("queued",))} == before and len(before) == 3
    store.close()
