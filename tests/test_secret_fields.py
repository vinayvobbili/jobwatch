"""Passwords, passcodes, social security and card numbers: never read from a form, kept, offered back or printed.
Every value here is made up."""

# ruff: noqa: E501  (tables of form text)

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobwatch import answers, autofill, secretanswers, secretfields
from jobwatch.cli import main
from jobwatch.config import Config
from jobwatch.package import MANIFEST
from jobwatch.store import Store
from tests.ext_files import scripts

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
FAKE = "Plum-Teapot-0000"  # stands for the value that must show nowhere

# (field, whether it is never read)
CASES = [
    *[({"question": q}, True) for q in (
        "Password", "Password*", "Verify New Password", "Create a password", "Current passcode", "Pwd",
        "Enter the one-time passcode", "OTP", "Verification code", "Enter the 6-digit code", "Security Code",
        "Security question", "Secret answer", "PIN", "Social Security Number", "Last 4 digits of your SSN",
        "What is your social security number?", "National Insurance number", "Social Insurance Number",
        "Tax ID number", "Credit card number", "Card number", "CVV", "Card expiry",
        "Date of birth", "Date of Birth (MM/DD/YYYY)", "Birthdate", "Birthday", "DOB", "Year of birth",
        # national ID and bank numbers too: read, kept and offered back to the next form before
        "Passport number", "Driver's License Number", "Bank account number", "Routing number", "IBAN",
        "Password: at least eight characters with one capital letter, one number and one symbol, and none of your last five passwords",
    )],
    *[({"question": q}, False) for q in (
        "Describe your experience with password managers", "Years of experience with passwordless sign-in",
        "How would you design a one-time password service?", "Passwordless authentication tools used",
        "Do you hold a security clearance?", "Pin code", "Notice period", "Postal code", "Zip code", "Email",
        "Why do you want to work here?", "Employee referral code", "Credit hours completed",
        "Do you have a valid driver's license?", "Do you hold a valid passport?", "Country of birth",
        "Are you over 18 years of age?",
        "Tell us about a time you found a leaked password in a repository and what you did next for the team that owned it",
    )],
    ({"question": "Anything", "type": "password"}, True),
    ({"question": "", "autocomplete": "new-password"}, True),
    ({"question": "Code", "autocomplete": "one-time-code"}, True),
    ({"question": "Number", "autocomplete": "section-pay cc-number"}, True),
    ({"question": "Name", "autocomplete": "name"}, False),
    ({"question": "When", "autocomplete": "bday-month"}, True),
    ({"question": "Field", "hint": "applicant dateOfBirth"}, True),
    ({"question": "", "hint": "input verifyPassword"}, True),
    ({"question": "Field", "hint": "applicant ssn"}, True),
    ({"question": "Field", "hint": "classname lesson"}, False),
]


@pytest.mark.parametrize("field,secret", CASES, ids=lambda c: str(c))
def test_which_fields_are_never_read(field, secret):
    assert secretfields.is_secret(field["question"], field.get("type", ""), field.get("autocomplete", ""), field.get("hint", "")) is secret


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_extension_and_jobwatch_agree(tmp_path):
    js = tmp_path / "case.js"
    js.write_text(f"const JW = require({json.dumps(str(EXT / 'logic.js'))});\n"
                  f"console.log(JSON.stringify({json.dumps([f for f, _ in CASES])}.map(JW.isSecretField)));", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [s for _, s in CASES]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_saved_secret_is_never_offered_by_the_extension(tmp_path):
    js = tmp_path / "case.js"
    js.write_text(f"const JW = require({json.dumps(str(EXT / 'logic.js'))});\n"
                  "const past = [{question: 'Password', answer: 'Plum-Teapot-0000'}, {question: 'Notice period', answer: 'Two weeks'}];\n"
                  "const f = (id, question) => ({id, kind: 'text', type: 'text', question});\n"
                  "console.log(JSON.stringify(JW.buildPlan([f('a', 'Password'), f('b', 'Notice period')], {}, past, {}).map((i) => i.value)));",
                  encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["", "Two weeks"]


@pytest.fixture
def tracked(tmp_path):
    store = Store(tmp_path / "state.db")
    job = store.add("Initech", "Platform Engineer", url="https://jobs.example.com/initech/1", status="queued")
    yield store, job
    store.close()


def old_package(store, job):
    """A package as an earlier version saved it, the password and all."""
    folder = store.package(job.key).dir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / MANIFEST).write_text(json.dumps({"answers": [
        {"question": "Password", "answer": FAKE}, {"question": "Verify New Password", "answer": FAKE},
        {"question": "Notice period", "answer": "Two weeks"}], "note": "Hello", "files": {}}), encoding="utf-8")
    return folder / MANIFEST


def test_writing_a_package_leaves_secrets_out(tracked):
    store, job = tracked
    pkg = store.package(job.key)
    dropped = pkg.write(answers=[{"question": "Password", "answer": FAKE}, {"question": "Notice period", "answer": "Two weeks"},
                                 {"question": "Access", "answer": FAKE, "type": "password"}])
    assert dropped == ["Password", "Access"]
    assert FAKE not in (pkg.dir / MANIFEST).read_text(encoding="utf-8")
    assert [a["question"] for a in pkg.data()["answers"]] == ["Notice period"]


def test_a_secret_saved_before_is_masked_wherever_it_is_read(tracked):
    store, job = tracked
    manifest = old_package(store, job)
    pkg = store.package(job.key)
    found = answers.find(store, "password")
    for shown in (json.dumps(pkg.data()), pkg.context(), json.dumps(found), answers.text(found, "password"),
                  json.dumps(answers.find(store)), json.dumps(answers.find(store, full=True))):
        assert FAKE not in shown
    assert found[0]["answer"] == secretfields.MASK
    context = autofill.context(Config(path=manifest.parent / "watchlist.yaml", boards=[]), store, job.url)
    assert [a["question"] for a in context["answers"]] == ["Notice period"]
    # showing or adding to a package doesn't quietly delete what is in it: that is secret-answers --remove
    pkg.write(note="Hi again")
    assert FAKE in manifest.read_text(encoding="utf-8")


def test_the_extension_calls_keep_no_secret(tracked):
    store, job = tracked
    pkg = store.package(job.key)
    pkg.write(answers=[{"question": "Notice period", "answer": "Two weeks"}])
    got = autofill.keep_answers(store, {"url": job.url, "answers": [{"question": "Password", "answer": FAKE}]})
    assert got["saved"] is False and pkg.data()["answers"][0]["question"] == "Notice period"
    got = autofill.keep_answers(store, {"url": job.url, "answers": [
        {"question": "Password", "answer": FAKE}, {"question": "Start date", "answer": "May"}]})
    assert got["count"] == 1 and FAKE not in (pkg.dir / MANIFEST).read_text(encoding="utf-8")
    assert autofill._others([{"question": "Password", "answer": FAKE}]) == []
    with pytest.raises(ValueError, match="never drafts"):
        autofill.draft(Config(path=pkg.dir / "watchlist.yaml", boards=[]), store, job.url, "Password")


def test_listing_names_jobs_and_labels_and_removing_deletes_only_those(tracked):
    store, job = tracked
    manifest = old_package(store, job)
    found = secretanswers.stored(store)
    assert found[0]["key"] == job.key and found[0]["labels"] == ["Password", "Verify New Password"]
    for shown in (secretanswers.text(found), json.dumps(found)):
        assert "Initech" in shown and "Verify New Password" in shown and FAKE not in shown
    assert FAKE in manifest.read_text(encoding="utf-8")  # listing changes nothing
    every = secretanswers.labels(store, job.key)
    assert "Notice period" in every and "Password  (hidden)" in every and FAKE not in every and "Two weeks" not in every
    removed = secretanswers.remove(store, job.key)
    assert FAKE not in manifest.read_text(encoding="utf-8") and FAKE not in secretanswers.text(removed, removed=True)
    kept = store.package(job.key).data()
    assert [a["question"] for a in kept["answers"]] == ["Notice period"] and kept["note"] == "Hello"
    assert secretanswers.stored(store) == []


def test_the_commands_print_no_value(tracked, tmp_path, capsys):
    store, job = tracked
    manifest = old_package(store, job)
    watchlist = tmp_path / "watchlist.yaml"
    watchlist.write_text(f"state: {json.dumps(str(tmp_path / 'state.db'))}\ncompanies: []\n", encoding="utf-8")
    run = lambda *a: main(["--config", str(watchlist), *a])  # noqa: E731
    for command in (["package", job.key], ["answers"], ["answers", "password", "--format", "json"], ["secret-answers"],
                    ["secret-answers", "--format", "json"]):
        run(*command)
        assert FAKE not in capsys.readouterr().out, command
    # attach and mark --attach, on a package that still holds one saved before, print none of it
    letter = tmp_path / "cover-letter.txt"
    letter.write_text("Hello", encoding="utf-8")
    for command in (["attach", job.key, str(letter)], ["mark", "applied", job.key, "--attach", str(letter)]):
        run(*command)
        out = capsys.readouterr().out
        assert "cover-letter.txt" in out and FAKE not in out, command
        assert command[0] != "attach" or secretfields.MASK in out
    assert FAKE in manifest.read_text(encoding="utf-8")
    sent = tmp_path / "answers.yaml"
    sent.write_text(f"Password: {FAKE}\nNotice period: Two weeks\n", encoding="utf-8")
    run("attach", job.key, "--answers", str(sent))
    out = capsys.readouterr().out
    assert "Not kept" in out and FAKE not in out and FAKE not in manifest.read_text(encoding="utf-8")


def test_the_mcp_package_tools_return_no_value(tracked, tmp_path, monkeypatch):
    mcp_server = pytest.importorskip("jobwatch.mcp_server")
    store, job = tracked
    old_package(store, job)
    monkeypatch.setattr(mcp_server, "_open", lambda: (None, Store(tmp_path / "state.db")))
    assert FAKE not in json.dumps(mcp_server.get_application_package(job.key))
    assert FAKE not in json.dumps(mcp_server.save_application_package(job.key, note="Hi"))
    saved = mcp_server.save_application_package(job.key, answers=[
        {"question": "Password", "answer": FAKE}, {"question": "Notice period", "answer": "Two weeks"}])
    assert saved["not_kept"] == ["Password"] and FAKE not in json.dumps(saved)


FORM = """<form>
<label for=a>Notice period</label><input id=a value="Two weeks">
<label for=b>Password</label><input id=b type=password value="Plum-Teapot-0000">
<label for=c>Verify New Password</label><input id=c type=text value="Plum-Teapot-0000">
<label for=d>Enter it here</label><input id=d autocomplete=one-time-code value="Plum-Teapot-0000">
<label for=e>Number</label><input id=e autocomplete=cc-number value="Plum-Teapot-0000">
<fieldset><legend>Social Security Number</legend><input id=f value="Plum-Teapot-0000"><input id=g value="Plum-Teapot-0000"></fieldset>
<button type=submit>Submit</button></form>"""


def test_a_secret_field_is_not_read_from_the_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except sync_api.Error as e:
            pytest.skip(str(e))
        page = browser.new_page()
        page.set_content(FORM)
        for script in scripts("logic.js", "page.js"):
            page.add_script_tag(content=script)
        scanned = page.evaluate("() => JWPage.scan()")
        pairs = page.evaluate("() => JWPage.collect()")
        browser.close()
    assert [f["question"] for f in scanned["fields"]] == ["Notice period"]
    assert pairs == [{"question": "Notice period", "answer": "Two weeks"}]
    assert FAKE not in json.dumps([scanned, pairs])
