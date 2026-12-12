"""`jobwatch yield`: jobs read, passed, fit 80+ and applied counted per board; the lowest- and highest-yield lists.
The companies and jobs are made up."""

import pytest

from jobwatch import boardyield, config
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.watch import job_fits

from .test_company import board_job
from .test_staying_card import FIT


@pytest.fixture
def cfg(watchlist):
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    watchlist.write_text(watchlist.read_text().replace("filters:\n", "filters:\n  titles: [engineer]\n")
                         + f"resume: {cv}\n")
    return config.load(watchlist)


@pytest.fixture
def store(cfg):
    s = Store(cfg.state)
    yield s
    s.close()


def test_boards_are_counted_by_what_passed_scored_high_and_was_applied_to(cfg, store):
    store.sync("lever", "globex", [board_job("e1", "Staff Engineer"), board_job("e2", "Data Engineer"),
                                   board_job("t1", "Teller"), board_job("t2", "Teller II")])
    store.sync("lever", "initech", [board_job(f"t{i}", "Teller", "Initech", board="initech") for i in range(5)])
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    store.save_score("lever:globex:e1", rid, {**FIT, "score": 91, "flags": []})
    store.save_score("lever:globex:e2", rid, {**FIT, "score": 55, "flags": []})
    store.set_status(["lever:globex:e1"], "applied")
    report = boardyield.build(cfg, store, job_fits(cfg, store))
    by = {b.name: b for b in report.boards}
    g, i = by["lever:globex"], by["lever:initech"]
    assert (g.jobs, g.passed, g.fit_high, g.applied) == (4, 2, 1, 1)
    assert (i.jobs, i.passed, i.fit_high, i.applied) == (5, 0, 0, 0)
    assert report.ages == {"up to 30 days": 7} and report.total_jobs == 9
    assert [b.name for b in boardyield.low_yield(report, least_jobs=5)] == ["lever:initech"]
    assert [b.name for b in boardyield.high_yield(report)] == ["lever:globex"]
    assert "Lowest yield" in boardyield.text(report, least_jobs=5)
