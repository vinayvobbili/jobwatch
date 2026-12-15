"""The demo page: `jobwatch ui --demo`, or the page the first run's "Try it with sample data" starts (launch.py).

`make()` seeds a throwaway folder (seed.py: made-up jobs, applications, rounds, comps, stories and prep) and returns its
watchlist; `run()` serves it with guard.py's guards on, until Ctrl+C, a closed terminal, the page that started it
ending, or "Exit demo" on the page (`leave`), then removes the folder. Nothing in it reads or writes your own watchlist,
store or cache.
"""

from __future__ import annotations

import shutil
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from .. import APP_HOST, DEMO_MARK
from . import DEMO_PORT, guard, seed

PREFIX = "jobwatch-demo-"


@dataclass
class Demo:
    """What a demo page knows about itself (App.demo): where it goes back to, its folder, and how to stop."""
    folder: Path
    return_to: str = ""
    server: object = None


def make(parent: Path | None = None) -> Path:
    """A new demo folder under `parent` (the system's temporary folder by default), seeded; its watchlist."""
    folder = Path(tempfile.mkdtemp(prefix=PREFIX, dir=parent))
    cfg = seed.seed(folder / "demo", more=True, insights=True)
    text = cfg.read_text(encoding="utf-8")
    # the theme follows the computer, as a new page's does
    cfg.write_text(text.replace("theme: light", "theme: system"), encoding="utf-8")
    return cfg


def remove(cfg: Path):
    """The folder `make` made for this watchlist, gone. Only a folder with the demo mark, in a demo's own."""
    demo = cfg.parent
    root = demo.parent
    if (demo / DEMO_MARK).is_file() and root.name.startswith(PREFIX):
        shutil.rmtree(root, ignore_errors=True)


def real_page_url() -> str:
    """The address of the page you use, when one is running on this computer ("" when none is)."""
    from .. import service
    from ..cli import ui_running

    for port in dict.fromkeys((service.installed_port(), 8765)):
        if port and ui_running(port):
            return f"http://{APP_HOST}:{port}/"
    return ""


def leave(app) -> dict:
    """"Exit demo": where the page goes (the real page, when it is known or running), and the demo ends a moment
    after this answers."""
    demo = app.demo
    url = demo.return_to or real_page_url()
    if demo.server is not None:
        threading.Timer(0.6, demo.server.shutdown).start()
    return {"url": url}


def run(args):
    """`jobwatch ui --demo`: serve the demo until it is stopped, then clear it away."""
    from ..web import serve

    cfg = make()
    server = None
    try:
        # `ui`'s own default port is the page you use: the demo never takes it
        port = DEMO_PORT if args.port == 8765 else args.port
        try:
            server = serve(cfg, port=port, open_browser=False, background=False)
        except OSError:  # the demo's usual port is taken: any free one
            server = serve(cfg, port=0, open_browser=False, background=False)
        guard.apply(cfg.parent, server.server_address[1])
        server.app.demo = Demo(cfg.parent, getattr(args, "return_to", "") or "", server)
        url = f"http://{APP_HOST}:{server.server_address[1]}/"
        print(f"jobwatch is showing sample data at {url}  (made-up jobs; nothing here touches your own data). "
              "Press Ctrl+C to stop.", flush=True)
        if not args.no_browser:
            import webbrowser

            threading.Timer(0.3, webbrowser.open, (url,)).start()
        if getattr(args, "lifeline", False):
            from ..cli import _on_lifeline_end

            threading.Thread(target=_on_lifeline_end, args=(server,), name="jobwatch-lifeline", daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    finally:
        if server:
            server.server_close()
        remove(cfg)
