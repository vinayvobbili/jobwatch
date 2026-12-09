"""A page left open shows what changed elsewhere (the command line, MCP, the extension) when it is looked at again:
the tab's count and the open list, without taking away what is half typed. Skipped where Playwright or its browser
isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
from jobwatch import config
from jobwatch.store import Store
from jobwatch.web import App

from .test_browser import browser, jobs, page, sync_api, watchlist  # noqa: F401 (fixtures)

LOOK_AGAIN = "window.dispatchEvent(new Event('focus'))"


def test_the_open_queue_follows_a_change_made_elsewhere(watchlist, web, page):
    store = Store(config.load(watchlist).state)
    first = store.add("Initech", "Platform Engineer", status="queued")
    store.add("Globex", "Data Engineer", status="queued")
    page.click("#tabs button[data-tab=queue]")
    count = page.locator("#qcount .count")
    sync_api.expect(count).to_have_text("2")
    page.wait_for_load_state("networkidle")

    page.click(".queue-add")
    page.get_by_placeholder("Company").fill("Umbrella")
    App(watchlist).post_mark({"keys": [first.key], "status": "applied"})  # as the command line would
    page.evaluate(LOOK_AGAIN)
    sync_api.expect(count).to_have_text("1")
    sync_api.expect(page.locator(".an-layout .stat.lead .num")).to_have_text("1")  # the total says what the badge does
    page.wait_for_load_state("networkidle")
    assert page.get_by_placeholder("Company").input_value() == "Umbrella"  # the list waits while a form is filled in
    assert page.get_by_text("Platform Engineer").count()

    page.get_by_placeholder("Company").fill("")
    page.evaluate("document.activeElement.blur(); document.querySelector('main textarea').parentElement.remove()")
    page.evaluate(LOOK_AGAIN)
    sync_api.expect(page.get_by_text("Platform Engineer")).to_have_count(0)
    sync_api.expect(page.get_by_text("Data Engineer").first).to_be_visible()
    store.close()


def test_a_read_that_only_peeks_leaves_todays_jobs_new(watchlist, jobs):
    app = App(watchlist)
    before = app.get_counts({})["version"]
    assert {j["status"] for j in app.get_digest({"peek": ["1"]})["jobs"]} == {"new"}
    assert {j["status"] for j in app.get_digest({})["jobs"]} == {"new"}  # still new: the peek marked nothing
    assert app.get_counts({})["version"] == before  # and looking at Today is no change
