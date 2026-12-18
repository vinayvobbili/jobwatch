"""Fill, end to end, on a made-up Workday-shaped My Experience step: the real plan (logic.js) and the real fill (page.js,
workday.js) run against pages that behave the way Workday's boxes are described to: dates in see-through boxes that build
their value from key presses, a MM/YYYY text box that does the same, a school search that lists on Enter, a Degree
dropdown that is a button opening a list. The markup is IMITATION (written from public descriptions, not copied from a
live form): what it proves is the code's handling of those behaviours. The panel's "Copy what jobwatch sees" exists to
replace it with a real page's structure. Made-up data only. Skipped without Playwright's Chromium.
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
    {"title": "Platform Engineer", "company": "Initech", "location": "Boulder, CO", "description": "- Ran the deploy pipeline.\n- Cut release time in half.",
     "start": {"month": "04", "year": "2022"}, "end": None, "current": True},
    {"title": "SRE", "company": "Globex", "location": "Fort Collins, CO", "description": "",
     "start": {"month": "01", "year": "2018"}, "end": {"month": "03", "year": "2022"}, "current": False},
]
EDUCATION = [{"school": "Springfield State University", "degree": "BS in Computer Science", "level": "Bachelor's", "field": "Computer Science", "year": "2017"}]

SPLIT = """<div data-automation-id="formField-{key}"><label>{label}<abbr>*</abbr></label>
<div data-automation-id="dateInputWrapper" style="position:relative;width:120px;height:34px;border:1px solid #999">
<div data-automation-id="dateSectionMonth" style="position:absolute;left:4px;top:4px"><input id="workExperience-{n}--{key}-dateSectionMonth-input" data-automation-id="dateSectionMonth-input" style="opacity:0;position:absolute;width:30px;height:24px"><div id="m-{n}-{key}" data-automation-id="dateSectionMonth-display" role="spinbutton" aria-label="Month">MM</div></div>
<div data-automation-id="dateSectionYear" style="position:absolute;left:50px;top:4px"><input id="workExperience-{n}--{key}-dateSectionYear-input" data-automation-id="dateSectionYear-input" style="opacity:0;position:absolute;width:50px;height:24px"><div id="y-{n}-{key}" data-automation-id="dateSectionYear-display" role="spinbutton" aria-label="Year">YYYY</div></div>
</div></div>"""
SINGLE = """<div data-automation-id="formField-{key}"><label for="workExperience-{n}--{key}">{label}<abbr>*</abbr></label><input id="workExperience-{n}--{key}" data-automation-id="{key}-text" placeholder="MM/YYYY" class="mask"></div>"""


def job(n: int, dates: str) -> str:
    fields = "".join(dates.format(n=n, key=k, label=lab) for k, lab in (("startDate", "From"), ("endDate", "To")))
    return f"""<h3>Work Experience {n}</h3><div data-automation-id="workExperience-{n}">
<div data-automation-id="formField-jobTitle"><label for="workExperience-{n}--jobTitle">Job Title<abbr>*</abbr></label><input id="workExperience-{n}--jobTitle"></div>
<div data-automation-id="formField-companyName"><label for="workExperience-{n}--companyName">Company<abbr>*</abbr></label><input id="workExperience-{n}--companyName"></div>
<div data-automation-id="formField-currentlyWorkHere"><input type="checkbox" id="workExperience-{n}--currentlyWorkHere"><label for="workExperience-{n}--currentlyWorkHere">I currently work here</label></div>
<div class="range" data-n="{n}">{fields}</div>
<div data-automation-id="formField-roleDescription"><label for="workExperience-{n}--roleDescription">Role Description</label><textarea id="workExperience-{n}--roleDescription"></textarea></div></div>"""


def school_box(name: str, label: str, n: int = 1) -> str:
    return f"""<div data-automation-id="formField-{name}"><label for="education-{n}--{name}">{label}</label><div data-automation-id="multiSelectContainer" data-list="{name}"><input id="education-{n}--{name}" data-automation-id="searchBox" placeholder="Search"><button type="button" aria-label="Show list" data-automation-id="promptIcon"></button></div></div>"""


EDU = f"""<h2>Education</h2><h3>Education 1</h3><div data-automation-id="educationSection-1">{school_box("schoolName", "School or University")}
<div data-automation-id="formField-degree"><label for="education-1--degree">Degree<abbr>*</abbr></label><button type="button" id="education-1--degree" aria-haspopup="listbox" aria-label="Degree Select One Required">Select One</button></div>
{school_box("fieldOfStudy", "Field of Study")}</div><button type="button" data-automation-id="add-button">Add Another</button>"""

SCRIPT = """<script>
window.__pressed = []; window.__lists = {schoolName: ['Springfield State University', 'Springfield State University Online', 'Springfield College'], fieldOfStudy: ['Computer Science', 'Computer Science and Engineering', 'Computer Engineering']};
document.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) window.__pressed.push(b.id || b.textContent.trim()); }, true);
// dates: a digit key builds the value (the key's default is taken), anything else is put back
document.querySelectorAll('[data-automation-id$="-input"], input.mask').forEach((box) => {
  let kept = '';
  box.addEventListener('focus', () => { kept = ''; });
  box.addEventListener('keydown', (e) => {
    if (!/^\\d$/.test(e.key)) return;
    e.preventDefault();
    const mask = box.classList.contains('mask');
    const year = /Year/.test(box.dataset.automationId || '');
    kept = (kept + e.key).slice(mask ? -6 : year ? -4 : -2);
    box.value = mask && kept.length > 2 ? kept.slice(0, 2) + '/' + kept.slice(2) : kept;
    const shown = document.getElementById((year ? 'y-' : 'm-') + box.id.replace(/^workExperience-/, '').replace(/--(\\w+)-.*/, '-$1'));
    if (shown) shown.textContent = kept;
  });
  box.addEventListener('input', () => { box.value = mask(box, kept); });
  function mask(b, k) { return b.classList.contains('mask') && k.length > 2 ? k.slice(0, 2) + '/' + k.slice(2) : k; }
});
document.querySelectorAll('[type=checkbox]').forEach((c) => c.addEventListener('change', () => { c.closest('[data-automation-id^="workExperience"]').querySelector('[data-automation-id="formField-endDate"]').hidden = c.checked; }));
// the search boxes: Enter lists the entries that start with what is typed; a click picks one and leaves a pill
document.querySelectorAll('[data-automation-id="multiSelectContainer"] input').forEach((box) => box.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return;
  const holder = box.closest('[data-automation-id="multiSelectContainer"]');
  document.querySelectorAll('ul.results').forEach((u) => u.remove());
  const ul = document.createElement('ul'); ul.className = 'results'; ul.setAttribute('role', 'listbox');
  const take = (t) => { const p = document.createElement('div'); p.setAttribute('data-automation-id', 'selectedItem'); p.textContent = t; holder.prepend(p); box.value = ''; box.style.display = 'none'; ul.remove(); };
  setTimeout(() => {
    const hits = window.__lists[holder.dataset.list].filter((x) => x.toLowerCase().startsWith(box.value.toLowerCase()));
    if (hits.length === 1) return take(hits[0]); // a search only one entry answers: the page picks it, no list shown
    for (const t of hits) {
      const li = document.createElement('li'); li.setAttribute('role', 'option'); li.setAttribute('data-automation-id', 'promptOption'); li.textContent = t;
      li.addEventListener('click', () => take(t));
      ul.append(li);
    }
    holder.after(ul);
  }, 60);
}));
// the Degree dropdown: a button that opens a list
document.getElementById('education-1--degree').addEventListener('click', (e) => {
  const b = e.currentTarget; if (document.getElementById('degree-list')) return;
  const ul = document.createElement('ul'); ul.id = 'degree-list'; ul.setAttribute('role', 'listbox');
  for (const t of ["Associate Degree", "Bachelor's Degree", "Master's Degree", "Bachelor's Degree (In Progress)"]) {
    const li = document.createElement('li'); li.setAttribute('role', 'option'); li.textContent = t;
    li.addEventListener('click', () => { b.textContent = t; ul.remove(); }); ul.append(li);
  }
  b.after(ul);
});
</script>"""


def page_html(dates: str) -> str:
    return f"""<div data-automation-id="applyFlowPage"><h2>My Experience</h2><h2>Work Experience</h2>{job(1, dates)}{job(2, dates)}
<button type="button" data-automation-id="add-button">Add Another</button>{EDU}
<button type="button" data-automation-id="bottom-navigation-next-button" id="next">Save and Continue</button></div>{SCRIPT}"""


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        yield b
        b.close()


def fill(browser, html: str, lists: dict | None = None) -> dict:
    """Plan and Fill the page as the panel does (the rows with an answer), then what the page holds and was pressed."""
    page = browser.new_page()
    try:
        page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=f"<!doctype html><html><body>{html}</body></html>"))
        page.goto(URL)
        if lists:
            page.evaluate("(l) => Object.assign(window.__lists, l)", lists)
        for s in SCRIPTS:
            page.add_script_tag(content=s)
        return page.evaluate("""async ([history, education]) => {
  const { fields } = await JWPage.scan();
  const items = JW.buildPlan(fields, {}, [], { workHistory: history, education });
  const todo = items.filter(JW.willFill).map(({ id, kind, value, source }) => ({ id, kind, value, source }));
  const results = await JWPage.fill(todo);
  const val = (id) => (document.getElementById(id) || {}).value;
  const text = (sel) => (document.querySelector(sel) || {}).textContent;
  const rescan = JW.buildPlan((await JWPage.scan()).fields, {}, [], { workHistory: history, education });
  return {
    failed: results.filter((r) => !r.ok).map((r) => r.error),
    one: ['startDate', 'endDate'].map((k) => ['Month', 'Year'].map((p) => val(`workExperience-1--${k}-date${'Section'}${p}-input`))),
    oneEndShown: !document.querySelector('[data-n="1"] [data-automation-id="formField-endDate"]').hidden,
    description: val('workExperience-1--roleDescription'),
    two: ['startDate', 'endDate'].map((k) => ['Month', 'Year'].map((p) => (document.getElementById(`workExperience-2--${k}-date${'Section'}${p}-input`) || {}).value)),
    twoText: ['startDate', 'endDate'].map((k) => (document.getElementById(`workExperience-2--${k}`) || {}).value),
    school: text('[data-list="schoolName"] [data-automation-id="selectedItem"]'),
    field: text('[data-list="fieldOfStudy"] [data-automation-id="selectedItem"]'),
    degree: document.getElementById('education-1--degree').textContent,
    pressed: window.__pressed,
    left: rescan.filter(JW.willFill).map((r) => r.question),
    untaken: JW.didntTake(items.map((it) => ({ ...it, result: results.find((r) => r.id === it.id) }))),
  };
}""", [HISTORY, EDUCATION])
    finally:
        page.close()


def test_dates_description_school_degree_and_field_are_filled_and_nothing_but_the_fields_is_pressed(browser):
    """The see-through date boxes get From (and To when the box is shown), the description comes from the profile, the school
    and field of study are picked from their lists after Enter, the Degree button's list gives the one Bachelor's entry,
    and no page button is pressed (Add Another and Save and Continue included)."""
    got = fill(browser, page_html(SPLIT))
    assert got["failed"] == []
    assert got["one"][0] == ["04", "2022"] and got["oneEndShown"] is False  # a current job: no To to fill
    assert got["two"] == [["01", "2018"], ["03", "2022"]]
    assert got["description"] == "- Ran the deploy pipeline.\n- Cut release time in half."
    assert (got["school"], got["field"], got["degree"]) == ("Springfield State University", "Computer Science", "Bachelor's Degree")
    assert set(got["pressed"]) <= {"education-1--degree"}  # the Degree list is opened; no Add Another, no Save and Continue
    assert got["left"] == [] and got["untaken"] == []


def test_a_month_year_text_box_is_typed_and_an_ambiguous_school_is_left_to_the_person(browser):
    """One MM/YYYY box takes the key presses too. A school list with two entries of the same name cannot be told apart:
    nothing is picked, the box is emptied, and the panel gets the reason (Need you), never a guess. A field of study
    only one entry answers is picked by the page itself, no list shown (seen on a live form): that pill is kept."""
    lists = {"schoolName": ["Springfield State University", "Springfield State University"], "fieldOfStudy": ["Computer Science", "Physics"]}
    got = fill(browser, page_html(SINGLE), lists=lists)
    assert got["twoText"] == ["01/2018", "03/2022"]
    assert got["school"] is None and got["field"] == "Computer Science"
    assert [u["question"] for u in got["untaken"]] == ["School or University"] and "pick it yourself" in got["untaken"][0]["error"]
