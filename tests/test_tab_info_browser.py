"""The "i" of every tab and its "About this tab" dialog in a real browser (headless Chromium through Playwright):
every tab has the button in view, it opens a large dialog with that tab's title, Esc or a click
outside closes it and focus goes back to the button, Tab stays inside, it sits on the dialog stack (Esc closes only
the top one), a video is asked for only after Watch is pressed (nothing goes to GitHub or YouTube before), a tab with
no tutorial shows no video block, a video with a YouTube id plays in a youtube-nocookie.com frame only after the
click, and it works in the dark theme and with reduced motion. Every address outside the test server is answered by
the test, so nothing leaves the machine. The data is made up. Skipped where Playwright or its browser isn't
installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_loading_screen_browser's do)

import json
import re

import pytest

from jobwatch import videos

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401

expect = sync_api.expect
TITLES = {
    "today": "Today", "interviews": "Interviews", "queue": "Queue", "applied": "Applications",
    "company": "Company", "comps": "Comps", "referrals": "Referrals", "coaching": "Coaching",
    "activity": "Activity", "settings": "Settings",
}
NO_VIDEO = ["company", "coaching", "activity"]
DOCS = "https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/"
BUTTON = "#tabInfoBtn"
DIALOG = ".tabinfo-dialog"
YOUTUBE = "abcdefghijk"  # made up
EDGES = "e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }"


@pytest.fixture
def opened(browser, server, jobs):
    """opened(tab, **context options) is a page on a tab. `.outside` collects every address the page asks for beyond
    the test server (each is answered with an empty page, so nothing leaves the machine); `.errors` the script
    errors."""
    made = []

    def open_(tab="today", **options):
        ctx = browser.new_context(**options)
        page = ctx.new_page()
        page.errors, page.outside = [], []
        page.on("pageerror", lambda e: page.errors.append(str(e)))

        def away(route):
            page.outside.append(route.request.url)
            route.fulfill(status=200, body="", content_type="text/html")

        page.route(lambda url: not url.startswith(f"http://127.0.0.1:{server}"), away)
        page.goto(f"http://127.0.0.1:{server}/#{tab}")
        expect(page.locator(BUTTON)).to_be_visible()
        page.wait_for_load_state("networkidle")
        made.append((page, ctx))
        return page

    yield open_
    for page, ctx in made:
        assert page.errors == []
        assert_no_object_text(page)
        page.close()
        ctx.close()


def go(page, tab):
    page.locator(f'#tabs button[data-tab="{tab}"]').click()
    page.wait_for_load_state("networkidle")
    expect(page.locator(BUTTON)).to_be_visible()


def info(page, tab=None):
    """Press the "i" (of `tab`, once opened) and wait for the dialog."""
    if tab:
        go(page, tab)
    page.locator(BUTTON).click()
    expect(page.locator(DIALOG)).to_be_visible()


def focused(page):
    return page.evaluate("document.activeElement.id || document.activeElement.tagName")


def edges(page, selector):
    """[left, top, right, bottom] of the first match."""
    return page.eval_on_selector(selector, EDGES)


def rgb(page, selector, prop):
    return [int(n) for n in re.findall(r"\d+", page.eval_on_selector(selector, f"e => getComputedStyle(e).{prop}"))[:3]]


def apart(a, b):
    """True when two boxes do not overlap."""
    return a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3]


def test_every_tab_has_the_button_in_view(opened):
    page = opened()
    for tab in TITLES:
        go(page, tab)
        b = page.locator(BUTTON)
        assert b.get_attribute("aria-label") == "About this tab" and b.get_attribute("title") == "About this tab"
        expect(b).to_be_in_viewport()


def test_the_button_stays_in_view_when_the_header_wraps_to_a_second_row(opened):
    """The CI runner's fonts are wider than the Mac's, so the header wraps there: the button moves down with the page
    body and is still in view, a fixed distance under the header."""
    page = opened()
    page.add_style_tag(content="header { padding-bottom: 50px; }")
    for tab in ("today", "queue"):
        go(page, tab)
        header_bottom = edges(page, "header")[3]
        _, top, _, bottom = edges(page, BUTTON)
        assert header_bottom < top - 10 and bottom <= page.viewport_size["height"], f"{tab}: {header_bottom} {top}"


def test_the_button_clears_the_heading_row_on_every_tab(opened):
    page = opened(viewport={"width": 1100, "height": 800})
    for tab in TITLES:
        go(page, tab)
        b = edges(page, BUTTON)
        assert page.eval_on_selector(BUTTON, "b => b.previousElementSibling?.tagName") == "H1", tab  # by the title
        others = ("main > .pagehead > :not(.pip-text)", "main > .pagehead h1", "main > .pagehead .btn:not(.tab-info)")
        for sel in others:                      # line by line: a title that wraps has the button after its last word
            for other in page.eval_on_selector_all(sel, "els => els.flatMap(e => [...e.getClientRects()].map("
                                                        "r => [r.left, r.top, r.right, r.bottom]))"):
                assert apart(b, other), f"{tab}: the button sits over {sel}"


def test_the_button_is_there_with_nothing_watched_yet_and_clears_the_welcome_card(opened):
    page = opened()
    page.evaluate("remember('onboarded', '1'); renderWelcome()")
    expect(page.locator("main .card.welcome")).to_be_visible()
    assert apart(edges(page, BUTTON), edges(page, "main .card.welcome"))
    info(page)
    expect(page.locator(f"{DIALOG} h2")).to_have_text("Today")


@pytest.mark.parametrize("tab", TITLES)
def test_the_button_opens_that_tabs_dialog(opened, tab):
    page = opened()
    info(page, tab)
    dialog = page.locator(DIALOG)
    expect(dialog.locator("h2")).to_have_text(TITLES[tab])
    expect(dialog).to_have_attribute("aria-label", f"About {TITLES[tab]}")
    text = dialog.inner_text().lower()                                      # the headings are shown in capitals
    assert "what you can do here" in text and "tips" in text and "learn more" in text
    assert dialog.locator(".ti-list li").count() and dialog.locator(".ti-tips li").count()
    assert dialog.locator(".ti-about").inner_text().strip()
    assert dialog.locator("a[data-learn]").get_attribute("href").startswith(DOCS)
    left, _, right, bottom = edges(page, DIALOG)                            # a large dialog, in the window
    size = page.viewport_size
    assert right - left >= 0.8 * size["width"]
    assert left >= 0 and right <= size["width"] and bottom <= size["height"] + 1
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    assert focused(page) == "tabInfoBtn"


def test_a_click_outside_closes_it_and_focus_goes_back(opened):
    page = opened()
    info(page, "comps")
    page.locator(".tabinfo-shade").click(position={"x": 4, "y": 4})
    expect(page.locator(DIALOG)).to_have_count(0)
    assert focused(page) == "tabInfoBtn"
    info(page)
    page.locator(f"{DIALOG} .btn-close").click()                            # the Close button too
    expect(page.locator(DIALOG)).to_have_count(0)
    assert focused(page) == "tabInfoBtn"


def test_tab_stays_inside_the_dialog_both_ways(opened):
    page = opened()
    info(page, "today")
    inside = "!!document.activeElement.closest('.tabinfo-dialog')"
    for _ in range(25):
        page.keyboard.press("Tab")
        assert page.evaluate(inside)
    for _ in range(25):
        page.keyboard.press("Shift+Tab")
        assert page.evaluate(inside)


def test_it_sits_on_the_dialog_stack_and_escape_closes_only_the_top_one(opened):
    page = opened()
    info(page, "today")
    page.evaluate("openFilters()")
    expect(page.locator(".filters-dialog")).to_be_visible()
    levels = page.evaluate("[...document.querySelectorAll('.overlay')].filter(o => o.style.display === 'flex')"
                           ".map(o => [o.className, +o.dataset.level])")
    top = max(levels, key=lambda x: x[1])
    assert "filters-shade" in top[0] and len({lv for _, lv in levels}) == 2
    page.keyboard.press("Escape")
    expect(page.locator(".filters-dialog")).to_have_count(0)
    expect(page.locator(DIALOG)).to_be_visible()                            # the one under it stays
    page.keyboard.press("Escape")
    expect(page.locator(DIALOG)).to_have_count(0)


def test_the_wheel_over_a_dialog_never_scrolls_the_page_behind(opened):
    """A bug that reached the user: wheeling past the end of a modal scrolled the page under it."""
    page = opened(viewport={"width": 1280, "height": 700})
    info(page, "today")
    page.evaluate(f"document.querySelector('{DIALOG}').append(Object.assign(document.createElement('div'),"
                  " { style: 'height:3000px' })); document.body.append(Object.assign(document.createElement('div'),"
                  " { style: 'height:4000px' })); window.scrollTo(0, 300)")  # a tall dialog on a tall page, scrolled
    assert page.evaluate("window.scrollY") == 300
    page.mouse.move(640, 400)
    for _ in range(40):
        page.mouse.wheel(0, 400)
    page.wait_for_timeout(300)
    assert page.evaluate("window.scrollY") == 300
    page.keyboard.press("Escape")
    expect(page.locator(DIALOG)).to_have_count(0)
    page.mouse.wheel(0, 400)                                    # the last one closed: the page scrolls again
    page.wait_for_function("window.scrollY > 300")


def test_pressing_the_button_twice_opens_one_dialog(opened):
    page = opened()
    page.evaluate("openTabInfo('today'); openTabInfo('today')")
    expect(page.locator(DIALOG)).to_have_count(1)


def test_a_video_with_no_youtube_id_is_not_asked_for_before_watch_and_the_github_copy_plays_after(opened):
    page = opened()
    with_youtube(page, ident="")                                            # the list as it was before YouTube
    info(page, "queue")
    cards = page.locator(f"{DIALOG} .ti-vid")
    expect(cards).to_have_count(2)                                          # Applying and Your daily routine
    expect(cards.first.locator("h3")).to_have_text("Applying")
    page.wait_for_timeout(500)
    assert page.outside == [], "something left the machine before Watch was pressed"
    assert page.locator(f"{DIALOG} video, {DIALOG} iframe").count() == 0
    link = cards.first.locator(".ti-vid-links a")
    assert link.inner_text().strip() == "Open on GitHub"
    assert link.get_attribute("href") == next(v["github"] for v in videos.load() if v["key"] == "applying")
    cards.first.get_by_role("button", name="Watch the video").click()
    video = page.locator(f"{DIALOG} .ti-stage video")
    expect(video).to_have_count(1)
    expect(video).to_have_attribute("src", re.compile(r"/tutorials/jobwatch-04-applying\.mp4$"))
    page.wait_for_timeout(300)
    assert any(u.endswith("/tutorials/jobwatch-04-applying.mp4") for u in page.outside), page.outside
    assert not any("youtube" in u for u in page.outside)


@pytest.mark.parametrize("tab", NO_VIDEO)
def test_a_tab_without_a_tutorial_shows_no_video_block(opened, tab):
    page = opened()
    info(page, tab)
    assert page.locator(f"{DIALOG} .ti-vid").count() == 0
    text = page.locator(DIALOG).inner_text().lower()
    assert "watch the video" not in text and "open on github" not in text
    assert "tips" in text and "learn more" in text


def test_the_video_list_failing_to_load_leaves_the_dialog_without_a_video(opened):
    page = opened()
    page.route("**/api/videos", lambda route: route.fulfill(status=500, content_type="application/json",
                                                            body='{"error":"x"}'))
    info(page, "queue")
    assert page.locator(f"{DIALOG} .ti-vid").count() == 0
    expect(page.locator(f"{DIALOG} .ti-list li").first).to_be_visible()


def with_youtube(page, key=None, ident=YOUTUBE):
    """The videos list as the app would give it with `ident` set on `key` (every video when no key)."""
    listed = [{**v, "youtube": ident if key in (None, v["key"]) else v["youtube"]} for v in videos.load()]
    page.route("**/api/videos", lambda route: route.fulfill(content_type="application/json",
                                                            body=json.dumps({"videos": listed})))


def test_a_video_with_a_youtube_id_uses_the_frame_only_after_the_click(opened):
    page = opened()
    with_youtube(page, "applying")
    info(page, "queue")
    first = page.locator(f"{DIALOG} .ti-vid").first
    expect(first.get_by_role("button", name="Watch the video")).to_be_visible()
    assert "plays from YouTube" in first.inner_text()
    page.wait_for_timeout(500)
    assert page.outside == [], "a request left before Watch was pressed"    # not YouTube, not Google, not GitHub
    assert page.locator(f"{DIALOG} iframe").count() == 0 and page.locator(f"{DIALOG} video").count() == 0
    link = first.locator(".ti-vid-links a")
    assert link.inner_text().strip() == "Open on YouTube"
    assert link.get_attribute("href") == f"https://www.youtube.com/watch?v={YOUTUBE}"
    first.get_by_role("button", name="Watch the video").click()
    frame = page.locator(f"{DIALOG} iframe")
    expect(frame).to_have_count(1)
    src = frame.get_attribute("src")
    assert src.startswith(f"https://www.youtube-nocookie.com/embed/{YOUTUBE}") and "autoplay=1" in src
    assert frame.get_attribute("title") == "Applying" and frame.get_attribute("allowfullscreen") is not None
    page.wait_for_timeout(300)
    assert any(u.startswith("https://www.youtube-nocookie.com/embed/") for u in page.outside)
    assert not any("github" in u for u in page.outside)                     # no GitHub request when YouTube is set
    assert page.locator(f"{DIALOG} video").count() == 0


def test_the_real_list_plays_every_tutorial_from_its_own_youtube_id_after_the_click(opened):
    ids = {v["key"]: v["youtube"] for v in videos.load()}
    page = opened()
    for tab, key, title in [("today", "routine", "Your daily routine"), ("comps", "comps", "Comps and who you know")]:
        info(page, tab)
        card = page.locator(f"{DIALOG} .ti-vid[data-video={key}]")
        assert card.locator(".ti-vid-links a").get_attribute("href") == f"https://www.youtube.com/watch?v={ids[key]}"
        assert page.outside == []
        card.get_by_role("button", name="Watch the video").click()
        frame = card.locator("iframe")
        expect(frame).to_have_attribute("src", re.compile(rf"^https://www\.youtube-nocookie\.com/embed/{ids[key]}\?"))
        assert frame.get_attribute("title") == title
        page.keyboard.press("Escape")
        expect(page.locator(DIALOG)).to_have_count(0)
        page.outside.clear()


def test_a_second_youtube_video_stops_the_first(opened):
    page = opened()
    with_youtube(page)
    info(page, "queue")
    cards = page.locator(f"{DIALOG} .ti-vid")
    cards.nth(0).get_by_role("button", name="Watch the video").click()
    cards.nth(1).get_by_role("button", name="Watch the video").click()
    expect(page.locator(f"{DIALOG} iframe")).to_have_count(1)
    expect(cards.nth(0).get_by_role("button", name="Watch the video")).to_be_visible()  # back to its facade


def test_a_mistyped_youtube_id_falls_back_to_the_github_copy(opened):
    page = opened()
    with_youtube(page, "applying", ident="not an id")
    info(page, "queue")
    first = page.locator(f"{DIALOG} .ti-vid").first
    assert first.locator(".ti-vid-links a").inner_text().strip() == "Open on GitHub"
    assert page.outside == []


def test_the_dialog_works_in_the_dark_theme(opened):
    page = opened(color_scheme="dark")
    info(page, "interviews")
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    assert sum(rgb(page, DIALOG, "backgroundColor")) < 200
    assert sum(rgb(page, f"{DIALOG} .ti-about", "color")) > 500
    assert sum(rgb(page, BUTTON, "backgroundColor")) < 400                  # the "i" is dark too, not a white disc
    page.keyboard.press("Escape")
    expect(page.locator(DIALOG)).to_have_count(0)


def test_it_works_with_reduced_motion(opened):
    page = opened(reduced_motion="reduce")
    info(page, "settings")
    expect(page.locator(f"{DIALOG} h2")).to_have_text("Settings")
    page.keyboard.press("Escape")
    expect(page.locator(DIALOG)).to_have_count(0)
