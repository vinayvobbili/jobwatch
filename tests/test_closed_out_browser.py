"""A job found closed while Today shows it leaves at once, with a toast and an Undo, in a real browser (headless
Chromium through Playwright). Skipped where Playwright or its browser isn't installed."""

from jobwatch import config
from jobwatch.store import Store

from .conftest import TOKEN, request
from .test_triage_browser import browser  # noqa: F401 (a fixture)

AUTH = {"X-Jobwatch-Token": TOKEN}
KEY = "ashby:initech:c1"


def test_a_card_found_closed_leaves_today_and_undo_brings_it_back(browser, server, watchlist):  # noqa: F811
    assert request(server, "POST", "/api/fetch", {}, headers=AUTH)[0] == 200
    context = browser.new_context()
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#today")
    card = page.locator(f'[id="job-{KEY}"]')
    card.wait_for()
    store = Store(config.load(watchlist).state)
    store.set_closed(KEY, True)
    store.confirm_closed([KEY])
    page.evaluate("key => refreshTodayCard(key)", KEY)  # what a finished read of its posting does
    card.wait_for(state="detached")
    toast = page.locator("#toast")
    assert "left Today" in toast.inner_text()
    toast.get_by_role("button", name="Undo").click()
    card.wait_for()
    assert not store.find(KEY)[1]["closed"]
    store.close()
    assert errors == []
    context.close()
