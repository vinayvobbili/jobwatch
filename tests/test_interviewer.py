"""Who's interviewing you (interviewer.py): what each person on a round does, read from the invite text (a model,
cached by the text; job words until then), from their LinkedIn profile read in the person's browser, or (opt-in) a
web search; and the round change it suggests, never made unasked. The model's output is faked: no model is called."""

import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from jobwatch import config, interviewer, interviewersearch, timeline
from jobwatch.models import Job
from jobwatch.store import Store

from .conftest import TOKEN, request

KEY = "lever:globex:plat"
DAY = (date.today() + timedelta(days=5)).isoformat()
INVITE = ("Hi, your hiring manager interview is booked for next Tuesday.\n\nThanks,\nMorgan Hale\n"
          "Talent Acquisition Advisor\nGlobex")


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    s.sync("lever", "globex", [Job(source="lever", company="globex", id="plat", title="Platform Engineer", url="")])
    s.set_status([KEY], "interviewing")
    return s


def add_round(store, kind="hiring_manager", who="Morgan Hale", note=""):
    return timeline.change(store, KEY, "add", kind=kind, day=DAY, who=who, note=note)["id"]


def view(store, ask_model=False, cfg=None):
    job, rec = store.find(KEY)
    return interviewer.view(cfg, store, job, rec, timeline.payload(store, job, rec)["items"], ask_model)


def settings(search=False):
    """The settings these reads look at (the model itself is faked): prep.interviewer_search."""
    return SimpleNamespace(prep=config.Prep(interviewer_search=search), chat=SimpleNamespace(claude_model="fake"))


def fake_model(monkeypatch, people):
    calls = []

    def ask(cfg, names, text):
        calls.append(text)
        return json.dumps({"people": people}), "Fake model"
    monkeypatch.setattr(interviewer, "ask", ask)
    return calls


def test_job_words_read_a_signature_but_never_the_rounds_own_name():
    """The mistake this is for: an invite titled "hiring manager interview" sent by someone in Talent Acquisition."""
    assert interviewer.by_words(INVITE, "Morgan Hale") == {"title": "Talent Acquisition Advisor", "kind": "recruiter"}
    assert interviewer.by_words("Hiring manager interview with Morgan Hale on Tuesday", "Morgan Hale") is None
    assert interviewer.by_words("Call with Dana Lee (VP Engineering)", "Dana Lee")["kind"] == "executive"
    assert interviewer.by_words("Coffee with our recruiter Dana Lee", "Dana Lee")["kind"] == "recruiter"
    assert interviewer.kind_from_title("Senior Engineering Manager") == "hiring_manager"
    assert interviewer.kind_from_title("Staff Software Engineer") == "peer"


def test_a_recruiter_on_a_hiring_manager_round_is_suggested_and_kept_as_is_when_asked(store):
    rid = add_round(store, note=INVITE)
    got = view(store)
    [p] = got["people"]
    assert (p["kind"], p["source"], p["guessed"]) == ("recruiter", "invite", True)
    [s] = got["suggestions"]
    assert (s["round_id"], s["kind"], s["to"]) == (rid, "hiring_manager", "recruiter_screen")
    assert store.get_round(KEY, rid)["kind"] == "hiring_manager"  # suggested, never changed
    from jobwatch import interviewerdb
    interviewerdb.keep(store, rid, "recruiter_screen")
    assert view(store)["suggestions"] == []


def test_a_round_about_what_happens_is_never_offered_a_change(store):
    add_round(store, kind="system_design", note=INVITE)
    assert view(store)["suggestions"] == []


def test_the_model_must_quote_the_text_and_is_asked_once_per_text(store, monkeypatch):
    add_round(store, note=INVITE)
    calls = fake_model(monkeypatch, [{"name": "Morgan Hale", "title": "Talent Acquisition Advisor",
                                      "team": "Recruiting", "kind": "recruiter",
                                      "quote": "Morgan Hale\nTalent Acquisition Advisor"}])
    cfg = settings()
    [p] = view(store, True, cfg)["people"]
    assert (p["kind"], p["title"], p["team"], p["guessed"], p["by"]) == (
        "recruiter", "Talent Acquisition Advisor", "", False, "Fake model")  # a team the text doesn't hold is dropped
    view(store, True, cfg)
    assert len(calls) == 1  # cached by the text's hash
    fake_model(monkeypatch, [{"name": "Morgan Hale", "kind": "executive", "quote": "Chief Executive Officer"}])
    assert interviewer.parse(json.dumps({"people": [{"name": "Morgan Hale", "kind": "executive",
                                                     "quote": "Chief Executive Officer"}]}),
                             ["Morgan Hale"], INVITE) == []  # a quote not in the text: not kept


def test_a_profile_read_on_purpose_outranks_the_invite_and_search_is_off_by_default(store, monkeypatch):
    add_round(store, note=INVITE)
    searched = []
    monkeypatch.setattr(interviewersearch, "ask", lambda *a: searched.append(a) or "{}")
    from jobwatch import interviewerdb
    interviewerdb.set_role(store, "Morgan Hale", "Globex", "Director of Platform", "", "hiring_manager", "profile",
                           "words")
    [p] = view(store, True, settings())["people"]
    assert (p["kind"], p["source"]) == ("hiring_manager", "profile")
    add_round(store, who="Sam Ortiz")  # nothing says what Sam does
    sam = next(p for p in view(store, True, settings())["people"] if p["name"] == "Sam Ortiz")
    assert sam["kind"] == "unknown" and searched == []


def test_the_web_search_runs_once_a_person_when_turned_on(store, monkeypatch):
    add_round(store, who="Sam Ortiz")
    searched = []
    monkeypatch.setattr(interviewersearch, "ask", lambda cfg, st, name, company: searched.append(name) or json.dumps(
        {"title": "Engineering Manager", "team": "Platform", "kind": "hiring_manager"}))
    cfg = settings(search=True)
    [p] = view(store, True, cfg)["people"]
    assert (p["kind"], p["source"], p["team"]) == ("hiring_manager", "search", "Platform")
    view(store, True, cfg)
    assert searched == ["Sam Ortiz"]


def test_the_extension_reads_a_profile_into_the_rounds_that_name_them(server, watchlist):
    store = Store(config.load(watchlist).state)
    key = store.add("Globex", "Platform Engineer", url="https://jobs.example.com/globex/1", status="interviewing").key
    rid = timeline.change(store, key, "add", kind="hiring_manager", day=DAY, who="Morgan Hale")["id"]
    store.close()
    page = {"X-Jobwatch-Token": TOKEN}
    ok = {"X-Jobwatch-Extension": json.loads(request(server, "GET", "/api/extension", headers=page)[1])["token"]}
    assert "profile-read" in json.loads(request(server, "GET", "/ext/ping", headers=ok)[1])["features"]
    body = {"name": "Morgan Hale", "headline": "Talent Acquisition Advisor at Globex", "text": "",
            "url": "https://www.linkedin.com/in/morgan-hale-0000"}
    assert request(server, "POST", "/ext/interviewer-profile", body)[0] == 403
    status, data = request(server, "POST", "/ext/interviewer-profile", body, headers=ok)
    got = json.loads(data)
    assert status == 200, got
    assert (got["title"], got["kind"], [m["key"] for m in got["matched"]]) == (
        "Talent Acquisition Advisor", "recruiter", [key])
    status, data = request(server, "GET", f"/api/interviewers?key={key}", headers=page)
    got = json.loads(data)
    assert [(p["source"], p["kind"]) for p in got["people"]] == [("profile", "recruiter")]
    assert [s["round_id"] for s in got["suggestions"]] == [rid]
    assert request(server, "POST", "/ext/interviewer-profile", {**body, "name": ""}, headers=ok)[0] == 400
