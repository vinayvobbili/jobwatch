"""resume-kit's version list (`resume list --json`), kept in memory until a version file changes.

Prepare, a redo, a resume score and the final check each ask for the list, often several times for one job, and each
ask was a fresh program: seconds of Python start-up and every version resolved again, many times over when the Mac
was busy. The list depends only on the files in the content folder's variants/, so it is kept per resume-kit command
and content folder, with each file's name, size, modified time and inode (a rewrite in one step gets a new one), and
asked again only when one of them changed, or a file came or went. resume-kit stays a separate program: jobwatch's
own environment may not have it, and a separate program never shares jobwatch's memory or state.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Callable
from pathlib import Path

from . import resumechain

_lock = threading.Lock()
_kept: dict[tuple, tuple[tuple, list[dict]]] = {}


def signature(content: Path) -> tuple:
    """What the list depends on: each version file's (name, size, modified time, inode); () when there's no folder."""
    out = []
    try:
        files = sorted((content / "variants").glob("*.yaml"))
    except OSError:
        return ()
    for p in files:
        try:
            s = p.stat()
        except OSError:  # gone since the folder was read: the next ask sees it
            continue
        out.append((p.name, s.st_size, s.st_mtime_ns, s.st_ino))
    return tuple(out)


def cached(argv: list[str], read: Callable[[], list[dict]]) -> list[dict]:
    """read()'s list, kept until a version file changes. A copy each time: callers may change what they get."""
    content = resumechain.content_dir()
    key, sig = (tuple(argv), str(content)), signature(content)
    with _lock:
        hit = _kept.get(key)
    if sig and hit and hit[0] == sig:
        return copy.deepcopy(hit[1])
    got = read()  # signed before reading: a file changed meanwhile is read again next time
    with _lock:
        _kept[key] = (sig, got)
    return copy.deepcopy(got)


def forget() -> None:
    with _lock:
        _kept.clear()
