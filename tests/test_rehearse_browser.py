"""The rehearsal page in a real browser: the interviewer is a video-call tile centered above the question."""

import json

import pytest

from jobwatch import drill, rehearse

from . import test_rehearse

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


def test_a_sheets_own_interviewer_shows_in_every_state_with_no_mood_chips(tmp_path):
    (tmp_path / "dana.png").write_bytes(test_rehearse.PIXEL)
    sheet = tmp_path / "initech.html"
    sheet.write_text(test_rehearse.SHEET, encoding="utf-8")
    rehearse.sidecar(sheet).write_text(json.dumps(test_rehearse.DANA), encoding="utf-8")
    page_file = rehearse.write(sheet)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.goto(page_file.as_uri())
        assert page.locator("#whoname").inner_text() == "Dana Whitfield" and page.locator("#whorole").is_visible()
        assert page.locator("#moods").is_hidden()
        assert page.locator("#whosays").inner_text() == "“What changed for the crew?”"
        page.keyboard.press("Space")   # the countdown starts: listening, which has no line of its own here
        assert page.locator("#doing").text_content() == "Listening" and page.locator("#whosays").is_hidden()
        assert page.locator("#faces img.on").get_attribute("src").startswith("data:image/png;base64,")
        browser.close()


def test_a_male_interviewer_gets_a_local_male_voice_and_none_installed_falls_back(tmp_path):
    page_file = tmp_path / "rehearse.html"
    page_file.write_text(rehearse.build("Initech", [drill.Card("Why one queue per region?", "Latency.")]),
                         encoding="utf-8")
    voices = [{"name": "Samantha", "lang": "en-US", "localService": True},
              {"name": "Google UK English Male", "lang": "en-GB", "localService": False},   # online: never used
              {"name": "Daniel", "lang": "en-GB", "localService": True},
              {"name": "Thomas", "lang": "fr-FR", "localService": True}]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(page_file.as_uri())
        pick = "([voices, gender]) => (pickVoice(voices, gender) || {}).name || null"
        assert page.evaluate(pick, [voices, "male"]) == "Daniel"
        assert page.evaluate(pick, [voices, "female"]) == "Samantha"
        assert page.evaluate(pick, [voices[:1], "male"]) is None
        assert page.evaluate(pick, [voices, ""]) is None
        browser.close()
