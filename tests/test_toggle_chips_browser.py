# ruff: noqa: F811, E501  (the fixtures come from test_referrals_page and test_browser by name)
"""On/off filters read as switches (static/index.html, toggleChip): the Referrals tab's filter row (Ask first, Working a job,
Hide companies with no good fits) and Today's keyword chips each hold a small track and knob that shows the state without
colour (the knob's side, and a tick in it when on), keep aria-pressed correct, work from the keyboard with a visible focus,
do not move the row when flipped, and look different from the one-of-many choices (the sort select, the "Not suggested"
link). In light and dark, and at phone width (390 px). Screenshots go to JOBWATCH_SHOTS when it is set. All data is made up."""

import re

import pytest

from .test_browser import browser, jobs, page, sync_api  # noqa: F401 (fixtures)
from .test_loading_screen_browser import snap
from .test_referrals_page import open_referrals, referrals_page, watchlist  # noqa: F401 (fixtures)

expect = sync_api.expect
PHONE = {"width": 390, "height": 844}
LABELS = ["Ask first", "Working a job", "Hide companies with no good fits"]


def chip(page, label):
    return page.locator(".ref-bar .chip.sw", has_text=label)


def knob_state(page, label):
    """Where the knob sits in its track and whether the tick is drawn in it: what tells on from off with no colour."""
    page.wait_for_timeout(300)  # the knob's slide is a CSS transition
    return page.evaluate("""(label) => {
        const b = [...document.querySelectorAll('.ref-bar .chip.sw')].find(x => x.textContent.includes(label));
        const t = b.querySelector('.sw-track').getBoundingClientRect(), k = b.querySelector('.sw-knob').getBoundingClientRect();
        return { offset: Math.round((k.left - t.left) * 10) / 10, tick: getComputedStyle(b.querySelector('.sw-knob'), '::after').content,
                 track: getComputedStyle(b.querySelector('.sw-track')).backgroundColor, bg: getComputedStyle(b).backgroundColor,
                 border: getComputedStyle(b).borderTopColor }; }""", label)


def row_boxes(page):
    return page.evaluate("[...document.querySelectorAll('.ref-bar > .chip, .ref-bar > .ref-sort, .ref-bar > .btn')].map(e => [e.tagName, e.offsetLeft, e.offsetTop, e.offsetWidth, e.offsetHeight].join('|'))")  # layout, not the hover lift's transform


def test_every_on_off_filter_in_the_row_is_a_switch_chip_and_the_choices_are_not(referrals_page):
    page = referrals_page
    expect(page.locator(".ref-bar .chip.sw")).to_have_count(3)
    for label in LABELS:
        c = chip(page, label)
        expect(c.locator(".sw-track .sw-knob")).to_have_count(1)
        expect(c.locator(".sw-track")).to_have_attribute("aria-hidden", "true")
        expect(c).to_have_attribute("aria-pressed", "false")
        assert c.inner_text().strip() == label  # the label is unchanged: the switch is drawn, not typed
        assert c.get_attribute("title")  # a tooltip that says what it does
    # one-of-many and action controls look different: no switch in the sort select or the "Not suggested" chip
    expect(page.locator(".ref-bar .ref-sort .sw-track, .ref-bar .ref-notsug .sw-track")).to_have_count(0)
    expect(page.locator(".ref-bar select.ref-sort")).to_have_count(1)


@pytest.mark.parametrize("label", LABELS)
def test_a_click_flips_the_state_the_knob_the_tick_and_the_aria_state_and_flips_back(referrals_page, label):
    page = referrals_page
    c = chip(page, label)
    off = knob_state(page, label)
    assert off["tick"] in ("none", "normal")
    c.click()
    expect(c).to_have_attribute("aria-pressed", "true")
    expect(c).to_have_class(re.compile(r"\bon\b"))
    on = knob_state(page, label)
    assert on["offset"] - off["offset"] >= 8  # the knob moved to the other end
    assert on["tick"] not in ("none", "normal")  # a tick shows in it: the state is not colour alone
    assert on["track"] != off["track"] and on["bg"] != off["bg"]
    assert "On" in c.get_attribute("title") and "turn it off" in c.get_attribute("title")
    c.click()
    expect(c).to_have_attribute("aria-pressed", "false")
    assert knob_state(page, label) == off
    assert "Off" in c.get_attribute("title") and "turn it on" in c.get_attribute("title")


@pytest.mark.parametrize("label", LABELS)
def test_space_and_enter_flip_it_and_a_visible_focus_ring_shows(referrals_page, label):
    page = referrals_page
    c = chip(page, label)
    page.locator(".ref-bar .ref-sort").focus()
    while not c.evaluate("e => e === document.activeElement"):
        page.keyboard.press("Tab")
    ring = c.evaluate("e => { const s = getComputedStyle(e); return [s.outlineStyle, s.outlineWidth]; }")
    assert ring == ["solid", "2px"]
    page.keyboard.press("Space")
    expect(c).to_have_attribute("aria-pressed", "true")
    expect(c).to_be_focused()  # the page redraws the cards, never the chip: the focus stays
    page.keyboard.press("Enter")
    expect(c).to_have_attribute("aria-pressed", "false")
    expect(c).to_be_focused()


def test_flipping_every_switch_moves_nothing_in_the_row(referrals_page):
    page = referrals_page
    before = row_boxes(page)
    for label in LABELS:
        chip(page, label).click()
        assert row_boxes(page) == before, f"turning on {label} moved the row"
    for label in LABELS:
        chip(page, label).click()
    assert row_boxes(page) == before
    # every chip in the row is one height, with the switch in or out
    heights = page.evaluate("[...document.querySelectorAll('.ref-bar > .chip')].map(e => Math.round(e.getBoundingClientRect().height))")
    assert len(set(heights)) == 1


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_on_and_off_differ_in_light_and_dark_and_the_track_stands_off_its_chip(referrals_page, scheme):
    page = referrals_page
    page.evaluate(f"document.documentElement.dataset.theme = '{scheme}'")
    label = "Hide companies with no good fits"
    off = knob_state(page, label)
    snap(page, f"toggles-row-off-{scheme}")
    chip(page, label).click()
    chip(page, "Ask first").click()
    on = knob_state(page, label)
    assert on["track"] != off["track"] and on["border"] != off["border"]
    # the switch and the neutral off chip are told apart by more than the accent: the on chip's own border is the accent's
    assert on["border"] != on["bg"]
    snap(page, f"toggles-row-on-{scheme}")
    chip(page, "Ask first").focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    snap(page, f"toggles-row-focus-{scheme}")


def test_at_phone_width_the_row_wraps_inside_the_page_and_the_switches_stay_whole(page, watchlist):
    page.set_viewport_size(PHONE)
    open_referrals(page, watchlist)
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    for label in LABELS:
        box = chip(page, label).bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"]
        track = chip(page, label).locator(".sw-track").bounding_box()
        assert track["width"] >= 22 and track["height"] >= 12
    chip(page, "Hide companies with no good fits").click()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.evaluate("document.documentElement.dataset.theme = 'light'")
    snap(page, "toggles-row-phone-light")
    page.evaluate("document.documentElement.dataset.theme = 'dark'")
    snap(page, "toggles-row-phone-dark")


def test_todays_keyword_chips_are_switches_too_with_aria_pressed_and_keep_their_focus(jobs, page):
    kws = page.locator(".chips .chip.sw")
    expect(kws.first).to_be_visible()
    first = kws.first
    label = first.inner_text().strip()
    expect(first).to_have_attribute("aria-pressed", "false")
    expect(first.locator(".sw-track .sw-knob")).to_have_count(1)
    first.focus()
    page.keyboard.press("Space")
    on = page.locator(".chips .chip.sw", has_text=label)
    expect(on).to_have_attribute("aria-pressed", "true")
    expect(on).to_be_focused()  # the chips are redrawn after a flip; the keyboard user keeps their place
    page.keyboard.press("Enter")
    expect(page.locator(".chips .chip.sw", has_text=label)).to_have_attribute("aria-pressed", "false")
    snap(page, "toggles-today-keywords")
