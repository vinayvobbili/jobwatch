"""The counts on the tab bar (Interviews today, the Queue, follow-ups due on Applications) can be read: the pill's text
meets WCAG AA (4.5:1) against what is painted behind it, in a real browser, in the light and dark themes (set by the
computer's theme, the page's default, and forced), with the tab at rest, open, and under the pointer. The background
is read from the painted pixels (the pill's text hidden, then every pixel inside its edge), so the gradient, the gloss
and the tint all count. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import base64
import os
from datetime import datetime, timedelta

import pytest

from jobwatch import config
from jobwatch.store import Store

from .conftest import TODAY
from .test_browser import browser, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_close_chip import contrast

pytestmark = pytest.mark.usefixtures("held_day")  # the follow-ups and today's call are dated from TODAY
PILLS = {"interviews": "#ivcount .count", "queue": "#qcount .count", "applied": "#duecount .count"}

PAINTED_PIXELS = """async (png) => {
  const img = new Image();
  img.src = "data:image/png;base64," + png;
  await img.decode();
  const c = document.createElement("canvas");
  c.width = img.width; c.height = img.height;
  const g = c.getContext("2d", { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  // The pill is a stadium (its ends are half circles). Its edge and border blend with the tab bar behind, and the
  // image's corners are the tab bar itself: keep only the pixels more than a border's width inside the shape.
  const r = img.height / 2, margin = img.height / 5, px = [];
  for (let y = 0; y < img.height; y++)
    for (let x = 0; x < img.width; x++) {
      const nearest = Math.min(Math.max(x + .5, r), img.width - r);
      if (Math.hypot(x + .5 - nearest, y + .5 - r) <= r - margin) px.push(Array.from(g.getImageData(x, y, 1, 1).data));
    }
  return px;
}"""


@pytest.fixture
def counted(watchlist, web):
    """Two queued jobs, one follow-up due and one interview today, so each of the three tabs has its count."""
    store = Store(config.load(watchlist).state)
    store.add("Initech", "Platform Engineer", status="queued")
    store.add("Globex", "Data Engineer", status="queued")
    store.add("Umbrella", "SRE", status="applied", follow_up=(TODAY - timedelta(days=3)).isoformat())
    store.add("Vandelay", "Backend Engineer", status="interviewing", follow_up=TODAY.isoformat(),
              next_step=f"call {TODAY:%m/%d} 2:00 PM")
    store.close()


def open_page(browser, server, scheme, forced=None):
    page = browser.new_page(color_scheme=scheme, device_scale_factor=2)
    page.emulate_media(reduced_motion="reduce")
    page.clock.set_fixed_time(datetime.now().astimezone())  # the browser's clock, held to the test's (held_day)
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    if forced:
        page.evaluate("t => { document.documentElement.dataset.theme = t; }", forced)
    for selector in PILLS.values():
        sync_api.expect(page.locator(selector)).to_be_visible(timeout=10000)
    return page


def worst_contrast(page, selector):
    """The pill's text colour against the least favourable pixel painted behind it: (ratio, what was seen)."""
    pill = page.locator(selector)
    # read in one step from the page, not through the locator: a count's element can be replaced right after the locator
    # found it, and a replaced (detached) element has no computed colour
    text = page.evaluate("s => getComputedStyle(document.querySelector(s)).color", selector)
    # a style rule, not the element's own style: the page replaces a count's element whenever it refreshes the counts
    hidden = page.add_style_tag(content="nav .count { color: transparent !important; }")
    try:
        for attempt in range(3):
            try:
                shot = pill.screenshot()
                break
            except sync_api.Error:
                if attempt == 2:
                    raise
        painted = page.evaluate(PAINTED_PIXELS, base64.b64encode(shot).decode())
    finally:
        hidden.evaluate("e => e.remove()")
    assert painted, "nothing painted behind the count"
    assert "(" in text, f"the count's colour read as {text!r}"
    fg = (*(float(v) for v in text[text.index("(") + 1:-1].split(",")[:3]), 1.0)
    ratio, worst = min((contrast(fg, (*(float(v) for v in px[:3]), 1.0)), px[:3]) for px in painted)
    return ratio, f"text {text} on the pixel rgb{tuple(worst)}"


@pytest.mark.parametrize("scheme, forced", [("light", None), ("dark", None), ("light", "dark"), ("dark", "light")],
                         ids=["system-light", "system-dark", "forced-dark", "forced-light"])
def test_every_tab_count_reads_at_4_5_to_1(browser, server, counted, scheme, forced):
    page = open_page(browser, server, scheme, forced)
    try:
        if shots := os.environ.get("TAB_COUNT_SHOTS"):  # TAB_COUNT_SHOTS=dir pytest -k reads_at
            page.locator("header").screenshot(path=f"{shots}/tabs-{scheme}-{forced or 'system'}.png")
        for state in ("at rest", "hovered", "open tab"):  # (in this order: a click leaves the pointer on its tab)
            for tab, selector in PILLS.items():
                button = page.locator(f'nav [data-tab="{tab}"]')
                if state == "open tab":
                    button.click()
                    page.wait_for_load_state("networkidle")
                    sync_api.expect(button).to_have_class("on")
                elif state == "hovered":
                    button.hover()
                ratio, seen = worst_contrast(page, selector)
                report = f"{tab} count, {scheme}/{forced or 'system'} theme, {state}: {ratio:.2f}:1 ({seen})"
                print(report)  # pytest -rP lists them
                assert ratio >= 4.5, report
    finally:
        page.close()


def test_the_counts_are_bold_tabular_digits_with_a_visible_edge(browser, server, counted):
    page = open_page(browser, server, "light")
    try:
        for selector in PILLS.values():
            style = page.locator(selector).evaluate(
                "e => { const s = getComputedStyle(e); return [s.fontSize, s.fontWeight, s.fontVariantNumeric,"
                " s.borderTopWidth]; }")
            assert style[:2] == ["12px", "700"] and style[2] == "tabular-nums" and style[3] == "1px", selector
        # the Queue, the list to act on, stays the solid one: the others are tinted
        backgrounds = {t: page.locator(s).evaluate("e => getComputedStyle(e).backgroundImage")
                       for t, s in PILLS.items()}
        assert "gradient" in backgrounds["queue"]
        assert backgrounds["interviews"] != backgrounds["queue"] != backgrounds["applied"]
    finally:
        page.close()
