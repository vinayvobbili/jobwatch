"""The Queue's second call (GET /api/queue?part=extra: pay, advice, the Why row and bottom line of each card) works
out what it shares once, not per card and not per request, and says the same as it did before it did.

The made-up queue is scripts/time_queue.py's: Globex jobs on-site in Austin (a nearby office, so each advice asks how
many tech jobs Globex has posted near you), some queued jobs with no fit score, a store of other jobs."""

import importlib.util
from pathlib import Path

import pytest

from jobwatch import config, jobpass, offices, web
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.web import App

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "time_queue.py"


@pytest.fixture
def seeded():
    spec = importlib.util.spec_from_file_location("time_queue", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def app(tmp_path, seeded):
    jobpass.forget()
    path = tmp_path / "jobwatch.yaml"
    seeded.seed(path, jobs=80, queued=8, unscored=3)
    yield App(path)
    jobpass.forget()


def extra(app) -> dict:
    return app.get_queue({"part": ["extra"]})


def said(app) -> dict:
    """What each card's Why row and bottom line say, by job key."""
    return {k: {"advice": c["advice"], "verdict": c["verdict"], "why_points": c["why_points"],
                "unscored": c["unscored"]} for k, c in extra(app).items()}


def test_each_card_says_what_it_said_before_the_shared_work_was_kept(app):
    got = said(app)
    assert len(got) == 8
    # (what the code said before the shared work was kept: the advice, the bottom line's call, why it has no score,
    # what its score rests on, now the Why bullet from the score's summary). Globex's jobs on-site in Austin say to ask
    # first; the other towns say skip, and with no score yet the bottom line says skip too. Nothing is held: Globex's
    # other roles are only queued.
    def rests(c):
        return next((p["title"] for p in c["why_points"]["beside"] if "title" in p), None)

    assert {k: (c["advice"] and c["advice"]["action"], c["verdict"] and c["verdict"]["call"],
                c["unscored"] and c["unscored"]["text"], rests(c)) for k, c in got.items()} == {
        "greenhouse:globex:0": ("ask", "stretch", "In line to score · 1st of 21", None),
        "greenhouse:globex1:1": ("skip", "skip", "In line to score · 2nd of 21", None),
        "greenhouse:umbrella2:2": ("skip", "skip", "In line to score · 3rd of 21", None),
        "greenhouse:globex:3": ("ask", "stretch", None, "Covers the services work in posting 3."),
        "greenhouse:globex4:4": (None, "stretch", None, None),  # its bottom line gives the summary already
        "greenhouse:umbrella:5": ("skip", "stretch", None, "Covers the services work in posting 5."),
        "greenhouse:globex:6": ("ask", "stretch", None, "Covers the services work in posting 6."),
        "greenhouse:globex7:7": ("skip", "stretch", None, "Covers the services work in posting 7.")}
    asked = got["greenhouse:globex:0"]
    assert asked["advice"]["reasons"] == [
        "Globex has an office near Springfield; role is on-site Austin, TX: ask if the Springfield office is an option "
        "(unconfirmed: one tech job seen there)"]


def test_the_tech_jobs_counted_are_the_same_read_from_the_postings_or_from_their_fields(app, seeded):
    cfg = config.load(app.path)
    store = Store(cfg.state)
    try:
        places = [p.lower() for p in offices.wanted_places(cfg)]
        counted = offices.Counter()
        for job, _ in store.iter_jobs(include_closed=True):
            if offices.tech_job(job) and offices._here(job, places):
                counted.update(offices.companies(job))
        assert counted and offices.tech_seen(cfg, store) == counted
    finally:
        store.close()


def test_a_score_or_a_status_landing_is_no_reason_to_count_the_tech_jobs_again(app, monkeypatch):
    cfg = config.load(app.path)
    store = Store(cfg.state)
    reads = []
    real = Store.iter_where
    monkeypatch.setattr(Store, "iter_where", lambda self, *a, **k: reads.append(1) or real(self, *a, **k))
    try:
        first = offices.tech_seen(cfg, store)
        offices.tech_seen(cfg, store)
        assert len(reads) == 1  # remembered
        store.save_score("greenhouse:initech0:5", resume_id(cfg.resume, cfg.prompts),
                         {"score": 70, "must_haves_met": 1, "must_haves_total": 1, "gaps": [], "summary": ""})
        store.set_status(["greenhouse:globex1:10"], "skipped")
        assert offices.tech_seen(cfg, store) == first and len(reads) == 1
        # a job comes in, or the places change: counted again
        store.add("Globex", "Automation Engineer", status="new", note="", url="https://example.com/a")
        offices.tech_seen(cfg, store)
        assert len(reads) == 2
        cfg.filters.locations.append("Shelbyville")
        offices.tech_seen(cfg, store)
        assert len(reads) == 3
    finally:
        store.close()


def test_the_catalog_stamp_follows_the_jobs_not_what_was_done_with_them(app):
    cfg = config.load(app.path)
    store = Store(cfg.state)
    try:
        before = store.catalog_stamp()
        store.save_score("greenhouse:initech0:5", resume_id(cfg.resume, cfg.prompts), {"score": 70})
        store.set_status(["greenhouse:globex1:10"], "skipped")
        assert store.catalog_stamp() == before
        store.add("Initech", "Cloud Engineer", status="new", note="", url="https://example.com/b")
        assert store.catalog_stamp() != before
    finally:
        store.close()


def counted(monkeypatch, owner, name) -> list:
    """`owner.name` as it is, noting each call it gets."""
    calls, real = [], getattr(owner, name)
    monkeypatch.setattr(owner, name, lambda *a, **k: calls.append(1) or real(*a, **k))
    return calls


def test_the_reasons_are_worked_out_for_jobs_with_no_score_only(app, monkeypatch):
    calls = counted(monkeypatch, web, "unscored_reasons")
    assert extra(app)["greenhouse:globex:0"]["unscored"]["code"] == "queued"
    assert len(calls) == 1
    cfg = config.load(app.path)
    store = Store(cfg.state)
    rid = resume_id(cfg.resume, cfg.prompts)
    for job, _ in store.jobs(("queued",)):
        store.save_score(job.key, rid, {"score": 80, "must_haves_met": 3, "must_haves_total": 4, "gaps": [],
                                        "summary": "Scored."})
    store.close()
    calls.clear()
    assert all(c["unscored"] is None for c in extra(app).values())
    assert calls == []  # every card has its score: nothing to explain


def test_the_reasons_are_kept_until_something_changes(app, monkeypatch):
    worked = counted(monkeypatch, web, "unscored_reasons")
    cfg = config.load(app.path)
    store = Store(cfg.state)
    try:
        first = app.scorer.reasons(cfg, store)
        first["greenhouse:globex:0"]["text"] = "changed by a caller"  # what a caller does to it stays with the caller
        again = app.scorer.reasons(cfg, store)
        assert again["greenhouse:globex:0"]["text"].startswith("In line to score")
        assert len(worked) == 1  # (the second time was remembered)
        app.scorer._failed["greenhouse:globex:0"] = "model down"
        assert app.scorer.reasons(cfg, store)["greenhouse:globex:0"]["text"] == "Scoring failed: model down"
        app.scorer._failed.clear()
        store.save_score("greenhouse:globex:0", resume_id(cfg.resume, cfg.prompts),
                         {"score": 70, "must_haves_met": 1, "must_haves_total": 1, "gaps": [], "summary": ""})
        assert "greenhouse:globex:0" not in app.scorer.reasons(cfg, store)  # a write: worked out again
    finally:
        store.close()


def test_warming_the_queue_leaves_the_first_call_nothing_slow_to_do(app, monkeypatch):
    app.warm_queue()
    reads = counted(monkeypatch, Store, "iter_where")
    reasons = counted(monkeypatch, web, "unscored_reasons")
    assert len(extra(app)) == 8
    assert reads == [] and reasons == []


def test_warming_a_queue_that_cannot_be_read_says_so_and_goes_on(tmp_path, capsys):
    App(tmp_path / "missing.yaml").warm_queue()  # no watchlist: nothing to warm
    assert "warming the Queue stopped" in capsys.readouterr().err


def test_the_script_times_a_cold_and_a_warm_call(seeded, capsys):
    assert seeded.main(["--jobs", "60", "--queued", "6", "--unscored", "2", "--runs", "2", "--profile"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("cold") and "(6 cards)" in out
    assert any(line.startswith("warm") for line in out.splitlines())  # which stages show depends on the machine


def test_the_report_lists_only_the_stages_that_took_any_time(seeded):
    out = seeded.report([(0.25, {"why each job has no score": 0.01, "pay sources": 0.001}), (0.1, {})], 6)
    assert out.splitlines() == ["cold    0.25s  (6 cards)", "         0.01s  why each job has no score",
                                "warm    0.10s  (6 cards)"]
