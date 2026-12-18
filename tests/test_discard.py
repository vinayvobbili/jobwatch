"""`jobwatch discard BOARD`: the jobs a board's read saved that the watchlist's filters would not keep (a read of a
portal with thousands of listings saves them all) are listed, and dropped only with --apply; nothing a person acted
on, noted or scored goes."""

import pytest

from jobwatch import challenge, cli, config, discard
from jobwatch.models import Job
from jobwatch.store import Store

from .test_cli import run

BOARD = "careers.initech.example/careers"


def posting(id_: str, title: str, board: str = BOARD, source: str = "avature") -> Job:
    return Job(source=source, company=board, id=id_, title=title,
               url=f"https://{board.partition('/')[0]}/en_US/careers/JobDetail/{id_}")


@pytest.fixture
def watchlist(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(f"companies:\n  - {{source: avature, board: {BOARD}, name: Initech}}\n  - lever:globex\n"
                    "filters:\n  titles: [engineer]\n  exclude_titles: [intern]\nstate: state.db\ncache: cache\n")
    return path


@pytest.fixture
def store(watchlist):
    s = Store(config.load(watchlist).state)
    s.sync("avature", BOARD, [posting("1", "Senior Platform Engineer"), posting("2", "Office Manager"),
                              posting("3", "Payroll Specialist"), posting("4", "Platform Engineering Intern"),
                              posting("5", "Facilities Coordinator"), posting("6", "Records Clerk"),
                              posting("7", "Field Technician")])
    s.sync("lever", "globex", [posting("9", "Office Manager", "globex", "lever")])  # another board's, not named
    s.set_status(["avature:" + BOARD + ":5"], "queued")  # someone queued it: acted on
    s.save_score(f"avature:{BOARD}:6", "resume.yaml", {"score": 40})  # scoring was paid for
    yield s
    s.close()


def keys(store) -> set[str]:
    return {r["key"] for r in store.db.execute("SELECT key FROM jobs")}


def test_the_plan_names_what_the_filters_would_not_keep_and_what_stays(watchlist, store):
    cfg = config.load(watchlist)
    p = discard.plan(cfg, store, challenge.board_named(cfg, "Initech"))
    assert p.saved == 7
    assert sorted(t for _, t in p.drop) == ["Field Technician", "Office Manager", "Payroll Specialist",
                                           "Platform Engineering Intern"]
    assert p.kept == 1  # Senior Platform Engineer: Today shows it, and scoring reads it
    assert p.left == 2 and p.scored == 1  # the queued one, and the scored one, are never dropped


def test_a_dry_run_lists_them_and_changes_nothing(watchlist, store, capsys):
    before = keys(store)
    out = run(capsys, "-c", str(watchlist), "discard", "Initech").out
    assert "Initech (avature:careers.initech.example/careers): 7 jobs saved" in out
    assert "your filters would not keep: 4" in out and "pass your filters: 1" in out
    assert "left alone (acted on, noted or scored): 2" in out and "scored: 1 of the 7" in out
    assert "Office Manager" in out and "Senior Platform Engineer" not in out.split("would not keep")[1]
    assert "Nothing changed: add --apply" in out
    assert keys(store) == before


def test_apply_drops_only_those_after_a_copy_and_says_so_in_activity(watchlist, store, capsys):
    out = run(capsys, "-c", str(watchlist), "discard", "Initech", "--apply").out
    assert "Dropped 4 jobs" in out and "Copy of the database:" in out
    assert keys(store) == {f"avature:{BOARD}:{i}" for i in ("1", "5", "6")} | {"lever:globex:9"}
    assert any(e["text"] == "Dropped 4 jobs Initech's read saved that your filters would not keep"
               for e in store.activity())
    out = run(capsys, "-c", str(watchlist), "discard", "Initech").out
    assert "Nothing to drop" in out  # again: nothing more


def test_an_entry_off_the_watchlist_loses_all_but_what_was_acted_on(watchlist, store, capsys):
    """A board added by mistake under another spelling of a watched one ("Globex" beside "globex"): its jobs go, scored
    ones too, and the watched board's stay."""
    store.sync("lever", "Globex", [posting("1", "Platform Engineer", "Globex", "lever"),
                                   posting("2", "Data Engineer", "Globex", "lever"),
                                   posting("3", "Sales Engineer", "Globex", "lever")])
    store.save_score("lever:Globex:2", "resume.yaml", {"score": 40})
    store.set_status(["lever:Globex:3"], "applied")
    out = run(capsys, "-c", str(watchlist), "discard", "lever:Globex").out
    assert "lever:Globex (not on your watchlist): 3 jobs saved" in out and "to drop: 2" in out
    out = run(capsys, "-c", str(watchlist), "discard", "lever:Globex", "--apply").out
    assert "Dropped 2 jobs" in out
    assert {k for k in keys(store) if k.startswith("lever:")} == {"lever:globex:9", "lever:Globex:3"}
    assert not store.db.execute("SELECT 1 FROM scores WHERE key='lever:Globex:2'").fetchone()


def test_a_miscased_entry_with_nothing_saved_never_means_the_watched_board(watchlist, store):
    with pytest.raises(SystemExit, match="nothing is saved under lever:GLOBEX"):
        cli.main(["-c", str(watchlist), "discard", "lever:GLOBEX", "--apply"])
    assert "lever:globex:9" in keys(store)


def test_an_unknown_board_is_named(watchlist, store):
    with pytest.raises(SystemExit, match="no watched board named Hooli"):
        cli.main(["-c", str(watchlist), "discard", "Hooli"])
