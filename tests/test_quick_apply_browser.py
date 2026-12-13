"""Quick apply, in a real browser (headless Chromium through Playwright): the Queue's jobs one at a time. A opens the
form in a new tab and nothing is marked applied without Yes to "Did you submit it?"; S skips and U takes it back.
What the server keeps is read back through the API. Skipped where Playwright or its browser isn't installed."""

import json

import pytest

from .conftest import TOKEN, request
from .test_triage_browser import browser, status_of  # noqa: F401 (browser is a fixture)

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
AUTH = {"X-Jobwatch-Token": TOKEN}


def test_apply_asks_first_skip_is_undoable_and_closed_jobs_are_left_out(browser, server):  # noqa: F811
    assert request(server, "POST", "/api/fetch", {}, headers=AUTH)[0] == 200
    today = json.loads(request(server, "GET", "/api/digest", headers=AUTH)[1])["jobs"]
    keys = [j["key"] for j in today[:3]]
    assert len(keys) == 3
    assert request(server, "POST", "/api/mark", {"keys": keys, "status": "queued"}, headers=AUTH)[0] == 200
    shut = keys[2]
    held = {"keys": [keys[1]], "status": "queued", "note": "2026-11-02: HOLD: waiting on a referral"}
    assert request(server, "POST", "/api/mark", held, headers=AUTH)[0] == 200  # a held job goes last
    assert request(server, "POST", "/api/prepare/open", {"key": shut, "did": "closed"}, headers=AUTH)[0] == 200

    context = browser.new_context(viewport={"width": 1600, "height": 1000})
    # no form is ever fetched: whatever is not this server answers blank
    context.route(lambda url: not url.startswith(f"http://127.0.0.1:{server}/"),
                  lambda route: route.fulfill(status=200, content_type="text/html", body="<p>A form</p>"))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#queue")
    page.locator(".qa-open").click()
    dialog = page.locator(".qa-dialog")
    card = dialog.locator(".qa-card")
    expect(dialog.locator(".tri-count")).to_have_text("1 of 2")  # the closed one is not in the run
    expect(card.locator('.qa-chip[data-id="tailor"]')).to_contain_text("Not built")
    first = card.get_attribute("data-key")
    assert first != shut

    def close_form(tab):  # the tab waits for the still-open look, then goes on to the form
        tab.wait_for_url(lambda url: url != "about:blank")
        tab.close()

    with context.expect_page() as form:
        page.keyboard.press("a")
    close_form(form.value)
    ask = dialog.locator(".qa-ask")
    expect(ask).to_be_visible()
    assert status_of(server, first) == "queued"  # opening the form records nothing
    page.keyboard.press("Enter")  # the focus is on "Not yet", never on Yes
    expect(card).not_to_have_attribute("data-key", first)
    assert status_of(server, first) == "queued"

    page.keyboard.press("y")  # nothing was asked about this job: Y does nothing
    second = card.get_attribute("data-key")
    page.keyboard.press("s")
    expect(dialog.locator(".tri-tally .s")).to_have_text("1")
    assert status_of(server, second) == "skipped"
    page.keyboard.press("u")
    expect(card).to_have_attribute("data-key", second)
    expect(dialog.locator(".tri-tally .s")).to_have_text("0")
    assert status_of(server, second) == "queued"

    assert second == keys[1]
    page.keyboard.press("a")  # on hold: it asks before anything opens
    hold = page.locator(".hold-dialog")
    expect(hold).to_contain_text("waiting on a referral")
    page.keyboard.press("y")  # the keys are the hold's while it is up
    assert status_of(server, second) == "queued"
    with context.expect_page() as form:
        hold.locator(".hold-go").click()
    close_form(form.value)
    expect(ask).to_be_visible()
    page.keyboard.press("y")
    expect(dialog.locator(".tri-tally .q")).to_have_text("1")
    assert status_of(server, second) == "applied"
    page.keyboard.press("u")
    expect(card).to_have_attribute("data-key", second)
    assert status_of(server, second) == "queued"

    page.keyboard.press("s")
    expect(dialog.locator(".tri-tally .s")).to_have_text("1")  # saved: a step while it is saving is ignored
    for _ in range(3):
        page.keyboard.press("n")
    expect(dialog.locator(".qa-counts .l b")).to_have_text("1")
    expect(dialog.locator(".qa-counts .s b")).to_have_text("1")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.locator(f'[id="job-{second}"]')).to_have_count(0)  # the Queue drawn again, without the skipped one
    assert errors == []
    context.close()
