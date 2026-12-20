"""Look at the job tables (Today, Queue, Applications) of a running demo page, and check their columns.

    jobwatch ui --demo --port 8890
    python scripts/table_shots.py http://jobwatch.localhost:8890/ -o shots/

In light and dark, at Wide, Full and a narrow window, each table is photographed scrolled to its top, middle and end.
Exits non-zero when an action stands in more than one column, the head row scrolls out from under the top bar, or the
page had a script error. Only a demo page is opened (made-up data). Today and Queue are switched to the table view,
which the demo's watchlist remembers.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

VIEWS = (("wide", 2450, 1200), ("full", 2450, 1200), ("narrow", 1100, 800))
TABS = ("queue", "today", "applied")
# where each kind of row action stands, and where the head row is under the top bar
MEASURE = """() => {
  const columns = {};
  for (const el of document.querySelectorAll(".sh-btns > *, .app-acts > *")) {
    const kind = el.className.match(/prep-go-box|bell-wrap|app-edit|cs-confirm|act-\\w+/)?.[0];
    if (kind) (columns[kind] ||= new Set()).add(Math.round(el.getBoundingClientRect().x));
  }
  const table = document.querySelector("table.apps"), head = table.querySelector("th").getBoundingClientRect();
  const box = table.parentElement.getBoundingClientRect();
  const bar = document.querySelector("header").getBoundingClientRect().bottom;
  const outs = [...table.querySelectorAll("td .btn")].map(b => b.getBoundingClientRect().right - box.right);
  return { columns: Object.fromEntries(Object.entries(columns).map(([k, v]) => [k, [...v]])), top: Math.round(head.top),
    bar: Math.round(bar), passed: box.top < bar - 1 && box.bottom > bar + 3 * head.height,
    spill: Math.round(Math.max(0, ...outs)), rows: table.tBodies[0].rows.length,
    sideways: table.parentElement.classList.contains("hscroll") };
}"""
SCROLL = """at => {
  const wrap = document.querySelector(".apps-wrap");
  const page = document.documentElement.scrollHeight - innerHeight;
  scrollTo(0, at * page);
  wrap.scrollTop = at * (wrap.scrollHeight - wrap.clientHeight);
}"""


def problems(where: str, seen: dict) -> list[str]:
    """What is wrong in one measurement."""
    out = [f"{where}: {kind} stands in {len(xs)} columns, at {xs}"
           for kind, xs in seen["columns"].items() if len(xs) > 1]
    if seen["spill"] and not seen["sideways"]:
        out.append(f"{where}: a button sticks {seen['spill']}px out of the table's box")
    if seen["passed"] and not seen["bar"] - 2 <= seen["top"] <= seen["bar"] + 2:
        out.append(f"{where}: the head row is at {seen['top']}, the top bar ends at {seen['bar']}")
    return out


def look(page, tab: str, width: str):
    # pressed from the script: the demo's tour and strip lie over some of the page
    page.evaluate("tab => document.querySelector(`[data-tab=\"${tab}\"]`).click()", tab)
    page.wait_for_load_state("networkidle")
    page.add_style_tag(content=".tour { display: none !important; }")
    table = page.get_by_role("button", name="Table", exact=True).first
    expect(table).to_be_attached()
    table.dispatch_event("click")
    expect(page.locator("table.apps tbody tr").first).to_be_visible()
    page.evaluate("w => { document.documentElement.dataset.width = w; dispatchEvent(new Event('resize')); }", width)
    page.wait_for_timeout(700)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("url", help="a running demo page")
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    found: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in ("light", "dark"):
            for view, w, h in VIEWS:
                page = browser.new_page(color_scheme=theme, viewport={"width": w, "height": h})
                page.on("pageerror", lambda e: found.append(f"script error: {e}"))
                page.goto(args.url)
                page.wait_for_load_state("networkidle")
                if page.locator("html[data-demo]").count() != 1:
                    print("that page isn't a demo: nothing done", file=sys.stderr)
                    return 2
                for tab in TABS:
                    look(page, tab, "full" if view == "full" else "wide")
                    for at, name in ((0, "top"), (.5, "middle"), (1, "end")):
                        page.evaluate(SCROLL, at)
                        page.wait_for_timeout(500)
                        where = f"{tab}-{view}-{theme}-{name}"
                        page.screenshot(path=args.out / f"{where}.png")
                        seen = page.evaluate(MEASURE)
                        found.extend(problems(where, seen))
                        print(where, seen)
                    page.evaluate("scrollTo(0, 0)")
                page.close()
        browser.close()
    print("\n".join(found) or f"shots in {args.out}: columns line up, the head row stays, no script errors")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
