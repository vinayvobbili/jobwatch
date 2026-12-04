#!/usr/bin/env python3
"""Run tests as a run that crosses midnight does: collected on one day, run on the next.

    scripts/cross_midnight.py tests/test_counts.py tests/test_jobpass.py

A test that reads the day when it is imported and compares it with the day the code sees later fails only in such a
run. This one moves the process into a time zone (TZ) where midnight is a few seconds off, collects the tests,
waits for the day to change, then runs them. Python and what it starts follow that zone; the browser may not read
it, so a page test's result here says nothing. Unix only (time.tzset)."""

import argparse
import os
import sys
import time
from datetime import UTC, date, datetime

DAY = 24 * 60 * 60


def zone_before_midnight(now: datetime, lead: int) -> str:
    """A POSIX TZ value in which the local time at `now` (an aware datetime) is `lead` seconds before midnight."""
    utc = now.astimezone(UTC)
    # POSIX offsets are what local time needs added to reach UTC: positive is west of Greenwich
    offset = (utc.hour * 3600 + utc.minute * 60 + utc.second + lead) % DAY
    if offset > DAY // 2:
        offset -= DAY
    sign, offset = "-" if offset < 0 else "+", abs(offset)
    return f"XXX{sign}{offset // 3600:02}:{offset % 3600 // 60:02}:{offset % 60:02}"


def seconds_to_midnight(now: datetime) -> int:
    return DAY - (now.hour * 3600 + now.minute * 60 + now.second)


class WaitForTomorrow:
    """A pytest plugin: once the tests are collected, wait until the day has changed."""

    def __init__(self, collected_on: date):
        self.collected_on = collected_on

    def pytest_collection_finish(self, session):
        import pytest

        if date.today() != self.collected_on:
            raise pytest.UsageError("midnight passed while the tests were collected: give --lead more seconds")
        wait = seconds_to_midnight(datetime.now()) + 1
        print(f"\ncollected on {self.collected_on}; waiting {wait}s for midnight", flush=True)
        time.sleep(wait)
        assert date.today() != self.collected_on


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lead", type=int, default=20, help="seconds left before midnight at the start (default 20)")
    args, pytest_args = parser.parse_known_args(argv)
    if not hasattr(time, "tzset"):
        print("cross_midnight: needs time.tzset (Linux or macOS)", file=sys.stderr)
        return 2
    os.environ["TZ"] = zone_before_midnight(datetime.now(UTC), args.lead)
    time.tzset()
    import pytest

    sys.path.insert(0, os.getcwd())
    return int(pytest.main(pytest_args, plugins=[WaitForTomorrow(date.today())]))


if __name__ == "__main__":
    sys.exit(main())
