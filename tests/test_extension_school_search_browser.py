"""The extension, loaded into Chromium, on a Greenhouse-style form with two Education entries whose School dropdown is a
server search (demo/greenhouse-education.html): seen live, both Schools went to Need you while the Degrees filled.
Each School is searched for and picked, the profile's own school for that entry's degree. Made-up schools.
Skipped unless Playwright and its Chromium are installed.
"""

from __future__ import annotations

import contextlib
import sys
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "chrome-extension" / "tools"))
import harness  # noqa: E402

EDUCATION = [
    {"school": "Globex Institute of Technology", "degree": "MS in Computer Science", "level": "Master's",
     "field": "Computer Science"},
    {"school": "University of Springfield", "degree": "BS in Physics", "level": "Bachelor's", "field": "Physics"},
]


@pytest.fixture(scope="module")
def stack():
    with sync_api.sync_playwright() as pw, contextlib.ExitStack() as scope:
        try:
            demo = scope.enter_context(harness.demo_stack(pw, fast_lists=True))
        except harness.BrowserUnavailable as exc:
            pytest.skip(str(exc))
        yield demo


def test_each_school_is_searched_for_and_its_own_degrees_school_picked(stack):
    stack.server.education = EDUCATION
    url = stack.url("job-boards.greenhouse.io", "/umbrella/jobs/5001")
    page = stack.context.new_page()
    page.goto(url)
    panel = harness.side_panel(stack, url)
    try:
        harness.press_fill_this_application(panel)
        shown = page.evaluate("() => [...document.querySelectorAll('.education--form')].map((f) =>"
                              " [...f.querySelectorAll('.select__single-value')].map((v) => v.textContent))")
        # the exact name, never the list's longer "- Online" or "at Shelbyville" entry; entry 1 the first degree
        assert shown == [["Globex Institute of Technology", "Master's Degree"],
                         ["University of Springfield", "Bachelor's Degree"]]
        assert page.evaluate("window.__submits") == 0
    finally:
        panel.close()
        page.close()
        stack.server.education = []
