"""A posting found gone once ('may have closed', checking) never stays that way, and is never counted as open meanwhile.

A big careers site's sitemap listing more roles than the cap read: the ones past the cap are still on the board, so they
are neither closed nor left marked. A role a later read of its board still leaves out is confirmed closed ('gone from
its board's listing'); one whose page can't be read once its mark is SETTLE_AFTER old is closed too ('listing gone, page
unreachable'), so nothing reads 'checking' for good. The company view and the Referrals card's details count such a
posting neither as open nor as a good fit, and say how many there are; a job you acted on is listed as before.
The boards, companies and jobs are made up (Initech, Globex)."""

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from jobwatch import closed_notice, company, config, referrals, sources, watch
from jobwatch.config import Board
from jobwatch.models import Job
from jobwatch.store import CONFIRM_AFTER, Store, closed_state

from .conftest import FakeWeb

FIXTURES = Path(__file__).parent / "fixtures"
SITEMAP = (FIXTURES / "sitemap_urls.xml").read_text(encoding="utf-8")
HOST = "careers.example.com"
MAP = f"https://{HOST}/sitemap.xml"
GLOBEX = "careers.globex.example"  # a careers site whose job pages refuse robots (HTTP 403), as some big sites do


@pytest.fixture
def cfg(watchlist):
    return config.load(watchlist)


@pytest.fixture
def store(cfg):
    s = Store(cfg.state)
    yield s
    s.close()


def role(pid, title="Staff Security Engineer", board=GLOBEX, company="Globex"):
    return Job(source="sitemap", company=board, id=pid, title=title, url=f"https://{board}/en/jobs/{pid.lower()}/x/",
               company_name=company, description=f"{title} at {company}.", locations=["Remote"])


def ago(store, key, hours):
    """Make the job's closed mark `hours` old."""
    stamp = (datetime.now(UTC) - timedelta(hours=hours)).isoformat(timespec="microseconds")
    store.db.execute("UPDATE jobs SET closed=? WHERE key=?", (stamp, key))
    store.db.commit()


def state(store, key):
    _, rec = store.find(key)
    return closed_state(rec), store.closed_how(key)


# -- the listing: a cap is not a closing

def test_a_sitemap_past_the_cap_says_which_roles_it_listed_beyond_it():
    jobs = sources.fetch("sitemap", HOST, FakeWeb({MAP: SITEMAP}), wanted=lambda t: False, cap=2)
    assert [j.id for j in jobs] == ["R-100001", "R-100002"]
    assert jobs.also == {f"sitemap:{HOST}:R-100003", f"sitemap:{HOST}:R-100004"}
    whole = sources.fetch("sitemap", HOST, FakeWeb({MAP: SITEMAP}), wanted=lambda t: False)
    assert not hasattr(whole, "also") and len(whole) == 4  # under the cap: the plain list, as before


def test_a_role_listed_past_the_cap_is_never_closed_and_one_marked_reopens(store):
    a, b, c = role("R-1"), role("R-2"), role("R-3")
    store.sync("sitemap", GLOBEX, [a, b, c])
    store.sync("sitemap", GLOBEX, [a])  # a read that stopped at the cap, before listing past it was known: b, c marked
    assert state(store, b.key)[0] == "checking"
    store.sync("sitemap", GLOBEX, sources.Listed([a], [b.key, c.key]))
    assert [state(store, k)[0] for k in (b.key, c.key)] == [None, None]  # still on the board: open again
    store.sync("sitemap", GLOBEX, sources.Listed([a], [c.key]))  # b is gone from the whole listing now
    assert state(store, b.key)[0] == "checking" and state(store, c.key)[0] is None


# -- the second look of a board's listing

def test_a_role_a_later_read_still_leaves_out_is_confirmed_closed_by_the_listing(store):
    a, gone = role("R-1"), role("R-9", "Principal AI Engineer")
    store.sync("sitemap", GLOBEX, [a, gone])
    store.sync("sitemap", GLOBEX, [a])
    store.sync("sitemap", GLOBEX, [a])  # minutes later: not a separate look, so still checking
    assert state(store, gone.key) == ("checking", None)
    ago(store, gone.key, CONFIRM_AFTER.total_seconds() / 3600 + 1)
    store.sync("sitemap", GLOBEX, [a])
    assert state(store, gone.key) == ("closed", "listing")
    store.sync("sitemap", GLOBEX, [a, gone])  # back on the board: open again, and a new mark needs its own two looks
    assert state(store, gone.key) == (None, None)


def test_a_confirmation_keeps_how_it_was_made(store):
    a, gone = role("R-1"), role("R-9")
    store.sync("sitemap", GLOBEX, [a, gone])
    store.sync("sitemap", GLOBEX, [a])
    store.confirm_closed([gone.key], how="page")  # its page said so first
    ago(store, gone.key, 12)
    store.confirm_closed([gone.key], how="page")  # the stamp moved: a new mark, confirmed again
    store.sync("sitemap", GLOBEX, [a])
    assert state(store, gone.key) == ("closed", "page")
    with pytest.raises(ValueError, match="how must be one of"):
        store.confirm_closed([gone.key], how="guess")


def test_a_followed_job_on_a_searched_board_is_still_left_to_its_page(store):
    a, mine = role("R-1"), role("R-5")
    store.sync("sitemap", GLOBEX, [a, mine])
    store.set_status([mine.key], "queued")
    store.sync("sitemap", GLOBEX, [a], spare=watch.FOLLOWED)
    assert state(store, mine.key) == (None, None)  # spared, as before: the daily check of its page decides


# -- the page that can't be read: a bounded wait, then closed with the reason

def refused(url, *args, **kwargs):
    if url.endswith("/robots.txt"):
        return "User-agent: *\nAllow: /\n"
    raise sources.Refused(f"{url}: HTTP 403")


def marked(store, hours, status="shown"):
    a, gone = role("R-1"), role("R-9", "Principal AI Engineer")
    store.sync("sitemap", GLOBEX, [a, gone])
    store.set_status([gone.key], status)
    store.set_closed(gone.key, True)
    ago(store, gone.key, hours)
    return gone


def test_a_mark_whose_page_cant_be_read_settles_as_closed_after_the_bound(store):
    gone = marked(store, hours=24)
    [c] = watch.check_postings(store, get=refused, jobs=[store.find(gone.key)])
    assert c.result == "unknown" and "HTTP 403" in c.detail and state(store, gone.key) == ("checking", None)
    ago(store, gone.key, watch.SETTLE_AFTER.total_seconds() / 3600 + 1)
    [c] = watch.check_postings(store, get=refused, jobs=[store.find(gone.key)])
    assert c.result == "closed" and "can't be read" in c.detail and f"{watch.SETTLE_AFTER.days} days" in c.detail
    assert state(store, gone.key) == ("closed", "unreachable")


def test_a_page_that_cant_be_read_never_closes_a_job_with_no_mark(store):
    a = role("R-1")
    store.sync("sitemap", GLOBEX, [a])
    [c] = watch.check_postings(store, get=refused, jobs=[store.find(a.key)])
    assert c.result == "unknown" and state(store, a.key) == (None, None)  # closed needs a first positive look


def test_the_recheck_keeps_only_positive_evidence_so_it_does_not_settle(store):
    gone = marked(store, hours=24 * 5, status="queued")
    [c] = watch.check_postings(store, get=refused, jobs=[store.find(gone.key)], settle=False)
    assert c.result == "unknown" and state(store, gone.key) == ("checking", None)
    closed_notice.verify(store, [gone.key], get=refused, reopen_unknown=True)
    assert state(store, gone.key) == (None, None)  # notify-closed --recheck reopens what it can't tell, as before


def test_the_daily_check_looks_at_todays_jobs_stuck_checking_on_a_watched_board(store):
    gone = marked(store, hours=30)
    live = lambda url, *a, **k: ("User-agent: *\nAllow: /\n" if url.endswith("robots.txt") else  # noqa: E731
                                 '<script type="application/ld+json">{"@type": "JobPosting", "title": "Principal AI '
                                 'Engineer", "description": "Build agents at Globex."}</script>')
    checks = watch.check_daily(store, get=live, watched=[Board("sitemap", GLOBEX, "Globex")])
    assert [(c.job.key, c.result) for c in checks] == [(gone.key, "reopened")]  # the page is up: open again
    assert state(store, gone.key) == (None, None)
    fresh = marked(store, hours=2)  # found gone only hours ago: the board's next read settles it first
    assert watch.check_daily(store, get=live, watched=[Board("sitemap", GLOBEX, "Globex")]) == []
    assert state(store, fresh.key)[0] == "checking"


def test_an_older_state_file_gains_how_and_reads_its_confirmations_without_one(tmp_path):
    path = tmp_path / "old.db"
    Store(path).close()
    db = sqlite3.connect(path)
    db.execute("DROP TABLE closed_confirmed")
    db.execute("CREATE TABLE closed_confirmed (key TEXT PRIMARY KEY, closed TEXT NOT NULL, confirmed_at TEXT NOT NULL)")
    db.commit()
    db.close()
    ro = Store(path, read_only=True)
    assert ro.closed_how("sitemap:x:1") is None  # no column yet: nothing to say, no error
    ro.close()
    s = Store(path)
    assert "how" in {r["name"] for r in s.db.execute("PRAGMA table_info(closed_confirmed)")}
    s.close()


# -- what counts as open

@pytest.fixture
def globex(store):
    """Globex's careers site: two open roles, two found gone once and not settled, one confirmed closed, and an
    application whose posting was found gone once."""
    jobs = {k: role(pid, title) for k, pid, title in (
        ("open1", "R-1", "Staff Security Engineer"), ("open2", "R-2", "Principal Platform Engineer"),
        ("maybe1", "R-3", "Principal AI Engineer"), ("maybe2", "R-4", "Lead Detection Engineer"),
        ("closed", "R-5", "Senior Cloud Engineer"), ("applied", "R-6", "Staff Automation Engineer"))}
    store.sync("sitemap", GLOBEX, list(jobs.values()))
    store.set_status([jobs["applied"].key], "applied")
    for k in ("maybe1", "maybe2", "closed", "applied"):
        store.set_closed(jobs[k].key, True)
    ago(store, jobs["maybe2"].key, 3)  # the older mark of the two
    store.confirm_closed([jobs["closed"].key], how="listing")
    return jobs


def test_the_company_view_counts_a_posting_that_may_have_closed_apart_from_open_and_lists_it(cfg, store, globex):
    v = company.view(cfg, store, "Globex", every=True)
    listed = {j["key"] for j in v["jobs"]}
    assert listed == {globex[k].key for k in ("open1", "open2", "applied")}  # the application stays, whatever happens
    assert (v["closed_unacted"], v["checking_unacted"], v["checking_passing"]) == (1, 2, 2)
    assert [j["key"] for j in v["may_have_closed"]] == [globex["maybe1"].key, globex["maybe2"].key]  # latest gone first
    assert all(j["closed_state"] == "checking" for j in v["may_have_closed"])
    assert company.search(store, "Globex")[0]["open"] == 2  # the search box's count agrees
    out = company.text(v)
    assert "1 closed posting you never acted on not listed" in out
    assert "2 postings you never acted on may have closed (gone from the board once, checking): not counted as open; " \
           "2 your filters pass:" in out
    assert out.count("posting may have closed") == 3  # the two, and the application's own line


def test_a_confirmed_closing_says_how_it_was_confirmed(cfg, store, globex):
    v = company.view(cfg, store, "Globex", statuses=("shown", "new"))
    closed = next(j for j in v["jobs"] if j["key"] == globex["closed"].key)
    assert closed["closed_how"] == "listing"
    line = company._line(closed)[1]
    assert "posting closed" in line and "(gone from its board's listing)" in line
    assert v["checking_unacted"] == 0 and v["may_have_closed"] == []  # a status list shows every job itself


def test_the_referrals_details_mark_a_posting_that_may_have_closed(cfg, store, globex):
    rows = store.rows([j.key for j in globex.values()])
    d = referrals.job_details(cfg, store, set(rows), rows)
    assert d[globex["maybe1"].key]["checking"] and not d[globex["maybe1"].key]["closed"]
    assert d[globex["maybe1"].key]["closed_day"]
    assert d[globex["closed"].key]["closed"] and not d[globex["closed"].key]["checking"]
    assert not d[globex["open1"].key]["checking"] and d[globex["open1"].key]["closed_day"] is None
    assert d[globex["applied"].key]["checking"]  # the page decides the count from the status: an application counts
