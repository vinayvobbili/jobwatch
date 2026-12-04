"""Seed made-up application cards that show every state of the Progress dots, a due follow-up and the alert and list
source badges, and take pictures of them (light and dark, Standard and Full widths) with a headless browser.

    python scripts/demo/card_progress.py -o /tmp/card-progress --shots /tmp/card-progress/shots

Made-up companies and people only. Initech has two done rounds and the final one booked, Globex a round whose time
passed with no outcome, Umbrella one done and the next not dated, Hooli all its rounds done, Soylent a follow-up due
today (it came from a job-alert email and a job list). Needs Playwright (`pip install -e ".[browser]"`).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from jobwatch import config
from jobwatch.store import Store

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

WATCHLIST = "companies:\n  - greenhouse:initech\nstate: state.db\ncache: cache\nfetch_every: off\n"
WIDTHS = ("standard", "full")
THEMES = ("light", "dark")


def day(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def build(out: Path) -> Path:
    """A fresh watchlist and state in `out` with the cards; returns the watchlist."""
    out.mkdir(parents=True, exist_ok=True)
    watchlist, mark = out / "jobwatch.yaml", out / ".card-progress-demo"
    if (out / "state.db").exists() and not mark.exists():
        raise SystemExit(f"{out} holds a state.db and isn't this script's folder: nothing changed")
    mark.touch()
    watchlist.write_text(WATCHLIST, encoding="utf-8")
    for old in out.glob("state.db*"):
        old.unlink()
    store = Store(config.load(watchlist).state)
    try:
        key = store.add("Initech", "Platform Engineer", status="interviewing", applied=day(-30)).key
        store.add_round(key, kind="recruiter_screen", state="done", day=day(-20), outcome="Moved forward")
        store.add_round(key, kind="technical", state="done", day=day(-9), outcome="Went well")
        store.add_round(key, kind="executive", day=day(4), time="13:00", who="Pat Kim", mode="Zoom", final=True)
        key = store.add("Globex", "Data Engineer", status="interviewing", applied=day(-25)).key
        store.add_round(key, kind="recruiter_screen", state="done", day=day(-14), outcome="Went well")
        store.add_round(key, kind="technical", state="scheduled", day=day(-3), time="10:00")
        store.add_round(key, kind="panel", day=day(6), time="11:00")
        store.add_round(key, kind="executive", day=day(12))
        key = store.add("Umbrella", "Support Engineer", status="screening", applied=day(-12)).key
        store.add_round(key, kind="recruiter_screen", state="done", day=day(-5), outcome="Went well")
        store.add_round(key, kind="hiring_manager")
        key = store.add("Hooli", "Field Engineer", status="interviewing", applied=day(-40)).key
        store.add_round(key, kind="recruiter_screen", state="done", day=day(-30))
        store.add_round(key, kind="panel", state="done", day=day(-8), outcome="Mixed", final=True)
        store.add("Soylent", "Staff Engineer", status="applied", applied=day(-9), follow_up=day(0),
                  note=f"{day(-9)}: Applied; Dana Lee is the recruiter.", came="linkedin-alert")
        store.add("Vandelay", "Analyst", status="applied", applied=day(-6), follow_up=day(-1),
                  note=f"{day(-6)}: Spoke with Sam Ortiz, a recruiter there.", came="linkedin-list")
    finally:
        store.close()
    return watchlist


def shoot(watchlist: Path, shots: Path) -> list[Path]:
    """Pictures of the Applications cards in each theme and width; returns the files."""
    from playwright.sync_api import sync_playwright
    from screenshots import serving

    shots.mkdir(parents=True, exist_ok=True)
    made = []
    with serving(watchlist, band=False) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in THEMES:
            for width in WIDTHS:
                page = browser.new_page(viewport={"width": 1920, "height": 1200}, color_scheme=theme,
                                        reduced_motion="reduce")
                page.goto(f"{url}#applied")
                page.wait_for_load_state("networkidle")
                page.locator(".card.app").first.wait_for()
                page.evaluate("([t, w]) => Object.assign(document.documentElement.dataset, { theme: t, width: w })",
                              [theme, width])
                page.wait_for_timeout(800)
                made.append(shots / f"cards-{theme}-{width}.png")
                page.screenshot(path=made[-1], full_page=True)
                # a pill's bubble, with the pointer on one of its dots
                globex = page.locator(".card.app", has_text="Globex")
                globex.locator(".rchip .rd.held").hover()
                page.wait_for_timeout(300)
                box = globex.bounding_box()
                made.append(shots / f"bubble-{theme}-{width}.png")
                page.screenshot(path=made[-1], clip={"x": max(box["x"] - 60, 0), "y": max(box["y"] - 20, 0),
                                                     "width": box["width"] + 120, "height": box["height"] + 40})
                page.mouse.move(2, 2)
                # a due follow-up finished: what the field asks next (then undone, so every picture starts the same)
                due = page.locator(".card.app", has_text="Soylent")
                due.locator(".follow-done").click()
                due.locator(".follow-noted").wait_for()
                page.wait_for_timeout(300)
                made.append(shots / f"followup-{theme}-{width}.png")
                due.screenshot(path=made[-1])
                due.locator("[data-field=follow]").get_by_role("button", name="Undo").click()
                due.locator(".follow-done").wait_for()
                # the same states on the Details dialog's timeline (Globex has one of each)
                page.locator(".card.app", has_text="Globex").get_by_role("button", name="Details").click()
                page.locator("#dialog .rounds .rtl").wait_for()
                page.wait_for_timeout(800)
                made.append(shots / f"timeline-{theme}-{width}.png")
                page.locator("#dialog .rounds").screenshot(path=made[-1])
                page.close()
        browser.close()
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, required=True, help="the demo's folder")
    ap.add_argument("--shots", type=Path, help="also take pictures of the cards into this folder")
    args = ap.parse_args()
    watchlist = build(args.out)
    print(f"Demo watchlist: {watchlist}")
    if args.shots:
        for path in shoot(watchlist, args.shots):
            print(path)


if __name__ == "__main__":
    main()
