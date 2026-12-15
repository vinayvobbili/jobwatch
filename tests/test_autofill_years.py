# ruff: noqa: E501  (form questions)
"""A form question of years with choices of years (jobwatch/yearspick.py through autofill.draft): the model counts, the
dates it counted from must be the resume's own words, and with no model the resume's dated roles are counted."""
import pytest
import yaml

from jobwatch import chat
from jobwatch.web import App

FORM = "https://jobs.ashbyhq.com/initech/c1/application"
YEARS = [str(n) for n in range(10)] + ["10+"]
RESUME = """Jordan Rivera. Platform engineer.

Platform Engineer, Initech
Mar 2021 – Present
- Built retrieval pipelines in Python with LangGraph for support agents.
- Led weekly discovery calls with non-technical clients.
"""
QUESTION = "Years of professional experience with agentic orchestration frameworks such as LangGraph, FlowKit, n8n, MCP, or LLM APIs?"


@pytest.fixture
def app(watchlist, web):
    raw = yaml.safe_load(watchlist.read_text())
    (watchlist.parent / "resume.txt").write_text(RESUME)
    raw.update(resume="resume.txt")
    watchlist.write_text(yaml.safe_dump(raw))
    app = App(watchlist)
    app.post_fetch({})
    return app


def model(monkeypatch, said: str, seen: list | None = None):
    def reply(backend, system, messages, model="", max_tokens=0):
        if seen is not None:
            seen.append(system)
        yield said

    monkeypatch.setattr(chat, "check", lambda *a: None)
    monkeypatch.setattr(chat, "reply", reply)


def test_a_count_of_years_is_picked_when_the_dated_line_it_came_from_is_the_resumes_own(app, monkeypatch):
    seen: list = []
    model(monkeypatch, '{"picks": [{"option": 6, "fact": "Built retrieval pipelines in Python with LangGraph", "counted": "Mar 2021 – Present"}]}', seen)
    got = app.ext_draft({"url": FORM, "question": QUESTION, "options": YEARS})
    assert got["answer"] == "5" and got["derived"] is True and got["fact"].startswith("Built retrieval pipelines")
    assert "years are never guessed" in seen[0] and "Today is" in seen[0]


def test_years_with_no_dated_line_behind_them_are_dropped_and_the_reason_is_given(app, monkeypatch):
    for counted in ("", "Jan 2012 – Present", "Platform Engineer, Initech"):
        model(monkeypatch, '{"picks": [{"option": 9, "fact": "Built retrieval pipelines in Python with LangGraph", "counted": "' + counted + '"}]}')
        got = app.ext_draft({"url": FORM, "question": QUESTION, "options": YEARS})
        assert got["answer"] == "" and "derived" not in got and "No dated role" in got["reason"], counted


def test_a_yes_no_question_needs_no_dates(app, monkeypatch):
    model(monkeypatch, '{"picks": [{"option": 1, "fact": "Led weekly discovery calls with non-technical clients"}]}')
    got = app.ext_draft({"url": FORM, "question": "Are you comfortable leading an unstructured live call with a non-technical client?", "options": ["Yes", "No"]})
    assert got["answer"] == "Yes" and "derived" not in got


def test_with_no_model_the_years_are_counted_from_the_resumes_dated_roles(app, monkeypatch):
    def no_server(*a):
        raise chat.NoLocalServer()

    monkeypatch.setattr(chat, "check", no_server)
    got = app.ext_draft({"url": FORM, "question": QUESTION.replace("FlowKit, n8n, MCP, ", ""), "options": YEARS})
    assert got["derived"] is True and got["answer"] in YEARS and "Built retrieval pipelines" in got["fact"]
    with pytest.raises(ValueError):  # a question the pattern can't count still says what to set up
        app.ext_draft({"url": FORM, "question": "Which cloud do you use?", "options": ["AWS", "GCP"]})
