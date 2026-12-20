"""Opening a job (the details dialog) doesn't wait for why it has no score, and starts no program."""

import subprocess
import sys

import pytest
import yaml

from jobwatch import costs, timing
from jobwatch.web import App

KEY = "ashby:initech:c1"


@pytest.fixture
def app(watchlist, web):
    (watchlist.parent / "cv.md").write_text("Python, LLMs, RAG")
    watchlist.write_text(yaml.safe_dump({**yaml.safe_load(watchlist.read_text()), "resume": "cv.md"}))
    app = App(watchlist)
    app.post_fetch({})
    return app


def test_the_job_opens_without_the_scorers_whole_line_and_the_reason_follows(app):
    line = []
    real = app.scorer.reasons

    def counted(*a):
        line.append(1)
        return real(*a)

    app.scorer.reasons = counted
    with costs.watch() as cost:
        opened = app.get_job({"key": [KEY], "part": ["list"]})
    assert line == [] and cost.spawned == []              # the scorer's line isn't read, no program is started
    assert opened["unscored"] is None and opened["unscored_pending"] is True and opened["title"]
    later = app.get_job({"key": [KEY], "part": ["extra"]})
    assert line == [1] and set(later) == {"key", "unscored"} and later["unscored"]["code"]
    whole = app.get_job({"key": [KEY]})                    # no part: both together, as before
    assert whole["unscored"] == later["unscored"] and whole["unscored_pending"] is False
    assert {k: v for k, v in whole.items() if k not in ("unscored", "unscored_pending")} == \
           {k: v for k, v in opened.items() if k not in ("unscored", "unscored_pending")}


def test_the_job_tab_opens_the_job_it_is_given():
    assert timing.calls(["job"], job="ashby:initech:c1") == [("Job", "/api/job?key=ashby%3Ainitech%3Ac1")]
    assert timing.calls(["job"]) == []                    # no job: left out, as the Company tab is without one


def test_watch_lists_the_programs_a_block_starts_and_what_they_cost():
    before = subprocess.Popen
    with costs.watch() as cost:
        subprocess.run([sys.executable, "-c", "pass"], check=True)
    assert cost.spawned == [f"{sys.executable.rsplit('/', 1)[-1]} -c pass"] and cost.child_cpu > 0 and cost.total > 0
    assert subprocess.Popen is before   # put back when the block ends
