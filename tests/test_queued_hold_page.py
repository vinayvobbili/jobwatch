"""Queuing a role on Today holds the company's other cards at once, with Snooze, without a reload. Made-up jobs."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

import json

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, chip, jobs, sync_api, watchlist  # noqa: F401

expect = sync_api.expect
FIRST = "lever:globex:aaaa-1111"
SECOND = "greenhouse:acme:101"


def at_globex(watchlist, key):
    store = Store(config.load(watchlist).state)
    try:
        job, _ = store.find(key)
        job.company_name = "Globex"
        with store.db:
            store.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))
    finally:
        store.close()


def test_queuing_one_role_holds_the_other_card_there(jobs, watchlist, browser, server):
    at_globex(watchlist, SECOND)
    page = browser.new_page()
    try:
        page.goto(f"http://127.0.0.1:{server}/#today")
        page.wait_for_load_state("networkidle")
        chip(page, "Posted within", "14d").click()  # Globex's posting is older than the default week
        other = page.locator(f'[id="job-{SECOND}"]')
        expect(other.locator("button.act-snooze")).to_have_count(0)
        page.locator(f'[id="job-{FIRST}"] button.act-queue').click()
        expect(other).to_contain_text("Hold off: you have 1 role queued at Globex")
        expect(other.locator("button.act-snooze")).to_have_count(1)
    finally:
        page.close()
