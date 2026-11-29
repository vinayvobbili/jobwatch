"""`jobwatch discard BOARD`: drop the jobs a board's read saved that the watchlist's filters would not keep.

A board with thousands of listings (an Avature portal read whole) saves every posting it lists, mostly ones no filter
lets onto Today. They never show or get scored, but they fill the state file. This lists them, and with --apply
deletes them after a copy of the database (prune's). A job a person acted on, noted, queued or scored is never
touched (prune._PROTECTED). A check saves a job again if the board still lists it, so narrow the read first (a plain
word in the location filters, or max_pages) or they come back.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import prune
from .config import Board, Config
from .filters import rejection
from .store import Store


@dataclass
class Plan:
    entry: str
    label: str
    saved: int                                                  # every job the board's reads saved, open or closed
    drop: list[tuple[str, str]] = field(default_factory=list)   # (key, title) the filters would not keep
    kept: int = 0                                               # pass the filters: Today shows them, scoring reads them
    left: int = 0                                               # acted on, noted, queued or scored: never dropped
    scored: int = 0                                             # of the saved, the ones with a fit score


def plan(cfg: Config, store: Store, b: Board) -> Plan:
    """What `discard` would do for this board, changing nothing."""
    db, where = store.db, (b.source, b.board)
    p = Plan(b.entry, b.label, store.board_job_count(*where))
    p.scored = db.execute("SELECT count(*) FROM jobs WHERE source=? AND company=? AND key IN (SELECT key FROM scores)",
                          where).fetchone()[0]
    free = [r["key"] for r in db.execute(
        f"SELECT key FROM jobs WHERE source=? AND company=? AND NOT ({prune._PROTECTED}) ORDER BY first_seen", where)]
    p.left = p.saved - len(free)
    for job, _ in store.jobs_with_keys(free):
        if rejection(job, cfg.filters_for(job)):
            p.drop.append((job.key, job.title))
        else:
            p.kept += 1
    return p


def apply(store: Store, p: Plan):
    """Do the plan: a copy of the database first (returned: where it is), then the jobs go."""
    copy = prune.copy_before(store)
    prune.apply(store, prune.Plan([k for k, _ in p.drop], []))
    return copy
