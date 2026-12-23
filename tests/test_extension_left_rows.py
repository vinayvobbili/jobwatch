"""Rows the plan leaves to the person with a reason said in "Need you" (`left`), instead of leaving them empty and
quiet: a date picker (a start date is never guessed), a month-only date a form wants a day for, a certificate number the
profile lacks, an address the settings don't hold, and the "ever employed by <this company>" question. Run with node;
made-up data."""
# ruff: noqa: E501  (the cases are tables of form text)

import json
import shutil
from pathlib import Path

import pytest

from tests.test_extension_logic import run_js

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# the plan's rows for scanned fields, then which of them "Need you" lists; `opts` may name certifications and the company
CASE = """
require(%(certs)s);
const fields = %(fields)s.map((f, i) => ({ id: 'f' + i, options: [], help: '', required: false, filled: false, current: '', sections: [], hint: '', ...f }));
const items = JW.buildPlan(fields, %(details)s, %(past)s, %(opts)s);
const need = JW.leftBlank(items);
console.log(JSON.stringify(items.map((it) => ({ q: it.question, value: it.value, source: it.source, left: it.left || '', hint: it.dateHint || '', need: need.includes(it) }))));
"""


def plan(tmp_path, fields, details=None, past=None, opts=None):
    body = CASE % {"certs": json.dumps(str(EXT / "certs.js")), "fields": json.dumps(fields), "details": json.dumps(details or {}),
                   "past": json.dumps(past or []), "opts": json.dumps(opts or {})}
    return run_js(tmp_path, body)


START = {"kind": "text", "question": "When can you start?", "datebox": True, "dateFormat": "DD MMM YYYY"}


@needs_node
def test_a_date_picker_asking_when_you_can_start_is_never_filled_from_a_notice_period_or_an_old_answer(tmp_path):
    """Seen live: a start date box showed "No matching option" and a date of the person's own: it was read as a dropdown.
    A start date is never guessed, neither from "2 weeks" nor from the date an earlier form was given."""
    past = [{"question": "When can you start?", "answer": "01/05/2025", "company": "Globex", "title": "SRE", "applied_at": "2025-01-02"}]
    [row] = plan(tmp_path, [START], {"notice_period": "2 weeks"}, past)
    assert row["value"] == "" and row["need"] and "never guesses a start date" in row["left"]


@needs_node
def test_a_date_the_settings_really_hold_is_written_in_the_boxs_own_format(tmp_path):
    [row] = plan(tmp_path, [START], {"notice_period": "2027-01-04"})
    assert row["value"] == "04 Jan 2027" and not row["need"]
    [row] = plan(tmp_path, [{**START, "dateFormat": "MM/DD/YYYY"}], {"notice_period": "2027-01-04"})
    assert row["value"] == "01/04/2027"


CERT = {"sections": ["Certifications"]}
ISSUED = {**CERT, "kind": "date", "question": "Issued", "parts": ["month", "day", "year"]}
NUMBER = {**CERT, "kind": "text", "question": "Certificate number"}
GCA = {"id": "a", "name": "Globex Cloud Associate", "issued": {"year": "2022", "month": "07"}, "expires": {"year": "2026", "month": "07"}}


@needs_node
def test_a_full_date_asked_of_a_month_is_said_with_why_and_a_day_to_choose_and_so_is_a_missing_number(tmp_path):
    """Seen live: the issued and expiry boxes (MM/DD/YYYY) and the number stayed empty with nothing said."""
    issued, number = plan(tmp_path, [ISSUED, NUMBER], {}, None, {"certifications": [GCA]})
    assert issued["value"] == "" and issued["need"] and issued["hint"] == "07/DD/2022"
    assert "only the month (07/2022)" in issued["left"] and "type the day" in issued["left"]
    assert number["value"] == "" and number["need"] and "no credential number" in number["left"]


@needs_node
def test_a_month_box_still_takes_the_month_and_a_day_the_person_types_is_theirs(tmp_path):
    [row] = plan(tmp_path, [{**CERT, "kind": "text", "question": "Issued", "monthbox": True}], {}, None, {"certifications": [GCA]})
    assert row["value"] == "07/2022" and not row["need"]


@needs_node
def test_an_address_nothing_fills_is_said_in_need_you_and_one_the_settings_hold_is_filled(tmp_path):
    street = {"kind": "text", "question": "Street address"}
    city = {"kind": "text", "question": "City"}
    zip_ = {"kind": "text", "question": "ZIP code"}
    unset = plan(tmp_path, [street, city, zip_], {"city": "Boulder"})
    assert [r["value"] for r in unset] == ["", "Boulder", ""]
    assert "Left for you: home address" in unset[0]["left"] and unset[0]["need"]
    assert unset[2]["need"] and "not in jobwatch Settings" in unset[2]["left"]
    held = plan(tmp_path, [street], {"address_line_1": "100 Main St"})
    assert held[0]["value"] == "100 Main St" and not held[0]["left"]


EVER = {"kind": "select", "question": "Have you ever been employed by Initech?", "options": ["Select one", "Yes", "No"]}


@needs_node
def test_ever_employed_by_this_company_is_no_unless_the_profile_names_it(tmp_path):
    history = [{"company": "Globex", "title": "SRE"}]
    [row] = plan(tmp_path, [EVER], {}, None, {"company": "Initech, Inc.", "workHistory": history})
    assert row["value"] == "No" and row["source"] == "details" and not row["need"]
    [row] = plan(tmp_path, [EVER], {}, None, {"company": "Initech, Inc.", "workHistory": [*history, {"company": "Initech", "title": "SRE"}]})
    assert row["value"] == "" and row["need"] and "yours to answer" in row["left"]
    # a relative's employment, another company's name, or no company known: never answered
    relative = {**EVER, "question": "Does a relative work for or was employed by Initech?"}
    other = {**EVER, "question": "Have you ever been employed by Hooli?"}
    rows = plan(tmp_path, [relative, other], {}, None, {"company": "Initech", "workHistory": history})
    assert [r["value"] for r in rows] == ["", ""]
    assert plan(tmp_path, [EVER], {}, None, {"workHistory": history})[0]["value"] == ""
