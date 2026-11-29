"""The Applications tab's pills in a real browser: Live and Waiting are pills like the statuses (no grey switch), and
picking Rejected or Withdrawn shows a second row of smaller pills, one per furthest stage reached (Interviewed (any),
each round kind with some, Unknown stage, No interview yet). A stage lists those applications as cards with the evidence
and a Timeline button, and picking it again clears it. The rows fit a narrow frame in both themes. Skipped where
Playwright or its browser isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
from datetime import date, timedelta

from jobwatch import config
from jobwatch.store import Store

from .test_browser import browser, page, sync_api, watchlist  # noqa: F401 (fixtures)


def ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


def seed(watchlist):
    store = Store(config.load(watchlist).state)
    form = store.add("Globex", "Data Analyst", status="applied")
    store.set_status([form.key], "rejected")
    a = store.add("Initech", "Field Engineer", status="applied")
    store.set_status([a.key], "screening")
    for days, kind in ((9, "recruiter_screen"), (4, "technical")):
        store.add_round(a.key, kind=kind, state="done", day=ago(days))
    store.set_status([a.key], "rejected")
    b = store.add("Umbrella", "Platform Engineer", status="applied")
    store.set_status([b.key], "screening")
    store.set_status([b.key], "withdrawn")
    store.add("Hooli", "Live Role", status="interviewing")
    store.add("Hooli", "Waiting Role", status="applied", follow_up="+10")
    store.close()


def open_applications(page):
    page.goto(page.url.split("#")[0] + "#applied")
    page.reload()
    page.wait_for_load_state("networkidle")
    sync_api.expect(page.locator(".status-filter .sf").first).to_be_visible(timeout=10000)


def pill(page, name):
    return page.locator(".status-filter:not(.sub-filter) .sf", has_text=name)


def sub(page, name):
    return page.locator(".sub-filter .sf", has_text=name)


def test_live_and_waiting_are_pills_like_the_others(page, watchlist):
    seed(watchlist)
    open_applications(page)
    assert page.locator(".live-filter, .seg-ctl:has-text('Waiting')").count() == 0  # the grey switch is gone
    names = page.locator(".status-filter:not(.sub-filter) .sf").all_inner_texts()
    assert [n.split("\n")[0] for n in names[:3]] == ["All", "Live", "Waiting"]  # right after All
    live, rejected = pill(page, "Live"), pill(page, "Rejected")
    sync_api.expect(live).to_have_class("sf")
    radius = "e => getComputedStyle(e).borderRadius"
    assert live.evaluate(radius) == rejected.evaluate(radius)
    sync_api.expect(live.locator(".dot")).to_have_count(1)
    sync_api.expect(live).to_have_attribute("title", "Live: screening, interviewing, offer.")
    live.click()
    sync_api.expect(live).to_have_attribute("aria-pressed", "true")
    sync_api.expect(page.locator(".card.app")).to_have_count(1)
    sync_api.expect(page.locator(".card.app")).to_contain_text("Live Role")
    pill(page, "Waiting").click()
    sync_api.expect(page.locator(".card.app")).to_have_count(1)
    sync_api.expect(page.locator(".card.app")).to_contain_text("Waiting Role")
    page.get_by_role("button", name="Clear filters").click()
    sync_api.expect(pill(page, "All")).to_have_attribute("aria-pressed", "true")
    assert page.errors == []


def test_rejected_shows_a_row_of_stage_pills_with_counts(page, watchlist):
    seed(watchlist)
    open_applications(page)
    sync_api.expect(page.locator(".sub-filter")).to_be_hidden()
    pill(page, "Rejected").click()
    sync_api.expect(page.locator(".sub-filter")).to_be_visible()
    sync_api.expect(sub(page, "Interviewed (any)")).to_contain_text("1")
    sync_api.expect(sub(page, "Tech interview")).to_contain_text("1")
    sync_api.expect(sub(page, "No interview yet")).to_contain_text("1")
    sync_api.expect(sub(page, "Recruiter screen")).to_have_count(0)  # nobody's furthest round was that one
    sync_api.expect(sub(page, "Unknown stage")).to_have_count(0)  # that one is withdrawn
    pill(page, "Withdrawn").click()
    sync_api.expect(sub(page, "Unknown stage")).to_contain_text("1")
    sync_api.expect(sub(page, "Interviewed (any)")).to_contain_text("1")
    sync_api.expect(sub(page, "No interview yet")).to_have_count(0)
    pill(page, "Applied").click()
    sync_api.expect(page.locator(".sub-filter")).to_be_hidden()
    assert page.errors == []


def test_a_coding_assignment_pill_shows_only_with_a_count_and_lists_its_applications(page, watchlist):
    store = Store(config.load(watchlist).state)
    a = store.add("Initech", "Field Engineer", status="applied")
    store.add_round(a.key, kind="coding_assessment", state="done", day=ago(3))
    store.set_status([a.key], "rejected")
    b = store.add("Umbrella", "Platform Engineer", status="applied")
    store.add_round(b.key, kind="recruiter_screen", state="done", day=ago(6))
    store.set_status([b.key], "withdrawn")
    store.close()
    open_applications(page)
    pill(page, "Rejected").click()
    sync_api.expect(sub(page, "Coding assignment")).to_contain_text("1")
    sync_api.expect(sub(page, "Recruiter screen")).to_have_count(0)  # that one is withdrawn
    sub(page, "Coding assignment").click()
    sync_api.expect(page.locator(".card.app")).to_have_count(1)
    sync_api.expect(page.locator(".card.app")).to_contain_text("Initech")
    pill(page, "Withdrawn").click()
    sync_api.expect(sub(page, "Coding assignment")).to_have_count(0)  # nothing there, and not the one picked
    sync_api.expect(sub(page, "Recruiter screen")).to_contain_text("1")
    assert page.errors == []


def test_a_stage_lists_those_with_the_evidence_and_picking_it_again_clears_it(page, watchlist):
    seed(watchlist)
    open_applications(page)
    pill(page, "Rejected").click()
    sub(page, "Tech interview").click()
    sync_api.expect(sub(page, "Tech interview")).to_have_attribute("aria-pressed", "true")
    cards = page.locator(".card.app.reached-card")
    sync_api.expect(cards).to_have_count(1)
    text = page.locator("main").inner_text()
    assert "Field Engineer" in text and "Data Analyst" not in text and "Platform Engineer" not in text
    sync_api.expect(cards.locator(".reached .sp")).to_contain_text("Furthest: Tech interview")
    sync_api.expect(cards.locator(".reached")).to_contain_text("rounds done: recruiter screen")
    sync_api.expect(cards.locator(".reached")).to_contain_text("tech interview")
    sync_api.expect(cards.locator(".reached .ev.when")).to_contain_text("Rejected")
    sub(page, "Tech interview").click()  # again: cleared
    sync_api.expect(sub(page, "Tech interview")).to_have_attribute("aria-pressed", "false")
    sync_api.expect(page.locator(".card.app.reached-card")).to_have_count(0)
    sub(page, "Interviewed (any)").click()
    sync_api.expect(page.locator(".card.app.reached-card")).to_have_count(1)
    sub(page, "No interview yet").click()
    sync_api.expect(page.locator(".card.app")).to_have_count(1)
    sync_api.expect(page.locator(".card.app")).to_contain_text("Data Analyst")
    sync_api.expect(page.locator(".reached-note")).to_contain_text("Nothing is recorded")
    assert page.errors == []


def test_unknown_stage_says_why_and_timeline_opens_the_rounds(page, watchlist):
    seed(watchlist)
    open_applications(page)
    pill(page, "Withdrawn").click()
    sub(page, "Unknown stage").click()
    sync_api.expect(page.locator(".reached-note")).to_contain_text("how far they got isn't known")
    card = page.locator(".card.app.reached-card", has_text="Platform Engineer")
    sync_api.expect(card.locator(".reached")).to_contain_text("screening")
    card.get_by_role("button", name="Timeline").click()
    sync_api.expect(page.locator("#dialog .rounds")).to_be_visible(timeout=10000)
    assert page.errors == []


def test_the_rows_fit_a_narrow_frame_in_both_themes(page, watchlist):
    seed(watchlist)
    open_applications(page)
    pill(page, "Rejected").click()
    sub(page, "Interviewed (any)").click()
    page.set_viewport_size({"width": 390, "height": 800})
    for theme in ("light", "dark"):
        page.evaluate(f"document.documentElement.dataset.theme = {theme!r}")
        sync_api.expect(page.locator(".card.app.reached-card")).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), theme
        sync_api.expect(page.locator(".sub-filter .sf").first).to_be_visible()
        sync_api.expect(page.locator(".reached .sp").first).to_be_visible()
    assert page.errors == []
