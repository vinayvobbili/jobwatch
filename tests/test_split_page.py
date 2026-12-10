"""scripts/split_page.py: cuts the page's parts and proves only text moved (a cut that changes the page, or breaks a
call made while it loads, must show)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import split_page

INDEX = ('<link rel="stylesheet" href="/page/big.css">\n<body>\n<script src="/page/big.js"></script>\n'
         '<script src="/page/last.js"></script>\n')
JS = ('"use strict";\n// -- one\nfunction one() {\n  return two();\n}\none;\n\n'
      '// -- two\nfunction two() {\n  return 2;\n}\n')
CSS = "/* a */\n.a { color: red; }\n/* b */\n.b { color: blue; }\n"
PLAN = {"big.js": [["big-two.js", "// -- two"]], "big.css": [["big-b.css", "/* b */"]]}


@pytest.fixture
def page(tmp_path):
    static = tmp_path / "jobwatch" / "static"
    (static / "page").mkdir(parents=True)
    (static / "index.html").write_text(INDEX)
    (static / "page" / "big.js").write_text(JS)
    (static / "page" / "last.js").write_text('"use strict";\none();\n')
    (static / "page" / "big.css").write_text(CSS)
    return static


def read(static):
    return (static / "index.html").read_text(), lambda name: (static / "page" / name).read_text()


def test_a_split_keeps_the_text_and_the_order(page, tmp_path):
    before, _ = read(page)
    kept = {p.name: p.read_text() for p in (page / "page").iterdir()}
    split_page.apply(PLAN, tmp_path)
    after, new = read(page)
    assert [n for n, _ in split_page.linked(after, new)["js"]] == ["big.js", "big-two.js", "last.js"]
    assert new("big-two.js").startswith('"use strict";\n// -- two\n')
    assert new("big.css") + new("big-b.css") == CSS
    assert split_page.compare(before, kept.__getitem__, after, new) == []
    (page / "page" / "big-b.css").write_text("/* b */\n.b { color: green; }\n")
    assert "the css differs" in split_page.compare(before, kept.__getitem__, after, new)[0]


def test_a_load_time_call_into_a_later_file_is_listed(page, tmp_path):
    (page / "page" / "big.js").write_text(JS.replace("one;\n", "two();\n"))
    before, old = read(page)
    was = split_page.linked(before, old)["js"]
    split_page.apply(PLAN, tmp_path)
    after, new = read(page)
    found = split_page.later_calls(was, split_page.linked(after, new)["js"])
    assert len(found) == 1 and "names two (in big-two.js)" in found[0]


def test_a_cut_that_cannot_be_made_writes_nothing(page, tmp_path):
    with pytest.raises(ValueError, match="anchor"):
        split_page.apply({**PLAN, "big.css": [["big-b.css", "/* nowhere */"]]}, tmp_path)
    assert sorted(p.name for p in (page / "page").iterdir()) == ["big.css", "big.js", "last.js"]


def test_a_stylesheet_cut_inside_a_block_is_caught(tmp_path):
    cut = tmp_path / "half.css"
    cut.write_text("@media print {\n.a { color: red; }\n")
    assert split_page.broken([cut]) == ["half.css was cut inside a block or a comment"]
