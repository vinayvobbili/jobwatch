"""Workday's "My Experience" step as the real page lays it out (made-up data): h2/h3 headings that sit beside the field
boxes instead of wrapping them, ids numbered by Workday's own counter, From/To as Month / Year spin boxes with a calendar
button, and School or University as a search box with a list icon. What the extension's plan fills from the profile's
work history, and what it leaves to the person.

Assumed about Workday's markup (from its public pages, not a live one): each field is a `formField-*` div with a
`<label for>`; its input carries `data-automation-id` and an id numbered by Workday ("workExperience-3--jobTitle") that
need not equal the heading's number; the date is a `dateInputWrapper` of `dateSectionMonth-input` and
`dateSectionYear-input` boxes. Skipped without Playwright's Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
SCRIPTS = [(EXT / n).read_text(encoding="utf-8") for n in ("logic.js", "workday.js", "fill-check.js", "page.js")]
URL = "https://initech.wd5.myworkdayjobs.com/en-US/Careers/job/Boulder-CO/Platform-Engineer_R1001/apply/applyManually"

HISTORY = [
    {"title": "Platform Engineer", "company": "Initech", "location": "Boulder, CO", "description": "Ran the deploy pipeline.",
     "start": {"month": "04", "year": "2022"}, "end": None, "current": True},
    {"title": "SRE", "company": "Globex", "location": "Fort Collins, CO",
     "start": {"month": "01", "year": "2018"}, "end": {"month": "03", "year": "2022"}, "current": False},
]


def _date(label: str, key: str, n: int) -> str:
    return f"""<div data-automation-id="formField-{key}"><label>{label}<abbr>*</abbr></label>
<div data-automation-id="dateInputWrapper"><div data-automation-id="dateSectionMonth"><input id="workExperience-{n}--{key}-dateSectionMonth-input" data-automation-id="dateSectionMonth-input" role="spinbutton" placeholder="MM" aria-valuenow></div>/<div data-automation-id="dateSectionYear"><input id="workExperience-{n}--{key}-dateSectionYear-input" data-automation-id="dateSectionYear-input" role="spinbutton" placeholder="YYYY" aria-valuenow></div>
<button type="button" data-automation-id="datePickerButton" aria-label="Calendar"></button></div></div>"""


def _job(n: int, shown: int) -> str:
    """One entry: its heading is a sibling before the fields' box, and its ids carry Workday's own counter `n`."""
    return f"""<h3>Work Experience {shown}</h3><div data-automation-id="workExperience-{n}">
<div data-automation-id="formField-jobTitle"><label for="workExperience-{n}--jobTitle">Job Title<abbr>*</abbr></label><input type="text" id="workExperience-{n}--jobTitle" data-automation-id="jobTitle" aria-required="true"></div>
<div data-automation-id="formField-companyName"><label for="workExperience-{n}--companyName">Company<abbr>*</abbr></label><input type="text" id="workExperience-{n}--companyName" data-automation-id="company" aria-required="true"></div>
<div data-automation-id="formField-location"><label for="workExperience-{n}--location">Location</label><input type="text" id="workExperience-{n}--location" data-automation-id="location"></div>
<div data-automation-id="formField-currentlyWorkHere"><input type="checkbox" id="workExperience-{n}--currentlyWorkHere" data-automation-id="currentlyWorkHere"><label for="workExperience-{n}--currentlyWorkHere">I currently work here</label></div>
{_date("From", "startDate", n)}{_date("To", "endDate", n)}
<div data-automation-id="formField-roleDescription"><label for="workExperience-{n}--roleDescription">Role Description</label><textarea id="workExperience-{n}--roleDescription" data-automation-id="description"></textarea></div></div>"""


EDUCATION = """<h2>Education</h2><p>Before You Begin: The School or University field is not a dropdown. Type the first three letters of your school's name and press Enter</p>
<h3>Education 1</h3><div data-automation-id="educationSection-1">
<div data-automation-id="formField-schoolName"><label for="education-1--schoolName">School or University<abbr>*</abbr></label>
<div data-automation-id="multiSelectContainer"><input id="education-1--schoolName" data-automation-id="searchBox" placeholder="Search" aria-required="true"><button type="button" data-automation-id="promptIcon" aria-label="Show list"></button></div></div>
<div data-automation-id="formField-degree"><label for="education-1--degree">Degree<abbr>*</abbr></label><select id="education-1--degree" aria-required="true"><option value="">Select One</option><option>Bachelor's</option><option>Master's</option></select></div>
</div>"""

HEAD = '<div data-automation-id="applyFlowPage"><h2>My Experience</h2><h2>Work Experience</h2><p>Add your work history, newest first.</p>'
ADD = '<button type="button" data-automation-id="add-button">Add Another</button>'
STEP = f"{HEAD}{_job(3, 1)}{ADD}{EDUCATION}</div>"


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        yield b
        b.close()


def plan(browser, html: str, history=HISTORY) -> list[dict]:
    """The plan's rows for what the page script reads in `html`, given the work history as the extension gets it."""
    page = browser.new_page()
    try:
        page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=f"<!doctype html><html><body>{html}</body></html>"))
        page.goto(URL)
        for s in SCRIPTS:
            page.add_script_tag(content=s)
        return page.evaluate("""async (history) => {
  const { fields } = await JWPage.scan();
  return JW.buildPlan(fields, {}, [], { workHistory: history });
}""", history)
    finally:
        page.close()


def test_work_experience_is_filled_from_the_work_history_and_the_school_search_is_left_to_you(browser):
    """The heading beside the fields' box names the entry (not Workday's own id counter, 3 here); every box of it is
    read, From and To as dates; the school search box gets no answer and says why."""
    rows = plan(browser, STEP)
    work = {r["question"]: (r["source"], r["value"]) for r in rows if r["entry"] == 1}
    assert work == {
        "Job Title": ("work", "Platform Engineer"), "Company": ("work", "Initech"), "Location": ("work", "Boulder, CO"),
        "I currently work here": ("work", "Yes"), "From": ("work", "04/2022"), "To": ("none", ""),
        "Role Description": ("work", "Ran the deploy pipeline."),
    }
    school = next(r for r in rows if r["question"] == "School or University")
    assert school["entry"] is None and school["edu"] == 1 and school["source"] == "none" and "first three letters" in school["note"]  # no education on file


def test_the_next_entry_is_read_once_the_person_adds_it_and_the_step_is_told_to_read_again(browser):
    """jobwatch never presses Add Another: when the person does, Work Experience 2 is the profile's second role, and the
    panel is told the step grew so it reads again by itself."""
    page = browser.new_page()
    try:
        page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=f"<!doctype html><html><body>{STEP}</body></html>"))
        page.goto(URL)
        page.add_script_tag(content="window.__told = []; globalThis.chrome = { runtime: { id: 'x', sendMessage: (m) => { window.__told.push(m.type); return Promise.resolve(); } } };")
        for s in SCRIPTS:
            page.add_script_tag(content=s)
        page.evaluate("async () => { await JWPage.scan(); }")
        page.evaluate("""(html) => document.querySelector('[data-automation-id="add-button"]').insertAdjacentHTML('beforebegin', html)""", _job(4, 2))
        page.wait_for_function("() => window.__told.includes('formChanged')", timeout=5000)
        rows = page.evaluate("""async (history) => {
  const { fields } = await JWPage.scan();
  return JW.buildPlan(fields, {}, [], { workHistory: history });
}""", HISTORY)
        second = {r["question"]: r["value"] for r in rows if r["entry"] == 2}
        assert second["Job Title"] == "SRE" and second["Company"] == "Globex" and second["To"] == "03/2022"
    finally:
        page.close()
