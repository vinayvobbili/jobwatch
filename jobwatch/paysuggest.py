"""The pay figure the extension suggests for a "desired salary" question: plain rules, no model call.

`suggest` answers {value, why, panel}: `value` the yearly base to put in (an int, or None for nothing), `why` the
reason shown on the form in the suggestion's popover, and `panel` the reason the side panel shows. The floor is
private: it may shape the choice and appear in `panel`, but never in `why` or anything else that goes on the page.
No other company's pay (comps) is used. Nothing is ever converted: an hourly or monthly posting, another currency,
or a job abroad whose figures aren't in dollars suggests nothing and says why.

The rules, with T your target's low end and F your floor (Settings > pay):
- a salary set in your details wins;
- posted range with its midpoint at or over T: the midpoint, to the thousand;
- the midpoint under T but the range reaching it: T;
- the range ending under T but at or over F: its top;
- the range ending under F: nothing (the panel says why);
- no posted range: T; no target: the midpoint; neither: nothing.
"""

from __future__ import annotations

import re

from . import legalanswers
from .config import Config
from .countries import normalize
from .models import Job

NUMBER = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*([kK])?")


# --- which question asks what pay you want: logic.js's salary rule and payHeld, regex for regex ---------------------

PAY_ASKED_WORDS = [
    r"\b(?:salary|compensation|remuneration)\b",
    r"\b(?:desired|expected|target|preferred|requested|ideal)(?: (?:base|annual|yearly|total|hourly))? "
    r"(?:pay\b(?! (?:frequency|date|day|schedule|period|cycle|method))|rate\b(?! of\b))",
    r"\b(?:pay|rate) (?:expectations?|requirements?)\b",
    r"\b(?:what|how much)(?: \w+){0,4} (?:looking|hoping|expecting|expect|want) to (?:make|earn|be paid)"
    r"(?=$| (?:per|a year|an hour|annually|yearly|hourly|salary|base|for this|in this (?:role|position|job)))",
]
PAY_ASKED = re.compile("|".join(PAY_ASKED_WORDS))
PAY_HELD = re.compile(r"\b(current|currently|present|previous|prior|last|most recent|recent|latest|existing|former|"
                      r"history|today|right now)\b")
PAY_RATE = re.compile(r"\b(hour|hourly|hr|per day|daily|day rate|week|weekly|month|monthly|(?:pay|billing|bill) rate|"
                      r"(?:desired|expected|target|preferred|requested|ideal) rate|"
                      r"rate (?:expectations?|requirements?))\b")
PAY_CURRENCY = re.compile(r"€|£|¥|₹|\b(eur|euros?|gbp|pounds?|cad|aud|inr|rupees?|lakhs?|lpa|chf|sek|nok|dkk|pln|jpy|"
                          r"yen|sgd|nzd|mxn|brl|zar|ctc)\b")


def pay_wanted(question: str) -> bool:
    """Whether a question is about the pay you want, in any unit: the extension's salary rule."""
    return bool(PAY_ASKED.search(normalize(question)))


def asks_pay(question: str) -> bool:
    """Whether a form's question asks for a yearly figure in dollars that you want: not the pay you have or had, a
    rate, or another currency."""
    q, raw = normalize(question), str(question or "").lower()
    if not PAY_ASKED.search(q) or PAY_HELD.search(q) or PAY_RATE.search(q):
        return False
    return not PAY_CURRENCY.search(raw) or bool(re.search(r"\b(usd|us dollars?)\b|\$", raw))


def money(n: int) -> str:
    """$170K for a whole thousand, else $170,500."""
    return f"${n // 1000}K" if n % 1000 == 0 else f"${n:,}"


def parse_amount(text: str) -> int | None:
    """The first figure in a salary written by hand: "180000", "180K", "$180,000-$195,000" -> 180000."""
    m = NUMBER.search(str(text or ""))
    if not m:
        return None
    n = float(m.group(1).replace(",", ""))
    return round(n * 1000 if m.group(2) else n)


def _nothing(panel: str) -> dict:
    return {"value": None, "why": "", "panel": panel}


def _blocked(job: Job | None) -> str:
    """Why this job's figures can't be compared with a yearly dollar target, "" when they can."""
    if not job:
        return ""
    if job.is_rate:
        return (f"The posting gives pay per {job.pay_per}; jobwatch never turns a rate into a salary, so it suggests "
                "no figure.")
    currency = (job.currency or "").upper()
    if currency and currency != "USD":
        return f"The posting's pay is in {currency}; jobwatch never converts currencies, so it suggests no figure."
    country = legalanswers.job_country(job)
    if country and country != "united states" and currency != "USD":
        return (f"The job is in {country.title()} and its posting gives no pay in US dollars; jobwatch never converts "
                "your target, so it suggests no figure.")
    return ""


def suggest(cfg: Config, job: Job | None) -> dict:
    """The pay figure for this job's application form (see the module's rules)."""
    if blocked := _blocked(job):
        return _nothing(blocked)
    own = parse_amount(cfg.applicant.salary)
    if own:
        why = f"From the expected salary in your jobwatch details: {money(own)}."
        return {"value": own, "why": why, "panel": why + " It wins over the posting's range."}
    target, floor = cfg.pay.target, cfg.pay.floor
    low, high = (job.salary_min, job.salary_max) if job and job.salary_min is not None else (None, None)
    if low is not None and not low and high:
        low = high  # the posting gave only its top
    if low is None or not high:
        if target:
            why = f"The posting gives no pay range, so I chose your target, {money(target)}."
            return {"value": target, "why": why, "panel": why}
        return _nothing("The posting gives no pay range and there's no pay target in jobwatch's settings: "
                        "yours to give.")
    span = f"The posting's range is {money(low)} to {money(high)}"
    mid = int(round((low + high) / 2, -3))
    if not target:
        why = f"{span}, so I chose the midpoint, {money(mid)}."
        return {"value": mid, "why": why, "panel": why}
    if mid >= target:
        why = f"{span}, so I chose the midpoint, {money(mid)}, which is within your target."
        return {"value": mid, "why": why, "panel": why}
    if high >= target:
        why = (f"{span}; its midpoint is under your target, so I chose your target, {money(target)}, which the "
               "range reaches.")
        return {"value": target, "why": why, "panel": why}
    if floor and high < floor:
        return _nothing(f"{span}, ending under your floor of {money(floor)}, so jobwatch suggests no figure: "
                        "yours to decide.")
    why = f"{span}, under your target, so I chose its top, {money(high)}."
    kept = (f" It is at or over your floor of {money(floor)}." if floor
            else " You've set no floor in jobwatch's settings.")
    return {"value": high, "why": why, "panel": why + kept}
