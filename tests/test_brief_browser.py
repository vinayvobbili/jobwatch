"""Today's morning brief in a real browser (headless Chromium through Playwright), with stand-ins for the sound
(tests/fake_audio.py): nothing is read until Play is pressed; Kokoro's clips play where Kokoro is (a stand-in here),
else a browser voice that runs on this computer and never an online one, and with none the brief says so and is only
shown. The sentence being read is lit, Pause, Stop and Close work, leaving Today stops it, and it stands still under
prefers-reduced-motion. The mock interview and the rehearsal page pick their voice the same way. The data is made up.
Screenshots go to JOBWATCH_SHOTS when it is set. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_pip_browser's do)

import base64
import re
from datetime import date

import pytest

from jobwatch import briefvoice, chat, config, drill, rehearse
from jobwatch.store import Store

from .fake_audio import CLOUD, CONTEXT, LOCAL, PLAYER, speech, voice
from .test_browser import assert_no_object_text, browser, jobs, sync_api, watchlist  # noqa: F401
from .test_loading_screen_browser import snap
from .test_pip_tricks_browser import HEAD, LOOK, PIP
from .test_progressive_browser import Held

expect = sync_api.expect
PLAY = "main .status-row button.brief-play"
BOX = "main .card.brief"
LINES = f"{BOX} .brief-lines li"
LIT = f"{BOX} .brief-lines li.on"
SAID = "__said.map(u => [u.text, u.voice.name, u.voice.localService])"


@pytest.fixture
def no_kokoro(monkeypatch):
    monkeypatch.setattr(briefvoice, "available", lambda: False)


@pytest.fixture
def kokoro(monkeypatch):
    """Kokoro "installed", answering with each sentence's number as its clip."""
    monkeypatch.setattr(briefvoice, "available", lambda: True)
    monkeypatch.setattr(briefvoice, "speak", lambda texts, folder: [f"clip {i}".encode() for i in range(len(texts))])


@pytest.fixture
def opened(browser, server, jobs, watchlist):
    pages = []

    def open_(voices=CLOUD + LOCAL, hold=None, **options):
        store = Store(config.load(watchlist).state)
        try:                                                            # an application in touch, a follow-up due
            key = next(j.key for j, _ in store.jobs() if j.display_company == "Acme")
            store.set_status([key], "screening")
            store.track(key, follow_up=date.today().isoformat())
        finally:
            store.close()
        ctx = browser.new_context(**{**LOOK, **options})
        page = ctx.new_page()
        page.errors, page.asked = [], []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.on("request", lambda r: page.asked.append(r.url))
        for script in (CONTEXT, PLAYER, speech(voices)):
            page.add_init_script(script)
        page.add_init_script("localStorage.setItem('jobwatch.today.posted', '0')")
        page.held = Held(page, hold) if hold else None
        page.goto(f"http://127.0.0.1:{server}/#today")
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


def state(page, want):
    expect(page.locator(BOX)).to_have_attribute("data-state", want, timeout=10000)


def silent(page):
    assert page.evaluate("[__said.length, __players.length, __audio.tones.length]") == [0, 0, 0]


def test_nothing_is_read_until_play_is_pressed(opened, no_kokoro):
    page = opened()
    expect(page.locator(PLAY)).to_have_text(re.compile("Play brief"))
    expect(page.locator(BOX)).to_be_hidden()
    silent(page)
    assert not any("/api/brief" in url for url in page.asked)
    page.locator(PLAY).click()
    state(page, "playing")
    page.reload()                                                       # a reload never takes it up again
    expect(page.locator(f"{HEAD}:not([data-state=loading])")).to_have_count(1, timeout=10000)
    page.wait_for_load_state("networkidle")
    expect(page.locator(BOX)).to_be_hidden()
    silent(page)


def test_a_voice_on_this_computer_reads_it_with_the_sentence_lit(opened, no_kokoro):
    page = opened()
    page.locator(PLAY).click()
    state(page, "playing")
    lines = page.locator(LINES).all_inner_texts()
    assert lines[0].startswith("Good ") and any("follow-up is due: Acme" in line for line in lines)
    expect(page.locator(f"{BOX} .brief-voice")).to_have_text("Samantha, a voice on this computer")
    expect(page.locator(LIT)).to_have_text(lines[0])
    expect(page.locator(LIT)).to_have_attribute("aria-current", "true")
    page.evaluate("__now.onend()")
    expect(page.locator(LIT)).to_have_text(lines[1])
    assert page.evaluate(SAID) == [[lines[0], "Samantha", True], [lines[1], "Samantha", True]]
    snap(page, "brief-playing")
    page.locator(f"{BOX} .brief-pause").click()
    state(page, "paused")
    expect(page.locator(LIT)).to_have_text(lines[1])
    page.evaluate("__said.at(-1).onend()")                              # a dropped sentence ending moves nothing on
    expect(page.locator(LIT)).to_have_text(lines[1])
    page.locator(f"{BOX} .brief-resume").click()
    assert page.evaluate(SAID)[-1][0] == lines[1] and page.evaluate("__said.length") == 3
    page.locator(f"{BOX} .brief-stop").click()
    state(page, "stopped")
    expect(page.locator(LIT)).to_have_count(0)
    assert page.evaluate("__now") is None
    page.locator(f"{BOX} .brief-again").click()
    state(page, "playing")
    for _ in lines:
        page.evaluate("__now.onend()")
    state(page, "done")
    assert [said[0] for said in page.evaluate(SAID)[-len(lines):]] == lines
    assert all(local for _, _, local in page.evaluate(SAID))
    assert page.evaluate("__players.length") == 0
    page.locator(f"{BOX} button[aria-label=Close]").click()
    expect(page.locator(BOX)).to_be_hidden()
    expect(page.locator(PLAY)).to_be_focused()


@pytest.mark.parametrize("voices", [CLOUD, (), (voice("Amelie", "fr-FR"), *CLOUD)])
def test_an_online_voice_is_never_used_and_with_no_other_it_says_so(opened, no_kokoro, voices):
    page = opened(voices)
    page.locator(PLAY).click()
    state(page, "silent")
    expect(page.locator(f"{BOX} .brief-note")).to_contain_text("No voice on this computer")
    assert page.locator(LINES).count() >= 4                             # still there to read
    silent(page)
    snap(page, "brief-no-voice")


def test_only_a_voice_that_says_it_runs_here_counts(opened, no_kokoro):
    page = opened()
    pick = "v => localVoice(v)?.name ?? null"
    assert page.evaluate(pick, list(CLOUD)) is None
    assert page.evaluate(pick, [{"name": "Unsaid", "lang": "en-US", "default": True}]) is None
    assert page.evaluate(pick, [*CLOUD, voice("Zarvox"), voice("Daniel", "en-GB")]) == "Daniel"
    assert page.evaluate(pick, [voice("Daniel", "en-GB"), voice("Ava (Premium)")]) == "Ava (Premium)"


def test_kokoro_reads_it_where_it_is_and_the_wait_counts_seconds(opened, kokoro):
    page = opened(hold="/api/brief/audio")
    page.locator(PLAY).click()
    state(page, "preparing")
    page.held.seen(page)
    wait = page.locator(f"{BOX} .brief-wait")
    expect(wait).to_contain_text("Making the voice on this computer")
    expect(wait).to_contain_text(re.compile(r"\d"))
    assert page.locator(LINES).count() >= 4                             # the words are there while the voice is made
    snap(page, "brief-preparing")
    page.held.release()
    state(page, "playing")
    expect(wait).to_be_hidden()
    expect(page.locator(f"{BOX} .brief-voice")).to_have_text(briefvoice.LABEL)
    first = page.evaluate("__players[0].src")
    assert first.startswith("data:audio/wav;base64,") and base64.b64decode(first.split(",")[1]) == b"clip 0"
    page.evaluate("__players[0].onended()")
    expect(page.locator(LIT)).to_have_text(page.locator(LINES).nth(1).inner_text())
    page.locator(f"{BOX} .brief-pause").click()
    assert page.evaluate("__players[0].pauses") == 1
    page.locator(f"{BOX} .brief-resume").click()
    assert page.evaluate("[__players[0].plays, __players[0].sources.length]") == [3, 2]   # takes up where it was
    assert page.evaluate("[__said.length, __players.length]") == [0, 1]


def test_stopping_while_the_voice_is_made_leaves_it_quiet(opened, kokoro):
    page = opened(hold="/api/brief/audio")
    page.locator(PLAY).click()
    state(page, "preparing")
    page.held.seen(page)
    page.locator(f"{BOX} .brief-stop").click()
    state(page, "stopped")
    page.held.release()
    page.wait_for_load_state("networkidle")
    state(page, "stopped")
    silent(page)


@pytest.mark.parametrize("voices, then", [(CLOUD + LOCAL, "playing"), (CLOUD, "silent")])
def test_when_kokoro_fails_a_local_voice_or_the_words_alone(opened, monkeypatch, voices, then):
    def fail(texts, folder):
        raise briefvoice.VoiceFailed("out of memory")
    monkeypatch.setattr(briefvoice, "available", lambda: True)
    monkeypatch.setattr(briefvoice, "speak", fail)
    page = opened(voices)
    page.locator(PLAY).click()
    state(page, then)
    note = page.locator(f"{BOX} .brief-note")
    expect(note).to_contain_text("Kokoro couldn't make the voice: out of memory")
    assert all(local for _, _, local in page.evaluate(SAID))
    assert page.evaluate("__said.length") == (1 if then == "playing" else 0)


def test_a_sound_the_browser_holds_back_waits_for_resume(opened, kokoro):
    page = opened()
    page.evaluate("window.__refuse = true")
    page.locator(PLAY).click()
    state(page, "paused")
    expect(page.locator(f"{BOX} .brief-note")).to_contain_text("Press Resume to try again")
    page.evaluate("window.__refuse = false")
    page.locator(f"{BOX} .brief-resume").click()
    state(page, "playing")


@pytest.mark.parametrize("leave", ["tab", "escape"])
def test_leaving_today_or_esc_stops_it(opened, no_kokoro, leave):
    page = opened()
    page.locator(PLAY).click()
    state(page, "playing")
    if leave == "tab":
        page.evaluate("location.hash = 'queue'")
        expect(page.locator("main .pagehead.pip-head[data-pip=queue]")).to_have_count(1)
    else:
        page.locator(f"{BOX} .brief-pause").focus()
        page.keyboard.press("Escape")
    assert page.evaluate("[__now, brief.state]") == [None, "off"]
    page.evaluate("location.hash = 'today'")
    expect(page.locator(PLAY)).to_be_visible()
    expect(page.locator(BOX)).to_be_hidden()
    assert page.evaluate("__said.length") == 1


def test_pip_keeps_its_sounds_to_itself_while_the_brief_talks(opened, no_kokoro):
    page = opened()
    page.locator(PLAY).click()
    state(page, "playing")
    page.locator(PIP).click()
    assert page.evaluate("__audio.tones.length") == 0
    page.keyboard.press("Escape")
    page.locator(f"{BOX} .brief-pause").click()
    page.locator(PIP).click()
    assert page.evaluate("__audio.tones.length") > 0


@pytest.mark.parametrize("still", [False, True])
def test_pips_beak_moves_only_when_motion_is_welcome(opened, no_kokoro, still):
    page = opened(reduced_motion="reduce" if still else "no-preference")
    page.locator(PLAY).click()
    state(page, "playing")
    expect(page.locator(f"{BOX} .brief-pip .mascot[data-mood=talking]")).to_be_visible()
    moving = f"""() => document.querySelector('{BOX} .m-mouth-open').getAnimations()
      .some(a => a.playState === 'running')"""
    assert page.evaluate(moving) is not still
    page.locator(f"{BOX} .brief-pause").click()
    page.wait_for_function(f"!({moving})()")


def test_with_the_mascot_hidden_the_brief_still_reads(opened, no_kokoro, watchlist):
    watchlist.write_text(watchlist.read_text() + "display:\n  mascot: false\n")
    page = opened()
    page.locator(PLAY).click()
    state(page, "playing")
    expect(page.locator(f"{BOX} .brief-pip")).to_be_hidden()
    assert page.locator(LIT).count() == 1
    snap(page, "brief-no-mascot")


# -- the other places that read aloud ---------------------------------------------------------------------------------

@pytest.mark.parametrize("voices, name", [(CLOUD + LOCAL, "Samantha"), (CLOUD, None)])
def test_the_mock_interview_reads_questions_only_with_a_voice_that_runs_here(opened, no_kokoro, watchlist,
                                                                             monkeypatch, voices, name):
    monkeypatch.setattr(chat, "check", lambda *a, **k: None)           # no model server is needed to read a question
    page = opened(voices)
    store = Store(config.load(watchlist).state)
    try:
        key = store.jobs()[0][0].key
    finally:
        store.close()
    page.evaluate("async key => { await openDetails(key); openMock(key, true); }", key)
    expect(page.locator("#dialog .vb.them")).to_have_count(1, timeout=10000)
    if name:
        page.wait_for_function("__said.length === 1")
        assert page.evaluate(SAID)[0][1:] == [name, True]
    else:
        told = page.locator("#dialog .vb.sys", has_text="No voice runs on this computer")
        expect(told).to_have_count(1)
        page.locator("#dialog").get_by_role("button", name="Hear it again").click()
        assert page.evaluate("__said.length") == 0
        expect(told).to_have_count(1)                                   # said once, not on every question


@pytest.mark.parametrize("voices, name", [(CLOUD + LOCAL, "Samantha"), (CLOUD, None)])
def test_the_rehearsal_page_reads_only_with_a_voice_that_runs_here(browser, tmp_path, voices, name):
    sheet = tmp_path / "rehearse.html"
    card = drill.Card("Why one queue per region?", "Each region drains its own.")
    sheet.write_text(rehearse.build("Initech", [card]), encoding="utf-8")
    ctx = browser.new_context(**LOOK)
    try:
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(speech(voices))
        page.goto(sheet.as_uri())
        assert page.evaluate("__said.length") == 0
        expect(page.locator("#doing")).to_have_text("Asking")        # the interviewer asks, then listens
        page.evaluate("startAnswer()")
        expect(page.locator("#doing")).to_have_text("Listening")
        page.get_by_role("radio", name="Skeptical").click()                # another mood: its own face and lines
        expect(page.locator("#whoname")).to_have_text("Victor Brandt")
        expect(page.locator("#doing")).to_have_text("Weighing it")
        if name:
            page.wait_for_function("__said.length === 1")
            assert page.evaluate(SAID)[0][1:] == [name, True]
            expect(page.locator("#novoice")).to_be_hidden()
        else:
            expect(page.locator("#novoice")).to_be_visible()
            assert page.evaluate("__said.length") == 0
        assert errors == []
    finally:
        ctx.close()
