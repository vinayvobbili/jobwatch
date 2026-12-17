"""Certifications as a form asks for them (jobwatch/certs.py): resume-kit's one-line `certs:` kept as it is, the
details beside it, the status worked out from the expiry, and the certificate file served by id only. Made-up data."""

import json
from datetime import date

import pytest
import yaml

from jobwatch import certs, cli

from .conftest import TOKEN, request

TODAY = date(2026, 6, 15)
PROFILE = {
    "certs": {"ica": "Initech Certified Analyst (ICA)", "gpc": "Globex Python Coder", "uda": "Umbrella Data Architect"},
    "cert_details": {
        "ica": {"issuer": "Initech Institute", "issued": "2021-04", "expires": "2024-04", "status": "active",
                "credential_id": "ICA-1001", "url": "https://verify.example.com/ica-1001"},
        "gpc": {"issuer": "Globex", "issued": "Mar 2022", "expires": "2027-03", "file": "python-coder.png"},
    },
    "cert_files": "certificates",
}


@pytest.fixture
def profile(tmp_path):
    (tmp_path / "certificates").mkdir()
    (tmp_path / "certificates" / "python-coder.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "certificates" / "uda.pdf").write_bytes(b"%PDF-1.4 fake")
    p = tmp_path / "profile.yaml"
    p.write_text(yaml.safe_dump(PROFILE), encoding="utf-8")
    return p


def test_each_certification_with_its_details_status_and_file(profile):
    got = {c["id"]: c for c in certs.load(profile, TODAY)}
    ica, gpc, uda = got["ica"], got["gpc"], got["uda"]
    # the expiry decides the status, whatever the profile says: an expired one is never presented as active
    assert (ica["name"], ica["issuer"]) == ("Initech Certified Analyst (ICA)", "Initech Institute")
    assert ica["status"] == "expired"
    assert ica["issued"] == {"month": "04", "year": "2021"} and ica["expires"] == {"month": "04", "year": "2024"}
    assert (ica["credential_id"], ica["file"]) == ("ICA-1001", None)
    assert gpc["status"] == "active" and gpc["file"].name == "python-coder.png"
    # no details: the name alone, no status made up, and <id>.pdf in the folder registers its file
    assert (uda["issuer"], uda["issued"], uda["status"], uda["file"].name) == ("", None, "", "uda.pdf")


def test_the_plain_resume_kit_form_and_fields_kept_in_certs_itself(tmp_path):
    raw = {"certs": {"a": "Hooli Cloud Associate",
                     "b": {"name": "Vandelay Safety Lead", "expires": "none", "status": "active"}}}
    got = certs.from_profile(raw, tmp_path / "profile.yaml", TODAY)
    assert [(c["name"], c["status"], c["expires"]) for c in got] == [
        ("Hooli Cloud Associate", "", None), ("Vandelay Safety Lead", "active", None)]


def test_what_does_not_read_is_named(profile):
    raw = {**PROFILE, "cert_details": {**PROFILE["cert_details"], "zzz": {"issuer": "x"},
                                       "uda": {"issued": "someday", "status": "lapsed", "file": "gone.pdf"}}}
    said = certs.problems(raw, profile)
    assert any(s.startswith("cert_details.zzz") for s in said) and any(s.startswith("uda.issued") for s in said)
    assert any(s.startswith("uda.status") for s in said) and any(s.startswith("uda.file") for s in said)
    assert certs.problems(PROFILE, profile) == []


def test_the_form_gets_no_file_place_and_a_file_is_served_by_id_only(profile):
    form = {c["id"]: c for c in certs.for_form(profile, TODAY)}
    assert form["gpc"]["file"] is True and form["gpc"]["file_name"] == "python-coder.png"
    assert form["ica"]["file"] is False
    assert str(profile.parent) not in json.dumps(form)
    assert certs.cert_file(profile, "gpc") == (b"\x89PNG fake", "image/png", "python-coder.png")
    for cid, said in (("ica", "no certificate file"), ("../profile", "no certification")):
        with pytest.raises(KeyError, match=said):
            certs.cert_file(profile, cid)


def test_a_file_that_is_not_a_certificate_type_is_never_registered(tmp_path):
    (tmp_path / "notes.txt").write_text("secret")
    raw = {"certs": {"a": "Hooli Cloud Associate"}, "cert_details": {"a": {"file": "notes.txt"}}, "cert_files": "."}
    assert certs.from_profile(raw, tmp_path / "profile.yaml", TODAY)[0]["file"] is None


def test_the_certs_command_lists_them_and_fails_on_a_problem(profile, capsys):
    cli.main(["certs", "--profile", str(profile)])
    out = capsys.readouterr().out
    assert "Globex Python Coder (Globex, issued 03/2022, expires 03/2027, active): file python-coder.png" in out
    assert "Initech Certified Analyst (ICA) (Initech Institute, issued 04/2021, expires 04/2024, expired): no file" \
        in out
    profile.write_text(yaml.safe_dump({**PROFILE, "cert_details": {"ica": {"status": "lapsed"}}}), encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(["certs", "--profile", str(profile)])
    assert "problem: ica.status" in capsys.readouterr().out


def test_the_extension_gets_a_certificate_file_by_id(server, watchlist, profile):
    watchlist.parent.joinpath("profile.yaml").write_text(profile.read_text(), encoding="utf-8")
    (watchlist.parent / "certificates").mkdir(exist_ok=True)
    (watchlist.parent / "certificates" / "python-coder.png").write_bytes(b"\x89PNG fake")
    token = json.loads(request(server, "GET", "/api/extension", headers={"X-Jobwatch-Token": TOKEN})[1])["token"]
    ok = {"X-Jobwatch-Extension": token}
    status, body, headers = request(server, "GET", "/ext/cert?id=gpc", headers=ok, with_headers=True)
    assert status == 200 and body == b"\x89PNG fake" and headers["Content-Type"] == "image/png"
    assert request(server, "GET", "/ext/cert?id=ica", headers=ok)[0] == 404
    assert request(server, "GET", "/ext/cert?id=gpc")[0] == 403  # the extension's token, as for every /ext/ call
