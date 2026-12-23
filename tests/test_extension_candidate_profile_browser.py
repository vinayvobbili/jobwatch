"""An applicant-profile page on a company's own host (demo/candidate-profile.html, a made-up Initech): the tab a card's
Apply opened is that job's whatever its address, and the page's date picker, address and "ever employed by" question
are planned as the person would want: a start date never guessed, the missing street address said, "No" for the
employer question. The extension is loaded into Chromium against the fake jobwatch (chrome-extension/tools)."""

# ruff: noqa: F811, E501  (the e2e fixtures are imported, then named as the test's arguments; JS and page text)
from __future__ import annotations

from tests.test_extension_e2e import ext, harness, open_form, panels, pw, row, stack, start_panel, tier  # noqa: F401 (fixtures)

KEY = "ashby:initech/4f1c"  # the fake jobwatch's one job
PRESS_THEN_OPEN = """([u, link]) => { window.postMessage({ type: 'jobwatch:apply-pressed', key: 'ashby:initech/4f1c' }, location.origin);
  if (!link) return window.open(u, '_blank');
  const a = Object.assign(document.createElement('a'), { href: u, target: '_blank', rel: 'noopener' }); document.body.append(a); a.click(); }"""


def job_sent_for(stack, url: str):
    """The `job` the extension put on the context call for this page's address (None: it sent none)."""
    calls = [c for c in stack.server.contexts if c["url"] == url]
    assert calls, "the panel never asked jobwatch about the page"
    return calls[-1].get("job")


def test_a_tab_opened_by_apply_on_jobwatchs_page_is_that_job_on_any_host(stack, ext, panels):
    today = stack.context.new_page()
    try:
        today.goto(f"{stack.api_url}/demo/today")
        harness.wait_until(lambda: today.evaluate("() => document.documentElement.dataset.jobwatchCaps") is not None, what="the bridge")
        # the card's Apply as the page does it (a tab opened by script), and as the link is written (target _blank, noopener)
        for link, step in ((False, 2), (True, 4)):
            url = stack.url("apply.talent.example", f"/candidate/profile?step={step}")  # nothing in it names a job
            today.bring_to_front()  # the person presses it on the page they are looking at: Chrome names that tab the opener
            with stack.context.expect_page() as opened:
                today.evaluate(PRESS_THEN_OPEN, [url, link])
            form = opened.value
            form.wait_for_load_state()
            tab = harness.tab_id_for(ext, url)
            harness.wait_until(lambda tab=tab: ext.evaluate("async (t) => !!(await chrome.storage.session.get(`opened:${t}`))[`opened:${t}`]", tab),
                               what=f"the tab to be bound to the card's job (a {'link' if link else 'script-opened tab'})")
            start_panel(stack, panels, url)
            assert job_sent_for(stack, url) == KEY
            form.close()
        # a tab opened any other way is bound to nothing: its address and words are all jobwatch has
        url = stack.url("apply.talent.example", "/candidate/profile?step=3")
        by_hand = open_form(stack, ext, url)
        try:
            start_panel(stack, panels, url)
            assert job_sent_for(stack, url) is None
        finally:
            by_hand.close()
    finally:
        today.close()


def test_the_profile_pages_picker_address_and_employer_question_are_planned_for_the_person(stack, ext, panels):
    url = stack.url("careers.initech.example", "/candidate/profile")
    page = open_form(stack, ext, url)
    try:
        panel = start_panel(stack, panels, url)
        # the calendar box is a date, not a dropdown: nothing typed, nothing tried, and why it is yours said in Need you
        assert page.input_value("#start") == ""
        start = row(panel, "When can you start")
        assert tier(panel, "When can you start") == "need" and "never guesses a start date" in start.inner_text()
        assert "No matching option" not in panel.inner_text("body")
        # the street address is not in the settings: said, not left quietly empty; the city and ZIP they hold went in
        assert "Left for you: home address" in panel.inner_text("#blanks")
        assert page.input_value("#city") == "Boulder" and page.input_value("#zip") == "80301"
        assert page.input_value("#street") == ""
        assert page.eval_on_selector("#prior", "(el) => el.selectedOptions[0].textContent") == "No"
    finally:
        page.close()
