"""The look before Prepare builds anything (stillopen.py): a closed job builds nothing, a job that can't be checked is
said so (never fetched from LinkedIn), and a recent look is enough. No network and no model."""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import cli, config, sources, stillopen, tailor
from jobwatch.store import Store

from .conftest import ASHBY
from .test_tailor import FakeKit

KEY = "ashby:initech:c1"
BOARD = "https://api.ashbyhq.com/posting-api/job-board/initech?includeCompensation=true"
PAGE = "https://careers.globex.example/jobs/platform-engineer"
NOTICE = "<h1>Platform Engineer</h1><p>Boulder, CO</p><p>No longer accepting applications</p>"


@pytest.fixture
def ctx(watchlist, web):
    cli.main(["-c", str(watchlist), "fetch"])
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    yield cfg, store, watchlist, web
    store.close()


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    def none(cfg, prompt):
        raise stillopen.NoModel("off")
    monkeypatch.setattr(stillopen, "ask", none)


def long_ago(store, key=KEY):
    """As if nothing had looked at the job for two days."""
    with store.db:
        store.db.execute("UPDATE jobs SET last_seen=? WHERE key=?",
                         ((datetime.now(UTC) - timedelta(days=2)).isoformat(), key))
        store.db.execute("DELETE FROM posting_open WHERE key=?", (key,))


def taken_down(web):
    web.responses[BOARD] = {"jobs": [{**ASHBY["jobs"][0], "id": "c9", "title": "Office Manager",
                                      "jobUrl": "https://jobs.ashbyhq.com/initech/c9"}]}


def test_a_board_that_listed_it_just_now_is_not_asked_again(ctx):
    cfg, store, _, web = ctx
    web.calls.clear()
    got = stillopen.check(cfg, store, KEY)
    assert (got["state"], got["cached"], web.calls) == ("open", True, [])


def test_a_live_look_finds_it_open_and_the_next_one_is_cached(ctx):
    cfg, store, _, web = ctx
    long_ago(store)
    web.calls.clear()
    assert stillopen.check(cfg, store, KEY)["cached"] is False and web.calls
    web.calls.clear()
    assert stillopen.check(cfg, store, KEY)["cached"] is True and web.calls == []


def test_tailor_builds_nothing_for_a_closed_job_unless_told_to(ctx, monkeypatch, capsys):
    _, store, watchlist, web = ctx
    built = []
    monkeypatch.setattr(tailor.shutil, "which", lambda name: "/bin/" + name.rsplit("/", 1)[-1])
    kit = FakeKit()
    monkeypatch.setattr(tailor.subprocess, "run", lambda argv, **kw: built.append(argv[1]) or kit(argv, **kw))
    long_ago(store)
    taken_down(web)
    with pytest.raises(SystemExit) as stop:
        cli.main(["-c", str(watchlist), "tailor", KEY])
    assert "no longer accepting applications (found closed" in str(stop.value) and "--anyway" in str(stop.value)
    assert built == [] and store.find(KEY)[1]["closed"]
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    got = mcp.tailor_resume(KEY)
    assert (got["built"], got["state"], built) == (False, "closed", [])
    cli.main(["-c", str(watchlist), "tailor", KEY, "--anyway"])
    assert "build" in built


def test_a_linkedin_job_is_never_read_and_the_persons_look_counts(ctx):
    cfg, store, _, web = ctx
    job = store.add("Hooli", "Data Engineer", url="https://www.linkedin.com/jobs/view/4000000001/", status="queued")
    read = []

    def page(url, *a, **kw):
        read.append(url)
        raise sources.NotFound(url)
    got = stillopen.check(cfg, store, job.key, get=web, page=page)
    assert got["state"] == "unknown" and got["url"] == job.url and "couldn't confirm" in got["say"]
    assert not any("linkedin.com" in u for u in read + web.calls)
    assert not store.find(job.key)[1]["closed"]
    stillopen.confirm(store, job.key)
    assert stillopen.check(cfg, store, job.key)["state"] == "open"
    stillopen.mark_closed(store, job.key)
    assert stillopen.check(cfg, store, job.key, get=web, page=page)["state"] == "closed"


def company_page(body):
    def page(url, *a, **kw):
        if url.endswith("/robots.txt"):
            return "User-agent: *\nAllow: /\n"
        return f"<html><body>{body}</body></html>"
    return page


def test_a_company_page_that_says_so_is_closed_by_the_pattern_with_no_model(ctx):
    cfg, store, _, web = ctx
    job = store.add("Globex", "Platform Engineer", url=PAGE, status="queued")
    got = stillopen.check(cfg, store, job.key, get=web, page=company_page(NOTICE))
    assert got["state"] == "closed" and store.find(job.key)[1]["closed"]


def test_the_models_judgement_of_the_page_comes_before_the_pattern(ctx, monkeypatch):
    cfg, store, _, web = ctx
    job = store.add("Globex", "Platform Engineer", url=PAGE, status="queued")
    said = "<p>Thanks for your interest, but we have stopped hiring for this one.</p>"
    monkeypatch.setattr(stillopen, "ask", lambda cfg, prompt: '{"closed": true}' if "stopped hiring" in prompt else "")
    assert stillopen.check(cfg, store, job.key, get=web, page=company_page(said))["state"] == "closed"


def test_a_page_that_says_nothing_either_way_is_unknown(ctx):
    cfg, store, _, web = ctx
    job = store.add("Globex", "Platform Engineer", url=PAGE, status="queued")
    got = stillopen.check(cfg, store, job.key, get=web, page=company_page("<p>Platform Engineer</p>"))
    assert got["state"] == "unknown" and not store.find(job.key)[1]["closed"]


def test_a_look_that_takes_too_long_is_unknown(ctx, monkeypatch):
    cfg, store, _, _ = ctx
    long_ago(store)
    hold = threading.Event()
    monkeypatch.setattr(stillopen, "TIMEOUT", 0.05)
    monkeypatch.setattr(stillopen, "_look", lambda *a: hold.wait(10))
    got = stillopen.check(cfg, store, KEY)
    hold.set()
    assert got["state"] == "unknown" and "didn't answer in time" in got["say"]


def test_an_application_already_sent_is_not_looked_at(ctx):
    cfg, store, _, web = ctx
    store.set_status([KEY], "applied", None)
    long_ago(store)
    web.calls.clear()
    assert stillopen.check(cfg, store, KEY)["state"] == "sent" and web.calls == []
