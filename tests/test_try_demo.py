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
YEARS = ("How many years have you run production systems?", "How long have you been running production systems?")
ZONE = ("Which time zone do you prefer to work in?", "What time zone do you prefer to work in?")


def test_the_copies_match_the_extension(tmp_path):
    assert try_demo.stale() == [], "run scripts/try_demo.py build"
    assert set(try_demo.build(out=tmp_path)) == set(try_demo.wanted())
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
    # the guided story walked end to end on Next alone, each action pressed for the visitor
    assert got["seen"] == ["welcome", "icon", "fill", "tags", "pay", "edit", "peek", "send", "kept", "next", "fill2",
                           "carried", "send2", "end"] and got["end"]
    initech, globex = got["initech"], got["globex"]
    assert got["marks"] == 3                 # the years draft, the essay draft and the pay, tagged on the form
    assert got["counts"] == ("12", "3")      # every field filled, pay included; the visitor's: years, time zone, project
    assert "an empty box" in got["peek"] and "null" in got["peek"] and "anywhere in its page: no" in got["peek"]
    assert (initech["first_name"], initech["location"], initech["salary"]) == ("Jordan", "Boulder, CO", "150000")
    assert initech["years"] == try_demo.YEARS and initech["project"].endswith(try_demo.EDIT)
    assert " ".join(got["added"]).endswith(try_demo.EDIT.strip())   # the notes mark what the visitor added
    assert "Veteran status: I am not a protected veteran (not kept: voluntary)" in got["sent"]
    assert "Recorded in jobwatch as applied." in got["recorded"]    # the real panel's card, from page.js's capture
    # the next form: a reworded question is drafted from the edit and names it, a same question comes back as typed,
    # the pay is this posting's and waits, the essay is never pasted
    assert globex["years"] == try_demo.NEXT_YEARS
    assert f'Based on: Your earlier answer to "How many years have you run production systems?": "{try_demo.YEARS}"' in got["whys"]
    assert globex["timezone"] == try_demo.ZONE
    assert globex["salary"] == "" and "165,000" in got["view"]
    assert globex["project"] and try_demo.EDIT.strip() not in globex["project"]
    assert "[the employer]" in got["notes"]


@needs_node
def test_the_extension_carries_the_demo_answers_over(tmp_path):
    """The extension's own matcher offers the time zone answer back as sure, the essay only to start from, and the
    reworded years question nothing (so it is drafted, from the earlier answer: try.js's draft, as jobwatch would)."""
    js = tmp_path / "case.js"
    js.write_text(f"""const JW = require({json.dumps(str(ROOT / "chrome-extension" / "logic.js"))});
const past = [{{question: {json.dumps(ZONE[0])}, answer: 'Mountain Time', company: 'Initech'}},
  {{question: {json.dumps(YEARS[0])}, answer: 'Six years, the last two leading the on-call rotation', company: 'Initech'}},
  {{question: {json.dumps(ESSAY[0])}, answer: 'A long answer about a pipeline that I built with every team, one at a time, over a year, and how releases went from hours to minutes for all of them in the end.', company: 'Initech'}}];
const plan = JW.buildPlan([
  {{id: 'a', kind: 'text', question: {json.dumps(ZONE[1])}, options: []}},
  {{id: 'b', kind: 'textarea', question: {json.dumps(ESSAY[1])}, options: []}},
  {{id: 'c', kind: 'text', question: 'What salary are you expecting?', options: []}},
  {{id: 'd', kind: 'text', question: {json.dumps(YEARS[1])}, options: []}}], {{}}, past, {{pay: {{value: 165000, why: 'mid'}}}});
console.log(JSON.stringify(plan.map((p) => [p.tier, p.source, p.value, !!p.earlier, JW.autoDraftable(p, true)])));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [["ready", "past", "Mountain Time", False, False], ["need", "none", "", True, True],
                                    ["check", "pay", "165000", False, False], ["need", "none", "", False, True]]
