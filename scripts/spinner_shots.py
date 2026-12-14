"""Screenshot a card's scoring spinner (page/radar-spin.css) at four points of one sweep, light and dark, at its real
size and three device pixels to one, so it can be judged as a radar at 48px.

    PYTHONPATH=scripts python scripts/spinner_shots.py -o shots/    # spinner-THEME.png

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

# Four copies of the spinner as the card builds it, each held a quarter of a sweep further on, on the card's own panel.
SHOW = """() => {
  const box = document.createElement("div");
  box.id = "spinners";
  box.style.cssText = "position:fixed;left:0;top:0;z-index:999;display:flex;gap:18px;padding:16px;" +
    "background:var(--panel, var(--bg))";
  for (let i = 0; i < 4; i++)
    box.insertAdjacentHTML("beforeend", '<div class="card job"><div class="fitbox"><div class="score-spin-wrap">' +
      '<div class="score-spin"></div><span class="spin-clock">' + (7 + i * 36) + 's</span></div></div></div>');
  for (const c of box.children) c.style.cssText = "background:none;border:0;box-shadow:none;padding:0;margin:0;" +
    "min-height:0;animation:none";
  document.body.append(box);
  [...box.querySelectorAll(".score-spin")].forEach((el, i) => el.getAnimations({ subtree: true }).forEach(a => {
    a.pause();
    a.currentTime = i * 400;
  }));
}"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--out", type=Path, default=Path("shots"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cfg_path = demo.seed(Path(tempfile.mkdtemp(prefix="spinner-")) / "demo")
    with serving(cfg_path, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in ("light", "dark"):
            page = browser.new_page(viewport={"width": 900, "height": 500}, device_scale_factor=3)
            page.on("pageerror", lambda e: print("PAGE ERROR", e))
            page.goto(f"{url}#queue")
            page.locator(".card").first.wait_for(timeout=30000)
            page.evaluate(LOOK_JS, [theme, "standard"])
            page.evaluate(SHOW)
            page.locator("#spinners").screenshot(path=args.out / f"spinner-{theme}.png")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
