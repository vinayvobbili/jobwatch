"""The page's top bar in a real browser (headless Chromium through Playwright): while a tab loads, its ring and seconds
widen it, and that must not squeeze "Check for new jobs" onto several lines, grow the bar (which moves everything under
it) or make the page scroll sideways, from a half-screen window to a laptop. The data is made up. Skipped where
Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser and test_pip_browser by name)

import re

import pytest

from .test_browser import browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import RUNNING_ANIMATIONS_JS, snap
from .test_pip_browser import CARDS, box, today  # noqa: F401

expect = sync_api.expect


@pytest.mark.parametrize("width", [800, 1000, 1280, 1440, 1920])
def test_the_top_bar_keeps_its_shape_while_a_tab_loads(today, width):
    page = today(hold=True, clock=True, viewport={"width": width, "height": 800})
    page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0")
    page.clock.run_for(3000)
    expect(page.locator("#tabs button[data-tab=today] .tab-clock")).to_be_visible()
    loading = box(page, "header")
    snap(page, f"pip-topbar-loading-{width}")
    assert box(page, "#fetchBtn")["height"] <= 45                             # its label on one line
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.held.release()
    expect(page.locator(CARDS).first).to_be_visible(timeout=10000)
    expect(page.locator("#tabs .tab-clock")).to_have_count(0)
    assert abs(box(page, "header")["height"] - loading["height"]) <= 1        # nothing under it moved
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    button = box(page, "#fetchBtn")
    assert button["x"] + button["width"] <= width


def test_the_check_button_is_todays_alone_but_a_running_check_stays_in_view_and_leaves_you_where_you_are(today):
    page = today()
    held = []
    page.route("**/api/fetch", lambda route: held.append(route))
    button = page.locator("#fetchBtn")
    expect(button).to_be_visible()
    page.locator('#tabs button[data-tab="coaching"]').click()
    expect(button).to_be_hidden()
    page.evaluate("() => { startCheck(); }")  # what every Check now does (not awaited: the answer is held)
    expect(button).to_have_class(re.compile(r"\bspin\b"))
    logo = page.locator(".radar-logo")
    expect(logo).to_have_attribute("aria-label", "Checking for new jobs")  # the logo's sweep turns meanwhile
    page.locator('#tabs button[data-tab="queue"]').click()
    expect(page.locator("main h1")).to_have_text("Apply queue")
    expect(button).to_be_visible()
    expect(page.locator("#fetchStatus")).to_contain_text("Checking every company…")
    held[0].fulfill(json={"new": 0, "jobs": 0, "errors": {}, "warnings": {}})
    expect(button).to_be_hidden()
    expect(logo).to_have_attribute("aria-hidden", "true")  # and rests again
    expect(page.locator("main h1")).to_have_text("Apply queue")
    assert page.errors == []
