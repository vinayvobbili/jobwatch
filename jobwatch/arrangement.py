"""Whether a posting asks for time in an office: the one place that decides (placefit.py takes it from here).

A job whose fit score carries the scorer's reading of the posting (aireading.py) takes it from that reading: the
model read the sentence ("hybrid, multi-clouds" is a security phrase, not a work arrangement) and its quote was found
in the posting. A job with no score yet, a score made before the reading, a reading that left the arrangement out or
could not show it, or two claims that disagree, takes the pattern's (text.office_time), as does an install with no AI.

Neither counts wording about other roles ("hybrid for our office-based roles": officescope.py), in a score made before
the model was told so either.
"""

from __future__ import annotations

from . import aireading, officescope
from .text import office_time as pattern


def claims(text: str, fit: dict | None = None) -> list[dict]:
    """The model's arrangement claims that are about this role."""
    return [c for c in aireading.asks(fit, "arrangement")
            if c.get("value") == "remote" or not officescope.quote_scoped(str(c["quote"]), text)]


def office_time(text: str, fit: dict | None = None) -> str | None:
    """The words saying the work includes time in an office (the model's quote, or the pattern's match); None when it
    says none. `fit`: the job's fit score, when it has one."""
    said = claims(text, fit)
    values = {a.get("value") for a in said}
    if len(values) == 1 and (value := values.pop()) in aireading.ARRANGEMENTS:
        return None if value == "remote" else str(said[0]["quote"])
    return pattern(text)
