"""The browser extension's folder: chrome-extension/ in the MAIN checkout, which Chrome loads unpacked. A deploy moves
prod, a worktree of its own (deploy.py), so without this step a reload of the extension would load whatever that
checkout had. A deploy brings it to prod's commit: only by fast-forward, and only when the checkout is on main with no
changes of its own. Otherwise it is left alone, and the note says so in words for the CLI, Activity and the page."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

FOLDER = "chrome-extension"
BRANCH = "main"


@dataclass
class Note:
    folder: Path
    moved: bool = False    # this call fast-forwarded the checkout
    stale: bool = False    # it lacks extension code that the deployed version has
    reload: bool = False   # this call brought new extension code
    line: str = ""         # what to tell the user; "" when there is nothing to say


def sync(prod: Path, commit: str, move: bool = True) -> Note | None:
    """Bring the main checkout up to `commit` (what prod runs); with `move` False, only say where it stands. None when
    there is no such folder to speak of: no checkout besides prod's, no extension in it, or a commit it hasn't got."""
    from .deploy import _run, main_repo, used

    repo = main_repo(prod)
    if not repo or repo.resolve() == prod.resolve() or not (repo / FOLDER / "manifest.json").is_file():
        return None

    def git(*args: str):
        return _run(["git", "--no-optional-locks", "-C", str(repo), *args], timeout=60)

    if git("rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}").returncode:
        return None
    note = Note(repo / FOLDER)
    if git("merge-base", "--is-ancestor", commit, "HEAD").returncode == 0:
        return note  # it has everything prod runs
    diff = git("diff", "--name-only", "--no-renames", f"HEAD...{commit}", "--", FOLDER)
    lacks = bool(diff.returncode) or any(map(used, diff.stdout.splitlines()))  # can't tell: say it may be old
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
    status = git("status", "--porcelain", "--untracked-files=no")
    dirty = [line[3:] for line in status.stdout.splitlines() if line]
    why = ""
    if branch != BRANCH:
        why = f"is on branch {branch}, not {BRANCH}" if branch else f"isn't on a branch, so not on {BRANCH}"
    elif status.returncode:
        why = f"can't be read by git ({_first(status)})"
    elif dirty:
        why = f"has changes of its own ({', '.join(dirty[:5])})"
    elif git("merge-base", "--is-ancestor", "HEAD", commit).returncode:
        why = "has commits of its own, so it can't be fast-forwarded"
    elif move:
        merged = git("merge", "--ff-only", "--quiet", commit)
        if merged.returncode:
            why = f"could not be fast-forwarded ({_first(merged)})"
        else:
            note.moved, note.reload = True, lacks
            then = ("reload the extension in chrome://extensions to get the new code." if lacks
                    else "no extension files changed, so there is nothing to reload.")
            note.line = f"Extension folder updated ({note.folder}): {then}"
            return note
    note.stale = lacks
    pull = f"`git -C {repo} pull --ff-only` on {BRANCH} brings it up to date"
    if not why:  # only looking, and nothing stands in the way
        if lacks:
            note.line = (f"The extension folder ({note.folder}) is behind this page, so reloading the extension loads "
                         f"older code. {pull}.")
    elif lacks:
        note.line = (f"Extension folder NOT updated: {repo} {why}, so it was left alone. It still has older extension "
                     f"code: reloading the extension will not give you the new one. Once that is sorted out, {pull}.")
    elif move:
        note.line = (f"Extension folder left as it is: {repo} {why}. The extension's files are the same as in the "
                     "deployed version, so there is nothing to reload.")
    return note


def _first(result) -> str:
    said = (result.stderr or result.stdout).strip().splitlines()
    return said[0] if said else f"git exit {result.returncode}"
