# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
"""Settings' Job titles card in a real browser (headless Chromium through Playwright, skipped where it isn't
installed), on made-up rules of the long shape: the words every rule leaves out show once, each rule is one line, a
title tried says which rule lets it through or which word hides it, a save with no edits writes the patterns back
byte for byte, and a shared word taken out leaves every rule without it (Undo puts it back)."""

import pytest
import yaml

from .test_browser import browser, page, sync_api  # noqa: F401  (fixtures)
from .test_title_rules_js import RULES

expect = sync_api.expect


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": ["greenhouse:acme"], "state": "state.db", "cache": "cache",
        "filters": {"titles": RULES, "exclude_titles": ["contract"], "labels": {RULES[0]: "Data roles"}}},
        allow_unicode=True, width=10_000))
    return path


def test_the_titles_card_reads_the_rules_once_and_saves_them_as_written(page, watchlist):
    page.goto(page.url.split("#")[0] + "#settings/search")
    card = page.locator(".tr")
    expect(card.locator(".tr-head")).to_contain_text("4 rules")
    expect(card.locator(".tr-head")).to_contain_text("4 never-show words")
    never = card.locator(".tr-never")
    expect(never.locator(".rchip")).to_have_count(4)
    expect(card.locator(".rcard.rfold")).to_have_count(3)  # the plain-words title stays a chip
    expect(card.locator(".rcard.rfold").first).to_contain_text("Data roles")

    card.get_by_label("Try a job title").fill("Staff Data Scientist Engineer\nSenior Graphics Programmer")
    rows = card.locator(".tt-row")
    expect(rows).to_have_count(2, timeout=10000)
    expect(rows.nth(0).locator("mark.out")).to_have_text("Scientist")
    expect(rows.nth(1)).to_contain_text("Shown")

    page.get_by_role("button", name="Save settings").first.click()
    expect(page.locator(".snav [role=status]")).to_have_text("Saved.", timeout=10000)
    saved = yaml.safe_load(watchlist.read_text())["filters"]
    assert saved["titles"] == RULES and saved["labels"] == {RULES[0]: "Data roles"}  # byte for byte

    never.get_by_role("button", name="Remove scientist").click()
    expect(never.locator(".rchip")).to_have_count(3, timeout=10000)
    page.locator("#toastUndo").click()
    expect(never.locator(".rchip")).to_have_count(4, timeout=10000)
    never.get_by_role("button", name="Remove sales").click()
    expect(never.locator(".rchip")).to_have_count(3, timeout=10000)
    page.get_by_role("button", name="Save settings").first.click()
    expect(page.locator(".snav [role=status]")).to_have_text("Saved.", timeout=10000)
    saved = yaml.safe_load(watchlist.read_text())["filters"]
    assert saved["titles"] == [p.replace("sales|", "") for p in RULES]
    assert saved["labels"] == {RULES[0].replace("sales|", ""): "Data roles"}  # the name goes with its rule
    assert page.errors == []
