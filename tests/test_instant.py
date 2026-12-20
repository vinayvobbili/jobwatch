"""The high-fit notice (instant.py, `notify:`): on the score, one per job, grouped, held through quiet hours, never for
old jobs, rescored ones or jobs acted on. The notification itself is faked."""

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from jobwatch import instant
from jobwatch.config import ConfigError

NOON = datetime(2031, 3, 4, 12, 0).astimezone()


@pytest.fixture
def setup(tmp_path):
    shown: list[tuple] = []
    cfg = SimpleNamespace(notify=instant.Notify())
    store = SimpleNamespace(path=str(tmp_path / "state.db"), find=lambda key: (None, {"status": "new"}))
    instant.flush(cfg, store, NOON - timedelta(hours=3))  # the page started with the alert on
    return cfg, store, shown


def job(key: str, fit: int, before=None, status="new", seen=NOON - timedelta(hours=1), shown=True) -> dict:
    return {"key": key, "title": f"Platform Engineer {key}", "company": "Globex", "url": f"https://example.com/{key}",
            "fit": {"score": fit}, "before": before, "rec": {"status": status, "first_seen": seen.isoformat()},
            "shown": shown}


def test_a_new_high_fit_job_is_named_once_and_never_again(setup):
    cfg, store, shown = setup
    assert instant.scored(cfg, store, [job("a", 91), job("b", 70)], NOON, lambda *a: shown.append(a)) == 1
    assert shown == [("jobwatch: a 91 fit just came in", "Platform Engineer a, Globex", "https://example.com/a")]
    later = NOON + timedelta(hours=2)
    assert instant.scored(cfg, store, [job("a", 93)], later, lambda *a: shown.append(a)) == 0


def test_what_lands_within_the_gap_comes_as_one_notice(setup):
    cfg, store, shown = setup
    show = lambda *a: shown.append(a)  # noqa: E731
    instant.scored(cfg, store, [job("a", 90)], NOON, show)
    instant.scored(cfg, store, [job("b", 88)], NOON + timedelta(minutes=5), show)
    instant.scored(cfg, store, [job("c", 95)], NOON + timedelta(minutes=6), show)
    assert len(shown) == 1
    assert instant.flush(cfg, store, NOON + timedelta(minutes=25), show, still=lambda k: True) == 2
    title, body, _ = shown[1]
    assert title == "jobwatch: 2 high-fit jobs just came in" and body.splitlines()[0].endswith("(95)")


def test_quiet_hours_hold_the_notice_until_they_end(setup):
    cfg, store, shown = setup
    show = lambda *a: shown.append(a)  # noqa: E731
    night = NOON.replace(hour=23)
    instant.scored(cfg, store, [job("a", 90, seen=night - timedelta(hours=1))], night, show)
    assert shown == []
    assert instant.flush(cfg, store, night + timedelta(hours=8), show, still=lambda k: True) == 1


def test_no_notice_for_a_rescore_an_old_job_one_acted_on_or_one_your_filters_hide(setup):
    cfg, store, shown = setup
    show = lambda *a: shown.append(a)  # noqa: E731
    found = [job("rescored", 92, before={"score": 88}), job("old", 92, seen=NOON - timedelta(days=5)),
             job("queued", 92, status="queued"), job("applied", 92, status="applied"),
             job("skipped", 92, status="skipped"), job("hidden", 92, shown=False)]
    assert instant.scored(cfg, store, found, NOON, show) == 0 and shown == []


def test_turning_it_on_brings_no_jobs_from_before(setup):
    cfg, store, shown = setup
    show = lambda *a: shown.append(a)  # noqa: E731
    before_on = NOON - timedelta(hours=4)  # seen before the page first looked with the alert on
    assert instant.scored(cfg, store, [job("earlier", 92, seen=before_on)], NOON, show) == 0


def test_a_job_closed_or_queued_while_it_waited_is_dropped(setup):
    cfg, store, shown = setup
    show = lambda *a: shown.append(a)  # noqa: E731
    night = NOON.replace(hour=23)
    instant.scored(cfg, store, [job("a", 90, seen=night - timedelta(hours=1))], night, show)
    assert instant.flush(cfg, store, night + timedelta(hours=8), show, still=lambda k: False) == 0
    assert shown == [] and instant.load(store)["pending"] == []


def test_the_setting_is_checked(tmp_path):
    assert instant.parse(None, tmp_path) == instant.Notify(85, "22:00-07:00")
    assert instant.parse({"fit_at": 0}, tmp_path).fit_at == 0
    assert instant.parse({"quiet": ""}, tmp_path).quiet == ""
    with pytest.raises(ConfigError, match="quiet"):
        instant.parse({"quiet": "late"}, tmp_path)
    with pytest.raises(ConfigError, match="fit_at"):
        instant.parse({"fit_at": 101}, tmp_path)
    assert instant.quiet_now("22:00-07:00", NOON.replace(hour=6)) and not instant.quiet_now("22:00-07:00", NOON)
