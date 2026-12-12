"""Pip at the top right of every tab's header, in a real browser (headless Chromium through Playwright): the same spot
and size everywhere, each tab with its own pose and prop, and a one-line speech bubble that says something true of the
data the tab already has, warm and never discouraging. Nothing moves as the data arrives, a failed load gets a worried
Pip, it reads in the light and the dark theme, stands still under prefers-reduced-motion, and Settings can hide it
(kept in the watchlist and in this browser). Screenshots go to JOBWATCH_SHOTS when it is set. The data is made up.
Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_pip_browser's do)

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from jobwatch import config
from jobwatch.store import Store

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import RUNNING_ANIMATIONS_JS, snap
from .test_pip_browser import unroll
from .test_progressive_browser import Held

expect = sync_api.expect
ACME = "greenhouse:acme:101"
HEAD = "main .pagehead.pip-head"
SPOT = f"{HEAD} .pip-spot"
PIP = f"{SPOT} svg.mascot"
SAY = f"{HEAD} .pip-line"
THEMES = [("light", {"color_scheme": "light"}), ("dark", {"color_scheme": "dark"})]
TABS = ["today", "interviews", "queue", "applied", "insights", "company", "comps", "referrals", "coaching", "activity",
        "settings"]
# tab: the call that brings its data (company: with a company picked)
CALLS = {"interviews": "/api/interviews", "queue": "/api/queue?part=list", "applied": "/api/applications",
         "insights": "/api/insights",
         "company": "/api/company?", "comps": "/api/comps?", "referrals": "/api/referrals",
         "coaching": "/api/coaching/resume",
         "activity": "/api/activity?kind="}


@pytest.fixture
def opened(browser, server, jobs):
    """opened(tab, hold=None, change=None, **context options): the page on `tab`. `hold` keeps a matching call back (as
    `page.held`); `change` is (part of a url, edit(body)): that call's answer is edited on its way to the page."""
    pages = []

    def open_(tab="today", hold=None, change=None, **options):
        ctx = browser.new_context(**options)
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.held = Held(page, hold) if hold else None
        if change:
            part, edit = change

            def answer(route):
                got = route.fetch()
                body = got.json()
                edit(body)
                route.fulfill(response=got, body=json.dumps(body))
            page.route(lambda url: part in url, answer)
        page.base = f"http://127.0.0.1:{server}/"
        page.goto(page.base + "#" + tab)
        if hold:
            page.held.seen(page)
        else:
            drawn(page, tab.split("/")[0])
        pages.append((page, ctx))
        return page

    yield open_
    for page, ctx in pages:
        if page.held:
            page.held.release()
        assert page.errors == []
        assert_no_object_text(page)
        page.close()
        ctx.close()


def drawn(page, tab):
    expect(page.locator(f'{HEAD}[data-pip="{tab}"]:not([data-state=loading])')).to_have_count(1, timeout=10000)


def go(page, tab):
    page.locator(f'#tabs button[data-tab="{tab}"]').click()
    drawn(page, tab)


def settle(page):
    page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0")


def box(page, selector):
    return page.locator(selector).first.bounding_box()


def says(page, mood, line):
    expect(page.locator(PIP)).to_have_attribute("data-mood", mood)
    expect(page.locator(SAY)).to_have_text(re.compile(line))


def fits(page, selector):
    return page.eval_on_selector(selector, "e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight")


def no_sideways_scroll(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    head = box(page, HEAD)
    assert head["x"] >= 0 and head["x"] + head["width"] <= page.viewport_size["width"], head


def spots(page):
    """Pip's spot and the headline's top left corner, measured inside the page body (the app's top bar can grow)."""
    main, spot, title = box(page, "main"), box(page, SPOT), box(page, f"{HEAD} h1")
    return [round(v) for v in (spot["x"] - main["x"], spot["y"] - main["y"], spot["width"], spot["height"],
                               title["x"] - main["x"], title["y"] - main["y"])]


def with_status(watchlist, status, keys=(ACME,)):
    store = Store(config.load(watchlist).state)
    try:
        store.set_status(list(keys), status)
    finally:
        store.close()


# -- every tab -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, options", [THEMES[0], ("wide", {"viewport": {"width": 1920, "height": 1000}})])
def test_every_tab_has_pip_in_the_same_spot_at_the_same_size(opened, name, options):
    page = opened(**options)
    seen, moods, bubbles = {}, {}, {}
    for tab in TABS:
        go(page, tab)
        expect(page.locator(PIP)).to_have_count(1)
        pip = page.locator(PIP)
        assert pip.get_attribute("role") == "img" and "Pip" in pip.get_attribute("aria-label")
        settle(page)
        seen[tab], moods[tab] = spots(page), pip.get_attribute("data-mood")
        unroll(page)
        line = page.locator(SAY).inner_text().strip()
        assert 0 < len(line) <= 40, (tab, line)
        assert fits(page, SAY), (tab, line)
        no_sideways_scroll(page)
        head, say, bird = box(page, HEAD), box(page, f"{HEAD} .pip-say"), box(page, SPOT)
        title, info = box(page, f"{HEAD} h1"), box(page, "#tabInfoBtn")
        assert say["x"] + say["width"] <= bird["x"], tab                            # the bubble, left of Pip
        assert info["x"] + info["width"] <= say["x"], tab                           # the "i" with the title, clear
        assert title["x"] + title["width"] <= info["x"] and abs(title["x"] - head["x"]) <= 1, tab  # flush left, clear
        bubbles[tab] = [round(say["x"] + say["width"]), round(say["y"] - bird["y"]), round(say["height"])]
        assert seen[tab][2] >= 76, tab                                              # clearly visible
        two = tab in ("comps", "referrals", "activity", "applied", "coaching", "settings")  # (a longer second line)
        assert head["height"] <= (130 if two else 112), (tab, head)                 # and the page isn't pushed far down
        snap(page, f"pip-tabs-{tab}-{name}")
    assert len({tuple(v[:5]) for v in seen.values()}) == 1, seen
    tops = [v[5] for v in seen.values()]
    assert max(tops) - min(tops) <= 1, seen                  # the title, within a pixel of font rounding
    assert len({tuple(v) for v in bubbles.values()}) == 1, bubbles                  # the bubble's spot and height too
    assert len(set(moods.values())) >= 8, moods                                     # each tab its own feeling


@pytest.mark.parametrize("width", [900, 1280, 2560])
def test_a_long_headline_wraps_beside_the_corner_never_under_it(opened, width):
    page = opened("company/Acme", viewport={"width": width, "height": 900})
    if width > 2000:
        page.evaluate("document.documentElement.dataset.width = 'full'")
    settle(page)
    bird = box(page, SPOT)
    page.eval_on_selector(f"{HEAD} h1", """h => { h.textContent =
      'Globex International Holdings and Consolidated Subsidiaries of North America, Incorporated'; }""")
    unroll(page)
    title, say, acts = box(page, f"{HEAD} h1"), box(page, f"{HEAD} .pip-say"), box(page, f"{HEAD} .pip-acts")
    assert title["x"] + title["width"] <= min(say["x"], acts["x"]), (title, say, acts)
    assert box(page, SPOT) == bird                                                  # Pip hasn't budged
    main = box(page, "main")
    assert abs((bird["x"] + bird["width"]) - (main["x"] + main["width"] - 32)) <= 1  # right-aligned with the content
    no_sideways_scroll(page)
    snap(page, f"pip-tabs-long-headline-{width}")


@pytest.mark.parametrize("tab, mood, line", [
    ("interviews", "relaxed", r"^Nothing booked\. Enjoy the calm!$"),
    ("queue", "relaxed", r"^Room for your next good one\.$"),
    ("applied", "hopeful", r"^Your first one starts the story\.$"),
    ("company", "detective", r"^Which company shall we look into\?$"),
    ("comps", "counting", r"^Add a job and I'll start counting\.$"),
    ("referrals", "waving", r"^Hi! Bring your connections along\.$"),
    ("coaching", "bookish", r"^Add your resume and I'll read it\.$"),
    ("activity", "dozing", r"^All quiet\. I'll wake up for news\.$"),
    ("settings", "tinkering", r"^Watching 2 companies\. Tune away!$"),
])
def test_each_tab_has_its_own_pose_and_line(opened, tab, mood, line):
    page = opened(tab)
    says(page, mood, line)


def test_a_company_page_is_a_detectives(opened):
    page = opened("company/Acme")
    says(page, "detective", r"^\d+ open roles? to look into\.$")


def test_the_queue_is_eager_then_cheers_when_it_is_cleared(opened, watchlist):
    with_status(watchlist, "queued")
    page = opened("queue")
    says(page, "eager", r"^1 job ready\. Let's send it!$")
    page.locator(".card.job .btn.act-remove").click()
    says(page, "celebrating", r"^Queue cleared\. Nicely done!$")
    # the empty queue has its own Pip in the card: the header's holds still, one Pip at a time to watch
    expect(page.locator("main .empty.lively svg.mascot")).to_have_count(1)
    states = page.eval_on_selector_all(f"{PIP} *", "all => all.map(n => getComputedStyle(n).animationPlayState)")
    assert set(states) == {"paused"}


def test_applications_cheer_an_interview_and_stay_hopeful_after_a_rejection(opened, watchlist):
    with_status(watchlist, "interviewing")
    page = opened("applied")
    assert page.locator(PIP).get_attribute("data-mood") in ("cheering", "hopeful")
    expect(page.locator(SAY)).to_contain_text("1 ")
    with_status(watchlist, "rejected")
    page.reload()
    drawn(page, "applied")
    says(page, "hopeful", r"^Onward! The next yes is out there\.$")


def meeting(day, start, scheduled=True):
    return {"key": ACME, "company": "Acme", "title": "Platform Engineer", "status": "interviewing",
            "scheduled": scheduled, "day": day, "start": f"{day}T{start}:00", "end": f"{day}T{start[:2]}:59:00",
            "label": "Interview", "next_step": "Interview with Sam", "round_label": None, "pay": None,
            "posted_as": None, "sheet": None}


@pytest.mark.parametrize("pick, mood, line", [
    (lambda d: [meeting("2099-01-05", "10:00")], "excited", r"^One call today\. You've got this!$"),
    (lambda d: [meeting("2099-01-09", "10:00"), meeting("2099-01-12", "10:00")], "focused",
     r"^2 coming up\. One prep at a time\.$"),
    (lambda d: [meeting("2000-01-05", "10:00")], "relaxed", r"^Today's calls are done\. Breathe!$"),
], ids=["today", "later", "done"])
def test_interviews_follow_the_calendar(opened, pick, mood, line):
    def edit(body):
        body["interviews"] = pick(body)
        first = body["interviews"][0]["day"]
        body["today"] = first if first in ("2099-01-05", "2000-01-05") else "2099-01-05"
    page = opened("interviews", change=("/api/interviews", edit))
    says(page, mood, line)


def test_activity_is_busy_while_something_runs(opened):
    page = opened("activity", change=("/api/activity?kind=", lambda d: d["now"].update(boards=True)))
    says(page, "busy", r"^I'm checking the boards right now\.$")


def test_settings_follows_what_you_change_and_save(opened):
    page = opened("settings")
    page.locator("#set-tab-today").click()
    first = page.locator("#set-today input[type=number]").first
    first.fill("7")
    says(page, "tinkering", r"^Unsaved changes\. Press Save settings\.$")
    page.get_by_role("button", name="Save settings").first.click()
    says(page, "cheering", r"^Saved\. Nice tuning!$")
    page.route(lambda url: url.endswith("/api/settings"), lambda route: route.fulfill(
        status=500, content_type="application/json", body='{"error": "the disk is full"}')
        if route.request.method == "POST" else route.continue_())
    first.fill("8")
    page.get_by_role("button", name="Save settings").first.click()
    says(page, "worried", r"^That didn't save\. The reason's below\.$")


@pytest.mark.parametrize("tab", CALLS)
def test_a_tab_that_cannot_load_has_a_worried_pip(opened, tab):
    page = opened("company/Acme" if tab == "company" else tab, hold=CALLS[tab])
    expect(page.locator(HEAD)).to_have_attribute("data-state", "loading")
    page.held.fail("the data is down")
    expect(page.locator("main .part-error")).to_contain_text("the data is down")
    expect(page.locator(HEAD)).to_have_attribute("data-state", "error")
    says(page, "worried", r"^I couldn't load ")
    assert fits(page, SAY)


@pytest.mark.parametrize("tab", CALLS)
def test_nothing_moves_as_the_data_arrives(opened, watchlist, tab):
    if tab == "queue":  # (the usual queue, with something in it: its order's note stays under the headline)
        with_status(watchlist, "queued")
    page = opened("company/Acme" if tab == "company" else tab, hold=CALLS[tab])
    expect(page.locator(HEAD)).to_have_attribute("data-state", "loading")
    settle(page)
    before, height = spots(page), box(page, HEAD)["height"]
    page.held.release()
    drawn(page, tab)
    settle(page)
    after = spots(page)
    assert all(abs(was - now) <= 1 for was, now in zip(before, after, strict=True)), (before, after)
    assert abs(box(page, HEAD)["height"] - height) <= 2, (height, box(page, HEAD))


# -- the lines -------------------------------------------------------------------------------------------------------

STATES = {
    "today": [{"total": 0, "shown": 0, "had": 3}, {"total": 5, "shown": 5, "had": 5, "fresh": 2}],
    "interviews": [{"live": 1}, {"today": 1}, {"today": 12}, {"done": 2}, {"later": 1}, {"later": 14}, {"unset": 1},
                   {"unset": 23}, {}],
    "queue": [{"n": 0}, {"n": 0, "cleared": True}, {"n": 1}, {"n": 999}, {"n": 3, "extraFailed": True}],
    "applied": [{"total": 0}, {"total": 9, "offers": 1}, {"total": 9, "offers": 12}, {"total": 9, "move": 1},
                {"total": 999, "move": 999}, {"total": 400, "inProgress": 400}, {"total": 999, "awaiting": 999},
                {"total": 31}],
    "insights": [{"all": 0}, {"all": 9, "n": 0}, {"all": 9, "n": 9, "decided": 3},
                 {"all": 999, "n": 999, "findings": 1}, {"all": 999, "n": 999, "findings": 999},
                 {"all": 999, "n": 999, "decided": 40}],
    "company": [{"none": True}, {"jobs": 9, "inProgress": 2}, {"jobs": 4, "people": 1}, {"jobs": 4, "people": 88},
                {"jobs": 4, "open": 1}, {"jobs": 999, "open": 999}, {"jobs": 0, "watched": False},
                {"jobs": 0, "watched": True}, {"jobs": 3, "watched": True}],
    "comps": [{"rows": 0}, {"rows": 1}, {"rows": 12}, {"rows": 2, "offers": 1}, {"rows": 9, "offers": 4}],
    "referrals": [{"connections": False}, {"connections": True, "companies": 0}, {"connections": True, "companies": 1},
                  {"connections": True, "companies": 999}],
    "coaching": [{"section": "resume", "resume": False}, {"section": "resume", "resume": True, "fix": 1, "total": 6},
                 {"section": "resume", "resume": True, "fix": 999, "total": 999},
                 {"section": "resume", "resume": True, "fix": 0, "total": 6}, {"section": "resume", "resume": True},
                 {"section": "profile", "done": 0, "total": 11}, {"section": "profile", "done": 999, "total": 999},
                 {"section": "profile", "done": 3, "total": 11},
                 {"section": "skills", "jobs": 0}, {"section": "skills", "jobs": 9, "resume": False},
                 {"section": "skills", "jobs": 9, "resume": True, "gaps": 0},
                 {"section": "skills", "jobs": 9, "resume": True, "gaps": 1},
                 {"section": "skills", "jobs": 9, "resume": True, "gaps": 999}],
    "activity": [{}, {"boards": True}, {"scoring": True}, {"scoring": True, "left": 999}, {"pay": True},
                 {"attention": 1}, {"attention": 99}, {"logsError": True}],
    "settings": [{"companies": 0}, {"companies": 1}, {"companies": 999}, {"companies": 2, "dirty": True},
                 {"companies": 2, "saving": True}, {"companies": 2, "saved": True}, {"companies": 2, "error": True}],
    "welcome": [{}],
}
LINES_JS = """states => Object.fromEntries(Object.entries(states).map(([tab, list]) => [tab,
  [{ phase: "loading" }, ...(tab === "welcome" ? [] : [{ phase: "failed" }]), ...list].map(s => {
    const r = pipLine(tab, s);
    return { given: s, mood: r.mood, state: r.state, line: r.line, known: r.mood in PIP_MOODS }; })]))"""
# (an error says what broke in plain words; everything else keeps its chin up)
GLOOM = re.compile(r"reject|fail|never|no luck|sorry|bad\b|lost|nobody|only", re.I)


def every_line(page):
    return page.evaluate(LINES_JS, STATES)


def test_every_line_is_short_warm_and_only_counts_what_it_was_given(opened):
    got = every_line(opened())
    assert set(got) == {*TABS, "welcome"}
    for tab, rows in got.items():
        for r in rows:
            assert r["known"], (tab, r)                                     # a pose that is drawn
            assert 0 < len(r["line"]) <= 40, (tab, len(r["line"]), r["line"])
            given = {int(v) for v in r["given"].values() if isinstance(v, int) and not isinstance(v, bool)}
            assert {int(n) for n in re.findall(r"\d+", r["line"])} <= given, (tab, r)
            if r["state"] != "error":
                assert not GLOOM.search(r["line"]), (tab, r)
            else:
                assert r["mood"] == "worried", (tab, r)


@pytest.mark.parametrize("width", [761, 1000])
def test_the_longest_lines_fit_their_bubble_without_growing_the_header(opened, width):
    page = opened("queue", viewport={"width": width, "height": 800})
    lines = sorted({r["line"] for rows in every_line(page).values() for r in rows}, key=len)[-12:]
    for tab in ("queue", "applied", "settings"):
        go(page, tab)
        settle(page)
        height = box(page, HEAD)["height"]
        for line in lines:
            page.eval_on_selector(SAY, "(e, line) => { e.textContent = line; }", line)
            assert fits(page, SAY), (tab, line)
            assert abs(box(page, HEAD)["height"] - height) <= 1, (tab, line)
        no_sideways_scroll(page)


# (which of these poses have anything animating, each drawn on the page for a moment)
MOVING_JS = """poses => poses.filter(p => {
  const m = mascot(p);
  document.querySelector('main').append(m);
  const on = [...m.querySelectorAll('*')].some(n => getComputedStyle(n).animationName !== 'none');
  m.remove();
  return on;
})"""


def test_every_pose_stands_still_when_asked_for_less_motion_and_wears_the_theme(opened):
    still = opened(reduced_motion="reduce")
    poses = still.evaluate("Object.keys(PIP_MOODS)")
    assert {"excited", "focused", "relaxed", "eager", "hopeful", "cheering", "detective", "counting", "waving",
            "studying", "busy", "dozing", "tinkering", "worried"} <= set(poses)
    assert still.evaluate(MOVING_JS, poses) == []
    lively = opened(reduced_motion="no-preference")
    assert len(lively.evaluate(MOVING_JS, poses)) == len(poses)
    fills = [opened(color_scheme=s).eval_on_selector(f"{PIP} .m-body", "e => getComputedStyle(e).fill")
             for s in ("light", "dark")]
    assert fills[0] != fills[1]


# (the page's accent gradient, as a computed background-image)
GRADIENT_JS = """() => {
  const e = document.createElement('div');
  e.style.backgroundImage = 'var(--grad)';
  document.body.append(e);
  const gradient = getComputedStyle(e).backgroundImage;
  e.remove();
  return gradient;
}"""


def test_the_welcome_card_has_pip_waving(opened):
    page = opened()
    page.evaluate("remember('onboarded', ''); onboarding.step = 0; renderWelcome()")
    pip = page.locator("main .card.welcome svg.mascot")
    expect(pip).to_have_attribute("data-mood", "waving")
    expect(page.locator("main .card.welcome .pip-line")).to_have_text("Hi, I'm Pip! Let's set things up.")
    expect(page.locator("main .card.welcome h2")).to_have_text("Welcome to jobwatch")
    # its white words sit on the accent gradient (the gloss layer over every card must not replace it)
    gradient = page.evaluate(GRADIENT_JS)
    assert gradient in page.eval_on_selector("main .card.welcome", "e => getComputedStyle(e).backgroundImage")
    snap(page, "pip-tabs-welcome")


def test_the_first_runs_next_action_goes_to_the_first_question_and_the_steps_follow(opened, watchlist):
    page = opened()
    page.evaluate("remember('onboarded', ''); onboarding.step = 0; renderWelcome()")
    page.get_by_role("button", name="Let's start").click()
    expect(page.locator(".ob-form textarea").first).to_be_focused()
    # preferences by tapping chips: the order tapped is the order kept, a second tap takes one out and the rest close
    # up, "I don't mind" stands alone; each is saved as the watchlist keeps it and shown again on the way back
    kinds = page.locator(".ob-q", has_text="What kind of company?")
    kinds.get_by_role("button", name="A consultancy").click()
    kinds.get_by_role("button", name="A tech company").click()
    expect(kinds.get_by_role("button", name="A tech company, 2nd choice")).to_have_attribute("aria-pressed", "true")
    kinds.get_by_role("button", name="A consultancy, 1st choice").click()
    expect(kinds.get_by_role("button", name="A tech company, 1st choice")).to_be_visible()
    expect(kinds).to_have_class(re.compile(r"\banswered\b"))
    stages = page.locator(".ob-q", has_text="A startup or an established company?")
    stages.get_by_role("button", name="Growth stage").click()
    stages.get_by_role("button", name="I don't mind").click()
    expect(stages.locator("[aria-pressed=true]")).to_have_count(1)
    page.get_by_role("button", name="Save and continue").click()
    expect(page.locator(".ob-track [aria-current=step]")).to_have_text("Jobs you want")
    goals = yaml.safe_load(watchlist.read_text())["goals"]
    assert goals["company_kinds"] == ["tech"] and goals["stages"] == ["any"]
    page.get_by_role("button", name="Back").click()  # its first press, which once stuck the foot and lost the click
    kinds = page.locator(".ob-q", has_text="What kind of company?")
    expect(kinds.get_by_role("button", name="A tech company, 1st choice")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Skip for now").click()
    expect(page.locator(".ob-track [aria-current=step]")).to_have_text("Jobs you want")
    expect(page.get_by_role("button", name="Let's start")).to_have_count(0)
    assert page.errors == []


# -- Show or hide ----------------------------------------------------------------------------------------------------

def seen_pips(page):
    return page.locator("svg.mascot:visible, .pip-line:visible").count()


def test_settings_hides_the_mascot_and_remembers_it(opened, watchlist):
    page = opened("settings")
    page.locator("#set-tab-ui").click()
    field = page.locator("#set-ui .field").filter(has_text="Mascot")
    expect(field.get_by_role("button", name="Show")).to_have_class(re.compile(r"\bon\b"))  # shown by default
    field.get_by_role("button", name="Hide").click()
    expect(page.locator("#set-ui")).to_contain_text("Saved.")
    assert page.evaluate("document.documentElement.dataset.mascot") == "off"
    assert seen_pips(page) == 0
    assert yaml.safe_load(watchlist.read_text())["display"]["mascot"] is False
    # a quiet page everywhere: no mascot and no bubble, the headlines where they always were, Today keeps its eyebrow
    for tab in ("today", "queue", "applied", "interviews"):
        page.locator(f'#tabs button[data-tab="{tab}"]').click()
        expect(page.locator(f'{HEAD}[data-pip="{tab}"]:not([data-state=loading])')).to_have_count(1)
        assert seen_pips(page) == 0, tab
        title, head = box(page, f"{HEAD} h1"), box(page, HEAD)
        assert abs(title["x"] - head["x"]) <= 1, tab                        # no gap where Pip was
        if tab == "today":
            expect(page.locator(f"{HEAD} .eyebrow")).to_be_visible()
        else:
            assert abs(title["y"] - head["y"]) <= 14, (tab, title, head)    # no empty bubble row over it
        snap(page, f"pip-tabs-off-{tab}")
    assert page.evaluate("waitScreen(null, { inline: true }).node.querySelector('svg.mascot') !== null")
    page.reload()
    assert page.evaluate("document.documentElement.dataset.mascot") == "off"
    expect(page.locator(f"{HEAD}:not([data-state=loading])")).to_have_count(1)
    assert seen_pips(page) == 0
    go_ = page.locator('#tabs button[data-tab="settings"]')
    go_.click()
    page.locator("#set-tab-ui").click()
    field.get_by_role("button", name="Show").click()
    expect(page.locator(PIP)).to_be_visible()
    page.locator(PIP).hover()
    expect(page.locator(SAY)).to_be_visible()
    expect(page.locator("#set-ui")).to_contain_text("Saved.")
    assert yaml.safe_load(watchlist.read_text())["display"]["mascot"] is True


def test_settings_ui_turns_gloss_animations_and_tips_off_at_once(opened, watchlist):
    page = opened("settings")
    page.locator("#set-tab-ui").click()
    page.locator("#set-ui .field").filter(has_text="Style").get_by_role("button", name="Mono").click()
    expect(page.locator("#set-ui")).to_contain_text("Saved.")
    for label in ("Gloss", "Animations", "Loading tips"):  # one after another, not waiting: no pick undoes another
        page.locator("#set-ui .field").filter(has_text=label).get_by_role("button", name="Off").click()
    expect(page.locator("#set-ui")).to_contain_text("Saved.")  # said once the last of them is saved
    html = "document.documentElement.dataset"
    assert page.evaluate(f"[{html}.gloss, {html}.animations, {html}.tips, REDUCED]") == ["off", "off", "off", True]
    panel = page.evaluate_handle("(() => { const w = waitScreen(null, { inline: true }); document.body.append(w.node); "
                                 "w.node.querySelector('.wait-screen').hidden = false; return w.node; })()")
    assert panel.evaluate("n => getComputedStyle(n.querySelector('.wait-tip')).display") == "none"
    assert page.evaluate(RUNNING_ANIMATIONS_JS) == 0
    display = yaml.safe_load(watchlist.read_text())["display"]
    assert [display[k] for k in ("style", "gloss", "animations", "tips")] == ["mono", False, False, False]
    assert display.get("mascot", True) is True                       # mono hides Pip without turning the switch off
    page.reload()                                                    # the browser remembers them before settings land
    kept = page.evaluate(f"['style', 'mascot', 'gloss', 'animations', 'tips'].map(k => {html}[k])")
    assert kept == ["mono", "off", "off", "off", "off"]
    page.locator("#set-tab-ui").click()
    page.locator("#set-ui .field").filter(has_text="Style").get_by_role("button", name="Calm").click()
    expect(page.locator("html")).to_have_attribute("data-mascot", "on")
    assert page.errors == []


def test_the_browser_opens_quiet_before_the_settings_arrive(opened):
    page = opened()
    page.evaluate("applyDisplay({ mascot: false })")
    page.held = Held(page, "/api/settings")
    page.reload()
    page.held.seen(page)
    assert page.evaluate("document.documentElement.dataset.mascot") == "off"


def test_the_contact_sheet_of_every_tabs_header(watchlist, jobs, tmp_path, browser):
    # (the `browser` fixture skips where Playwright can't run; the command starts its own, so in another process)
    script = Path(__file__).parent.parent / "scripts" / "screenshots.py"
    run = subprocess.run([sys.executable, str(script), "-c", str(watchlist), "-o", str(tmp_path / "sheet"), "--headers",
                          "--size", "desktop", "--theme", "light"], check=True, capture_output=True, text=True,
                         timeout=120)
    assert " header: " not in run.stdout, run.stdout                      # no header out of place
    for name in ("pip-tabs-desktop.png", "pip-tabs-poses.png"):
        sheet = tmp_path / "sheet" / name
        assert sheet.read_bytes().startswith(b"\x89PNG") and sheet.stat().st_size > 20_000, name


def test_the_watchlists_mascot_setting(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: [greenhouse:acme]\n")
    assert config.load(path).mascot is True
    assert config.defaults()["display"]["mascot"] is True
    path.write_text("companies: [greenhouse:acme]\ndisplay: {mascot: off}\n")
    assert config.load(path).mascot is False
    path.write_text("companies: [greenhouse:acme]\ndisplay: {mascot: sometimes}\n")
    with pytest.raises(config.ConfigError, match=r"display\.mascot"):
        config.load(path)
