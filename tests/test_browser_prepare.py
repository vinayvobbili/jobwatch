"""The Queue card's one Prepare button (Review, once a resume is built) in a real browser (headless Chromium through
Playwright): it starts nothing and opens a dialog headed by the job, with a row per action (resume, ATS check, resume
score, cover letter, and "Do what's missing"), each saying where it stands and holding its result; the steps run from
there, keep each result with the job, and say why one that can't run didn't. The card itself carries only the button
and its state. Resume-kit, the PDF reader, the model and the background score are faked in this process (the page's
server runs in it); nothing leaves the test. Skipped where Playwright or its browser isn't installed
(`pip install -e ".[browser]"` then `playwright install chromium`)."""

import os
import threading

import pytest

from jobwatch import ats, chat, config, cover, resumescore, tailor
from jobwatch.store import Store

from .conftest import ASHBY, TOKEN, request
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
        if argv[1] in ("draft", "build", "verify"):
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
    page.wait_for_load_state("networkidle")  # the card comes with the first call, what's saved with the second
    yield page
    page.close()


def step_panel(dialog, step: str):
    """A step's own result, in its row of the dialog."""
    return dialog.locator(f'div[data-step="{step}"]')


def dot(card) -> str:
    """The state on the card's button: "ok", "warn" (needs a decision), "bad" (failed) or "" (nothing yet)."""
    return card.locator(".prepare-go").get_attribute("data-tone")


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
    """The dialog the card's button opens, once it has read where the job stands."""
    card = card or page.locator(CARD)
    # a finished packet is under Ready to Apply, whose Review opens this same dialog (stepping through the group)
    (card.locator("[data-review]") if card.locator("[data-review]").count() else card.locator(".prepare-go")).click()
    dialog = page.locator(".prep-dialog")
    sync_api.expect(dialog.locator(".prep-act")).to_have_count(5)
    return dialog


def action(dialog, step: str):
    return dialog.locator(f'.prep-act[data-act="{step}"]')


def finished(card):
    # (the button, or Review once the packet is finished and the card has moved under Ready to Apply)
    sync_api.expect(card.locator(".prepare-go:not([aria-busy]), [data-review]")).to_have_count(1, timeout=60000)


def prepare(page, card=None):
    """Open the dialog, run what's missing, and shut it again."""
    card = card or page.locator(CARD)
    dialog = prepare_dialog(page, card)
    dialog.get_by_role("button", name="Do what's missing").click()
    finished(card)
    close_dialog(page, dialog)


def test_the_card_has_one_prepare_button_and_no_documents_of_its_own(page):
    card = page.locator(CARD)
    assert card.get_by_role("button", name="Prepare", exact=True).count() == 1
    for gone in ("Tailor resume", "Rebuild resume", "ATS check", "Cover letter"):
        assert card.get_by_role("button", name=gone, exact=True).count() == 0, gone
    for kept in ("Remove from queue", "Details"):
        assert card.get_by_role("button", name=kept, exact=True).count() == 1, kept
    assert card.get_by_role("link", name="Apply").count() == 1
    assert dot(card) == ""  # nothing to report until something has run
    assert page.errors == []


def test_prepare_on_a_job_that_has_closed_builds_nothing(page, steps, web, watchlist):
    """The bug this look exists for: a packet built for a job that no longer took applications."""
    store = Store(config.load(watchlist).state)
    with store.db:  # nothing has seen it for days
        store.db.execute("UPDATE jobs SET last_seen='2026-01-01T00:00:00+00:00' WHERE key=?", (KEY,))
    store.close()
    board = "https://api.ashbyhq.com/posting-api/job-board/initech?includeCompensation=true"
    web.responses[board] = {"jobs": [{**ASHBY["jobs"][0], "id": "c9", "title": "Office Manager",
                                      "jobUrl": "https://jobs.ashbyhq.com/initech/c9"}]}
    requests = []
    page.on("request", lambda r: requests.append(r.url.split("/", 3)[3]))
    card = page.locator(CARD)
    dialog = prepare_dialog(page)
    dialog.get_by_role("button", name="Do what's missing").click()
    notice = dialog.locator('.prep-gate[data-state="closed"]')
    sync_api.expect(notice).to_contain_text("no longer accepting applications")
    assert notice.get_by_role("link", name="Open the posting").count() == 1
    assert steps == [] and not {"api/tailor", "api/cover", "api/resume-score"} & set(requests)
    assert dot(card) == "bad"
    notice.get_by_role("button", name="Prepare anyway").click()  # in case the look is wrong
    finished(card)
    assert "resume draft" in steps and "cover draft" in steps
    assert page.errors == []


def test_the_prepare_button_opens_a_dialog_of_actions_and_starts_nothing(page, steps):
    requests = []
    page.on("request", lambda r: requests.append(f"{r.method} {r.url.split('/', 3)[3]}"))
    card = page.locator(CARD)
    button = card.get_by_role("button", name="Prepare", exact=True)
    assert "Nothing starts until you press a button" in button.get_attribute("title")
    assert button.get_attribute("aria-haspopup") == "dialog"
    dialog = prepare_dialog(page)
    assert dialog.get_attribute("aria-label") == "Prepare"
    assert dialog.get_by_role("heading", level=2).inner_text() == "Staff Data Engineer"  # headed by the job
    assert "Initech" in dialog.locator(".job-head").inner_text()
    assert dialog.locator(".prep-act h3").all_inner_texts() == ["Tailored resume", "ATS check", "Resume score",
                                                                "Cover letter", "Final check"]
    said = {s: action(dialog, s).inner_text() for s in ("tailor", "ats", "score", "cover")}
    assert "Not built" in said["tailor"] and "Takes a few seconds" in said["tailor"]
    assert "Not checked" in said["ats"] and "Replaces nothing" in said["ats"]
    assert "Build the resume first" in said["score"] and "10 minutes or more" in said["score"]
    assert "No draft" in said["cover"] and "Nothing is sent" in said["cover"]
    assert action(dialog, "score").get_by_role("button", name="Score resume").is_disabled()
    assert "resume, ATS check, cover letter, final check, resume score" in dialog.locator(".prep-all").inner_text()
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
    dialog = prepare_dialog(page)
    step_panel(dialog, "cover").locator("textarea").fill("Hello Initech team,\n\nMy own words.")
    close_dialog(page, dialog)
    page.evaluate("drawQueue()")  # the cards are drawn again
    dialog = prepare_dialog(page)  # neither shutting the dialog nor a redraw loses the edit
    assert step_panel(dialog, "cover").locator("textarea").input_value().endswith("My own words.")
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
    assert kept[1]["model"] == cover.EDITED and kept[2]["letter"].startswith(LETTER.strip())  # then signed
    shown = step_panel(dialog, "cover").locator("textarea").input_value()
    assert shown.strip() == kept[2]["letter"].strip()  # shown in place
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
    # the order: the resume is built before the ATS check reads it (once for the facts' own adds, once for the page),
    # then the letter; the final check reads both, and the score is started last
    read = "ats read Jordan_Rivera_Resume_X.pdf"
    assert steps == ["resume draft", "resume build", read, read, "cover draft", "resume verify", "score start"]
    sync_api.expect(card.get_by_role("button", name="Review", exact=True)).to_be_enabled()  # a resume is built
    assert dot(card) in ("ok", "warn")
    score = ats_badge(card).inner_text()
    assert score.startswith("Keywords ") and "/" in score and card.inner_text().count(score) == 1
    assert card.locator("textarea, .tailor").count() == 0  # the results are in the dialog, not on the card
    dialog = ats_dialog(page, card)
    assert dialog.locator(".ats-num").inner_text() == ats_figure(score)
    assert "not tailored" not in dialog.inner_text()  # it read the tailored one
    close_dialog(page, dialog)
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
    ran = list(steps)
    dialog = prepare_dialog(page)
    assert dialog.get_attribute("aria-label") == "Review"
    assert "Built: Jordan_Rivera_Resume_X.pdf" in action(dialog, "tailor").inner_text()
    assert action(dialog, "tailor").get_by_role("button", name="Open PDF").is_enabled()
    assert "Rebuilding replaces" in action(dialog, "tailor").inner_text()
    assert f"{ats_figure(score)} real keywords" in action(dialog, "ats").locator(".pa-pill").inner_text()
    assert "v1 · direct" in action(dialog, "cover").inner_text()
    # the final check's result sits beside each document, and how it was made is one fold below
    assert "Final check" in action(dialog, "tailor").locator(".prep-check").inner_text()
    assert action(dialog, "cover").locator(".prep-check").count() == 1
    assert dialog.locator(".prep-made summary").inner_text().startswith("How this was made")
    sync_api.expect(step_panel(dialog, "cover").locator("textarea")).to_be_visible()
    assert dialog.locator(".prep-all span").inner_text().endswith("resume score. Only what has no result or an "
                                                                 "outdated one; a letter you have is left alone.")
    assert steps == ran
    for name in ("Rebuild resume", "Check again", "Draft a new version"):
        dialog.get_by_role("button", name=name, exact=True).click()
        finished(card)
        sync_api.expect(dialog.get_by_role("button", name=name, exact=True)).to_be_enabled()
    # not redrafted; a new resume or letter is checked again
    assert steps[len(ran):] == ["resume build", read, "resume verify", read, "cover draft", "resume verify"]
    sync_api.expect(action(dialog, "cover").locator(".pa-pill")).to_contain_text("v2")
    assert step_panel(dialog, "cover").get_by_role("button", name="Copy").is_visible()
    # on from the dialog: the keyword pass over it (Esc closes that one only)
    action(dialog, "ats").get_by_role("button", name="Keyword pass").click()
    over = page.get_by_role("dialog", name="Keyword pass")
    close_dialog(page, over)
    assert dialog.is_visible()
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
    # no resume-kit: no resume is built, and the general resume is what the ATS check reads; no model: a warning
    assert dot(card) == "warn"
    dialog = prepare_dialog(page)
    assert "local model isn't running" in step_panel(dialog, "cover").inner_text()
    assert step_panel(dialog, "cover").locator("textarea").count() == 0
    action(dialog, "tailor").get_by_role("button", name="Build resume").click()  # asked for all the same: it says why
    finished(card)
    sync_api.expect(action(dialog, "tailor").locator(".pa-why")).to_contain_text("Tailoring needs resume-kit")
    close_dialog(page, dialog)
    assert "set up resume-kit" in card.locator(".prepare-go").get_attribute("title")
    dialog = prepare_dialog(page)
    assert "Not checked" in action(dialog, "ats").inner_text()  # the general resume is never read by Prepare
    close_dialog(page, dialog)
    assert steps == []  # nothing was built, drafted or checked
    assert card.get_by_role("button", name="Prepare", exact=True).is_enabled()  # no resume built: still Prepare
    assert page.errors == []


def test_a_step_that_fails_is_marked_and_the_next_one_still_runs(page, queued, steps, monkeypatch):
    def broken(path):
        raise ValueError("Can't read the PDF's text. Install poppler (`brew install poppler`) and press Prepare again.")
    monkeypatch.setattr(ats, "read_file", broken)
    card = page.locator(CARD)
    prepare(page)
    assert dot(card) == "bad"  # the list shows a failure without opening anything
    tip = card.locator(".prepare-go").get_attribute("title")
    assert "Can't read the PDF's text." in tip and "poppler" not in tip  # the tooltip has the first sentence only
    dialog = prepare_dialog(page)
    assert "brew install poppler" in action(dialog, "ats").locator(".pa-why").inner_text()  # the whole message
    sync_api.expect(step_panel(dialog, "cover").locator("textarea")).to_be_visible()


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
    close_dialog(page, prepare_dialog(page, card))
    assert steps == []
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


def test_a_reload_restores_the_button_and_dialog_from_what_is_saved_without_running_anything(page, steps, watchlist):
    seed(watchlist, letters=2)
    ran = list(steps)
    requests = []
    page.on("request", lambda r: requests.append(f"{r.method} {r.url.split('/', 3)[3]}"))
    card = reload_card(page)
    sync_api.expect(card.get_by_role("button", name="Review", exact=True)).to_be_visible()
    assert card.get_by_role("button", name="Prepare", exact=True).count() == 0
    assert "Jordan_Rivera_Resume_X.pdf" in card.locator(".rd-chip").first.get_attribute("title")  # the Ready strip
    assert [r for r in requests if "api/cover" in r] == []  # the list reads no letter
    score = ats_badge(card).inner_text()
    assert score.startswith("Keywords ") and "older" not in score
    # the dialog shows each saved result; the letter is the newest version, editable
    dialog = prepare_dialog(page)
    letter = step_panel(dialog, "cover")
    sync_api.expect(letter.locator("textarea")).to_be_visible()
    assert letter.locator("textarea").input_value().startswith("Dear Initech team,")  # v2
    assert letter.locator(".cover-compare").is_visible()  # two versions: side by side, as after a live draft
    assert action(dialog, "cover").get_by_role("button", name="Draft a new version").is_enabled()
    assert action(dialog, "ats").get_by_role("button", name="Keyword pass").is_enabled()
    letter.locator("textarea").fill("My edit.")
    # opening it read the saved files: no step ran, no check, no draft, no tailor, no model
    assert steps == ran
    assert [r for r in requests if r.startswith("POST ") or "api/ats" in r or "api/tailor" in r] == []
    assert [r.split("?")[0] for r in requests if "api/cover" in r] == ["GET api/cover", "GET api/cover/compare"]
    # shutting the dialog and opening it again reads the letter no more, and keeps the edit
    close_dialog(page, dialog)
    assert step_panel(prepare_dialog(page), "cover").locator("textarea").input_value() == "My edit."
    assert len([r for r in requests if "api/cover" in r]) == 2
    assert page.errors == []


def test_a_resume_whose_headline_was_not_written_for_the_job_waits_for_your_approval(page, monkeypatch):
    """The bug that reached an application: a drafted resume kept another resume's headline and summary and went out as
    ready. With no model's wording passing, the dialog shows them, says whose they are, and holds the resume until you
    approve (or edit) them."""
    from jobwatch import fitwording

    from .test_tailor import NewerKit
    kit = NewerKit()
    monkeypatch.setattr(tailor.subprocess, "run", kit)
    monkeypatch.setattr(fitwording, "chain", lambda cfg: ["local"])
    monkeypatch.setattr(fitwording, "_ask", lambda cfg, store, entry, prompt, ask: ("not json", entry))
    card = page.locator(CARD)
    dialog = prepare_dialog(page)
    action(dialog, "tailor").get_by_role("button", name="Build resume").click()
    finished(card)
    words = step_panel(dialog, "tailor").locator(".wording")
    sync_api.expect(words).to_have_attribute("data-ready", "no")
    assert "Data Engineer" in words.locator(".wd-head").inner_text() and "Base resume" in words.inner_text()
    sync_api.expect(action(dialog, "tailor").locator(".pa-pill")).to_contain_text("not ready")
    assert dot(card) == "warn"
    words.get_by_role("button", name="They fit this job").click()
    sync_api.expect(step_panel(dialog, "tailor").locator('.wording[data-ready="yes"]')).to_be_visible()
    sync_api.expect(action(dialog, "tailor").locator(".pa-pill")).not_to_contain_text("not ready")
    assert any(a[1] == "wording" and "--reviewed" in a for a, _ in kit.calls)  # resume-kit recorded the approval
    assert "not ready" not in card.locator(".prepare-go").get_attribute("title").lower()
    assert page.errors == []


def test_apply_is_the_dialogs_next_step_only_once_the_package_is_ready(page, queued, monkeypatch):
    """The card's own Apply in the dialog: quiet, with why, while the resume is held; the next step once approved. It
    opens the form in a new tab, leaves the dialog and the job as they were, and goes once the job is applied."""
    from jobwatch import fitwording

    from .test_tailor import NewerKit
    monkeypatch.setattr(tailor.subprocess, "run", NewerKit())
    monkeypatch.setattr(fitwording, "chain", lambda cfg: ["local"])
    monkeypatch.setattr(fitwording, "_ask", lambda cfg, store, entry, prompt, ask: ("not json", entry))
    page.context.route(lambda url: not url.startswith("http://127.0.0.1"),  # the application page: never fetched
                       lambda route: route.fulfill(body="the form"))
    card = page.locator(CARD)
    href = card.get_by_role("link", name="Apply").get_attribute("href")
    dialog = prepare_dialog(page)
    step = dialog.get_by_role("group", name="Next step")
    sync_api.expect(step).to_contain_text("No tailored resume yet")
    action(dialog, "tailor").get_by_role("button", name="Build resume").click()
    finished(card)
    sync_api.expect(step).to_contain_text("isn't ready")
    assert step.get_attribute("data-ready") == "no"
    assert step.get_by_role("link", name="Apply anyway").get_attribute("href") == href
    step_panel(dialog, "tailor").get_by_role("button", name="They fit this job").click()
    sync_api.expect(dialog.locator('.prep-next[data-ready="yes"]')).to_be_visible()
    assert "primary" not in dialog.locator('[data-run="all"]').get_attribute("class")
    posts = []
    page.on("request", lambda r: r.method == "POST" and posts.append(r.url))
    with page.context.expect_page() as opened:
        step.get_by_role("link", name="Apply (opens").click()
    opened.value.wait_for_url(href)  # after the look that it's still open
    opened.value.close()
    assert dialog.is_visible() and [u.split("/api/")[1] for u in posts] == ["prepare/open"]  # the look only
    assert request(queued, "POST", "/api/mark", {"keys": [KEY], "status": "applied"},
                   headers={"X-Jobwatch-Token": TOKEN})[0] == 200
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # back from the form's tab
    sync_api.expect(step).to_have_attribute("data-ready", "applied")  # the dialog follows the application
    sync_api.expect(step).to_contain_text("left Ready to Apply")
    assert step.get_by_role("link").count() == 0
    assert page.errors == []


def test_a_letter_with_no_resume_built_still_says_prepare(page, watchlist):
    seed(watchlist, resume=False, check=False)  # a letter and nothing else
    card = reload_card(page)
    assert card.get_by_role("button", name="Prepare", exact=True).count() == 1
    assert dot(card) == "ok"
    letter = step_panel(prepare_dialog(page), "cover")
    sync_api.expect(letter.locator("textarea")).to_be_visible()
    assert letter.locator("textarea").input_value().startswith("Hello Initech team,")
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
    sync_api.expect(card.locator(".prepare-go")).to_have_attribute("data-tone", "warn")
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
    dialog = ats_dialog(page, card)
    assert " of " in dialog.locator(".ats-num").inner_text()
    assert dialog.get_by_role("heading", level=2).inner_text() == "Staff Data Engineer"  # headed by its job too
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


def test_the_company_page_card_says_review_once_a_resume_is_built(page, queued, watchlist):
    seed(watchlist)
    card = company_card(page, queued)
    sync_api.expect(card.get_by_role("button", name="Review", exact=True)).to_be_visible(timeout=15000)
    assert page.errors == []
