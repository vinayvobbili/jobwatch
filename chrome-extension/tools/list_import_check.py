"""See the side panel read a list into a real jobwatch whose board lookups are slow, on made-up data.

    python chrome-extension/tools/list_import_check.py OUT_DIR [--delay SECONDS]

Starts `jobwatch ui` on a free port with a throwaway watchlist and database (never yours), makes each company's board
lookup take --delay seconds (and find none: nothing goes to the network), loads the extension in its own Chromium,
presses Read the jobs on this list on the demo Ladders list, reloads the panel while jobwatch is still on it, and
waits for the result. Writes screenshots of both (light and dark) to OUT_DIR and prints the runs jobwatch kept.
Needs jobwatch installed with Playwright (the dev extra).
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import harness

TOKEN = "list-import-check"
LIST = ("www.theladders.com", "/recommended")


def shoot(panel, out: Path, name: str):
    for theme in ("light", "dark"):
        panel.emulate_media(color_scheme=theme)
        panel.wait_for_timeout(700)
        panel.screenshot(path=str(out / f"{name}-{theme}.png"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--delay", type=float, default=20, help="seconds each company's board lookup takes (default 20)")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    from jobwatch import config, joblist, sources, web

    def slow(*a, **kw):
        time.sleep(args.delay)
        return []
    sources.probe = slow
    with tempfile.TemporaryDirectory() as tmp:
        watchlist = Path(tmp) / "jobwatch.yaml"
        watchlist.write_text("companies:\n  - greenhouse:umbrellaexample\nstate: state.db\ncache: cache\n"
                             "fetch_every: off\n")
        server = web.serve(watchlist, port=0, open_browser=False, token=TOKEN, background=False)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw, harness.demo_stack(pw, fast_lists=True) as stack:
                harness.pair(stack, f"http://127.0.0.1:{server.server_address[1]}", server.app.ext_token())
                url = stack.url(*LIST)
                stack.context.new_page().goto(url)
                panel = harness.side_panel(stack, url)
                panel.set_viewport_size({"width": 400, "height": 760})
                panel.click("#lead-go")
                panel.wait_for_selector("#progress:has-text('boards')", timeout=60000)
                shoot(panel, args.out, "following")
                panel.reload()
                panel.wait_for_selector("#progress:has-text('boards')", timeout=30000)
                print("reopened panel follows it:", panel.inner_text("#elapsed"), panel.inner_text("#progress"))
                panel.wait_for_selector(".row .badge", state="attached", timeout=int(args.delay * 20000) + 60000)
                shoot(panel, args.out, "imported")
                print("panel:", " | ".join(panel.inner_text("#view").split("\n")[:4]))
            print(joblist.history_text(joblist.history(config.load(watchlist))))
        finally:
            server.shutdown()
            server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
