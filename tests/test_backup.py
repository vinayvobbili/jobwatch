"""`jobwatch backup`: a dated copy of what can't be fetched again, restored from in the last test."""

import os
import plistlib
import sqlite3
import subprocess
import tarfile
from datetime import date

import pytest

from jobwatch import backup, config, cover
from jobwatch.store import Store


@pytest.fixture
def cfg(watchlist):
    c = config.load(watchlist)
    s = Store(c.state)
    s.add("Globex", "Staff Engineer", status="applied", note="Referred by Dana")
    s.package(s.find("Globex")[0].key).attach("resume.txt", b"my resume")
    letters = cover.folder_of(s, s.find("Globex")[0].key)
    letters.mkdir(parents=True)
    (letters / "v1.md").write_text("Dear Globex team,\n")
    s.close()
    (c.state.parent / "extension-token").write_text("not-a-real-token")
    (c.state.parent / "lca.db").write_bytes(b"big download")
    return c


def names(archive):
    with tarfile.open(archive) as tar:
        return tar.getnames()


def test_an_archive_holds_the_database_packages_and_watchlist_but_no_secret(cfg, tmp_path):
    archive, dropped = backup.backup(cfg, tmp_path / "out", day=date(2030, 1, 15))
    assert archive.name == "jobwatch-2030-01-15.tar.gz" and dropped == []
    held = names(archive)
    assert "state.db" in held and "packages" in held and f"config/{cfg.path.name}" in held
    assert any(n.endswith("resume.txt") for n in held)
    assert any(n.startswith("covers/") and n.endswith("v1.md") for n in held)
    assert not any("extension-token" in n or "lca.db" in n for n in held)


@pytest.mark.skipif(os.name == "nt", reason="Windows has no owner-only file mode")
def test_an_archive_is_readable_by_its_owner_only(cfg, tmp_path):
    """It lands in a synced folder, often shared with others on the computer: only you may read it."""
    archive, _ = backup.backup(cfg, tmp_path / "out", day=date(2030, 1, 15))
    assert archive.stat().st_mode & 0o777 == 0o600


def test_only_the_newest_are_kept_and_nothing_else_in_the_folder_is_touched(cfg, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    mine = out / "notes.txt"
    mine.write_text("keep me")
    for d in (1, 2, 3):
        _, dropped = backup.backup(cfg, out, keep=2, day=date(2030, 1, d))
    assert [p.name for p in dropped] == ["jobwatch-2030-01-01.tar.gz"]
    assert [p.name for p in backup.archives(out)] == ["jobwatch-2030-01-03.tar.gz", "jobwatch-2030-01-02.tar.gz"]
    assert mine.read_text() == "keep me"


def test_a_second_run_the_same_day_replaces_that_days_archive(cfg, tmp_path):
    for _ in range(2):
        backup.backup(cfg, tmp_path, day=date(2030, 1, 15))
    assert [p.name for p in backup.archives(tmp_path)] == ["jobwatch-2030-01-15.tar.gz"]


def test_a_failed_run_leaves_the_last_good_archive_and_no_partial_file(cfg, tmp_path, monkeypatch):
    out = tmp_path / "out"
    good, _ = backup.backup(cfg, out, day=date(2030, 1, 15))
    before = good.read_bytes()

    def broken(source, to):
        raise backup.BackupError("failed its check")
    monkeypatch.setattr(backup, "_copy_db", broken)
    with pytest.raises(backup.BackupError):
        backup.backup(cfg, out, day=date(2030, 1, 15))
    assert good.read_bytes() == before
    assert [p.name for p in out.iterdir()] == [good.name]


def test_a_bad_copy_of_the_database_is_refused(tmp_path):
    source = tmp_path / "bad.db"
    source.write_bytes(b"this is not a database at all, not even close" * 100)
    with pytest.raises((backup.BackupError, sqlite3.DatabaseError)):
        backup._copy_db(source, tmp_path / "copy.db")


def test_also_keeps_a_file_no_repo_holds_and_the_daily_job_keeps_it_too(cfg, tmp_path):
    extra = tmp_path / "answers.yaml"
    extra.write_text("city: Boulder")
    archive, _ = backup.backup(cfg, tmp_path / "out", also=[extra])
    assert "also/answers.yaml" in names(archive)
    assert "also/answers.yaml" in backup.contents(cfg, [extra])
    args = backup.definition(tmp_path / "w.yaml", tmp_path / "out", 12, [extra])["ProgramArguments"]
    assert args[args.index("--also") + 1] == str(extra)


def test_a_missing_also_fails_loudly_and_leaves_the_last_good_archive(cfg, tmp_path):
    out = tmp_path / "out"
    good, _ = backup.backup(cfg, out, day=date(2030, 1, 15))
    with pytest.raises(backup.BackupError, match="isn't there"):
        backup.backup(cfg, out, day=date(2030, 1, 15), also=[tmp_path / "moved.yaml"])
    assert [p.name for p in out.iterdir()] == [good.name]


def test_verify_opens_a_good_archive_and_a_git_repo_kept_with_it(cfg, tmp_path):
    repo = tmp_path / "private"
    repo.mkdir()
    run = ("git", "-C", str(repo), "-c", "user.name=Dana", "-c", "user.email=dana@example.com")
    subprocess.run(("git", "init", "-q", str(repo)), check=True)
    (repo / "notes.md").write_text("hello")
    subprocess.run((*run, "add", "notes.md"), check=True)
    subprocess.run((*run, "commit", "-qm", "first"), check=True)
    head = subprocess.run((*run, "rev-parse", "--short", "HEAD"), check=True, capture_output=True, text=True).stdout
    archive, _ = backup.backup(cfg, tmp_path / "out", also=[repo])
    said = backup.verify(archive)
    assert "database ok, 1 jobs" in said[0]
    assert f"also/private: git repo ok, at {head.strip()}" in said


def test_verify_refuses_a_damaged_repo(cfg, tmp_path):
    repo = tmp_path / "private"
    (repo / ".git").mkdir(parents=True)
    archive, _ = backup.backup(cfg, tmp_path / "out", also=[repo])
    with pytest.raises(backup.BackupError, match="is damaged"):
        backup.verify(archive)


def test_verify_refuses_an_archive_with_no_good_database(tmp_path):
    bad = tmp_path / "jobwatch-2030-01-15.tar.gz"
    with tarfile.open(bad, "w:gz"):
        pass
    with pytest.raises(backup.BackupError, match="no database"):
        backup.verify(bad)


def test_today_hears_when_the_daily_job_has_stopped(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "plist_path", lambda: tmp_path / "job.plist")
    out = tmp_path / "out"
    assert backup.overdue() is None  # no daily job: nothing was promised
    with (tmp_path / "job.plist").open("wb") as f:
        plistlib.dump(backup.definition(tmp_path / "w.yaml", out, 12), f)
    assert backup.overdue()["last"] is None  # installed, and nothing has ever landed
    backup.backup(cfg, out, day=date(2030, 1, 15))
    assert backup.overdue(today=date(2030, 1, 17)) is None
    late = backup.overdue(today=date(2030, 1, 18))
    assert late["last"] == "2030-01-15" and late["dest"] == str(out)


def test_keeping_none_is_refused(cfg, tmp_path):
    with pytest.raises(backup.BackupError, match="at least one"):
        backup.backup(cfg, tmp_path, keep=0)


def test_no_database_says_so(cfg, tmp_path):
    cfg.state.unlink()
    with pytest.raises(backup.BackupError, match="nothing to back up"):
        backup.backup(cfg, tmp_path)


def test_the_folder_is_a_synced_drive_when_there_is_one(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(backup.socket, "gethostname", lambda: "studio.local")
    assert backup.default_dest() == tmp_path / "jobwatch-backups"
    (tmp_path / "Google Drive" / "My Drive").mkdir(parents=True)
    assert backup.default_dest() == tmp_path / "Google Drive" / "My Drive" / "Backups" / "jobwatch" / "studio"


def drive_folder(home):
    return home / "Google Drive" / "My Drive" / "Backups" / "jobwatch" / "studio"


def streamed(home):
    """A made-up Google Drive for desktop mount, as macOS has it."""
    mount = home / "Library" / "CloudStorage" / "GoogleDrive-dana@example.com"
    (mount / "My Drive").mkdir(parents=True)
    return mount


@pytest.mark.parametrize("drive", backup.DRIVES)
def test_a_synced_drive_that_is_not_there_is_never_made(cfg, tmp_path, monkeypatch, drive):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    with pytest.raises(backup.BackupError, match=r"isn't there.*Nothing was backed up"):
        backup.backup(cfg, home / drive.removeprefix("~/") / "Backups")
    assert list(home.iterdir()) == []


def test_a_plain_folder_where_the_drive_link_should_be_is_refused(cfg, tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    streamed(home)
    (home / "Google Drive" / "My Drive").mkdir(parents=True)
    with pytest.raises(backup.BackupError, match="plain folder"):
        backup.backup(cfg, drive_folder(home))
    assert list((home / "Google Drive" / "My Drive").iterdir()) == []


@pytest.mark.skipif(os.name == "nt", reason="making a link needs rights Windows may not give")
def test_the_link_into_google_drive_is_backed_up_through(cfg, tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    mount = streamed(home)
    (home / "Google Drive").symlink_to(mount)
    archive, _ = backup.backup(cfg, drive_folder(home), day=date(2030, 1, 15))
    assert (mount / "My Drive" / "Backups" / "jobwatch" / "studio" / archive.name).is_file()


def test_a_drive_kept_as_a_real_folder_is_fine_without_a_streamed_one(cfg, tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    (home / "Google Drive" / "My Drive").mkdir(parents=True)
    assert backup.backup(cfg, drive_folder(home))[0].is_file()


def test_today_does_not_count_copies_that_never_left_this_computer(cfg, tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setattr(backup, "plist_path", lambda: tmp_path / "job.plist")
    with (tmp_path / "job.plist").open("wb") as f:
        plistlib.dump(backup.definition(tmp_path / "w.yaml", drive_folder(home), 12), f)
    (home / "Google Drive" / "My Drive").mkdir(parents=True)
    backup.backup(cfg, drive_folder(home), day=date(2030, 1, 15))
    assert backup.overdue(today=date(2030, 1, 15)) is None
    streamed(home)  # the link is gone and the folder in its place is only a folder
    assert backup.overdue(today=date(2030, 1, 15))["last"] is None


def test_the_daily_job_runs_this_jobwatch_with_the_same_folder(tmp_path):
    job = backup.definition(tmp_path / "w.yaml", tmp_path / "out", 12)
    assert job["StartCalendarInterval"] == {"Hour": backup.HOUR, "Minute": backup.MINUTE}
    args = job["ProgramArguments"]
    assert args[args.index("--dest") + 1] == str(tmp_path / "out") and args[args.index("--keep") + 1] == "12"
    assert "backup" in args and str(tmp_path / "w.yaml") in args


def test_a_restored_archive_has_every_job_and_package(cfg, tmp_path):
    archive, _ = backup.backup(cfg, tmp_path / "out")
    home = tmp_path / "restored"
    with tarfile.open(archive) as tar:
        tar.extractall(home, filter="data")
    s = Store(home / "state.db")
    job, rec = s.find("Globex")
    assert (job.title, rec["note"]) == ("Staff Engineer", "Referred by Dana")
    assert any(p.name == "resume.txt" for p in s.package(job.key).dir.rglob("*"))
    s.close()


def test_a_run_by_hand_keeps_what_the_daily_job_keeps(watchlist, cfg, tmp_path, monkeypatch):
    from jobwatch.cli import main
    kept, out = tmp_path / "notes.txt", tmp_path / "out"
    kept.write_text("no repo holds this")
    monkeypatch.setattr(backup, "plist_path", lambda: tmp_path / "job.plist")
    with (tmp_path / "job.plist").open("wb") as f:
        plistlib.dump(backup.definition(watchlist, out, 12, [kept]), f)
    assert backup.installed_also(out) == [kept]
    assert backup.installed_also(tmp_path / "elsewhere") == []
    assert main(["-c", str(watchlist), "backup", "--dest", str(out)]) in (0, None)
    assert "also/notes.txt" in names(backup.archives(out)[0])


def test_the_command_says_where_it_wrote(watchlist, cfg, tmp_path, capsys):
    from jobwatch.cli import main
    assert main(["-c", str(watchlist), "backup", "--dest", str(tmp_path / "out")]) in (0, None)
    out = capsys.readouterr().out
    assert "jobwatch-" in out and str(tmp_path / "out") in out
    assert main(["-c", str(watchlist), "backup", "--list"]) in (0, None)
    assert "state.db" in capsys.readouterr().out
