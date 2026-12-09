#!/usr/bin/env python3
"""Screenshot Quick triage at window sizes, and say whether each job's verdict line can be seen.

    python scripts/triage_shots.py -c scripts/demo/out/demo/jobwatch.yaml -o shots/
    python scripts/triage_shots.py -c ... --size 1280x800 --size 1600x1000 --theme dark

For each size and theme it opens Today, presses Quick triage and saves the dialog (triage-THEME-WxH-N.png) for each of
the first jobs, stepping with the right arrow. It prints one line a job: whether the verdict line ("Queue it: ...") is
in view or hidden under the dialog's Read posting / Score bar, or scrolled out of the card. Point -c at a copy (a
`scripts/demo/seed.py` folder): opening Today marks its new jobs as seen. Needs Playwright with Chromium.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright
from screenshots import open_tab, serving

# where the verdict line is against the part of the card that shows and the action bar under it
PLACE_JS = """() => {
  const v = document.querySelector('.tri-stage .verdict'), acts = document.querySelector('.tri-acts');
  if (!v) return 'no verdict line';
  const r = v.getBoundingClientRect(), a = acts && acts.getBoundingClientRect();
  if (a && a.height && r.bottom > a.top && r.top < a.bottom) return 'covered by the action bar';
  // the nearest box that clips it: the card's own scroller, or the dialog's column
  for (let el = v.parentElement; el; el = el.parentElement) {
    if (!['auto', 'scroll', 'hidden'].includes(getComputedStyle(el).overflowY)) continue;
    if (r.bottom > el.getBoundingClientRect().bottom + 1) return 'below the fold (scroll to see it)';
  }
  return 'in view';
}"""


def size(text: str) -> tuple[int, int]:
    w, _, h = text.lower().partition("x")
    return int(w), int(h)


def shoot(config: Path, out: Path, sizes: list[tuple[int, int]], themes: list[str], jobs: int) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    said = []
    with serving(config) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            for w, h in sizes:
                page = browser.new_page(viewport={"width": w, "height": h}, color_scheme=theme)
                open_tab(page, url, "today")
                page.locator(".tri-open").click()
                page.wait_for_timeout(900)
                for n in range(1, jobs + 1):
                    page.locator(".tri-dialog").screenshot(path=out / f"triage-{theme}-{w}x{h}-{n}.png")
                    said.append(f"{theme} {w}x{h} job {n}: verdict {page.evaluate(PLACE_JS)}")
                    page.keyboard.press("ArrowRight")
                    page.wait_for_timeout(500)
                page.close()
        browser.close()
    return said


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-c", "--config", type=Path, required=True)
    ap.add_argument("-o", "--out", type=Path, default=Path("shots"))
    ap.add_argument("--size", type=size, action="append", help="WIDTHxHEIGHT (default 1280x800 and 1600x1000)")
    ap.add_argument("--theme", choices=["light", "dark"], action="append")
    ap.add_argument("--jobs", type=int, default=3, help="how many jobs to step through")
    args = ap.parse_args()
    for line in shoot(args.config, args.out, args.size or [(1280, 800), (1600, 1000)], args.theme or ["light"],
                      args.jobs):
        print(line)


if __name__ == "__main__":
    main()
