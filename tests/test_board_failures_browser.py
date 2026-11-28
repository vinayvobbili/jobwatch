"""Boards that fail, in a real browser: Activity's "Boards needing attention" group (a badge, the plain words, the raw
error folded away), Retry now with its ticker and its inline result, Resume and Remove with Undo, and the badge on the
board in Settings. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import time

import pytest
import yaml

from jobwatch import config, sources
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

LEVER = "lever:globex"
GLOBEX = "https://api.lever.co/v0/postings/globex?mode=json"
RAW = f"{GLOBEX}: HTTP 404"


@pytest.fixture
def paused(watchlist, web, page):
    """Globex's board gone for good and paused, and Acme's slow for two checks; Activity open on the boards."""
    store = Store(config.load(watchlist).state)
    for _ in range(3):
        store.save_board_failure(LEVER, "not_found", RAW)
    store.pause_board(LEVER)
    for _ in range(2):
        store.save_board_failure("greenhouse:acme", "slow", "https://boards-api.greenhouse.io/v1/boards/acme/jobs: "
                                 "The read operation timed out")
    store.close()
    page.goto(page.url.split("#")[0] + "#activity")
    page.wait_for_load_state("networkidle")


def row(page, entry):
    return page.locator(f'.health-row[data-entry="{entry}"]')


def test_activity_groups_the_boards_that_need_you_in_plain_words(page, paused):
    group = page.locator("#needs-attention")
    sync_api.expect(group).to_contain_text("Boards needing attention")
    gone = row(page, LEVER)
    sync_api.expect(gone.locator(".badge.health")).to_have_text("Paused: not found")
    sync_api.expect(gone).to_contain_text("Not found (404): this board no longer exists at that address")
    slow = row(page, "greenhouse:acme")
    sync_api.expect(slow.locator(".badge.health")).to_have_text("Slow")
    sync_api.expect(slow).to_contain_text("slow 2 of last 2 checks")
    # the raw error is a click away, not on the page
    sync_api.expect(gone.locator("details code")).to_be_hidden()
    gone.get_by_text("Details").click()
    sync_api.expect(gone.locator("details code")).to_have_text(RAW)
    # what a paused board offers, and what a flaky one does not (it is not paused: nothing to resume)
    assert gone.get_by_role("button", name="Resume").count() == 1
    assert slow.get_by_role("button", name="Resume").count() == 0
    for r in (gone, slow):
        assert r.get_by_role("button", name="Retry now").count() == 1
        assert r.get_by_role("button", name="Remove").count() == 1
    assert page.errors == []


def test_retry_now_shows_a_ticker_while_it_reads_and_the_answer_inline(page, paused, web):
    def slow_gone(body):
        time.sleep(1.5)
        return sources.NotFound(RAW)
    web.responses[GLOBEX] = slow_gone
    button = row(page, LEVER).get_by_role("button", name="Retry now")
    button.click()
    busy = row(page, LEVER).locator("button .busy-spin")
    sync_api.expect(busy).to_be_visible()
    sync_api.expect(row(page, LEVER).get_by_role("button", name="Retrying")).to_contain_text("s")  # the seconds
    note = row(page, LEVER).locator(".hl-note")
    sync_api.expect(note).to_have_text("Still failing: Not found (404): this board no longer exists at that address",
                                       timeout=10000)
    sync_api.expect(row(page, LEVER).get_by_role("button", name="Retry now")).to_be_enabled()
    assert page.errors == []


def test_retry_now_on_a_board_that_answers_clears_it_from_the_group(page, paused, web):
    web.responses[GLOBEX] = []
    row(page, LEVER).get_by_role("button", name="Retry now").click()
    sync_api.expect(page.locator(".toast", has_text="globex answers")).to_be_visible(timeout=10000)
    sync_api.expect(row(page, LEVER)).to_have_count(0)
    sync_api.expect(row(page, "greenhouse:acme")).to_have_count(1)
    assert page.errors == []


def test_resume_has_an_undo(page, paused, watchlist):
    row(page, LEVER).get_by_role("button", name="Resume").click()
    toast = page.locator(".toast")
    sync_api.expect(toast).to_contain_text("Resumed globex")
    sync_api.expect(row(page, LEVER)).to_have_count(0)
    toast.get_by_role("button", name="Undo").click()
    sync_api.expect(row(page, LEVER).locator(".badge.health")).to_have_text("Paused: not found")
    assert page.errors == []


def test_remove_takes_it_off_the_watchlist_and_undo_puts_it_back(page, paused, watchlist):
    row(page, LEVER).get_by_role("button", name="Remove").click()
    toast = page.locator(".toast")
    sync_api.expect(toast).to_contain_text("Removed globex from your watchlist")
    sync_api.expect(row(page, LEVER)).to_have_count(0)
    assert LEVER not in [b.entry for b in config.load(watchlist).boards]
    toast.get_by_role("button", name="Undo").click()
    sync_api.expect(row(page, LEVER)).to_have_count(1)
    assert [b.entry for b in config.load(watchlist).boards][1] == LEVER
    assert page.errors == []


def test_settings_marks_the_board_and_acts_in_place(page, paused, watchlist):
    page.goto(page.url.split("#")[0] + "#settings/search")
    page.wait_for_load_state("networkidle")
    card = page.locator(".company.health", has_text="globex")
    sync_api.expect(card.locator(".badge.health")).to_have_text("Paused: not found")
    card.get_by_role("button", name="Resume").click()
    sync_api.expect(page.locator(".company.health", has_text="globex")).to_have_count(0)
    # the watchlist is only ever changed by Remove or Save: Resume left it as it was
    assert [b.entry for b in config.load(watchlist).boards] == ["greenhouse:acme", LEVER]
    page.locator(".company.health", has_text="acme").locator(".health-row").get_by_role("button", name="Remove").click()
    sync_api.expect(page.locator(".company", has_text="acme")).to_have_count(0)
    # a Save afterwards does not bring it back or trip over the file having changed
    page.get_by_role("button", name="Save settings").first.click()
    sync_api.expect(page.locator(".snav [role=status]")).to_have_text("Saved.", timeout=10000)
    saved = yaml.safe_load(watchlist.read_text())["companies"]
    assert "greenhouse:acme" not in [c if isinstance(c, str) else f"{c['source']}:{c['board']}" for c in saved]
    assert page.errors == []
