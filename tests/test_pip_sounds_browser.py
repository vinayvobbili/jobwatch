"""Pip's sounds in a real browser (headless Chromium through Playwright), on a stand-in audio context that writes down
what the page sets up (tests/fake_audio.py): nothing is made until Pip is clicked, every act has its own short and quiet
sound, quick clicks cut the one before, and the speaker in Pip's bubble or Settings mutes it for good. A hidden mascot
is silent. Skipped where Playwright or its browser isn't installed. How they sound is for ears, not for these."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_pip_browser's do)

import pytest

from .fake_audio import CONTEXT
from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import snap
from .test_pip_tricks_browser import HEAD, LOOK, PIP, THEMES, burst, play

expect = sync_api.expect
MUTE = f"{HEAD} button.pip-mute"


@pytest.fixture
def opened(browser, server, jobs):
    pages = []

    def open_(tab="today", **options):
        ctx = browser.new_context(**{**LOOK, **options})
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.add_init_script(CONTEXT)
        page.goto(f"http://127.0.0.1:{server}/#{tab}")
        expect(page.locator(f"{HEAD}:not([data-state=loading])")).to_have_count(1, timeout=10000)
        page.wait_for_load_state("networkidle")
        pages.append((page, ctx))
        return page

    yield open_
    for page, ctx in pages:
        assert page.errors == []
        assert_no_object_text(page)
        page.close()
        ctx.close()


def tones(page) -> int:
    return page.evaluate("__audio.tones.length")


ROLLED_OUT_JS = """s => {
  const say = document.querySelector(s).closest(".pip-say");
  return say.hasAttribute("data-open") && say.getAnimations({ subtree: true }).every(a => a.playState !== "running");
}"""


def press_speaker(page):
    """Hover Pip and press the speaker once the bubble has rolled out. Clicked while it still moves, Playwright retries
    with other scroll positions, one of which puts the speaker under the sticky header: the pointer leaves Pip, the
    bubble shuts and the click never lands."""
    page.locator(PIP).hover()
    page.wait_for_function(ROLLED_OUT_JS, arg=MUTE)
    page.locator(MUTE).click()


def test_nothing_makes_a_sound_until_pip_is_clicked(opened):
    page = opened()
    page.locator(f"{HEAD} h1").click()
    page.locator(PIP).hover()
    assert page.evaluate("[__audio.contexts, __audio.tones.length]") == [0, 0]
    page.locator(PIP).click()
    assert page.evaluate("__audio.contexts") == 1 and page.evaluate("__audio.resumed") == 1 and tones(page) > 0
    page.locator(PIP).click()
    assert page.evaluate("__audio.contexts") == 1                                   # one context for the visit


# The act's sound, scheduled on a fresh context: how long it lasts, how loud and how high it gets, and the way out.
SCHEDULED_JS = """act => {
  const ctx = new AudioContext(), before = [__audio.tones.length, __audio.gains.length, __audio.filters.length];
  const got = pipSchedule(ctx, act, 100);
  const tones = __audio.tones.slice(before[0]), warm = __audio.filters[before[2]];
  const notes = tones.filter(t => t.to.length && t.to[0].gain);
  const heard = notes.filter(t => t.to[0].to[0] === got.out);
  const pitch = heard.flatMap(t => t.frequency.events.map(e => e[1]));
  const loud = heard.flatMap(t => t.to[0].gain.events.map(e => e[1]));
  return { lasts: got.end - 100, starts: Math.min(...tones.flatMap(t => t.starts)), notes: heard.length,
    all_stop: tones.every(t => t.stops.length === 1), low: Math.min(...pitch), high: Math.max(...pitch),
    loud: Math.max(...loud), first: heard.every(t => t.to[0].gain.events[0][1] === 0), master: got.out.gain.value,
    path: got.out.to[0] === warm && warm.to[0] === ctx.destination, cut: warm.frequency.value,
    shape: JSON.stringify(heard.map(t => [t.type, t.frequency.events])) };
}"""


def test_every_trick_has_its_own_short_soft_sound(opened):
    page = opened()
    acts = page.evaluate("Object.keys(PIP_ACTS)")
    assert len(acts) >= 13 and sorted(acts) == sorted(page.evaluate("Object.keys(PIP_SOUNDS)"))
    shapes = {}
    for act in acts:
        got = page.evaluate(SCHEDULED_JS, act)
        assert got["notes"] >= 1 and got["all_stop"] and got["starts"] >= 100, act
        assert got["lasts"] < 1, (act, got["lasts"])
        assert 150 <= got["low"] and got["high"] <= 2000, (act, got)                  # nothing shrill, nothing booming
        assert got["loud"] <= 1 and got["master"] <= .2 and got["first"], (act, got)  # quiet, from silence
        assert got["path"] and got["cut"] <= 4000, (act, got)                         # through the warm filter
        shapes[act] = got["shape"]
    assert len(set(shapes.values())) == len(acts)


@pytest.mark.parametrize("trick", ["hop", "giggle", "dizzy", "grumpy", "party"])
def test_a_click_plays_the_sound_of_the_trick_it_does(opened, trick):
    page = opened()
    play(page, trick)
    notes = page.evaluate("__audio.tones.filter(t => t.to.length && t.to[0].gain && t.to[0].to[0].gain).length")
    assert notes == page.evaluate("t => PIP_SOUNDS[t].length", trick)


def test_quick_clicks_never_pile_into_noise(opened):
    page = opened()
    burst(page, 6)
    outs = page.evaluate("""() => __audio.gains.filter(g => g.to[0] && __audio.filters.includes(g.to[0]))
      .map(g => g.gain.events.some(e => e[0] === 'target' && e[1] === 0))""")
    assert outs == [True] * 5 + [False]                                              # only the last one still sounds
    page.keyboard.press("Escape")                                                    # and it goes with its bubble
    assert page.evaluate("__audio.filters.length") == 6
    assert page.evaluate("""() => __audio.gains.filter(g => g.to[0] && __audio.filters.includes(g.to[0]))
      .every(g => g.gain.events.some(e => e[0] === 'target'))""")


def test_the_keyboard_plays_it_too(opened):
    page = opened()
    page.locator(PIP).focus()
    page.keyboard.press("Enter")
    assert tones(page) > 0


def test_the_speaker_in_the_bubble_mutes_pip_and_it_is_remembered(opened):
    page = opened()
    mute = page.locator(MUTE)
    expect(mute).to_have_attribute("aria-pressed", "true")
    page.locator(PIP).hover()                                                       # the bubble rolls out
    expect(mute).to_have_accessible_name("Pip's sounds")
    press_speaker(page)
    expect(mute).to_have_attribute("aria-pressed", "false")
    expect(mute).to_have_attribute("title", "Pip is muted: click for sounds")
    page.locator(PIP).click()
    expect(page.locator(".pip-fx .pip-pop")).to_have_count(1)                       # the trick plays on, silently
    assert page.evaluate("[__audio.contexts, __audio.tones.length]") == [0, 0]
    page.reload()
    expect(page.locator(MUTE)).to_have_attribute("aria-pressed", "false")
    page.locator(PIP).click()
    assert tones(page) == 0
    page.keyboard.press("Escape")
    page.locator(MUTE).focus()
    page.keyboard.press("Space")
    expect(page.locator(MUTE)).to_have_attribute("aria-pressed", "true")
    page.locator(PIP).click()
    assert tones(page) > 0


@pytest.mark.parametrize("name, look", THEMES)
def test_settings_mute_it_beside_the_mascot_setting(opened, name, look):
    page = opened("settings", **look)
    page.locator("#set-tab-today").click()
    field = page.locator("#set-display .sounds-ctl")
    expect(field).to_be_visible()
    expect(field.locator("button.on")).to_have_text("On")
    field.get_by_role("button", name="Off").click()
    expect(page.locator(MUTE)).to_have_attribute("aria-pressed", "false")
    assert page.evaluate("localStorage.getItem('jobwatch.sounds')") == "off"
    page.locator(PIP).click()
    assert tones(page) == 0
    page.keyboard.press("Escape")
    page.evaluate("window.scrollTo(0, 0)")                       # out from under the sticky header, which takes clicks
    page.mouse.move(0, 400)
    press_speaker(page)                                                              # the bubble's speaker says it too
    expect(field.locator("button.on")).to_have_text("On")
    field.scroll_into_view_if_needed()
    snap(page, f"pip-sounds-settings-{name}")


@pytest.mark.parametrize("lasts", ["1.5s", "1.7s"])  # without the wait, both fail the way CI did
def test_the_speaker_is_pressed_only_once_a_slow_bubble_has_rolled_out(opened, lasts):
    """A busy runner draws the roll-out over many frames; here it is made slow on purpose."""
    page = opened("settings")
    page.locator("#set-tab-today").click()
    page.add_style_tag(content=f".pip-head .pip-say[data-open] {{ transition: transform {lasts} linear, visibility 0s"
                               " !important; }")
    press_speaker(page)
    expect(page.locator(MUTE)).to_have_attribute("aria-pressed", "false")


def test_a_hidden_mascot_makes_no_sound(opened):
    page = opened()
    page.evaluate("document.documentElement.dataset.mascot = 'off'")
    page.eval_on_selector(PIP, "b => b.click()")
    expect(page.locator(MUTE)).to_be_hidden()
    assert page.evaluate("[__audio.contexts, __audio.tones.length]") == [0, 0]


def test_a_browser_without_web_audio_still_does_the_tricks(opened):
    page = opened()
    page.evaluate("window.AudioContext = window.webkitAudioContext = undefined")
    page.locator(PIP).click()
    expect(page.locator(".pip-fx .pip-pop")).to_have_count(1)
