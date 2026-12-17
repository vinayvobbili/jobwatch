"""fitorder.py: who goes first among jobs with the same fit score (must-haves, pay, people, newest). Made-up data."""

from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import config, watch
from jobwatch.fitorder import REACHES_FLOOR, REACHES_TARGET, UNDER, UNKNOWN, Tiebreak
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.watch import Entry, _ranker


@pytest.fixture
def cfg(watchlist):
    watchlist.write_text(watchlist.read_text() + "pay: {floor: 120000, target: 160000}\n")
    return config.load(watchlist)


def entry(n, score=100, met=5, low=None, high=None, people=0, days=2, relevance=1.0):
    job = Job("lever", "initech", str(n), f"Platform Engineer {n}", f"https://example.com/{n}", company_name="Initech",
              salary_min=low, salary_max=high, posted=datetime.now(UTC) - timedelta(days=days))
    fit = {"score": score, "must_haves_met": met, "must_haves_total": 6}
    return Entry(job, {"status": "new"}, relevance, [], fit=fit, contacts=[{"name": f"P{i}"} for i in range(people)])


def order(cfg, *entries):
    return [e.job.id for e in sorted(entries, key=_ranker(cfg))]


def test_the_score_still_leads(cfg):
    assert order(cfg, entry(1, score=99, met=6, people=3), entry(2, score=100, met=1)) == ["2", "1"]


def test_equal_scores_go_by_must_haves_then_pay_then_people_then_newest(cfg):
    assert order(cfg, entry(1, met=4), entry(2, met=6), entry(3, met=5)) == ["2", "3", "1"]
    # the same must-haves: pay against your floor and target (the top of the range)
    pay = order(cfg, entry(1, low=80_000, high=110_000), entry(2), entry(3, low=120_000, high=130_000),
                entry(4, low=150_000, high=170_000))
    assert pay == ["4", "3", "2", "1"]
    assert order(cfg, entry(1), entry(2, people=2), entry(3, people=1)) == ["2", "3", "1"]
    assert order(cfg, entry(1, days=5), entry(2, days=1), entry(3, days=3)) == ["2", "3", "1"]


def test_each_rule_only_counts_when_the_ones_before_it_tie(cfg):
    best = entry(1, met=6, low=80_000, high=100_000, days=6)  # most must-haves, pay under the floor, oldest
    rest = [entry(2, met=5, low=150_000, high=170_000, people=3, days=1)]
    assert order(cfg, *rest, best) == ["1", "2"]


def test_a_job_with_no_score_keeps_the_older_order_below_every_scored_one(cfg):
    plain = entry(1, relevance=1.0)
    plain.fit = None
    keen = entry(2, relevance=3.0)
    keen.fit = None
    assert order(cfg, plain, keen, entry(3, score=10)) == ["3", "2", "1"]


def test_pay_tiers(cfg, watchlist):
    tie = Tiebreak.of(cfg)
    jobs = (entry(1), entry(2, low=1, high=90_000), entry(3, low=120_000, high=140_000),
            entry(4, low=170_000, high=190_000))
    assert [tie.tier(e) for e in jobs] == [UNKNOWN, UNDER, REACHES_FLOOR, REACHES_TARGET]
    assert Tiebreak().tier(entry(5, low=170_000, high=190_000)) == UNKNOWN  # none of your numbers: nothing to compare
    watchlist.write_text(watchlist.read_text().replace("pay: {floor: 120000, target: 160000}", "pay: {target: 160000}"))
    only_target = Tiebreak.of(config.load(watchlist))
    assert only_target.tier(entry(6, high=140_000)) == UNDER
    assert only_target.tier(entry(7, high=160_000)) == REACHES_TARGET


def test_the_digest_orders_tied_scores_by_must_haves(watchlist, web, tmp_path):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    cfg.age_decay = config.AgeDecay(per_day=0)  # the postings' own ages would otherwise break the tie
    cfg.resume = tmp_path / "cv.pdf"
    cfg.resume.write_bytes(b"resume")
    keys = [e.job.key for e in watch.build_digest(cfg, store).entries][:3]
    for key, met in zip(keys, (2, 6, 4), strict=True):
        store.save_score(key, watch.resume_id(cfg.resume),
                         {"score": 100, "must_haves_met": met, "must_haves_total": 6, "gaps": [], "summary": ""})
    assert [e.job.key for e in watch.build_digest(cfg, store).entries][:3] == [keys[1], keys[2], keys[0]]
    store.close()
