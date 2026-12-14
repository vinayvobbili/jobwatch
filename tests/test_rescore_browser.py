"""Score again in the page (headless Chromium through Playwright, shortlist-ai stubbed: no model is called). The
dialog shows a model that can't score now as paused, with why; Score again keeps the dialog open on the shared wait
panel, naming the model and counting its seconds; a failure is said there in plain words with the list to try again
or pick another (nothing else scored it, and the score the job had stays). Details shows why a fallback made a
score, muted, beside it, with an x that puts it away. In light and dark. The jobs are made up. Skipped where
Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

import re
import threading
from datetime import UTC, datetime

import pytest
import yaml

from jobwatch import ai, config, scorestats, watch
from jobwatch.store import Store

from .test_browser import FILTERS, browser, chip, jobs, sync_api  # noqa: F401
from .test_loading_screen_browser import snap
from .test_rescore import AGY  # agy's models as `agy models` lists them

expect = sync_api.expect
KEY = "lever:globex:aaaa-1111"
OLD = {"score": 64, "must_haves_met": 2, "must_haves_total": 3, "gaps": ["Kubernetes operations"], "summary": "Fair.",
       "flags": [], "scored_by": "agy:gemini-3.8-flash-medium",
       "fallback": "agy out of quota (agy_claude_gpt), paused until Tue Dec 1 9:50 PM"}


class APITimeoutError(Exception):
    """Named like the anthropic SDK's."""


@pytest.fixture
def watchlist(tmp_path):
    """Three boards, a resume, agy's Sonnet first then its Flash, no automatic scoring."""
    cv = tmp_path / "cv.md"
    cv.write_text("# Jane Doe")
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": ["greenhouse:acme", "lever:globex", {"source": "ashby", "board": "initech", "name": "Initech"}],
        "filters": FILTERS, "keywords": {"Python": 2, "LLM": 3}, "state": "state.db", "cache": "cache",
        "resume": str(cv), "scoring": {"backend": "agy", "model": "claude-sonnet-5-5-medium", "auto": False,
                                       "fallback": ["agy:gemini-3.8-flash-medium"]}}))
    return path


@pytest.fixture
def model(monkeypatch):
    """Every backend ready; the stand-in scorer holds each call until `go` is set, then fails with Claude's timeout
    (`fail` set) or scores 81. `calls`: who was asked."""
    monkeypatch.setattr(ai, "status", lambda *a: {b: {"ready": True} for b in ("claude", "agy", "local")})
    monkeypatch.setattr(ai, "agy_models", lambda: AGY)
    monkeypatch.setattr(scorestats, "default_model", lambda b: {"claude": "claude-sonnet-5-5",
                                                               "local": "mlx-community/Qwen", "agy": AGY[0][0]}[b])
    m = type("Model", (), {})()
    m.go, m.fail, m.calls = threading.Event(), threading.Event(), []

    def fake(jobs, resume, backend, cache_dir, model="", **kw):
        m.calls.append((backend, model))
        m.go.wait(20)
        if m.fail.is_set():
            raise APITimeoutError("Request timed out or interrupted.")
        return {j.key: {**OLD, "score": 81, "scored_by": f"{backend}:{model}", "fallback": None} for j in jobs}, {}
    monkeypatch.setattr(watch, "score_jobs", fake)
    return m


def _prepare(watchlist):
    """Globex's job scored before by agy's Flash standing in for the paused Sonnet, and that pool still paused."""
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        store.save_score(KEY, watch.resume_id(cfg.resume, cfg.prompts, cfg.context_id), OLD)
        store.set_scorer_down(watch.pool_id("agy_claude_gpt"), "out of quota", datetime(2099, 12, 1, 22, tzinfo=UTC))
    finally:
        store.close()


def test_score_again_waits_with_the_model_named_then_says_why_it_failed_and_details_says_who_stood_in(
        browser, model, server, jobs, watchlist):
    _prepare(watchlist)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    chip(page, "Posted within", "14d").click()
    page.wait_for_load_state("networkidle")
    card = page.locator(f'[id="job-{KEY}"]')
    card.locator(".rescore-btn").first.click()
    dialog = page.locator(".rescore-dialog")
    sonnet = dialog.locator(".rescore-pick", has_text="· agy").filter(has_text="Can't score now")
    expect(sonnet).to_have_count(1)
    expect(sonnet).to_be_disabled()
    expect(sonnet.locator(".paused-why")).to_contain_text("out of quota")
    # the first of the chain that can score is picked, though it made this score; agy's effort level is in its name
    expect(dialog.locator(".rescore-pick.on")).to_contain_text("3.8 Flash (Medium) · agy")
    name = "light"
    snap(page, f"rescore-{name}-1-paused")

    api = dialog.locator(".rescore-pick", has_text="· Claude API")
    api.click()
    dialog.get_by_role("button", name="Score again").click()
    expect(dialog).to_contain_text("Scoring with Sonnet 5.5 · Claude API")
    expect(dialog.locator(".wait-screen")).to_be_visible()  # the shared panel, once a second has gone by
    expect(dialog.locator(".wait-screen")).to_contain_text("Scoring with Sonnet 5.5 · Claude API")
    expect(dialog.locator(".wait-count")).to_contain_text("seconds")
    expect(dialog.get_by_role("button", name="Close, keep it running")).to_be_visible()
    snap(page, f"rescore-{name}-2-waiting")

    model.fail.set()
    model.go.set()
    failed = dialog.locator(".rescore-failed")
    expect(failed).to_be_visible(timeout=15000)
    expect(failed).to_contain_text("Sonnet 5.5 · Claude API failed: no answer within 120 s (timed out).")
    expect(failed).to_contain_text("Try again, or pick another model; the score it had stays.")
    expect(dialog.get_by_role("button", name="Score again")).to_be_enabled()
    expect(dialog.locator(".rescore-pick.on")).to_contain_text("Claude API")  # the same pick, to try again
    assert model.calls == [("claude", "claude-sonnet-5-5")]  # nothing else was tried
    snap(page, f"rescore-{name}-3-failed")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(card.locator(".fit-note")).to_contain_text("Try again, or pick another model")
    expect(card.locator(".fitring").first).to_contain_text("64")  # the score it had stays
    card.locator(".fit-note .note-x").first.click()
    expect(card.locator(".fit-note")).to_have_count(0)

    page.evaluate("k => openDetails(k)", KEY)
    note = page.locator("#dialog .fallback-note")
    tag = page.locator("#dialog .scorer").first.inner_text()  # the tag under the ring: "<model> · agy"
    assert tag.endswith(" · agy")
    expect(note).to_contain_text("3.8 Flash (Medium) · agy stood in. The scorer before it couldn't:")
    expect(note).to_contain_text("agy out of quota (agy_claude_gpt), paused until Tue Dec 1 9:50 PM")
    snap(page, f"rescore-{name}-4-details")
    note.locator(".note-x").click()
    expect(note).to_have_count(0)
    page.evaluate("k => openDetails(k)", KEY)
    expect(page.locator("#dialog h2").first).to_be_visible()
    expect(page.locator("#dialog .fallback-note")).to_have_count(0)  # put away for that score, in this browser
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert page.errors == []
    page.close()


def test_a_dialog_opened_on_a_run_going_on_shows_it_running_and_closes_on_its_score(browser, model, server, jobs,
                                                                                      watchlist):
    _prepare(watchlist)
    page = browser.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    chip(page, "Posted within", "14d").click()
    page.wait_for_load_state("networkidle")
    card = page.locator(f'[id="job-{KEY}"]')
    card.locator(".rescore-btn").first.click()
    dialog = page.locator(".rescore-dialog")
    dialog.locator(".rescore-pick", has_text="· Claude API").click()
    dialog.get_by_role("button", name="Score again").click()
    expect(dialog.locator(".wait-count")).to_have_text(re.compile(r"^[2-9] / "), timeout=10000)
    dialog.get_by_role("button", name="Close, keep it running").click()
    expect(dialog).to_have_count(0)
    card.locator(".fitbox").first.hover()
    card.locator(".rescore-btn").first.click(force=True)  # its icon turns while it runs: never "stable"
    again = page.locator(".rescore-dialog")
    expect(again).to_contain_text("Scoring with Sonnet 5.5 · Claude API")
    expect(again.locator(".wait-screen")).to_be_visible()  # at once: it began seconds ago
    assert int(again.locator(".wait-count").inner_text().split(" /")[0]) >= 2  # counted from then, not from 0
    snap(page, "rescore-reopened-running")
    model.go.set()
    expect(page.locator(".rescore-dialog")).to_have_count(0, timeout=15000)
    expect(card.locator(".fitring").first).to_contain_text("81")
    assert model.calls == [("claude", "claude-sonnet-5-5")]
    assert page.errors == []
    page.close()
