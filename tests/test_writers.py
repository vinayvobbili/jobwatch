"""Settings' "Which model writes what" (writers.py, GET /api/writers): each task's writers from the watchlist, the
pauses and the credit's ledger. No model is called."""

import json
from datetime import UTC, date, datetime

import pytest
import yaml

from jobwatch import config, writers
from jobwatch.store import Store
from jobwatch.web import App

NOW = datetime(2026, 3, 16, 15, tzinfo=UTC)
SCORING = {"backend": "agy", "model": "made-up-sonnet", "context": "resume_facts", "keychain": "made-up-item",
           "fallback": ["claude:claude-sonnet-5-5 until 2026-04-01", "local"],
           "credit": {"daily_usd": 4, "total_usd": 60}}


def load(tmp_path, **raw):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({"companies": [], "state": "state.db", **raw}))
    return config.load(path)


def tasks(cfg, store, now=NOW):
    return {t["id"]: t for t in writers.overview(cfg, store, now)["tasks"]}


def kinds(task):
    return [s["kind"] for s in task["steps"]]


@pytest.fixture(autouse=True)
def no_resume_kit(tmp_path, monkeypatch):
    monkeypatch.delenv("RESUME_KIT_BACKEND", raising=False)


def test_the_drafts_chain_follows_the_watchlist_and_says_what_leaves(tmp_path):
    cfg = load(tmp_path, scoring=SCORING, reply={"followup_agy": True})
    store = Store(cfg.state)
    got = tasks(cfg, store)
    assert kinds(got["followup"]) == ["claude", "agy", "local"]
    assert kinds(got["contact"]) == ["claude", "agy", "local", "template"]
    assert got["followup"]["steps"][0]["note"] == "on the credit, until Apr 1"
    assert got["followup"]["steps"][1]["model"] == "made-up-sonnet"
    assert "the person's first name" in got["followup"]["sends"]
    assert any("what they are to the job" in f for f in got["contact"]["sends"])
    assert kinds(got["fit"]) == ["claude", "agy", "local"]
    assert "your profile's confirmed facts" in got["fit"]["sends"]
    assert "made-up-item" not in json.dumps(writers.overview(cfg, store, NOW))  # no key, nor where it is kept
    store.close()


def test_local_settings_say_nothing_leaves(tmp_path):
    cfg = load(tmp_path, reply={"followup": "local"})
    store = Store(cfg.state)
    got = tasks(cfg, store)
    for name in ("followup", "chat", "prep", "mock", "answers", "titles", "cover", "reply", "stories"):
        assert kinds(got[name]) == ["local"] and got[name]["sends"] == [], name
    assert writers.overview(cfg, store, NOW)["credit"] == []
    store.close()


def test_chat_and_replies_on_claude_are_shown_as_leaving(tmp_path):
    cfg = load(tmp_path, chat={"backend": "claude"}, reply={"backend": "chat", "followup": "local"})
    store = Store(cfg.state)
    got = tasks(cfg, store)
    for name in ("chat", "prep", "mock", "answers", "titles", "cover", "reply"):
        assert kinds(got[name]) == ["claude"] and got[name]["sends"], name
    assert kinds(got["stories"]) == ["local"] and kinds(got["followup"]) == ["local"]
    store.close()


def test_the_credit_shows_the_ledger_against_its_caps_and_skips_a_spent_one(tmp_path):
    cfg = load(tmp_path, scoring=SCORING)
    store = Store(cfg.state)
    store.add_credit_spend(date(2026, 3, 16), "claude-sonnet-5-5", 1, 0, 0, 0, 0, 5.25)
    got = writers.overview(cfg, store, NOW)
    [money] = got["credit"]
    assert (money["spent_total"], money["spent_today"], money["total_cap"], money["daily_cap"]) == (5.25, 5.25, 60, 4)
    assert money["ends"] == "Apr 1" and money["days_left"] == 16 and "daily cap" in money["skipped"]
    assert "daily cap" in tasks(cfg, store)["followup"]["steps"][0]["off"]
    store.close()


def test_the_resume_chain_is_read_as_resume_kit_reads_it(tmp_path):
    assert writers.resume_chain(tmp_path, now=NOW) == []  # no settings: resume-kit's own default
    (tmp_path / "jobwatch.yaml").write_text(yaml.safe_dump({"scoring": SCORING}))
    assert writers.resume_chain(tmp_path, now=NOW) == ["claude:claude-sonnet-5-5 until 2026-04-01",
                                                       "agy:made-up-sonnet", "local"]
    later = datetime(2026, 4, 2, 15, tzinfo=UTC)
    assert writers.resume_chain(tmp_path, now=later) == ["agy:made-up-sonnet", "local"]
    assert writers.resume_chain(tmp_path, "local,claude", NOW) == ["local"]


def test_the_page_endpoint_serves_it(tmp_path):
    cfg = load(tmp_path, scoring=SCORING)
    got = App(cfg.path).get_writers({})
    assert {t["id"] for t in got["tasks"]} >= {"fit", "resume", "followup", "contact", "chat", "cover", "reply"}
    assert got["credit"][0]["total_cap"] == 60
