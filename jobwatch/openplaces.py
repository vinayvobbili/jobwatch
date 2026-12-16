"""A remote posting that lists some places but says candidates elsewhere are considered too: "Remote - California;
Remote - Virginia" with "candidates in other US locations will be considered". The listed places are then where the
company prefers people, not the only ones that can apply.

This is the pattern's reading; the scorer's own reading (jw_eligibility_open, see aireading.py and
aifields.open_to_others) wins when the job has one."""

from __future__ import annotations

import re

_OTHER = r"other\s+(?:\(?(?:u\.?s\.?a?|united\s+states)\)?\s+)?(?:\(?locations?\)?|states|areas|regions|cities)"
_WELCOME = r"(?:be\s+|are\s+|is\s+)?(?:considered|welcome|encouraged|eligible|accepted|open)"
_ELSEWHERE = re.compile(
    # "candidates in other (US) locations will be considered", "applicants in other states are welcome"
    rf"\b(?:candidates|applicants|people|those)\b[^.\n]{{0,40}}\b{_OTHER}\b[^.\n]{{0,40}}\b(?:will|may|can|are|is|would)\b"
    rf"[^.\n]{{0,15}}\b{_WELCOME}"
    # "we will consider candidates in other (US) locations", "also open to candidates in other US states"
    rf"|\b(?:consider|considering|welcome|open\s+to)\b[^.\n]{{0,40}}\b(?:candidates|applicants)\b[^.\n]{{0,30}}\b{_OTHER}\b"
    # "candidates outside the listed locations will be considered"
    r"|\b(?:candidates|applicants)\b[^.\n]{0,20}\boutside\s+(?:of\s+)?(?:the\s+)?(?:listed|above|these)\s+"
    r"(?:locations?|states|areas|regions)\b[^.\n]{0,30}\b(?:will|may|can|are|is)\b[^.\n]{0,15}\b" + _WELCOME,
    re.I)


def others_considered(text: str) -> bool:
    """Whether the text says candidates in places other than the listed ones are considered."""
    return bool(text and _ELSEWHERE.search(text))
