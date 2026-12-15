"""Whether a posting asks for time in an office: the one place that decides (placefit.py takes it from here).

A job whose fit score carries the scorer's reading of the posting (aireading.py) takes it from that reading: the
model read the sentence ("hybrid, multi-clouds" is a security phrase, not a work arrangement) and its quote was found
in the posting. A job with no score yet, a score made before the reading, a reading that left the arrangement out or
could not show it, or two claims that disagree, takes the pattern's (text.office_time), as does an install with no AI.
"""

from __future__ import annotations

from . import aireading
from .text import office_time as pattern


def office_time(text: str, fit: dict | None = None) -> str | None:
    """The words saying the work includes time in an office (the model's quote, or the pattern's match); None when it
    says none. `fit`: the job's fit score, when it has one."""
    claims = aireading.asks(fit, "arrangement")
    values = {a.get("value") for a in claims}
    if len(values) == 1 and (value := values.pop()) in aireading.ARRANGEMENTS:
        return None if value == "remote" else str(claims[0]["quote"])
    return pattern(text)
