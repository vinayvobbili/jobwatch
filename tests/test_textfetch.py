"""Candidates with no posting text get it from their own links (textfetch.py) so the scorer can take them, and what
that rests on: prune leaves Today's jobs alone, the scorer takes the newest first, and the daily posting check covers
the jobs a searched board's listing can't close. Every board and company is made up."""

import json
from datetime import timedelta

import pytest

from jobwatch import config, prune, sources, textcover, textfetch, watch
from jobwatch.config import Board
from jobwatch.models import Job
from jobwatch.store import Store

ACME = "greenhouse:acme:101"


@pytest.fixture
def setup(watchlist, web):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    yield cfg, store
    store.close()


def drop_text(store: Store, key: str, slim: bool = True) -> None:
    """What `prune` did to a job: its text gone, marked slim."""
    job, _ = store.find(key)
    job.description = ""
    with store.db:
        store.db.execute("UPDATE jobs SET data=?, slim=? WHERE key=?",
                         (json.dumps(job.to_dict()), "1" if slim else None, key))


def test_a_job_whose_text_prune_dropped_gets_it_back_and_is_scorable(setup):
    cfg, store = setup
    drop_text(store, ACME)
    assert [j.key for j, _ in textfetch.candidates(cfg, store)] == [ACME]
    got = textfetch.fetch(cfg, store)
    assert [j.key for j in got.filled] == [ACME]
    job, rec = store.find(ACME)
    assert "Python" in job.description and rec["slim"] is None  # a later check keeps the text
    assert textfetch.candidates(cfg, store) == []


def test_a_dry_run_asks_nothing_and_a_gone_posting_is_marked_closed(setup, web):
    cfg, store = setup
    drop_text(store, ACME)
    calls = len(web.calls)
    assert len(textfetch.fetch(cfg, store, dry_run=True).filled) == 1 and len(web.calls) == calls
    web.responses.pop("https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true")
    got = textfetch.fetch(cfg, store)
    assert [j.key for j in got.gone] == [ACME] and store.find(ACME)[1]["closed"]


def test_a_posting_that_cant_be_read_is_tried_again_tomorrow_not_at_every_check(setup, web):
    cfg, store = setup
    drop_text(store, ACME)
    web.responses["https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true"] = sources.Unavailable("down")
    assert len(textfetch.fetch(cfg, store).unread) == 1
    calls = len(web.calls)
    again = textfetch.fetch(cfg, store)
    assert again.waiting == 1 and len(web.calls) == calls
    assert textfetch.fetch(cfg, store, every=timedelta(0)).candidates == 1


def test_linkedin_and_indeed_links_are_never_read(setup, web):
    cfg, store = setup
    store.add("Initech", "Platform Engineer", url="https://www.linkedin.com/jobs/view/123456", status="new")
    store.add("Initech", "Data Engineer", url="https://www.indeed.com/viewjob?jk=abc", status="new")
    calls = len(web.calls)
    assert textfetch.candidates(cfg, store) == [] and textfetch.fetch(cfg, store).candidates == 0
    assert len(web.calls) == calls


def test_prune_leaves_a_job_today_lists_alone(setup):
    cfg, store = setup
    job, _ = store.find(ACME)  # a board's job posted long ago still lists on Today while its board lists it
    job.posted = watch.datetime.now(watch.UTC) - timedelta(days=90)
    with store.db:
        store.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), ACME))
    assert ACME in prune.plan(store).slim
    keep = prune.candidate_keys(cfg, store)
    assert ACME in keep and ACME not in prune.plan(store, keep=keep).slim


def test_the_scorer_takes_the_newest_posting_first(setup, tmp_path):
    cfg, store = setup
    cfg.resume = tmp_path / "cv.pdf"
    cfg.resume.write_bytes(b"resume")
    # Initech's role posted today and Acme's posted 3 days ago: with no scores, the newer is first whatever its keywords
    store.sync("greenhouse", "acme", [replace_posted(store.find(ACME)[0], 20)])
    line = [e.job.key for e in watch.scoring_line(cfg, store)]
    assert line.index("ashby:initech:c1") < line.index(ACME)


def replace_posted(job: Job, days: int) -> Job:
    job.posted = job.posted - timedelta(days=days)
    return job


def test_the_daily_check_covers_todays_jobs_on_a_searched_board_its_listing_cant_close(setup):
    cfg, store = setup
    board = "initech.wd1/Careers"
    store.sync("workday", board, [Job(source="workday", company=board, id="R1", title="Platform Engineer",
                                      url="https://initech.wd1.myworkdayjobs.com/Careers/job/Remote/R1_R1",
                                      company_name="Initech", locations=["Remote"], remote=True,
                                      posted=watch.datetime.now(watch.UTC) - timedelta(days=3),
                                      description="Platform work.")])
    watched = [Board("workday", board, "Initech")]
    assert watch._unclosed_today(cfg, store, watched) == {"workday:initech.wd1/Careers:R1"}
    assert watch._unclosed_today(cfg, store, []) == set()


def test_text_cover_counts_candidates_by_source_and_prints_no_names(setup):
    cfg, store = setup
    drop_text(store, ACME)
    c = textcover.survey(cfg, store)
    assert c.kinds["greenhouse"].no_text == 1 and c.kinds["greenhouse"].pruned == 1
    assert "Acme" not in textcover.text(c) and "Platform" not in textcover.text(c)


ALERT_TITLE = "Platform Software Engineer III"  # Acme's posting of it is "Senior Software Engineer, Platform"


def alert_at_acme(store: Store) -> str:
    from jobwatch import alerts
    job = alerts.email_job(alerts.Alert(ALERT_TITLE, "Acme", "Remote", url="https://www.linkedin.com/jobs/view/1/",
                                        site="linkedin", via="linkedin-alert"))
    store.keep(job)
    store.set_via(job.key, "linkedin-alert")
    return job.key


def test_a_model_places_an_alert_job_the_title_rules_cant_on_a_watched_board(setup, monkeypatch):
    from jobwatch import alerts, boardmatch
    cfg, store = setup
    key = alert_at_acme(store)
    asked = []
    monkeypatch.setattr(boardmatch, "ask", lambda c, prompt: asked.append(prompt) or '{"match": 1}')
    assert alerts.backfill(cfg, store, dry_run=True).filled == [] and asked == []  # a dry run asks no model
    got = alerts.backfill(cfg, store)
    assert got.keys == [key] and "Platform Software Engineer III" in asked[0]
    job, _ = store.find(key)
    assert "Python" in job.description and job.url.endswith("/acme/jobs/101")  # the company's text and link


def test_an_unsure_or_missing_model_leaves_the_alert_job_as_it_is(setup, monkeypatch):
    from jobwatch import alerts, boardmatch
    cfg, store = setup
    key = alert_at_acme(store)
    monkeypatch.setattr(boardmatch, "ask", lambda c, prompt: '{"match": null}')
    assert alerts.backfill(cfg, store).filled == []

    def none(c, prompt):
        raise boardmatch.NoModel("no model")
    monkeypatch.setattr(boardmatch, "ask", none)
    with store.db:
        store.db.execute("DELETE FROM backfill_tried")
    assert alerts.backfill(cfg, store).filled == [] and store.find(key)[0].description == ""
    assert boardmatch.parse('{"match": 9}', 3) is None and boardmatch.parse("sure!", 3) is None
    assert boardmatch.parse('{"match": 2}', 3) == 1
