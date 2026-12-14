"""The jobs of a board marked closed because it left them out of its list, to be checked again one by one.

A list that wasn't the whole board (a feed that stops at a few roles, say) marks everything else closed. Each job's
own posting says whether it really went: `jobwatch check --closed-on BOARD`.
"""

from __future__ import annotations

from .config import Config
from .models import Job
from .store import Store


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
