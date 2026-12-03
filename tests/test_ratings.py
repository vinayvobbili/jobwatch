"""`jobwatch ratings`: a job site's star rating comes off the company names kept with one, in the watchlist and the
store, and a name that ends in a number of its own stays. All made up."""

from dataclasses import replace

import pytest

from jobwatch import config, suggest
from jobwatch.models import Job
from jobwatch.store import Store

from .test_cli import run


def job(board: str, name: str, id_: str = "1") -> Job:
    return Job(source="greenhouse", company=board, id=id_, title="Field Engineer", company_name=name,
               url=f"https://boards.greenhouse.io/{board}/jobs/{id_}")


@pytest.fixture
def rated(tmp_path):
    """A board watched under a rated name with a job tracked on it, a "3.0" name, and a board whose id spells its
    number."""
    path = tmp_path / "jobwatch.yaml"
    path.write_text("# my boards\n"
                    "companies:\n"
                    "  - {source: greenhouse, board: globex, name: Globex 3.7}\n"
                    "  - {source: greenhouse, board: web3, name: Web 3.0}\n"
                    "  - {source: greenhouse, board: initech44, name: Initech 4.4}\n"
                    "state: state.db\ncache: cache\n")
    store = Store(config.load(path).state)
    store.sync("greenhouse", "globex", [job("globex", "Globex 3.7"), job("globex", "Globex 3.7", "2")])
    store.sync("greenhouse", "web3", [job("web3", "Web 3.0")])
    store.set_status(["greenhouse:globex:1"], "interviewing", note="Call on Tuesday.")
    store.set_health("Globex 3.7", stage="public")
    store.note_unwatched("umbrella", "Umbrella 2.9", "manual:umbrella:analyst")
    store.close()
    return path


def names(path) -> tuple[dict, dict]:
    cfg = config.load(path)
    store = Store(cfg.state)
    jobs = {j.key: j.company_name for j, _ in store.jobs()}
    store.close()
    return {b.board: b.name for b in cfg.boards}, jobs


def test_a_dry_run_lists_the_rated_names_and_changes_nothing(rated, capsys):
    before, text = names(rated), rated.read_text()
    out = run(capsys, "-c", str(rated), "ratings").out
    assert "'Globex 3.7' -> 'Globex': 2 jobs, watched as greenhouse:globex" in out
    assert "'Umbrella 2.9' -> 'Umbrella': 0 jobs" in out
    assert "'Web 3.0' stays (ends in .0, as a version in a name does" in out
    assert "'Initech 4.4' stays (its board's id spells the number too" in out
    assert "Nothing was changed: --apply renames 2 companies" in out
    assert names(rated) == before and rated.read_text() == text


def test_apply_renames_the_board_and_the_jobs_and_keeps_everything_else(rated, capsys):
    out = run(capsys, "-c", str(rated), "ratings", "--apply").out
    assert "Renamed 2 companies. Copy of the database:" in out
    boards, jobs = names(rated)
    assert boards == {"globex": "Globex", "web3": "Web 3.0", "initech44": "Initech 4.4"}
    assert jobs["greenhouse:globex:1"] == jobs["greenhouse:globex:2"] == "Globex"
    assert jobs["greenhouse:web3:1"] == "Web 3.0"
    assert "# my boards" in rated.read_text()  # the file keeps its comments
    store = Store(config.load(rated).state)
    rec = store.find("greenhouse:globex:1")[1]
    assert rec["status"] == "interviewing" and "Call on Tuesday." in rec["note"]
    assert (store.health("Globex")["name"], store.health("Globex")["stage"]) == ("Globex", "public")
    assert "Umbrella" in store.other_company_names() and "Umbrella 2.9" not in store.other_company_names()
    store.close()
    again = run(capsys, "-c", str(rated), "ratings", "--apply").out
    assert "Nothing to change." in again


def test_keep_leaves_a_name_and_also_takes_one_it_would_leave(rated, capsys):
    run(capsys, "-c", str(rated), "ratings", "--apply", "--keep", "Globex 3.7", "--also", "Initech 4.4")
    boards, jobs = names(rated)
    assert boards == {"globex": "Globex 3.7", "web3": "Web 3.0", "initech44": "Initech"}
    assert jobs["greenhouse:globex:1"] == "Globex 3.7"


def test_with_no_rated_name_there_is_nothing_to_do(watchlist, capsys):
    assert "No company name ends in a star rating." in run(capsys, "-c", str(watchlist), "ratings", "--apply").out


def test_a_company_noted_with_its_rating_is_watched_without_it():
    noted = suggest.Suggestion("umbrella", "Umbrella 2.9", "greenhouse:umbrella")
    assert noted.board_name == "Umbrella"
    assert noted.to_dict()["add_board"] == {"entry": "greenhouse:umbrella", "name": "Umbrella"}
    assert replace(noted, name="Studio 2000").board_name == "Studio 2000"
