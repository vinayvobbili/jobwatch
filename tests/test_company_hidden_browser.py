"""The roles your filters hide, on a company's page, in a real browser (headless Chromium through Playwright): a box
beside the page counts them by the filter that hid them, a button lists them below the other roles without leaving the
page or touching the saved setting (collapsed until pressed, 25 at a time, best fit first, with a title search and a
spinner that counts seconds while a page comes), each card says why it was hidden, and a button hides them again.
Skipped roles stay in the Closed group, and the "every role" view has no such box. In the light and dark themes.
Screenshots go to JOBWATCH_SHOTS when it is set. The company and its roles are made up. Skipped where Playwright or its
browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_staffing_browser's do)

import re

import pytest
import yaml

from jobwatch import config
from jobwatch.score import resume_id
from jobwatch.store import Store

from .test_browser import FILTERS, browser, sync_api  # noqa: F401
from .test_company import board_job
from .test_loading_screen_browser import snap
from .test_progressive_browser import Held
from .test_staying_card import FIT

expect = sync_api.expect
BOULDER = ["Boulder, CO"]  # one of FILTERS' places
HEAD = ".hidden-group .closed-head"
CARDS = ".hidden-cards .card.job"


@pytest.fixture
def watchlist(tmp_path):
    cv = tmp_path / "cv.md"
    cv.write_text("# Jane Doe")
    path = tmp_path / "jobwatch.yaml"
    path.write_text("# my watchlist\n" + yaml.safe_dump({
        "companies": ["lever:initech"], "filters": {**FILTERS, "min_fit": 60}, "resume": str(cv),
        "scoring": {"auto": False}, "keywords": {"Python": 2}, "state": "state.db", "cache": "cache"}))
    return path


@pytest.fixture
def initech(watchlist):
    """Initech: two engineers your filters pass, 33 they hide (30 tellers by title, 2 in Omaha by place, one scored 38
    by fit) and one skipped teller, which the Closed group holds."""
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        def job(id_, title, **kw):
            return board_job(id_, title, "Initech", board="initech", locations=kw.pop("locations", BOULDER), **kw)
        store.sync("lever", "initech", [
            job("p1", "Staff Engineer"), job("p2", "Data Engineer"), job("f1", "Platform Engineer"),
            job("o1", "Network Engineer", locations=["Omaha, NE"]),
            job("o2", "Network Engineer II", locations=["Omaha, NE"]),
            job("s1", "Vault Teller"), *[job(f"t{n:02d}", f"Teller {n:02d}") for n in range(1, 31)]])
        store.save_score("lever:initech:f1", resume_id(cfg.resume, cfg.prompts, cfg.context_id),
                         {**FIT, "score": 38, "flags": []})
        store.set_status(["lever:initech:s1"], "skipped")
    finally:
        store.close()
    return watchlist


def open_company(browser, server, scheme="dark", **options):
    ctx = browser.new_context(color_scheme=scheme, **options)
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.on("response", lambda r: r.status >= 400 and page.errors.append(f"{r.status} {r.url}"))
    page.goto(f"http://127.0.0.1:{server}/#company/Initech")
    page.ctx = ctx
    expect(page.locator("main h1")).to_have_text("Initech")
    return page


def shut(page):
    assert page.errors == []
    assert "[object " not in page.locator("body").inner_text()
    page.close()
    page.ctx.close()


def box(page):
    return page.locator(".panel:has(> h4:text-is('Hidden by your filters'))")


def test_a_box_counts_the_hidden_roles_by_filter_and_lists_none_until_asked(initech, browser, server):
    page = open_company(browser, server)
    expect(box(page)).to_be_visible()
    expect(box(page).locator(".hb-lead")).to_have_text("33 open roles your filters hide")
    kinds = {c.get_attribute("data-kind"): c.inner_text() for c in box(page).locator(".hb-kind").all()}
    assert kinds == {"title": "30 by title", "place": "2 by place", "fit": "1 by fit"}
    expect(page.locator(HEAD)).to_have_text("Hidden by your filters (33)")
    expect(page.locator(HEAD)).to_have_attribute("aria-expanded", "false")
    expect(page.locator(CARDS)).to_have_count(0)  # collapsed: nothing drawn
    expect(page.locator(".card.job")).to_have_count(2)  # the two your filters pass
    expect(page.locator(".closed-head", has_text="Closed (1)")).to_have_count(1)  # skipped: as before
    assert box(page).bounding_box()["x"] < page.locator(".content").bounding_box()["x"]  # in the side column
    snap(page, "company-hidden-box")
    shut(page)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_show_them_lists_a_page_best_fit_first_with_why_and_hide_them_again_folds_it(initech, browser, server, scheme):
    before = initech.read_text()
    page = open_company(browser, server, scheme)
    toggle = box(page).locator(".hb-toggle")
    expect(toggle).to_have_text("Show them here")
    toggle.click()
    cards = page.locator(CARDS)
    expect(cards).to_have_count(25)  # a page, not the 33
    expect(page.locator(".hidden-count")).to_have_text("Showing 25 of 33, best fit first")
    expect(toggle).to_have_text("Hide them again")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    first = cards.first
    expect(first.locator(".jc-title")).to_contain_text("Platform Engineer")  # the one with a score first
    expect(first.locator(".hidden-chip")).to_have_text("Hidden: fit 38/100")
    expect(first.locator(".hidden-chip")).to_have_attribute("title", "Hidden from Today by your fit filter: fit 38/100")
    expect(cards.nth(1).locator(".hidden-chip")).to_have_text("Hidden: place")
    expect(cards.last.locator(".hidden-chip")).to_have_text("Hidden: title")
    expect(cards.last.locator(".hidden-chip")).to_have_attribute(
        "title", "Hidden from Today by your title filter: the title matches none of your titles")
    expect(page.locator(".card.job.filtered-out")).to_have_count(25)
    expect(page.locator(".card.job")).to_have_count(27)  # the two your filters pass are still above
    snap(page, f"company-hidden-open-{scheme}")
    more = page.locator(".hidden-more")
    expect(more).to_have_text("Show 8 more (8 left)")
    more.click()
    expect(cards).to_have_count(33)
    expect(page.locator(".hidden-count")).to_have_text("Showing 33 of 33, best fit first")
    expect(more).to_have_count(0)  # nothing left to ask for
    toggle.click()
    expect(cards).to_have_count(0)
    expect(toggle).to_have_text("Show them here")
    expect(page.locator(HEAD)).to_have_attribute("aria-expanded", "false")
    assert initech.read_text() == before  # the saved setting is untouched
    shut(page)


def test_the_head_opens_the_list_too_and_it_stays_open_for_the_visit_not_for_good(initech, browser, server):
    page = open_company(browser, server)
    page.locator(HEAD).click()
    expect(page.locator(CARDS)).to_have_count(25)
    page.locator(".hidden-head").get_by_role("button", name="Hide them again").click()
    expect(page.locator(CARDS)).to_have_count(0)
    page.locator(HEAD).click()
    expect(page.locator(CARDS)).to_have_count(25)
    page.locator('[data-tab="today"]').first.click()  # away and back inside the same visit: still open
    page.locator('[data-tab="today"]').first.wait_for()
    page.evaluate("openCompany('Initech')")
    expect(page.locator("main h1")).to_have_text("Initech")
    expect(page.locator(CARDS)).to_have_count(25)
    page.reload()  # a new visit starts closed
    expect(page.locator("main h1")).to_have_text("Initech")
    expect(box(page).locator(".hb-toggle")).to_have_text("Show them here")
    expect(page.locator(CARDS)).to_have_count(0)
    shut(page)


def test_a_title_search_narrows_the_list_and_says_how_many_match(initech, browser, server):
    page = open_company(browser, server)
    box(page).locator(".hb-toggle").click()
    expect(page.locator(CARDS)).to_have_count(25)
    search = page.get_by_label("Search the hidden roles by title")
    search.press_sequentially("teller 07")
    expect(page.locator(CARDS)).to_have_count(1)
    expect(page.locator(CARDS).first.locator(".jc-title")).to_contain_text("Teller 07")
    expect(page.locator(".hidden-count")).to_have_text("1 match “teller 07”: showing 1")
    expect(search).to_be_focused()  # the box keeps the cursor while its answer comes
    search.fill("teller 2")
    expect(page.locator(CARDS)).to_have_count(12)  # every word is looked for anywhere in the title: 02, 12, 20 to 29
    search.fill("no such role")
    expect(page.locator(".hidden-none")).to_have_text("No hidden role has “no such role” in its title.")
    expect(page.locator(CARDS)).to_have_count(0)
    search.fill("")
    expect(page.locator(CARDS)).to_have_count(25)
    shut(page)


def test_a_page_that_is_coming_shows_a_spinner_with_its_seconds_and_an_error_says_so_inline(initech, browser, server):
    page = open_company(browser, server)
    held = Held(page, "/api/company/hidden")
    box(page).locator(".hb-toggle").click()
    held.seen(page)
    expect(page.locator(".hidden-foot .skel-card")).to_have_count(3)  # placeholders where the cards go
    expect(page.locator(".hidden-foot .spin-clock")).to_have_text(re.compile(r"^\d+s$"))
    expect(page.locator(".hidden-foot")).to_contain_text("Loading the hidden roles…")
    held.fail("the store is busy")
    error = page.locator(".hidden-foot .warns")
    expect(error).to_contain_text("Couldn't load them: the store is busy")
    page.errors = [e for e in page.errors if "api/company/hidden" not in e]  # the 500 was asked for
    page.unroute_all()
    error.get_by_role("button", name="Try again").click()
    expect(page.locator(CARDS)).to_have_count(25)
    expect(page.locator(".hidden-foot .warns")).to_have_count(0)
    shut(page)


def test_a_page_drawn_again_while_the_roles_come_still_lists_them(initech, browser, server):
    """The page is drawn again while the hidden roles are on their way (a refresh, a fresh copy of the company): the
    list drawn now asks for them and fills in, not a placeholder counting seconds for good."""
    page = open_company(browser, server)
    held = Held(page, "/api/company/hidden")
    box(page).locator(".hb-toggle").click()
    held.seen(page)
    held.routes.clear()  # the request asked from the page drawn first: dropped with it
    page.evaluate("render()")
    expect(page.locator("main h1")).to_have_text("Initech")
    held.seen(page)  # the list drawn now asked again
    held.release()
    page.unroute_all()
    expect(page.locator(CARDS)).to_have_count(25)
    expect(page.locator(".hidden-foot .spin-clock")).to_have_count(0)
    shut(page)


def test_roles_that_never_come_stop_the_wait_with_an_error_and_try_again(initech, browser, server):
    page = open_company(browser, server)
    page.evaluate("partReadTimeout = 1")
    held = Held(page, "/api/company/hidden")
    box(page).locator(".hb-toggle").click()
    held.seen(page)  # and never answered
    error = page.locator(".hidden-foot .warns")
    expect(error).to_contain_text("Couldn't load them: jobwatch didn't answer in 1 second. It may be busy, or it "
                                  "restarted: try again.")
    expect(page.locator(".hidden-foot .spin-clock")).to_have_count(0)
    page.unroute_all()
    page.evaluate("partReadTimeout = 60")
    error.get_by_role("button", name="Try again").click()
    expect(page.locator(CARDS)).to_have_count(25)
    shut(page)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_skipped_role_and_an_unscored_one_elsewhere_never_say_queue_it(initech, browser, server, scheme):
    """A whole-board read's on-site admin role, skipped from the page, sat in "Closed (1)" under "Queue it, but it's a
    stretch: on-site in ...", with Queue and Apply under it. Skipped is decided: Queue stays as the way back, no
    bottom line, no Apply. A hidden unscored role on-site elsewhere says to skip it."""
    page = open_company(browser, server, scheme)
    page.locator(".closed-head", has_text="Closed (1)").click()
    card = page.locator(".closed-cards .card.job")
    expect(card).to_have_count(1)
    expect(card.locator(".act-queue")).to_have_count(1)
    expect(card.locator(".verdict")).to_have_count(0)
    expect(card.locator(".act-apply")).to_have_count(0)
    box(page).locator(".hb-toggle").click()
    omaha = page.locator(CARDS, has_text="Network Engineer II")
    expect(omaha.locator(".verdict")).to_contain_text("Skip it: on-site in Omaha, NE")
    expect(page.locator(".card.job .verdict", has_text="Queue it")).to_have_count(0)
    snap(page, f"company-skipped-no-advice-{scheme}")
    shut(page)


def test_the_every_role_view_has_no_box(initech, browser, server):
    initech.write_text(initech.read_text() + "display:\n  company: all\n")
    page = open_company(browser, server)
    expect(box(page)).to_have_count(0)
    expect(page.locator(HEAD)).to_have_count(0)
    shut(page)
