"""A job card says where the job came from (a company's board, an alert, a list, yours) and when jobwatch ingested
it, on a line of its own under the company: the title keeps its spot. The tooltips have the exact local time, Today
can be narrowed by the kind of source, and the details list every way it was seen. Headless Chromium through
Playwright; the companies are made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_card_header_browser's do)

import pytest

from jobwatch import alerts, config
from jobwatch.store import Store

from .test_browser import FILTERS, assert_no_object_text, browser, chip, jobs, sync_api, watchlist  # noqa: F401

LINK = "https://www.linkedin.com/jobs/view/4100000077/"


def alert_job(path) -> str:
    """A job a LinkedIn alert brought, at a company with no watched board, since seen on its Lever board too."""
    store = Store(config.load(path).state)
    try:
        a = alerts.Alert("Platform Engineer", "Initech", "Boulder, CO", url=LINK, site="linkedin", via="linkedin-alert")
        job = alerts.email_job(a)
        store.keep(job, came=a.via, url=a.url)
        store.set_via(job.key, a.via)
        store.saw(job.key, "board", url="https://jobs.lever.co/initech/1", source="lever")
        return job.key
    finally:
        store.close()


def open_page(browser, server, tab="today"):
    page = browser.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server}/#{tab}")
    page.wait_for_load_state("networkidle")
    return page


@pytest.fixture
def alerted(jobs, watchlist):
    config.save(watchlist, {"filters": {**FILTERS, "min_fit": 0}})
    return alert_job(watchlist)


@pytest.fixture
def today(browser, server, alerted):
    page = open_page(browser, server)
    chip(page, "Posted within", "14d").click()
    sync_api.expect(page.locator(".card.job").first).to_be_visible()
    page.alerted = alerted
    yield page
    assert_no_object_text(page)
    assert page.errors == []
    page.close()


def card(page, key):
    return page.locator(f'[id="job-{key}"]')


def test_a_card_names_each_source_and_when_it_was_ingested_under_the_company(today):
    mine = card(today, today.alerted)
    line = mine.locator(".origin")
    assert line.locator(".src").all_inner_texts() == ["LinkedIn alert", "Lever board"]
    assert [line.locator(".src").nth(i).get_attribute("data-kind") for i in range(2)] == ["alert", "board"]
    assert line.locator(".src svg").count() == 2
    tip = line.locator(".src").first.get_attribute("title")
    assert "Where jobwatch saw this job" in tip and "LinkedIn alert: " in tip and "Lever board: " in tip
    # each chip says first what its own kind of source is, in plain words
    assert tip.startswith("LinkedIn alert: from a job-alert email.")
    assert line.locator(".src").nth(1).get_attribute("title").startswith("Lever board: read from the job board itself.")
    got = line.locator(".ingested")
    assert got.inner_text() == "Ingested just now"
    exact = got.get_attribute("title")
    assert ("AM" in exact or "PM" in exact) and "first recorded" in exact
    title = mine.locator(".jc-title").bounding_box()
    meta, box = mine.locator(".jc-meta").bounding_box(), line.bounding_box()
    assert box["y"] >= meta["y"] + meta["height"] - 1 > title["y"]
    assert mine.locator(".jc-title .src, .jc-title .origin").count() == 0
    board = today.locator(".card.job", has_text="Acme").first
    assert board.locator(".origin .src").all_inner_texts() == ["Greenhouse board"]


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 1000])
def test_the_source_line_stays_inside_its_card(today, scheme, width):
    today.emulate_media(color_scheme=scheme)
    today.set_viewport_size({"width": width, "height": 900})
    today.wait_for_timeout(700)
    mine = card(today, today.alerted)
    over = mine.evaluate("""c => { const right = c.getBoundingClientRect().right, ring = c.querySelector(".fitbox");
      return [...c.querySelectorAll(".origin > *")].filter(e => { const r = e.getBoundingClientRect(),
        b = ring.getBoundingClientRect(); return r.right > right + .5 ||
        (r.left < b.right && r.right > b.left + .5 && r.top < b.bottom && r.bottom > b.top + .5); })
        .map(e => e.textContent); }""")
    assert over == []


def test_today_can_be_narrowed_to_one_kind_of_source(today):
    group = today.locator(".hint", has_text="Source").first.locator("xpath=following-sibling::div[1]")
    assert group.get_by_role("button").all_inner_texts() == ["Any", "Boards", "Alerts"]
    before = today.locator(".card.job").count()
    chip(today, "Source", "Alerts").click()
    sync_api.expect(today.locator(".card.job")).to_have_count(1)
    sync_api.expect(card(today, today.alerted)).to_be_visible()
    chip(today, "Source", "Any").click()
    sync_api.expect(today.locator(".card.job")).to_have_count(before)


def test_with_one_kind_of_source_there_is_no_source_filter(browser, server, jobs, watchlist):
    page = open_page(browser, server)
    try:
        chip(page, "Posted within", "14d").click()
        sync_api.expect(page.locator(".card.job").first).to_be_visible()
        assert page.locator(".hint", has_text="Source").count() == 0
        assert page.errors == []
    finally:
        page.close()


def test_the_details_say_when_it_was_ingested_and_every_way_it_was_seen(today):
    card(today, today.alerted).get_by_role("button", name="Details").click()
    seen = today.locator("#dialog .d-fact.seen-from")
    sync_api.expect(seen).to_be_visible(timeout=10000)
    assert seen.locator(".src").all_inner_texts() == ["LinkedIn alert", "Lever board"]
    facts = today.locator("#dialog .d-facts .d-fact", has_text="Ingested").first.inner_text()
    assert "AM" in facts or "PM" in facts


def test_an_application_card_and_the_table_row_say_it_too(browser, server, alerted, watchlist):
    store = Store(config.load(watchlist).state)
    store.set_status([alerted], "applied")
    store.close()
    page = open_page(browser, server, "applied")
    try:
        chips = page.locator(f'.card.app[data-key="{alerted}"] .origin .src')
        sync_api.expect(chips.first).to_be_visible(timeout=10000)
        got = page.evaluate("""async () => { const d = await api("/api/applications");
          return appRow(d.applications[0], d).querySelector("td.role .origin").innerText; }""")
        assert "LinkedIn alert" in got and "Ingested" in got
        assert_no_object_text(page)
        assert page.errors == []
    finally:
        page.close()
