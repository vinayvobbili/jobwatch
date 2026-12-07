"""chrome-extension/tools/form_audit.py: questions on a form vs the rows the extension reads vs what Fill lands."""

from __future__ import annotations

import contextlib
import functools
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "chrome-extension" / "tools"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "form_audit"
sys.path.insert(0, str(TOOLS))
import form_audit  # noqa: E402


def q(question, kind="text", required=False, options=(), value=""):
    return {"question": question, "kind": kind, "required": required, "options": list(options), "value": value}


def test_options_read_as_questions_of_their_own_are_counted_as_a_split_group():
    census = [q("Which teams interest you?", "checkboxes", True, ["Infrastructure", "Security"]),
              q("Email", required=True)]
    items = [{"question": "Infrastructure", "kind": "checkbox"}, {"question": "Security", "kind": "checkbox"},
             {"question": "Email address", "kind": "text", "required": False}]
    cmp = form_audit.compare(census, items)
    assert [m[0]["question"] for m in cmp["matched"]] == ["Email"]
    assert [x["question"] for x in cmp["missed"]] == ["Which teams interest you?"]
    assert [x["question"] for x in cmp["split"]] == ["Infrastructure", "Security"]
    assert [x[0]["question"] for x in cmp["lost_required"]] == ["Email"]


def test_the_fill_never_sends_a_file_a_resume_a_consent_box_or_an_empty_row():
    items = [{"id": "0:f1", "kind": "text", "value": "Jordan", "checked": True, "question": "First name"},
             {"id": "0:f2", "kind": "file", "value": "r.pdf", "checked": True, "question": "Resume",
              "source": "resume"},
             {"id": "0:f3", "kind": "checkbox", "value": "Yes", "checked": True, "question": "I agree to the terms"},
             {"id": "0:f4", "kind": "textarea", "value": "", "question": "Why us?"},
             {"id": "0:f5", "kind": "text", "value": "Boulder", "question": "City"},
             {"id": "0:f6", "kind": "text", "value": "x", "filled": True, "question": "Already there"}]
    assert [it["id"] for it in form_audit.to_fill(items)] == ["0:f1", "0:f5"]


def test_the_report_leads_with_the_counts():
    result = {"url": "https://jobs.example.com/apply", "info": {"system": "other", "title": "SRE", "company": "Globex"},
              "census": [q("Email", required=True)],
              "items": [{"question": "Email", "kind": "text", "checked": True, "required": True}],
              "filled": [{"ok": True}], "landed": [q("Email", value="jordan@example.com")]}
    result["compare"] = form_audit.compare(result["census"], result["items"])
    lines = form_audit.report(result).splitlines()
    assert lines[2].startswith("  page asks 1 (1 required); panel shows 1 rows (1 ready); 1 matched, 0 missed")
    assert lines[3] == "  filled 1 of 1 rows; 1 questions on the page now hold a value"


def test_a_row_fill_called_done_whose_question_is_still_empty_is_reported():
    census = [q("Country", "combobox"), q("Email")]
    items = [{"id": "0:f1", "question": "Country"}, {"id": "0:f2", "question": "Email"}]
    matched = form_audit.compare(census, items)["matched"]
    after = [q("Country", "combobox"), q("Email", value="jordan@example.com")]
    stuck = form_audit.did_not_stick(matched, [{"id": "0:f1", "ok": True}, {"id": "0:f2", "ok": True}], after)
    assert [x["question"] for x in stuck] == ["Country"]


def test_a_saved_pages_file_is_named_by_its_host_and_path():
    got = form_audit.html_name("https://jobs.example.com/globex/123/apply?x=1")
    assert got == "jobs.example.com_globex_123_apply_x_1.html"


@contextlib.contextmanager
def fixture_site():
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(FIXTURE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()


def test_a_made_up_form_is_counted_scanned_and_filled_without_a_file_or_consent():
    sync_api = pytest.importorskip("playwright.sync_api")
    import harness
    from fake_server import TOKEN, fake_jobwatch

    with sync_api.sync_playwright() as pw, fake_jobwatch() as (api_url, server), fixture_site() as site, \
            contextlib.ExitStack() as scope:
        try:
            context, ext_id = scope.enter_context(harness.browser_with_extension(pw, map_hosts=False))
        except harness.BrowserUnavailable as exc:
            pytest.skip(str(exc))
        stack = harness.Stack(api_url=api_url, site_port=0, tls_port=0, server=server, context=context,
                              extension_id=ext_id)
        server.know_every_page = True
        harness.pair(stack, api_url, TOKEN)
        result = form_audit.audit(stack, f"{site}/umbrella-apply.html", settle_ms=0)

    census = {c["question"]: c for c in result["census"]}
    assert census["Which teams interest you?"]["kind"] == "checkboxes"  # three boxes, one question
    assert census["Do you need visa sponsorship?"]["required"]
    assert len(result["census"]) == 7
    landed = {c["question"]: c["value"] for c in result["landed"]}
    assert landed["First name"] == "Jordan" and landed["Email"] == "jordan@example.com"
    assert not any(c["kind"] == "file" or "privacy" in c["question"] for c in result["landed"])
    assert not server.submitted
