"""Why a dropdown on a real form reads no choices: its menu's markup, and what the page script makes of it.

    python chrome-extension/tools/combo_probe.py <form-url> '<css of the dropdown's box>' [--open] [--html out.html]

Clicks the box the way a person would and prints what the page added for it (the start of the menu's markup, or
nothing). Then, on a fresh load, runs the page script (logic.js, page.js) and prints what its scan reads for every
dropdown. --open presses the page's "Apply" first (form_audit.py's, never a submit button). It fills nothing and
submits nothing. Needs Playwright with Chromium.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from form_audit import open_the_form

EXT = Path(__file__).resolve().parents[1]
# what appears after the click: kept by the page itself, outermost added elements only
WATCH = """() => { window.__added = []; new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => {
  if (n.nodeType === 1) window.__added.push(n); }))).observe(document.body, { childList: true, subtree: true }); }"""
ADDED = "(max) => window.__added.filter((n) => n.isConnected).map((n) => n.outerHTML.slice(0, max))"
DRAWN = """(el) => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
  return { width: Math.round(r.width), height: Math.round(r.height), opacity: s.opacity,
    clip: s.clip, clipPath: s.clipPath }; }"""


def load(page, url: str, press_apply: bool) -> None:
    try:
        page.goto(url, wait_until="networkidle", timeout=45000)
    except Exception:  # a page that keeps polling never goes idle: take it as it is
        pass
    page.wait_for_timeout(1500)
    if press_apply:
        open_the_form(page)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("url")
    parser.add_argument("box", help="a CSS selector for the dropdown to click")
    parser.add_argument("--open", action="store_true", dest="press_apply")
    parser.add_argument("--all", action="store_true", help="print every row the scan reads, not only dropdowns")
    parser.add_argument("--chars", type=int, default=1500, help="how much of each added element to print")
    parser.add_argument("--html", type=Path, help="write the page's markup, with the menu open, here")
    args = parser.parse_args(argv)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1300, "height": 1400}, bypass_csp=True)
        load(page, args.url, args.press_apply)
        page.evaluate(WATCH)
        page.locator(args.box).first.click(force=True)
        page.wait_for_timeout(1500)
        added = page.evaluate(ADDED, args.chars)
        print(f"added by a click on {args.box}: {len(added)}")
        for html in added[:6]:
            print(" ", html)
        if args.html:
            args.html.write_text(page.content(), encoding="utf-8")
        load(page, args.url, args.press_apply)
        for name in ("logic.js", "page.js"):
            page.add_script_tag(content=(EXT / name).read_text(encoding="utf-8"))
        print("the box as drawn:", page.locator(args.box).first.evaluate(DRAWN))
        for f in page.evaluate("async () => (await JWPage.scan()).fields"):
            if f["kind"] == "combobox" or args.all:
                name, shows = f["question"][:50], f["current"][:40]
                print(f"{f['kind']:<9} {name!r}: {len(f['options'])} choices, shows {shows!r}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
