"""Screenshot Insights' "Where jobs went" card on made-up demo data (scripts/demo/seed.py --insights): light and dark,
at each width, whole and zoomed, with a stage hovered so the tooltip shows. Each shot reports the measured window
width and theme (not the ones asked for), and whether the tooltip stayed inside the card and clear of its label.

    PYTHONPATH=scripts python scripts/jobs_flow_shots.py -o shots/ [--width 1280 --width 1600 --width 2560]
    # writes NAME-WIDTH-THEME-MODE.png and NAME-WIDTH-THEME-MODE-hoverN.png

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

HOVER = ("Fit 80+:", "Applied:")  # a stage with branches out of it, and one where the flow ends (aria-label starts)

# In the page: where the tooltip sits against the card, and against the hovered stage's own label.
MEASURE = """(id) => {
  const all = sel => [...document.querySelectorAll(".ins-jobs " + sel)];
  const card = document.querySelector(".ins-jobs").getBoundingClientRect();
  const tip = document.querySelector(".ins-jobs .ins-flow-tip");
  const t = tip.getBoundingClientRect();
  const at = all(".sk-node").findIndex(n => n.getAttribute("aria-label").startsWith(id));
  const l = at < 0 ? null : all(".sk-label")[at].getBoundingClientRect();
  const hit = l && !(t.right < l.left || t.left > l.right || t.bottom < l.top || t.top > l.bottom);
  return { window: innerWidth, theme: document.documentElement.dataset.theme, tip: !tip.hidden,
    inside: t.left >= card.left && t.right <= card.right && t.top >= card.top && t.bottom <= card.bottom,
    coversLabel: !!hit, rows: tip.querySelectorAll("li").length };
}"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--out", type=Path, default=Path("shots"))
    ap.add_argument("--width", type=int, action="append", help="a window width (default 1280, 1600, 2560)")
    ap.add_argument("--name", default="jobs-flow")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cfg_path = demo.seed(Path(tempfile.mkdtemp(prefix="jobs-flow-")) / "demo", insights=True)
    with serving(cfg_path, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for width in args.width or (1280, 1600, 2560):
            for theme in ("light", "dark"):
                page = browser.new_page(viewport={"width": width, "height": 1000}, color_scheme=theme)
                page.on("pageerror", lambda e: print("PAGE ERROR", e))
                page.goto(f"{url}#insights")
                card = page.locator(".ins-jobs")
                card.locator(".sk-node").first.wait_for(timeout=30000)
                page.evaluate(LOOK_JS, [theme, "standard"])  # the page's own theme switch, as screenshots.py does
                page.wait_for_timeout(1500)
                card.scroll_into_view_if_needed()
                for mode in ("whole", "zoom"):
                    if mode == "zoom":
                        card.locator(".ins-zoom").click()
                        page.wait_for_timeout(1200)
                    card.screenshot(path=args.out / f"{args.name}-{width}-{theme}-{mode}.png")
                    for i, start in enumerate(HOVER):
                        target = card.locator(f".sk-node[aria-label^='{start}']")
                        if target.count():
                            target.first.hover()
                            page.wait_for_timeout(300)
                            print(width, theme, mode, start, page.evaluate(MEASURE, start))
                            card.screenshot(path=args.out / f"{args.name}-{width}-{theme}-{mode}-hover{i}.png")
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
