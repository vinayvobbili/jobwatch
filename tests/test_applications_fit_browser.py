"""The Applications tab shows each application's fit score as the job cards' ring (an empty ring when there is none) on
a card, and as a "Fit 82" or "no score" chip in the Table, and sorts the list by fit score or by the top of the posted
pay, with "Current order" (the default) leaving it as it was. Cold applications (applied, no round on record) sit
under Waiting and show the same chips and take the same sorts. Headless Chromium through Playwright; the jobs are
made up. With JOBWATCH_SHOTS=<folder> the tab is saved as applications-fit-dark.png. Skipped where Playwright or its
browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import re
from datetime import date, timedelta

import pytest

from jobwatch import config
from jobwatch.score import resume_id
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_loading_screen_browser import snap
from .test_staying_card import FIT

expect = sync_api.expect
SORT = "select[aria-label='Sort applications']"
# (company, title, fit, posted pay): all applied with no round on record, so cold and under Waiting
COLD = [("Initech", "Data Lead", 70, "$150,000 - $170,000"),
        ("Umbrella", "Platform Engineer", 91, "$120,000 - $130,000"),
        ("Hooli", "SRE", None, None), ("Soylent", "Analyst", 55, "$140,000 - $190,000")]


def days(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def apps(watchlist):
    """The four cold applications, and Globex's, which had a recruiter call and a follow-up day gone by (Follow up
    now). List it before `page` in a test's arguments, so the page opens with them."""
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    config.save(watchlist, {"resume": str(cv)})
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    for company, title, fit, pay in COLD:
        job = s.add(company, title, status="applied", applied=days(-3), description=f"Pay: {pay} a year" if pay else "")
        if fit:
            s.save_score(job.key, resume_id(cfg.resume), {**FIT, "score": fit, "flags": []})
    called = s.add("Globex", "Data Engineer", status="applied", applied=days(-10), follow_up=days(-3))
    s.add_round(called.key, kind="recruiter_screen", state="done", day=days(-8))
    s.save_score(called.key, resume_id(cfg.resume), {**FIT, "score": 64, "flags": []})
    s.close()


def open_applications(page):
    page.set_viewport_size({"width": 1280, "height": 1600})
    page.goto(page.url.split("#")[0] + "#applied")
    page.reload()
    page.wait_for_load_state("networkidle")
    expect(page.locator(".card.app").first).to_be_visible(timeout=15000)


def sticking_out(page):
    """What on the page reaches past the right edge of the screen (tag.class, how far): empty when nothing does."""
    return page.evaluate("""() => [...document.querySelectorAll("body *")]
      .filter(e => e.getBoundingClientRect().right > window.innerWidth + 1 && e.getBoundingClientRect().width > 0)
      .filter(e => !e.closest(".table-wrap, nav, .tabs, .toast"))
      .map(e => e.tagName.toLowerCase() + "." + String(e.className).split(" ").join(".") + " " +
        Math.round(e.getBoundingClientRect().right - window.innerWidth)).slice(0, 8)""")


def titles(page, scope=".card.app"):
    return page.locator(f"{scope} .title").all_inner_texts()


def test_the_fit_ring_sits_in_the_header_of_every_card_and_is_empty_when_there_is_no_score(apps, page):
    open_applications(page)
    card = page.locator(".card.app", has_text="Initech")
    expect(card.locator(".app-head .fitbox.scored span[role=img]")).to_have_text("70")
    expect(card.locator(".app-head .fitbox")).to_have_attribute("title", re.compile(r"fit: 70/100"))
    head, ring = (card.locator(sel).bounding_box() for sel in (".app-head", ".fitbox"))
    assert abs((head["x"] + head["width"]) - (ring["x"] + ring["width"])) < 8  # the ring ends the header
    hooli = page.locator(".card.app", has_text="Hooli").locator(".app-head .fitbox")
    expect(hooli.locator(".ring span")).to_have_text("–")
    expect(hooli).to_have_attribute("title", "Not scored yet")
    expect(page.locator(".card.app .app-head .fitbox")).to_have_count(5)
    expect(page.locator(".card.app .app-fit")).to_have_count(0)  # the "Fit 70" pill is gone from the cards


def test_cold_ones_wait_and_a_called_one_is_what_needs_you_and_all_show_the_chips(apps, page):
    open_applications(page)
    heads = [t.lower() for t in page.locator(".section h3").all_inner_texts()]
    assert heads == ["your move", "awaiting reply: recent"]
    assert titles(page)[0] == "Data Engineer"  # Globex, first under Your move
    expect(page.locator(".card.app", has_text="Globex").locator(".fitbox span[role=img]")).to_have_text("64")
    expect(page.locator(".card.app", has_text="Soylent").locator(".fitbox span[role=img]")).to_have_text("55")


def test_the_table_shows_the_chips_too(apps, page):
    open_applications(page)
    page.get_by_role("button", name="Table", exact=True).click()
    expect(page.locator("table.apps tbody tr")).to_have_count(5)
    row = page.locator("table.apps tbody tr", has_text="Umbrella")
    expect(row.locator(".app-fit")).to_have_text("Fit 91")
    expect(page.locator("table.apps tbody tr", has_text="Hooli").locator(".app-fit")).to_have_text("no score")


def test_sorting_by_fit_puts_the_best_first_and_the_unscored_last(apps, page):
    open_applications(page)
    sort = page.locator(SORT)
    expect(sort).to_have_value("")  # the current order unless asked
    before = titles(page)
    sort.select_option("fit")
    waiting = titles(page, ".card.app:has(.fitbox)")
    assert [t for t in waiting if t != "Data Engineer"] == ["Platform Engineer", "Data Lead", "Analyst", "SRE"]
    sort.select_option("")
    assert titles(page) == before  # back to how it was


def test_sorting_by_posted_pay_uses_the_top_of_the_band_and_puts_no_pay_last(apps, page):
    open_applications(page)
    page.locator(SORT).select_option("pay")
    waiting = [t for t in titles(page) if t != "Data Engineer"]
    assert waiting == ["Analyst", "Data Lead", "Platform Engineer", "SRE"]  # 190K, 170K, 130K, none


def test_the_table_takes_the_same_sorts_and_a_column_head_gives_the_order_back(apps, page):
    open_applications(page)
    page.get_by_role("button", name="Table", exact=True).click()
    page.locator(SORT).select_option("fit")
    roles = page.locator("table.apps tbody tr td.role")  # the title leads the cell (a link, or text with no link)
    first = roles.evaluate_all("cells => cells.map(c => c.firstChild.textContent.trim())")
    assert first == ["Platform Engineer", "Data Lead", "Data Engineer", "Analyst", "SRE"]
    page.locator("table.apps th button.sort", has_text="Company").click()
    expect(page.locator(SORT)).to_have_value("")


def test_the_sort_is_remembered_and_the_page_has_no_script_error(apps, page):
    open_applications(page)
    page.locator(SORT).select_option("pay")
    page.reload()
    page.wait_for_load_state("networkidle")
    expect(page.locator(SORT)).to_have_value("pay")
    assert not page.errors


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_looks_right_in_both_themes_and_at_a_narrow_width(apps, page, scheme):
    page.emulate_media(color_scheme=scheme)
    open_applications(page)
    snap(page, f"applications-fit-{scheme}")
    page.set_viewport_size({"width": 390, "height": 900})
    assert not sticking_out(page), "these reach past the right edge of the screen"
    expect(page.locator(".card.app .fitbox").first).to_be_visible()
