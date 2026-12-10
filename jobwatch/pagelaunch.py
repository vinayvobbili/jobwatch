"""Opening the page from a chat: what the MCP server's open_page tool does, so someone who installed only the Claude
Desktop extension gets the page in their browser with no terminal at any step.

The page runs in a child process of the MCP server, not inside it. The server's stdout is the chat's channel, and a
line the page's background work printed there would break it; a fault in the page also leaves the chat's tools
alone. The child's stdin is a pipe from the server, its lifeline (`jobwatch ui --lifeline`): when the server ends for
any reason (Claude Desktop quits, the extension is updated, switched off or removed, the server is killed), the pipe
closes and the page stops. So a page never outlives the extension that started it, and an update never leaves the
old version's page running.

Before starting one, the ports from first_port() up are looked at: a jobwatch page there over the same watchlist is
opened as it is (the person's own `jobwatch ui`, or the login item); a page over another watchlist (a developer's, a
demo) or anything else listening is left alone, and the next port is tried. The page listens on 127.0.0.1 only, with
the same token and Host checks as `jobwatch ui`: nothing here can put it on the network."""

from __future__ import annotations

import http.client
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import APP_HOST

PORT = 8765          # the first port tried, `jobwatch ui`'s own; JOBWATCH_PAGE_PORT moves it (tests, trying it out)
PORTS_TRIED = 10     # how many ports from there
START_WAIT = 60.0    # seconds a new page has to answer: its first start imports and builds the store's indexes
_TOKEN = re.compile(r'const TOKEN = "([^"]+)"')


def first_port() -> int:
    try:
        return int(os.environ.get("JOBWATCH_PAGE_PORT") or PORT)
    except ValueError:
        return PORT


def url(port: int) -> str:
    return f"http://{APP_HOST}:{port}/"


def log_path() -> Path:
    """Where the page started from a chat writes its log (the same folder a removal is told to delete)."""
    return Path.home() / ".cache" / "jobwatch" / "page.log"


def _get(port: int, path: str, token: str = "") -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", path, headers={"Host": f"{APP_HOST}:{port}", "X-Jobwatch-Token": token})
        r = conn.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
    finally:
        conn.close()


def _same(a: str | Path, b: str | Path) -> bool:
    return Path(a).expanduser().resolve() == Path(b).expanduser().resolve()


def look(port: int, watchlist: Path) -> str:
    """What is on this port: "free", "same" (a jobwatch page over this watchlist), "other_jobwatch" (a jobwatch page
    over another one) or "busy" (something else, or a page that doesn't answer as one)."""
    try:
        status, headers, body = _get(port, "/")
    except (OSError, http.client.HTTPException):
        return "free" if _bindable(port) else "busy"
    if not headers.get("server", "").startswith("jobwatch/"):
        return "busy"
    if status != 200 or not (m := _TOKEN.search(body.decode("utf-8", "replace"))):
        return "busy"
    try:
        status, _, body = _get(port, "/api/settings", m.group(1))
        path = json.loads(body).get("path") if status == 200 else None
    except (OSError, http.client.HTTPException, ValueError):
        return "busy"
    return "same" if path and _same(path, watchlist) else "other_jobwatch"


def _bindable(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if os.name != "nt":  # as the page binds (a port just left waits out TIME_WAIT); on Windows it'd steal one
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def open_browser(address: str) -> bool:
    """Open the address in the default browser. Never through `webbrowser`, whose helpers can print to stdout: in
    the MCP server that is the chat's channel. JOBWATCH_NO_BROWSER set: none is opened (a trial install, CI)."""
    if os.environ.get("JOBWATCH_NO_BROWSER"):
        return False
    quiet ={"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        if sys.platform == "darwin":
            return subprocess.run(["open", address], timeout=15, **quiet).returncode == 0
        if os.name == "nt":
            os.startfile(address)  # the default browser, for an http address
            return True
        subprocess.Popen(["xdg-open", address], start_new_session=True, **quiet)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


SKIPPED = {"other_jobwatch": "another jobwatch page, over a different watchlist: left as it is",
           "busy": "taken by another program"}


class Launcher:
    """The page this process started (at most one), and the lookup and start around it."""

    def __init__(self, opener=open_browser):
        self.opener = opener
        self.proc: subprocess.Popen | None = None
        self.port: int | None = None
        self._lock = threading.Lock()

    def open(self, watchlist: Path) -> dict:
        with self._lock:
            found = self._find(watchlist)
            if "error" in found:
                return found
            address = url(found["port"])
            opened = self.opener(address)
            return {**found, "url": address, "opened": opened,
                    **({} if opened else {"note": "No browser could be opened here: give the person the link."})}

    def _find(self, watchlist: Path) -> dict:
        if self.proc and self.proc.poll() is None and self.port and look(self.port, watchlist) == "same":
            return {"port": self.port, "started": False, "running": "started earlier from this chat"}
        skipped = []
        for port in range(first_port(), first_port() + PORTS_TRIED):
            seen = look(port, watchlist)
            if seen == "same":
                return {"port": port, "started": False, "running": "already running over this watchlist",
                        **({"skipped": skipped} if skipped else {})}
            if seen == "free":
                return self._start(port, watchlist, skipped)
            skipped.append({"port": port, "why": SKIPPED[seen]})
        return {"error": f"no free port between {first_port()} and {first_port() + PORTS_TRIED - 1}",
                "skipped": skipped}

    def stop(self):
        """End the page this process started (its lifeline closes): for tests; a real one ends with the server."""
        if self.proc and self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = self.port = None

    def _start(self, port: int, watchlist: Path, skipped: list[dict]) -> dict:
        self.stop()
        log = log_path()
        log.parent.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, "-m", "jobwatch.cli", "-c", str(watchlist), "ui", "--no-browser", "--port", str(port),
               "--lifeline"]
        with open(log, "w", encoding="utf-8") as out:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT,
                                         env={**os.environ, "PYTHONUNBUFFERED": "1"},
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.port = port
        until = time.monotonic() + START_WAIT
        while time.monotonic() < until:
            if self.proc.poll() is not None:
                return {"error": f"the page stopped as it started: {_tail(log)}", "log": str(log)}
            if look(port, watchlist) == "same":
                return {"port": port, "started": True, "running": "started now; it stops when Claude does",
                        **({"skipped": skipped} if skipped else {})}
            time.sleep(0.2)
        self.stop()
        return {"error": f"the page didn't answer within {START_WAIT:.0f} seconds", "log": str(log)}


def _tail(log: Path, lines: int = 3) -> str:
    try:
        return " | ".join(log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-lines:]) or "no log"
    except OSError:
        return "no log"
