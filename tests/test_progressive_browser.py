"""Progressive loading in a real browser (headless Chromium through Playwright): a tab draws its head and placeholders
at once while its data is held back, fills in as each call is let through, shows its last data on a revisit and
refreshes behind it, and a late answer for a tab already left draws nothing. A call is held by keeping its route and
letting it go later. The data is made up. Skipped where Playwright or its browser isn't installed."""

import json
import time

import pytest

from jobwatch import config
from jobwatch.store import Store

from .test_browser import (  # noqa: F401  (the same fake boards and browser)
    assert_no_object_text,
    browser,
    jobs,
    sync_api,
    watchlist,
)

expect = sync_api.expect


class Held:
    """The calls of a page that match `wanted` (and `method`, when given) are kept, not answered, until `release()`."""

    def __init__(self, page, wanted, method=""):
        self.routes = []
        page.route(lambda url: wanted in url,
                   lambda route: route.continue_() if method and route.request.method != method
                   else self.routes.append(route))

    def seen(self, page):
        deadline = time.monotonic() + 10
        while not self.routes and time.monotonic() < deadline:
            page.wait_for_timeout(50)
        assert self.routes, "the page never asked"

    def release(self):
        routes, self.routes = self.routes, []
        for r in routes:
            r.continue_()

    def refuse(self):
        """The connection fails, as when the server isn't up yet (the browser's "Failed to fetch")."""
        routes, self.routes = self.routes, []
        for r in routes:
            r.abort("connectionrefused")

    def fail(self, error):
        routes, self.routes = self.routes, []
        for r in routes:
            r.fulfill(status=500, content_type="application/json", body=json.dumps({"error": error}))


@pytest.fixture
def opened(browser, server, jobs):  # noqa: F811
    """A way to open the page on a tab with some calls held: opened("today", hold=["part=list"])."""
    pages = []

    def open_(tab, hold=(), **kw):
        page = browser.new_page(**kw)
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.held = {h: Held(page, h) for h in hold}
        page.goto(f"http://127.0.0.1:{server}/#{tab}")
        pages.append(page)
        return page

    yield open_
    for p in pages:
        for held in p.held.values():
            held.release()
        assert_no_object_text(p)
        p.close()


def queue_two(watchlist):  # noqa: F811
    store = Store(config.load(watchlist).state)
    try:
        keys = [j.key for j, _ in store.jobs(("new",))][:2]
        store.set_status(keys, "queued")
    finally:
        store.close()
    return keys


def test_today_draws_its_head_filters_and_placeholders_before_any_data(opened):
    page = opened("today", hold=["part=list", "part=extra", "/api/hidden"])
    page.held["part=list"].seen(page)
    expect(page.locator("main .eyebrow")).to_have_text("Today")        # the head, at once
    expect(page.locator("main h1")).to_contain_text("ranked and ready")
    expect(page.locator("main .fbar")).to_be_visible()                  # the filter line, from the page's settings
    assert page.locator("main .skel-card").count() >= 3                 # placeholders where the cards go
    assert page.locator("main .card.job").count() == 0
    assert page.locator("main .hero .skel-stat").count() >= 1           # and where the tiles go


def test_today_fills_in_as_each_call_lands_the_list_before_the_extra(opened):
    page = opened("today", hold=["part=list", "part=extra", "/api/hidden"])
    page.held["part=list"].seen(page)
    page.held["part=list"].release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)   # cards, with the extra still held
    assert page.locator("main .skel-card").count() == 0
    assert page.held["part=extra"].routes and page.held["/api/hidden"].routes
    page.held["part=extra"].release()
    page.held["/api/hidden"].release()
    page.wait_for_timeout(500)
    assert page.locator("main .card.job").count() > 0 and page.errors == []


def test_the_queue_shows_its_steps_at_once_and_its_cards_with_the_list(opened, watchlist):  # noqa: F811
    queue_two(watchlist)
    page = opened("queue", hold=["/api/queue?part=list", "/api/queue?part=extra"])
    page.held["/api/queue?part=list"].seen(page)
    expect(page.locator("main h1")).to_have_text("Apply queue")
    expect(page.locator("main .panel h4", has_text="For each job")).to_be_visible()   # static parts, now
    assert page.locator("main .skel-card").count() >= 1
    page.held["/api/queue?part=list"].release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    assert page.held["/api/queue?part=extra"].routes                      # still on its way
    page.held["/api/queue?part=extra"].release()
    page.wait_for_timeout(300)
    assert page.locator("main .card.job").count() == 2 and page.errors == []


@pytest.mark.parametrize("tab, path, head", [("applied", "/api/applications", "Applications"),
                                             ("interviews", "/api/interviews", "Interviews"),
                                             ("referrals", "/api/referrals", "Referrals"),
                                             ("skills", "/api/skills", "Skills to build"),
                                             ("comps", "/api/comps", "Comps"),
                                             ("activity", "/api/activity?", "Activity")])
def test_every_data_tab_has_its_head_and_placeholders_while_it_waits(opened, tab, path, head):
    page = opened(tab, hold=[path])
    page.held[path].seen(page)
    expect(page.locator("main h1")).to_have_text(head)
    assert page.locator("main .skel").count() >= 1
    page.held[path].release()
    expect(page.locator("main .skel")).to_have_count(0, timeout=10000)
    assert page.errors == []


def test_the_company_page_has_its_box_and_placeholders_while_its_jobs_load(opened):
    page = opened("company/Acme", hold=["/api/company"])
    page.held["/api/company"].seen(page)
    expect(page.locator("main h1")).to_have_text("Company")
    assert page.locator("main .skel").count() >= 1
    page.held["/api/company"].release()
    expect(page.locator("main h1")).to_have_text("Acme", timeout=10000)


def test_a_late_answer_for_a_tab_already_left_draws_nothing(opened):
    page = opened("today", hold=["part=list"])
    page.held["part=list"].seen(page)
    page.locator('nav [data-tab="queue"]').click()
    expect(page.locator("main h1")).to_have_text("Apply queue", timeout=10000)
    page.held["part=list"].release()           # Today's answer comes after the user has gone to the Queue
    page.wait_for_timeout(800)
    expect(page.locator("main h1")).to_have_text("Apply queue")
    assert "ranked and ready" not in page.locator("main").inner_text() and page.errors == []


def test_a_revisit_shows_the_last_data_at_once_and_refreshes_behind_it(opened):
    page = opened("today")
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    page.wait_for_timeout(800)                                           # its calls have all landed and been kept
    page.locator('nav [data-tab="skills"]').click()
    expect(page.locator("main h1")).to_have_text("Skills to build", timeout=10000)
    held = Held(page, "part=list")
    page.locator('nav [data-tab="today"]').click()
    held.seen(page)
    expect(page.locator("main .card.job").first).to_be_visible()         # the last data, with the new call held
    assert page.locator("main .skel-card").count() == 0
    expect(page.locator("#updating")).to_contain_text("Updating")
    held.release()
    expect(page.locator("#updating")).to_be_hidden(timeout=10000)
    assert page.errors == []


def test_a_company_unticked_leaves_today_at_once_while_its_save_is_on_its_way(opened, watchlist):  # noqa: F811
    # (the cards stayed, and the box sat unticked and greyed, while the save waited minutes behind a mailbox read)
    page = opened("today")
    expect(page.locator("main .card.job", has_text="Acme").first).to_be_visible(timeout=10000)
    held = Held(page, "/api/settings", method="POST")
    page.get_by_label("Show Acme's jobs").uncheck()
    held.seen(page)
    expect(page.locator("main .facet.row.off", has_text="Acme")).to_be_visible()
    expect(page.locator("main .card.job", has_text="Acme")).to_have_count(0)
    expect(page.locator("main .facet-saving .spin-clock")).to_be_visible()  # a slow save shows its seconds
    held.fail("disk full")
    expect(page.locator("main .facet-status.error", has_text="disk full")).to_be_visible(timeout=10000)
    expect(page.locator("main .card.job", has_text="Acme").first).to_be_visible(timeout=10000)  # put back
    page.get_by_label("Show Acme's jobs").uncheck()  # the next try
    held.seen(page)
    expect(page.locator("main .facet-status.error")).to_have_count(0)
    held.release()
    expect(page.locator("main .facet-status")).to_have_count(0, timeout=10000)
    expect(page.locator("main .card.job", has_text="Acme")).to_have_count(0)
    cfg = config.load(watchlist)  # a choice of view, never a rule of the search
    assert cfg.today_hidden == ("Acme",) and cfg.filters.exclude_companies == []
    page.reload()
    expect(page.locator("main .view-hidden")).to_contain_text("Acme is hidden from this view", timeout=10000)
    expect(page.locator("main .card.job", has_text="Acme")).to_have_count(0)
    page.locator("main .view-hidden button", has_text="Show all").click()
    expect(page.locator("main .card.job", has_text="Acme").first).to_be_visible(timeout=10000)
    expect(page.locator("main .view-hidden")).to_be_hidden()
    assert page.errors == []


def test_a_part_that_fails_says_so_where_it_goes_with_retry_and_the_rest_stays(opened):
    page = opened("today", hold=["part=extra"])
    page.held["part=extra"].seen(page)
    page.held["part=extra"].fail("the scorer is busy")
    expect(page.locator("main .part-error")).to_contain_text("Couldn't load each job's pay and advice", timeout=10000)
    assert "the scorer is busy" in page.locator("main .part-error").inner_text()
    expect(page.locator("main .card.job").first).to_be_visible()         # the list is still there
    page.unroute_all()
    page.locator("main .part-error button", has_text="Retry").click()
    expect(page.locator("main .part-error")).to_have_count(0, timeout=10000)
    assert page.locator("main .card.job").count() > 0


def test_a_failed_pay_lookup_leaves_placeholders_not_object_text_and_retry_fills_the_list(opened):
    """Sorting by Top pay needs the second call: until it comes the list is placeholders. When it failed, the page
    once printed "[object HTMLCollection]" there."""
    page = opened("today", hold=["part=extra"])
    page.held["part=extra"].seen(page)
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    page.get_by_role("button", name="Top pay", exact=True).first.click()
    expect(page.locator("main .skel-card").first).to_be_visible()
    page.held["part=extra"].fail("the scorer is busy")
    expect(page.locator("main .part-error")).to_contain_text("Couldn't load each job's pay and advice", timeout=10000)
    assert page.locator("main .skel-card").count() >= 1                  # placeholders, never a wiped list or text
    assert "[object" not in page.locator("main").inner_text()
    page.unroute_all()
    page.locator("main .part-error button", has_text="Retry").click()
    expect(page.locator("main .part-error")).to_have_count(0, timeout=10000)
    expect(page.locator("main .card.job").first).to_be_visible()
    assert page.locator("main .skel-card").count() == 0 and page.errors == []


@pytest.mark.parametrize("tab, calls", [("today", ["part=list", "part=extra", "/api/hidden"]),
                                        ("queue", ["/api/queue?part=list", "/api/queue?part=extra"]),
                                        ("company/Acme", ["/api/company"]),
                                        ("applied", ["/api/applications"])])
@pytest.mark.parametrize("state", ["waiting", "loaded", "failed", "refused"])
def test_no_page_shows_object_text_waiting_loaded_or_failed(opened, watchlist, tab, calls, state):  # noqa: F811
    """"[object HTMLCollection]" once filled Today's list while the pay call was on its way (no error at all)."""
    queue_two(watchlist)
    page = opened(tab, hold=calls)
    for call in calls:
        page.held[call].seen(page)
    if tab == "today":   # sorted by Top pay, the list waits for the second call: placeholders where the cards go
        page.held["part=list"].release()
        expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
        page.get_by_role("button", name="Top pay", exact=True).first.click()
        expect(page.locator("main .skel-card").first).to_be_visible()
        calls = calls[1:]
    assert_no_object_text(page)                      # while the calls are on their way
    for call in calls:
        held = page.held[call]
        {"failed": lambda h: h.fail("made-up failure"), "refused": lambda h: h.refuse(),
         "loaded": lambda h: h.release(), "waiting": lambda h: None}[state](held)
    page.wait_for_timeout(700)
    assert_no_object_text(page)


def test_a_server_still_starting_is_tried_again_with_the_seconds_counting_until_it_answers(opened):
    page = opened("today", hold=["part=extra"])
    held = page.held["part=extra"]
    held.seen(page)
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    page.clock.install()
    held.refuse()                                                        # no answer yet: the server isn't up
    expect(page.locator("#updating")).to_contain_text("Can't reach jobwatch yet", timeout=10000)
    expect(page.locator("#updating")).to_contain_text("try 1 of 5")
    expect(page.locator("#updating .spin-clock")).to_be_visible()        # the seconds
    assert page.locator("main .part-error").count() == 0                 # no error while it still tries
    page.clock.run_for(2000)
    held.seen(page)
    held.refuse()
    expect(page.locator("#updating")).to_contain_text("try 2 of 5")
    page.clock.run_for(4000)
    held.seen(page)
    held.release()                                                       # the server is up
    expect(page.locator("#updating")).to_be_hidden(timeout=10000)
    assert page.locator("main .part-error").count() == 0 and page.errors == []


def test_a_server_that_never_answers_shows_the_error_inline_after_five_tries(opened):
    page = opened("today", hold=["part=extra"])
    held = page.held["part=extra"]
    held.seen(page)
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    page.clock.install()
    held.refuse()
    for wait in (2000, 4000, 8000, 8000, 8000):                          # the backoff: 2s, 4s, 8s, then 8s twice
        expect(page.locator("#updating")).to_contain_text("Can't reach jobwatch yet", timeout=10000)
        page.clock.run_for(wait - 1000)
        assert page.locator("main .part-error").count() == 0             # not yet: the next try is a second away
        page.clock.run_for(1000)
        held.seen(page)
        held.refuse()
    error = page.locator("main .part-error")
    expect(error).to_contain_text("Couldn't load each job's pay and advice", timeout=10000)
    assert "Failed to fetch" not in error.inner_text() and "isn't answering" in error.inner_text()
    expect(page.locator("#updating")).to_be_hidden()
    expect(page.locator("main .card.job").first).to_be_visible()         # the list is still there


def test_a_tab_that_cannot_load_is_never_a_blank_pane(opened):
    page = opened("referrals", hold=["/api/referrals"])
    page.held["/api/referrals"].seen(page)
    page.held["/api/referrals"].fail("no connections file")
    expect(page.locator("main .part-error")).to_contain_text("no connections file", timeout=10000)
    expect(page.locator("main h1")).to_have_text("Referrals")            # the head stays
    page.unroute_all()
    page.locator("main .part-error button", has_text="Retry").click()
    expect(page.locator("main .part-error")).to_have_count(0, timeout=10000)


def test_the_page_says_it_is_starting_until_the_api_answers(opened):
    page = opened("today", hold=["/api/settings"])
    page.held["/api/settings"].seen(page)
    expect(page.locator("main h1")).to_have_text("jobwatch")             # the shell in the HTML
    assert page.locator("main .skel").count() >= 1
    expect(page.locator("#startNote")).to_contain_text("Starting")
    page.held["/api/settings"].release()
    expect(page.locator("main .eyebrow")).to_have_text("Today", timeout=10000)


def test_placeholders_hold_still_under_reduced_motion(opened):
    page = opened("today", hold=["part=list"], reduced_motion="reduce")
    page.held["part=list"].seen(page)
    expect(page.locator("main .skel-card").first).to_be_visible()
    assert page.locator("main .skel-card .skel").first.evaluate(
        "el => getComputedStyle(el, '::after').display") == "none"
    page2 = opened("today", hold=["part=list"], reduced_motion="no-preference")
    page2.held["part=list"].seen(page2)
    assert page2.locator("main .skel-card .skel").first.evaluate(
        "el => getComputedStyle(el, '::after').animationName") == "skel-sweep"
