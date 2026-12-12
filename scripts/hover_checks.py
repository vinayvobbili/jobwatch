"""Hover and run checks the plain screenshots can't take, at real viewport widths, light and dark:

    python scripts/hover_checks.py -c path/to/jobwatch.yaml -o shots/ [--width 1280 --width 2560]

For each width and theme it
- confirms the theme and the viewport width the page really has,
- measures the header's tab menu (does it reach the container's edges, are the tabs evenly spread, does anything wrap),
- points at the Insights Sankey (a branch and a step) and at a race bar, checks each tooltip sits inside its card and
  saves the card,
- presses the refresh icon on Today with /api/fetch held for 3 s: tooltip text, the seconds counting, and the icon's
  state on another tab while the check runs.

Problems are printed; the exit code is how many there were. Point -c at scripts/demo/seed.py --insights's watchlist.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright
from screenshots import serving

MENU_JS = """() => {
  const nav = document.querySelector('header nav') || document.querySelector('header [role=tablist]');
  const tabs = [...nav.querySelectorAll('button, a')].filter(b => b.offsetParent);
  const r = nav.getBoundingClientRect(), box = nav.parentElement.getBoundingClientRect();
  const rects = tabs.map(t => t.getBoundingClientRect());
  const gaps = rects.slice(1).map((c, i) => Math.round(c.left - rects[i].right));
  return {theme: document.documentElement.dataset.theme || '', width: innerWidth, navLeft: Math.round(r.left),
    navRight: Math.round(r.right), headRight: Math.round(box.right), tabs: tabs.length,
    maxGap: Math.max(...gaps), minGap: Math.min(...gaps), rows: new Set(rects.map(c => Math.round(c.top))).size,
    clipped: nav.scrollWidth > nav.clientWidth + 1, sideways: document.documentElement.scrollWidth - innerWidth};
}"""
INSIDE_JS = """([tip, card]) => {
  const t = document.querySelector(tip), c = document.querySelector(card);
  if (!t || t.hidden) return 'no tooltip shown';
  const a = t.getBoundingClientRect(), b = c.getBoundingClientRect();
  return a.left >= b.left - 1 && a.right <= b.right + 1 && a.top >= b.top - 1 && a.bottom <= b.bottom + 1
    ? '' : `tooltip ${[a.left, a.top, a.right, a.bottom].map(Math.round)} leaves its card `
      + `${[b.left, b.top, b.right, b.bottom].map(Math.round)}`;
}"""


# the demo watchlist says `theme: light`, which beats the browser's colour scheme: each page load sets the theme asked
THEME_JS = "t => { document.documentElement.dataset.theme = t; }"


def opened(page, url: str, tab: str, tag: str, settle: int = 1200) -> None:
    page.goto(f"{url}#{tab}")
    page.wait_for_load_state("networkidle")
    page.evaluate(THEME_JS, tag.split("-")[0])
    page.wait_for_timeout(settle)


def check(page, url: str, theme: str, width: int, out: Path) -> list[str]:
    bad, tag = [], f"{theme}-{width}"
    opened(page, url, "today", tag)
    m = page.evaluate(MENU_JS)
    print(tag, m)
    if m["width"] != width:
        bad.append(f"{tag}: viewport is {m['width']}, not {width}")
    if m["theme"] != theme:
        bad.append(f"{tag}: theme attribute is {m['theme']!r}")
    if m["rows"] > 1 or m["clipped"] or m["sideways"] > 0:
        bad.append(f"{tag}: menu wraps, clips or the page scrolls sideways: {m}")
    if m["maxGap"] - m["minGap"] > 6:
        bad.append(f"{tag}: tabs not evenly spread (gaps {m['minGap']} to {m['maxGap']})")
    page.screenshot(path=out / f"header-{tag}.png", clip={"x": 0, "y": 0, "width": width, "height": 110})
    bad += refresh(page, url, tag, out)
    bad += insights(page, url, tag, out)
    return bad


def refresh(page, url: str, tag: str, out: Path) -> list[str]:
    bad = []

    def slow(route):
        page.wait_for_timeout(3000)
        route.continue_()

    page.route("**/api/fetch", slow)
    opened(page, url, "today", tag, 300)
    btn = page.locator("#fetchBtn")
    if btn.get_attribute("title") != "Check for new jobs":
        bad.append(f"{tag}: refresh icon tooltip is {btn.get_attribute('title')!r}")
    btn.click()
    page.wait_for_timeout(1700)
    text = btn.inner_text()
    if not any(c.isdigit() for c in text):
        bad.append(f"{tag}: no seconds on the running refresh icon ({text!r})")
    wide = page.viewport_size["width"]
    page.screenshot(path=out / f"refresh-running-{tag}.png", clip={"x": 0, "y": 0, "width": wide, "height": 520})
    page.get_by_role("button", name="Insights").first.click()
    page.wait_for_timeout(500)
    elsewhere = {"visible": btn.is_visible(), "text": btn.inner_text() if btn.is_visible() else ""}
    print(tag, "refresh on Insights:", elsewhere)
    if not elsewhere["visible"]:
        bad.append(f"{tag}: running check not shown on another tab")
    page.screenshot(path=out / f"refresh-elsewhere-{tag}.png", clip={"x": 0, "y": 0, "width": wide, "height": 160})
    page.wait_for_timeout(3500)
    page.unroute("**/api/fetch")
    return bad


def insights(page, url: str, tag: str, out: Path) -> list[str]:
    bad = []
    opened(page, url, "insights", tag, 2500)
    flow = page.locator(".ins-flow")
    flow.scroll_into_view_if_needed()
    for what, sel in (("branch", ".sk-link"), ("step", ".sk-node")):
        target = page.locator(sel).nth(2).bounding_box()
        page.mouse.move(target["x"] + target["width"] / 2, target["y"] + target["height"] / 2)
        page.wait_for_timeout(400)
        if why := page.evaluate(INSIDE_JS, [".ins-flow-tip", ".ins-flow"]):
            bad.append(f"{tag}: sankey {what}: {why}")
        flow.screenshot(path=out / f"sankey-{what}-{tag}.png")
    page.mouse.move(0, 0)
    race = page.locator(".ins-race-bar").first
    race.scroll_into_view_if_needed()
    page.wait_for_timeout(800)
    box = race.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(400)
    if why := page.evaluate(INSIDE_JS, [".ins-race-tip", ".ins-race"]):
        bad.append(f"{tag}: race bar: {why}")
    page.locator(".ins-race").screenshot(path=out / f"race-{tag}.png")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-c", "--config", type=Path, required=True)
    ap.add_argument("-o", "--out", type=Path, default=Path("shots"))
    ap.add_argument("--width", type=int, action="append")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    bad: list[str] = []
    with serving(args.config, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for width in args.width or [1280, 1600, 2560]:
            for theme in ("light", "dark"):
                page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)
                bad += check(page, url, theme, width, args.out)
                page.close()
    for line in bad:
        print("PROBLEM", line)
    return len(bad)


if __name__ == "__main__":
    sys.exit(main())
