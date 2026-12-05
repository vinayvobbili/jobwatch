"""The read-only checks around `jobwatch dupes --merge` (jobwatch/mergecheck.py). Every company and job is made up."""

import shutil

import pytest
import yaml

from jobwatch import backup, boardmerge, config, cover, mergecheck
from jobwatch.models import Job
from jobwatch.package import Package
from jobwatch.store import MANUAL, Store

BOARD = Job("greenhouse", "umbrellacorp", "7001", "Senior Platform Engineer",
            "https://job-boards.greenhouse.io/umbrellacorp/jobs/7001", locations=["Boulder, CO"],
            company_name="Umbrella")
MINE = Job(MANUAL, "umbrella", "senior-platform-engineer", "Senior Platform Engineer", BOARD.url,
           locations=["Boulder, CO"], company_name="Umbrella")


@pytest.fixture
def applied(tmp_path):
    """An application added by hand, with a note, a round and a package, and the same posting on the board."""
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({"companies": [{"board": "greenhouse:umbrellacorp", "name": "Umbrella"}],
                                    "state": "state.db", "cache": "cache"}))
    cfg = config.load(path)
    store = Store(cfg.state)
    for job in (MINE, BOARD):
        store.keep(job)
    store.set_status([MINE.key], "applied", note="Called by Pat.")
    with store.db:
        store.db.execute("INSERT INTO interview_rounds (key, kind, day, created_at) VALUES (?, 'screen', "
                         "'2026-02-03', '2026-02-01')", (MINE.key,))
    Package(store.packages, MINE.key).attach("resume.pdf", b"sent")
    yield cfg, store
    store.close()


def test_a_merge_that_keeps_everything_compares_clean(applied, tmp_path, capsys):
    cfg, store = applied
    archive, _ = backup.backup(cfg, tmp_path / "kept")
    assert BOARD.key in mergecheck.review(cfg, store)
    for match in boardmerge.plan(cfg, store).matches:
        boardmerge.apply(cfg, store, match)
    assert mergecheck.main(["compare", str(archive), str(cfg.state.parent), "--into", str(tmp_path),
                            "--company", "umbrella"]) == 0
    said = capsys.readouterr().out
    assert "jobs that lost something: 0" in said
    assert f"was new; now has the tracking of {MINE.key}" not in said  # an unseen posting had nothing to lose


def test_a_posting_you_had_skipped_takes_your_applications_tracking_without_counting_as_lost(applied, tmp_path):
    cfg, store = applied
    store.set_status([BOARD.key], "skipped")
    before = mergecheck.State(mergecheck.unpack(backup.backup(cfg, tmp_path / "kept")[0], tmp_path))
    for match in boardmerge.plan(cfg, store).matches:
        boardmerge.apply(cfg, store, match)
    text, lost = mergecheck.compare(before, mergecheck.State(cfg.state.parent))
    assert lost == 0
    assert f"was skipped; now has the tracking of {MINE.key}" in text


def test_a_lost_round_file_and_orphaned_letter_are_reported(applied, tmp_path):
    cfg, store = applied
    letters = tmp_path / "covers" / "manual_umbrella_senior-platform-engineer"
    letters.mkdir(parents=True)
    (letters / "v1.md").write_text("Hello")
    before = tmp_path / "before"
    before.mkdir()
    shutil.copy(backup.backup(cfg, tmp_path / "kept")[0], before / "a.tar.gz")
    was = mergecheck.State(mergecheck.unpack(before / "a.tar.gz", tmp_path), tmp_path / "covers")
    for match in boardmerge.plan(cfg, store).matches:
        boardmerge.apply(cfg, store, match)
    with store.db:
        store.db.execute("DELETE FROM interview_rounds")
    (Package(store.packages, BOARD.key).dir / "resume.pdf").unlink()
    cover.folder_of(store, BOARD.key).rename(letters)  # as an earlier jobwatch's merge left them
    text, lost = mergecheck.compare(was, mergecheck.State(cfg.state.parent))
    assert lost == 1
    assert "interview_rounds: 1 row(s) missing" in text
    assert "packages: 1 of " in text and "as they were: resume.pdf" in text
    assert "covers: 1 of 1 file(s)" in text and "still under the old key" in text
