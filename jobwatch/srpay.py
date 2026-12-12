"""The pay a SmartRecruiters posting page shows in its details list, outside the description:
"Compensation: USD 95150 - USD 158510 - yearly", each figure in a span marked salary-value with its number in
data-value. The company's own Posting API has the same pay, but robots.txt closes that host to crawlers."""

from __future__ import annotations

import re

from .text import annual

_LINE = re.compile(r'<li[^>]*>\s*Compensation:(.*?)</li>', re.S | re.I)
_FIGURE = re.compile(r'<span[^>]*salary-value[^>]*data-value="([\d.]+)"[^>]*>')
_CURRENCY = re.compile(r"\b([A-Z]{3})\b")
_PERIODS = {"yearly": "year", "annually": "year", "monthly": "month", "weekly": "week", "daily": "day",
            "hourly": "hour"}


def reread(store, key: str | None = None, get=None) -> tuple[int, int]:
    """Read again the page of each stored SmartRecruiters job that has no posted pay (just `key`'s, when given) and
    keep the pay it shows. Returns (jobs found with one, jobs read)."""
    from . import sources
    get = get or sources.get_text
    jobs = [store.find(key)[0]] if key else [j for j, _ in store.jobs(include_closed=True)]
    found = tried = 0
    for job in jobs:
        if job.source != "smartrecruiters" or job.salary_min is not None:
            continue
        tried += 1
        try:
            page = get(sources.SMARTRECRUITERS_JOB.format(board=job.company, id=job.id)) or ""
        except sources.SourceError:
            continue
        if shown := page_pay(page):
            job.set_pay(shown[0], shown[1], shown[3], shown[2])
            store.update(job)
            found += 1
    return found, tried


def page_pay(page: str) -> tuple[int, int, str, str] | None:
    """(yearly low, yearly high, period, currency) of the compensation line in the posting's page; period is ""
    for a yearly pay, else the rate (month, week, day, hour). None when the page shows none."""
    line = _LINE.search(page or "")
    if not line:
        return None
    figures = [float(f) for f in _FIGURE.findall(line.group(1))]
    if not figures:
        return None
    text = re.sub(r"<[^>]+>", " ", line.group(1))
    currency = (_CURRENCY.search(text) or [None, "USD"])[1]
    per = next((p for word, p in _PERIODS.items() if word in text.lower()), "year")
    low, high = figures[0], figures[-1]
    return annual(low, per), annual(high, per), "" if per == "year" else per, currency
