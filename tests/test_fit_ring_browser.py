"""A job card's score box is the ring (number and colour), and "must-haves 1/3" with the Worth it line beside it under
the title (see test_card_header_browser for the layout): no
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


def score_lines(page):
    """The boxes of the must-haves line and the Worth it line, read in one go: the card rises into place (and again when
    it is redrawn), so two bounding_box() calls see two moments of the rise (CI read one line 7.5px above the other)."""
    return card(page, SCORED).locator(".fitbox small").evaluate_all(
        "els => els.slice(0, 2).map(e => e.getBoundingClientRect().toJSON())")


def test_the_worth_it_score_sits_beside_must_haves_with_its_parts_in_the_tooltip(today):
    worth = card(today, SCORED).locator(".fitbox small.worth")
    expect(worth).to_have_text(re.compile(r"^worth it \d+$"))
    for part in ("career", "pay", "fit", "health"):
        assert part in worth.get_attribute("title")
    must, line = score_lines(today)
    assert line["x"] >= must["x"] + must["width"] - 1  # after must-haves on the one light line under the title
    assert abs(line["y"] - must["y"]) < 6  # (it wraps below only when the column is narrow)


def test_the_two_score_lines_read_level_while_the_card_is_moving(today):
    expect(card(today, SCORED).locator(".fitbox small.worth")).to_have_count(1)
    card(today, SCORED).evaluate("""c => {  // a new height every few milliseconds: a rise that never finishes
        c.style.animation = c.style.transition = "none";
        let step = 0;
        setInterval(() => { c.style.transform = `translateY(${(step = (step + 1) % 7) * 10}px)`; }, 1);
    }""")
    for _ in range(20):
        must, line = score_lines(today)
        assert abs(line["y"] - must["y"]) < 6


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_score_box_stays_inside_its_card_in_both_themes(today, scheme):
    today.emulate_media(color_scheme=scheme)
    today.set_viewport_size({"width": 1280, "height": 900})
    box = card(today, SCORED).locator(".fitbox")
    expect(box.locator("small.worth")).to_have_count(1)
    outer = card(today, SCORED).bounding_box()
    for part in (".fitring", ".fitstats"):  # the box itself has no box of its own: its two parts are the card's
        inner = box.locator(part).bounding_box()
        assert inner["x"] >= outer["x"] - 1 and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + 1
    assert today.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
