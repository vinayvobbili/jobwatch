"""Search words in Settings, in a real browser: a board with a search of its own shows its words, takes new ones and
saves them to the watchlist; another board has no such box. A made-up board. Skipped without Playwright."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import pytest
import yaml

from jobwatch import config

from .test_browser import FILTERS, browser, page, sync_api  # noqa: F401 (fixtures)

INITECH = "workday:initech.wd5/External"


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": ["greenhouse:acme", {"source": "workday", "board": "initech.wd5/External", "name": "Initech",
                                          "search_words": ["robotics"]}],
        "filters": FILTERS, "state": "state.db", "cache": "cache"}))
    return path


def card(page, entry):
    return page.locator(".companies .company", has_text=entry)


def test_a_searched_boards_words_are_shown_edited_and_saved(page, watchlist):
    page.goto(page.url.split("#")[0] + "#settings/companies")
    page.wait_for_load_state("networkidle")
    initech = card(page, INITECH)
    sync_api.expect(initech.locator(".also")).to_have_text("robotics")
    # the card's name block is not styled as the who-to-contact panel, which shares its class
    assert initech.locator(".who").evaluate("e => getComputedStyle(e).borderTopWidth") == "0px"
    card(page, "greenhouse:acme").get_by_role("button", name="Edit").click(force=True)
    assert page.locator(".company.editing").get_by_label("Search words").count() == 0
    initech.get_by_role("button", name="Edit").click(force=True)
    box = page.locator(".company.editing").get_by_label("Search words")
    assert box.input_value() == "robotics"
    box.fill("robotics, compiler engineer, ")
    page.locator(".company.editing").get_by_role("button", name="Done").click()
    sync_api.expect(initech.locator(".also")).to_have_text("robotics, compiler engineer")
    page.get_by_role("button", name="Save settings").first.click()
    sync_api.expect(page.locator(".snav [role=status]")).to_have_text("Saved.", timeout=10000)
    assert config.load(watchlist).boards[1].search_words == ("robotics", "compiler engineer")
    initech.get_by_role("button", name="Edit").click(force=True)  # emptied: taken off
    page.locator(".company.editing").get_by_label("Search words").fill("")
    page.locator(".company.editing").get_by_role("button", name="Done").click()
    page.get_by_role("button", name="Save settings").first.click()
    sync_api.expect(page.locator(".snav [role=status]")).to_have_text("Saved.", timeout=10000)
    page.wait_for_load_state("networkidle")
    assert config.load(watchlist).boards[1].search_words == ()
    assert page.errors == []


def test_the_editor_focuses_the_name_at_once_never_a_beat_later(page):
    """A focus left to a timer could come after another box was picked, and the typing went into the name (CI lost
    the new search words that way)."""
    page.goto(page.url.split("#")[0] + "#settings/companies")
    page.wait_for_load_state("networkidle")
    initech = card(page, INITECH)
    sync_api.expect(initech.locator(".also")).to_have_text("robotics")
    assert initech.get_by_role("button", name="Edit").evaluate("""async edit => {
        edit.click();
        await null;  // microtasks only: no timer has had its turn
        return document.activeElement === document.querySelector(".company.editing input");
    }""")
