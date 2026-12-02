"""The empty Queue in a real browser (headless Chromium through Playwright): Pip, the page's own mascot, waits by an
empty tray, with a warm headline, one line saying what to do and one button that does it (open Today, where jobs are
queued from). The same Pip celebrates when the last queued job has been handled. The card is a calm neutral surface
(a hairline border, no tint, no thick side border), the mascot's animation stops under prefers-reduced-motion, and it
all fits a phone (390 px) in the light and the dark theme. Screenshots go to JOBWATCH_SHOTS when it is set. The data
is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_apply_next_browser's do)

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import snap

expect = sync_api.expect
ACME = "greenhouse:acme:101"
PHONE = {"width": 390, "height": 844}
THEMES = [("light", {"color_scheme": "light"}), ("dark", {"color_scheme": "dark"}),
          ("phone", {"viewport": PHONE, "color_scheme": "light"})]
EMPTY = ".empty.lively"


def open_queue(browser, server, **options):
    ctx = browser.new_context(**options)
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#queue")
    page.wait_for_load_state("networkidle")
    page.ctx = ctx
    return page


def shut(page):
    assert page.errors == []
    assert "[object " not in page.locator("body").inner_text()
    page.close()
    page.ctx.close()


def no_sideways_scroll(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    box = page.locator(EMPTY).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= page.viewport_size["width"]


@pytest.mark.parametrize("name, options", THEMES)
def test_the_empty_queue_shows_pip_a_headline_one_line_and_the_one_button(browser, server, jobs, name, options):
    page = open_queue(browser, server, **options)
    card = page.locator(EMPTY)
    expect(card).to_have_count(1)
    mascot = card.locator('svg.mascot[data-mood="waiting"]')
    expect(mascot).to_be_visible()
    assert mascot.get_attribute("role") == "img" and "Pip" in mascot.get_attribute("aria-label")
    expect(card.locator("h2")).to_have_text("Your queue is ready when you are")
    expect(card.locator("p")).to_have_text(
        "Open Today, press Queue on the jobs worth a shot, and they land here in the order to apply to them.")
    button = card.locator("button.btn.primary")
    expect(button).to_have_count(1)
    expect(button).to_have_text("Find jobs on Today")
    expect(button.locator("svg.ico")).to_have_count(1)  # an icon beside the label
    # the picture leads, then the words, then the button
    ys = [card.locator(s).bounding_box()["y"] for s in ("svg.mascot", "h2", "p", "button.btn.primary")]
    assert ys == sorted(ys)
    no_sideways_scroll(page)
    snap(page, f"empty-queue-{name}")
    # the button does what it says
    button.click()
    expect(page.locator("#tabs button[data-tab=today].on")).to_have_count(1)
    assert page.evaluate("location.hash") == "#today"
    shut(page)


@pytest.mark.parametrize("name, options", THEMES)
def test_the_card_is_a_calm_neutral_surface(browser, server, jobs, name, options):
    page = open_queue(browser, server, **options)
    card = page.locator(EMPTY)
    style = card.evaluate("""e => { const s = getComputedStyle(e); return {
      image: s.backgroundImage, style: s.borderTopStyle, top: s.borderTopWidth, left: s.borderLeftWidth,
      right: s.borderRightWidth, bottom: s.borderBottomWidth, bg: s.backgroundColor}; }""")
    assert style["image"] == "none"  # no gradient or glow tint
    assert style["style"] == "solid"
    assert style["top"] == style["left"] == style["right"] == style["bottom"] == "1px"  # a hairline, no thick side
    panel = page.locator("main .panel").first.evaluate("e => getComputedStyle(e).backgroundColor")
    assert style["bg"] == panel  # the theme's own panel colour
    body = card.locator("svg.mascot .m-body").evaluate("e => getComputedStyle(e).fill")
    assert body not in ("none", "rgba(0, 0, 0, 0)")
    shut(page)


def test_pip_wears_the_themes_colour_in_light_and_dark(browser, server, jobs):
    fills = {}
    for name, options in THEMES[:2]:
        page = open_queue(browser, server, **options)
        fills[name] = page.locator(f"{EMPTY} svg.mascot .m-body").evaluate("e => getComputedStyle(e).fill")
        shut(page)
    assert fills["light"] != fills["dark"]


def test_pip_moves_gently_and_stands_still_when_the_person_asks_for_less_motion(browser, server, jobs):
    page = open_queue(browser, server, reduced_motion="no-preference")
    names = page.locator(EMPTY).evaluate("""e => ({
      bob: getComputedStyle(e.querySelector('.m-bob')).animationName,
      blink: getComputedStyle(e.querySelector('.m-eyes')).animationName})""")
    assert names["bob"] != "none" and names["blink"] != "none"
    shut(page)
    page = open_queue(browser, server, reduced_motion="reduce")
    names = page.locator(EMPTY).evaluate(
        "e => [...e.querySelectorAll('.mascot *')].map(n => getComputedStyle(n).animationName)")
    assert set(names) == {"none"}
    shut(page)


def test_pip_celebrates_when_the_last_queued_job_is_handled(browser, server, watchlist, jobs):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        store.set_status([ACME], "queued")
    finally:
        store.close()
    page = open_queue(browser, server)
    expect(page.locator(".cards .card.job")).to_have_count(1)
    expect(page.locator(EMPTY)).to_have_count(0)
    page.locator(".card.job .btn.act-remove").click()
    card = page.locator(EMPTY)
    expect(card.locator('svg.mascot[data-mood="celebrating"]')).to_be_visible()
    expect(card.locator("h2")).to_have_text("Queue cleared")
    expect(card.locator("button.btn.primary")).to_have_text("Find jobs on Today")
    no_sideways_scroll(page)
    snap(page, "empty-queue-cleared")
    shut(page)
