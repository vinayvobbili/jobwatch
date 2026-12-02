"""`jobwatch remove KEY`: take one wrongly tracked job out of the file, with what was kept about it (a duplicate that
an import added under another spelling of the company, a job tracked by mistake).

A dry run unless --apply, after a copy of the database (prune's). A job that holds something the person kept (an
interview round, a pay note from a recruiter, a drafted reply, files or answers in its package, or a note they wrote
themselves) is listed and left unless --force; a job another one points to as its twin is never removed (merge or
relink those first). A job an import added keeps only the note saying where it came from: that is not held.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field

from .store import Store


@dataclass
class Plan:
    key: str
    label: str
    held: list[str] = field(default_factory=list)  # what the person kept on it: --force removes it too
    blocked: str = ""                              # why it can't be removed at all


def _count(store: Store, table: str, key: str) -> int:
    return store.db.execute(f"SELECT count(*) FROM {table} WHERE key=?", (key,)).fetchone()[0]


def plan(store: Store, key: str) -> Plan:
    """What removing this job would take with it, changing nothing."""
    job, rec = store.find(key)
    p = Plan(job.key, f"{job.display_company}: {job.title} ({rec['status']})")
    twins = [r["key"] for r in store.db.execute("SELECT key FROM jobs WHERE duplicate_of=?", (job.key,))]
    if twins:
        p.blocked = f"another job is marked as its twin ({', '.join(twins[:3])}): merge or relink that one first"
    if (rec.get("note") or "").strip() and not rec.get("via"):
        p.held.append("a note of your own")
    if rounds := _count(store, "interview_rounds", job.key):
        p.held.append(f"{rounds} interview round{'s' * (rounds != 1)}")
    if _count(store, "comps", job.key):
        p.held.append("pay notes from a recruiter")
    if _count(store, "drafts", job.key):
        p.held.append("drafted replies")
    kept = store.package(job.key)
    if any((kept.data()["files"], kept.data()["answers"], kept.data()["note"], kept.practised(), kept.sessions())):
        p.held.append("a saved application package")
    return p


def _tables(store: Store) -> list[str]:
    """Every table but jobs with a `key` column: what is kept about a job, by its key."""
    names = [r["name"] for r in store.db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return [n for n in names if n != "jobs" and not n.startswith("sqlite_")
            and any(c["name"] == "key" for c in store.db.execute(f"PRAGMA table_info({n})"))]


def apply(store: Store, p: Plan, force: bool = False) -> None:
    """Remove the job and everything kept about it (its package folder too). Refuses what the plan holds or blocks
    unless force (a block stays a block)."""
    if p.blocked:
        raise ValueError(f"{p.key} is not removed: {p.blocked}")
    if p.held and not force:
        raise ValueError(f"{p.key} holds {', '.join(p.held)}: --force removes it with them")
    folder = store.package(p.key).dir  # looked up while the job is still there
    with store.db:
        for table in _tables(store):
            store.db.execute(f"DELETE FROM {table} WHERE key=?", (p.key,))
        store.db.execute("DELETE FROM jobs WHERE key=?", (p.key,))
    store._titles.clear()
    shutil.rmtree(folder, ignore_errors=True)
