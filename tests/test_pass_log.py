"""The filter pass is brought up to date from the state file's change log (passlog.py): after a write only the jobs it
touched are judged again, and what comes out is what judging the whole table afresh gives, in the same order."""

# ruff: noqa: F811, F401  (a test's `setup` argument is the fixture imported from test_jobpass)
import pytest

from jobwatch import jobpass, watch
from jobwatch.score import resume_id

from .test_jobpass import FIT, job, setup

GOOD = {**FIT, "score": 88}


@pytest.fixture
def judged_rows(monkeypatch):
    """How many jobs the filters were run over, in each call."""
    sizes = []
    real = jobpass.judge_rows

    def counted(cfg, fits, rows):
        rows = list(rows)
        sizes.append(len(rows))
        return real(cfg, fits, rows)

    counted.real = real
    monkeypatch.setattr(jobpass, "judge_rows", counted)
    jobpass.forget()
    return sizes


def afresh(cfg, store):
    """The whole table judged again, not counted."""
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    real = getattr(jobpass.judge_rows, "real", jobpass.judge_rows)
    return jobpass.Pass(real(cfg, watch._fits(store, rid), store.iter_jobs(jobpass.STATUSES)))


def test_every_kind_of_write_leaves_the_pass_as_judging_it_afresh_would(setup, judged_rows):
    cfg, store, _ = setup
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    watch.judged_pass(cfg, store)
    writes = [
        lambda: store.save_score("greenhouse:initech:2", rid, FIT),             # turned away by min_fit now
        lambda: store.save_score("greenhouse:initech:1", rid, GOOD),            # a better score lets it through
        lambda: store.set_status(["greenhouse:initech:1"], "queued"),           # leaves Today
        lambda: store.set_status(["greenhouse:initech:1"], "new"),              # and comes back
        lambda: store.keep(job(20, "Staff Engineer")),                          # a job new to the store
        lambda: store.keep(job(21, "Chef")),                                    # one the filters turn away
        lambda: store.keep(job(22, "Data Engineer", locations=["Paris"])),
        lambda: store.set_closed("greenhouse:initech:20", True),                # its posting is gone
        lambda: store.set_closed("greenhouse:initech:20", False),
        lambda: store.drop_kept_scores(rid),                                    # (no kept scores: nothing changes)
        lambda: store.db.execute("DELETE FROM scores WHERE key='greenhouse:initech:1'"),
    ]
    for n, write in enumerate(writes):
        write()
        got = watch.judged_pass(cfg, store)
        want = afresh(cfg, store)
        assert [v.key for v in got.verdicts] == [v.key for v in want.verdicts], f"order after write {n}"
        assert got == want, f"after write {n}"
    assert max(judged_rows[1:]) <= 3   # (the first is the whole table) no write judged more than a few


def test_a_write_that_cannot_change_a_verdict_judges_nothing(setup, judged_rows):
    cfg, store, _ = setup
    first = watch.judged_pass(cfg, store)
    store.add_note("greenhouse:initech:1", "a note")
    store.add_score_usage("claude", 1)
    store.log("score", "scored one")
    assert watch.judged_pass(cfg, store) is first
    assert judged_rows == [len(first.verdicts)]


def test_a_score_judges_only_its_job(setup, judged_rows):
    cfg, store, _ = setup
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    watch.judged_pass(cfg, store)
    store.save_score("greenhouse:initech:2", rid, GOOD)
    watch.judged_pass(cfg, store)
    assert judged_rows[1:] == [1]


def test_a_write_from_another_connection_is_found_by_the_log(setup, judged_rows):
    from jobwatch.store import Store
    cfg, store, _ = setup
    watch.judged_pass(cfg, store)
    other = Store(cfg.state)
    other.keep(job(30, "Staff Engineer"))
    other.close()
    assert "greenhouse:initech:30" in [v.key for v in watch.judged_pass(cfg, store).verdicts]
    assert judged_rows[1:] == [1]


def test_too_many_changes_judge_the_table_again(setup, judged_rows, monkeypatch):
    from jobwatch import passlog
    cfg, store, _ = setup
    monkeypatch.setattr(passlog, "MOST", 1)
    watch.judged_pass(cfg, store)
    store.keep(job(40, "Staff Engineer"))
    store.keep(job(41, "Data Engineer"))
    assert watch.judged_pass(cfg, store) == afresh(cfg, store)
    assert len(judged_rows) == 2 and judged_rows[1] > 3


def test_the_hour_turning_judges_the_table_again(setup, judged_rows, monkeypatch):
    cfg, store, _ = setup
    watch.judged_pass(cfg, store)
    real = jobpass.datetime

    class Later(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz).replace(year=2099)

    monkeypatch.setattr(jobpass, "datetime", Later)
    watch.judged_pass(cfg, store)
    assert len(judged_rows) == 2 and judged_rows[1] > 3


def test_a_log_trimmed_past_the_reader_judges_the_table_again(setup, judged_rows):
    cfg, store, _ = setup
    watch.judged_pass(cfg, store)
    store.keep(job(50, "Staff Engineer"))
    store.keep(job(51, "Data Engineer"))
    with store.db:
        store.db.execute("DELETE FROM pass_changes WHERE seq = (SELECT MAX(seq) FROM pass_changes) - 1")
    assert watch.judged_pass(cfg, store) == afresh(cfg, store)
    assert judged_rows[1] > 3
