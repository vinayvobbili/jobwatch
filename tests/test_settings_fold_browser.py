# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
"""Settings' long cards fold (settings-fold.js), in a real browser: a watchlist of many companies starts folded with its
count in the title button, the button opens and closes it, and this browser remembers the choice after a reload."""

import pytest
import yaml

from .test_browser import browser, page, sync_api  # noqa: F401  (fixtures)

expect = sync_api.expect


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": [f"greenhouse:company{n}" for n in range(20)], "state": "state.db", "cache": "cache"}))
    return path


def test_a_long_companies_card_starts_folded_with_its_count_and_remembers_being_opened(page, watchlist):
    page.goto(page.url.split("#")[0] + "#settings/search")
    head = page.get_by_role("button", name="Companies you watch, 20")
    expect(head).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#set-companies .companies")).to_be_hidden()
    head.click()
    expect(head).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#set-companies .company")).to_have_count(20)
    page.reload()
    expect(page.get_by_role("button", name="Companies you watch, 20")).to_have_attribute("aria-expanded", "true")
    assert page.evaluate("localStorage.getItem('jobwatch.settings.fold.companies')") == "0"
