"""A form's Websites and Languages sections and its "Resume/CV and Certifications" upload box, drawn like the real ones
(made-up data). Fill adds one entry per website link the form doesn't hold or ask for elsewhere (never LinkedIn) and one
per language, with levels from the form's own list, and puts every registered certificate file beside the resume. Only
the sections' own Add buttons are pressed. Skipped without Playwright's Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

import base64

import pytest

from jobwatch import languages
from tests.test_workday_entries_browser import EXT, SCRIPTS
from tests.test_workday_real_shapes_browser import URL

sync_api = pytest.importorskip("playwright.sync_api")

ALL = [(EXT / "certs.js").read_text(encoding="utf-8"), (EXT / "more-entries.js").read_text(encoding="utf-8"), *SCRIPTS]

PAGE = """<div data-automation-id="applyFlowPage"><h2>My Experience</h2>
<div role="group" aria-labelledby="lang-h"><h3 id="lang-h">Languages</h3><div id="lang-list"></div><div><button type="button" id="add-lang">Add</button></div></div>
<div role="group" aria-labelledby="cv-h"><h3 id="cv-h">Resume/CV and Certifications</h3>
<div data-automation-id="formField-resume"><p>Please upload your resume and any required certifications applicable to the position.</p>
<label for="resume">Upload a file (5MB max)</label><input type="file" id="resume" multiple></div></div>
<div role="group" aria-labelledby="web-h"><h3 id="web-h">Websites</h3><div id="web-list"></div><div><button type="button" id="add-web">Add</button></div></div>
<div role="group" aria-labelledby="social-h"><h3 id="social-h">Social Network URLs</h3><label for="li">LinkedIn</label><input type="text" id="li"></div>
<button type="button" data-automation-id="pageFooterNextButton">Save and Continue</button><button type="button" id="send">Submit</button></div>"""

SCRIPT = r"""
window.__pressed = [];
document.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b && b.id) window.__pressed.push(b.id); }, true);
const LANGS = ['Select One', 'English', 'French', 'German', 'Spanish'];
const LEVELS = ['Select One', '1 - Beginner', '2 - Intermediate', '3 - Advanced', '4 - Fluent'];
function dropdown(button, options) {
  button.addEventListener('click', () => {
    if (document.getElementById('menu')) return;
    const ul = document.createElement('ul'); ul.id = 'menu'; ul.setAttribute('role', 'listbox');
    for (const t of options) {
      const li = document.createElement('li'); li.setAttribute('role', 'option'); li.textContent = t;
      li.addEventListener('click', () => { button.textContent = t; ul.remove(); }); ul.append(li);
    }
    document.body.append(ul);
  });
}
document.addEventListener('mousedown', (e) => { const m = document.getElementById('menu'); if (m && !m.contains(e.target)) m.remove(); });
const list = (n, key, label) => `<div data-automation-id="formField-${key}"><label for="${key}-${n}">${label}<abbr aria-hidden="true">*</abbr></label><button type="button" aria-haspopup="listbox" id="${key}-${n}" class="${key}">Select One</button></div>`;
function adder(button, listId, title, body, wire) {
  document.getElementById(button).addEventListener('click', () => {
    const n = document.getElementById(listId).children.length + 1;
    const node = document.createElement('div');
    node.setAttribute('role', 'group'); node.setAttribute('aria-labelledby', `${listId}-${n}`);
    node.innerHTML = `<h4 id="${listId}-${n}">${title} ${n}</h4>${body(n)}`;
    setTimeout(() => { document.getElementById(listId).append(node); wire(node); }, 120);
  });
}
adder('add-lang', 'lang-list', 'Languages', (n) => `${list(n, 'language', 'Language')}<div><input type="checkbox" id="fluent-${n}" class="fluent"><label for="fluent-${n}">I am fluent in this language.</label></div>${list(n, 'overall', 'Overall')}${list(n, 'reading', 'Reading')}`,
  (node) => { dropdown(node.querySelector('.language'), LANGS); node.querySelectorAll('.overall, .reading').forEach((b) => dropdown(b, LEVELS)); });
adder('add-web', 'web-list', 'Websites', (n) => `<div data-automation-id="formField-url"><label for="url-${n}">URL<abbr aria-hidden="true">*</abbr></label><input type="text" id="url-${n}" class="url"></div>`, () => {});
"""

DETAILS = {"linkedin": "https://linkedin.com/in/jordan-example", "website": "jordan.example.com", "github": "https://github.com/jordan-example"}
SPOKEN = [{"name": "French", "level": "Native"}, {"name": "German", "level": "Advanced"}]
CERTS = [
    {"id": "initech-analyst", "name": "Initech Certified Analyst", "status": "expired", "file": True, "file_name": "initech-analyst.pdf"},
    {"id": "globex-cloud", "name": "Globex Cloud Practitioner", "status": "active", "file": True, "file_name": "globex-cloud.pdf"},
    {"id": "umbrella-data", "name": "Umbrella Data Engineer", "status": "active", "file": False, "file_name": ""},
]
PDF = base64.b64encode(b"%PDF-1.4 made-up certificate").decode()


@pytest.fixture(scope="module")
def done():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        page = b.new_page()
        page.route(URL, lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8",
                                                   body=f"<!doctype html><html><body>{PAGE}<script>{SCRIPT}</script></body></html>"))
        page.goto(URL)
        page.evaluate("() => { window.__sent = []; window.chrome = { runtime: { id: 'test', sendMessage: (m) => { window.__sent.push(m); } } }; }")
        for s in ALL:
            page.add_script_tag(content=s)
        page.evaluate("() => JWPage.watch()")  # as background.js does once the person has pressed Fill
        page.set_input_files("#resume", files=[{"name": "resume.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 made-up resume"}])
        got = page.evaluate("""async ([details, spoken, certs, pdf]) => {
  const read = async () => {
    const scan = await JWPage.scan();
    const addable = Object.fromEntries((scan.addable || []).map((k) => [k, 0]));
    const more = JWMore.plan(scan.fields, details, spoken);
    const items = JW.buildPlan(scan.fields, details, [], { certifications: certs, languages: spoken });
    return { items, addable, langCount: more.counts.language, siteCount: more.counts.website };
  };
  const fill = async (rows) => JWPage.fill(rows.map(({ id, kind, value, source }) => ({ id, kind, value, source })));
  const first = await read();
  const grown = await JWGrow.grow({ read, press: async (frame, kind) => JWAdd.press(kind), fill, wait: (ms) => new Promise((r) => setTimeout(r, ms)) });
  const upload = async () => {
    const now = await read();
    const rows = JWCerts.documents(now.items, certs, false).rows;
    await JWPage.fill(rows.filter(JW.willFill).map((it) => ({ id: it.id, kind: 'file', value: it.value, cert: true, resume: { name: it.value, type: 'application/pdf', b64: pdf } })));
    return { rows: rows.length, needs: JWCerts.documents(now.items, certs, false).needs.map((n) => n.question) };
  };
  const once = await upload();
  await upload(); // a second press of Fill
  const after = await read();
  const texts = (sel) => [...document.querySelectorAll(sel)].map((n) => (n.tagName === 'INPUT' ? n.value : n.textContent));
  return {
    addable: Object.keys(first.addable), stopped: grown.stopped, lacking: JWFill.missing(after.items, after, ''),
    again: JWFill.toAdd(after.items, after),
    languages: texts('.language'), overall: texts('.overall'), reading: texts('.reading'),
    fluent: [...document.querySelectorAll('.fluent')].map((c) => c.checked),
    urls: texts('.url'), linkedin: document.getElementById('li').value,
    files: [...document.getElementById('resume').files].map((f) => f.name), needs: once.needs,
    pressed: window.__pressed.filter((id) => id.startsWith('add-') || id.includes('Footer')),
  };
}""", [DETAILS, SPOKEN, CERTS, PDF])
        page.click("#send")  # the person's own press: what would be recorded as sent
        got["sent"] = page.evaluate("() => window.__sent.filter((m) => m.type === 'captured').pop().files.map((f) => [f.kind, f.name, !!f.b64])")
        b.close()
        return got


def test_one_website_entry_per_link_and_one_language_entry_per_language(done):
    assert {"language", "website"} <= set(done["addable"]) and done["stopped"] == ""
    assert done["urls"] == ["https://jordan.example.com", "https://github.com/jordan-example"]
    assert done["linkedin"] == ""  # no entry's link ever goes in LinkedIn's box
    assert done["languages"] == ["French", "German"]
    # the list stops at Fluent, which a native speaker takes; the fluent box only for Native or Fluent
    assert done["overall"] == done["reading"] == ["4 - Fluent", "3 - Advanced"]
    assert done["fluent"] == [True, False]
    assert done["again"] == [] and done["lacking"] == []
    assert set(done["pressed"]) == {"add-lang", "add-web"}


def test_every_certificate_file_goes_beside_the_resume_once(done):
    assert done["files"] == ["resume.pdf", "initech-analyst.pdf", "globex-cloud.pdf"]
    assert done["needs"] == ["Certificate document needed: Umbrella Data Engineer"]
    # recorded as sent: the resume is the resume, the certificates are named beside it and not copied
    assert done["sent"] == [["resume", "resume.pdf", True], ["other", "initech-analyst.pdf", False], ["other", "globex-cloud.pdf", False]]


def test_links_levels_and_the_profile_key(tmp_path):
    import json
    import shutil
    import subprocess

    profile = tmp_path / "profile.yaml"
    profile.write_text("languages:\n  - {name: French, level: Native}\n  - German\n  - {level: Fluent}\n", encoding="utf-8")
    assert languages.load(profile) == [{"name": "French", "level": "Native"}, {"name": "German", "level": ""}]
    assert languages.load(None) == []
    if not shutil.which("node"):
        pytest.skip("needs node")
    js = tmp_path / "case.js"
    js.write_text(f"""globalThis.JW = require({json.dumps(str(EXT / "logic.js"))});
const M = require({json.dumps(str(EXT / "more-entries.js"))});
const C = require({json.dumps(str(EXT / "certs.js"))});
const certs = {json.dumps([{**c, "file": bool(c["file"])} for c in CERTS])};
const cv = (multiple, help) => ({{ id: 'f', kind: 'file', question: 'Upload a file', sections: ['Resume/CV'], help, multiple }});
const asked = (f) => C.documents([{{ ...f, asksCerts: C.asksCerts(f) }}], certs, false);
const url = (id, current) => ({{ id, kind: 'text', question: 'URL', current, filled: !!current, sections: ['Websites 1', 'Websites'] }});
const github = {{ id: 'g', kind: 'text', question: 'GitHub URL', sections: ['My Information'] }};
const d = {json.dumps(DETAILS)};
console.log(JSON.stringify({{
  silent: [asked(cv(true, 'Upload your resume.')), asked(cv(false, 'Include any certifications.')), asked(cv(true, 'Do not upload certifications.'))],
  linkedin: M.links({{ website: 'https://www.linkedin.com/in/x', github: '' }}),
  held: M.plan([url('a', 'http://www.jordan.example.com/')], d, []).counts.website,
  dedicated: [...M.plan([url('a', ''), github], {{ github: d.github }}, []).rows.values()].map((r) => r.value),
  levels: [M.levelOption('Fluent', ['Near native', 'Basic']), M.levelOption('Advanced', ['Advanced Beginner', 'Upper Advanced']),
    M.levelOption('Native', ['Fluent', 'Native or bilingual']), M.levelOption('Fluent', ['Professional working'])],
}}));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    # no certifications section and no box that asks for several: nothing is attached and nothing is said
    assert got["silent"] == [{"rows": [], "needs": []}] * 3
    assert got["linkedin"] == [] and got["held"] == 1 + 1 and got["dedicated"] == [""]
    assert got["levels"] == ["", "", "Native or bilingual", ""]
