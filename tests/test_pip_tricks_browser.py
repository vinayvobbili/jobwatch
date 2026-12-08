"""Pip does tricks, in a real browser (headless Chromium through Playwright): everywhere the mascot appears it is a
button that plays a trick, never the one just played, with a cheerful line in a speech bubble; quick clicks go from a
giggle to dizzy to "back to work", and now and then there is a party hat. Nothing on the page moves or is blocked, the
bubble stays inside the window and goes by itself, on Esc or with its Pip, the keyboard works and the line is read out.
With reduced motion only the face changes; with the mascot hidden there is nothing at all. Nothing is sent anywhere.
Screenshots go to JOBWATCH_SHOTS when it is set. The data is made up. Skipped where Playwright or its browser isn't
installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_pip_browser's do)

import itertools

import pytest

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import RUNNING_ANIMATIONS_JS, snap
from .test_progressive_browser import Held

expect = sync_api.expect
HEAD = "main .pagehead.pip-head"
PIP = f"{HEAD} button.pip-btn"
PANEL_PIP = "main .wait-screen button.pip-btn"
BUBBLE = ".pip-fx .pip-pop"
THEMES = [("light", {"color_scheme": "light"}), ("dark", {"color_scheme": "dark"})]
LOOK = {"viewport": {"width": 1440, "height": 900}}


@pytest.fixture
def opened(browser, server, jobs):
    """opened(tab="today", hold=None, clock=False, **context options): the page on `tab`. `hold` keeps a matching call
    back (as `page.held`), `clock` is Playwright's fake one."""
    pages = []

    def open_(tab="today", hold=None, clock=False, **options):
        ctx = browser.new_context(**options)
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.add_init_script("localStorage.setItem('jobwatch.today.posted', '0')")
        if clock:
            page.clock.install()
        page.held = Held(page, hold) if hold else None
        page.goto(f"http://127.0.0.1:{server}/#{tab}")
        if hold:
            page.held.seen(page)
        else:
            expect(page.locator(f"{HEAD}:not([data-state=loading])")).to_have_count(1, timeout=10000)
            page.wait_for_load_state("networkidle")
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


def settle(page):
    page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0", timeout=15000)


def act(page, selector=PIP):
    return page.locator(selector).first.get_attribute("data-trick")


def line(page):
    return page.locator(BUBBLE).inner_text().strip()


def play(page, trick, selector=PIP):
    """A click on Pip that plays this very act."""
    page.eval_on_selector(selector, """(b, t) => {
      const was = pipPick;
      pipPick = () => t;
      b.click();
      pipPick = was;
    }""", trick)


def burst(page, n, selector=PIP):
    """n clicks in one go, as quick as clicks can be: what each one played and said."""
    return page.eval_on_selector(selector, """(b, n) => Array.from({ length: n }, () => {
      b.click();
      return [b.dataset.trick, document.querySelector('.pip-fx .pip-pop').textContent];
    })""", n)


def apart(page, n, selector=PIP):
    """n clicks with a pause between them, so none counts as quick: what each one played and said."""
    return page.eval_on_selector(selector, """(b, n) => Array.from({ length: n }, () => {
      pipTricks.at = -Infinity;
      b.click();
      return [b.dataset.trick, document.querySelector('.pip-fx .pip-pop').textContent];
    })""", n)


# (where everything under the layer sits, and how far the page can scroll)
LAYOUT_JS = """() => ({
  boxes: [...document.querySelectorAll(
      'header, main > *, main .pip-spot, main .pip-btn, main .pagehead h1, main .card')]
    .map(e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(Math.round); }),
  scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight] })"""
# (the bubble: inside the window, and over how much of which controls)
BUBBLE_JS = """() => {
  const r = document.querySelector('.pip-fx .pip-pop').getBoundingClientRect();
  const meet = (a, b, c, d) => Math.min(b, d) - Math.max(a, c) > 1;
  // (a header's speaker is faded out with its line while that header's Pip does its trick: not a control then)
  const over = [...document.querySelectorAll('button, a[href], input, select, textarea, summary')]
    .filter(c => !c.matches('.pip-head:has(button.pip-btn[data-trick]) .pip-mute')).filter(c => {
    const o = c.getBoundingClientRect();
    return o.width && meet(r.left, r.right, o.left, o.right) && meet(r.top, r.bottom, o.top, o.bottom);
  }).map(c => c.outerHTML.slice(0, 80));
  const wide = document.documentElement.clientWidth;
  const inside = r.left >= 0 && r.top >= 0 && r.right <= wide && r.bottom <= innerHeight;
  const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
  return { inside, over, takesClicks: !!hit?.closest('.pip-fx') };
}"""


# (how many things of a Pip, its bubble or its bits have an animation)
MOVING_JS = """() => [...document.querySelectorAll('.pip-fx, .pip-fx *, main .pip-btn, main .pip-btn *')]
  .filter(n => getComputedStyle(n).animationName !== 'none').length"""


# -- everywhere it appears -------------------------------------------------------------------------------------------

def is_a_pip_button(page, selector):
    b = page.locator(selector)
    expect(b).to_have_count(1)
    expect(b).to_have_attribute("type", "button")
    expect(b).to_have_attribute("aria-label", "Pip, the mascot: press for a trick")
    expect(b).to_have_attribute("title", "Click me! I know a few tricks.")
    expect(b).to_have_css("cursor", "pointer")
    expect(b.locator("svg.mascot")).to_have_count(1)


@pytest.mark.parametrize("tab", ["today", "queue", "applied", "settings"])
def test_every_headers_pip_is_a_button_that_plays_a_trick(opened, tab):
    page = opened(tab)
    is_a_pip_button(page, PIP)
    page.locator(PIP).click()
    assert act(page)
    expect(page.locator(BUBBLE)).to_be_visible()
    expect(page.locator("#announcer")).to_have_text(line(page))
    expect(page.locator("#announcer")).to_have_attribute("aria-live", "polite")


def test_the_empty_queues_and_the_welcome_cards_pips_play_too(opened):
    page = opened("queue")
    empty = "main .empty.lively button.pip-btn"
    is_a_pip_button(page, empty)
    page.locator(empty).click()
    assert act(page, empty)
    expect(page.locator(BUBBLE)).to_be_visible()
    page.evaluate("remember('onboarded', ''); onboarding.step = 0; renderWelcome()")
    welcome = "main .card.welcome button.pip-btn"
    is_a_pip_button(page, welcome)
    page.locator(welcome).click()
    assert act(page, welcome)
    expect(page.locator(BUBBLE)).to_have_count(1)


def test_the_loading_panels_pip_plays_without_turning_over_and_takes_its_bubble_with_it(opened):
    page = opened(hold="part=list", reduced_motion="no-preference")
    expect(page.locator(PANEL_PIP)).to_be_visible(timeout=10000)
    is_a_pip_button(page, PANEL_PIP)
    page.locator(PANEL_PIP).click()
    assert page.evaluate(BUBBLE_JS)["inside"]
    played = {a for a, _ in apart(page, 60, PANEL_PIP)}
    assert played <= {"hop", "flap", "wave", "peekaboo", "feathers", "confetti", "party"} and len(played) >= 4, played
    # the header's Pip waits faint and still under the panel, and wakes up for its own trick
    page.locator(PIP).click()
    expect(page.locator(f"{HEAD} .pip-spot")).to_have_css("opacity", "1")
    states = page.eval_on_selector_all(f"{PIP} *", "all => all.map(n => getComputedStyle(n).animationPlayState)")
    assert set(states) == {"running"}
    page.locator(PANEL_PIP).click()
    page.held.release()
    expect(page.locator(PANEL_PIP)).to_have_count(0, timeout=10000)
    expect(page.locator(".pip-fx")).to_have_count(0)                       # its bubble went with it


# -- the tricks ------------------------------------------------------------------------------------------------------

def test_tricks_and_lines_never_repeat_twice_running(opened):
    page = opened()
    got = apart(page, 150)
    tricks, lines = [a for a, _ in got], [said for _, said in got]
    assert all(a != b for a, b in itertools.pairwise(tricks)), tricks
    assert all(a != b for a, b in itertools.pairwise(lines))
    every = set(page.evaluate("PIP_TRICKS"))
    assert len(every) >= 8 and every <= set(tricks), every - set(tricks)
    assert len(set(lines)) >= 12
    assert page.locator(".pip-fx").count() == 1 and page.locator(f"{PIP} svg > g .px, {PIP} svg .px").count() == 1


def test_quick_clicks_go_from_a_giggle_to_dizzy_to_back_to_work(opened):
    page = opened()
    page.evaluate("pipRandom = () => .5")                                  # no surprise party in this one
    got = burst(page, 9)
    tricks = [a for a, _ in got]
    assert tricks[2:] == ["giggle", "giggle", "dizzy", "dizzy", "grumpy", "grumpy", "grumpy"], tricks
    assert not {"giggle", "dizzy", "grumpy"} & set(tricks[:2])
    assert got[2][1] != got[3][1] and got[6][1] != got[7][1]
    assert "back to work" in got[6][1] + got[7][1]
    # after a pause it is a plain trick again
    assert apart(page, 1)[0][0] in page.evaluate("PIP_TRICKS")


def test_slow_clicks_never_escalate(opened):
    page = opened(clock=True)
    for _ in range(6):
        page.locator(PIP).click()
        assert act(page) not in ("giggle", "dizzy", "grumpy")
        page.clock.run_for(1500)


def test_now_and_then_there_is_a_party_hat_but_not_twice_running(opened):
    page = opened(reduced_motion="no-preference")
    page.evaluate("pipRandom = () => 0")
    got = [a for a, _ in apart(page, 4)]
    assert got[0] == "party" and got[2] == "party" and "party" not in (got[1], got[3]), got
    apart(page, 1)
    expect(page.locator(f"{PIP} .px-hat")).to_have_count(1)
    assert page.locator(".pip-fx .pip-confetti").count() >= 20


# every act on every pose: which of them drew nothing
DRESS_ALL_JS = """() => Object.keys(PIP_MOODS).flatMap(mood => Object.keys(PIP_ACTS).map(act => {
  const b = pipButton(mood, 80);
  b.dataset.trick = act;
  pipDress(b);
  return b.querySelectorAll('.px *').length ? null : `${mood} ${act}`;
})).filter(Boolean)"""
# a sheet of every act on one pose, each held in the middle of its move
SHEET_JS = """() => {
  const grid = document.createElement('div');
  grid.style.cssText = 'position:fixed;inset:0;z-index:2000;display:grid;grid-template-columns:repeat(5,1fr);' +
    'align-content:start;gap:8px;padding:20px;background:var(--bg)';
  for (const act of Object.keys(PIP_ACTS)) {
    const cell = document.createElement('div'), b = pipButton('waving', 128), name = document.createElement('b');
    cell.style.cssText = 'display:grid;justify-items:center;gap:6px;padding:24px 0 8px;color:var(--text)';
    name.textContent = act;
    b.dataset.trick = act;
    pipDress(b);
    cell.append(b, name);
    grid.append(cell);
  }
  document.body.append(grid);
  for (const a of document.getAnimations()) { a.pause(); a.currentTime = 520; }
  return grid.children.length;
}"""


def test_every_act_dresses_every_pose(opened):
    page = opened(viewport={"width": 900, "height": 640}, reduced_motion="no-preference")
    assert page.evaluate(DRESS_ALL_JS) == []
    assert page.evaluate(SHEET_JS) == page.evaluate("Object.keys(PIP_ACTS).length")
    snap(page, "pip-tricks-sheet")


# -- it lies over the page -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, options", [THEMES[0], ("wide", {"viewport": {"width": 1920, "height": 1000}}),
                                           ("narrow", {"viewport": {"width": 900, "height": 700}})])
def test_nothing_moves_and_the_bubble_covers_no_control(opened, name, options):
    page = opened(**{**LOOK, **options}, reduced_motion="no-preference")
    page.evaluate("pipRandom = () => .5")
    settle(page)
    before = page.evaluate(LAYOUT_JS)
    for trick in [*page.evaluate("PIP_TRICKS"), "giggle", "dizzy", "grumpy", "party"]:
        play(page, trick)
        assert act(page) == trick
        page.wait_for_timeout(200)  # mid-trick
        assert page.evaluate(LAYOUT_JS) == before, trick
        got = page.evaluate(BUBBLE_JS)
        assert got == {"inside": True, "over": [], "takesClicks": False}, (trick, got)
        if trick in ("peekaboo", "flap", "dizzy", "party", "grumpy"):
            page.wait_for_timeout(350)
            snap(page, f"pip-trick-{trick}-{name}")
    assert page.evaluate(LAYOUT_JS) == before


# (every loose bit's path from Pip's middle: where it starts and how far it goes)
BITS_JS = """() => [...document.querySelectorAll('.pip-fx .pip-bit')].map(b => ({ x: parseFloat(b.style.left),
  y: parseFloat(b.style.top), dx: parseFloat(b.style.getPropertyValue('--dx')) }))"""


@pytest.mark.parametrize("name, options", [THEMES[0], ("full", {"viewport": {"width": 2560, "height": 1200}})])
def test_a_headers_pip_at_the_top_right_opens_leftward_and_downward(opened, name, options):
    page = opened(**{**LOOK, **options}, reduced_motion="no-preference")
    if name == "full":
        page.evaluate("document.documentElement.dataset.width = 'full'")
    settle(page)
    pip = page.locator(PIP).bounding_box()
    assert pip["x"] > page.viewport_size["width"] * .75
    for trick in [*page.evaluate("PIP_TRICKS"), "giggle", "dizzy", "grumpy", "party"]:
        play(page, trick)
        bubble = page.eval_on_selector(BUBBLE, """b => [b.dataset.side, b.offsetLeft, b.offsetTop, b.offsetWidth,
          b.offsetHeight, document.documentElement.clientWidth]""")
        side, left, top, wide, tall, window_wide = bubble
        assert side in ("left", "below"), (trick, bubble)
        assert left >= 8 and top >= 8 and left + wide <= window_wide - 8, (trick, bubble)
        assert left + wide <= pip["x"] + pip["width"] + 1, (trick, bubble)            # never off past Pip's right
        if side == "left":
            assert top + tall <= pip["y"] + 49, (trick, bubble)                       # clear of the button under it
        for bit in page.evaluate(BITS_JS):
            assert bit["dx"] < 0 and bit["x"] + bit["dx"] >= 0, (trick, bit)          # thrown leftward, in the window
    play(page, "confetti")
    page.wait_for_timeout(500)
    snap(page, f"pip-trick-corner-{name}")


def test_the_empty_queues_tricks_are_not_cut_off_and_move_nothing(opened):
    page = opened("queue", **LOOK, reduced_motion="no-preference")
    empty = "main .empty.lively button.pip-btn"
    settle(page)
    before = page.evaluate(LAYOUT_JS)
    play(page, "party", empty)
    page.wait_for_timeout(500)
    snap(page, "pip-trick-queue")
    assert page.evaluate(LAYOUT_JS) == before
    got = page.evaluate(BUBBLE_JS)
    assert got["inside"] and got["over"] == [], got


def test_the_bubble_and_the_pose_go_by_themselves(opened):
    page = opened(clock=True)
    page.locator(PIP).click()
    expect(page.locator(BUBBLE)).to_have_count(1)
    page.clock.run_for(2000)
    expect(page.locator(BUBBLE)).to_have_count(1)
    page.clock.run_for(3000)
    expect(page.locator(".pip-fx")).to_have_count(0)
    assert act(page) is None
    expect(page.locator(f"{PIP} .px, {PIP} .px-no-eyes, {PIP} .px-no-mouth")).to_have_count(0)


def test_esc_clears_it_at_once(opened):
    page = opened()
    page.locator(PIP).click()
    page.keyboard.press("Escape")
    expect(page.locator(".pip-fx")).to_have_count(0)
    assert act(page) is None


def test_it_leaves_with_the_tab(opened):
    page = opened()
    page.locator(PIP).click()
    page.locator('#tabs button[data-tab="queue"]').click()
    expect(page.locator(".pip-fx")).to_have_count(0)


def test_a_new_mood_keeps_the_button_its_focus_and_its_trick(opened):
    page = opened()
    page.locator(PIP).focus()
    page.keyboard.press("Enter")
    same = page.eval_on_selector(PIP, """b => {
      const head = b.closest('.pagehead');
      head.pipSay({ total: 0, shown: 0, had: 3 });
      const kept = head.querySelector('button.pip-btn') === b;
      return [kept, document.activeElement === b, b.firstElementChild.dataset.mood, b.querySelectorAll('.px').length];
    }""")
    assert same == [True, True, "celebrating", 1]


# -- keyboard, less motion, hidden -----------------------------------------------------------------------------------

def test_the_keyboard_reaches_pip_and_enter_and_space_play(opened):
    page = opened()
    page.locator('#tabs button[data-tab="today"]').focus()
    for _ in range(40):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.classList.contains('pip-btn')"):
            break
    else:
        pytest.fail("Tab never reached Pip")
    expect(page.locator(PIP)).to_have_css("outline-style", "solid")
    page.keyboard.press("Enter")
    first = line(page)
    assert act(page)
    page.evaluate("pipTricks.at = -Infinity")
    page.keyboard.press("Space")
    assert line(page) != first
    expect(page.locator("#announcer")).to_have_text(line(page))


def test_reduced_motion_changes_the_face_and_says_the_line_and_nothing_moves(opened):
    page = opened(reduced_motion="reduce")
    for trick in [*page.evaluate("PIP_TRICKS"), "giggle", "dizzy", "grumpy", "party"]:
        play(page, trick)
        expect(page.locator(f"{PIP} svg .px")).to_have_count(1)
        assert page.eval_on_selector(f"{PIP} svg .px", "g => g.childElementCount") > 0, trick
        expect(page.locator(f"{PIP} .px-peek-l, {PIP} .px-flap-l, .pip-bit")).to_have_count(0)  # nothing in the way
        assert page.evaluate(MOVING_JS) == 0, trick
        expect(page.locator(BUBBLE)).to_be_visible()
    play(page, "peekaboo")
    snap(page, "pip-trick-reduced")


def test_the_eyes_follow_the_pointer_a_little(opened):
    page = opened(reduced_motion="no-preference")
    b = page.locator(PIP).bounding_box()
    page.mouse.move(b["x"] + b["width"] - 2, b["y"] + b["height"] / 2)
    look = "e => parseFloat(e.style.getPropertyValue('--look-x') || '0')"
    right = page.eval_on_selector(f"{PIP} svg", look)
    assert 0 < right <= 2.5
    page.mouse.move(b["x"] + 2, b["y"] + b["height"] / 2)
    assert -2.5 <= page.eval_on_selector(f"{PIP} svg", look) < 0
    page.mouse.move(b["x"] + 600, b["y"] + 600)
    assert page.eval_on_selector(f"{PIP} svg", look) == 0
    still = opened(reduced_motion="reduce")
    b = still.locator(PIP).bounding_box()
    still.mouse.move(b["x"] + b["width"] - 2, b["y"] + 10)
    assert still.eval_on_selector(f"{PIP} svg", look) == 0


def test_hiding_the_mascot_hides_every_bit_of_it(opened):
    page = opened()
    page.locator(PIP).click()
    page.evaluate("applyDisplay({ mascot: false })")
    expect(page.locator("button.pip-btn:visible, .pip-fx:visible")).to_have_count(0)
    expect(page.locator(".pip-fx")).to_have_count(0)
    page.eval_on_selector(PIP, "b => b.click()")                           # not even a script's click
    expect(page.locator(".pip-fx")).to_have_count(0)
    page.locator('#tabs button[data-tab="queue"]').click()
    expect(page.locator("main .empty.lively h2")).to_be_visible()
    expect(page.locator("button.pip-btn:visible")).to_have_count(0)


def test_a_trick_sends_nothing_and_saves_nothing(opened):
    page = opened(reduced_motion="no-preference")
    page.wait_for_timeout(500)
    sent = []
    page.on("request", lambda r: sent.append(r.url))
    stored = "() => JSON.stringify(Object.entries(localStorage).sort())"
    kept = page.evaluate(stored)
    page.locator(PIP).click()
    apart(page, 12)
    burst(page, 8)
    page.wait_for_timeout(500)
    assert sent == [] and page.evaluate(stored) == kept


def test_pip_takes_turns_with_a_prop_and_a_click_plays_with_it(opened):
    page = opened(reduced_motion="no-preference")
    pose = page.evaluate("""() => {
      remember('pip.turn.waiting', '1');                   // the next visit's turn: the first pose with a prop
      pipTurns.clear();
      const b = pipButton('waiting', 120);
      b.id = 'propped';
      document.querySelector('main').prepend(b);
      return [b.firstElementChild.dataset.mood, b.firstElementChild.dataset.anchor];
    }""")
    assert pose == ["watering", "waiting"]
    page.eval_on_selector("#propped", "b => { pipTricks.at = -Infinity; pipTricks.last = null; b.click(); }")
    expect(page.locator("#propped")).to_have_attribute("data-trick", "play")
    expect(page.locator("#propped svg.mascot[data-play]")).to_have_count(1)
    assert line(page) in page.evaluate("PIP_MOODS.watering.lines")
    page.eval_on_selector("#propped", "b => { pipTricks.at = -Infinity; b.click(); }")  # then a trick, not the prop
    assert act(page, "#propped") not in (None, "play")
    expect(page.locator("#propped svg.mascot[data-play]")).to_have_count(0)
