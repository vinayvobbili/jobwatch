"""A Today card says its reason once: the bottom line (the verdict) carries the call and its reason, and the Why row
beside the job's details never says the same sentence again; with nothing of its own to add it shows what the fit score
rests on, or the dash when there is no score. Headless Chromium through Playwright; the jobs are made up. Skipped where
Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_score_button_browser's do)

import pytest
import yaml

from jobwatch import config
from jobwatch.score import resume_id
from jobwatch.store import Store

from .test_browser import FILTERS, browser, chip, jobs, sync_api  # noqa: F401

expect = sync_api.expect
KEY = "lever:globex:aaaa-1111"  # its board posts pay up to TOP thousand
TOP = 210
PAY = f"the posted pay goes up to ${TOP}K, above your $100K target"
SUMMARY = "Python and platform work line up; no Kubernetes operations shown."


@pytest.fixture
def watchlist(tmp_path):
    cv = tmp_path / "cv.md"
    cv.write_text("# Jane Doe")
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": ["greenhouse:acme", "lever:globex"], "filters": FILTERS, "keywords": {"Python": 2, "LLM": 3},
        "state": "state.db", "cache": "cache", "resume": str(cv), "scoring": {"auto": False},
        "pay": {"target": 100000, "floor": 90000}}))
    return path


def score(watchlist, value, summary=""):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        store.save_score(KEY, resume_id(cfg.resume), {
            "score": value, "must_haves_met": 3, "must_haves_total": 4, "gaps": [], "summary": summary,
            "scored_by": "claude:claude-sonnet-5-5", "flags": []})
    finally:
        store.close()


def open_today(browser, server):
    page = browser.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    chip(page, "Posted within", "14d").click()
    card = page.locator(f'[id="job-{KEY}"]')
    expect(card).to_have_count(1)
    expect(card.locator("[data-verdict]")).to_be_visible()
    return page, card


def test_the_reason_the_bottom_line_gives_is_not_in_the_why_row_too(browser, server, jobs, watchlist):
    page, card = open_today(browser, server)
    expect(card.locator(".verdict .vtext")).to_have_text(f"Score it first (press Score on the card): {PAY}.")
    expect(card.locator('[data-row="why"] .kv')).to_have_text("—")  # no score: nothing of its own to say
    assert card.inner_text().count(f"goes up to ${TOP}K") == 1
    assert page.errors == []
    page.close()


def test_a_card_scored_below_a_close_match_shows_what_the_score_rests_on(browser, server, jobs, watchlist):
    score(watchlist, 40, SUMMARY)
    page, card = open_today(browser, server)
    expect(card.locator(".verdict .vtext")).to_have_text("Skip it: not a close match.")
    expect(card.locator('[data-row="why"] .wtext')).to_have_text(
        ["Python and platform work line up", "No Kubernetes operations shown"])
    page.close()


def test_a_reason_the_bottom_line_does_not_give_stays_in_the_why_row(browser, server, jobs, watchlist):
    """A strong fit with the pay above target: the bottom line gives the pay, the Why row what the fit rests on (never
    the score again: the ring beside it has that)."""
    score(watchlist, 88, SUMMARY)
    page, card = open_today(browser, server)
    expect(card.locator(".verdict .vtext")).to_have_text(f"Queue it: {PAY}.")
    expect(card.locator('[data-row="why"] .kv')).to_have_text(SUMMARY.split(";")[0])
    assert card.inner_text().count(f"goes up to ${TOP}K") == 1
    page.close()
