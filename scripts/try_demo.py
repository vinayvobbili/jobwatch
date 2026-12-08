"""The "try jobwatch in your browser" page (site/try/): build it from the extension's own scripts, check it, serve it.

The page runs the extension's real form code (chrome-extension/logic.js and page.js) and Pip (pip.js, pip.css) on two
made-up application forms, with canned answers in place of a jobwatch server. Those files are copied into
site/try/ext/ by `build`, so the demo never drifts from the extension; tests/test_try_demo.py fails when a copy is
stale. Everything runs in the visitor's tab: no requests, no storage.

Usage:
  try_demo.py build            copy the extension's scripts into site/try/ext/
  try_demo.py check            exit 1 when a copy in site/try/ext/ differs from its source
  try_demo.py serve [--port N] serve site/ as GitHub Pages would, at http://jobwatch-try.localhost:N/ (default 8791),
                               the bare address opening the demo
  try_demo.py shots OUT        walk the tour in Chromium, light and dark, and save a screenshot of each step in OUT
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "chrome-extension"
SITE = ROOT / "site" / "try"
COPIED = ("logic.js", "page.js", "pip.js", "pip.css", "style.css")
HOST = "jobwatch-try.localhost"


def header(name: str) -> str:
    """The line each copy starts with, in the file's own comment style."""
    words = f"Copied from chrome-extension/{name} by scripts/try_demo.py build: don't edit here."
    return f"/* {words} */\n"


def expected(ext: Path = EXT) -> dict[str, str]:
    """Each copy's name and the text it should hold."""
    return {name: header(name) + (ext / name).read_text(encoding="utf-8") for name in COPIED}


def build(ext: Path = EXT, out: Path = SITE / "ext") -> list[str]:
    """Write the copies; the names of the ones that changed."""
    out.mkdir(parents=True, exist_ok=True)
    changed = []
    for name, text in expected(ext).items():
        target = out / name
        if not target.exists() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8")
            changed.append(name)
    return changed


def stale(ext: Path = EXT, out: Path = SITE / "ext") -> list[str]:
    """The copies missing or differing from their source."""
    return [name for name, text in expected(ext).items()
            if not (out / name).exists() or (out / name).read_text(encoding="utf-8") != text]


class Quiet(SimpleHTTPRequestHandler):
    """Serves site/ as GitHub Pages would (so the page's links to ../ work), the bare address going to the demo, with
    no caching (an edit shows on reload) and no request log."""

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send_response(302)
            self.send_header("Location", "/try/")
            self.end_headers()
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


def server(port: int = 0, folder: Path = SITE.parent) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(folder)))


def serve(port: int) -> None:
    s = server(port)
    print(f"Serving the demo at http://{HOST}:{port}/ (Ctrl-C stops it)", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


@contextlib.contextmanager
def serving():
    """The demo served on a free port in this process, for a browser: yields its address."""
    s = server()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{s.server_address[1]}"
    finally:
        s.shutdown()


# What a visitor types in the tour: a time zone, and a result added to the drafted essay
ZONE = "Mountain Time"
EDIT = " Releases went from two hours to fifteen minutes."


def tour(page, base: str, theme: str = "light", out: Path | None = None) -> dict:
    """Walk a Playwright page through the whole tour as a visitor would, in `theme`; with `out`, a screenshot of each
    step goes there. Returns what the test checks: each form's answers and the panel's words at the end."""
    def shot(name):
        if out:
            page.wait_for_timeout(700)   # the rise-in animations settle
            page.screenshot(path=str(out / f"{theme}-{name}.png"))
    page.goto(f"{base}/try/")
    page.click(f"[data-theme-choice={theme}]")
    form = page.frame_locator("#form-frame")
    page.wait_for_selector("#fill")
    shot("1-start")
    page.click("#fill")
    page.wait_for_selector("#waiting", timeout=20000)
    page.wait_for_selector("#pbody .working", state="detached", timeout=20000)
    frame =page.frame(url=lambda u: u.endswith("initech.html"))
    tag = frame.evaluate("JWPage.tags()")[0]
    box = page.locator("#form-frame").bounding_box()
    page.mouse.move(box["x"] + (tag["left"] + tag["right"]) / 2, box["y"] + (tag["top"] + tag["bottom"]) / 2)
    shot("2-filled")
    page.click("#waiting .put")
    page.wait_for_selector("#waiting", state="detached")
    marks = frame.evaluate("JWPage.suggested().length")   # the draft and the pay, tagged on the form
    form.locator("#tz").fill(ZONE)
    form.locator("#proud").click()
    frame.evaluate("const b = document.querySelector('#proud'); b.setSelectionRange(b.value.length, b.value.length)")
    page.keyboard.type(EDIT)   # at the end of the draft, as a person would add a line
    answers = lambda *names: {n: form.locator(f"[name={n}]").first.input_value() for n in names}  # noqa: E731
    initech = answers("first_name", "location", "salary", "project", "timezone")
    page.click("#peek-btn")
    peek = page.locator("#peek").inner_text()
    counts = (page.locator("#n-filled").inner_text(), page.locator("#n-typed").inner_text())
    shot("3-edited")
    form.locator(".submit").click()
    page.wait_for_selector("#next-app")
    shot("4-sent")
    sent = page.locator("#pbody").inner_text()
    added = page.locator("#pbody mark.mine").all_inner_texts()
    page.click("#next-app")
    page.wait_for_function("document.querySelector('#form-frame').contentWindow.location.href.endsWith('globex.html')")
    page.wait_for_selector("#fill")
    page.click("#fill")
    page.wait_for_selector("#pbody .earlier", timeout=20000)
    page.wait_for_selector("#pbody .working", state="detached", timeout=20000)
    shot("5-next")
    globex = answers("first_name", "salary", "project", "timezone")
    panel = page.locator("#pbody").inner_text()
    form.locator(".submit").click()
    page.wait_for_selector("#end:not([hidden])")
    shot("6-end")
    return {"marks": marks, "peek": peek, "counts": counts, "initech": initech, "sent": sent, "added": added,
            "globex": globex, "panel": panel}


def shots(out: Path) -> list[Path]:
    """Screenshots of every step of the tour, light and dark, in a wide window."""
    from playwright.sync_api import sync_playwright
    out.mkdir(parents=True, exist_ok=True)
    with serving() as base, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in ("light", "dark"):
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            tour(page, base, theme, out)
            page.close()
        browser.close()
    return sorted(out.glob("*.png"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="copy the extension's scripts into site/try/ext/")
    sub.add_parser("check", help="exit 1 when a copy is stale")
    s = sub.add_parser("serve", help=f"serve site/ at http://{HOST}:PORT/, the bare address opening the demo")
    s.add_argument("--port", type=int, default=8791)
    sh = sub.add_parser("shots", help="screenshots of each step of the tour, light and dark")
    sh.add_argument("out", type=Path)
    a = p.parse_args(argv)
    if a.cmd == "shots":
        for f in shots(a.out):
            print(f)
        return 0
    if a.cmd == "build":
        changed = build()
        print(f"Updated: {', '.join(changed)}" if changed else "Already up to date.")
    elif a.cmd == "check":
        old = stale()
        if old:
            print(f"Stale in site/try/ext/: {', '.join(old)}. Run scripts/try_demo.py build.", file=sys.stderr)
            return 1
        print("site/try/ext/ matches the extension.")
    else:
        serve(a.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
