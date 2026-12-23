"""The morning brief: what Today's Play button reads aloud, about 45 seconds of what matters, written by template from
jobwatch's own data (no model, nothing sent anywhere): the interviews coming up, the follow-ups due and the best new
matches. It reads the same applications, rounds and filtered, ranked jobs the page does and changes nothing.

Pay is never said. Notes and next-step words are never read either: a meeting is its company, its round and its time,
and every sentence goes through no_pay(), so a figure in a job's title stays on the screen it was posted on.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from . import interviews, report
from .config import Config
from .store import Store
from .watch import build_digest, quiet_applications

LOOK_DAYS = 7                      # days on the brief looks for interviews
NEW_FOR = timedelta(hours=24)      # a match first seen in this long is "new"
MEETINGS = 3                       # most meetings of today it reads out
NAMED = 3                          # most companies it names for follow-ups
JOBS = 3                           # most jobs it reads out
WORDS = 125                        # about 45 seconds at an easy pace: past this, the least needed lines go
TITLE_WORDS = 9                    # a longer job title is cut at its first separator

# a round's label (rounds.py) as it is said
SPOKEN_ROUNDS = {
    "Recruiter screen": "a recruiter screen",
    "Coding assignment": "a coding assignment",
    "Hiring manager": "a hiring manager interview",
    "Tech interview": "a tech interview",
    "System design": "a system design interview",
    "Panel / onsite loop": "a panel loop",
    "VP / exec round": "an executive round",
    "HR round": "an HR round",
    "Informal chat": "an informal chat",
    "Offer call": "an offer call",
}
CLOSERS = ("That's your brief. You've got this!", "That's your brief. One good step at a time!",
           "That's your brief. Go have a good one!", "That's your brief. I'm cheering for you!")

# -- pay is never said ----------------------------------------------------------------------------------------------

_NUM = r"\d(?:[\d.,]*\d)?"
_SCALE = r"(?:\s?(?:[kKmM]\b|(?:[Tt]housand|[Mm]illion)\b))?"
_CODE = r"(?:USD|CAD|AUD|NZD|GBP|EUR|CHF|INR|SGD|HKD|JPY)"
_SIGN = rf"(?:(?:US|CA|AU|NZ|HK|S|A|C)?\$|[£€¥₹]|\b{_CODE}\b)"
_AFTER = rf"(?:\s?(?:{_CODE}\b|[Dd]ollars\b|[Ee]uros\b|[Pp]ounds\b|[£€¥₹]))"
_AMOUNT = (rf"(?:{_SIGN}\s?{_NUM}{_SCALE}{_AFTER}?|\b{_NUM}{_SCALE}{_AFTER}|\b\d+(?:\.\d+)?\s?[kK]\b"
           rf"|\b\d{{1,3}}(?:,\d{{2,3}})+\b|\b\d{{5,}}\b)")
_PER = r"(?:\s?(?:/|[Pp]er\s|[Aa]n?\s)\s?(?:hr|hour|yr|year|annum|mo|month|wk|week|day)\b)"
_TO = r"\s?(?:-|–|—|to\b)\s?"
_LEAD = r"(?:\b(?:up to|from|starting at|salary|pay|base|OTE|comp)\b[:\s]*)?"
_PAY = re.compile(
    rf"{_LEAD}(?:\b{_NUM}{_TO})?{_AMOUNT}(?:{_TO}(?:{_AMOUNT}|{_NUM}{_SCALE}))*{_PER}?(?:\s?\+)?(?:\s?\bOTE\b)?"
    rf"|{_LEAD}\b{_NUM}(?:{_TO}{_NUM})?\s?(?:/\s?(?:hr|hour|yr|year)|[Pp]er (?:hour|year|annum))\b", re.I)
_BRACKETS = re.compile(r"\s*[(\[{][^()\[\]{}]*[)\]}]")


def no_pay(text: str) -> str:
    """The text with every figure that reads as pay taken out: a bracketed part holding one goes whole."""
    text = _BRACKETS.sub(lambda m: "" if _PAY.search(m.group()) else m.group(), text)
    if not _PAY.search(text):
        return text
    text = _PAY.sub("", text)
    text = re.sub(r"[(\[{]\W*[)\]}]", "", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"(?:\s*[-–—|/,:;]){1,}(?=\s*(?:[.!?]|$|,))", "", text)
    text = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", text)
    return " ".join(text.split())


def spoken_title(title: str) -> str:
    """A job title as it is said: no bracketed notes, no part that is a pay figure, and not a paragraph."""
    plain = _BRACKETS.sub("", title or "")
    parts = [p.strip(" ,;:/") for p in re.split(r"\s+[-–—|]+\s+|\s*\|\s*", plain)]
    parts = [p for p in (no_pay(p).strip(" ,;:/-–—") for p in parts if p) if p] or ["a role"]
    said = ", ".join(parts)
    if len(said.split()) > TITLE_WORDS:
        said = " ".join(parts[0].split(",")[0].split()[:TITLE_WORDS])
    return said.replace(" / ", " or ")


# -- the facts ------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Meeting:
    company: str
    day: date
    at: datetime | None = None     # on this computer's clock; None: no time set yet
    round: str | None = None       # the round's label (rounds.py)
    call: bool = False             # a call rather than an interview, when no round says


@dataclass(frozen=True)
class Match:
    title: str
    company: str
    fit: int | None = None


@dataclass(frozen=True)
class Facts:
    now: datetime
    meetings: tuple[Meeting, ...] = ()
    due: tuple[str, ...] = ()          # companies with a follow-up due, one name per application
    applications: int = 0
    new: tuple[Match, ...] = ()        # the new matches, best first
    best: Match | None = None          # the best open match, when none is new
    queued: int = 0
    older: int = 0                     # days of Posted within, when it alone leaves Today with nothing; else 0


def _local(m) -> tuple[datetime, datetime]:
    """(start, end) of an ics.Meeting on this computer's clock, without a zone."""
    if not m.zoned:
        return m.start, m.end
    return tuple(t.astimezone().replace(tzinfo=None) for t in (m.start, m.end))


def facts(cfg: Config, store: Store, now: datetime | None = None) -> Facts:
    """What the brief is written from, read the way the page reads it. Nothing is saved."""
    now = (now or datetime.now()).astimezone()
    wall, today = now.replace(tzinfo=None), now.date()
    rows = store.applications()
    meetings = []
    for i in interviews.upcoming(rows, today=today, ahead=LOOK_DAYS, stored=store.rounds_for()):
        if i.follow_only:
            continue  # a day to follow up, not a meeting
        m = i.meeting
        start = None
        if m:
            start, end = _local(m)
            if end < wall:
                continue  # over already
        meetings.append(Meeting(i.job.display_company, i.day, start, m.round if m else None,
                                bool(m) and m.label == "Call"))
    found = quiet_applications(cfg, store, rows)
    due = tuple(j.display_company for j, rec in rows
                if report.follow_up_due(rec, found.get(j.key), today.isoformat()))
    new, best, older = [], None, 0
    for e in build_digest(cfg, store, include_seen=True, score_top=0).entries:
        j = e.job
        fit = round(e.fit["score"]) if e.fit and not e.fit.get("stale") else None
        age = j.age_days()
        # what Today opens on: no copy of a job acted on, nothing under the Fit chip or too old for Posted within
        if e.duplicate or cfg.age_decay.aged_out(age) or (cfg.today_fit and (fit is None or fit < cfg.today_fit)):
            continue
        least = j.least_age_days(e.record["first_seen"])  # no posting date: no newer than the day first seen
        if cfg.today_posted and least is not None and least > cfg.today_posted:
            older = cfg.today_posted
            continue
        match = Match(j.title, j.display_company, fit)
        best = best or match
        if datetime.fromisoformat(e.record["first_seen"]) > now - NEW_FOR:
            new.append(match)
    queued = store.db.execute("SELECT COUNT(*) FROM jobs WHERE status='queued'").fetchone()[0]
    return Facts(now, tuple(meetings), due, len(rows), tuple(new), best, queued, 0 if best else older)


# -- the words ------------------------------------------------------------------------------------------------------

def clock(at: datetime) -> str:
    """ "2 PM", "2:30 PM" """
    return f"{at.hour % 12 or 12}{f':{at.minute:02d}' if at.minute else ''} {'AM' if at.hour < 12 else 'PM'}"


def when(day: date, today: date) -> str:
    ahead = (day - today).days
    if ahead <= 1:
        return "today" if ahead <= 0 else "tomorrow"
    return f"on {day:%A}" if ahead < 7 else f"on {day:%A}, {day:%B} {day.day}"


def _count(n: int, word: str, plural: str = "") -> str:
    return f"{n} {word if n == 1 else plural or word + 's'}"


def _names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _meeting(m: Meeting) -> str:
    what = SPOKEN_ROUNDS.get(m.round or "", "a call" if m.call else "an interview")
    return f"{what} with {m.company}"


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _at(m: Meeting) -> str:
    return f"at {clock(m.at)}" if m.at else "with no time set yet"


def interview_lines(f: Facts) -> list[str]:
    today = f.now.date()
    timed = sorted(f.meetings, key=lambda m: (m.day, m.at is None, m.at or datetime.min))
    here = [m for m in timed if m.day <= today]
    later = [m for m in timed if m.day > today]
    out = []
    if here:
        word = "call" if all(m.call for m in here) else "interview"
        out.append(f"You have {_count(len(here), word)} today.")
        out += [f"{_upper(_meeting(m))}, {_at(m)}." for m in here[:MEETINGS]]
        if len(here) > MEETINGS:
            out.append(f"And {len(here) - MEETINGS} more today.")
        if later:
            m = later[0]
            out.append(f"After that, {_meeting(m)} {when(m.day, today)}{f' {_at(m)}' if m.at else ''}.")
    elif later:
        m = later[0]
        out.append(f"Nothing on the calendar today. Next up is {_meeting(m)}, {when(m.day, today)} {_at(m)}.")
        if len(later) > 1:
            out.append(f"{_count(len(later) - 1, 'more call or interview', 'more calls or interviews')} "
                       "in the week ahead.")
    elif f.applications:
        out.append("No interviews on the calendar this week.")
    return out


def follow_up_lines(f: Facts) -> list[str]:
    if not f.due:
        return ["No follow-ups are due today."] if f.applications else []
    companies = list(dict.fromkeys(f.due))
    named = companies[:NAMED]
    if len(companies) > NAMED:
        named.append(f"{len(companies) - NAMED} more")
    n = len(f.due)
    return [f"{_count(n, 'follow-up')} {'is' if n == 1 else 'are'} due: {_names(named)}."]


def _fit(match: Match) -> str:
    return f", a fit of {match.fit} out of 100" if match.fit is not None else ""


def match_lines(f: Facts) -> list[str]:
    if f.new:
        n = len(f.new)
        lead = f"{_count(n, 'new match', 'new matches')} in the last day."
        top = f.new[:JOBS]
        if len(top) == 1:
            m = top[0]
            return [lead, f"It's {spoken_title(m.title)} at {m.company}{_fit(m)}."]
        starts = ("First, ", "Then ", "And ")
        return [lead if n <= JOBS else f"{lead} Here are the top {len(top)}.",
                *(f"{starts[min(i, 2) if i < len(top) - 1 else 2]}{spoken_title(m.title)} at {m.company}{_fit(m)}."
                  for i, m in enumerate(top))]
    if f.best:
        m = f.best
        return ["Nothing new in the last day.",
                f"Your best open match is still {spoken_title(m.title)} at {m.company}{_fit(m)}."]
    if f.older:
        return [f"No matches posted in the last {_count(f.older, 'day')}. Widen Posted within on Today to see "
                "older ones."]
    return ["No open matches on Today right now. Press Check for new jobs, and I'll have more to tell you."]


def write(f: Facts) -> list[dict]:
    """The brief as sentences, each {text, part}: part is hello, interviews, followups, jobs, queue or bye. At most
    about WORDS words: past that the queue line, then the third job, then the third meeting give way."""
    hour = f.now.hour
    hello = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
    queue = [f"{_count(f.queued, 'job is', 'jobs are')} waiting in your queue."] if f.queued else []
    parts = {"hello": [f"Good {hello}! Here's your brief for {f.now:%A}, {f.now:%B} {f.now.day}."],
             "interviews": interview_lines(f), "followups": follow_up_lines(f), "jobs": match_lines(f),
             "queue": queue, "bye": [CLOSERS[f.now.toordinal() % len(CLOSERS)]]}
    long = lambda: sum(len(line.split()) for lines in parts.values() for line in lines) > WORDS  # noqa: E731
    if long():
        parts["queue"] = []
    if long() and len(parts["jobs"]) > 3:
        del parts["jobs"][-1]
        parts["jobs"][0] = parts["jobs"][0].replace(f" Here are the top {JOBS}.", "")
        parts["jobs"][-1] = re.sub(r"^Then ", "And ", parts["jobs"][-1])
    if long() and len(f.meetings) > 1:
        today = [i for i, line in enumerate(parts["interviews"]) if line.startswith("After that")]
        for i in reversed(today):
            del parts["interviews"][i]
    return [{"text": said, "part": part} for part, lines in parts.items() for line in lines
            if (said := no_pay(line))]


def build(cfg: Config, store: Store, now: datetime | None = None) -> list[dict]:
    """Today's brief (see write)."""
    return write(facts(cfg, store, now))


def brief_id(sentences: list[dict]) -> str:
    """The same words, the same id: the audio made for it can be played again."""
    return hashlib.sha256("\n".join(s["text"] for s in sentences).encode()).hexdigest()[:16]
