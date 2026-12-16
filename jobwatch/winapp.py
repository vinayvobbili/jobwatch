"""What the Windows app (the Microsoft Store package and the downloadable installer) runs: jobwatch.exe and
jobwatch-background.exe start `pythonw -m jobwatch.winapp open|background` from the app's own Python.

open (the Start menu icon): a page already running gets a browser tab; otherwise this process becomes the page and
opens the tab, as bare `jobwatch` does. background (the app's startup task, at sign-in): starts the page with no
tab, so the scheduled checks run; it does nothing when a page already answers.

The app's files are read-only (WindowsApps, or Program Files' like folder); the person's data stays where every
jobwatch keeps it (~/.config/jobwatch, ~/.local/share/jobwatch), outside the package, so removing the app keeps
it. pythonw has no console: what the page prints goes to %LOCALAPPDATA%\\jobwatch\\app.log (which the Store's
package keeps in its own folder and removes with the app).
"""

from __future__ import annotations

import os
import sys
import time
import webbrowser
from pathlib import Path

MODES = ("open", "background")
PORT = 8765
RACE_WAIT = 10.0  # seconds a second launch waits for a page another launch is starting


def log_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "jobwatch" / "app.log"


def _url(port: int) -> str:
    from . import APP_HOST

    return f"http://{APP_HOST}:{port}/"


def _wait_running(port: int, seconds: float, running) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if running(port):
            return True
        time.sleep(0.5)
    return running(port)


def run(mode: str, port: int = PORT, log: Path | None = None, running=None, serve=None, browse=None) -> str:
    """Open or start the page; returns what it did ("tab", "served", "already running"). The last three
    arguments stand in for the real probe, server and browser in tests."""
    from . import cli

    running = running or cli.ui_running
    serve = serve or cli.cmd_ui
    browse = browse or webbrowser.open
    if mode not in MODES:
        raise SystemExit(f"jobwatch.winapp: mode is one of {', '.join(MODES)}, not {mode!r}")
    if running(port):
        if mode == "open":
            browse(_url(port))
            return "tab"
        return "already running"
    argv = ["ui", "--port", str(port), "--log", str(log or log_path())]
    if mode == "background":
        argv.append("--no-browser")
    args = cli.build_parser().parse_args(argv)
    try:
        serve(args)
    except OSError:
        # the startup task and a click at the same moment: the one that lost the port opens the other's page
        if not _wait_running(port, RACE_WAIT, running):
            raise
        if mode == "open":
            browse(_url(port))
            return "tab"
        return "already running"
    return "served"


def main(argv: list[str] | None = None):
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv else "open"
    log = log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or sys.stderr is None:  # pythonw: anything said before the page's own log goes here too
        sys.stdout = sys.stderr = open(log, "a", buffering=1, encoding="utf-8", errors="replace")
    from .tls import use_system_trust

    use_system_trust()
    run(mode, log=log)


if __name__ == "__main__":
    main()
