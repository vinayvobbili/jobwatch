"""Open a file in this computer's default text editor (Settings' pencil beside the watchlist path, POST
/api/watchlist/open). Argument lists only, never a shell string; the caller gives the path, never the request."""

import os
import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path


class EditorError(Exception):
    """Plain words for the page: why the file did not open."""


def command(path: Path, platform: str) -> list[str] | None:
    """The opener for this platform: `open -t` (the default text editor) on a Mac, `xdg-open` on Linux; none on
    Windows, which asks the system for the file's own association (see open_file)."""
    if platform == "darwin":
        return ["open", "-t", str(path)]
    if platform.startswith("linux"):
        return ["xdg-open", str(path)]
    return None


def _launch(cmd: list[str]) -> None:
    """Start it and give it a moment: a program that fails says so at once; one still running has opened the file."""
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
    except OSError as e:
        raise EditorError(f"Could not start {cmd[0]}: {e.strerror or e}") from e
    try:
        code = proc.wait(timeout=4)
    except subprocess.TimeoutExpired:
        return
    if code:
        raise EditorError(f"{cmd[0]} could not open the file (it exited with {code}).")


def open_file(path: Path, *, platform: str = sys.platform, runner: Callable[[list[str]], None] = _launch,
              startfile: Callable[[str], None] | None = None) -> None:
    """Open `path` in the default text editor, or raise EditorError. Windows: the file's association first, then
    notepad.exe when it has none."""
    if fake := os.environ.get("JOBWATCH_EDITOR_CMD"):  # for tests only: a harmless stand-in for the editor
        return runner([*shlex.split(fake), str(path)])
    cmd = command(path, platform)
    if cmd:
        return runner(cmd)
    if platform != "win32":
        raise EditorError("This computer has no known way to open a file in an editor from here.")
    start = startfile or getattr(os, "startfile", None)
    try:
        if start is None:
            raise OSError("no startfile")
        start(str(path))
    except OSError:
        runner(["notepad.exe", str(path)])
