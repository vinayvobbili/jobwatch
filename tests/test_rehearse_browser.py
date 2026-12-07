"""The rehearsal page in a real browser: the interviewer is a video-call tile centered above the question."""

import pytest

from jobwatch import drill, rehearse

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright


def _center(box):
    return box["x"] + box["width"] / 2


def test_the_interviewer_sits_centered_above_the_question(tmp_path):
    page_file = tmp_path / "rehearse.html"
    card = drill.Card("Why one queue per region?", "Latency. Each region drains its own.")
    page_file.write_text(rehearse.build("Initech", [card]), encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 1000})
        page.add_init_script("localStorage.setItem('jobwatch-rehearse:display', JSON.stringify({width: 'wide'}))")
        page.goto(page_file.as_uri())
        frame, question = page.locator("#frame").bounding_box(), page.locator("#card .q").bounding_box()
        stage = page.locator("#card .stage").bounding_box()
        assert frame["y"] + frame["height"] <= question["y"]
        assert abs(_center(frame) - _center(question)) < 2 and abs(_center(stage) - _center(question)) < 2
        page.locator("#interviewer").uncheck()
        assert page.locator("#who").is_hidden() and page.locator("#whoplain").is_visible()
        browser.close()
