"""`jobwatch remove KEY`: take one wrongly tracked job out (a duplicate an import added), never one that holds
something the person kept unless they say so. Made-up companies."""

import pytest

from jobwatch import cli, config, remove
from jobwatch.store import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    yield s
    s.close()


def test_a_job_with_nothing_kept_is_removed_with_everything_that_points_at_it(store):
    keep = store.add("Initech", "Staff Engineer", status="applied", applied="2026-12-01")
    stray = store.add("Initech United", "Staff Engineer", status="applied", applied="2026-12-01")
    store.set_via(stray.key, "mygreenhouse-applications")
    store.db.execute("INSERT INTO posting_checked (key, checked_at) VALUES (?, '2026-12-01')", (stray.key,))
    folder = store.package(stray.key).dir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "posting.txt").write_text("the posting as saved")
    p = remove.plan(store, stray.key)
    assert p.key == stray.key and p.held == [] and p.blocked == ""
    assert store.job(stray.key) is not None  # a plan changes nothing
    remove.apply(store, p)
    assert store.job(stray.key) is None and store.job(keep.key) is not None
    assert store.db.execute("SELECT count(*) FROM status_history WHERE key=?", (stray.key,)).fetchone()[0] == 0
    assert store.db.execute("SELECT count(*) FROM posting_checked WHERE key=?", (stray.key,)).fetchone()[0] == 0
    assert not folder.exists()  # only the posting copy the add kept


def test_a_job_holding_rounds_a_package_or_your_own_note_needs_force(store):
    job = store.add("Globex", "Detection Engineer", status="interviewing", note="Spoke to the hiring manager.")
    store.add_round(job.key, kind="recruiter_screen", day="2026-11-20", state="done")
    store.package(job.key).write(note="Sent the tailored resume.")
    folder = store.package(job.key).dir
    p = remove.plan(store, job.key)
    assert p.held == ["a note of your own", "1 interview round", "a saved application package"]
    with pytest.raises(ValueError, match="holds"):
        remove.apply(store, p)
    assert store.job(job.key) is not None
    remove.apply(store, p, force=True)
    assert store.job(job.key) is None and not folder.exists()
    assert store.db.execute("SELECT count(*) FROM interview_rounds WHERE key=?", (job.key,)).fetchone()[0] == 0


def test_a_job_another_points_to_as_its_twin_is_never_removed(store):
    one = store.add("Umbrella", "Platform Engineer", status="applied")
    two = store.add("Umbrella Corp", "Platform Engineer", status="skipped")
    store.db.execute("UPDATE jobs SET duplicate_of=? WHERE key=?", (one.key, two.key))
    p = remove.plan(store, one.key)
    assert "another job" in p.blocked
    with pytest.raises(ValueError, match="another job"):
        remove.apply(store, p, force=True)


def test_the_command_says_what_it_would_remove_and_removes_it_only_with_apply(tmp_path, watchlist, capsys):
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    stray = s.add("Initech United", "Staff Engineer", status="applied", applied="2026-12-01")
    s.close()
    cli.main(["-c", str(watchlist), "remove", stray.key])
    out = capsys.readouterr().out
    assert stray.key in out and "Nothing changed" in out
    cli.main(["-c", str(watchlist), "remove", stray.key, "--apply"])
    assert "Removed" in capsys.readouterr().out
    s = Store(cfg.state)
    try:
        assert s.job(stray.key) is None
    finally:
        s.close()
    with pytest.raises(SystemExit):
        cli.main(["-c", str(watchlist), "remove", stray.key])
