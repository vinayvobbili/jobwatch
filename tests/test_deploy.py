"""`jobwatch deploy`: prod (a worktree of its own) only fast-forwards, after a safety gate run on a temporary checkout
of the commit; a failing gate, a dirty or diverged prod checkout changes nothing; --if-idle skips while the page is in
use; --rollback goes back one deploy; the launchd jobs prod runs are the installed ones pointed at prod. Real git
repositories in a temporary folder (an "origin", a main checkout, prod as its worktree); launchctl is never run."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobwatch import cli, deploy
from jobwatch.store import Store


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, title: str, files: dict[str, str]):
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "-m", title)
    return sh(repo, "git", "rev-parse", "HEAD")


GOOD = {"jobwatch/__init__.py": "__version__ = '1.0'\n",
        "jobwatch/cli.py": "import sys\nif '--version' in sys.argv:\n    print('jobwatch 1.0')\n"}


@pytest.fixture
def repos(tmp_path):
    """(main checkout, prod worktree, first commit): origin/main and prod both at the first commit."""
    origin, main = tmp_path / "origin.git", tmp_path / "main"
    sh(tmp_path, "git", "init", "-q", "--bare", "-b", "main", str(origin))
    sh(tmp_path, "git", "clone", "-q", str(origin), str(main))
    sh(main, "git", "checkout", "-q", "-b", "main")
    first = commit(main, "Start the watcher", GOOD)
    sh(main, "git", "push", "-q", "origin", "main")
    prod = tmp_path / "jobwatch-prod"
    sh(main, "git", "worktree", "add", "-q", "--detach", str(prod), first)
    return main, prod, first


def land(main: Path, title: str, files: dict[str, str]) -> str:
    """A commit pushed to origin/main (what a merged change is)."""
    c = commit(main, title, files)
    sh(main, "git", "push", "-q", "origin", "main")
    return c


def compile_only(python, tree, deps=False):
    return [[sys.executable, "-m", "compileall", "-q", "jobwatch"]]


def head(tree: Path) -> str:
    return sh(tree, "git", "rev-parse", "HEAD")


def worktrees(main: Path) -> int:
    return len([line for line in sh(main, "git", "worktree", "list", "--porcelain").splitlines()
                if line.startswith("worktree ")])


def test_status_counts_what_prod_lacks(repos):
    main, prod, first = repos
    land(main, "Add the Globex board", {"a.txt": "1"})
    land(main, "Show pay on the card", {"b.txt": "2"})
    st = deploy.status(prod)
    assert st.commit == first and st.behind == ["Show pay on the card", "Add the Globex board"]
    assert not st.ahead and not st.dirty
    assert "2 commits behind origin/main" in st.line() and "  - Show pay on the card" in st.line()


def test_deploy_fast_forwards_after_the_gate_and_restarts_the_page_once(repos, tmp_path):
    main, prod, first = repos
    land(main, "Add the Globex board", {"jobwatch/boards.py": "BOARDS = ['globex']\n"})
    new = land(main, "Show pay on the card", {"jobwatch/pay.py": "PAY = 196_000\n"})
    restarts = []
    history = tmp_path / "state" / "deploys.json"
    r = deploy.deploy(prod, history=history, python=Path(sys.executable), steps=compile_only,
                      restart=lambda: restarts.append(1) or "the page is back")
    assert r.deployed and head(prod) == new and restarts == [1]
    assert r.changes == ["Show pay on the card", "Add the Globex board"]
    assert r.line.startswith("Deployed prod: 2 changes") and "the page is back" in r.line
    assert [d["commit"] for d in deploy.read_history(history)] == [first, new]
    assert worktrees(main) == 2  # the gate's checkout is gone


def test_a_failing_gate_leaves_prod_as_it_was(repos, tmp_path):
    main, prod, first = repos
    land(main, "Break the page", {"jobwatch/broken.py": "def oops(:\n"})
    restarts = []
    with pytest.raises(deploy.GateFailed) as e:
        deploy.deploy(prod, history=tmp_path / "deploys.json", python=Path(sys.executable), steps=compile_only,
                      restart=lambda: restarts.append(1))
    assert head(prod) == first and restarts == [] and not (tmp_path / "deploys.json").exists()
    assert any(line.startswith("FAIL") for line in e.value.lines)
    assert worktrees(main) == 2


def test_the_real_gate_compiles_imports_and_runs_the_smoke_test_when_the_commit_has_it(repos, tmp_path):
    main, prod, _ = repos
    land(main, "A smoke test", {"tests/test_page_smoke.py": "def test_ok():\n    assert True\n"})
    steps = deploy.gate_steps(Path(sys.executable), main)
    assert [s[1:4] for s in steps] == [["-m", "compileall", "-q"], ["-m", "jobwatch.cli", "--version"],
                                       ["-m", "pytest", "-q"]]
    assert steps[-1][-1] == "tests/test_page_smoke.py"
    assert deploy.gate_steps(Path(sys.executable), tmp_path)[-1][1:3] == ["-m", "jobwatch.cli"]  # no smoke test there
    assert deploy.gate_steps(Path(sys.executable), main, deps=True)[0][1:3] == ["pip", "install"]
    ok, said = deploy.gate(prod, head(main), Path(sys.executable))
    assert ok, said


def test_a_dirty_prod_checkout_is_refused(repos, tmp_path):
    main, prod, first = repos
    land(main, "Add the Globex board", {"a.txt": "1"})
    (prod / "jobwatch" / "cli.py").write_text("# edited by hand\n")
    with pytest.raises(deploy.DeployError, match="changes of its own"):
        deploy.deploy(prod, history=tmp_path / "d.json", python=Path(sys.executable), steps=compile_only)
    assert head(prod) == first


def test_a_diverged_prod_checkout_is_refused(repos, tmp_path):
    main, prod, _ = repos
    land(main, "Add the Globex board", {"a.txt": "1"})
    own = commit(prod, "A fix made on prod", {"c.txt": "3"})
    with pytest.raises(deploy.DeployError, match="only fast-forwards"):
        deploy.deploy(prod, history=tmp_path / "d.json", python=Path(sys.executable), steps=compile_only)
    assert head(prod) == own


def test_dry_run_lists_and_changes_nothing(repos, tmp_path):
    main, prod, first = repos
    land(main, "Add the Globex board", {"a.txt": "1"})
    r = deploy.deploy(prod, history=tmp_path / "d.json", dry_run=True, steps=compile_only)
    assert not r.deployed and head(prod) == first and r.line.startswith("Would deploy 1 change")
    assert not (tmp_path / "d.json").exists()
    assert deploy.deploy(prod, history=tmp_path / "d.json", steps=compile_only, python=Path(sys.executable)).deployed
    assert deploy.deploy(prod, history=tmp_path / "d.json", steps=compile_only).line.startswith("Nothing to deploy")


def test_a_tag_can_be_deployed_instead_of_origin_main(repos, tmp_path):
    main, prod, _ = repos
    tagged = land(main, "Release 1.1", {"a.txt": "1"})
    sh(main, "git", "tag", "v1.1")
    land(main, "After the release", {"b.txt": "2"})
    r = deploy.deploy(prod, "v1.1", history=tmp_path / "d.json", python=Path(sys.executable), steps=compile_only)
    assert head(prod) == tagged and r.changes == ["Release 1.1"]


def test_rollback_goes_back_one_deploy_at_a_time(repos, tmp_path):
    main, prod, first = repos
    history = tmp_path / "d.json"
    deploy.record(history, first, "", "install")
    land(main, "One", {"a.txt": "1"})
    second = head(main) if deploy.deploy(prod, history=history, python=Path(sys.executable),
                                         steps=compile_only).deployed else None
    land(main, "Two", {"b.txt": "2"})
    deploy.deploy(prod, history=history, python=Path(sys.executable), steps=compile_only)
    restarts = []
    r = deploy.rollback(prod, history=history, restart=lambda: restarts.append(1) or "")
    assert head(prod) == second and r.changes == ["Two"] and restarts == [1]
    deploy.rollback(prod, history=history)
    assert head(prod) == first
    with pytest.raises(deploy.DeployError, match="nothing to roll back to"):
        deploy.rollback(prod, history=history)


def test_the_history_keeps_the_last_few(tmp_path):
    history = tmp_path / "d.json"
    for i in range(deploy.KEPT + 5):
        deploy.record(history, f"c{i}", f"c{i - 1}", "deploy", now=datetime(2026, 1, 1, tzinfo=UTC))
    kept = deploy.read_history(history)
    assert len(kept) == deploy.KEPT and kept[-1]["commit"] == f"c{deploy.KEPT + 4}"
    assert deploy.rollback_target(kept, kept[-1]["commit"]) == deploy.KEPT - 2


def test_idle_reads_the_page_used_file_with_a_fake_clock(tmp_path):
    used = tmp_path / deploy.USED_FILE
    assert deploy.idle(used, 10, now=1_000_000) == (True, None)  # never used
    used.touch()
    os.utime(used, (1_000_000 - 5 * 60, 1_000_000 - 5 * 60))
    free, since = deploy.idle(used, 10, now=1_000_000)
    assert not free and round(since) == 5
    assert deploy.idle(used, 10, now=1_000_000 + 6 * 60)[0]


@pytest.fixture
def prod_env(repos, tmp_path, monkeypatch, watchlist):
    """cmd_deploy against the test repos: prod's Python is this one, the history is in tmp, the page's launchd job
    isn't loaded (nothing is restarted)."""
    main, prod, first = repos
    monkeypatch.setenv(deploy.PROD_ENV, str(prod))
    monkeypatch.setenv(deploy.STATE_ENV, str(tmp_path / "state" / "deploys.json"))
    monkeypatch.setattr(deploy, "python_of", lambda tree: Path(sys.executable))
    monkeypatch.setattr(deploy, "loaded", lambda label: False)
    monkeypatch.setattr(deploy, "gate_steps", compile_only)
    monkeypatch.setattr("jobwatch.service.installed_port", lambda: None)
    return SimpleNamespace(main=main, prod=prod, first=first, watchlist=watchlist)


def activity(watchlist) -> list[str]:
    from jobwatch import config

    store = Store(config.load(watchlist).state)
    try:
        return [a["text"] for a in store.activity(kind="deploy")]
    finally:
        store.close()


def run(*argv):
    args = cli.build_parser().parse_args(list(argv))
    return args.func(args)


def test_the_command_deploys_and_says_so_in_activity(prod_env, capsys):
    land(prod_env.main, "Add the Globex board", {"a.txt": "1"})
    run("-c", str(prod_env.watchlist), "deploy")
    out = capsys.readouterr().out
    assert out.startswith("Deployed prod: 1 change") and "isn't loaded, so nothing was restarted" in out
    assert activity(prod_env.watchlist) == ["Deployed prod: 1 change"]
    run("-c", str(prod_env.watchlist), "deploy", "--status")
    assert "up to date with origin/main" in capsys.readouterr().out


def test_if_idle_skips_while_the_page_is_in_use(prod_env, capsys, monkeypatch):
    from jobwatch import config

    land(prod_env.main, "Add the Globex board", {"a.txt": "1"})
    used = deploy.used_file(config.load(prod_env.watchlist).state)
    used.parent.mkdir(parents=True, exist_ok=True)
    used.touch()  # just now
    real = deploy.deploy
    monkeypatch.setattr(deploy, "deploy", lambda *a, **k: pytest.fail("deployed while the page was in use"))
    run("-c", str(prod_env.watchlist), "deploy", "--if-idle")
    assert capsys.readouterr().out.startswith("Deploy skipped: you are in the page")
    assert activity(prod_env.watchlist) == ["Deploy skipped: you are in the page"]
    old = time.time() - 11 * 60
    os.utime(used, (old, old))
    monkeypatch.setattr(deploy, "deploy", real)
    run("-c", str(prod_env.watchlist), "deploy", "--if-idle")
    assert capsys.readouterr().out.startswith("Deployed prod: 1 change")


def test_a_failed_gate_exits_non_zero_and_is_noted(prod_env, capsys):
    land(prod_env.main, "Break the page", {"jobwatch/broken.py": "def oops(:\n"})
    with pytest.raises(SystemExit, match="safety gate failed"):
        run("-c", str(prod_env.watchlist), "deploy")
    assert head(prod_env.prod) == prod_env.first
    assert activity(prod_env.watchlist) == ["Deploy stopped: the safety gate failed"]


# ---- the launchd jobs prod runs

def installed(tmp_path) -> dict[str, dict]:
    venv = str(tmp_path / "main" / ".venv" / "bin" / "python")
    base = [venv, "-m", "jobwatch.cli", "-c", "/home/pat/watch/jobwatch.yaml"]
    return {
        deploy.PROD_LABEL: {"Label": deploy.PROD_LABEL,
                            "ProgramArguments": [*base, "ui", "--no-browser", "--port", "8765"],
                            "KeepAlive": True, "EnvironmentVariables": {"PATH": "/opt/bin:/usr/bin"}},
        "io.github.jobwatch.backup": {"Label": "io.github.jobwatch.backup",
                                      "ProgramArguments": [*base, "backup", "--dest", "/backups/jobwatch"],
                                      "StartCalendarInterval": {"Hour": 9, "Minute": 30}},
        "io.github.jobwatch.other": {"Label": "io.github.jobwatch.other", "ProgramArguments": ["/bin/true"]},
    }


def test_prod_runs_the_installed_jobs_from_its_own_checkout(tmp_path):
    prod = tmp_path / "jobwatch-prod"
    jobs = deploy.prod_definitions(prod, Path("/home/pat/watch/jobwatch.yaml"), installed(tmp_path))
    assert set(jobs) == {deploy.PROD_LABEL, "io.github.jobwatch.backup", deploy.DEPLOY_LABEL}
    python = str(prod / ".venv" / "bin" / "python")
    ui = jobs[deploy.PROD_LABEL]
    assert ui["ProgramArguments"] == [python, "-m", "jobwatch.cli", "-c", "/home/pat/watch/jobwatch.yaml", "ui",
                                      "--prod", "--no-browser", "--port", "8765"]
    assert ui["KeepAlive"] and ui["WorkingDirectory"] == str(prod)
    assert ui["EnvironmentVariables"] == {"PATH": "/opt/bin:/usr/bin", deploy.PROD_ENV: str(prod)}
    backup = jobs["io.github.jobwatch.backup"]
    assert backup["ProgramArguments"][0] == python
    assert backup["ProgramArguments"][-2:] == ["--dest", "/backups/jobwatch"]
    assert backup["StartCalendarInterval"] == {"Hour": 9, "Minute": 30}
    daily = jobs[deploy.DEPLOY_LABEL]
    assert daily["ProgramArguments"][-2:] == ["deploy", "--if-idle"] and daily["ProgramArguments"][0] == python
    assert daily["StartCalendarInterval"] == {"Hour": 6, "Minute": 0}
    assert daily["EnvironmentVariables"][deploy.PROD_ENV] == str(prod)
    # made again from what it made: the same (an install run twice changes nothing)
    assert deploy.prod_definitions(prod, Path("/home/pat/watch/jobwatch.yaml"), jobs) == jobs


def test_without_an_installed_page_job_prod_makes_one(tmp_path):
    prod = tmp_path / "jobwatch-prod"
    jobs = deploy.prod_definitions(prod, Path("/home/pat/watch/jobwatch.yaml"), {})
    assert set(jobs) == {deploy.PROD_LABEL, deploy.DEPLOY_LABEL}
    assert jobs[deploy.PROD_LABEL]["ProgramArguments"][-5:] == ["ui", "--prod", "--no-browser", "--port", "8765"]


def test_install_stages_the_jobs_and_switch_needs_them(repos, tmp_path, monkeypatch):
    main, prod, first = repos
    import plistlib

    agents = tmp_path / "LaunchAgents"
    agents.mkdir()
    for label, d in installed(tmp_path).items():
        (agents / f"{label}.plist").write_bytes(plistlib.dumps(d))
    calls = []
    monkeypatch.setattr(deploy.shutil, "which", lambda name: "/usr/bin/uv" if name == "uv" else None)
    monkeypatch.setattr(deploy, "_run", lambda cmd, **kw: (calls.append(cmd) or
                                                           subprocess.run(cmd, capture_output=True, text=True))
                        if cmd[0] == "git" else subprocess.CompletedProcess(cmd, 0, "", ""))
    history = tmp_path / "state" / "deploys.json"
    with pytest.raises(deploy.DeployError, match="nothing staged"):
        deploy.switch(history, agents)
    staged = deploy.install(prod, Path("/home/pat/watch/jobwatch.yaml"), history=history, repo=main, agents=agents,
                            say=lambda s: None)
    assert sorted(p.name for p in staged) == sorted(f"{label}.plist" for label in
                                                    (deploy.PROD_LABEL, "io.github.jobwatch.backup",
                                                     deploy.DEPLOY_LABEL))
    assert all(p.parent == history.parent / "launchd" for p in staged)
    assert plistlib.loads((agents / f"{deploy.PROD_LABEL}.plist").read_bytes())["ProgramArguments"][0] != \
        str(prod / ".venv" / "bin" / "python")  # nothing that runs was changed
    assert [d["commit"] for d in deploy.read_history(history)] == [first]
    text = cli._switch_steps(staged)
    assert "jobwatch deploy --switch" in text and text.rstrip().splitlines()[-1].count(deploy.PROD_LABEL) == 2
