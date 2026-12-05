# ruff: noqa: F811, E501  (a test's `page` argument is the fixture imported from test_browser)
"""Today's top in a real browser (headless Chromium through Playwright, skipped where it isn't installed): by default one
slim line, the Filters button with how many filters are in force and what they hide (each kind a peek at those jobs); the
Filters dialog lists the filters in plain words, edits a part in place and saves it like Settings does; "Show the filter
summary on Today" brings the long strip back (remembered in the browser). The title and text filters show as words
(plainrules.py reads them; its own tests cover the reading): chips, and a card for a rule that is more than words, never
the regex unless Advanced is opened. The data is made up."""

import yaml

from .test_browser import FILTERS, browser, jobs, page, sync_api, watchlist  # noqa: F401  (fixtures)

expect = sync_api.expect


def test_the_filters_in_force_are_counted(page):
    assert page.evaluate("activeFilters({})") == 0
    assert page.evaluate("activeFilters({titles: ['a'], exclude_titles: ['b'], locations: ['remote'], min_salary: 1, max_age_days: 3, min_fit: 70})") == 6
    assert page.evaluate("activeFilters({titles: [], require_salary: true})") == 1


def slim(page):
    return page.locator("main .fbar.slim")


def dialog(page):
    return page.locator(".filters-dialog")


def test_today_opens_on_one_slim_line_with_the_filters_button_and_what_is_hidden(jobs, page):
    bar = slim(page)
    expect(bar).to_have_count(1)
    expect(page.locator("main .fpart")).to_have_count(0)  # no long summary strip
    button = bar.get_by_role("button", name="Filters, 5 in force")  # titles, not, not in text, places, posted
    expect(button).to_be_visible()
    expect(button).to_have_attribute("title", "What Today leaves out and why")
    expect(button.locator(".fcount")).to_have_text("5")
    expect(bar.locator(".fline")).to_contain_text("hidden by your filters", timeout=10000)
    assert bar.locator(".hchip").count() >= 1
    assert bar.bounding_box()["height"] < 60  # one line, not a block
    assert page.errors == []


def test_the_dialog_says_the_filters_in_plain_words_and_esc_closes_it(jobs, page):
    button = slim(page).get_by_role("button", name="Filters, 5 in force")
    button.click()
    expect(dialog(page)).to_be_visible()
    expect(dialog(page).get_by_role("heading", name="Filters", exact=True)).to_be_visible()
    box = dialog(page).bounding_box()
    assert box["width"] > 700  # the large dialog, not a popover
    titles = dialog(page).locator("[data-part=titles]")
    expect(titles.locator(".rchip", has_text="engineer")).to_have_count(1)
    expect(titles.locator(".rcard.advanced")).to_contain_text("green card")  # more than words: a card, by what it's about
    assert "(?!" not in titles.inner_text() and "\\b" not in titles.inner_text()
    expect(dialog(page).locator("[data-part=places]")).to_contain_text("Boulder, CO")
    expect(dialog(page).locator("[data-part=age]")).to_contain_text("within 30 days")
    expect(dialog(page).get_by_role("link", name="Same settings as Settings → Your search")).to_have_attribute("href", "#settings/search")
    for _ in range(40):  # Tab never leaves it
        page.keyboard.press("Tab")
        assert page.evaluate("!!document.activeElement.closest('.filters-dialog')")
    page.keyboard.press("Escape")
    expect(dialog(page)).to_have_count(0)
    expect(button).to_be_focused()
    page.mouse.click(0, 0)  # a click outside closes it too
    slim(page).get_by_role("button", name="Filters, 5 in force").click()
    page.mouse.click(2, 2)
    expect(dialog(page)).to_have_count(0)
    assert page.errors == []


def test_words_are_added_and_removed_as_chips_and_saved_like_settings_then_undone(jobs, page, watchlist):
    """The editor: a chip's × takes a title out, typed words go in matched as written (c++ needs no escaping), a title
    tried says why, Advanced refuses a broken pattern, and the rules no one touched are saved exactly as written."""
    slim(page).get_by_role("button", name="Filters, 5 in force").click()
    card = dialog(page).locator("[data-part=titles]")
    card.get_by_role("button", name="Edit titles").click()
    titles, leave_out = card.locator("[data-list=titles]"), card.locator("[data-list=exclude_titles]")
    expect(titles.locator(".rl-add input")).to_be_focused()
    titles.get_by_role("button", name="Remove developer").click()
    titles.locator(".rl-add input").fill("analyst")
    titles.locator(".rl-add input").press("Enter")
    expect(titles.locator(".rchip", has_text="analyst")).to_have_count(1, timeout=10000)
    leave_out.locator(".rl-add input").fill("c++")  # left in the box: Save adds it
    card.get_by_label("Try a job title").fill("Contract Engineer")
    expect(card.locator(".rt-out")).to_contain_text("Left out", timeout=10000)
    leave_out.get_by_role("button", name="Advanced").click()
    code = page.locator(".rcode-dialog")
    code.get_by_role("button", name="Add a pattern").click()
    code.locator("textarea").last.fill("(engineer")
    code.get_by_role("button", name="Use these").click()
    expect(code.locator("[role=alert]")).to_contain_text("Fix the patterns", timeout=10000)
    page.keyboard.press("Escape")  # closes the patterns, not the Filters dialog
    expect(code).to_have_count(0)
    card.get_by_role("button", name="Save").click()
    expect(card.locator(".rl-add")).to_have_count(0, timeout=10000)
    saved = yaml.safe_load(watchlist.read_text())["filters"]
    assert saved["titles"] == ["engineer", "analyst"]
    assert saved["exclude_titles"] == ["contract", r"\bc\+\+(?!\w)"]
    assert saved["exclude_text"] == FILTERS["exclude_text"]  # untouched: byte for byte
    assert saved["locations"] == ["remote", "Boulder, CO"] and saved["max_age_days"] == 30  # the other parts are kept
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Undo").click()
    expect(page.get_by_text("Filters put back.")).to_be_visible(timeout=10000)
    assert yaml.safe_load(watchlist.read_text())["filters"]["titles"] == ["engineer", "developer"]
    assert page.errors == []


def test_a_hidden_chip_peeks_and_its_change_this_filter_opens_that_part_in_edit(jobs, page):
    chip = slim(page).locator(".hchip", has_text="excluded")  # the jobs the "Not" titles leave out
    expect(chip).to_have_count(1, timeout=10000)
    chip.click()
    page.get_by_role("button", name="Change this filter").click()
    expect(dialog(page).locator("[data-part=titles] [data-list=exclude_titles] .rl-add input")).to_be_focused()
    assert page.errors == []


def test_the_summary_strip_comes_back_with_the_setting_and_stays_remembered(jobs, page):
    slim(page).get_by_role("button", name="Filters, 5 in force").click()
    option = dialog(page).get_by_label("Show the filter summary on Today")
    expect(option).not_to_be_checked()  # off by default
    option.check()
    page.keyboard.press("Escape")
    strip = page.locator("main .fbar:not(.slim)")
    expect(strip).to_have_count(1)
    expect(strip.locator(".fpart")).to_have_count(7)  # titles, not, not in text, places, pay, posted, fit
    text = strip.inner_text()
    assert "Titles:" in text and "Places:" in text
    assert "(?!" not in text and "\\b" not in text  # words, never regex
    page.reload()
    page.wait_for_load_state("networkidle")
    expect(page.locator("main .fbar:not(.slim)")).to_have_count(1)
    page.locator("main .fbar .fpart", has_text="Places").click()  # a part opens the dialog on that part, in edit
    expect(dialog(page).locator("[data-part=places] textarea").first).to_be_focused()
    dialog(page).get_by_label("Show the filter summary on Today").uncheck()
    page.keyboard.press("Escape")
    expect(slim(page)).to_have_count(1)
    assert page.errors == []


def test_the_dialog_fits_the_window(jobs, page):
    page.set_viewport_size({"width": 1500, "height": 900})
    slim(page).get_by_role("button", name="Filters, 5 in force").click()
    box = dialog(page).bounding_box()
    assert 0 <= box["x"] and box["x"] + box["width"] <= 1501
    assert box["y"] + box["height"] <= 901
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    assert page.errors == []
