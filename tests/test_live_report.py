"""The live form check's report (chrome-extension/tools/live_report.py): each field's verdict, and none of the
person's values printed. Made-up rows."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "chrome-extension" / "tools"))
import live_report

ROWS = [
    {"question": "School or University", "kind": "text", "value": "Globex State University",
     "current": "Globex State University", "edu": 1},
    {"question": "Degree", "kind": "combobox", "value": "Master's", "current": "Master's Degree", "required": True,
     "edu": 1},
    {"question": "From", "kind": "date", "value": "06/2014", "current": "06/2014", "entry": 2},
    {"question": "To", "kind": "date", "value": "07/2020", "current": "", "entry": 2,
     "result": {"ok": False, "error": "The page kept 07/ only"}},
    {"question": "Job Title", "kind": "text", "value": "Analyst", "current": "Clerk", "entry": 1},
    {"question": "Overall Result (GPA)", "kind": "text", "value": "", "current": "3.9", "edu": 1},
    {"question": "Field of Study", "kind": "text", "value": "", "current": "", "required": True,
     "note": 'No single entry in the list is "Data Science": pick it yourself'},
]


def test_each_field_gets_its_verdict():
    verdicts = [live_report.verdict(r, {"Overall Result (GPA)"}) for r in ROWS]
    assert verdicts == ["ok", "ok", "ok", "empty", "wrong", "suggested", "needs-you"]


def test_no_value_of_the_person_is_printed_but_generic_answers_are():
    text, counts = live_report.report(ROWS, {"Overall Result (GPA)"}, extra=["Data Science"])
    for secret in ("Globex State University", "Analyst", "Clerk", "06/2014", "Data Science"):
        assert secret not in text
    assert "meant=Master's" in text  # a degree level says nothing about the person
    assert "The page kept 07/ only" in text and "‹…›" in text  # the reason stays, its value masked
    assert counts == {"ok": 3, "empty": 1, "wrong": 1, "suggested": 1, "needs-you": 1}
