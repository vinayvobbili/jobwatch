"""The Applications tab's cards in a real browser: labelled fields (Next event, With, Follow up, ...) instead of a
sentence and a note, the notes kept off the card and read in a large dialog (Esc closes it, focus returns to the Notes
button, the arrows step to the next application with notes), and the follow-up day's label: always words ("Follow up
Dec 3 · tomorrow"), "after the round" when a round comes first, and nothing at all before a round. Skipped where
Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
from datetime import date, timedelta

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_app_statuses_browser import open_applications, settle
from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

expect = sync_api.expect

NOTE = "11/2: Recruiter screen booked.\n11/9: Sent the take-home.\n2026-11-20: Panel went well; waiting on the team."


def day(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def short(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


@pytest.fixture
def cards(watchlist):
    """Four made-up applications: one with a round ahead (with who and how) and a follow-up before it, one with a
    follow-up before its round, one with a follow-up after its round, and one with only a follow-up. List it before
    `page` in a test's arguments."""
    s = Store(config.load(watchlist).state)
    ahead = s.add("Initech", "Platform Engineer", status="interviewing", applied=day(-20), note=NOTE,
                  follow_up=day(1)).key
    s.add_round(ahead, kind="panel", day=day(2), time="15:00", length=45, who="Dana Lee (SVP Engineering), Sam Ortiz",
                mode="Zoom")
    s.add_round(ahead, kind="recruiter_screen", state="done", day=day(-9), outcome="Liked the platform work")
    before = s.add("Globex", "Data Analyst", status="interviewing", applied=day(-18), follow_up=day(3),
                   note="11/20: Phone screen done.").key
    s.add_round(before, kind="technical", day=day(6), time="10:00", mode="Teams")
    after = s.add("Umbrella", "Support Engineer", status="interviewing", applied=day(-15), follow_up=day(14)).key
    s.add_round(after, kind="technical", day=day(5), time="11:00", mode="Phone")
    s.add("Hooli", "Field Engineer", applied=day(-3), follow_up=day(10), note="Applied through a friend.")
    s.close()


def card(page, company):
    return page.locator(".card.app", has=page.locator(".meta b", has_text=company)).first


def test_a_card_has_labelled_fields_and_no_note_text(cards, page):
    open_applications(page)
    c = card(page, "Initech")
    expect(c.locator("[data-field=event] .ev-label")).to_have_text("Next event")
    expect(c.locator("[data-field=event] .ev-what")).to_contain_text("Panel")
    expect(c.locator("[data-field=event] .ev-day")).to_contain_text("3:00–3:45 PM")
    expect(c.locator("[data-field=event] .ev-how")).to_have_text("Zoom")
    expect(c.locator("[data-field=with] .fl-label")).to_have_text("With")
    expect(c.locator("[data-field=with] .fl-val")).to_contain_text("Dana Lee (SVP Engineering), Sam Ortiz")
    expect(c.locator("[data-field=last] .fl-label")).to_have_text("Last round")
    expect(c.locator("[data-field=last] .fl-val")).to_contain_text("Liked the platform work")
    # the notes are not on the card at all
    expect(c).not_to_contain_text("Recruiter screen booked")
    expect(c).not_to_contain_text("Sent the take-home")
    expect(c.locator(".note")).to_have_count(0)
    expect(c.locator(".notes-btn .nb")).to_have_text("3")
    assert page.errors == []


def test_the_follow_up_day_is_labelled_and_hidden_before_a_round(cards, page):
    open_applications(page)
    near = card(page, "Initech")  # its follow-up day is before its round: hidden
    expect(near.locator("[data-field=follow]")).to_have_count(0)
    expect(near.locator(".when-chip")).to_have_count(0)
    expect(card(page, "Globex").locator("[data-field=follow]")).to_have_count(0)
    after = card(page, "Umbrella")
    expect(after.locator("[data-field=follow] .fl-label")).to_have_text("Follow up")
    expect(after.locator("[data-field=follow] .fl-val")).to_have_text(f"{short(day(14))} · after the round")
    plain = card(page, "Hooli")
    expect(plain.locator("[data-field=follow] .fl-val")).to_have_text(f"{short(day(10))} · in 10 days")
    assert page.errors == []


def test_a_card_with_only_free_text_says_next_step(watchlist, page):
    s = Store(config.load(watchlist).state)
    s.add("Soylent", "Analyst", status="interviewing", applied=day(-10), next_step="Ask Pat about the team size")
    s.close()
    open_applications(page)
    c = card(page, "Soylent")
    expect(c.locator("[data-field=step] .ev-label")).to_have_text("Next step")
    expect(c.locator("[data-field=step] .ev-what")).to_have_text("Ask Pat about the team size")
    expect(c.locator("[data-field=event]")).to_have_count(0)


def test_notes_open_in_a_large_dialog_that_esc_closes_and_arrows_step(cards, page):
    open_applications(page)
    button = page.locator(".card.app .notes-btn").first
    key = button.evaluate("b => b.closest('.card').dataset.key")
    total = page.locator(".card.app .notes-btn").count()
    button.focus()
    button.click()
    dialog = page.locator(".dialog.ref-dialog")
    expect(dialog).to_be_visible()
    settle(page)
    box, view = dialog.bounding_box(), page.viewport_size
    assert box["height"] >= 0.8 * view["height"] and box["width"] >= min(0.8 * view["width"], 1200)
    expect(dialog.locator(".rk-count")).to_have_text(f"1 of {total}")
    page.keyboard.press("ArrowRight")
    expect(dialog.locator(".rk-count")).to_have_text(f"2 of {total}")
    page.keyboard.press("ArrowLeft")
    expect(dialog.locator(".rk-count")).to_have_text(f"1 of {total}")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.locator(f".card.app[data-key='{key}'] .notes-btn")).to_be_focused()
    assert page.errors == []


def test_the_timeline_keeps_every_entry_newest_first(cards, page):
    open_applications(page)
    card(page, "Initech").locator(".notes-btn").click()
    dialog = page.locator(".dialog.ref-dialog")
    expect(dialog.locator(".note-tl .nt")).to_have_count(3)
    texts = dialog.locator(".note-tl .nt-text").all_inner_texts()
    assert texts[0].startswith("Panel went well")
    assert texts[1].startswith("Sent the take-home")
    assert texts[2].startswith("Recruiter screen booked")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_cards_hold_in_a_narrow_frame(cards, page, scheme):
    page.set_viewport_size({"width": 390, "height": 800})
    page.evaluate(f"document.documentElement.dataset.theme = {scheme!r}")
    open_applications(page)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), scheme
    c = card(page, "Initech")
    expect(c.locator("[data-field=event]")).to_be_visible()
    box = c.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 391
    assert page.errors == []
