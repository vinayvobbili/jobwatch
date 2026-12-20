"""Prod: the page you use (jobwatch.localhost:8765) and its scheduled jobs, run from a checkout of their own.

Working on jobwatch from a git checkout means the code under the page changes all day: a pull, a branch, an agent
testing a change. So the page you use runs from a second checkout, PROD (a git worktree of the same repository,
detached at a commit, with its own virtualenv), and only `jobwatch deploy` moves it:

- `jobwatch deploy` fast-forwards prod to the newest commit of origin/main (or the tag or commit given) whose tests
  passed in CI (cichecks.py); one that hasn't passed is taken only with `--untested` ("Update anyway" in Settings),
  never by the daily job. A quick safety gate runs first on a temporary checkout of that commit (it compiles,
  `jobwatch --version` runs, and the page's smoke test passes: see SMOKE). A gate that fails, a prod checkout with
  changes of its own, or one that is not behind the target but beside it, leaves prod as it is and exits non-zero.
  Then only the page's launchd job is restarted, the page is waited for, and what changed is printed ("3 changes:
  ..."). The scheduled jobs (alerts, notify-closed, backup) run the prod checkout's Python, so they pick the new code
  up on their next run.
- Only commits that change what prod or the extension runs are updates (`used`): ones to tests, scripts, docs and the
  like are not listed, and while there are no others nothing is offered, moved or restarted. They come along with the
  next update.
- Chrome loads the extension from the main checkout, not prod, so a deploy (also one with nothing new) fast-forwards
  that checkout to prod's commit when it is on main and clean, and says so when it can't (extension_folder.py).
- `--dry-run` lists what would deploy, `--status` how far prod is behind, `--rollback` goes back to the commit deployed
  before (the last KEPT deploys are kept in a small JSON file, history_path()).
- `--if-idle` (the daily job at DEPLOY_HOUR) skips when the page was used in the last IDLE_MINUTES: the prod page
  touches USED_FILE, next to the store, at most every USED_EVERY seconds while you use it (your own input in the
  page, POST /api/used: never what an open tab asks on its own).
- `--install` sets prod up (the worktree, its virtualenv, the launchd jobs staged beside history_path()) without
  touching what runs; `--switch` then points the launchd jobs at prod, which restarts the page once.
- Prod's virtualenv is not the main checkout's: it gets the extras the page uses (PROD_EXTRAS: the scoring add-on among
  them), those in MIRRORED_EXTRAS when the main virtualenv has the package, and an add-on the main virtualenv runs from
  a local checkout (shortlist-ai) editable from there. `--install`, a deploy whose pyproject changed or whose prod
  virtualenv lacks something the main one has, and `--repair-env` (that step alone, no restart) do that; the gate and
  `--status` check it (env_report). A page already running doesn't see a package installed after it started: the
  deploy installs before it restarts the page, so the page it brings up does.

The dev page (`jobwatch dev`, devmode.py) is where changes are tried. Every git and launchctl call goes through `_run`,
so the tests use real git repositories in a temporary folder and fake launchctl.
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from . import cichecks, extension_folder

PROD_LABEL = "io.github.jobwatch.ui"
DEPLOY_LABEL = "io.github.jobwatch.deploy"
SCHEDULED = ("io.github.jobwatch.alerts", "io.github.jobwatch.notify-closed", "io.github.jobwatch.backup")
DEPLOY_HOUR, DEPLOY_MINUTE = 6, 0   # the daily deploy: a clock time, before the day's first check of the boards
REF = "origin/main"
IDLE_MINUTES = 10   # --if-idle: the page was used less than this long ago, so the deploy waits for tomorrow
USED_FILE = "page-used"  # touched by the prod page while you use it (next to the store)
USED_EVERY = 30     # seconds between touches
KEPT = 10           # deploys remembered, for --rollback
TITLE_MAX = 96      # a commit title is cut to this many characters in lists
SMOKE = ("tests/test_page_smoke.py",)  # the gate's tests, when the commit has them
GATE_TIMEOUT = 300
WAIT = 90.0         # seconds to wait for the restarted page to answer
PROD_ENV = "JOBWATCH_PROD"            # the prod checkout, when it isn't the default
STATE_ENV = "JOBWATCH_DEPLOY_STATE"   # the deploy history file, when it isn't the default
# The pyproject extras prod's virtualenv always has, because the page and its jobs use them: `dev` (pytest, for the
# gate's smoke test), `score` and `local` (the scoring add-on, shortlist-ai, and the Claude client: without them
# Settings lists Claude API and Antigravity as "Set up" and every score fails), `lca` (the DOL's Excel files).
# `mcp` is empty. 11/28: prod was made with the base dependencies alone and scoring failed until it was repaired.
PROD_EXTRAS = ("dev", "score", "local", "lca")
# Extras too heavy to give every prod (the video one pulls MLX): prod gets one when the main checkout's virtualenv has
# the package that proves it is used (extra -> package).
MIRRORED_EXTRAS = {"video": "slidecast", "browser": "playwright"}
# Packages the page needs beyond the extras' own names, checked against the main virtualenv (anthropic comes with
# shortlist-ai, not from a jobwatch extra). The packages `find_spec` looks for in the code (shortlist_ai, playwright,
# slidecast, openpyxl, anthropic) are all covered by the extras above.
ALSO_WATCHED = ("anthropic",)
FIX = "jobwatch deploy --repair-env"


class DeployError(RuntimeError):
    pass


class GateFailed(DeployError):
    def __init__(self, lines: list[str]):
        super().__init__("the safety gate failed: prod was left as it was")
        self.lines = lines


def _run(cmd: Sequence[str], cwd: Path | None = None, env: dict | None = None,
         timeout: float | None = None) -> subprocess.CompletedProcess:
    """The one place a process is started; a missing program comes back as exit code 127."""
    try:
        return subprocess.run(list(cmd), cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return subprocess.CompletedProcess(list(cmd), 127, "", f"{cmd[0]}: command not found")
    except subprocess.TimeoutExpired as e:
        return subprocess.CompletedProcess(list(cmd), 124, str(e.stdout or ""), f"timed out after {timeout:.0f}s")


def git(tree: Path, *args: str, check: bool = True) -> str:
    r = _run(["git", "-C", str(tree), *args])
    if check and r.returncode:
        raise DeployError(f"git {' '.join(args)}: {(r.stderr or r.stdout).strip() or r.returncode}")
    return r.stdout.strip()


# ---- which commits are updates: those that change what prod or the extension runs

# What nothing running uses. Only what is listed here is skipped: a path that isn't (a new folder too) counts.
UNUSED_DIRS = (".claude-plugin/", ".githooks/", ".github/", "chrome-extension/tools/", "desktop/", "docs/", "evals/",
               "examples/", "plugin/", "plugin-skill/", "scripts/", "site/", "tests/")
UNUSED_FILES = (".gitignore", "CHANGELOG.md", "LICENSE", "README.md", "glama.json", "server.json",
                "chrome-extension/API.md", "chrome-extension/CHROMEWEBSTORE.md", "chrome-extension/PRIVACY.md",
                "chrome-extension/README.md")


def used(path: str) -> bool:
    return not (path.startswith(UNUSED_DIRS) or path in UNUSED_FILES)


# What of the package the page doesn't show: the command line, MCP, the boards' fetching, scheduled jobs and the
# deploy's own plumbing. The header's pill is raised only for the rest (`on_page`) and for what Chrome runs of the
# extension (extension_folder.reload_commits); these still deploy, daily.
OFF_PAGE_FILES = tuple(f"jobwatch/{m}.py" for m in (
    "alerts_job", "cichecks", "cli", "deploy", "devmode", "mcp_server", "mergecheck", "service", "sources", "tls"))


def on_page(path: str) -> bool:
    return path.startswith("jobwatch/") and not path.startswith("jobwatch/data/") and path not in OFF_PAGE_FILES


def commits(tree: Path, base: str, target: str, counts: Callable[[str], bool] = used) -> list[tuple[str, str, bool]]:
    """(id, title, whether it is an update: `counts` one of its files) of each commit `target` has that `base` hasn't,
    newest first. One whose files can't be told counts. A move lists both its paths; a merge, what it brought to its
    first parent."""
    log = git(tree, "-c", "core.quotePath=false", "log", "--format=%x01%H%x09%s", "--name-only", "--no-renames",
              "--diff-merges=first-parent", f"{base}..{target}")
    out = []
    for block in log.split("\x01")[1:]:
        first, *files = block.split("\n")
        commit, title = first.split("\t", 1)
        files = [f for f in files if f]
        out.append((commit, title, not files or any(map(counts, files))))
    return out


def short(title: str, most: int = TITLE_MAX) -> str:
    return title if len(title) <= most else title[:most - 1].rstrip() + "…"


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' * (n != 1)}"


# ---- where things are

def main_repo(start: Path | None = None) -> Path | None:
    """The main checkout of the repository this jobwatch runs from (or `start` is in), whichever worktree that is;
    None when it isn't a git checkout (an installed package)."""
    start = start or Path(__file__).resolve().parents[1]
    r = _run(["git", "-C", str(start), "rev-parse", "--path-format=absolute", "--git-common-dir"])
    return Path(r.stdout.strip()).parent if r.returncode == 0 and r.stdout.strip() else None


def own_tree() -> Path:
    """The checkout this jobwatch's code is in."""
    return Path(__file__).resolve().parents[1]


def prod_dir() -> Path:
    """The prod checkout: $JOBWATCH_PROD, else jobwatch-prod beside the main checkout."""
    if os.environ.get(PROD_ENV):
        return Path(os.environ[PROD_ENV]).expanduser()
    repo = main_repo()
    return (repo.parent if repo else Path.home()) / "jobwatch-prod"


def history_path() -> Path:
    if os.environ.get(STATE_ENV):
        return Path(os.environ[STATE_ENV]).expanduser()
    return Path.home() / ".local" / "state" / "jobwatch" / "deploys.json"


def used_file(state: Path) -> Path:
    return Path(state).expanduser().parent / USED_FILE


def log_path() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "jobwatch-deploy.log"
    return history_path().parent / "deploy.log"


def python_of(tree: Path) -> Path:
    return tree / ".venv" / "bin" / "python"


# ---- where prod stands

@dataclass
class Status:
    tree: Path
    commit: str
    title: str
    target: str            # what was asked for (origin/main, a tag)
    target_commit: str
    behind: list[str] = field(default_factory=list)   # the titles of the updates prod lacks, newest first
    ahead: int = 0          # commits prod has that the target hasn't: deploy only fast-forwards
    dirty: list[str] = field(default_factory=list)    # files changed in the prod checkout
    fetch_error: str = ""
    unused: int = 0         # newer commits that change nothing prod or the extension runs: not updates
    page: list[str] | None = None  # the short ids of those that raise the page's pill (None: not told apart)
    chrome: list[tuple[str, str]] = field(default_factory=list)  # (short id, title) of those that need a reload

    def line(self) -> str:
        if self.dirty:
            return (f"prod's checkout has changes of its own ({', '.join(self.dirty[:5])}): deploy changes nothing "
                    f"until they're gone (git -C {self.tree} status)")
        if self.ahead:
            return (f"prod has {plural(self.ahead, 'commit')} that {self.target} hasn't: deploy only fast-forwards, "
                    f"so it leaves prod as it is (`jobwatch deploy <commit>` with a commit after both)")
        head = f"prod is at {self.commit[:7]} ({short(self.title, 70)})"
        if not self.behind:
            skipped = f" ({plural(self.unused, 'newer commit')}, nothing prod runs)" if self.unused else ""
            return f"{head}: up to date with {self.target}{skipped}"
        return f"{head}, {plural(len(self.behind), 'commit')} behind {self.target}:\n" + changes_text(self.behind)


def changes_text(titles: list[str], most: int = 30) -> str:
    lines = [f"  - {short(t)}" for t in titles[:most]]
    if len(titles) > most:
        lines.append(f"  ... and {len(titles) - most} more")
    return "\n".join(lines)


def status(tree: Path, target: str = REF, fetch: bool = True) -> Status:
    """Where the prod checkout stands against `target`. Fetches first (a failure is noted, not raised)."""
    if not (tree / ".git").exists():
        raise DeployError(f"no prod checkout at {tree}: `jobwatch deploy --install` makes one")
    fetch_error = ""
    if fetch:
        r = _run(["git", "-C", str(tree), "fetch", "--quiet", "origin"], timeout=120)
        fetch_error = (r.stderr or r.stdout).strip() if r.returncode else ""
    commit = git(tree, "rev-parse", "HEAD")
    target_commit = git(tree, "rev-parse", "--verify", "--quiet", f"{target}^{{commit}}", check=False)
    if not target_commit:
        raise DeployError(f"{target} isn't a commit, tag or branch here")
    newer = commits(tree, commit, target_commit)
    behind = [title for _, title, update in newer if update]
    ahead = int(git(tree, "rev-list", "--count", f"{target_commit}..{commit}") or 0)
    dirty = [line[3:] for line in git(tree, "status", "--porcelain", "--untracked-files=no").splitlines() if line]
    chrome = extension_folder.reload_commits(tree, commit, target_commit)
    reloads = {c for c, _ in chrome}
    page = [c[:7] for c, _, shows in commits(tree, commit, target_commit, on_page) if shows or c[:7] in reloads]
    return Status(tree, commit, git(tree, "log", "-1", "--format=%s", commit), target, target_commit, behind, ahead,
                  dirty, fetch_error, len(newer) - len(behind), page, chrome)


# ---- the history of deploys, for rollback

def read_history(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [d for d in data.get("deploys", []) if isinstance(d, dict) and d.get("commit")]
    except (OSError, ValueError, AttributeError):
        return []


def write_history(path: Path, deploys: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"deploys": deploys[-KEPT:]}, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def record(path: Path, commit: str, previous: str, how: str, now: datetime | None = None):
    deploys = read_history(path)
    if not deploys and previous and previous != commit:  # the first deploy: what prod ran before is a way back too
        deploys.append({"commit": previous, "from": "", "at": "", "how": "before"})
    deploys.append({"commit": commit, "from": previous, "at": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
                    "how": how})
    write_history(path, deploys)


def rollback_target(deploys: list[dict], head: str) -> int | None:
    """The index in `deploys` of the commit to go back to: the newest one before prod's own (head)."""
    i = len(deploys) - 1
    while i >= 0 and deploys[i]["commit"] == head:
        i -= 1
    return i if i >= 0 else None


# ---- prod's virtualenv: what the page and its jobs need installed

@dataclass(frozen=True)
class Pkg:
    version: str
    editable: Path | None = None   # the checkout an editable install runs from


def dist_name(requirement: str) -> str:
    """A requirement's distribution name, normalised ("Shortlist_AI[x]>=0.2" is "shortlist-ai")."""
    m = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", requirement.strip())
    return re.sub(r"[-_.]+", "-", m.group(0)).lower() if m else ""


def packages(python: Path) -> dict[str, Pkg] | None:
    """What `python`'s virtualenv has installed (uv's list: nothing is imported), by normalised name; None when it
    can't be read (no uv, no virtualenv)."""
    uv = shutil.which("uv")
    if not uv:
        return None
    r = _run([uv, "pip", "list", "--python", str(python), "--format", "json"], timeout=120)
    try:
        rows = json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        rows = None
    if not isinstance(rows, list):
        return None
    out = {}
    for d in rows:
        if isinstance(d, dict) and d.get("name"):
            where = d.get("editable_project_location")
            out[dist_name(d["name"])] = Pkg(str(d.get("version", "")), Path(where) if where else None)
    return out


def reference_python(repo: Path | None = None) -> Path | None:
    """The main checkout's virtualenv Python, the one the user's setup is built in (what prod must be able to do
    too); None when there is none."""
    repo = repo or main_repo()
    python = python_of(repo) if repo else None
    return python if python and python.exists() else None


def extra_packages(tree: Path) -> dict[str, list[str]]:
    """The tree's pyproject [project.optional-dependencies]: extra -> the distributions it installs."""
    try:
        data = tomllib.loads((tree / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    extras = data.get("project", {}).get("optional-dependencies", {})
    return {e: [n for n in map(dist_name, reqs) if n] for e, reqs in extras.items()}


def wanted(tree: Path, reference: dict[str, Pkg] | None) -> tuple[list[str], list[Path]]:
    """(the extras prod's virtualenv gets, the local checkouts to install editable). PROD_EXTRAS, plus a MIRRORED_EXTRAS
    one when the reference virtualenv has its package; and every package of those extras that the reference runs
    editable from a checkout that is there (shortlist-ai), so prod runs the same code and not a PyPI copy."""
    known = extra_packages(tree)
    extras = [e for e in PROD_EXTRAS if e in known or not known]
    extras += [e for e, pkg in MIRRORED_EXTRAS.items() if e in known and reference and pkg in reference]
    editables = []
    for name in sorted({n for e in extras for n in known.get(e, [])}):
        pkg = (reference or {}).get(name)
        if pkg and pkg.editable and pkg.editable.is_dir() and pkg.editable not in editables:
            editables.append(pkg.editable)
    return extras, editables


def install_command(uv: str, python: Path, tree: Path, extras: Sequence[str], editables: Sequence[Path],
                    editable_tree: bool) -> list[str]:
    """One uv call: the tree's dependencies and `extras` (the tree itself editable, or only its pyproject's
    dependencies, as the gate does), then each of `editables` editable."""
    cmd = [uv, "pip", "install", "--quiet", "--python", str(python)]
    if editable_tree:
        cmd += ["-e", f"{tree}[{','.join(extras)}]"]
    else:
        cmd += ["-r", "pyproject.toml", *(a for e in extras for a in ("--extra", e))]
    for path in editables:
        cmd += ["-e", str(path)]
    return cmd


@dataclass
class EnvReport:
    have: dict[str, Pkg] | None   # what prod's virtualenv has; None when it can't be read
    missing: list[str] = field(default_factory=list)   # packages the reference virtualenv has and prod's lacks

    def lines(self) -> list[str]:
        """What Settings would call installed (the scoring add-on, its version, the Claude client), then the problem."""
        if self.have is None:
            return ["environment: prod's virtualenv can't be read (uv missing, or `jobwatch deploy --install` not "
                    f"run): {FIX}"]
        parts = []
        add_on = self.have.get("shortlist-ai")
        for name in ("shortlist-ai", "anthropic", "openpyxl", "slidecast", "playwright"):
            if pkg := self.have.get(name):
                parts.append(f"{name} {pkg.version}" + (f" (from {pkg.editable})" if pkg.editable else ""))
        head = "scoring add-on " if add_on else "scoring add-on NOT installed" + (", " if parts else "")
        out = [f"environment: {head}{', '.join(parts)}"]
        if self.missing:
            out.append(f"environment: prod's virtualenv lacks {', '.join(self.missing)}, which the main checkout's "
                       f"virtualenv has" + ("; scoring fails without shortlist-ai" if "shortlist-ai" in self.missing
                                            else "") + f". Fix: {FIX}")
        return out

    def line(self) -> str:
        return "\n".join(self.lines())


def env_report(python: Path, tree: Path, reference: dict[str, Pkg] | None) -> EnvReport:
    """Prod's virtualenv against the reference one: which of the packages the page uses (the extras', and
    ALSO_WATCHED) the reference has and prod lacks."""
    have = packages(python)
    if have is None or reference is None:
        return EnvReport(have)
    known = extra_packages(tree)
    watched = {n for e, names in known.items() if e not in ("dev", "mcp") for n in names} | set(ALSO_WATCHED)
    return EnvReport(have, sorted(n for n in watched if n in reference and n not in have))


def environment(prod: Path, reference: Path | None = None) -> EnvReport:
    """What prod's virtualenv has now, against the reference virtualenv's (when there is one)."""
    return env_report(python_of(prod), prod, packages(reference) if reference else None)


def install_env(prod: Path, reference: Path | None = None, say: Callable[[str], None] = print) -> EnvReport:
    """Install into prod's virtualenv what the page uses (see wanted). Idempotent, never restarts anything. Returns
    what prod has now."""
    python = python_of(prod)
    uv = shutil.which("uv")
    if not uv:
        raise DeployError("prod's virtualenv is made with uv (https://docs.astral.sh/uv/): install it first")
    ref = packages(reference) if reference else None
    extras, editables = wanted(prod, ref)
    r = _run(install_command(uv, python, prod, extras, editables, editable_tree=True), timeout=900)
    if r.returncode:
        raise DeployError(f"uv pip install: {(r.stderr or r.stdout).strip()}")
    say(f"prod virtualenv: {python} (jobwatch[{','.join(extras)}] from {prod}"
        + "".join(f", {p.name} editable from {p}" for p in editables) + ")")
    return env_report(python, prod, ref)


# ---- the safety gate

def gate_steps(python: Path, tree: Path, deps: bool = False, reference: Path | None = None) -> list[list[str]]:
    """What the gate runs in a checkout of the commit to deploy: its dependencies when pyproject.toml changed or
    prod's virtualenv lacks something (the extras the page uses, and the main virtualenv's editable add-ons: see
    wanted), into prod's virtualenv (an added package is harmless to the code running now), then it compiles,
    imports, and passes the page's smoke test (when the commit has it)."""
    steps = []
    if deps:  # uv installs a pyproject's dependencies alone (without uv the step fails, and says so)
        extras, editables = wanted(tree, packages(reference) if reference else None)
        steps.append(install_command(shutil.which("uv") or "uv", python, tree, extras, editables, editable_tree=False))
    steps +=[[str(python), "-m", "compileall", "-q", "jobwatch"], [str(python), "-m", "jobwatch.cli", "--version"]]
    if smoke := [t for t in SMOKE if (tree / t).is_file()]:
        steps.append([str(python), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *smoke])
    return steps


def gate(tree: Path, commit: str, python: Path, deps: bool = False,
         steps: Callable[[Path, Path, bool], list[list[str]]] = gate_steps) -> tuple[bool, list[str]]:
    """Run the gate on a temporary worktree of `commit` (prod's own files are not touched): (passed, what it said)."""
    scratch = Path(tempfile.mkdtemp(prefix="jobwatch-gate-"))
    work = scratch / "tree"
    git(tree, "worktree", "add", "--detach", "--quiet", str(work), commit)
    said = []
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("JOBWATCH_CONFIG", "PYTHONPATH")}
        env["PYTHONPATH"] = str(work)  # the commit's code, ahead of the checkout the virtualenv was installed from
        for cmd in steps(python, work, deps):
            r = _run(cmd, cwd=work, env=env, timeout=GATE_TIMEOUT)
            name = " ".join(Path(c).name if i == 0 else c for i, c in enumerate(cmd))
            said.append(f"{'ok  ' if r.returncode == 0 else 'FAIL'} {name}")
            if r.returncode:
                said += [f"     {line}" for line in (r.stdout + r.stderr).strip().splitlines()[-25:]]
                return False, said
        return True, said
    finally:
        _run(["git", "-C", str(tree), "worktree", "remove", "--force", str(work)])
        shutil.rmtree(scratch, ignore_errors=True)
        _run(["git", "-C", str(tree), "worktree", "prune"])


# ---- which commits passed their tests (cichecks.py): a deploy takes the newest that did

def ci_checks(tree: Path, base: str, target: str, only_target: bool = False) -> cichecks.Checks:
    return cichecks.checks(tree, base, target, only_target)


def changes_with_tests(changes: list[cichecks.Change], usual: float | None = None, now: datetime | None = None,
                       most: int = 15) -> str:
    lines = [f"  - {short(c.title, 70)}: {c.words(now, usual)}" for c in changes[:most]]
    if len(changes) > most:
        lines.append(f"  ... and {len(changes) - most} more")
    return "\n".join(lines)


def pill_answer(st: Status, checks: cichecks.Checks | None) -> dict:
    """What the prod page's /api/deploy tells its header about these changes (`--status --json`): `behind`, `page`
    and `tests`, as the page's pill rules (pageUpdates in app.js) read them."""
    return {"behind": 0 if st.ahead or st.dirty else len(st.behind), "commit": st.commit[:7], "page": st.page,
            "tests": checks.as_dict() if checks else None}


def test_lines(checks: cichecks.Checks, now: datetime | None = None) -> str:
    """What the checks say about the changes prod lacks, in plain words (`--status`, and a deploy held back)."""
    if checks.mode == "none":
        return f"tests: {checks.reason}; only the safety gate checks a deploy"
    if checks.mode == "unknown":
        return f"tests: CI status unknown: {checks.reason}"
    pick = checks.pick
    out = []
    if pick:
        out.append(f"tests: CI passed on {pick.commit[:7]} ({short(pick.title, 60)}): a deploy takes "
                   f"{plural(checks.covered, 'change')}")
    else:
        out.append("tests: none of these changes has passed CI yet")
    if newer := checks.newer():
        out.append(("Not taken yet (newer than that):\n" if pick else "")
                   + changes_with_tests(newer, checks.usual, now))
    return "\n".join(out)


def deps_changed(tree: Path, old: str, new: str) -> bool:
    return _run(["git", "-C", str(tree), "diff", "--quiet", old, new, "--", "pyproject.toml"]).returncode == 1


# ---- the deploy

@dataclass
class Result:
    deployed: bool
    line: str
    changes: list[str] = field(default_factory=list)
    gate: list[str] = field(default_factory=list)
    commit: str = ""
    previous: str = ""
    ci: str = ""          # what the checks said, for printing after `line`
    held: bool = False    # there are changes, and none of them may be taken without `untested`
    failed: bool = False  # ... and the newest of them failed its tests
    untested: bool = False   # deployed though its tests hadn't passed, because that was asked for
    extension: extension_folder.Note | None = None  # where the extension's folder stands now


def choose(tree: Path, st: Status, untested: bool,
           check: Callable[..., cichecks.Checks]) -> tuple[str, str, str, cichecks.Checks]:
    """Which commit a deploy takes: (the commit, or "" to hold back; what the checks say; a warning when it is one
    that hasn't passed; the checks). The newest that passed its tests; the target itself when this checkout has no CI,
    or when `untested` says so. A tag or commit asked for by name is held to the same rule, and nothing else is
    taken in its place."""
    checks = check(tree, st.commit, st.target_commit, st.target != REF)
    newest = st.target_commit
    if checks.mode == "none":
        return newest, test_lines(checks), "", checks
    if untested:
        if checks.pick and checks.pick.commit == newest:
            return newest, f"CI passed on {newest[:7]}", "", checks
        first = checks.head
        what = (f"CI status unknown: {checks.reason}" if checks.mode == "unknown" or not first
                else f"{newest[:7]}: {first.words(usual=checks.usual)}")
        warning = f"WARNING: deploying without passed tests, as asked ({what})"
        return newest, warning, warning, checks
    if not checks.pick:
        return "", test_lines(checks), "", checks
    return checks.pick.commit, test_lines(checks), "", checks


def deploy(tree: Path, target: str = REF, *, history: Path, dry_run: bool = False, fetch: bool = True,
           python: Path | None = None, restart: Callable[[], str] | None = None,
           steps: Callable[[Path, Path, bool], list[list[str]]] = gate_steps, reference: Path | None = None,
           now: datetime | None = None, untested: bool = False,
           check: Callable[..., cichecks.Checks] | None = None) -> Result:
    """Fast-forward prod after the gate: to the newest commit of `target` that passed its tests in CI (cichecks.py),
    or to `target` itself when `untested` asks for it or the checkout has no CI. When none passed, nothing changes
    (Result.held). `restart` is called once prod's files are the new ones (it restarts the page and waits for it, and
    says how that went). Raises DeployError (GateFailed for the gate) without changing prod. `reference`: the main
    checkout's virtualenv Python: the gate also fails when prod's virtualenv, after the gate's install step, still
    lacks a package that one has (the scoring add-on). `check`: ci_checks, unless a test brings its own."""
    st = status(tree, target, fetch)
    if st.dirty or st.ahead:
        raise DeployError(st.line())
    if not st.behind:
        return Result(False, f"Nothing to deploy: {st.line()}", commit=st.commit, previous=st.commit,
                      extension=None if dry_run else
                      extension_folder.after_deploy(tree, st.commit, st.commit, history.parent))
    commit, said_ci, warning, checks = choose(tree, st, untested, check or ci_checks)
    if not commit:
        newest = checks.changes[0] if checks.changes else None
        why = ("CI status can't be read" if checks.mode == "unknown" else
               "no newer version has passed its tests" if target == REF else f"{target} hasn't passed its tests")
        again = "jobwatch deploy --untested" + ("" if target == REF else f" {target}")
        return Result(False, f"Held back: {why}, so prod stays at {st.commit[:7]}. To deploy it all the same: {again}",
                      st.behind, commit=st.commit, previous=st.commit, ci=said_ci, held=True,
                      failed=bool(newest and newest.state == cichecks.FAILED),
                      extension=None if dry_run else
                      extension_folder.after_deploy(tree, st.commit, st.commit, history.parent))
    changes = [title for _, title, update in commits(tree, st.commit, commit) if update]
    n = len(changes)
    if dry_run:
        return Result(False, f"Would deploy {plural(n, 'change')} to prod ({st.commit[:7]} to "
                             f"{commit[:7]}):\n{changes_text(changes)}", changes,
                      commit=commit, previous=st.commit, ci=said_ci, untested=bool(warning))
    python = python or python_of(tree)
    ref = packages(reference) if reference else None
    lacking = ref is not None and bool(env_report(python, tree, ref).missing)  # installs what is missing, too
    ok, said = gate(tree, commit, python, deps_changed(tree, st.commit, commit) or lacking,
                    partial(gate_steps, reference=reference) if steps is gate_steps else steps)
    if ok and ref is not None and (report := env_report(python, tree, ref)).missing:
        ok, said = False, said + ["FAIL environment"] + [f"     {line}" for line in report.lines()]
    if not ok:
        raise GateFailed(said)
    git(tree, "checkout", "--detach", "--quiet", commit)
    record(history, commit, st.commit, "untested" if warning else "deploy", now)
    # before the restart, so the page that comes up sees it done
    extension = extension_folder.after_deploy(tree, st.commit, commit, history.parent)
    after = restart() if restart else ""
    line = f"Deployed prod: {plural(n, 'change')} ({st.commit[:7]} to {commit[:7]})"
    return Result(True, line + (f"; {after}" if after else "") + f"\n{changes_text(changes)}", changes, said,
                  commit, st.commit, said_ci, untested=bool(warning), extension=extension)


def rollback(tree: Path, *, history: Path, restart: Callable[[], str] | None = None,
             now: datetime | None = None) -> Result:
    """Back to the commit deployed before prod's own (no gate: it was deployed, and gated, before)."""
    st = status(tree, "HEAD", fetch=False)
    if st.dirty:
        raise DeployError(st.line())
    deploys = read_history(history)
    i = rollback_target(deploys, st.commit)
    if i is None:
        raise DeployError(f"nothing to roll back to: {history} has no deploy before {st.commit[:7]}")
    back = deploys[i]["commit"]
    undone = [t for t in git(tree, "log", "--format=%s", f"{back}..{st.commit}").splitlines() if t]
    git(tree, "checkout", "--detach", "--quiet", back)
    write_history(history, deploys[:i + 1])
    after = restart() if restart else ""
    line = f"Rolled prod back to {back[:7]} ({short(git(tree, 'log', '-1', '--format=%s', back), 70)})"
    return Result(True, line + (f"; {after}" if after else "") + (f", undoing {plural(len(undone), 'change')}:\n"
                                                                    f"{changes_text(undone)}" if undone else ""),
                  undone, commit=back, previous=st.commit)


def idle(used: Path, minutes: float = IDLE_MINUTES, now: float | None = None) -> tuple[bool, float | None]:
    """(no one has used the page for `minutes`, minutes since it was last used: None when never)."""
    try:
        since = ((time.time() if now is None else now) - used.stat().st_mtime) / 60
    except OSError:
        return True, None
    return since >= minutes, since


# ---- launchd (macOS): restarting the page and the jobs that run prod's code

def _domain() -> str:
    return f"gui/{os.getuid()}"


def loaded(label: str) -> bool:
    return _run(["launchctl", "print", f"{_domain()}/{label}"]).returncode == 0


def kickstart(label: str = PROD_LABEL) -> str:
    r = _run(["launchctl", "kickstart", "-k", f"{_domain()}/{label}"])
    if r.returncode:
        raise DeployError(f"launchctl kickstart {label}: {(r.stderr or r.stdout).strip() or r.returncode}")
    return f"restarted {label}"


def wait_for(answers: Callable[[], bool], seconds: float = WAIT, step: float = 0.5,
             sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> bool:
    deadline = clock() + seconds
    while clock() < deadline:
        if answers():
            return True
        sleep(step)
    return answers()


def agents_dir() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def staged_dir(history: Path) -> Path:
    return history.parent / "launchd"


def _jobwatch_args(args: list) -> bool:
    return len(args) >= 3 and args[1:3] == ["-m", "jobwatch.cli"]


def prod_definitions(prod: Path, config: Path, installed: dict[str, dict], port: int = 8765) -> dict[str, dict]:
    """The launchd jobs as prod runs them, from the ones installed now (`installed`: label to plist), so their own
    arguments (the backup's folder, the alert senders, the times) stay as they are: the same jobs, run by prod's
    Python, from prod's folder, with $JOBWATCH_PROD set. The page also gets `--prod` (its Deploy chip). A job that
    isn't installed is left out, except the page and the daily deploy, which are made."""
    python = str(python_of(prod))
    ui = installed.get(PROD_LABEL)
    path_env = ((ui or {}).get("EnvironmentVariables") or {}).get("PATH") or os.environ.get("PATH", os.defpath)
    out = {}
    for label, d in installed.items():
        if label not in (PROD_LABEL, *SCHEDULED) or not _jobwatch_args(d.get("ProgramArguments", [])):
            continue
        d = {**d, "ProgramArguments": [python, *d["ProgramArguments"][1:]], "WorkingDirectory": str(prod)}
        d["EnvironmentVariables"] = {**(d.get("EnvironmentVariables") or {}), PROD_ENV: str(prod)}
        if label == PROD_LABEL and "--prod" not in d["ProgramArguments"]:
            args = d["ProgramArguments"]
            d["ProgramArguments"] = [*args[:args.index("ui") + 1], "--prod", *args[args.index("ui") + 1:]]
        out[label] = d
    if PROD_LABEL not in out:
        logs = str(Path.home() / "Library" / "Logs" / "jobwatch-ui.log")
        out[PROD_LABEL] = {
            "Label": PROD_LABEL, "WorkingDirectory": str(prod),
            "ProgramArguments": [python, "-m", "jobwatch.cli", "-c", str(config), "ui", "--prod", "--no-browser",
                                 "--port", str(port)],
            "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30, "Nice": 10, "LowPriorityIO": True,
            "StandardOutPath": logs, "StandardErrorPath": logs,
            "EnvironmentVariables": {"PYTHONUNBUFFERED": "1", "PATH": path_env, PROD_ENV: str(prod)}}
    out[DEPLOY_LABEL] = {
        "Label": DEPLOY_LABEL, "WorkingDirectory": str(prod),
        "ProgramArguments": [python, "-m", "jobwatch.cli", "-c", str(config), "deploy", "--if-idle"],
        "StartCalendarInterval": {"Hour": DEPLOY_HOUR, "Minute": DEPLOY_MINUTE},
        "Nice": 10, "LowPriorityIO": True,
        "StandardOutPath": str(log_path()), "StandardErrorPath": str(log_path()),
        "EnvironmentVariables": {"PATH": path_env, PROD_ENV: str(prod), "PYTHONUNBUFFERED": "1"}}
    return out


def installed_jobs(where: Path | None = None) -> dict[str, dict]:
    where = where or agents_dir()
    out = {}
    for label in (PROD_LABEL, *SCHEDULED, DEPLOY_LABEL):
        try:
            out[label] = plistlib.loads((where / f"{label}.plist").read_bytes())
        except (OSError, plistlib.InvalidFileException):
            continue
    return out


def install(prod: Path, config: Path, *, history: Path, target: str = REF, repo: Path | None = None,
            agents: Path | None = None, say: Callable[[str], None] = print) -> list[Path]:
    """Set prod up without touching what runs (idempotent): the worktree at `target` (left where it is when it's
    there), its virtualenv with jobwatch installed from it with the extras the page uses (install_env), the history,
    and the launchd jobs written to staged_dir(history) for `switch`. The staged files' paths."""
    repo = repo or main_repo()
    if not repo:
        raise DeployError("jobwatch isn't running from a git checkout: prod is a worktree of one")
    if (prod / ".git").exists():
        if main_repo(prod) != main_repo(repo):
            raise DeployError(f"{prod} is a checkout of another repository than {repo}")
        say(f"prod checkout: {prod} (already there, at {git(prod, 'rev-parse', '--short', 'HEAD')})")
    else:
        if prod.exists() and any(prod.iterdir()):
            raise DeployError(f"{prod} exists and isn't a checkout: move it away, or set ${PROD_ENV}")
        _run(["git", "-C", str(repo), "fetch", "--quiet", "origin"], timeout=120)
        commit = git(repo, "rev-parse", "--verify", f"{target}^{{commit}}")
        git(repo, "worktree", "add", "--detach", "--quiet", str(prod), commit)
        say(f"prod checkout: made {prod} at {commit[:7]}")
    python = python_of(prod)
    uv = shutil.which("uv")
    if not uv:
        raise DeployError("prod's virtualenv is made with uv (https://docs.astral.sh/uv/): install it first")
    if not python.exists():
        version = f"{sys.version_info.major}.{sys.version_info.minor}"
        r = _run([uv, "venv", "--quiet", "--python", version, str(prod / ".venv")], timeout=600)
        if r.returncode:
            raise DeployError(f"uv venv: {(r.stderr or r.stdout).strip()}")
    report = install_env(prod, reference_python(repo), say)
    for line in report.lines():
        say(line)
    head = git(prod, "rev-parse", "HEAD")
    if not read_history(history):
        record(history, head, "", "install")
    staged = staged_dir(history)
    staged.mkdir(parents=True, exist_ok=True)
    written = []
    for label, d in prod_definitions(prod, config, installed_jobs(agents)).items():
        path = staged / f"{label}.plist"
        path.write_bytes(plistlib.dumps(d))
        written.append(path)
    say(f"launchd jobs staged in {staged}: {', '.join(p.stem for p in written)}")
    return written


def switch(history: Path, agents: Path | None = None, wait: Callable[[], bool] | None = None,
           say: Callable[[str], None] = print) -> list[str]:
    """Point the launchd jobs at prod: each staged job replaces the installed one and is loaded again; the page last
    (that restart is the one you notice). The labels switched."""
    agents = agents or agents_dir()
    staged = sorted(staged_dir(history).glob("*.plist"), key=lambda p: p.stem == PROD_LABEL)
    if not staged:
        raise DeployError("nothing staged: run `jobwatch deploy --install` first")
    done = []
    for path in staged:
        label = path.stem
        target = agents / path.name
        if target.exists():
            shutil.copy2(target, target.with_suffix(".plist.before-prod"))
        _run(["launchctl", "bootout", f"{_domain()}/{label}"])
        for _ in range(60):  # until launchd lets go of the old job (a running page takes a moment to stop)
            if not loaded(label):
                break
            time.sleep(0.25)
        shutil.copy2(path, target)
        r = _run(["launchctl", "bootstrap", _domain(), str(target)])
        if r.returncode:
            raise DeployError(f"launchctl bootstrap {label}: {(r.stderr or r.stdout).strip()}")
        say(f"switched {label}")
        done.append(label)
    if wait and not wait():
        say("the page didn't answer yet: see ~/Library/Logs/jobwatch-ui.log")
    return done
