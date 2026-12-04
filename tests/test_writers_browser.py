"""Settings > AI & fit scores shows which model writes what: a row per task with its writers in order, what may leave
this computer, and the API credit's spend. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import pytest

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

SETTINGS = """scoring:
  backend: agy
  fallback:
  - claude:claude-sonnet-5-5 until 2099-12-20
  - local
  credit: {daily_usd: 5, total_usd: 85}
reply:
  followup_agy: true
"""


@pytest.fixture
def card(page, watchlist):
    watchlist.write_text(watchlist.read_text() + SETTINGS)
    page.goto(page.url.split("#")[0] + "#settings/ai")
    page.reload()
    page.wait_for_load_state("networkidle")
    sync_api.expect(page.locator("#set-writers [data-writer]").first).to_be_visible(timeout=10000)
    return page


def test_the_drafts_show_claude_then_agy_then_this_computer(card):
    for task in ("followup", "contact"):
        row = card.locator(f'#set-writers [data-writer="{task}"]')
        steps = row.locator(".wr-step b").all_inner_texts()
        assert steps[:3] == ["Claude API", "agy", "This computer"]
        sync_api.expect(row.locator(".wr-tag.away")).to_be_visible()
        sync_api.expect(row).to_contain_text("the person's first name")
    sync_api.expect(card.locator('#set-writers [data-writer="stories"] .wr-tag.here')).to_be_visible()
    credit = card.locator("#set-writers [data-writer-credit]")
    sync_api.expect(credit).to_contain_text("$0.00 of $85.00")
    sync_api.expect(credit).to_contain_text("ends Dec 20")
    assert card.errors == []
