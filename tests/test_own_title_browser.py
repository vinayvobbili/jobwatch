"""A job's title, changed in the card's Edit: the card leads with yours, says what the posting calls the job after the
company, and an empty box goes back to it. Headless Chromium through Playwright; the jobs are made up. Skipped where
Playwright or its browser isn't installed."""
# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, jobs, page, sync_api, watchlist  # noqa: F401 (fixtures)

KEY = "greenhouse:acme:101"
POSTED, MINE, NEXT = "Senior Software Engineer, Platform", "Lead Software Engineer", "Staff Software Engineer"


def stored(watchlist):
    store = Store(config.load(watchlist).state)
    try:
        job = store.find(KEY)[0]
        return job.title, job.posted_title
    finally:
        store.close()


@pytest.fixture
def renamed(watchlist, jobs):
    """An application whose title the person changed. List it before `page`."""
    store = Store(config.load(watchlist).state)
    try:
        store.set_status([KEY], "applied")  # today: an older one folds away under "Gone quiet"
        store.set_title(KEY, MINE)
    finally:
        store.close()


def test_the_card_shows_yours_and_its_edit_changes_it(renamed, page, watchlist):
    page.goto(page.url.split("#")[0] + "#applied")
    card = page.locator(f'.card.app[data-key="{KEY}"]')
    title, hint = card.locator(".app-head .title"), card.locator(".posted-as")
    sync_api.expect(title).to_have_text(MINE)
    sync_api.expect(hint).to_have_text(f"posted as {POSTED}")
    assert hint.bounding_box()["y"] > title.bounding_box()["y"]  # under the title, never before it

    def edit(value=None):
        page.mouse.move(0, 0)  # left where Save was, it can sit on the redrawn card's edge and flicker its hover lift
        card.get_by_role("button", name="Edit", exact=True).click()
        box = card.locator("input.own-title")
        shown = box.input_value()
        if value is not None:
            box.fill(value)
        card.get_by_role("button", name="Save", exact=True).click()
        sync_api.expect(card.locator("input.own-title")).to_have_count(0)
        return shown

    assert edit(NEXT) == MINE
    sync_api.expect(title).to_have_text(NEXT)
    sync_api.expect(hint).to_have_text(f"posted as {POSTED}")
    assert stored(watchlist) == (NEXT, POSTED)
    assert edit("") == NEXT
    sync_api.expect(title).to_have_text(POSTED)
    sync_api.expect(hint).to_have_count(0)
    assert edit() == POSTED  # a save that leaves the box alone retitles nothing
    assert stored(watchlist) == (POSTED, "")
    assert page.errors == []
