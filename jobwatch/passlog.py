"""A log of the jobs whose filter verdict may have changed, kept by the state file itself.

The filter pass (jobpass.py) judges every open job. Keyed to the whole file's stamp it was made again after ANY write:
a score, a log line, a usage count, a status. The background scorer writes after every job, so a big table (63,000
jobs: seconds of CPU a run) was judged again and again, and Today, the Queue and the job dialog waited behind it.

A verdict depends on the job's row (its data, status, first seen, closed) and its fit score. These triggers note each
such job's key in `pass_changes` when one of those is written, by any connection or process (the command line, the
extension, MCP), so the pass reads "what changed since I looked" and judges only those jobs. Nothing else bumps it:
the writes that fill most of a scorer's minute (usage, cost, log, last seen) leave the pass as it is.
"""

from __future__ import annotations

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS pass_changes (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS pass_jobs_added AFTER INSERT ON jobs
BEGIN INSERT INTO pass_changes (key) VALUES (NEW.key); END;
CREATE TRIGGER IF NOT EXISTS pass_jobs_gone AFTER DELETE ON jobs
BEGIN INSERT INTO pass_changes (key) VALUES (OLD.key); END;
CREATE TRIGGER IF NOT EXISTS pass_jobs_changed AFTER UPDATE OF key, data, status, closed, first_seen ON jobs
BEGIN
    INSERT INTO pass_changes (key) VALUES (NEW.key);
    INSERT INTO pass_changes (key) SELECT OLD.key WHERE OLD.key <> NEW.key;
END;
CREATE TRIGGER IF NOT EXISTS pass_scores_added AFTER INSERT ON scores
BEGIN INSERT INTO pass_changes (key) VALUES (NEW.key); END;
CREATE TRIGGER IF NOT EXISTS pass_scores_gone AFTER DELETE ON scores
BEGIN INSERT INTO pass_changes (key) VALUES (OLD.key); END;
CREATE TRIGGER IF NOT EXISTS pass_scores_changed AFTER UPDATE ON scores
BEGIN
    INSERT INTO pass_changes (key) VALUES (NEW.key);
    INSERT INTO pass_changes (key) SELECT OLD.key WHERE OLD.key <> NEW.key;
END;
CREATE TRIGGER IF NOT EXISTS pass_evidence_added AFTER INSERT ON story_evidence
BEGIN INSERT INTO pass_changes (key) VALUES (NEW.key); END;
CREATE TRIGGER IF NOT EXISTS pass_evidence_gone AFTER DELETE ON story_evidence
BEGIN INSERT INTO pass_changes (key) VALUES (OLD.key); END;
"""

KEPT = 100_000      # entries kept; older ones are dropped (a reader that far behind judges everything again)
MOST = 900          # more changes than this since a reader looked: judge everything (and one query holds them all:
                    # SQLite's older limit on a query's variables is 999)


def mark(db: sqlite3.Connection) -> int | None:
    """Where the log stands now: a number that only grows with each change noted. None for a state file that has no
    log (opened read-only before it was added): the caller then goes by the whole file's stamp."""
    try:
        return db.execute("SELECT COALESCE(MAX(seq), 0) FROM pass_changes").fetchone()[0]
    except sqlite3.OperationalError:
        return None


def since(db: sqlite3.Connection, seen: int, now: int) -> set[str] | None:
    """The keys changed after the log stood at `seen`, up to `now`; None when that can't be said (too many, or
    entries between were dropped), and the caller judges everything."""
    if now - seen > MOST:
        return None
    rows = db.execute("SELECT key FROM pass_changes WHERE seq > ? AND seq <= ?", (seen, now)).fetchall()
    if len(rows) != now - seen:   # (a gap: the log was trimmed past where the reader was)
        return None
    return {r[0] for r in rows}


def trim(db: sqlite3.Connection) -> None:
    """Drop the oldest entries beyond KEPT, once the log holds twice that. A write, so rarely."""
    try:
        top, low = db.execute("SELECT MAX(seq), MIN(seq) FROM pass_changes").fetchone()
        if top is not None and top - low > 2 * KEPT:
            with db:
                db.execute("DELETE FROM pass_changes WHERE seq <= ?", (top - KEPT,))
    except sqlite3.OperationalError:   # no log, or the file is read-only
        pass
