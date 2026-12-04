"""Tests that name days keep passing when a run crosses midnight: conftest's held_day, and the script that runs tests
the way such a run does (scripts/cross_midnight.py)."""

import os
import subprocess
import sys
import time
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts import cross_midnight

from .conftest import TODAY

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("clock", [(0, 0, 0), (11, 59, 40), (12, 0, 0), (23, 59, 59)])
def test_the_zone_puts_midnight_the_asked_seconds_ahead(clock):
    now = datetime(2026, 3, 5, *clock, tzinfo=UTC)
    zone = cross_midnight.zone_before_midnight(now, 20)
    sign, (h, m, s) = zone[3], (int(x) for x in zone[4:].split(":"))
    west = timedelta(hours=h, minutes=m, seconds=s) * (1 if sign == "+" else -1)  # POSIX: positive is west
    assert abs(west) <= timedelta(hours=12)
    assert cross_midnight.seconds_to_midnight(now.astimezone(timezone(-west))) == 20


def test_the_held_day_is_noon_of_the_day_the_tests_were_collected(held_day):
    assert date.today() == TODAY and datetime.now().hour == 12


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="needs time.tzset")
def test_a_run_across_midnight_breaks_a_day_read_at_import_unless_the_day_is_held(tmp_path):
    (tmp_path / "conftest.py").write_text("from tests.conftest import held_day  # noqa\n")
    (tmp_path / "test_days.py").write_text(
        "from datetime import date\n"
        "from tests.conftest import TODAY\n"
        "AT_IMPORT = date.today()\n"
        "def test_unheld():\n    assert date.today() == AT_IMPORT\n"
        "def test_held(held_day):\n    assert date.today() == TODAY == AT_IMPORT\n")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "cross_midnight.py"), "--lead", "8", "-q",
                        "-p", "no:cacheprovider", "--rootdir", str(tmp_path), str(tmp_path / "test_days.py")],
                       cwd=ROOT, capture_output=True, text=True, timeout=120,
                       env={**os.environ, "PYTHONPATH": str(ROOT)})
    assert "FAILED" in r.stdout and "test_unheld" in r.stdout, r.stdout + r.stderr
    assert "1 failed, 1 passed" in r.stdout, r.stdout + r.stderr
