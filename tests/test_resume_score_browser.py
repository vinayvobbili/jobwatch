"""The resume score (resumescore.py) on the page: a second small badge beside the fit's must-haves on a queued job's
card, none for a job without one (never a zero), and a Resume score section in the details that lists what the screener
says is missing and closes with Esc. Headless Chromium through Playwright; the jobs and the score are made up. Skipped
where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_fit_ring_browser's do)

import json

import pytest

from jobwatch import config, resumescore
from jobwatch.store import Store

from .conftest import TOKEN, request
from .test_browser import browser, jobs, sync_api, watchlist  # noqa: F401
from .test_resumescore import SCORED as MADE
from .test_staying_card import OTHER, SCORED, card, store_score

expect = sync_api.expect


@pytest.fixture
def queue(browser, server, watchlist):
    """Two queued jobs, both with a fit score, the first with a resume score kept."""
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    config.save(watchlist, {"resume": str(cv), "scoring": {"auto": False}})
    assert request(server, "POST", "/api/fetch", {}, headers={"X-Jobwatch-Token": TOKEN})[0] == 200
    store = Store(config.load(watchlist).state)
    try:
        store.set_status([SCORED, OTHER], "queued", None)
        resumescore.record(store, SCORED, json.dumps(MADE))
    finally:
        store.close()
    store_score(watchlist, SCORED, 86)
    store_score(watchlist, OTHER, 70)
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server}/#queue")
    card(page, SCORED).wait_for()
    page.wait_for_load_state("networkidle")
    yield page
    page.close()


def test_a_scored_resume_has_a_badge_beside_the_fit_and_one_without_has_none(queue):
    badge = card(queue, SCORED).locator(".fitbox .rscore")
    expect(badge).to_have_count(1)
    expect(badge).to_contain_text("Resume 81")
    expect(badge).to_contain_text("Nov 30")
    assert "9 of 11 must-haves" in badge.get_attribute("title")
    expect(card(queue, OTHER)).to_be_visible()
    expect(card(queue, OTHER).locator(".rscore")).to_have_count(0)  # no score yet: no badge, not a zero
    must = card(queue, SCORED).locator(".fitbox small").first.bounding_box()
    box = badge.bounding_box()
    # beside it, or under it when narrow
    assert box["x"] >= must["x"] + must["width"] - 1 or box["y"] >= must["y"] + must["height"] - 1


def test_the_badge_opens_the_details_with_what_the_screener_says_is_missing(queue):
    card(queue, SCORED).locator(".rscore").click()
    section = queue.locator("#dialog .rs-sec")
    expect(section).to_be_visible()
    expect(section.locator(".ring span")).to_have_text("81")
    expect(section).to_contain_text("9 of 11 must-haves seen in the resume")
    expect(section).to_contain_text("What the screener says is missing")
    expect(section).to_contain_text("Expert-level Python skills.")
    expect(section.locator(".rs-real")).to_have_count(1)  # the Kubernetes gap is a real one: don't add it
    expect(section).to_contain_text("python programming")  # the requirements not fully met, by name
    queue.keyboard.press("Escape")
    expect(queue.locator("#overlay")).to_be_hidden()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 390])
def test_the_badge_stays_inside_its_card_at_every_width_and_theme(queue, scheme, width):
    queue.emulate_media(color_scheme=scheme)
    queue.set_viewport_size({"width": width, "height": 900})
    outer = card(queue, SCORED).bounding_box()
    inner = card(queue, SCORED).locator(".rscore").bounding_box()
    assert inner["x"] >= outer["x"] - 1 and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + 1
    assert queue.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
