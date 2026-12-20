#!/usr/bin/env python3
"""Time opening a job (GET /api/job: the details dialog a click on Today or the Queue opens), cold and warm, in CPU
seconds (they don't grow when the computer is busy with other work), and list the programs a call starts.

    scripts/time_job.py [--jobs 20000] [--runs 3] [--profile]

It seeds a throwaway watchlist with N made-up board jobs (as scripts/time_queue.py does), serves it on a free port and
opens the first job Today lists and the first one on the queue. The first run of each is the cold one. --profile adds
the functions each call spends its time in. `jobwatch timing --demo --cpu --tab Job` does the same on the small
sample data and `--copy` on a copy of your own store.
"""

import argparse
import importlib.util
import os
import tempfile
from pathlib import Path

from jobwatch import config, costs, jobpass, timing


def seed(path: Path, jobs: int):
    spec = importlib.util.spec_from_file_location("time_queue", Path(__file__).with_name("time_queue.py"))
    queue = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(queue)
    queue.seed(path, jobs, queued=min(31, jobs), unscored=min(6, jobs))


def first_queued(client: timing.Client) -> str:
    rows = client.json("/api/queue?part=list")
    return rows[0]["key"] if rows else ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs", type=int, default=20_000, help="board jobs in the made-up state file")
    ap.add_argument("--runs", type=int, default=3, help="times each job is opened (the first is cold)")
    ap.add_argument("--profile", action="store_true", help="also list where each call spends its time")
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "jobwatch.yaml"
        seed(path, args.jobs)
        if hasattr(os, "getloadavg"):
            print(f"load average {os.getloadavg()[0]:.1f} on {os.cpu_count()} cores")
        server, token = timing.serve_here(path)
        try:
            client = timing.Client("127.0.0.1", server.server_address[1], token)
            opened = {"Today's first job": timing.pick_job(client), "Queue's first job": first_queued(client)}
            wanted = [(name, timing.calls(["job"], job=key)[0][1]) for name, key in opened.items() if key]

            def after_a_write(path):   # what a server that has run a while does: a write dropped what it remembered
                jobpass.forget()
                return client.get(path)

            # the whole job as before (with why it has no score), then as the page asks (the job, then the reason)
            for title, sent, get in (("each call after a write", wanted, after_a_write),
                                     ("each call after a write, the job as the dialog asks for it",
                                      [(n, p + "&part=list") for n, p in wanted], after_a_write),
                                     ("warm, the job as the dialog asks for it",
                                      [(n, p + "&part=list") for n, p in wanted], client.get)):
                print(f"== {title}")
                print(timing.render(timing.measure(get, sent, args.runs, meter=costs.watch)))
        finally:
            server.shutdown()
            server.server_close()
        for _, p in wanted if args.profile else ():   # in new Apps: the first call, and the call after a write
            for after_write in (False, True):
                print(f"-- where {'the call after a write to' if after_write else 'the first'} {p} spends its time\n"
                      + timing.profile_cold(path, config.load(path).state, p, top=15, after_write=after_write))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
