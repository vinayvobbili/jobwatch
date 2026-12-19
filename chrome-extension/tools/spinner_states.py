"""Screenshot every place the side panel spins (radar-spin.css): the centred message, the working line, a busy plain
button and a busy solid one, each at three points of a sweep and then with reduced motion, light and dark.

    python chrome-extension/tools/spinner_states.py --out DIR [--scale 3]    # spinners-THEME.png

The panel's own style sheets on a made-up page, headless: no extension, server or model. Needs Playwright.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent
THEMES = ("light", "dark")
SPIN = '<span class="spinner"></span>'
ROW = f"""<div class="row-of">
  <div class="msg working">{SPIN}<span>Reading the form</span><span class="elapsed">7s</span></div>
  <div class="meta working">{SPIN}<span>Drafting</span><span class="elapsed">12s</span></div>
  <button class="ghost busy">{SPIN}<span>Scoring...</span><span class="elapsed">3s</span></button>
  <button class="go busy" disabled>{SPIN}<span>Filling...</span><span class="elapsed">5s</span></button>
</div>"""
PHASES_MS = (0, 430, 870)


def page_html() -> str:
    """The rows under the panel's sheets, in the order sidepanel.html links them, its own inline rules last."""
    panel = (EXT / "sidepanel.html").read_text(encoding="utf-8")
    links = re.findall(r'<link rel="stylesheet" href="([^"]+)"', panel)
    sheets = [(EXT / name).read_text(encoding="utf-8") for name in links]
    sheets += re.findall(r"<style>(.*?)</style>", panel, re.S)
    sheets.append(".row-of { display: flex; align-items: center; gap: 22px; padding: 12px 16px; }"
                  " .row-of > * { margin: 0; white-space: nowrap; }")
    styles = "".join(f"<style>{css}</style>" for css in sheets)
    return f"<!doctype html><html><head>{styles}</head><body>{ROW * (len(PHASES_MS) + 1)}</body></html>"


def capture(out_dir: Path, scale: int = 3) -> list[Path]:
    """One image per theme: a row per phase of the sweep, the last row with reduced motion."""
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in THEMES:
            page = browser.new_page(viewport={"width": 640, "height": 260}, device_scale_factor=scale,
                                    color_scheme=theme)
            page.set_content(page_html())
            page.evaluate("""(phases) => document.querySelectorAll('.row-of').forEach((row, i) => {
              if (i >= phases.length) return;
              row.getAnimations({ subtree: true }).forEach(a => { a.pause(); a.currentTime = phases[i]; });
            })""", list(PHASES_MS))
            rows = page.locator(".row-of")
            shots = [rows.nth(i).bounding_box() for i in range(len(PHASES_MS))]
            moving = out_dir / f"spinners-{theme}.png"
            page.screenshot(path=moving, clip={"x": 0, "y": shots[0]["y"], "width": 640,
                                               "height": shots[-1]["y"] + shots[-1]["height"] - shots[0]["y"]})
            page.emulate_media(reduced_motion="reduce")
            still = out_dir / f"spinners-{theme}-still.png"
            rows.last.screenshot(path=still)
            written += [moving, still]
            page.close()
        browser.close()
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--scale", type=int, default=3, help="device pixels per CSS pixel")
    args = ap.parse_args()
    for path in capture(args.out, args.scale):
        print(path)


if __name__ == "__main__":
    main()
