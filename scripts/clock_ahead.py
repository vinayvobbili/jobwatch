#!/usr/bin/env python3
"""Run tests with the clock moved ahead, to find tests whose fixed dates rot as the calendar moves.

    scripts/clock_ahead.py --days 120 tests/test_ics.py

A test that names a fixed date ("Thu 10/15", 2026-11-03) while the code under test reads the real clock passes today
and fails once the date is far enough behind. This moves the whole process (and what it imports) ahead by --days
(default 120), then runs pytest in that process (no xdist: workers would not share the moved clock). A test that fails
here and passes with --days 0 has a date that follows no clock: make it relative to today or use held_day.
Not everything that fails is rot: file times, a browser page and node keep the real clock, so a test that compares
them with the moved one fails here for that reason alone (skip the *browser* tests)."""

import argparse
import sys
from datetime import datetime, timedelta


def target(now: datetime, days: int) -> datetime:
    return now + timedelta(days=days)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=120, help="days to move the clock ahead (default 120)")
    args, pytest_args = parser.parse_known_args(argv)
    import pytest
    import time_machine  # the dev extra

    with time_machine.travel(target(datetime.now().astimezone(), args.days), tick=True):
        return int(pytest.main(["-p", "no:xdist", "-p", "no:cacheprovider", *pytest_args]))


if __name__ == "__main__":
    sys.exit(main())
