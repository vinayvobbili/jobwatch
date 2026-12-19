"""The browser extension's folder: chrome-extension/ in the MAIN checkout, which Chrome loads unpacked. A deploy moves
prod, a worktree of its own (deploy.py), so without this step a reload of the extension would load whatever that
checkout had. A deploy brings it to prod's commit: only by fast-forward, and only when the checkout is on main with no
changes of its own. Otherwise it is left alone, and the note says so in words for the CLI, Activity and the page.

New extension code runs only once the extension is reloaded, so a deploy that brought some leaves a mark beside the
deploy history, which the page shows until you say you reloaded it. "Extension code" is what Chrome runs: see runs and
has_code."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

FOLDER = "chrome-extension"
BRANCH = "main"
# What Chrome loads: the folder's code, pages, styles and images, not its documents, tools or demo forms.
SKIPPED = (f"{FOLDER}/tools/", f"{FOLDER}/demo/")
SUFFIXES = (".js", ".json", ".html", ".css", ".png", ".svg")
MARK = "extension-reload"  # beside the deploy history: new extension code is there, not yet reloaded
PATCH = ("-U0", "--no-renames", "--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/")


def runs(path: str) -> bool:
    """Whether `path` (from the repository's root) is a file Chrome loads."""
    return path.startswith(f"{FOLDER}/") and not path.startswith(SKIPPED) and path.endswith(SUFFIXES)


def has_code(patch: str) -> bool:
    """Whether a `git diff` (with PATCH) changes something Chrome runs. A .js change of whole `//` lines and blank lines
    alone doesn't; anything less plain (a comment after code, a /* block */, a template literal's backtick) counts,
    since telling those apart takes a parser and a missed reload is worse than a needless one."""
    for section in ("\n" + patch).split("\ndiff --git ")[1:]:
        head, *lines = section.split("\n")
        path = head.rpartition(" b/")[2]
        if not runs(path):
            continue
        start = next((i for i, line in enumerate(lines) if line.startswith("@@")), len(lines))
        changed = [line[1:].strip() for line in lines[start:] if line.startswith(("+", "-"))]
        comments = changed and all((not c or c.startswith("//")) and "`" not in c for c in changed)
        if not (path.endswith(".js") and comments):
            return True
    return False


def reload_commits(tree: Path, base: str, target: str) -> list[tuple[str, str]]:
    """(short id, title) of each commit `target` has that `base` hasn't which takes a reload, newest first."""
    from .deploy import git

    log = git(tree, "log", "--format=%x01%H%x09%s", "-p", "--diff-merges=first-parent", *PATCH, f"{base}..{target}",
              "--", FOLDER)
    out = []
    for block in log.split("\x01")[1:]:
        first, _, patch = block.partition("\n")
        commit, title = first.split("\t", 1)
        if has_code(patch):
            out.append((commit[:7], title))
    return out


def _new_code(tree: Path, *between: str) -> bool:
    """has_code of `git diff between`; True when git can't say."""
    from .deploy import _run

    diff = _run(["git", "--no-optional-locks", "-C", str(tree), "diff", *PATCH, *between, "--", FOLDER], timeout=60)
    return bool(diff.returncode) or has_code(diff.stdout)


@dataclass
class Note:
    folder: Path
    moved: bool = False    # this call fast-forwarded the checkout
    stale: bool = False    # it lacks extension code that the deployed version has
    reload: bool = False   # this call brought new extension code
    line: str = ""         # what to tell the user; "" when there is nothing to say
    blocked: str = ""      # why it can't be fast-forwarded


def after_deploy(prod: Path, previous: str, commit: str, state: Path) -> Note | None:
    """A deploy's step (prod went from `previous` to `commit`): sync, and when the folder now holds extension code
    that is new with this deploy (also one that was pulled by hand already), say to reload and leave the mark in
    `state`, the deploy history's folder."""
    note = sync(prod, commit)
    if not note or note.stale:
        return note
    if not note.reload and previous != commit and _new_code(prod, previous, commit):
        note.reload = True
        note.line = (f"The extension changed in this update ({note.folder}): reload the extension in "
                     "chrome://extensions to get the new code.")
    if note.reload:
        try:
            state.mkdir(parents=True, exist_ok=True)
            (state / MARK).touch()
        except OSError:  # the deploy is done either way, and its output says to reload
            pass
    return note


def reload_pending(state: Path) -> bool:
    return (state / MARK).exists()


def reloaded(state: Path):
    (state / MARK).unlink(missing_ok=True)


def sync(prod: Path, commit: str, move: bool = True) -> Note | None:
    """Bring the main checkout up to `commit` (what prod runs); with `move` False, only say where it stands. None when
    there is no such folder to speak of: no checkout besides prod's, no extension in it, or a commit it hasn't got."""
    from .deploy import _run, main_repo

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
    lacks = _new_code(repo, f"HEAD...{commit}")
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
    status = git("status", "--porcelain", "--untracked-files=no")
    dirty = [line[3:] for line in status.stdout.splitlines() if line]
    why = first = ""  # what stands in the way, and what to do about it before pulling
    if branch != BRANCH:
        why = f"is on branch {branch}, not {BRANCH}" if branch else f"isn't on a branch, so not on {BRANCH}"
        first = f"switch it to {BRANCH}, "
    elif status.returncode:
        why, first = f"can't be read by git ({_first(status)})", "sort that out, "
    elif dirty:
        why = f"has changes of its own ({', '.join(dirty[:5])})"
        first = "commit or set aside those changes, "
    elif git("merge-base", "--is-ancestor", "HEAD", commit).returncode:
        why = "has commits of its own, so it can't be fast-forwarded"
        first = "push or move those commits, "
    elif move:
        merged = git("merge", "--ff-only", "--quiet", commit)
        if merged.returncode:
            why, first = f"could not be fast-forwarded ({_first(merged)})", "clear what git names, "
        else:
            note.moved, note.reload = True, lacks
            then = ("reload the extension in chrome://extensions to get the new code." if lacks
                    else "nothing Chrome runs changed, so there is nothing to reload.")
            note.line = f"Extension folder updated ({note.folder}): {then}"
            return note
    note.stale, note.blocked = lacks, why
    fix = (f"Reloading alone won't help while the folder is behind. To fix it: {first}run `git -C {repo} pull "
           "--ff-only`, then press Reload on jobwatch at chrome://extensions.")
    if lacks:
        note.line = (f"Extension folder NOT updated: {repo} {why}, so it was left alone. {fix}" if why
                     else f"The extension folder ({note.folder}) is behind this page. {fix}")
    elif why and move:
        note.line = (f"Extension folder left as it is: {repo} {why}. Nothing Chrome runs differs from the deployed "
                     "version, so there is nothing to reload.")
    return note


def _first(result) -> str:
    said = (result.stderr or result.stdout).strip().splitlines()
    return said[0] if said else f"git exit {result.returncode}"
