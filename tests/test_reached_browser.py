"""The Applications tab's chips in a real browser: a top row of groups (All, Needs you, Waiting, Quiet, Closed) whose
counts add up to All, a second row under the chosen group with its stages and their counts, and, under Rejected or
Withdrawn, a third row of smaller chips, one per furthest stage reached (Interviewed (any), each round kind with some,
Unknown stage, No interview yet). A stage lists those applications as cards with the evidence and a Timeline button,
and picking it again clears it. The rows fit a narrow frame in both themes. Skipped where Playwright or its browser
isn't installed."""

# ruff: noqa: F811  (a test's `page` argument is the fixture imported from test_browser)
import re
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
    """A chip on the top row: All or a group."""
    return page.locator(".group-filter .sf", has_text=name)


def stage(page, name):
    """A chip on the second row: a stage inside the chosen group."""
    return page.locator(".stage-filter .sf", has_text=name)


def sub(page, name):
    """A chip on the third row, under Rejected or Withdrawn: how far it got."""
    return page.locator(".reach-filter .sf", has_text=name)


def open_stage(page, name):
    """Pick a closed stage (Rejected, Withdrawn): the Closed group first, when its stage row isn't up."""
    if not page.locator(".stage-filter").is_visible():
        pill(page, "Closed").click()
    stage(page, name).click()


def count(chip):
    return int(chip.locator(".c").inner_text())


def test_the_groups_add_up_to_all_and_each_has_its_stages(page, watchlist):
    seed(watchlist)
    open_applications(page)
    names = page.locator(".group-filter .sf").all_inner_texts()
    assert [n.split("\n")[0] for n in names] == ["All", "Needs you", "Waiting", "Quiet", "Closed"]
    groups = ["Needs you", "Waiting", "Quiet", "Closed"]
    assert sum(count(pill(page, g)) for g in groups) == count(pill(page, "All")) == 5
    assert [count(pill(page, g)) for g in groups] == [1, 1, 0, 3]
    sync_api.expect(page.locator(".stage-filter")).to_be_hidden()  # a stage row needs a group
    sync_api.expect(page.locator(".hero .stat .num")).to_have_text(["1", "1", "0", "3"])  # the tiles say the same
    sync_api.expect(pill(page, "Needs you")).to_have_attribute("title", re.compile("follow-up"))
    sync_api.expect(pill(page, "All")).to_have_attribute("aria-pressed", "true")
    # by default what needs you and what waits are listed; closed ones are folded away
    sync_api.expect(page.locator(".card.app")).to_have_count(2)
    sync_api.expect(page.locator("details.fold.closed")).not_to_have_attribute("open", "")
    pill(page, "Needs you").click()
    sync_api.expect(pill(page, "Needs you")).to_have_attribute("aria-pressed", "true")
    sync_api.expect(page.locator(".card.app")).to_have_count(1)
    sync_api.expect(page.locator(".card.app")).to_contain_text("Live Role")
    sync_api.expect(stage(page, "Interviewing")).to_contain_text("1")
    assert page.url.endswith("#applied/needs")
    pill(page, "Waiting").click()
    sync_api.expect(page.locator(".card.app")).to_have_count(1)
    sync_api.expect(page.locator(".card.app")).to_contain_text("Waiting Role")
    sync_api.expect(stage(page, "Awaiting reply")).to_contain_text("1")
    sync_api.expect(page.locator(".stage-filter .sf", has_text="Applied")).to_have_count(0)  # it is Awaiting reply
    page.get_by_role("button", name="Clear filters").click()
    sync_api.expect(pill(page, "All")).to_have_attribute("aria-pressed", "true")
    sync_api.expect(page.locator(".stage-filter")).to_be_hidden()
    assert page.errors == []


def test_the_group_is_kept_across_a_reload_and_in_the_link(page, watchlist):
    seed(watchlist)
    open_applications(page)
    pill(page, "Closed").click()
    sync_api.expect(page.locator(".card.app")).to_have_count(3)  # the fold opens by itself
    page.reload()
    sync_api.expect(pill(page, "Closed")).to_have_attribute("aria-pressed", "true", timeout=10000)
    page.goto(page.url.split("#")[0] + "#applied/waiting")
    sync_api.expect(pill(page, "Waiting")).to_have_attribute("aria-pressed", "true", timeout=10000)
    sync_api.expect(page.locator(".card.app")).to_have_count(1)
    assert page.errors == []


def test_closed_shows_its_stages_and_rejected_a_row_of_how_far_it_got(page, watchlist):
    seed(watchlist)
    open_applications(page)
    pill(page, "Closed").click()
    sync_api.expect(stage(page, "Rejected")).to_contain_text("2")
    sync_api.expect(stage(page, "Withdrawn")).to_contain_text("1")
    assert sum(count(c) for c in stage(page, "").all()) == count(pill(page, "Closed"))
    sync_api.expect(page.locator(".reach-filter")).to_be_hidden()
    stage(page, "Rejected").click()
    sync_api.expect(page.locator(".reach-filter")).to_be_visible()
    sync_api.expect(sub(page, "Interviewed (any)")).to_contain_text("1")
    sync_api.expect(sub(page, "Tech interview")).to_contain_text("1")
    sync_api.expect(sub(page, "No interview yet")).to_contain_text("1")
    sync_api.expect(sub(page, "Recruiter screen")).to_have_count(0)  # nobody's furthest round was that one
    sync_api.expect(sub(page, "Unknown stage")).to_have_count(0)  # that one is withdrawn
    open_stage(page, "Withdrawn")
    sync_api.expect(sub(page, "Unknown stage")).to_contain_text("1")
    sync_api.expect(sub(page, "Interviewed (any)")).to_contain_text("1")
    sync_api.expect(sub(page, "No interview yet")).to_have_count(0)
    pill(page, "All").click()
    sync_api.expect(page.locator(".reach-filter")).to_be_hidden()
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
    open_stage(page, "Rejected")
    sync_api.expect(sub(page, "Coding assignment")).to_contain_text("1")
    sync_api.expect(sub(page, "Recruiter screen")).to_have_count(0)  # that one is withdrawn
    sub(page, "Coding assignment").click()
    sync_api.expect(page.locator(".card.app")).to_have_count(1)
    sync_api.expect(page.locator(".card.app")).to_contain_text("Initech")
    open_stage(page, "Withdrawn")
    sync_api.expect(sub(page, "Coding assignment")).to_have_count(0)  # nothing there, and not the one picked
    sync_api.expect(sub(page, "Recruiter screen")).to_contain_text("1")
    assert page.errors == []


def test_a_stage_lists_those_with_the_evidence_and_picking_it_again_clears_it(page, watchlist):
    seed(watchlist)
    open_applications(page)
    open_stage(page, "Rejected")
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
    open_stage(page, "Withdrawn")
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
    open_stage(page, "Rejected")
    sub(page, "Interviewed (any)").click()
    page.set_viewport_size({"width": 390, "height": 800})
    for theme in ("light", "dark"):
        page.evaluate(f"document.documentElement.dataset.theme = {theme!r}")
        sync_api.expect(page.locator(".card.app.reached-card")).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), theme
        sync_api.expect(page.locator(".reach-filter .sf").first).to_be_visible()
        sync_api.expect(page.locator(".group-filter .sf").last).to_be_visible()
        sync_api.expect(page.locator(".reached .sp").first).to_be_visible()
    assert page.errors == []
