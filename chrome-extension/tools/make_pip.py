"""Copy Pip, jobwatch's mascot, out of the page into the extension.

    python chrome-extension/tools/make_pip.py     # writes chrome-extension/pip.js and pip.css

Pip is drawn in jobwatch/static/index.html (SVG strings and the .mascot rules). The extension is packaged on its own,
so it ships a copy: rerun this after changing the drawing; the two files it writes are committed. Pure standard library.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

EXTENSION_DIR = Path(__file__).resolve().parents[1]
PAGE = EXTENSION_DIR.parent / "jobwatch" / "static" / "index.html"
FIRST, DRAWER = "const PIP_TRAY", "function mascot("

JS_HEAD = """/**
 * Pip, jobwatch's mascot: the page's own drawing (jobwatch/static/index.html), copied by tools/make_pip.py. Don't edit
 * this file; change the page and run the tool. JWPip.mascot(mood, width) returns the SVG element; pip.css colours it.
 */
(function () {
'use strict';
"""
JS_TAIL = """
globalThis.JWPip = Object.freeze({ mascot, moods: Object.keys(PIP_MOODS) });
})();
"""
CSS_HEAD = """/* Pip's colours and movements: the page's .mascot rules, copied by tools/make_pip.py.
   Don't edit this file. */
"""
CSS_TAIL = """/* Pip hidden when the watchlist says so (display.mascot: false; look.js sets the attribute) */
:root[data-mascot="off"] :is(.mascot, .pip) { display: none !important; }
@media (prefers-reduced-motion: reduce) { .mascot, .mascot * { animation: none !important; } }
"""


class PageChanged(RuntimeError):
    """The page no longer has Pip where this tool looks for it."""


def script(page: str) -> str:
    """The drawing's source: from the first PIP_ constant to the end of mascot()."""
    start = page.find(f"\n{FIRST}")
    drawer = page.find(f"\n{DRAWER}", start)
    end = page.find("\n}\n", drawer)
    if start < 0 or drawer < 0 or end < 0:
        raise PageChanged(f"the page has no block from '{FIRST}' to the end of '{DRAWER}'")
    return page[start + 1:end + 3]


def rules(page: str) -> str:
    """Every top-level rule that styles .mascot itself, and the mascot-* keyframes, in the page's order."""
    style = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", page, re.DOTALL))
    out, lines = [], iter(style.splitlines())
    for line in lines:
        if not line.startswith((".mascot", "@keyframes mascot-")):
            continue
        rule = line
        while rule.count("{") == 0 or rule.count("{") > rule.count("}"):
            rule += "\n" + next(lines)
        out.append(rule)
    if not any(".m-body" in rule for rule in out):
        raise PageChanged("the page has no .mascot rules")
    return "\n".join(out) + "\n"


def build(page: Path = PAGE) -> dict[str, str]:
    """The two files' names and contents."""
    text = page.read_text(encoding="utf-8")
    return {"pip.js": JS_HEAD + script(text) + JS_TAIL, "pip.css": CSS_HEAD + rules(text) + CSS_TAIL}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=EXTENSION_DIR, help="output directory")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in build().items():
        (args.out / name).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
