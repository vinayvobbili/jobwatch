"""The real page's side of "Try it with sample data": start the demo page as a program of its own, on a port of its own,
and say where it is. The demo shares nothing with this page: another process, another folder, another address (so the
browser's saved settings are apart too). It stops when this page does (--lifeline), and its "Exit demo" comes back here.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from .. import APP_HOST, DEV_HOST
from ..store import PROD_STATE_ENV
from . import DEMO_PORT

START_WITHIN = 40  # seconds the demo page has to answer before this gives up

_child: subprocess.Popen | None = None
_port = 0


def free_port() -> int:
    """DEMO_PORT when it is free, so the address is the same each time; else any free port."""
    for want in (DEMO_PORT, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", want))
            except OSError:
                continue
            return s.getsockname()[1]
    raise OSError("no free port for the demo")


def command(port: int, return_to: str) -> list[str]:
    return [sys.executable, "-m", "jobwatch", "ui", "--demo", "--port", str(port), "--no-browser", "--lifeline",
            "--return-to", return_to]


def environment(real_state: Path | None) -> dict:
    """The demo's environment: this one, told which store is the real one (so the demo never opens it) and with no
    watchlist or cache of ours to fall back on."""
    env = {k: v for k, v in os.environ.items() if k not in ("JOBWATCH_CONFIG", "JOBWATCH_CACHE")}
    if real_state:
        env[PROD_STATE_ENV] = str(real_state.parent)
    return env


def start(app) -> dict:
    """Start the demo for this page (or find the one already running): {url}."""
    global _child, _port
    from ..cli import ui_running

    if _child is not None and _child.poll() is None and ui_running(_port):
        return {"url": f"http://{APP_HOST}:{_port}/"}
    host = DEV_HOST if app.role == "dev" else APP_HOST
    try:
        real = app._state()
    except Exception:  # a watchlist that can't be read: the default store is the real one
        real = None
    _port = free_port()
    _child = subprocess.Popen(command(_port, f"http://{host}:{app.port}/"), stdin=subprocess.PIPE,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment(real))
    deadline = time.monotonic() + START_WITHIN
    while time.monotonic() < deadline:
        if _child.poll() is not None:
            raise RuntimeError("the sample data page didn't start")
        if ui_running(_port):
            return {"url": f"http://{APP_HOST}:{_port}/"}
        time.sleep(0.25)
    _child.terminate()
    raise RuntimeError("the sample data page took too long to start")
