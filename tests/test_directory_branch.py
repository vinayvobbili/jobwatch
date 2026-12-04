"""scripts/directory-branch waits for PyPI's index to show a release before it locks the plugin: run for real in a
throwaway repository with a local remote, and a stand-in `uv` that can't find the version until its Nth try."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="needs bash")

FAKE_UV = """#!/usr/bin/env bash
echo "$*" >> "$UV_CALLS"
if (( $(wc -l < "$UV_CALLS") < UV_SUCCEEDS_ON )); then echo "there is no version" >&2; exit 1; fi
echo "version = 1" > uv.lock
"""


def release(tmp_path: Path, succeeds_on: int, wait: int, *options: str):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}  # a hook's GIT_DIR must not leak in
    env |= {"GIT_AUTHOR_NAME": "Sam Ortiz", "GIT_AUTHOR_EMAIL": "sam@example.com",
            "GIT_COMMITTER_NAME": "Sam Ortiz", "GIT_COMMITTER_EMAIL": "sam@example.com",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def git(*args: str, cwd: Path) -> str:
        return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout

    repo, remote, tools = tmp_path / "repo", tmp_path / "remote.git", tmp_path / "tools"
    for folder in (repo / "scripts", repo / "plugin", tools):
        folder.mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "directory-branch", repo / "scripts")
    (repo / "scripts" / "skill_plugin.py").write_text(
        "import pathlib, sys\nout = pathlib.Path(sys.argv[3])\nout.mkdir()\n(out / 'README.md').write_text('x\\n')\n")
    (repo / "plugin" / "pyproject.toml").write_text('[project]\nname = "initech-plugin"\n')
    (tools / "uv").write_text(FAKE_UV)
    (tools / "uv").chmod(0o755)
    git("init", "--quiet", "--bare", str(remote), cwd=tmp_path)
    git("init", "--quiet", cwd=repo)
    git("add", "scripts", "plugin", cwd=repo)
    git("commit", "--quiet", "-m", "release", cwd=repo)
    git("remote", "add", "origin", str(remote), cwd=repo)

    calls = tmp_path / "uv-calls"
    env |= {"PATH": f"{tools}{os.pathsep}{env['PATH']}", "UV_CALLS": str(calls), "UV_SUCCEEDS_ON": str(succeeds_on),
            "DIRECTORY_WAIT": str(wait), "DIRECTORY_PAUSE": "0"}
    done = subprocess.run([str(repo / "scripts" / "directory-branch"), *options], env=env, capture_output=True,
                          text=True, timeout=60)
    return done, calls.read_text().splitlines(), git("for-each-ref", "--format=%(refname)", cwd=remote)


def test_it_retries_past_an_index_that_lacks_the_release_then_moves_the_branch(tmp_path):
    done, calls, refs = release(tmp_path, succeeds_on=8, wait=50)
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(calls) == 8 and all("--refresh" in call for call in calls)  # never uv's cached index page
    assert "refs/heads/directory" in refs


def test_no_push_prepares_the_commit_locally_and_prints_the_push(tmp_path):
    done, _, refs = release(tmp_path, 1, 50, "--no-push")
    assert done.returncode == 0, done.stdout + done.stderr
    assert refs == ""  # nothing reached the remote
    built = subprocess.run(["git", "--git-dir", str(tmp_path / "repo" / ".git"), "rev-parse", "directory-next"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert f"prepared {built} on directory-next" in done.stdout
    assert f"origin {built}:refs/heads/directory" in done.stdout and "--force-with-lease" in done.stdout


def test_it_gives_up_after_the_wait_and_leaves_the_branch_alone(tmp_path):
    done, calls, refs = release(tmp_path, succeeds_on=10**9, wait=1)
    assert done.returncode == 1 and "still can't be locked after 1 seconds" in done.stderr
    assert calls and "refs/heads/directory" not in refs
