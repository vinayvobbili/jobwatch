"""`jobwatch legal-answers`: work authorization and sponsorship answers on sent applications, checked against the
applicant settings, read the extension's way (logic.js readLegal), and nothing else shown."""

import json

import pytest

from jobwatch import legalanswers
from jobwatch.cli import main
from jobwatch.config import Applicant
from jobwatch.package import Package
from jobwatch.store import Store

from .test_extension_legal import WORDINGS
from .test_extension_logic import needs_node, run_js

# wordings beyond the extension's table, so a change to either reading shows up as a disagreement
MORE = [
    "Visa sponsorship", "Sponsorship needed now or in the future", "Do you need a visa to work for Hooli?",
    "Are you eligible to work in Freedonia?", "Work authorization", "Do you have work eligibility in Ruritania?",
    "Will you need us to sponsor your visa?", "Are you authorized to work for any employer, or will you need a visa?",
    "Please state your immigration status", "Do you need help obtaining authorization to work?",
    "Does your right to work expire?", "Are you a citizen of Latveria?", "Notice period",
    "Years of experience with Visa",
]


def test_it_reads_a_question_as_the_extension_does():
    assert {q: legalanswers.read_legal(q) for q in WORDINGS} == WORDINGS


@needs_node
def test_python_and_the_extension_never_drift(tmp_path):
    questions = [*WORDINGS, *MORE]
    js = run_js(tmp_path, f"console.log(JSON.stringify({json.dumps(questions)}.map(JW.readLegal)));")
    assert [legalanswers.read_legal(q) for q in questions] == js


# (question, own country, the job's): every branch of which country's right to work the settings answer for
COUNTRY_CASES = [
    ("Are you authorized to work in Canada?", "United States", ""),
    ("Are you authorized to work in the U.S.?", "USA", "Canada"),
    ("Do you have the right to work in the UK or the EU?", "United Kingdom", ""),
    ("Will you require sponsorship to work in the country where this job is located?", "us", "Canada"),
    ("Will you require sponsorship to work in the country where this job is located?", "", "Canada"),
    ("Are you eligible to work in the United States of America?", "", "United States"),
    ("Are you eligible to work in New Mexico?", "", ""),
    ("Do you need us to sponsor your visa?", "Canada", "Canada"),
    # "the country you are applying": the job's, so unanswered for a job abroad or one whose country isn't known
    ("Are you eligible to work in the country you are applying?", "United States", "France"),
    ("Are you eligible to work in the country you are applying?", "United States", ""),
    ("Are you eligible to work in the country you are applying?", "United States", "United States"),
]


@needs_node
def test_which_country_is_read_as_the_extension_does(tmp_path):
    table, js = run_js(tmp_path, f"const cases = {json.dumps(COUNTRY_CASES)};"
                                 "console.log(JSON.stringify([JW.COUNTRIES, cases.map(([q, own, job]) => "
                                 "[JW.countriesIn(q), JW.legalElsewhere(q, own, job)])]));")
    assert table == legalanswers.COUNTRIES
    assert[[legalanswers.countries_in(q), legalanswers.elsewhere(q, own, job)] for q, own, job in COUNTRY_CASES] == js
    assert [names for names, _ in js] == [["canada"], ["united states"], ["united kingdom", "european union"], [], [],
                                          ["united states"], ["united states"], [], [], [], []]
    assert [bool(why) for _, why in js] == [True, False, True, True, False, False, True, False, True, True, False]


def test_an_answer_about_another_country_is_never_judged_right(tmp_path):
    """Settings for someone in the US say nothing of Canada: a Yes kept for Canada is flagged to check, not agreed."""
    us = Applicant(country="United States", work_authorized="Yes", needs_sponsorship="No")
    got = legalanswers.judge("Are you authorized to work in Canada?", "Yes", us)
    assert got["verdict"] == "unjudged" and "Canada" in got["why"]
    here = "Are you eligible to work in this country?"
    assert legalanswers.judge(here, "Yes", us, "canada")["verdict"] == "unjudged"
    assert legalanswers.judge(here, "Yes", us, "united states")["verdict"] == "agree"
    store = Store(tmp_path / "state.db")
    job = store.add("Initech", "Platform Engineer", url="https://jobs.example.com/initech/1", status="applied")
    for places, country in [(["Toronto, Canada"], "canada"), (["Boulder, CO", "Remote"], "united states"),
                            (["Boulder, CO", "Toronto, Canada"], ""), (["Remote - EMEA"], ""), (["HQ 42"], "")]:
        job.locations = places
        assert legalanswers.job_country(job) == country
    store.close()


SETTINGS = Applicant(country="United States", work_authorized="Yes", needs_sponsorship="No")
FAKE = "Plum-Teapot-0000"


@pytest.fixture
def sent(tmp_path):
    """Applications at Globex (a wrong answer), Initech (an inverted wording), Umbrella (agrees), Hooli (sent by the
    extension, no answers kept), Acme (only other answers), a queued one and one to skip."""
    store = Store(tmp_path / "state.db")
    statuses = [("Globex", "applied", None), ("Initech", "rejected", None), ("Umbrella", "interviewing", None),
                ("Hooli", "applied", f"{legalanswers.MARK}: 0 answers."), ("Acme", "applied", None),
                ("Vandelay", "queued", None), ("Soylent", "applied", None)]
    jobs = {name: store.add(name, "Platform Engineer", url=f"https://jobs.example.com/{name}/1", status=s, note=note)
            for name, s, note in statuses}
    answers = {
        "Globex": [("Will you require work authorization of any type?", "Yes"), ("Notice period", "Two weeks")],
        "Initech": [("Can you work without sponsorship?", "Yes")],
        "Umbrella": [("Are you legally authorized to work in the United States?", "Yes"),
                     ("Will you now or in the future require visa sponsorship?", "No, I will not")],
        "Acme": [("Notice period", "Two weeks")],
        "Vandelay": [("Will you require work authorization of any type?", "Yes")],
        "Soylent": [("Password", FAKE), ("Do you require sponsorship?", "Yes")],
    }
    for name, pairs in answers.items():
        Package(store.packages, jobs[name].key).write(answers=[{"question": q, "answer": a} for q, a in pairs])
    yield store, jobs
    store.close()


def test_wrong_answers_are_found_and_other_answers_left_out(sent, monkeypatch):
    store, jobs = sent
    opened = []
    data = Package.data
    monkeypatch.setattr(Package, "data", lambda self: opened.append(self.key) or data(self))
    found = legalanswers.audit(store, SETTINGS, skip=(jobs["Soylent"].key,))
    assert jobs["Soylent"].key not in opened  # a skipped application is never read
    verdicts = {a["company"]: [(j["question"], j["verdict"]) for j in a["answers"]] for a in found["apps"]}
    assert verdicts == {
        "Globex": [("Will you require work authorization of any type?", "wrong")],
        "Initech": [("Can you work without sponsorship?", "unjudged")],
        "Umbrella": [("Are you legally authorized to work in the United States?", "agree"),
                     ("Will you now or in the future require visa sponsorship?", "agree")]}
    assert [a["company"] for a in found["no_answers"]] == ["Hooli"] and found["no_answers"][0]["extension"]
    assert [a["company"] for a in found["none_legal"]] == ["Acme"]
    assert [a["company"] for a in found["skipped"]] == ["Soylent"] and found["checked"] == 5
    shown = legalanswers.text(found) + json.dumps(found)
    assert "needs sponsorship: no" in shown and "Two weeks" not in shown and "Vandelay" not in shown


def test_an_unset_setting_judges_nothing():
    got = legalanswers.judge("Do you require sponsorship?", "No", Applicant())
    assert got["verdict"] == "unjudged" and "setting" in got["why"]
    assert legalanswers.judge("Are you a citizen of Latveria?", "Yes", SETTINGS)["verdict"] == "unjudged"
    assert legalanswers.judge("Notice period", "Two weeks", SETTINGS) is None


@pytest.mark.smoke
def test_the_command_is_read_only(sent, tmp_path, capsys):
    store, jobs = sent
    watchlist = tmp_path / "watchlist.yaml"
    watchlist.write_text(f"state: {json.dumps(str(tmp_path / 'state.db'))}\ncompanies: []\n"
                         'applicant: {work_authorized: "Yes", needs_sponsorship: "No"}\n', encoding="utf-8")
    before = {p: p.read_bytes() for p in store.packages.rglob("*") if p.is_file()}
    main(["--config", str(watchlist), "legal-answers", "--skip", jobs["Soylent"].key, "--since", "2000-01-01"])
    out = capsys.readouterr().out
    assert "Wrong for your settings (1):" in out and "Globex" in out and FAKE not in out and "Two weeks" not in out
    assert "Applied on or after 2000-01-01 (2):" in out  # Hooli and Acme keep none
    assert {p: p.read_bytes() for p in store.packages.rglob("*") if p.is_file()} == before
