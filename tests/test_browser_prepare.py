"""The Queue card's one Prepare button in a real browser (headless Chromium through Playwright): it starts nothing and
opens a dialog of actions (resume, ATS check, resume score, cover letter, and "Do what's missing"), each saying where
it stands; the steps run from there, keep each result with the job, and say why one that can't run didn't. Resume-kit,
the PDF reader, the model and the background score are faked in this process (the page's server runs in it); nothing
leaves the test. Skipped where Playwright or its browser isn't installed (`pip install -e ".[browser]"` then
`playwright install chromium`)."""

import os
import threading

import pytest

from jobwatch import ats, chat, config, cover, resumescore, tailor
from jobwatch.score import resume_id
from jobwatch.store import Store

from .conftest import TOKEN, request
from .test_tailor import FakeKit

sync_api = pytest.importorskip("playwright.sync_api")

KEY = "ashby:initech:c1"  # Initech, Staff Data Engineer: the demo job on the test server's fake board
CARD = f'[id="job-{KEY}"]'
RESUME = """Jordan Rivera
jordan@example.com  3035550142

Experience
Platform Engineer, Globex (2019-2024)
- Built agents and RAG pipelines in Python, with evaluation suites that gate every release
- Cut deploy time from 40 minutes to 9 by caching builds and splitting the monorepo into services
- Mentored four engineers and ran the quarterly capacity review with finance

Education
BS Computer Science, Boulder, CO

Skills
Python, RAG, evaluation, agents, Staff Data Engineer, Kubernetes, Terraform
"""
LETTER = ("Hello Initech team,\n\nI built agents and RAG pipelines at Globex, which is the work this role asks for. "
          "I would like to talk about the data platform at Initech. Thank you for your time. "
          + "Plain words fill the length. " * 30)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e.message.splitlines()[0]}")
        yield b
        b.close()


@pytest.fixture
def queued(server, watchlist):
    """The server with the fake boards fetched and the Initech job queued, a resume set and resume-kit faked."""
    (watchlist.parent / "resume.txt").write_text(RESUME)
    watchlist.write_text(watchlist.read_text() + "resume: resume.txt\n")
    assert request(server, "POST", "/api/fetch", {}, headers={"X-Jobwatch-Token": TOKEN})[0] == 200
    store = Store(config.load(watchlist).state)
    store.set_status([KEY], "queued", None)
    store.close()
    return server


@pytest.fixture
def steps(monkeypatch):
    """Resume-kit, the PDF reader and the model, faked, each noting when it ran: the order Prepare runs them in."""
    events: list[str] = []
    kit = FakeKit()
    real = kit.__call__

    def run(argv, **kw):
        if argv[1] in ("draft", "build"):
            events.append(f"resume {argv[1]}")
        return real(argv, **kw)

    monkeypatch.setattr(tailor.subprocess, "run", run)
    monkeypatch.setattr(tailor.shutil, "which", lambda name: "/bin/" + name.rsplit("/", 1)[-1])
    monkeypatch.setattr(tailor, "ready", lambda setting: True)

    def read(path):
        events.append(f"ats read {path.name}")
        return RESUME, "pdftotext"
    monkeypatch.setattr(ats, "read_file", read)
    monkeypatch.setattr(cover, "resume_text", lambda path: RESUME)  # the fake kit's PDF has no text to read

    def reply(backend, system, messages, model="", max_tokens=0):
        if messages[-1]["content"].startswith("You check a cover letter"):  # the claim check after a draft
            yield '[{"n": 1, "verdict": "ok", "why": ""}]'
            return
        events.append("cover draft")
        yield LETTER
        yield {"output_tokens": 9}
    monkeypatch.setattr(chat, "check", lambda *a: None)
    monkeypatch.setattr(chat, "reply", reply)

    def score(cfg, store, key, version="", backend=""):  # never a real process
        events.append("score start")
        return "initech-staff-data-engineer", 4242
    monkeypatch.setattr(resumescore, "start_background", score)
    return events


@pytest.fixture
def page(browser, queued, steps):  # the fakes are in place before the page asks whether resume-kit is set up
    page = browser.new_page()
    page.set_default_timeout(20000)  # every wait is bounded: a stuck step fails its test, never hangs the run
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.on("response", lambda r: r.status >= 400 and page.errors.append(f"{r.status} {r.url}"))
    page.goto(f"http://127.0.0.1:{queued}/#queue")
    page.locator(CARD).wait_for(timeout=15000)
    page.wait_for_load_state("networkidle")  # the card comes with the first call, its chips with the second
    yield page
    page.close()


def step_panel(card, step: str):
    """A step's result panel (the chip above it carries the same data-step). It's folded away until its chip is
    pressed: `shown` opens it first."""
    return card.locator(f'div[data-step="{step}"]')


def shown(card, step: str):
    """A step's result panel, opened by its chip if it isn't open yet."""
    chip = card.locator(f'button.prep-chip[data-step="{step}"]')
    if chip.get_attribute("aria-expanded") != "true":
        chip.click()
    panel = step_panel(card, step)
    sync_api.expect(panel).to_be_visible()
    return panel


def chips(page) -> list[tuple[str, str]]:
    """Every step's chip, shown or not (a check with a percentage hands its place to the badge): state and words."""
    return [(c.get_attribute("data-state"), c.text_content()) for c in page.locator(f"{CARD} .prep-chip").all()]


def visible_chips(page) -> list[str]:
    return [c.inner_text() for c in page.locator(f"{CARD} .prep-chip:visible").all()]


def ats_badge(card):
    return card.locator("button.rscore.ats")


def ats_figure(badge: str) -> str:
    """The badge's "Keywords 3/5" as the "3 of 5" the keyword pass and the Prepare dialog write."""
    found, total = badge.removeprefix("Keywords ").split("/")
    return f"{found} of {total}"


def ats_dialog(page, card):
    """The kept keyword pass, opened by the card's badge."""
    ats_badge(card).click()
    dialog = page.get_by_role("dialog", name="Keyword pass")
    sync_api.expect(dialog).to_be_visible()
    return dialog


def close_dialog(page, dialog):
    page.keyboard.press("Escape")
    sync_api.expect(dialog).to_have_count(0)


def prepare_dialog(page, card=None):
    """The Prepare dialog, opened by the card's button, once it has read where the job stands."""
    (card or page.locator(CARD)).locator(".prepare-go").click()
    dialog = page.get_by_role("dialog", name="Prepare", exact=True)
    sync_api.expect(dialog.locator(".prep-act")).to_have_count(4)
    return dialog


def action(dialog, step: str):
    return dialog.locator(f'.prep-act[data-act="{step}"]')


def finished(card):
    sync_api.expect(card.locator(".prepare-go:not([aria-busy])")).to_have_count(1, timeout=60000)


def prepare(page, card=None):
    """Open the dialog, run what's missing, and shut it again."""
    card = card or page.locator(CARD)
    dialog = prepare_dialog(page, card)
    dialog.get_by_role("button", name="Do what's missing").click()
    finished(card)
    close_dialog(page, dialog)


def test_the_card_has_one_prepare_button_in_place_of_the_three(page):
    card = page.locator(CARD)
    assert card.get_by_role("button", name="Prepare", exact=True).count() == 1
    for gone in ("Tailor resume", "Rebuild resume", "ATS check", "Cover letter"):
        assert card.get_by_role("button", name=gone, exact=True).count() == 0, gone
    for kept in ("I applied", "Remove from queue", "Details"):
        assert card.get_by_role("button", name=kept, exact=True).count() == 1, kept
    assert card.get_by_role("link", name="Apply").count() == 1
    assert card.locator(".prepare").is_hidden()  # nothing to show until it has run (this job has no resume yet)
    assert page.errors == []


def test_the_prepare_button_opens_a_dialog_of_actions_and_starts_nothing(page, steps):
    requests = []
    page.on("request", lambda r: requests.append(f"{r.method} {r.url.split('/', 3)[3]}"))
    card = page.locator(CARD)
    button = card.get_by_role("button", name="Prepare", exact=True)
    assert "Nothing starts until you press a button" in button.get_attribute("title")
    assert button.locator(".prep-i svg").is_visible() and button.get_attribute("aria-haspopup") == "dialog"
    dialog = prepare_dialog(page)
    assert dialog.locator(".prep-act h3").all_inner_texts() == ["Tailored resume", "ATS check", "Resume score",
                                                                "Cover letter"]
    said = {s: action(dialog, s).inner_text() for s in ("tailor", "ats", "score", "cover")}
    assert "Not built" in said["tailor"] and "Takes a few seconds" in said["tailor"]
    assert "Not checked" in said["ats"] and "Replaces nothing" in said["ats"]
    assert "Build the resume first" in said["score"] and "10 minutes or more" in said["score"]
    assert "No draft" in said["cover"] and "Nothing is sent" in said["cover"]
    assert action(dialog, "score").get_by_role("button", name="Score resume").is_disabled()
    assert "resume, ATS check, cover letter, resume score" in dialog.locator(".prep-all").inner_text()
    # Esc, then the backdrop, shut it; focus goes back to the button each time
    close_dialog(page, dialog)
    assert button.evaluate("b => b === document.activeElement")
    dialog = prepare_dialog(page)
    page.mouse.click(5, 5)
    sync_api.expect(dialog).to_have_count(0)
    assert button.evaluate("b => b === document.activeElement")
    assert steps == [] and [r for r in requests if r.startswith("POST ")] == []
    assert page.errors == []


def test_a_running_step_shows_its_seconds_and_carries_on_with_the_dialog_shut(page, steps, monkeypatch):
    go = threading.Event()

    def slow(backend, system, messages, model="", max_tokens=0):
        if messages[-1]["content"].startswith("You check a cover letter"):  # the claim check after a draft
            yield '[{"n": 1, "verdict": "ok", "why": ""}]'
            return
        go.wait(30)
        steps.append("cover draft")
        yield LETTER
        yield {"output_tokens": 9}
    monkeypatch.setattr(chat, "reply", slow)
    card = page.locator(CARD)
    try:
        dialog = prepare_dialog(page)
        action(dialog, "cover").get_by_role("button", name="Draft letter").click()
        clock = action(dialog, "cover").locator(".busy-note .spin-clock")
        sync_api.expect(clock).to_contain_text("s")
        assert dialog.get_by_role("button", name="Do what's missing").is_disabled()
        assert action(dialog, "ats").get_by_role("button", name="Check keywords").is_disabled()
        close_dialog(page, dialog)
        sync_api.expect(card.locator(".prepare-go")).to_contain_text("Preparing: cover letter")
        dialog = prepare_dialog(page)  # pressing it again shows the work, and starts nothing more
        sync_api.expect(action(dialog, "cover").locator(".busy-note .spin-clock")).to_contain_text("s")
    finally:
        go.set()
    finished(card)
    sync_api.expect(action(dialog, "cover").locator(".pa-pill")).to_contain_text("v1")
    assert steps == ["cover draft"]  # only what was asked for
    assert page.errors == []


def test_a_new_draft_never_replaces_an_edited_letter(page, steps, watchlist):
    seed(watchlist, resume=False, check=False)
    card = reload_card(page)
    letter = shown(card, "cover")
    letter.locator("textarea").fill("Hello Initech team,\n\nMy own words.")
    dialog = prepare_dialog(page)
    said = action(dialog, "cover").inner_text()
    assert "v1" in said and "stays saved" in said and "unsaved edit" in said
    assert "cover letter" not in dialog.locator(".prep-all span").inner_text()  # "missing" never drafts over one
    action(dialog, "cover").get_by_role("button", name="Draft a new version").click()
    finished(card)
    sync_api.expect(action(dialog, "cover").locator(".pa-pill")).to_contain_text("v3")
    store = Store(config.load(watchlist).state)
    try:
        kept = cover.versions(store, KEY)
    finally:
        store.close()
    assert [v["version"] for v in kept] == [1, 2, 3]
    assert kept[0]["letter"].startswith("Hello Initech team,") and "My own words." in kept[1]["letter"]
    assert kept[1]["model"] == cover.EDITED and kept[2]["letter"].strip() == LETTER.strip()
    assert step_panel(card, "cover").locator("textarea").input_value().strip() == LETTER.strip()
    assert page.errors == []


def test_the_resume_score_runs_in_the_background_and_shows_when_it_lands(page, steps, monkeypatch, watchlist):
    seed(watchlist, check=False, letters=0)
    store = Store(config.load(watchlist).state)
    folder = store.package(KEY).dir
    store.close()

    def start(cfg, store, key, version="", backend=""):
        steps.append("score start")
        (folder / resumescore.PID_FILE).write_text(str(os.getpid()))  # this process stands for the running score
        return "initech-staff-data-engineer", os.getpid()
    monkeypatch.setattr(resumescore, "start_background", start)
    card = reload_card(page)
    dialog = prepare_dialog(page)
    action(dialog, "score").get_by_role("button", name="Score resume").click()
    row = action(dialog, "score")
    sync_api.expect(row.locator(".busy-note")).to_contain_text("Running in the background")
    assert row.get_by_role("button", name="Score resume").is_disabled()
    store = Store(config.load(watchlist).state)
    try:
        resumescore.keep(store, KEY, resumescore.from_json(
            {"matches": [{"score": 81, "must_haves_met": 9, "must_haves_total": 11}]}, "v"))
    finally:
        store.close()
    (folder / resumescore.PID_FILE).unlink()
    sync_api.expect(row.locator(".pa-pill")).to_contain_text("Resume 81/100", timeout=15000)
    sync_api.expect(card.locator("button.rscore:not(.ats)")).to_contain_text("Resume 81")  # the card behind, too
    assert row.get_by_role("button", name="Score again").is_enabled()
    for pdf in folder.glob("*.pdf"):  # a score of a resume-kit version that isn't kept here is no earlier build
        pdf.unlink()
    close_dialog(page, dialog)
    row = action(prepare_dialog(page), "score")
    assert "resume-kit version v" in row.inner_text() and "earlier build" not in row.inner_text()
    assert row.get_by_role("button", name="Score again").is_enabled()
    assert steps.count("score start") == 1
    assert page.errors == []


def test_do_whats_missing_runs_resume_ats_check_cover_letter_then_starts_the_score(page, queued, steps, watchlist):
    card = page.locator(CARD)
    prepare(page)
    # the order: the resume is built before the ATS check reads it, then the letter; the score is started last
    assert steps == ["resume draft", "resume build", "ats read Jordan_Rivera_Resume_X.pdf", "cover draft",
                     "score start"]
    states = chips(page)
    assert [s for s, _ in states] == ["ok", "ok", "ok"], states
    assert states[0][1] == "Resume drafted" and states[1][1] == "ATS check" and states[2][1] == "Cover letter v1"
    # the check's figure has one place, the badge beside the scores: no chip repeats it
    assert visible_chips(page) == ["Resume drafted", "Cover letter v1"]
    score = ats_badge(card).inner_text()
    assert score.startswith("Keywords ") and "/" in score and card.inner_text().count(score) == 1
    # each result is on the card: the resume to open, the ATS score, the letter to copy
    assert all(step_panel(card, s).is_hidden() for s in ("tailor", "ats", "cover"))  # folded until a chip is pressed
    assert "Jordan_Rivera_Resume_X.pdf" in shown(card, "tailor").inner_text()
    dialog = ats_dialog(page, card)
    assert dialog.locator(".ats-num").inner_text() == ats_figure(score)
    assert "not tailored" not in dialog.inner_text()  # it read the tailored one
    close_dialog(page, dialog)
    assert shown(card, "cover").locator("textarea").input_value().startswith("Hello Initech team,")
    assert card.get_by_role("button", name="Prepare again").is_enabled()
    # and kept with the job, where the old buttons kept them
    store = Store(config.load(watchlist).state)
    try:
        assert store.package(KEY).resume().name == "Jordan_Rivera_Resume_X.pdf"
        assert [v["version"] for v in cover.versions(store, KEY)] == [1]
    finally:
        store.close()
    assert page.errors == []
    # a reload shows what is saved; the dialog says so, and each thing is redone only by its own button
    card = reload_card(page)
    sync_api.expect(ats_badge(card)).to_have_text(score)
    assert visible_chips(page) == ["Resume", "Cover letter v1"]
    assert "Jordan_Rivera_Resume_X.pdf" in shown(card, "tailor").inner_text()
    ran = list(steps)
    dialog = prepare_dialog(page)
    assert "Built: Jordan_Rivera_Resume_X.pdf" in action(dialog, "tailor").inner_text()
    assert "Rebuilding replaces" in action(dialog, "tailor").inner_text()
    assert f"{ats_figure(score)} real keywords" in action(dialog, "ats").locator(".pa-pill").inner_text()
    assert "v1 · direct" in action(dialog, "cover").inner_text()
    assert dialog.locator(".prep-all span").inner_text().endswith("resume score. Only what has no result or an "
                                                                 "outdated one; a letter you have is left alone.")
    assert steps == ran
    for name in ("Rebuild resume", "Check again", "Draft a new version"):
        dialog.get_by_role("button", name=name, exact=True).click()
        finished(card)
        sync_api.expect(dialog.get_by_role("button", name=name, exact=True)).to_be_enabled()
    assert steps[len(ran):] == ["resume build", "ats read Jordan_Rivera_Resume_X.pdf", "cover draft"]  # not redrafted
    assert chips(page)[2][1] == "Cover letter v2"
    # the other ways on from the dialog: the keyword pass over it (Esc closes that one only), the letter on the card
    action(dialog, "ats").get_by_role("button", name="Keyword pass").click()
    over = page.get_by_role("dialog", name="Keyword pass")
    close_dialog(page, over)
    assert dialog.is_visible()
    action(dialog, "cover").get_by_role("button", name="Open the letter").click()
    sync_api.expect(dialog).to_have_count(0)
    sync_api.expect(step_panel(card, "cover").locator("textarea")).to_be_visible()
    assert page.errors == []


def test_a_step_that_cannot_run_says_why_and_the_steps_after_it_still_run(page, queued, steps, monkeypatch, watchlist):
    monkeypatch.setattr(tailor, "ready", lambda setting: False)

    def unavailable(*a):
        raise chat.ChatUnavailable("the local model isn't running: start it with `local-llm`")
    monkeypatch.setattr(chat, "check", unavailable)
    page.reload()
    page.locator(CARD).wait_for(timeout=15000)
    page.wait_for_load_state("networkidle")
    card = page.locator(CARD)
    dialog = prepare_dialog(page)
    assert "Tailoring needs resume-kit" in action(dialog, "tailor").inner_text()
    assert action(dialog, "tailor").get_by_role("button", name="Build resume").is_enabled()
    close_dialog(page, dialog)
    prepare(page)
    states = chips(page)
    # no resume-kit: no resume is built, and the general resume is what the ATS check reads; no model: a warning
    assert [s for s, _ in states] == ["wait", "ok", "warn"], states
    assert states[2][1] == "Cover letter: no draft"
    dialog = prepare_dialog(page)
    action(dialog, "tailor").get_by_role("button", name="Build resume").click()  # asked for all the same: it says why
    finished(card)
    sync_api.expect(action(dialog, "tailor").locator(".pa-why")).to_contain_text("Tailoring needs resume-kit")
    close_dialog(page, dialog)
    assert chips(page)[0] == ("skip", "Resume: set up resume-kit")
    dialog = ats_dialog(page, card)
    assert "general resume" in dialog.inner_text()
    close_dialog(page, dialog)
    assert "local model isn't running" in shown(card, "cover").inner_text()
    assert step_panel(card, "cover").locator("textarea").count() == 0
    assert steps == ["ats read resume.txt"]  # nothing was built or drafted
    assert card.get_by_role("button", name="Prepare again").is_enabled()
    assert page.errors == []


def test_a_step_that_fails_is_marked_and_the_next_one_still_runs(page, queued, steps, monkeypatch):
    def broken(path):
        raise ValueError("Can't read the PDF's text. Install poppler (`brew install poppler`) and press Prepare again.")
    monkeypatch.setattr(ats, "read_file", broken)
    card = page.locator(CARD)
    prepare(page)
    assert "brew install poppler" in action(prepare_dialog(page), "ats").locator(".pa-why").inner_text()
    page.keyboard.press("Escape")
    states = chips(page)
    assert [s for s, _ in states] == ["ok", "err", "ok"], states
    assert states[1][1] == "ATS check failed"
    assert "brew install poppler" in shown(card, "ats").inner_text()  # the whole message is in the panel
    tip = card.locator('button.prep-chip[data-step="ats"]').get_attribute("title")
    assert "Can't read the PDF's text." in tip and "poppler" not in tip  # the tooltip has the first sentence only
    assert step_panel(card, "cover").locator("textarea").input_value().startswith("Hello Initech team,")


def company_card(page, port):
    """Initech's card on its company page. The tab changes inside the same document, so the Queue's card of the same
    id stays on screen until the company page replaces it: wait for the page's own head (its placeholders say
    "Company") before looking at a card."""
    page.goto(f"http://127.0.0.1:{port}/#company/Initech")
    sync_api.expect(page.locator(".pagehead h1")).to_have_text("Initech", timeout=15000)
    card = page.locator(CARD)
    card.wait_for(timeout=15000)
    return card


def test_the_company_page_card_has_the_same_one_button_and_dialog(page, queued, steps):
    card = company_card(page, queued)
    assert card.get_by_role("button", name="Prepare", exact=True).count() == 1
    for gone in ("Tailor resume", "ATS check", "Cover letter"):
        assert card.get_by_role("button", name=gone, exact=True).count() == 0, gone
    assert card.locator(".prepare-go .prep-i").count() == 1
    close_dialog(page, prepare_dialog(page, card))
    assert steps == []
    assert page.errors == []


# -- layout: one card with all three results beside ordinary ones --

OTHERS = ["greenhouse:acme:101", "lever:globex:aaaa-1111"]


@pytest.fixture
def crowd(browser, queued, steps, watchlist):
    """Three queued jobs (the Initech one that will carry Prepare results, two ordinary ones) and a page opener."""
    store = Store(config.load(watchlist).state)
    store.set_status(OTHERS, "queued", None)
    store.close()
    pages = []

    def open_queue(width: int):
        page = browser.new_page(viewport={"width": width, "height": 1100})
        pages.append(page)
        page.set_default_timeout(20000)
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{queued}/#queue")
        page.locator(CARD).wait_for(timeout=15000)
        sync_api.expect(page.locator(".card.job")).to_have_count(3)
        return page
    yield open_queue
    for p in pages:
        p.close()


def heights(page) -> dict[str, int]:
    """Each card's height once it has stopped changing: a card fills in (its pay, its advice) as the page's own calls
    answer, later on a busy machine, and measuring in the middle of that would blame the card for it."""
    read = lambda: page.evaluate(  # noqa: E731
        "Object.fromEntries([...document.querySelectorAll('.card.job')].map(c => [c.id, c.offsetHeight]))")
    seen = read()
    for _ in range(100):
        page.wait_for_timeout(150)
        now = read()
        if now == seen:
            return now
        seen = now
    return seen


def test_a_card_with_prepare_results_does_not_stretch_its_neighbours(crowd):
    page = crowd(1999)
    before = heights(page)
    prepare(page)
    card = page.locator(CARD)
    after = heights(page)
    # (a) the ordinary cards keep their own height, collapsed or with a panel open
    others = [k for k in before if k != f"job-{KEY}"]
    assert len(others) == 2
    for k in others:
        assert abs(after[k] - before[k]) <= 2, (k, before, after)
    # (b) folded away, the results add a row of chips, not a page
    own = f"job-{KEY}"
    assert after[own] - before[own] <= 120, (before, after)
    # (c) each chip opens its panel; one at a time; aria-expanded follows
    chip = lambda s: card.locator(f'button.prep-chip[data-step="{s}"]')  # noqa: E731
    assert [chip(s).get_attribute("aria-expanded") for s in ("tailor", "ats", "cover")] == ["false"] * 3
    chip("tailor").click()
    assert chip("tailor").get_attribute("aria-expanded") == "true"
    sync_api.expect(step_panel(card, "tailor")).to_be_visible()
    assert chip("tailor").get_attribute("aria-controls") == step_panel(card, "tailor").get_attribute("id")
    chip("cover").click()
    assert [chip(s).get_attribute("aria-expanded") for s in ("tailor", "ats", "cover")] == ["false", "false", "true"]
    sync_api.expect(step_panel(card, "tailor")).to_be_hidden()
    sync_api.expect(step_panel(card, "cover")).to_be_visible()
    cover = step_panel(card, "cover")
    assert cover.bounding_box()["height"] <= 322  # its own scroll, never the card's growth
    assert cover.locator("textarea").is_visible()
    for name in ("Draft another", "Copy"):
        assert cover.get_by_role("button", name=name, exact=True).is_visible()
    assert cover.get_by_role("combobox", name="Tone").is_visible() and cover.get_by_label("Emphasis").is_visible()
    opened = heights(page)
    assert opened[own] - before[own] <= 420, (before, opened)
    for k in others:
        assert abs(opened[k] - before[k]) <= 2, (k, before, opened)
    chip("cover").click()  # pressing the open chip folds it away
    assert chip("cover").get_attribute("aria-expanded") == "false"
    sync_api.expect(cover).to_be_hidden()
    # keyboard: Tab to a chip, Enter or Space opens it
    chip("tailor").focus()
    page.keyboard.press("Enter")
    assert chip("tailor").get_attribute("aria-expanded") == "true"
    page.keyboard.press("Space")
    assert chip("tailor").get_attribute("aria-expanded") == "false"
    assert page.errors == []


@pytest.mark.parametrize("width", [1999, 1280])
def test_the_grid_never_scrolls_sideways_in_any_width_setting(crowd, width):
    page = crowd(width)
    prepare(page)
    card = page.locator(CARD)
    card.locator('button.prep-chip[data-step="cover"]').click()
    for setting in ("standard", "wide", "full"):
        page.evaluate("s => document.documentElement.dataset.width = s", setting)
        over = page.evaluate("""() => {
            const g = document.querySelector('.grid-cards'), edge = g.getBoundingClientRect().right;
            const right = Math.max(...[...g.children].map(c => c.getBoundingClientRect().right));
            return [document.documentElement.scrollWidth - innerWidth, g.scrollWidth - g.clientWidth, right - edge];
        }""")
        assert all(o <= 1 for o in over), (width, setting, over)
        assert page.locator(".card.job").count() == 3
    assert page.errors == []


def test_a_redraw_of_the_queue_keeps_the_open_panel_and_the_letter_being_edited(crowd):
    page = crowd(1280)
    prepare(page)
    card = page.locator(CARD)
    card.locator('button.prep-chip[data-step="cover"]').click()
    box = card.locator("textarea")
    box.fill("My own edit of the letter.")
    page.get_by_role("button", name="Worth it", exact=True).click()  # draws the cards again
    page.get_by_role("button", name="Oldest first", exact=True).click()
    card = page.locator(CARD)
    assert card.locator('button.prep-chip[data-step="cover"]').get_attribute("aria-expanded") == "true"
    assert card.locator("textarea").input_value() == "My own edit of the letter."
    assert card.get_by_role("button", name="Prepare again").is_enabled()
    assert page.errors == []


# -- a reload shows what was saved --

def seed(watchlist, *, resume=True, check=True, letters=1):
    """Save Prepare results the way the steps do (the kept resume, the ATS check, cover versions), with nothing running
    in the page."""
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        if resume:
            store.package(KEY).attach("Jordan_Rivera_Resume_X.pdf", b"%PDF-1 fake", "resume")
        if check:
            ats.check(cfg, store, KEY)
        for n in range(letters):
            cover.save(store, KEY, LETTER if n == 0 else LETTER.replace("Hello", "Dear"), "direct", "", "m")
    finally:
        store.close()


def reload_card(page):
    page.reload()
    page.locator(CARD).wait_for(timeout=15000)
    page.wait_for_load_state("networkidle")
    return page.locator(CARD)


def test_a_reload_restores_the_chips_and_panels_from_what_is_saved_without_running_anything(page, steps, watchlist):
    seed(watchlist, letters=2)
    ran = list(steps)
    requests = []
    page.on("request", lambda r: requests.append(f"{r.method} {r.url.split('/', 3)[3]}"))
    card = reload_card(page)
    assert card.get_by_role("button", name="Prepare again", exact=True).is_visible()
    assert card.get_by_role("button", name="Prepare", exact=True).count() == 0
    states = chips(page)
    assert [s for s, _ in states] == ["ok", "ok", "ok"] and states[0][1] == "Resume", states
    assert states[1][1] == "ATS check" and states[2][1] == "Cover letter v2"
    score = ats_badge(card).inner_text()
    assert score.startswith("Keywords ") and "older" not in score
    assert visible_chips(page) == ["Resume", "Cover letter v2"]
    # each chip, and the ATS badge, opens its saved result; the letter is the newest version, editable, with Draft
    # another to write more
    assert "Jordan_Rivera_Resume_X.pdf" in shown(card, "tailor").inner_text()
    dialog = ats_dialog(page, card)
    assert dialog.locator(".ats-num").inner_text() == ats_figure(score) and "Checked" not in dialog.inner_text()
    close_dialog(page, dialog)
    letter = shown(card, "cover")
    assert letter.locator("textarea").input_value().startswith("Dear Initech team,")  # v2
    letter.locator("textarea").fill("My edit.")
    assert letter.get_by_role("button", name="Draft another", exact=True).is_enabled()
    assert letter.locator(".cover-compare").is_visible()  # two versions: side by side, as after a live draft
    # opening panels read the saved files: no step ran, no check, no draft, no tailor, no model
    assert steps == ran
    assert [r for r in requests if r.startswith("POST ") or "api/ats" in r or "api/tailor" in r] == []
    assert [r.split("?")[0] for r in requests if "api/cover" in r] == ["GET api/cover", "GET api/cover/compare"]
    # folding the letter and opening it again reads nothing more, and keeps the edit
    card.locator('button.prep-chip[data-step="cover"]').click()
    card.locator('button.prep-chip[data-step="cover"]').click()
    assert len([r for r in requests if "api/cover" in r]) == 2
    assert card.locator("textarea").input_value() == "My edit."
    assert page.errors == []
    # a second reload keeps all of it
    card = reload_card(page)
    assert [t for _, t in chips(page)] == ["Resume", states[1][1], "Cover letter v2"]
    assert card.get_by_role("button", name="Prepare again", exact=True).is_visible()


def test_only_the_steps_that_have_a_saved_result_show_a_chip(page, watchlist):
    seed(watchlist, resume=False, check=False)  # a letter and nothing else
    card = reload_card(page)
    assert card.locator(".prep-chip:visible").count() == 1
    assert [t for _, t in chips(page) if t == "Cover letter v1"] == ["Cover letter v1"]
    assert card.get_by_role("button", name="Prepare again", exact=True).is_visible()
    assert shown(card, "cover").locator("textarea").input_value().startswith("Hello Initech team,")
    assert page.errors == []


def test_a_check_made_before_the_posting_changed_is_marked_older_not_hidden(page, watchlist):
    seed(watchlist, letters=0)
    store = Store(config.load(watchlist).state)
    try:
        store.replace_text(KEY, store.find(KEY)[0].description +"\n\nAlso: Scala and Go.\n")
    finally:
        store.close()
    card = reload_card(page)
    badge = ats_badge(card)
    # (the kept results come with the queue's second call, after the card is drawn from the first)
    sync_api.expect(badge.locator("small")).to_have_text("older", timeout=15000)
    assert "older" in badge.get_attribute("class") and "has changed since" in badge.get_attribute("title")
    dialog = ats_dialog(page, card)
    assert "changed since: check it again" in dialog.inner_text()  # still opens: the old result and why it's old
    assert " of " in dialog.locator(".ats-num").inner_text()
    # checking again there brings the badge up to date, and focus goes back to it when the dialog closes
    dialog.get_by_role("button", name="Check again").click()
    sync_api.expect(badge.locator("small")).to_have_count(0)
    sync_api.expect(dialog.get_by_role("button", name="Check again")).to_be_enabled()
    assert "changed since" not in dialog.inner_text()
    close_dialog(page, dialog)
    assert badge.evaluate("b => b === document.activeElement")
    page.evaluate("drawQueue()")  # a redraw of the cards keeps the new check
    sync_api.expect(ats_badge(page.locator(CARD)).locator("small")).to_have_count(0)
    assert page.errors == []


def test_the_ats_badge_says_what_it_is_and_none_shows_without_a_check(page, queued, watchlist):
    assert page.locator("button.rscore.ats").count() == 0
    seed(watchlist, letters=0)
    card = reload_card(page)
    badge = ats_badge(card)
    sync_api.expect(badge).to_be_visible(timeout=15000)
    tip = badge.get_attribute("title")
    assert "real keywords" in tip and "resume score" in tip and "Click for the keyword pass" in tip
    assert {"hi", "mid", "lo"} & set(badge.get_attribute("class").split())
    assert page.locator("button.rscore.ats").count() == 1  # only the job with a kept check
    # beside the scores, never before the title or in its line
    title, at = card.locator(".jc-title").bounding_box(), badge.bounding_box()
    assert at["y"] >= title["y"] + title["height"] - 1
    dialog = ats_dialog(page, card)
    assert " of " in dialog.locator(".ats-num").inner_text()
    dialog.get_by_role("button", name="Close").click()
    sync_api.expect(dialog).to_have_count(0)
    # the same badge in the job's details and on the company page
    card.get_by_role("button", name="Details", exact=True).click()
    details = page.locator("#dialog .ats-sec button.rscore.ats")
    sync_api.expect(details).to_be_visible(timeout=15000)
    assert page.locator("#dialog button.rscore.ats").count() == 1
    details.click()
    sync_api.expect(page.get_by_role("dialog", name="Keyword pass")).to_be_visible()
    page.keyboard.press("Escape")  # closes the check only: the details stay
    sync_api.expect(page.get_by_role("dialog", name="Keyword pass")).to_have_count(0)
    assert details.is_visible()
    sync_api.expect(ats_badge(company_card(page, queued))).to_be_visible(timeout=15000)
    # an application keeps showing it, on its card
    assert request(queued, "POST", "/api/mark", {"keys": [KEY], "status": "applied"},
                   headers={"X-Jobwatch-Token": TOKEN})[0] == 200
    page.goto(f"http://127.0.0.1:{queued}/#applied")
    applied = page.locator(".card.app button.rscore.ats:visible, table.apps button.rscore.ats:visible")
    sync_api.expect(applied).to_have_count(1, timeout=15000)
    applied.click()
    sync_api.expect(page.get_by_role("dialog", name="Keyword pass")).to_be_visible()
    assert page.errors == []


@pytest.mark.parametrize(("width", "setting"), [(1280, "standard"), (1999, "wide"), (1999, "full")])
def test_the_queued_cards_foot_is_compact(crowd, watchlist, width, setting):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        for key in (KEY, *OTHERS):  # scored cards: the foot holds only the card's actions and documents
            store.save_score(key, resume_id(cfg.resume), {"score": 80, "must_haves_met": 2, "must_haves_total": 3,
                                                          "gaps": [], "summary": "Good.", "flags": []})
    finally:
        store.close()
    page = crowd(width)
    page.evaluate("s => document.documentElement.dataset.width = s", setting)
    prepare(page)
    page.wait_for_load_state("networkidle")
    for card in page.locator(".card.job").all():
        foot = card.locator(".jc-foot")
        height = foot.bounding_box()["height"]
        assert height <= 12 + 2 * 38, (width, setting, height, foot.inner_html())  # two rows at most
    card = page.locator(CARD)
    # secondary actions are icons that keep their names; the prepared documents sit together, Prepare again beside them
    for name in ("Remove from queue", "Details", "Prepare again"):
        button = card.get_by_role("button", name=name, exact=True)
        assert button.bounding_box()["width"] <= 44, name
        assert button.get_attribute("title").startswith(name.split(" ")[0])
    assert card.locator(".prep-docs .prepare-go").count() == 1
    side = card.locator(".f-side").bounding_box()
    foot = card.locator(".jc-foot").bounding_box()
    assert abs((side["x"] + side["width"]) - (foot["x"] + foot["width"])) <= 2  # right-aligned
    assert page.errors == []


def test_the_company_page_card_restores_its_chips_too(page, queued, watchlist):
    seed(watchlist)
    card = company_card(page, queued)
    sync_api.expect(card.get_by_role("button", name="Prepare again")).to_be_visible(timeout=15000)
    sync_api.expect(card.locator(".prep-chip").first).to_have_text("Resume")
    assert page.errors == []
