"""scrub_structure.py: a saved form step becomes a fixture with nothing that ties it to a person, employer or job."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "chrome-extension" / "tools"))
import scrub_structure

PILL = "0123456789abcdef0123456789abcdef"
SAVED = (f'<h2 data-automation-id="jobTitleHeading" class="css-x1">Chief Widget Officer</h2>'
         f'<div class="css-y2" id="pill-{PILL}" aria-labelledby="pill-{PILL}">Globex Corp ‹…›</div>'
         '<p>Did you work at globex corp before?</p><span id="12345678-1234-4abc-8def-1234567890ab"></span>')


def test_ids_stay_paired_and_names_values_and_classes_go():
    out = scrub_structure.scrub(SAVED, "Platform Engineer", {"Globex Corp": "Initech"}, "Initech Option")
    assert "class=" not in out and "Chief Widget" not in out and "‹…›" not in out
    assert "globex" not in out.lower() and out.count("Initech") == 3  # either case of the name, and the value
    assert PILL not in out and out.count(f"pill-{1:032x}") == 2  # still pointing at each other
    assert "12345678-1234" not in out and ">Platform Engineer<" in out
