"""Seed the demo with the cases of an application card's Prep field, for looking at the page in a browser.

    python scripts/demo/prep_menu.py -o scripts/demo/out/prep-menu
    jobwatch ui --copy -c scripts/demo/out/prep-menu/jobwatch.yaml --port 8890 --no-browser

Made-up companies only, in the demo's own folder (see seed.py): Umbrella has a round ahead and two sheets nothing
tells apart (the Prep field is a "Choose a sheet" menu), Initech a round ahead and one sheet (a plain link).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import seed

from jobwatch import config
from jobwatch.store import Store

SHEET = '<!doctype html><meta charset="utf-8"><title>{title}</title><h1>{title}</h1><p>Made-up prep sheet.</p>\n'


def build(out: Path) -> Path:
    """The demo with the tutorials' extras, a round ahead for Initech and Umbrella, and Umbrella's two sheets;
    returns its watchlist."""
    watchlist = seed.seed(out, more=True)
    folder = watchlist.parent / "prep"
    for name, title in (("umbrella-first.html", "Umbrella prep, first pass"),
                        ("umbrella-second.html", "Umbrella prep, second pass")):
        (folder / name).write_text(SHEET.format(title=title))
    ahead = (date.today() + timedelta(days=5)).isoformat()
    store = Store(config.load(watchlist).state)
    try:
        for key, who in (("ashby:initech:c0", "Sam Ortiz"), ("workable:umbrella:U0Z9Y8", "Dana Lee")):
            store.add_round(key, kind="executive", day=ahead, time="15:00", length=45, who=who)
    finally:
        store.close()
    return watchlist


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, default=seed.OUT.parent / "prep-menu", help="the demo's folder")
    print(f"Demo watchlist: {build(ap.parse_args().out)}")


if __name__ == "__main__":
    main()
