"""Whether a posting's title is one of the titles the person wants (filters.titles, a track's titles): the one rule
the fetch, Today, the digest, the hidden counts, a searched board's reads and `find --roles` all go by.

A title written as a regex is matched as it is written, as it always was. A title written in plain words
("Backend Engineer") matches a posting's title that holds it as written, or that holds each of its words, whole, in
any order: "Software Engineer, Backend", "Backend Software Engineer". Out of order, three guards keep it from
matching another kind of job that happens to use the same words, unless the wanted title has the word too: a
posting title with a word that makes it a different role ("Sales Engineer, Security", "Engineering Manager,
Product", "Manager, Product Marketing"); one of the wanted words made into another thing by the word after it
("Data Center Engineer" for "Data Engineer", "Product Operations Manager" for "Product Manager"); and, for a title
ending in a role noun any kind of work goes before (Manager, Analyst, Director...), that noun after another kind of
work ("Event Manager, Product Showcases" for "Product Manager"). In quotes ("\"Backend Engineer\"") a title is
matched only as written, words in that order.

One word is two jobs: a chip's "SoC" (system on chip) isn't a security team's SOC (security operations center). A
posting title that means the chip (spelled "SoC", or with chip words beside it, and no security-operations word) is
not found by a wanted title's "soc", whatever its case. A wanted title that spells "SoC" or names chip work is a
search for chips, matched as written.

Exclusions (exclude_titles) are not touched: they match as written, so they rule out exactly what they did."""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache
from typing import NamedTuple

# How set_search writes a short word said in plain words ("RN"): matched whole in a title (filters.WHOLE_WORD).
WHOLE_WORD = re.compile(r"^\\b\(\?:(\w+)\)\\b$")
_ESCAPED = re.compile(r"\\(\W)")  # "C\+\+", "Sr\.": set_search's (or re.escape's) escape of plain text
# Regex syntax in a title: it's a pattern, matched as written. A dot alone isn't taken for one ("Sr. Engineer").
_SYNTAX = re.compile(r"[\\^$*+?()\[\]{}|]")
# Words that make a posting another kind of job than the one its other words name: sales and solutions roles,
# recruiting, marketing, support, project and program work, and managing an engineering team. An out-of-order
# match is refused when the posting's title has one the wanted title doesn't.
_ROLE_SHIFT = re.compile(r"(?<!\w)(?:pre-?sales|sales|accounts?|marketing|recruit\w*|sourc(?:er|ing)|talent|"
                         r"solutions?|customer|support|field|consult\w*|advisory|partner\w*|business|legal|counsel|"
                         r"finance|program|project|design(?:er)?|engineering)(?!\w)", re.I)
# Words that, right after one of the wanted words, make it a different thing: a "Data Center" or "Data Privacy"
# engineer isn't a data engineer, a "Product Operations" or "Product Control" manager isn't a product manager, and
# an "AI Trainer" gig isn't an AI engineer's job. An out-of-order match is refused when one follows a wanted word.
_COMPOUND = (r"centers?|centres?|operations|ops|controls?|communications|planning|delivery|governance|activation|"
             r"specialists?|protection|privacy|security|science|scientists?|displays?|trainers?|affairs")
# Role nouns any kind of work goes before ("Event Manager", "Financial Analyst"): when the wanted title ends in
# one, an out-of-order match needs it first in its part of the posting's title, or after a level (_LEVEL) or another
# of the wanted words.
_GENERIC_HEAD = re.compile(r"managers?|directors?|leads?|heads?|officers?|owners?|specialists?|coordinators?|"
                           r"analysts?|administrators?|associates?|consultants?", re.I)
_LEVEL = re.compile(r"senior|sr|staff|principal|lead|chief|associate|assistant|deputy|group|general|junior|jr|"
                    r"executive|vice|managing|head|[ivx]+|\d", re.I)


_SOC = re.compile(r"(?<!\w)socs?(?!\w)", re.I)
_SOC_CHIP_SPELLING = re.compile(r"(?<![A-Za-z])SoCs?(?![A-Za-z])")  # case matters
_CHIP_WORK = re.compile(r"(?<![a-z])(?:silicon|asics?|rtl|fpga|vlsi|dft|verification|emulation|firmware|hardware|"
                        r"chips?|physical design|micro-?architect\w*|model(?:l?ing)|annapurna)(?![a-z])", re.I)
_SOC_SECURITY = re.compile(r"(?<![a-z])(?:analysts?|security operations|secops|cyber\w*|threat\w*|incident|"
                           r"detection|soar|siem)(?![a-z])", re.I)
_NOT_AHEAD = re.compile(r"\(\?!(?:[^()]|\([^()]*\))*\)")  # (?!...): words a pattern rules out, not ones it seeks
_CLASS = re.compile(r"\\[bBsSwWdD]")


def _seeks_chips(pattern: str) -> bool:
    sought = _CLASS.sub(" ", _NOT_AHEAD.sub(" ", pattern))
    return bool(_SOC_CHIP_SPELLING.search(sought) or _CHIP_WORK.search(sought))


def _chip_title(title: str) -> bool:
    return bool(_SOC.search(title) and (_SOC_CHIP_SPELLING.search(title) or _CHIP_WORK.search(title))
                and not _SOC_SECURITY.search(title))


def plain_words(pattern: str) -> list[str] | None:
    """The words of a title written in plain words ("Backend Engineer" -> ["Backend", "Engineer"]); None for a
    regex or a quoted title, which are matched only as written."""
    p = pattern.strip()
    if m := WHOLE_WORD.match(p):
        return [m.group(1)]
    if len(p) >= 2 and p[0] == p[-1] == '"':
        return None
    if _SYNTAX.search(_ESCAPED.sub("", p)):
        return None
    words = (w.strip(",;:") for w in _ESCAPED.sub(r"\1", p).split())
    return [w for w in words if re.search(r"\w", w)] or None


def exact(pattern: str) -> str:
    """The pattern as matched in order: a quoted title without its quotes, anything else as it is."""
    p = pattern.strip()
    return p[1:-1] if len(p) >= 2 and p[0] == p[-1] == '"' else pattern


def _word(w: str) -> re.Pattern:
    return re.compile(rf"(?<!\w){re.escape(w)}(?!\w)", re.I)


class _Rule(NamedTuple):
    written: re.Pattern               # the pattern as written: always matches
    words: tuple[re.Pattern, ...]     # each plain word, whole, when there are two or more (else no any-order match)
    own: frozenset[str] = frozenset()  # the wanted title's words, lowercase
    compound: re.Pattern | None = None  # a wanted word made into another thing by the word after it (_COMPOUND)
    head: re.Pattern | None = None      # the last word, when it's a generic role noun (_GENERIC_HEAD)


@lru_cache(maxsize=4096)
def _rule(pattern: str) -> _Rule:
    written = re.compile(exact(pattern), re.I)
    words = plain_words(pattern) or []
    if len(words) < 2:
        return _Rule(written, ())
    after = "|".join(re.escape(w) for w in words)
    return _Rule(written, tuple(map(_word, words)), frozenset(w.lower() for w in words),
                 re.compile(rf"(?<!\w)(?:{after})(?:\s+|-)({_COMPOUND})(?!\w)", re.I),
                 _word(words[-1]) if _GENERIC_HEAD.fullmatch(words[-1]) else None)


def _head_ok(r: _Rule, title: str) -> bool:
    """Whether one of the title's generic role nouns (Manager) is the wanted kind: first in its part of the title
    ("Manager, Product"), or after a level ("Senior Manager") or a wanted word, not after another kind of work
    ("Event Manager, Product Showcases")."""
    for m in r.head.finditer(title):
        before = re.search(r"([\w.]+)\s+$", title[:m.start()])
        if not before or before.group(1).rstrip(".").lower() in r.own or _LEVEL.fullmatch(before.group(1).rstrip(".")):
            return True
    return False


def in_order(pattern: str, title: str) -> bool:
    """The rule before any order was allowed (`jobwatch title-order` compares the two): the pattern found in the
    title as written, any case."""
    return bool(re.search(pattern, title, re.I))


def matches(pattern: str, title: str) -> bool:
    """Whether a posting's title is the wanted title `pattern` (see the module's docstring)."""
    r = _rule(pattern)
    if _chip_title(title) and not _seeks_chips(pattern):
        title = _SOC.sub("SystemOnChip", title)  # the pattern runs as written, with no SOC there to find
    if r.written.search(title):
        return True
    if not r.words or not all(w.search(title) for w in r.words):
        return False
    if any(m.group(1).lower() not in r.own for m in r.compound.finditer(title)):
        return False
    if r.head and not _head_ok(r, title):
        return False
    return all(m.group(0).lower() in r.own for m in _ROLE_SHIFT.finditer(title))


@lru_cache(maxsize=200_000)
def _first(patterns: tuple[str, ...], title: str) -> str | None:
    return next((p for p in patterns if matches(p, title)), None)


def first(patterns: Iterable[str], title: str) -> str | None:
    """The first of the wanted titles the posting's title is, or None. Remembered: Today runs every open job's title
    through the same titles on each look."""
    return _first(tuple(patterns), title)
