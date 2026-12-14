"""A note entry that starts with HOLD holds the job until a later UNHOLD or HOLD LIFTED: the same reading on the
page's cards (static/page/note-hold.js) and in the Apply next order (applynext.held). The notes are made up."""

import json
import shutil
import subprocess
from importlib import resources

import pytest

from jobwatch.applynext import held

FIRST = "2031-03-02: Spotted on the Initech board."
HOLD = "2031-03-09: HOLD: don't apply until the Globex team answers."
# (note, the hold's text on the page, or None when nothing holds the job)
CASES = [
    (f"{FIRST} {HOLD}", "don't apply until the Globex team answers."),
    (f"{FIRST} 2031-03-09 hold - ask first", "ask first"),                        # any case, no colon
    (f"{HOLD} 2031-03-12: Tailored the resume.", "don't apply until the Globex team answers."),
    (f"{HOLD} 2031-03-12: UNHOLD: they answered.", None),
    (f"{HOLD} 2031-03-12: Hold lifted, it was on hold long enough.", None),
    (f"{HOLD} 2031-03-12: unhold 2031-03-20: HOLD: again", "again"),
    ("2031-03-02: Holding company, the hold music was long.", None),              # HOLD only as the entry's first word
    (FIRST, None),
    ("", None),
]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_held_job_sorts_last_and_the_rest_keep_their_order(tmp_path):
    source = resources.files("jobwatch").joinpath("static", "page", "note-hold.js").read_text(encoding="utf-8")
    js = tmp_path / "last.js"
    jobs = [{"id": "a", "note": HOLD}, {"id": "b"}, {"id": "c", "note": FIRST}, {"id": "d", "note": HOLD}]
    js.write_text(source + f"\nconsole.log(JSON.stringify(heldLast({json.dumps(jobs)}).map(j => j.id)));",
                  encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["b", "c", "a", "d"]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_hold_is_read_and_lifted_the_same_by_the_page_and_the_order(tmp_path):
    source = resources.files("jobwatch").joinpath("static", "page", "note-hold.js").read_text(encoding="utf-8")
    js = tmp_path / "hold.js"
    js.write_text(source + f"\nconst notes = {json.dumps([n for n, _ in CASES])};\n"
                  "console.log(JSON.stringify({ holds: notes.map(n => jobHold(n)?.text ?? null),"
                  " lines: noteLines(notes[0]), shown: noteTitle('2031-03-09: Booked.\\n2031-03-02: Late news.\\n"
                  "Room 4.\\n2031-03-09: Moved.') }));", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["holds"] == [text for _, text in CASES]
    assert got["lines"] == [["2031-03-02", "Spotted on the Initech board."],
                            ["2031-03-09", "HOLD: don't apply until the Globex team answers."]]
    # latest date on top, the later-added first on one date, an undated line under the entry it follows
    assert got["shown"] == "2031-03-09: Moved.\n2031-03-09: Booked.\n2031-03-02: Late news.\nRoom 4."
    for note, text in CASES:
        assert bool(held(note)) == (text is not None), note
