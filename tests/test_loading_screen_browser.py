"""The loading panel on Today in a real browser (headless Chromium through Playwright): while the first list is held
back a centered panel shows a progress bar and "elapsed / expected seconds", a job-hunt tip or word of encouragement
that changes every 10 seconds (never the same one twice running), a sliding bar and "Still working, N s" once past the
expected time, and goes the moment the cards are drawn for good (the list and the second call that adds each one's pay
and advice), keeping that load's seconds as the next visit's estimate. It works with storage blocked, in
the dark theme, with reduced motion and at a narrow width. The page's clock is Playwright's fake one (the seconds move
when the test moves them); the list call is held by keeping its route. The data is made up. Skipped where Playwright or
its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_progressive_browser's do)

import itertools
import os
import re
from pathlib import Path

import pytest

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_progressive_browser import Held

expect = sync_api.expect
PANEL = "main .wait-screen"
KEY = "jobwatch.today-first-load"


@pytest.fixture
def slow_today(browser, server, jobs):
    """Opens Today with its list held back, on a fake clock: slow_today(seed=8, context=…, **context options).
    `seed` is the seconds the last first load took, as the page keeps them. Returns the page, with `.held`."""
    opened = []

    def open_(seed=None, context=None, blocked=False, hold_extra=False, **options):
        ctx = context or browser.new_context(**options)
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.clock.install()
        if blocked:  # as in a private window: every read and write of the storage throws
            page.add_init_script("Storage.prototype.getItem = Storage.prototype.setItem = () => { throw Error('x') }")
        if seed is not None:
            page.add_init_script(f"if (!localStorage.getItem('{KEY}')) localStorage.setItem('{KEY}', '{seed}')")
        page.held = Held(page, "part=list")
        page.held_extra = Held(page, "part=extra") if hold_extra else None  # the second call, held when a test says so
        page.goto(f"http://127.0.0.1:{server}/#today")
        page.held.seen(page)
        opened.append((page, ctx))
        return page

    yield open_
    for page, _ in opened:
        page.held.release()
        if page.held_extra:
            page.held_extra.release()
        assert_no_object_text(page)
        page.close()
    for _, ctx in opened:
        ctx.close()


def snap(page, name):
    """With JOBWATCH_SHOTS=<folder> set, the page is saved there as <name>.png, for looking at the panel."""
    if folder := os.environ.get("JOBWATCH_SHOTS"):
        page.wait_for_timeout(700)  # the panel's fade-in is a CSS animation, which the fake clock doesn't move
        page.screenshot(path=str(Path(folder) / f"{name}.png"))


def seconds_shown(page):
    return int(re.match(r"(\d+) /", page.locator(f"{PANEL} .wait-count").inner_text()).group(1))


def counting(page, expected):
    """The panel's count reads "N / <expected> seconds"."""
    expect(page.locator(f"{PANEL} .wait-count")).to_have_text(re.compile(rf"^\d+ / {expected} seconds$"))


def line_now(page):
    return page.locator(f"{PANEL} .wait-line").inner_text()


def style_of(page, selector, prop):
    return page.eval_on_selector(selector, f"e => getComputedStyle(e).{prop}")


def rgb(page, selector, prop):
    return [int(n) for n in re.findall(r"\d+", style_of(page, selector, prop))[:3]]


def test_the_panel_shows_elapsed_over_expected_seconds_with_a_line_under_the_bar(slow_today):
    page = slow_today()
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()
    counting(page, 30)                                                  # 30: the first visit's default
    assert page.locator(f"{PANEL} .wait-bar").get_attribute("role") == "progressbar"
    assert line_now(page) in page.evaluate("WAIT_LINES")                # a line at once
    assert page.locator("main .skel-card").count() >= 3                 # the placeholders stay beneath
    page.clock.run_for(8000)
    assert seconds_shown(page) >= 10
    assert page.errors == []


def test_the_line_changes_every_10_seconds_and_never_repeats_itself(slow_today):
    page = slow_today(seed=300)
    page.clock.run_for(1500)
    seen = [line_now(page)]
    page.clock.run_for(6000)
    assert line_now(page) == seen[0]                                    # not yet
    for _ in range(6):
        page.clock.run_for(10000)
        seen.append(line_now(page))
    assert all(a != b for a, b in itertools.pairwise(seen)), seen
    assert set(seen) <= set(page.evaluate("WAIT_LINES"))


def test_the_lines_are_short_job_hunt_tips_and_encouragement_not_jokes(slow_today):
    page = slow_today()
    lines = page.evaluate("WAIT_LINES")
    assert 25 <= len(lines) <= 30 and len(set(lines)) == len(lines)
    assert all(len(line) <= 100 and line.endswith((".", "!")) for line in lines), lines
    assert "Tailor the headline, not the whole resume." in lines and "A referral beats ten cold applications." in lines
    assert not [line for line in lines if re.search(r"\b(joke|bar|SQL|git|debug|deploy|sprint|cache)\b", line, re.I)]


def test_past_the_expected_time_the_bar_slides_and_says_still_working(slow_today):
    page = slow_today(seed=8)
    page.clock.run_for(3000)
    counting(page, 8)
    expect(page.locator(PANEL)).not_to_have_class(re.compile("indet"))
    page.clock.run_for(12000)
    expect(page.locator(PANEL)).to_have_class(re.compile("indet"))
    expect(page.locator(f"{PANEL} .wait-count")).to_have_text(re.compile(r"^Still working, \d+ s$"))
    assert page.locator(f"{PANEL} .wait-bar").get_attribute("aria-valuenow") is None   # indeterminate, not 100%
    assert style_of(page, f"{PANEL} .wait-fill", "animationName") == "wait-slide"


def test_the_panel_goes_when_the_cards_render_and_keeps_the_seconds_for_next_time(slow_today, browser):
    ctx = browser.new_context()
    first = slow_today(context=ctx)
    first.clock.run_for(12000)
    expect(first.locator(PANEL)).to_be_visible()
    first.held.release()
    expect(first.locator("main .card.job").first).to_be_visible(timeout=10000)
    assert first.locator(PANEL).count() == 0 and first.locator("main .skel-card").count() == 0
    kept = int(first.evaluate(f"localStorage.getItem('{KEY}')"))
    assert 12 <= kept <= 30                                             # the fake seconds it took
    second = slow_today(context=ctx)                                    # the next visit expects them
    second.clock.run_for(2000)
    counting(second, kept)


def test_the_panel_stays_until_the_cards_have_their_second_part_too(slow_today):
    """Today fills in two calls: the list draws the cards, the second brings each one's pay and advice and draws them
    again. The panel waits for both, and keeps counting over the drawn cards until the last redraw."""
    page = slow_today(hold_extra=True)
    page.clock.run_for(3000)
    page.held.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)   # the first stage is on the page
    page.held_extra.seen(page)
    seen = seconds_shown(page)
    page.clock.run_for(6000)
    expect(page.locator(PANEL)).to_be_visible()                         # ...and the panel is still there
    assert seconds_shown(page) > seen                                   # still counting
    assert page.locator(f"{PANEL} .wait-line").inner_text() in page.evaluate("WAIT_LINES")
    page.held_extra.release()
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)         # gone the moment the last stage is drawn
    assert page.locator("main .card.job").count() >= 1
    kept = int(page.evaluate(f"localStorage.getItem('{KEY}')"))
    assert kept >= 9                                                    # the whole load's seconds, not the list's
    assert page.errors == []


def test_the_panel_goes_too_when_the_second_part_cannot_come(slow_today):
    page = slow_today(hold_extra=True)
    page.clock.run_for(3000)
    page.held.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    expect(page.locator(PANEL)).to_be_visible()
    page.held_extra.fail("pay lookup is down")
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)
    expect(page.locator("main .part-error")).to_contain_text("pay and advice")
    assert page.locator("main .card.job").count() >= 1


def test_the_panel_goes_when_the_list_cannot_come(slow_today):
    page = slow_today()
    page.clock.run_for(3000)
    expect(page.locator(PANEL)).to_be_visible()
    page.held.fail("the list is down")
    expect(page.locator("main .part-error")).to_contain_text("today's jobs")
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)


def test_a_load_over_in_a_second_shows_no_panel(browser, server, jobs):
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server}/#today")
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    assert page.locator(PANEL).count() == 0
    page.close()


def test_the_page_works_with_storage_blocked(slow_today):
    page = slow_today(blocked=True)
    page.clock.run_for(2000)
    counting(page, 30)
    page.held.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    assert page.locator(PANEL).count() == 0


@pytest.mark.parametrize("scheme, dark", [("light", False), ("dark", True)])
def test_the_panel_reads_in_both_themes(slow_today, scheme, dark):
    page = slow_today(color_scheme=scheme)
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()
    snap(page, f"loading-{scheme}")
    ground, text = rgb(page, PANEL, "backgroundColor"), rgb(page, f"{PANEL} .wait-count", "color")
    assert (sum(ground) / 3 < 100) == dark
    assert (sum(text) / 3 > 150) == dark                                # light text on dark, dark on light


@pytest.mark.parametrize("width", [390, 320])
def test_the_panel_fits_a_narrow_screen(slow_today, width):
    page = slow_today(viewport={"width": width, "height": 800})
    page.clock.run_for(2000)
    snap(page, f"loading-{width}")
    box = page.locator(PANEL).bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= width, box
    assert page.evaluate("document.documentElement.scrollWidth") <= width


def test_reduced_motion_keeps_the_panel_still(slow_today):
    page = slow_today(seed=5, reduced_motion="reduce")
    page.clock.run_for(9000)
    expect(page.locator(PANEL)).to_have_class(re.compile("indet"))
    snap(page, "loading-still-working")
    for sel in (PANEL, f"{PANEL} .wait-fill", f"{PANEL} .wait-line"):
        assert page.eval_on_selector(sel, "e => getComputedStyle(e).animationName") == "none", sel
    assert page.eval_on_selector(f"{PANEL} .wait-fill", "e => getComputedStyle(e).transitionDuration") == "0s"
