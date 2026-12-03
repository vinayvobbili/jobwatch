"""In a real browser: only the person's own input marks the prod page as used, which is what keeps the daily
`jobwatch deploy --if-idle` from restarting it under them. A tab left open overnight keeps asking for things on its own
(the notices every minute, the polls): that is not use. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (the `browser` argument is the fixture imported from test_browser)
from __future__ import annotations

import pytest

from jobwatch import config, deploy

from .test_browser import browser, sync_api  # noqa: F401 (fixtures)
from .test_deploy_chip_browser import open_page  # noqa: F401 (fixture)


@pytest.fixture
def used(watchlist):
    return deploy.used_file(config.load(watchlist).state)


def ask_on_its_own(page):
    """What an open tab asks with nobody there: the notices (every minute) and the waiting updates."""
    with page.expect_response("**/api/activity?notable=1*"):
        page.evaluate("watchNotices()")
    with page.expect_response("**/api/deploy"):
        page.evaluate("checkDeploy()")


def test_an_open_tab_nobody_touches_is_not_in_use(open_page, used):
    page = open_page("prod")  # loading it, as the reload after a deploy does, isn't use either
    ask_on_its_own(page)
    # what a script makes up isn't the person
    page.evaluate("""['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart']
        .forEach(t => document.body.dispatchEvent(new Event(t, {bubbles: true})))""")
    ask_on_its_own(page)
    assert not used.exists()
    assert page.errors == []


@pytest.mark.parametrize("act", [
    lambda page: page.mouse.move(200, 300),
    lambda page: page.mouse.click(5, 300),
    lambda page: page.keyboard.press("Shift"),
    lambda page: page.mouse.wheel(0, 200),
], ids=["move", "click", "key", "wheel"])
def test_the_persons_own_input_marks_it(open_page, used, act):
    page = open_page("prod")
    assert not used.exists()
    with page.expect_response("**/api/used") as said:
        act(page)
    assert said.value.ok and used.exists()
    assert page.errors == []


def test_a_move_the_browser_makes_at_the_corner_is_not_use(open_page, used):
    """Chromium on Linux can send one as a page opens: trusted, at (0, 0), gone nowhere."""
    page = open_page("prod")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/api/used") else None)
    page.evaluate("addEventListener('pointermove', e => { window.sawMove = e.isTrusted })")
    page.mouse.move(0, 0)  # where the mouse already is
    page.wait_for_function("window.sawMove")
    page.wait_for_timeout(200)
    assert asked == [] and not used.exists()


def test_the_note_of_use_finishes(open_page, used):
    """Its answer is read to the end. Left unread, Chromium on Linux held the request open, and a page that had said
    it while loading never went quiet."""
    page = open_page("prod")
    with page.expect_event("requestfinished", lambda r: r.url.endswith("/api/used")):
        page.mouse.move(200, 300)


def test_input_is_said_at_most_every_half_minute(open_page, used):
    page = open_page("prod")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/api/used") else None)
    with page.expect_response("**/api/used"):
        page.mouse.move(200, 300)
    for x in range(210, 300, 10):
        page.mouse.move(x, 300)
    page.keyboard.press("Shift")
    page.wait_for_timeout(200)
    assert len(asked) == 1
    page.evaluate("usedSaid -= USED_SAY_MS")  # half a minute later
    with page.expect_response("**/api/used"):
        page.mouse.move(400, 300)
    assert len(asked) == 2


def test_the_dev_page_says_nothing(open_page, used):
    page = open_page("dev")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/api/used") else None)
    page.mouse.click(5, 300)
    page.wait_for_timeout(200)
    assert asked == [] and not used.exists()
