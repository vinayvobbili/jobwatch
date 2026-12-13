"""Apply's still-open look in a real browser (headless Chromium through Playwright): an open posting goes on to the form
from the one click; one found closed opens nothing, is marked closed, and offers "Open anyway". The look's answer is
made up here. Skipped where Playwright or its browser isn't installed."""

from jobwatch import stillopen

from .conftest import TOKEN, request
from .test_triage_browser import browser  # noqa: F401 (a fixture)

AUTH = {"X-Jobwatch-Token": TOKEN}
KEY = "ashby:initech:c1"


def test_apply_opens_an_open_posting_and_says_when_one_has_closed(browser, server, monkeypatch):  # noqa: F811
    assert request(server, "POST", "/api/fetch", {}, headers=AUTH)[0] == 200
    assert request(server, "POST", "/api/mark", {"keys": [KEY], "status": "queued"}, headers=AUTH)[0] == 200
    answer = {"state": "open"}
    monkeypatch.setattr(stillopen, "check", lambda cfg, store, key: {
        "key": key, "say": "Initech: the job is no longer accepting applications.", **answer})
    context = browser.new_context()
    context.route(lambda url: not url.startswith(f"http://127.0.0.1:{server}/"),  # the form is never fetched
                  lambda route: route.fulfill(content_type="text/html", body="<p>A form</p>"))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#queue")
    apply = page.locator(f'[id="job-{KEY}"] a.act-apply')
    href = apply.get_attribute("href")
    with context.expect_page() as opened:
        apply.click()
    opened.value.wait_for_url(href)
    opened.value.close()

    answer["state"] = "closed"
    apply.click()
    dialog = page.locator(".shut-dialog")
    dialog.wait_for()
    assert "no longer accepting applications" in dialog.inner_text()
    assert len(context.pages) == 1  # the waiting tab was shut
    with context.expect_page() as anyway:
        dialog.get_by_role("link", name="Open anyway").click()
    anyway.value.wait_for_url(href)
    assert dialog.count() == 0
    assert errors == []
    context.close()
