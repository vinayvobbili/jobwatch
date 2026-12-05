"""What a job site shows about a posting outside its description: the pay chip under the title ("$150K/yr",
"$60/hr - $70/hr") and how long ago it was posted ("2 weeks ago", "Reposted 3 days ago"), as LinkedIn's page, its
alert emails and job lists write them.

A pay or a date taken from here is marked as such (Job.pay_from_card, Job.posted_approx), only ever fills a gap, and
gives way to the company's own board when that is read later (Store.set_description). The date is worked out from the
relative age and the day it was said, so it is approximate and shown as "about".

`chrome-extension/read-posting.js` (topCard) reads the same two lines from a page; tests/test_pagecard.py holds the two
to the same answers."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from .text import annual, sane_pay

_FIGURE = r"\$\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*([kK])?"
_UNIT = r"(?:\s*/\s*(yr|year|hr|hour)\b|\s+(?:a|an|per)\s+(year|hour)\b)"
# The whole line is the pay: a sentence mentioning money is never one. The SAME pattern as read-posting.js's CARD_PAY.
_PAY = re.compile(rf"{_FIGURE}{_UNIT}?(?:\s*(?:-|–|—|to)\s*{_FIGURE}{_UNIT}?)?", re.I)
# The whole segment is the posting's age. "Active 3 days ago" is the employer's activity, not the posting's age.
# The SAME pattern as read-posting.js's CARD_AGE.
_AGE = re.compile(r"(?:(?:re)?posted\s+)?(?:(\d{1,3})\+?\s+(second|minute|hour|day|week|month|year)s?\s+ago"
                  r"|(just now|just posted|today)|(yesterday))", re.I)
_DAYS = {"second": 1 / 86400, "minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30, "year": 365}


def card_pay(line: str) -> tuple[int, int, str] | None:
    """(low, high, per) of a pay line that is nothing but the pay, in the year's terms (per "hour" for a wage turned
    into its year, as text.parse_pay gives it); None for anything else, a figure that doesn't say per year or per hour
    included."""
    m = _PAY.fullmatch(" ".join(str(line or "").split()))
    if not m:
        return None
    units = [u.lower() for u in (m.group(3), m.group(4), m.group(7), m.group(8)) if u]
    if not units:
        return None
    per = "hour" if units[0] in ("hr", "hour") else ""
    if any((u in ("hr", "hour")) != bool(per) for u in units):
        return None

    def amount(figure: str, k: str | None) -> float:
        return float(figure.replace(",", "")) * (1000 if k else 1)

    low = amount(m.group(1), m.group(2))
    high = amount(m.group(5), m.group(6) or m.group(2)) if m.group(5) else low
    if per:
        low, high = annual(low, "hour"), annual(high, "hour")
    if high < low or not (kept := sane_pay(low, high)):
        return None
    return (*kept, per)


def is_age(words: str) -> bool:
    """Whether these words are a posting's age and nothing else ("Reposted 3 days ago", "Just posted")."""
    return bool(_AGE.fullmatch(" ".join(str(words or "").split())))


def posted_ago(words: str, said_at: datetime) -> datetime | None:
    """About when a posting said to be `words` old at `said_at` was posted: "2 weeks ago" is 14 days before. A month
    is 30 days, "30+ days ago" is 30. None when the words aren't an age."""
    m = _AGE.fullmatch(" ".join(str(words or "").split()))
    if not m:
        return None
    if m.group(1):
        return said_at - timedelta(days=int(m.group(1)) * _DAYS[m.group(2).lower()])
    return said_at - timedelta(days=1 if m.group(4) else 0)


def top_card(top: str) -> tuple[str, str]:
    """(pay, age) as LinkedIn's page writes them above the description: the line under the title holds the age among
    "·" separated words ("United States · 2 weeks ago · Over 100 applicants"), and the chips follow it, each on its
    own line, up to the Apply and Save buttons. Each is "" when the page shows none. Only lines after the age line are
    looked at, so a figure elsewhere on the page is never taken for the job's pay."""
    lines = [" ".join(x.split()) for x in str(top or "").splitlines()]
    lines = [x for x in lines if x]
    for i, line in enumerate(lines):
        age = next((w.strip() for w in line.split("·") if is_age(w.strip())), "") if "·" in line else ""
        if not age:
            continue
        for chip in lines[i + 1:i + 1 + _CHIP_LINES]:
            if _CHIPS_END.match(chip):
                break
            if card_pay(chip):
                return chip, age
        return "", age
    return "", ""


_CHIP_LINES = 10
# The same words as read-posting.js's CHIPS_END
_CHIPS_END = re.compile(r"(?:easy apply|apply\b|save\b|saved\b|use ai\b|about the job|people you|meet the)", re.I)
