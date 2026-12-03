"""Pip, the page's mascot, where it is seen every day, in a real browser (headless Chromium through Playwright):
peeking over the top edge of the loading panel and reading along (the rotating tip stays the focal point, and Pip goes
with the panel), and at the top right of Today's header with a mood and one short line that say what is true of the
page: still fetching, picks waiting, nothing new, postings still being read, everything handled, or something that
failed. The header is the same size from its first draw, so nothing under it moves as the data arrives. Both read in
the light and the dark theme, and stand still under prefers-reduced-motion. Screenshots go to JOBWATCH_SHOTS when it
is set. The data is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_loading_screen_browser's do)

import json
import re

import pytest

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import RUNNING_ANIMATIONS_JS, snap
from .test_progressive_browser import Held

expect = sync_api.expect
PANEL = "main .wait-screen"
PEEK = f"{PANEL} svg.mascot"
HEAD = "main .pagehead.pip-head"
PIP = f"{HEAD} svg.mascot"
SAY = f"{HEAD} .pip-line"
CARDS = "main .cards > .card.job"
THEMES = [("light", {"color_scheme": "light"}), ("dark", {"color_scheme": "dark"})]


@pytest.fixture
def today(browser, server, jobs):
    """Opens Today: today(hold=False, change=None, clock=False, **context options). `hold` keeps the list back (as
    `page.held`), `change(digest)` edits the list's answer on its way to the page, `clock` is Playwright's fake one."""
    opened = []

    def open_(hold=False, change=None, clock=False, **options):
        ctx = browser.new_context(**options)
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.add_init_script("localStorage.setItem('jobwatch.today.posted', '0')")  # Posted within: Any, both jobs show
        if clock:
            page.clock.install()
        page.held = Held(page, "part=list") if hold else None
        if change:
            def edit(route):
                answer = route.fetch()
                body = answer.json()
                change(body)
                route.fulfill(response=answer, body=json.dumps(body))
            page.route(lambda url: "part=list" in url, edit)
        page.goto(f"http://127.0.0.1:{server}/#today")
        if hold:
            page.held.seen(page)
        else:
            expect(page.locator(f"{HEAD}:not([data-state=loading])")).to_have_count(1)
        opened.append((page, ctx))
        return page

    yield open_
    for page, ctx in opened:
        if page.held:
            page.held.release()
        assert page.errors == []
        assert_no_object_text(page)
        page.close()
        ctx.close()


def box(page, selector):
    return page.locator(selector).first.bounding_box()


def unroll(page):
    """The header's bubble out, as the pointer on Pip has it (test_pip_bubble_browser.py), the pointer left alone."""
    page.eval_on_selector(f"{HEAD} .pip-say", "say => { say.dataset.open = ''; }")
    expect(page.locator(f"{HEAD} .pip-say")).to_be_visible()
    page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0")


def mood(page, selector=PIP):
    return page.locator(selector).get_attribute("data-mood")


def animations(page, selector, prop="animationName"):
    return page.eval_on_selector_all(
        f"{selector} *", "(all, prop) => [...new Set(all.map(n => getComputedStyle(n)[prop]))]", prop)


def fits(page, selector):
    return page.eval_on_selector(selector, "e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight")


def inside_the_width(page, selector):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    b = box(page, selector)
    assert b["x"] >= 0 and b["x"] + b["width"] <= page.viewport_size["width"], b


# -- the loading panel -----------------------------------------------------------------------------------------------

def slow(today, **options):
    page = today(hold=True, clock=True, **options)
    page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0")
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()
    return page


@pytest.mark.parametrize("name, options", THEMES)
def test_pip_peeks_over_the_loading_panel_without_covering_anything_in_it(today, name, options):
    page = slow(today, **options)
    pip = page.locator(PEEK)
    expect(pip).to_have_count(1)
    expect(pip).to_be_visible()
    assert pip.get_attribute("data-mood") == "peeking"
    assert pip.get_attribute("role") == "img" and "Pip" in pip.get_attribute("aria-label")
    snap(page, f"pip-loading-{name}")
    mascot, panel, title = box(page, PEEK), box(page, PANEL), box(page, f"{PANEL} .wait-title")
    header = box(page, "header")
    assert mascot["width"] >= 70                                              # seen at a glance, not an icon
    assert mascot["y"] < panel["y"] < mascot["y"] + mascot["height"]          # over the top edge, holding on
    assert mascot["y"] + mascot["height"] <= title["y"]                       # nothing in the panel is covered
    assert mascot["y"] >= header["y"] + header["height"], (mascot, header)     # and not under the page's header
    assert panel["y"] + panel["height"] <= page.viewport_size["height"]       # the whole panel still in view
    # the rotating tip is still the focal point: its text is wider than Pip, which sits off to the side of the middle
    tip = box(page, f"{PANEL} .wait-text")
    assert mascot["width"] < tip["width"]
    assert mascot["x"] + mascot["width"] / 2 > panel["x"] + panel["width"] / 2
    inside_the_width(page, PEEK)
    page.evaluate("scrollTo(0, 400)")                               # stuck under the header: still clear of it
    mascot, header = box(page, PEEK), box(page, "header")
    assert mascot["y"] >= header["y"] + header["height"], (mascot, header)


def test_pip_reads_along_gently_and_holds_still_when_asked_for_less_motion(today):
    page = slow(today, reduced_motion="no-preference")
    assert page.eval_on_selector(f"{PEEK} .m-read", "e => getComputedStyle(e).animationName") == "mascot-read"
    still = slow(today, reduced_motion="reduce")
    assert animations(still, PEEK) == ["none"]


def test_pip_goes_with_the_panel_the_moment_the_cards_render(today):
    page = slow(today)
    page.held.release()
    expect(page.locator(CARDS).first).to_be_visible(timeout=10000)
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)
    expect(page.locator("main svg.mascot[data-mood=peeking]")).to_have_count(0)


def test_the_headers_pip_waits_faint_and_still_while_the_panels_pip_is_up(today):
    page = slow(today, reduced_motion="no-preference")
    spot = page.locator(f"{HEAD} .pip-spot")
    expect(spot).to_have_css("opacity", "0.4")                                # one Pip at a time to watch
    assert animations(page, PIP, "animationPlayState") == ["paused"]
    assert page.eval_on_selector(f"{PEEK} .m-read", "e => getComputedStyle(e).animationPlayState") == "running"
    page.held.release()
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)
    expect(spot).to_have_css("opacity", "1")


def test_a_dialogs_loading_panel_has_pip_too(today):
    page = today()
    assert page.evaluate("""() => waitScreen(null, { title: "Loading", inline: true }).node
      .querySelector('.wait-screen svg.mascot[data-mood=peeking]') !== null""")


# -- Today's header ---------------------------------------------------------------------------------------------------

def layout(page):
    """The header's height, and where Pip, the headline and the filter bar under the header sit inside the page (not
    the window: the app's own top bar can grow while a tab's ring counts)."""
    head, pip, title, bar = (box(page, s) for s in (HEAD, PIP, f"{HEAD} h1", "main .fbar"))
    return [head["height"], pip["x"], pip["y"] - head["y"], pip["height"], title["x"], title["y"] - head["y"],
            title["height"], bar["y"] - head["y"]]


@pytest.mark.parametrize("name, options", [*THEMES, ("wide", {"viewport": {"width": 1920, "height": 1000}})])
def test_pip_sits_at_the_top_right_and_nothing_moves_as_the_data_arrives(today, name, options):
    page = today(hold=True, **options)
    expect(page.locator(PIP)).to_have_count(1)
    assert mood(page) == "reading"
    expect(page.locator(SAY)).to_have_text("Fetching today's jobs…")
    page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0")
    before = layout(page)
    page.held.release()
    expect(page.locator(CARDS).first).to_be_visible(timeout=10000)
    expect(page.locator(f"{HEAD}[data-state=new]")).to_have_count(1)
    page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0")
    after = layout(page)
    assert all(abs(was - now) <= 3 for was, now in zip(before, after, strict=True)), (before, after)  # (3: Pip's bob)
    unroll(page)
    head, pip, title, say = box(page, HEAD), box(page, PIP), box(page, f"{HEAD} h1"), box(page, SAY)
    assert pip["width"] >= 76                                        # clearly visible, not a tiny icon
    assert head["height"] <= 112, head                               # and the cards are not pushed down far
    bubble, info, bar = box(page, f"{HEAD} .pip-say"), box(page, "#tabInfoBtn"), box(page, "main .fbar")
    assert bubble["x"] + bubble["width"] <= pip["x"]                 # the line is Pip's, to its left
    assert pip["x"] + pip["width"] <= info["x"]                      # Pip at the top right, the "i" past it
    assert info["x"] - (pip["x"] + pip["width"]) <= 24
    assert abs(title["x"] - bar["x"]) <= 1                           # the headline flush with what is under it
    assert title["x"] + title["width"] <= bubble["x"]                # and never under the bubble
    assert abs((info["x"] + info["width"]) - (bar["x"] + bar["width"])) <= 1  # the unit ends where the page does
    play = box(page, f"{HEAD} button.brief-play")
    assert play["y"] >= bubble["y"] + bubble["height"]               # Play brief under the bubble
    assert abs((play["x"] + play["width"]) - (pip["x"] - 12)) <= 3
    pressable = page.eval_on_selector_all(f"{HEAD} button, {HEAD} a", "all => all.map(b => b.className)")
    assert sorted(pressable) == sorted(["pip-mute", "pip-btn", "btn brief-play"])
    expect(page.locator(f"{HEAD} h1")).to_have_text("Your best-fit roles, ranked and ready")
    assert say["height"] > 0 and fits(page, SAY)
    inside_the_width(page, HEAD)
    snap(page, f"pip-today-{name}")


def test_picks_waiting_counts_the_cards_shown_and_the_new_ones(today):
    page = today()
    n = page.locator(CARDS).count()
    assert n >= 2 and mood(page) == "ready"
    expect(page.locator(SAY)).to_have_text(f"{n} new jobs waiting!")
    page.reload()                                                    # the server has shown them once: none is new
    expect(page.locator(f"{HEAD}[data-state=quiet]")).to_have_count(1)
    expect(page.locator(SAY)).to_have_text(f"Nothing new. {n} jobs still waiting.")
    assert mood(page) == "waiting"


def test_todays_picks_are_called_picks(today):
    page = today(change=lambda d: (d.update(picks=1), d["defaults"].update(posted=0)))  # (Any by default: picks lead)
    expect(page.locator(CARDS)).to_have_count(1)
    expect(page.locator(SAY)).to_have_text("1 new pick waiting!")


def test_the_line_follows_the_cards_as_they_are_handled(today):
    page = today()
    n = page.locator(CARDS).count()
    page.locator(f"{CARDS} .btn.act-skip").first.click()
    expect(page.locator(CARDS)).to_have_count(n - 1)
    expect(page.locator(SAY)).to_have_text(re.compile(rf"^{n - 1} new jobs? waiting!$"))
    while page.locator(CARDS).count():
        left = page.locator(CARDS).count()
        page.locator(f"{CARDS} .btn.act-skip").first.click()
        expect(page.locator(CARDS)).to_have_count(left - 1)
    expect(page.locator(f"{HEAD}[data-state=done]")).to_have_count(1)
    expect(page.locator(SAY)).to_have_text("All caught up. Nicely done!")
    assert mood(page) == "celebrating"


def test_filters_that_match_nothing_are_said(today):
    page = today()
    page.locator("main .layout input[type=search]").first.fill("zzzz-no-such-job")
    expect(page.locator(SAY)).to_have_text("Nothing matches these filters.")
    assert mood(page) == "curious"
    page.locator("main .layout input[type=search]").first.fill("")
    expect(page.locator(f"{HEAD}[data-state=new]")).to_have_count(1)


def test_a_list_that_cannot_come_is_said_beside_the_headline(today):
    page = today(hold=True)
    page.held.fail("the list is down")
    expect(page.locator("main .part-error")).to_contain_text("today's jobs")
    expect(page.locator(SAY)).to_have_text("I couldn't load today's jobs.")
    assert mood(page) == "worried"
    assert page.locator(HEAD).get_attribute("data-state") == "error"


@pytest.mark.parametrize("change, state, pose, line", [
    (lambda d: d["scoring"].update(running=True, left=12), "reading", "reading",
     r"^\d+ jobs? waiting\. Still reading 12\.$"),
    (lambda d: d["checked"].update(running=True), "reading", "reading", r"^\d+ jobs? waiting\. Checking for more…$"),
    (lambda d: d["checked"].update(error="the network was down"), "error", "worried",
     r"^The last board check failed\.$"),
    (lambda d: d["scoring"].update(running=False, error="no model answered"), "error", "worried",
     r"^Fit scoring stopped\.$"),
    (lambda d: d.update(pace={"daily": 3, "max": 5, "met": True, "line": "Applied today: 3 of 3"}), "done",
     "celebrating", r"^Today's pace is met\. Nicely done!$"),
    (lambda d: (d.update(jobs=[]), d["checked"].update(at="2026-01-05T12:00:00+00:00")), "quiet", "waiting",
     r"^Nothing to review right now\.$"),
], ids=["scoring", "checking", "check-failed", "scoring-stopped", "pace-met", "nothing"])
def test_the_header_reflects_what_the_page_knows(today, change, state, pose, line):
    page = today(change=change)
    expect(page.locator(f"{HEAD}[data-state={state}]")).to_have_count(1)
    assert mood(page) == pose
    expect(page.locator(SAY)).to_have_text(re.compile(line))
    inside_the_width(page, HEAD)


# In the page: pipSays for each state given, as [mood, state, line].
SAYS_JS = """states => states.map(s => { const r = pipSays({ phase: "ready", total: 5, shown: 5, had: 5, ...s });
  return [r.mood, r.state, r.line]; })"""


def test_the_line_stays_short_and_the_most_pressing_thing_wins(today):
    page = today()
    states = [
        {"phase": "loading"},
        {"phase": "failed"},
        {"pending": "worth"},
        {"pending": "pay"},
        {"extraFailed": True, "fresh": 2},
        {"checkError": "boom", "checking": True},
        {"arrived": 8, "fresh": 2},
        {"scoring": {"running": True, "left": 999}, "shown": 999, "picks": True},
        {"scoring": {"running": True, "left": 3}, "total": 0, "shown": 0},
        {"checking": True, "total": 0, "shown": 0, "had": 0},
        {"total": 0, "shown": 0, "had": 0, "unchecked": True},
        {"total": 0, "shown": 0, "had": 3},
        {"shown": 1, "picks": True, "fresh": 0},
        {"fresh": 0, "paceMet": True},
    ]
    got = page.evaluate(SAYS_JS, states)
    assert [(g[0], g[1]) for g in got] == [
        ("reading", "loading"), ("worried", "error"), ("reading", "reading"), ("reading", "reading"),
        ("worried", "error"), ("worried", "error"), ("ready", "new"), ("reading", "reading"),
        ("reading", "reading"), ("reading", "reading"), ("waiting", "quiet"), ("celebrating", "done"),
        ("waiting", "quiet"), ("celebrating", "done")], got
    lines = [g[2] for g in got]
    assert lines[2] == "Working out what each is worth…" and lines[3] == "Looking up pay…"
    assert lines[4] == "Some pay and advice didn't load."
    assert lines[6] == "8 new jobs just came in!"
    assert lines[7] == "999 picks waiting. Still reading 999."
    assert lines[8] == "Still reading postings: 3 to go."
    assert lines[9] == "Checking the boards for new jobs…"
    assert lines[10] == "No check yet: try Check for new jobs."
    assert lines[12] == "Nothing new. 1 pick still waiting."
    assert all(0 < len(line) <= 40 for line in lines), [(len(x), x) for x in lines]


@pytest.mark.parametrize("width", [700, 1000])
def test_the_longest_line_fits_its_bubble_at_every_width(today, width):
    page = today(viewport={"width": width, "height": 800})
    height = box(page, HEAD)["height"]
    for line in ("999 picks waiting. Still reading 999.", "No check yet: try Check for new jobs."):
        page.eval_on_selector(SAY, "(e, line) => { e.textContent = line; }", line)
        assert fits(page, SAY), line
        assert abs(box(page, HEAD)["height"] - height) <= 1
    unroll(page)
    head, bubble = box(page, HEAD), box(page, f"{HEAD} .pip-say")
    assert bubble["x"] >= head["x"] and bubble["x"] + bubble["width"] <= head["x"] + head["width"] <= width


def test_pip_wears_the_theme_and_stands_still_when_asked_for_less_motion(today):
    fills = [today(color_scheme=s).eval_on_selector(f"{PIP} .m-body", "e => getComputedStyle(e).fill")
             for s in ("light", "dark")]
    assert fills[0] != fills[1]
    moving = today(reduced_motion="no-preference")
    assert moving.eval_on_selector(f"{PIP} .m-bob", "e => getComputedStyle(e).animationName") != "none"
    assert animations(today(reduced_motion="reduce"), PIP) == ["none"]


def test_the_drawing_is_kept_while_the_mood_holds(today):
    page = today()
    n = page.locator(CARDS).count()
    page.eval_on_selector(PIP, "e => { e.dataset.kept = '1'; }")
    page.locator(f"{CARDS} .btn.act-skip").first.click()
    expect(page.locator(SAY)).to_contain_text(f"{n - 1} new job")
    expect(page.locator(PIP)).to_have_attribute("data-kept", "1")     # no restart of its animation on a recount
