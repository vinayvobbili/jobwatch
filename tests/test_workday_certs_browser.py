"""A tenant's "Professional Certifications & Required Documentation" section, built like Workday's (made-up data): no
entry until its own Add is pressed, each entry's name, issuer and number boxes and key-press-only month/year dates, and
one Attachments box for the documents. Fill adds an entry per certification on file, fills it from the profile (an
expired one keeps its real expiry month, never "Active"), uploads only a registered certificate file and lists the
certification with none. Skipped without Playwright's Chromium.
"""

# ruff: noqa: E501  (form markup)
from __future__ import annotations

import base64

import pytest

from tests.test_workday_entries_browser import EXT, SCRIPTS
from tests.test_workday_real_shapes_browser import SCRIPT, URL, date

sync_api = pytest.importorskip("playwright.sync_api")

# the date boxes and their wiring (window.__wire), without the education step's own lists
WIRE = SCRIPT.split("// the search lists")[0]
ALL = [(EXT / "certs.js").read_text(encoding="utf-8"), *SCRIPTS]  # certs.js plans beside logic.js (background.js)


def box(n: int, key: str, label: str, req: bool = True) -> str:
    star = '<abbr aria-hidden="true">*</abbr>' if req else ""
    return f"""<div data-automation-id="formField-{key}"><label for="certification-{n}--{key}"><span>{label}{star}</span></label><div><input type="text" id="certification-{n}--{key}" name="{key}" aria-required="{str(req).lower()}"></div></div>"""


def cert_entry(n: int, shown: int) -> str:
    when = lambda key, label: date(n, key, label).replace("workExperience-", "certification-")  # noqa: E731
    return f"""<div role="group" aria-labelledby="Certification-{shown}-panel"><div><h4 id="Certification-{shown}-panel">Certification {shown}</h4></div><div data-fkit-id="certification-{n}--null">
{box(n, "certification", "Certification")}{box(n, "issuer", "Issuing Organization", req=False)}{box(n, "certificationNumber", "Certification Number", req=False)}
{when("issuedDate", "Issued Date")}{when("expirationDate", "Expiration Date")}</div></div>"""


PAGE = """<div data-automation-id="applyFlowPage"><h2>My Experience</h2>
<div role="group" aria-labelledby="Certs-section"><h3 id="Certs-section">Professional Certifications &amp; Required Documentation</h3><div id="cert-list"></div>
<div><button type="button" data-automation-id="add-button" id="add-cert">Add</button></div>
<div><h4>Attachments</h4><div data-automation-id="formField-attachments"><label for="attachments">Attachments</label><input type="file" id="attachments" data-automation-id="file-upload-input-ref" multiple></div><ul id="uploaded"></ul></div></div>
<button type="button" data-automation-id="pageFooterNextButton">Save and Continue</button></div>"""

ADD = r"""
let counter = 40;
window.__uploaded = [];
document.getElementById('add-cert').addEventListener('click', () => {
  const shown = document.querySelectorAll('h4[id^="Certification-"]').length + 1;
  const tpl = document.createElement('div');
  tpl.innerHTML = window.__entry.replaceAll('certification-0-', `certification-${++counter}-`).replaceAll('Certification-0-', `Certification-${shown}-`).replace('Certification 0', `Certification ${shown}`);
  setTimeout(() => { const node = tpl.firstElementChild; document.getElementById('cert-list').append(node); window.__wire(node); }, 120);
});
// Workday's upload box: each file chosen is uploaded and listed under it, and the box is emptied for the next one
document.getElementById('attachments').addEventListener('change', (e) => {
  for (const f of e.target.files) { window.__uploaded.push(f.name); const li = document.createElement('li'); li.textContent = f.name; document.getElementById('uploaded').append(li); }
});
"""

# what /ext/context gives (jobwatch/certs.py for_form): the first expired, with a registered file; the second without one
CERTS = [
    {"id": "initech-analyst", "name": "Initech Certified Analyst", "issuer": "Initech", "issued": {"month": "03", "year": "2019"},
     "expires": {"month": "03", "year": "2022"}, "status": "expired", "credential_id": "IA-1001", "url": "", "file": True, "file_name": "initech-analyst.pdf"},
    {"id": "globex-cloud", "name": "Globex Cloud Practitioner", "issuer": "Globex", "issued": {"month": "06", "year": "2023"},
     "expires": None, "status": "active", "credential_id": "", "url": "", "file": False, "file_name": ""},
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
                                                   body=f"<!doctype html><html><body>{PAGE}<script>{WIRE}</script><script>window.__entry = {cert_entry(0, 0)!r};{ADD}</script></body></html>"))
        page.goto(URL)
        for s in ALL:
            page.add_script_tag(content=s)
        got = page.evaluate("""async ([certs, pdf]) => {
  const read = async () => {
    const scan = await JWPage.scan();
    const addable = Object.fromEntries((scan.addable || []).map((k) => [k, 0]));
    return { items: JW.buildPlan(scan.fields, {}, [], { certifications: certs }), workCount: 0, eduCount: 0, certCount: certs.length, addable };
  };
  const fill = async (rows) => JWPage.fill(rows.map(({ id, kind, value, source }) => ({ id, kind, value, source })));
  const first = await read();
  const grown = await JWGrow.grow({ read, press: async (frame, kind) => JWAdd.press(kind), fill, wait: (ms) => new Promise((r) => setTimeout(r, ms)) });
  const now = await read();
  const docs = JWCerts.documents(now.items, certs, now.items.some((it) => it.cert) || 'cert' in now.addable);
  // background.js fill(): a cert file row carries the registered file's bytes (GET /ext/cert), nothing else
  const uploads = await JWPage.fill(docs.rows.map((it) => ({ id: it.id, kind: 'file', value: it.value, source: 'cert', resume: { name: it.value, type: 'application/pdf', b64: pdf } })));
  const val = (k) => [...document.querySelectorAll(`[id$="--${k}"]`)].map((i) => i.value);
  const dates = (k) => [...document.querySelectorAll(`[id$="--${k}"][data-automation-id="dateInputWrapper"]`)].map((w) => [...w.querySelectorAll('[data-automation-id$="-display"]')].map((d) => d.textContent).join('/'));
  return {
    firstAddable: first.addable, added: grown.added.map((a) => a.n), stopped: grown.stopped,
    names: val('certification'), issuers: val('issuer'), numbers: val('certificationNumber'),
    issued: dates('issuedDate'), expires: dates('expirationDate'),
    uploads, uploaded: window.__uploaded, needs: docs.needs.map((n) => n.question),
    pressed: window.__pressed,
  };
}""", [CERTS, PDF])
        b.close()
        return got


def test_each_certification_on_file_is_added_and_filled_with_its_real_dates(done):
    assert "cert" in done["firstAddable"] and done["added"] == [1, 2] and done["stopped"] == ""
    assert done["names"] == ["Initech Certified Analyst", "Globex Cloud Practitioner"]
    assert done["issuers"] == ["Initech", "Globex"]
    assert done["numbers"] == ["IA-1001", ""]
    assert done["issued"] == ["03/2019", "06/2023"]
    # expired: its real expiry month; none on file and still valid: left empty, never made up
    assert done["expires"] == ["03/2022", "MM/YYYY"]
    assert set(done["pressed"]) == {"add-cert"}  # never Save and Continue


def test_only_a_registered_certificate_file_is_uploaded_and_a_missing_one_is_listed(done):
    assert done["uploaded"] == ["initech-analyst.pdf"] and all(r["ok"] for r in done["uploads"])
    assert done["needs"] == ["Certificate document needed: Globex Cloud Practitioner"]
