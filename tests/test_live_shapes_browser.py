"""The real plan (logic.js, certs.js) and the real fill (page.js, workday.js) on REAL markup: tests/fixtures/
live_my_experience.html is a live application form's My Experience step as the page drew it (six work entries, two
education entries, three certification entries, a School pill), saved with live_form.py structure and scrubbed with
chrome-extension/tools/scrub_structure.py (values, ids, job title and employer replaced; made-up data only). It is
static markup: the page's own scripts (lists that open on Enter, date boxes that build from key presses) are not in it,
so what it proves is the reading of the real shape and the filling of its plain boxes. tests/fixtures/
live_application_questions.html is the next step (yes/no dropdowns named by rich-text legends), made the same way.
Skipped without Playwright's Chromium.
"""

# ruff: noqa: E501  (JS source)
from __future__ import annotations

from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "chrome-extension"
SCRIPTS = [(EXT / n).read_text(encoding="utf-8") for n in ("certs.js", "logic.js", "workday.js", "fill-check.js", "page.js")]
HTML = (ROOT / "tests" / "fixtures" / "live_my_experience.html").read_text(encoding="utf-8")
URL = "https://globex.wd1.myworkdayjobs.com/en-US/Careers/job/Springfield/Platform-Engineer_R1003/apply/applyManually"

HISTORY = [{"title": f"Engineer {n}", "company": f"Initech {n}", "location": "Boulder, CO", "description": f"- Ran system {n}.",
            "start": {"month": "01", "year": str(2010 + n)}, "end": {"month": "12", "year": str(2010 + n)}, "current": False}
           for n in range(1, 7)]
EDUCATION = [{"school": "Initech Option","degree": "MS in Computer Science", "level": "Master's", "field": "Computer Science", "year": "2012", "gpa": "3.8"},
             {"school": "Springfield College", "degree": "BS in Physics", "level": "Bachelor's", "field": "Physics", "year": "2008", "gpa": ""}]
CERTS = [{"id": f"c{n}", "name": f"Globex Certified {n}", "issuer": "Globex", "issued": {"year": "2020"}} for n in range(1, 4)]


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        yield b
        b.close()


def open_step(browser, html: str):
    pg = browser.new_page()
    pg.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=f"<!doctype html><html><body>{html}</body></html>"))
    pg.goto(URL)
    for s in SCRIPTS:
        pg.add_script_tag(content=s)
    return pg


@pytest.fixture(scope="module")
def page(browser):
    return open_step(browser, HTML)


def plan(page) -> list[dict]:
    return page.evaluate("""async ([workHistory, education, certifications]) => {
  const { fields } = await JWPage.scan();
  return JW.buildPlan(fields, {}, [], { workHistory, education, certifications }); }""", [HISTORY, EDUCATION, CERTS])


def test_every_entry_of_the_real_step_is_read_and_the_degree_list_is_not_the_school_pill(page):
    """Each work, education and certification entry is told apart by its own number; the Degree dropdown's choices
    are never the School's chosen pill (seen live: the list holding that pill was read as the Degree menu, so the
    School was the Degree's one choice and no degree was ever picked)."""
    items = plan(page)
    keys = {(it.get("entry") or it.get("edu") or it.get("cert"), it.get("key")) for it in items}
    assert {(n, "work.title") for n in range(1, 7)} <= keys
    assert {(n, k) for n in (1, 2) for k in ("education.school", "education.degree", "education.field", "education.gpa")} <= keys
    assert {(n, "cert.name") for n in (1, 2, 3)} <= keys
    degrees = [it for it in items if it.get("key") == "education.degree"]
    assert degrees and all("Initech Option" not in (it.get("options") or []) for it in degrees)
    gpa = next(it for it in items if it.get("key") == "education.gpa" and it.get("edu") == 1)
    assert gpa["value"] == "3.8" and next(it for it in items if it.get("key") == "education.gpa" and it.get("edu") == 2)["value"] == ""


def test_the_real_text_boxes_of_each_work_entry_take_its_role(page):
    """Job Title, Company, Location and Role Description of all six entries go in and read back as filled."""
    got = page.evaluate("""async ([workHistory, education, certifications]) => {
  const { fields } = await JWPage.scan();
  const items = JW.buildPlan(fields, {}, [], { workHistory, education, certifications });
  const todo = items.filter((it) => it.entry && ['text', 'textarea'].includes(it.kind) && JW.willFill(it))
    .map(({ id, kind, value, source }) => ({ id, kind, value, source }));
  const results = await JWPage.fill(todo);
  // the page numbers its boxes its own way (workExperience-<its id>--jobTitle): in page order, by their name
  const all = (k) => [...document.querySelectorAll(`[name="${k}"]`)].map((b) => b.value);
  return { tried: todo.length, failed: results.filter((r) => !r.ok).map((r) => r.error),
    titles: all('jobTitle'), places: all('location') }; }""", [HISTORY, EDUCATION, CERTS])
    assert got["failed"] == [] and got["tried"] >= 18
    assert got["titles"] == [f"Engineer {n}" for n in range(1, 7)]
    assert got["places"] == ["Boulder, CO"] * 6


def test_what_fill_passes_over_on_the_real_step_is_named_with_why(browser):
    """The real step's empty Languages section is named as passed over, and a certification its list lacks keeps its
    line (searches tried, the file left out with it): the panel said nothing of either, and the person found "No
    Response" under certifications on the Review page. A list that names the certification by its abbreviation alone
    is that certification; another certification is never taken for it (seen live: a model's pick of a security
    management certification, the one entry a search for "Security" listed, went in for a security automation one)."""
    pg = open_step(browser, HTML)
    for name in ("add-entry.js", "panel-passed.js"):
        pg.add_script_tag(content=(EXT / name).read_text(encoding="utf-8"))
    got = pg.evaluate("""async () => {
  const { passed, addable } = await JWPage.scan();
  const want = 'Globex Cloud Associate (GCA)';
  const lines = JWPassed.lines({ otherSections: passed, sectionNotes: { language: 'Your profile lists no languages.' },
    leftOut: [{ id: 'gca', name: want, tried: ['Glo', want, 'GCA'], file: 'gca.pdf' }] });
  // a model's pick from a certification list is taken only when it names that certification
  const same = [JWCerts.sameCert(want, 'GCA - Globex Cloud Associate'),
    JWCerts.sameCert('Globex Security Automation Engineer (GSAE)', 'Certified Information Security Manager (CISM) - Certified Information Security Manager')];
  return { passed, addable, lines, same, abbr: JWWorkday.choose(['Globex', 'GCA'], want), other: JWWorkday.choose(['GCAX', 'Globex Cloud'], want) }; }""")
    pg.close()
    assert got["passed"] == ["Languages"] and "cert" not in got["passed"]
    cert, languages = got["lines"]
    assert cert["name"] == "Globex Cloud Associate (GCA)" and '"GCA"' in cert["why"] and "gca.pdf" in cert["why"] and cert["todo"]
    assert languages["name"] == "Languages" and "no languages" in languages["why"] and languages["todo"]
    assert got["abbr"] == 1 and got["other"] == -1 and got["same"] == [True, False]


def test_the_real_question_dropdowns_are_named_by_their_legend_and_the_legal_ones_answered(browser):
    """tests/fixtures/live_application_questions.html, the same way: every yes/no dropdown's own name is only "Select One
    Required", its question a rich-text legend. All thirteen were read as "Select One" (seen live), so none was answered."""
    pg = open_step(browser, (ROOT / "tests" / "fixtures" / "live_application_questions.html").read_text(encoding="utf-8"))
    items = pg.evaluate("""async () => {
  const { fields } = await JWPage.scan();
  return JW.buildPlan(fields, { work_authorized: 'yes', needs_sponsorship: 'no', country: 'United States' }, [], {}); }""")
    pg.close()
    # each dropdown's text box beside it is hidden by the page's styles, which the saved markup leaves out
    items = [it for it in items if it["kind"] == "combobox"]
    assert len(items) == 13 and all(it["required"] for it in items)
    assert not [it["question"] for it in items if it["question"].lower().startswith("select one")]
    answered = {it["key"]: it["value"] for it in items if it.get("key") in ("work_authorized", "needs_sponsorship")}
    assert answered == {"work_authorized": "Yes", "needs_sponsorship": "No"}


def test_the_real_self_identification_step_takes_your_answers(browser):
    """tests/fixtures/live_voluntary_disclosures.html: sex asked inside the reporting law's paragraph, race choices
    each ending in the same country note. Both were left empty with the answers on file (seen live)."""
    pg = open_step(browser, (ROOT / "tests" / "fixtures" / "live_voluntary_disclosures.html").read_text(encoding="utf-8"))
    items = pg.evaluate("""async () => {
  const { fields } = await JWPage.scan();
  return JW.buildPlan(fields, { gender: 'Male', race: 'Asian', hispanic: 'No', veteran: 'No' }, [], {}); }""")
    pg.close()
    got = {it.get("key"): it.get("value") for it in items if it["kind"] == "combobox"}
    assert got.get("gender") == "Male" and got.get("race") == "Asian", [(it["question"][:40], it.get("options")) for it in items]
