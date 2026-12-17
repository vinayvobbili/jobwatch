"""When the side panel may say a Fill is done (fill-state.js), how Workday's search list picks the one school
(workday.js choose) and which Degree entry is the profile's (logic.js degreeOption). Run with node; made-up data."""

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
