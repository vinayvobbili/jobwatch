"""Today's Where chip for your own area (static/page/local-area.js)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "jobwatch" / "static" / "page" / "local-area.js"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_local_area_is_any_work_mode_that_names_one_of_your_places():
    jobs = {
        "onsite": ["Boulder, CO"],
        "hybrid": ["Hybrid - louisville"],
        "remote here": ["Boulder, CO (Remote)"],
        "one of several": ["Austin, TX", "Boulder"],
        "nationwide": ["Remote - US"],
        "bare remote": ["Remote"],
        "elsewhere": ["Austin, TX"],  # (as a job let in by nearby_offices is)
        "part of a word": ["Boulderado Springs"],
        "no place": [],
    }
    js = SCRIPT.read_text(encoding="utf-8") + f"""
var settings = {{ filters: {{ locations: ["Remote", "Boulder", "Louisville"] }} }};
const jobs = {json.dumps(jobs)};
const local = Object.keys(jobs).filter(k => inLocalArea({{ locations: jobs[k] }}));
const chips = whereChoices().map(c => c[1]), kept = keptWhere("local");
settings.filters.locations = ["remote"];
console.log(JSON.stringify([local, chips, kept, whereChoices().map(c => c[0]), keptWhere("local")]));
"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [["onsite", "hybrid", "remote here", "one of several"],
                                    ["Any", "Remote", "On-site or hybrid", "Boulder"], "local",
                                    ["any", "remote", "onsite"], "any"]
