"""The one button the extension presses: the page's Add Another under Work Experience (add-entry.js), once per role the work
history has and the form lacks, each new entry filled (grow-entries.js). Run here as the background runs it, on a made-up
Workday-shaped step; the page's Save and Continue, and a delete button, are never pressed. Skipped without Playwright's
Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_workday_experience_browser import EDUCATION, HEAD, HISTORY, URL, _job

sync_api = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
SCRIPTS = [(EXT / n).read_text(encoding="utf-8") for n in ("logic.js", "workday.js", "fill-check.js", "page.js", "add-entry.js", "grow-entries.js")]
THIRD = {"title": "Analyst", "company": "Umbrella", "location": "Boulder, CO",
         "start": {"month": "06", "year": "2012"}, "end": {"month": "12", "year": "2017"}, "current": False}

SCRIPT = r"""<script>
window.__pressed = []; let counter = 3;
document.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) window.__pressed.push(b.id || b.dataset.automationId); }, true);
document.getElementById('add').addEventListener('click', () => {
  counter += 1;
  const shown = [...document.querySelectorAll('h3')].filter((h) => /^Work Experience \d+$/.test(h.textContent)).length + 1;
  const tpl = document.createElement('div');
  tpl.innerHTML = @@TPL@@.replaceAll('workExperience-0', 'workExperience-' + counter).replaceAll('Work Experience 0', 'Work Experience ' + shown);
  setTimeout(() => document.getElementById('add').before(...tpl.childNodes), 80); // drawn a moment after the press
});
</script>"""

# One entry, the Add Another button after it, a Delete beside the entry, and Save and Continue at the foot. Add Another
# draws the next entry (its ids numbered by the site's own counter) before itself, as Workday does.
STEP = f"""{HEAD}{_job(3, 1)}<button type="button" data-automation-id="delete-entry" aria-label="Delete">Delete</button>
<button type="button" data-automation-id="add-button" id="add">Add Another</button>{EDUCATION}
<button type="button" data-automation-id="bottom-navigation-next-button" id="next">Save and Continue</button></div>
""" + SCRIPT.replace("@@TPL@@", repr(_job(0, 0)))


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        yield b
        b.close()


def run(browser, history):
    page = browser.new_page()
    page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=f"<!doctype html><html><body>{STEP}</body></html>"))
    page.goto(URL)
    for s in SCRIPTS:
        page.add_script_tag(content=s)
    got = page.evaluate("""async (history) => {
  const read = async () => { const { fields } = await JWPage.scan(); return { items: JW.buildPlan(fields, {}, [], { workHistory: history }), workCount: history.length }; };
  const press = async () => JWAdd.press('work');
  const fill = async (items) => JWPage.fill(items.map(({ id, kind, value, source }) => ({ id, kind, value, source })));
  await fill((await read()).items.filter(JW.willFill)); // Fill, as the panel's press does
  const grown = await JWGrow.grow({ read, press, fill });
  return { grown, pressed: window.__pressed, titles: [...document.querySelectorAll('input[data-automation-id="jobTitle"]')].map((i) => i.value),
    companies: [...document.querySelectorAll('input[data-automation-id="company"]')].map((i) => i.value) };
}""", history)
    page.close()
    return got


def test_add_another_is_pressed_once_per_missing_role_and_each_entry_is_filled_but_nothing_else_is_pressed(browser):
    got = run(browser, [*HISTORY, THIRD])
    assert got["pressed"] == ["add", "add"]  # twice: no Save and Continue, no Delete
    assert got["titles"] == ["Platform Engineer", "SRE", "Analyst"] and got["companies"] == ["Initech", "Globex", "Umbrella"]
    assert [(e["n"], e["title"], e["filled"] == e["of"]) for e in got["grown"]["added"]] == [(2, "SRE", True), (3, "Analyst", True)]
    assert got["grown"]["stopped"] == ""


def test_with_as_many_entries_as_roles_nothing_is_pressed(browser):
    got = run(browser, HISTORY[:1])
    assert got["pressed"] == [] and got["grown"]["added"] == []
