"""Screenshot the Interviews tab's "Waiting to hear back" cards under a booked meeting, on made-up applications: both
stages, a follow-up overdue, today, soon, later and none, pay posted and not, and company logos of three shapes (wide,
tall and square). Light and dark.

    python scripts/waiting_shots.py -o shots/    # waiting-THEME.png, waiting-hover-THEME.png

It writes its own watchlist and state in a temporary folder; no model is called and no board is checked.
"""

from __future__ import annotations

import argparse
import tempfile
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright
from screenshots import serving

from jobwatch import config, logos
from jobwatch.store import Store
from jobwatch.web import App

WATCHLIST = "companies:\n  - greenhouse:globex\nstate: state.db\ncache: cache\nfetch_every: off\n"
# (company, title, status, next step, follow-up in days from today)
APPS = (
    ("Initech", "Senior Field Engineer", "interviewing", "Interview with Sam {day} 3:00 PM ET", 6),
    ("Globex", "Staff Engineer, Platform", "interviewing", "Wait for the panel's verdict", -3),
    ("Umbrella", "Lead Software Engineer", "interviewing", "Send the thank-you note's follow-up to Jo", 0),
    ("Hooli", "Principal Engineer, Data", "screening", "Recruiter is checking the team's calendar", 2),
    ("Acme", "Engineer, Developer Tools", "screening", "Wait for Dana to write back", 9),
    ("Stark Industries", "Solutions Architect", "screening", "", None),
)
PAY = {"Globex": "$140K-$160K", "Hooli": "$130K-$145K", "Acme": "$110K-$125K"}


def logo(width: int, height: int, colour: str) -> bytes:
    """A made-up mark filling its whole box, an edge on every side, so a crop would show."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">'
            f'<rect x="3" y="3" width="{width - 6}" height="{height - 6}" rx="12" fill="none" stroke="{colour}" '
            f'stroke-width="6"/><circle cx="{width / 2}" cy="{height / 2}" r="{min(width, height) / 4}" '
            f'fill="{colour}"/></svg>').encode()


LOGOS = {"Globex": logo(320, 80, "#0f766e"), "Umbrella": logo(80, 240, "#be123c"), "Hooli": logo(100, 100, "#4f46e5")}


def seed(folder: Path) -> Path:
    path = folder / "jobwatch.yaml"
    path.write_text(WATCHLIST, encoding="utf-8")
    app, today = App(path), date.today()
    keys = {}
    for company, title, status, step, days in APPS:
        more = {} if days is None else {"follow_up": (today + timedelta(days=days)).isoformat()}
        step = step.format(day=f"{today + timedelta(days=3):%m/%d}")
        keys[company] = app.post_add({"company": company, "title": title, "status": status, "next_step": step,
                                      **more})["key"]
    store = Store(config.load(path).state)
    try:
        for company, pay in PAY.items():
            store.set_comp(keys[company], base=pay)
        for company, image in LOGOS.items():
            store.save_logo(logos.key(company), "example.com", "image/svg+xml", image)
    finally:
        store.close()
    return path


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-o", "--out", type=Path, required=True)
    p.add_argument("--width", type=int, default=1280)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, serving(seed(Path(tmp)), band=False) as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        for theme in ("light", "dark"):
            page = browser.new_page(viewport={"width": args.width, "height": 900}, color_scheme=theme,
                                    device_scale_factor=2)
            errors = []
            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
            page.goto(f"{url}#interviews")
            page.locator(".card.waiting").first.wait_for()
            page.wait_for_timeout(1500)  # let entrance animations settle
            page.screenshot(path=args.out / f"waiting-{theme}.png", full_page=True)
            page.locator(".card.waiting").first.hover()
            page.wait_for_timeout(900)
            page.screenshot(path=args.out / f"waiting-hover-{theme}.png", full_page=True)
            for e in errors:
                print(f"{theme}: page error: {e}")
            page.close()
        browser.close()
    print(f"Wrote screenshots to {args.out}")


if __name__ == "__main__":
    main()
