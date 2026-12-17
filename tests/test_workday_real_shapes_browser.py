"""Fill on a Workday "My Experience" step drawn the way the real one is (made-up data), where today's earlier imitation
was too kind. The markup copies the public shape of a live page (a saved myworkdayjobs step in a public repo: formField
wrappers, From in a fieldset legend, a dateInputWrapper of month and year spinbuttons under aria-hidden display boxes,
h3 section and h4 entry headings, a Degree button that opens a list in a portal) and the behaviour reported live and by
other public Workday tools:

- the date takes only key presses on the box that has the focus, moves from month to year by itself, and says "Error:
  Invalid Date" when left half done; a second one keeps only "06/" of what a script types while its box shows 06/2014
- the Role Description keeps only a real edit (a trusted input event), so a value set from script shows but is lost
- the search list draws each entry as a row holding the entry's own box (two matches per entry), lists on Enter, a
  slow one only after a while, and closes only on a press outside it
- the Degree list has several Bachelor entries

What the earlier tests missed: their date boxes took any key sent to any box, their textarea kept whatever value it
was given, their list rows matched once and their Degree list had one Bachelor entry, so "filled" there meant only
"we tried". Skipped without Playwright's Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
SCRIPTS = [(EXT / n).read_text(encoding="utf-8") for n in ("logic.js", "workday.js", "fill-check.js", "page.js", "fill-state.js")]
URL = "https://globex.wd1.myworkdayjobs.com/en-US/Careers/job/Springfield/Analyst_R2002/apply/applyManually"

HISTORY = [
    {"title": "Analyst", "company": "Globex", "location": "Springfield", "description": "Built the monthly report.\nCut its run time in half.",
     "start": {"month": "06", "year": "2014"}, "end": {"month": "07", "year": "2020"}, "current": False},
    {"title": "Clerk", "company": "Initech", "location": "Shelbyville", "description": "",
     "start": {"month": "", "year": "2011"}, "end": {"month": "05", "year": "2014"}, "current": False},
]
EDUCATION = [{"school": "Globex State University", "degree": "BS in Computer Science", "level": "Bachelor's", "field": "Data Science", "year": "2010"}]


def date(n: int, key: str, label: str) -> str:
    p = f"workExperience-{n}--{key}"
    sec = lambda part, ph: f"""<div id="{p}-dateSection{part}" tabindex="-1"><div aria-hidden="true" id="{p}-dateSection{part}-display" data-automation-id="dateSection{part}-display">{ph}</div><input role="spinbutton" aria-label="{part}" aria-valuetext="{ph}" id="{p}-dateSection{part}-input" data-automation-id="dateSection{part}-input" style="opacity:0;position:absolute;left:0;width:40px" value=""></div>"""  # noqa: E731
    return f"""<div data-automation-id="formField-{key}"><fieldset><legend><label><span>{label}<abbr aria-hidden="true">*</abbr></span></label></legend>
<div id="{p}" role="group" data-automation-id="dateInputWrapper" data-kind="keys" style="position:relative;display:flex;gap:6px;width:140px">{sec("Month", "MM")}<div>/</div>{sec("Year", "YYYY")}<div aria-label="Calendar" data-automation-id="dateIcon" role="button" tabindex="0"></div></div></fieldset></div>"""


def mask(n: int, key: str, label: str) -> str:
    return f"""<div data-automation-id="formField-{key}"><label for="workExperience-{n}--{key}"><span>{label}<abbr aria-hidden="true">*</abbr></span></label><input type="text" id="workExperience-{n}--{key}" placeholder="MM/YYYY" data-kind="refuse" aria-required="true"></div>"""


def text(n: int, key: str, label: str, tag: str = "input", req: bool = True) -> str:
    star = '<abbr aria-hidden="true">*</abbr>' if req else ""
    box = f'<textarea id="workExperience-{n}--{key}" data-commit></textarea>' if tag == "textarea" else f'<input type="text" id="workExperience-{n}--{key}" name="{key}" aria-required="{str(req).lower()}">'
    return f"""<div data-automation-id="formField-{key}"><label for="workExperience-{n}--{key}"><span>{label}{star}</span></label><div>{box}</div></div>"""


def job(n: int, shown: int, dates) -> str:
    return f"""<div role="group" aria-labelledby="Work-Experience-{shown}-panel"><div><h4 id="Work-Experience-{shown}-panel">Work Experience {shown}</h4></div><div data-fkit-id="workExperience-{n}--null">
{text(n, "jobTitle", "Job Title")}{text(n, "companyName", "Company")}{text(n, "location", "Location", req=False)}
<div><div>{dates(n, "startDate", "From")}{dates(n, "endDate", "To")}</div></div>{text(n, "roleDescription", "Role Description", "textarea", req=False)}</div></div>"""


def search(name: str, label: str, slow: int = 0) -> str:
    return f"""<div data-automation-id="formField-{name}"><label for="education-4--{name}"><span>{label}<abbr aria-hidden="true">*</abbr></span></label>
<div data-automation-id="multiSelectContainer" data-list="{name}" data-slow="{slow}"><div data-automation-id="multiselectInputContainer"><input placeholder="Search" aria-required="true" autocomplete="off" id="education-4--{name}" value="">
<div data-automation-id="promptAriaInstruction" aria-hidden="true">0 items selected</div></div><span data-automation-id="promptIcon" aria-hidden="true"></span></div></div>"""


EDU = f"""<div role="group" aria-labelledby="Education-section"><h3 id="Education-section">Education</h3>
<div role="group" aria-labelledby="Education-1-panel"><div><h4 id="Education-1-panel">Education 1</h4></div><div data-fkit-id="education-4--null">
{search("schoolName", "School or University")}
<div data-automation-id="formField-degree"><label for="education-4--degree"><span>Degree<abbr aria-hidden="true">*</abbr></span></label><div><button aria-haspopup="listbox" type="button" aria-label="Degree Select One Required" name="degree" id="education-4--degree">Select One</button></div></div>
{search("fieldOfStudy", "Field of Study", slow=700)}</div></div></div>"""


def step(dates, second=None) -> str:
    entries = job(5, 1, dates) + (job(9, 2, second) if second else "")
    return f"""<div data-automation-id="applyFlowPage"><h2>My Experience</h2><div data-automation-id="applyFlowMyExpPage">
<div role="group" aria-labelledby="Work-Experience-section"><h3 id="Work-Experience-section">Work Experience</h3>{entries}
<div><button data-automation-id="add-button">Add Another</button></div></div>{EDU}</div>
<button type="button" data-automation-id="pageFooterNextButton">Save and Continue</button></div>"""


SCRIPT = r"""
window.__pressed = []; window.__committed = {};
window.__lists = { schoolName: ['Globex A&T State University', 'Globex State University at Springfield'], fieldOfStudy: ['Data Science', 'Data Science and Analytics', 'Database Administration'] };
document.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) window.__pressed.push(b.id || b.textContent.trim()); }, true);
const field = (n) => n.closest('[data-automation-id^="formField"]');
function showError(n, msg) {
  let e = field(n).querySelector('[data-automation-id="errorMessage"]');
  if (!msg) { if (e) e.remove(); n.querySelectorAll('input').forEach((i) => i.removeAttribute('aria-invalid')); return; }
  if (!e) { e = document.createElement('div'); e.setAttribute('data-automation-id', 'errorMessage'); field(n).append(e); }
  e.textContent = msg;
  n.querySelectorAll('input').forEach((i) => i.setAttribute('aria-invalid', 'true'));
}
// an entry's boxes are wired when drawn: at load, and again for an entry Add Another draws later (window.__wire)
window.__wire = (root) => {
// the date: key presses on the focused box only; month moves on to year; checked when the date is left
root.querySelectorAll('[data-kind="keys"]').forEach((w) => {
  const st = { Month: w.dataset.month || '', Year: w.dataset.year || '' }; // a date the page already holds (a saved entry)
  const draw = () => ['Month', 'Year'].forEach((p) => {
    const i = w.querySelector(`[data-automation-id="dateSection${p}-input"]`);
    i.value = st[p]; i.setAttribute('aria-valuetext', st[p] || (p === 'Month' ? 'MM' : 'YYYY'));
    w.querySelector(`[data-automation-id="dateSection${p}-display"]`).textContent = st[p] || (p === 'Month' ? 'MM' : 'YYYY');
  });
  draw();
  w.querySelectorAll('input').forEach((i) => {
    const part = i.dataset.automationId.includes('Month') ? 'Month' : 'Year';
    i.addEventListener('keydown', (e) => {
      if (document.activeElement !== i || !/^\d$/.test(e.key)) return;
      e.preventDefault();
      st[part] = (st[part] + e.key).slice(part === 'Month' ? -2 : -4);
      draw();
      if (part === 'Month' && st.Month.length === 2) w.querySelector('[data-automation-id="dateSectionYear-input"]').focus();
    });
    i.addEventListener('input', draw); // a controlled box: what a script puts in is drawn over with the state
  });
  w.addEventListener('focusout', (e) => {
    if (e.relatedTarget && w.contains(e.relatedTarget)) return;
    showError(w, st.Month && st.Year.length === 4 ? '' : `Error: Invalid Date: ${st.Month}/${st.Year}`);
  });
});
// a MM/YYYY box that keeps only what it took first: two digits, then its slash; what a script types after shows, unkept
root.querySelectorAll('[data-kind="refuse"]').forEach((b) => {
  let kept = '';
  b.addEventListener('keydown', (e) => {
    if (!/^\d$/.test(e.key) || kept.length >= 2) return;
    e.preventDefault(); kept += e.key; b.value = kept.length === 2 ? kept + '/' : kept;
  });
  b.addEventListener('blur', () => showError(b, /^\d\d\/\d{4}$/.test(kept) ? '' : `Error: Invalid Date: ${kept}${kept.length === 2 ? '/' : ''}`));
});
// the Role Description keeps only a real edit: a trusted input event (typing, a paste, the browser's own editing)
root.querySelectorAll('[data-commit]').forEach((t) => t.addEventListener('input', (e) => { if (e.isTrusted) window.__committed[t.id] = t.value; }));
};
window.__wire(document);
// the search lists: Enter lists the entries holding what was typed, in a portal; a row holds the entry's own box
let open = null;
const closeList = () => { if (open) { open.remove(); open = null; } };
document.addEventListener('mousedown', (e) => { if (open && !open.contains(e.target) && !e.target.closest('[data-automation-id="multiSelectContainer"]')) closeList(); });
document.querySelectorAll('[data-automation-id="multiSelectContainer"] input').forEach((box) => box.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return;
  const holder = box.closest('[data-automation-id="multiSelectContainer"]');
  closeList();
  setTimeout(() => {
    const list = document.createElement('div'); list.setAttribute('data-automation-id', 'activeListContainer'); list.setAttribute('role', 'listbox');
    for (const t of window.__lists[holder.dataset.list].filter((x) => x.toLowerCase().includes(box.value.toLowerCase()))) {
      const row = document.createElement('div'); row.setAttribute('role', 'option'); row.setAttribute('data-automation-id', 'menuItem');
      row.innerHTML = `<div data-automation-id="promptLeafNode"><input type="radio" aria-hidden="true"><div data-automation-id="promptOption" data-automation-label="${t}">${t}</div></div>`;
      row.addEventListener('click', () => {
        const pill = document.createElement('div'); pill.setAttribute('data-automation-id', 'selectedItem');
        pill.innerHTML = `<div data-automation-id="promptOption">${t}</div>`;
        holder.prepend(pill); box.value = ''; closeList();
      });
      list.append(row);
    }
    document.body.append(list); open = list;
  }, Number(holder.dataset.slow) || 60);
}));
// the Degree button: its list in a portal, several Bachelor entries
document.getElementById('education-4--degree').addEventListener('click', (e) => {
  const b = e.currentTarget; if (document.getElementById('degree-list')) return;
  const box = document.createElement('div'); box.id = 'degree-list'; box.setAttribute('data-automation-id', 'activeListContainer');
  const ul = document.createElement('ul'); ul.setAttribute('role', 'listbox'); box.append(ul);
  for (const t of ['Select One', 'Associate Degree', 'Bachelor of Arts (BA)', 'Bachelor of Science (BS)', "Master's Degree"]) {
    const li = document.createElement('li'); li.setAttribute('role', 'option'); li.innerHTML = `<div data-automation-id="promptOption">${t}</div>`;
    li.addEventListener('click', () => { b.textContent = t; b.setAttribute('aria-label', `Degree ${t} Required`); box.remove(); }); ul.append(li);
  }
  document.body.append(box);
});
document.addEventListener('mousedown', (e) => { const l = document.getElementById('degree-list'); if (l && !l.contains(e.target) && e.target.id !== 'education-4--degree') l.remove(); });
"""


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
    """Plan and Fill as the panel does, then what the page holds, what it kept, and what the panel would say."""
    page = browser.new_page()
    try:
        page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=f"<!doctype html><html><body>{html}<script>{SCRIPT}</script></body></html>"))
        page.goto(URL)
        if lists:
            page.evaluate("(l) => Object.assign(window.__lists, l)", lists)
        for s in SCRIPTS:
            page.add_script_tag(content=s)
        return page.evaluate("""async ([history, education]) => {
  const items = JW.buildPlan((await JWPage.scan()).fields, {}, [], { workHistory: history, education });
  const todo = items.filter(JW.willFill);
  const pending = JWFill.outcome(items, { pending: todo.length });
  const results = await JWPage.fill(todo.map(({ id, kind, value, source }) => ({ id, kind, value, source })));
  for (const it of items) it.result = results.find((r) => r.id === it.id) || it.result || null;
  const pill = (name) => [...document.querySelectorAll(`[data-list="${name}"] [data-automation-id="selectedItem"]`)].map((p) => p.textContent);
  const val = (id) => (document.getElementById(id) || {}).value;
  return {
    pending, said: JWFill.outcome(items), results: Object.fromEntries(items.filter((it) => it.result).map((it) => [`${it.entry || it.edu || 0}:${it.question}`, it.result])),
    need: JW.leftBlank(items).map((it) => `${it.entry || it.edu || 0}:${it.question}`),
    yearOnly: items.filter((it) => it.yearOnly).map((it) => [it.question, it.yearOnly]),
    dates: [...document.querySelectorAll('[data-automation-id$="-display"]')].map((d) => d.textContent),
    errors: [...document.querySelectorAll('[data-automation-id="errorMessage"]')].map((e) => e.textContent),
    committed: window.__committed['workExperience-5--roleDescription'], description: val('workExperience-5--roleDescription'),
    school: pill('schoolName'), field: pill('fieldOfStudy'), schoolBox: val('education-4--schoolName'),
    listsOpen: document.querySelectorAll('[data-automation-id="activeListContainer"] [role="option"]').length,
    degree: document.getElementById('education-4--degree').textContent, pressed: window.__pressed,
    refused: { box: val('workExperience-9--endDate') },
  };
}""", [HISTORY, EDUCATION])
    finally:
        page.close()


@pytest.fixture(scope="module")
def done(browser):
    return fill(browser, step(date))


def test_the_panel_says_still_filling_until_the_slow_field_of_study_is_picked_and_then_filled(done):
    """(a) While anything is going in, it says how much; the Field of Study list comes 0.7 s after Enter, and Fill
    returns only once its chip is there and read back."""
    assert done["pending"]["done"] is False and done["pending"]["text"].startswith("Still filling: ")
    assert done["field"] == ["Data Science"] and done["results"]["1:Field of Study"]["ok"] is True
    assert done["said"] == {"done": True, "mood": "cheering", "text": "Filled! Nicely done."}
    assert set(done["pressed"]) == {"education-4--degree"}  # the Degree list only: no Add Another, no Save and Continue


def test_a_date_is_typed_as_a_keyboard_does_and_read_from_what_the_page_draws(done):
    """Keys go to the focused box and follow the page from month to year; the page draws 06/2014 and 07/2020, no error."""
    assert done["dates"] == ["06", "2014", "07", "2020"] and done["errors"] == []


def test_the_role_description_reaches_the_page_s_state_not_only_the_box(done):
    want = "Built the monthly report.\nCut its run time in half."
    assert done["description"] == want and done["committed"] == want


def test_the_school_is_the_one_entry_starting_with_its_whole_name_and_a_degree_of_its_kind(done):
    """(c) "Globex State University at Springfield", never "Globex A&T State University", though each entry is a row
    holding its own box; and of two Bachelor entries the profile's BS picks "Bachelor of Science (BS)"."""
    assert done["school"] == ["Globex State University at Springfield"] and done["schoolBox"] == ""
    assert done["degree"] == "Bachelor of Science (BS)" and done["listsOpen"] == 0


def test_a_date_that_shows_right_but_carries_the_page_s_error_is_not_filled_and_months_are_never_made_up(browser):
    """Seen live: 06/2014 in the box under "Error: Invalid Date: 06/". The box's own value says 06/2014, so a read-back
    of it alone would say filled: the page's error is read after leaving it, and the row goes to Need you with it. A role
    the profile dates by year only gets no month: Need you, its box offering MM/2011. (b) An ambiguous school is left
    as found: box emptied, list closed, in Need you with why."""
    got = fill(browser, step(date, second=mask), lists={"schoolName": ["Globex State University at Springfield", "Globex State University Online"]})
    to = got["results"]["2:To"]
    assert got["refused"]["box"].startswith("05/") and len(got["refused"]["box"]) == 7  # looks like 05/2014
    assert to["ok"] is False and "Invalid Date: 05/" in to["error"]
    assert "2:To" in got["need"] and "2:From" in got["need"] and ["From", "2011"] in got["yearOnly"]
    assert got["results"]["1:School or University"]["ok"] is False and "1:School or University" in got["need"]
    assert got["schoolBox"] == "" and got["school"] == [] and got["listsOpen"] == 0
    assert got["said"]["mood"] == "focused" and "need you" in got["said"]["text"]
