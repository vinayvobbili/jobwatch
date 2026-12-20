"""Suggest times and clashes (slots.py) over jobwatch's own rounds and a made-up private calendar (calfeed.py):
repeating events, time zones, free and cancelled events, and the calendar's address never in an error."""

import os
import time
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from jobwatch import calfeed, slots
from jobwatch.models import Job
from jobwatch.store import Store

pytest.importorskip("recurring_ical_events")

HERE = ZoneInfo("America/New_York")
NOW = datetime(2031, 3, 3, 8, 0, tzinfo=HERE)  # a Monday morning
CAL = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Made up//EN
BEGIN:VEVENT
UID:standup@example.com
DTSTART;TZID=America/Los_Angeles:20310101T070000
DTEND;TZID=America/Los_Angeles:20310101T073000
RRULE:FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR
SUMMARY:Team standup
END:VEVENT
BEGIN:VEVENT
UID:dentist@example.com
DTSTART:20310305T190000Z
DTEND:20310305T200000Z
SUMMARY:Dentist
END:VEVENT
BEGIN:VEVENT
UID:free@example.com
DTSTART:20310304T140000Z
DTEND:20310304T220000Z
TRANSP:TRANSPARENT
SUMMARY:Focus (free)
END:VEVENT
BEGIN:VEVENT
UID:gone@example.com
DTSTART:20310306T140000Z
DTEND:20310306T150000Z
STATUS:CANCELLED
SUMMARY:Cancelled
END:VEVENT
BEGIN:VEVENT
UID:off@example.com
DTSTART;VALUE=DATE:20310307
DTEND;VALUE=DATE:20310308
TRANSP:OPAQUE
SUMMARY:Day off
END:VEVENT
END:VCALENDAR
"""


def test_a_calendar_gives_busy_times_only_with_repeats_and_zones(tmp_path):
    path = tmp_path / "made-up.ics"
    path.write_bytes(CAL)
    got = calfeed.busy(NOW, NOW + timedelta(days=6), where=str(path))
    standups = [a for a, b in got if (b - a) == timedelta(minutes=30)]
    assert len(standups) == 5 and all(a.astimezone(HERE).hour == 10 for a in standups)  # 7 AM Pacific is 10 Eastern
    assert any(a.astimezone(HERE) == datetime(2031, 3, 5, 14, 0, tzinfo=HERE) for a, _ in got)  # the dentist
    assert not any(a.astimezone(HERE).date() == date(2031, 3, 4) and a.astimezone(HERE).hour == 9 for a, _ in got)
    assert not any(a.astimezone(HERE).date() == date(2031, 3, 6) and a.astimezone(HERE).hour == 9 for a, _ in got)
    assert any((b - a) == timedelta(days=1) for a, b in got)  # the busy day off


def test_an_unreadable_calendar_says_so_without_its_address():
    secret = "https://calendar.example.com/private-abc123/basic.ics"
    with pytest.raises(calfeed.CalendarError) as e:  # no network in tests: it doesn't answer
        calfeed.busy(NOW, NOW + timedelta(days=1), where=secret)
    assert "abc123" not in str(e.value) and "example.com" not in str(e.value)


def _cfg():
    return SimpleNamespace(calendar=SimpleNamespace(hours="09:00-17:00"))


@pytest.fixture
def eastern():
    """This computer's clock in New York: working hours are on it."""
    before = os.environ.get("TZ")
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    yield
    if before is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = before
    time.tzset()


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="needs time.tzset")
def test_free_times_avoid_busy_spans_and_fit_both_zones(monkeypatch, eastern):
    panel = slots.Busy(datetime(2031, 3, 4, 9, 0, tzinfo=HERE), datetime(2031, 3, 4, 12, 0, tzinfo=HERE),
                       "Initech · Panel")
    monkeypatch.setattr(slots, "round_busy", lambda store, now: [panel])
    busy = [(datetime(2031, 3, 5, 13, 0, tzinfo=HERE), datetime(2031, 3, 5, 17, 0, tzinfo=HERE))]
    got = slots.suggest(_cfg(), None, "", "PT", 60, NOW.astimezone(HERE), read=lambda a, b: busy)
    starts = [datetime.fromisoformat(t["start"]).astimezone(HERE) for t in got["times"]]
    assert starts and all(s.date() > NOW.date() and s.weekday() < 5 for s in starts)
    assert all(s.hour >= 12 for s in starts)  # 9 AM Pacific is noon here: nothing earlier
    assert not any(s.date() == date(2031, 3, 4) and s.hour < 12 for s in starts)  # the panel and its buffer
    assert not any(s.date() == date(2031, 3, 5) and s.hour >= 12 for s in starts)  # the calendar's afternoon
    assert len({s.date() for s in starts}) >= 3  # spread over days
    assert "PST" in got["text"] or "PDT" in got["text"]
    assert "for me" in got["text"] and got["calendar"] == "read"


def test_an_unknown_zone_is_said():
    with pytest.raises(ValueError, match="time zone"):
        slots.zone("Mars/Olympus")


def test_a_round_set_on_another_rounds_time_or_a_busy_calendar_time_clashes(tmp_path):
    store = Store(tmp_path / "state.db")
    jobs = [Job(source="lever", company="initech", id=i, title=f"Engineer {i}", url="", description="")
            for i in ("one", "two")]
    store.sync("lever", "initech", jobs)
    keys = [j.key for j in jobs]
    store.set_status(keys, "interviewing")
    day = (date.today() + timedelta(days=3)).isoformat()
    store.add_round(keys[0], kind="technical", day=day, time="14:00", length="60")
    store.add_round(keys[1], kind="panel", day=day, time="14:30", length="60")
    got = slots.clashes(_cfg(), store, keys[1], read=lambda a, b: [])
    assert len(got) == 1 and "Tech interview" in got[0]["with"] and got[0]["round"] == "Panel / onsite loop"
    # the same meeting on your own calendar is that round, not a clash; another busy time is one
    at = datetime.fromisoformat(f"{day}T14:30").astimezone()
    same = lambda a, b: [(at, at + timedelta(hours=1))]  # noqa: E731
    assert len(slots.clashes(_cfg(), store, keys[1], read=same)) == 1
    other = lambda a, b: [(at + timedelta(minutes=30), at + timedelta(hours=2))]  # noqa: E731
    assert [c["with"] for c in slots.clashes(_cfg(), store, keys[1], read=other)][-1] == "your calendar"
    store.close()
