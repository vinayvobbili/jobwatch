"""Every browser test skips itself where Playwright or Chromium is missing, so a check run without them would pass
without testing the page at all. scripts/check sets JOBWATCH_REQUIRE_BROWSER=1; with it, this test fails loudly (and
says how to fix it) instead of letting those skips go by. Without it (a bare `pytest` on a machine with no browser) it
skips, like the rest."""

import os

import pytest

REQUIRED = bool(os.environ.get("JOBWATCH_REQUIRE_BROWSER"))


@pytest.mark.skipif(not REQUIRED, reason="the browser tests are optional here (scripts/check requires them)")
def test_playwright_and_chromium_are_there_so_the_browser_tests_run():
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        pytest.fail("Playwright isn't installed, so every browser test is skipped: pip install -e '.[dev]'")
    with sync_playwright() as p:
        try:
            p.chromium.launch().close()
        except Error as e:
            pytest.fail("Chromium won't start, so every browser test is skipped: python -m playwright install chromium"
                        f" ({e.message.splitlines()[0]})")
