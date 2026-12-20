"""A Today card scattered from your application at its company says to hold off, naming that application as a link;
a role only queued there holds nothing. Made-up jobs."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

from jobwatch import config
from jobwatch.store import Store
from jobwatch.watch import save_job

from .test_browser import browser, chip, jobs, sync_api, watchlist  # noqa: F401

expect = sync_api.expect
ML = "lever:globex:aaaa-1111"  # Machine Learning Engineer at Globex


def test_a_scattered_role_holds_off_and_links_the_application_it_names(jobs, watchlist, browser, server):
    store = Store(config.load(watchlist).state)
    try:
        save_job(store, company="Globex", title="Sales Director", status="applied")
        save_job(store, company="Globex", title="Account Executive", status="queued")  # queued: never a reason
    finally:
        store.close()
    page = browser.new_page()
    try:
        page.goto(f"http://127.0.0.1:{server}/#today")
        page.wait_for_load_state("networkidle")
        chip(page, "Posted within", "14d").click()  # Globex's posting is older than the default week
        card = page.locator(f'[id="job-{ML}"]')
        expect(card).to_contain_text("Hold off: it's a different kind of role from your Sales Director application "
                                     "at Globex")
        link = card.locator(".verdict .inlink")
        expect(link).to_have_text("your Sales Director application")
        link.click()
        expect(page.locator("#dialog h2")).to_have_text("Sales Director")
    finally:
        page.close()
