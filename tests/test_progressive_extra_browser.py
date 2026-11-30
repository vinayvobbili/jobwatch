"""A tab whose cards come first and their pay and advice after: the loading panel goes with the cards, not with the
second call, and the second call fills the cards in behind it, in a real browser (headless Chromium through Playwright).

Today, Queue and Activity each make two calls. The panel goes as soon as the cards (the list; Activity's events) are
drawn, each card holding the places of its pay, advice and bottom line (a quiet placeholder of the height of what
comes), and when the second call lands the cards are drawn again in place: nothing rises in a second time, nothing
moves, the values fade in, what was typed in a card stays, and no card is drawn twice. A second call that fails leaves
the cards and says so inline with Retry. The one case that keeps the panel for the second call is an order or filter
that needs it (Today's Top pay and Worth it, a pay chip; Queue's Worth it): until it lands the list is placeholders,
not a wrong order. Read in the light and dark themes and at 390 px wide. The page's clock is Playwright's fake one; a
call is held by keeping its route. The data is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from other test files by name, as test_progressive_browser's do)

import pytest

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_panel_tabs_browser import PANEL, slow  # noqa: F401
from .test_loading_screen_browser import slow_today, snap  # noqa: F401
from .test_progressive_browser import Held, queue_two

expect = sync_api.expect
TODAY_PANEL = "main .wait-screen"
VIEWS = [("light", "light", (1280, 800)), ("dark", "dark", (1280, 800)), ("phone", "light", (390, 800))]


LAYOUT = """() => ({
  header: document.querySelector('header').getBoundingClientRect().height,
  cards: [...document.querySelectorAll('main .card.job')].map(c => {
    const r = c.getBoundingClientRect();
    const part = sel => Math.round(c.querySelector(sel)?.getBoundingClientRect().height ?? 0);
    return { top: Math.round(r.top + scrollY), height: Math.round(r.height), rows: part('.jc-rows'),
      verdict: part(':scope > .verdict, :scope > .late-skel.verdict') };
  }),
})"""  # (where the header ends and each card stands on the page, not on the screen: typing may scroll it)


def queue_page(slow, watchlist, **options):
    """The page on the Queue (two jobs queued), the panel up over the held list. Returns the page, with `.held` (the
    list) and `.extra` (the second call, pay and advice, held too)."""
    queue_two(watchlist)
    page = slow(hold="/api/queue?part=list", **options)
    page.extra = Held(page, "/api/queue?part=extra")
    page.go("queue")
    page.held.seen(page)
    page.clock.run_for(1500)
    expect(page.locator(PANEL)).to_be_visible()
    return page


def test_queue_the_panel_goes_with_the_list_and_the_cards_are_there_while_the_second_call_is_held(slow, watchlist):
    page = queue_page(slow, watchlist)
    assert page.locator("#tabs button.loading").count() == 1             # the tab's own ring is up too
    page.held.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)          # gone with the cards
    expect(page.locator("#tabs button.loading")).to_have_count(0)        # and the tab's ring: nothing to wait for
    page.extra.seen(page)                                                # the second call is still on its way
    assert page.locator("main .card.job .late-skel.why").count() == 2    # each card holds the places of what is to come
    assert page.locator("main .card.job > .late-skel.verdict").count() == 0   # (a job with no score has no bottom line)
    assert page.errors == []


def test_a_scored_card_holds_the_place_of_its_bottom_line_too(slow, watchlist):
    page = queue_page(slow, watchlist)
    page.held.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    kinds = page.evaluate("""() => {
      const job = { ...queueJobs[0], extraPending: true };
      const held = jobCard({ ...job, fit: { score: 82, must_haves_met: 1, must_haves_total: 1 } }, []);
      const none = jobCard(job, []);
      return [held, none].map(c => c.querySelectorAll(':scope > .late-skel.verdict').length);
    }""")
    assert kinds == [1, 0]
    assert page.errors == []


def test_a_scored_card_shows_what_its_score_rests_on_while_its_advice_is_coming(slow, watchlist):
    """The scorer's summary comes with the job in the first call: the Why row has a real line at once, and the place is
    held (a placeholder) only where there is none, a job with no score or a score with no summary."""
    page = queue_page(slow, watchlist)
    page.held.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    rows = page.evaluate("""() => {
      const job = { ...queueJobs[0], extraPending: true };
      const fit = { score: 82, must_haves_met: 1, must_haves_total: 1 };
      return [{ ...job, fit: { ...fit, summary: "Covers the services work." } }, { ...job, fit }, job].map(j => {
        const row = jobCard(j, []).querySelector(".krow[data-row='why'] .kv");
        return [row.querySelector(".advice.fitwhy")?.innerText ?? null, row.querySelectorAll(".late-skel.why").length];
      });
    }""")
    assert rows == [["Covers the services work.", 0], [None, 1], [None, 1]]
    assert page.errors == []


def test_queue_the_second_call_fills_the_cards_in_place_with_no_jump_no_rise_in_and_no_duplicates(slow, watchlist):
    page = queue_page(slow, watchlist)
    page.held.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    page.extra.seen(page)
    page.wait_for_timeout(700)                                           # the cards' rise-in is over
    first = page.locator("main .card.job").first
    before = page.evaluate(LAYOUT)
    note = first.locator(".jc-note input")
    note.fill("asked Dana for a referral")                               # typed while the pay is still coming
    note.focus()
    page.extra.release()
    expect(page.locator("main .card.job .late-skel")).to_have_count(0, timeout=10000)
    page.wait_for_timeout(300)
    ids = page.eval_on_selector_all("main .card.job", "els => els.map(e => e.id)")
    assert len(ids) == 2 and len(set(ids)) == 2                          # no card twice
    after = page.evaluate(LAYOUT)
    assert after["header"] == before["header"]                           # the header kept its height
    assert after["cards"][0]["top"] == before["cards"][0]["top"]         # the first card didn't move
    for a, b in zip(before["cards"], after["cards"], strict=True):
        assert abs(a["rows"] - b["rows"]) <= 16, (before, after)         # the rows grew by less than a line
        assert a["verdict"] == 0, before                                 # (these jobs have no score: no place held)
    for c in page.locator("main .card.job").all():                       # drawn again with no rise-in
        assert c.evaluate("e => getComputedStyle(e).animationName") == "none"
    assert note.input_value() == "asked Dana for a referral"             # what was typed stays
    assert page.evaluate("document.activeElement === document.querySelector('main .card.job .jc-note input')")
    assert page.locator("main .card.job .krow[data-row='pay'] .kv").first.inner_text().strip() != ""
    assert page.errors == []


def test_queue_a_second_call_that_fails_leaves_the_cards_and_says_so_with_retry(slow, watchlist):
    page = queue_page(slow, watchlist)
    page.held.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    page.extra.seen(page)
    page.extra.fail("the pay lookup is down")
    expect(page.locator("main .part-error")).to_contain_text("each job's pay and advice", timeout=10000)
    expect(page.locator("main .part-error")).to_contain_text("the pay lookup is down")
    assert page.locator("main .card.job").count() == 2                   # the list stays
    assert page.locator("main .late-skel").count() == 0                  # no placeholder waits for what can't come
    assert page.locator(PANEL).count() == 0
    page.unroute_all()
    page.locator("main .part-error button", has_text="Retry").click()
    expect(page.locator("main .part-error")).to_have_count(0, timeout=10000)
    assert page.locator("main .card.job").count() == 2 and page.locator("main .late-skel").count() == 0


def test_queue_the_order_apply_next_is_in_the_list_so_it_is_there_before_the_second_call(slow, watchlist):
    page = queue_page(slow, watchlist)
    page.held.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    page.extra.seen(page)
    assert page.locator("main .card.job .an-rank").count() >= 1          # the numbers on the cards...
    expect(page.locator("main .an-note")).to_be_visible()                # ...and the note under the title


def test_queue_worth_it_order_waits_for_the_second_call_and_so_does_the_panel(slow, watchlist):
    queue_two(watchlist)
    page = slow(hold="/api/queue?part=list")
    page.evaluate("queueView.sort = 'worth'")
    page.extra = Held(page, "/api/queue?part=extra")
    page.go("queue")
    page.held.seen(page)
    page.clock.run_for(1500)
    page.held.release()
    page.extra.seen(page)
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()                          # the order is the second call's: still waiting
    assert page.locator("main .card.job").count() == 0 and page.locator("main .skel-card").count() >= 1
    page.extra.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)


def test_queue_worth_it_order_with_a_second_call_that_fails_shows_the_cards_in_the_lists_order(slow, watchlist):
    queue_two(watchlist)
    page = slow(hold="/api/queue?part=list")
    page.evaluate("queueView.sort = 'worth'")
    page.extra = Held(page, "/api/queue?part=extra")
    page.go("queue")
    page.held.seen(page)
    page.clock.run_for(1500)
    page.held.release()
    page.extra.seen(page)
    page.extra.fail("the worth lookup is down")
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)   # never a blanked list
    expect(page.locator("main .part-error")).to_contain_text("the worth lookup is down")
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)


@pytest.mark.parametrize("view, scheme, size", VIEWS)
def test_queue_cards_with_their_places_held_read_in_each_theme_and_on_a_phone(slow, watchlist, view, scheme, size):
    """JOBWATCH_SHOTS=<folder> saves queue-cards-<view>-waiting.png (second call held) and -filled.png."""
    page = queue_page(slow, watchlist, color_scheme=scheme, viewport={"width": size[0], "height": size[1]})
    page.held.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    page.extra.seen(page)
    page.locator("main .card.job").first.scroll_into_view_if_needed()
    snap(page, f"queue-cards-{view}-waiting")
    assert page.evaluate("document.documentElement.scrollWidth") <= size[0]
    page.extra.release()
    expect(page.locator("main .card.job .late-skel")).to_have_count(0, timeout=10000)
    snap(page, f"queue-cards-{view}-filled")
    assert page.evaluate("document.documentElement.scrollWidth") <= size[0]


def test_today_the_panel_goes_with_the_list_and_the_second_call_fills_the_cards_in_place(slow_today):
    page = slow_today(hold_extra=True)
    page.clock.run_for(3000)
    expect(page.locator(TODAY_PANEL)).to_be_visible()
    page.held.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    expect(page.locator(TODAY_PANEL)).to_have_count(0, timeout=10000)   # gone with the cards, the second call held
    page.held_extra.seen(page)
    assert page.locator("main .card.job .late-skel").count() >= 1
    page.wait_for_timeout(700)
    before = page.locator("main .card.job").count()
    laid = page.evaluate(LAYOUT)
    page.held_extra.release()
    expect(page.locator("main .card.job .late-skel")).to_have_count(0, timeout=10000)
    page.wait_for_timeout(300)
    ids = page.eval_on_selector_all("main .card.job", "els => els.map(e => e.id)")
    assert len(ids) == before and len(set(ids)) == before               # no card twice
    after = page.evaluate(LAYOUT)
    assert after["header"] == laid["header"]
    assert after["cards"][0]["top"] == laid["cards"][0]["top"]          # the first card didn't move
    assert page.locator("main .card.job").first.evaluate("e => getComputedStyle(e).animationName") == "none"
    assert page.locator(TODAY_PANEL).count() == 0 and page.errors == []
    kept = int(page.evaluate("localStorage.getItem('jobwatch.today-first-load')"))
    assert 3 <= kept <= 8                                               # the list's seconds, not the whole load's


def test_today_a_second_call_that_fails_leaves_the_cards_and_says_so(slow_today):
    page = slow_today(hold_extra=True)
    page.clock.run_for(3000)
    page.held.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    expect(page.locator(TODAY_PANEL)).to_have_count(0, timeout=10000)
    page.held_extra.seen(page)
    page.held_extra.fail("pay lookup is down")
    expect(page.locator("main .part-error")).to_contain_text("pay and advice", timeout=10000)
    assert page.locator("main .card.job").count() >= 1
    assert page.locator("main .late-skel").count() == 0


@pytest.mark.parametrize("sort", ["pay", "worth"])
def test_today_an_order_that_needs_the_second_call_keeps_the_panel_for_it(slow_today, sort):
    page = slow_today(hold_extra=True)
    page.evaluate(f"todayView.sort = '{sort}'")
    page.clock.run_for(3000)
    page.held.release()
    page.held_extra.seen(page)
    page.clock.run_for(2000)
    expect(page.locator(TODAY_PANEL)).to_be_visible()                   # the list alone can't be shown in that order
    assert page.locator("main .card.job").count() == 0
    page.held_extra.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    expect(page.locator(TODAY_PANEL)).to_have_count(0, timeout=10000)


@pytest.mark.parametrize("view, scheme, size", VIEWS)
def test_today_cards_with_their_places_held_read_in_each_theme_and_on_a_phone(slow_today, view, scheme, size):
    page = slow_today(hold_extra=True, color_scheme=scheme, viewport={"width": size[0], "height": size[1]})
    page.clock.run_for(3000)
    page.held.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    expect(page.locator(TODAY_PANEL)).to_have_count(0, timeout=10000)
    page.held_extra.seen(page)
    page.locator("main .card.job").first.scroll_into_view_if_needed()
    snap(page, f"today-cards-{view}-waiting")
    assert page.evaluate("document.documentElement.scrollWidth") <= size[0]
    page.held_extra.release()
    expect(page.locator("main .card.job .late-skel")).to_have_count(0, timeout=10000)
    snap(page, f"today-cards-{view}-filled")


@pytest.fixture
def with_logs(watchlist, tmp_path):
    """The watchlist names another program's log, so Activity has a chip for it once its call lands."""
    log = tmp_path / "globex.log"
    log.write_text("2026-01-05 09:00:00 Globex watcher started\n")
    watchlist.write_text(watchlist.read_text() + f"ui:\n  activity_logs: [{{name: Globex watcher, path: {log}}}]\n")


def test_activity_the_panel_goes_with_the_events_and_the_logs_add_their_chip_when_they_land(slow, with_logs):
    page = slow(hold="/api/activity?kind=")
    logs = Held(page, "/api/activity-logs")
    page.go("activity")
    page.held.seen(page)
    page.clock.run_for(1500)
    expect(page.locator(PANEL)).to_be_visible()
    page.held.release()
    expect(page.locator("main .acts-day").first).to_be_visible(timeout=10000)   # the events are drawn
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)                 # and the panel with them
    logs.seen(page)
    assert page.locator("main .seg button, main .segmented button", has_text="Globex watcher").count() == 0
    logs.release()
    expect(page.locator("main button", has_text="Globex watcher")).to_be_visible(timeout=10000)
    assert page.locator("main .acts-day").count() >= 1 and page.errors == []


def test_activity_logs_that_fail_leave_the_events_and_say_so_with_retry(slow, with_logs):
    page = slow(hold="/api/activity-logs")
    page.go("activity")
    page.held.seen(page)
    page.held.fail("the log is unreadable")
    expect(page.locator("main .part-error")).to_contain_text("the other programs' logs", timeout=10000)
    expect(page.locator("main .part-error")).to_contain_text("the log is unreadable")
    assert page.locator("main .acts-day").count() >= 1                          # the events stay
    assert page.locator("main .part-error .btn").count() == 1                   # Retry is there


def test_activity_events_that_fail_are_still_the_pages_error(slow, with_logs):
    page = slow(hold="/api/activity?kind=")
    page.go("activity")
    page.held.seen(page)
    page.held.fail("the events are down")
    expect(page.locator("main .part-error")).to_contain_text("the activity list", timeout=10000)
    assert page.locator("main .acts-day").count() == 0


def test_no_page_shows_object_text_while_a_second_call_is_held(slow, watchlist):
    page = queue_page(slow, watchlist)
    page.held.release()
    expect(page.locator("main .card.job")).to_have_count(2, timeout=10000)
    assert_no_object_text(page)
