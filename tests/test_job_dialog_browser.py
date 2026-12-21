"""The job dialog gives the whole width to the job: Pip is a round button at its corner whose panel opens on a click
(the job's own chat) and shuts with Esc before the dialog does, and the posting is folded until asked for. Headless
Chromium through Playwright, over made-up jobs."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

from .test_browser import browser, chip, jobs, page, sync_api  # noqa: F401

expect = sync_api.expect


def test_pip_is_a_corner_button_and_the_posting_is_folded_until_opened(jobs, page):
    chip(page, "Posted within", "14d").click()
    page.locator(".btn.act-details").first.click()
    panel, fab = page.locator("#dialog .jd-pip-panel"), page.locator("#dialog .jd-pip-fab")
    expect(fab).to_be_visible()
    expect(panel).to_be_hidden()  # closed each time a job opens
    expect(page.locator("#dialog .job-chat")).to_have_count(0)
    posting = page.locator("#dialog .jd-posting")
    expect(posting).to_have_count(1)
    assert posting.get_attribute("open") is None
    expect(posting.locator("summary")).to_contain_text("Read the posting")
    posting.locator("summary").click()
    expect(posting.locator(".jd-posting-text")).to_be_visible()
    fab.click()
    expect(panel).to_be_visible()
    expect(panel.locator(".cd-head")).to_contain_text("Ask Pip about")
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()
    expect(page.locator("#overlay")).to_be_visible()  # the first Esc closed only the panel
    page.keyboard.press("Escape")
    expect(page.locator("#overlay")).to_be_hidden()
    assert page.errors == []
