"""The panel's "Copy what jobwatch sees" (chrome-extension/structure.js): a form's structure with every value and name taken
out. Made-up person and school; what must survive is how a form is read (tags, ids, automation ids, labels), what must
not is anything the person typed, chose or uploaded. Skipped without Playwright's Chromium."""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SCRIPT = (Path(__file__).resolve().parent.parent / "chrome-extension" / "structure.js").read_text(encoding="utf-8")
PAGE = """<div data-automation-id="applyFlowPage"><h2>My Experience</h2><h3>Work Experience 1</h3>
<div data-automation-id="formField-jobTitle"><label for="t1">Job Title<abbr>*</abbr></label><input id="t1" data-automation-id="jobTitle" value="Jordan Rivera, Initech" aria-valuenow="42"></div>
<div data-automation-id="formField-startDate"><label>From</label><div data-automation-id="dateInputWrapper"><input id="m1" data-automation-id="dateSectionMonth-input" value="04" placeholder="MM"><div data-automation-id="dateSectionMonth-display" role="spinbutton">04</div></div></div>
<div data-automation-id="multiSelectContainer"><div data-automation-id="selectedItem" data-automation-label="Springfield State University">Springfield State University</div><input data-automation-id="searchBox"></div>
<button type="button" aria-haspopup="listbox" aria-label="Degree Select One Required" data-automation-id="degree">Bachelor's Degree</button>
<div data-automation-id="file-upload-item"><span>jordan_rivera_resume.pdf</span><button type="button" aria-label="Delete jordan_rivera_resume.pdf" data-automation-id="delete">Delete</button><a href="https://initech.example/me?id=1234567">profile</a></div>
<textarea id="d1">Ran the deploy pipeline for Initech</textarea><script>window.secret = "Jordan"</script><button type="button" data-automation-id="bottom-navigation-next-button">Save and Continue</button></div>"""


def test_structure_keeps_how_the_form_is_read_and_drops_what_the_person_put_in_it():
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        page = browser.new_page()
        page.set_content(f"<!doctype html><html><body>{PAGE}</body></html>")
        page.add_script_tag(content=SCRIPT)
        out = page.evaluate("JWStructure.snapshot()")
        empty = page.evaluate("() => { document.body.innerHTML = '<p>No fields</p>'; return JWStructure.snapshot(); }")
        browser.close()
    for kept in ('data-automation-id="formField-startDate"', 'data-automation-id="dateSectionMonth-input"', "Work Experience 1", "Job Title",
                 'data-automation-id="searchBox"', 'aria-haspopup="listbox"', 'placeholder="MM"', "Save and Continue", 'id="t1"', "Delete"):
        assert kept in out
    for gone in ("Jordan", "Rivera", "Initech", "Springfield", "04</div>", 'value="04"', "jordan_rivera", "1234567", "href=", "<script", "secret", "42", "Ran the deploy"):
        assert gone not in out, gone
    assert out.count("\n") > 10  # a tag a line
    assert empty == ""  # a frame with no field has nothing to copy
