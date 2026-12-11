"""Whose pay a posted range is. A posting may give one state's range ("California Salary Range: ...") for a job that
is somewhere else: the pay is then shown as that state's."""

from __future__ import annotations

import re
from functools import lru_cache

from .text import _RANGE, STATES, _dollars, _range_label, is_remote, us_states

_WIDE = re.compile(r"(?i:united states|\bnationwide\b|\banywhere\b)|\bUSA?\b")


@lru_cache(maxsize=4096)
def _state_of_range(text: str, low: int, high: int) -> str:
    """The one state the words introducing the range low-high name, "" for none or several."""
    end = 0
    for m in _RANGE.finditer(text):
        found = (_dollars(m.group(1), m.group(2)), _dollars(m.group(3), m.group(4) or m.group(2)))
        label, end = _range_label(text, end, m.start()), m.end()
        if found == (low, high):
            states = us_states(label)
            return states[0] if len(states) == 1 else ""
    return ""


def elsewhere(text: str, low: int, high: int, locations: list[str]) -> str:
    """The state's name when the posted range low-high is introduced as that state's and none of the job's places is
    in it: each names other states, or is remote or the whole country. "" otherwise, or when a place can't be told."""
    if not (text and locations and (code := _state_of_range(text, low, high))):
        return ""
    for place in locations:
        states = us_states(place)
        if code in states or not (states or is_remote(place) or _WIDE.search(place)):
            return ""
    return STATES[code]
