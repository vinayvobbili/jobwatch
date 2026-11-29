"""`jobwatch board-first --scope queued|all`: the queued jobs (or every open one) still linked to LinkedIn or Indeed,
with or without posting text, by why the title doesn't open the company's own posting. Read-only. No network: the
boards are canned (the `web` fixture). Every company, board and job is made up."""

import itertools
import json

import pytest
import yaml

from jobwatch import boardfirst, cli, config
from jobwatch.store import Store
from jobwatch.watch import fetch_all

LI = "https://www.linkedin.com/jobs/view/{}/"
TEXT = "&lt;p&gt;Build &lt;b&gt;Rust&lt;/b&gt; services for the platform team. Pay $150,000 - $190,000 USD&lt;/p&gt;"
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
READ = "Read from LinkedIn. " * 20


def posting(job_id, title):
    return {"id": job_id, "title": title, "company_name": "Initech", "content": TEXT,
            "absolute_url": f"https://job-boards.greenhouse.io/initech/jobs/{job_id}",
            "location": {"name": "Remote, United States"}, "offices": [], "metadata": [], "departments": []}


@pytest.fixture
def watchlist(tmp_path):
    """Initech's board is watched; Globex's isn't."""
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": [{"board": "greenhouse:initech", "name": "Initech"}],
        "filters": {"locations": ["remote"], "max_age_days": 30}, "state": "state.db", "cache": "cache"}))
    return path


@pytest.fixture
def state(watchlist):
    store = Store(config.load(watchlist).state)
    yield store
    store.close()


IDS = itertools.count(4100000001)


def linkedin_job(store, title, company, status="queued", text=READ):
    return store.add(company, title, url=LI.format(next(IDS)), status=status, location="Remote, United States",
                     description=text).key


@pytest.fixture
def jobs(web, watchlist, state):
    """Queued: one the board has twice (ambiguous), one it lacks, one at a company with a board known but not watched,
    one at a company with nothing known (all with text), one with no text. And a Today job, never queued."""
    web.responses[GREENHOUSE.format("initech")] = {"jobs": [
        posting(1, "Platform Engineer"), posting(2, "Platform Engineer"), posting(3, "Data Engineer")]}
    fetch_all(config.load(watchlist), state)
    state.set_board_lookup("globex", "Globex", "greenhouse:globex")
    return {"ambiguous": linkedin_job(state, "Platform Engineer", "Initech"),
            "missing": linkedin_job(state, "Sales Lead", "Initech"),
            "known": linkedin_job(state, "Platform Engineer", "Globex"),
            "unknown": linkedin_job(state, "Platform Engineer", "Hooli"),
            "textless": linkedin_job(state, "Platform Engineer", "Globex", text=""),
            "today": linkedin_job(state, "Platform Engineer", "Hooli", status="new")}


def rows(state, watchlist, scope):
    return {x.job.key: x for x in boardfirst.report(config.load(watchlist), state, scope=scope).rows}


def test_the_default_scope_is_the_jobs_with_no_text(watchlist, state, jobs):
    assert set(rows(state, watchlist, "textless")) == {jobs["textless"]}


def test_the_queued_scope_has_every_queued_job_with_its_reason(watchlist, state, jobs):
    got = rows(state, watchlist, "queued")
    assert set(got) == {jobs[k] for k in ("ambiguous", "missing", "known", "unknown", "textless")}
    assert (got[jobs["ambiguous"]].bucket, got[jobs["ambiguous"]].outcome) == ("watched", "ambiguous")
    assert (got[jobs["missing"]].bucket, got[jobs["missing"]].outcome) == ("watched", "not listed")
    assert (got[jobs["known"]].bucket, got[jobs["known"]].board) == ("known", "greenhouse:globex")
    assert got[jobs["unknown"]].bucket == "unknown"
    assert got[jobs["known"]].has_text and not got[jobs["textless"]].has_text


def test_the_all_scope_adds_todays_jobs(watchlist, state, jobs):
    assert jobs["today"] in rows(state, watchlist, "all")
    assert jobs["today"] not in rows(state, watchlist, "queued")


def test_a_job_whose_title_opens_the_company_posting_is_not_listed(watchlist, state, jobs):
    state.set_url(jobs["missing"], "https://job-boards.greenhouse.io/initech/jobs/3")
    assert jobs["missing"] not in rows(state, watchlist, "queued")


def test_the_report_says_what_the_scope_is_and_writes_nothing(watchlist, state, jobs, capsys):
    before = state.find(jobs["missing"])
    cli.main(["--config", str(watchlist), "board-first", "--scope", "queued"])
    out = capsys.readouterr().out
    assert "5 queued LinkedIn/Indeed job(s) (4 with posting text)" in out
    assert "Initech: Sales Lead" in out and "[not listed]" in out
    assert state.find(jobs["missing"]) == before


def test_the_json_says_which_jobs_have_text(watchlist, state, jobs, capsys):
    cli.main(["--config", str(watchlist), "board-first", "--scope", "queued", "--format", "json"])
    said = {j["key"]: j for j in json.loads(capsys.readouterr().out)["jobs"]}
    assert said[jobs["known"]]["has_text"] is True and said[jobs["textless"]]["has_text"] is False
