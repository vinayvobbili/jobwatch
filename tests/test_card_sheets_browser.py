"""The Prep field of an application card in a real browser: it opens the sheet written for the card's next round
(not the application's main sheet, which may be the earlier round's), a small menu of the sheets when nothing tells
them apart, and that there is none when the only sheet is for another day. The field's tooltip names the sheet.
Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import re
from datetime import date, timedelta

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_app_cards_browser import card
from .test_app_statuses_browser import open_applications, settle
from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)

expect = sync_api.expect


def sheet(folder, name, title):
    (folder / name).write_text(f"<html><head><title>{title}</title></head><body><h1>{title}</h1></body></html>")


@pytest.fixture
def sheets(watchlist):
    """Three made-up applications, each with a round done two days ago and a round ahead in five days: Initech has a
    panel sheet (the newest file, dated for the done round) and a VP-round sheet (dated for the round ahead), Globex
    two undated sheets, Umbrella only the panel's. List it before `page` in a test's arguments."""
    folder = watchlist.parent / "prep"
    folder.mkdir()
    watchlist.write_text(watchlist.read_text() + "prep:\n  sheets: prep\n")
    past, ahead = date.today() - timedelta(days=2), date.today() + timedelta(days=5)
    sheet(folder, "initech-vp.html", f"Initech SR VP Round with Sam Ortiz, {ahead.month}/{ahead.day}")
    sheet(folder, "initech-panel.html", f"Initech Panel Interview, {past.month}/{past.day}")  # written last: the newest
    sheet(folder, "globex-first.html", "Globex prep, first pass")
    sheet(folder, "globex-second.html", "Globex prep, second pass")
    sheet(folder, "umbrella-panel.html", f"Umbrella Panel Interview, {past.month}/{past.day}")
    store = Store(config.load(watchlist).state)
    for company, title in (("Initech", "Field Engineer"), ("Globex", "Data Analyst"), ("Umbrella", "Support Engineer")):
        key = store.add(company, title, status="interviewing", applied=(past - timedelta(days=9)).isoformat()).key
        store.add_round(key, kind="panel", day=past.isoformat(), who="Dana Lee", state="done")
        store.add_round(key, kind="executive", day=ahead.isoformat(), time="15:00", length=45, who="Sam Ortiz")
    store.close()


def test_the_prep_field_opens_the_sheet_written_for_the_next_round(sheets, page):
    open_applications(page)
    field = card(page, "Initech").locator("[data-field=prep]")
    link = field.get_by_role("link")
    expect(link).to_have_text(re.compile(r"^Initech SR VP Round with Sam Ortiz"))  # not the newer panel sheet
    expect(link).to_have_attribute("title", re.compile(r'^Opens "Initech SR VP Round with Sam Ortiz'))
    expect(field.get_by_role("button")).to_have_count(0)
    with page.context.expect_page() as opened:
        link.click()
    sheet_tab = opened.value
    sheet_tab.wait_for_load_state("domcontentloaded")
    assert sheet_tab.title().startswith("Initech SR VP Round with Sam Ortiz")
    sheet_tab.close()
    assert page.errors == []


def test_a_menu_of_the_sheets_stands_in_when_nothing_tells_them_apart(sheets, page):
    open_applications(page)
    field = card(page, "Globex").locator("[data-field=prep]")
    expect(field.get_by_role("link")).to_have_count(0)  # no guessed sheet
    button = field.get_by_role("button", name="Choose a sheet")
    expect(button).to_have_attribute("title", re.compile(r"Globex prep, second pass"))
    menu = field.get_by_role("menu")
    expect(menu).to_be_hidden()
    button.click()
    expect(menu).to_be_visible()
    expect(button).to_have_attribute("aria-expanded", "true")
    items = menu.get_by_role("menuitem")
    expect(items).to_have_count(2)
    expect(items.nth(0)).to_contain_text("Globex prep, second pass")  # newest first
    expect(items.nth(1)).to_contain_text("Globex prep, first pass")
    expect(items.nth(1)).to_contain_text("modified")
    # drawn in full over whatever is below, not clipped away by the card: its last item is what a click there would hit
    assert items.nth(1).evaluate("""el => { const r = el.getBoundingClientRect();
      return el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height - 3)); }""")
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    button.click()
    with page.context.expect_page() as opened:
        items.nth(1).click()
    sheet_tab = opened.value
    sheet_tab.wait_for_load_state("domcontentloaded")
    assert sheet_tab.title() == "Globex prep, first pass"
    sheet_tab.close()
    expect(menu).to_be_hidden()  # picking one closes it
    assert page.errors == []


@pytest.mark.parametrize("width", [1280, 1180])  # at 1180 the card is too narrow for the menu to start at the button
def test_a_long_menu_hangs_past_the_cards_bottom_edge_and_stays_in_the_page(sheets, watchlist, page, width):
    """Six sheets make the menu taller than what is left of the card under the Prep field: the card lets it hang out
    (not clipped at its edge), and it stays within the card's width, in a smaller window and beside a scrollbar that
    takes room of its own (Linux, Windows) too."""
    for n in range(4):
        sheet(watchlist.parent / "prep", f"globex-extra-{n}.html", f"Globex prep, extra {n}")
    page.set_viewport_size({"width": width, "height": 800})
    open_applications(page)
    c = card(page, "Globex")
    button = c.get_by_role("button", name="Choose a sheet")
    button.scroll_into_view_if_needed()
    button.click()
    menu = c.get_by_role("menu")
    expect(menu).to_be_visible()
    items = menu.get_by_role("menuitem")
    expect(items).to_have_count(6)
    settle(page)  # the menu has finished popping in
    menu.evaluate("el => el.scrollTo(0, el.scrollHeight)")  # its last item, the one furthest down
    last = items.last
    assert last.evaluate("""el => { const r = el.getBoundingClientRect();
      return el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }"""), "clipped or covered"
    box, frame = menu.bounding_box(), c.bounding_box()
    assert box["y"] + box["height"] > frame["y"] + frame["height"], "the menu was meant to reach past the card"
    within = box["x"] >= frame["x"] and box["x"] + box["width"] <= frame["x"] + frame["width"]
    assert within, f"wider than the card: menu {box}, card {frame}"
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    assert page.errors == []


def test_a_sheet_dated_for_the_earlier_round_alone_is_said_to_be_missing(sheets, page):
    open_applications(page)
    c = card(page, "Umbrella")
    expect(c.locator("[data-field=event]")).to_be_visible()  # it has a round ahead
    field = c.locator("[data-field=prep]")
    expect(field.locator(".fl-none")).to_have_text("No prep sheet for this round yet")
    expect(field.get_by_role("link")).to_have_count(0)  # the earlier round's sheet is never the field's link
    expect(field.get_by_role("button", name=re.compile(r"Earlier sheets \(1\)"))).to_be_visible()
    assert page.errors == []
