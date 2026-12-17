"""fitstanding.py and its endpoint: where a score stands among your own scored jobs ("top 4%"). Made-up data."""

import json

from jobwatch import config
from jobwatch.fitstanding import MIN_SCORED, table
from jobwatch.models import Job
from jobwatch.store import Store

from .conftest import TOKEN, request


def test_the_best_quarter_is_labelled_and_equal_scores_share_the_better_standing():
    got = table([100, 100, 90] + [80] * 7 + [50] * 30)  # 40 jobs
    # the two 100s share rank 1 of 40 (3%, rounded up); the 90 is 3rd (8%); the 80s start at 4th (10%); the 50s: 28%
    assert got == {"n": 40, "top": {100: 3, 90: 8, 80: 10}}


def test_nothing_is_labelled_until_enough_jobs_are_scored():
    assert table([100] * (MIN_SCORED - 1)) == {"n": MIN_SCORED - 1, "top": {}}
    assert table([100] * MIN_SCORED)["top"] == {100: 5}  # all tied at the best rank: 1 of 20


def test_open_scores_count_each_jobs_newest_score_and_leave_closed_postings_out(tmp_path):
    store = Store(tmp_path / "state.db")
    jobs = [Job("lever", "globex", str(n), f"Engineer {n}", f"https://example.com/{n}", company_name="Globex")
            for n in range(4)]
    store.sync("lever", "globex", jobs)
    for job, score in zip(jobs, (70, 80, 90, 95), strict=True):
        store.save_score(job.key, "resume-a", {"score": score, "must_haves_met": 1, "must_haves_total": 1})
    store.save_score(jobs[0].key, "resume-b", {"score": 60, "must_haves_met": 1, "must_haves_total": 1})  # newer
    store.set_closed(jobs[3].key, True)
    assert sorted(store.open_scores()) == [60, 80, 90]
    store.close()


def test_the_page_asks_for_the_table(server, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    jobs = [Job("lever", "globex", str(n), f"Engineer {n}", f"https://example.com/{n}", company_name="Globex")
            for n in range(MIN_SCORED)]
    store.sync("lever", "globex", jobs)
    for n, job in enumerate(jobs):
        store.save_score(job.key, "resume-a", {"score": 60 + n, "must_haves_met": 1, "must_haves_total": 1})
    store.close()
    status, data = request(server, "GET", "/api/fit-standing", headers={"X-Jobwatch-Token": TOKEN})
    got = json.loads(data)
    assert status == 200 and got["n"] == MIN_SCORED
    assert got["top"] == {"79": 5, "78": 10, "77": 15, "76": 20, "75": 25}
