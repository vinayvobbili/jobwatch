"""The docs picture of two job lists imported at once: two browser half windows side by side, each with a made-up
list of jobs on the left and jobwatch's side panel on the right. The left panel is mid-run, the right one is waiting
for the other list to finish going in.

    python chrome-extension/tools/two_lists.py -o docs/guide/images/two-lists.png

Runs the demo stack (see harness.py). Each panel is the real one, pressed to read a list and following it; the fake
jobwatch says what stage each run is at. The two panels are put on demo/two-windows.html, beside made-up list pages.
Nothing real is shown.
"""

from __future__ import annotations

import argparse
import base64
from pathlib import Path

import harness

PANEL = (340, 560)
LISTS = ("/jobs/collections/recommended", "/jobs/collections/search")
# what the fake jobwatch says each run is doing: one checking the jobs, one waiting for the first to finish
STAGES = {"run1": {"stage": "jobs", "done": 82, "total": 250}, "run2": {"stage": "waiting", "done": 0, "total": 0}}


def capture(out: Path, headless: bool = True, playwright=None) -> Path:
    """Write the picture to `out` (a PNG); returns it."""
    if playwright is None:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            return capture(out, headless, pw)
    out.parent.mkdir(parents=True, exist_ok=True)
    with harness.demo_stack(playwright, headless) as stack:
        stack.server.features = ["posting", "import-list", "list-ladders"]
        stack.server.import_stages = STAGES
        shots = []
        for path in LISTS:
            url = stack.url("www.linkedin.com", path)
            stack.context.new_page().goto(url)
            panel = harness.side_panel(stack, url)
            panel.set_viewport_size({"width": PANEL[0], "height": PANEL[1]})
            panel.click("#lead-go")
            panel.wait_for_selector(".importbar", timeout=60000)
            panel.wait_for_function("() => !/Reading the list/.test(document.body.innerText)", timeout=60000)
            shots.append(panel)
        harness.wait_until(lambda: "82 of 250" in shots[0].inner_text("#progress"), 20, "the first run")
        harness.wait_until(lambda: "Waiting to start" in shots[1].inner_text("#progress"), 20, "the second run")
        shots[0].wait_for_timeout(5000)  # the elapsed counter reads a few seconds
        images = [base64.b64encode(p.screenshot()).decode() for p in shots]
        board = stack.context.new_page()
        board.set_viewport_size({"width": 1480, "height": 640})
        board.goto(f"http://127.0.0.1:{stack.site_port}/two-windows.html")
        board.evaluate("(imgs) => document.querySelectorAll('img.panel')"
                       ".forEach((el, i) => { el.src = 'data:image/png;base64,' + imgs[i]; })", images)
        board.wait_for_function("() => [...document.images].every((i) => i.complete && i.naturalWidth)")
        board.screenshot(path=str(out))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-o", "--out", type=Path, default=Path("two-lists.png"))
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    print(capture(args.out, headless=not args.headed))


if __name__ == "__main__":
    main()
