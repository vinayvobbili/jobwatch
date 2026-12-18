"""Fill's certification entries already on a form (grow-entries.js certsFirst): name first, a certification the
form's list lacks passed over for the next one on file, and only then that one's dates. Run with node; made-up data."""

# ruff: noqa: E501  (JS source)

import json
import shutil
import subprocess
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

CASE = """
globalThis.JW = require(%(logic)s);
require(%(grow)s);
const certs = [{ id: 'a', name: 'Globex Cloud Associate', year: '2020' }, { id: 'b', name: 'Initech Security Pro', year: '2021' },
  { id: 'c', name: 'Umbrella Data Engineer', year: '2022' }];
const inList = new Set(%(in_list)s);
// the form as each read plans it: entry 1's name and issued date, from the first certification on file not skipped
const read = async (skip) => {
  const left = certs.filter((c) => !skip.includes(c.id));
  const c = left[0];
  const row = (id, key, value) => ({ id, key, cert: 1, kind: 'text', value: c ? value : '', checked: !!c, certId: c && c.id });
  return { certCount: left.length, items: [row('0:name', 'cert.name', c && c.name), row('0:issued', 'cert.issued', c && c.year)] };
};
const filled = [];
const fill = async (rows) => rows.map((r) => {
  filled.push(r.value);
  return r.key === 'cert.name' && !inList.has(r.value) ? { id: r.id, ok: false, error: 'not in the list' } : { id: r.id, ok: true };
});
(async () => {
  const first = (await read([])).items;
  const got = await JWGrow.certsFirst({ read, fill }, first);
  console.log(JSON.stringify({ skip: got.skip, notInList: got.notInList.map((c) => c.name), filled,
    ok: got.results.filter((r) => r.ok).map((r) => r.id) }));
})();
"""


def run(tmp_path, in_list):
    js = tmp_path / "case.js"
    js.write_text(CASE % {"logic": json.dumps(str(EXT / "logic.js")), "grow": json.dumps(str(EXT / "grow-entries.js")),
                          "in_list": json.dumps(in_list)}, encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_an_entry_takes_the_first_certification_the_list_has_and_only_its_dates(tmp_path):
    """Seen live: entry 1, already on the form, kept a certification the list lacks. Now the two the list lacks are
    passed over, the third goes in, and the only date filled is the third one's."""
    got = run(tmp_path, ["Umbrella Data Engineer"])
    assert got["skip"] == ["a", "b"]
    assert got["notInList"] == ["Globex Cloud Associate", "Initech Security Pro"]
    assert got["filled"] == ["Globex Cloud Associate", "Initech Security Pro", "Umbrella Data Engineer", "2022"]
    assert got["ok"] == ["0:name", "0:issued"]


@needs_node
def test_no_certification_in_the_list_fills_no_dates(tmp_path):
    got = run(tmp_path, [])
    assert got["skip"] == ["a", "b", "c"] and got["ok"] == []
    assert "2020" not in got["filled"] and len(got["filled"]) == 3
