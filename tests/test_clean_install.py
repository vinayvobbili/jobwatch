"""scripts/clean_install.py: nothing of the person running it reaches the trial, and a stuck first run fails it."""

import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "clean_install", Path(__file__).resolve().parents[1] / "scripts" / "clean_install.py")
clean = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clean)


def test_the_trial_never_sees_the_callers_watchlist_or_tools(tmp_path):
    env = clean.clean_env(tmp_path / "home", tmp_path / "bin",
                          {"JOBWATCH_CONFIG": "/somewhere/mine.yaml", "PATH": "/usr/bin", "ANTHROPIC_API_KEY": "x"})
    assert env["JOBWATCH_CONFIG"].startswith(str(tmp_path / "home")) and env["PATH"] == str(tmp_path / "bin")
    assert "ANTHROPIC_API_KEY" not in env and env["UV_PYTHON_PREFERENCE"] == "only-managed"


def test_a_first_run_that_leaves_a_new_user_stuck_fails():
    info, listed = {"serverInfo": {"name": "jobwatch"}}, {"tools": [{"name": "list_boards"}]}
    told = {"isError": True, "content": [{"text": "there's no watchlist yet: ask"}]}
    assert clean.first_run([info, listed, told, {}, told])[-1] == "set_search: not in this release"
    with pytest.raises(SystemExit, match="didn't say"):
        clean.first_run([info, listed, {"isError": True, "content": [{"text": "Traceback"}]}, {}, told])
    with pytest.raises(SystemExit, match="didn't save"):
        clean.first_run([info, listed, told, {"isError": True, "content": [{"text": "refused"}]}, told])


def test_the_walk_says_each_call_and_what_it_answered():
    calls = [("find_board", {}), ("add_board", {}), ("set_search", {})]
    replies = [{"content": [{"text": "greenhouse:globex\n 12 open roles"}]},
               {"isError": True, "content": [{"text": "no"}]}, {}]
    assert clean.walk_lines(replies, calls) == ["find_board: ok: greenhouse:globex 12 open roles",
                                                "add_board: ERROR: no", "set_search: not in this release"]
