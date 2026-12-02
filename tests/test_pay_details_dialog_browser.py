"""What a recruiter said about pay, typed in from a job's details in a real browser (headless Chromium through
Playwright): the Pay details button beside the pay chips and the dimmed Recruiter and Ask chips open the Comps tab's own
form as a dialog above the details; it saves through /api/comp, the chips (and the card behind) show the figure at once
with no reload, Undo puts the old values back, Esc closes only the dialog and focus returns to the button, a chip that
is a link stays a link. Light and dark themes and phone width; screenshots go to JOBWATCH_SHOTS when it is set. The
data is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_staffing_browser's do)

import json

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import snap
from .test_staffing_browser import PHONE, card, open_page, shut

expect = sync_api.expect
ACME_101 = "greenhouse:acme:101"  # Senior Software Engineer, Platform: on Today
# a dimmed chip's title
EMPTY = "Add what the recruiter said. no recruiter figures kept (jobwatch comp KEY --base 165-195K)"


def comp_of(watchlist, key=ACME_101):
    store = Store(config.load(watchlist).state)
    try:
        return store.comp(key)
    finally:
        store.close()


def open_details(page, key=ACME_101):
    card(page, key).locator(".btn.act-details").click()
    expect(page.locator("#dialog .payrow")).to_have_count(1, timeout=15000)
    return page.locator("#dialog")


def box_field(box, label):
    """The input of the form's field with exactly this label (the form's labels are not tied to their inputs)."""
    return box.locator(f'.field:has(> label:text-is("{label}")) input, .field:has(> label:text-is("{label}")) textarea')


def recruiter(page, where):
    return page.locator(f'{where} .psrcs [data-src="recruiter"]')


def test_the_pay_details_button_opens_the_form_above_the_details_and_saving_updates_the_chips_at_once(
        jobs, browser, server, watchlist):
    page = open_page(browser, server)
    dialog = open_details(page)
    chip = recruiter(page, "#dialog")
    assert chip.evaluate("e => e.tagName") == "BUTTON"  # dimmed: nothing kept yet
    expect(chip).to_have_attribute("title", EMPTY)
    button = dialog.locator("[data-payedit]")
    expect(button).to_have_text("Pay details")
    button.click()
    pay = page.locator(".pay-dialog")
    expect(pay).to_be_visible()
    expect(pay.locator("h2")).to_have_text("Pay details: Acme")
    # the Comps tab's own form, not a copy: every field of it is here
    expect(pay.locator(".comp-form .field")).to_have_count(10)  # nine fields and the note
    # on the one stack, above the details
    assert page.evaluate("+document.querySelector('.pay-shade').style.zIndex > "
                         "+document.getElementById('overlay').style.zIndex")
    box_field(pay, "Base range they gave").fill("165-195K")
    box_field(pay, "Bonus").fill("10% target")
    box_field(pay, "They offered").fill("180K")
    snap(page, "pay-details-dialog-light")
    pay.get_by_role("button", name="Save").click()
    expect(page.locator(".pay-dialog")).to_have_count(0)
    # no reload: the details are still open, and the chips show what was said
    expect(page.locator("#overlay")).to_be_visible()
    expect(recruiter(page, "#dialog")).to_contain_text(
        "base 165-195K, bonus 10% target = about $18K a year, offered 180K")
    card_chip = page.locator(f'[id="job-{ACME_101}"] .psrcs .psrc-recruiter')  # the card behind too
    expect(card_chip).to_contain_text("base 165-195K")
    expect(page.locator("#dialog [data-payedit]")).to_be_focused()
    assert comp_of(watchlist)["base"] == "165-195K"
    expect(page.locator("#toastText")).to_have_text("Kept what the recruiter said about Acme")
    snap(page, "pay-details-saved-light")
    # Undo puts back what was there before (nothing)
    page.locator("#toastUndo").click()
    expect(recruiter(page, "#dialog")).to_have_attribute("title", EMPTY)
    assert not any((comp_of(watchlist) or {}).get(k) for k in ("base", "bonus", "offered"))
    shut(page)


def test_a_dimmed_chip_opens_the_add_dialog_and_esc_closes_only_the_dialog(jobs, browser, server, watchlist):
    page = open_page(browser, server)
    open_details(page)
    chip = recruiter(page, "#dialog")
    chip.click()
    pay = page.locator(".pay-dialog")
    expect(pay.locator("h2")).to_have_text("Add what the recruiter said")
    expect(box_field(pay, "Base range they gave")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator(".pay-dialog")).to_have_count(0)
    expect(page.locator("#overlay")).to_be_visible()  # the details stay
    expect(chip).to_be_focused()
    assert comp_of(watchlist) is None  # nothing saved by closing
    # Ask is a way in too, and so is Cancel and a click outside the box
    page.locator('#dialog .psrcs [data-src="ask"]').click()
    expect(page.locator(".pay-dialog h2")).to_have_text("Add what the recruiter said")
    page.locator(".pay-dialog").get_by_role("button", name="Cancel").click()
    expect(page.locator(".pay-dialog")).to_have_count(0)
    page.locator("#dialog [data-payedit]").click()
    page.mouse.click(5, 5)
    expect(page.locator(".pay-dialog")).to_have_count(0)
    expect(page.locator("#dialog [data-payedit]")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#overlay")).to_be_hidden()
    shut(page)


def test_a_chip_with_a_recruiters_figure_shows_it_and_opens_the_form_filled_in(jobs, browser, server, watchlist):
    store = Store(config.load(watchlist).state)
    store.set_comp(ACME_101, base="150-170K", asked="190K", note="the figure from the first call")
    store.close()
    page = open_page(browser, server)
    open_details(page)
    chip = recruiter(page, "#dialog")
    expect(chip).to_contain_text("base 150-170K")
    chip.click()
    pay = page.locator(".pay-dialog")
    expect(pay.locator("h2")).to_have_text("Pay details: Acme")
    expect(box_field(pay, "Base range they gave")).to_have_value("150-170K")
    expect(box_field(pay, "You asked for")).to_have_value("190K")
    expect(box_field(pay, "Note")).to_have_value("the figure from the first call")
    box_field(pay, "Base range they gave").fill("")
    pay.get_by_role("button", name="Save").click()
    expect(page.locator(".pay-dialog")).to_have_count(0)
    # cleared: the chip is dimmed again, and focus went back to the Pay details button (the chip was drawn anew)
    expect(recruiter(page, "#dialog")).to_have_attribute("title", EMPTY)
    expect(page.locator("#dialog [data-payedit]")).to_be_focused()
    assert comp_of(watchlist)["asked"] == "190K" and not comp_of(watchlist)["base"]
    expect(page.locator('#dialog .psrcs [data-src="ask"]')).to_contain_text("190K")
    shut(page)


def test_a_chip_that_is_a_link_stays_a_link(jobs, browser, server, watchlist):
    page = open_page(browser, server)
    open_details(page)
    posted = page.locator('#dialog .psrcs a.psrc[data-src="posted"]')
    expect(posted).to_have_attribute("href", "https://job-boards.greenhouse.io/acme/jobs/101")
    posted.evaluate("e => e.addEventListener('click', ev => ev.preventDefault())")
    posted.click()
    expect(page.locator(".pay-dialog")).to_have_count(0)
    # the cards' chips are not buttons: the way in is the details
    assert page.locator(f'[id="job-{ACME_101}"] .psrcs button').count() == 0
    shut(page)


def test_a_failed_save_says_why_inside_the_open_dialog_and_keeps_what_was_typed(jobs, browser, server, watchlist):
    page = open_page(browser, server)
    open_details(page)
    page.route("**/api/comp", lambda route: route.fulfill(
        status=500, content_type="application/json", body=json.dumps({"error": "The disk is full."})))
    page.locator("#dialog [data-payedit]").click()
    pay = page.locator(".pay-dialog")
    box_field(pay, "Base range they gave").fill("140K")
    pay.get_by_role("button", name="Save").click()
    expect(page.locator("#toastText")).to_have_text("The disk is full.")
    expect(pay).to_be_visible()
    expect(box_field(pay, "Base range they gave")).to_have_value("140K")
    assert comp_of(watchlist) is None
    page.errors = [e for e in page.errors if "api/comp" not in e]  # the 500 was asked for
    shut(page)


def test_the_form_dialog_keeps_its_width_at_the_full_width_setting(jobs, browser, server, watchlist):
    page = open_page(browser, server, viewport={"width": 1800, "height": 900})
    page.evaluate("document.documentElement.dataset.width = 'full'")
    open_details(page)
    page.locator("#dialog [data-payedit]").click()
    box = page.locator(".pay-dialog")
    expect(box).to_be_visible()
    assert box.bounding_box()["width"] <= 760
    shut(page)


@pytest.mark.parametrize("options", [{"color_scheme": "dark"}, {"viewport": PHONE, "color_scheme": "light"}],
                         ids=["dark", "phone"])
def test_the_dialog_reads_in_the_dark_theme_and_fits_a_phone(jobs, browser, server, watchlist, options):
    page = open_page(browser, server, **options)
    open_details(page)
    recruiter(page, "#dialog").click()
    box = page.locator(".pay-dialog")
    expect(box).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    inside, view = box.bounding_box(), page.viewport_size
    assert inside["x"] >= 0 and inside["x"] + inside["width"] <= view["width"]
    snap(page, "pay-details-dialog-" + ("dark" if "dark" in options.values() else "phone"))
    page.keyboard.press("Escape")
    row = page.locator("#dialog .payrow").bounding_box()
    dlg = page.locator("#dialog").bounding_box()
    assert row["x"] >= dlg["x"] and row["x"] + row["width"] <= dlg["x"] + dlg["width"] + 1
    snap(page, "pay-details-chips-" + ("dark" if "dark" in options.values() else "phone"))
    shut(page)
