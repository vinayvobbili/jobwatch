"""The Comps tab's Compare panel answers its Add button, in a real browser: Add is off (dimmed, with a tooltip) while
the box is empty and on once something is typed or a suggestion picked, something already in the comparison says
"Already in the comparison" and lights its chip, and a new name is added. The box's hint is a plain instruction
shown whole. The jobs and companies are made up. Skipped where Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_comps_odds_browser import decisions, open_comps  # noqa: F401 (decisions is a fixture)

expect = sync_api.expect
PANEL = ".panel:has(> h4:text-is('Compare'))"
TOAST = "#toastText"


def add(page, text=""):
    box = page.get_by_label("Add to the comparison")
    box.fill(text)
    page.locator(PANEL).get_by_role("button", name="Add", exact=True).click()
    return box


def test_add_is_off_while_the_box_is_empty_and_on_once_there_is_text(decisions, page):
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    button = page.locator(PANEL).get_by_role("button", name="Add", exact=True)
    box = page.get_by_label("Add to the comparison")
    expect(button).to_be_disabled()
    expect(button).to_have_attribute("title", "Type a job or company first")
    box.fill("   ")  # blanks are still empty
    expect(button).to_be_disabled()
    box.press_sequentially("Umb")
    expect(button).to_be_enabled()
    expect(button).to_have_attribute("title", "")
    box.fill("")
    expect(button).to_be_disabled()
    box.press("Enter")  # Enter on an empty box does nothing, as before
    assert page.locator(f"{PANEL} .chip").count() == 3


def test_the_box_says_what_to_do_and_is_wide_enough_to_show_all_of_it(decisions, page):
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    box = page.get_by_label("Add to the comparison")
    expect(box).to_have_attribute("placeholder", "To add a job or company, type its name here, then click Add")
    # the hint is cut short when the text inside needs more room than the box has
    needed = box.evaluate("""e => {
      const c = document.createElement("canvas").getContext("2d"), s = getComputedStyle(e);
      c.font = s.font;
      return c.measureText(e.placeholder).width + parseFloat(s.paddingLeft) + parseFloat(s.paddingRight);
    }""")
    assert box.bounding_box()["width"] >= needed


def test_picking_a_suggestion_turns_add_on(decisions, page):
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    button = page.locator(PANEL).get_by_role("button", name="Add", exact=True)
    box = page.get_by_label("Add to the comparison")
    # a datalist pick sets the value and fires input then change; the page listens to both
    box.evaluate("e => { e.value = 'Initech: Data Lead (offer)'; e.dispatchEvent(new Event('change')); }")
    expect(button).to_be_enabled()


def test_add_of_one_already_there_says_so_and_lights_its_chip(decisions, page):
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    add(page, "globex: platform engineer (interviewing)")  # any case of a live job's label
    expect(page.locator(TOAST)).to_have_text("Already in the comparison")
    expect(page.locator(f"{PANEL} .chip.flash")).to_have_count(1)
    expect(page.locator(f"{PANEL} .chip.flash")).to_contain_text("Globex")
    assert page.locator(f"{PANEL} .chip").count() == 3
    expect(page.locator(f"{PANEL} .chip.flash")).to_have_count(0, timeout=4000)  # the light goes out again


def test_add_of_a_new_company_takes_it_in_and_the_same_name_again_is_a_duplicate(decisions, page):
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    add(page, "Umbrella")
    expect(page.locator(f"{PANEL} .chip")).to_have_count(4)
    add(page, "UMBRELLA")
    expect(page.locator(TOAST)).to_have_text("Already in the comparison")
    assert page.locator(f"{PANEL} .chip").count() == 4
