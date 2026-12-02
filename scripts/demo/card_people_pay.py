"""Seed the demo with the cases of an application card's With and Pay fields, for looking at the page in a browser.

    python scripts/demo/card_people_pay.py -o scripts/demo/out/card-people-pay
    jobwatch ui --copy -c scripts/demo/out/card-people-pay/jobwatch.yaml --port 8890 --no-browser

Made-up companies and people only, in the demo's own folder (see seed.py): Initech has a round ahead with two
interviewers (one with a saved LinkedIn profile, one found by a search) and every part of the pay, Umbrella a round
ahead with a role and a "coordinating" tag, and only a told base and what was asked.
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


def build(out: Path) -> Path:
    """The demo with the tutorials' extras and the With and Pay cases; returns its watchlist."""
    watchlist = seed.seed(out, more=True)
    ahead, soon = ((date.today() + timedelta(days=n)).isoformat() for n in (5, 1))  # Umbrella's own call is in 2 days
    store = Store(config.load(watchlist).state)
    try:
        store.add_round("ashby:initech:c0", kind="executive", day=ahead, time="15:00", length=45, mode="Zoom",
                        who="Dana Lee (SVP Engineering), Sam Ortiz")
        store.add_person("Dana Lee", "Initech", url="https://www.linkedin.com/in/dana-lee-demo")
        store.set_comp("ashby:initech:c0", base="190-220K", bonus="10% target", asked="220-240K", offered="215K",
                       signon="20K", equity="1000 ISO at 10 strike + 4000 RSU; secondary 20/share")
        store.add_round("workable:umbrella:U0Z9Y8", kind="executive", day=soon, time="11:00", length=30,
                        who="Morgan Hale (SR VP) and Casey Whitman coordinating")
        store.set_comp("workable:umbrella:U0Z9Y8", base="165-196K", bonus="", asked="top of the band, flexible")
    finally:
        store.close()
    return watchlist


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, default=seed.OUT.parent / "card-people-pay", help="the demo's folder")
    print(f"Demo watchlist: {build(ap.parse_args().out)}")


if __name__ == "__main__":
    main()
