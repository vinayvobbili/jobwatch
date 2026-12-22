"""A company's limit on applications on the Queue's card in a real browser (card-limit.js): with Acme's one application
of the window used, its queued role carries the chip after the company line (never before the title) saying when the
next one opens, and sits under Not now. Screenshots go to JOBWATCH_SHOTS when it is set. The data is made up."""
# ruff: noqa: F811  (the fixtures come from the other browser tests by name)

from jobwatch import applylimit, config
from jobwatch.store import Store

from .test_apply_next_browser import ACME, queue, watchlist  # noqa: F401
from .test_browser import browser, jobs, sync_api  # noqa: F401
from .test_loading_screen_browser import snap

expect = sync_api.expect


def test_the_card_says_the_limit_is_used_and_when_it_opens(browser, server, queue, watchlist):
    store = Store(config.load(watchlist).state)
    try:
        applylimit.set_limit(store.db, "Acme", 1, 60)  # the fixture's Acme application this week uses it
    finally:
        store.close()
    page = browser.new_page(color_scheme="dark", viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#queue")
    page.wait_for_load_state("networkidle")
    card = page.locator(f'[id="job-{ACME}"]')
    chip = card.locator(".jc-meta .badge.applimit")
    expect(chip).to_contain_text("1 of 1 used, opens ")
    expect(chip).to_have_attribute("data-full", "1")
    expect(card.locator(".an-why")).to_contain_text("Application limit: Acme takes 1 application per 60 days")
    snap(page, "apply-limit-dark")
    assert errors == []
