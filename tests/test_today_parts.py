"""Today's two calls and what they cost: the second (part=extra) reads the jobs the first (part=list) gave from what
the server kept, and a write that touches one job doesn't judge the table again for either."""

# ruff: noqa: F811, F401  (a test's `setup` argument is the fixture imported from test_jobpass)
import pytest

from jobwatch import jobpass, watch
from jobwatch.score import resume_id
from jobwatch.web import App

from .test_jobpass import FIT, job, setup


@pytest.fixture
def digests(monkeypatch):
    """How many times the whole day was worked out (watch.build_digest), and the table judged (jobpass.judge_rows)."""
    built, judged = [], []
    real_build, real_judge = watch.build_digest, jobpass.judge_rows
    monkeypatch.setattr("jobwatch.web.build_digest", lambda *a, **k: built.append(1) or real_build(*a, **k))
    monkeypatch.setattr(jobpass, "judge_rows", lambda cfg, fits, rows: judged.append(len(rows := list(rows))) or
                        real_judge(cfg, fits, rows))
    jobpass.forget()
    return built, judged


def test_the_second_call_with_the_lists_token_works_the_day_out_once(setup, digests):
    _, _, path = setup
    built, _ = digests
    app = App(path, background=False)
    first = app.get_digest({"part": ["list"], "peek": ["1"]})
    extra = app.get_digest({"part": ["extra"], "token": [first["token"]]})
    assert built == [1] and set(extra["jobs"]) == {j["key"] for j in first["jobs"]}


def test_the_second_call_without_the_token_still_answers_for_every_job(setup, digests):
    _, _, path = setup
    built, _ = digests
    app = App(path, background=False)
    first = app.get_digest({"part": ["list"], "peek": ["1"]})
    extra = app.get_digest({"part": ["extra"]})
    assert built == [1, 1] and set(extra["jobs"]) == {j["key"] for j in first["jobs"]}


def test_a_score_between_two_visits_judges_only_that_job(setup, digests):
    cfg, store, path = setup
    _, judged = digests
    app = App(path, background=False)
    app.get_digest({"part": ["list"], "peek": ["1"]})
    whole = judged[-1]
    store.save_score("greenhouse:initech:2", resume_id(cfg.resume, cfg.prompts, cfg.context_id), {**FIT, "score": 91})
    store.keep(job(60, "Staff Engineer"))
    again = app.get_digest({"part": ["list"], "peek": ["1"]})
    assert judged[len(judged) - 1] <= 2 < whole and "greenhouse:initech:60" in {j["key"] for j in again["jobs"]}
