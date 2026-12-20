"""Which commits have passed their tests, read from GitHub Actions with the `gh` CLI: what `jobwatch deploy` (and so
the page's Deploy button and the daily 6:00 job) goes by. It takes the newest commit that passed, and an untested or
failed one only when the person asks for it (`--untested`, "Update anyway" in the page's Settings).

A commit **passed** when the test workflow (`.github/workflows/ci.yml`, by its `name:`) succeeded on it and no other
workflow run on it failed or is still going; with no such file, when at least one run succeeded and none failed, is
going or was cancelled. A workflow that only publishes the docs site (it uses actions/deploy-pages) is no test: its
runs decide nothing, and a failed one is only mentioned.
A commit pushed together with others gets no run of its own (GitHub runs the head of a push),
and counts as untested; a newer commit that passed covers it.

Three kinds of checkout (Checks.mode):

- "ci": the runs were read;
- "unknown": the commit has workflows that run on a push, but their results can't be read (no gh, not signed in, no
  network): said so, and held back like an untested commit;
- "none": no GitHub Actions workflow runs on a push there, so there is nothing to wait for.

Every git and gh call goes through deploy._run, so the tests use real git repositories and a stand-in gh.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

import yaml

PASSED, FAILED, TESTING, CANCELLED, UNTESTED, UNKNOWN = ("passed", "failed", "testing", "cancelled", "untested",
                                                          "unknown")
TEST_WORKFLOWS = (".github/workflows/ci.yml", ".github/workflows/ci.yaml")
IGNORED_EVENTS = ("pull_request_target", "schedule", "workflow_run", "issues", "issue_comment")  # not about the commit
RED = ("failure", "timed_out", "startup_failure", "action_required")
PUBLISHES = "actions/deploy-pages@"             # a workflow with this step publishes a site: not a test
PAGES_RUN = "pages build and deployment"        # GitHub's own, for a site published from a branch
RUNS_READ = 200   # the newest runs asked for in one go: far more than a prod page is ever behind by
USUAL_FROM = 10   # "usually about N min": the median of this many newest passing test runs
# launchd jobs and desktop apps start with a short PATH: where gh is installed when PATH doesn't say
GH_PLACES = ("/opt/homebrew/bin/gh", "/usr/local/bin/gh", "~/.local/bin/gh")
FIELDS = "headSha,workflowName,status,conclusion,event,createdAt,startedAt,updatedAt"


class Unreadable(RuntimeError):
    """The CI results can't be read; the message says why."""


@dataclass
class Change:
    commit: str
    title: str
    state: str = UNKNOWN
    since: str = ""                # when its tests started (ISO), while testing
    seconds: float | None = None   # how long they took, once done
    workflows: str = ""            # the workflows that failed or are running
    unpublished: str = ""          # publishing workflows that failed: mentioned, never held against it

    def elapsed(self, now: datetime | None = None) -> float | None:
        """Seconds its tests have been going (testing), or took (done)."""
        if self.state != TESTING:
            return self.seconds
        start = parse_time(self.since)
        return max(0.0, ((now or datetime.now(UTC)) - start).total_seconds()) if start else None

    def words(self, now: datetime | None = None, usual: float | None = None) -> str:
        """Its test state in plain words, with the time."""
        published = f"; publishing failed ({self.unpublished}), which holds nothing back" if self.unpublished else ""
        return self._test_words(now, usual) + published

    def _test_words(self, now: datetime | None, usual: float | None) -> str:
        took = self.elapsed(now)
        named = f" ({self.workflows})" if self.workflows else ""
        if self.state == PASSED:
            return "tests passed" + (f" in {span(took)}" if took else "")
        if self.state == FAILED:
            return f"tests FAILED{named}" + (f" after {span(took)}" if took else "")
        if self.state == TESTING:
            so_far = f": {span(took)} so far" if took is not None else ""
            return f"still being tested{named}{so_far}" + (f", usually about {span(usual)}" if usual else "")
        if self.state == CANCELLED:
            return "not tested: its test run was cancelled"
        if self.state == UNTESTED:
            return "not tested: no test run for it"
        return "test state unknown"


@dataclass
class Checks:
    mode: str                                            # "ci", "unknown" or "none"
    changes: list[Change] = field(default_factory=list)  # newest first: what prod lacks up to the target
    reason: str = ""                                     # why "unknown" or "none"
    usual: float | None = None                           # seconds a passing test run usually takes
    covered: int = 0                                     # how many of `changes` the newest passed commit brings
    pick: Change | None = None                           # the newest commit that passed (a fast-forward from prod)
    head: Change | None = None                           # the target's own commit, whether it is an update or not

    def newer(self) -> list[Change]:
        """The changes newer than the newest passed commit (all of them when none passed)."""
        return self.changes[:len(self.changes) - self.covered] if self.pick else list(self.changes)

    def waiting(self) -> bool:
        """A result is still to come: a newer change, or the target's own commit (a test-only or docs commit on top of
        the updates, whose pass is what offers them), is being tested or has no run yet."""
        return any(c.state in (TESTING, UNTESTED) for c in [*self.newer(), *([self.head] if self.head else [])])

    def as_dict(self, now: datetime | None = None) -> dict:
        """For the page: seconds are as of `now`, and the page counts on from there."""
        newer = {c.commit for c in self.newer()}
        return {"mode": self.mode, "reason": self.reason, "usual": self.usual, "head_waiting": self.waiting(),
                "tested": self.pick.commit if self.pick else "", "ready": self.covered if self.pick else 0,
                "target": self.changes[0].commit if self.changes else "",
                "changes": [{"commit": c.commit[:7], "title": c.title, "state": c.state, "workflows": c.workflows,
                             "elapsed": c.elapsed(now), "newer": c.commit in newer} for c in self.changes]}


def span(seconds: float) -> str:
    s = int(seconds)
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s" if s < 600 else f"{round(s / 60)} min"
    return f"{s // 3600} h {s % 3600 // 60} min"


def parse_time(text: str) -> datetime | None:
    try:
        when = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def find_gh() -> str | None:
    if found := shutil.which("gh"):
        return found
    for place in GH_PLACES:
        path = os.path.expanduser(place)
        if os.access(path, os.X_OK):
            return path
    return None


def github_repo(url: str) -> str:
    """OWNER/REPO of a github.com remote URL, "" for any other (gh then works it out from the checkout)."""
    m = re.match(r"(?:https?://(?:[^@/]+@)?|ssh://git@|git@)github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$", url.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else ""


def _runs_on_push(text: str) -> bool:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return True  # can't tell: count it
    if not isinstance(data, dict):
        return False
    on = data.get("on", data.get(True))  # YAML 1.1 reads the key `on` as true
    if isinstance(on, str):
        return on == "push"
    if isinstance(on, dict) and "push" in on:
        push = on["push"]
        return not (isinstance(push, dict) and set(push) <= {"tags", "tags-ignore"} and push)
    return isinstance(on, list) and "push" in on


def workflows(tree: Path, commit: str) -> tuple[bool, str]:
    """(some workflow of `commit` runs on a push to a branch, the test workflow's name: "" when there is no ci.yml)."""
    from .deploy import _run

    listed = _run(["git", "-C", str(tree), "ls-tree", "--name-only", commit, ".github/workflows/"])
    names = [n for n in listed.stdout.split("\n") if n.endswith((".yml", ".yaml"))] if listed.returncode == 0 else []
    pushed, test = False, ""
    for name in names:
        r = _run(["git", "-C", str(tree), "show", f"{commit}:{name}"])
        if r.returncode:
            continue
        on_push = _runs_on_push(r.stdout)
        pushed = pushed or on_push
        if name in TEST_WORKFLOWS and on_push:
            try:
                data = yaml.safe_load(r.stdout)
            except yaml.YAMLError:
                data = None
            test = str(data.get("name") or name) if isinstance(data, dict) else name
    return pushed, test


def publishing_workflows(tree: Path, commit: str) -> frozenset[str]:
    """The names of `commit`'s workflows that publish a site (PUBLISHES), as their runs give them."""
    from .deploy import _run

    listed = _run(["git", "-C", str(tree), "ls-tree", "--name-only", commit, ".github/workflows/"])
    found = {PAGES_RUN}
    for name in listed.stdout.split("\n") if listed.returncode == 0 else []:
        if name in TEST_WORKFLOWS or not name.endswith((".yml", ".yaml")):
            continue
        r = _run(["git", "-C", str(tree), "show", f"{commit}:{name}"])
        if r.returncode or PUBLISHES not in r.stdout:
            continue
        try:
            data = yaml.safe_load(r.stdout)
        except yaml.YAMLError:
            continue
        found.add(str(data.get("name") or name) if isinstance(data, dict) else name)
    return frozenset(found)


def read_runs(tree: Path, gh: str, commit: str = "") -> list[dict]:
    """GitHub's newest runs (of `commit` alone when given), newest first. Raises Unreadable."""
    from .deploy import _run

    url = _run(["git", "-C", str(tree), "remote", "get-url", "origin"])
    repo = github_repo(url.stdout) if url.returncode == 0 else ""
    cmd = [gh, "run", "list", "--json", FIELDS, "--limit", "30" if commit else str(RUNS_READ)]
    cmd += ["--commit", commit] if commit else []
    cmd += ["--repo", repo] if repo else []
    r = _run(cmd, cwd=tree, timeout=30)
    try:
        runs = json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        runs = None
    if not isinstance(runs, list):
        said = (r.stderr or r.stdout).strip().splitlines()
        raise Unreadable(f"gh couldn't say ({said[0][:100] if said else 'no answer'}): is it signed in "
                         "(`gh auth status`) and online?")
    return [x for x in runs if isinstance(x, dict) and x.get("event") not in IGNORED_EVENTS]


def judge(change: Change, runs: Sequence[dict], test: str, publishing: frozenset[str] = frozenset()) -> Change:
    """Set the change's state from its own runs (newest first); `test` is the test workflow's name, "" when none;
    the runs of `publishing` workflows decide nothing."""
    latest: dict[str, dict] = {}
    for run in runs:  # a workflow's newest run is the one that counts: a green re-run after a red one
        latest.setdefault(run.get("workflowName") or "workflow", run)
    change.unpublished = ", ".join(n for n, r in latest.items() if n in publishing and r.get("conclusion") in RED)
    latest = {n: r for n, r in latest.items() if n not in publishing}
    red = {n: r for n, r in latest.items() if r.get("status") == "completed" and r.get("conclusion") in RED}
    going = {n: r for n, r in latest.items() if r.get("status") != "completed"}
    green = {n: r for n, r in latest.items() if r.get("status") == "completed" and r.get("conclusion") == "success"}
    cancelled = [n for n, r in latest.items() if r.get("conclusion") == "cancelled"]
    of = None  # the run whose times are shown
    if red:
        change.state, change.workflows = FAILED, ", ".join(red)
        of = red.get(test) or next(iter(red.values()))
    elif going:
        change.state, change.workflows = TESTING, ", ".join(going)
        of = going.get(test) or next(iter(going.values()))
        change.since = of.get("startedAt") or of.get("createdAt") or ""
        return change
    elif (test in green) if test else (green and not cancelled):
        change.state = PASSED
        of = green.get(test) or next(iter(green.values()))
    else:
        change.state = CANCELLED if cancelled else UNTESTED
        return change
    change.seconds = _took(of)
    return change


def _took(run: dict) -> float | None:
    start, end = parse_time(run.get("startedAt") or run.get("createdAt") or ""), parse_time(run.get("updatedAt") or "")
    return (end - start).total_seconds() if start and end and end > start else None


def usual_seconds(runs: Sequence[dict], test: str) -> float | None:
    took = [t for r in runs if r.get("conclusion") == "success" and (not test or r.get("workflowName") == test)
            and (t := _took(r))]
    return median(took[:USUAL_FROM]) if took else None


def checks(tree: Path, base: str, target: str, only_target: bool = False, gh: str | None = None) -> Checks:
    """The test state of what `base` (prod's commit) lacks up to `target`, newest first, and the newest of those that
    passed. `only_target` (a tag or commit asked for by name): only that commit may be picked. Never raises.

    Only the updates (deploy.commits) are listed and counted. A commit that isn't one can still be the pick, when it
    brings an update with it: GitHub tests the head of a push."""
    from .deploy import DeployError, commits, git

    changes: list[Change] = []
    try:
        found = commits(tree, base, target)
        every = [Change(commit, title) for commit, title, _ in found]
        updates = {commit for commit, _, update in found if update}
        changes = [c for c in every if c.commit in updates]
        if not changes:
            return Checks("none", reason="nothing to test")
        pushed, test = workflows(tree, every[0].commit)
        if not pushed:
            pushed, test = workflows(tree, base)  # a change that removes the workflows doesn't remove the question
        if not pushed:
            return Checks("none", changes, reason="no GitHub Actions workflow runs on a push in this checkout")
        gh = gh or find_gh()
        if not gh:
            raise Unreadable("gh (the GitHub CLI) isn't installed: install it and run `gh auth login`")
        runs = read_runs(tree, gh, every[0].commit if only_target else "")
    except Unreadable as e:
        return Checks("unknown", changes, reason=str(e))
    except (DeployError, OSError) as e:
        return Checks("unknown", [], reason=str(e))
    carried = None  # the run of a newer non-update, pushed on top of an update that got no run of its own
    publishing = publishing_workflows(tree, every[0].commit)
    for change in every:
        judge(change, [r for r in runs if r.get("headSha") == change.commit], test, publishing)
        if change.commit not in updates:
            if change.state != UNTESTED:
                carried = carried or change
            continue
        if change.state == UNTESTED and carried and carried.state in (TESTING, FAILED):
            change.state, change.since = carried.state, carried.since
            change.seconds, change.workflows = carried.seconds, carried.workflows
        carried = None
    out = Checks("ci", changes, usual=usual_seconds(runs, test), head=every[0])
    for change in every[:1] if only_target else every:
        if change.state != PASSED:
            continue
        try:  # a commit on a merged branch may not contain prod's: deploy only fast-forwards
            git(tree, "merge-base", "--is-ancestor", base, change.commit)
            brought = set(git(tree, "rev-list", f"{base}..{change.commit}").split())
        except DeployError:
            continue
        # newest first, and the covered ones last: newer() is the rest
        rest = [c for c in changes if c.commit not in brought]
        if len(rest) == len(changes):
            continue  # it brings no update: nothing to deploy up to it
        out.changes = rest + [c for c in changes if c.commit in brought]
        out.pick, out.covered = change, len(changes) - len(rest)
        break
    return out
