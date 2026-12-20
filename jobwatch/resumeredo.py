"""Rebuild a job's resume with the person's note ("lead with the detection work"): resume-kit drafts the version
again over itself with the note (its bullet picks), the headline and summary are written again with it
(fitwording.py), and the PDF is built and kept as a rebuild always is (the earlier one moved aside, never deleted).

The note only changes which confirmed facts are shown, their order and their wording (redonote.py); what it asked
for that no fact shows comes back as `not_shown`. What changed is kept beside the job's letters (FILE): the note, the
resume's lines added and taken out, and when, for the Prepare dialog to show. Never once the job is applied to: the
resume that was sent stays as it was.
"""

from __future__ import annotations

import difflib
import json
from datetime import datetime
from pathlib import Path

from . import cover, filelock, redonote, tailor
from .config import Config
from .store import STAGES, Store

FILE = "redo.json"
BEFORE = "redo-before.json"  # the resume before this redo, kept until it is done (a batch redo runs in rounds)
MOST_LINES = 40


def _show(argv: list[str], name: str) -> str:
    done = tailor._run([*argv, "show", name], tailor.DRAFT_TIMEOUT)
    return done.stdout if done.returncode == 0 else ""


def changes(before: str, after: str) -> dict:
    """{added, removed}: the resume's lines that are new, and those taken out (blank lines and moves left out)."""
    old = [s.strip() for s in before.splitlines() if s.strip()]
    new = [s.strip() for s in after.splitlines() if s.strip()]
    added, removed = [], []
    for op in difflib.ndiff(old, new):
        if op.startswith("+ "):
            added.append(op[2:])
        elif op.startswith("- "):
            removed.append(op[2:])
    moved = set(added) & set(removed)
    return {"added": [s for s in added if s not in moved][:MOST_LINES],
            "removed": [s for s in removed if s not in moved][:MOST_LINES]}


def _before(folder: Path, argv: list[str], name: str, note: str) -> str:
    """The resume as it was before this redo: read once, the first round, and kept until it is done."""
    path = folder / BEFORE
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        if kept.get("note") == note and kept.get("version") == name:
            return str(kept.get("text") or "")
    except (OSError, ValueError, AttributeError):
        pass
    text = _show(argv, name)
    filelock.write_json(path, {"note": note, "version": name, "text": text})
    return text


def redo(cfg: Config, store: Store, key: str, note: str) -> dict:
    """tailor.tailor's answer for the rebuild, with `redo`: {at, note, version, added, removed, not_shown}."""
    job, rec = store.find(key)
    if rec.get("status") in STAGES:
        raise tailor.TailorError("Already applied: the resume that was sent stays as it is")
    note = redonote.clean(note)
    argv = tailor.command(cfg.resume_kit)
    versions = tailor._versions(argv)
    name, new = tailor._version_for(job, store.package(job.key).resume(), versions)
    folder = cover.folder_of(store, job.key)
    folder.mkdir(parents=True, exist_ok=True)
    before = "" if new else _before(folder, argv, name, note)
    with redonote.using(cfg, note):
        got = tailor.tailor(cfg, store, key, versions, redo=True)
    record = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "note": note, "version": name,
              **changes(before, _show(argv, name)), "not_shown": got.get("not_shown") or []}
    filelock.write_json(folder / FILE, record)
    (folder / BEFORE).unlink(missing_ok=True)
    return {**got, "redo": record}


def state(store: Store, key: str) -> dict | None:
    """The last redo with a note, as kept; None when there was none."""
    try:
        got = json.loads((cover.folder_of(store, key) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return got if isinstance(got, dict) else None
