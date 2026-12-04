"""The speech bubble beside every header's Pip, in a real browser (headless Chromium through Playwright): rolled up at
rest, taking no clicks and read by a screen reader only as the Pip button's description; out while the pointer or the
keyboard's focus is on Pip or the bubble, with a way across to its speaker, and back a moment after they leave; out by
itself, briefly, only for news (a celebration, jobs just in, a save that didn't go through). Nothing on the page moves
as it comes and goes, and under prefers-reduced-motion it simply shows and hides. Screenshots go to JOBWATCH_SHOTS when
it is set. The data is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_pip_browser's do)

import re

import pytest

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import RUNNING_ANIMATIONS_JS, snap
from .test_pip_tabs_browser import with_status
from .test_pip_tricks_browser import BUBBLE, LAYOUT_JS, LOOK, THEMES
from .test_progressive_browser import Held

expect = sync_api.expect
HEAD = "main .pagehead.pip-head"
SPOT = f"{HEAD} .pip-spot"
PIP = f"{SPOT} button.pip-btn"
SAY = f"{HEAD} .pip-say"
OPEN = f"{HEAD} .pip-say[data-open]"
LINE = f"{HEAD} .pip-line"
MUTE = f"{HEAD} button.pip-mute"
CARDS = "main .cards > .card.job"


@pytest.fixture
def opened(browser, server, jobs):
    """opened(tab="today", hold=None, **context options): the page on `tab`, the pointer away from Pip. `hold` keeps a
    matching call back (as `page.held`)."""
    pages = []

    def open_(tab="today", hold=None, **options):
        ctx = browser.new_context(**{**LOOK, **options})
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.add_init_script("localStorage.setItem('jobwatch.today.posted', '0')")
        page.held = Held(page, hold) if hold else None
        page.goto(f"http://127.0.0.1:{server}/#{tab}")
        if hold:
            page.held.seen(page)
        else:
            expect(page.locator(f"{HEAD}:not([data-state=loading])")).to_have_count(1, timeout=10000)
            page.wait_for_load_state("networkidle")
        pages.append((page, ctx))
        return page

    yield open_
    for page, ctx in pages:
        if page.held:
            page.held.release()
        assert page.errors == []
        assert_no_object_text(page)
        page.close()
        ctx.close()


def settle(page):
    page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0", timeout=15000)


def middle(page, selector):
    b = page.locator(selector).first.bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def onto(page, selector):
    page.mouse.move(*middle(page, selector))


def away(page):
    page.mouse.move(5, 600)


def shut(page):
    expect(page.locator(OPEN)).to_have_count(0)
    expect(page.locator(SAY)).to_be_hidden()


def out(page):
    expect(page.locator(OPEN)).to_have_count(1)
    expect(page.locator(SAY)).to_be_visible()


# (every time the header's bubble rolls up, and when the pointer last left Pip or the bubble)
WATCH_JS = """() => {
  const head = document.querySelector('main .pagehead.pip-head'), say = head.querySelector('.pip-say');
  window.rolled = [];
  let left = 0;
  for (const p of [say, head.querySelector('.pip-spot')])
    p.addEventListener('pointerleave', () => { left = performance.now(); });
  new MutationObserver(() => { if (!('open' in say.dataset)) rolled.push(performance.now() - left); })
    .observe(say, { attributes: true, attributeFilter: ['data-open'] });
}"""
# (is the bubble what a click at its middle would hit)
HIT_JS = """() => {
  const say = document.querySelector('main .pagehead.pip-head .pip-say'), r = say.getBoundingClientRect();
  return say.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
}"""


@pytest.mark.parametrize("tab", ["today", "interviews", "queue", "applied", "settings"])
def test_the_bubble_is_rolled_up_at_rest_and_takes_no_clicks(opened, tab):
    page = opened(tab)
    settle(page)
    shut(page)
    assert page.evaluate(HIT_JS) is False
    # out of the reading order, speaker and all; a screen reader gets the line once, as Pip's description
    line = page.locator(LINE).text_content()
    assert line and line not in page.locator("main").aria_snapshot()
    expect(page.get_by_role("button", name="Pip's sounds")).to_have_count(0)
    expect(page.locator(PIP)).to_have_accessible_description(line)


@pytest.mark.parametrize("name, options", [THEMES[0], ("wide", {"viewport": {"width": 1920, "height": 1000}}),
                                           ("full", {"viewport": {"width": 2560, "height": 1200}})])
def test_the_pointer_on_pip_rolls_it_out_and_nothing_moves(opened, name, options):
    page = opened(**options, reduced_motion="no-preference")
    if name == "full":
        page.evaluate("document.documentElement.dataset.width = 'full'")
    settle(page)
    before = page.evaluate(LAYOUT_JS)
    snap(page, f"pip-bubble-rest-{name}")
    onto(page, PIP)
    out(page)
    settle(page)
    assert page.evaluate(LAYOUT_JS) == before
    assert page.evaluate(HIT_JS) is True
    say, pip = page.locator(SAY).bounding_box(), page.locator(SPOT).bounding_box()
    assert say["x"] + say["width"] <= pip["x"] + 1
    snap(page, f"pip-bubble-out-{name}")
    away(page)
    shut(page)
    settle(page)
    assert page.evaluate(LAYOUT_JS) == before


def test_the_pointer_can_cross_to_the_bubbles_speaker(opened):
    page = opened(reduced_motion="no-preference")
    settle(page)
    page.evaluate(WATCH_JS)
    onto(page, PIP)
    out(page)
    settle(page)
    say, pip = page.locator(SAY).bounding_box(), page.locator(SPOT).bounding_box()
    gap = ((say["x"] + say["width"] + pip["x"]) / 2, say["y"] + say["height"] / 2)
    page.mouse.move(*gap, steps=4)
    page.wait_for_timeout(700)                                   # resting between the two: there is no gap
    out(page)
    onto(page, PIP)
    page.mouse.move(gap[0], pip["y"] + pip["height"] - 6)        # a slanting way, under the bubble for a moment
    page.wait_for_timeout(100)
    onto(page, MUTE)
    page.wait_for_timeout(700)
    out(page)
    assert page.evaluate("rolled") == []
    page.mouse.down()
    page.mouse.up()
    expect(page.locator(MUTE)).to_have_attribute("aria-pressed", "false")
    away(page)                                                   # (a mouse's focus on the speaker doesn't hold it)
    shut(page)
    waited = page.evaluate("rolled")
    assert len(waited) == 1 and waited[0] >= 300, waited         # after a short delay, not at once


def test_the_keyboard_rolls_it_out_reaches_the_speaker_and_esc_rolls_it_up(opened):
    page = opened()
    page.locator('#tabs button[data-tab="today"]').focus()
    for _ in range(40):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.classList.contains('pip-btn')"):
            break
    else:
        pytest.fail("Tab never reached Pip")
    out(page)
    page.keyboard.press("Tab")
    expect(page.locator(MUTE)).to_be_focused()
    page.wait_for_timeout(700)
    out(page)
    page.keyboard.press("Tab")                                   # on to Play brief
    expect(page.locator(f"{HEAD} button.brief-play")).to_be_focused()
    shut(page)
    page.keyboard.press("Shift+Tab")                             # back: the speaker is rolled up, so Pip comes first
    expect(page.locator(PIP)).to_be_focused()
    out(page)
    page.keyboard.press("Escape")
    shut(page)
    expect(page.locator(PIP)).to_be_focused()


def test_a_trick_has_the_say_and_a_clicked_pip_doesnt_hold_the_bubble(opened):
    page = opened()
    page.locator(PIP).click()
    expect(page.locator(BUBBLE)).to_be_visible()
    expect(page.locator(SAY)).to_be_hidden()                     # one thing said at a time
    page.keyboard.press("Escape")
    expect(page.locator(BUBBLE)).to_have_count(0)
    expect(page.locator(SAY)).to_be_visible()                    # the pointer is still on Pip
    away(page)
    shut(page)


def test_clearing_the_list_brings_it_out_by_itself_and_it_rolls_back(opened):
    page = opened()
    while page.locator(CARDS).count() > 1:
        left = page.locator(CARDS).count()
        page.locator(f"{CARDS} .btn.act-skip").first.click()
        expect(page.locator(CARDS)).to_have_count(left - 1)
        shut(page)                                               # a recount is the routine line: it stays put
    page.locator(f"{CARDS} .btn.act-skip").first.click()
    expect(page.locator(LINE)).to_have_text("All caught up. Nicely done!")
    away(page)
    out(page)
    expect(page.locator(OPEN)).to_have_count(0, timeout=9000)


def test_a_cleared_queue_is_news(opened, watchlist):
    with_status(watchlist, "queued")
    page = opened("queue")
    shut(page)
    page.locator(".card.job .btn.act-remove").click()
    expect(page.locator(LINE)).to_have_text("Queue cleared. Nicely done!")
    out(page)


@pytest.mark.parametrize("status, line", [(200, "Saved. Nice tuning!"), (500, "That didn't save. The reason's below.")])
def test_a_save_is_answered_but_typing_is_not(opened, status, line):
    page = opened("settings")
    if status != 200:
        page.route(lambda url: url.endswith("/api/settings"), lambda route: route.fulfill(
            status=status, content_type="application/json", body='{"error": "the disk is full"}')
            if route.request.method == "POST" else route.continue_())
    page.locator("#set-tab-today").click()
    page.locator("#set-today input[type=number]").first.fill("7")
    expect(page.locator(LINE)).to_have_text(re.compile("^Unsaved changes"))
    shut(page)
    page.get_by_role("button", name="Save settings").first.click()
    expect(page.locator(LINE)).to_have_text(line)
    out(page)


# In the page: Today's header told each of these in turn, and whether its bubble is out after the last.
TOLD_JS = """states => {
  const head = todayHead();
  for (const s of states) head.say(s.phase ? s : { total: 5, shown: 5, had: 5, ...s });
  return "open" in head.el.querySelector('.pip-say').dataset;
}"""
LOADING, DONE = {"phase": "loading"}, {"total": 0, "shown": 0}


@pytest.mark.parametrize("states, news", [
    ([LOADING, {}], False),
    ([LOADING, DONE], False),                                    # how the page was found, not something just done
    ([LOADING, {"pending": "pay"}, {"paceMet": True}], False),
    ([{}, {"fresh": 2}], False),
    ([{}, {"extraFailed": True}], False),
    ([{}, {"arrived": 8}], True),
    ([{}, {"paceMet": True}], True),
    ([{}, DONE], True),
    ([{}, DONE, DONE], True),
], ids=["first", "found-done", "after-pay", "recount", "load-error", "just-in", "pace-met", "caught-up", "said-again"])
def test_what_counts_as_news(opened, states, news):
    assert opened().evaluate(TOLD_JS, states) is news


def test_news_that_is_out_of_date_rolls_back(opened):
    page = opened()
    assert page.evaluate(TOLD_JS.replace("return ", "window.told = head; return "), [{}, {"arrived": 3}]) is True
    page.evaluate("told.say({ total: 5, shown: 4, had: 5, checking: true })")
    page.wait_for_function("!('open' in told.el.querySelector('.pip-say').dataset)", timeout=2000)


def test_it_unrolls_with_motion_and_simply_shows_without(opened):
    moving, still = opened(reduced_motion="no-preference"), opened(reduced_motion="reduce")
    style = "(e, p) => getComputedStyle(e)[p]"
    assert "100%" in moving.eval_on_selector(SAY, style, "clipPath")
    assert moving.eval_on_selector(SAY, style, "transitionDuration") != "0s"
    assert still.eval_on_selector(SAY, style, "clipPath") == "none"
    for part in (SAY, LINE):
        assert still.eval_on_selector(part, style, "transitionDuration") == "0s", part
    onto(still, PIP)
    out(still)
    shown = [still.eval_on_selector(SAY, style, p) for p in ("opacity", "transform", "animationName")]
    assert shown == ["1", "none", "none"]
    away(still)
    shut(still)


def test_asked_for_while_the_page_loads_it_is_not_faint(opened):
    page = opened(hold="part=list")
    expect(page.locator("main .wait-screen")).to_be_visible(timeout=10000)
    shut(page)
    onto(page, PIP)
    out(page)
    expect(page.locator(SAY)).to_have_css("opacity", "1")
