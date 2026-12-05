#!/usr/bin/env python3
"""Count the stored open jobs whose bare "Remote" means remote in another country: "Remote; Remote Canada" (a board's
location and its one office), or "Remote, ON, Canada". jobwatch once read these as remote in the US.

    scripts/remote_abroad.py [--config WATCHLIST] [--list]

Reads the state file read-only and changes nothing. --list adds each job's key, status and places.
"""

import argparse
from collections import Counter
from dataclasses import replace

from jobwatch import config, filters
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.text import bare_remote, in_us, is_remote


def affected(job: Job) -> bool:
    """A bare "Remote" with no on-site place outside the US beside it, that the place rules no longer take as
    remote in the US."""
    others = [loc for loc in job.locations if not is_remote(loc)]
    if others and not any(in_us(loc) for loc in others):
        return False  # "India; Remote" was never read as US remote
    return any(is_remote(loc) and bare_remote(loc) for loc in job.locations) and not filters._remote_ok(job, "US")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", help="the watchlist (default: the one jobwatch finds)")
    p.add_argument("--list", action="store_true", help="each job's key, status and places")
    args = p.parse_args(argv)
    cfg = config.load(args.config)
    anywhere = replace(cfg.filters, locations=[])  # the other filters alone
    found = [(job, record) for job, record in Store(cfg.state, read_only=True).iter_jobs() if affected(job)]
    print(f"open jobs read as US remote before, and not now: {len(found)}")
    for status, n in sorted(Counter(record["status"] for _, record in found).items()):
        print(f"  {status}: {n}")
    passing = sum(filters.rejection(job, anywhere) is None for job, _ in found)
    print(f"  of them, passing your other filters: {passing}")
    if args.list:
        for job, record in found:
            print(f"{job.key}  [{record['status']}]  {'; '.join(job.locations)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
