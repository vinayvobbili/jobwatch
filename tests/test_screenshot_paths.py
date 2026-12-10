"""Screenshots and videos show the watchlist's folder as ~/..., including on a view the page draws after the first
look (a Settings tab showed its temporary folder in a video). Skipped where Playwright or its browser isn't there."""

import importlib.util
import os
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SCREENSHOTS = Path(__file__).resolve().parents[1] / "scripts" / "screenshots.py"


def test_a_folder_stays_hidden_in_what_the_page_draws_later():
    spec = importlib.util.spec_from_file_location("screenshots_under_test", SCREENSHOTS)
    screenshots = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(screenshots)
    folder = Path("/tmp/demo-made-up")
    shown = f"{folder}{os.sep}jobwatch.yaml"
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(f"no browser: {e}")
        page = browser.new_page()
        page.set_content("<body><main></main></body>")
        screenshots.hide_folder(page, folder)
        page.evaluate("t => { document.querySelector('main').innerHTML = '<code>' + t + '</code>'; }", shown)
        assert page.inner_text("code") == "~/jobwatch.yaml"
        browser.close()
