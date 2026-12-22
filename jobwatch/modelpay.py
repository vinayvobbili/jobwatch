"""The fit scorer's pay read, kept on the job. The scoring call already returns the posting's pay range as fields of its
own (aireading's jw_pay item: low, high, currency, period, and whether the range spans geographic markets), checked
against the posting's words. Kept here as the job's pay, marked "model", with a hash of the text it read: a later read
of the same text by the pattern (text.dollar_pay, the last resort) never replaces it, and a board's next fetch keeps
it (carry). No model call of its own: an unscored job keeps the pattern's answer until it is scored.

Replaces only a pay read from words: none, the pattern's ("text"), or a job site's card. A board's own pay field and
one set by hand stay.
"""

from __future__ import annotations

import copy
import hashlib

from .aifields import model_pay
from .models import Job
from .text import sane_pay

MODEL = "model"


def text_hash(text: str) -> str:
    """A short hash of a posting's text: which text a model read of its pay belongs to."""
    return hashlib.sha256((text or "").encode()).hexdigest()[:16]


def _replaceable(job: Job) -> bool:
    return job.salary_min is None or job.pay_from_card or job.pay_read in ("text", MODEL)


def keep(job: Job, fit: dict | None) -> bool:
    """Set the job's pay from the model's reading in `fit` (a fit score, or {"reading": ...}) when it has one and the
    job's pay may be replaced. True when the job changed."""
    if not (found := model_pay(fit)) or not _replaceable(job) or not sane_pay(*found[:2]):
        return False
    low, high, per, currency, markets = found
    before = _pay_fields(job)
    job.set_pay(low, high, currency, per)
    job.pay_read, job.pay_text, job.pay_markets = MODEL, text_hash(job.description), markets
    return _pay_fields(job) != before


def would_keep(job: Job, fit: dict | None) -> bool:
    """Whether keep would change the job's pay (the job itself is left as it is)."""
    return job.pay_read != MODEL and keep(copy.deepcopy(job), fit)


def _pay_fields(job: Job) -> tuple:
    return (job.salary_min, job.salary_max, job.currency, job.pay_per, job.pay_from_card, job.pay_read, job.pay_text,
            job.pay_markets)


def carry(old: Job, new: Job) -> None:
    """A board's fresh copy of a job (`new`) keeps the model's pay `old` had, while its text is the one the model read
    and the board gave no pay field of its own."""
    if old.pay_read != MODEL or old.pay_text != text_hash(new.description) or not _replaceable(new):
        return
    new.salary_min, new.salary_max, new.currency, new.pay_per = old.salary_min, old.salary_max, old.currency, \
        old.pay_per
    new.pay_from_card = False
    new.pay_read, new.pay_text, new.pay_markets = MODEL, old.pay_text, old.pay_markets
