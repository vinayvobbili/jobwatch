"""What a certification field asks and its answer (certs.js), and which certificate files go where. Run with node;
made-up certifications."""

# ruff: noqa: E501  (JS source)
import json
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_cert_fields_answers_and_documents(tmp_path):
    js = tmp_path / "case.js"
    js.write_text(f"""const C = require({json.dumps(str(EXT / 'certs.js'))});
const expired = {{ id: 'initech-analyst', name: 'Initech Certified Analyst', issuer: 'Initech', issued: {{ month: '03', year: '2019' }},
  expires: {{ month: '03', year: '2022' }}, status: 'expired', credential_id: 'IA-1001', file: true, file_name: 'initech-analyst.pdf' }};
const lasting = {{ id: 'globex-cloud', name: 'Globex Cloud Practitioner', issuer: '', issued: {{ month: '', year: '2023' }}, expires: null,
  status: 'active', file: false, file_name: '' }};
const text = {{ kind: 'text' }};
const items = [
  {{ id: '0:r', kind: 'file', question: 'Resume/CV', resumeField: true, sections: ['Resume'] }},
  {{ id: '0:a', kind: 'file', question: 'Attachments', sections: ['Professional Certifications & Required Documentation'] }},
];
console.log(JSON.stringify({{
  keys: ['Certification', 'Issuing Organization', 'Certification Number', 'Issued Date', 'Expiration Date', 'Status', 'Upload Certificate']
    .map((q) => C.certKey(q, '')),
  entry: [C.certEntry(['Certification 2', 'Certifications'], ''), C.certEntry(['Work Experience 1'], ''), C.certEntry(["Driver's License"], '')],
  expired: ['expires', 'status', 'issued'].map((k) => C.certValue(k, expired, text).value),
  month: C.certValue('issued', expired, {{ type: 'month' }}).value,
  lasting: [C.certValue('expires', lasting, text), C.certValue('issued', lasting, text).note, C.certValue('issuer', lasting, text).note],
  docs: C.documents(items, [expired, lasting], true),
  noSection: C.documents(items, [expired], false),
}}));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["keys"] == ["name", "issuer", "number", "issued", "expires", "status", None]
    assert got["entry"] == [{"n": 2}, None, None]  # a lone "License" heading is never a certifications section
    # expired: its real expiry month and "Expired", never "Active"
    assert got["expired"] == ["03/2022", "Expired", "03/2019"] and got["month"] == "2019-03"
    still, year_only, no_issuer = got["lasting"]
    assert still["value"] == "" and still["leave"] is True  # no expiry on file: left empty, not made up
    assert "2023" in year_only and "issuer" in no_issuer
    rows, needs = got["docs"]["rows"], got["docs"]["needs"]
    # the registered file goes in the documents box, never the resume's; the one with no file is the person's
    assert [(r["id"], r["certId"], r["value"]) for r in rows] == [("0:a~cert~initech-analyst", "initech-analyst", "initech-analyst.pdf")]
    assert [n["question"] for n in needs] == ["Certificate document needed: Globex Cloud Practitioner"]
    assert got["noSection"] == {"rows": [], "needs": []}
