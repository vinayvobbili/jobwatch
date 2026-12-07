"""A rehearse page opened from the page, in a real browser: it lands on its own address, a secure origin whose mic
(Chromium's fake device) and storage work, and from there the page's own address stays out of reach."""

import pytest

from jobwatch import APP_HOST, REHEARSE_HOST
from jobwatch.web import App

from .test_rehearse_site import folder  # noqa: F401 (a fixture)

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

FAKE_MIC = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]


def test_a_rehearse_page_gets_a_secure_origin_with_mic_and_storage(server, watchlist, folder):  # noqa: F811
    base = App(watchlist).get_interviews({})["sheets_base"]
    with sync_playwright() as p:
        browser = p.chromium.launch(args=FAKE_MIC)
        page = browser.new_page()
        refused = []
        page.on("console", lambda m: refused.append(m.text) if "Content Security Policy" in m.text else None)
        page.goto(f"http://{APP_HOST}:{server}{base}initech-call-rehearse.html")
        assert page.evaluate("[self.origin, isSecureContext]") == [f"http://{REHEARSE_HOST}:{server}", True]
        assert page.locator("#sheet").inner_text() == "Initech: interview prep"   # its one script ran
        page.keyboard.press("Space")
        page.keyboard.press("Space")   # the answer is shown: rate it Smooth, which is kept in this origin's storage
        page.keyboard.press("1")
        page.reload()
        assert page.locator("#card .badge").text_content() == "Last time: Smooth"
        tracks = "navigator.mediaDevices.getUserMedia({audio: true}).then(s => s.getAudioTracks().length)"
        assert page.evaluate(tracks) == 1
        assert page.evaluate("fetch('/rehearse/status').then(r => r.status)") == 200
        assert page.evaluate("fetch('/').then(r => r.status)") == 404
        reach = f"fetch('http://{APP_HOST}:{server}/api/settings').then(() => 'read', () => 'refused')"
        assert page.evaluate(reach) == "refused"
        assert refused and all("/api/settings" in m for m in refused), refused   # the policy refused only that call
        browser.close()
