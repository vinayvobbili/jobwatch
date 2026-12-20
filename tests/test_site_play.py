"""Clicking a video's thumbnail on the landing page plays it: the play button there is painted on the poster, and
Chrome ignores a click on a player that has not loaded its clip. Skipped where Playwright or its browser is missing."""

from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent / "site"
HOME = "http://jobwatch.localhost/"


def test_a_click_in_the_middle_of_each_thumbnail_starts_its_video():
    playwright = pytest.importorskip("playwright.sync_api")

    def serve(route):
        url = route.request.url
        if not url.startswith(HOME):
            return route.abort()
        path = SITE / (url[len(HOME):].split("?")[0] or "index.html")
        return route.fulfill(path=path) if path.is_file() else route.fulfill(status=404)

    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except playwright.Error as e:
            pytest.skip(f"no browser: {e}")
        page = browser.new_page()
        page.route("**/*", serve)
        page.goto(HOME)
        videos = page.locator("video")
        assert videos.count() == 8
        for i in range(videos.count()):
            video = videos.nth(i)
            video.evaluate("v => v.addEventListener('play', () => v.dataset.played = 'yes')")
            video.click()  # the middle, where the poster's play button is
            page.wait_for_function("i => document.querySelectorAll('video')[i].dataset.played === 'yes'",
                                   arg=i, timeout=5000)
        browser.close()
