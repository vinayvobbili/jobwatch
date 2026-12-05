"""The cloud-credits flag (cloudcredits.py): when llm.order goes straight to the local model, when it asks the cloud
again, and what Check now says. Every model is a fake; all names and numbers are made up."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import agytext, chat, cli, cloudcredits, config, credit, watch
from jobwatch.store import Store

from .conftest import TOKEN, request
from .test_llm_order import CREDIT, ORDER, Fakes, ask, ordered, postings

NO_CREDIT = RuntimeError("Your credit balance is too low")
AGY_OUT = agytext.AgyFailed("agy's quota or rate limit (exit 1): quota reached")
AGY_OUT_2H = agytext.AgyFailed("agy's quota or rate limit (exit 1): quota reached. Resets in 2h0m0s.")
AGY = ("agy", "claude-sonnet-5-5-high")
CLAUDE = ("claude", "claude-sonnet-5-5")


def with_store(cfg, fn):
    store = Store(cfg.state)
    try:
        return fn(store)
    finally:
        store.close()


def state(cfg):
    return with_store(cfg, cloudcredits.read)


def held(cfg, step, after=timedelta(0)):
    return with_store(cfg, lambda s: cloudcredits.held(s, *step, now=datetime.now(UTC) + after))


@pytest.mark.smoke
def test_credit_trouble_turns_the_flag_off_calls_go_local_and_a_check_brings_the_cloud_back(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    fakes = Fakes(monkeypatch, claude=NO_CREDIT, agy=AGY_OUT)
    assert state(cfg)["value"] is True
    assert ask(cfg)[1] == "From here." and state(cfg)["value"] is False
    assert {p["why"] for p in state(cfg)["pools"].values()} == {"out of credit", "quota used up"}

    fakes.sent.clear()
    _, text, answered = ask(cfg)
    assert text == "From here." and set(fakes.sent) == {"local"}  # no cloud step is asked again and again
    assert all("cloud models are out" in why and "next check" in why for why in answered["skipped"])

    # Credit bought: Check now asks both whatever is kept, with a made-up question only, and counts Claude's cost
    fakes = Fakes(monkeypatch)
    got = with_store(cfg, lambda s: cloudcredits.check(cfg, s))
    assert got["available"] and [r["state"] for r in got["steps"]] == ["back", "back"]
    assert "ready" in fakes.sent["claude"] and "Initech" not in fakes.sent["claude"] + fakes.sent["agy"]
    assert with_store(cfg, lambda s: s.credit_spent(credit.today_eastern())[1]) > 0
    assert ask(cfg)[1] == "From Claude."


@pytest.mark.parametrize("claude, agy", [(chat.ChatUnavailable("Claude couldn't be reached"), AGY_OUT),
                                         (NO_CREDIT, agytext.AgyFailed("agy failed (exit 1): 503 from the server"))])
def test_a_network_blip_or_a_server_error_leaves_the_flag_alone(tmp_path, monkeypatch, claude, agy):
    cfg = ordered(tmp_path)
    Fakes(monkeypatch, claude=claude, agy=agy)
    assert ask(cfg)[1] == "From here." and state(cfg)["value"] is True


def test_a_step_with_a_known_return_time_is_tried_again_then_and_any_cloud_answer_turns_the_flag_on(tmp_path,
                                                                                                   monkeypatch):
    cfg = ordered(tmp_path)
    Fakes(monkeypatch, claude=NO_CREDIT, agy=AGY_OUT_2H)
    ask(cfg)
    assert held(cfg, AGY, timedelta(hours=1)) and not held(cfg, AGY, timedelta(hours=3))  # the reset the error named
    assert held(cfg, CLAUDE, timedelta(days=40))  # a dated credit has no day it comes back

    kept = state(cfg)
    kept["pools"]["agy_claude_gpt"]["until"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    with_store(cfg, lambda s: s.set_flag(cloudcredits.FLAG, kept))
    fakes = Fakes(monkeypatch)
    assert ask(cfg)[1] == "From agy." and "claude" not in fakes.sent and state(cfg)["value"] is True


def test_a_daily_cap_lifts_at_midnight_eastern_and_a_monthly_credit_at_its_renewal(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    spend = {"model": "claude-sonnet-5-5", "input_tokens": 3_000_000}  # $6 against the day's $5
    with_store(cfg, lambda s: credit.record(s, spend))
    Fakes(monkeypatch, agy=AGY_OUT)
    ask(cfg)
    assert state(cfg)["pools"]["claude_api"]["until"] == credit.next_midnight().astimezone(UTC).isoformat()

    monthly = tmp_path / "monthly"
    monthly.mkdir()
    cfg = ordered(monthly)
    _rewrite(monthly, "total_usd: 50", "monthly_usd: 50")
    cfg = config.load(_rewrite(monthly, "until 2099-01-01", "monthly 15"))
    Fakes(monkeypatch, claude=NO_CREDIT, agy=AGY_OUT)
    ask(cfg)
    back = credit.renewal("claude:claude-sonnet-5-5 monthly 15")
    assert state(cfg)["pools"]["claude_api"]["until"] == back.astimezone(UTC).isoformat()


def _rewrite(folder, old, new):
    path = folder / "jobwatch.yaml"
    path.write_text(path.read_text().replace(old, new))
    return path


def test_check_names_jobwatchs_own_cap_and_clears_a_total_cap_pause_once_there_is_room(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    spend = {"model": "claude-sonnet-5-5", "input_tokens": 30_000_000}  # $60 against $50 in all
    with_store(cfg, lambda s: (credit.record(s, spend), watch.hold_credit(cfg, s, cfg.score_fallback[0])))
    fakes = Fakes(monkeypatch, agy=AGY_OUT)
    got = with_store(cfg, lambda s: cloudcredits.check(cfg, s))["steps"]
    assert got[0]["state"] == "held" and "scoring.credit.total_usd" in got[0]["why"]
    assert "A top-up doesn't raise jobwatch's caps" in got[0]["why"] and "claude" not in fakes.sent
    assert got[1]["state"] == "out" and "quota" in got[1]["why"]

    cfg = config.load(_rewrite(tmp_path, "daily_usd: 5, total_usd: 50", "daily_usd: 500, total_usd: 500"))
    with_store(cfg, lambda s: watch.hold_step(s, "agy:claude-sonnet-5-5-high",
                                              datetime.now(UTC) + timedelta(days=1)))
    fakes = Fakes(monkeypatch)
    got = with_store(cfg, lambda s: cloudcredits.check(cfg, s))["steps"]
    assert got[0]["state"] == "back" and "pool:claude_api" not in with_store(cfg, lambda s: s.scorers_down())
    assert got[1]["state"] == "held" and "scorers --resume" in got[1]["why"] and "agy" not in fakes.sent

    cfg = config.load(_rewrite(tmp_path, "until 2099-01-01", "until 2020-01-01"))
    got = with_store(cfg, lambda s: cloudcredits.check(cfg, s))["steps"]
    assert got[0]["state"] == "held" and "end date" in got[0]["why"] and "until 2020-01-01" in got[0]["why"]


def test_the_daily_check_is_due_at_eight_only_while_out(tmp_path, monkeypatch):
    cfg = ordered(tmp_path)
    assert not with_store(cfg, lambda s: cloudcredits.due(cfg, s, datetime.now(UTC) + timedelta(days=3)))
    Fakes(monkeypatch, claude=NO_CREDIT, agy=AGY_OUT)
    ask(cfg)
    at = cloudcredits.next_check(state(cfg))
    assert (at.hour, at.minute) == (8, 0) and timedelta(0) < at - datetime.now(UTC) <= timedelta(hours=25)
    assert not with_store(cfg, lambda s: cloudcredits.due(cfg, s, at - timedelta(minutes=1)))
    assert with_store(cfg, lambda s: cloudcredits.due(cfg, s, at + timedelta(days=2)))  # slept through: still due
    with_store(cfg, lambda s: cloudcredits.check(cfg, s, now=at))
    assert state(cfg)["value"] is False and cloudcredits.next_check(state(cfg)) > at


def test_fit_scores_turn_the_flag_off_skip_the_cloud_and_are_offered_for_rescoring_once_it_is_back(tmp_path,
                                                                                                  monkeypatch):
    cfg = ordered(tmp_path)
    jobs = postings(tmp_path, cfg)
    calls, out = [], {"claude": "out of credit", "agy": "agy's quota or rate limit: quota reached"}

    def fake(jobs, resume, backend, cache_dir, **kwargs):
        calls.append(backend)
        if backend in out:
            raise watch.ScoringUnavailable(out[backend])
        return {j.key: {"score": 70, "scored_by": f"{backend}:made-up"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    with_store(cfg, lambda s: watch.score_with_fallback(cfg, s, jobs))
    assert calls == ["claude", "agy", "local"] and state(cfg)["value"] is False

    with_store(cfg, lambda s: [s.clear_scorer_down(p) for p in s.scorers_down()])  # the hour's pauses over
    calls.clear()
    with_store(cfg, lambda s: watch.score_with_fallback(cfg, s, jobs))
    assert calls == ["local"]

    out.clear()
    Fakes(monkeypatch)
    with_store(cfg, lambda s: cloudcredits.check(cfg, s))
    calls.clear()
    with_store(cfg, lambda s: watch.score_with_fallback(cfg, s, jobs))  # the very next score, nothing restarted
    assert calls == ["claude"] and state(cfg)["value"] is True


def test_without_an_order_nothing_changes(tmp_path):
    cfg = ordered(tmp_path, extra="", never=False)
    assert not cloudcredits.applies(cfg) and with_store(cfg, lambda s: cloudcredits.status(cfg, s))["ordered"] is False
    with pytest.raises(SystemExit, match=r"llm\.order"):
        cli.main(["-c", str(tmp_path / "jobwatch.yaml"), "cloud-check"])


def test_the_command_and_the_page_check_now_and_rescore_only_when_asked(watchlist, server, monkeypatch, capsys):
    watchlist.write_text(watchlist.read_text() + CREDIT + ORDER)
    cfg = config.load(watchlist)
    Fakes(monkeypatch, claude=NO_CREDIT, agy=AGY_OUT)
    ask(cfg)
    ok = {"X-Jobwatch-Token": TOKEN}
    got = json.loads(request(server, "GET", "/api/cloud", headers=ok)[1])
    assert got["ordered"] and not got["available"] and got["next_check"]
    assert request(server, "POST", "/api/cloud/rescore", {}, headers=ok)[0] == 409

    marked = []
    monkeypatch.setattr(cloudcredits, "local_scored", lambda c, s: [None, None])
    monkeypatch.setattr(cloudcredits, "mark_local_scored", lambda c, s: marked.append(1) or 2)
    Fakes(monkeypatch)
    got = json.loads(request(server, "POST", "/api/cloud/check", {}, headers=ok)[1])
    assert got["available"] and got["local_scored"] == 2 and not marked
    assert got["result"][0]["line"].startswith("Claude (") and got["result"][0]["line"].endswith("back: it answered")
    assert json.loads(request(server, "POST", "/api/cloud/rescore", {}, headers=ok)[1])["marked"] == 2

    cli.main(["-c", str(watchlist), "cloud-check"])
    said = capsys.readouterr().out
    assert "back: it answered" in said and "Cloud models: available." in said and "--rescore-local" in said
