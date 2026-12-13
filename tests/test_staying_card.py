"""A card on Today whose new score falls under the fit filter stays until the next refresh (headless Chromium through
Playwright, the score arriving the way the server sends it: a "score" event on /events). It shows a chip where the fit
pill goes, keeps its place, and leaves with a refresh: a filter, sort, tab switch, reload or Check for new jobs. Skip is
no score: it still takes a card away at once, with its Undo. The jobs are made up. Skipped where Playwright or its
browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_progressive_browser's do)

import os
import re

import pytest

from jobwatch import config
from jobwatch.score import resume_id
from jobwatch.store import Store

from .test_browser import FILTERS, browser, chip, jobs, reload, sync_api, watchlist  # noqa: F401

expect = sync_api.expect
SCORED = "lever:globex:aaaa-1111"  # Globex's job, the first card: the one a score pushes under the filter
OTHER = "greenhouse:acme:101"  # Acme's, the card below it, which a later score keeps over the filter
FIT = {"must_haves_met": 1, "must_haves_total": 3, "gaps": ["Kubernetes operations"], "summary": "Weak.",
       "scored_by": "claude:claude-sonnet-5-5"}
# the page keeps its EventSource, so the test can send it what the server would: the real "score" event
HOLD_EVENTS = """(() => {
  window.__sources = [];
  const Real = window.EventSource;
  window.EventSource = function (url, opts) { const s = new Real(url, opts); window.__sources.push(s); return s; };
})();"""


def send_score(page, key, score):
    """What the server publishes when a job is scored (web.py): the page takes it as it would from /events."""
    page.evaluate("""([key, fit]) => window.__sources[0].dispatchEvent(
        new MessageEvent("score", { data: JSON.stringify({ key, keys: [key], fit }) }))""",
                  [key, {**FIT, "score": score}])


def store_score(watchlist, key, score):
    """The same score kept by the server, as it is once the scorer has made it: the next list leaves the job out."""
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        store.save_score(key, resume_id(cfg.resume), {**FIT, "score": score, "flags": []})
    finally:
        store.close()


@pytest.fixture
def today(browser, server, jobs, watchlist):
    """Today with a saved fit minimum of 75 and both jobs on it, none scored: the page that is open while the
    background scorer works."""
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    config.save(watchlist, {"resume": str(cv), "scoring": {"auto": False}, "filters": {**FILTERS, "min_fit": 75}})
    page = browser.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.add_init_script(HOLD_EVENTS)
    page.goto(f"http://127.0.0.1:{server}/#today")
    page.wait_for_load_state("networkidle")
    chip(page, "Posted within", "14d").click()
    expect(page.locator(".card.job")).to_have_count(2)
    yield page
    page.close()


def card(page, key):
    return page.locator(f'[id="job-{key}"]')


def keep_a_card(page, watchlist):
    """Scores both jobs the way the scorer does: Acme's 60 falls under the 75 minimum, Globex's 90 doesn't. Returns the
    card's box before the scores came in."""
    store_score(watchlist, SCORED, 60)
    store_score(watchlist, OTHER, 90)
    before = card(page, SCORED).bounding_box()
    send_score(page, SCORED, 60)
    return before


def test_a_card_scored_under_the_fit_filter_stays_with_a_chip_and_its_place(today, watchlist):
    page = today
    below = card(page, SCORED)
    ids = page.locator(".card.job").evaluate_all("els => els.map(e => e.id)")
    def boxes():  # where each card stands, once the cards have risen into place and stopped changing size
        page.evaluate("window.__layout = null")
        page.wait_for_function("""() => {
            const cards = [...document.querySelectorAll(".card.job")];
            if (cards.some(c => c.getAnimations().some(a => a.playState !== "finished"))) return false;
            const box = c => c.getBoundingClientRect();
            const now = JSON.stringify(cards.map(c => [box(c).x, box(c).y, box(c).height]));
            if (window.__layout !== now) { window.__layout = now; window.__since = performance.now(); return false; }
            return performance.now() - window.__since > 500; }""", polling=50)
        return {i: page.locator(f'[id="{i}"]').bounding_box() for i in ids}

    first = boxes()
    # a score is followed by the card's advice, fetched: it can add a line, and on a busy machine it comes late
    with page.expect_response("**/api/advice"):
        keep_a_card(page, watchlist)
    expect(below).to_have_attribute("data-stay", "1")
    expect(below.locator(".fitchip.stay")).to_have_text("Below your fit filter (75): leaves Today on refresh")
    expect(below.locator(".fitchip.stay")).to_have_attribute(
        "title", re.compile("scored 60, under your fit filter of 75"))
    expect(below.locator(".ring span").first).to_have_text("60")  # the normal score ring ...
    expect(below.locator(".gaps")).to_contain_text("Kubernetes operations")  # ... and the gaps to read
    scored = boxes()  # measured once the card has all of that: on a busy machine the gaps arrive after the chip
    mine = "job-" + SCORED
    assert (scored[mine]["x"], scored[mine]["y"]) == (first[mine]["x"], first[mine]["y"])  # it stays where it was
    # the other card is scored too (90, over the filter): the page is drawn again as it always was for a card with
    # no score, and the server's list no longer has the job that stays
    with page.expect_response("**/api/advice"):
        send_score(page, OTHER, 90)
    expect(card(page, OTHER).locator("[data-fit] .ring span").first).to_have_text("90")
    page.wait_for_timeout(1000)  # more than the redraw's own delay and its fetch
    expect(below).to_have_count(1)
    expect(below).to_have_attribute("data-stay", "1")
    assert page.locator(".card.job").evaluate_all("els => els.map(e => e.id)") == ids  # same cards, same order
    after = boxes()
    for i in ids:  # the page was drawn again and nothing moved: the card being read stays put, so does its neighbour
        assert (after[i]["x"], after[i]["y"]) == (scored[i]["x"], scored[i]["y"]), i
    assert after[mine] == scored[mine]  # not even its size changed
    assert page.errors == []


@pytest.mark.parametrize("refresh", ["filter", "sort", "search", "tab", "reload", "check"])
def test_the_card_leaves_at_the_next_refresh(today, watchlist, refresh):
    page = today
    keep_a_card(page, watchlist)
    expect(card(page, SCORED)).to_have_attribute("data-stay", "1")
    if refresh == "filter":
        chip(page, "Where", "Remote").click()
        chip(page, "Where", "Any").click()
    elif refresh == "sort":
        page.get_by_role("button", name="Newest", exact=True).click()
    elif refresh == "search":
        page.get_by_placeholder("Search titles and companies").fill("a")
    elif refresh == "tab":
        page.locator('#tabs button[data-tab="queue"]').click()
        expect(page.locator("main h1")).to_have_text("Apply queue")
        page.locator('#tabs button[data-tab="today"]').click()
    elif refresh == "reload":
        reload(page)
    else:
        page.locator("#fetchBtn").click()
    expect(card(page, SCORED)).to_have_count(0)
    assert page.errors == []


def test_a_score_from_the_score_button_keeps_its_card_with_the_chip_too(today, watchlist):
    page = today
    page.route("**/api/score", lambda route: route.fulfill(json={**FIT, "score": 61}))
    below = card(page, SCORED)
    below.locator(".score-corner").click()
    expect(below).to_have_attribute("data-stay", "1")
    expect(below.locator(".fitchip.stay")).to_have_text("Below your fit filter (75): leaves Today on refresh")
    expect(below.locator(".ring span").first).to_have_text("61")
    assert page.errors == []


def test_a_card_over_the_filter_gets_no_chip(today, watchlist):
    page = today
    store_score(watchlist, SCORED, 90)
    send_score(page, SCORED, 90)
    expect(card(page, SCORED).locator("[data-fit] .ring span").first).to_have_text("90")
    expect(page.locator(".fitchip.stay")).to_have_count(0)
    expect(card(page, SCORED)).not_to_have_attribute("data-stay", "1")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_chip_reads_in_both_themes_and_the_card_never_animates(today, watchlist, scheme):
    """No animation on the card kept (reduced motion or not), the chip in the page's width, and a look at it:
    JOBWATCH_SHOTS=/some/folder pytest -k chip_reads writes a picture of the card in each theme."""
    page = today
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size({"width": 1280, "height": 900})
    keep_a_card(page, watchlist)
    below = card(page, SCORED)
    chip_ = below.locator(".fitchip.stay")
    expect(chip_).to_be_visible()
    expect(below).to_have_css("animation-name", "none")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert chip_.bounding_box()["x"] + chip_.bounding_box()["width"] <= 1280  # inside the screen
    if shots := os.environ.get("JOBWATCH_SHOTS"):
        os.makedirs(shots, exist_ok=True)
        page.mouse.move(0, 0)
        page.wait_for_timeout(1500)  # the ring's own draw-in settles
        below.screenshot(path=os.path.join(shots, f"staying-card-{scheme}.png"))
    assert page.errors == []


def test_skip_still_takes_a_card_away_at_once_with_its_undo(today, watchlist):
    page = today
    keep_a_card(page, watchlist)
    expect(card(page, SCORED)).to_have_attribute("data-stay", "1")
    card(page, SCORED).get_by_role("button", name="Skip").click()
    expect(card(page, SCORED)).to_have_count(0, timeout=3000)  # no waiting for a refresh
    expect(page.locator("#toast")).to_contain_text("Skipped")
    expect(page.locator("#toast").get_by_role("button", name="Undo")).to_be_visible()
    send_score(page, OTHER, 90)  # a later score's redraw doesn't bring it back
    expect(card(page, OTHER).locator("[data-fit] .ring span").first).to_have_text("90")
    page.wait_for_timeout(800)
    expect(card(page, SCORED)).to_have_count(0)
    card(page, OTHER).get_by_role("button", name="Skip").click()  # and a card that never stayed goes the same way
    expect(card(page, OTHER)).to_have_count(0, timeout=3000)
    assert page.errors == []
