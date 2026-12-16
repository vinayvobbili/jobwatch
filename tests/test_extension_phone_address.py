"""A Workday-shaped My Information step: the phone beside the page's own country-code box, and the street address."""
import json
import tempfile
from pathlib import Path

from tests.test_extension_logic import needs_node, run_js

DETAILS = {"phone": "+1 (555) 010-0123", "address_line_1": "100 Main St", "address_line_2": "", "city": "Boulder"}
CODE = {"id": "code", "kind": "select", "question": "Country Phone Code", "required": True, "filled": True,
        "current": "United States of America (+1)",
        "options": ["Select One", "United States of America (+1)", "Canada (+1)"]}
PHONE = {"id": "phone", "kind": "text", "question": "Phone Number", "required": True}
LINE1 = {"id": "a1", "kind": "text", "question": "Address Line 1", "required": True}
LINE2 = {"id": "a2", "kind": "text", "question": "Address Line 2"}


def plan(fields, details):
    with tempfile.TemporaryDirectory() as d:
        return run_js(Path(d), f"""
const rows = JW.buildPlan({json.dumps(fields)}, {json.dumps(details)}, [], {{}});
console.log(JSON.stringify(rows.map(r => [r.question, r.value, r.tier])));""")


@needs_node
def test_a_phone_beside_a_country_code_box_gets_the_national_number_only():
    rows = {q: (v, t) for q, v, t in plan([CODE, PHONE], DETAILS)}
    assert rows["Phone Number"][0] == "5550100123"  # no +1, no punctuation: Workday said "enter a valid format"
    assert rows["Country Phone Code"] == ("", "left")  # the page's own choice stays; the number is not put into it
    assert plan([PHONE], DETAILS)[0][1] == "+1 (555) 010-0123"  # one phone box keeps the full international form


@needs_node
def test_a_street_address_fills_its_own_boxes_and_an_empty_one_waits_for_you():
    email = {"id": "e", "kind": "text", "question": "Email address"}
    ip = {"id": "ip", "kind": "text", "question": "IP address"}
    rows = {q: (v, t) for q, v, t in plan([LINE1, LINE2, email, ip], {**DETAILS, "email": "jo@example.com"})}
    assert rows["Address Line 1"][0] == "100 Main St"
    assert rows["Address Line 2"] == ("", "need")
    assert rows["Email address"][0] == "jo@example.com" and rows["IP address"][0] == ""
    assert plan([LINE1], {**DETAILS, "address_line_1": ""})[0][2] == "need"
