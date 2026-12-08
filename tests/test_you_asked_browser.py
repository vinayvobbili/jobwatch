""""You asked" on a job's details in a real browser: saving an answer under "What you sent" brings the tile and the Ask
chip up to date, and removing it takes them away. Screenshots go to JOBWATCH_SHOTS when it is set. The data is made up.
"""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import snap
from .test_staffing_browser import open_page, shut

expect = sync_api.expect
KEY = "greenhouse:acme:101"


def test_saving_the_answers_brings_you_asked_up_to_date(jobs, browser, server, watchlist):
    store = Store(config.load(watchlist).state)
    store.set_status([KEY], "applied")
    store.close()
    page = open_page(browser, server)
    page.evaluate("key => openDetails(key)", KEY)
    dialog = page.locator("#dialog")
    tile = dialog.locator(".d-facts .d-fact", has_text="You asked")
    sent = dialog.locator(".sent")
    expect(sent).to_be_visible(timeout=15000)
    expect(tile).to_have_count(0)
    sent.get_by_role("button", name="Add answers").click()
    sent.get_by_placeholder("Question on the form").fill("What is your desired pay?")
    sent.get_by_placeholder("What you answered").fill("170K")
    sent.get_by_role("button", name="Save").click()
    expect(tile.locator(".val")).to_have_text("170K")
    expect(dialog.locator('.psrcs [data-src="ask"]')).to_contain_text("170K")
    expect(sent.locator("dd")).to_have_text("170K")
    expect(sent.locator("dd")).to_be_in_viewport()  # in place: you aren't thrown back to the top
    snap(page, "you-asked-tile")
    sent.get_by_role("button", name="Edit answers").click()
    sent.get_by_role("button", name="Remove this answer").click()
    sent.get_by_role("button", name="Save").click()
    expect(tile).to_have_count(0)
    shut(page)
