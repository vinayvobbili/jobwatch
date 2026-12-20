"""Your own calendar's busy times, for "Suggest times" and the clash warning (slots.py). Optional: without it those use
jobwatch's own interview rounds alone.

The calendar is a private iCal address (Google Calendar's "Secret address in iCal format", iCloud's public calendar
link, Outlook's published ICS link) or a .ics file on this computer. That address is a secret: anyone holding it reads
your calendar. So it is read from the macOS Keychain item KEYCHAIN, else from the environment variable ENV (other
systems), and never from the watchlist; it is never logged, shown, saved, put in an error message or sent to a model.
Put it there once:

    security add-generic-password -s jobwatch-calendar -a "$USER" -w     (it asks for the address)

Only the busy times come out of here, never an event's title, place or people. A free ("transparent") or cancelled
event doesn't count; an all-day event counts only when it is marked busy (an out-of-office day). Repeating events
and time zones are the `icalendar` and `recurring-ical-events` packages' work (`pip install 'jobwatch[calendar]'`);
an event with no zone is on this computer's clock.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

KEYCHAIN = "jobwatch-calendar"
ENV = "JOBWATCH_CALENDAR_ICS"
TIMEOUT = 15        # seconds to wait for the calendar
KEEP = 600          # seconds a read calendar is kept in memory (never on disk)
MOST_BYTES = 20_000_000

_kept: dict[str, tuple[float, bytes]] = {}
_lock = threading.Lock()


class CalendarError(Exception):
    """The calendar couldn't be read; the message never holds its address."""


def address() -> str:
    """The calendar's address (Keychain first, then ENV); "" when none is set. Never log or show it."""
    if sys.platform == "darwin":
        try:
            done = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN, "-w"],
                                  capture_output=True, text=True, timeout=30)
            if done.returncode == 0 and done.stdout.strip():
                return done.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return os.environ.get(ENV, "").strip()


def installed() -> bool:
    try:
        import icalendar  # noqa: F401
        import recurring_ical_events  # noqa: F401
    except ImportError:
        return False
    return True


def _fetch(where: str) -> bytes:
    """The calendar's bytes: a local file, or an http(s)/webcal address (kept KEEP seconds in memory)."""
    if where.startswith("webcal://"):
        where = "https://" + where[len("webcal://"):]
    if not where.startswith(("https://", "http://")):
        try:
            return Path(where).expanduser().read_bytes()[:MOST_BYTES]
        except OSError:
            raise CalendarError("the calendar file can't be read") from None
    with _lock:
        hit = _kept.get(where)
        if hit and time.monotonic() - hit[0] < KEEP:
            return hit[1]
    try:
        req = urllib.request.Request(where, headers={"User-Agent": "jobwatch"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = r.read(MOST_BYTES)
    except Exception as e:
        raise CalendarError(f"your calendar didn't answer ({type(e).__name__})") from None
    with _lock:
        _kept[where] = (time.monotonic(), data)
    return data


def _aware(value) -> datetime:
    """A start or end as an aware datetime: a date is that day's midnight here, a floating time this computer's."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.astimezone()
    return datetime.combine(value, datetime.min.time()).astimezone()


def parse(data: bytes, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """The busy spans between start and end in an iCalendar file, repeating events expanded, soonest first."""
    if not installed():
        raise CalendarError("reading a calendar needs `pip install 'jobwatch[calendar]'`")
    import icalendar
    import recurring_ical_events
    try:
        cal = icalendar.Calendar.from_ical(data)
        events = recurring_ical_events.of(cal).between(start, end)
    except Exception as e:
        raise CalendarError(f"the calendar couldn't be read as iCal ({type(e).__name__})") from None
    out = []
    for ev in events:
        if str(ev.get("STATUS", "")).upper() == "CANCELLED":
            continue
        raw_start = ev.get("DTSTART")
        if raw_start is None:
            continue
        s = raw_start.dt
        all_day = isinstance(s, date) and not isinstance(s, datetime)
        transp = str(ev.get("TRANSP", "TRANSPARENT" if all_day else "OPAQUE")).upper()
        if transp == "TRANSPARENT":
            continue
        e = ev.get("DTEND").dt if ev.get("DTEND") is not None else \
            (s + (ev.get("DURATION").dt if ev.get("DURATION") is not None else timedelta(days=1 if all_day else 0)))
        a, b = _aware(s), _aware(e)
        if b > a and b > start and a < end:
            out.append((a, b))
    return sorted(out)


def busy(start: datetime, end: datetime, where: str | None = None) -> list[tuple[datetime, datetime]]:
    """Your calendar's busy spans between start and end; [] when no calendar is set. CalendarError when it is set
    and can't be read."""
    where = address() if where is None else where
    if not where:
        return []
    return parse(_fetch(where), start, end)
