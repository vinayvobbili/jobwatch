"""Score it: a job added by hand is saved without being queued, then scored (the page's two calls), and when it can't
be scored the answer says why in plain words."""

import pytest
import yaml

from jobwatch import watch
from jobwatch.score import ScoringUnavailable
from jobwatch.web import ApiError, App

FIT = {"score": 71, "must_haves_met": 1, "must_haves_total": 2, "gaps": ["Go"], "summary": "Half of it."}


@pytest.fixture
def app(watchlist):
    (watchlist.parent / "cv.md").write_text("Python")
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "resume": "cv.md", "scoring": {"auto": False}}))
    return App(watchlist)


def add(app, **more):
    return app.post_add({"company": "Initech", "title": "Office Wizard", "status": "new", **more})["key"]


def test_a_job_is_saved_unqueued_and_then_scored(app, monkeypatch):
    monkeypatch.setattr(watch, "score_jobs", lambda jobs, *a, **kw: ({j.key: dict(FIT) for j in jobs}, {}))
    key = add(app, text="Build things in Python and Go.")
    assert app.get_queue({}) == [] and app.get_job({"key": [key]})["status"] == "new"
    assert app.post_score({"key": key})["score"] == 71
    job = app.get_job({"key": [key]})
    assert job["status"] == "new" and job["fit"]["gaps"] == ["Go"]


def test_a_job_already_queued_keeps_its_place(app):
    app.post_add({"company": "Initech", "title": "Office Wizard", "status": "queued",
                  "url": "https://careers.initech.example/1"})
    with pytest.raises(ValueError, match="already tracked"):
        add(app, url="https://careers.initech.example/1")


def test_no_posting_text_is_said_and_no_model_is_asked(app, monkeypatch):
    monkeypatch.setattr(watch, "score_jobs", lambda *a, **kw: pytest.fail("a title alone was scored"))
    with pytest.raises(ApiError, match="Paste the posting's text first"):
        app.post_score({"key": add(app)})


def test_no_scorer_says_why(app, monkeypatch):
    def none(*a, **kw):
        raise ScoringUnavailable("no scorer is set up")
    monkeypatch.setattr(watch, "score_jobs", none)
    with pytest.raises(ApiError, match="no scorer is set up"):
        app.post_score({"key": add(app, text="Build things.")})
