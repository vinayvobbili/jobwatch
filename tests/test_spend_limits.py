"""A 0 given for how many jobs to score never reads as "no limit": scoring costs money. Made-up data."""

import pytest

from jobwatch import cli


@pytest.mark.parametrize("args", [
    ["score", "--limit", "0"], ["score", "--limit", "-1"], ["score", "--limit", "all"], ["score", "--compare", "0"],
    ["score", "--incomplete", "--limit", "0"], ["digest", "--score", "-1"], ["run", "--score", "-2"],
    ["digest", "--limit", "0"],
])
def test_a_count_that_would_score_or_list_everything_is_refused(watchlist, capsys, monkeypatch, args):
    def spent(*a, **kw):
        raise AssertionError("it ran")
    for name in ("cmd_score", "cmd_digest", "cmd_run"):
        monkeypatch.setattr(cli, name, spent)
    with pytest.raises(SystemExit) as stopped:
        cli.main(["-c", str(watchlist), *args])
    assert stopped.value.code == 2 and "a whole number" in capsys.readouterr().err
    assert not (watchlist.parent / "state.db").exists()  # refused before anything is opened, let alone changed


@pytest.mark.parametrize(("args", "name", "value"), [
    (["score", "--limit", "3"], "limit", 3), (["score"], "limit", None), (["score"], "compare", 0),
    (["digest", "--score", "0"], "score", 0), (["digest", "--limit", "5"], "limit", 5),
])
def test_the_counts_that_mean_something_still_parse(args, name, value):
    assert getattr(cli.build_parser().parse_args(args), name) == value
