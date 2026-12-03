"""A round's Prep sheet button in a real browser: it opens the sheet written for that round (the tooltip names it
before the click), and a menu of all the application's sheets stands in when nothing tells them apart. Skipped where
Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import os
import re
import time
from datetime import date, timedelta

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

KEY = "manual:initech:field-engineer"


def sheet(folder, name, title):
    (folder / name).write_text(f"<html><head><title>{title}</title></head><body><h1>{title}</h1></body></html>")


def seed(watchlist, sheets):
    """Initech's panel round (done, two days ago) and VP round (next, in five days), and the sheets given as
    {file: title}. The watchlist names the folder, so this runs before the page's server starts."""
    folder = watchlist.parent / "prep"
    folder.mkdir()
    watchlist.write_text(watchlist.read_text() + "prep:\n  sheets: prep\n")
    for name, title in sheets.items():
        sheet(folder, name, title)
    store = Store(config.load(watchlist).state)
    store.add("Initech", "Field Engineer", status="interviewing")
    past, ahead = date.today() - timedelta(days=2), date.today() + timedelta(days=5)
    store.add_round(KEY, kind="panel", day=past.isoformat(), who="Dana Lee", state="done")
    store.add_round(KEY, kind="executive", day=ahead.isoformat(), time="15:00", length=45, who="Sam Ortiz",
                    mode="Teams")
    store.close()
    return past, ahead


@pytest.fixture
def two_dated(watchlist):
    past, ahead = date.today() - timedelta(days=2), date.today() + timedelta(days=5)
    seed(watchlist, {"initech-panel.html": f"Initech Panel Interview, {past.month}/{past.day}",
                     "initech-vp.html": f"Initech SR VP Round with Sam Ortiz, {ahead.month}/{ahead.day}"})


@pytest.fixture
def two_undated(watchlist):
    seed(watchlist, {"initech-older.html": "Initech prep, first pass",
                     "initech-newer.html": "Initech prep, second pass"})
    os.utime(watchlist.parent / "prep" / "initech-older.html", (time.time() - 60,) * 2)  # both since the panel


@pytest.fixture
def only_the_panels(watchlist):
    """The VP round has no sheet: the only one is the panel's, which the note still names."""
    past = date.today() - timedelta(days=2)
    seed(watchlist, {"initech-panel.html": f"Initech Panel Interview, {past.month}/{past.day}"})
    ahead = date.today() + timedelta(days=5)
    store = Store(config.load(watchlist).state)
    store.track(KEY, note="Prep sheet: prep/initech-panel.html", next_step=f"VP round with Sam {ahead:%m/%d} 3:00 PM")
    store.close()


def open_details(page):
    with page.expect_response(lambda r: "/api/job?" in r.url):
        page.evaluate(f"openDetails({KEY!r})")
    sync_api.expect(page.locator("#dialog .rounds .rnode.upnext")).to_be_visible()


def test_the_next_round_opens_the_sheet_written_for_it_and_says_which(two_dated, page):
    open_details(page)
    nxt = page.locator("#dialog .rounds .rnode.upnext")
    button = nxt.get_by_role("link", name="Prep sheet")
    sync_api.expect(button).to_have_attribute("title", re.compile(r'^Opens "Initech SR VP Round with Sam Ortiz'))
    with page.context.expect_page() as opened:
        button.click()
    sheet_tab = opened.value
    sheet_tab.wait_for_load_state("domcontentloaded")
    assert sheet_tab.title().startswith("Initech SR VP Round with Sam Ortiz")  # not the older panel sheet
    sheet_tab.close()
    done = page.locator("#dialog .rounds .rnode.done").get_by_role("link", name="Prep sheet")
    sync_api.expect(done).to_have_attribute("href", re.compile(r"/initech-panel\.html$"))  # its own date's
    assert page.errors == []


def test_a_round_with_no_sheet_says_so_and_never_starts_with_the_last_rounds(only_the_panels, page):
    page.evaluate("location.hash = '#interviews'")
    meeting = page.locator(".card.interview")
    sync_api.expect(meeting.locator(".badge.round")).to_have_text("VP / exec round")  # the booked round's kind
    sync_api.expect(meeting.locator(".meta .pay.none")).to_have_text("pay not posted")
    card = page.locator(".sheet-none")
    sync_api.expect(card).to_contain_text("No prep sheet for this round yet")
    sync_api.expect(card).to_contain_text("initech-sam.html")  # how to make one
    sync_api.expect(card.get_by_role("button", name="Build one from the posting")).to_be_visible()
    sync_api.expect(page.locator(".sheet-chip")).to_have_count(0)  # nothing says Start here
    earlier = card.get_by_role("button", name=re.compile(r"Earlier sheets \(1\)"))
    earlier.click()
    sync_api.expect(card.get_by_role("menuitem")).to_contain_text("Initech Panel Interview")
    page.keyboard.press("Escape")
    open_details(page)
    sync_api.expect(page.locator("#dialog .sheet-none")).to_contain_text("No prep sheet for this round yet")
    sync_api.expect(page.locator("#dialog .rounds .rnode.upnext .rnone")).to_have_text(
        "No prep sheet for this round yet")
    page.evaluate("closeDetails(); location.hash = '#applied'")
    field = page.locator('.fld[data-field="prep"]')
    sync_api.expect(field.locator(".fl-none")).to_have_text("No prep sheet for this round yet")
    sync_api.expect(field.get_by_role("button", name=re.compile(r"Earlier sheets \(1\)"))).to_be_visible()
    assert page.errors == []


def test_the_round_pill_follows_the_company_line_and_never_breaks_in_two(only_the_panels, page):
    page.evaluate("location.hash = '#interviews'")
    meeting = page.locator(".card.interview")
    pill = meeting.locator(".meta .badge.round")  # not beside the title
    sync_api.expect(pill).to_have_text("VP / exec round")
    meeting.locator(".title").evaluate("el => el.textContent = 'Lead Field Engineer, Platform Programs'")
    one_line = pill.bounding_box()["height"]
    for width in range(320, 640, 20):  # at several of these the title and a pill beside it don't fit one line
        meeting.evaluate("(el, w) => el.style.width = w + 'px'", width)
        box, title, card = (x.bounding_box() for x in (pill, meeting.locator(".title"), meeting))
        assert box["height"] == pytest.approx(one_line, abs=1), width  # whole, on one line
        assert box["y"] >= title["y"] + title["height"] - 1, width
        assert box["x"] + box["width"] <= card["x"] + card["width"], width
    assert page.locator(".badge").evaluate_all("all => all.every(b => getComputedStyle(b).whiteSpace === 'nowrap')")
    assert page.errors == []


def test_a_menu_of_all_the_sheets_stands_in_when_nothing_tells_them_apart(two_undated, page):
    open_details(page)
    nxt = page.locator("#dialog .rounds .rnode.upnext")
    sync_api.expect(nxt.get_by_role("link", name="Prep sheet")).to_have_count(0)  # no guessed link
    button = nxt.get_by_role("button", name="Prep sheet")
    menu = nxt.get_by_role("menu")
    sync_api.expect(menu).to_be_hidden()
    button.click()
    sync_api.expect(menu).to_be_visible()
    sync_api.expect(button).to_have_attribute("aria-expanded", "true")
    items = menu.get_by_role("menuitem")
    sync_api.expect(items).to_have_count(2)
    sync_api.expect(items.nth(0)).to_contain_text("Initech prep, second pass")  # newest first
    sync_api.expect(items.nth(1)).to_contain_text("Initech prep, first pass")
    sync_api.expect(items.nth(1)).to_contain_text("modified")
    page.keyboard.press("Escape")  # closes the menu only, not the dialog under it
    sync_api.expect(menu).to_be_hidden()
    sync_api.expect(page.locator("#dialog .rounds")).to_be_visible()
    button.click()
    with page.context.expect_page() as opened:
        items.nth(1).click()
    sheet_tab = opened.value
    sheet_tab.wait_for_load_state("domcontentloaded")
    assert sheet_tab.title() == "Initech prep, first pass"
    sync_api.expect(menu).to_be_hidden()  # picking one closes it
    assert page.errors == []
