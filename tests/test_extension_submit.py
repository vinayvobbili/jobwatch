"""A step-by-step application (demo/apply-steps.html, made up): recorded once the person's Submit is confirmed, though
the Review page already thanks them and the confirmation comes in a modal after the address moves; and offered as a
button when nothing confirms it."""

from .test_extension_e2e import (  # noqa: F401  (the fixtures)
    ext,
    harness,
    open_form,
    panels,
    pw,
    stack,
    start_panel,
)

PATH = "/en-US/Careers/job/Boulder-CO/Platform-Engineer_JR-123-1/apply/applyManually"


def _to_review(stack, panels, query):  # noqa: F811
    url = stack.url("initech.wd5.myworkdayjobs.com", PATH + query)
    page = open_form(stack, None, url)
    panel = start_panel(stack, panels, url)
    page.fill("#first", "Jordan")
    page.click("#next")  # Save and Continue: a step, not an application
    page.wait_for_selector("#send")
    return url, page, panel


def test_a_stepped_submit_is_recorded_and_an_unconfirmed_one_is_offered(stack, ext, panels):  # noqa: F811
    url, page, panel = _to_review(stack, panels, "?error=1&filter=1")
    page.click("[data-automation-id=click_filter]")  # refused: the form says why
    page.wait_for_timeout(2500)
    assert stack.server.submitted == []
    page.click("[data-automation-id=click_filter]")
    harness.wait_until(lambda: stack.server.submitted, 15, "the application to be recorded")
    assert stack.server.submitted[0]["url"] == url  # the form's address, not the completed page's
    assert panel.locator("#unsure").is_hidden()
    page.close()

    stack.server.submitted.clear()
    url, page, panel = _to_review(stack, panels, "?quiet=1")
    page.click("#send")
    panel.wait_for_selector("#unsure-yes", timeout=20000)
    assert "Did you submit?" in panel.inner_text("#unsure") and stack.server.submitted == []
    panel.click("#unsure-yes")
    harness.wait_until(lambda: stack.server.submitted, 15, "the application to be marked applied")
    assert stack.server.submitted[0]["url"] == url
    panel.wait_for_selector("#unsure", state="hidden")
    page.close()


def test_a_thank_you_records_by_itself_only_after_an_application_form(stack, ext, panels):  # noqa: F811
    """demo/paged.html: an application whose name step was read pages earlier is recorded at its review page's thanks;
    a job-alerts form's "Thank you for your interest" is asked about, never recorded unasked."""
    url = stack.url("careers.initech.example", "/apply-pages")
    page = open_form(stack, None, url)
    panel = start_panel(stack, panels, url)  # reads My Information: a name field
    page.fill("#first", "Jordan")
    with page.expect_navigation():
        page.click("#go")  # Next: a page load to Review, which has no name or resume box
    harness.press_fill_this_application(panel)
    with page.expect_navigation():
        page.click("#go")
    harness.wait_until(lambda: stack.server.submitted, 15, "the application to be recorded")
    page.close()

    stack.server.submitted.clear()
    url = stack.url("careers.initech.example", "/alerts")
    page = open_form(stack, None, url)
    panel = start_panel(stack, panels, url)
    page.fill("#email", "sam@example.com")
    with page.expect_navigation():
        page.click("#go")
    # the card can show "Did you submit?" first on a slow runner: the thank-you page's reading (background.js marks the
    # pending one `held`) may land after the card's 8 seconds, and the card redraws to the question for it
    panel.locator("#unsure", has_text="Was this a job application?").wait_for(timeout=20000)
    assert stack.server.submitted == []
    panel.click("#unsure-yes")  # the person says it was: recorded, so a real one is never lost
    harness.wait_until(lambda: stack.server.submitted, 15, "the application to be marked applied")
    page.close()
