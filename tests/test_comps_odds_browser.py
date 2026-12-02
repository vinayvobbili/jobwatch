"""The Comps tab keeps where an application stands apart from what it is worth, in a real browser: a "Where it
stands" block (stage, dates, your own chance of an offer) under its own caption, the column heads and the order
carrying no stage, a low/medium/high control that saves at once and is kept in step between the table and a phone's
cards, and one calm notice when two live processes decide more than two weeks apart. The data is made up. With
JOBWATCH_SHOTS=<folder> the tab is saved as comps-odds-{light,dark,narrow}.png for looking at it. Skipped where
Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
from contextlib import contextmanager
from datetime import date, timedelta

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)
from .test_loading_screen_browser import snap

INITECH, GLOBEX, HOOLI = "manual:initech:data-lead", "manual:globex:platform-engineer", "manual:hooli:sre"


def days(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def decisions(watchlist):
    """Three live applications deciding 4, 12 and 27 days from now (Initech and Hooli 23 days apart at the ends), with
    pay told for two. List it before `page` in a test's arguments, so the page opens with them."""
    store = Store(config.load(watchlist).state)
    for company, title, status, pay in [("Initech", "Data Lead", "offer", "190K"),
                                        ("Globex", "Platform Engineer", "interviewing", "175K"),
                                        ("Hooli", "SRE", "screening", None)]:
        store.add(company, title, status=status, applied=days(-20), location="Boulder, CO")
        if pay:
            store.set_comp(f"{company.lower()}", offered=pay)
    store.add_round(GLOBEX, kind="panel", day=days(12), time="14:00")
    store.track(INITECH, follow_up=days(4))
    store.track(HOOLI, follow_up=days(27))
    store.close()


def open_comps(page):
    page.goto(page.url.split("#")[0] + "#comps")
    page.reload()
    page.wait_for_load_state("networkidle")
    sync_api.expect(page.locator("table.comps")).to_be_visible(timeout=15000)


@contextmanager
def saved(page, n=1):
    """Leave the block only once n saves of a job's numbers (POST /api/comp) have been answered: the page shows a pick
    at once, so only the answer says the store has it (networkidle says nothing of a request not yet sent)."""
    answered = []

    def done(response):
        if response.request.method == "POST" and response.url.endswith("/api/comp"):
            answered.append(response)
        return len(answered) >= n

    with page.expect_response(done):
        yield


def likelihood(watchlist):
    """The chance of an offer from Initech as the store has it now."""
    store = Store(config.load(watchlist).state)
    try:
        return (store.comp(INITECH) or {}).get("likelihood")
    finally:
        store.close()


def head_order(page):
    return page.locator("table.comps thead tr.hd th:not(.lbl) .co-cell > b").all_inner_texts()


def level(page, company, name):
    return page.locator("table.comps").get_by_role("group", name=f"Chance of an offer from {company}, your estimate") \
        .get_by_role("button", name=name, exact=True)


def test_where_it_stands_is_its_own_block_and_the_heads_and_order_carry_no_stage(decisions, page, watchlist):
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    heads = page.locator("table.comps thead tr.hd")
    assert "offer" not in heads.inner_text().lower() and "interviewing" not in heads.inner_text().lower()
    assert page.locator("table.comps .stagechip, table.comps .stagebadge").count() == 0
    rows = page.locator("table.comps tbody tr")
    sync_api.expect(rows.first.locator("th")).to_have_text("Where it stands")
    labels = page.locator("table.comps tbody tr:not(.sect) th.lbl .rl-txt").all_text_contents()
    assert labels[:5] == ["Stage", "Applied", "Next step", "Next decision", "Chance of an offer"]
    stage = page.locator("table.comps tbody tr", has=page.locator("th.lbl", has_text="Stage")).first
    assert stage.locator("td .stage-plain").all_text_contents() == ["offer", "interviewing", "screening"]
    before = head_order(page)
    assert len(before) == 3
    # the same order after the furthest-along job and the earliest one swap stages
    store = Store(config.load(watchlist).state)
    store.set_status([HOOLI], "offer")
    store.set_status([INITECH], "screening")
    store.close()
    open_comps(page)
    assert head_order(page) == before


def test_the_chance_of_an_offer_is_your_own_pick_saved_at_once_and_cleared_by_a_second_tap(decisions, page, watchlist):
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    assert level(page, "Initech", "High").get_attribute("aria-pressed") == "false"
    with saved(page):  # the control answers at once; the store has it only once the save has been answered
        level(page, "Initech", "High").click()
    sync_api.expect(level(page, "Initech", "High")).to_have_attribute("aria-pressed", "true")
    assert level(page, "Globex", "High").get_attribute("aria-pressed") == "false"  # only that job
    assert likelihood(watchlist) == "high"
    open_comps(page)
    sync_api.expect(level(page, "Initech", "High")).to_have_attribute("aria-pressed", "true")  # kept
    level(page, "Initech", "Low").focus()
    with saved(page):
        page.keyboard.press("Enter")  # a button: the keyboard sets it too
    sync_api.expect(level(page, "Initech", "Low")).to_have_attribute("aria-pressed", "true")
    sync_api.expect(level(page, "Initech", "High")).to_have_attribute("aria-pressed", "false")
    assert likelihood(watchlist) == "low"
    with saved(page):
        level(page, "Initech", "Low").click()  # the same level again clears it
    sync_api.expect(level(page, "Initech", "Low")).to_have_attribute("aria-pressed", "false")
    assert likelihood(watchlist) is None
    # marked as yours, apart from the worked-out dates
    assert page.locator(".srcnote.mine").first.inner_text() == "Your estimate"


def test_quick_taps_are_saved_in_the_order_they_were_made(decisions, page, watchlist):
    """Two taps made before the first save is answered must not race: the second goes out only once the first is
    answered, so the store ends on the last tap, not on whichever request the server happened to finish last."""
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    sent = []

    def first_waits(route):  # keep the first save in the browser until answered; let any other through
        sent.append(route)
        if len(sent) > 1:
            route.continue_()

    page.route("**/api/comp", first_waits)
    level(page, "Initech", "Low").click()
    level(page, "Initech", "Low").click()  # the same level again: clears it
    sync_api.expect(level(page, "Initech", "Low")).to_have_attribute("aria-pressed", "false")  # shown at once
    page.wait_for_timeout(500)
    assert len(sent) == 1  # the clearing waits its turn behind the first save
    with saved(page, 2):  # the first save is answered, then the second goes out and is answered
        sent[0].continue_()
    assert likelihood(watchlist) is None


def test_two_decisions_more_than_two_weeks_apart_get_one_notice_naming_both_ends(decisions, page, watchlist):
    page.set_viewport_size({"width": 1280, "height": 1500})
    open_comps(page)
    note = page.locator(".timing-note")
    sync_api.expect(note).to_have_count(1)
    text = note.inner_text()
    assert "Initech decides about" in text and "Hooli about" in text and "23 days apart" in text
    assert "ask the later one to move faster, or the earlier one for more time" in text
    assert "Globex" not in note.locator("p").inner_text()  # only the two ends are named
    store = Store(config.load(watchlist).state)
    store.track(HOOLI, follow_up=days(15))  # now 11 days apart
    store.close()
    open_comps(page)
    sync_api.expect(page.locator(".timing-note")).to_have_count(0)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_tab_in_light_and_dark(decisions, page, watchlist, scheme):
    store = Store(config.load(watchlist).state)
    store.set_comp(INITECH, likelihood="high")
    store.set_comp(GLOBEX, likelihood="medium")
    store.close()
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size({"width": 1280, "height": 1900})
    open_comps(page)
    snap(page, f"comps-odds-{scheme}")


def test_the_tab_at_phone_width_keeps_one_control_per_card_and_no_sideways_scroll(decisions, page, watchlist):
    store = Store(config.load(watchlist).state)
    store.set_comp(GLOBEX, likelihood="medium")
    store.close()
    page.set_viewport_size({"width": 390, "height": 2600})
    page.goto(page.url.split("#")[0] + "#comps")
    page.reload()
    page.wait_for_load_state("networkidle")
    sync_api.expect(page.locator(".comp-cards")).to_be_visible(timeout=15000)
    cards = page.locator(".comp-cards .panel")
    assert cards.count() == 3
    group = page.locator(".comp-cards").get_by_role("group", name="Chance of an offer from Globex, your estimate")
    sync_api.expect(group.get_by_role("button", name="Medium", exact=True)).to_have_attribute("aria-pressed", "true")
    group.get_by_role("button", name="High", exact=True).click()
    sync_api.expect(group.get_by_role("button", name="High", exact=True)).to_have_attribute("aria-pressed", "true")
    sync_api.expect(group.get_by_role("button", name="Medium", exact=True)).to_have_attribute("aria-pressed", "false")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.evaluate("window.scrollTo(0, 0)")
    sync_api.expect(page.locator(".timing-note")).to_be_visible()
    snap(page, "comps-odds-narrow-top")
    cards.nth(1).scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, -90)")  # a little of the card's head, under the sticky nav
    snap(page, "comps-odds-narrow")
