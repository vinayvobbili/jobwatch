"""The Coaching tab in a real browser (headless Chromium through Playwright): the old #skills address lands on its
Skills section, the Resume section checks a made-up resume (read by patterns: no model in tests, and it says so),
its longer reading opens in a large window the arrows step through, and a Profile tick is kept across a reload.
Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

import pytest

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_coaching import RESUME

expect = sync_api.expect


@pytest.fixture
def coached(watchlist):
    (watchlist.parent / "resume.txt").write_text(RESUME)
    watchlist.write_text(watchlist.read_text() + "resume: resume.txt\n")
    return watchlist


def test_coaching_sections_old_address_checks_reading_and_ticks(coached, jobs, browser, server):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    base = f"http://127.0.0.1:{server}/"
    page.goto(base + "#skills")
    expect(page.locator('.coach-tile[data-sec="skills"]')).to_have_attribute("aria-selected", "true", timeout=10000)
    expect(page.locator("main .coach-intro h2")).to_have_text("Skills to build")
    assert page.url.endswith("#coaching/skills") or page.url.endswith("#skills")

    page.locator('.coach-tile[data-sec="resume"]').click()
    expect(page.locator(".card.coach-check")).to_have_count(6, timeout=10000)
    assert page.url.endswith("#coaching/resume")
    expect(page.locator(".coach-chip").first).to_have_text("Read by pattern matching")
    expect(page.locator('.card.coach-check[data-state="fix"]').first).to_be_visible()
    page.locator(".card.coach-check .cc-more").first.click()
    dialog = page.locator(".coach-dialog")
    expect(dialog.locator(".rk-count")).to_have_text("1 of 6")
    page.keyboard.press("ArrowRight")
    expect(dialog.locator(".rk-count")).to_have_text("2 of 6")
    meaning = "What changed because of your work, such as money saved, time cut, users won or a risk removed."
    expect(dialog.locator("abbr.coach-term").first).to_have_attribute("title", meaning)
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)

    page.locator('.coach-tile[data-sec="profile"]').click()
    tick = page.get_by_role("checkbox", name="A headline that names the job you want")
    tick.click()
    expect(page.locator('.coach-tile[data-sec="profile"] .ct-badge')).to_have_text("1 of 11", timeout=10000)
    page.reload()
    expect(page.get_by_role("checkbox", name="A headline that names the job you want")).to_have_attribute(
        "aria-checked", "true", timeout=10000)
    for theme in ("dark", "light"):  # both themes draw without a script error
        page.emulate_media(color_scheme=theme)
        page.locator('.coach-tile[data-sec="resume"]').click()
        expect(page.locator(".card.coach-check")).to_have_count(6, timeout=10000)
    assert errors == []
    assert_no_object_text(page)
    page.close()
