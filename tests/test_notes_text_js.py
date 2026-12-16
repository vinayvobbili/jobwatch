"""The notes timeline's words (notes-text.js): a long entry reads as paragraphs without losing a word, a day reads
as how long ago, and the search finds an entry by its words, day or source. Run in node; made-up text."""

import json
import shutil
import subprocess

import pytest

from .test_page_js import page_function


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_an_entry_is_paragraphs_that_keep_every_word_and_a_day_reads_as_ago(tmp_path):
    long_run = " ".join(f"Dana Reyes wrote line {n} of the email about v1.{n} of the plan." for n in range(1, 13))
    js = tmp_path / "notes.js"
    source = "".join(page_function(name) for name in ("noteAgo", "notePieces", "noteMatches"))
    js.write_text(f"const NOTE_SOURCES = {{ email: {{ label: 'Email' }} }};\n{source}\n" + f"""
const long = {json.dumps(long_run)};
console.log(JSON.stringify({{
  lines: notePieces("First line.\\nSecond line.\\n\\nThird after a blank."),
  long: notePieces(long), none: notePieces(""),
  ago: ["2026-12-16", "2026-12-15", "2026-12-11", "2026-11-26", "2026-09-10", "2024-01-05", "2026-12-20", "", null]
    .map(d => noteAgo(d, "2026-12-16")),
  found: [noteMatches({{ text: "Phone screen with Dana", day: "2026-11-20", source: "email" }}, "dana 11-20 email"),
          noteMatches({{ text: "Phone screen", day: "", label: "11/20", source: "" }}, "onsite"),
          noteMatches({{ text: "x" }}, "")],
}}));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["lines"] == ["First line.", "Second line.", "Third after a blank."]
    assert len(got["long"]) > 1 and max(len(p) for p in got["long"]) <= 330
    assert " ".join(got["long"]) == long_run  # nothing dropped, including the "v1.3" that has a dot inside a word
    assert got["none"] == []
    assert got["ago"] == ["today", "yesterday", "5d ago", "2w ago", "3mo ago", "2y ago", "in 4d", "", ""]
    assert got["found"] == [True, False, True]
