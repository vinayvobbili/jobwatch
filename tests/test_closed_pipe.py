"""A list piped into a command that stops reading early (`jobwatch search x | head`) ends quietly: no BrokenPipeError
traceback, whatever the command prints, and a broken pipe that isn't the output's still shows."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from jobwatch import cli, config
from jobwatch.store import Store

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Windows reports a closed pipe another way")


def into_a_closed_pipe(*argv: str, errors_too: bool = False) -> subprocess.CompletedProcess:
    """Run jobwatch in a fresh interpreter with its output going to a pipe whose reader has already left, as `head`
    has once it holds its lines. `errors_too`: stderr goes into the same pipe (`2>&1 | head`)."""
    read, write = os.pipe()
    os.close(read)
    try:
        return subprocess.run([sys.executable, "-m", "jobwatch", *argv], stdout=write,
                              stderr=write if errors_too else subprocess.PIPE, timeout=60)
    finally:
        os.close(write)


def tracked(watchlist, count: int) -> str:
    store = Store(config.load(watchlist).state)
    try:
        for n in range(count):
            store.add("Initech", f"Widget Engineer {n}", status="applied", applied="2026-09-01")
    finally:
        store.close()
    return str(watchlist)


@pytest.mark.parametrize("command", [
    ["search", "widget"],
    ["search", "widget", "--format", "json"],
    ["list", "--status", "applied"],
    ["applications"],
    ["company", "Initech"],
])
def test_a_list_cut_short_ends_without_a_traceback(watchlist, command):
    # a short list stays in the buffer until the end; a long one (below) is written while the command runs
    done = into_a_closed_pipe("-c", tracked(watchlist, 3), *command)
    assert (done.returncode, done.stderr.decode()) == (1, "")


@pytest.mark.parametrize("command", [["search", "widget"], ["search", "widget", "--format", "json"]])
def test_a_long_list_cut_short_ends_without_a_traceback(watchlist, command):
    done = into_a_closed_pipe("-c", tracked(watchlist, 400), *command)
    assert (done.returncode, done.stderr.decode()) == (1, "")


def test_help_cut_short_ends_without_a_traceback():
    # argparse may swallow the failed write itself, so the exit status is its own
    assert into_a_closed_pipe("--help").stderr.decode() == ""


def test_errors_sent_into_the_same_closed_pipe_end_the_same_way(watchlist):
    assert into_a_closed_pipe("-c", tracked(watchlist, 400), "search", "widget", errors_too=True).returncode == 1


def test_a_broken_pipe_that_is_not_the_output_still_shows(watchlist, monkeypatch, capsys):
    def helper_gone(args, cfg, store):
        raise BrokenPipeError("a helper process left")

    monkeypatch.setattr(cli, "cmd_search", helper_gone)
    with pytest.raises(BrokenPipeError, match="helper process"):
        cli.main(["-c", tracked(watchlist, 1), "search", "widget"])
