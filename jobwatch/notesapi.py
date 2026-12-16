"""What the page's notes timeline asks of an application's note, one entry at a time (POST /api/note): add an
entry, edit one's words or day, delete one, and restore one that was deleted (the Undo). Every answer carries the
note's entries as the page shows them (latest first) and its text, so the page draws from what is stored."""

from __future__ import annotations

from .store import Store


def change(store: Store, key: str, action: str, body: dict) -> dict:
    """Do `action` (add, edit, delete, restore) on the note of the job `key`; ValueError says what is wrong."""
    job, _ = store.find(key)
    removed = None
    if action == "add":
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("write the note first")
        store.add_note(job.key, text, source="you")
    elif action == "edit":
        text = body.get("text")
        if not isinstance(text, str):
            raise ValueError("text must be text")
        store.edit_note_entry(job.key, _id(body), text, day=body.get("day"))
    elif action == "delete":
        removed = store.delete_note_entry(job.key, _id(body))
    elif action == "restore":
        entry = body.get("entry")
        if not isinstance(entry, dict) or not all(k in entry for k in ("pos", "label", "day", "text", "source")):
            raise ValueError("restore needs the entry that was deleted")
        store.restore_note_entry(job.key, entry)
    else:
        raise ValueError("action must be add, edit, delete or restore")
    entries = store.note_timeline(job.key)
    return {"key": job.key, "entries": entries, "count": sum(1 for e in entries if e["label"]),
            "note": store.find(job.key)[1].get("note"), **({"removed": removed} if removed else {})}


def _id(body: dict) -> int:
    if not isinstance(body.get("id"), int) or isinstance(body.get("id"), bool):
        raise ValueError("send the entry's id")
    return body["id"]
