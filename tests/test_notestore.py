"""An application's note as entries (notelog.py, notestore.py, notesapi.py): the split keeps every character, a state
file from before entries is migrated once and backed up, every writer keeps the entries and the note's text together,
and the entries come back from the text when something else changed it. Made-up data, temp state files only."""

import sqlite3
from pathlib import Path

import pytest

from jobwatch import notelog, notesapi
from jobwatch.store import Store

OLD = ("11/13 HM round: Dana Reyes said the team is 6 people. 2026-11-16: 11/16 12:54 PM: Dana Reyes (Guide portal "
       "email) - interview is booked.\nSecond line of the email.\n\nA new paragraph. "
       "2026-11-20: Recruiter screen done. 2026-11-22: Sent a thank-you.")


@pytest.mark.parametrize("note", [
    OLD, "", "   ", "no dates at all", "2026-11-20: only one", "  2026-11-20: leading space",
    "11/20: a\n11/21: b\n2026-11-22: c", "moved from 11/20 to 11/21: not a prefix", "2026-13-45: odd day",
    "2026-11-20: a   \n\n  2026-11-21: b  \n", "2026-11-20: 2026-11-21: nested", "tail 2026-11-20: x 2026-11-21:",
])
def test_the_split_renders_back_to_the_same_text(note):
    assert notelog.render(notelog.split(note)) == note


def test_the_first_chunk_before_a_date_is_the_undated_entry_and_odd_text_stays_whole():
    got = notelog.split(OLD)
    assert [e["label"] for e in got] == ["", "2026-11-16", "2026-11-20", "2026-11-22"]
    assert got[0]["text"].startswith("11/13 HM round") and got[1]["text"].startswith("11/16 12:54 PM: Dana Reyes")
    assert "Second line of the email.\n\nA new paragraph." in got[1]["text"]  # paragraphs kept
    odd = notelog.split("2026-13-45: odd day")
    assert odd[0]["label"] == "2026-13-45" and odd[0]["text"] == "odd day"
    assert notelog.split("") == [] and notelog.split(None) == []


def test_the_timeline_is_latest_first_and_an_undated_lead_comes_last():
    got = [e["label"] for e in notelog.timeline(notelog.split(OLD))]
    assert got == ["2026-11-22", "2026-11-20", "2026-11-16", ""]


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    yield s
    s.close()


def job(store, note=None):
    return store.add("Initech", "Platform Engineer", status="applied", note=note).key


def old_state(path: Path, note: str):
    """A state file as it was before entries: the note is only text, and the file's version is the last one before."""
    s = Store(path)
    key = job(s, note)
    s.db.execute("DELETE FROM job_notes")
    s.db.execute("DELETE FROM notes_backup")
    s.db.execute("PRAGMA user_version=3")
    s.db.commit()
    s.close()
    return key


def test_migration_splits_notes_once_keeps_the_text_and_a_backup(tmp_path):
    path = tmp_path / "state.db"
    key = old_state(path, OLD)
    s = Store(path)
    try:
        assert s.find(key)[1]["note"] == OLD  # the text every reader sees is unchanged
        rows = s.note_entries(key)
        assert notelog.render(rows) == OLD
        assert [r["label"] for r in rows] == ["", "2026-11-16", "2026-11-20", "2026-11-22"]
        assert s.db.execute("SELECT note FROM notes_backup WHERE key=?", (key,)).fetchone()["note"] == OLD
        assert s.db.execute("PRAGMA user_version").fetchone()[0] == 4
        copies = list(tmp_path.glob("state.db.before-note-entries-*"))
        assert len(copies) == 1
        old = sqlite3.connect(copies[0])  # the file as it was: no entries yet, the note as text
        assert old.execute("SELECT note FROM jobs WHERE key=?", (key,)).fetchone()[0] == OLD
        assert old.execute("SELECT count(*) FROM job_notes").fetchone()[0] == 0
        old.close()
    finally:
        s.close()
    ids = [r["id"] for r in Store(path).note_entries(key)]
    again = Store(path)  # opened again: nothing split twice, no second copy, the same ids
    try:
        assert [r["id"] for r in again.note_entries(key)] == ids
        assert len(list(tmp_path.glob("state.db.before-note-entries-*"))) == 1
        assert again.db.execute("SELECT count(*) FROM job_notes").fetchone()[0] == len(ids)
    finally:
        again.close()


def test_migration_runs_again_after_a_failed_copy_and_changes_nothing_meanwhile(tmp_path, monkeypatch):
    path = tmp_path / "state.db"
    key = old_state(path, OLD)
    monkeypatch.setattr(Store, "_copy_before_notes", lambda self: (_ for _ in ()).throw(OSError("disk full")))
    s = Store(path)  # the open still works, on the text
    try:
        assert s.find(key)[1]["note"] == OLD
        assert s.db.execute("SELECT count(*) FROM job_notes").fetchone()[0] == 0
        assert s.db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert notelog.render(s.note_entries(key)) == OLD  # read before it is migrated: split on the fly
    finally:
        s.close()
    monkeypatch.undo()
    s = Store(path)
    try:
        assert s.db.execute("PRAGMA user_version").fetchone()[0] == 4 and len(s.note_entries(key)) == 4
    finally:
        s.close()


def test_the_backup_can_be_forgotten(tmp_path):
    path = tmp_path / "state.db"
    old_state(path, OLD)
    s = Store(path)
    try:
        assert s.forget_note_backup() == 1
        assert s.db.execute("SELECT count(*) FROM notes_backup").fetchone()[0] == 0
    finally:
        s.close()


def test_every_writer_keeps_entries_and_text_together_and_tags_who_wrote(store):
    key = job(store, "2026-11-10: Applied through a referral.")
    store.add_note(key, "Recruiter replied: onsite only", source="email")
    store.add_note(key, "Posting read from the page")
    store.add_note(key, "Asked about the team size", source="you")
    rec = store.find(key)[1]
    assert notelog.render(store.note_entries(key)) == rec["note"]
    got = store.note_timeline(key)
    assert [(e["source"], e["text"]) for e in got] == [
        ("you", "Asked about the team size"), ("jobwatch", "Posting read from the page"),
        ("email", "Recruiter replied: onsite only"), ("you", "Applied through a referral.")]


def test_replacing_the_whole_text_keeps_the_entries_that_are_still_there(store):
    key = job(store, "2026-11-10: First.")
    store.add_note(key, "Second", source="email")
    before = {e["text"]: e["id"] for e in store.note_timeline(key)}
    text = store.find(key)[1]["note"]
    store.track(key, note=text + " 2026-11-30: Third by hand.")
    got = {e["text"]: e for e in store.note_timeline(key)}
    assert got["First."]["id"] == before["First."] and got["Second"]["id"] == before["Second"]
    assert got["Second"]["source"] == "email" and got["Third by hand."]["source"] == "you"
    store.track(key, note="")  # clearing the note clears the entries
    assert store.note_timeline(key) == [] and store.find(key)[1]["note"] is None


def test_an_entry_can_be_edited_deleted_and_put_back(store):
    key = job(store, "2026-11-10: First.")
    store.add_note(key, "Second", source="email")
    store.add_note(key, "Third")
    by_text = {e["text"]: e for e in store.note_timeline(key)}
    first, second, third = by_text["First."], by_text["Second"], by_text["Third"]
    store.edit_note_entry(key, second["id"], "Second, corrected")
    assert "Second, corrected" in store.find(key)[1]["note"] and "Second " not in store.find(key)[1]["note"]
    removed = store.delete_note_entry(key, third["id"])
    kept = store.find(key)[1]["note"]
    assert "Third" not in kept and kept == notelog.render(store.note_entries(key))
    store.restore_note_entry(key, removed)
    assert [e["text"] for e in notelog.timeline(store.note_entries(key))] == ["Third", "Second, corrected", "First."]
    assert store.find(key)[1]["note"].endswith("Third")
    assert store.note_history(key)  # the text before each change is kept for `notes KEY --undo`
    with pytest.raises(ValueError, match="no note entry"):
        store.delete_note_entry(key, first["id"] + 1000)
    with pytest.raises(ValueError, match="delete it instead"):
        store.edit_note_entry(key, first["id"], "  ")


def test_entries_are_read_again_from_the_text_when_something_else_wrote_it(store):
    key = job(store, "2026-11-10: First.")
    older = "2026-11-10: First. 2026-11-12: Added by an older jobwatch."
    store.db.execute("UPDATE jobs SET note=? WHERE key=?", (older, key))
    store.db.commit()
    got = store.note_timeline(key)
    assert [e["text"] for e in got] == ["Added by an older jobwatch.", "First."]
    assert got[1]["source"] == "you"  # the one already there kept its source
    assert notelog.render(store.note_entries(key)) == store.find(key)[1]["note"]


def test_the_page_changes_an_entry_through_one_call(store):
    key = job(store, "2026-11-10: First.")
    out = notesapi.change(store, key, "add", {"text": "Called Dana Reyes"})
    assert out["count"] == 2 and out["entries"][0]["text"] == "Called Dana Reyes"
    assert out["entries"][0]["source"] == "you"
    out = notesapi.change(store, key, "delete", {"id": out["entries"][0]["id"]})
    assert out["count"] == 1 and out["removed"]["text"] == "Called Dana Reyes"
    out = notesapi.change(store, key, "restore", {"entry": out["removed"]})
    assert [e["text"] for e in out["entries"]] == ["Called Dana Reyes", "First."]
    fix = {"id": out["entries"][1]["id"], "text": "First, fixed", "day": "2026-11-09"}
    out = notesapi.change(store, key, "edit", fix)
    assert out["entries"][1]["day"] == "2026-11-09" and out["note"].startswith("2026-11-09: First, fixed")
    for bad in ({"action": "add", "text": " "}, {"action": "edit", "id": "x", "text": "a"}, {"action": "nope"},
                {"action": "restore"}, {"action": "edit", "id": out["entries"][1]["id"], "text": "a", "day": "11/9"}):
        with pytest.raises(ValueError):
            notesapi.change(store, key, bad["action"], bad)


def test_merging_two_jobs_keeps_both_their_entries(store):
    a = store.add("Initech", "Platform Engineer", status="applied", note="2026-11-10: On the first listing.").key
    b = store.add("Initech", "Platform Engineer II", status="applied", note="2026-11-12: On the second.").key
    store.merge_jobs(a, b, old_leads=False)
    assert [e["text"] for e in store.note_timeline(b)] == ["On the second.", "On the first listing."]
    assert store.db.execute("SELECT count(*) FROM job_notes WHERE key=?", (a,)).fetchone()[0] == 0
