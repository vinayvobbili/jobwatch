"""Prod: the page you use (jobwatch.localhost:8765) and its scheduled jobs, run from a checkout of their own.

Working on jobwatch from a git checkout means the code under the page changes all day: a pull, a branch, an agent
testing a change. So the page you use runs from a second checkout, PROD (a git worktree of the same repository,
detached at a commit, with its own virtualenv), and only `jobwatch deploy` moves it:

- `jobwatch deploy` fast-forwards prod to origin/main (or a tag or commit given), after a quick safety gate run on a
  temporary checkout of that commit (it compiles, `jobwatch --version` runs, and the page's smoke test passes: see
  SMOKE). A gate that fails, a prod checkout with changes of its own, or one that is not behind the target but beside
  it, leaves prod as it is and exits non-zero. Then only the page's launchd job is restarted, the page is waited for,
  and what changed is printed ("3 changes: ..."). The scheduled jobs (alerts, notify-closed, backup) run the prod
  checkout's Python, so they pick the new code up on their next run.
- `--dry-run` lists what would deploy, `--status` how far prod is behind, `--rollback` goes back to the commit deployed
  before (the last KEPT deploys are kept in a small JSON file, history_path()).
- `--if-idle` (the daily job at DEPLOY_HOUR) skips when the page was used in the last IDLE_MINUTES: the prod page
  touches USED_FILE, next to the store, at most every USED_EVERY seconds while you use it.
- `--install` sets prod up (the worktree, its virtualenv, the launchd jobs staged beside history_path()) without
  touching what runs; `--switch` then points the launchd jobs at prod, which restarts the page once.

The dev page (`jobwatch dev`, devmode.py) is where changes are tried. Every git and launchctl call goes through `_run`,
so the tests use real git repositories in a temporary folder and fake launchctl.
"""

from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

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
    behind: list[str] = field(default_factory=list)   # the titles prod lacks, newest first
    ahead: int = 0          # commits prod has that the target hasn't: deploy only fast-forwards
    dirty: list[str] = field(default_factory=list)    # files changed in the prod checkout
    fetch_error: str = ""

    def line(self) -> str:
        if self.dirty:
            return (f"prod's checkout has changes of its own ({', '.join(self.dirty[:5])}): deploy changes nothing "
                    f"until they're gone (git -C {self.tree} status)")
        if self.ahead:
            return (f"prod has {plural(self.ahead, 'commit')} that {self.target} hasn't: deploy only fast-forwards, "
                    f"so it leaves prod as it is (`jobwatch deploy <commit>` with a commit after both)")
        head = f"prod is at {self.commit[:7]} ({short(self.title, 70)})"
        if not self.behind:
            return f"{head}: up to date with {self.target}"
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
    behind = [t for t in git(tree, "log", "--format=%s", f"{commit}..{target_commit}").splitlines() if t]
    ahead = int(git(tree, "rev-list", "--count", f"{target_commit}..{commit}") or 0)
    dirty = [line[3:] for line in git(tree, "status", "--porcelain", "--untracked-files=no").splitlines() if line]
    return Status(tree, commit, git(tree, "log", "-1", "--format=%s", commit), target, target_commit, behind, ahead,
                  dirty, fetch_error)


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


# ---- the safety gate

def gate_steps(python: Path, tree: Path, deps: bool = False) -> list[list[str]]:
    """What the gate runs in a checkout of the commit to deploy: its dependencies when pyproject.toml changed (into
    prod's virtualenv: an added package is harmless to the code running now), then it compiles, imports, and passes
    the page's smoke test (when the commit has it)."""
    steps = []
    if deps:  # uv installs a pyproject's dependencies alone (without uv the step fails, and says so)
        steps.append([shutil.which("uv") or "uv", "pip", "install", "--quiet", "--python", str(python),
                      "-r", "pyproject.toml", "--extra", "dev"])
    steps += [[str(python), "-m", "compileall", "-q", "jobwatch"], [str(python), "-m", "jobwatch.cli", "--version"]]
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


def deploy(tree: Path, target: str = REF, *, history: Path, dry_run: bool = False, fetch: bool = True,
           python: Path | None = None, restart: Callable[[], str] | None = None,
           steps: Callable[[Path, Path, bool], list[list[str]]] = gate_steps,
           now: datetime | None = None) -> Result:
    """Fast-forward prod to `target` after the gate; `restart` is called once prod's files are the new ones (it
    restarts the page and waits for it, and says how that went). Raises DeployError (GateFailed for the gate)
    without changing prod."""
    st = status(tree, target, fetch)
    if st.dirty or st.ahead:
        raise DeployError(st.line())
    if not st.behind:
        return Result(False, f"Nothing to deploy: {st.line()}", commit=st.commit, previous=st.commit)
    n = len(st.behind)
    if dry_run:
        return Result(False, f"Would deploy {plural(n, 'change')} to prod ({st.commit[:7]} to "
                             f"{st.target_commit[:7]}):\n{changes_text(st.behind)}", st.behind,
                      commit=st.target_commit, previous=st.commit)
    ok, said = gate(tree, st.target_commit, python or python_of(tree), deps_changed(tree, st.commit, st.target_commit),
                    steps)
    if not ok:
        raise GateFailed(said)
    git(tree, "checkout", "--detach", "--quiet", st.target_commit)
    record(history, st.target_commit, st.commit, "deploy", now)
    after = restart() if restart else ""
    line = f"Deployed prod: {plural(n, 'change')} ({st.commit[:7]} to {st.target_commit[:7]})"
    return Result(True, line + (f"; {after}" if after else "") + f"\n{changes_text(st.behind)}", st.behind, said,
                  st.target_commit, st.commit)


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
    there), its virtualenv with jobwatch installed from it, the history, and the launchd jobs written to
    staged_dir(history) for `switch`. The staged files' paths."""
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
    r = _run([uv, "pip", "install", "--quiet", "--python", str(python), "-e", f"{prod}[dev]"], timeout=900)
    if r.returncode:
        raise DeployError(f"uv pip install: {(r.stderr or r.stdout).strip()}")
    say(f"prod virtualenv: {python} (jobwatch installed from {prod})")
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
