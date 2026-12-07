"""Screenshots of the rehearsal page (made-up cards) for a look at a layout change: every theme, width and
portrait on/off, plus the listening state. Usage: rehearse_shots.py OUT_DIR"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from jobwatch import drill, rehearse

CARDS = [drill.Card("Tell me about a time a queue backed up and you had to fix it under pressure.",
                    "Latency. Each region drains its own queue. We cut the backlog from 40 hours to 6.")]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    page_file = Path(tempfile.mkdtemp(prefix="rehearse-shots-")) / "rehearse.html"
    page_file.write_text(rehearse.build("Initech: platform engineer", CARDS), encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in ("dark", "light"):
            for width in ("wide", "full"):
                for who in (True, False):
                    page = browser.new_page(viewport={"width": 1680, "height": 1050}, reduced_motion="reduce")
                    display = json.dumps(json.dumps({"theme": theme, "width": width}))
                    prefs = json.dumps(json.dumps({"interviewer": who, "speak": False}))
                    page.add_init_script(f"localStorage.setItem('jobwatch-rehearse:display', {display});"
                                         f"localStorage.setItem('jobwatch-rehearse:prefs', {prefs})")
                    page.goto(page_file.as_uri())
                    name = f"{theme}-{width}-{'portrait' if who else 'text'}"
                    page.screenshot(path=str(args.out / f"{name}.png"), full_page=True)
                    if who and width == "wide":
                        page.locator("#start").click()
                        page.screenshot(path=str(args.out / f"{name}-listening.png"), full_page=True)
                    page.close()
        browser.close()
    print(f"wrote screenshots to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
