"""The loading panel on Today in a real browser (headless Chromium through Playwright): while the first list is held
back a centered panel shows a progress bar and "elapsed / expected seconds", a job-hunt tip or word of encouragement
that changes every 10 seconds (never the same one twice running; the tip is the panel's focal point and the look is
restrained: a plain panel, an icon in a soft circle, large text with one semi-bold key phrase, both in one accent per
tip, a fixed height, readable in both themes, no gradient or side border), a sliding bar
and "Still working, N s" once past the expected time, and goes the moment the cards are drawn (the list; the second
call that adds each one's pay and advice fills in behind it), keeping that load's seconds as the next visit's
estimate. It works with storage blocked, in the dark theme, with reduced motion and at a narrow width. The page's
clock is Playwright's fake one (the seconds move when the test moves them); the list call is held by keeping its route.
The data is made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_progressive_browser's do)

import itertools
import os
import re
from pathlib import Path

import pytest

from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_progressive_browser import Held

expect = sync_api.expect
PANEL = "main .wait-screen"
KEY = "jobwatch.today-first-load"


# In the page: how many animations that will end (not the sliding bar, which never does) are still running.
RUNNING_ANIMATIONS_JS = """() => document.getAnimations().filter(
  a => a.playState === 'running' && Number.isFinite(a.effect.getComputedTiming().endTime)).length"""


@pytest.fixture
def slow_today(browser, server, jobs):
    """Opens Today with its list held back, on a fake clock: slow_today(seed=8, context=…, **context options).
    `seed` is the seconds the last first load took, as the page keeps them. Returns the page, with `.held`."""
    opened = []

    def open_(seed=None, context=None, blocked=False, hold_extra=False, **options):
        ctx = context or browser.new_context(**options)
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.clock.install()
        if blocked:  # as in a private window: every read and write of the storage throws
            page.add_init_script("Storage.prototype.getItem = Storage.prototype.setItem = () => { throw Error('x') }")
        if seed is not None:
            page.add_init_script(f"if (!localStorage.getItem('{KEY}')) localStorage.setItem('{KEY}', '{seed}')")
        page.held = Held(page, "part=list")
        page.held_extra = Held(page, "part=extra") if hold_extra else None  # the second call, held when a test says so
        page.goto(f"http://127.0.0.1:{server}/#today")
        page.held.seen(page)
        page.wait_for_function(f"({RUNNING_ANIMATIONS_JS})() === 0")  # the fade-ins run in real time: let them end
        opened.append((page, ctx))
        return page

    yield open_
    for page, _ in opened:
        page.held.release()
        if page.held_extra:
            page.held_extra.release()
        assert_no_object_text(page)
        page.close()
    for _, ctx in opened:
        ctx.close()


def snap(page, name):
    """With JOBWATCH_SHOTS=<folder> set, the page is saved there as <name>.png, for looking at the panel."""
    if folder := os.environ.get("JOBWATCH_SHOTS"):
        page.wait_for_timeout(700)  # the panel's fade-in is a CSS animation, which the fake clock doesn't move
        page.screenshot(path=str(Path(folder) / f"{name}.png"))


def seconds_shown(page):
    return int(re.match(r"(\d+) /", page.locator(f"{PANEL} .wait-count").inner_text()).group(1))


def counting(page, expected):
    """The panel's count reads "N / <expected> seconds"."""
    expect(page.locator(f"{PANEL} .wait-count")).to_have_text(re.compile(rf"^\d+ / {expected} seconds$"))


TIP_TEXTS = "WAIT_LINES.map(t => t.text)"


LABELS = {"hunt": "Job hunt tip", "usage": "Jobwatch usage tip"}   # what the small label above each tip says, by kind


def line_now(page):
    """The tip's sentence (not its label)."""
    return page.locator(f"{PANEL} .wait-line .wait-text").inner_text()


def label_now(page):
    """The small label above the tip, as written (it is shown in capitals by CSS)."""
    return page.locator(f"{PANEL} .wait-line .wait-kind").text_content()


# In the page: puts each accent's tip on the panel in turn and returns {accent: [contrast of the key phrase on the
# panel, contrast of the icon on its soft circle]} (WCAG ratios; colours are painted on a canvas pixel to read them).
ACCENT_CONTRAST_JS = """() => {
  const px = c => {
    const k = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    k.fillStyle = '#000'; k.fillStyle = c; k.fillRect(0, 0, 1, 1);
    return [...k.getImageData(0, 0, 1, 1).data].slice(0, 3);
  };
  const lum = c => {
    const [r, g, b] = c.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * r + .7152 * g + .0722 * b;
  };
  const contrast = (fg, bg) => {
    const [a, b] = [lum(px(fg)), lum(px(bg))];
    return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
  };
  const line = document.querySelector('main .wait-screen .wait-line'), out = {};
  const panel = getComputedStyle(document.querySelector('main .wait-screen')).getPropertyValue('--panel-solid');
  for (const accent of WAIT_ACCENTS) {
    line.dataset.accent = accent;
    line.replaceChildren(...waitTip(WAIT_LINES.find(t => t.accent === accent)));
    const tip = getComputedStyle(line).getPropertyValue('--tip');
    const ico = getComputedStyle(line.querySelector('.wait-ico'));
    const phrase = getComputedStyle(line.querySelector('strong')).color;
    out[accent] = [contrast(phrase, panel), contrast(ico.color, `color-mix(in srgb, ${tip} 12%, ${panel})`)];
  }
  return out;
}"""


def style_of(page, selector, prop):
    return page.eval_on_selector(selector, f"e => getComputedStyle(e).{prop}")


def rgb(page, selector, prop):
    return [int(n) for n in re.findall(r"\d+", style_of(page, selector, prop))[:3]]


def test_the_panel_shows_elapsed_over_expected_seconds_with_a_line_under_the_bar(slow_today):
    page = slow_today()
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()
    counting(page, 30)                                                  # 30: the first visit's default
    assert page.locator(f"{PANEL} .wait-bar").get_attribute("role") == "progressbar"
    assert line_now(page) in page.evaluate(TIP_TEXTS)                   # a line at once
    assert page.locator("main .skel-card").count() >= 3                 # the placeholders stay beneath
    page.clock.run_for(8000)
    assert seconds_shown(page) >= 10
    assert page.errors == []


def test_the_line_changes_every_10_seconds_and_never_repeats_itself(slow_today):
    page = slow_today(seed=300)
    page.clock.run_for(1500)
    seen = [line_now(page)]
    page.clock.run_for(6000)
    assert line_now(page) == seen[0]                                    # not yet
    for _ in range(6):
        page.clock.run_for(10000)
        seen.append(line_now(page))
    assert all(a != b for a, b in itertools.pairwise(seen)), seen
    assert set(seen) <= set(page.evaluate(TIP_TEXTS))


def test_the_job_hunt_tips_are_short_encouragement_not_jokes_each_with_an_icon_and_an_accent(slow_today):
    page = slow_today()
    every = page.evaluate("WAIT_LINES")
    tips = [t for t in every if t["kind"] == "hunt"]
    lines = [t["text"] for t in tips]
    assert 25 <= len(tips) <= 30 and len(set(lines)) == len(lines)
    assert all(len(line) <= 100 and line.endswith((".", "!")) for line in lines), lines
    for line in ("Tailor the headline, not the whole resume.", "A referral beats ten cold applications.",
                 "Ask every interviewer one question you really want answered."):
        assert line in lines
    assert not [line for line in lines if re.search(r"\b(joke|bar|SQL|git|debug|deploy|sprint|cache)\b", line, re.I)]
    icons, accents = page.evaluate("[Object.keys(ICONS), WAIT_ACCENTS]")
    assert all(t["icon"] in icons and t["accent"] in accents for t in tips), tips
    assert all(t["text"].count(t["em"]) == 1 and 0 < len(t["em"]) < len(t["text"]) for t in tips), tips  # a key phrase
    assert {t["accent"] for t in tips} == set(accents) and len({t["icon"] for t in tips}) >= 20           # varied
    assert any("—" in line for line in lines) and any(line.endswith("!") for line in lines)     # lively...
    assert sum(line.endswith("!") for line in lines) <= len(lines) // 2                              # ...not shouty


# In the page: a long run of picks with nextWaitLine, as [kind of each, whether any repeated the one before it].
MIX_JS = """n => {
  const mix = { run: 0, gap: 2 }, kinds = [];
  let prev = -1, repeats = 0;
  for (let i = 0; i < n; i++) {
    const at = nextWaitLine(prev, mix);
    if (at === prev) repeats++;
    kinds.push(WAIT_LINES[at].kind); prev = at;
  }
  return [kinds, repeats];
}"""


def test_usage_tips_come_one_for_every_two_or_three_job_hunt_tips_and_never_repeat_back_to_back(slow_today):
    page = slow_today()
    kinds, repeats = page.evaluate(MIX_JS, 3000)
    assert repeats == 0
    assert set(kinds) == {"hunt", "usage"}
    assert 0.25 <= kinds.count("usage") / len(kinds) <= 0.34            # about one in 3.5
    runs = "".join("u" if k == "usage" else "h" for k in kinds).split("u")[1:-1]
    assert runs and all(2 <= len(run) <= 3 for run in runs), set(map(len, runs))    # two or three job-hunt tips between


def test_a_new_panel_never_opens_on_the_tip_the_last_one_showed(slow_today):
    page = slow_today()
    assert page.evaluate("""() => {
      const mix = { run: 0, gap: 2 };
      for (let last = 0; last < WAIT_LINES.length; last++) {
        for (let i = 0; i < 60; i++) {
          mix.run = i % 4; mix.gap = 2 + (i % 2);
          if (nextWaitLine(last, mix) === last) return last;
        }
      }
      return -1;
    }""") == -1


def test_the_panel_shows_both_kinds_of_tip_in_its_rotation_and_marks_the_kind(slow_today):
    page = slow_today(seed=900)
    page.clock.run_for(1500)
    seen = []
    for _ in range(30):
        kind = page.locator(f"{PANEL} .wait-line").get_attribute("data-kind")
        assert label_now(page) == LABELS[kind], (kind, label_now(page))     # the label always matches the tip's kind
        seen.append((kind, line_now(page)))
        page.clock.run_for(10000)
    kinds = [k for k, _ in seen]
    assert set(kinds) == {"hunt", "usage"} and kinds.count("usage") >= 5
    assert all(a != b for a, b in itertools.pairwise([text for _, text in seen]))
    by_kind = {t["text"]: t["kind"] for t in page.evaluate("WAIT_LINES")}
    assert all(by_kind[text] == kind for kind, text in seen), seen


def test_the_tip_is_the_focal_point_with_an_icon_a_semi_bold_key_phrase_and_room_that_does_not_jump(slow_today):
    page = slow_today(seed=300)
    page.clock.run_for(1500)
    tip = f"{PANEL} .wait-line"
    expect(page.locator(f"{tip} .wait-ico svg")).to_have_count(1)       # the icon
    key = page.locator(f"{tip} strong")
    expect(key).to_have_count(1)                                        # the key phrase
    assert key.inner_text() in line_now(page) and int(style_of(page, f"{tip} strong", "fontWeight")) >= 600
    size = lambda sel: float(style_of(page, sel, "fontSize")[:-2])      # noqa: E731
    assert size(f"{tip} .wait-text") >= size(f"{PANEL} .wait-count") * 1.3      # clearly bigger than "N / M seconds"
    assert 1.15 <= size(f"{tip} .wait-text") / size("body") <= 1.35     # a comfortable large size
    assert 24 <= page.eval_on_selector(f"{tip} .wait-ico svg", "e => e.getBoundingClientRect().width") <= 28
    above_bar = "e => e.querySelector('.wait-line').compareDocumentPosition(e.querySelector('.wait-bar')) & 4"
    assert page.locator(PANEL).evaluate(above_bar)                      # the tip sits above the bar
    heights, accents = set(), set()
    for _ in range(8):
        heights.add(round(page.locator(tip).bounding_box()["height"]))
        accents.add(page.locator(tip).get_attribute("data-accent"))
        page.clock.run_for(10000)
    assert len(heights) == 1, heights                                   # the panel never jumps between tips
    assert len(accents) >= 3                                            # the accent changes from tip to tip


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_each_accent_reads_on_the_panel_in_both_themes(slow_today, scheme):
    page = slow_today(color_scheme=scheme)
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()
    for accent, (phrase, badge) in page.evaluate(ACCENT_CONTRAST_JS).items():
        assert phrase >= 4.5, (scheme, accent, "key phrase", phrase)    # text: WCAG AA
        assert badge >= 3, (scheme, accent, "icon", badge)              # a graphic: 3 to 1


LABEL_SHOWN_JS = """kind => {
  const line = document.querySelector('main .wait-screen .wait-line'), tip = WAIT_LINES.find(t => t.kind === kind);
  line.dataset.accent = tip.accent; line.dataset.kind = tip.kind;
  line.replaceChildren(...waitTip(tip));
}"""


@pytest.mark.parametrize("kind", ["hunt", "usage"])
def test_the_label_names_the_kind_of_tip_in_the_one_map_never_in_the_tips_text(slow_today, kind):
    page = slow_today(seed=300)
    page.clock.run_for(1500)
    page.evaluate(LABEL_SHOWN_JS, kind)
    assert label_now(page) == LABELS[kind]
    assert page.evaluate("KIND_LABEL") == LABELS                        # one map, easy to extend
    assert page.evaluate("WAIT_LINES.every(t => t.kind in KIND_LABEL && !t.text.includes(KIND_LABEL[t.kind]))")
    assert LABELS[kind] not in line_now(page)                           # the sentence is just the tip
    assert page.locator(f"{PANEL} .wait-line .wait-kind").count() == 1


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_label_is_small_muted_and_neutral_never_the_tips_accent(slow_today, scheme):
    page = slow_today(color_scheme=scheme, seed=300)
    page.clock.run_for(1500)
    tip, label, text = f"{PANEL} .wait-line", f"{PANEL} .wait-line .wait-kind", f"{PANEL} .wait-line .wait-text"
    size = lambda sel: float(style_of(page, sel, "fontSize")[:-2])      # noqa: E731
    for kind in LABELS:
        for accent in page.evaluate("WAIT_ACCENTS"):                    # whatever the accent, the label stays neutral
            page.evaluate(LABEL_SHOWN_JS, kind)
            page.evaluate(f"document.querySelector('{tip}').dataset.accent = '{accent}'")
            assert rgb(page, label, "color") == rgb(page, f"{PANEL} .wait-count", "color"), (kind, accent)   # --muted
            assert rgb(page, label, "color") != rgb(page, f"{PANEL} strong", "color"), (kind, accent)
            assert rgb(page, label, "color") != rgb(page, f"{PANEL} .wait-ico", "color"), (kind, accent)
    assert size(label) <= 12 and size(label) < size(text) * 0.7         # small: a caption, not a second headline
    assert style_of(page, label, "textTransform") == "uppercase"
    assert style_of(page, label, "backgroundColor") == CLEAR and style_of(page, label, "borderTopWidth") == "0px"
    assert "gradient" not in style_of(page, label, "backgroundImage")
    assert float(style_of(page, label, "letterSpacing")[:-2]) > 0


def test_the_label_sits_above_the_text_below_the_icon_and_is_read_first_as_a_phrase(slow_today):
    page = slow_today(seed=300)
    page.clock.run_for(1500)
    order = page.eval_on_selector(f"{PANEL} .wait-line", "e => [...e.children].map(c => c.className.split(' ')[0])")
    assert order == ["wait-ico", "wait-kind", "wait-text"], order        # the reading order is the screen reader's too
    icon, label, text = (page.locator(f"{PANEL} .wait-line .{c}").bounding_box() for c in order)
    assert icon["y"] + icon["height"] <= label["y"] < label["y"] + label["height"] <= text["y"]     # stacked
    centre = lambda b: b["x"] + b["width"] / 2                          # noqa: E731
    assert abs(centre(label) - centre(text)) <= 1                       # centred with the tip
    # "Job hunt tip: ..." for a screen reader: a colon is added after the label, and is not shown
    after = page.eval_on_selector(f"{PANEL} .wait-line .wait-kind", "e => { const s = getComputedStyle(e, '::after');"
                                  " return [s.content, s.position, s.width, s.height]; }")
    assert after == ['":"', "absolute", "1px", "1px"], after
    assert page.locator(f"{PANEL} .wait-line .wait-kind").get_attribute("aria-hidden") is None


# In the page: each tip in turn, how far the tip area's content (icon, label and text) spills over its top or bottom
# edge (zero or less: it fits), worst tip first.
TIP_FIT_JS = """() => {
  const line = document.querySelector('main .wait-screen .wait-line');
  return WAIT_LINES.map(tip => {
    line.dataset.accent = tip.accent; line.dataset.kind = tip.kind;
    line.replaceChildren(...waitTip(tip));
    const [ico, label, text] = ['.wait-ico', '.wait-kind', '.wait-text'].map(s => line.querySelector(s));
    const bottom = e => e.offsetTop + e.offsetHeight;
    if (bottom(ico) > label.offsetTop || bottom(label) > text.offsetTop) return [1, tip.text];   // overlapping
    return [Math.max(text.offsetTop + text.offsetHeight - line.clientHeight, -ico.offsetTop), tip.text];
  }).sort((a, b) => b[0] - a[0])[0];
}"""


@pytest.mark.parametrize("width, height", [(1280, 720), (390, 800), (320, 640)])
def test_every_tip_fits_the_fixed_height_and_the_panel_sits_clear_of_the_header(slow_today, width, height):
    page = slow_today(viewport={"width": width, "height": height})
    page.clock.run_for(2000)
    over, text = page.evaluate(TIP_FIT_JS)
    assert over <= 0, (width, over, text)                               # even the longest tip stays inside the area
    for scroll in (0, 300):                                             # at rest and scrolled under the header
        page.evaluate(f"scrollTo(0, {scroll})")
        panel, header = page.locator(PANEL).bounding_box(), page.locator("header").bounding_box()
        assert panel["y"] >= header["y"] + header["height"] + 12, (width, scroll, panel, header)   # room under bars
        assert panel["y"] + panel["height"] <= height, (width, scroll, panel)                       # all of it in view


BORDER_WIDTHS_JS = """e => { const s = getComputedStyle(e);
  return [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth, s.borderLeftWidth]; }"""
CLEAR = "rgba(0, 0, 0, 0)"


def test_the_panel_has_no_gradient_tint_side_border_or_highlight_a_color_dump_cannot_creep_back(slow_today):
    page = slow_today(seed=300)
    page.clock.run_for(1500)
    for accent in page.evaluate("WAIT_ACCENTS"):                        # whatever the tip's accent
        page.evaluate(f"""() => {{ const l = document.querySelector('main .wait-line'); l.dataset.accent = '{accent}';
          l.replaceChildren(...waitTip(WAIT_LINES.find(t => t.accent === '{accent}'))); }}""")
        for sel in (PANEL, f"{PANEL} .wait-line", f"{PANEL} .wait-ico", f"{PANEL} .wait-kind", f"{PANEL} .wait-text",
                    f"{PANEL} strong"):
            assert "gradient" not in style_of(page, sel, "backgroundImage"), (accent, sel)
            borders = page.eval_on_selector(sel, BORDER_WIDTHS_JS)
            assert len(set(borders)) == 1 and float(borders[0][:-2]) <= 1, (accent, sel, borders)  # no thick side edge
            assert "inset" not in style_of(page, sel, "boxShadow"), (accent, sel)                  # no inner highlight
        for sel in (f"{PANEL} .wait-line", f"{PANEL} .wait-ico", f"{PANEL} .wait-kind", f"{PANEL} strong"):
            assert style_of(page, sel, "borderTopWidth") == "0px", (accent, sel)    # only the panel has a border
        assert style_of(page, f"{PANEL} .wait-line", "backgroundColor") == CLEAR    # the tip sits on the panel
        assert style_of(page, f"{PANEL} strong", "backgroundColor") == CLEAR        # no marker behind the phrase
        assert style_of(page, f"{PANEL} .wait-fill", "backgroundImage") == "none"   # the bar is one flat indigo


def test_past_the_expected_time_the_bar_slides_and_says_still_working(slow_today):
    page = slow_today(seed=8)
    page.clock.run_for(3000)
    counting(page, 8)
    expect(page.locator(PANEL)).not_to_have_class(re.compile("indet"))
    page.clock.run_for(12000)
    expect(page.locator(PANEL)).to_have_class(re.compile("indet"))
    expect(page.locator(f"{PANEL} .wait-count")).to_have_text(re.compile(r"^Still working, \d+ s$"))
    assert page.locator(f"{PANEL} .wait-bar").get_attribute("aria-valuenow") is None   # indeterminate, not 100%
    assert style_of(page, f"{PANEL} .wait-fill", "animationName") == "wait-slide"


def test_the_panel_goes_when_the_cards_render_and_keeps_the_seconds_for_next_time(slow_today, browser):
    ctx = browser.new_context()
    first = slow_today(context=ctx)
    first.clock.run_for(12000)
    expect(first.locator(PANEL)).to_be_visible()
    first.held.release()
    expect(first.locator("main .card.job").first).to_be_visible(timeout=10000)
    assert first.locator(PANEL).count() == 0 and first.locator("main .skel-card").count() == 0
    kept = int(first.evaluate(f"localStorage.getItem('{KEY}')"))
    assert 12 <= kept <= 30                                             # the fake seconds it took
    second = slow_today(context=ctx)                                    # the next visit expects them
    second.clock.run_for(2000)
    counting(second, kept)


def test_the_panel_goes_with_the_cards_not_with_their_second_part(slow_today):
    """Today fills in two calls: the list draws the cards, the second brings each one's pay and advice and draws them
    again in place. The panel goes with the cards; the second call fills in behind it (test_progressive_extra_browser).
    """
    page = slow_today(hold_extra=True)
    page.clock.run_for(12000)
    page.held.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)         # gone the moment the cards are drawn
    page.held_extra.seen(page)                                          # the second call still held
    kept = int(page.evaluate(f"localStorage.getItem('{KEY}')"))
    assert 12 <= kept <= 30                                             # the list's seconds are the next estimate
    page.held_extra.release()
    page.wait_for_timeout(300)
    assert page.locator("main .card.job").count() >= 1 and page.locator(PANEL).count() == 0
    assert page.errors == []


def test_the_panel_goes_when_the_list_cannot_come(slow_today):
    page = slow_today()
    page.clock.run_for(3000)
    expect(page.locator(PANEL)).to_be_visible()
    page.held.fail("the list is down")
    expect(page.locator("main .part-error")).to_contain_text("today's jobs")
    expect(page.locator(PANEL)).to_have_count(0, timeout=10000)


def test_a_load_over_in_a_second_shows_no_panel(browser, server, jobs):
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server}/#today")
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    assert page.locator(PANEL).count() == 0
    page.close()


def test_the_page_works_with_storage_blocked(slow_today):
    page = slow_today(blocked=True)
    page.clock.run_for(2000)
    counting(page, 30)
    page.held.release()
    expect(page.locator("main .card.job").first).to_be_visible(timeout=10000)
    assert page.locator(PANEL).count() == 0


@pytest.mark.parametrize("scheme, dark", [("light", False), ("dark", True)])
def test_the_panel_reads_in_both_themes(slow_today, scheme, dark):
    page = slow_today(color_scheme=scheme)
    page.clock.run_for(2000)
    expect(page.locator(PANEL)).to_be_visible()
    snap(page, f"loading-{scheme}")
    ground, text = rgb(page, PANEL, "backgroundColor"), rgb(page, f"{PANEL} .wait-count", "color")
    assert (sum(ground) / 3 < 100) == dark
    assert (sum(text) / 3 > 150) == dark                                # light text on dark, dark on light


@pytest.mark.parametrize("width", [390, 320])
def test_the_panel_fits_a_narrow_screen(slow_today, width):
    page = slow_today(viewport={"width": width, "height": 800})
    page.clock.run_for(2000)
    snap(page, f"loading-{width}")
    box = page.locator(PANEL).bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= width, box
    assert page.evaluate("document.documentElement.scrollWidth") <= width


@pytest.mark.parametrize("accent", ["indigo", "amber", "green", "rose", "blue"])
@pytest.mark.parametrize("view, scheme, size", [("light", "light", (1280, 720)), ("dark", "dark", (1280, 720)),
                                                 ("390", "light", (390, 800))])
def test_a_picture_of_the_panel_in_each_accent(slow_today, accent, view, scheme, size):
    """JOBWATCH_SHOTS=<folder> saves loading-<view>-<accent>.png: the same panel with a tip of each accent."""
    page = slow_today(color_scheme=scheme, viewport={"width": size[0], "height": size[1]})
    page.clock.run_for(2000)
    page.evaluate(f"""() => {{ const l = document.querySelector('main .wait-line'); l.dataset.accent = '{accent}';
      l.replaceChildren(...waitTip(WAIT_LINES.filter(t => t.accent === '{accent}')[1])); }}""")
    assert page.locator(f"{PANEL} .wait-line").get_attribute("data-accent") == accent
    snap(page, f"loading-{view}-{accent}")


@pytest.mark.parametrize("control", ["Score again", "Add note", "Mark rejected"])
@pytest.mark.parametrize("view, scheme, size", [("light", "light", (1280, 720)), ("dark", "dark", (1280, 720)),
                                                 ("390", "light", (390, 800))])
def test_a_picture_of_the_panel_with_a_usage_tip(slow_today, view, scheme, size, control):
    """JOBWATCH_SHOTS=<folder> saves usage-<control>-<view>.png: the panel with a tip naming a page control."""
    page = slow_today(color_scheme=scheme, viewport={"width": size[0], "height": size[1]})
    page.clock.run_for(2000)
    page.evaluate("""control => {
      const l = document.querySelector('main .wait-line'), t = WAIT_LINES.find(t => t.control === control);
      l.dataset.accent = t.accent; l.dataset.kind = t.kind; l.replaceChildren(...waitTip(t)); }""", control)
    expect(page.locator(f"{PANEL} .wait-line strong")).to_have_text(control)
    snap(page, f"usage-{control.lower().replace(' ', '-')}-{view}")


@pytest.mark.parametrize("kind", ["hunt", "usage"])
@pytest.mark.parametrize("view, scheme, size", [("light", "light", (1280, 720)), ("dark", "dark", (1280, 720)),
                                                 ("390", "light", (390, 800)), ("390-dark", "dark", (390, 800))])
def test_a_picture_of_the_panel_with_each_kinds_label(slow_today, kind, view, scheme, size):
    """JOBWATCH_SHOTS=<folder> saves label-<kind>-<view>.png: the panel with the kind's label (Job hunt tip ...)."""
    page = slow_today(color_scheme=scheme, viewport={"width": size[0], "height": size[1]})
    page.clock.run_for(2000)
    page.evaluate(LABEL_SHOWN_JS, kind)
    expect(page.locator(f"{PANEL} .wait-line .wait-kind")).to_have_text(LABELS[kind])
    snap(page, f"label-{kind}-{view}")


def test_reduced_motion_keeps_the_panel_still(slow_today):
    page = slow_today(seed=5, reduced_motion="reduce")
    page.clock.run_for(9000)
    expect(page.locator(PANEL)).to_have_class(re.compile("indet"))
    snap(page, "loading-still-working")
    for sel in (PANEL, f"{PANEL} .wait-fill", f"{PANEL} .wait-line", f"{PANEL} .wait-ico", f"{PANEL} .wait-kind",
                f"{PANEL} .wait-text"):
        assert page.eval_on_selector(sel, "e => getComputedStyle(e).animationName") == "none", sel
    assert page.eval_on_selector(f"{PANEL} .wait-fill", "e => getComputedStyle(e).transitionDuration") == "0s"


def test_the_label_changes_in_with_the_tip_when_motion_is_allowed(slow_today):
    page = slow_today(seed=300)
    page.clock.run_for(1500)
    for part in ("wait-ico", "wait-kind", "wait-text"):                 # all three slide in together, no jump
        assert style_of(page, f"{PANEL} .{part}", "animationName") == "wait-swap", part


def test_the_page_is_handed_over_with_its_fade_ins_ended(slow_today):
    # the fade-ins are CSS animations in real time (the fake clock doesn't move them), and a box read during one is
    # shifted by its translateY: the fixture waits them out, so a test that measures boxes never races them
    page = slow_today(seed=300)
    assert page.evaluate(RUNNING_ANIMATIONS_JS) == 0
