"""One loading panel for every tab and every slow dialog, in a real browser (headless Chromium through Playwright): a
tab whose data is slow to come (its call held back) shows the same calm panel Today does (a progress bar, the seconds,
a job-hunt tip) under its head and over its placeholders; a fast load shows none; the panel stays long enough not to
flicker, is replaced by the tab's own error when the call fails and goes when the page is drawn; after quick switches
between tabs only the open tab's panel is there; a dialog that loads (the job's details) shows it too. Read in the
light and dark themes and at 390 px wide. The page's clock is Playwright's fake one (the seconds move when the test
moves them); a call is held by keeping its route. The data is made up. Skipped where Playwright or its browser
isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_progressive_browser's do)

import itertools
import re
from pathlib import Path

import pytest

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import LABELS, TIP_TEXTS, rgb, snap
from .test_progressive_browser import Held

expect = sync_api.expect
PANEL = ".wait-screen"  # (in a tab or in a dialog)

# tab: (the call to hold back, the panel's title, what an error says it couldn't load)
TABS = {
    "interviews": ("/api/interviews", "Loading your interviews", "your interviews"),
    "queue": ("/api/queue?part=list", "Loading your queue", "the queue"),
    "applied": ("/api/applications", "Loading your applications", "your applications"),
    "company": ("/api/company?", "Loading Acme", "this company"),
    "comps": ("/api/comps?", "Loading the comparison", "the comparison"),
    "referrals": ("/api/referrals", "Loading the people you know", "the people you know"),
    "skills": ("/api/skills", "Loading your skills", "your skills"),
    "activity": ("/api/activity?kind=", "Loading the activity", "the activity list"),
    "settings": ("/api/settings", "Loading your settings", None),  # (a Settings read that fails keeps the last copy)
}
FAILING = [t for t, (_, _, what) in TABS.items() if what]

# In the page: when a panel was on show (not hidden) and when it went, on the (fake) clock the page runs on.
WATCH_PANEL = """() => {
  window.__wait = { seen: false, on: 0, off: 0, reset() { Object.assign(this, { seen: false, on: 0, off: 0 }); } };
  const check = () => {
    const up = document.querySelector('.wait-screen:not([hidden])');
    if (up && !__wait.on) { __wait.seen = true; __wait.on = Date.now(); }
    if (!up && __wait.on && !__wait.off) __wait.off = Date.now();
  };
  new MutationObserver(check).observe(document, { subtree: true, childList: true, attributes: true });
}"""


@pytest.fixture
def slow(browser, server, jobs):
    """Opens the page on Today (drawn), with a fake clock: slow(hold="…", **context options) returns the page, with
    `.held` (the held call, if `hold`), `.base` and `.go(tab)`, which opens a tab the way a person does."""
    opened = []

    def open_(hold=None, **options):
        ctx = browser.new_context(**options)
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.clock.install()
        page.add_init_script(f"({WATCH_PANEL})()")
        page.base = f"http://127.0.0.1:{server}/"
        page.goto(page.base + "#today")
        expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
        page.evaluate("__wait.reset()")
        page.held = Held(page, hold) if hold else None

        def go(tab):
            if tab == "company":
                page.evaluate("location.hash = '#company/Acme'")
            else:
                page.locator(f'#tabs button[data-tab="{tab}"]').click()

        page.go = go
        opened.append((page, ctx))
        return page

    yield open_
    for page, ctx in opened:
        if page.held:
            page.held.release()
        assert_no_object_text(page)
        page.close()
        ctx.close()


def drawn(page, tab):
    """The tab is on the page for good: no placeholders left (Settings has none: its page is there)."""
    if tab == "settings":
        expect(page.locator("main .snav")).to_be_visible(timeout=10000)
    else:
        expect(page.locator("main .skel").first).to_have_count(0, timeout=10000)
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)


@pytest.mark.parametrize("tab", TABS)
def test_a_slow_load_shows_the_panel_under_the_head_and_it_goes_when_the_page_is_drawn(slow, tab):
    hold, title, _ = TABS[tab]
    page = slow(hold=hold)
    page.go(tab)
    page.held.seen(page)
    page.clock.run_for(1500)
    expect(page.locator(PANEL)).to_be_visible()
    assert page.locator(PANEL).count() == 1
    expect(page.locator(PANEL)).to_have_attribute("aria-label", title)
    expect(page.locator(f"{PANEL} .wait-title")).to_have_text(title)
    assert page.locator(f"{PANEL} .wait-bar").get_attribute("role") == "progressbar"
    expect(page.locator(f"{PANEL} .wait-count")).to_have_text(re.compile(r"^\d+ / \d+ seconds$"))
    assert page.locator(f"{PANEL} .wait-line .wait-text").inner_text() in page.evaluate(TIP_TEXTS)   # Today's tips
    kind = page.locator(f"{PANEL} .wait-line").get_attribute("data-kind")
    assert page.locator(f"{PANEL} .wait-line .wait-kind").text_content() == LABELS[kind]   # each says what it is
    assert page.locator(f"{PANEL} .wait-line .wait-ico svg").count() == 1
    head = page.locator("main h1").first.bounding_box()
    assert page.locator(PANEL).bounding_box()["y"] > head["y"]                           # under the tab's head
    if tab != "settings":
        assert page.locator("main .skel").count() >= 1                                   # over the placeholders
    page.held.release()
    drawn(page, tab)
    assert page.errors == []


@pytest.mark.parametrize("tab", TABS)
def test_a_fast_load_shows_no_panel(slow, tab):
    page = slow()
    page.go(tab)
    drawn(page, tab)
    assert page.evaluate("__wait.seen") is False


def test_a_load_that_ends_just_after_the_panel_showed_does_not_blink_it(slow):
    page = slow(hold="/api/queue?part=list")
    page.go("queue")
    page.held.seen(page)
    page.clock.run_for(1100)
    expect(page.locator(PANEL)).to_be_visible()
    page.held.release()                                                 # the answer lands a moment after it showed
    drawn(page, "queue")
    up = page.evaluate("__wait.off - __wait.on")
    assert up >= 380, up                                                # on show for the minimum time at least


@pytest.mark.parametrize("tab", FAILING)
def test_an_error_replaces_the_panel_with_the_tabs_own_error(slow, tab):
    hold, _, what = TABS[tab]
    page = slow(hold=hold)
    page.go(tab)
    page.held.seen(page)
    page.clock.run_for(1500)
    expect(page.locator(PANEL)).to_be_visible()
    page.held.fail("the list is down")
    expect(page.locator("main .part-error")).to_contain_text(what)
    expect(page.locator("main .part-error")).to_contain_text("the list is down")
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)
    assert page.locator("main .part-error .btn").count() == 1            # Retry is there


def test_after_quick_switches_between_tabs_only_the_open_tabs_panel_is_there(slow):
    page = slow(hold="/api/queue?part=list")
    comps, applied = Held(page, "/api/comps?"), Held(page, "/api/applications")
    interviews = Held(page, "/api/interviews")
    page.go("queue")
    page.held.seen(page)
    page.clock.run_for(1500)
    expect(page.locator(PANEL)).to_have_attribute("aria-label", "Loading your queue")
    page.go("comps")                                                    # left before it was drawn
    comps.seen(page)
    assert page.locator(PANEL).count() == 1                             # the queue's is gone at once, never two
    expect(page.locator(PANEL)).to_have_attribute("aria-label", "Loading the comparison")
    page.go("applied")                                                  # again, before the second one showed
    applied.seen(page)
    assert page.locator(PANEL).count() == 1
    page.clock.run_for(1500)
    expect(page.locator(PANEL)).to_be_visible()
    expect(page.locator(PANEL)).to_have_attribute("aria-label", "Loading your applications")
    page.go("interviews")
    interviews.seen(page)
    interviews.release()
    drawn(page, "interviews")
    for late in (page.held, comps, applied):                            # the answers of the tabs left come late
        late.release()
    page.wait_for_timeout(600)
    assert page.locator(PANEL).count() == 0
    expect(page.locator("main h1")).to_have_text("Interviews")          # and draw nothing over this one
    assert page.errors == []


def test_going_back_to_a_tab_with_its_last_data_shows_no_panel(slow):
    page = slow()
    page.go("applied")
    drawn(page, "applied")
    page.go("today")
    expect(page.locator("main .card.job").first).to_be_visible()
    page.evaluate("__wait.reset()")
    page.held = Held(page, "/api/applications")                         # the refresh behind the last data is slow
    page.go("applied")
    page.held.seen(page)
    page.clock.run_for(3000)
    assert page.evaluate("__wait.seen") is False                        # the drawn page is not covered
    assert page.locator(PANEL).count() == 0


def test_a_dialog_that_loads_shows_the_same_panel_in_place(slow):
    page = slow(hold="/api/job?")
    page.evaluate("() => { openDetails(todayJobs[0].key); }")           # (not awaited: the call is held)
    page.held.seen(page)
    dialog = page.locator("#dialog")
    expect(dialog.locator(".wait-lead")).to_contain_text("Opening the job")      # the plain line first
    expect(dialog.locator(PANEL)).to_be_hidden()
    page.clock.run_for(1500)
    expect(dialog.locator(PANEL)).to_be_visible()
    expect(dialog.locator(f"{PANEL} .wait-title")).to_have_text("Opening the job")
    expect(dialog.locator(".wait-lead")).to_be_hidden()
    assert dialog.locator(f"{PANEL} .wait-line .wait-text").inner_text() in page.evaluate(TIP_TEXTS)
    kind = dialog.locator(f"{PANEL} .wait-line").get_attribute("data-kind")
    assert dialog.locator(f"{PANEL} .wait-line .wait-kind").text_content() == LABELS[kind]
    assert dialog.locator(f"{PANEL} .wait-count").inner_text().endswith("seconds")
    snap(page, "dialog-details")
    page.held.release()
    expect(dialog.locator("h2").first).to_be_visible(timeout=10000)     # the job's details are drawn
    assert dialog.locator(PANEL).count() == 0


def test_a_dialog_load_that_fails_shows_its_error_not_the_panel(slow):
    page = slow(hold="/api/job?")
    page.evaluate("() => { openDetails(todayJobs[0].key); }")
    page.held.seen(page)
    page.clock.run_for(1500)
    expect(page.locator(f"#dialog {PANEL}")).to_be_visible()
    page.held.fail("the job is gone")
    expect(page.locator("#dialog")).to_contain_text("the job is gone")
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)


def test_a_new_panel_never_opens_on_the_tip_the_last_one_showed(slow):
    page = slow()
    firsts = page.evaluate("""() => {
      const out = [];
      for (let i = 0; i < 40; i++) {
        const w = waitScreen(null, { inline: true });
        out.push(w.node.querySelector('.wait-line .wait-text').textContent);
        w.finish();
      }
      return out;
    }""")
    assert all(a != b for a, b in itertools.pairwise(firsts)), firsts


def test_every_loading_panel_is_made_by_the_one_function():
    """Tabs and dialogs ask waitScreen for their panel; none builds one of its own."""
    source = (Path(__file__).parent.parent / "jobwatch" / "static" / "index.html").read_text()
    assert source.count("function waitScreen(") == 1
    assert source.count('class: "wait-screen"') == 1 and source.count("WAIT_LINES = [") == 1
    assert source.count("loadingNote()") <= 2  # (the small notes of the quick lookups: no slow load builds its own)


@pytest.mark.parametrize("tab", ["queue", "applied", "comps"])
@pytest.mark.parametrize("view, scheme, size", [("light", "light", (1280, 760)), ("dark", "dark", (1280, 760)),
                                                 ("phone", "light", (390, 800))])
def test_the_panel_reads_in_each_theme_and_on_a_phone(slow, tab, view, scheme, size):
    """JOBWATCH_SHOTS=<folder> saves the-<tab>-<view>.png: the tab's panel as a person sees it."""
    hold = TABS[tab][0]
    page = slow(hold=hold, color_scheme=scheme, viewport={"width": size[0], "height": size[1]})
    page.go(tab)
    page.held.seen(page)
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()
    snap(page, f"{tab}-{view}")
    box = page.locator(PANEL).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= size[0], box
    assert box["y"] + box["height"] <= size[1], box                     # all of it in view
    assert page.evaluate("document.documentElement.scrollWidth") <= size[0]
    ground, text = rgb(page, PANEL, "backgroundColor"), rgb(page, f"{PANEL} .wait-count", "color")
    assert (sum(ground) / 3 < 100) == (scheme == "dark")
    assert (sum(text) / 3 > 150) == (scheme == "dark")


def test_reduced_motion_keeps_a_tabs_panel_still(slow):
    page = slow(hold="/api/queue?part=list", reduced_motion="reduce")
    page.go("queue")
    page.held.seen(page)
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()
    for sel in (PANEL, f"{PANEL} .wait-fill", f"{PANEL} .wait-line"):
        assert page.eval_on_selector(sel, "e => getComputedStyle(e).animationName") == "none", sel
