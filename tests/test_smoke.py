"""The pre-push smoke check: what a broken import, a command that no longer starts, or a package that no longer builds
would break first. The full suite runs in CI (scripts/check --full runs it locally); tests/conftest.py (SMOKE) lists
what earns the `smoke` marker, this file included."""

from __future__ import annotations

import argparse
import importlib
import pkgutil
import subprocess
import sys

import pytest

import jobwatch
from jobwatch import cli


def module_names() -> list[str]:
    return sorted(m.name for m in pkgutil.walk_packages(jobwatch.__path__, "jobwatch."))


def command_names() -> list[str]:
    for action in cli.build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            return sorted(action.choices)
    return []


def test_every_smoke_entry_names_a_test_that_exists():
    """A renamed or removed test would otherwise drop out of the push check without a word."""
    from pathlib import Path

    from .conftest import SMOKE

    root = Path(__file__).parents[1]
    for key in SMOKE:
        path, _, test = key.partition("::")
        assert (root / path).is_file(), key
        assert not test or f"def {test}(" in (root / path).read_text(encoding="utf-8"), key


@pytest.mark.parametrize("name", module_names())
def test_every_module_imports(name):
    importlib.import_module(name)


def test_the_commands_were_found():
    assert {"run", "digest", "ui", "deploy", "mcp"} <= set(command_names())


@pytest.mark.parametrize("command", command_names())
def test_every_command_describes_itself(command, capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.build_parser().parse_args([command, "--help"])
    assert stopped.value.code == 0 and capsys.readouterr().out.startswith("usage: jobwatch")  # aliases too


@pytest.mark.parametrize("flag", ["--version", "--help"])
def test_the_installed_entry_point_starts(flag, tmp_path):
    """A fresh interpreter, as a user runs it: no test fixture has imported anything for it."""
    r = subprocess.run([sys.executable, "-m", "jobwatch", flag], cwd=tmp_path, capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0 and "jobwatch" in r.stdout, r.stderr
