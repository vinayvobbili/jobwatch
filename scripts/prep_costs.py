"""What each overnight (Message Batches) Prepare spent, request by request and round by round (prepcost.py): token
counts and dollars only, never a prompt, an answer, a company or a title. Reads files; asks no model.

    python scripts/prep_costs.py -c WATCHLIST
"""

from __future__ import annotations

import argparse

from jobwatch import config, prepcost
from jobwatch.store import Store


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-c", "--config")
    cfg = config.load(config.locate(p.parse_args().config))
    store = Store(cfg.state)
    try:
        print(prepcost.report(prepcost.jobs(store)))
    finally:
        store.close()


if __name__ == "__main__":
    main()
