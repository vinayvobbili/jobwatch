"""A deploy also brings the extension's folder (chrome-extension/ in the main checkout) to prod's commit, only by
fast-forward and only on a clean main; otherwise it is left alone and said so. Real git repositories (test_deploy.py's),
with "origin/main moved on while the main checkout stayed behind" as a merged change made elsewhere leaves them."""

from __future__ import annotations

from pathlib import Path

import pytest

from jobwatch import deploy, extension_folder

from .test_deploy import activity, compile_only, head, land, prod_env, repos, run, sh  # noqa: F401 (fixtures)

PANEL = "chrome-extension/panel.js"


def merged(main: Path, files: dict[str, str]) -> str:
    """A change on origin/main that the main checkout hasn't pulled."""
    before = head(main)
    c = land(main, "Change the panel", files)
    sh(main, "git", "reset", "-q", "--hard", before)
    return c


@pytest.fixture
def ext(repos):  # noqa: F811
    """(main, prod): the extension in both, then a new version of it on origin/main only."""
    main, prod, _ = repos
    base = land(main, "Add the extension", {"chrome-extension/manifest.json": "{}", PANEL: "old\n"})
    sh(prod, "git", "checkout", "-q", "--detach", base)
    return main, prod


def ship(prod: Path, tmp_path: Path) -> deploy.Result:
    return deploy.deploy(prod, history=tmp_path / "deploys.json", steps=compile_only)


def test_a_deploy_fast_forwards_the_extension_folder_and_says_to_reload(ext, tmp_path):
    main, prod = ext
    new = merged(main, {PANEL: "new\n"})
    r = ship(prod, tmp_path)
    assert head(main) == head(prod) == new and (main / PANEL).read_text() == "new\n"
    assert r.extension.reload and not r.extension.stale and "reload the extension" in r.extension.line


def test_nothing_new_for_prod_still_brings_the_folder_up(ext, tmp_path):
    main, prod = ext
    new = merged(main, {PANEL: "new\n"})
    sh(prod, "git", "checkout", "-q", "--detach", new)  # deployed earlier, the folder left behind
    looked = extension_folder.sync(prod, new, move=False)
    assert looked.stale and head(main) != new
    r = ship(prod, tmp_path)
    assert not r.deployed and r.extension.moved and head(main) == new


@pytest.mark.parametrize("spoil,why", [
    (lambda main: sh(main, "git", "checkout", "-q", "-b", "topic"), "is on branch topic"),
    (lambda main: (main / PANEL).write_text("mine\n"), "has changes of its own (chrome-extension/panel.js)"),
    (lambda main: land_local(main), "has commits of its own"),
    (lambda main: (main / "chrome-extension/extra.js").write_text("untracked\n"), "could not be fast-forwarded"),
])
def test_a_folder_that_cannot_be_fast_forwarded_is_left_alone_and_said(ext, tmp_path, spoil, why):
    main, prod = ext
    merged(main, {PANEL: "new\n", "chrome-extension/extra.js": "theirs\n"})
    spoil(main)
    before, panel = head(main), (main / PANEL).read_text()
    r = ship(prod, tmp_path)
    assert r.deployed and head(main) == before and (main / PANEL).read_text() == panel
    assert r.extension.stale and not r.extension.reload
    assert "NOT updated" in r.extension.line and why in r.extension.line


def land_local(main: Path):
    (main / "notes.txt").write_text("mine\n")
    sh(main, "git", "add", "notes.txt")
    sh(main, "git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "Mine")


def test_a_deploy_of_extension_code_leaves_the_reload_mark_also_when_pulled_by_hand(ext, tmp_path):
    main, prod = ext
    new = merged(main, {PANEL: "new\n"})
    sh(main, "git", "merge", "-q", "--ff-only", new)  # someone pulled before the deploy
    r = ship(prod, tmp_path)
    assert r.extension.reload and "reload the extension" in r.extension.line
    assert extension_folder.reload_pending(tmp_path)
    extension_folder.reloaded(tmp_path)
    merged(main, {"jobwatch/static/a.js": "1"})
    ship(prod, tmp_path)
    assert not extension_folder.reload_pending(tmp_path)  # nothing of the extension's in that one


def test_a_folder_behind_only_in_comments_and_tools_is_not_called_old(ext):
    main, prod = ext
    new = merged(main, {PANEL: "// why\nold\n", "chrome-extension/tools/film.py": "1"})
    assert not extension_folder.sync(prod, new, move=False).stale
    sh(main, "git", "merge", "-q", "--ff-only", new)
    newer = merged(main, {PANEL: "old // why\n"})  # a comment after code: not told apart, so it counts
    looked = extension_folder.sync(prod, newer, move=False)
    assert looked.stale and "pull --ff-only" in looked.line and "Reloading alone won't help" in looked.line


def test_the_command_puts_the_warning_in_its_output_and_activity(prod_env, capsys):  # noqa: F811
    main = prod_env.main
    land(main, "Add the extension", {"chrome-extension/manifest.json": "{}"})
    merged(main, {PANEL: "new\n"})
    sh(main, "git", "checkout", "-q", "-b", "topic")
    run("-c", str(prod_env.watchlist), "deploy")
    assert "Extension folder NOT updated" in capsys.readouterr().out
    assert "Extension folder not updated: it still has older code" in activity(prod_env.watchlist)
