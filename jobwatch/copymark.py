"""A copy of the state file knows it is a copy, and a copy (or dev mode) never shows a notification or writes Reminders.

A check of a fix once ran `jobwatch digest --notify` on a copy of the real state file, and a real macOS notification
popped on the Mac. Nothing said "this file is a copy", so every sender behaved as live. Now:

- The copies jobwatch makes itself (`prune.copy_before`, which `jobwatch remove` and `prune` use; `timing.copy_store`,
  which `--copy` and the dev snapshot use) write one row into a `copy_mark` table inside the copy, after the copy is
  made. The mark is part of the file, so it survives `cp`, SQLite's backup and a copy of a copy.
- A Store that opens a marked file registers it for the process (`register`), and `reason()` then says why nothing
  may go out: "this is a copy". Dev mode (store.PROD_STATE_ENV set by `jobwatch dev`) says "this is dev mode".
- Every sender asks `reason()`: the morning digest, the closed-posting popup, and every Reminders write. With a
  reason they print what they would have shown behind `[not shown: <reason>]` and show nothing (`said`).
- A copy made by hand (`cp`) has no mark. The commands that notify (`digest --notify`, `run --notify`,
  `notify-closed`, `reminders`) therefore also refuse when their state file isn't the one the page's launchd job runs
  on (`live_state`), unless `--really-notify` is given (`require_live`). Where the launchd job isn't installed (a
  machine without the page, CI) the live file is unknown and this check does nothing.
- A copy put back as the real file (restored from `.before-prune`) is made live again with `jobwatch unmark-copy`.
"""

from __future__ import annotations

import os
import plistlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

TABLE = "copy_mark"
COPY = "this is a copy"
DEV = "this is dev mode"

_opened: Path | None = None   # a marked state file this process opened


def mark(dest: Path, source: Path | str, by: str) -> Path:
    """Write the mark into the copy at `dest` (already made): where it came from, when, and by which helper."""
    db = sqlite3.connect(dest)
    try:
        with db:
            db.execute(f"CREATE TABLE IF NOT EXISTS {TABLE} (source TEXT, made_at TEXT, made_by TEXT)")
            db.execute(f"DELETE FROM {TABLE}")
            db.execute(f"INSERT INTO {TABLE} VALUES (?, ?, ?)",
                       (str(source), datetime.now(UTC).isoformat(timespec="seconds"), by))
    finally:
        db.close()
    return dest


def row(db: sqlite3.Connection) -> dict | None:
    """The mark in an open database (source, made_at, by), or None when it has none."""
    try:
        found = db.execute(f"SELECT source, made_at, made_by FROM {TABLE} LIMIT 1").fetchone()
    except sqlite3.OperationalError:  # no such table: an ordinary file
        return None
    return {"source": found[0], "made_at": found[1], "by": found[2]} if found else None


def marked(path: Path | str) -> dict | None:
    """The mark of the state file at `path`, or None (not marked, missing, or not a database)."""
    path = Path(path).expanduser()
    if not path.is_file():
        return None
    try:
        db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        return row(db)
    except sqlite3.Error:
        return None
    finally:
        db.close()


def clear(path: Path | str) -> bool:
    """Take the mark off (a copy put back as the real file); False when it had none."""
    if not marked(path):
        return False
    db = sqlite3.connect(Path(path).expanduser())
    try:
        with db:
            db.execute(f"DROP TABLE {TABLE}")
    finally:
        db.close()
    return True


def register(path: Path, db: sqlite3.Connection) -> None:
    """Called by Store as it opens a file: a marked one makes this process a copy's, for good (it never goes back)."""
    global _opened
    if row(db):
        _opened = path


def reset() -> None:
    """Forget a registered copy (tests)."""
    global _opened
    _opened = None


def reason() -> str:
    """Why nothing may go out of this process, or "" when it may: a marked copy is open, or this is dev mode."""
    from .store import PROD_STATE_ENV

    if _opened:
        return COPY
    return DEV if os.environ.get(PROD_STATE_ENV) else ""


def said(text: str, why: str | None = None) -> str:
    """`text` as what a sender would have shown, behind the prefix that says it wasn't shown."""
    return f"[not shown: {why or reason()}] {text}"


def _plist() -> Path:
    from . import service

    return service.plist_path()


def live_state() -> Path | None:
    """The state file the page's launchd job runs on (its watchlist's `state:`), or None when that job isn't
    installed or can't be read: then nothing is known about which file is live."""
    from . import config

    try:
        run = plistlib.loads(_plist().read_bytes()).get("ProgramArguments", [])
        return Path(config.load(Path(run[run.index("-c") + 1])).state).expanduser().resolve()
    except (OSError, ValueError, IndexError, KeyError, plistlib.InvalidFileException):
        return None


def require_live(state: Path | str, really: bool, command: str) -> None:
    """Refuse (ValueError) a command that notifies when its state file isn't the live one, unless `really`. A marked
    copy and dev mode never get here to be refused: their senders print and show nothing."""
    if really or reason():
        return
    live = live_state()
    if live is None or Path(state).expanduser().resolve() == live:
        return
    raise ValueError(f"{command} would notify from {state}, which isn't the live state file ({live}): a copy never "
                     "notifies. Use `jobwatch ... --really-notify` only when it should")
