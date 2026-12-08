"""The extension reloaded in a real Chromium while its content scripts are on pages: the copies left behind raise nothing,
the ones the new instance brings work as before. Its own browser: a reload takes the extension from under every page.
(tests/test_extension_orphaned.py runs each script's own case with node.)

Skipped unless Playwright and its Chromium are installed.
"""
# ruff: noqa: E501
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "chrome-extension" / "tools"))
import harness  # noqa: E402


@pytest.fixture
def stack():
    with sync_api.sync_playwright() as pw:
        try:
            with harness.demo_stack(pw) as demo:
                yield demo
        except harness.BrowserUnavailable as exc:
            pytest.skip(str(exc))


def watch_errors(stack, page, into: list):
    """Every uncaught error on the page, content scripts' own worlds included (Playwright's pageerror has only the page's)."""
    session = stack.context.new_cdp_session(page)
    session.on("Runtime.exceptionThrown", lambda e: into.append(
        (e["exceptionDetails"].get("exception") or {}).get("description") or e["exceptionDetails"]["text"]))
    session.send("Runtime.enable")


def developer_mode(stack):
    """On, as for anyone running an unpacked extension: with it off, Chromium disables one that reloads."""
    page = stack.context.new_page()
    page.goto("chrome://extensions")
    page.evaluate("() => chrome.developerPrivate.updateProfileConfiguration({inDeveloperMode: true})")
    page.close()


def reload_extension(stack):
    developer_mode(stack)
    page = stack.extension_page()
    page.evaluate("() => { setTimeout(() => chrome.runtime.reload(), 100); }")
    time.sleep(2)  # the old instance goes and the new one starts


def new_extension_page(stack):
    deadline = time.time() + 20
    while True:
        try:
            return stack.extension_page()
        except sync_api.Error:  # not back yet
            if time.time() > deadline:
                raise
            time.sleep(0.5)


def submit_with_an_answer(page, answer: str):
    page.fill("#question_4", answer)
    page.wait_for_timeout(1600)  # two presses closer than 1.5 s are one
    page.click("button[type=submit]")


def test_a_reload_leaves_no_error_behind_and_the_new_instance_works(stack):
    errors: list[str] = []
    drawing = stack.url("www.linkedin.com", "/jobs/view/4000000999/")
    stack.context.route(drawing + "*", lambda route: route.fulfill(content_type="text/html", body="<body><p>Loading</p></body>"))

    # a re-check and a read still waiting for their pages to draw, and a form being watched for the person's submit
    recheck, read = stack.context.new_page(), stack.context.new_page()
    form = stack.context.new_page()
    for page in (recheck, read, form):
        watch_errors(stack, page, errors)
    form.goto(stack.url("job-boards.greenhouse.io", "/initech/jobs/4001"))
    ext = stack.extension_page()
    assert harness.open_panel(ext, harness.tab_id_for(ext, form.url))["ok"]
    ext.close()
    recheck.goto(drawing + "#jobwatch-recheck")
    read.goto(drawing + "#jobwatch-read")
    harness.wait_until(lambda: "jobwatch:" in harness.shadow_text(read), 15, "the banner")

    reload_extension(stack)
    harness.wait_until(lambda: "was reloaded" in harness.shadow_text(read), 15, "the banner to say so")
    submit_with_an_answer(form, "Two weeks.")  # heard only by the copy left behind
    form.wait_for_timeout(1500)
    assert errors == []
    assert not recheck.is_closed() and not read.is_closed() and stack.server.answers == []

    # the person presses the icon again: the new instance's copy takes the old one's place on the same tab
    ext = new_extension_page(stack)
    assert harness.open_panel(ext, harness.tab_id_for(ext, form.url))["ok"]
    submit_with_an_answer(form, "Three weeks.")
    harness.wait_until(lambda: stack.server.answers, 15, "the answers to reach jobwatch from the new copy")
    sent = {a["question"]: a["answer"] for a in stack.server.answers[-1]["answers"]}
    assert sent["What is your notice period?"] == "Three weeks."
    assert errors == []
