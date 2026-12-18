"""A state file made by an older jobwatch opens and works: every column a CREATE TABLE has now but the table first
shipped without is added to the file (`CREATE TABLE IF NOT EXISTS` leaves an existing table alone). Prod's file once
lacked morning_digests.total, and the morning digest failed with "no column named total"."""

import sqlite3
from datetime import UTC, datetime

import pytest

from jobwatch import scorestate, store
from jobwatch.store import Store

# Each table as it first shipped (its columns then; later ones are migrated, see store._LATER_COLUMNS and _ADDED). A new
# table needs its line here too, so a column added to it later without a migration is caught.
BASE = {
    "jobs": "key source company data first_seen last_seen closed status status_at note",
    "scores": "key resume result scored_at",
    "score_failures": "key resume model error failed_at",
    "score_usage": "day backend jobs",
    "company_usage": "day company jobs",
    "score_skipped": "day key why by",
    "scorer_down": "scorer reason since until",
    "score_cost": "day backend model batch jobs input_tokens output_tokens cache_write_tokens cache_read_tokens",
    "credit_spend": "day model jobs input_tokens output_tokens cache_write_tokens cache_read_tokens usd",
    "pay_pages": "url body fetched_at",
    "fetches": "at boards jobs new errors warnings",
    "hosted_pages": "source board up checked_at",
    "unwatched": "company name entry found_by found_at dismissed_at",
    "board_checks": "entry read_at seconds quiet told",
    "unwatched_jobs": "company key seen_at",
    "backfill_tried": "key tried_at",
    "read_tried": "key tried_at outcome",
    "list_unplaced": "key why at",
    "repost_judged": "company repost at",
    "posting_checked": "key checked_at",
    "posting_open": "key seen_at",
    "closed_notices": "key closed found_at notified_at dismissed_at",
    "closed_confirmed": "key closed confirmed_at",
    "drafts": "key inputs reply made_at",
    "morning_digests": "day at items",
    "logos": "company site ctype body fetched_at",
    "secrets": "name value",
    "referral_feedback": "person verdict note set_at",
    "added_people": "person name company title note reach url email phone added_at",
    "profile_links": "company_key name_key name company url set_at",
    "comps": "key base bonus equity signon asked offered note set_at",
    "company_health": "company name listing stage raised revenue headcount layoffs rating risk sources as_of set_at",
    "activity": "at kind text ok detail by",
    "note_history": "id key note replaced_at",
    "status_history": "id key status at",
    "interview_rounds": "id key kind state day time length who mode outcome note source created_at",
    "round_declined": "key day kind why at",
    "story_evidence": "key result checked_at",
    "place_by_hand": "key locations remote set_at",
    "knockout_kept": "key kept_at",
    "flags": "name value",
    "merged_keys": "old new at",
    "score_stale": "key marked_at reason",
    "score_kept": "family adopted kept_at",
    "score_decisions": "id at action reason resume scope jobs",
}
HAND_ADDED = {("activity", "job_keys")}  # added by Store.__init__ itself: it backfills the rows


def current_shape() -> dict[str, list[str]]:
    """Each table's columns as the CREATE TABLE statements make them."""
    db = sqlite3.connect(":memory:")
    db.executescript(store._SCHEMA + scorestate.SCHEMA)
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {t: [r[1] for r in db.execute(f"PRAGMA table_info({t})")] for t in names}


def migrated() -> set[tuple[str, str]]:
    return ({("jobs", c) for c in store._ADDED} | {(t, c) for t, c, _ in store._LATER_COLUMNS} | HAND_ADDED)


def make_oldest(path):
    """A state file whose every table has only its first columns (all text: the shapes the migrations meet)."""
    db = sqlite3.connect(path)
    for table, columns in BASE.items():
        db.execute(f"CREATE TABLE {table} ({', '.join(columns.split())})")
    db.commit()
    db.close()


def columns_of(path) -> dict[str, set[str]]:
    db = sqlite3.connect(path)
    try:
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: {r[1] for r in db.execute(f"PRAGMA table_info({t})")} for t in tables}
    finally:
        db.close()


def test_every_table_has_its_first_shape_recorded():
    assert set(current_shape()) == set(BASE), "a table was added or dropped: record its first shape in BASE"


def test_every_column_of_every_table_is_in_its_first_shape_or_has_a_migration():
    missing = [f"{table}.{column}" for table, columns in current_shape().items() for column in columns
               if column not in BASE[table].split() and (table, column) not in migrated()]
    assert not missing, (f"{missing}: columns a CREATE TABLE has that an older state file lacks, with no migration: "
                         "add each to store._LATER_COLUMNS")


def test_the_oldest_state_file_opens_and_gains_every_column(tmp_path):
    path = tmp_path / "old" / "state.db"
    path.parent.mkdir()
    make_oldest(path)
    Store(path).close()
    have = columns_of(path)
    for table, columns in current_shape().items():
        assert set(columns) <= have[table], f"{table} lacks {set(columns) - have[table]}"
    Store(path).close()                                    # opening it again changes nothing
    assert columns_of(path) == have


def test_a_digest_is_saved_and_read_in_a_file_from_before_its_total(tmp_path):
    path = tmp_path / "state.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE morning_digests (day TEXT PRIMARY KEY, at TEXT NOT NULL, items TEXT NOT NULL)")
    old.execute("INSERT INTO morning_digests VALUES ('2026-11-26', '2026-11-26T14:00:00+00:00', '[{\"title\": \"A\"}, "
                "{\"title\": \"B\"}]')")
    old.commit()
    old.close()
    s = Store(path)
    try:
        before = s.morning_digest("2026-11-26")
        assert before["total"] == 2 and [i["title"] for i in before["items"]] == ["A", "B"]   # counted from its items
        s.save_morning_digest("2026-11-27", [{"title": "C"}], total=7, at=datetime(2026, 11, 27, 14, tzinfo=UTC))
        assert s.morning_digest("2026-11-27")["total"] == 7
        assert s.morning_digest()["day"] == "2026-11-27"
    finally:
        s.close()
    s = Store(path)                                        # a second open: nothing to add, nothing lost
    try:
        assert s.morning_digest("2026-11-27")["total"] == 7 and s.morning_digest("2026-11-26")["total"] == 2
    finally:
        s.close()


def test_a_read_only_open_of_an_older_file_still_reads_its_digest(tmp_path):
    path = tmp_path / "state.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE morning_digests (day TEXT PRIMARY KEY, at TEXT NOT NULL, items TEXT NOT NULL)")
    old.execute("INSERT INTO morning_digests VALUES ('2026-11-26', '2026-11-26T14:00:00+00:00', "
                "'[{\"title\": \"A\"}]')")
    old.commit()
    old.close()
    s = Store(path, read_only=True)
    try:
        assert s.morning_digest()["total"] == 1
    finally:
        s.close()


@pytest.mark.parametrize("table, column", sorted(migrated()))
def test_each_migration_names_a_column_of_a_real_table(table, column):
    if (table, column) == ("jobs", "slim"):
        pytest.skip("slim is set by prune, not in the CREATE TABLE")
    assert column in current_shape()[table]
