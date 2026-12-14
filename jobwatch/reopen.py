"""The jobs of a board marked closed because it left them out of its list, to be checked again one by one.

A list that wasn't the whole board (a feed that stops at a few roles, say) marks everything else closed. Each job's
own posting says whether it really went: `jobwatch check --closed-on BOARD`.
"""

from __future__ import annotations

from .config import Config
from .models import Job
from .store import Store
from .watch import Check, check_postings

REFUSED_STOP = 10  # postings unreadable in a row on one board: its site is refusing, and asking on only prolongs it


def recheck(cfg: Config, store: Store, names: list[str], get=None) -> tuple[list[Check], int]:
    """Check each of `marked_closed`: (what was found, how many were left unasked because their board's site stopped
    answering). No search for a repost: that's another read or more for each job still closed."""
    checks, left, refused = [], 0, {}
    for job, rec in marked_closed(cfg, store, names):
        board = (job.source, job.company)
        if refused.get(board, 0) >= REFUSED_STOP:
            left += 1
            continue
        found = check_postings(store, get=get, watched=cfg.boards, jobs=[(job, rec)], settle=False, reposts=False)
        refused[board] = refused.get(board, 0) + 1 if found[0].result == "unknown" else 0
        checks += found
    return checks, left


def marked_closed(cfg: Config, store: Store, names: list[str]) -> list[tuple[Job, dict]]:
    """(job, record) for every job of the watched boards `names` (each a board's name, entry or address) that is
    marked closed, whatever its status, except the ones its own page said were gone."""
    wanted = {n.lower() for n in names}
    boards = [b for b in cfg.boards if wanted & {b.entry.lower(), b.board.lower(), (b.name or "").lower()}]
    found = {n for b in boards for n in (b.entry.lower(), b.board.lower(), (b.name or "").lower())}
    if missing := wanted - found:
        raise ValueError(f"no watched board named {', '.join(sorted(missing))}: see `jobwatch list`")
    mine = {(b.source, b.board) for b in boards}
    return [(j, r) for j, r in store.iter_jobs(include_closed=True)
            if (j.source, j.company) in mine and r["closed"] and store.closed_how(j.key) != "page"]
