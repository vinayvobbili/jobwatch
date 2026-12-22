"""Workday's "My Experience" step with its list sections still empty (made-up data): Work Experience, Education and
Certifications each only an "Add" button, Websites with one blank "Websites 1" the page drew by itself, and a Skills
search box. Seen live on two tenants: Fill added one blank certification entry and stopped, filled nothing in it,
treated the blank Websites 1 as an entry to add, called the entry's own Attachments box missing, and said Skills was
emptied again. Built on the real shape (tests/fixtures/live_my_experience.html): entries in a group labelled by an h5
beside a Delete button, the section's Add turning into Add Another, an entry drawn a moment after the press and faded in,
each certification entry with its own Attachments drop zone, and search boxes that list on Enter and take a click.
The run is the panel's: plan, Fill, Add Another for what the form lacks, read again, fill late, and the page's check of
what it kept. Skipped without Playwright's Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from tests.ext_files import scripts

sync_api = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
ALL = [*((EXT / n).read_text(encoding="utf-8") for n in ("certs.js", "more-entries.js")), *scripts("logic.js", "workday.js", "fill-check.js", "page.js", "add-entry.js", "grow-entries.js", "fill-state.js")]
URL = "https://globex.wd5.myworkdayjobs.com/en-US/Careers/job/Springfield/Platform-Engineer_R1004/apply/applyManually"

HISTORY = [
    {"title": "Staff Engineer", "company": "Initech", "location": "Boulder, CO", "description": "Ran the deploy pipeline.",
     "start": {"month": "03", "year": "2021"}, "end": None, "current": True},
    {"title": "Engineer", "company": "Umbrella", "location": "Boulder, CO", "description": "",
     "start": {"month": "05", "year": "2016"}, "end": {"month": "02", "year": "2021"}, "current": False},
]
EDUCATION = [{"school": "Springfield State University", "degree": "BS in Computer Science", "level": "Bachelor's", "field": "Computer Science", "year": "2015"}]
CERTS = [
    {"id": "globex-cloud", "name": "Globex Cloud Practitioner (GCP)", "issuer": "Globex", "issued": {"month": "06", "year": "2023"},
     "expires": {"month": "06", "year": "2026"}, "status": "active", "credential_id": "GCP-2001", "url": "", "file": True, "file_name": "globex-cloud.pdf"},
    {"id": "initech-analyst", "name": "Initech Certified Analyst", "issuer": "Initech", "issued": {"month": "03", "year": "2019"},
     "expires": None, "status": "active", "credential_id": "", "url": "", "file": True, "file_name": "initech-analyst.pdf"},
]
DETAILS = {"website": "jordan.example.com", "github": "https://github.com/jordan-example", "linkedin": "https://linkedin.com/in/jordan-example"}
LISTS = {"school": ["Springfield State University", "Springfield Technical College"], "fieldOfStudy": ["Computer Science", "Computer Engineering"],
         "certification": ["Globex Cloud Practitioner (GCP)", "Initech Certified Analyst", "Hooli Data Associate"],
         "skills": ["Python (Programming Language)", "SQL (Programming Language)", "Kubernetes"]}
PDF = base64.b64encode(b"%PDF-1.4 made-up certificate").decode()


def section(key: str, title: str, help_text: str, body: str = "", button: str = "Add") -> str:
    return f"""<div role="group" aria-labelledby="{key}-section"><h4 id="{key}-section">{title}</h4>
<div><div data-automation-id="instructionalText"><p>{help_text}</p></div></div><div class="entries" data-section="{key}">{body}</div>
<div><div><button type="button" data-automation-id="add-button" data-add="{key}">{button}</button></div></div></div><div data-automation-id="smartDivider"></div>"""


PAGE = f"""<div data-automation-id="applyFlowPage"><h2>My Experience</h2><div data-automation-id="applyFlowMyExpPage">
{section("Work-Experience", "Work Experience", "Please provide details of your prior work history.")}
{section("Education", "Education", "Please provide details of your formal education.")}
{section("Certifications", "Certifications", "Tell us about any professional certifications you hold.")}
{section("Websites", "Websites", "Add any relevant websites.", "<!--first-->", "Add Another")}
<div role="group" aria-labelledby="Skills-section"><h4 id="Skills-section">Skills</h4><div data-fkit-id=""><div data-automation-id="formField-skills">
<label for="skills--skills">Type to Add Skills</label><div><div data-automation-id="multiSelectContainer" data-list="skills"><div data-automation-id="multiselectInputContainer">
<input placeholder="Search" autocomplete="off" aria-required="false" id="skills--skills"></div><span data-automation-id="promptIcon" aria-hidden="true"></span></div></div></div></div></div>
</div><div data-automation-id="pageFooter"><button type="button" data-automation-id="pageFooterBackButton">Back</button><button type="button" data-automation-id="pageFooterNextButton">Save and Continue</button></div></div>"""

SCRIPT = r"""
window.__pressed = []; window.__uploaded = {};
document.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) window.__pressed.push(b.dataset.add || b.dataset.automationId || b.textContent.trim()); }, true);
let counter = 40; // Workday's own counter: never the entry's place on the page
const star = '<abbr aria-hidden="true">*</abbr>';
const text = (id, key, name, req) => `<div data-automation-id="formField-${key}"><label for="${id}--${key}"><span>${name}${req ? star : ''}</span></label><div><div><input type="text" id="${id}--${key}" name="${key}" aria-required="${req}"></div></div></div>`;
const search = (id, key, name, req) => `<div data-automation-id="formField-${key}"><label for="${id}--${key}"><span>${name}${req ? star : ''}</span></label><div><div data-automation-id="multiSelectContainer" data-list="${key}"><div data-automation-id="multiselectInputContainer"><input placeholder="Search" autocomplete="off" aria-required="${req}" id="${id}--${key}"></div><span data-automation-id="promptIcon" aria-hidden="true"></span></div></div></div>`;
const part = (id, p, ph) => `<div id="${id}-dateSection${p}"><div aria-hidden="true" data-automation-id="dateSection${p}-display">${ph}</div><input role="spinbutton" aria-label="${p}" id="${id}-dateSection${p}-input" data-automation-id="dateSection${p}-input" style="opacity:0;position:absolute;width:30px"></div>`;
const date = (id, key, name) => `<div data-automation-id="formField-${key}"><fieldset><legend><label>${name}</label></legend><div id="${id}--${key}" role="group" data-automation-id="dateInputWrapper" style="position:relative;display:flex;gap:6px;width:140px">${part(`${id}--${key}`, 'Month', 'MM')}<div>/</div>${part(`${id}--${key}`, 'Year', 'YYYY')}<div aria-label="Calendar" data-automation-id="dateIcon" role="button" tabindex="0"></div></div></fieldset></div>`;
const files = (id) => `<p><div data-automation-id="formField-"><label id="label-${id}">Attachments</label><div><div data-automation-id="attachments-FileUpload" aria-labelledby="label-${id}"><div data-automation-id="file-upload-drop-zone"><div>Drop files here</div><button type="button" data-automation-id="select-files" id="${id}--attachments"><span>Select files</span></button></div><input data-automation-id="file-upload-input-ref" type="file" multiple style="display:none"></div><div class="rows"></div></div></div></p>`;
const BODY = {
  'Work-Experience': ['Work Experience', 'workExperience', (id) => text(id, 'jobTitle', 'Job Title', true) + text(id, 'companyName', 'Company', true) + text(id, 'location', 'Location', false) + date(id, 'startDate', 'From') + date(id, 'endDate', 'To') + `<div data-automation-id="formField-roleDescription"><label for="${id}--roleDescription">Role Description</label><textarea id="${id}--roleDescription"></textarea></div>`],
  Education: ['Education', 'education', (id) => search(id, 'school', 'School or University', true) + search(id, 'fieldOfStudy', 'Field of Study', false)],
  Certifications: ['Certifications', 'certification', (id) => search(id, 'certification', 'Certification', true) + text(id, 'certificationNumber', 'Certification Number', false) + date(id, 'issuedDate', 'Issued Date') + date(id, 'expirationDate', 'Expiration Date') + files(id)],
  Websites: ['Websites', 'webAddress', (id) => text(id, 'url', 'URL', true)],
};
function entry(key) {
  const [title, pre, body] = BODY[key];
  const list = document.querySelector(`.entries[data-section="${key}"]`);
  const n = list.querySelectorAll(':scope > [role="group"]').length + 1;
  const id = `${pre}-${++counter}`;
  const node = document.createElement('div');
  node.setAttribute('role', 'group'); node.setAttribute('aria-labelledby', `${key}-${n}-panel`);
  node.innerHTML = `<div><h5 id="${key}-${n}-panel">${title} ${n}</h5><button type="button" data-automation-id="panel-set-delete-button">Delete</button></div><div data-fkit-id="${id}--null">${body(id)}</div>`;
  return { list, node };
}
// a press of Add: the entry is drawn a moment later and faded in; the section's button then says Add Another
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-add]');
  if (!b) return;
  const { list, node } = entry(b.dataset.add);
  setTimeout(() => {
    node.style.opacity = '0'; list.append(node); b.textContent = 'Add Another';
    setTimeout(() => { node.style.opacity = '1'; }, 400);
  }, 250);
});
// the blank Websites 1 the page draws by itself, a moment after the step shows (after the panel's first read)
setTimeout(() => { const { list, node } = entry('Websites'); list.append(node); }, 400);
// a date takes key presses on the focused box only, month moving on to year
document.addEventListener('keydown', (e) => {
  const i = e.target.closest && e.target.closest('[data-automation-id^="dateSection"][data-automation-id$="-input"]');
  if (!i || document.activeElement !== i || !/^\d$/.test(e.key)) return;
  e.preventDefault();
  const month = i.dataset.automationId.includes('Month');
  i.value = (i.value + e.key).slice(month ? -2 : -4);
  i.previousElementSibling.textContent = i.value;
  if (month && i.value.length === 2) i.closest('[data-automation-id="dateInputWrapper"]').querySelector('[data-automation-id="dateSectionYear-input"]').focus();
}, true);
// the search boxes: Enter lists the entries holding what was typed; a click puts the entry in a pill and empties the box;
// text left in the box without a pick is emptied when the box is left (Workday's own)
let open = null;
const closeList = () => { if (open) { open.remove(); open = null; } };
document.addEventListener('mousedown', (e) => { if (open && !open.contains(e.target) && !e.target.closest('[data-automation-id="multiSelectContainer"]')) closeList(); });
document.addEventListener('focusout', (e) => { const b = e.target; if (b.closest && b.closest('[data-automation-id="multiSelectContainer"]')) setTimeout(() => { if (document.activeElement !== b) b.value = ''; }, 30); });
document.addEventListener('keydown', (e) => {
  const box = e.target;
  const holder = box.closest && box.closest('[data-automation-id="multiSelectContainer"]');
  if (!holder) return;
  if (e.key === 'Escape') return closeList();
  if (e.key !== 'Enter') return;
  closeList();
  setTimeout(() => {
    const list = document.createElement('div'); list.setAttribute('data-automation-id', 'activeListContainer'); list.setAttribute('role', 'listbox');
    for (const t of window.__lists[holder.dataset.list].filter((x) => x.toLowerCase().includes(box.value.toLowerCase()))) {
      const row = document.createElement('div'); row.setAttribute('role', 'option'); row.setAttribute('data-automation-id', 'menuItem');
      row.innerHTML = `<div data-automation-id="promptLeafNode"><div data-automation-id="promptOption">${t}</div></div>`;
      row.addEventListener('click', () => {
        const pill = document.createElement('div'); pill.setAttribute('data-automation-id', 'selectedItem');
        pill.innerHTML = `<div data-automation-id="promptOption">${t}</div><span data-automation-id="DELETE_charm" aria-label="delete"></span>`;
        pill.querySelector('[data-automation-id="DELETE_charm"]').addEventListener('click', () => pill.remove());
        holder.prepend(pill); box.value = ''; closeList();
      });
      list.append(row);
    }
    document.body.append(list); open = list;
  }, 80);
}, true);
// an entry's drop zone: each file chosen is listed under it, the input emptied for the next one
document.addEventListener('change', (e) => {
  const i = e.target;
  if (i.type !== 'file') return;
  const id = i.closest('[data-automation-id="formField-"]').querySelector('[data-automation-id="select-files"]').id;
  for (const f of i.files) (window.__uploaded[id] = window.__uploaded[id] || []).push(f.name);
  i.value = '';
}, true);
"""


@pytest.fixture(scope="module")
def done():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        page = b.new_page()
        page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8",
                                                   body=f"<!doctype html><html><body>{PAGE}<script>window.__lists = {json.dumps(LISTS)};{SCRIPT}</script></body></html>"))
        page.goto(URL)
        page.evaluate("() => { window.__sent = []; window.chrome = { runtime: { id: 'test', sendMessage: (m) => { window.__sent.push(m); } } }; }")
        for s in ALL:
            page.add_script_tag(content=s)
        got = page.evaluate("""async ([history, education, certs, details, pdf]) => {
  // background.js analyze, in one frame: the plan, the counts grow-entries.js works from, and the certificate files' rows
  const read = async (skip = []) => {
    const scan = await JWPage.scan();
    const own = certs.filter((c) => !skip.includes(c.id));
    const more = JWMore.plan(scan.fields, details, []);
    const items = JW.buildPlan(scan.fields, details, [], { workHistory: history, education, certifications: own, certsLeftOut: certs.length - own.length, languages: [] });
    items.forEach((it) => { it.frameId = 0; });
    const addable = Object.fromEntries((scan.addable || []).map((k) => [k, 0]));
    const docs = JWCerts.documents(items, own, items.some((it) => it.cert) || 'cert' in addable);
    items.push(...docs.rows);
    return { items, addable, needs: docs.needs, workCount: history.length, eduCount: education.length, certCount: own.length, langCount: more.counts.language, siteCount: more.counts.website };
  };
  const fill = async (rows) => JWPage.fill(rows.map((it) => ({ id: it.id, kind: it.kind, value: it.value, source: it.source,
    ...(it.certDoc ? { cert: true, resume: { name: it.value, type: 'application/pdf', b64: pdf } } : {}) })));
  // the panel's first read comes before the page has drawn Websites 1
  const first = await read();
  const before = { toAdd: JWFill.toAdd(first.items, first), sites: first.items.filter((it) => it.site).length, needs: first.needs.map((n) => n.question) };
  // the page draws it: the panel is told to read the step again (one URL box is a whole entry)
  const end = Date.now() + 3000;
  while (Date.now() < end && !window.__sent.some((m) => m.type === 'formChanged')) await new Promise((r) => setTimeout(r, 50));
  const told = window.__sent.some((m) => m.type === 'formChanged');
  // Fill pressed on the first read all the same, Skills given (an earlier answer); then Add Another for what the form
  // lacks, the read after it, the late fill, and the check of what the page kept, as the panel runs them
  const skills = first.items.find((it) => /skills/i.test(it.question));
  Object.assign(skills, { value: 'Python (Programming Language), SQL (Programming Language)', source: 'past', checked: true });
  const firstResults = await fill(first.items.filter(JW.willFill));
  const grown = await JWGrow.grow({ read, press: async (frame, kind) => JWAdd.press(kind), fill, wait: (ms) => new Promise((r) => setTimeout(r, ms)) });
  let after = await read(grown.skip);
  const lateResults = await fill(JWFill.late(after.items));
  after = await read(grown.skip);
  for (const it of after.items) if (it.value && it.filled) it.result = { ok: true };
  const changed = JWFill.kept(after.items, Object.fromEntries(Object.entries(JWPage.held()).map(([id, on]) => [`0:${id}`, on])));
  const val = (sel) => [...document.querySelectorAll(sel)].map((n) => n.value);
  const pills = (key) => [...document.querySelectorAll(`[data-list="${key}"] [data-automation-id="selectedItem"]`)].map((p) => p.textContent.trim());
  const shown = (sel) => [...document.querySelectorAll(sel)].map((n) => n.textContent.trim());
  return {
    before, told, bad: [...firstResults, ...lateResults].filter((r) => !r.ok),
    stopped: grown.stopped, added: grown.added.map((a) => `${a.kind} ${a.n}`), pressed: window.__pressed,
    toAddAfter: JWFill.toAdd(after.items, after), needs: after.needs.map((n) => n.question), changed,
    headings: shown('h5'), titles: val('input[name="jobTitle"]'), companies: val('input[name="companyName"]'), urls: val('input[name="url"]'),
    numbers: val('input[name="certificationNumber"]'), schools: pills('school'), certs: pills('certification'), skills: pills('skills'),
    dates: shown('[data-automation-id$="-display"]'), uploaded: window.__uploaded,
  };
}""", [HISTORY, EDUCATION, CERTS, DETAILS, PDF])
        b.close()
        return got


def test_every_section_gets_its_entries_and_every_entry_is_filled(done):
    """Work Experience and Education from their bare Add, one certification entry per certification on file, each
    certificate in its own entry's Attachments box (none called missing before its entry exists), the blank Websites 1
    the page drew after the first read filled (the page asks for a new read; Fill on the old read still fills it after
    Add Another) and one more website entry for the second link, Skills picked from its list and still held at the
    end. Only the sections' Add buttons are pressed, never Save and Continue."""
    assert done["stopped"] == "" and done["bad"] == [] and done["toAddAfter"] == []
    assert done["headings"] == ["Work Experience 1", "Work Experience 2", "Education 1", "Certifications 1", "Certifications 2", "Websites 1", "Websites 2"]
    assert done["titles"] == ["Staff Engineer", "Engineer"] and done["companies"] == ["Initech", "Umbrella"]
    assert done["dates"][:4] == ["03", "2021", "MM", "YYYY"]  # the current role has no end
    assert done["schools"] == ["Springfield State University"]
    assert done["certs"] == ["Globex Cloud Practitioner (GCP)", "Initech Certified Analyst"] and done["numbers"] == ["GCP-2001", ""]
    assert done["before"]["needs"] == [] and done["needs"] == []
    assert sorted(done["uploaded"].values()) == [["globex-cloud.pdf"], ["initech-analyst.pdf"]]
    assert done["before"]["sites"] == 0 and done["told"] is True
    assert done["urls"] == ["https://jordan.example.com", "https://github.com/jordan-example"]
    assert done["skills"] == ["SQL (Programming Language)", "Python (Programming Language)"] and done["changed"] == 0
    assert set(done["pressed"]) <= {"Work-Experience", "Education", "Certifications", "Websites"}
