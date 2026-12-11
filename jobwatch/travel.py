"""How much travel a posting asks for, read from its text (and a board's travel field, which sources.py keeps as a
"Required travel: ..." line of it), and how that compares with the most you'll accept (filters.max_travel).

Two kinds of figure, kept apart because only one can hide a job:

- stated: the posting requires it ("50% travel", "travel 50% of the time"). Above your limit, the job is left out of
  the picks like any must-have you'd answer No to (knockout.py), and "Apply anyway" brings it back.
- ceiling: the posting allows for up to that much ("up to 50%", "10-25%" read as its upper figure, "may require",
  "occasional"). Above your limit it is only flagged, to ask how much it really is: never hidden.

A wrong hide costs more than a missed flag, so a percentage counts only when the words tie it to travel (not a 401k
match, a bonus, "travel reimbursement", "the travel industry" or "100% remote"), and a posting giving both reads as
the ceiling. Nothing found is unknown (None), never zero.

A job whose fit score carries the scorer's reading of the posting (aireading.py) takes its travel from that reading
instead (from_reading), with the same two kinds; a score made without one keeps these patterns.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass

from . import aireading

QUOTE = 220  # the most of a posting's sentence quoted

# A percentage, or a range of them (its upper figure is `hi`)
_NUM = (r"(?<![\w.$,])(?:(?P<lo>\d{1,3})[ \t]*%?[ \t]*(?:-|\bto\b|\band\b)[ \t]*)?(?P<hi>\d{1,3})[ \t]*%"
        r"(?P<plus>[ \t]*\+)?")
_TRAVEL = r"\btravel(?:l?ing|l?ed)?\b"
# "travel" that is about something else: "travel industry", "travel reimbursement"
_OTHER_TRAVEL = (r"(?![ \t-]*(?:and[ \t]+(?:expense|hospitality|leisure|entertainment)|industr|reimburs|insurance|"
                 r"agenc|compan|benefit|stipend|allowance|expense|cost|budget|discount|perk|credit|tech|platform|"
                 r"product|management|booking|sector|market|data|bonus|program|portal|site\b|sites\b|brand|polic|"
                 r"rewards|packages?\b))")

# "50% travel", "25% of the time travelling", "30% domestic and international travel"
_BEFORE = re.compile(
    _NUM + r"(?:[ \t]*or[ \t]+(?P<tail>more|less|greater|higher|fewer))?"
    r"(?:[ \t]+(?:of[ \t]+(?:(?:the|your|their)[ \t]+)?(?:working[ \t]+)?)?time\b"
    r"(?:[ \t]+(?:(?:will|may)[ \t]+)?(?:(?:be|is)[ \t]+)?(?:spent|involve|require)\b)?)?"
    r"(?:[ \t]+(?:domestic(?:[ \t]+(?:and|or|and/or|&)[ \t]+international)?|international|overnight|business|"
    r"regional|global|national|local|client|customer|on-?site)\b){0,3}"
    r"[ \t-]*" + _TRAVEL + _OTHER_TRAVEL, re.I)

# The words allowed between "travel" and its figure: "Travel requirement (up to 20%)", "travel to clients about 30%"
_BETWEEN = (r"(?:[ \t]*:\s*|[ \t]*[(~<≤=,-]|[ \t]+(?=[~<≤\d(])|[ \t]*\b(?:"
            r"requirements?|required|expectations?|expected|percentage|amount|frequency|time|of the time|"
            r"is|are|will|would|may|might|can|could|to be|be|between|for|"
            r"up[ -]?to|upto|as much as|approximately|approx\.?|about|around|roughly|estimated|anticipated|"
            r"at least|minimum(?: of)?|maximum(?: of)?|max\.?|min\.?|less than|more than|no more than|not more than|"
            r"not to exceed|not exceeding|under|domestic and international|"
            r"domestically|internationally|nationally|globally|regionally|overnight|"
            r"to (?:(?:our|the|client|customer|company|various|other|remote)[ \t]+){0,2}"
            r"(?:sites?|offices?|locations?|clients?|customers?|events?|conferences?))(?!\w))")
# What may follow a figure that comes after "travel": anything else ("100% remote", "4% match") is another subject
_AFTER = re.compile(
    r"[ \t]*(?:$|[\n.,;:)\]|/•*+–-]|(?:of (?:the |your |their )?(?:working )?(?:time|year|month|week|schedule)|time|or|"
    r"to|for|within|across|throughout|in|on|between|and (?:be|work|may|will|the ability)|domestic\w*|international\w*|"
    r"overnight|national\w*|global\w*|regional\w*|annual\w*|required|expected|maximum|max|minimum|travel\w*|depending|"
    r"based|as|when|if|with|during|at|from|but|per)\b)", re.I)
_FOLLOWED = re.compile(_TRAVEL + _OTHER_TRAVEL + f"(?:{_BETWEEN}){{0,8}}[ \\t]*" + _NUM, re.I)
# A board's field that gives the number alone: "Travel Percentage: 25"
_FIELD = re.compile(r"\btravel[ \t]+percentage(?:[ \t]+required)?[ \t]*:[ \t]*(?P<upto>up to[ \t]+)?"
                    r"(?P<hi>\d{1,3})(?![\d%])", re.I)

_CEILING_BEFORE = re.compile(
    r"(?:up[ -]?to|upto|as much as|no more than|not more than|not to exceed|not exceeding|less than|fewer than|under|"
    r"maximum(?: of)?|max\.?|<|≤)[ \t]*(?:(?:approximately|approx\.?|about|around)[ \t]+)?\(?[ \t]*$", re.I)
_CEILING_AFTER = re.compile(r"[ \t]*\)?[ \t]*(?:max\b|maximum\b|or less\b|or fewer\b)", re.I)
_FLOOR = re.compile(r"(?:at least|minimum(?: of)?|min\.?|(?<!no )(?<!not )more than)[ \t]*$", re.I)
_HEDGE = re.compile(r"\b(?:may|might|could|occasional(?:ly)?|possible|potential(?:ly)?)\b", re.I)
_SENTENCE_END = re.compile(r"[.!?;](?=\s)|\n|•")


@dataclass(frozen=True)
class Travel:
    percent: int
    ceiling: bool  # "up to": the most it could be, not what is required
    quote: str     # the posting's words
    by: str = ""   # "ai": the fit scorer's reading (aireading.py); "" the patterns here

    @property
    def label(self) -> str:
        """ "50% travel" or "Up to 25% travel" """
        return f"Up to {self.percent}% travel" if self.ceiling else f"{self.percent}% travel"


def _sentence(text: str, start: int, end: int) -> tuple[str, str]:
    """(the sentence around [start, end), the part of it before `start`)."""
    head = max((m.end() for m in _SENTENCE_END.finditer(text, 0, start) if not _abbreviation(text, m)), default=0)
    stop = next((m for m in _SENTENCE_END.finditer(text, end) if not _abbreviation(text, m)), None)
    whole = " ".join(text[head:stop.start() if stop else len(text)].split())
    if len(whole) > QUOTE:
        whole = whole[:QUOTE - 1].rstrip() + "…"
    return whole, text[head:start]


def _abbreviation(text: str, m: re.Match) -> bool:
    return text[max(0, m.start() - 6):m.start()].lower().endswith(("approx", "min", "max"))


def _figure(text: str, m: re.Match, field: bool = False) -> Travel | None:
    percent = int(m["hi"])
    if percent > 100:
        return None
    quote, before = _sentence(text, m.start(), m.end())
    if field:
        return Travel(percent, bool(m["upto"]), quote)
    first = m.start("lo") if m["lo"] else m.start("hi")
    lead, after = text[max(0, first - 40):first], text[m.end():m.end() + 20]
    if m["plus"] or m.groupdict().get("tail") in ("more", "greater", "higher") or _FLOOR.search(lead):
        return Travel(percent, False, quote)  # "50% or more", "at least 50%": a lower bound is a requirement
    ceiling = bool(m["lo"] or m.groupdict().get("tail") or _CEILING_BEFORE.search(lead) or
                   _CEILING_AFTER.match(after) or _HEDGE.search(before + m.group(0)))
    return Travel(percent, ceiling, quote)


@functools.lru_cache(maxsize=20_000)
def read(text: str) -> Travel | None:
    """The travel a posting's text asks for; None when it gives no figure. With both a ceiling at least as high as
    the requirement stated elsewhere, the ceiling: the posting doesn't agree with itself, so it is asked about."""
    if not text or "travel" not in text.lower():
        return None
    text = re.sub(r"[ \t]*\bper[ -]?cent\b", "%", text.replace("–", "-").replace("—", "-")
                  .replace("\xa0", " ").replace("\\%", "%"), flags=re.I)
    found = [f for m in _BEFORE.finditer(text) if (f := _figure(text, m))]
    found += [f for m in _FOLLOWED.finditer(text) if _AFTER.match(text, m.end()) and (f := _figure(text, m))]
    found += [f for m in _FIELD.finditer(text) if (f := _figure(text, m, field=True))]
    stated = max((f for f in found if not f.ceiling), key=lambda f: f.percent, default=None)
    up_to = max((f for f in found if f.ceiling), key=lambda f: f.percent, default=None)
    if up_to and (not stated or up_to.percent >= stated.percent):
        return up_to
    return stated


def from_reading(fit: dict | None) -> tuple[bool, Travel | None]:
    """(whether the fit scorer read the travel, what it read): the posting's highest stated figure, or its highest
    "up to" when that is as high, as read() picks. A claim the model made a requirement still reads as a ceiling when
    its own quote hedges or caps it ("may", "up to"): the model may show a job, never hide one past those words."""
    if not aireading.reads(fit, "travel"):
        return False, None
    found = []
    for a in aireading.asks(fit, "travel"):
        quote, n = str(a["quote"]), a.get("n")
        if not isinstance(n, int) or isinstance(n, bool):
            return False, None
        hedged = (t := read(quote)) is not None and t.ceiling
        found.append(Travel(n, not a.get("required") or hedged, quote, by="ai"))
    stated = max((f for f in found if not f.ceiling), key=lambda f: f.percent, default=None)
    up_to = max((f for f in found if f.ceiling), key=lambda f: f.percent, default=None)
    return True, up_to if up_to and (not stated or up_to.percent >= stated.percent) else stated


def for_job(job, fit: dict | None = None) -> Travel | None:
    """The travel a job asks for: the fit scorer's reading when its score (`fit`) has one, else the patterns'."""
    done, t = from_reading(fit)
    return t if done else read(f"{job.title}\n{job.description or ''}")


def over(job, filters, fit: dict | None = None) -> Travel | None:
    """The stated requirement above filters.max_travel, the only figure that can leave a job out; None otherwise."""
    limit = getattr(filters, "max_travel", None)
    if limit is None:
        return None
    t = for_job(job, fit)
    return t if t and not t.ceiling and t.percent > limit else None


def as_dict(job, filters, fit: dict | None = None) -> dict | None:
    """What a card and the job outputs show: {percent, ceiling, label, quote, limit, over (a requirement above your
    limit), ask (a ceiling above it)}, and by: "ai" when the fit scorer read it; None when the posting gives no
    figure."""
    t = for_job(job, fit)
    if not t:
        return None
    limit = getattr(filters, "max_travel", None)
    above = limit is not None and t.percent > limit
    return {"percent": t.percent, "ceiling": t.ceiling, "label": t.label, "quote": t.quote, "limit": limit,
            "over": above and not t.ceiling, "ask": above and t.ceiling, **({"by": t.by} if t.by else {})}


def line(job, filters, fit: dict | None = None) -> str:
    """The CLI's line: "Travel: up to 50% travel, above your 25% limit: ask how much it really is" ("" if unknown)."""
    d = as_dict(job, filters, fit)
    if not d:
        return ""
    note = f", over your {d['limit']}% limit" if d["over"] else \
        f", above your {d['limit']}% limit: ask how much it really is" if d["ask"] else ""
    return f"Travel: {d['label']}{note}"


def limit(value) -> int | None:
    """filters.max_travel as written: a whole percentage from 0 to 100, or None (off). ValueError otherwise."""
    if value is None or value is False or str(value).strip().lower() in ("", "off"):
        return None
    try:
        n = int(str(value).strip().rstrip("%"))
    except ValueError:
        n = -1
    if isinstance(value, bool) or not 0 <= n <= 100:
        raise ValueError(f"filters.max_travel: {value!r} isn't a percentage from 0 to 100, or off")
    return n
