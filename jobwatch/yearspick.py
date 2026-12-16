"""A form question that asks for years ("Years of experience with LangGraph, n8n or MCP?") with choices that are
numbers or ranges ("0", "1", ... "10+"): which choice holds the years the resume shows, and the pattern fallback that
counts them when no model can run.

With a model, autofill.draft asks it to count (autofill.PICK) and checks here that the choice is a year choice and
that the dates it counted are the resume's own words. Without one, `pick` finds the roles of the resume (a dated line
begins each) whose text names one of the technologies the question names, merges their dates and picks the choice. A
question naming no technology, or a resume with no role naming one, gets no answer and the reason why: years are
never guessed."""

from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel, StrictInt

from . import modeljson
from .modeljson import Kept, Text
from .workhistory import parse_dates

ASKS_YEARS = re.compile(r"\byears?\b", re.I)
# "10+", "10 or more", "5-7", "3 to 5 years", "Less than 1 year", "Under 1", "2 years", "None": the years a choice holds
_YRS = r"\s*(?:years?|yrs?)?\s*$"
_RANGE = re.compile(rf"^\s*(\d{{1,2}})\s*(?:-|–|to)\s*(\d{{1,2}}){_YRS}", re.I)
_OPEN = re.compile(rf"^\s*(\d{{1,2}})\s*(?:\+|plus|or more|and (?:more|above|over)){_YRS}"
                   rf"|^\s*(?:more than|over)\s+(\d{{1,2}}){_YRS}", re.I)
_UNDER = re.compile(rf"^\s*(?:less than|under|fewer than|<)\s*(\d{{1,2}}){_YRS}", re.I)
_ONE = re.compile(rf"^\s*(\d{{1,2}}){_YRS}", re.I)
_NONE = re.compile(r"^\s*(none|no experience|zero|n/a)\s*$", re.I)
# a resume line that opens a role holds its dated range ("Mar 2021 – Present", "2016 - 2019", "03/2020-04/2022")
_DAY = r"(?:[A-Za-z]{3,9}\.?\s+|\d{1,2}\s*[/.]\s*)?\d{4}"
_RANGE_IN_LINE = re.compile(rf"({_DAY}\s*(?:[–—-]+|\bto\b)\s*(?:{_DAY}|present|current|now))", re.I)
_LIST_OF = re.compile(r"\b(?:such as|like|e\.g\.|including|using|with|in)\b[:\s]*([^?.()]*)", re.I)
# a word written like a product name: LangGraph, MCP, n8n, Node.js
_MIXED = re.compile(r"\b(?:[A-Za-z]*[a-z][A-Z][A-Za-z0-9]*|[A-Z]{2,}[a-z]*|[A-Za-z]+\d+[A-Za-z]*|[A-Za-z]+\.js)\b")
# words a question's list holds that name no technology
_PLAIN = {"years", "year", "professional", "experience", "any", "other", "the", "and", "or", "a", "an", "of", "to",
          "your", "you"}


NOT_SHOWN = "No dated role on your resume shows it, so no years were counted: yours to answer."


def option_years(option: str) -> tuple[int, int | None] | None:
    """The years a choice holds as (from, to): (5, 7) for "5-7", (10, None) for "10+", (0, 0) for "None", (0, 0)
    for "Less than 1" (the choice under one year). None when the choice names no years."""
    if _NONE.match(option):
        return 0, 0
    if m := _UNDER.match(option):
        return 0, max(0, int(m[1]) - 1)
    if m := _RANGE.match(option):
        return int(m[1]), int(m[2])
    if m := _OPEN.match(option):
        return int(m[1] or m[2]), None
    if m := _ONE.match(option):
        return int(m[1]), int(m[1])
    return None


def asks_years(question: str, options: list[str]) -> bool:
    """Whether the question counts years and its choices are all numbers or ranges of them."""
    return bool(ASKS_YEARS.search(question)) and len(options) >= 2 and all(option_years(o) for o in options)


def option_for(years: int, options: list[str]) -> str:
    """The one choice that holds `years` whole years, "" when none does or several do."""
    held = [o for o in options if (r := option_years(o)) and years >= r[0] and (r[1] is None or years <= r[1])]
    return held[0] if len(held) == 1 else ""


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", str(text).lower()))


class Pick(BaseModel):
    """One answer of a model's JSON (autofill.PICK): an option picked by number, or a free answer, with the line of the
    resume it rests on (`fact`) or, for years, the dated line it counted from."""
    option: StrictInt | None = None
    answer: Text = ""
    fact: Text = ""
    counted: Text = ""


class Picks(BaseModel):
    picks: Kept(Pick)


def counted_from_dates(text: str, facts: str, options: list[str], answer: str) -> bool:
    """Whether the model's reply (the JSON of autofill.PICK), picking `answer` as a count of years, names the dated line
    it counted from, copied exactly from `facts`: years with no dates behind them are a guess."""
    got = modeljson.read(text, Picks)
    dated = next((p for p in got.picks if p.option is not None and 1 <= p.option <= len(options)
                  and options[p.option - 1] == answer), None) if got else None
    if dated is None:
        return False
    line = _plain(" ".join(dated.counted.split()))
    return len(line) >= 8 and any(c.isdigit() for c in line) and f" {line} " in f" {_plain(facts)} "


def terms(question: str) -> list[str]:
    """The technologies a question names: what follows "such as" or "with", split at commas and "or", and any word
    written like a product name (LangGraph, n8n, MCP, TypeScript, Node.js)."""
    found: list[str] = []
    for m in _LIST_OF.finditer(question):
        for part in re.split(r",|\bor\b|\band\b|/", m[1]):
            part = part.strip(" \"'*")
            if len(part.split()) > 3:  # a clause ("software development using Python"): the names inside it
                found += [w for w in re.findall(r"[A-Za-z][A-Za-z0-9+#.]*", part) if w[:1].isupper()]
            elif part and part.lower() not in _PLAIN and (_MIXED.search(part) or part[:1].isupper()):
                found.append(part)
    found += _MIXED.findall(question)
    seen: dict[str, str] = {}
    for t in found:
        seen.setdefault(t.lower(), t)
    return [t for t in seen.values() if t.lower() not in _PLAIN]


def _month(point: dict | None, end: bool, today: date) -> int:
    """A point of a date range as months since year 0, an end counting its whole month: a month the resume leaves out
    is the year's middle (July for a start, June for an end), over- and under-counting nothing; a range still running
    (no point) ends this month."""
    if point is None:
        return today.year * 12 + today.month
    month = int(point["month"]) if point["month"] else (6 if end else 7)
    return int(point["year"]) * 12 + month - (0 if end else 1)


def roles(resume: str, today: date) -> list[tuple[int, int, list[str]]]:
    """(start month, end month, the role's lines) for each dated line of the resume, up to the next dated line."""
    out: list[tuple[int, int, list[str]]] = []
    for line in (resume or "").splitlines():
        m = _RANGE_IN_LINE.search(line)
        start = end = current = None
        if m:
            start, end, current = parse_dates(m[1])
        if start:
            out.append((_month(start, False, today), _month(None if current else end, True, today), [line]))
        elif out:
            out[-1][2].append(line)
    return out


def _mentions(lines: list[str], term: str) -> str:
    pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.I)
    return next((ln.strip() for ln in lines if pattern.search(ln)), "")


def pick(question: str, options: list[str], resume: str, today: date | None = None) -> dict | None:
    """The fallback answer to a years question when no model can run: {answer, fact, derived, model: ""}, or when the
    resume doesn't show it {answer: "", reason}. None when the question isn't a years question."""
    if not asks_years(question, options):
        return None
    today = today or date.today()
    empty = lambda reason: {"answer": "", "fact": "", "model": "", "reason": reason}  # noqa: E731
    named = terms(question)
    if not named:
        return empty("It names no technology to count years of: yours to answer.")
    spans, quote, dates = [], "", ""
    for start, end, lines in roles(resume, today):
        hit = next((q for t in named if (q := _mentions(lines, t))), "")
        if hit and end >= start:
            spans.append((start, end))
            if not quote and len(re.findall(r"\w+", hit)) >= 2:
                quote, dates = hit[:200], lines[0].strip()[:200]
    if not spans:
        return empty(f"No role on your resume names {', '.join(named[:4])}: yours to answer.")
    spans.sort()
    total, (cur_start, cur_end) = 0, spans[0]
    for s, e in spans[1:]:
        if s > cur_end:
            total, (cur_start, cur_end) = total + cur_end - cur_start, (s, e)
        else:
            cur_end = max(cur_end, e)
    total += cur_end - cur_start
    answer = option_for(total // 12, options)
    if not answer:
        return empty("None of the choices holds the years your resume shows: yours to pick.")
    return {"answer": answer, "fact": quote, "model": "", "derived": True, "counted": dates}
