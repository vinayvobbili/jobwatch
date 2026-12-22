"""The scorer's stored reading of a posting (aireading.py), as the answer to what a pattern would be asked: one small
helper per consumer, each taking the model's field when the job's fit score has a claim of that kind (its quote was
found in the posting) and the pattern's answer otherwise (no score, an older score, a kind the model left out or
could not show, or claims that disagree). Same rule as arrangement.py.

  remote_states_in_text  eligibility   "places" gives the states its quote names; "us", "anywhere" and "open" give none
  open_to_others         eligibility   "open": listed places, but other US locations are considered too
  sponsorship_refused    sponsorship   "notoffered" gives the quote; "offered" gives none
  relocation_asked       relocation    "required" gives the quote; an offer or a "no relocation" gives none
  on_site_asked          arrangement   "onsite" or "hybrid" gives the quote; "remote" gives none
  dollar_pay, parse_pay  pay           the one range the model quoted

Not here: remote_offer (remote "by arrangement" or on request is no field of the reading), and citizenship (the
authorization field says a right to work is needed, not that it takes citizenship).
"""

from __future__ import annotations

import re

from . import aireading, arrangement, officescope
from .openplaces import others_considered
from .text import LOWEST, annual, state_list
from .text import dollar_pay as pattern_pay
from .text import parse_pay as pattern_parse_pay
from .text import remote_states_in_text as pattern_states

_CAP = 120  # the most of a quote shown as a hard requirement's words


def _phrase(quote: str) -> str:
    return " ".join(quote.split())[:_CAP]


def _only(fit: dict | None, kind: str) -> tuple[list[dict], set]:
    claims = aireading.asks(fit, kind)
    return claims, {c.get("value") for c in claims}


def open_to_others(text: str, fit: dict | None = None) -> bool:
    """Whether a remote posting that lists some places says candidates elsewhere in the US are considered too, so its
    listed places limit nothing: the model's "open" reading (jw_eligibility_open), else the pattern's
    (openplaces.others_considered)."""
    claims, values = _only(fit, "eligibility")
    if claims:
        return values == {"open"}
    return others_considered(text)


def remote_states_in_text(text: str, fit: dict | None = None) -> list[str]:
    """The states a posting's text limits a remote job to; [] when it doesn't (text.remote_states_in_text)."""
    claims, values = _only(fit, "eligibility")
    if len(values) == 1:
        value = values.pop()
        if value in ("us", "anywhere", "open"):
            return []
        if value == "places" and len(claims) == 1 and (states := _quoted_states(str(claims[0]["quote"]))):
            return states
    return pattern_states(text)


def _quoted_states(quote: str) -> list[str]:
    """The states in the part of a quote that follows "in", "from" or a colon: the list the sentence limits to."""
    tail = re.split(r"\b(?:in|from|within|to|of)\b|:", quote, maxsplit=1, flags=re.I)[-1]
    return list(dict.fromkeys(state_list(tail.rstrip(". ")) or []))


def _said(quote: str) -> tuple[str, None]:
    return _phrase(quote), None


def _found(pattern: str, text: str) -> tuple[str, re.Match | None]:
    """What a hardreqs pattern finds in the text (imported here, as hardreqs imports this module)."""
    from . import hardreqs
    m = getattr(hardreqs, pattern).search(text)
    return (hardreqs._phrase(m), m) if m else ("", None)


# Each of these gives (the words, the pattern's match): the match is None for the model's quote (a whole sentence of
# the posting already), and both are empty when the posting doesn't say it.

def sponsorship_refused(text: str, fit: dict | None = None) -> tuple[str, re.Match | None]:
    """The posting's words saying it won't sponsor a visa (hardreqs._NO_SPONSOR)."""
    claims, values = _only(fit, "sponsorship")
    if claims:
        no = next((c for c in claims if c.get("value") == "notoffered"), None)
        return _said(no["quote"]) if no and "offered" not in values else ("", None)
    return _found("_NO_SPONSOR", text)


def relocation_asked(text: str, fit: dict | None = None) -> tuple[str, re.Match | None]:
    """The posting's words asking you to relocate, not offering help moving (hardreqs._RELOCATE)."""
    claims, _ = _only(fit, "relocation")
    if claims:
        asked = next((c for c in claims if c.get("value") == "required"), None)
        return _said(asked["quote"]) if asked else ("", None)
    return _found("_RELOCATE", text)


def on_site_asked(text: str, fit: dict | None = None) -> tuple[str, re.Match | None]:
    """The posting's words asking for you in an office (hardreqs._ON_SITE)."""
    claims = arrangement.claims(text, fit)
    values = {c.get("value") for c in claims}
    if len(values) == 1 and (value := values.pop()) in aireading.ARRANGEMENTS:
        return ("", None) if value == "remote" else _said(claims[0]["quote"])
    from . import hardreqs  # as in _found
    m = next((m for m in hardreqs._ON_SITE.finditer(text) if not officescope.scoped(text, m)), None)
    return (hardreqs._phrase(m), m) if m else ("", None)


def _model_pay(fit: dict | None) -> tuple[int, int, str, str] | None:
    """The one pay range the model quoted, as (yearly low, yearly high, the rate it came from or "", currency)."""
    found = model_pay(fit)
    return found[:4] if found else None


def model_pay(fit: dict | None) -> tuple[int, int, str, str, bool] | None:
    """_model_pay's range and whether the model said it runs from the lowest-paid geographic market to the highest."""
    claims = aireading.asks(fit, "pay")
    if len(claims) == 1 and (c := claims[0]) and c.get("period") in aireading.PERIODS:
        low, high = annual(c["low"], c["period"]), annual(c["high"], c["period"])
        if LOWEST <= low <= high:
            return low, high, "" if c["period"] == "year" else c["period"], c["currency"], bool(c.get("markets"))
    return None


def dollar_pay(text: str, fit: dict | None = None) -> tuple[int, int, str, str] | None:
    """text.dollar_pay's (yearly low, yearly high, "hour" when it was an hourly wage else "", currency); the model's
    range when it quoted exactly one that comes to a yearly pay, else the pattern's."""
    return _model_pay(fit) or pattern_pay(text)


def parse_pay(text: str, fit: dict | None = None) -> tuple[int, int, str] | None:
    """text.parse_pay's (yearly low, yearly high, rate); the model's range only when it is in dollars."""
    if (found := _model_pay(fit)) and found[3] == "USD":
        return found[:3]
    return pattern_parse_pay(text)
