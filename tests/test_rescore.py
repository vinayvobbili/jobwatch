"""Score one job again when asked, with a model picked from a list (the scoring chain first), in the background;
the new score reaches the page as a Server-Sent Event on /events."""

import http.client
import threading
from dataclasses import replace
from datetime import date

import pytest
import yaml

from jobwatch import ai, scorestats, watch
from jobwatch.web import ApiError, App, serve

from .conftest import TOKEN

FIT = {"score": 70, "must_haves_met": 2, "must_haves_total": 3, "gaps": [], "summary": ""}
KEY = "ashby:initech:c1"
AGY = [("claude-sonnet-5-5-medium", "Claude Sonnet 5.5 (Medium)"), ("gemini-3.8-flash-medium", "Gemini 3.8 Flash"),
       ("gemini-4-argon-medium", "Gemini 4 Argon (Medium)")]


@pytest.fixture
def app(watchlist, web, monkeypatch):
    """The page's App with a resume, agy's Sonnet first, then agy's Flash, then the local model; every backend
    ready, and a stand-in shortlist-ai that scores 70 (or fails a job in `fail`) and says who scored it."""
    (watchlist.parent / "cv.md").write_text("Python, LLMs, RAG")
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "resume": "cv.md", "scoring": {
        "backend": "agy", "model": "claude-sonnet-5-5-medium", "auto": False,
        "fallback": ["agy:gemini-3.8-flash-medium", "local"]}}))
    monkeypatch.setattr(ai, "status", lambda *a: {b: {"ready": True} for b in ("claude", "agy", "local")})
    monkeypatch.setattr(ai, "agy_models", lambda: AGY)
    monkeypatch.setattr(scorestats, "default_model", lambda b: {"claude": "claude-sonnet-5-5",
                                                               "local": "mlx-community/Qwen", "agy": AGY[0][0]}[b])
    calls, fail = [], set()

    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        calls.append((backend, model))
        return ({j.key: {**FIT, "scored_by": f"{backend}:{model}"} for j in jobs if j.key not in fail},
                {j.key: "model said no" for j in jobs if j.key in fail})
    monkeypatch.setattr(watch, "score_jobs", fake)
    a = App(watchlist)
    a.post_fetch({})
    a.calls, a.fail = calls, fail
    return a


def test_agys_models_are_read_from_its_list_and_kept_a_while(monkeypatch):
    from types import SimpleNamespace
    asked = []
    out = "Fetching available models...\nalpha-1-medium\tAlpha 1 (Medium)\n--bad\tNope\nbeta-2.5-low\tBeta 2.5 (Low)\n"
    monkeypatch.setattr(ai, "_AGY_MODELS", (0.0, []))
    monkeypatch.setattr(ai, "find_agy", lambda: "/bin/agy")
    monkeypatch.setattr(ai.subprocess, "run", lambda argv, **kw: asked.append(argv) or SimpleNamespace(stdout=out))
    want = [("alpha-1-medium", "Alpha 1 (Medium)"), ("beta-2.5-low", "Beta 2.5 (Low)")]
    assert ai.agy_models() == want and ai.agy_models() == want
    assert asked == [["/bin/agy", "models"]]  # once: kept for AGY_MODELS_FOR


def test_the_choices_are_the_scoring_chain_first_then_the_other_models(app):
    d = app.get_rescore({"key": [KEY]})
    assert [(c["backend"], c["model"], c["role"]) for c in d["choices"]] == [
        ("agy", "claude-sonnet-5-5-medium", "main"), ("agy", "gemini-3.8-flash-medium", "fallback"),
        ("local", "mlx-community/Qwen", "fallback"), ("agy", "gemini-4-argon-medium", ""),
        ("claude", "claude-sonnet-5-5", "")]
    assert d["choices"][1]["name"] == "Gemini 3.8 Flash" and d["choices"][4]["cost"] == "billed per job"
    assert (d["scored_by"], d["running"]) == ("", False)


@pytest.mark.parametrize("until, first", [("2099-01-01", ("claude", "claude-sonnet-5-5", "main")),
                                          ("2020-01-01", ("agy", "claude-sonnet-5-5-medium", "main"))])
def test_a_dated_claude_entry_is_offered_first_until_its_day_comes(app, watchlist, until, first):
    raw = yaml.safe_load(watchlist.read_text())
    chain = {**raw["scoring"], "fallback": [f"claude:claude-sonnet-5-5 until {until}", "agy:gemini-3.8-flash-medium"]}
    watchlist.write_text(yaml.safe_dump({**raw, "scoring": chain}))
    choices = app.get_rescore({"key": [KEY]})["choices"]
    assert (choices[0]["backend"], choices[0]["model"], choices[0]["role"]) == first
    claude = next(c for c in choices if c["backend"] == "claude")
    assert bool(claude["paused"]) is (until < "2026")  # an ended credit is listed, never picked


def test_the_local_model_stays_on_the_list_when_the_chain_leaves_it_out(app, watchlist):
    raw = yaml.safe_load(watchlist.read_text())
    chain = {**raw["scoring"], "fallback": ["agy:gemini-3.8-flash-medium"]}
    watchlist.write_text(yaml.safe_dump({**raw, "scoring": chain}))
    local = [c for c in app.get_rescore({"key": [KEY]})["choices"] if c["backend"] == "local"]
    assert [(c["model"], c["role"], c["ready"]) for c in local] == [("mlx-community/Qwen", "", True)]
    heard = app.events.subscribe()
    assert app.post_rescore({"key": KEY, "backend": "local", "model": "mlx-community/Qwen"})["started"] is True
    kind, data = heard.get(timeout=10)
    assert (kind, data["fit"]["scored_by"]) == ("score", "local:mlx-community/Qwen")
    assert app.calls == [("local", "mlx-community/Qwen")]


def test_a_rescore_runs_in_the_background_and_its_score_comes_as_an_event(app):
    heard = app.events.subscribe()
    started = app.post_rescore({"key": KEY, "backend": "agy", "model": "gemini-4-argon-medium"})
    assert started["started"] is True
    kind, data = heard.get(timeout=10)
    assert (kind, data["key"], data["fit"]["score"]) == ("score", KEY, 70)
    assert data["fit"]["scored_by"] == "agy:gemini-4-argon-medium" and KEY in data["keys"]
    assert app.calls == [("agy", "gemini-4-argon-medium")]  # that model only: no fallback
    assert app.get_rescore({"key": [KEY]})["scored_by"] == "agy:gemini-4-argon-medium"
    assert KEY not in app.rescoring


def test_only_a_model_offered_can_be_asked_for(app):
    with pytest.raises(ApiError, match="pick one of the models offered"):
        app.post_rescore({"key": KEY, "backend": "agy", "model": "--dangerously-skip-permissions"})
    assert app.calls == []


def test_a_failed_rescore_says_why_and_who_was_asked_as_an_event(app):
    heard = app.events.subscribe()
    app.fail.add(KEY)
    app.post_rescore({"key": KEY, "backend": "local", "model": "mlx-community/Qwen"})
    kind, data = heard.get(timeout=10)
    assert (kind, data) == ("score-failed", {"key": KEY, "error": "Qwen (local) failed: model said no",
                                             "asked": "Qwen (local)", "why": "model said no"})
    assert app.calls == [("local", "mlx-community/Qwen")]  # that one only: no fallback


def test_the_event_stream_needs_the_token_and_carries_what_is_published(watchlist, web, popped):
    watchlist.write_text(watchlist.read_text() + "fetch_every: off\n")   # no scheduled check (and morning digest)
    srv = serve(watchlist, port=0, open_browser=False, token=TOKEN)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/events?t=wrong", headers={"Host": f"127.0.0.1:{port}"})
        assert conn.getresponse().status == 403
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", f"/events?t={TOKEN}", headers={"Host": f"127.0.0.1:{port}"})
        r = conn.getresponse()
        assert r.status == 200 and r.getheader("Content-Type").startswith("text/event-stream")
        assert r.fp.readline() == b"retry: 3000\n"
        r.fp.readline()
        srv.app.events.publish("score", {"key": KEY, "fit": FIT})
        assert r.fp.readline() == b"event: score\n"
        assert r.fp.readline().startswith(b'data: {"key": "ashby:initech:c1"')
        conn.close()
    finally:
        srv.app.refresher.stop(10)
        srv.shutdown()
        srv.server_close()


CREDIT = ("BadRequestError: Error code: 400 - {'type': 'error', 'error': {'type': 'invalid_request_error', "
          "'message': 'Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing'}}")


class APITimeoutError(Exception):
    """Named like the anthropic SDK's: a call that got no answer in time."""


def _old_score(app) -> dict:
    """KEY with a score made earlier by agy's Flash, the one a failed Score again must leave in place."""
    fit = {**FIT, "score": 64, "scored_by": "agy:gemini-3.8-flash-medium"}

    def save(cfg, store):
        store.save_score(KEY, watch.resume_id(cfg.resume, cfg.prompts, cfg.context_id), fit)
    app._with_store(save)
    return fit


def _score_row(app) -> dict:
    return app._with_store(lambda cfg, store: store.activity(kind="score")[0])


def _claude_says(app, monkeypatch, said):
    """Claude answers every job with `said` (an error text, or an exception to raise); the others score 70."""
    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        app.calls.append((backend, model))
        if backend != "claude":
            return {j.key: {**FIT, "scored_by": f"{backend}:{model}"} for j in jobs}, {}
        if isinstance(said, Exception):
            raise said
        return {}, {j.key: said for j in jobs}
    monkeypatch.setattr(watch, "score_jobs", fake)


def test_a_pick_out_of_credit_is_not_handed_to_another_scorer_and_the_old_score_stays(app, monkeypatch):
    """The person picked Claude's API: out of credit, the job is not scored by the chain behind their back. The
    event says what failed (for the page to offer Try again or another model), the score it had stays, and the
    Activity row says why and that nothing else was tried."""
    old = _old_score(app)
    _claude_says(app, monkeypatch, CREDIT)
    heard = app.events.subscribe()
    app.post_rescore({"key": KEY, "backend": "claude", "model": "claude-sonnet-5-5"})
    kind, data = heard.get(timeout=10)
    assert (kind, data["asked"]) == ("score-failed", "claude-sonnet-5-5 (Claude API)")
    assert data["error"] == ("claude-sonnet-5-5 (Claude API) failed: out of credit (no reset time given, so tried "
                             "again in an hour)")
    assert app.calls == [("claude", "claude-sonnet-5-5")]  # one try, and nothing else
    assert app.get_rescore({"key": [KEY]})["scored_by"] == old["scored_by"]
    row = _score_row(app)
    assert row["text"].startswith("Failed: ") and "credit balance is too low" in row["text"] and row["by"] == "rescore"
    assert row["detail"] == [watch.asked_line("claude-sonnet-5-5 (Claude API)")]


def test_a_pick_that_times_out_fails_in_plain_words_with_no_fallback(app, monkeypatch):
    """A call that got no answer (the anthropic SDK's APITimeoutError, raised out of the run): no other scorer, the old
    score stays, and the Activity row, which the run itself never got to write, says why."""
    old = _old_score(app)
    _claude_says(app, monkeypatch, APITimeoutError("Request timed out or interrupted. This could be due to a network "
                                                   "timeout, dropped connection, or request cancellation."))
    heard = app.events.subscribe()
    app.post_rescore({"key": KEY, "backend": "claude", "model": "claude-sonnet-5-5"})
    kind, data = heard.get(timeout=10)
    assert kind == "score-failed"
    assert data["error"] == "claude-sonnet-5-5 (Claude API) failed: no answer within 120 s (timed out)"
    assert app.calls == [("claude", "claude-sonnet-5-5")]
    assert app.get_rescore({"key": [KEY]})["scored_by"] == old["scored_by"]
    row = _score_row(app)
    assert row["text"] == ("Failed: Initech: " + app._with_store(lambda cfg, store: store.find(KEY)[0].title)
                           + ": claude-sonnet-5-5 (Claude API) failed: no answer within 120 s (timed out)")
    assert (row["ok"], row["by"], [j["key"] for j in row["jobs"]]) == (False, "rescore", [KEY])
    assert row["detail"] == [watch.asked_line("claude-sonnet-5-5 (Claude API)")]
    assert KEY not in app.rescoring and KEY not in app.rescore_runs


def test_a_pick_that_scores_needs_no_note_and_no_other_scorer(app, monkeypatch):
    _old_score(app)
    _claude_says(app, monkeypatch, "unused")
    monkeypatch.setattr(watch, "score_jobs", lambda jobs, resume, backend, cache_dir, model="", **kw: (
        app.calls.append((backend, model)) or ({j.key: {**FIT, "score": 81, "scored_by": f"{backend}:{model}"}
                                                for j in jobs}, {})))
    heard = app.events.subscribe()
    app.post_rescore({"key": KEY, "backend": "claude", "model": "claude-sonnet-5-5"})
    kind, data = heard.get(timeout=10)
    assert (kind, data["fit"]["score"], data["fit"]["scored_by"], data["note"]) == (
        "score", 81, "claude:claude-sonnet-5-5", "")
    assert app.calls == [("claude", "claude-sonnet-5-5")]
    assert _score_row(app)["detail"] == []


def test_a_paused_model_is_shown_as_paused_and_refused_before_any_call(app):
    """agy's Sonnet out of quota (paused until its reset): the dialog says so on its row, and asking for it anyway is
    refused at once, with no call and no thread, so the person picks another model."""
    from datetime import UTC, datetime
    until = datetime(2099, 12, 1, 22, tzinfo=UTC)
    app._with_store(lambda cfg, store: store.set_scorer_down(watch.pool_id("agy_claude_gpt"), "out of quota", until))
    choices = {(c["backend"], c["model"]): c["paused"] for c in app.get_rescore({"key": [KEY]})["choices"]}
    assert choices[("agy", "claude-sonnet-5-5-medium")] == f"paused until {watch.pause_end(until.isoformat())}: " \
                                                           "out of quota"
    assert choices[("agy", "gemini-3.8-flash-medium")] == "" and choices[("claude", "claude-sonnet-5-5")] == ""
    with pytest.raises(ApiError, match=r"claude-sonnet-5-5-medium \(agy\) can't score now \(paused until .*out of "
                                       r"quota\)\. Pick another model\.") as e:
        app.post_rescore({"key": KEY, "backend": "agy", "model": "claude-sonnet-5-5-medium"})
    assert e.value.status == 409 and app.calls == [] and KEY not in app.rescoring


CREDIT_CHAIN = {"backend": "agy", "model": "claude-sonnet-5-5-medium", "auto": False,
                "fallback": ["claude:claude-sonnet-5-5 until 2099-12-20", "agy:gemini-3.8-flash-medium"],
                "credit": {"daily_usd": 5, "total_usd": 85}}


def test_a_pick_of_the_credit_steps_model_keeps_its_spend_in_the_credit_ledger_and_its_caps(app, watchlist,
                                                                                           monkeypatch):
    """Claude's API as a dated credit step (scores first until a day, with spend caps): Score again on it counts
    what it cost toward the caps, as when it scores first, and once a cap is reached it can't be picked."""
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "scoring": CREDIT_CHAIN}))
    from jobwatch import score

    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        app.calls.append((backend, model))
        score._USAGE_SINK.get()({"backend": "claude", "model": model, "batch": False, "jobs": len(jobs),
                                 "input_tokens": 0, "output_tokens": 300_000})  # $3 at Sonnet's list price
        return {j.key: {**FIT, "scored_by": f"{backend}:{model}"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    heard = app.events.subscribe()
    app.post_rescore({"key": KEY, "backend": "claude", "model": "claude-sonnet-5-5"})
    assert heard.get(timeout=10)[0] == "score"
    day, total = app._with_store(lambda cfg, store: store.credit_spent(watch.credit.today_eastern()))
    assert day == total > 0
    app.post_rescore({"key": KEY, "backend": "claude", "model": "claude-sonnet-5-5"})
    assert heard.get(timeout=10)[0] == "score"  # $6 now: past the $5 a day
    paused = {(c["backend"], c["model"]): c["paused"] for c in app.get_rescore({"key": [KEY]})["choices"]}
    assert "daily cap" in paused[("claude", "claude-sonnet-5-5")]
    with pytest.raises(ApiError, match="can't score now"):
        app.post_rescore({"key": KEY, "backend": "claude", "model": "claude-sonnet-5-5"})
    assert app.calls == [("claude", "claude-sonnet-5-5")] * 2


def test_the_dialog_hears_which_model_is_running_and_since_when(app, monkeypatch):
    """While a Score again runs, the dialog opened again shows it running (its model and since when), not the list."""
    release, started = threading.Event(), threading.Event()

    def slow(jobs, resume, backend, cache_dir, model="", **kw):
        started.set()
        release.wait(10)
        return {j.key: {**FIT, "scored_by": f"{backend}:{model}"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", slow)
    heard = app.events.subscribe()
    app.post_rescore({"key": KEY, "backend": "agy", "model": "gemini-4-argon-medium"})
    assert started.wait(10)
    d = app.get_rescore({"key": [KEY]})
    assert d["running"] is True and d["timeout"] == 120
    assert (d["run"]["backend"], d["run"]["model"]) == ("agy", "gemini-4-argon-medium") and d["run"]["since"] > 0
    release.set()
    assert heard.get(timeout=10)[0] == "score"
    assert app.get_rescore({"key": [KEY]})["run"] is None


def test_a_posting_text_with_no_requirements_is_read_again_and_scored(app, monkeypatch):
    """A text kept from a page read while it was only partly served (the company's boilerplate) has nothing to
    score: the posting is read again, the fuller text replaces it, and the job is scored."""
    texts = []

    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        texts.append(jobs[0].description)
        if "Requirements" not in jobs[0].description:
            return {}, {j.key: "ValueError: The job description produced no requirements." for j in jobs}
        return {j.key: {**FIT, "scored_by": f"{backend}:{model}"} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    job = app._with_store(lambda cfg, store: store.find(KEY)[0])
    assert "Requirements" not in job.description
    full = replace(job, description="Requirements: Python, LLMs, RAG and a lot more than the boilerplate")
    monkeypatch.setattr(watch.sources, "posting", lambda url, get=None, hosts=(): full)
    heard = app.events.subscribe()
    app.post_rescore({"key": KEY, "backend": "agy", "model": "gemini-4-argon-medium"})
    kind, data = heard.get(timeout=10)
    assert kind == "score", data
    assert data["fit"]["score"] == 70
    assert "Requirements" not in texts[0] and "Requirements" in texts[1]
    assert "Requirements" in app._with_store(lambda cfg, store: store.find(KEY)[0]).description


# -- Read posting scores its job at once

PAGE = {"linkedin": "4000000003", "company": "Umbrella", "title": "Platform Engineer",
        "page_url": "https://careers.umbrella.example/jobs/42", "text": "Requirements: Python, LLMs, RAG"}


def _queued(app) -> str:
    """A job from an alert, queued, with no posting text yet."""
    return app.post_add({"company": "Umbrella, Inc.", "title": "Platform Engineer", "status": "queued"})["key"]


@pytest.fixture
def scored(app, monkeypatch):
    """The keys each call of the stand-in scorer was given."""
    asked, inner = [], watch.score_jobs
    monkeypatch.setattr(watch, "score_jobs", lambda jobs, *a, **kw: asked.append([j.key for j in jobs]) or
                        inner(jobs, *a, **kw))
    return asked


def test_reading_a_posting_scores_that_job_though_scoring_auto_is_off(app, scored):
    key = _queued(app)
    heard = app.events.subscribe()
    got = app.ext_posting(PAGE)
    assert got["key"] == key and got["has_text"] and got["saved"] and got["scoring"] is True
    kind, data = heard.get(timeout=10)
    assert (kind, data["key"], data["fit"]["score"]) == ("score", key, 70)
    assert data["fit"]["scored_by"] == "agy:claude-sonnet-5-5-medium"  # scoring.backend, the first of the chain
    assert scored == [[key]]  # that job alone, not the rest of the line
    assert app.get_rescore({"key": [key]})["scored_by"] == "agy:claude-sonnet-5-5-medium"
    assert key not in app.rescoring


def test_a_job_being_scored_is_said_to_be_scoring_in_the_page(app):
    key = _queued(app)
    app.rescoring.add(key)  # what the thread started by the read holds
    app._with_store(lambda cfg, store: store.set_description(key, "Requirements: Python"))
    why = app._with_store(lambda cfg, store: app.scorer.reasons(cfg, store))[key]
    assert (why["code"], why["text"]) == ("scoring", "Being scored now")


def test_the_scoring_chain_is_used_when_the_first_scorer_fails(app, scored, monkeypatch):
    inner = watch.score_jobs

    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        if model == "claude-sonnet-5-5-medium":
            return {}, {j.key: "model said no" for j in jobs}
        return inner(jobs, resume, backend, cache_dir, model=model, **kw)
    monkeypatch.setattr(watch, "score_jobs", fake)
    _queued(app)
    heard = app.events.subscribe()
    app.ext_posting(PAGE)
    kind, data = heard.get(timeout=10)
    assert kind == "score" and data["fit"]["scored_by"] == "agy:gemini-3.8-flash-medium"
    assert data["fit"]["fallback"] == "model said no"


def test_a_read_that_cant_be_scored_says_so_as_an_event_never_silently(app):
    key = _queued(app)
    app.fail.add(key)
    heard = app.events.subscribe()
    assert app.ext_posting(PAGE)["scoring"] is True
    kind, data = heard.get(timeout=10)
    assert kind == "score-failed" and data["key"] == key and "model said no" in data["error"]


def test_a_scoring_that_raises_says_so_as_an_event(app, monkeypatch):
    def broken(jobs, *a, **kw):
        raise RuntimeError("the model server is down")
    monkeypatch.setattr(watch, "score_jobs", broken)
    key = _queued(app)
    heard = app.events.subscribe()
    app.ext_posting(PAGE)
    kind, data = heard.get(timeout=10)
    assert (kind, data["key"]) == ("score-failed", key) and "the model server is down" in data["error"]


def test_a_job_with_a_current_score_and_its_text_is_not_scored_by_another_read(app, scored):
    key = _queued(app)
    heard = app.events.subscribe()
    app.ext_posting(PAGE)
    heard.get(timeout=10)
    again = app.ext_posting(PAGE)
    assert "already has" in again["said"] and not again["saved"] and again["scoring"] is False
    assert scored == [[key]]  # once


def test_a_job_with_its_text_but_no_score_is_scored_by_a_read(app, scored):
    key = _queued(app)
    app._with_store(lambda cfg, store: store.set_description(key, "Requirements: Python, LLMs"))
    heard = app.events.subscribe()
    got = app.ext_posting(PAGE)
    assert "already has" in got["said"] and not got["saved"] and got["scoring"] is True
    assert heard.get(timeout=10)[0] == "score" and scored == [[key]]


def test_a_job_with_a_stale_score_is_scored_by_a_read_only_once_it_is_marked_stale(app, scored):
    key = _queued(app)
    app._with_store(lambda cfg, store: store.set_description(key, "Requirements: Python, LLMs"))
    app._with_store(lambda cfg, store: store.save_score(  # made under an older resume: shown as stale, as it is
        key, "cv.md:000000000000:scorer-00000000", FIT))
    got = app.get_rescore({"key": [key]})
    assert got["stale"] is True and got["stale_note"] == "scored under an older resume"
    assert app.ext_posting(PAGE)["scoring"] is False and scored == []  # a new resume alone asks for nothing
    app.post_scores_stale({"reason": "new summary"})  # the decision
    assert app.get_rescore({"key": [key]})["stale_note"] == "marked stale on " + date.today().isoformat() \
        + ": new summary"
    heard = app.events.subscribe()
    assert app.ext_posting(PAGE)["scoring"] is True
    kind, data = heard.get(timeout=10)
    assert kind == "score" and "stale" not in data["fit"] and scored == [[key]]


def test_nothing_is_scored_without_a_resume(app, scored, watchlist):
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "resume": "missing.md"}))
    _queued(app)
    got = app.ext_posting(PAGE)
    assert got["has_text"] and got["scoring"] is False
    assert scored == []


def test_a_job_being_scored_is_not_scored_twice_but_text_replaced_meanwhile_runs_once_more(app, scored):
    key = _queued(app)
    app._with_store(lambda cfg, store: store.set_description(key, "Requirements: Python, LLMs"))
    app.rescoring.add(key)  # a run is going
    assert app.score_posted_in_background(key, replaced=False) is False
    assert app._rescore_again == set()
    assert app.score_posted_in_background(key, replaced=True) is False
    assert app._rescore_again == {key} and scored == []
    heard = app.events.subscribe()
    app._score_posted(key)  # that run, taking the second pass too
    assert [heard.get(timeout=10)[0], heard.get(timeout=10)[0]] == ["score", "score"]
    assert scored == [[key], [key]] and key not in app.rescoring and app._rescore_again == set()


def test_the_pages_scorer_leaves_a_job_being_scored_alone(app, scored, watchlist):
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "scoring": {**raw["scoring"], "auto": True}}))
    todo = app._with_store(lambda cfg, store: [e.job.key for e in watch.unscored(cfg, store, {})])
    assert KEY in todo
    app.rescoring.add(KEY)
    while app.scorer._step():
        pass
    assert scored and all(KEY not in keys for keys in scored)
