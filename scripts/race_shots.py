"""Screenshot and measure Insights' race card ("Who leads, week by week") on made-up demo data: each count
(applications sent, reached a person) by each grouping, with a named bar and the Others bar pointed at, light and
dark, at each width. Each line reports the measured window width and theme (not the ones asked for), the tooltip's
headline, whether it stayed inside the card, and whether the bars, Others and the cheering Pip stay clear of the
big week.

    PYTHONPATH=scripts python scripts/race_shots.py -o shots/ [--width 1280 --width 2560] [--top 5]
    # writes NAME-WIDTH-THEME-COUNT-GROUP.png

It seeds its own demo in a temporary folder; no model is called and no board is checked.
"""

from __future__ import annotations

import argparse
import importlib.util
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright
from screenshots import LOOK_JS, serving

spec = importlib.util.spec_from_file_location("demo_seed", Path(__file__).parent / "demo/seed.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)

MEASURE = """() => {
  const card = document.querySelector(".ins-race").getBoundingClientRect();
  const tip = document.querySelector(".ins-race-tip"), t = tip.getBoundingClientRect();
  const week = document.querySelector(".ins-race-week").getBoundingClientRect();
  const fills = [...document.querySelectorAll(".ins-race-bar[aria-hidden=false] .ins-race-fill, .ins-race-cheer")]
    .map(f => f.getBoundingClientRect());
  const apart = (a, b) => a.right < b.left || a.left > b.right || a.bottom < b.top || a.top > b.bottom;
  const note = document.querySelector(".ins-race .ins-note").textContent;
  return { window: innerWidth, theme: document.documentElement.dataset.theme,
    head: tip.querySelector(".ins-tip-head")?.textContent, names: tip.querySelectorAll("li").length,
    inside: t.left >= card.left && t.right <= card.right && t.top >= card.top && t.bottom <= card.bottom,
    coversWeek: !fills.every(f => apart(f, week)), caption: note.slice(0, 90) };
}"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--out", type=Path, default=Path("shots"))
    ap.add_argument("--width", type=int, action="append", help="a window width (default 1280, 2560)")
    ap.add_argument("--top", default="8", help="the Top chip to press (5, 8, 12 or 20)")
    ap.add_argument("--name", default="race")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cfg_path = demo.seed(Path(tempfile.mkdtemp(prefix="race-")) / "demo", insights=True)
    with serving(cfg_path, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for width in args.width or (1280, 2560):
            for theme in ("light", "dark"):
                page = browser.new_page(viewport={"width": width, "height": 1000})
                page.on("pageerror", lambda e: print("PAGE ERROR", e))
                page.goto(f"{url}#insights")
                card = page.locator(".ins-race")
                card.locator(".ins-race-bar").first.wait_for(timeout=30000)
                page.evaluate(LOOK_JS, [theme, "standard"])
                card.scroll_into_view_if_needed()
                tops = card.get_by_role("group", name="How many bars to show")
                tops.get_by_role("button", name=args.top, exact=True).click()
                for count in ("Applications sent", "Reached a person"):
                    card.get_by_role("group", name="What is counted").get_by_role("button", name=count).click()
                    for group in ("Board / source", "Role kind", "Company"):
                        card.get_by_role("group", name="How it is grouped").get_by_role("button", name=group).click()
                        page.wait_for_timeout(600)
                        for what, bar in (("named", card.locator(".ins-race-bar:not(.other)[aria-hidden=false]").first),
                                          ("others", card.locator(".ins-race-bar.other[aria-hidden=false]"))):
                            if bar.count():
                                bar.hover()
                                page.wait_for_timeout(200)
                                print(width, theme, count, group, what, page.evaluate(MEASURE))
                        card.screenshot(path=args.out / f"{args.name}-{width}-{theme}-{count.split()[0].lower()}-"
                                                        f"{group.split()[0].lower()}.png")
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
