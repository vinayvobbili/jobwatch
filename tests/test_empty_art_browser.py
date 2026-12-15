"""The Queue's empty state draws its picture and the first queued job gets Pip's cheer, once (headless Chromium through
Playwright; skipped where it isn't installed). The data is made up."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

from .test_browser import browser, jobs, page, sync_api, watchlist  # noqa: F401

expect = sync_api.expect


def test_an_empty_queue_shows_its_picture_and_the_first_queued_job_cheers_once(jobs, page):
    page.locator('[data-tab="queue"]').first.click()
    expect(page.locator(".empty.lively .art-queue svg")).to_be_visible()
    page.evaluate("firstQueuedCheer(); firstQueuedCheer()")
    expect(page.locator(".first-cheer")).to_have_count(1)
    assert page.errors == []
