"""An application's note kept as entries: a row for each dated line (its day, who wrote it, its text), with the
note's text (jobs.note) kept as their rendering.

Every writer of a note (the CLI, the MCP tools, the page, a status email, jobwatch itself) reaches it through Store,
which
sets the entries and the text together, so the text stays what it always was for anything that reads it as text
(`jobwatch show`, exports, chat, an older jobwatch) and the entries are never guessed back out of it by a reader.
If something else wrote the text (an older jobwatch running beside this one), the next read of the entries finds
they no longer render to it and splits the text again (healing). Entries keep their ids across a rewrite of the text
where their words are unchanged, so a page's open dialog still points at the same ones.

The first time a state file from before this is opened, each note is split once (migrate_notes); its original text
is kept in notes_backup and a whole copy of the file is made first. Both are for rolling back: see
docs/guide/tracking.md."""

from __future__ import annotations

import sqlite3
import sys
from collections import defaultdict, deque
from datetime import UTC, datetime

from . import notelog

SCHEMA = """
CREATE TABLE IF NOT EXISTS job_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    pos INTEGER NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    day TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    sep TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    at TEXT
);
CREATE INDEX IF NOT EXISTS job_notes_key ON job_notes (key, pos);
-- Each note as it was written before it was split into entries, kept until the person says it can go
-- (forget_note_backup)
CREATE TABLE IF NOT EXISTS notes_backup (
    key TEXT PRIMARY KEY,
    note TEXT NOT NULL,
    kept_at TEXT NOT NULL
);
"""
_COLUMNS = "id, label, day, text, sep, source, at"
NOTES_VERSION = 4  # PRAGMA user_version once the notes are entries


def _stamp() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


class NoteEntries:
    """Store's note entries (a mixin: it uses Store's `db` and `path`)."""

    def _note_rows(self, key: str) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            f"SELECT {_COLUMNS} FROM job_notes WHERE key=? ORDER BY pos, id", (key,))]

    def _note_text_of(self, key: str) -> str:
        row = self.db.execute("SELECT note FROM jobs WHERE key=?", (key,)).fetchone()
        return (row["note"] if row else None) or ""

    def _note_sync(self, key: str, text: str | None, source: str = "you", also: list[dict] | None = None):
        """Make the entries of `key` the ones `text` says (inside the caller's transaction). An entry whose day and
        words are still there is kept as it is, with its id and source (only its place and the whitespace after it
        change); each new one is written by `source`. `also`: entries of another job that merge into this one."""
        parsed = notelog.split(text or "")
        old = self._note_rows(key) + (also or [])
        queues: dict[tuple, deque] = defaultdict(deque)
        for row in old:
            queues[row["label"], row["text"]].append(row)
        kept = set()
        for pos, e in enumerate(parsed):
            row = queues[e["label"], e["text"]].popleft() if queues[e["label"], e["text"]] else None
            if row:
                kept.add(row["id"])
                self.db.execute("UPDATE job_notes SET key=?, pos=?, sep=? WHERE id=?", (key, pos, e["sep"], row["id"]))
            else:
                self.db.execute("INSERT INTO job_notes (key, pos, label, day, text, sep, source, at) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                (key, pos, e["label"], e["day"], e["text"], e["sep"], source, _stamp()))
        for row in old:
            if row["id"] not in kept:
                self.db.execute("DELETE FROM job_notes WHERE id=?", (row["id"],))

    def note_entries(self, key: str) -> list[dict]:
        """The note's entries in the order written, each {id, label, day, text, sep, source, at}. A note whose entries
        don't render to its text (written by something that didn't know of them) is split again first."""
        text = self._note_text_of(key)
        try:
            rows = self._note_rows(key)
        except sqlite3.OperationalError:  # a file opened read-only that an older jobwatch made: no entries yet
            return [{"id": None, "source": "", "at": None, **e} for e in notelog.split(text)]
        if notelog.render(rows) == text:
            return rows
        try:
            with self.db:
                self._note_sync(key, text, source="")
            return self._note_rows(key)
        except sqlite3.OperationalError:  # read-only: the split alone
            return [{"id": None, "source": "", "at": None, **e} for e in notelog.split(text)]

    def note_timeline(self, key: str) -> list[dict]:
        """The entries as the page shows them, latest first: id, day, label, text, source, at."""
        return [{"id": e["id"], "day": e["day"], "label": e["label"], "text": e["text"].strip(),
                 "source": e["source"], "at": e["at"]} for e in notelog.timeline(self.note_entries(key))]

    def note_timelines(self, notes: dict[str, str | None]) -> dict[str, list[dict]]:
        """note_timeline for each job of {key: its note's text}, from one read of the table: the page's list of
        applications. A job whose entries don't render to its text is split again."""
        try:
            by_key: dict[str, list[dict]] = defaultdict(list)
            for r in self.db.execute(f"SELECT key, {_COLUMNS} FROM job_notes ORDER BY key, pos, id"):
                by_key[r["key"]].append({k: r[k] for k in r.keys() if k != "key"})
        except sqlite3.OperationalError:
            by_key = defaultdict(list)
        out = {}
        for key, text in notes.items():
            rows = by_key.get(key, [])
            if notelog.render(rows) != (text or ""):
                rows = self.note_entries(key)
            out[key] = [{"id": e["id"], "day": e["day"], "label": e["label"], "text": e["text"].strip(),
                         "source": e["source"], "at": e["at"]} for e in notelog.timeline(rows)]
        return out

    def _note_rewrite(self, key: str):
        """After the rows of `key` changed: its last entry keeps no trailing whitespace, and the note's text is their
        rendering (None when empty)."""
        rows = self._note_rows(key)
        if rows and rows[-1]["sep"]:
            self.db.execute("UPDATE job_notes SET sep='' WHERE id=?", (rows[-1]["id"],))
            rows[-1]["sep"] = ""
        self.db.execute("UPDATE jobs SET note=? WHERE key=?", (notelog.render(rows) or None, key))

    def _note_row(self, key: str, entry_id: int) -> dict:
        row = self.db.execute(f"SELECT pos, {_COLUMNS} FROM job_notes WHERE id=? AND key=?", (entry_id, key)).fetchone()
        if not row:
            raise ValueError(f"{key} has no note entry {entry_id}: it may have been changed since")
        return dict(row)

    def _keep_note_text(self, key: str):
        """The note as it is, in note_history, before an entry is changed or removed (`notes KEY --undo`)."""
        old = self._note_text_of(key)
        if old.strip():
            self.db.execute("INSERT INTO note_history (key, note, replaced_at) VALUES (?, ?, ?)", (key, old, _stamp()))

    def edit_note_entry(self, key: str, entry_id: int, text: str, day: str | None = None) -> dict:
        """Change one entry's words (and its day, an ISO day, when given); the others stay as they are."""
        text = text.strip()
        if not text:
            raise ValueError("an entry needs some words: delete it instead")
        job, _ = self.find(key)
        self.note_entries(job.key)  # healed first, so its ids are the ones the page has
        with self.db:
            row = self._note_row(job.key, entry_id)
            label, iso = row["label"], row["day"]
            if day is not None and day != iso:
                if not _is_day(day):
                    raise ValueError("a day is YYYY-MM-DD")
                label = iso = day
            self._keep_note_text(job.key)
            self.db.execute("UPDATE job_notes SET text=?, label=?, day=? WHERE id=?", (text, label, iso, entry_id))
            self._note_rewrite(job.key)
        return next(e for e in self.note_timeline(job.key) if e["id"] == entry_id)

    def delete_note_entry(self, key: str, entry_id: int) -> dict:
        """Take one entry out of the note. Returns it with its place (`pos`), for restore_note_entry."""
        job, _ = self.find(key)
        self.note_entries(job.key)
        with self.db:
            row = self._note_row(job.key, entry_id)
            self._keep_note_text(job.key)
            self.db.execute("DELETE FROM job_notes WHERE id=?", (entry_id,))
            self.db.execute("UPDATE job_notes SET pos=pos-1 WHERE key=? AND pos>?", (job.key, row["pos"]))
            self._note_rewrite(job.key)
        return row

    def restore_note_entry(self, key: str, entry: dict) -> int:
        """Put an entry delete_note_entry returned back where it was (its id may be a new one). Returns the id."""
        job, _ = self.find(key)
        self.note_entries(job.key)
        with self.db:
            pos = min(max(int(entry["pos"]), 0), len(self._note_rows(job.key)))
            self.db.execute("UPDATE job_notes SET pos=pos+1 WHERE key=? AND pos>=?", (job.key, pos))
            cur = self.db.execute(
                "INSERT INTO job_notes (key, pos, label, day, text, sep, source, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (job.key, pos, entry["label"], entry["day"], entry["text"], entry.get("sep") or " ", entry["source"],
                 entry["at"]))
            self._note_rewrite(job.key)
        return cur.lastrowid

    def forget_note_backup(self) -> int:
        """Drop the copies of the notes kept from before they were entries, once they are no longer wanted."""
        with self.db:
            return self.db.execute("DELETE FROM notes_backup").rowcount

    def migrate_notes(self) -> int:
        """Split every note that has no entries yet into them, once (a state file from before notes were entries).
        First a whole copy of the file is made beside it; if that can't be made nothing is changed and the next open
        tries again. Each note's text is kept in notes_backup and checked to render back exactly. Running it again,
        or from two processes at once, changes nothing more. Returns how many notes were split."""
        todo = "SELECT key FROM jobs WHERE note IS NOT NULL AND note!='' AND key NOT IN (SELECT key FROM job_notes)"
        if self.db.execute(todo).fetchone():
            self._copy_before_notes()
        self.db.execute("BEGIN IMMEDIATE")  # the other process waits here, then finds nothing left to do
        try:
            n = 0
            for r in self.db.execute(f"SELECT key, note FROM jobs WHERE key IN ({todo})").fetchall():
                parts = notelog.split(r["note"])
                if notelog.render(parts) != r["note"]:  # never expected: one entry holding all of it
                    parts = [notelog.entry("", r["note"])]
                self.db.execute("INSERT OR IGNORE INTO notes_backup (key, note, kept_at) VALUES (?, ?, ?)",
                                (r["key"], r["note"], _stamp()))
                for pos, e in enumerate(parts):
                    self.db.execute("INSERT INTO job_notes (key, pos, label, day, text, sep, source, at) "
                                    "VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
                                    (r["key"], pos, e["label"], e["day"], e["text"], e["sep"],
                                     notelog.guess_source(e["text"])))
                n += 1
            self.db.execute(f"PRAGMA user_version={NOTES_VERSION}")
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        return n

    def _copy_before_notes(self):
        """A whole copy of the state file, named for when it was made, before the notes are split."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = self.path.with_name(f"{self.path.name}.before-note-entries-{stamp}")
        out = sqlite3.connect(dest)
        try:
            self.db.backup(out)
            if (said := out.execute("PRAGMA integrity_check").fetchone()[0]) != "ok":
                raise sqlite3.DatabaseError(f"the copy failed its check: {said}")
        except BaseException:
            out.close()
            dest.unlink(missing_ok=True)
            raise
        out.close()
        print(f"jobwatch: notes are now kept as entries; the state file as it was is {dest}", file=sys.stderr)


def _is_day(text: str) -> bool:
    try:
        return datetime.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d") == text
    except ValueError:
        return False
