"""The pay you asked for, read from the answers an application went with, into the job's `asked` (see comps.py).

Which question asks for it is paysuggest.asks_pay, the extension's rule. Only a clear yearly dollar figure or range
is taken: never "negotiable", an hourly rate, another currency, or two answers that disagree. A value you typed is
never replaced. What jobwatch filled in is remembered in the package (`asked_set`), so an edited answer carries
through, and a figure you cleared stays cleared. Applications recorded before this are read the same way when shown
(see `shown`), with nothing written.
"""

from __future__ import annotations

import re

from . import legalanswers, paysuggest
from .models import Job
from .store import STAGES, Store

_NUM = r"(?:(?:us\s?\$|\$|usd)\s?)?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(k)?"
_CLEAR = re.compile(
    rf"(?:(?:around|about|approximately|approx\.?|roughly|between|~)\s*)?{_NUM}(?:\s*(?:-|–|—|to|and)\s*{_NUM})?"
    r"(?:\s*(?:\+|usd|base(?: salary)?|salary|per year|per annum|a year|annually|annual|yearly|/\s?y(?:ea)?r))*\.?",
    re.I)
LEAST, MOST = 20_000, 5_000_000  # a yearly salary: anything outside is a rate, a typo or a bare "185"
_TOTAL = re.compile(r"\b(?:total|ote|on target)\b")
_DOLLARS_SAID = re.compile(r"\busd\b|\bus\s?\$|\bus dollars?\b", re.I)


def _figure(question: str, answer: str, job: Job) -> str:
    """The answer, as written, when it is a clear yearly figure in US dollars for a pay question, else ""."""
    answer = " ".join(str(answer or "").split())
    if not paysuggest.asks_pay(question) or not (m := _CLEAR.fullmatch(answer)):
        return ""
    low, low_k, high, high_k = m.groups()
    k = 1000 if low_k or high_k else 1
    values = [float(n.replace(",", "")) * (k if float(n.replace(",", "")) < 1000 else 1) for n in (low, high) if n]
    if not all(LEAST <= v <= MOST for v in values) or values != sorted(values):
        return ""
    # "$" on a job paid in another currency, or abroad, may not mean US dollars
    country = legalanswers.job_country(job)
    abroad = not job.currency and country not in ("", "united states")
    elsewhere = (job.currency or "USD").upper() != "USD" or abroad
    if elsewhere and not _DOLLARS_SAID.search(f"{question} {answer}"):
        return ""
    return f"{answer.rstrip('.')} total" if _TOTAL.search(question.lower()) else answer.rstrip(".")


def from_answers(answers: list[dict], job: Job) -> str:
    """The pay a form's answers ask for, "" when they give none or more than one."""
    found = {f for a in answers if (f := _figure(str(a.get("question") or ""), a.get("answer"), job))}
    return found.pop() if len(found) == 1 else ""


def _decide(typed: str, ours: str, figure: str) -> str:
    """What `asked` should be, given what is kept, what jobwatch last filled in and what the answers now say."""
    if typed:
        return figure if typed == ours else typed  # ours follows the answer; yours stays
    return "" if figure == ours else figure  # the same figure as before, now empty: you cleared it


def shown(store: Store, job: Job, rec: dict, comp: dict | None) -> dict | None:
    """`comp` with `asked` as it should read for this job, written nowhere."""
    if rec.get("status") not in STAGES and not rec.get("applied_at"):
        return comp
    pkg = store.package(job.key)
    typed = (comp or {}).get("asked") or ""
    asked = _decide(typed, pkg.asked_set(), from_answers(pkg.data()["answers"], job))
    return comp if asked == typed else {**(comp or {}), "asked": asked or None}


def you_asked(store: Store, key: str) -> str | None:
    """What the job's "You asked" reads, None when nothing."""
    job, rec = store.find(key)
    return (shown(store, job, rec, store.comp(job.key)) or {}).get("asked")


def keep(store: Store, key: str):
    """Set the job's `asked` from the answers it was sent with. Nothing happens before it was sent."""
    job, rec = store.find(key)
    if rec.get("status") not in STAGES and not rec.get("applied_at"):
        return
    pkg = store.package(job.key)
    typed = (store.comp(job.key) or {}).get("asked") or ""
    ours, figure = pkg.asked_set(), from_answers(pkg.data()["answers"], job)
    asked = _decide(typed, ours, figure)
    if asked != typed:
        store.set_comp(job.key, asked=asked)
        pkg.keep_asked_set(asked)
