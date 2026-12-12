"""`jobwatch yield`: what each watched board gives for what it costs, read-only.

Per board (source and company, as the jobs table keys it): the jobs ever read and read in the last DAYS days, how
many pass the filters, how many reached a fit of 80 or more, how many were applied to, and how long its last read
took. For the whole file: its size, the tables that take the most room, and how old the jobs the filters turn away
are (and which of them `jobwatch prune` would drop). Nothing is changed.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from . import jobpass, prune
from .config import Config
from .store import Store

DAYS = 30
FIT_HIGH = 80
AGE_EDGES = (30, 90)  # a filtered-out job is counted as up to 30 days old, up to 90, or older


@dataclass
class Board:
    source: str
    company: str
    entry: str = ""            # the watchlist's name for it; empty when no watched board has this key (alerts, removed)
    jobs: int = 0
    recent: int = 0            # first seen in the last DAYS days
    passed: int = 0
    passed_recent: int = 0
    fit_high: int = 0
    applied: int = 0
    seconds: float | None = None   # the last read of the board, when one is recorded

    @property
    def name(self) -> str:
        return f"{self.source}:{self.company}"


@dataclass
class Report:
    boards: list[Board]
    days: int
    file_bytes: int
    tables: list[tuple[str, int]] = field(default_factory=list)   # (table, bytes), biggest first
    ages: dict[str, int] = field(default_factory=dict)            # filtered-out jobs by age band
    purge: dict[str, int] = field(default_factory=dict)           # what prune would do: delete, slim, mb_*
    total_jobs: int = 0
    last_fetch: dict | None = None


def table_sizes(db: sqlite3.Connection) -> list[tuple[str, int]]:
    """Bytes per table (its indexes included), biggest first; none when this SQLite lacks the dbstat view."""
    try:
        sizes: Counter = Counter()
        for name, size in db.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name").fetchall():
            owner = db.execute("SELECT tbl_name FROM sqlite_master WHERE name=?", (name,)).fetchone()
            sizes[owner[0] if owner else name] += size or 0
    except sqlite3.OperationalError:
        return []
    return sizes.most_common()


def _band(first_seen: str, now: datetime) -> str:
    try:
        days = (now - datetime.fromisoformat(first_seen)).days
    except ValueError:
        return "unknown"
    return f"up to {AGE_EDGES[0]} days" if days <= AGE_EDGES[0] else \
        f"{AGE_EDGES[0]} to {AGE_EDGES[1]} days" if days <= AGE_EDGES[1] else f"over {AGE_EDGES[1]} days"


def build(cfg: Config, store: Store, fits: dict, days: int = DAYS, now: datetime | None = None) -> Report:
    """Judge every job the file holds, closed ones too, and count them by board."""
    now = now or datetime.now(UTC)
    since = (now - timedelta(days=days)).isoformat()
    entries = {(b.source, b.board): b.entry for b in cfg.boards}
    checks = store.board_checks()
    boards: dict[tuple[str, str], Board] = {}
    ages: Counter = Counter()
    for job, rec in store.iter_jobs(include_closed=True):
        v = jobpass.judge_rows(cfg, fits, [(job, rec)])[0]
        key = (job.source, job.company)
        b = boards.get(key)
        if b is None:
            entry = entries.get(key, "")
            b = boards[key] = Board(job.source, job.company, entry, seconds=(checks.get(entry) or {}).get("seconds")
                                    if entry else None)
        recent = rec["first_seen"] >= since
        b.jobs += 1
        b.recent += recent
        if v.kind is None:
            b.passed += 1
            b.passed_recent += recent
        else:
            ages[_band(rec["first_seen"], now)] += 1
        if (fits.get(job.key) or {}).get("score", -1) >= FIT_HIGH:
            b.fit_high += 1
        if rec.get("applied_at"):
            b.applied += 1
    plan = prune.plan(store, days)
    purge = {"delete": len(plan.delete), "slim": len(plan.slim), "mb_delete": round(plan.bytes_delete / 1e6),
             "mb_slim": round(plan.bytes_slim / 1e6)}
    ordered = sorted(boards.values(), key=lambda b: (-b.jobs, b.name))
    return Report(ordered, days, store.path.stat().st_size, table_sizes(store.db), dict(ages), purge,
                  sum(b.jobs for b in ordered), store.last_fetch())


def low_yield(report: Report, least_jobs: int = 500, top: int = 10) -> list[Board]:
    """The big boards that gave nothing: many jobs read, no fit 80+, no application, the busiest first."""
    return [b for b in report.boards if b.jobs >= least_jobs and not b.fit_high and not b.applied][:top]


def high_yield(report: Report, top: int = 5) -> list[Board]:
    """The boards whose jobs were applied to or reached a fit of 80+, most applications first."""
    got = [b for b in report.boards if b.applied or b.fit_high]
    return sorted(got, key=lambda b: (-b.applied, -b.fit_high, b.jobs))[:top]


def by_source(report: Report) -> list[Board]:
    """The boards added up by kind (workday, lever...), most jobs first; seconds is the sum of the last reads."""
    kinds: dict[str, Board] = {}
    for b in report.boards:
        k = kinds.setdefault(b.source, Board(b.source, "all"))
        for f in ("jobs", "recent", "passed", "passed_recent", "fit_high", "applied"):
            setattr(k, f, getattr(k, f) + getattr(b, f))
        k.seconds = (k.seconds or 0) + (b.seconds or 0)
    return sorted(kinds.values(), key=lambda k: -k.jobs)


def _row(b: Board) -> str:
    secs = f", last read {b.seconds:.0f}s" if b.seconds else ""
    return (f"- {b.name}: {b.jobs:,} jobs ({b.recent:,} recent), {b.passed:,} passed, {b.fit_high:,} fit {FIT_HIGH}+, "
            f"{b.applied:,} applied{secs}")


def text(report: Report, least_jobs: int = 500) -> str:
    total = Board("all", "boards", jobs=report.total_jobs)
    for b in report.boards:
        total.recent += b.recent
        total.passed += b.passed
        total.fit_high += b.fit_high
        total.applied += b.applied
    lines = [_row(total).replace("all:boards", "Everything"), "",
             f"File: {report.file_bytes / 1e6:,.0f} MB", "Tables by size:"]
    lines += [f"- {name}: {size / 1e6:,.1f} MB" for name, size in report.tables[:10]] or ["- (not available)"]
    lines += ["", "Filtered-out jobs by age (first seen):"]
    lines += [f"- {band}: {n:,}" for band, n in sorted(report.ages.items())]
    p = report.purge
    lines += ["", f"prune ({report.days}d) would delete {p['delete']:,} ({p['mb_delete']} MB) and drop the text of "
              f"{p['slim']:,} ({p['mb_slim']} MB)", "",
              f"Lowest yield (at least {least_jobs:,} jobs, no fit {FIT_HIGH}+, no application):"]
    dry = [b for b in report.boards if not b.fit_high and not b.applied]
    lines += [f"({len(dry):,} of {len(report.boards):,} boards gave no fit {FIT_HIGH}+ and no application: together "
              f"{sum(b.jobs for b in dry):,} jobs, {sum(b.recent for b in dry):,} recent, "
              f"{sum(b.passed for b in dry):,} passed the filters)"]
    lines += [_row(b) for b in low_yield(report, least_jobs)]
    lines += ["", "Highest yield:"] + [_row(b) for b in high_yield(report)]
    if report.last_fetch:
        f = report.last_fetch
        lines += ["", f"Last check: {f['boards']} boards read, {f['jobs']:,} jobs seen, {f['new']:,} new "
                      f"({f['at']:%Y-%m-%d})"]
    lines += ["", "By source (kind of board):"] + [_row(b).replace(":all", "") for b in by_source(report)]
    timed = sorted((b for b in report.boards if b.seconds), key=lambda b: -b.seconds)
    lines += ["", f"Last read of every board took {sum(b.seconds for b in timed):,.0f}s in all; slowest:"]
    lines += [_row(b) for b in timed[:10]]
    lines += ["", "All boards, most jobs first:"] + [_row(b) for b in report.boards]
    return "\n".join(lines)
