"""Every place that reads a model's JSON reply checks it with a pydantic model (jobwatch/modeljson.py): a valid reply
is read, one that is malformed or has a field of the wrong type is refused the way a failed call is. Model replies
here are made up."""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import pytest

from jobwatch import (
    agytext,
    atsai,
    atsjudge,
    autofill,
    boardmatch,
    claims,
    coaching,
    drafts,
    drillclub,
    essay,
    fitwording,
    gapjudge,
    modeljson,
    officeboards,
    officeverify,
    onboard,
    stillopen,
    storyfit,
    yearspick,
)
from jobwatch.stories import Story

FENCE = "Here you go:\n```json\n{}\n```"


def fenced(data) -> str:
    return FENCE.format(json.dumps(data))


def test_read_finds_the_object_in_prose_and_refuses_the_rest():
    class Shape(modeljson.BaseModel):
        n: int

    assert modeljson.read(fenced({"n": 3}), Shape).n == 3
    for bad in ("no json", "{broken", fenced([1]), fenced({"n": "x"}), fenced({}), ""):
        assert modeljson.read(bad, Shape) is None


def test_atsai_terms():
    posting = "We use Python and Kafka daily."
    ok = fenced({"must": ["Python"], "nice": ["Kafka"]})
    assert [(t["term"], t["kind"]) for t in atsai.parse(ok, posting)] == [("Python", "must"), ("Kafka", "nice")]
    for bad in ("{oops", fenced(["Python"]), fenced({"must": "Python"}), fenced({"must": {"a": 1}})):
        assert atsai.parse(bad, posting) == []


def test_atsjudge_shown_facts():
    facts = [{"id": "f1", "text": "Built a queue on Kafka for the billing team"}]
    ok = fenced({"keywords": [{"keyword": "Kafka", "verdict": "shown", "fact": "f1", "quote": "queue on Kafka"}]})
    shown = {"Kafka": {"verdict": "shown", "id": "f1", "quote": "queue on Kafka", "wording": ""}}
    assert atsjudge.parse(ok, ["Kafka"], facts) == shown
    older = fenced({"shown": [{"keyword": "Kafka", "fact": "f1", "quote": "queue on Kafka"}]})  # before verdicts
    assert atsjudge.parse(older, ["Kafka"], facts) == shown
    for bad in ("{oops", fenced({"keywords": "Kafka"}), fenced({"shown": {"keyword": "Kafka"}}), fenced([])):
        assert atsjudge.parse(bad, ["Kafka"], facts) is None


def test_gapjudge_verdicts():
    items = [("k1", "Needs Kettle Cloud", []), ("k2", "Any hosted API", [])]
    ok = fenced({"verdicts": [{"item": 1, "needs": True}, {"item": 2, "needs": False}, {"item": "3", "needs": True}]})
    assert gapjudge.parse(ok, items) == {"k1": True, "k2": False}  # the item that doesn't fit is left out
    for bad in ("{oops", fenced({"verdicts": "yes"}), fenced({"verdicts": {"item": 1, "needs": True}})):
        assert gapjudge.parse(bad, items) == {}
    assert gapjudge.parse(fenced({"verdicts": [{"item": 1, "needs": "yes"}]}), items) == {}


def test_coaching_reading():
    ok = fenced({"bullets": [{"n": 1, "impact": True}, {"n": 2, "impact": False, "fix": "Add the result"}],
                 "recent_first": True, "first_role": "Engineer"})
    got = coaching.parse(ok, 2)
    assert got["impact"] == [True, False] and got["fix"] == ["", "Add the result"] and got["recent_first"] is True
    for bad in ("{oops", fenced([]), fenced({"bullets": "x"}), fenced({"bullets": [{"n": 1, "impact": True}],
                                                                       "recent_first": "yes"})):
        assert coaching.parse(bad, 1) is None


def test_storyfit_verdicts():
    bank = [Story(id="queue-fix", title="Queue fix", did="d", hard="h", result="r")]
    items = [{"requirement": "Kafka"}]
    ok = fenced({"verdicts": [{"requirement": "R1", "verdict": "covered", "story": "queue-fix", "reason": "yes"}]})
    assert storyfit.parse(ok, items, bank)[0][0] == "covered"
    for bad in ("{oops", fenced({"verdicts": "covered"}), fenced([1])):
        assert storyfit.parse(bad, items, bank) == {}


def test_boardmatch_index():
    assert boardmatch.parse(fenced({"match": 2}), 3) == 1
    for bad in ("{oops", fenced({"match": "2"}), fenced({"match": [2]}), fenced({"match": None}), fenced([2])):
        assert boardmatch.parse(bad, 3) is None


def test_stillopen_closed_word(monkeypatch):
    cfg = SimpleNamespace()
    job = SimpleNamespace(title="Engineer", display_company="Initech")

    def says(reply):
        monkeypatch.setattr(stillopen, "ask", lambda *_: reply)
        monkeypatch.setattr(stillopen, "_within", lambda _s, work: work())
        return stillopen.page_says_closed(cfg, job, "Welcome to Initech careers. Apply now.")
    assert says(fenced({"closed": True})) is True
    assert says(fenced({"closed": False})) is False
    for bad in ("{oops", fenced({"closed": "true"}), fenced({"closed": 1}), fenced([True])):
        assert says(bad) is False  # no usable answer: the page's own words decide (none closed here)


def test_essay_review_reply():
    draft = "I built the queue and it ran well for years."
    ok = fenced({"answer": "I built the queue and it ran well.", "fixes": ["cut a clause", " "]})
    assert essay._review_reply(ok, draft) == ("I built the queue and it ran well.", ["cut a clause"])
    for bad in ("{oops", fenced({"answer": 5}), fenced({"fixes": []}), fenced({"answer": "ok", "fixes": "cut"}),
                fenced({"answer": "  "})):
        assert essay._review_reply(bad, draft) is None


def test_drafts_questions():
    assert drafts.parse(fenced({"questions": [{"question": "Tell me about it"}, "stray"]})) == [
        {"question": "Tell me about it"}]
    for bad in ("{oops", fenced({"questions": "x"}), fenced([{"question": "q"}]), fenced({"other": []})):
        assert drafts.parse(bad) is None


def test_onboard_proposal():
    assert onboard.parse(fenced({"titles": ["Engineer", "Engineer", 4], "keywords": ["Python"]})) == {
        "titles": ["Engineer"], "keywords": ["Python"]}
    for bad in ("{oops", fenced({"titles": "Engineer"}), fenced({"titles": []}), fenced({"keywords": ["x"]}),
                fenced(["Engineer"])):
        assert onboard.parse(bad) is None


def test_fitwording():
    assert fitwording._parse(fenced({"headline": " Strong fit ", "summary": "Builds queues."})) == {
        "headline": "Strong fit", "summary": "Builds queues."}
    for bad in ("{oops", fenced({"headline": "Strong fit"}), fenced({"headline": 1, "summary": "x"}),
                fenced({"headline": " ", "summary": "x"}), fenced(["a"])):
        assert fitwording._parse(bad) is None


def test_drillclub_verdict():
    assert drillclub.read_verdict(fenced({"same": True, "missing": [1, 3]})) == frozenset({0, 2})
    assert drillclub.read_verdict(fenced({"same": True, "missing": []})) == frozenset()
    for bad in ("{oops", fenced({"same": "true", "missing": []}), fenced({"same": False, "missing": [1]}),
                fenced({"same": True}), fenced({"same": True, "missing": "1"}), fenced({"same": True,
                                                                                         "missing": ["a"]})):
        assert drillclub.read_verdict(bad) is None


def test_officeverify_judgement():
    read = modeljson.read
    assert read(fenced({"same": "yes", "why": "its postings name Initech"}), officeverify._Judgement).same == "yes"
    for bad in ("{oops", fenced(["yes"]), fenced({"same": ["yes"], "why": {"a": 1}}) + "{"):
        assert read(bad, officeverify._Judgement) is None


def test_officeboards_offer(monkeypatch):
    company = officeverify.Company(name="Initech", titles=["Engineer"], places=["Boulder, CO"])

    def offered(reply):
        monkeypatch.setattr(officeverify, "ask", lambda *_a, **_k: reply)
        return officeboards._offered(SimpleNamespace(), company)
    ok = fenced({"links": ["https://initech.example/careers", "not a link"], "system": " greenhouse "})
    assert offered(ok) == (["https://initech.example/careers"], "greenhouse")
    for bad in ("{oops", fenced({"links": "https://initech.example"}), fenced(["https://initech.example"])):
        assert offered(bad) == ([], "")


def test_autofill_picks_with_options():
    facts = "Led the platform team for six years at Initech from 2018 to 2024"
    options = ["None", "1-3 years", "5+ years"]
    quote = "platform team for six years at Initech"
    ok = fenced({"picks": [{"option": 3, "fact": quote}, "stray"]})
    assert autofill._supported(ok, facts, options, False)[0] == "5+ years"
    for bad in ("{oops", fenced({"picks": "3"}), fenced({"picks": [{"option": "3", "fact": quote}]}),
                fenced([{"option": 3, "fact": quote}])):
        assert autofill._supported(bad, facts, options, False) == ("", "")


def test_autofill_free_answer():
    facts = "Led the platform team for six years at Initech from 2018 to 2024"
    quote = "platform team for six years at Initech"
    assert autofill._supported(fenced({"answer": "Six years", "fact": quote}), facts, [], False) == ("Six years", quote)
    for bad in ("{oops", fenced({"answer": ["Six years"], "fact": quote}), fenced({"answer": "Six years"})):
        assert autofill._supported(bad, facts, [], False) == ("", "")


def test_yearspick_counted_from_dates():
    facts = "Platform engineer at Initech, 2018 to 2024"
    options = ["1-3 years", "5+ years"]
    line = "Platform engineer at Initech, 2018 to 2024"
    ok = fenced({"picks": [{"option": 2, "counted": line}]})
    assert yearspick.counted_from_dates(ok, facts, options, "5+ years") is True
    for bad in ("{oops", fenced({"picks": "2"}), fenced({"picks": [{"option": "2", "counted": line}]}),
                fenced({"picks": [{"option": 2, "counted": ["x"]}]})):
        assert yearspick.counted_from_dates(bad, facts, options, "5+ years") is False


def _local_model(monkeypatch, reply):
    monkeypatch.setattr(claims.writer, "complete", lambda *_a, **_k: (reply, {}))
    monkeypatch.setattr(claims.promptbook, "render", lambda *_a, **_k: "prompt")


def test_claims_verdicts_and_rewrites(monkeypatch):
    rows = lambda: [{"sentence": "I led it.", "facts": ["Led it"], "flags": [], "model": None}]  # noqa: E731
    got = rows()
    _local_model(monkeypatch, fenced([{"n": 1, "verdict": "OK", "why": "fine"}, {"n": "x", "verdict": "ok"}]))
    assert claims.verify(SimpleNamespace(), got) is True and got[0]["model"] == {"verdict": "ok", "why": "fine"}
    for bad in ("[oops", fenced({"n": 1, "verdict": "ok"}), fenced([{"verdict": "ok"}]), fenced(["ok"])):
        got = rows()
        _local_model(monkeypatch, bad)
        assert claims.verify(SimpleNamespace(), got) is False and got[0]["model"] is None
    _local_model(monkeypatch, fenced([{"n": 1, "sentence": "I led the work."}]))
    assert claims.rewrite(SimpleNamespace(), rows()) == ["I led the work."]
    for bad in ("[oops", fenced({"n": 1, "sentence": "I led it."}), fenced([{"sentence": "I led it."}])):
        _local_model(monkeypatch, bad)
        assert claims.rewrite(SimpleNamespace(), rows()) == [""]


def test_agy_envelope(monkeypatch):
    monkeypatch.setattr(agytext, "find_agy", lambda: "/bin/agy")
    monkeypatch.setattr(agytext, "command", lambda *_a, **_k: ["agy"])

    def run(out, code=0):
        done = SimpleNamespace(stdout=out, stderr="", returncode=code)
        monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: done)
        return agytext.complete("hi", "model")
    assert run(json.dumps({"status": "SUCCESS", "response": " hello "})) == "hello"
    for bad in ("{oops", json.dumps(["SUCCESS"]), json.dumps({"status": "SUCCESS", "response": ""}),
                json.dumps({"status": "FAILED", "error": "no"}), "log line\n" + json.dumps({"status": "SUCCESS",
                                                                                        "response": "x"})):
        with pytest.raises(agytext.AgyFailed):
            run(bad)
