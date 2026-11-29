"""Apply next: the order to apply to the queued jobs in, and why each one is where it is.

An order, not a go: nothing here changes who is queued or any status, and it never blocks an application. Every job
gets its reasons, said in plain words, and the order is a plain comparison of those reasons in this priority, never a
hidden score:

  1. Referral: a job where you know someone goes first, so you can ask for the referral before you apply. More
     people first, then the closest tie (contacts.strength).
  2. Freshness: newer postings first, in bands (3, 7, 14, 30 and 60 days): the first days get the most looks. A
     posting with no date counts as two weeks old (never fresh), by when jobwatch first saw it past a month.
  3. Value if offered: the posted pay against pay.floor (or the watchlist's filters.min_salary), then the fit score,
     then the fewest hard gaps, then the fewest missing must-haves.
  4. Ties: the newer posting, then the key.

Two things sit apart from that, below the other jobs (each group follows the same rules inside): a weak role (no fit
score, or under STRONG_FIT) at a company where you already have an application in flight, applied to BUSY roles this
past week or were turned down TURNED_DOWN times is flagged and held back (advice.History is the company logic the
card's advice uses; a strong fit there is only flagged), and last of all a posting that may have closed (found closed
once) or is over OLD_DAYS days old, flagged "check it is still open".

Not now, with the reason, and left out of the order: a posting that is closed, the same opening as one you
already applied to, skipped or queued earlier (a possible duplicate of an application too), and a job whose note says
it is out of the queue or on hold ("2026-11-02: Out of the queue ..."; a later "Back in the queue" lifts it).

There is no switch for pausing applications: the pace setting is advice, so no banner is shown for one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from .advice import BUSY, TURNED_DOWN, History
from .config import Config
from .store import STAGES, Store, closed_state
from .watch import STRONG_FIT, Entry, plural

TOP = 5            # the jobs the Apply next block names
OLD_DAYS = 60      # a posting this old (or older) may be gone: check it is still open
BANDS = (3, 7, 14, 30, OLD_DAYS)  # freshness bands, in days: up to 3, up to 7, ...
UNKNOWN_BAND = 2   # a posting with no date sorts with the 8-14 day band (never fresh)
NORMAL, HELD_BACK, CHECK = 0, 1, 2  # the groups: everything else, a weak role at a busy company, a posting to check

HOLD = re.compile(r"out of the queue|on hold|hold off", re.I)       # a note line that takes a job out for now
RELEASE = re.compile(r"back in the queue|back in queue|in the queue again|off hold|resume", re.I)
DATED = re.compile(r"(?=\b\d{4}-\d{2}-\d{2}:\s)")                   # where a note's lines start (Store.add_note)


@dataclass
class Reason:
    rule: str   # referral, fresh, pay, fit, gaps (why it is here) or open, company, duplicate, held (to look at first)
    text: str

    def to_dict(self) -> dict:
        return {"rule": self.rule, "text": self.text}


@dataclass
class Pick:
    entry: Entry
    reasons: list[Reason] = field(default_factory=list)  # why it is here, in priority order
    flags: list[Reason] = field(default_factory=list)    # what to look at first
    rank: int | None = None                              # 1 for the job to apply to first; None when not now
    not_now: str = ""                                    # why it is left out of the order
    group: int = NORMAL
    key: tuple = ()                                      # what it was sorted by

    @property
    def line(self) -> str:
        """One plain line: "You know 3 people there; posted 4 days ago; pay above your floor; fit 94". A job that is
        not now says why instead."""
        if self.not_now:
            return self.not_now
        text = "; ".join(r.text for r in [*self.reasons, *self.flags])
        return text[:1].upper() + text[1:]

    def to_dict(self) -> dict:
        return {"rank": self.rank, "not_now": self.not_now or None, "line": self.line,
                "reasons": [r.to_dict() for r in self.reasons], "flags": [r.to_dict() for r in self.flags]}


@dataclass
class Order:
    ranked: list[Pick]    # apply to the first one first
    not_now: list[Pick]   # left out of the order, each with its reason

    @property
    def picks(self) -> list[Pick]:
        """Every job: the order, then the ones not now."""
        return [*self.ranked, *self.not_now]

    def top(self, n: int = TOP) -> list[Pick]:
        return self.ranked[:n]

    def by_key(self) -> dict[str, Pick]:
        return {p.entry.job.key: p for p in self.picks}


def _stamp(text: str | None) -> datetime | None:
    if not text:
        return None
    when = datetime.fromisoformat(text)
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _basis(entry: Entry) -> datetime | None:
    """When the posting went up, else when jobwatch first saw it."""
    return entry.job.posted or _stamp(entry.record.get("first_seen"))


def _band(days: int) -> int:
    return next((i for i, edge in enumerate(BANDS) if days <= edge), len(BANDS))


def _ago(days: int) -> str:
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


def held(note: str | None) -> str:
    """What the job's note says about being out of the queue now: the line that took it out ("Out of the queue 11/2:
    ... Next slot ~12/27."), or "" when the latest such line was lifted or there is none."""
    why = ""
    for line in DATED.split(note or ""):
        text = re.sub(r"^\d{4}-\d{2}-\d{2}:\s*", "", line).strip()
        if HOLD.search(text):
            why = text
        elif RELEASE.search(text):
            why = ""
    return why


def _freshness(entry: Entry, now: datetime) -> tuple[int, Reason | None, int | None]:
    """(band, the reason, the posting's age in days or None when it has no date)."""
    job = entry.job
    if job.posted:
        age = job.age_days(now)
        text = f"posted {_ago(age)}"
        return _band(age), Reason("fresh", text), age
    seen = _stamp(entry.record.get("first_seen"))
    tracked = max(0, (now - seen).days) if seen else 0
    band = UNKNOWN_BAND if tracked <= BANDS[3] else len(BANDS) - 1
    return band, Reason("fresh", "posting date unknown"), None


def _pay(entry: Entry, floor: int) -> tuple[int, Reason | None]:
    """(3 the low end reaches the floor, 2 the range reaches it, 1 no pay posted or no floor set, 0 under it)."""
    if not floor:
        return 1, None
    job = entry.job
    low, top = job.salary_min, job.salary_max or job.salary_min
    if not top:
        return 1, Reason("pay", "pay not posted")
    if low and low >= floor:
        return 3, Reason("pay", "pay above your floor")
    if top >= floor:
        return 2, Reason("pay", "pay range reaches your floor")
    return 0, Reason("pay", "pay under your floor")


def _weak(entry: Entry) -> bool:
    fit = entry.fit
    if not fit or fit.get("score") is None or fit["score"] < STRONG_FIT:
        return True
    total = fit.get("must_haves_total") or 0
    return bool(total) and fit.get("must_haves_met", 0) * 2 < total


def _company(entry: Entry, history: History) -> list[Reason]:
    """What the company already has from you: applications in flight, a busy week, rejections."""
    name = entry.job.display_company
    out = []
    if flying := history.in_flight(entry):
        out.append(Reason("company", f"{plural(len(flying), 'application')} already in flight at {name}"))
    if (n := history.applied_lately(entry)) >= BUSY:
        out.append(Reason("company", f"you applied to {plural(n, 'role')} at {name} this past week"))
    if (n := history.turned_down(entry)) >= TURNED_DOWN and not history.talking(entry):
        out.append(Reason("company", f"{name} has turned you down {n} times"))
    return out


def _excluded(entry: Entry) -> str:
    """Why this job is not in the order now, or "" when it is."""
    rec, d = entry.record, entry.duplicate
    if rec.get("status") in STAGES:
        return "Already applied: it is not in the queue"
    if closed_state(rec) == "closed":
        return "The posting is closed"
    if why := held(rec.get("note")):
        return f"On hold: {why}"
    if d and not d.back and not d.reposted:
        other = d.other.title
        if d.strong and d.applied:
            return f"Already applied {d.day}: same opening as {other}"
        if d.strong and d.status == "skipped":
            return f"You skipped the same opening ({other}) on {d.day}"
        if d.strong and d.status in ("queued", "snoozed"):
            # the pair flags each other: the one queued first stays in the order
            mine = (rec.get("status_at") or "", entry.job.key)
            if mine > (d.record.get("status_at") or "", d.other.key):
                return f"Same opening as {other}, which you {d.status} {d.day}: apply to that one"
        elif not d.strong and d.applied:
            return f"Possible duplicate of your {d.day} application ({other}): check it is a different opening"
    return ""


def order(cfg: Config, store: Store, entries: list[Entry], now: datetime | None = None) -> Order:
    """The jobs in the order to apply to them (see the module's doc). `entries`: the queue (watch.queue)."""
    now = now or datetime.now(UTC)
    history = History(store, today=now.astimezone().date(), quiet=cfg.quiet)
    ranked, left = [], []
    for e in entries:
        if why := _excluded(e):
            left.append(Pick(e, not_now=why))
            continue
        ranked.append(_pick(cfg, e, history, now))
    ranked.sort(key=lambda p: p.key)
    for n, p in enumerate(ranked, 1):
        p.rank = n
    left.sort(key=lambda p: (-(_basis(p.entry) or datetime.min.replace(tzinfo=UTC)).timestamp(), p.entry.job.key))
    return Order(ranked, left)


def _pick(cfg: Config, e: Entry, history: History, now: datetime) -> Pick:
    job, fit = e.job, e.fit
    reasons, flags = [], []
    people = e.contacts
    if people:
        reasons.append(Reason("referral", f"You know {len(people)} {'person' if len(people) == 1 else 'people'} there"))
    band, fresh, age = _freshness(e, now)
    if fresh:
        reasons.append(fresh)
    pay, pay_reason = _pay(e, cfg.pay.floor or cfg.filters_for(job).min_salary or 0)
    if pay_reason:
        reasons.append(pay_reason)
    score = round(fit["score"]) if fit and fit.get("score") is not None else None
    reasons.append(Reason("fit", f"fit {score}" if score is not None else "not scored yet"))
    hard = sum(1 for t in (fit or {}).get("gap_tiers") or [] if t.get("tier") == "hard")
    missing = max(0, (fit or {}).get("must_haves_total", 0) - (fit or {}).get("must_haves_met", 0))
    if hard:
        reasons.append(Reason("gaps", plural(hard, "hard gap")))
    elif missing:
        reasons.append(Reason("gaps", plural(missing, "must-have gap")))

    group = NORMAL
    if closed_state(e.record) == "checking" or (age is not None and age > OLD_DAYS):
        group = CHECK
        flags.append(Reason("open", "the posting may have closed: check it is still open"
                            if closed_state(e.record) == "checking" else "check it is still open"))
    busy = _company(e, history)
    flags += busy
    if busy and _weak(e) and group == NORMAL:
        group = HELD_BACK
        flags.append(Reason("held", "a weaker role there, so it ranks lower"))
    if (d := e.duplicate) and (not d.strong or d.back or d.reposted):  # the one queued first isn't flagged for the twin
        flags.append(Reason("duplicate", d.label[:1].lower() + d.label[1:]))

    basis = _basis(e)
    when = -(basis.timestamp() if basis else 0)
    key = (group, -len(people), -max((p.get("strength", 0) for p in people), default=0), band, -pay,
           -(score if score is not None else -1), hard, missing, when, job.key)
    return Pick(e, reasons, flags, group=group, key=key)
