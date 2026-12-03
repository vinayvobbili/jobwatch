"""A copy of the state file is marked as one, and nothing that shows a notification or writes Reminders runs on it:
a check of a fix on a copy once popped a real macOS notification. The notifier is faked (`popped`); the real senders
are guarded by conftest (osascript and terminal-notifier raise)."""

import plistlib
import sqlite3
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
import yaml

from jobwatch import cli, closed_notice, config, copymark, morning, prune, reminders, timing
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.watch import FetchReport

NOW = datetime.now(UTC)
NOT_SHOWN = "[not shown: this is a copy]"


def make_live(tmp_path, name="live"):
    """A watchlist and state file that look live, with one new matching job."""
    folder = tmp_path / name
    folder.mkdir()
    (folder / "resume.txt").write_text("Jordan Rivera, platform engineer")
    path = folder / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": ["greenhouse:initech"], "state": "state.db", "resume": "resume.txt",
        "filters": {"locations": ["remote"], "min_salary": 100000}}))
    cfg = config.load(path)
    store = Store(cfg.state)
    j = Job(source="greenhouse", company="initech", id="1", title="Platform Engineer", url="https://boards.example/1",
            locations=["Remote"], description="Build things.")
    j.set_pay(150000, 190000, "USD")
    store.sync("greenhouse", "initech", [j], close_missing=False)
    store.db.execute("UPDATE jobs SET first_seen=? WHERE key=?", ((NOW - timedelta(hours=3)).isoformat(), j.key))
    store.db.commit()
    store.close()
    return path, cfg


def copy_of(tmp_path, live_cfg, how="timing"):
    """The watchlist over a copy made by one of jobwatch's own helpers; (config path, copy path)."""
    copy = tmp_path / "copy.db"
    if how == "timing":
        timing.copy_store(live_cfg.state, copy)
    else:
        s = Store(live_cfg.state)
        made = prune.copy_before(s)
        s.close()
        made.rename(copy)
    path = tmp_path / "copy.yaml"
    path.write_text(yaml.safe_dump({**yaml.safe_load(live_cfg.path.read_text()), "state": str(copy)}))
    (tmp_path / "resume.txt").write_text("Jordan Rivera, platform engineer")
    return path, copy


# ---- the mark

@pytest.mark.parametrize("how", ["timing", "prune"])
def test_a_copy_from_a_helper_is_marked_and_the_original_is_not(tmp_path, how):
    _, cfg = make_live(tmp_path)
    _, copy = copy_of(tmp_path, cfg, how)
    assert copymark.marked(copy)
    assert not copymark.marked(cfg.state)
    Store(copy).close()
    assert "copy" in copymark.reason()


def test_a_live_looking_file_is_not_marked(tmp_path):
    _, cfg = make_live(tmp_path)
    Store(cfg.state).close()
    assert copymark.reason() == ""


def test_the_mark_travels_with_the_file_and_its_copies(tmp_path):
    import shutil

    _, cfg = make_live(tmp_path)
    _, copy = copy_of(tmp_path, cfg)
    hand = tmp_path / "hand.db"
    shutil.copy(copy, hand)                       # a cp of a copy
    again = timing.copy_store(copy, tmp_path / "again.db")  # a copy of a copy
    assert copymark.marked(hand) and copymark.marked(again)


def test_the_mark_names_where_it_came_from(tmp_path):
    _, cfg = make_live(tmp_path)
    _, copy = copy_of(tmp_path, cfg)
    row = copymark.marked(copy)
    assert row["source"] == str(cfg.state) and row["by"] == "timing"


def test_an_old_file_without_the_table_is_just_unmarked(tmp_path):
    plain = tmp_path / "plain.db"
    sqlite3.connect(plain).close()
    assert not copymark.marked(plain)
    assert not copymark.marked(tmp_path / "missing.db")


def test_unmark_makes_a_restored_copy_live_again(tmp_path):
    _, cfg = make_live(tmp_path)
    _, copy = copy_of(tmp_path, cfg)
    assert copymark.clear(copy) is True
    assert not copymark.marked(copy)
    assert copymark.clear(copy) is False


# ---- digest --notify

def test_digest_notify_on_a_copy_shows_nothing_and_says_what_it_would(tmp_path, popped, capsys):
    _, cfg = make_live(tmp_path)
    path, _ = copy_of(tmp_path, cfg)
    cli.main(["-c", str(path), "digest", "--notify"])
    out = capsys.readouterr().out
    assert popped == []
    assert out.startswith(NOT_SHOWN) and "Platform Engineer, initech" in out and "1 new match" in out


def test_digest_notify_on_a_live_looking_file_still_shows(tmp_path, popped, capsys):
    path, _ = make_live(tmp_path)
    cli.main(["-c", str(path), "digest", "--notify"])
    assert len(popped) == 1 and popped[0][0] == "jobwatch: 1 new match"
    assert NOT_SHOWN not in capsys.readouterr().out


def test_run_notify_on_a_copy_shows_nothing(tmp_path, popped, capsys, monkeypatch):
    _, cfg = make_live(tmp_path)
    path, _ = copy_of(tmp_path, cfg)
    monkeypatch.setattr(cli, "fetch_all", lambda cfg, store: FetchReport())
    cli.main(["-c", str(path), "run", "--notify"])
    assert popped == []
    assert NOT_SHOWN in capsys.readouterr().out


def test_a_copy_that_found_nothing_to_say_does_not_save_a_digest(tmp_path, popped):
    _, cfg = make_live(tmp_path)
    path, copy = copy_of(tmp_path, cfg)
    cli.main(["-c", str(path), "digest", "--notify"])
    s = Store(copy)
    assert s.morning_digest() is None
    s.close()


# ---- the other senders

def test_notify_closed_on_a_copy_tells_nobody_and_marks_nothing_told(tmp_path, monkeypatch):
    _, cfg = make_live(tmp_path)
    path, copy = copy_of(tmp_path, cfg)
    s = Store(copy)
    j = s.add("Initech", "Principal Architect", status="applied")
    s.set_closed(j.key, True)
    s.confirm_closed([j.key])
    monkeypatch.setattr(closed_notice, "verify", lambda store, keys, *a, **k: [
        SimpleNamespace(job=store.find(k)[0], result="closed", detail="") for k in keys])
    shown = []
    out = closed_notice.run(config.load(path), s, dry_run=False, show=lambda t, b: shown.append(t),
                            get=lambda *a, **k: None, page=lambda *a, **k: None)
    assert shown == []
    assert out.count(NOT_SHOWN) == 1 and "Initech: Principal Architect" in out
    assert closed_notice.unseen(s, untold=True)  # still to be told, when it is the live file
    s.close()


def test_notify_closed_test_popup_on_a_copy_shows_nothing(tmp_path, capsys):
    _, cfg = make_live(tmp_path)
    path, _ = copy_of(tmp_path, cfg)
    cli.main(["-c", str(path), "notify-closed", "--test"])  # conftest fails the test if osascript starts
    assert NOT_SHOWN in capsys.readouterr().out


def test_the_senders_themselves_refuse_on_a_copy(tmp_path, capsys, monkeypatch):
    # off macOS both senders stop at "macOS only" before they look for a copy; conftest keeps osascript from starting
    monkeypatch.setattr(morning.sys, "platform", "darwin")
    _, cfg = make_live(tmp_path)
    _, copy = copy_of(tmp_path, cfg)
    Store(copy).close()
    morning.notify("jobwatch: 1 new match", "Platform Engineer, Initech", "http://x.localhost/")
    closed_notice.popup("jobwatch: 1 posting closed", "Initech: Architect")
    out = capsys.readouterr().out
    assert out.count(NOT_SHOWN) == 2 and "Platform Engineer, Initech" in out and "Initech: Architect" in out


def test_reminders_on_a_copy_write_nothing(tmp_path, capsys, monkeypatch):
    _, cfg = make_live(tmp_path)
    path, copy = copy_of(tmp_path, cfg)
    path.write_text(path.read_text() + "follow_ups: reminders\n")
    monkeypatch.setattr(reminders.sys, "platform", "darwin")
    ran = []
    monkeypatch.setattr(reminders, "run_script", lambda script, timeout=120: ran.append(script) or {})
    cfg2 = config.load(path)
    s = Store(copy)
    j = s.add("Initech", "Principal Architect", status="applied")
    assert reminders.sync(cfg2, s) == {"created": 0, "moved": 0, "deleted": 0, "kept": 0}
    reminders.refresh(cfg2, s, [j.key])
    out = reminders.add_once("Call Globex", datetime(2030, 1, 15, 9), "notes")
    s.close()
    assert ran == []
    assert out == {}
    assert capsys.readouterr().out.count(NOT_SHOWN) == 3


def test_the_reminders_script_runner_refuses_on_a_copy(tmp_path):
    _, cfg = make_live(tmp_path)
    _, copy = copy_of(tmp_path, cfg)
    Store(copy).close()
    with pytest.raises(reminders.RemindersError, match="copy"):
        reminders.run_script("1")  # would start osascript: the guard raises first


def test_dev_mode_shows_nothing_even_on_a_file_with_no_mark(tmp_path, popped, capsys, monkeypatch):
    from jobwatch.store import PROD_STATE_ENV

    path, _ = make_live(tmp_path)
    monkeypatch.setenv(PROD_STATE_ENV, str(tmp_path / "somewhere-else"))
    cli.main(["-c", str(path), "digest", "--notify"])
    assert popped == []
    assert capsys.readouterr().out.startswith("[not shown: this is dev mode]")


# ---- a hand-made copy: not the live state file

@pytest.fixture
def prod_is(tmp_path, monkeypatch):
    """The page's launchd job runs this watchlist: its state file is the live one."""
    def set_live(config_path):
        plist = tmp_path / "ui.plist"
        plist.write_bytes(plistlib.dumps({"ProgramArguments": ["python", "-m", "jobwatch.cli", "-c", str(config_path),
                                                               "ui"]}))
        monkeypatch.setattr(copymark, "_plist", lambda: plist)
    return set_live


def test_live_state_is_read_from_the_page_s_launchd_job(tmp_path, prod_is):
    path, cfg = make_live(tmp_path)
    assert copymark.live_state() is None
    prod_is(path)
    assert copymark.live_state() == cfg.state.resolve()


def test_notify_from_a_hand_made_copy_is_refused_without_really_notify(tmp_path, popped, prod_is):
    import shutil

    path, cfg = make_live(tmp_path)
    prod_is(path)
    hand_cfg = tmp_path / "hand.yaml"
    shutil.copy(cfg.state, tmp_path / "hand.db")
    hand_cfg.write_text(yaml.safe_dump({**yaml.safe_load(path.read_text()), "state": str(tmp_path / "hand.db"),
                                        "resume": str(cfg.resume)}))
    with pytest.raises(SystemExit, match="really-notify"):
        cli.main(["-c", str(hand_cfg), "digest", "--notify"])
    assert popped == []
    cli.main(["-c", str(hand_cfg), "digest", "--notify", "--dry-run"])  # reading is always fine
    cli.main(["-c", str(hand_cfg), "digest", "--notify", "--really-notify"])
    assert len(popped) == 1


def test_the_live_state_file_notifies_without_the_flag(tmp_path, popped, prod_is):
    path, _ = make_live(tmp_path)
    prod_is(path)
    cli.main(["-c", str(path), "digest", "--notify"])
    assert len(popped) == 1


def test_a_hand_made_copy_may_not_run_notify_closed_or_reminders_either(tmp_path, prod_is, monkeypatch):
    import shutil

    path, cfg = make_live(tmp_path)
    prod_is(path)
    shutil.copy(cfg.state, tmp_path / "hand.db")
    hand = tmp_path / "hand.yaml"
    hand.write_text(yaml.safe_dump({**yaml.safe_load(path.read_text()), "state": str(tmp_path / "hand.db"),
                                    "resume": str(cfg.resume), "follow_ups": "reminders"}))
    monkeypatch.setattr(reminders.sys, "platform", "darwin")
    for argv in (["notify-closed"], ["notify-closed", "--test"], ["reminders", "sync"]):
        with pytest.raises(SystemExit, match="really-notify"):
            cli.main(["-c", str(hand), *argv])
    cli.main(["-c", str(hand), "notify-closed", "--dry-run"])  # nothing shown, nothing checked


def test_unmark_copy_command(tmp_path, capsys):
    _, cfg = make_live(tmp_path)
    path, copy = copy_of(tmp_path, cfg)
    cli.main(["-c", str(path), "unmark-copy"])
    assert not copymark.marked(copy)
    assert "no longer marked" in capsys.readouterr().out
