"""A fit's gaps, one per bullet: gap strings that join requirements with " · " are split, never inside brackets
(gaplist.py in Python, splitGap in the page), and the prep sheet and the terminal list one gap per line."""

import json
import shutil
import subprocess
from dataclasses import replace

import pytest

from jobwatch import cli, prep
from jobwatch.gaplist import SEPARATOR, gap_items, split_gap

from .test_page_js import page_const, page_function
from .test_prep import setup  # noqa: F401  (a fixture)

CASES = [
    ("Kafka", ["Kafka"]),
    (f"Kafka{SEPARATOR}Terraform", ["Kafka", "Terraform"]),
    ("Kafka (nice to have, partly)", ["Kafka (nice to have, partly)"]),
    (f"Kafka (nice to have{SEPARATOR}partly){SEPARATOR}Go [must-have{SEPARATOR}missing]",
     ["Kafka (nice to have · partly)", "Go [must-have · missing]"]),
    (f"Kafka (nice to have, partly){SEPARATOR}Terraform (must-have, missing)",
     ["Kafka (nice to have, partly)", "Terraform (must-have, missing)"]),
    ("5+ years · Python", ["5+ years", "Python"]),
    ("5+ years·Python, Go", ["5+ years·Python, Go"]),  # no spaces around the dot: not a separator
    (f"  Kafka {SEPARATOR}{SEPARATOR} Go {SEPARATOR}", ["Kafka", "Go"]),
    (f"Stray ) close{SEPARATOR}Go", ["Stray ) close", "Go"]),
    ("", []),
    (None, []),
]


@pytest.mark.parametrize(("gap", "want"), CASES)
def test_a_joined_gap_splits_into_its_requirements(gap, want):
    assert split_gap(gap) == want


def test_every_gap_in_a_list_comes_out_once_in_order():
    gaps = [f"Kafka{SEPARATOR}Go", "Terraform (nice to have, missing)", "Go", f"Rust{SEPARATOR}Kafka"]
    assert gap_items(gaps) == ["Kafka", "Go", "Terraform (nice to have, missing)", "Rust"]
    assert gap_items(None) == [] and gap_items([]) == []


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_splits_gaps_the_way_the_server_does(tmp_path):
    js = tmp_path / "split.js"
    js.write_text(page_function("splitGap") + f"""
console.log(JSON.stringify({json.dumps([c[0] for c in CASES])}.map(splitGap)));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [c[1] for c in CASES]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_lists_each_gap_once_and_puts_a_partly_chip_on_the_last_of_a_joined_one(tmp_path):
    js = tmp_path / "rows.js"
    js.write_text(page_function("splitGap") + page_const("GAP_TIERS") + page_const("gapRank")
                  + page_function("gapRows") + f"""
const storyFor = (fit, gap, kind) => fit.story.partly.find(r => r.requirement === gap) || null;
const fit = {{ story: {{ partly: [{{ requirement: "Kafka{SEPARATOR}Go", story: "s1" }}] }} }};
const rows = gapRows(fit, ["Kafka{SEPARATOR}Go", "Go", "Rust (nice to have, missing)"]);
console.log(JSON.stringify(rows.map(r => [r.text, r.chip && r.chip.story])));
console.log(JSON.stringify(gapRows(null, ["Kafka{SEPARATOR}Go"]).map(r => [r.text, r.chip])));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    with_story, without = r.stdout.splitlines()
    assert json.loads(with_story) == [["Kafka", None], ["Go", "s1"], ["Rust (nice to have, missing)", None]]
    assert json.loads(without) == [["Kafka", None], ["Go", None]]


def test_a_prep_sheet_lists_each_gap_on_a_line_of_its_own(setup):  # noqa: F811
    cfg, store, _ = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)")
    fit = {"score": 60.0, "must_haves_met": 1, "must_haves_total": 4, "summary": "Fair.", "flags": [],
           "gaps": [f"Kafka (nice to have, partly){SEPARATOR}Terraform", "Go"]}
    sheet = replace(prep.build(cfg, store, job.key), fit=fit)
    md = prep.markdown(sheet)
    for gap in ("Kafka (nice to have, partly)", "Terraform", "Go"):
        assert f"\n- {gap}\n" in md, gap
    assert SEPARATOR not in md.split("## Be ready to be honest about")[1].split("\n## ")[0]
    page = prep.html(sheet)
    for gap in ("Kafka (nice to have, partly)", "Terraform", "Go"):
        assert f"<li>{gap}</li>" in page, gap


def test_a_score_dry_run_prints_one_gap_per_line():
    fit = {"score": 60.0, "must_haves_met": 1, "must_haves_total": 4, "flags": [],
           "gaps": [f"Kafka{SEPARATOR}Terraform (must-have, missing)", "Go"]}
    lines = cli._fit_lines("stored", fit)
    assert [x for x in lines if x.startswith("  gap:")] == [
        "  gap: Kafka", "  gap: Terraform (must-have, missing)", "  gap: Go"]
