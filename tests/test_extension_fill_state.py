"""When the side panel may say a Fill is done (fill-state.js), how Workday's search list picks the one school
(workday.js choose) and which Degree entry is the profile's (logic.js degreeOption). Run with node; made-up data."""

# ruff: noqa: E501  (JS source)
import json
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def run_js(tmp_path, body: str):
    js = tmp_path / "case.js"
    load = "".join(f"require({json.dumps(str(EXT / n))});\n" for n in ("logic.js", "workday.js", "fill-state.js"))
    js.write_text(f"globalThis.JW = require({json.dumps(str(EXT / 'logic.js'))});\n{load}{body}", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_the_panel_never_says_filled_while_a_fill_is_pending_or_was_refused(tmp_path):
    """Seen live: "Filled! Nicely done." while Add Another was still adding entries and the school, dates and Field of
    Study were empty. Done only after every row has a read-back result and no entry is still being added; a refused or
    required-and-empty row turns the cheer into how many need the person."""
    got = run_js(tmp_path, """
const ok = { kind: 'text', question: 'Job Title', value: 'SRE', checked: true, required: true,
  result: { ok: true } };
const field = { kind: 'combobox', question: 'Field of Study', value: 'Computer Science',
  checked: true };  // its search not back yet
const school = { kind: 'text', question: 'School or University', value: 'Globex State University',
  checked: true, required: true,
  result: { ok: false, error: 'No single entry in the list is "Globex State University": pick it yourself' } };
const from = { kind: 'date', question: 'From', value: '', required: true,
  note: 'Your profile gives only the year (2011) for this job.' };
const o = JWFill.outcome;
console.log(JSON.stringify([
  o([ok, field], { pending: 1 }), o([ok], { growing: 5 }), o([ok], { going: true }).done,
  o([ok]), o([ok, school]), o([ok, from]).text, JW.leftBlank([ok, school]).map((r) => r.question), JW.willFill(school),
]));""")
    assert got[0] == {"done": False, "mood": "focused", "text": "Still filling: 1 answer going in..."}
    assert got[1]["done"] is False and "adding 5 entries" in got[1]["text"]
    assert got[2] is False  # suggestions still going in
    assert got[3] == {"done": True, "mood": "cheering", "text": "Filled! Nicely done."}
    assert got[4] == {"done": True, "mood": "focused", "text": "Filled 1; 1 needs you: see the list."}
    assert got[5] == "Filled 1; 1 needs you: see the list."
    assert got[6] == ["School or University"] and got[7] is False  # refused: in Need you, not "to fill" again


@needs_node
def test_no_cheer_with_entries_missing_or_a_required_field_the_page_left_empty(tmp_path):
    """Seen live: "Filled! Nicely done. 9 filled" with Work Experience 3 blank, three of six roles never added, and
    Degree still on "Select One" (required) though the panel listed nothing. Missing entries and a required field
    that is empty at the end of the press (never filled, or emptied again by the page) go to Need you."""
    got = run_js(tmp_path, """
const row = (id, entry, question, extra) => ({ id, kind: 'text', entry, question, value: 'x', checked: true, required: true, result: { ok: true }, ...extra });
const items = [row('0:f1', 1, 'Job Title'), row('0:f2', 2, 'Job Title'), row('0:f3', 3, 'Job Title')];
const counts = { workCount: 6, eduCount: 1, certCount: 2, addable: { cert: 0 } };
const lacking = JWFill.missing(items, counts, 'Pressed Add, but work experience 4 showed no boxes jobwatch could read.');
// Degree: a Workday dropdown, required by its own name, no single choice on file: never filled, so never "done"
const degree = { id: '0:f9', kind: 'combobox', edu: 1, question: 'Degree', value: '', required: true, filled: false, note: 'No single choice in the list is a Bachelor\\'s degree: pick it yourself.' };
const school = { id: '0:f8', kind: 'text', edu: 1, question: 'School or University', value: 'Globex State University', checked: true, required: true, result: { ok: true } };
const kept = [school, { ...degree, value: "Bachelor's", checked: true, result: { ok: true } }];
const changed = JWFill.kept(kept, { '0:f8': true, '0:f9': false });  // the page put Degree back on Select One
console.log(JSON.stringify([
  JWFill.toAdd(items, counts), lacking.map((m) => m.question), JWFill.outcome(items, { lacking }),
  JWFill.outcome(items), JWFill.outcome([...items, degree]), JW.leftBlank([...items, degree]).map((r) => r.question),
  changed, JW.leftBlank(kept).map((r) => r.question), JWFill.outcome(kept).mood,
]));""")
    assert got[0] == [{"kind": "work", "have": 3, "want": 6}, {"kind": "cert", "have": 0, "want": 2}]
    assert got[1] == ["Work Experience 4 to 6", "Certification 1 to 2"]
    assert got[2] == {"done": True, "mood": "focused", "text": "Filled 3; 2 need you: see the list."}
    assert got[3]["mood"] == "cheering"  # every entry there and filled
    assert got[4]["mood"] == "focused" and got[5] == ["Degree"]
    assert got[6] == 1 and got[7] == ["Degree"] and got[8] == "focused"


@needs_node
def test_sections_shown_only_as_add_buttons_get_their_entries_and_each_certificate_its_own_entry_s_box(tmp_path):
    """Seen live on Workday: Work Experience and Education were each a bare Add button and were never added to; every
    certificate was "attach it yourself: no box" before its entry existed, then all went in the first entry's box."""
    got = run_js(tmp_path, f"""const C = require({json.dumps(str(EXT / "certs.js"))});
const certs = [{{ id: 'a', name: 'Globex Cloud Practitioner', file: true, file_name: 'a.pdf' }}, {{ id: 'b', name: 'Initech Certified Analyst', file: true, file_name: 'b.pdf' }}];
const name = (n, certId) => ({{ id: `0:n${{n}}`, kind: 'text', cert: n, key: 'cert.name', certId }});
const box = (n) => ({{ id: `0:b${{n}}`, frameId: 0, kind: 'file', question: 'Attachments', sections: [`Certifications ${{n}}`, 'Certifications'] }});
console.log(JSON.stringify([
  JWFill.toAdd([], {{ workCount: 2, eduCount: 1, addable: {{ work: 0, education: 0 }} }}),
  C.documents([], certs, true),
  C.documents([name(1, 'a'), box(1)], certs, true).rows.map((r) => r.id),
  C.documents([name(1, 'b'), box(1), name(2, 'a'), box(2)], certs, true).rows.map((r) => r.id),
  JWFill.late([{{ site: 1, kind: 'text', value: 'https://x.example.com', checked: true }}, {{ kind: 'text', value: 'y', checked: true }}]).length,
]));""")
    assert got[0] == [{"kind": "work", "have": 0, "want": 2}, {"kind": "education", "have": 0, "want": 1}]
    assert got[1] == {"rows": [], "needs": []}  # the boxes come with the entries Add Another opens
    assert got[2] == ["0:b1~cert~a"]  # the second waits for its own entry
    assert got[3] == ["0:b2~cert~a", "0:b1~cert~b"]
    assert got[4] == 1


@needs_node
def test_a_refused_row_stays_refused_after_the_form_is_read_again(tmp_path):
    got = run_js(tmp_path, """
const school = (id, edu, value) => ({ id, kind: 'text', key: 'education.school', edu,
  question: 'School or University', value });
const before = [{ ...school('0:f9', 1, 'Globex State University'), result: { ok: false, error: 'x' } },
  { id: '0:f1', kind: 'text', question: 'Job Title', value: 'SRE', result: { ok: true } }];
const after = [school('0:f30', 1, 'Globex State University'), school('0:f31', 2, 'Umbrella College')];
const n = JWFill.carry(before, after);
console.log(JSON.stringify([n, after.map((r) => !!r.result)]));""")
    assert got == [1, [True, False]]


@needs_node
def test_rows_fill_put_in_still_count_as_filled_after_the_form_is_read_again(tmp_path):
    """Seen live: "Filled 0; 11 need you" under six work entries Add Another had added and filled: the read after it
    saw those boxes as already answered, and only refusals were carried over."""
    got = run_js(tmp_path, """
const title = (id, entry, extra) => ({ id, kind: 'text', key: 'work.title', entry, question: 'Job Title', ...extra });
const before = [title('0:f1', 1, { value: 'SRE', result: { ok: true } }), title('0:f2', 2, { value: 'Analyst', result: { ok: true } })];
const after = [title('0:f40', 1, { value: '', filled: true }), title('0:f41', 2, { value: '', filled: true }), title('0:f42', 3, { value: '', filled: true })];
const n = JWFill.carry(before, after);
console.log(JSON.stringify([n, after.map((r) => !!(r.result && r.result.ok)), JWFill.outcome(after).text]));""")
    assert got == [2, [True, True, False], "Filled! Nicely done."]


@needs_node
def test_a_school_is_the_one_list_entry_that_starts_with_its_whole_name(tmp_path):
    """Seen live: the profile's school against a list of "<State> A&T State University" and "<State> State University
    at <Town>" was refused. The longer name that starts with the whole profile name is the one; A&T is not."""
    got = run_js(tmp_path, """
const c = JWWorkday.choose;
console.log(JSON.stringify([
  c(['Globex A&T State University', 'Globex State University at Springfield'], 'Globex State University'),
  c(['Globex State University', 'Globex State University at Springfield'], 'Globex State University'),
  c(['Globex State University at Springfield', 'Globex State University Online'], 'Globex State University'),
  c(['Globex A&T State University'], 'Globex State University'),
  c(['Globex Statewide College'], 'Globex State'),
]));""")
    assert got == [1, 0, -1, -1, -1]


@needs_node
def test_with_several_bachelor_entries_the_profile_s_own_kind_picks_one(tmp_path):
    got = run_js(tmp_path, """
const list = ['Select One', 'Bachelor of Arts (BA)', 'Bachelor of Science (BS)', "Master's Degree"];
const d = JW.degreeOption;
console.log(JSON.stringify([d("Bachelor's", list, 'BS in Computer Science'), d("Bachelor's", list, 'B.A. History'),
  d("Bachelor's", list, ''), d("Master's", list, 'MS')]));""")
    assert got == [2, 1, -1, 3]
