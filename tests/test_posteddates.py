"""`jobwatch posted-dates` (posteddates.py): the jobs a board's first read stored as posted that day though they were
older, found from the state file and repaired from the board. Every company, place and date is made up."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import cli, config, posteddates, sources
from jobwatch.models import Job
from jobwatch.store import Store

NOW = datetime.now(UTC)
OLD = (NOW - timedelta(days=90)).replace(microsecond=0)


@pytest.fixture(autouse=True)
def bug_since(monkeypatch):
    monkeypatch.setattr(posteddates, "BUG_SINCE", NOW - timedelta(days=1))
    monkeypatch.setattr(posteddates, "REPOST_SINCE", NOW - timedelta(days=1))


def _job(n, source="workday", board="initech.wd1/jobs", posted=OLD, **kw):
    url = f"https://initech.wd1.myworkdayjobs.com/jobs/job/Boulder/Engineer_{n}" if source == "workday" \
        else f"https://jobs.lever.co/{board}/{n}"
    return Job(source, board, n, f"Platform Engineer {n}", url, company_name="Initech", posted=posted,
               description="Detections in Python.", **kw)


def _break(store, *keys):
    """The dates the bug left: the time of the read, a moment after it began."""
    for key in keys:
        job, rec = store.find(key)
        wrong = (datetime.fromisoformat(rec["first_seen"]) + timedelta(seconds=2, microseconds=7)).isoformat()
        assert store.reset_posted(key, job.posted.isoformat(), datetime.fromisoformat(wrong))


@pytest.fixture
def stocked(watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    store.sync("workday", "initech.wd1/jobs", [_job("R1"), _job("R2"), _job("R3"), _job("R4")])
    keys = [f"workday:initech.wd1/jobs:R{n}" for n in (2, 3, 4)]
    _break(store, *keys)
    store.set_status([keys[0]], "applied", "sent it")
    # a later read: the repost rule, as it was on searched boards, gave this one that day's date
    store.sync("workday", "initech.wd1/jobs", [_job("R1"), _job("R9")], close_missing=False)
    _break(store, "workday:initech.wd1/jobs:R9")
    store.close()
    return watchlist


def _detail(dates):
    """A searched board answering one posting at a time: its start date, or gone."""
    def get(url, timeout=30, body=None):
        pid = url.rsplit("_", 1)[-1]
        if pid not in dates:
            raise sources.NotFound("gone")
        if isinstance(dates[pid], Exception):
            raise dates[pid]
        return {"jobPostingInfo": {"title": "Platform Engineer", "startDate": dates[pid],
                                   "jobDescription": "<p>Detections.</p>"}}
    return get


def _reader(dates):
    return posteddates.Reader(_detail(dates), gap=0, sleep=lambda s: None)


def _open(watchlist, **kw):
    return Store(config.load(watchlist).state, **kw)


def test_only_a_first_reads_rewritten_dates_are_affected(stocked):
    store = _open(stocked, read_only=True)
    found = posteddates.find(store)
    assert [r.key[-2:] for r in found.rows] == ["R2", "R3", "R4"]  # not R1 (its own date), not R9 (a later read)
    assert found.reposts == 1 and found.later_keys == ["workday:initech.wd1/jobs:R9"]
    assert [r.key[-2:] for r in posteddates.find(store, skip=["R3"]).rows] == ["R2", "R4"]
    store.close()


def test_apply_writes_the_boards_date_or_unknown_and_nothing_else(stocked):
    store = _open(stocked)
    before = {r.key: dict(store.find(r.key)[1]) for r in posteddates.find(store).rows}
    found = posteddates.read(posteddates.find(store), _reader({"R2": OLD.date().isoformat(),
                                                              "R4": sources.Busy("slow down")}))
    assert [r.verdict for r in found.rows] == ["date", "unknown", "unread"]  # R3 is gone, R4 can't be read now
    posteddates.apply(store, found)
    assert found.applied == 2
    posted = {r: store.find(f"workday:initech.wd1/jobs:{r}")[0].posted for r in ("R2", "R3", "R4")}
    assert posted["R2"].date() == OLD.date() and posted["R3"] is None and posted["R4"] > NOW - timedelta(minutes=5)
    for key, rec in before.items():
        after = dict(store.find(key)[1])
        assert {k: v for k, v in after.items() if k != "data"} == {k: v for k, v in rec.items() if k != "data"}
    assert posteddates.apply(store, found).changed_meanwhile == 2  # the date is no longer the one read: left
    store.close()


def test_a_date_too_late_to_be_the_one_replaced_is_not_taken(stocked):
    store = _open(stocked, read_only=True)
    redated = (NOW - timedelta(days=3)).date().isoformat()  # a role that new was never given the read's date
    found = posteddates.read(posteddates.find(store), _reader({"R2": redated}))
    assert found.rows[0].verdict == "unknown" and found.rows[0].posted is None
    # a saved plan keeps what the posting said, so judging it again never loses a date to an earlier verdict
    found.rows[0].wrong = (NOW + timedelta(days=60)).isoformat()
    assert posteddates.rejudge(found.rows[0]).posted.startswith(redated)
    found.rows[0].wrong = NOW.isoformat()
    assert posteddates.rejudge(found.rows[0]).verdict == "unknown"
    given = posteddates.give(found, found.rows[0].key, OLD.date().isoformat())
    assert given.verdict == "date" and given.posted.startswith(OLD.date().isoformat())
    with pytest.raises(ValueError):
        posteddates.give(found, "workday:initech.wd1/jobs:R1", "unknown")  # not an affected job
    store.close()


def test_a_closed_job_that_cant_be_read_becomes_unknown():
    row = posteddates.Row("workday:initech.wd1/jobs:R5", "workday", "initech.wd1/jobs", "Initech", "Engineer",
                          "https://initech.wd1.myworkdayjobs.com/jobs/job/Boulder/Engineer_R5", "new", True,
                          NOW.isoformat(), NOW.isoformat())
    assert _reader({"R5": sources.Refused("HTTP 403")}).read(row).verdict == "unknown"
    assert _reader({"R5": sources.Busy("HTTP 429")}).read(row).verdict == "unread"  # passes: another run reads it


def test_a_searched_board_never_dates_a_role_by_the_read_and_old_such_dates_become_unknown(stocked, tmp_path, capsys):
    store = _open(stocked)
    store.sync("workday", "initech.wd1/jobs", [_job("R10"), _job("R11", posted=None)], close_missing=False)
    assert store.find("workday:initech.wd1/jobs:R10")[0].posted == OLD  # the board's own date
    assert store.find("workday:initech.wd1/jobs:R11")[0].posted is None
    # "Posted 3 Days Ago" at a later listing of a role kept without its text: the board's date, though it lands just
    # after the job was first seen
    key = "workday:initech.wd1/jobs:R12"
    listed = _job("R12", posted=None)
    listed.description = ""
    store.sync("workday", "initech.wd1/jobs", [listed], close_missing=False)
    first = datetime.fromisoformat(store.find(key)[1]["first_seen"])
    worded = first + timedelta(minutes=2)
    store.db.execute("UPDATE jobs SET last_seen=? WHERE key=?", ((worded + timedelta(days=3, seconds=20)).isoformat(),
                                                                  key))
    assert store.reset_posted(key, None, worded)
    assert posteddates.stamped(store).boards_own == 1
    store.close()
    saved = tmp_path / "old.json"
    cli.main(["-c", str(stocked), "posted-dates", "--reposts", "--apply", "--save", str(saved)])
    assert "Written: 1 rows" in capsys.readouterr().out
    assert [bool(r.wrong) for r in posteddates.load(saved).rows] == [True]  # the old value, to put back
    store = _open(stocked, read_only=True)
    assert store.find("workday:initech.wd1/jobs:R9")[0].posted is None
    assert store.find("workday:initech.wd1/jobs:R10")[0].posted == OLD
    assert len(posteddates.find(store).rows) == 3  # the first read's rows are the other command's
    store.close()


def test_a_job_kept_by_link_does_not_make_the_first_board_read_a_repost(watchlist):
    store = _open(watchlist)
    store.keep(_job("a", "lever", "globex"), came="link", url="https://jobs.lever.co/globex/a")
    store.sync("lever", "globex", [_job("a", "lever", "globex"), _job("b", "lever", "globex")])
    assert store.find("lever:globex:b")[0].posted == OLD
    store.sync("lever", "globex", [_job("a", "lever", "globex"), _job("c", "lever", "globex")])
    assert store.find("lever:globex:c")[0].posted > NOW  # the board has been read now: the repost rule again
    store.close()


def test_the_command_reads_saves_and_applies_what_it_saved(stocked, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sources, "default_get", lambda source: _detail({"R2": OLD.date().isoformat()}))
    monkeypatch.setattr(posteddates, "GAP", 0)
    saved = tmp_path / "plan.json"
    cli.main(["-c", str(stocked), "posted-dates", "--save", str(saved)])
    assert "Nothing changed" in capsys.readouterr().out
    monkeypatch.setattr(sources, "default_get", lambda source: pytest.fail("--from reads no board"))
    cli.main(["-c", str(stocked), "posted-dates", "--from", str(saved), "--apply", "--format", "json"])
    assert json.loads(capsys.readouterr().out)["applied"] == 3
    store = _open(stocked, read_only=True)
    assert store.find("workday:initech.wd1/jobs:R2")[0].posted.date() == OLD.date()
    assert posteddates.find(store).rows == []
    store.close()


def test_a_proposed_date_is_checked_against_the_postings_own_page(stocked):
    store = _open(stocked, read_only=True)
    found = posteddates.read(posteddates.find(store), _reader({"R2": OLD.date().isoformat()}))
    store.close()

    def page(url):
        if not url.endswith("R2"):
            raise sources.NotFound("HTTP 404")
        data = {"@type": "JobPosting", "datePosted": OLD.date().isoformat()}
        return f'<script type="application/ld+json">{json.dumps(data)}</script>'

    class Robots:
        def allowed(self, url):
            return True

    checks = posteddates.check_pages(posteddates.sample(found.rows, 3), page, Robots(), gap=0)
    assert sorted(c.result for c in checks) == ["gone", "gone", "match"]
