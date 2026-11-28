"""A job card's score box is the ring (number and colour), "must-haves 1/3" and the Worth it line under it: no
"86/100 Excellent fit" pill repeating the ring. The fit word is the ring's title and aria-label, so colour is never
the only signal; the Worth it line is the Comps tab's own score (the list's extra part) with its parts in the
tooltip, and is left out until that part has come. Headless Chromium through Playwright; the jobs are made up.
Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_staying_card's do)

import re

import pytest

from jobwatch import config

from .test_browser import FILTERS, browser, chip, jobs, sync_api, watchlist  # noqa: F401
from .test_staying_card import FIT, SCORED, card, store_score

expect = sync_api.expect


@pytest.fixture
def today(browser, server, jobs, watchlist):
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    config.save(watchlist, {"resume": str(cv), "scoring": {"auto": False}, "filters": {**FILTERS, "min_fit": 0}})
    store_score(watchlist, SCORED, 86)
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    chip(page, "Posted within", "14d").click()
    yield page
    page.close()


def test_the_ring_says_the_fit_word_and_no_pill_repeats_the_number(today):
    box = card(today, SCORED).locator(".fitbox")
    expect(box.locator(".ring span").first).to_have_text("86")
    expect(box.locator(".fitchip")).to_have_count(0)
    expect(box).not_to_contain_text("/100")
    expect(box.locator(".ring span").first).to_have_attribute("aria-label", "Fit 86 out of 100, Excellent fit")
    assert box.get_attribute("title").startswith("Excellent fit: 86/100")
    expect(box.locator("small").first).to_have_text(f"must-haves {FIT['must_haves_met']}/{FIT['must_haves_total']}")


def test_the_worth_it_score_sits_under_must_haves_with_its_parts_in_the_tooltip(today):
    worth = card(today, SCORED).locator(".fitbox small.worth")
    expect(worth).to_have_text(re.compile(r"^worth it \d+$"))
    for part in ("career", "pay", "fit", "health"):
        assert part in worth.get_attribute("title")
    must, line = (card(today, SCORED).locator(".fitbox small").nth(i).bounding_box() for i in (0, 1))
    assert line["y"] >= must["y"] + must["height"] - 1  # under must-haves, not over it


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 390])
def test_the_score_box_stays_inside_its_card_at_every_width_and_theme(today, scheme, width):
    today.emulate_media(color_scheme=scheme)
    today.set_viewport_size({"width": width, "height": 900})
    box = card(today, SCORED).locator(".fitbox")
    expect(box.locator("small.worth")).to_have_count(1)
    inner, outer = box.bounding_box(), card(today, SCORED).bounding_box()
    assert inner["x"] >= outer["x"] - 1 and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + 1
    assert today.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
