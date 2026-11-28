# ruff: noqa: F811, E501  (a test's `page` argument is the fixture imported from test_browser)
"""Every segmented control (the choices in a rounded box: Today's Where, Fit score, Top pay, Posted within and sort, Skills'
How soon, Activity's Show, Settings' Theme and Page width) fits inside its box at every width, in a real browser (headless
Chromium through Playwright, skipped where it isn't installed): no button's text is wider than the button, no button
pokes out of the control, and the control stays inside its container, at Standard, Wide and Full page widths, in a 900px
window and the 360px phone layout, in the light and dark themes, with the sidebar's scrollbar present or not. Labels
that don't fit on one row step down a font size, then wrap onto more rows with equal buttons per row, and a label longer
than the whole control is cut short with an ellipsis (its full text in the tooltip). The data is made up."""

import pytest

from .test_browser import browser, jobs, page, sync_api, watchlist  # noqa: F401  (fixtures)

# A phone, a narrow window, then a laptop at Standard, a big screen at Wide and a huge one at Full; the short window
# makes the sidebar scroll, so its 14px scrollbar takes width from the panel.
SIZES = [("standard", 1440, 900), ("standard", 1280, 420), ("wide", 1920, 1000), ("full", 2560, 1200),
         ("standard", 900, 800), ("standard", 360, 740)]

# Each `.seg-ctl` on the page: the buttons whose text is wider than the button, any button outside the control's
# padding box, a button that isn't the width of its row-mates, and a control wider than the box it sits in.
AUDIT = """(allowClipped) => {
  const problems = [], tol = 1;
  const ctls = [...document.querySelectorAll(".seg-ctl")].filter(c => c.clientWidth);
  for (const ctl of ctls) {
    const name = ctl.textContent.trim().slice(0, 40), box = ctl.getBoundingClientRect();
    for (const row of ctl.querySelectorAll(".seg-row")) {
      const widths = [...row.children].map(b => b.getBoundingClientRect().width);
      if (Math.max(...widths) - Math.min(...widths) > tol) problems.push(`${name}: unequal buttons ${widths}`);
    }
    for (const b of ctl.querySelectorAll("button")) {
      const r = b.getBoundingClientRect();
      if (!allowClipped && b.scrollWidth > b.clientWidth) problems.push(`${name}: "${b.textContent}" scrollWidth ${b.scrollWidth} > clientWidth ${b.clientWidth}`);
      if (r.right > box.right + tol || r.left < box.left - tol) problems.push(`${name}: "${b.textContent}" outside the control (${r.left}..${r.right} vs ${box.left}..${box.right})`);
    }
    const last = [...ctl.querySelectorAll("button")].pop().getBoundingClientRect();
    if (last.right > box.right + tol) problems.push(`${name}: last button past the right edge`);
    const holder = ctl.parentElement.getBoundingClientRect();
    if (box.right > holder.right + tol || box.left < holder.left - tol) problems.push(`${name}: control outside its container (${box.left}..${box.right} vs ${holder.left}..${holder.right})`);
    if (ctl.scrollWidth > ctl.clientWidth + tol) problems.push(`${name}: the control scrolls sideways`);
  }
  return { count: ctls.length, problems };
}"""

SETTLE = "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 50))))"

# a control built into Today's sidebar with a pay label longer than any real one, and one longer than the whole control
ADD = """([labels, extra]) => {
  const host = document.querySelector(".layout > aside");
  const box = document.createElement("div");
  box.className = "panel";
  box.id = "extra";
  box.append(segmented(labels.map((l, i) => [i, l]), 0, () => {}));
  if (extra) box.append(segmented([[0, "Any"], [1, extra]], 0, () => {}));
  host.append(box);
}"""


def audit(page):
    page.evaluate(SETTLE)
    return page.evaluate(AUDIT)


def open_at(page, width_setting, width, height, theme):
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("([t, w]) => applyDisplay({ theme: t, width: w })", [theme, width_setting])
    page.wait_for_selector(".seg-ctl", state="attached")


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("setting, width, height", SIZES)
def test_every_control_on_today_fits_its_box(jobs, page, setting, width, height, theme):
    open_at(page, setting, width, height, theme)
    found = audit(page)
    assert found["count"] >= 7, found  # Where, Fit score, No score yet, Top pay, No pay clue, Posted within, the sort
    assert found["problems"] == [], (setting, width, height, found["problems"])
    assert page.errors == []


@pytest.mark.parametrize("setting, width, height", SIZES)
def test_a_longer_pay_label_than_expected_still_fits(jobs, page, setting, width, height):
    open_at(page, setting, width, height, "light")
    page.evaluate(ADD, [["Any", "$1,000K+", "$1,250K+", "$1,500K+", "$2,000K+"], None])
    found = audit(page)
    assert found["problems"] == [], (setting, width, height, found["problems"])


def test_a_label_wider_than_the_whole_control_is_cut_short_with_its_text_in_the_tooltip(jobs, page):
    open_at(page, "standard", 360, 740, "light")
    long = "Remote or hybrid within commuting distance of the office"
    page.evaluate(ADD, [["Any", "Remote"], long])
    page.evaluate(SETTLE)
    button = page.locator("#extra .seg-ctl").nth(1).get_by_role("button").nth(1)
    assert button.get_attribute("title") == long
    assert page.evaluate(AUDIT, True)["problems"] == []


def test_the_pay_control_wraps_into_even_rows_when_one_row_is_too_tight(jobs, page):
    open_at(page, "standard", 360, 740, "light")
    page.evaluate(ADD, [["Any", "$1,000K+", "$1,250K+", "$1,500K+", "$2,000K+"], None])
    page.evaluate(SETTLE)
    rows = page.locator("#extra .seg-ctl .seg-row")
    counts = rows.evaluate_all("rs => rs.map(r => r.children.length)")
    assert len(counts) > 1 and max(counts) - min(counts) <= 1, counts
    # at the standard sidebar width the real Top pay control keeps all five on one row
    open_at(page, "standard", 1440, 900, "light")
    page.evaluate(SETTLE)
    pay = page.locator(".hint", has_text="Top pay").first.locator("xpath=following-sibling::div[1]")
    assert pay.locator(".seg-row").count() == 1


@pytest.mark.parametrize("tab", ["skills", "activity", "settings/today", "applied"])
def test_controls_on_the_other_tabs_fit_too(jobs, page, tab):
    for setting, width, height in [("standard", 1440, 900), ("standard", 900, 800), ("standard", 360, 740)]:
        open_at(page, setting, width, height, "dark")
        page.goto(page.url.split("#")[0] + "#" + tab)
        page.wait_for_load_state("networkidle")
        sync_api.expect(page.locator(".seg-ctl:visible").first).to_be_visible(timeout=10000)
        found = audit(page)
        assert found["count"] >= 1 and found["problems"] == [], (tab, width, found)
    assert page.errors == []


def test_picking_a_choice_keeps_the_selected_state_and_the_layout(jobs, page):
    open_at(page, "standard", 360, 740, "light")
    pay = page.locator(".hint", has_text="Top pay").first.locator("xpath=following-sibling::div[1]")
    pay.get_by_role("button", name="$300K+", exact=True).click()
    page.evaluate(SETTLE)
    pay = page.locator(".hint", has_text="Top pay").first.locator("xpath=following-sibling::div[1]")
    sync_api.expect(pay.locator("button.on")).to_have_text("$300K+")
    assert pay.locator("button.on").count() == 1
    assert audit(page)["problems"] == []
