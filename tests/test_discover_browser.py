"""The first run's Where to look step, in a real browser (headless Chromium through Playwright): it starts looking by
itself, shows the companies as they're found and the end, and never holds the person up. The look itself
(/api/discover) is played back from made-up answers, so no board is read. Skipped where Playwright or its browser
isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name)

import json

import pytest
import yaml

from .test_browser import FILTERS, assert_no_object_text, browser, sync_api  # noqa: F401

expect = sync_api.expect


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({"companies": [], "filters": FILTERS, "state": "state.db", "cache": "cache"}))
    return path


def progress(done, found, finished=False):
    return {"total": 3, "done": done, "companies": len(found), "matching": sum(n for _, n in found),
            "watching": len(found), "failed": 0, "skipped": 0, "finished": finished,
            "found": [{"company": c, "jobs": n, "board": "greenhouse:example"} for c, n in found]}


def test_where_to_look_starts_by_itself_shows_what_it_finds_and_lets_you_go_on(browser, server):
    answers = iter([
        {"running": False, "progress": None, "error": "", "why": ""},                          # before any look
        {"running": True, "seconds": 0, "progress": progress(0, []), "error": "", "why": ""},  # the POST starting it
        {"running": True, "seconds": 2, "progress": progress(1, [("Globex Health", 2)]), "error": "", "why": ""},
        {"running": False, "seconds": 4, "progress": progress(3, [("Globex Health", 2), ("Initech", 1)], True),
         "error": "", "why": ""},
    ])
    last, started = {}, []

    def answer(route):
        if route.request.method == "POST":
            started.append(1)
        last.update(next(answers, last))
        route.fulfill(content_type="application/json", body=json.dumps(last))

    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/api/discover", answer)
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    page.evaluate("remember('onboarded', ''); onboarding.step = 2; renderOnboarding()")
    found = page.locator(".ob-find .ob-found .ob-co")
    expect(found).to_have_count(2, timeout=10000)
    expect(found.first).to_contain_text("Globex Health")
    expect(page.locator(".ob-find-done")).to_contain_text("Done in")
    expect(page.locator(".ob-find-end")).to_contain_text("Found 2 companies with 3 matching jobs")
    assert started == [1]
    page.get_by_role("button", name="Save and continue").click()
    expect(page.get_by_text("Step 4 of 4")).to_be_visible()
    assert errors == []
    assert_no_object_text(page)
    page.close()
