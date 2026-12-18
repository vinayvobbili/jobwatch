"""`jobwatch discard BOARD`: drop the jobs a board's read saved that the watchlist's filters would not keep.

A board with thousands of listings (an Avature portal read whole) saves every posting it lists, mostly ones no filter
lets onto Today. They never show or get scored, but they fill the state file. This lists them, and with --apply
deletes them after a copy of the database (prune's). A job a person acted on, noted, queued or scored is never
touched (prune._PROTECTED). A check saves a job again if the board still lists it, so narrow the read first (a plain
word in the location filters, or max_pages) or they come back.

BOARD may also be the exact entry (source:board) of a board that is no longer on the watchlist, such as one added by
mistake: nothing keeps its jobs then, so all of them go, scored ones too, but the ones a person acted on or noted
(or an alert or a hand-added job was merged into). The entry is matched letter for letter.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import prune
from .config import Board, Config
from .filters import rejection
from .store import Store

# Of an unwatched board's jobs, the ones a person did something with: these stay
_ACTED = """
    status NOT IN ('new', 'shown') OR COALESCE(note, '') != '' OR next_step IS NOT NULL OR follow_up IS NOT NULL
    OR round IS NOT NULL OR via IS NOT NULL OR applied_at IS NOT NULL OR alert_url IS NOT NULL OR seen_from IS NOT NULL
    OR key IN (SELECT duplicate_of FROM jobs WHERE duplicate_of IS NOT NULL AND NOT (source = :s AND company = :c))
    OR key IN (SELECT key FROM status_history WHERE status NOT IN ('new', 'shown'))
    OR key IN (SELECT key FROM drafts) OR key IN (SELECT key FROM comps) OR key IN (SELECT key FROM job_notes)
    OR key IN (SELECT key FROM note_history) OR key IN (SELECT key FROM interview_rounds)
    OR key IN (SELECT key FROM story_evidence)
"""

# What is kept by a job's key besides the job, gone with a job of an unwatched board
_BY_KEY = ("scores", "score_failures", "score_skipped", "score_stale", "backfill_tried", "read_tried",
           "list_unplaced", "posting_checked", "posting_open", "closed_notices", "closed_confirmed", "unwatched_jobs")


@dataclass
class Plan:
    entry: str
    label: str
    saved: int                                                  # every job the board's reads saved, open or closed
    drop: list[tuple[str, str]] = field(default_factory=list)   # (key, title) the filters would not keep
    kept: int = 0                                               # pass the filters: Today shows them, scoring reads them
    left: int = 0                                               # acted on, noted, queued or scored: never dropped
    scored: int = 0                                             # of the saved, the ones with a fit score
    unwatched: bool = False                                     # the board is off the watchlist: see unwatched()
    held: list[tuple[str, str]] = field(default_factory=list)   # (key, title) an unwatched board's that stay


def _counted(store: Store, label: str, entry: str, source: str, board: str) -> Plan:
    p = Plan(entry, label, store.board_job_count(source, board))
    p.scored = store.db.execute("SELECT count(*) FROM jobs WHERE source=? AND company=? AND key IN "
                                "(SELECT key FROM scores)", (source, board)).fetchone()[0]
    return p


def plan(cfg: Config, store: Store, b: Board) -> Plan:
    """What `discard` would do for this board, changing nothing."""
    where = (b.source, b.board)
    p = _counted(store, b.label, b.entry, *where)
    free = [r["key"] for r in store.db.execute(
        f"SELECT key FROM jobs WHERE source=? AND company=? AND NOT ({prune._PROTECTED}) ORDER BY first_seen", where)]
    p.left = p.saved - len(free)
    for job, _ in store.jobs_with_keys(free):
        if rejection(job, cfg.filters_for(job)):
            p.drop.append((job.key, job.title))
        else:
            p.kept += 1
    return p


def unwatched(cfg: Config, store: Store, entry: str) -> Plan | None:
    """The plan for the jobs saved under an entry that isn't on the watchlist, letter for letter. None when the text is
    no such entry: a watched board, a name, or nothing was saved under it."""
    source, _, board = entry.partition(":")
    if not board or any(b.entry == entry for b in [*cfg.boards, *cfg.unknown]):
        return None
    p = _counted(store, entry, entry, source, board)
    if not p.saved:
        # never fall through to a watched board spelled in another case: its jobs aren't the ones asked about
        if close := next((b.entry for b in cfg.boards if b.entry.lower() == entry.lower()), None):
            raise ValueError(f"nothing is saved under {entry}: the watched board is {close}")
        return None
    p.unwatched = True
    where = {"s": source, "c": board}
    acted = {r["key"] for r in store.db.execute(
        f"SELECT key FROM jobs WHERE source = :s AND company = :c AND ({_ACTED})", where)}
    keys = [r["key"] for r in store.db.execute(
        "SELECT key FROM jobs WHERE source = :s AND company = :c ORDER BY first_seen", where)]
    acted |= prune._in_packages(store, keys)
    for job, _ in store.jobs_with_keys(keys):
        (p.held if job.key in acted else p.drop).append((job.key, f"{job.display_company}: {job.title}"))
    p.left = len(p.held)
    return p


def apply(store: Store, p: Plan):
    """Do the plan: a copy of the database first (returned: where it is), then the jobs go."""
    copy = prune.copy_before(store)
    keys = [k for k, _ in p.drop]
    if not p.unwatched:
        prune.apply(store, prune.Plan(keys, []))
        return copy
    rows = [(k,) for k in keys]
    with store.db:
        for table in _BY_KEY:
            store.db.executemany(f"DELETE FROM {table} WHERE key=?", rows)
        store.db.executemany("DELETE FROM jobs WHERE key=?", rows)
    store.forget_board(p.entry)
    return copy
