"""The person's notes for the next Prepare: "lead with the detection work", typed in the Prepare dialog's "What should
change?" box after reading a packet in the morning.

A note is for one job (redone now, or in tonight's batch) or for every job in tonight's batch; `keep` holds a
tonight note for later nights too. Kept notes are listed in Settings and on the Queue, each removable, and each packet
says which notes shaped it (prepmany.py). A note only reorders, selects and rewords confirmed facts (redonote.py).
Kept in FILE beside the store; never sent anywhere but into the prompts of the Prepare it shapes.
"""

from __future__ import annotations

import secrets
from datetime import datetime

from . import filelock, redonote
from .store import Store

FILE = "prep-notes.json"
WHAT = ("resume", "cover")
SCOPES = ("job", "night")


def _path(store: Store):
    return store.packages.parent / FILE


def _load(store: Store) -> list[dict]:
    import json
    try:
        got = json.loads(_path(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [n for n in got.get("notes") or [] if isinstance(n, dict) and n.get("id")] if isinstance(got, dict) else []


def _edit(store: Store, fn):
    with filelock.locked(_path(store)):
        notes = _load(store)
        out = fn(notes)
        filelock.write_json(_path(store), {"notes": notes})
        return out


def add(store: Store, text: str, what: str, scope: str, key: str = "", keep: bool = False) -> dict:
    """A note for tonight: for the job `key` (scope "job") or every job in tonight's batch ("night"). ValueError
    when it is empty or the choice isn't one of the above."""
    text = redonote.clean(text)
    if not text:
        raise ValueError("write what should change")
    if what not in WHAT or scope not in SCOPES or (scope == "job" and not key):
        raise ValueError(f"what is one of {WHAT}, scope one of {SCOPES}; a job's note names its job")
    note = {"id": secrets.token_hex(4), "text": text, "what": what, "scope": scope,
            "key": key if scope == "job" else "", "keep": bool(keep) and scope == "night",
            "at": datetime.now().astimezone().isoformat(timespec="seconds")}

    def put(notes):
        if scope == "job":  # one waiting note per job and document: the newest
            notes[:] = [n for n in notes if not (n["scope"] == "job" and n["key"] == key and n["what"] == what)]
        notes.append(note)
        return note
    return _edit(store, put)


def remove(store: Store, note_id: str) -> bool:
    def drop(notes):
        before = len(notes)
        notes[:] = [n for n in notes if n["id"] != note_id]
        return len(notes) < before
    return _edit(store, drop)


def listing(store: Store) -> list[dict]:
    """Every waiting note, newest first."""
    return sorted(_load(store), key=lambda n: n.get("at", ""), reverse=True)


def for_job(store: Store, key: str) -> list[dict]:
    """The notes tonight's batch gives this job: its own, then every-job ones."""
    notes = _load(store)
    return [n for n in notes if n["scope"] == "job" and n["key"] == key] + [n for n in notes if n["scope"] == "night"]


def redo_keys(store: Store) -> dict[str, list[str]]:
    """{job key: the documents to redo} for the jobs with a note of their own waiting for tonight."""
    out: dict[str, list[str]] = {}
    for n in _load(store):
        if n["scope"] == "job" and n["what"] not in out.setdefault(n["key"], []):
            out[n["key"]].append(n["what"])
    return out


def text_for(notes: list[dict], what: str) -> str:
    """The notes for one document as one note."""
    return redonote.clean(" ".join(n["text"] for n in notes if n["what"] == what))


def used(store: Store, ids: list[str]) -> None:
    """A night's batch took these: a job's own notes and every-job ones not kept for later nights are done."""
    gone = set(ids)
    _edit(store, lambda notes: notes.__setitem__(slice(None), [n for n in notes if n["id"] not in gone or n["keep"]]))
