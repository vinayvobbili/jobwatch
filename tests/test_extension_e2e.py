"""End to end: the Chrome extension, loaded into Chromium, against demo forms that imitate Greenhouse, Lever and
Ashby (and a generic one) and a fake jobwatch that implements chrome-extension/API.md.

It checks the fills, the resume, the review panel, the draft, that nothing is submitted by the extension, and that an
application the person submits is recorded once the page shows it went through.

Skipped unless Playwright and its Chromium are installed:

    pip install playwright && playwright install chromium
"""

# ruff: noqa: E501  (long selectors and expected form text)
from __future__ import annotations

import contextlib
import struct
import sys
import time
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

TOOLS = Path(__file__).resolve().parent.parent / "chrome-extension" / "tools"
sys.path.insert(0, str(TOOLS))
import harness  # noqa: E402
import hostile_check  # noqa: E402
import panel_states  # noqa: E402
import store_assets  # noqa: E402
import two_lists  # noqa: E402
from fake_server import NOT_TRACKED, State  # noqa: E402

FEATURES = State().features  # what the fake jobwatch's /ext/ping says, put back after a test changes it


@pytest.fixture(scope="module")
def pw():
    with sync_api.sync_playwright() as playwright:
        yield playwright


@pytest.fixture(scope="module")
def stack(pw):
    with contextlib.ExitStack() as scope:
        try:
            demo = scope.enter_context(harness.demo_stack(pw, fast_lists=True))  # list reads pause for ms, not seconds
        except harness.BrowserUnavailable as exc:
            pytest.skip(str(exc))
        yield demo


@pytest.fixture
def ext(stack):
    page = stack.extension_page()
    stack.server.submitted.clear()
    stack.server.answers.clear()
    stack.server.drafts.clear()
    for calls in (stack.server.contexts, stack.server.ats_calls, stack.server.covers, stack.server.tailors):
        calls.clear()
    stack.server.tailored, stack.server.auto_draft, stack.server.can_tailor = False, True, False
    stack.server.tailor_delay, stack.server.tailor_error = 0.0, ""
    stack.server.saved_pages.clear()
    stack.server.general_for_unknown, stack.server.posting_text = False, True
    stack.server.score_calls.clear()
    stack.server.score_answers = []
    stack.server.ats_answer, stack.server.cover_answer, stack.server.cover_delay = {}, {}, 0.0
    stack.server.cover_kept, stack.server.cover_drafted = "", 0
    stack.server.draft_delay, stack.server.draft_error = 0.0, ""
    yield page
    page.close()


def open_form(stack, ext, url: str):
    """The form, in a tab."""
    page = stack.context.new_page()
    page.goto(url)
    return page


@pytest.fixture
def panels(stack):
    """Side panel pages opened by a test; closed afterwards."""
    opened = []
    yield opened
    for p in opened:
        p.close()


def start_panel(stack, panels, url: str):
    """The side panel for the form's tab, after pressing "Fill this application" (it reads the form and fills the sure
    answers). The panel is the page."""
    panel = harness.side_panel(stack, url)
    panels.append(panel)
    harness.press_fill_this_application(panel)
    return panel


def row(panel, text: str):
    """A review row, its folded group (Need you, Left as they are) opened first so its buttons can be pressed."""
    panel.evaluate("() => document.querySelectorAll('details.tier').forEach((d) => { d.open = true; })")
    return panel.locator(".row").filter(has_text=text).first


def badge(panel, text: str) -> str:
    return row(panel, text).locator(".badge").inner_text()


def ticked(panel, text: str) -> bool:
    """Whether the row was filled, or Fill fills it: a sure answer, or one the person chose (Use, or typed in)."""
    return row(panel, text).locator(".will").inner_text() in ("Will fill", "Filled")


def tier(panel, text: str) -> str:
    """The group a row is in: ready, check, need or left."""
    return row(panel, text).evaluate("(el) => [...el.classList].find((c) => c.startsWith('t-')).slice(2)")


def use(panel, text: str):
    """Press Use on a row that waits to be checked."""
    row(panel, text).locator("button.use").click()


def fill_selected(panel):
    """Fill what was chosen since Fill this application (that press already put the sure answers in)."""
    return harness.press_fill(panel)


def _in_page_world(ext, url: str, call: str, args: list):
    """JWPage.<call>(...args) in page.js's own (isolated) world of the form's tab, through the extension: a test hook
    the page's own scripts can't reach."""
    tab = harness.tab_id_for(ext, url)
    return ext.evaluate("async ([tab, call, args]) => (await chrome.scripting.executeScript({ target: { tabId: tab },"
                        " func: (c, a) => globalThis.JWPage[c](...a), args: [call, args] }))[0].result", [tab, call, args])


def press_tag(ext, url: str, label: str, nth: int = 0) -> bool:
    """Press a button on a suggestion's "Check" tag (its shadow root is closed to the page and to Playwright)."""
    return _in_page_world(ext, url, "pressTag", [label, nth])


def tag_info(ext, url: str) -> list[dict]:
    return _in_page_world(ext, url, "tags", [])


# What a script of the employer's page (main world) can find of the marks: an open root, the quoted fact anywhere in
# the DOM or its attributes, or the tool's name in any tag name, attribute, id, class, inline style or text.
MAIN_WORLD_LOOK = """() => { const all = [...document.querySelectorAll('*')];
  const attrs = all.flatMap((e) => [...e.attributes].map((a) => `${a.name}=${a.value}`)).join(' ');
  const seen = [document.documentElement.outerHTML, attrs, all.map((e) => e.tagName).join(' '), document.body.innerText].join(' ');
  return { open: all.some((e) => !!e.shadowRoot), fact: seen.includes('ran the on-call rotation'), named: /jobwatch/i.test(seen) }; }"""


def state(page) -> dict:
    return page.evaluate("window.__state")


def test_greenhouse_fills_records_and_never_submits(stack, ext, panels):
    url = stack.url("job-boards.greenhouse.io", "/initech/jobs/4001")
    page = open_form(stack, ext, url)
    page.fill("#phone", "+1 555 0199")  # another tool (Chrome autofill, Simplify) got there first
    panel = start_panel(stack, panels, url)

    # one press filled (live use 12/8: it asked for a second press, "Fill 6 answers", while suggestions already went
    # in): no Fill button is left, and Next says what is left, then the page's own button the person presses
    assert page.input_value("#first_name") == "Jordan" and panel.locator("#fill").count() == 0
    assert "filled" in panel.inner_text("#summary-line") and "fill these in" not in panel.inner_text("#next")
    assert "answer what needs you" in panel.inner_text("#next") and "presses only a section's Add or Add Another; Save, Continue and Submit are yours" in panel.inner_text("body")
    # no checkboxes: sure answers are ready, shaky ones wait under Check these, the rest is folded away
    assert panel.locator(".row input[type=checkbox]").count() == 0
    assert panel.locator("#g-need").evaluate("(d) => d.tagName === 'DETAILS' && !d.open")

    assert badge(panel, "First Name") == "Your details" and ticked(panel, "First Name") and tier(panel, "First Name") == "ready"
    assert ticked(panel, "Will you now or in the future require")
    assert "On the page now" in row(panel, "Phone").inner_text() and not ticked(panel, "Phone") and tier(panel, "Phone") == "left"
    # an essay written for another employer is shown to start from, never put in the box, ticked or filled by Fill
    why = row(panel, "Why do you want to work at Initech")
    assert why.locator(".badge").inner_text() == "Not found" and not ticked(panel, "Why do you want to work at Initech")
    assert tier(panel, "Why do you want to work at Initech") == "need" and why.locator(".val").input_value() == ""
    assert 'From your application to Globex' in why.inner_text() and "Never pasted as it is" in why.inner_text()
    assert not why.locator("button.use").count()
    assert badge(panel, "How did you hear") == "Not found" and not ticked(panel, "How did you hear")
    assert tier(panel, "How did you hear") == "need"
    # the resume: the general one, said plainly (this jobwatch can't tailor), with Open
    card = panel.locator("#resume-card")
    assert panel.locator("#resume-tag").inner_text() == "General" and "resume.pdf" in card.inner_text()
    assert "Your general resume, not tailored for this job: resume-kit isn't set up" in card.inner_text()
    assert panel.locator("#resume-open").is_visible()
    assert not ticked(panel, "Preferred pronouns")
    assert badge(panel, "name you'd prefer") == "Your details" and ticked(panel, "name you'd prefer")
    # react-select's hidden required input is not a second question
    assert panel.locator(".row").filter(has_text="legally authorized").count() == 1
    assert panel.locator(".row").filter(has_text="require visa sponsorship").count() == 1
    # a select shows the option it will pick
    assert "Will pick: Decline To Self Identify" in row(panel, "Gender").inner_text()
    assert "Will pick: I don't wish to answer" in row(panel, "Veteran Status").inner_text()

    fill_selected(panel)

    # controlled inputs took the value through real events, not just the DOM property
    assert page.input_value("#first_name") == "Jordan" and state(page)["first_name"] == "Jordan"
    assert state(page)["email"] == "jordan@example.com" and state(page)["last_name"] == "Rivera"
    assert page.input_value("#question_1").startswith("https://www.linkedin.com/")
    assert page.input_value("#question_4") == "2 weeks" and page.input_value("#question_7") == "Jo"
    assert page.input_value("#phone") == "+1 555 0199"  # left alone
    assert page.input_value("#question_5") == ""  # waits to be checked: untouched
    assert page.input_value("#question_6") == "" and page.input_value("#question_3") == ""
    # react-select style dropdowns
    assert page.locator("#auth").locator("xpath=ancestor::div[contains(@class,'select__control')]//div[contains(@class,'single-value')]").inner_text() == "Yes"
    assert state(page)["sponsor"] == "No"
    # selects, with EEO "decline"
    assert page.input_value("#gender") == "Decline To Self Identify"
    assert page.input_value("#hispanic") == "Decline To Self Identify"
    assert page.input_value("#race") == "Decline To Self Identify"
    assert page.input_value("#veteran") == "I don't wish to answer"
    assert page.input_value("#disability") == "I do not want to answer"
    # the resume, onto the file input and the drop zone
    assert state(page)["resume"] == "resume.pdf" and state(page)["dropped"] is True
    assert page.evaluate("document.querySelector('#resume').files[0].size") > 10
    assert page.evaluate("window.__submits") == 0 and stack.server.submitted == []

    # a draft for a question with no answer goes into the form, marked there to check
    r = row(panel, "How did you hear")
    r.get_by_text("Draft with jobwatch").click()
    panel.wait_for_selector(".badge.draft")
    harness.wait_until(lambda: row(panel, "How did you hear").locator(".will").inner_text() == "Suggested", 15, "the suggestion")
    assert badge(panel, "How did you hear") == "Draft" and tier(panel, "How did you hear") == "drafted"
    assert len(tag_info(ext, url)) == 1
    # after Fill and a marked draft, nothing a page script can read names the tool
    assert page.evaluate(MAIN_WORLD_LOOK)["named"] is False
    assert stack.server.drafts[0]["question"] == "How did you hear about this job?"
    assert stack.server.drafts[0]["url"] == url

    # the person writes their own answer (typing chooses it); a row can be skipped and brought back
    row(panel, "Why do you want to work at Initech").locator(".val").fill("I like small teams that own what they run.")
    assert ticked(panel, "Why do you want to work at Initech")
    row(panel, "Why do you want to work at Initech").get_by_text("Skip").click()
    assert row(panel, "Why do you want to work at Initech").locator(".will").inner_text() == "Skipped"
    row(panel, "Why do you want to work at Initech").get_by_text("Undo").click()
    # Fill puts it in; what was filled isn't filled twice
    assert ticked(panel, "Why do you want to work at Initech") and panel.locator("#fill").inner_text() == "Fill 1 answer"
    fill_selected(panel)
    assert page.input_value("#question_5") == "I like small teams that own what they run."
    assert panel.locator("#fill").count() == 0 and "then " in panel.inner_text("#next")
    # typing an answer where jobwatch had none includes it, with no box to tick
    row(panel, "Preferred pronouns").locator(".val").fill("they/them")
    assert ticked(panel, "Preferred pronouns") and panel.locator("#fill").inner_text() == "Fill 1 answer"

    # submitting with a required field empty shows errors and records nothing
    page.fill("#question_4", "")
    page.click("button[type=submit]")
    page.wait_for_selector(".field-error")
    time.sleep(2.5)
    assert stack.server.submitted == []
    # ...but the answers as they stood are kept at once (the person's own edits, not the scan's), and that doesn't
    # record an application
    harness.wait_until(lambda: stack.server.answers, 15, "the answers to be kept at Submit")
    first = {a["question"]: a["answer"] for a in stack.server.answers[0]["answers"]}
    assert first["Why do you want to work at Initech?"] == "I like small teams that own what they run."
    assert "What is your notice period?" not in first  # the person emptied it
    panel.wait_for_function(
        "() => document.getElementById('toast')?.textContent.includes('Answers saved to your jobwatch application')")
    # filled in properly (the essays in the person's own words: earlier ones are never pasted), the person's submit
    # goes through and is recorded once, with the page's company and title
    for box in ("#question_8", "#question_9", "#question_10"):
        page.fill(box, "A made-up answer in my own words.")
    page.fill("#question_4", "Two weeks.")
    page.click("button[type=submit]")
    harness.wait_until(lambda: stack.server.submitted, 15, "the application to be recorded")
    time.sleep(1.5)
    assert len(stack.server.submitted) == 1
    assert len(stack.server.answers) == 2  # a second snapshot, which jobwatch keeps in the same package
    assert {a["question"]: a["answer"] for a in stack.server.answers[1]["answers"]}[
        "What is your notice period?"] == "Two weeks."
    sent = stack.server.submitted[0]
    assert sent["url"] == url and sent["company"] == "Initech" and sent["title"] == "Platform Engineer"
    assert sent["resume"] == "resume.pdf"
    asked = {a["question"]: a["answer"] for a in sent["answers"]}
    assert asked["What is your notice period?"] == "Two weeks."
    assert asked["Why do you want to work at Initech?"] == "I like small teams that own what they run."
    assert asked["Are you legally authorized to work in the United States?"] == "Yes"
    assert any("LinkedIn" in q for q in asked) and any("Email" in q for q in asked)  # every answered field, as sent
    assert not any("Gender" in q or "Veteran" in q for q in asked)  # the voluntary questions aren't kept
    # the result of recording reaches the side panel
    panel.wait_for_function("() => document.getElementById('toast')?.textContent.includes('Recorded in jobwatch')")
    page.close()


def test_drawn_yes_no_boxes_are_answered_recorded_and_an_inverted_one_is_left(stack, ext, panels):
    """Workable draws each choice around a real radio button it hides from screen readers: the form's sponsorship
    question was never seen. A question asked the other way round stays blank, and the panel says so."""
    url = stack.url("apply.workable.com", "/initech/j/AB12CD34EF/apply/")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    assert badge(panel, "require work authorization") == "Your details" and ticked(panel, "require work authorization")
    assert not ticked(panel, "work without sponsorship")

    fill_selected(panel)
    assert page.evaluate("[...document.querySelectorAll('input[type=radio]:checked')].map((i) => i.name + '=' + i.value)") == ["QA_1=false"]
    assert "work without sponsorship" in panel.inner_text("#blanks")
    assert state(page)["resume"] == "resume.pdf" and page.evaluate("document.querySelector('#photo').files.length") == 0
    page.wait_for_function("() => !document.querySelector('#resume').files.length")  # the box lets go of the file

    page.fill("#cover", "Dear Initech team, hello.")
    page.locator("input[name=QA_2][value=true]").locator("xpath=..").click()  # the person's own answer
    page.click("button[type=submit]")
    harness.wait_until(lambda: stack.server.submitted, 15, "the application to be recorded")
    sent = stack.server.submitted[0]
    asked = {a["question"].rstrip(" *"): a["answer"] for a in sent["answers"]}
    assert asked["Will you require work authorization of any type?"] == "NO"
    assert asked["Can you work without sponsorship?"] == "YES"
    assert asked["LinkedIn profile URL"].startswith("https://www.linkedin.com/")
    assert [(f["kind"], f["name"], bool(f["b64"])) for f in sent["files"]] == [("resume", "resume.pdf", True)]
    assert sent["resume"] == "resume.pdf" and sent["cover_text"] == "Dear Initech team, hello."
    panel.wait_for_selector("#recorded:not([hidden])")
    said = panel.inner_text("#recorded")
    assert "Recorded in jobwatch as applied." in said and "resume.pdf" in said and "Cover letter kept." in said
    assert "press Submit" not in panel.inner_text("body")  # sent: the panel stops saying what to press
    page.close()


def test_greenhouse_embedded_in_a_company_page(stack, ext, panels):
    embed = stack.url("boards.greenhouse.io", "/embed/job_app?for=initech&token=4001")
    url = stack.url("careers.initech.example", f"/careers?src={embed}")
    page = open_form(stack, ext, url)
    page.wait_for_selector("iframe")
    page.frame_locator("iframe").locator("#first_name").wait_for()
    panel = start_panel(stack, panels, url)
    assert "Your details" in badge(panel, "First Name")
    fill_selected(panel)
    form = page.frame_locator("iframe")
    assert form.locator("#first_name").input_value() == "Jordan"
    assert form.locator("#gender").input_value() == "Decline To Self Identify"
    assert form.locator("#veteran").input_value() == "I don't wish to answer"
    frame = next(f for f in page.frames if f.url.startswith("http://boards.greenhouse.io"))
    assert frame.evaluate("window.__state.resume") == "resume.pdf" and frame.evaluate("window.__submits") == 0
    page.close()


def test_lever_fills_and_records_after_the_thank_you_page(stack, ext, panels):
    url = stack.url("jobs.lever.co", "/initech/6f1b2c/apply")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    assert badge(panel, "Full name") == "Your details" and ticked(panel, "Full name")
    assert badge(panel, "Current company") == "Not found"
    # a label's hidden helper text (a "no results" note, an EEO definition) is not part of the question
    assert row(panel, "Current location").locator(".q").inner_text().strip() == "Current location"
    assert "Will pick: Decline to self-identify" in row(panel, "Race").inner_text()
    # pay waits on its own card for the person's click (Settings > Wait for my click, on by default): Fill never takes it
    card = panel.locator("#waiting [data-wait]").filter(has_text="salary expectations")
    assert card.locator(".wval").input_value() == "180K-190K" and "1 waiting for you" in panel.inner_text("#summary-line")
    assert row(panel, "salary expectations").count() == 0
    fill_selected(panel)
    assert page.input_value("input[name='cards[3]']") == ""
    card.get_by_text("Put in form").click()
    harness.wait_until(lambda: page.input_value("input[name='cards[3]']") == "180K-190K", 10, "the pay after the click")
    assert page.input_value("input[name=name]") == "Jordan Rivera"
    assert page.input_value("input[name=email]") == "jordan@example.com"
    assert page.input_value("input[name=location]") == "Boulder, CO"
    assert page.input_value("input[name='urls[GitHub]']").startswith("https://github.com/")
    assert page.input_value("input[name='cards[3]']") == "180K-190K"
    assert page.is_checked("input[name='cards[1]'][value=Yes]") and page.is_checked("input[name='cards[2]'][value=Yes]")
    assert page.input_value("select[name='eeo[gender]']") == "Decline to self-identify"
    assert page.input_value("select[name='eeo[veteran]']") == "I don't wish to answer"
    assert page.input_value("select[name='eeo[race]']") == "Decline to self-identify"
    assert state(page)["resume"] == "resume.pdf"
    assert page.evaluate("window.__submits") == 0 and stack.server.submitted == []

    page.click("button[type=submit]")  # the person's click; the page then goes to its thank-you address
    harness.wait_until(lambda: stack.server.submitted, 15, "the application to be recorded")
    sent = stack.server.submitted[0]
    assert sent["url"].startswith(url.rsplit("/", 1)[0]) and sent["company"] == "Initech"
    assert sent["title"] == "Platform Engineer"
    assert {"question": "What are your salary expectations?", "answer": "180K-190K"} in sent["answers"]
    # the page moved on to the thank-you address: the rows are for a form that's gone, so the panel asks for a rescan
    panel.wait_for_selector("#scan")
    assert panel.locator(".row").count() == 0 and "changed" in panel.locator(".empty .msg").inner_text()
    panel.wait_for_function("() => document.getElementById('toast')?.textContent.includes('Recorded in jobwatch')")
    page.close()


def test_ashby_fills_buttons_dropdowns_and_records(stack, ext, panels):
    url = stack.url("jobs.ashbyhq.com", "/initech/4f1c9a/application")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    assert "Will pick: Prefer not to say" in row(panel, "Gender").inner_text()
    # boxes named after their own choices are one question, its choices ticked in the panel
    assert panel.locator(".row").filter(has_text="On-call rotations").count() == 1
    ops = row(panel, "Which have you run")
    assert "Pick all that apply" in ops.inner_text() and ops.locator(".choices input").count() == 3
    ops.get_by_label("Build, test, or release pipelines.").check()
    ops.get_by_label("On-call rotations.").check()
    fill_selected(panel)
    assert page.evaluate("[...document.querySelectorAll('fieldset input:checked')].map((i) => i.id)") == ["ops0", "ops1"]
    assert page.input_value("#_systemfield_name") == "Jordan Rivera" and state(page)["_systemfield_name"] == "Jordan Rivera"
    assert state(page)["auth"] == "Yes" and state(page)["sponsor"] == "No"
    assert page.locator("._yesno_[data-name=auth] button._active_").inner_text() == "Yes"
    # Ashby's Yes and No carry no type and a hidden checkbox: pressing them is not a submit, and a claim nobody confirmed stays blank
    assert "flux" not in state(page) and page.locator("._yesno_[data-name=flux] [aria-pressed=true]").count() == 0
    assert "Yes / No" in panel.locator("#blanks").inner_text() and "flux capacitors" in panel.locator("#blanks").inner_text()
    # ... and its row offers the two choices, not a box to type an answer in
    assert row(panel, "flux capacitors").locator(".choices input").count() == 2
    assert state(page)["loc"] == "Boulder, CO"
    assert page.input_value("#gender") == "Prefer not to say"
    assert page.input_value("#notice") == "2 weeks"
    assert state(page)["resume"] == "resume.pdf" and page.evaluate("window.__submits") == 0

    # answered by hand on the page (buttons: no change event): it leaves "Need you", and with the last one the button goes
    page.locator("._yesno_[data-name=flux] button").last.click()
    panel.wait_for_function("() => !document.querySelector('#blanks').textContent.includes('flux capacitors')")
    assert "need" not in panel.inner_text("#summary-line") and panel.locator("#next-act").count() == 0

    page.click("button[type=submit]")
    harness.wait_until(lambda: stack.server.submitted, 15, "the application to be recorded")
    sent = stack.server.submitted[0]
    assert sent["company"] == "Initech" and sent["title"] == "Platform Engineer"
    assert {"question": "Are you legally authorized to work in the United States?", "answer": "Yes"} in sent["answers"]
    page.close()


def test_suggestions_go_into_the_form_marked_once_turned_on(stack, ext, panels):
    url = stack.url("jobs.ashbyhq.com", "/initech/7b2e/application")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    assert not stack.server.drafts  # off unless the person turns it on
    # asked once, saying what goes to which AI
    ask = panel.locator("#suggest-ask")
    assert "Suggest answers for these" in ask.inner_text() and "past answers to Claude" in ask.inner_text()
    ext.evaluate("() => chrome.storage.local.set({ autoDraft: true })")  # ticked in Settings with the form already read
    try:
        # drafted at once, no Rescan: into the form, each marked there, with a progress line meanwhile
        harness.wait_until(lambda: page.input_value("#why") != "", 15, "the essay in the form")
        harness.wait_until(lambda: page.is_checked("#way0"), 15, "the radio pick in the form")
        assert page.is_checked("#ops1") and not page.is_checked("#ops0")  # a choice the resume shows, with its fact
        harness.wait_until(lambda: not panel.locator("#suggest-progress").count(), 15, "the drafting to end")
        assert len(tag_info(ext, url)) == 3 and not ask.count()
        assert "3 suggested to check" in panel.inner_text("#summary-line") and panel.locator("#jump-suggested .jump").count() == 3
        assert "Based on: ran the on-call rotation" in row(panel, "Which have you run").inner_text()
        # the page's own scripts see none of it: the roots are closed, and nothing in the page's DOM quotes the fact
        seen = page.evaluate(MAIN_WORLD_LOOK)
        assert seen == {"open": False, "fact": False, "named": False}, seen
        assert any("ran the on-call rotation" in t["why"] for t in tag_info(ext, url))  # it is there, in page.js's world
        with stack.context.expect_page() as opened:  # the green tag's source, opened by the background on jobwatch's page
            assert press_tag(ext, url, "Your story ↗")
        opened.value.wait_for_url("**/#cite/story/on-call/ran%20the%20on-call%20rotation/")
        opened.value.close()
        asked =[d["question"] for d in stack.server.drafts]
        assert not [q for q in asked if "authorized" in q or "sponsorship" in q or q == "Gender"]
        # the person's own change takes the mark off; Undo on the page empties a field; Looks right keeps it
        page.fill("#why", "My own words.")
        harness.wait_until(lambda: row(panel, "Why Initech").locator(".will").inner_text() == "Checked", 15, "the edit")
        assert press_tag(ext, url, "Undo")  # the checkboxes' mark (the essay's went with the edit)
        harness.wait_until(lambda: not page.is_checked("#ops1"), 15, "the undo")
        harness.wait_until(lambda: tier(panel, "Which have you run") == "need", 15, "the row to need you")
        assert press_tag(ext, url, "Looks right")
        assert len(tag_info(ext, url)) == 0 and page.is_checked("#way0")
        assert page.evaluate("window.__submits") == 0
        # a rescan keeps what the person wrote and the undo: nothing is drafted twice or put back
        panel.click("#rescan")
        panel.wait_for_selector(".row", state="attached", timeout=20000)
        assert page.input_value("#why") == "My own words." and not page.is_checked("#ops1")
        assert len([d for d in stack.server.drafts if d["question"] in ("Why Initech?", "Which have you run? Select all that apply.")]) == 2
    finally:
        ext.evaluate("() => chrome.storage.local.remove('autoDraft')")
        page.close()


def test_a_model_on_this_mac_suggests_without_asking_and_a_failure_shows_inline(stack, ext, panels):
    stack.server.drafts_at, stack.server.draft_error = {"label": "On this computer", "local": True}, "the model is not running"
    url = stack.url("jobs.ashbyhq.com", "/initech/9c3d/application")
    page = open_form(stack, ext, url)
    try:
        panel = start_panel(stack, panels, url)
        panel.wait_for_selector("#suggest-failed", timeout=15000)
        assert not panel.locator("#suggest-ask").count()  # nothing leaves the Mac: no question
        assert "Couldn't suggest answers: the model is not running" in panel.inner_text("#suggest-failed")
        why = row(panel, "Why Initech").inner_text()  # the reason is said once, not on every row
        assert "Not suggested: see the note at the top." in why and "the model is not running" not in why
        assert page.input_value("#why") == "" and len(tag_info(ext, url)) == 0
    finally:
        stack.server.drafts_at = {"label": "Claude", "local": False}
        page.close()


def test_a_generic_form_a_job_jobwatch_does_not_know(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    assert "On the page now" in row(panel, "Your city").inner_text()
    # an earlier essay, even to the same question, is shown to start from, not ticked
    assert "From your application to" in row(panel, "Describe a time").inner_text() and not ticked(panel, "Describe a time")
    fill_selected(panel)
    assert page.input_value("#fn") == "Jordan" and page.input_value("input[name=ln]") == "Rivera"  # label for, wrapping label
    assert page.input_value("input[name=mail]") == "jordan@example.com"  # aria-label
    assert page.input_value("input[name=ph]") == "+1 555 0100"  # aria-labelledby
    assert page.input_value("input[name=li]") == ""  # a guess from the placeholder alone: offered, not filled
    assert badge(panel, "LinkedIn profile URL") == "Your details" and not ticked(panel, "LinkedIn profile URL")
    assert page.input_value("input[name=c1]") == "Austin"  # already had a value
    assert page.input_value("#country") == "United States of America" and page.input_value("#st") == "Colorado"
    assert page.is_checked("input[name=sp][value='0']") and page.is_checked("input[name=rl][value='1']")  # fieldset legends
    assert page.input_value("#np") == "2 weeks" and page.input_value("#sal") == ""  # pay: offered, not filled
    assert page.input_value("#exp") == ""
    assert not page.is_checked("input[name=consent]") and not page.is_checked("input[name=area][value=a]")
    assert page.evaluate("window.__submits") == 0 and stack.server.submitted == []
    page.close()


PAY_WHY = "The posting's range is $150K to $190K, so I chose the midpoint, $170K, which is within your target."


def test_the_pay_figure_goes_in_marked_with_its_reason_and_the_floor_stays_in_the_panel(stack, ext, panels):
    """With Settings > Wait for my click > Pay unticked: the pay figure goes in with the suggestions."""
    stack.server.pay = {"value": 170000, "why": PAY_WHY, "panel": PAY_WHY + " It is at or over your floor of $140K."}
    ext.evaluate("() => chrome.storage.local.set({ autoDraft: true, hold: { pay: false, selfId: false } })")
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    try:
        panel = start_panel(stack, panels, url)
        harness.wait_until(lambda: page.input_value("#sal") == "170000", 15, "the pay figure in the form")
        harness.wait_until(lambda: "suggested to check" in panel.inner_text("#summary-line"), 15, "the summary to count it")
        assert badge(panel, "Desired salary") == "Pay suggestion" and "floor of $140K" in row(panel, "Desired salary").inner_text()
        assert row(panel, "Desired salary").locator(".will").inner_text() == "Suggested"
        # the reason shows in the tag's popover, in page.js's world; the page's own scripts find neither it nor the floor
        assert PAY_WHY in [t["why"] for t in tag_info(ext, url)]
        assert not any("140" in t["why"] or "floor" in t["why"] for t in tag_info(ext, url))
        html = page.evaluate("() => document.documentElement.outerHTML")
        # (no check for the tool's name here: this page is on 127.0.0.1, where jobwatch's own page bridge runs by design;
        # the Greenhouse test checks it on an employer's address)
        assert "within your target" not in html and "$140K" not in html
    finally:
        stack.server.pay = None
        ext.evaluate("() => chrome.storage.local.remove(['autoDraft', 'hold'])")
        page.close()


# A script of the employer's page watching the pay box: every input, change or focus, and any value it takes
WATCH_PAY = """() => { window.__seen = []; const box = document.getElementById('sal');
  for (const t of ['input', 'change', 'keydown', 'focus']) box.addEventListener(t, () => window.__seen.push([t, box.value]), true);
  setInterval(() => { if (box.value) window.__seen.push(['value', box.value]); }, 50); }"""


def test_held_pay_never_reaches_the_page_before_the_persons_click(stack, ext, panels):
    """Settings > Wait for my click > Pay (on by default): a site that saves a box as it changes sees nothing until Put
    in form, whatever a scan, a suggestion or Fill does; the reason stays in the panel until then."""
    stack.server.pay = {"value": 170000, "why": PAY_WHY, "panel": PAY_WHY + " It is at or over your floor of $140K."}
    ext.evaluate("() => chrome.storage.local.set({ autoDraft: true })")
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    try:
        page.evaluate(WATCH_PAY)
        panel = start_panel(stack, panels, url)
        card = panel.locator("#waiting [data-wait]").filter(has_text="Desired salary")
        assert card.locator(".wval").input_value() == "170000" and "floor of $140K" in card.inner_text()
        assert "1 waiting for you" in panel.inner_text("#summary-line") and row(panel, "Desired salary").count() == 0
        harness.wait_until(lambda: not panel.locator("#suggest-progress").count(), 20, "the suggestions to end")
        fill_selected(panel)
        page.wait_for_timeout(300)
        assert page.input_value("#sal") == "" and page.evaluate("window.__seen") == []
        assert not [t for t in tag_info(ext, url) if PAY_WHY in t["why"]]  # no tag and no reason before the click
        # the person's click, after changing the figure on the card
        card.locator(".wval").fill("172000")
        card.get_by_text("Put in form").click()
        harness.wait_until(lambda: page.input_value("#sal") == "172000", 10, "the pay after the click")
        harness.wait_until(lambda: PAY_WHY in [t["why"] for t in tag_info(ext, url)], 10, "the pay's mark and reason")
        # the page is marked before the panel is told the fill is done, so the card goes a moment after the mark
        harness.wait_until(lambda: not panel.locator("#waiting").count(), 10, "the card to go once the pay is in")
    finally:
        stack.server.pay = None
        ext.evaluate("() => chrome.storage.local.remove('autoDraft')")
        page.close()


def test_a_hostile_page_gets_nothing_it_hides_fakes_or_asks_a_model_for(stack):
    """The security review of 12/7, from a page that wants more than the person gives it (tools/hostile_check.py, which
    also checks a built package): questions it hides (off the page, see-through, clipped, shut, a dot, an upload with
    nothing showing, a see-through frame of another site, a field moved out of sight after the read) get no detail, pay,
    file or draft, and no row; a question written to the model is never drafted by itself; a Submit the page fakes keeps
    and records nothing; a tag's popover, selected, is not read by the page. What is in sight is filled as before."""
    assert hostile_check.check(stack) == {"leaks": [], "missed": []}


WORKDAY = "/en-US/Careers/job/Boulder-CO/Platform-Engineer_R1001/apply/applyManually"


def test_workday_work_experience_gets_each_jobs_own_dates_and_place(stack, ext, panels):
    """A split Month / Year date is one field named From or To, filled key by key from that role's own months; an
    earlier form's "Years" answer never goes in a Year box, and Location is that job's place, not home."""
    url = stack.url("initech.wd5.myworkdayjobs.com", WORKDAY)
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    questions = [q.strip() for q in panel.locator(".row .q").all_text_contents()]  # collapsed groups too
    assert "Month" not in questions and "Year" not in questions
    assert questions.count("From") == 2 and questions.count("To") == 2
    assert "04/2023-Present" not in panel.inner_text("body")
    fill_selected(panel)
    d = state(page)["dates"]
    assert (d["workExperience-1--startDate-dateSectionMonth-input"], d["workExperience-1--startDate-dateSectionYear-input"]) == ("04", "2022")
    assert not d.get("workExperience-1--startDate-dateSectionYear-input:invalid")
    assert "workExperience-1--endDate-dateSectionYear-input" not in d  # works there now: no To date
    assert state(page)["current1"] is True and page.is_hidden("[data-to='1']")
    assert page.input_value("#workExperience-1--jobTitle") == "Platform Engineer"
    assert page.input_value("#workExperience-1--companyName") == "Hooli"
    assert page.input_value("#workExperience-1--location") == "Golden, CO"  # the job's own place, not Boulder (home)
    assert (d["wx2-from-m"], d["wx2-from-y"], d["wx2-to-m"], d["wx2-to-y"]) == ("01", "2018", "03", "2022")
    assert page.input_value("#wx2-company") == "Globex" and page.input_value("#wx2-location") == "Fort Collins, CO"
    assert not page.is_checked("#wx2-current")
    assert state(page)["resume"] == "resume.pdf"  # the Resume/CV section's upload
    assert page.evaluate("document.querySelector('#cert-file').files.length") == 0  # never a resume in another upload
    assert page.evaluate("window.__submits") == 0
    page.close()


TAILORED = "Jordan_Rivera_Resume_Initech_Platform_Engineer.pdf"  # fake_server's tailored resume


def test_a_job_with_no_resume_of_its_own_gets_one_built_labeled_auto_draft_with_its_ats_and_score(stack, ext, panels):
    """No tailored resume yet: one is built at once (spinner and seconds), labeled an auto draft, with its ATS keywords
    and its resume score (plainly not ready yet while it runs), one click to open, and easy to swap or remove."""
    from datetime import UTC, datetime, timedelta
    stack.server.can_tailor, stack.server.tailor_delay = True, 2.0
    since = (datetime.now(UTC) - timedelta(seconds=65)).isoformat()
    stack.server.score_answers = [{"running": True, "since": since}]
    url = stack.url("job-boards.greenhouse.io", "/initech/jobs/4001")
    page = open_form(stack, ext, url)
    panel = harness.side_panel(stack, url)  # Fill this application pressed, the build watched while the answers go in
    panels.append(panel)
    panel.click("#scan")
    panel.wait_for_selector("#resume-building .spinner")
    assert panel.locator("#resume-tag").inner_text() == "Building..."
    panel.wait_for_function("() => document.querySelector('#resume-building .elapsed').textContent !== '0s'")
    assert not panel.locator("#resume-open").count()  # nothing to open yet, and Fill leaves it out meanwhile
    panel.wait_for_function("() => document.getElementById('resume-tag').textContent === 'Auto draft'", timeout=20000)
    card = panel.locator("#resume-card")
    # not ready to send: its headline and summary weren't written for this job, so it waits for you
    assert TAILORED in card.inner_text() and "weren't written for this job" in card.inner_text()
    assert len(stack.server.tailors) == 1
    panel.wait_for_selector("#resume-ats")
    assert panel.locator("#resume-ats").inner_text().startswith("Keywords: 2 of 4")
    panel.wait_for_selector("#resume-score")
    assert "Resume score not ready yet: scoring for 1m" in panel.locator("#resume-score").inner_text()
    assert stack.server.score_calls[0]["start"] is True and stack.server.score_calls[0]["url"] == url
    # one click opens the file to review before submitting
    with stack.context.expect_page() as opened:
        panel.locator("#resume-open").click()
    opened.value.close()

    panel.locator("#resume-use").click()  # "Attach it anyway"
    fill_selected(panel)
    harness.wait_until(lambda: state(page).get("resume") == TAILORED, 15, "the auto draft, attached anyway")
    assert page.evaluate("window.__submits") == 0
    # swap in the general resume, and Fill puts it in place of the draft
    panel.locator("#resume-swap").click()
    assert panel.locator("#resume-tag").inner_text() == "General" and "resume.pdf" in card.inner_text()
    assert panel.locator("#fill").inner_text() == "Fill 1 answer"
    fill_selected(panel)
    assert state(page)["resume"] == "resume.pdf"
    # and take it out of the form altogether
    panel.locator("#resume-remove").click()
    harness.wait_until(lambda: page.evaluate("document.querySelector('#resume').files.length") == 0, 10, "the file to be removed")
    harness.wait_until(lambda: "Not attached" in card.inner_text(), 10, "the card to say so")
    page.close()


def test_a_hand_tailored_resume_is_always_preferred_and_its_finished_score_shown(stack, ext, panels):
    stack.server.tailored, stack.server.auto_draft, stack.server.can_tailor = True, False, True
    stack.server.score_answers = [{"score": {"score": 74, "met": 5, "total": 7, "date": "2026-12-01", "version": "initech-platform-engineer", "by": "local"}}]
    url = stack.url("job-boards.greenhouse.io", "/initech/jobs/4001")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    panel.wait_for_selector("#resume-score")
    assert panel.locator("#resume-tag").inner_text() == "Tailored" and stack.server.tailors == []  # never rebuilt
    assert panel.locator("#resume-score").inner_text() == "Resume score 74/100, must-haves 5 of 7"
    fill_selected(panel)
    harness.wait_until(lambda: state(page).get("resume") == TAILORED, 15, "the tailored resume")
    page.close()


def test_a_resume_that_could_not_be_built_says_so_and_the_general_one_is_labeled(stack, ext, panels):
    stack.server.can_tailor, stack.server.tailor_error = True, "resume-kit build failed: a fact check didn't pass"
    url = stack.url("job-boards.greenhouse.io", "/initech/jobs/4001")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    panel.wait_for_selector("#resume-failed")
    assert "Couldn't build a tailored resume: resume-kit build failed: a fact check didn't pass" in panel.locator("#resume-failed").inner_text()
    assert panel.locator("#resume-tag").inner_text() == "None"
    assert not panel.locator("#resume-score").count()  # a score is of the job's own resume only
    # the general resume never goes in just because tailoring failed: Try again, or the person's own choice of it
    page.wait_for_timeout(500)
    assert "resume" not in state(page) and panel.locator("#resume-retry").count() == 1
    panel.locator("#resume-general").click()
    harness.wait_until(lambda: state(page).get("resume") == "resume.pdf", 15, "the general resume")
    assert panel.locator("#resume-tag").inner_text() == "General"
    page.close()


def test_a_build_refused_as_not_tracked_offers_to_save_the_posting_not_try_again(stack, ext, panels):
    """Seen live: "Couldn't build a tailored resume: jobwatch doesn't track this job yet", with only Try again (the same
    answer) and Attach general resume: the card's own button saves the posting and tailors."""
    stack.server.can_tailor, stack.server.tailor_error = True, NOT_TRACKED
    url = stack.url("job-boards.greenhouse.io", "/initech/jobs/4001")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    panel.wait_for_selector("#resume-failed")
    assert not panel.locator("#resume-retry").count() and panel.locator("#resume-build").count() == 1
    page.close()


def test_a_job_jobwatch_does_not_track_is_saved_and_gets_its_own_resume_on_one_press(stack, ext, panels):
    """Fill this application on a job jobwatch doesn't track: its posting is saved (as a job to apply to), a resume is
    built for it and goes in when ready. A page with no job description saves nothing and attaches nothing."""
    stack.server.can_tailor, stack.server.auto_draft, stack.server.general_for_unknown = True, False, True
    url = stack.url("jobs.lever.co", "/globex/9a8b7c/apply")
    page = open_form(stack, ext, url)
    start_panel(stack, panels, url)
    harness.wait_until(lambda: state(page).get("resume") == TAILORED, 20, "the tailored resume")
    saved = stack.server.postings[-1]
    assert saved["page_url"] == url and saved["only_with_text"] is True
    assert len(stack.server.tailors) == 1 and stack.server.submitted == []
    page.close()

    stack.server.tailored, stack.server.posting_text = False, False
    url = stack.url("jobs.lever.co", "/globex/1d2e3f/apply")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    panel.wait_for_selector("#resume-notext")
    assert "no job description" in panel.inner_text("#resume-notext") and len(stack.server.tailors) == 1
    page.wait_for_timeout(500)
    assert "resume" not in state(page) and panel.locator("#resume-add-posting").count() == 1
    panel.locator("#resume-general").click()
    harness.wait_until(lambda: state(page).get("resume") == "resume.pdf", 15, "the general resume, chosen")
    page.close()


def test_a_question_in_its_own_box_above_the_field_is_read(stack, ext, panels):
    """Rippling-style custom questions: the question is a paragraph in a sibling box a few levels above the field."""
    url = f"http://127.0.0.1:{stack.site_port}/nested.html"
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    assert row(panel, "Which agentic tools have you used hands-on").count() == 1
    assert row(panel, "how hooks, skills, plugins, or MCP servers work").count() == 1  # a long question too
    assert panel.locator(".row").filter(has_text="field 8").count() == 0  # never named after its id
    page.close()


def test_a_resume_box_opened_by_a_button_across_the_form_still_gets_the_resume(stack, ext, panels):
    """Breezy-style: "Upload Resume" at the top of the form, its file input far below with nothing of its own to see.
    The hidden-field rule keeps the other unseen upload out."""
    url = stack.url("careers.initech.example", "/far-upload.html")  # a job the fake jobwatch has a resume for
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    fill_selected(panel)
    assert page.evaluate("document.getElementById('main-attachment').files.length") == 1
    assert page.evaluate("document.getElementById('other').files.length") == 0
    page.close()


def test_what_a_form_says_about_ai_is_obeyed_and_cues_stay_in_the_panel(stack, ext, panels):
    url = stack.url("careers.initech.example", "/ai-wording.html")
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    panel.wait_for_selector(".cues li", state="attached", timeout=20000)
    assert panel.locator("#no-ai").count() == 1
    for question in ("type banana", "own words", "launch you led"):
        assert row(panel, question).get_by_role("button", name="Draft with jobwatch").count() == 0
    fill_selected(panel)
    assert page.input_value("#email") and [page.input_value(f"#{i}") for i in ("trap", "own", "plain")] == ["", "", ""]
    assert [d["question"] for d in stack.server.drafts] == ["In your own words, why Initech?"]  # for its cues only
    page.close()


def test_a_star_or_required_in_the_label_alone_marks_the_question_required(stack, ext, panels):
    url = stack.url("careers.initech.example", "/far-upload.html")
    page = open_form(stack, ext, url)
    start_panel(stack, panels, url)
    items = ext.evaluate("(tabId) => chrome.runtime.sendMessage({type: 'analyze', tabId})",
                         harness.tab_id_for(ext, url))["items"]
    required = {i["question"]: i["required"] for i in items}
    assert required["Town"] and required["Have you run on-call?"] and not required["Full name"]
    page.close()


def test_the_panel_says_when_jobwatch_is_missing(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    try:
        harness.pair(stack, stack.api_url, "")
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_function("() => document.getElementById('pair').textContent.includes('This needs jobwatch')")
        assert panel.locator("#scan").count() == 0  # nothing to fill from, so no button to press
        # the worker still refuses to scan without a token
        tab = harness.tab_id_for(ext, url)
        reply = ext.evaluate("(tabId) => chrome.runtime.sendMessage({type: 'analyze', tabId})", tab)
        assert not reply["ok"] and "Pair the extension with jobwatch" in reply["error"]
        status = ext.evaluate("chrome.runtime.sendMessage({type: 'status'})")
        assert status["paired"] is False

        harness.pair(stack, stack.api_url, "wrong")  # the panel notices the settings change
        panel.wait_for_function("() => document.getElementById('pair').textContent.includes('did not accept the token')")
        assert panel.locator("#scan").count() == 0

        harness.pair(stack, stack.api_url, harness.TOKEN)
        panel.wait_for_function("() => document.getElementById('pair').textContent.includes('paired ')")
        panel.wait_for_selector("#scan")
        assert panel.locator("#posting").count() == 1
    finally:
        harness.pair(stack, stack.api_url, harness.TOKEN)
        page.close()


def test_an_older_jobwatch_without_the_posting_call_gets_no_posting_button(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    stack.server.features = []  # what jobwatch 0.8.0's /ext/ping says: no features
    try:
        harness.pair(stack, stack.api_url, "")
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        harness.pair(stack, stack.api_url, harness.TOKEN)
        panel.wait_for_function("() => document.getElementById('pair').textContent.includes('paired ')")
        panel.wait_for_selector("#scan")  # filling still works
        assert panel.locator("#posting").count() == 0  # its call would fail on that jobwatch
    finally:
        stack.server.features = list(FEATURES)
        harness.pair(stack, stack.api_url, harness.TOKEN)
        page.close()


# --- Draft reply, on a demo LinkedIn conversation (demo/linkedin-messages.html) ---------------------------


@pytest.fixture
def reply_stack(stack):
    """The fake jobwatch's reply answer, put back after the test."""
    server = stack.server
    server.replies.clear()
    yield stack
    server.reply_answer = {}
    server.reply_status = 200
    server.reply_delay = 0.0
    server.features = list(FEATURES)


def reply_panel(stack, ext, panels, query: str = ""):
    """A demo conversation in a tab and the panel for it, with Draft reply showing. Returns (page, panel)."""
    url = stack.url("www.linkedin.com", f"/messaging/thread/2-abc/{query}")
    page = open_form(stack, ext, url)
    panel = harness.side_panel(stack, url)
    panels.append(panel)
    panel.wait_for_selector("#reply", state="visible", timeout=20000)
    return page, panel


def put_in_box(panel):
    panel.evaluate("() => document.getElementById('toast')?.remove()")
    panel.click("#reply-fill")
    panel.wait_for_selector("#toast", timeout=20000)
    return panel.inner_text("#toast")


def test_draft_reply_reads_the_open_thread_shows_where_it_was_written_and_never_sends(reply_stack, ext, panels):
    page, panel = reply_panel(reply_stack, ext, panels)
    try:
        panel.click("#reply")
        panel.wait_for_selector("#reply-text", timeout=60000)
        sent = reply_stack.server.replies[-1]
        assert sent["sender"] == "Dana Whitfield"
        assert sent["thread"].startswith("Dana Whitfield, Nov 12, 9:41 AM\nHi Jordan, I'm a recruiter at Northwind Talent.")
        assert "Jordan Rivera, Nov 12, 10:15 AM\nThanks Dana. Which client" in sent["thread"]
        assert sent["thread"].count("\n\n") == 3  # four messages, nothing else on the page
        # the panel says it was written on this Mac, shows the draft, the check-this notes and no warning
        assert "did not leave" in panel.inner_text("#reply-where")
        assert "pill local" in panel.get_attribute("#reply-where", "class")
        assert panel.input_value("#reply-text").startswith("Thanks Dana.")
        assert "Check this before you send" in panel.inner_text(".rows")
        assert panel.locator(".warnrow").count() == 0
        # it goes in LinkedIn's box (edited text included), and nothing is sent
        panel.fill("#reply-text", "Thanks Dana. Thursday works. What is the client and the range?")
        assert "In the message box" in put_in_box(panel)
        assert page.inner_text("[role=textbox]") == "Thanks Dana. Thursday works. What is the client and the range?"
        assert page.evaluate("[window.__clicks, window.__sent]") == [0, 0]
    finally:
        page.close()


@pytest.mark.parametrize("query", ["?live", "?nobox", "?overlay", "?live&overlay", "?shadow", "?live&shadow"])
def test_draft_reply_finds_the_thread_on_the_current_site_shape(reply_stack, ext, panels, query):
    page, panel = reply_panel(reply_stack, ext, panels, query)
    try:
        panel.click("#reply")
        panel.wait_for_selector("#reply-text", timeout=60000)
        sent = reply_stack.server.replies[-1]
        assert sent["sender"] == "Dana Whitfield"
        assert sent["thread"].count("\n\n") == 3
        assert "No conversation is open" not in panel.inner_text("#view")
        if query in ("?live", "?shadow", "?live&shadow"):  # filling is checked where there is one box; ?shadow is LinkedIn's bubble inside a shadow root
            assert "In the message box" in put_in_box(panel)
            assert page.evaluate("[window.__clicks, window.__sent]") == [0, 0]
            if "shadow" in query:
                assert page.evaluate("document.getElementById('interop-outlet').shadowRoot.querySelector('[contenteditable]').textContent").strip() != ""
    finally:
        page.close()


@pytest.mark.parametrize("query", ["?inmail", "?inmail&live", "?bare", "?frame", "?inmail&frame"])
def test_draft_reply_reads_an_inmail_a_page_without_linkedins_class_names_and_a_thread_in_a_frame(reply_stack, ext, panels, query):
    """The InMail shape (a subject above a message with line breaks), a page whose class names are all gone (structure
    and roles only) and a thread drawn in a frame: each is read, each reply goes in the box, and nothing is sent."""
    page, panel = reply_panel(reply_stack, ext, panels, query)
    try:
        panel.click("#reply")
        panel.wait_for_selector("#reply-text", timeout=60000)
        thread = reply_stack.server.replies[-1]["thread"]
        assert "No conversation is open" not in panel.inner_text("#view")
        if "inmail" in query:
            assert reply_stack.server.replies[-1]["sender"] == "Dana Whitfield"
            assert thread == ("Dana Whitfield, Today, 9:41 AM\nHi Jordan,\n\nI'm a recruiter at Northwind Talent hiring a Platform Engineer "
                              "for a client.\n\nWould you be open to a quick call this week?")
        else:
            assert "Hi Jordan, I'm a recruiter at Northwind Talent." in thread
            assert "The range is 140-150K base. Are you free Thursday?" in thread
            assert "Write a message" not in thread  # the box's own paragraph is not a message
        panel.fill("#reply-text", "Thanks Dana. Thursday works.")
        assert "In the message box" in put_in_box(panel)
        scope = page.frame_locator("#thread-frame") if "frame" in query else page
        assert scope.locator("[contenteditable]").inner_text() == "Thanks Dana. Thursday works."  # ?live has no role on the box
        if "frame" not in query:
            assert page.evaluate("[window.__clicks, window.__sent]") == [0, 0]
        else:
            assert page.frames[1].evaluate("[window.__clicks, window.__sent]") == [0, 0]
    finally:
        page.close()


def test_a_slow_draft_shows_a_spinner_and_a_ticking_counter_that_stop_when_it_returns(reply_stack, ext, panels):
    reply_stack.server.reply_delay = 3.5
    page, panel = reply_panel(reply_stack, ext, panels)
    try:
        panel.click("#reply")
        panel.wait_for_selector("#view .spinner")
        assert panel.inner_text("#elapsed") in ("0s", "1s")
        panel.wait_for_function("() => ['2s', '3s'].includes(document.getElementById('elapsed')?.textContent)", timeout=10000)
        panel.wait_for_selector("#reply-text", timeout=20000)
        assert panel.locator("#elapsed").count() == 0 and panel.locator(".spinner").count() == 0
    finally:
        page.close()


def test_the_counter_stops_when_the_draft_fails(reply_stack, ext, panels):
    reply_stack.server.reply_delay = 1.5
    reply_stack.server.reply_status = 500
    page, panel = reply_panel(reply_stack, ext, panels)
    try:
        panel.click("#reply")
        panel.wait_for_selector("#elapsed")
        panel.wait_for_function("() => document.getElementById('view').textContent.includes('the model is not answering')", timeout=20000)
        assert panel.locator("#elapsed").count() == 0
    finally:
        page.close()


def test_draft_reply_warns_when_the_thread_went_to_a_cloud_model(reply_stack, ext, panels):
    reply_stack.server.reply_answer = {"local": False, "model": "claude-test", "warnings": ["They asked for your pay: it is not in the draft."]}
    page, panel = reply_panel(reply_stack, ext, panels)
    try:
        panel.click("#reply")
        panel.wait_for_selector("#reply-text", timeout=60000)
        assert "pill cloud" in panel.get_attribute("#reply-where", "class")
        assert "sent to claude-test, off this Mac" in panel.inner_text("#reply-where")
        assert "They asked for your pay" in panel.inner_text(".warnrow")
    finally:
        page.close()


def test_draft_reply_without_a_draft_shows_only_the_warning(reply_stack, ext, panels):
    reply_stack.server.reply_answer = {"drafted": False, "reply": "", "notes": [], "warnings": ["Their message says no AI replies: write this one yourself."]}
    page, panel = reply_panel(reply_stack, ext, panels)
    try:
        panel.click("#reply")
        panel.wait_for_selector(".warnrow", timeout=60000)
        assert panel.locator("#reply-text").count() == 0 and panel.locator("#reply-fill").count() == 0
        assert "write this one yourself" in panel.inner_text(".warnrow")
    finally:
        page.close()


def test_draft_reply_when_the_users_message_is_last_offers_a_follow_up_only_on_request(reply_stack, ext, panels):
    reply_stack.server.reply_answer = {"drafted": False, "waiting": True, "reply": "", "notes": [],
                                       "warnings": ["Your message is the last one; there is nothing to reply to yet."]}
    page, panel = reply_panel(reply_stack, ext, panels)
    try:
        panel.click("#reply")
        panel.wait_for_selector("#reply-followup", timeout=60000)
        assert "nothing to reply to yet" in panel.inner_text(".warnrow") and panel.locator("#reply-text").count() == 0
        assert reply_stack.server.replies[-1]["followup"] is False
        assert reply_stack.server.replies[-1]["last"] == "Dana Whitfield"  # who wrote the thread's last message (the demo's)
        reply_stack.server.reply_answer = {"followup": True}
        panel.click("#reply-followup")
        panel.wait_for_selector("#reply-text", timeout=60000)
        assert reply_stack.server.replies[-1]["followup"] is True
        assert panel.locator("#reply-followup").count() == 0
    finally:
        page.close()


def test_draft_reply_says_when_the_server_fails_or_two_conversations_are_open(reply_stack, ext, panels):
    reply_stack.server.reply_status = 500
    page, panel = reply_panel(reply_stack, ext, panels, "?two")
    try:
        panel.click("#reply")
        # The progress line ("Reading the open conversation...") is a .msg too: wait for the words, not the class.
        panel.wait_for_function("() => document.getElementById('view').textContent.includes('More than one conversation is open')",
                                timeout=20000)
        assert "More than one conversation is open" in panel.inner_text("#view")
        assert reply_stack.server.replies == []  # nothing was sent while it was unclear which one
        page.click("#bubble [role=textbox]")  # the person picks one by clicking in its box
        panel.click("#reply")
        panel.wait_for_function("() => document.getElementById('view').textContent.includes('the model is not answering')")
        assert reply_stack.server.replies[-1]["sender"] == "Marcus Bell"
    finally:
        page.close()


def test_draft_reply_never_overwrites_what_the_person_typed_and_checks_the_thread(reply_stack, ext, panels):
    page, panel = reply_panel(reply_stack, ext, panels, "?filled")
    try:
        panel.click("#reply")
        panel.wait_for_selector("#reply-text", timeout=60000)
        assert "already has text" in put_in_box(panel)
        assert page.inner_text("[role=textbox]") == "Hi Dana,"
        panel.locator("#reply-replace").wait_for(state="visible")
        panel.evaluate("() => document.getElementById('toast')?.remove()")
        panel.click("#reply-replace")  # the person says to replace it
        panel.wait_for_selector("#toast")
        drafted = panel.input_value("#reply-text")
        assert page.inner_text("[role=textbox]") == drafted
        # a new message arrives meanwhile: the draft no longer answers the thread, so it is not put in the box again
        page.evaluate("() => { const p = document.createElement('p'); p.className = 'msg-s-event-listitem__body'; "
                      "p.textContent = 'Actually, the role is remote.'; document.querySelector('li:last-of-type').append(p); }")
        page.evaluate("() => { document.querySelector('[role=textbox]').innerHTML = ''; }")
        assert "changed" in put_in_box(panel)
        assert page.inner_text("[role=textbox]") == ""
        assert page.evaluate("[window.__clicks, window.__sent]") == [0, 0]
    finally:
        page.close()


def test_an_older_jobwatch_without_the_reply_call_gets_no_draft_reply_button(reply_stack, ext, panels):
    reply_stack.server.features = ["posting"]
    url = reply_stack.url("www.linkedin.com", "/messaging/thread/2-abc/")
    page = open_form(reply_stack, ext, url)
    try:
        panel = harness.side_panel(reply_stack, url)
        panels.append(panel)
        panel.wait_for_selector("#scan")
        assert panel.locator("#reply").count() == 0
    finally:
        page.close()


# --- ATS check and Cover letter, on the company's own careers page (demo/cover.html, demo/cover-file.html) -----------


def careers_panel(stack, ext, panels, path: str = "/openings/platform-engineer"):
    """The company's careers page for the demo job in a tab, and the panel for it. Returns (page, panel, url)."""
    url = stack.url("careers.initech.example", path)
    page = open_form(stack, ext, url)
    panel = harness.side_panel(stack, url)
    panels.append(panel)
    panel.wait_for_selector("#lead")
    return page, panel, url


def toast_text(panel) -> str:
    panel.wait_for_selector("#toast", timeout=20000)
    return panel.inner_text("#toast")


def test_the_page_company_and_title_go_to_jobwatch_so_it_can_tell_the_job(stack, ext, panels):
    page, panel, url = careers_panel(stack, ext, panels)
    try:
        panel.click("#scan")
        panel.wait_for_selector(".row", state="attached", timeout=20000)
        assert stack.server.contexts[-1] == {"url": url, "company": "Initech", "title": "Platform Engineer"}
    finally:
        page.close()


def test_ats_check_shows_what_a_screener_would_miss_and_tailors_on_request(stack, ext, panels):
    page, panel, url = careers_panel(stack, ext, panels)
    try:
        assert "dim" not in panel.get_attribute("#ats", "class") and "dim" not in panel.get_attribute("#cover", "class")
        panel.click("#ats")
        panel.wait_for_selector("#ats-score", timeout=20000)
        sent = stack.server.ats_calls[-1]
        assert sent == {"url": url, "company": "Initech", "title": "Platform Engineer"}
        assert panel.inner_text("#ats-score") == "2 of 4 real keywords in the resume"
        assert "pill cloud" in panel.get_attribute("#ats-score", "class")  # under 70: a warning colour
        assert row(panel, "What a screener would miss").locator(".kw").all_inner_texts() == ["Terraform *", "Kafka"]
        assert row(panel, "Found in the resume").locator(".kw").all_inner_texts() == ["Python *", "Kubernetes *"]
        assert "not tailored" in panel.inner_text("#ats-file")
        assert panel.locator("#matched-by").count() == 0
        assert "Initech" in panel.inner_text("#where")
        # the general resume was read, so a tailored one is offered; pressing it tailors, then checks that one
        panel.click("#ats-tailor")
        panel.wait_for_function("() => document.getElementById('ats-file')?.textContent.includes('tailored for this job')", timeout=20000)
        assert stack.server.tailors[-1]["company"] == "Initech" and TAILORED in panel.inner_text("#ats-file")
        assert panel.locator("#ats-tailor").count() == 0
        panel.click("#ats-again")
        panel.wait_for_selector("#ats-score", timeout=20000)
        assert len(stack.server.ats_calls) == 3
        assert page.evaluate("window.__submits") == 0 and stack.server.submitted == []
    finally:
        page.close()


def test_the_panel_says_when_a_job_was_matched_only_by_its_company_and_title(stack, ext, panels):
    stack.server.ats_answer = stack.server.cover_answer = {"matched_by": "name"}
    page, panel, url = careers_panel(stack, ext, panels)
    try:
        panel.click("#ats")
        panel.wait_for_selector("#matched-by", timeout=20000)
        assert "company and title" in panel.inner_text("#matched-by") and "Check it is the right one" in panel.inner_text("#matched-by")
        cover = harness.side_panel(stack, url)  # a second panel for the same tab
        panels.append(cover)
        cover.click("#cover")
        cover.wait_for_selector("#matched-by", timeout=30000)
        assert "company and title" in cover.inner_text("#matched-by")
    finally:
        page.close()


def test_a_page_for_a_job_jobwatch_does_not_track_says_what_to_do(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#ats")
        assert "dim" in panel.get_attribute("#ats", "class")  # not a job's page, but the tile still works
        for tile in ("ats", "cover"):
            panel.click(f"#{tile}")
            panel.wait_for_selector(".empty.home .msg", timeout=20000)
            assert "doesn't track this job yet: save the posting to jobwatch first" in panel.inner_text(".empty.home .msg")
            panel.wait_for_selector("#ats")
    finally:
        page.close()


def test_cover_letter_is_drafted_shown_and_put_in_the_form_but_never_submitted(stack, ext, panels):
    stack.server.cover_delay = 1.5
    page, panel, url = careers_panel(stack, ext, panels)
    try:
        panel.click("#cover")
        panel.wait_for_selector(".spinner")  # a slow local model shows the working view with its counter
        panel.wait_for_selector("#cover-text", timeout=30000)
        sent = stack.server.covers[-1]
        assert (sent["url"], sent["company"], sent["title"]) == (url, "Initech", "Platform Engineer")
        assert panel.input_value("#cover-text").startswith("Hello Initech team,")
        assert "pill local" in panel.get_attribute("#cover-where", "class") and "Nothing left it" in panel.inner_text("#cover-where")
        assert "Saved with the job as version 1" in panel.inner_text(".rows")
        assert "cover letter box" in panel.inner_text("#cover-box") and page.input_value("#cl") == ""  # nothing is put in until asked
        # the person edits the draft; what goes in the box is the edit
        panel.fill("#cover-text", "Hello Initech team,\n\nMy own words.")
        panel.click("#cover-fill")
        assert "In the cover letter box" in toast_text(panel)
        assert page.input_value("#cl") == "Hello Initech team,\n\nMy own words."
        assert page.evaluate("window.__submits") == 0 and stack.server.submitted == [] and stack.server.answers == []
        # another tone and a lean: a second version, asked for with those
        panel.select_option("#cover-tone", "warm")
        panel.fill("#cover-emphasis", "my platform work")
        panel.click("#cover-again")
        panel.wait_for_function("() => document.getElementById('cover-text') && document.getElementById('cover-tone').value === 'warm'", timeout=30000)
        assert (stack.server.covers[-1]["tone"], stack.server.covers[-1]["emphasis"]) == ("warm", "my platform work")
        assert "version 2" in panel.inner_text(".rows") and panel.input_value("#cover-emphasis") == "my platform work"
        panel.evaluate("() => document.getElementById('toast')?.remove()")
        panel.click("#cover-copy")
        assert toast_text(panel) in ("Copied.", "Couldn't copy. Select the text and copy it.")
    finally:
        page.close()


def test_cover_letter_leaves_what_the_person_typed_until_asked_to_replace_it(stack, ext, panels):
    page, panel, _url = careers_panel(stack, ext, panels, "/openings/platform-engineer?typed")
    try:
        panel.click("#cover")
        panel.wait_for_selector("#cover-text", timeout=30000)
        assert "text in it already" in panel.inner_text("#cover-box")
        assert panel.locator("#cover-replace").is_hidden()
        panel.click("#cover-fill")
        assert "already has text" in toast_text(panel)
        assert page.input_value("#cl") == "Already typed by the person."
        panel.locator("#cover-replace").wait_for(state="visible")
        panel.evaluate("() => document.getElementById('toast')?.remove()")
        panel.click("#cover-replace")
        assert "In the cover letter box" in toast_text(panel)
        assert page.input_value("#cl").startswith("Hello Initech team,")
        assert page.evaluate("window.__submits") == 0
    finally:
        page.close()


def test_a_form_that_takes_the_cover_letter_as_a_file_offers_attach_as_a_pdf_not_fill(stack, ext, panels):
    page, panel, _url = careers_panel(stack, ext, panels, "/openings/file")
    try:
        panel.click("#cover")
        panel.wait_for_selector("#cover-text", timeout=30000)
        assert panel.locator("#cover-fill").count() == 0 and panel.locator("#cover-copy").count() == 1
        assert panel.locator("#cover-attach").count() == 1
        assert "as a file" in panel.inner_text("#cover-box")
        assert page.evaluate("document.getElementById('cl').files.length") == 0
    finally:
        page.close()


def test_a_page_with_no_cover_letter_box_offers_only_copy(stack, ext, panels):
    page, panel, _url = careers_panel(stack, ext, panels, "/careers")  # the embedded Greenhouse form: no such box
    try:
        panel.click("#cover")
        panel.wait_for_selector("#cover-text", timeout=30000)
        assert panel.locator("#cover-fill").count() == 0 and "No cover letter box" in panel.inner_text("#cover-box")
    finally:
        page.close()


def test_fill_drafts_a_cover_letter_only_for_a_form_that_asks_for_one(stack, ext, panels):
    """Prepare no longer drafts letters ahead of time: the one Fill press drafts it when the form has a cover letter
    field and the job has no letter, puts it in the box and shows it; a form with no such field calls no model."""
    stack.server.cover_delay = 2.0
    page, panel, _url = careers_panel(stack, ext, panels)
    try:
        panel.click("#scan")
        panel.wait_for_selector("#cover-working .elapsed", timeout=20000)  # its seconds while the model writes
        panel.wait_for_function("() => document.getElementById('cover-tag')?.textContent === 'In the form'", timeout=30000)
        assert page.input_value("#cl").startswith("Hello Initech team,")
        assert panel.inner_text("#cover-letter").startswith("Hello Initech team,")
        assert stack.server.cover_drafted == 1 and any(c.get("reuse") is True for c in stack.server.covers)
        assert page.evaluate("window.__submits") == 0 and stack.server.submitted == []
    finally:
        page.close()
    calls = len(stack.server.covers)
    url = stack.url("job-boards.greenhouse.io", "/initech/jobs/4001")  # a form with no cover letter field
    page = open_form(stack, ext, url)
    try:
        panel = start_panel(stack, panels, url)
        assert panel.locator("#cover-card").count() == 0
        assert len(stack.server.covers) == calls and stack.server.cover_drafted == 1
    finally:
        page.close()


def test_a_cover_letter_written_by_a_cloud_model_says_so_and_no_draft_shows_only_why(stack, ext, panels):
    stack.server.cover_answer = {"local": False, "model": "a-cloud-model"}
    page, panel, _url = careers_panel(stack, ext, panels)
    try:
        panel.click("#cover")
        panel.wait_for_selector("#cover-text", timeout=30000)
        assert "pill cloud" in panel.get_attribute("#cover-where", "class")
        assert "written by a-cloud-model, off this Mac" in panel.inner_text("#cover-where")
        stack.server.cover_answer = {"drafted": False, "letter": "", "version": None, "model": None,
                                     "warnings": ["No draft: the local model isn't running. Start it with `local-llm`, then draft again."]}
        panel.click("#cover-again")
        panel.wait_for_selector(".warnrow", timeout=30000)
        assert "local model isn't running" in panel.inner_text(".warnrow")
        assert panel.locator("#cover-text").count() == 0 and panel.locator("#cover-fill").count() == 0
        assert panel.locator("#cover-again").count() == 1
    finally:
        page.close()


def test_an_older_jobwatch_gets_no_ats_or_cover_tile(stack, ext, panels):
    url = stack.url("careers.initech.example", "/openings/platform-engineer")
    page = open_form(stack, ext, url)
    stack.server.features = ["posting", "reply", "import-list"]  # jobwatch 0.12: no ats, no cover
    try:
        harness.pair(stack, stack.api_url, "")
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        harness.pair(stack, stack.api_url, harness.TOKEN)
        panel.wait_for_function("() => document.getElementById('pair').textContent.includes('paired ')")
        panel.wait_for_selector("#scan")
        assert panel.locator("#ats").count() == 0 and panel.locator("#cover").count() == 0
        # a call made anyway: that jobwatch answers an unknown path "not found", and the worker says to update it
        tab = harness.tab_id_for(ext, url)
        for call, name in (("ats", "ATS check"), ("cover", "Cover letter")):
            reply = ext.evaluate("([type, tabId]) => chrome.runtime.sendMessage({type, tabId})", [call, tab])
            assert reply["ok"] is False and f"too old for {name}. Update jobwatch" in reply["error"]
    finally:
        stack.server.features = list(FEATURES)
        harness.pair(stack, stack.api_url, harness.TOKEN)
        page.close()


def test_nothing_is_put_in_the_page_and_a_new_page_asks_for_a_rescan(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    assert page.locator("#jobwatch-panel").count() == 0  # the review lives in the side panel, not the page
    page.goto(stack.url("jobs.lever.co", "/initech/6f1b2c/apply"))
    panel.wait_for_selector("#scan")
    assert panel.locator(".row").count() == 0 and "changed" in panel.locator(".empty .msg").inner_text()
    panel.click("#scan")  # and scanning again reads the new page
    panel.wait_for_selector(".row", state="attached", timeout=20000)
    assert badge(panel, "Full name") == "Your details"
    assert page.evaluate("window.__submits") == 0 and stack.server.submitted == []
    page.close()


def test_a_step_that_replaces_the_form_in_place_is_scanned_again(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/steps.html"
    page = open_form(stack, ext, url)
    panel = start_panel(stack, panels, url)
    assert row(panel, "First name").count() == 1 and row(panel, "notice period").count() == 0
    page.click("#next")  # Save and Continue: the next step replaces the first, the address stays
    panel.wait_for_selector(".row:has-text('notice period')", state="attached", timeout=20000)  # no press of the button
    assert row(panel, "First name").count() == 0
    assert page.url == url
    # a step the panel read by itself is never filled without a press: it offers Fill
    page.wait_for_timeout(500)
    assert page.input_value("#np") == "" and panel.locator("#fill").inner_text().startswith("Fill ")
    assert fill_selected(panel)  # and the rows fill this step, not "the page changed"
    assert page.input_value("#np") == "2 weeks"
    assert stack.server.submitted == []
    page.close()


def test_the_panel_follows_the_active_tab(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    panel = stack.extension_page("sidepanel.html")  # not pinned: it reads whichever tab is active
    panels.append(panel)
    page = open_form(stack, ext, url)
    page.bring_to_front()  # the form's tab becomes the active one; the panel follows without being told
    panel.click("#scan")  # it scans the tab it followed to, not a tab it was told about
    panel.wait_for_selector(".row", state="attached", timeout=20000)
    assert "On the page now" in row(panel, "Your city").inner_text()
    page.close()


def test_store_assets_have_the_sizes_the_web_store_requires(tmp_path, pw):
    try:
        written = {p.name: p for p in store_assets.build(tmp_path, playwright=pw)}
    except harness.BrowserUnavailable as exc:
        pytest.skip(str(exc))
    shots = {f"screenshot-{n}.png" for n in ("1-on-form", "2-why", "3-check", "4-pairing", "5-list-import", "6-imported")}
    assert set(written) == shots | {"promo-small.png", "promo-marquee.png", "icon128.png"}
    sizes = {"promo-small.png": store_assets.PROMO, "promo-marquee.png": store_assets.MARQUEE, "icon128.png": (128, 128)}
    for name, path in written.items():
        png = path.read_bytes()
        assert struct.unpack(">II", png[16:24]) == sizes.get(name, store_assets.SCREEN), name


def test_the_panel_leads_with_the_page_and_dims_the_tiles_that_do_not_suit_it(stack, ext, panels):
    form = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, form)
    try:
        panel = harness.side_panel(stack, form)
        panels.append(panel)
        panel.wait_for_selector("#lead")
        assert "idle" in panel.get_attribute("#lead", "class") and panel.locator("#lead-go").count() == 0
        assert panel.locator(".tile").count() >= 4  # every action stays, dimmed
        assert "dim" in panel.get_attribute("#scan", "class")
        lever = stack.url("jobs.lever.co", "/initech/6f1b2c/apply")
        page.goto(lever)
        panel = harness.side_panel(stack, lever)
        panels.append(panel)
        panel.wait_for_selector("#lead.form")
        assert panel.inner_text("#lead h2") == "Application form" and "Initech" in panel.inner_text("#lead .detail")
        assert "dim" not in panel.get_attribute("#scan", "class") and "dim" in panel.get_attribute("#reply", "class")
        panel.click("#lead-go")  # the lead card's button does what the Fill tile does
        panel.wait_for_selector(".row", state="attached", timeout=20000)
    finally:
        page.close()


LADDERS_LIST = "/recommended"  # demo/ladders-jobs.html (page 1, a Next link) then ladders-jobs-2.html: made-up jobs


def test_a_ladders_list_is_read_page_by_page_and_sent_with_its_pages_as_references(stack, ext, panels):
    """Read the jobs on this list on Ladders: the panel leads with the list, offers no passive mode (no content script
    there), reads each page, follows the Next link, leaves out the open job's pane and its similar jobs, and sends
    each job with its Ladders page (a reference) and the pay as Ladders shows it (an estimate, for jobwatch's note)."""
    url = stack.url("www.theladders.com", LADDERS_LIST)
    page = open_form(stack, ext, url)
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#lead.list")
        assert panel.inner_text("#lead h2") == "Job list" and panel.inner_text("#lead .detail") == "Ladders"
        assert panel.locator("#list-pages").count() == 1 and panel.locator("#passive-on").count() == 0
        assert "dim" not in panel.get_attribute("#import-list", "class") and "dim" in panel.get_attribute("#passive-import", "class")
        pages = panel.locator("#list-pages")
        assert pages.get_attribute("max") == "30"
        for typed, kept in (("99", "30"), ("25", "25")):  # past the cap is clamped; a value above the old 10 is kept
            pages.fill(typed)
            pages.press("Tab")
            assert pages.input_value() == kept
            assert panel.locator("#list-pages-note").is_visible() == (typed == "99")  # the note shows under the box, until the next edit
        panel.click("#lead-go")
        panel.wait_for_selector(".row .badge", state="attached", timeout=60000)
        records = stack.server.imports[-1]["records"]
        assert [r["id"] for r in records] == ["90000001", "90000002", "90000003", "90000004", "90000006"]
        assert {r["source"] for r in records} == {"ladders"}
        first = records[0]
        assert (first["title"], first["company"], first["location"], first["pay"]) == (
            "Staff Platform Engineer", "Initech", "Remote", "$150K — $190K")
        assert first["url"] == "https://www.theladders.com/job/staff-platform-engineer-initech-virtual-travel_90000001"
        assert records[2]["location"] == "Boulder, CO (Hybrid)" and records[2]["pay"] == ""
        assert records[4]["company"] == "Soylent" and records[4]["location"] == "Denver, CO (In-Person)"  # page 2
        assert "Ladders: 5 jobs" in panel.inner_text("body")
    finally:
        stack.server.imports.clear()
        stack.server.imported.clear()
        page.close()


def test_a_list_jobwatch_is_still_taking_in_is_followed_even_by_a_panel_opened_again(stack, ext, panels):
    """The panel follows jobwatch's run with its progress and seconds, however long it takes; opened again meanwhile it
    follows the same run (nothing is sent twice), and shows what it did once it ends."""
    url = stack.url("www.theladders.com", LADDERS_LIST)
    page = open_form(stack, ext, url)
    stack.server.import_hold = True
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#lead.list")
        panel.click("#lead-go")
        panel.wait_for_selector("#progress:has-text('3 of 12')", timeout=60000)
        assert panel.locator(".working .spinner").count() == 1 and panel.inner_text("#elapsed").endswith("s")
        panel.reload()
        panel.wait_for_selector("#progress:has-text('3 of 12')", timeout=30000)
        assert panel.locator("#list-finished").is_visible()  # the run kept how the reading ended
        stack.server.import_hold = False
        panel.wait_for_selector(".row .badge", state="attached", timeout=30000)
        assert "Ladders: 5 jobs" in panel.inner_text("body") and len(stack.server.imports) == 1
    finally:
        stack.server.import_hold = False
        stack.server.imports.clear()
        stack.server.imported.clear()
        page.close()


def test_a_next_link_to_a_page_with_no_jobs_ends_the_list_and_leaves_the_tab_on_the_last_one(stack, ext, panels):
    url = stack.url("www.theladders.com", LADDERS_LIST)
    empty = "**/jobs/search-jobs**"
    stack.context.route(empty, lambda route: route.fulfill(content_type="text/html", body="<h1>No results found</h1>"))
    page = open_form(stack, ext, url)
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#lead.list")
        panel.click("#lead-go")
        panel.wait_for_selector("#list-pages-read", timeout=60000)
        assert panel.inner_text("#list-pages-read").startswith("Read 1 of ")
        page.wait_for_url(url, timeout=20000)
    finally:
        stack.context.unroute(empty)
        stack.server.imports.clear()
        stack.server.imported.clear()
        page.close()


def test_the_mygreenhouse_applications_page_is_read_as_it_scrolls_and_the_missing_are_added_on_a_click(stack, ext, panels):
    """On my.greenhouse.io's Applications page the panel leads with Applications, reads every card (the list loads more
    as it scrolls), sends each application with its status and how long ago, shows what jobwatch is missing and has
    under another status, and adds the missing ones as applied only when the button is pressed."""
    url = stack.url("my.greenhouse.io", "/applications")
    page = open_form(stack, ext, url)
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#lead.list")
        assert panel.inner_text("#lead h2") == "Applications" and panel.inner_text("#lead .detail") == "MyGreenhouse"
        assert panel.locator("#passive-on").count() == 0
        panel.click("#lead-go")
        panel.wait_for_selector("#applications", timeout=60000)
        records = stack.server.imports[-1]["records"]
        assert [r["id"] for r in records] == ["9001", "9002", "9003", "9004", "9005"]
        assert {r["kind"] for r in records} == {"application"} and records[1]["applied"] == "Last week"
        assert (records[0]["title"], records[0]["company"], records[0]["status"]) == ("Staff Security Engineer", "Initech", "Applied")
        text = panel.inner_text("#applications")
        assert "MyGreenhouse applications: 5" in text and "1 same in jobwatch, 2 with another status, 2 missing" in text
        assert "Globex Corporation: Detection Engineer" in text and "applied Last week, about 2026-11-01" in text
        assert stack.server.added_applications == []  # nothing is added until the button is pressed
        assert panel.inner_text("#apps-add") == "Add 2 as applied"
        panel.click("#apps-add")
        panel.wait_for_selector("#apps-done:not(:empty)", timeout=20000)
        assert "2 added as applied" in panel.inner_text("#apps-done")
        assert [a["company"] for a in stack.server.added_applications] == ["Globex Corporation", "Soylent"]
    finally:
        stack.server.imports.clear()
        stack.server.added_applications.clear()
        page.close()


def test_the_mygreenhouse_recommended_jobs_are_read_with_their_boards(stack, ext, panels):
    url = stack.url("my.greenhouse.io", "/dashboard")
    page = open_form(stack, ext, url)
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#lead.list")
        assert panel.inner_text("#lead h2") == "Job list" and panel.inner_text("#lead .detail") == "MyGreenhouse"
        panel.click("#lead-go")
        panel.wait_for_selector(".row .badge", state="attached", timeout=60000)
        records = stack.server.imports[-1]["records"]
        assert [(r["board"], r["id"]) for r in records] == [("initechinc", "4100001"), ("globex", "4100002"), ("hooli", "4100004")]
        assert records[0]["pay"] == "$150,000 - $190,000" and records[0]["posted"] == "2 weeks ago"
        assert "MyGreenhouse: 3 jobs" in panel.inner_text("body")
    finally:
        stack.server.imports.clear()
        stack.server.imported.clear()
        page.close()


def test_a_jobwatch_that_does_not_know_ladders_reads_no_ladders_list(stack, ext, panels):
    """An older jobwatch would put Ladders' pay estimate in the job's pay: its panel offers no button on Ladders, and
    still reads the other sites."""
    url = stack.url("www.theladders.com", LADDERS_LIST)
    page = open_form(stack, ext, url)
    stack.server.features = ["posting", "reply", "import-list", "ats", "cover"]  # jobwatch 0.12: no list-ladders
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#lead.list")
        assert "too old to read Ladders lists" in panel.inner_text("#list-old")
        assert panel.locator("#lead-go").count() == 0 and panel.is_disabled("#import-list")
        page.goto(stack.url("www.linkedin.com", "/jobs/collections/recommended"))
        panel = harness.side_panel(stack, stack.url("www.linkedin.com", "/jobs/collections/recommended"))
        panels.append(panel)
        panel.wait_for_selector("#lead.list")
        assert panel.locator("#lead-go").count() == 1 and panel.locator("#list-old").count() == 0
    finally:
        stack.server.features = list(FEATURES)
        page.close()


def test_the_theme_chosen_in_settings_is_the_one_the_panel_wears(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#lead")
        assert panel.evaluate("document.documentElement.getAttribute('data-theme')") is None  # System first
        options = stack.extension_page("options.html")
        options.select_option("#theme", "dark")
        panel.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'dark'")
        options.select_option("#theme", "system")
        panel.wait_for_function("() => document.documentElement.getAttribute('data-theme') === null")
        # the text size reaches the panel and the settings page
        options.select_option("#text-size", "larger")
        panel.wait_for_function("() => document.documentElement.style.zoom === '1.3'")
        assert options.evaluate("document.documentElement.style.zoom") == "1.3"
        options.select_option("#text-size", "default")
        panel.wait_for_function("() => document.documentElement.style.zoom === ''")
        options.close()
    finally:
        page.close()


def test_pip_is_in_the_panel_unless_jobwatch_hides_it(stack, ext, panels):
    url = f"http://127.0.0.1:{stack.site_port}/generic.html"
    page = open_form(stack, ext, url)
    try:
        panel = harness.side_panel(stack, url)
        panels.append(panel)
        panel.wait_for_selector("#lead .mascot", state="visible")  # the empty state's Pip
        assert panel.is_visible("header .pip")
        stack.server.mascot = False  # display.mascot: false in the watchlist
        panel.reload()
        panel.wait_for_selector("#lead .mascot", state="hidden")
        panel.wait_for_selector("header .pip", state="hidden")
    finally:
        stack.server.mascot = True
        ext.evaluate("() => chrome.storage.local.remove('mascot')")
        page.close()


def test_panel_states_are_captured_for_every_kind_of_page(tmp_path, pw):
    try:
        written = {p.name for p in panel_states.capture(tmp_path, playwright=pw)}
    except harness.BrowserUnavailable as exc:
        pytest.skip(str(exc))
    assert {f"panel-{k}-{t}-narrow.png" for k in ("form", "thread", "list", "posting", "idle") for t in ("light", "dark")} <= written
    assert {"panel-list-light-wide.png", "panel-not-paired-light-narrow.png", "options-light.png"} <= written
    assert all((tmp_path / name).stat().st_size > 2000 for name in written)
    shots = {p.name for p in panel_states.suggestions(tmp_path, playwright=pw)}
    assert shots == {"after-panel-ask-light.png", "after-panel-light.png", "after-panel-dark.png", "after-form.png"}


def test_two_lists_picture_is_captured(tmp_path, pw):
    try:
        shot = two_lists.capture(tmp_path / "two-lists.png", playwright=pw)
    except harness.BrowserUnavailable as exc:
        pytest.skip(str(exc))
    assert shot.stat().st_size > 20000


def test_demo_video_is_a_narrated_1280x800_mp4(tmp_path, pw):
    slidecast = pytest.importorskip("slidecast")
    try:
        ffmpeg = slidecast.find_ffmpeg()
    except slidecast.FFmpegNotFound:
        pytest.skip("ffmpeg not available")
    import subprocess

    import demo_video

    try:
        out = demo_video.record(tmp_path / "demo.mp4", voice="silent", playwright=pw)
    except harness.BrowserUnavailable as exc:
        pytest.skip(str(exc))
    probe = subprocess.run([ffmpeg, "-i", str(out)], capture_output=True, text=True).stderr
    assert "1280x800" in probe and "Audio: aac" in probe
    # The hook, the steps from the extensions page to Submit, the trust, start and end cards: about two minutes.
    assert demo_video.TITLE_SECONDS + 20 < slidecast.probe_duration(out, ffmpeg=ffmpeg) < 150
    assert (tmp_path / "demo_poster.jpg").is_file()


# --- Read posting from jobwatch's own page: a tab behind this one, only that card changes ----------------------

LINKEDIN_TABS = "async () => (await chrome.tabs.query({url: '*://www.linkedin.com/*'})).map((t) => ({id: t.id, active: t.active}))"


def read_from_jobwatch(stack, query: str):
    """jobwatch's (demo) Today page, scrolled down to its card, and the card's Read posting pressed for a demo posting."""
    from urllib.parse import quote

    posting = stack.url("www.linkedin.com", f"/jobs/view/4000000001/{query}")
    page = stack.context.new_page()
    page.goto(f"{stack.api_url}/demo/today?posting={quote(posting, safe='')}")
    page.evaluate("() => window.scrollTo(0, 1200)")
    stack.server.postings.clear()
    page.click("#read")
    return page


def test_read_posting_from_jobwatchs_page_opens_behind_and_changes_only_that_card(stack, ext):
    page = read_from_jobwatch(stack, "")
    try:
        tabs = harness.wait_until(lambda: ext.evaluate(LINKEDIN_TABS), what="the posting's tab")
        assert [t["active"] for t in tabs] == [False]  # behind the page, never in front of it
        mine = ext.evaluate("async (u) => (await chrome.tabs.query({})).find((t) => t.url.startsWith(u)).active", stack.api_url)
        assert mine is True
        harness.wait_until(lambda: page.evaluate("() => window.answers.length"), what="the extension's answer")
        assert page.evaluate("() => window.answers[0]") == {
            "type": "jobwatch:read-posting-done", "key": "demo", "ok": True, "closed": True, "has_text": True,
            "said": "Filled in from Greenhouse; scoring now"}
        assert page.inner_text("#state") == "closed"  # the card changed ...
        assert page.evaluate("() => window.scrollY") == 1200  # ... and the page stayed where it was
        (sent,) = stack.server.postings
        assert sent["linkedin"] == "4000000001" and sent["closed"] is True
        assert sent["text"].startswith("For our client, Initech")
        harness.wait_until(lambda: not ext.evaluate(LINKEDIN_TABS), timeout=15, what="the posting's tab to close itself")
    finally:
        page.close()


def test_the_extension_answers_the_pages_ping_with_what_it_can_do(stack, ext):
    """The page picks its way to read from this attribute, which the bridge sets from the service worker's `ping`."""
    page = stack.context.new_page()
    try:
        page.goto(f"{stack.api_url}/demo/today")
        harness.wait_until(lambda: page.evaluate("() => document.documentElement.dataset.jobwatchCaps") is not None,
                           what="the capabilities")
        assert page.evaluate("() => document.documentElement.dataset.jobwatchCaps") == "readInBackground autoRead neutralMarker"
    finally:
        page.close()


def test_an_open_posting_read_from_jobwatchs_page_says_so(stack, ext):
    page = read_from_jobwatch(stack, "?open=1")
    try:
        harness.wait_until(lambda: page.evaluate("() => window.answers.length"), what="the extension's answer")
        assert page.inner_text("#state") == "read"
        assert stack.server.postings[0]["closed"] is False
        harness.wait_until(lambda: not ext.evaluate(LINKEDIN_TABS), timeout=15, what="the posting's tab to close itself")
    finally:
        page.close()


def test_a_local_page_that_is_not_jobwatch_cannot_open_tabs_through_the_bridge(stack, ext):
    """Any local page gets the bridge; the extension answers only the one on jobwatch's own address and port."""
    page = stack.context.new_page()
    try:
        page.goto(stack.url("127.0.0.1", "/linkedin-jobs.html"))
        page.evaluate("""(u) => { window.answers = [];
          window.addEventListener('message', (e) => e.data && e.data.type === 'jobwatch:read-posting-done' && window.answers.push(e.data));
          window.postMessage({type: 'jobwatch:read-posting', key: 'x', url: u}, location.origin); }""",
                      stack.url("www.linkedin.com", "/jobs/view/4000000001/"))
        harness.wait_until(lambda: page.evaluate("() => window.answers.length"), what="the refusal")
        answer = page.evaluate("() => window.answers[0]")
        assert answer["ok"] is False and "Only your own jobwatch page" in answer["error"]
        assert ext.evaluate(LINKEDIN_TABS) == []
    finally:
        page.close()


# --- the pause notice's "Open the tab" ---------------------------------------------------------------------------

STOP_FOR_A_PERSON = """async ([site, name]) => {
  const p = (n) => String(n).padStart(2, '0'), d = new Date();
  const day = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  await chrome.storage.local.set({ autoRead: { day, linkedin: 1, indeed: 0, rechecks: 0, tried: [], noText: 0, mode: 'on', nextAt: 0,
    current: null, pausedDay: day, pausedKind: 'signin', pausedSite: site, queued: 0, serverOn: true, deferred: false, last: null,
    pausedReason: `Auto-read paused: ${name} asked for a sign-in. Resumes tomorrow, or press Resume after you check ${name}.` } });
}"""
TAB_ACTIVE = "async (id) => (await chrome.tabs.get(id)).active"


TAB_IDS = "async () => (await chrome.tabs.query({})).map((t) => t.id)"
CLOSE_TABS_OTHER_THAN = "async (keep) => { for (const t of await chrome.tabs.query({})) if (!keep.includes(t.id)) await chrome.tabs.remove(t.id); }"
FORGET_THE_STOP = "async () => { await chrome.storage.local.remove('autoRead'); await chrome.storage.session.remove('autoReadKept'); }"


def stop_with_a_kept_tab(stack, ext):
    """A LinkedIn tab the browser kept open for a person, and the auto-reader stopped for a sign-in: (its page, its tab id).
    The tab is found by its own address: another test's LinkedIn tab (the front page one a press opens) may still be closing."""
    kept = stack.context.new_page()
    address = stack.url("www.linkedin.com", "/jobs/view/4000000001/")
    kept.goto(address)
    tab_id = harness.tab_id_for(ext, address)
    ext.evaluate(STOP_FOR_A_PERSON, ["linkedin", "LinkedIn"])
    ext.evaluate("async (id) => chrome.storage.session.set({ autoReadKept: { linkedin: { tabId: id, at: Date.now() } } })", tab_id)
    return kept, tab_id


# A press brings the tab forward before the panel hears back and reads the status again. A tab moved in between is seen
# by that late read, which rightly replaces the button, here under the next click. `__settled` says the press's own read
# is in.
WATCH_THE_PRESS = """() => {
  const real = chrome.runtime.sendMessage.bind(chrome.runtime);
  let answered = false;
  window.__settled = false;
  chrome.runtime.sendMessage = async (msg) => {
    const readsBack = answered && msg.type === 'autoReadStatus';
    const reply = await real(msg);
    if (msg.type === 'autoReadOpenTab') answered = true;
    if (readsBack) window.__settled = true;
    return reply;
  };
}"""


# A status read that comes in after the tab was moved but before the press rightly replaces "Open the tab" with the "moved"
# note, and the click then has nothing to land on. So reads asked for from here on wait until the press is on its way (one
# already asked for is let in first).
HOLD_READS_UNTIL_THE_PRESS = """async () => {
  const real = chrome.runtime.sendMessage.bind(chrome.runtime);
  await real({ type: 'autoReadStatus' });
  let press;
  const pressed = new Promise((done) => { press = done; });
  window.__held = 0;
  chrome.runtime.sendMessage = async (msg) => {
    if (msg.type === 'autoReadStatus') { window.__held += 1; await pressed; }
    if (msg.type === 'autoReadOpenTab') press();
    return real(msg);
  };
}"""
TOUCH_THE_STOP = """async () => {
  const { autoRead } = await chrome.storage.local.get('autoRead');
  await chrome.storage.local.set({ autoRead: { ...autoRead, queued: autoRead.queued + 1 } });
}"""


def test_the_pause_notice_brings_the_kept_tab_forward_and_says_when_it_was_moved(stack, ext, panels):
    page, panel, _url = careers_panel(stack, ext, panels)
    tabs = ext.evaluate(TAB_IDS)
    try:
        kept, tab_id = stop_with_a_kept_tab(stack, ext)
        panel.wait_for_selector("#auto-open-tab")
        assert "Auto-read paused: LinkedIn asked for a sign-in" in panel.inner_text("#auto-read")
        page.bring_to_front()
        harness.wait_until(lambda: not ext.evaluate(TAB_ACTIVE, tab_id), what="the kept tab to be behind")
        panel.evaluate(WATCH_THE_PRESS)
        panel.click("#auto-open-tab")
        harness.wait_until(lambda: ext.evaluate(TAB_ACTIVE, tab_id), what="the kept tab to come to the front")
        panel.wait_for_function("() => window.__settled === true")
        # the person took that tab to a page of their own: it is no longer ours, so say so and offer the front page instead
        panel.evaluate(HOLD_READS_UNTIL_THE_PRESS)
        kept.goto(stack.url("careers.initech.example", "/"))
        panel.click("#auto-open-tab")
        panel.wait_for_selector("#auto-tab-note")
        assert "LinkedIn tab was moved or closed" in panel.inner_text("#auto-tab-note")
        assert panel.locator("#auto-open-tab").count() == 0
        count = ext.evaluate("async () => (await chrome.tabs.query({})).length")
        panel.click("#auto-open-front")
        harness.wait_until(lambda: ext.evaluate("async () => (await chrome.tabs.query({})).length") == count + 1, what="the front page's tab")
        assert kept.url.startswith(stack.url("careers.initech.example", "/"))  # never navigated away or closed by the panel
    finally:
        ext.evaluate(FORGET_THE_STOP)
        ext.evaluate(CLOSE_TABS_OTHER_THAN, tabs)  # the kept tab and the front page a press opened, as the browser sees them
        page.close()


SLOW_OPEN_TAB_ANSWER = """() => {
  const real = chrome.runtime.sendMessage.bind(chrome.runtime);
  window.__answered = false;
  chrome.runtime.sendMessage = async (msg) => {
    const reply = await real(msg);
    if (msg.type === 'autoReadOpenTab') { await new Promise((done) => setTimeout(done, 600)); window.__answered = true; }
    return reply;
  };
}"""


def test_the_pause_notice_is_drawn_once_when_the_press_and_a_storage_change_both_refresh_it(stack, ext, panels):
    """Pressing "Open the tab" on a tab that was moved makes the service worker forget it: that storage change refreshes the
    notice at once, and the press refreshes it again when its own answer arrives. Both say the same words, so the second
    must not draw them again: a button replaced under the pointer loses the click (a detached element on a busy runner)."""
    page, panel, _url = careers_panel(stack, ext, panels)
    tabs = ext.evaluate(TAB_IDS)
    try:
        kept, _tab_id = stop_with_a_kept_tab(stack, ext)
        panel.wait_for_selector("#auto-open-tab")
        panel.evaluate(HOLD_READS_UNTIL_THE_PRESS)
        kept.goto(stack.url("careers.initech.example", "/"))  # the person took the tab to a page of their own
        ext.evaluate(TOUCH_THE_STOP)  # as on a busy runner: a storage change lands between the move and the press
        panel.wait_for_function("() => window.__held > 0")
        panel.evaluate(SLOW_OPEN_TAB_ANSWER)  # the press hears back after the storage change has redrawn the notice
        panel.click("#auto-open-tab")
        panel.wait_for_selector("#auto-tab-note")
        button = panel.locator("#auto-open-front").element_handle()
        panel.wait_for_function("() => window.__answered === true")
        panel.evaluate("async () => { await chrome.runtime.sendMessage({ type: 'autoReadStatus' }); }")  # the press's refresh is in
        assert button.evaluate("(node) => node.isConnected"), "the notice was drawn again over the button the person pressed"
        assert panel.locator("#auto-open-front").count() == 1
    finally:
        ext.evaluate(FORGET_THE_STOP)
        ext.evaluate(CLOSE_TABS_OTHER_THAN, tabs)
        page.close()


# --- a busy button shows a spinner and the seconds -----------------------------------------------------------------


def test_the_draft_button_shows_a_spinner_and_the_seconds_and_is_restored_after_a_failure_and_a_draft(stack, ext, panels):
    url = stack.url("jobs.lever.co", "/initech/6f1b2c/apply")
    page = open_form(stack, ext, url)
    try:
        panel = start_panel(stack, panels, url)
        button = row(panel, "Current company").locator("button.small")
        assert button.inner_text() == "Draft with jobwatch"
        # a failure: the spinner and the seconds while it waits, then the button as it was, and the error shown
        stack.server.draft_delay, stack.server.draft_error = 2.2, "jobwatch's model is not running"
        button.click()
        panel.wait_for_selector(".row button.busy .spinner")
        assert button.is_disabled() and button.inner_text().startswith("Drafting...")
        panel.wait_for_function("() => /Drafting\\.\\.\\.\\s*[1-9]\\d*s/.test(document.querySelector('.row button.busy').textContent)", timeout=10000)
        panel.wait_for_selector(".row .meta.bad", state="attached")
        assert "Not drafted: jobwatch's model is not running" in row(panel, "Current company").inner_text()  # on the row, not a toast
        assert panel.locator(".row .spinner").count() == 0 and panel.locator(".row button.busy").count() == 0
        assert button.inner_text() == "Draft with jobwatch" and button.is_enabled()
        # a draft, with reduced motion asked for: the spinner stands still, the seconds still count
        panel.emulate_media(reduced_motion="reduce")
        stack.server.draft_error = ""
        panel.evaluate("() => document.getElementById('toast')?.remove()")
        button.click()
        panel.wait_for_selector(".row button.busy .spinner")
        assert panel.evaluate("() => getComputedStyle(document.querySelector('.row button.busy .spinner')).animationName") == "none"
        panel.wait_for_function("() => /Drafting\\.\\.\\.\\s*[1-9]\\d*s/.test(document.querySelector('.row button.busy').textContent)", timeout=10000)
        panel.wait_for_selector(".badge.draft")
        assert panel.locator(".row .spinner").count() == 0 and panel.locator(".row button.busy").count() == 0
        assert row(panel, "Current company").get_by_role("button", name="Draft again").count() == 1
    finally:
        page.close()
