"""A staffing firm's jobs in a real browser (headless Chromium through Playwright): the neutral "Staffing firm" tag on a
card (its tooltip says whether you marked it or jobwatch guessed), the warning in the Check row, and the toggle in the
job's details: it saves at once, says so with an Undo, goes back with a message when the save fails, and the tag follows
on the card behind. All of it in the light and dark themes and at phone width (390 px). Screenshots go to JOBWATCH_SHOTS
when it is set. The data is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_apply_next_browser's do)

import json
import re

import pytest
import yaml

from jobwatch import config
from jobwatch.filters import STAFFING_WARNING, STAFFING_WHY

from .test_browser import FILTERS, browser, jobs, sync_api  # noqa: F401
from .test_loading_screen_browser import snap

expect = sync_api.expect
PHONE = {"width": 390, "height": 844}
ACME_101 = "greenhouse:acme:101"          # Senior Software Engineer, Platform: posted 3 days ago, so on Today
GLOBEX_ML = "lever:globex:aaaa-1111"      # a Lever board names no company: the card says "globex"


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("# my watchlist\n" + yaml.safe_dump({
        "companies": ["greenhouse:acme", "lever:globex"], "filters": FILTERS,
        "keywords": {"Python": 2, "LLM": 3}, "state": "state.db", "cache": "cache"}))
    return path


def mark(watchlist, *names):
    watchlist.write_text(watchlist.read_text() + f"staffing_firms: {json.dumps(list(names))}\n")


def open_page(browser, server, path="today", **options):
    ctx = browser.new_context(**options)
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.on("response", lambda r: r.status >= 400 and page.errors.append(f"{r.status} {r.url}"))
    page.goto(f"http://127.0.0.1:{server}/#{path}")
    page.wait_for_load_state("networkidle")
    page.ctx = ctx
    return page


def shut(page):
    assert page.errors == []
    assert "[object " not in page.locator("body").inner_text()
    page.close()
    page.ctx.close()


def card(page, key):
    return page.locator(f'[id="job-{key}"]')


def tag(page, key):
    return card(page, key).locator(".badge.staffing")


def open_details(page, key):
    card(page, key).locator(".btn.act-details").click()
    expect(page.locator("#dialog .staff-toggle")).to_have_count(1)
    return page.locator("#dialog .staff-toggle")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_marked_firms_card_has_the_neutral_tag_its_tooltip_and_the_warning(jobs, browser, server, watchlist, scheme):
    mark(watchlist, "Acme")
    page = open_page(browser, server, color_scheme=scheme)
    expect(card(page, ACME_101)).to_be_visible()
    expect(tag(page, ACME_101)).to_have_text("Staffing firm")
    expect(tag(page, ACME_101)).to_have_attribute("title", STAFFING_WHY["marked"])
    expect(card(page, ACME_101).locator(".warns")).to_contain_text(STAFFING_WARNING)
    # neutral: the chip's own surface and text, not the attention colour of a duplicate or a check
    colours = page.evaluate("""(sel) => {
        const probe = (css) => { const d = document.createElement('i'); d.style.cssText = css; document.body.append(d);
          const c = getComputedStyle(d); const out = [c.backgroundColor, c.color]; d.remove(); return out; };
        const b = getComputedStyle(document.querySelector(sel));
        return { badge: [b.backgroundColor, b.color], chip: probe('background:var(--chip);color:var(--chip-text)'),
                 warn: probe('background:var(--warn);color:var(--warn)') }; }""",
                           f'[id="job-{ACME_101}"] .badge.staffing')
    assert colours["badge"] == colours["chip"] and colours["badge"][0] != colours["warn"][0]
    snap(page, f"staffing-card-{scheme}")
    shut(page)


def test_a_guessed_firm_says_so_in_its_tooltip_and_an_ordinary_company_has_no_tag(jobs, browser, server, watchlist):
    from jobwatch.store import Store

    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:  # the posting's own words: an agency, never marked
        job, _ = store.find(ACME_101)
        job.description = "We are hiring on behalf of our client, a retailer in Boulder."
        store.update(job)
    finally:
        store.close()
    page = open_page(browser, server)
    expect(tag(page, ACME_101)).to_have_attribute("title", re.compile(r"^Guessed from the posting"))
    assert "Mark the company as a staffing firm to be sure" in tag(page, ACME_101).get_attribute("title")
    page.goto(f"http://127.0.0.1:{server}/#company/Globex")
    page.wait_for_load_state("networkidle")
    expect(card(page, GLOBEX_ML)).to_be_visible()
    expect(page.locator(".badge.staffing")).to_have_count(0)
    shut(page)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_job_whose_client_is_named_says_via_the_firm_not_staffing_firm(jobs, browser, server, watchlist, scheme):
    from jobwatch.store import Store

    store = Store(config.load(watchlist).state)
    try:  # `jobwatch client` on a job from a recruiter: the client is its company, the firm is kept as agency
        job, _ = store.find(ACME_101)
        job.company_name, job.agency = "Hooli Health", "Initech Staffing"
        store.update(job)
    finally:
        store.close()
    page = open_page(browser, server, color_scheme=scheme)
    expect(tag(page, ACME_101)).to_have_text("via Initech Staffing")
    expect(tag(page, ACME_101)).to_have_attribute("title", STAFFING_WHY["via"])
    expect(card(page, ACME_101).locator(".warns")).to_contain_text("via Initech Staffing: ask full-time vs contract")
    assert "ask the client's name" not in card(page, ACME_101).inner_text()
    assert "Staffing firm" not in card(page, ACME_101).inner_text()
    snap(page, f"staffing-via-card-{scheme}")
    card(page, ACME_101).locator(".btn.act-details").click()
    expect(page.locator("#dialog .badge.staffing")).to_have_text("via Initech Staffing")
    expect(page.locator("#dialog .staff-toggle")).to_have_count(0)  # the client is no staffing firm to mark
    shut(page)


def test_at_phone_width_the_tag_stays_inside_the_card_and_nothing_spills_sideways(jobs, browser, server, watchlist):
    mark(watchlist, "Acme")
    page = open_page(browser, server, viewport=PHONE, color_scheme="light")
    expect(tag(page, ACME_101)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    inside, edge = card(page, ACME_101).bounding_box(), tag(page, ACME_101).bounding_box()
    assert edge["x"] >= inside["x"] and edge["x"] + edge["width"] <= inside["x"] + inside["width"]
    card(page, ACME_101).scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, -80)")
    snap(page, "staffing-card-phone")
    open_details(page, ACME_101)
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    toggle = page.locator("#dialog .staff-toggle").bounding_box()
    box = page.locator("#dialog").bounding_box()
    assert toggle["x"] >= box["x"] and toggle["x"] + toggle["width"] <= box["x"] + box["width"]
    snap(page, "staffing-details-phone")
    shut(page)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_toggle_in_the_details_marks_at_once_with_an_undo_and_the_card_follows(jobs, browser, server, watchlist,
                                                                                  scheme):
    page = open_page(browser, server, "company/Globex", color_scheme=scheme)
    expect(card(page, GLOBEX_ML)).to_be_visible()
    expect(tag(page, GLOBEX_ML)).to_have_count(0)
    toggle = open_details(page, GLOBEX_ML)
    expect(toggle).to_have_attribute("aria-pressed", "false")
    expect(toggle).to_have_text("Mark as a staffing firm")
    snap(page, f"staffing-details-before-{scheme}")
    toggle.click()
    # the company as the card shows it
    expect(page.locator("#toastText")).to_have_text("Marked globex as a staffing firm")
    expect(page.locator("#toastUndo")).to_be_visible()
    expect(page.locator("#dialog .staff-toggle")).to_have_attribute("aria-pressed", "true")  # the dialog drew again
    expect(page.locator("#dialog .badge.staffing")).to_have_attribute("title", STAFFING_WHY["marked"])
    assert config.load(watchlist).staffing_firms == ["globex"]  # saved already, not on close
    assert "# my watchlist" in watchlist.read_text()
    snap(page, f"staffing-details-marked-{scheme}")
    page.keyboard.press("Escape")
    expect(tag(page, GLOBEX_ML)).to_have_text("Staffing firm")  # the page behind drew again on close
    toggle = open_details(page, GLOBEX_ML)
    toggle.click()  # off again, by the toggle itself
    expect(page.locator("#toastText")).to_have_text("globex is no longer marked as a staffing firm")
    assert config.load(watchlist).staffing_firms == []
    page.locator("#toastUndo").click()  # and the Undo of that puts the mark back
    expect(page.locator("#dialog .staff-toggle")).to_have_attribute("aria-pressed", "true")
    assert config.load(watchlist).staffing_firms == ["globex"]
    shut(page)


def test_a_failed_save_puts_the_toggle_back_and_says_why(jobs, browser, server, watchlist):
    before = watchlist.read_text()
    page = open_page(browser, server, "company/Globex")
    page.route("**/api/company/staffing", lambda route: route.fulfill(
        status=500, content_type="application/json", body=json.dumps({"error": "The disk is full."})))
    toggle = open_details(page, GLOBEX_ML)
    toggle.click()
    expect(page.locator("#toastText")).to_have_text("Not saved: The disk is full.")
    expect(page.locator("#toastUndo")).to_be_hidden()
    expect(toggle).to_have_attribute("aria-pressed", "false")
    expect(toggle).to_have_text("Mark as a staffing firm")
    expect(toggle).to_be_enabled()
    assert watchlist.read_text() == before
    page.errors = [e for e in page.errors if "api/company/staffing" not in e]  # the 500 was asked for
    snap(page, "staffing-details-save-failed")
    shut(page)


def test_the_toggle_is_a_real_button_with_a_name_and_the_keyboard_works(jobs, browser, server, watchlist):
    page = open_page(browser, server, "company/Globex")
    toggle = open_details(page, GLOBEX_ML)
    assert toggle.evaluate("e => e.tagName") == "BUTTON" and toggle.get_attribute("type") == "button"
    toggle.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#toastText")).to_have_text("Marked globex as a staffing firm")
    expect(page.locator("#dialog .staff-toggle")).to_have_attribute("aria-pressed", "true")
    assert config.load(watchlist).staffing_firms == ["globex"]
    shut(page)


@pytest.mark.parametrize("options", [{"color_scheme": "light"}, {"color_scheme": "dark"},
                                     {"viewport": PHONE, "color_scheme": "light"}], ids=["light", "dark", "phone"])
def test_comps_shows_the_tag_on_a_marked_firms_job_and_not_on_the_other(browser, server, watchlist, options):
    from jobwatch.store import Store

    mark(watchlist, "Acme Tech Group")
    store = Store(config.load(watchlist).state)
    try:
        for name, title, status in (("Acme Tech Group", "Platform Engineer", "interviewing"),
                                    ("Initech", "Data Lead", "screening")):
            store.add(name, title, status=status, applied="2026-10-01", location="Remote")
    finally:
        store.close()
    page = open_page(browser, server, "comps", **options)
    expect(page.locator(".badge.staffing").first).to_be_visible()
    assert page.locator(".badge.staffing").evaluate_all("els => els.every(e => e.textContent === 'Staffing firm')")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    scheme = "phone" if "viewport" in options else options["color_scheme"]
    snap(page, f"staffing-comps-{scheme}")
    shut(page)
