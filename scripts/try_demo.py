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
# logic.js, page.js and sidepanel.js come in parts, each loaded in this order (background.js, sidepanel.html)
LOGIC = ("logic.js", "logic-entries.js", "logic-match.js", "logic-rows.js", "logic-plan.js", "logic-pages.js")
FORM = ("page-see.js", "page-sites.js", "page-labels.js", "page-combo.js", "page-write.js", "page-marks.js",
        "page-submit.js", "page.js")
PANEL = ("panel-base.js", "panel-home.js", "panel-rows.js", "panel-resume.js", "panel-cover.js", "panel-summary.js",
         "panel-drafts.js", "panel-import.js", "panel-fill.js", "sidepanel.js")
COPIED = (*LOGIC, "fill-check.js", *FORM, "pip.js", "pip.css", "style.css",  # the form's scripts, Pip
          "sidepanel.html", *PANEL, "auto-read.js", "look.js",
          "panel-unsure.js", "panel-unsure.css", "panel-frames.js", "panel-frames.css", "panel-entries.js",
          "fill-state.js", "list-pages.js",
          "panel-profile.js", "panel-passed.js", "panel-passed.css", "panel-learned.js", "panel-learned.css",
          "radar-spin.css", "panel-cover.css")
HOST = "jobwatch-try.localhost"
# The side panel page as the extension has it, with two changes for the demo: the page's policy forbids requests,
# and panel-bg.js (the stand-in for the extension's service worker and jobwatch) comes in before the panel's scripts.
POLICY = ('<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; connect-src \'none\'; '
          "img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'\">")
LOGIC_TAG = f'<script src="{LOGIC[-1]}"></script>'  # the last of logic.js's parts


def header(name: str) -> str:
    """The line each copy starts with, in the file's own comment style."""
    words = f"Copied from chrome-extension/{name} by scripts/try_demo.py build: don't edit here."
    return f"<!-- {words} -->\n" if name.endswith(".html") else f"/* {words} */\n"


def demo_panel(html: str) -> str:
    """sidepanel.html for the demo: its policy, and the stand-in service worker loaded right after logic.js's parts."""
    if LOGIC_TAG not in html or "<head>" not in html:
        raise ValueError("sidepanel.html changed shape: update try_demo.demo_panel")
    html = html.replace("<head>", f"<head>\n    {POLICY}", 1)
    return html.replace(LOGIC_TAG, f'{LOGIC_TAG}\n    <script src="../panel-bg.js"></script>', 1)


def expected(ext: Path = EXT) -> dict[str, str]:
    """Each copy's name and the text it should hold."""
    out = {}
    for name in COPIED:
        text = (ext / name).read_text(encoding="utf-8")
        out[name] = header(name) + (demo_panel(text) if name == "sidepanel.html" else text)
    return out


IMAGES = ("icons/icon48.png",)  # the panel's Pip head, copied as it is


def wanted(ext: Path = EXT) -> dict[str, bytes]:
    """Every copy's name and the bytes it should hold."""
    return {**{n: t.encode("utf-8") for n, t in expected(ext).items()}, **{n: (ext / n).read_bytes() for n in IMAGES}}


def build(ext: Path = EXT, out: Path = SITE / "ext") -> list[str]:
    """Write the copies; the names of the ones that changed."""
    changed = []
    for name, data in wanted(ext).items():
        target = out / name
        if not target.exists() or target.read_bytes() != data:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            changed.append(name)
    return changed


def stale(ext: Path = EXT, out: Path = SITE / "ext") -> list[str]:
    """The copies missing or differing from their source."""
    return [name for name, data in wanted(ext).items()
            if not (out / name).exists() or (out / name).read_bytes() != data]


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


class Server(ThreadingHTTPServer):
    # The page and its two frames ask for many scripts at once. The default queue of 5 waiting connections dropped
    # some on a busy machine: a script never loaded and the demo stuck (the panel at "Checking..." without panel-bg.js).
    # With a queue of 1, every tour stuck before its first step; jobwatch's own server keeps 128.
    request_queue_size = 128


def server(port: int = 0, folder: Path = SITE.parent) -> ThreadingHTTPServer:
    return Server(("127.0.0.1", port), functools.partial(Quiet, directory=str(folder)))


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


# What a visitor does in the tour: the one-click edit of the years answer (site/try/data.js `edit`), a time zone typed,
# and a result added to the drafted essay
YEARS = "Six years, the last two leading the on-call rotation"
NEXT_YEARS = "Six years; for the last two I have led the on-call rotation"
ZONE = "Mountain Time"
EDIT = " Releases went from two hours to fifteen minutes."


def tour(page, base: str, theme: str = "light", out: Path | None = None) -> dict:
    """Walk a Playwright page through the guided story (site/try/guide.js) as a visitor would, in `theme`: Next for
    every step, which presses the step's button where it has one, plus a few edits and the two Submits of the
    visitor's own. With `out`, a
    screenshot of each step goes there. Returns what the test checks: the steps seen, each form's answers and the
    panel's words at the end."""
    seen = []

    def at(step: str):
        """Wait for the story to reach `step`, then shoot it."""
        page.wait_for_selector(f"#guide[data-step={step}]", timeout=30000)
        seen.append(step)
        if out:
            page.wait_for_timeout(900)   # the light and the card glide over; the rise-in animations settle
            page.screenshot(path=str(out / f"{theme}-{len(seen):02d}-{step}.png"))

    def nxt(step: str):
        """Shoot `step`, then press Next: on a step with an action, the first press does it. A Next that never turns
        on says what the guide and the panel showed (it failed now and then in a full local run, never alone)."""
        at(step)
        try:
            page.wait_for_selector('#guide-next:not([aria-disabled="true"])', timeout=30000)
        except Exception as e:
            shown = page.evaluate("""() => { const p = document.getElementById('panel-frame').contentDocument;
              return { next: document.getElementById('guide-next').textContent, app: JWTry.state().app,
                       panelFor: document.getElementById('panel-frame').dataset.app,
                       fill: !!p.querySelector('#lead-go'), panel: (p.body && p.body.innerText || '').slice(0, 400) };
            }""")
            raise AssertionError(f"Next never turned on at {step!r}: {shown}") from e
        page.click("#guide-next")

    form = page.frame_locator("#form-frame")
    panel = page.frame_locator("#panel-frame")
    answers = lambda *names: {n: form.locator(f"[name={n}]").first.input_value() for n in names}  # noqa: E731

    page.goto(f"{base}/try/")
    page.click(f"[data-theme-choice={theme}]")
    nxt("welcome")
    nxt("icon")
    nxt("fill")                                           # Do it for me: Fill this application, in the panel
    at("tags")                                            # moves on by itself once the form is filled
    frame = page.frame(url=lambda u: u.endswith("initech.html"))
    tag = next(t for t in frame.evaluate("JWPage.tags()") if t["buttons"].count("Draft again"))   # the essay's
    box = page.locator("#form-frame").bounding_box()
    page.mouse.move(box["x"] + (tag["left"] + tag["right"]) / 2, box["y"] + (tag["top"] + tag["bottom"]) / 2)
    page.click("#guide-next")
    nxt("pay")                                            # Put in form
    at("edit")
    marks = frame.evaluate("JWPage.suggested().length")   # the two drafts and the pay, tagged on the form
    page.click("#guide-next")                             # the suggested edit typed into the years answer
    page.wait_for_selector("#guide[data-done=true]")
    form.locator("#tz").fill(ZONE)
    form.locator("#proud").click()
    frame.evaluate("const b = document.querySelector('#proud'); b.setSelectionRange(b.value.length, b.value.length)")
    page.keyboard.type(EDIT)   # at the end of the draft, as a person would add a line
    initech = answers("first_name", "location", "salary", "years", "project", "timezone")
    page.click("#guide-next")
    nxt("peek")                                           # opens the peek; the second Next moves on
    page.wait_for_selector("#guide[data-done=true]")
    peek = page.locator("#peek").inner_text()
    counts = (page.locator("#n-filled").inner_text(), page.locator("#n-typed").inner_text())
    page.click("#guide-next")
    at("send")
    form.locator(".submit").click()                       # the visitor's own press: the only one the extension counts
    at("kept")
    sent = page.locator("#notes").inner_text()
    recorded = panel.locator("#recorded").inner_text()
    added = page.locator("#notes mark.mine").all_inner_texts()
    page.click("#guide-next")
    nxt("next")                                           # Next application: Globex
    nxt("fill2")
    at("carried")
    frame = page.frame(url=lambda u: u.endswith("globex.html"))
    whys = [t["why"] for t in frame.evaluate("JWPage.tags()")]
    globex = answers("first_name", "salary", "years", "project", "timezone")
    notes = page.locator("#notes").inner_text()
    view = panel.locator("#view").inner_text()
    page.click("#guide-next")
    at("send2")
    form.locator(".submit").click()
    at("end")
    end = not page.locator("#end").is_hidden()
    page.click("#guide-next")                             # Finish: the story closes, the page stays to explore
    page.wait_for_selector("#guide-open")
    return {"seen": seen, "marks": marks, "peek": peek, "counts": counts, "initech": initech, "sent": sent,
            "recorded": recorded, "added": added, "globex": globex, "whys": whys, "notes": notes, "view": view,
            "end": end}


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
