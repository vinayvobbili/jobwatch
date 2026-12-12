"""Settings' "Open in reader" and editor pencil in a real browser (headless Chromium through Playwright), on a made-up
watchlist: the reader shows the file with a secret-looking value hidden, large and themed at laptop and wide widths;
the pencil reaches the opener (a harmless stand-in through JOBWATCH_EDITOR_CMD) and says so; another origin is refused.
Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

import pytest

from .conftest import TOKEN, request
from .test_browser import browser, sync_api, watchlist  # noqa: F401

expect = sync_api.expect


@pytest.mark.parametrize(("width", "scheme"), [(1280, "light"), (2560, "dark")])
def test_the_reader_and_the_pencil(browser, server, watchlist, tmp_path, monkeypatch, width, scheme):
    watchlist.write_text(watchlist.read_text() + "notes: {token: demo-secret-123, owner: Dana}\n")
    marker = tmp_path / "editor-ran"
    monkeypatch.setenv("JOBWATCH_EDITOR_CMD", f"touch {marker}")
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#settings/ai")
    button = page.get_by_role("button", name="Open in reader")
    button.click()
    dialog = page.locator(".wf-dialog")
    expect(dialog).to_contain_text("1 value hidden")
    expect(dialog).to_contain_text("token: ••••")
    assert "demo-secret-123" not in dialog.inner_text() and "owner: Dana" in dialog.inner_text()
    assert page.evaluate("innerWidth") == width and page.evaluate("document.documentElement.dataset.theme") == scheme
    assert .8 * width <= dialog.bounding_box()["width"] + 1 or dialog.bounding_box()["width"] >= 1300
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(button).to_be_focused()
    page.get_by_role("button", name="Open in your text editor").click()
    expect(page.locator(".wf-note")).to_have_text("Opened in your editor")
    assert marker.exists()
    foreign = request(server, "POST", "/api/watchlist/open", {}, headers={"X-Jobwatch-Token": TOKEN, "Origin": "http://evil.example"})
    assert foreign[0] == 403 and b"Only this page can open the file" in foreign[1]
    assert errors == []
    page.close()
