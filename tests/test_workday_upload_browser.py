"""Workday's "Resume/CV" step keeps the files it has taken as a list of rows ("Successfully Uploaded!" and a trash icon);
no file input holds them. Fill, or a read of the step again, must not attach the resume a second time while a row for it
is on the page (made-up page and file). Skipped without Playwright's Chromium.

Assumed about Workday's markup: the dropzone's input is `file-upload-input-ref`; each file taken is a
`file-upload-item` row with the name, its size, a `file-upload-successful` line and a delete button; a change event on
the input adds the row.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

import base64
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
SCRIPTS = [(EXT / n).read_text(encoding="utf-8") for n in ("logic.js", "workday.js", "fill-check.js", "page.js")]
URL = "https://initech.wd5.myworkdayjobs.com/en-US/Careers/job/Boulder-CO/Platform-Engineer_R1001/apply/applyManually"
NAME = "Jordan_Rivera_Resume_Initech_Platform_Engineer.pdf"

ROW = f"""<div data-automation-id="file-upload-item"><div><span data-automation-id="file-upload-item-name">{NAME}</span><span>91.69 KB</span></div>
<div data-automation-id="file-upload-successful">Successfully Uploaded!</div><button type="button" data-automation-id="delete-file" aria-label="Delete file"></button></div>"""

PAGE = """<h2>Resume/CV &amp; Supplemental Materials</h2><div data-automation-id="formField-resume"><label for="resume-in">Upload a file (5MB max)<abbr>*</abbr></label>
<div data-automation-id="file-upload-drop-zone" class="dropzone">Drop files here or <input type="file" id="resume-in" data-automation-id="file-upload-input-ref"></div>
<div id="rows">@@ROWS@@</div></div>
<script>
window.__uploads = 0;
document.getElementById('resume-in').addEventListener('change', (e) => {
  window.__uploads += 1; // Workday takes the file from the input, then lists it as a row of its own
  document.getElementById('rows').insertAdjacentHTML('beforeend', @@ROW@@.replace('%NAME%', e.target.files[0].name));
  e.target.value = '';
});
</script>"""


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        yield b
        b.close()


def open_step(browser, rows: str):
    page = browser.new_page()
    row_template = ROW.replace(NAME, "%NAME%")
    page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8",
                                                body=f"<!doctype html><html><body>{PAGE.replace('@@ROWS@@', rows).replace('@@ROW@@', repr(row_template))}</body></html>"))
    page.goto(URL)
    for s in SCRIPTS:
        page.add_script_tag(content=s)
    return page


def fill_resume(page) -> dict:
    """Read the step as the panel does, plan, and press Fill for the resume row: (the plan's row, the page's answer)."""
    return page.evaluate("""async ([name, b64]) => {
  const { fields } = await JWPage.scan();
  const row = JW.buildPlan(fields, {}, [], { resume: name })[0];
  const got = (await JWPage.fill([{ id: row.id, kind: 'file', resume: { name, type: 'application/pdf', b64 } }]))[0];
  return { row: { filled: row.filled, listed: row.listed, checked: row.checked }, got };
}""", [NAME, base64.b64encode(b"%PDF-1.4 made up").decode()])


def test_a_resume_the_page_already_lists_is_not_uploaded_again_and_one_it_does_not_is_uploaded_once(browser):
    page = open_step(browser, ROW)
    try:
        first = fill_resume(page)
        assert first["row"] == {"filled": True, "listed": NAME, "checked": False}  # the panel: "Already on the page"
        again = fill_resume(page)  # Fill pressed again, or the step read again
        assert again["got"]["already"] and page.evaluate("window.__uploads") == 0
        assert page.locator("[data-automation-id=file-upload-item]").count() == 1  # nothing taken off the page either
    finally:
        page.close()
    page = open_step(browser, "")
    try:
        first = fill_resume(page)
        assert first["row"]["filled"] is False and first["got"]["ok"] and not first["got"].get("already")
        assert page.evaluate("window.__uploads") == 1
        fill_resume(page)  # the row Workday drew now shows it
        fill_resume(page)
        assert page.evaluate("window.__uploads") == 1
    finally:
        page.close()
