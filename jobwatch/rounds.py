"""The interview rounds an application's next step can be: id -> (label shown, kind). A round that is set says the
next step is a meeting and what sort (Call, Interview, or Assessment: a take-home or timed online coding test),
instead of the words in its text (ics.py reads those for steps with no round). The time still comes from the next
step's text, and so does the length when the step states one ("15-minute intro call");
an interview can also carry its length in minutes (`mark --length 15m`). With none of those, a recruiter screen or
an informal chat lasts 30 minutes and any other meeting 60 (default_length)."""

from __future__ import annotations

import re

DEFAULT_LENGTH = 60  # minutes a timed meeting lasts when nothing says (and its kind has no shorter one below)
SHORT_LENGTH = 30    # a recruiter screen or an informal chat: a first call, booked as a half hour
MAX_LENGTH = 12 * 60

ROUNDS = {
    "recruiter_screen": ("Recruiter screen", "Call"),
    "coding_assessment": ("Coding assignment", "Assessment"),
    "hiring_manager": ("Hiring manager", "Interview"),
    "technical": ("Tech interview", "Interview"),
    "system_design": ("System design", "Interview"),
    "panel": ("Panel / onsite loop", "Interview"),
    "executive": ("VP / exec round", "Interview"),
    "hr": ("HR round", "Interview"),
    "informal": ("Informal chat", "Call"),
    "offer_call": ("Offer call", "Call"),
}


LENGTHS = {"recruiter_screen": SHORT_LENGTH, "informal": SHORT_LENGTH}  # kinds with their own default; the rest 60

# Words that say which round a text is about, the more specific first. HM, VP, CEO and HR count only in capitals.
_KINDS = (
    ("system_design", r"(?i:system[- ]design)"),
    ("panel", r"(?i:panel|on-?site|\bloop\b|final round)"),
    ("offer_call", r"(?i:offer (?:call|discussion|conversation)|comp(?:ensation)? (?:call|discussion))"),
    ("hiring_manager", r"(?i:hiring[- ]manager)|\bHM\b"),
    ("executive", r"(?i:\bexec(?:utive)?\b)|\bVP\b|\bC[TEF]O\b"),
    ("coding_assessment", r"(?i:code ?signal|hacker ?rank|coding (?:assessment|assignment|test|challenge|exercise)|"
                          r"take-?home|online assessment)"),
    ("technical", r"(?i:technical|\btech\b|coding|code (?:review|pairing)|pair programming|live code)"),
    ("hr", r"(?i:people (?:team|ops|partner)|culture fit|behavioral)|\bHR\b"),
    ("informal", r"(?i:coffee|informal|casual chat)"),
    ("recruiter_screen", r"(?i:recruiter|\bintro\b|introductory|phone screen|screening|\bscreen\b)"),
)
_KIND_RES = [(k, re.compile(p)) for k, p in _KINDS]


def kind_from_text(text: str | None) -> str:
    """Which round a text is about ("system design interview": system_design), "" when it names none."""
    t = text or ""
    return next((k for k, rx in _KIND_RES if rx.search(t)), "")


def kind_words(kind: str, text: str) -> re.Match | None:
    """Where a text first uses the words of this kind of round, or None."""
    return dict(_KIND_RES)[kind].search(text)


def default_length(round_id: str | None, text: str | None = None) -> int:
    """The minutes a meeting of this kind lasts when no end time, stored length or length in its words says:
    30 for a recruiter screen or an informal chat, else 60. The kind is the round, or else what the text names."""
    return LENGTHS.get(round_id if round_id in ROUNDS else kind_from_text(text), DEFAULT_LENGTH)


def label(round_id: str | None) -> str | None:
    """The round's label, or None for no round (or one this version doesn't know)."""
    return ROUNDS[round_id][0] if round_id in ROUNDS else None


def kind(round_id: str | None) -> str | None:
    """Call, Interview or Assessment, or None for no round."""
    return ROUNDS[round_id][1] if round_id in ROUNDS else None


def check(round_id: str) -> str:
    """The id as stored: "" for none, else one of ROUNDS (ValueError otherwise)."""
    round_id = round_id.strip()
    if round_id and round_id not in ROUNDS:
        raise ValueError(f"round must be one of {', '.join(ROUNDS)}")
    return round_id


# A length written out in a next step: "15-minute", "15 min", "30 minutes", "1 hour", "1.5 hrs". The unit has to be
# a whole word: a bare "h" or "m" next to a number is too easily something else.
_STATED = re.compile(r"(?<![\d:/.-])(\d+(?:\.\d+)?)[\s-]*(hours?|hrs?|minutes?|mins?)\b", re.I)
# What the length option takes: "15m", "45 min", "1h", "1.5 hours", "1h30m", "90" (minutes).
_GIVEN = re.compile(r"(?:(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h))?\s*(?:(\d+(?:\.\d+)?)\s*(?:minutes?|mins?|m)?)?", re.I)


def _minutes(hours: str | None, minutes: str | None) -> int | None:
    total = round(float(hours or 0) * 60 + float(minutes or 0))
    return total if 1 <= total <= MAX_LENGTH else None


def stated_length(text: str | None) -> int | None:
    """The minutes a next step says the meeting lasts ("15-minute intro call": 15), or None when it says none or
    says two different ones."""
    found = {_minutes(n, None) if u.lower().startswith("h") else _minutes(None, n)
             for n, u in _STATED.findall(text or "")}
    return found.pop() if len(found) == 1 else None


def check_length(value: str | int) -> str:
    """The length as stored: "" for none (clears it), else whole minutes as text ("15m", "1h30m", "45 min", "90"
    and 45 are accepted; ValueError otherwise, or under a minute or over 12 hours)."""
    text = str(value).strip()
    if not text:
        return ""
    m = _GIVEN.fullmatch(text)
    if not m or not (m.group(1) or m.group(2)) or (minutes := _minutes(m.group(1), m.group(2))) is None:
        raise ValueError("length must be between 1 minute and 12 hours, e.g. 15m, 45 min, 1h, 1h30m")
    return str(minutes)


def length_of(rec: dict) -> int | None:
    """The length in minutes an application's record carries, or None when it has none."""
    try:
        return int(rec.get("length")) or None
    except (TypeError, ValueError):
        return None
