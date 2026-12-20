"""One writer at a time for a file several jobs share (atsauto.json, ats-terms.json, gap-judgments.json, the
Prepare several state): an exclusive lock beside it (`<name>.lock`), so two Prepares running at once, in this process or
the CLI's, read, change and write it in turn instead of each writing back what it read before the other's change.

`write_json` writes through a temporary file of its own (never one name shared by every writer) and moves it into
place, so a reader never sees half a file. Where the platform has no fcntl (Windows) the lock is a no-op.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows: one writer at a time is then only kept within this process
    fcntl = None

_LOCAL = threading.Lock()  # guards the table below
_IN_PROCESS: dict[str, threading.RLock] = {}


def _rlock(path: Path) -> threading.RLock:
    with _LOCAL:
        return _IN_PROCESS.setdefault(str(path), threading.RLock())


@contextmanager
def locked(path: Path | str):
    """Hold the file's lock while the block reads, changes and writes it. Re-entrant within one thread."""
    path = Path(path)
    lock = _rlock(path)
    with lock:
        if fcntl is None:
            yield
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path.with_name(path.name + ".lock"), "a+") as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def write_json(path: Path | str, data, indent: int | None = 1, sort_keys: bool = False) -> None:
    """Write JSON whole: a temporary file of this writer's own beside it, then moved into place."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".new", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, ensure_ascii=False, sort_keys=sort_keys)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
