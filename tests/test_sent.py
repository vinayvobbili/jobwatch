"""What a submitted application keeps besides its answers (jobwatch/sent.py): the files on the form, a dated note,
and the day applied on the resume-kit version that built the resume."""

import base64
import sys
from datetime import date

import pytest
import yaml

from jobwatch import autofill, config
from jobwatch.store import PROD_STATE_ENV

from .test_autofill import FORM, _store, app  # noqa: F401  (the fixture)

KEY = "ashby:initech:c1"

# resume-kit as jobwatch uses it here: one version, whose build is jordan_initech.pdf; `applied` is written down.
KIT = """import json, sys
from pathlib import Path
said = Path(__file__).with_suffix(".log")
args = sys.argv[1:]
if args[:2] == ["list", "--json"]:
    print(json.dumps([{"name": "initech", "output": "jordan_initech", "applied": ""}]))
elif args[0] == "applied" and not Path(__file__).with_suffix(".old").exists():
    said.write_text(" ".join(args))
else:
    sys.exit("resume: error: argument command: invalid choice: 'applied'")
"""


def _file(kind, name, data=None):
    return {"kind": kind, "name": name, **({"b64": base64.b64encode(data).decode()} if data else {})}


def _on_the_job(app, work):  # noqa: F811
    store = _store(app)
    try:
        return work(store, store.package(KEY), store.find(KEY)[1])
    finally:
        store.close()


def _draft_kept(app, data=b"the draft"):  # noqa: F811
    _on_the_job(app, lambda s, pkg, r: pkg.attach("jordan_initech.pdf", data, "resume", auto_draft=True))


@pytest.fixture
def kit(app, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.delenv(PROD_STATE_ENV, raising=False)
    script = tmp_path / "kit.py"
    script.write_text(KIT)
    raw = yaml.safe_load(app.path.read_text())
    raw["resume_kit"] = f"{sys.executable} {script}"
    # `resume_kit` is a command whose first word must be found: the interpreter's path is
    app.path.write_text(yaml.safe_dump(raw))
    return script


def _plans(app):  # noqa: F811
    return _on_the_job(app, lambda s, pkg, rec: (rec["next_step"] or "", rec["follow_up"] or ""))


def test_a_cold_application_is_noted_once_and_given_no_follow_up(app):  # noqa: F811
    got = app.ext_submitted({"url": FORM, "files": [], "answers": [{"question": "Pay expected", "answer": "196000"}]})
    assert (got["status"], got["answers"]) == ("applied", 1)
    assert got["resume"] == {"name": "", "how": "none"}
    app.ext_submitted({"url": FORM, "files": []})
    assert _plans(app) == ("", "")  # nobody has answered: no date that could become a reminder
    note, answers = _on_the_job(app, lambda s, pkg, rec: (rec["note"], pkg.data()["answers"]))
    assert note.count("Recorded by the browser extension") == 1
    assert answers == [{"question": "Pay expected", "answer": "196000"}]  # the pay figure stays with them


def test_nothing_of_yours_is_replaced(app):  # noqa: F811
    app.post_track({"key": "c1", "note": "Dana referred me.", "next_step": "Send the portfolio",
                    "follow_up": "2099-03-09"})
    app.ext_submitted({"url": FORM, "files": []})
    assert _plans(app) == ("Send the portfolio", "2099-03-09")
    assert _on_the_job(app, lambda s, pkg, rec: rec["note"]).startswith("Dana referred me. ")
    app.post_track({"key": "c1", "status": "interviewing"})
    before = _on_the_job(app, lambda s, pkg, rec: rec["note"])
    got = app.ext_submitted({"url": FORM, "files": []})
    assert got["status"] == "interviewing" and _plans(app) == ("Send the portfolio", "2099-03-09")
    assert _on_the_job(app, lambda s, pkg, rec: rec["note"]) == before


def test_the_resume_on_the_form_is_the_one_kept(app):  # noqa: F811
    _draft_kept(app)
    got = app.ext_submitted({"url": FORM, "files": [_file("resume", "jordan_by_hand.pdf", b"another resume")]})
    assert got["resume"] == {"name": "jordan_by_hand.pdf", "how": "different"}
    assert _on_the_job(app, lambda s, pkg, rec: pkg.resume().name) == "jordan_by_hand.pdf"


def test_a_sent_auto_draft_is_no_longer_waiting_to_be_read(app):  # noqa: F811
    _draft_kept(app)
    got = app.ext_submitted({"url": FORM, "files": [_file("resume", "jordan_initech.pdf", b"the draft")]})
    assert got["resume"] == {"name": "jordan_initech.pdf", "how": "sent"}
    context = _on_the_job(app, lambda s, pkg, rec: autofill.context(config.load(app.path), s, FORM))
    assert context["resume"]["auto_draft"] is False


def test_a_certificate_beside_the_resume_is_never_the_resume(app):  # noqa: F811
    profile = app.path.parent / "profile.yaml"
    profile.write_text("certs:\n  initech-analyst: Initech Certified Analyst\n", encoding="utf-8")
    (app.path.parent / "certs").mkdir()
    (app.path.parent / "certs" / "initech-analyst.pdf").write_bytes(b"a certificate")
    profile.write_text(profile.read_text(encoding="utf-8") + "cert_files: certs\n", encoding="utf-8")
    _draft_kept(app)
    # filed as the resume by mistake before: said again as 'other', it is that
    _on_the_job(app, lambda s, pkg, rec: pkg.attach("initech-analyst.pdf", b"a certificate", "resume"))
    _on_the_job(app, lambda s, pkg, rec: pkg.attach("initech-analyst.pdf", b"a certificate", "other"))
    kept = _on_the_job(app, lambda s, pkg, rec: (pkg.resume().name, pkg.file("initech-analyst.pdf")["kind"]))
    assert kept == ("jordan_initech.pdf", "other")
    # an older extension sends whichever file was last as the resume; this one says 'other' and sends only its name
    for files in ([_file("resume", "initech-analyst.pdf", b"a certificate")],
                  [_file("resume", "jordan_initech.pdf", b"the draft"), _file("other", "initech-analyst.pdf")]):
        got = app.ext_submitted({"url": FORM, "resume": "initech-analyst.pdf", "files": files})
        assert got["other"] == ["initech-analyst.pdf"]
        assert not got["resume"] or got["resume"]["name"] in ("", "jordan_initech.pdf")
    assert _on_the_job(app, lambda s, pkg, rec: pkg.resume().name) == "jordan_initech.pdf"


def test_a_resume_jobwatch_has_no_copy_of_is_named_not_swapped_for_another(app):  # noqa: F811
    _draft_kept(app)
    got = app.ext_submitted({"url": FORM, "files": [_file("resume", "from_my_desktop.pdf")]})
    assert got["resume"] == {"name": "from_my_desktop.pdf", "how": "unknown"}
    resume, note = _on_the_job(app, lambda s, pkg, rec: (pkg.resume(), rec["note"]))
    assert resume is None and "from_my_desktop.pdf" in note


def test_a_cover_letter_attached_or_pasted_is_kept(app):  # noqa: F811
    got = app.ext_submitted({"url": FORM, "files": [_file("letter", "jordan_cover.pdf", b"dear team")]})
    assert got["letter"] == "jordan_cover.pdf"
    got = app.ext_submitted({"url": FORM, "files": [], "cover_text": "Dear Initech team, hello."})
    assert got["letter"] == "cover-letter-sent.txt"
    text = _on_the_job(app, lambda s, pkg, rec: pkg.path(got["letter"]).read_text())
    assert text == "Dear Initech team, hello."


def test_the_version_that_built_the_resume_is_marked_applied(app, kit):  # noqa: F811
    _draft_kept(app)
    got = app.ext_submitted({"url": FORM, "files": [_file("resume", "jordan_initech.pdf", b"the draft")]})
    assert got["version"] == "initech" and got["warnings"] == []
    assert kit.with_suffix(".log").read_text() == f"applied initech --on {date.today().isoformat()}"


def test_your_general_resume_marks_no_version_and_an_old_resume_kit_is_said(app, kit):  # noqa: F811
    general = (app.path.parent / "resume.txt").read_bytes()
    got = app.ext_submitted({"url": FORM, "files": [_file("resume", "resume.txt", general)]})
    assert got["version"] == "" and not kit.with_suffix(".log").exists()
    kit.with_suffix(".old").write_text("")
    _draft_kept(app)
    got = app.ext_submitted({"url": FORM, "files": [_file("resume", "jordan_initech.pdf", b"the draft")]})
    assert got["version"] == "" and "update it" in got["warnings"][0]
