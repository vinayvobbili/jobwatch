"""Interview times to offer, and clashes: "Suggest times" on an application's rounds, the MCP tool suggest_times, and
the warning when a round is set at a time something else holds.

What counts as busy: every upcoming interview round of your open applications (their stored rounds and the meetings
their next steps name, timeline.py), out of the box, and your own calendar's busy times when you set one up
(calfeed.py; only the times, never what the events are). Free times are on weekdays inside your working hours
(`calendar.hours`, default 09:00-17:00, this computer's clock) and, when the recruiter's time zone is given, inside
theirs too, with BUFFER minutes kept clear around each busy span, from tomorrow on. They are spread over different
days, a morning and an afternoon where it can, and said in the recruiter's zone with yours beside it.

The answer is text for a reply you send yourself: nothing here sends, books or accepts anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import calfeed, ics, rounds, timeline
from .store import ENDED

BUFFER = timedelta(minutes=15)  # kept clear before and after anything busy
STEP = timedelta(minutes=30)    # free times start on the hour or the half hour
DAYS = 7                        # calendar days looked at, from tomorrow
OFFER = 6                       # times offered
PER_DAY = 2                     # at most this many on one day
HOURS = "09:00-17:00"
HOLIDAYS = {(1, 1), (7, 4), (12, 25)}  # (month, day) never offered: offices are shut on these wherever they are


@dataclass(frozen=True)
class Busy:
    start: datetime
    end: datetime
    what: str        # "Initech · Tech interview", or "your calendar" (never an event's own title)
    key: str = ""    # the application's job key, for a round
    round_id: int | None = None


def zone(name: str | None):
    """The recruiter's time zone from an IANA name ("America/Chicago") or an abbreviation (ET, PT, CST); None for
    none given. ValueError for one not known."""
    name = (name or "").strip()
    if not name:
        return None
    if name.upper() in ics.ZONES:
        return ics._zone(name.upper())
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"unknown time zone {name!r}: use a name like America/Chicago, or ET, CT, MT, PT") from None


def hours(setting: str | None) -> tuple[time, time]:
    a, _, b = (setting or HOURS).partition("-")
    try:
        start, end = time.fromisoformat(a.strip()), time.fromisoformat(b.strip())
    except ValueError:
        raise ValueError(f"calendar.hours is two times like \"09:00-17:00\", got {setting!r}") from None
    if end <= start:
        raise ValueError(f"calendar.hours ends after it starts, got {setting!r}")
    return start, end


def _local(day: str, clock: str) -> datetime:
    return datetime.combine(date.fromisoformat(day), time.fromisoformat(clock)).astimezone()


def round_busy(store, now: datetime) -> list[Busy]:
    """The upcoming timed rounds of every open application."""
    rows = [(j, r) for j, r in store.applications() if r.get("status") not in ENDED]
    out = []
    for job, tl in zip((j for j, _ in rows), timeline.timelines(store, rows).values(), strict=True):
        for item in tl["items"]:
            if item["state"] not in ("next", "scheduled") or not item.get("day") or not item.get("time"):
                continue
            start = _local(item["day"], item["time"])
            end = start + timedelta(minutes=item.get("length") or rounds.default_length(item.get("kind")))
            if end > now:
                what = f"{job.display_company} · {item.get('label') or 'Interview'}"
                out.append(Busy(start, end, what, job.key, item.get("id")))
    return out


def everything_busy(store, now: datetime, until: datetime, read=calfeed.busy) -> tuple[list[Busy], str]:
    """(busy spans, what the calendar said): "" when it was read or none is set, else why it wasn't (plain words)."""
    found = round_busy(store, now)
    try:
        found += [Busy(a, b, "your calendar") for a, b in read(now, until)]
        said = ""
    except calfeed.CalendarError as e:
        said = str(e)
    return sorted(found, key=lambda b: b.start), said


def overlaps(a_start: datetime, a_end: datetime, b: Busy, buffer: timedelta = timedelta(0)) -> bool:
    return a_start < b.end + buffer and b.start - buffer < a_end


def free(busy: list[Busy], now: datetime, length: int, mine: tuple[time, time], theirs=None,
         days: int = DAYS) -> list[tuple[datetime, datetime]]:
    """Every free start (on STEP) of `length` minutes on weekdays from tomorrow, inside your hours and, with
    `theirs` (a zone), inside 09:00-17:00 there too, clear of busy by BUFFER."""
    out, span = [], timedelta(minutes=length)
    first = now.astimezone().date() + timedelta(days=1)
    for n in range(days):
        day = first + timedelta(days=n)
        if day.weekday() >= 5 or (day.month, day.day) in HOLIDAYS:
            continue
        at = datetime.combine(day, mine[0]).astimezone()
        stop = datetime.combine(day, mine[1]).astimezone()
        while at + span <= stop:
            there = at.astimezone(theirs) if theirs else None
            fits_them = not there or (time(9) <= there.time() and (there + span).time() <= time(17)
                                      and (there + span).date() == there.date() and there.weekday() < 5)
            if fits_them and not any(overlaps(at, at + span, b, BUFFER) for b in busy):
                out.append((at, at + span))
            at += STEP
    return out


def spread(found: list[tuple[datetime, datetime]], most: int = OFFER) -> list[tuple[datetime, datetime]]:
    """A few of the free times over as many days as can be, a morning and an afternoon each, soonest first."""
    by_day: dict[date, list] = {}
    for f in found:
        by_day.setdefault(f[0].date(), []).append(f)
    firsts, seconds = [], []
    for n, times in enumerate(by_day.values()):
        morning = [t for t in times if t[0].hour < 12]
        afternoon = [t for t in times if t[0].hour >= 12]
        picks = morning[:1] + afternoon[:1] if morning and afternoon else [times[0], times[len(times) // 2]]
        if n % 2 and morning and afternoon:
            picks.reverse()  # every other day leads with its afternoon, so the offer isn't all 9 AMs
        picks = list(dict.fromkeys(picks))[:PER_DAY]
        firsts.append(picks[0])
        seconds += picks[1:]
    return sorted((firsts + seconds)[:most])


def _say(at: datetime, end: datetime, where) -> str:
    """ "Tue 1/6, 10:00-10:30 AM CST" """
    a, b = at.astimezone(where), end.astimezone(where)
    clock = lambda d: d.strftime("%I:%M").lstrip("0")  # noqa: E731
    ap = a.strftime("%p")
    span = f"{clock(a)}-{clock(b)} {ap}" if ap == b.strftime("%p") else f"{clock(a)} {ap}-{clock(b)} {b.strftime('%p')}"
    return f"{a.strftime('%a')} {a.month}/{a.day}, {span} {a.strftime('%Z')}"


def text(times: list[tuple[datetime, datetime]], theirs=None) -> str:
    """The lines for a reply: each time in the recruiter's zone, yours after it when it differs."""
    if not times:
        return ""
    here = times[0][0].astimezone().tzinfo
    lines = []
    for a, b in times:
        line = _say(a, b, theirs or here)
        if theirs and a.astimezone(theirs).utcoffset() != a.astimezone().utcoffset():
            line += f" ({_say(a, b, here).split(', ', 1)[1]} for me)"
        lines.append(f"- {line}")
    return "Here are a few times that work for me:\n" + "\n".join(lines) + \
        "\nIf none of these suit, I'm happy to work around your schedule."


def suggest(cfg, store, key: str = "", their_zone: str = "", length: int | None = None, now: datetime | None = None,
            read=calfeed.busy) -> dict:
    """{times: [{start, end, said}], text, zone, length, calendar (read, none or why it wasn't), busy (how many busy
    spans were avoided)}: free times for the next round of the application `key` (its length, else `length`, else
    60 minutes)."""
    now = now or datetime.now().astimezone()
    theirs = zone(their_zone)
    if not length and key:
        job, rec = store.find(key)
        nxt = timeline.for_job(store, job, rec)["next"]
        length = (nxt or {}).get("length") or rounds.length_of(rec) or \
            rounds.default_length((nxt or {}).get("kind") or rec.get("round"))
    length = length or rounds.DEFAULT_LENGTH
    until = now + timedelta(days=DAYS + 2)
    busy, said = everything_busy(store, now, until, read)
    picked = spread(free(busy, now, length, hours(cfg.calendar.hours), theirs))
    has_cal = bool(calfeed.address()) if read is calfeed.busy else True
    return {"times": [{"start": a.isoformat(), "end": b.isoformat(), "said": _say(a, b, theirs or a.tzinfo)}
                      for a, b in picked],
            "text": text(picked, theirs), "zone": str(theirs or "") or "", "length": length,
            "calendar": said or ("read" if has_cal else "none"), "busy": len(busy)}


def clashes(cfg, store, key: str, now: datetime | None = None, read=calfeed.busy) -> list[dict]:
    """The application's upcoming timed rounds that overlap something else: another application's round, or a busy
    time on your calendar (one at exactly the round's time is that round, put on your calendar). Each is {round,
    day, time, with, said}; [] when none. A calendar that can't be read leaves only the rounds to check against."""
    now = now or datetime.now().astimezone()
    mine = [b for b in round_busy(store, now) if b.key == key]
    if not mine:
        return []
    until = max(b.end for b in mine) + timedelta(days=1)
    busy, _ = everything_busy(store, now, until, read)
    out = []
    for m in mine:
        for b in busy:
            if b.key == key and (b.round_id == m.round_id and b.start == m.start):
                continue
            if b.what == "your calendar" and (b.start, b.end) == (m.start, m.end):
                continue
            if overlaps(m.start, m.end, b):
                out.append({"round": m.what.split(" · ", 1)[-1], "day": m.start.date().isoformat(),
                            "time": m.start.strftime("%H:%M"), "with": b.what,
                            "said": f"{m.what.split(' · ', 1)[-1]} on {_say(m.start, m.end, m.start.tzinfo)} "
                                    f"overlaps {b.what} ({_say(b.start, b.end, m.start.tzinfo)})"})
    return out
