"""Pressing Score on a Today card redraws that card alone (headless Chromium through Playwright, the score stubbed:
no paid call is made). The list, its other cards, the scroll position, the filters and what is open stay as they
were, and the page asks the server for nothing again. The jobs are made up. Skipped where Playwright or its browser
isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_staying_card's do)

import pytest
import yaml

from .test_browser import FILTERS, browser, chip, jobs, sync_api  # noqa: F401
from .test_staying_card import store_score

expect = sync_api.expect
FIT = {"must_haves_met": 2, "must_haves_total": 3, "gaps": ["Kubernetes operations"], "summary": "Fair.",
       "scored_by": "claude:claude-sonnet-5-5", "flags": []}
SCORED = "lever:globex:aaaa-1111"
# what the page does while a score button is pressed: every call it makes, and every card it takes off the page
WATCH = """(() => {
  window.__sources = [];
  const Real = window.EventSource;
  window.EventSource = function (url, opts) { const s = new Real(url, opts); window.__sources.push(s); return s; };
  window.__calls = []; window.__removed = [];
  const fetch_ = window.fetch;
  window.fetch = function (url, init) {
    window.__calls.push(String(url).replace(/[?&]t=[^&]*/, ""));
    return fetch_.apply(this, arguments);
  };
  new MutationObserver(ms => {
    for (const m of ms) for (const n of m.removedNodes)
      if (n.id && n.id.startsWith("job-")) window.__removed.push(n.id);
  }).observe(document, { childList: true, subtree: true });
})();"""


@pytest.fixture
def watchlist(tmp_path):
    """Three boards, so Today has three cards, none scored, with a resume to score against and no automatic scoring."""
    cv = tmp_path / "cv.md"
    cv.write_text("# Jane Doe")
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": ["greenhouse:acme", "lever:globex", {"source": "ashby", "board": "initech", "name": "Initech"}],
        "filters": FILTERS, "keywords": {"Python": 2, "LLM": 3}, "state": "state.db", "cache": "cache",
        "resume": str(cv), "scoring": {"auto": False}}))
    return path


@pytest.fixture
def today(browser, server, jobs, watchlist):
    page = browser.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.add_init_script(WATCH)
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    chip(page, "Posted within", "14d").click()
    expect(page.locator(".card.job")).to_have_count(3)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    page.route("**/api/score", lambda route: route.fulfill(json={**FIT, "score": 82}))
    yield page
    page.close()


def card(page, key):
    return page.locator(f'[id="job-{key}"]')


def seen(page):
    """The calls the page has made, and the cards it has removed from the page, since it was set up."""
    return page.evaluate("() => [window.__calls, window.__removed]")


def settle(page):
    page.wait_for_timeout(1500)  # more than any redraw's own delay


def place(page, key):
    """Where the card stands in the page (its top, from the top of the document) and whether any of it is on screen.
    A card whose header grows (a Score button with its note) moves on screen by that much, or the browser's scroll
    anchoring scrolls to keep the rows being read still; which one it does depends on when the frame comes. Neither
    changes where the card is in the page, which is what "nothing else moved" means."""
    return page.evaluate("""key => {
        const r = document.getElementById("job-" + key).getBoundingClientRect();
        return [Math.round(r.top + window.scrollY), r.bottom > 0 && r.top < window.innerHeight];
    }""", key)


def test_pressing_score_redraws_that_card_alone(today):
    page = today
    ids = page.locator(".card.job").evaluate_all("els => els.map(e => e.id)")
    page.evaluate("() => { window.__calls.length = 0; window.__removed.length = 0; }")
    card(page, SCORED).locator(".score-corner").click()
    expect(card(page, SCORED).locator("[data-fit] .ring span").first).to_have_text("82")
    settle(page)
    calls, removed = seen(page)
    assert removed == ["job-" + SCORED]  # its own card, replaced; no other card was drawn again
    assert [c for c in calls if "/api/score" not in c and "/api/advice" not in c and "/api/fit-standing" not in c] == []
    assert page.locator(".card.job").evaluate_all("els => els.map(e => e.id)") == ids
    assert page.errors == []


def test_coming_back_from_a_posting_opened_in_front_redraws_that_card_alone(today, watchlist):
    """An extension without background reads opens the posting in front; back here, what the read did to the card is
    asked for (/api/job) and only that card is drawn again, not the list."""
    page = today
    ids = page.locator(".card.job").evaluate_all("els => els.map(e => e.id)")
    key = ids[0].removeprefix("job-")
    store_score(watchlist, key, 77)
    page.evaluate("() => { window.__calls.length = 0; window.__removed.length = 0; }")
    page.evaluate("key => readCardAfterFocus({ key })", key)
    expect(card(page, key).locator("[data-fit] .ring span").first).to_have_text("77")
    settle(page)
    calls, removed = seen(page)
    assert removed == [ids[0]], removed
    allowed = ("/api/advice", "/api/job?", "/api/fit-standing")
    assert [c for c in calls if not any(ok in c for ok in allowed)] == [], calls
    assert page.errors == []


def test_a_score_event_after_read_posting_redraws_that_card_alone_and_keeps_the_place(today, watchlist):
    """Read posting (the page's own, or the extension's) ends with the server's "score" event for a card that had no
    score: that card is drawn again where it stands. The list is not asked for again, no other card is replaced, and
    what the person was looking at stays where it was on the screen."""
    page = today
    page.set_viewport_size({"width": 1100, "height": 420})
    ids = page.locator(".card.job").evaluate_all("els => els.map(e => e.id)")
    key = ids[1].removeprefix("job-")
    store_score(watchlist, key, 82)  # kept by the server, as the scorer keeps it before it says so
    looked_at = card(page, key)
    looked_at.scroll_into_view_if_needed()
    page.evaluate("() => window.scrollBy(0, 40)")
    page.wait_for_timeout(300)
    before = place(page, key)
    page.evaluate("() => { window.__calls.length = 0; window.__removed.length = 0; }")
    page.evaluate("""([key, fit]) => window.__sources[0].dispatchEvent(
        new MessageEvent("score", { data: JSON.stringify({ key, keys: [key], fit }) }))""",
                  [key, {**FIT, "score": 82}])
    expect(looked_at.locator("[data-fit] .ring span").first).to_have_text("82")
    settle(page)
    calls, removed = seen(page)
    assert removed == [ids[1]], removed  # its own card, replaced; no other card was drawn again
    assert [c for c in calls if "/api/advice" not in c and "/api/fit-standing" not in c] == [], calls  # no list again
    assert page.locator(".card.job").evaluate_all("els => els.map(e => e.id)") == ids
    assert place(page, key) == before  # the card being looked at stands where it did, and is still in view
    assert page.errors == []


# what the server says when a read or a score ends with no score: the event, and the words the card then shows
ENDINGS = {
    "score-failed": ({"error": "the model said no"}, "Scoring failed: the model said no"),
    "read-finished": ({"scored": False, "closed": False, "has_text": False, "code": "no_text",
                       "text": "No posting text to score."},
                      "No posting text to score."),
}
# the same for a posting found closed: the card does not stay to say why, it leaves Today
CLOSED_ENDINGS = {
    "score-skipped": {"code": "closed", "said": "the posting is closed", "text": "Closed: not scored. Press Score."},
    "read-finished": {"scored": False, "closed": True, "has_text": True, "code": "closed",
                      "text": "Closed: not scored. Press Score to score it anyway.",
                      "said": "the posting is closed (Nov 28), so it was not scored"},
}


def say(page, event, data):
    page.evaluate("""([event, data]) => window.__sources[0].dispatchEvent(
        new MessageEvent(event, { data: JSON.stringify(data) }))""", [event, data])


@pytest.mark.parametrize("event", list(CLOSED_ENDINGS))
def test_an_event_that_finds_the_posting_closed_takes_that_card_alone_off_today(today, event):
    page = today
    ids = page.locator(".card.job").evaluate_all("els => els.map(e => e.id)")
    key = ids[1].removeprefix("job-")
    page.evaluate("() => { window.__calls.length = 0; window.__removed.length = 0; }")
    say(page, event, {"key": key, **CLOSED_ENDINGS[event]})
    expect(card(page, key)).to_have_count(0)
    expect(page.locator("#toast")).to_contain_text("left Today")
    settle(page)
    calls, removed = seen(page)
    assert removed == [ids[1]], removed
    allowed = ("/api/job?", "/api/fit-standing")
    assert [c for c in calls if not any(ok in c for ok in allowed)] == [], calls
    assert page.locator(".card.job").evaluate_all("els => els.map(e => e.id)") == [ids[0], ids[2]]
    assert page.errors == []


@pytest.mark.parametrize("event", list(ENDINGS))
def test_a_read_or_score_that_ends_with_no_score_redraws_that_card_alone_with_its_reason(today, event):
    """"score-failed" and "read-finished" (a posting read with no score coming): the card says why, in place. No other
    card is replaced, the list is not asked for again, and the card being looked at stays put."""
    page = today
    page.set_viewport_size({"width": 1100, "height": 420})
    ids = page.locator(".card.job").evaluate_all("els => els.map(e => e.id)")
    key = ids[1].removeprefix("job-")
    looked_at = card(page, key)
    looked_at.scroll_into_view_if_needed()
    page.evaluate("() => window.scrollBy(0, 40)")
    page.wait_for_timeout(300)
    before = place(page, key)
    page.evaluate("() => { window.__calls.length = 0; window.__removed.length = 0; }")
    body, words = ENDINGS[event]
    say(page, event, {"key": key, **body})
    expect(card(page, key).get_by_text(words)).to_be_visible()
    settle(page)
    calls, removed = seen(page)
    assert removed == [ids[1]], removed
    allowed = ("/api/advice", "/api/job?", "/api/fit-standing")
    assert [c for c in calls if not any(ok in c for ok in allowed)] == [], calls
    assert page.locator(".card.job").evaluate_all("els => els.map(e => e.id)") == ids
    assert place(page, key) == before  # the card being looked at stands where it did, and is still in view
    assert page.errors == []
