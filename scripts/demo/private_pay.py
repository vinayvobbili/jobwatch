"""Seed the demo with the cash-first pay cases, for looking at the page in a browser.

    python scripts/demo/private_pay.py -o scripts/demo/out/private-pay
    jobwatch ui --copy -c scripts/demo/out/private-pay/jobwatch.yaml --port 8891 --no-browser

Made-up companies only, in the demo's own folder (see seed.py and card_people_pay.py): Initech and Vandelay Industries
are kept as private, so their equity shows as paper under the Cash a year; Umbrella is public; Acme has equity and
nobody kept whether it is public or private, so its card asks, and its follow-up is due today (the Mark done button).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import card_people_pay
import seed

from jobwatch import config
from jobwatch.store import Store


def build(out: Path) -> Path:
    """card_people_pay's demo with Acme's pay told (a base, a bonus and equity, no public or private kept) and its
    follow-up due today."""
    watchlist = card_people_pay.build(out)
    # follow the system's theme (the demo pins light for its video), so screenshots.py takes dark as well as light
    watchlist.write_text(watchlist.read_text().replace("theme: light", "theme: system"))
    store = Store(config.load(watchlist).state)
    try:
        key = store.find("acme")[0].key
        store.set_comp(key, base="160K", bonus="10% target", equity="80K RSUs over 4 years")
        store.track(key, follow_up=date.today().isoformat())
    finally:
        store.close()
    return watchlist


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, default=seed.OUT.parent / "private-pay", help="the demo's folder")
    print(f"Demo watchlist: {build(ap.parse_args().out)}")


if __name__ == "__main__":
    main()
