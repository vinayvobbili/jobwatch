"""What jobwatch keeps about the people who interview you (interviewer.py): each one's role, one row per name at a
company, and the model's readings of an application's invite text, by a hash of that text. Only the title, team,
kind, where it came from and when are kept: never the profile or the page text they were read from.

Store opens these tables with its own (SCHEMA is run with Store's); a read-only state file from before them has
none, so every read here answers empty there and every write is skipped.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

from .contacts import link_keys

SCHEMA = """
CREATE TABLE IF NOT EXISTS interviewer_roles (
    company_key TEXT NOT NULL,
    name_key TEXT NOT NULL,
    name TEXT NOT NULL,
    company TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    team TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    source TEXT NOT NULL,
    by TEXT NOT NULL DEFAULT '',
    at TEXT NOT NULL,
    PRIMARY KEY (company_key, name_key)
);
CREATE TABLE IF NOT EXISTS interviewer_readings (
    digest TEXT PRIMARY KEY,
    reading TEXT NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS interviewer_kept (
    round_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (round_id, kind)
);
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _rows(store, sql: str, args=()) -> list[sqlite3.Row]:
    try:
        return store.db.execute(sql, args).fetchall()
    except sqlite3.OperationalError:  # a read-only state file from before these tables
        return []


def _write(store, sql: str, args=()) -> None:
    try:
        with store.db:
            store.db.execute(sql, args)
    except sqlite3.OperationalError:  # read-only: nothing is kept
        pass


def roles(store, company: str) -> dict[str, dict]:
    """Every role kept for people at this company, by name_key."""
    ckey, _ = link_keys("x", company)
    return {r["name_key"]: dict(r) for r in _rows(store, "SELECT * FROM interviewer_roles WHERE company_key=?",
                                                  (ckey,))}


def set_role(store, name: str, company: str, title: str, team: str, kind: str, source: str, by: str) -> dict:
    """Keep what one person does (replacing what was kept for that name at that company). Returns the row."""
    row = {"name": " ".join(name.split()), "company": " ".join(company.split()), "title": title.strip(),
           "team": team.strip(), "kind": kind, "source": source, "by": by, "at": now()}
    _write(store, "INSERT OR REPLACE INTO interviewer_roles (company_key, name_key, name, company, title, team, kind, "
                  "source, by, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
           (*link_keys(row["name"], row["company"]), *row.values()))
    return row


def reading(store, digest: str) -> dict | None:
    """A model's reading of one text, kept by its hash: {people: [...], by, at}, or None."""
    got = _rows(store, "SELECT reading, by, at FROM interviewer_readings WHERE digest=?", (digest,))
    return {"people": json.loads(got[0]["reading"]), "by": got[0]["by"], "at": got[0]["at"]} if got else None


def set_reading(store, digest: str, people: list[dict], by: str) -> None:
    _write(store, "INSERT OR REPLACE INTO interviewer_readings (digest, reading, by, at) VALUES (?, ?, ?, ?)",
           (digest, json.dumps(people), by, now()))


def kept(store, round_ids) -> set[tuple[int, str]]:
    """(round id, kind) for each suggested change the person turned down."""
    ids = [int(i) for i in round_ids]
    if not ids:
        return set()
    return {(r["round_id"], r["kind"]) for r in _rows(
        store, f"SELECT round_id, kind FROM interviewer_kept WHERE round_id IN ({','.join('?' * len(ids))})", ids)}


def keep(store, round_id: int, kind: str) -> None:
    """Don't suggest making this round `kind` again."""
    _write(store, "INSERT OR REPLACE INTO interviewer_kept (round_id, kind, at) VALUES (?, ?, ?)",
           (int(round_id), kind, now()))


def rename_company(db, old: str, new: str, new_key: str) -> None:
    """Store.rename_company's part for these tables (inside its transaction)."""
    db.execute("UPDATE OR IGNORE interviewer_roles SET company_key=?, company=? WHERE company=?", (new_key, new, old))
