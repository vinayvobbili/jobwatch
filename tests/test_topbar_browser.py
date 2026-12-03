"""The page's top bar in a real browser (headless Chromium through Playwright): while a tab loads, its ring and seconds
widen it, and that must not squeeze "Check for new jobs" onto several lines, grow the bar (which moves everything under
it) or make the page scroll sideways, from a half-screen window to a laptop. The data is made up. Skipped where
Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser and test_pip_browser by name)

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
