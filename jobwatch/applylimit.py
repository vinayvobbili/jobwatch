"""A company's limit on applications ("we limit applicants to 2 applications across all roles per 60 days"), and how
yours stand against it: used N of M, the days they were sent, and the day the next one is allowed.

Only the person says a company has one (`jobwatch limit set`, the set_company_limit tool): nothing here is guessed.
Every application at the company counts from the day it was applied, whatever became of it (a rejection or a
withdrawal still counts: the employer counts what was sent), until `days` days have passed. With all `max` used, the
next slot opens on the day the oldest of them leaves the window.

One Book is read for a batch of jobs and answers for each of them (standing): the cards, the job dialog's Why, Apply
next's "Not now", the overnight picker and Batch Prepare all ask it, so they say the same thing.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from .localday import local_day


# store.py reads SCHEMA and rename, and dupes.py imports the store: the names come from dupes when first asked for
def company_key(name: str) -> str:
    from .dupes import company_key as key
    return key(name)


def companies(job) -> set[str]:
    from .dupes import companies as names
    return names(job)

SCHEMA = """
CREATE TABLE IF NOT EXISTS apply_limits (
    company TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    max INTEGER NOT NULL,
    days INTEGER NOT NULL,
    source TEXT NOT NULL,
    set_at TEXT NOT NULL
);
"""

SOURCES = ("set", "detected")  # said by the person; read from a form's refusal
# The statuses that are an application sent (store.STAGES; kept here so this module needs no store import)
SENT = ("applied", "screening", "interviewing", "offer", "rejected", "withdrawn", "closed")


@dataclass(frozen=True)
class Limit:
    name: str    # the company as the person wrote it
    max: int     # applications allowed in the window
    days: int    # the window, in days
    source: str  # SOURCES

    @property
    def rule(self) -> str:
        """ "2 applications per 60 days" """
        return f"{self.max} application{'' if self.max == 1 else 's'} per {self.days} days"

    def to_dict(self) -> dict:
        return {"company": self.name, "max": self.max, "days": self.days, "source": self.source, "rule": self.rule}


def short_day(day: str) -> str:
    """ "2026-11-04" -> "Nov 4" """
    d = date.fromisoformat(day)
    return f"{d:%b} {d.day}"


@dataclass(frozen=True)
class Standing:
    """How the applications at one company stand against its limit."""
    limit: Limit
    used: tuple[str, ...]   # the days applied (YYYY-MM-DD) inside the window, oldest first
    opens: str | None       # the day the next one is allowed, when every slot is used; None while one is left

    @property
    def full(self) -> bool:
        return len(self.used) >= self.limit.max

    @property
    def left(self) -> int:
        return max(0, self.limit.max - len(self.used))

    @property
    def chip(self) -> str:
        """ "2 of 2 used, opens Jan 3" or "1 of 2 used, 1 left" """
        used = f"{len(self.used)} of {self.limit.max} used"
        return f"{used}, opens {short_day(self.opens)}" if self.full and self.opens else f"{used}, {self.left} left"

    @property
    def sent(self) -> str:
        """ "Nov 4, Dec 1" """
        return ", ".join(short_day(d) for d in self.used)

    @property
    def why(self) -> str:
        """The reason to hold off, as advice and Apply next say it."""
        n = len(self.used)
        return (f"{self.limit.name} takes {self.limit.rule} and you sent {n} ({self.sent}): the next one opens "
                f"{short_day(self.opens)}") if self.full and self.opens else ""

    def to_dict(self) -> dict:
        return {**self.limit.to_dict(), "used": list(self.used), "used_n": len(self.used), "full": self.full,
                "left": self.left, "opens": self.opens, "chip": self.chip, "why": self.why or None}


def standing(limit: Limit, applied: list[str], today: date) -> Standing:
    """The limit against the days applied there (any order; "" and unreadable days are left out): the ones inside
    the window (fewer than `days` days ago), and, with all used, the day enough of them leave it to free one."""
    days = [d for d in map(local_day, applied) if d]
    # the same day twice is two applications: each one counts, not each day
    counted = sorted(d for d in days if 0 <= (today - date.fromisoformat(d)).days < limit.days)
    opens = None
    if len(counted) >= limit.max:
        oldest = counted[len(counted) - limit.max]  # once it leaves the window, one slot is free
        opens = (date.fromisoformat(oldest) + timedelta(days=limit.days)).isoformat()
    return Standing(limit, tuple(counted), opens)


# -- kept per company in the state file

def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def set_limit(db: sqlite3.Connection, company: str, most: int, days: int, source: str = "set") -> Limit:
    """Keep a company's limit (any spelling of its name finds it again: dupes.company_key)."""
    if not (key := company_key(company)):
        raise ValueError("a limit needs a company name")
    if most < 1 or days < 1:
        raise ValueError("the limit needs at least 1 application and a window of at least 1 day")
    if source not in SOURCES:
        raise ValueError(f"source must be {' or '.join(SOURCES)}")
    with db:
        db.execute("INSERT OR REPLACE INTO apply_limits (company, name, max, days, source, set_at) "
                   "VALUES (?, ?, ?, ?, ?, ?)", (key, company.strip(), most, days, source, _now()))
    return Limit(company.strip(), most, days, source)


def clear(db: sqlite3.Connection, company: str) -> bool:
    """Forget a company's limit; False when it had none."""
    with db:
        return db.execute("DELETE FROM apply_limits WHERE company=?", (company_key(company),)).rowcount > 0


def limits(db: sqlite3.Connection) -> dict[str, Limit]:
    """{company key: limit} for every company with one ({} for a state file from before limits were kept)."""
    try:
        rows = db.execute("SELECT company, name, max, days, source FROM apply_limits ORDER BY name").fetchall()
    except sqlite3.OperationalError:
        return {}
    return {r[0]: Limit(r[1], r[2], r[3], r[4]) for r in rows}


def rename(db: sqlite3.Connection, old: str, new: str):
    """Carry a company's limit over to its new name (store.rename_company)."""
    db.execute("UPDATE OR IGNORE apply_limits SET company=?, name=? WHERE company=?",
               (company_key(new), new, company_key(old)))


class Book:
    """The limits and the applications at those companies, read once for a batch of jobs. `sent`: {company key:
    [(job key, applied day)]}, every application whatever its status now. Empty (and nothing read but the limits)
    when no company has a limit."""

    def __init__(self, kept: dict[str, Limit], sent: dict[str, list[tuple[str, str]]], today: date | None = None):
        self.kept, self.sent, self.today = kept, sent, today or date.today()

    @classmethod
    def read(cls, store, today: date | None = None) -> Book:
        kept = limits(store.db)
        sent: dict[str, list[tuple[str, str]]] = defaultdict(list)
        if kept:
            for job, rec in store.jobs(SENT, include_closed=True):
                for name in companies(job) & kept.keys():
                    sent[name].append((job.key, rec.get("applied_at") or ""))
        return cls(kept, sent, today)

    def standing(self, job) -> Standing | None:
        """How the job's company stands against its limit; None when it has none."""
        return self._of(companies(job) & self.kept.keys())

    def company(self, key: str) -> Standing | None:
        """How the company kept under `key` (company_key) stands; None when it has no limit."""
        return self._of({key} & self.kept.keys())

    def _of(self, names: set[str]) -> Standing | None:
        if not names:
            return None
        rows = {key: day for n in names for key, day in self.sent.get(n, [])}  # one application under two names
        return standing(self.kept[min(names)], list(rows.values()), self.today)

    def listing(self) -> list[dict]:
        """Every company's limit with how it stands, by name (`jobwatch limit list`, the MCP tool)."""
        return [self.company(key).to_dict() for key in sorted(self.kept, key=lambda k: self.kept[k].name.lower())]

    def card(self, job) -> dict | None:
        """What a card, a dialog or a list says of it (Standing.to_dict), or None."""
        s = self.standing(job)
        return s.to_dict() if s else None
