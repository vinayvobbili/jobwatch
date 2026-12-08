"""The "try jobwatch in your browser" page (site/try/, built by scripts/try_demo.py): its copies of the extension's
scripts are current, it asks nothing of the network, and what it shows about carrying answers over is what jobwatch
and the extension really do with its two made-up forms."""
# ruff: noqa: E501  (the cases are form text)

import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from jobwatch import pastfacts

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site" / "try"
spec = importlib.util.spec_from_file_location("try_demo", ROOT / "scripts" / "try_demo.py")
try_demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(try_demo)
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# The questions the demo carries from Initech's form to Globex's (site/try/initech.html, globex.html)
ESSAY = ("Tell us about a project you're proud of.", "Describe a project you're most proud of, and your part in it.")
ZONE = ("Which time zone do you prefer to work in?", "What time zone do you prefer to work in?")


def test_the_copies_match_the_extension(tmp_path):
    assert try_demo.stale() == [], "run scripts/try_demo.py build"
    assert set(try_demo.build(out=tmp_path)) == set(try_demo.COPIED)
    assert try_demo.build(out=tmp_path) == []   # a second build changes nothing
    (tmp_path / "page.js").write_text("changed", encoding="utf-8")
    assert try_demo.stale(out=tmp_path) == ["page.js"]


def test_the_page_reaches_for_nothing_outside_itself():
    """Every page forbids requests in its policy, and no script or style comes from another site."""
    for page in SITE.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        assert "connect-src 'none'" in html and "default-src 'self'" in html, page.name
        assert not re.search(r"<(script|link|img|iframe)[^>]+(src|href)=\"(https?:)?//", html), page.name
    for code in [*SITE.glob("*.js")]:
        text = code.read_text(encoding="utf-8")
        assert not re.search(r"\b(fetch|XMLHttpRequest|sendBeacon|WebSocket|localStorage|sessionStorage|indexedDB)\b", text), code.name


def test_an_edited_essay_can_support_the_next_draft():
    """jobwatch sends an earlier answer with a new question only when the two read alike and it isn't off limits
    (pastfacts.relevant): the demo's pair must pass, with the employer's name taken out."""
    old, new = ESSAY
    assert pastfacts._alike(old, new) >= pastfacts.ALIKE
    assert not pastfacts._off_limits(old) and not pastfacts._off_limits(new)
    assert pastfacts._scrub("Shipped at Initech, for Initech's team.", "Initech") == "Shipped at [the employer], for [the employer] team."


def test_a_visitor_fills_edits_sends_and_sees_the_next_form_start_from_it():
    """The whole tour in Chromium, through the extension's own page.js: no request leaves the page's own address."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with try_demo.serving() as base, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        asked, errors = [], []
        page.on("request", lambda r: asked.append(r.url))
        page.on("pageerror", lambda e: errors.append(str(e)))
        got = try_demo.tour(page, base, "dark")
        browser.close()
    assert not errors
    assert asked and all(u.startswith(base) for u in asked), [u for u in asked if not u.startswith(base)]
    initech, globex = got["initech"], got["globex"]
    assert got["marks"] == 2
    assert got["counts"] == ("11", "2")   # every field filled, pay included; the visitor's two: time zone and project
    assert "an empty box" in got["peek"] and "null" in got["peek"] and "anywhere in its page: no" in got["peek"]
    assert (initech["first_name"], initech["location"], initech["salary"]) == ("Jordan", "Boulder, CO", "150000")
    assert initech["project"].endswith(try_demo.EDIT)
    assert " ".join(got["added"]) == try_demo.EDIT.strip()          # the panel shows exactly what the visitor added
    assert "Veteran status: I am not a protected veteran (not kept: voluntary)" in got["sent"]
    # the next form: the short answer comes back as it was typed, the pay from this posting, the essay never pasted
    assert globex["timezone"] == try_demo.ZONE
    assert globex["salary"] == ""                                    # pay waits for its own click
    assert "Waiting for your click" in got["panel"] and "165,000" in got["panel"]   # Globex's own range, never Initech's
    assert globex["project"] and try_demo.EDIT.strip() not in globex["project"]
    assert "[the employer]" in got["panel"] and "Initech's form" in got["panel"]


@needs_node
def test_the_extension_carries_the_demo_answers_over(tmp_path):
    """The extension's own matcher offers the time zone answer back as sure, and the essay only to start from."""
    js = tmp_path / "case.js"
    js.write_text(f"""const JW = require({json.dumps(str(ROOT / "chrome-extension" / "logic.js"))});
const past = [{{question: {json.dumps(ZONE[0])}, answer: 'Mountain Time', company: 'Initech'}},
  {{question: {json.dumps(ESSAY[0])}, answer: 'A long answer about a pipeline that I built with every team, one at a time, over a year, and how releases went from hours to minutes for all of them in the end.', company: 'Initech'}}];
const plan = JW.buildPlan([
  {{id: 'a', kind: 'text', question: {json.dumps(ZONE[1])}, options: []}},
  {{id: 'b', kind: 'textarea', question: {json.dumps(ESSAY[1])}, options: []}},
  {{id: 'c', kind: 'text', question: 'What salary are you expecting?', options: []}}], {{}}, past, {{pay: {{value: 165000, why: 'mid'}}}});
console.log(JSON.stringify(plan.map((p) => [p.tier, p.source, p.value, !!p.earlier])));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [["ready", "past", "Mountain Time", False], ["need", "none", "", True],
                                    ["check", "pay", "165000", False]]
