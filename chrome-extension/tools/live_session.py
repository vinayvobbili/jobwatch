"""A live form check's long-lived parts: a private jobwatch dev page on a copy of your data, and a Chrome window with
the unpacked extension in a profile kept between runs (so you sign in to an employer's site once).

Everything lives in one private folder outside the repo, HOME (~/.local/share/jobwatch-live-form, or
$JOBWATCH_LIVE_HOME):

- dev/            the dev page's copy of your data (`jobwatch dev --copy-only` with JOBWATCH_DEV_HOME pointed here), so
                  test fills and learned answers never touch your real store or the page you use (8765)
- chrome-profile/ the Chrome profile: an employer site's sign-in stays here, nowhere else
- extension/      the extension as it is in this checkout (copied again by `refresh`), at a fixed path so its id and its
                  settings stay the same from run to run
- session.json    the PIDs and ports of what `start` started; `stop` ends those processes by PID and nothing else

live_form.py is the command; this module only starts, finds and stops.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

import harness
import real_chrome

REPO = Path(__file__).resolve().parents[2]
DEV_PORT = 8899  # beside the shared dev page (8888) and prod (8765)
WINDOW = (1500, 1000)


def home() -> Path:
    return Path(os.environ.get("JOBWATCH_LIVE_HOME") or Path.home() / ".local" / "share" / "jobwatch-live-form")


@dataclass
class Session:
    chrome_pid: int
    devtools_port: int
    dev_pid: int
    dev_port: int
    extension_id: str = ""

    @property
    def server(self) -> str:
        return f"http://127.0.0.1:{self.dev_port}"


def load() -> Session | None:
    try:
        return Session(**json.loads((home() / "session.json").read_text()))
    except (OSError, ValueError, TypeError):
        return None


def save(s: Session) -> None:
    home().mkdir(parents=True, exist_ok=True)
    (home() / "session.json").write_text(json.dumps(asdict(s), indent=2) + "\n")


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


# ---- the dev page on a private copy of the data

def _dev_env() -> dict:
    env = {**os.environ, "JOBWATCH_DEV_HOME": str(home() / "dev"), "PYTHONPATH": str(REPO), "PYTHONUNBUFFERED": "1"}
    return env


def dev_python() -> str:
    own = REPO / ".venv" / "bin" / "python"
    return str(own if own.exists() else sys.executable)


def copy_data(say=print) -> None:
    """Copy the real store and watchlist into dev/ (read only on the real side)."""
    subprocess.run([dev_python(), "-m", "jobwatch.cli", "dev", "--copy-only"], env=_dev_env(), cwd=REPO, check=True)
    say(f"copied your data into {home() / 'dev'}")


def dev_token() -> str:
    """The dev copy's own extension token (made on first use). Returned, never printed."""
    sys.path.insert(0, str(REPO))
    from jobwatch import autofill, devmode

    snap = devmode.load_snapshot(home() / "dev")
    return autofill.token(snap.state)


def answering(url: str, timeout: float = 2) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except urllib.error.HTTPError:  # it answered (401 without a token)
        return True
    except OSError:
        return False


def start_dev(port: int = DEV_PORT, online: bool = False) -> int:
    """The dev page on dev/'s copy, in its own process (not the shared launchd dev job). Its PID."""
    if not (home() / "dev" / "snapshot.json").exists():
        copy_data()
    dev_token()  # made before the page starts, so both read the same file
    log = open(home() / "dev.log", "ab")  # the child keeps it
    args = [dev_python(), "-m", "jobwatch.cli", "dev", "--serve", "--port", str(port)]
    args += ["--online"] if online else []
    proc = subprocess.Popen(args, env=_dev_env(), cwd=REPO, stdout=log, stderr=log, start_new_session=True)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"the dev page stopped at start: see {home() / 'dev.log'}")
        if answering(f"http://127.0.0.1:{port}/ext/ping"):
            return proc.pid
        time.sleep(0.5)
    raise RuntimeError(f"the dev page never answered on port {port}: see {home() / 'dev.log'}")


# ---- Chrome with the extension, in the kept profile

def copy_extension() -> Path:
    """This checkout's extension into extension/ (replacing the last copy), host access as harness gives it."""
    ext = home() / "extension"
    shutil.rmtree(ext, ignore_errors=True)
    return harness.copy_extension(ext, map_hosts=False)


def start_chrome(url: str) -> tuple[int, int]:
    """Chrome in the kept profile, with the extension, showing `url`. (pid, DevTools port)."""
    from playwright.sync_api import sync_playwright

    profile = home() / "chrome-profile"
    (profile / "Default").mkdir(parents=True, exist_ok=True)
    prefs = profile / "Default" / "Preferences"
    if not prefs.exists():
        prefs.write_text(json.dumps(real_chrome.preferences(panel_width=520)))
    with contextlib.suppress(FileNotFoundError):
        (profile / "DevToolsActivePort").unlink()
    ext = copy_extension()
    args = real_chrome.chrome_args(profile, ext, headless=False, window=WINDOW, hosts=[])
    with sync_playwright() as p:
        binary = p.chromium.executable_path
    proc = subprocess.Popen([binary, *args, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    return proc.pid, real_chrome.devtools_port(profile, proc)


def stop_pid(pid: int) -> bool:
    """End a process this module started, by its PID. Whether it was running."""
    if not pid or not alive(pid):
        return False
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 10
    while alive(pid) and time.monotonic() < deadline:
        time.sleep(0.2)
    if alive(pid):
        os.kill(pid, signal.SIGKILL)
    return True
