"""Workday's "My Experience" step as found after a page reload (made-up data): two entries the page kept, a third one
blank, and a profile with six roles. Seen live: the panel said "Filled! Nicely done." with Work Experience 3 empty and
three roles never added. Built on the real-shapes fixture (key-press-only dates, a Role Description that keeps only a
real edit), with an Add Another that draws the next entry a moment after the press, its ids on Workday's own counter.
Skipped without Playwright's Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_workday_real_shapes_browser import EDU, EDUCATION, SCRIPT, URL, date, text

sync_api = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
SCRIPTS = [(EXT / n).read_text(encoding="utf-8") for n in ("logic.js", "workday.js", "fill-check.js", "page.js", "add-entry.js", "grow-entries.js", "fill-state.js")]


def role(title: str, company: str, start: tuple[str, str], end: tuple[str, str] | None) -> dict:
    return {"title": title, "company": company, "location": "Boulder, CO", "description": f"Ran {company}'s reports.",
            "start": {"month": start[0], "year": start[1]}, "end": {"month": end[0], "year": end[1]} if end else None, "current": end is None}


HISTORY = [
    role("Staff Engineer", "Initech", ("03", "2023"), None),
    role("Senior Engineer", "Globex", ("08", "2021"), ("02", "2023")),
    role("Engineer", "Umbrella", ("05", "2018"), ("07", "2021")),
    role("Analyst", "Hooli", ("01", "2015"), ("04", "2018")),
    role("Junior Analyst", "Vandelay", ("06", "2012"), ("12", "2014")),
    role("Intern", "Acme", ("06", "2011"), ("08", "2011")),
]


def entry(n: int, shown: int, have: dict | None = None) -> str:
    """One entry, numbered `shown` on the page and `n` by Workday's counter; `have` is a role the page already holds."""
    def held(key: str, label: str, point) -> str:
        box = date(n, key, label)
        return box.replace('data-kind="keys"', f'data-kind="keys" data-month="{point["month"]}" data-year="{point["year"]}"') if have and point else box
    def kept(key: str, label: str, value: str, **kw) -> str:
        box = text(n, key, label, **kw)
        return box.replace("></textarea>", f">{value}</textarea>") if "<textarea" in box else box.replace(f'name="{key}"', f'name="{key}" value="{value}"')
    v = have or {}
    return f"""<div role="group" aria-labelledby="Work-Experience-{shown}-panel"><div><h4 id="Work-Experience-{shown}-panel">Work Experience {shown}</h4></div><div data-fkit-id="workExperience-{n}--null">
{kept("jobTitle", "Job Title", v.get("title", ""))}{kept("companyName", "Company", v.get("company", ""))}{kept("location", "Location", v.get("location", ""), req=False)}
<div data-automation-id="formField-currentlyWorkHere"><input type="checkbox" id="workExperience-{n}--currentlyWorkHere"{" checked" if v.get("current") else ""}><label for="workExperience-{n}--currentlyWorkHere">I currently work here</label></div>
<div><div>{held("startDate", "From", v.get("start"))}{"" if v.get("current") else held("endDate", "To", v.get("end"))}</div></div>{kept("roleDescription", "Role Description", v.get("description", ""), tag="textarea", req=False)}</div></div>"""


ADD = r"""
let counter = 30; // Workday's counter goes on after entries were deleted: never the entry's place on the page
window.__pressed = window.__pressed || [];
document.getElementById('add-work').addEventListener('click', () => {
  const shown = document.querySelectorAll('h4[id^="Work-Experience-"]').length + 1;
  const tpl = document.createElement('div');
  tpl.innerHTML = window.__entry.replaceAll('workExperience-0-', `workExperience-${++counter}-`).replaceAll('Work-Experience-0-', `Work-Experience-${shown}-`).replace('Work Experience 0', `Work Experience ${shown}`);
  // drawn a moment after the press, then faded in: its boxes are on the page before anyone can see them
  setTimeout(() => {
    const node = tpl.firstElementChild;
    node.style.opacity = '0';
    document.getElementById('work-list').append(node);
    window.__wire(node);
    setTimeout(() => { node.style.opacity = '1'; }, 600);
  }, 120);
});
"""


# Seen live: the Degree button's label points at nothing, so "required" is only in the button's own name ("Degree Select
# One Required"); a degree with no option of its kind leaves it on "Select One", which must be in Need you, not cheered
UNLABELLED_EDU = EDU.replace('<label for="education-4--degree">', "<label>")
DOCTORATE = [{**EDUCATION[0], "degree": "PhD in Physics", "level": "Doctorate"}]


def step(entries: str) -> str:
    return f"""<div data-automation-id="applyFlowPage"><h2>My Experience</h2><div data-automation-id="applyFlowMyExpPage">
<div role="group" aria-labelledby="Work-Experience-section"><h3 id="Work-Experience-section">Work Experience</h3><div id="work-list">{entries}</div>
<div><button type="button" data-automation-id="add-button" id="add-work">Add Another</button></div></div>{UNLABELLED_EDU}</div>
<button type="button" data-automation-id="pageFooterNextButton">Save and Continue</button></div>"""


# After a reload: the two entries the page kept (Globex and Initech's roles, as the page saved them), a third left blank
RELOADED = step(entry(5, 1, HISTORY[0]) + entry(9, 2, HISTORY[1]) + entry(14, 3))


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        yield b
        b.close()


def run(browser, html: str, history: list, education: list) -> dict:
    """Fill as the side panel does (sidepanel.js fill(): Fill, Add Another for each role the form lacks, read again, fill
    what the new read shows, check what the page kept), then what the page holds and what the panel would say."""
    page = browser.new_page()
    try:
        page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8",
                                                   body=f"<!doctype html><html><body>{html}<script>{SCRIPT}</script><script>window.__entry = {entry(0, 0)!r};{ADD}</script></body></html>"))
        page.goto(URL)
        for s in SCRIPTS:
            page.add_script_tag(content=s)
        return page.evaluate("""async ([history, education]) => {
  const counts = { workCount: history.length, eduCount: education.length, certCount: 0, addable: {} };
  const read = async () => { const { fields } = await JWPage.scan(); return { items: JW.buildPlan(fields, {}, [], { workHistory: history, education }), ...counts }; };
  const fill = async (rows) => JWPage.fill(rows.map(({ id, kind, value, source }) => ({ id, kind, value, source })));
  const first = await read();
  const results = await fill(first.items.filter(JW.willFill));
  for (const it of first.items) it.result = results.find((r) => r.id === it.id) || null;
  const grown = await JWGrow.grow({ read, press: async () => JWAdd.press('work'), fill, wait: (ms) => new Promise((r) => setTimeout(r, ms)) });
  const now = await read();
  JWFill.carry([...first.items, ...grown.tried], now.items);
  const late = now.items.filter((it) => (it.entry || it.edu) && JW.willFill(it));
  const lateResults = late.length ? await fill(late) : [];
  for (const it of late) it.result = lateResults.find((r) => r.id === it.id) || { ok: false, error: 'The page did not answer.' };
  JWFill.kept(now.items, JWPage.held());
  const lacking = JWFill.missing(now.items, counts, grown.stopped);
  const val = (k) => [...document.querySelectorAll(`[id$="--${k}"]`)].map((i) => i.value);
  return {
    titles: val('jobTitle'), companies: val('companyName'),
    errors: [...document.querySelectorAll('[data-automation-id="errorMessage"]')].map((e) => e.textContent),
    degree: document.getElementById('education-4--degree').textContent,
    added: grown.added.map((a) => a.n), stopped: grown.stopped, lacking,
    need: JW.leftBlank(now.items).map((it) => it.question), refused: JW.didntTake(now.items).map((it) => it.question),
    said: JWFill.outcome(now.items, { lacking }),
  };
}""", [history, education])
    finally:
        page.close()


@pytest.fixture(scope="module")
def done(browser):
    return run(browser, RELOADED, HISTORY, DOCTORATE)


def test_a_blank_entry_and_every_role_the_form_lacks_are_filled_after_a_reload(done):
    """The live miss: entry 3 blank and three roles never added while the panel cheered. Before the fix the new entry was
    read once while it faded in, given up on ("showed no boxes"), and the panel said "Filled! Nicely done."."""
    assert done["titles"] == [r["title"] for r in HISTORY]
    assert done["companies"] == [r["company"] for r in HISTORY]
    assert done["added"] == [4, 5, 6] and done["stopped"] == "" and done["lacking"] == []
    assert done["errors"] == []


def test_a_required_degree_left_on_select_one_is_in_need_you_and_never_cheered(done):
    """Seen live: Degree on "Select One" (required only in the button's own name), the panel cheering anyway."""
    assert done["degree"] == "Select One"
    assert any(q.startswith("Degree") for q in done["need"] + done["refused"])
    assert done["said"]["mood"] == "focused" and not done["said"]["text"].startswith("Filled!")
