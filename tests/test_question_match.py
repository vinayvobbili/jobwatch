"""A question put in other words than an earlier one: a model says which earlier question it asks again
(jobwatch/questionmatch.py, POST /ext/match) and the extension's plan offers that answer
(chrome-extension/logic-match.js). Fake model output, made-up data."""
# ruff: noqa: E501  (the cases are form text)

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobwatch import questionmatch

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def cfg(tmp_path: Path):
    return SimpleNamespace(state=tmp_path / "store" / "jobs.db", llm=SimpleNamespace(order=[]))


def run_js(tmp_path, body: str):
    js = tmp_path / "case.js"
    js.write_text(f"const JW = require({json.dumps(str(EXT / 'logic.js'))});\n{body}", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


PAST = ["What is your notice period?", "Years of Python experience", "Why do you want to work at Initech?"]


def test_a_verdict_is_kept_and_reused_and_none_is_asked_again_once_there_are_new_earlier_questions(tmp_path, monkeypatch):
    calls = []

    def fake(_cfg, content):
        calls.append(content)
        return '{"matches": [{"q": 1, "past": 1}, {"q": 2, "past": 0}]}', "Fake model"

    monkeypatch.setattr(questionmatch, "ask", fake)
    body = {"questions": ["When could you start?", "Years of Java experience"], "past": PAST}
    got = questionmatch.match(cfg(tmp_path), body, wait=True)["matches"]
    assert [(m["past"], m["by"], m["known"]) for m in got] == [
        ("What is your notice period?", "Fake model", True), ("", "Fake model", True)]
    assert "New questions:\n1. When could you start?" in calls[0]
    assert questionmatch.match(cfg(tmp_path), body, wait=True)["matches"] == got and len(calls) == 1

    # a new earlier question: the "none" is asked again; the match stands while its earlier question is still sent
    calls.clear()
    more = {**body, "past": [*PAST, "Years of Java programming"]}
    questionmatch.match(cfg(tmp_path), more, wait=True)
    assert len(calls) == 1 and "1. Years of Java experience" in calls[0] and "When could you start" not in calls[0]
    gone = {**body, "past": PAST[1:]}
    assert questionmatch.match(cfg(tmp_path), gone, wait=True)["matches"][0]["past"] != "What is your notice period?"


def test_no_model_or_an_unread_reply_leaves_the_words_to_decide(tmp_path, monkeypatch):
    def none(*_):
        raise questionmatch.NoModel("offline")

    monkeypatch.setattr(questionmatch, "ask", none)
    got = questionmatch.match(cfg(tmp_path), {"questions": ["When could you start?"], "past": PAST}, wait=True)
    assert [m["known"] for m in got["matches"]] == [False] and "offline" in got["note"]
    monkeypatch.setattr(questionmatch, "ask", lambda *_: ("not json", "m"))
    got = questionmatch.match(cfg(tmp_path), {"questions": ["When could you start?"], "past": PAST}, wait=True)
    assert [m["known"] for m in got["matches"]] == [False]
    assert questionmatch.match(cfg(tmp_path), {"questions": ["Anything?"], "past": []}) == {"matches": [], "asking": 0}


@needs_node
def test_the_plan_offers_a_model_s_match_unticked_and_its_veto_drops_a_match_by_words(tmp_path):
    got = run_js(tmp_path, """const past = [
  { question: 'What is your notice period?', answer: 'Two weeks', company: 'Initech' },
  { question: 'Years of Python experience', answer: '8', company: 'Globex' },
  { question: 'Are you legally authorized to work in the United States?', answer: 'Yes' },
  { question: 'Last name', answer: 'Doe' }];
const fields = [{ id: 'a', kind: 'text', question: 'When could you start?' }, { id: 'b', kind: 'text', question: 'Years of Python experience?' },
  { id: 'c', kind: 'text', question: 'Years of Python programming experience' }];
const before = JW.buildPlan(fields, {}, past);
const asks = JW.matchAsks(before, past);
const mapped = JW.mappedFrom([{ question: 'When could you start?', past: 'What is your notice period?', by: 'Fake model', known: true },
  { question: 'Years of Python programming experience', past: '', by: 'Fake model', known: true }, { question: 'Ignored', known: false }]);
const after = JW.buildPlan(fields, {}, past, { mapped });
console.log(JSON.stringify({ asks, before: before.map((i) => i.value || ''), after: after.map((i) => [i.value || '', !!i.checked]),
  why: after[0].why }));""")
    # the wording only goes out: no answer, and neither the legal question nor who-you-are ones
    assert got["asks"] == {"questions": ["When could you start?", "Years of Python programming experience"],
                           "past": ["What is your notice period?", "Years of Python experience"]}
    assert got["before"] == ["", "8", "8"]
    # a model's match is offered unticked, to check; its "none" drops the match by words; the same words stand
    assert got["after"] == [["Two weeks", False], ["8", True], ["", False]]
    assert "Fake model matched this" in got["why"]
