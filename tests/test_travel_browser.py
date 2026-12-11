"""The travel limit on the page: the figure on a card after the company line, and Settings' chips that save the limit.
Headless Chromium through Playwright; the job is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

import pytest
import yaml

from jobwatch import config
from jobwatch.store import Store
from jobwatch.watch import save_job

from .test_browser import browser, sync_api  # noqa: F401

expect = sync_api.expect


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({"companies": ["greenhouse:acme"], "filters": {"locations": ["remote"]},
                                    "state": "state.db", "cache": "cache"}))
    return path


def test_the_card_shows_the_travel_and_a_limit_set_in_settings_leaves_it_out(browser, server, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    job, _ = save_job(store, company="Initech", title="Solutions Engineer", location="Remote",
                      text="This role requires 50% travel.")
    store.set_status([job.key], "new")
    store.close()
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#settings/filters")
    field = page.locator("#set-filters")
    field.get_by_role("button", name="25%", exact=True).click()
    page.get_by_role("button", name="Save settings").first.click()
    expect(page.get_by_text("Saved.", exact=True)).to_be_visible()
    assert yaml.safe_load(watchlist.read_text())["filters"]["max_travel"] == 25

    page.goto(f"http://127.0.0.1:{server}/#today")
    page.reload()
    card = page.locator(f'[id="job-{job.key}"]')
    expect(card.locator(".jc-meta .badge.travel.over")).to_have_text("50% travel: over your limit")
    expect(card.locator(".badge.knockout")).to_have_count(0)  # one badge for one fact
    expect(card.get_by_role("button", name="Apply anyway")).to_be_visible()
    assert errors == []
    page.close()
