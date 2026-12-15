"""scripts/clock_ahead.py moves the clock the asked days ahead for the tests it runs."""

from datetime import datetime, timedelta

from scripts import clock_ahead


def test_the_target_is_the_asked_days_ahead():
    now = datetime(2026, 3, 5, 12)
    assert clock_ahead.target(now, 120) == now + timedelta(days=120)
