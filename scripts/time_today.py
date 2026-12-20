#!/usr/bin/env python3
"""Time Today as the page loads it, while something else writes the state file (a check of the boards saves after
every board, the scorer after every score): its three calls (/api/digest?part=list, part=extra, /api/hidden) sent
together to a freshly started server, in clock seconds, and how many times the filters judged the whole table.

    scripts/time_today.py [--jobs 20000] [--every 0.5] [--runs 2]
    scripts/time_today.py --copy [-c WATCHLIST] [--every 0.5] [--runs 2]
    scripts/time_today.py --cpu [--profile] [--jobs 20000]

--cpu: instead of the clock, the CPU seconds of each call one at a time (the list, the rest with and without the
list's token, what the filters hide) and of the background scorer's next pick, after each kind of write: a score, a
log line, a table judged afresh; --profile adds where the list and the rest spend their time.

By default it seeds a throwaway watchlist with N made-up board jobs (as scripts/time_queue.py does). With --copy it
reads the real watchlist's store through a copy made in a temporary folder, so the real files are never written.
--every: seconds between writes to the (copied or made-up) state file; 0 writes nothing (a quiet server). The first
run is the cold one. The clock counts whatever else the computer is busy with: the load average is printed.
"""

import argparse
import gzip
import importlib.util
import json
import os
import tempfile
import threading
import time
from pathlib import Path

import yaml

from jobwatch import config, costs, jobpass, timing, watch
from jobwatch.score import resume_id
from jobwatch.store import Store

CALLS = ("/api/digest?part=list", "/api/digest?part=extra", "/api/hidden")


def seed(path: Path, jobs: int):
    """scripts/time_queue.py's made-up watchlist and store."""
    spec = importlib.util.spec_from_file_location("time_queue", Path(__file__).with_name("time_queue.py"))
    queue = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(queue)
    queue.seed(path, jobs, queued=min(31, jobs), unscored=min(6, jobs))
    # As a real store is: most jobs are turned away by the filters (a few hundred of tens of thousands are listed)
    raw = yaml.safe_load(path.read_text())
    raw["filters"]["titles"] = ["engineer"]
    path.write_text(yaml.safe_dump(raw))
    store = Store(config.load(path).state)
    with store.db:
        store.db.execute("UPDATE jobs SET data=json_set(data, '$.title', 'Warehouse Clerk') "
                         "WHERE status='new' AND rowid % 25 != 0")
    store.close()


class Writer:
    """Writes one harmless row to the state file every `every` seconds, as a board check's saves do."""

    def __init__(self, state: Path, every: float):
        self.state, self.every, self.writes = state, every, 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        store = Store(self.state)
        try:
            while not self._stop.wait(self.every):
                store.save_hosted_page("time-today", "initech", bool(self.writes % 2))
                self.writes += 1
        finally:
            store.close()

    def __enter__(self):
        if self.every > 0:
            self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join()


def load(client: timing.Client) -> dict[str, float]:
    """The three calls at once, as the page sends them: {path: seconds}."""
    took: dict[str, float] = {}

    def one(path):
        start = time.perf_counter()
        status, _ = client.get(path)
        if status < 400:
            took[path] = time.perf_counter() - start

    threads = [threading.Thread(target=one, args=(p,)) for p in CALLS]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return took


def measure(path: Path, copied: Path | None, state: Path, every: float, runs: int) -> list[dict]:
    """[{"seconds": {path: s}, "passes": n, "writes": n}] for each run against one server, the first cold."""
    real, passes = jobpass.judge, []

    def counted(*a):
        passes.append(1)
        return real(*a)

    jobpass.forget()
    jobpass.judge = counted
    server, token = timing.serve_here(path, copied)
    try:
        client = timing.Client("127.0.0.1", server.server_address[1], token)
        out = []
        for _ in range(runs):
            before = len(passes)
            with Writer(state, every) as writer:
                seconds = load(client)
            out.append({"seconds": seconds, "passes": len(passes) - before, "writes": writer.writes})
        return out
    finally:
        jobpass.judge = real
        server.shutdown()
        server.server_close()


def cpu_table(path: Path, copied: Path | None) -> str:
    """CPU seconds of Today's calls one at a time, as the page sends them (the list, then the rest of each job with the
    token the list gave, then what the filters hide), in a server that has just been written to, and again with nothing
    written since. The CPU time doesn't grow when the computer is busy with other work."""
    cfg = config.load(path)
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    server, token = timing.serve_here(path, copied)
    other = Store(cfg.state if copied is None else copied)   # another connection, as the scorer's is
    lines, scored = [], []

    def a_score():   # what the background scorer writes after each job: a score, a count of the day's usage, a log line
        if scored:
            other.save_score(scored[0], rid, {"score": 71, "must_haves_met": 2, "must_haves_total": 3, "gaps": [],
                                              "summary": "Covers the work."})
            other.add_score_usage("claude", 1)
            other.log("score", "scored one")

    try:
        client = timing.Client("127.0.0.1", server.server_address[1], token)
        for title, before in (("first load", None), ("after one score", a_score),
                              ("after a log line only", lambda: other.log("check", "a line")),
                              ("table judged afresh", jobpass.forget), ("nothing written since", None)):
            if before:
                before()
            with costs.watch() as pick:   # the scorer's next pick, right after the write, before the page asks anything
                watch.unscored(cfg, Store(cfg.state if copied is None else copied))
            row, tok = [], ""
            for call in (CALLS[0], CALLS[1], CALLS[1] + "&token={token}", CALLS[2]):
                with costs.watch() as cost:
                    status, body, how = client.fetch(call.format(token=tok))
                if "part=list" in call and status < 400:
                    got = json.loads(gzip.decompress(body) if how == "gzip" else body)
                    tok = got.get("token", "")
                    scored[:] = [j["key"] for j in got["jobs"][:1]] if not scored else scored
                row.append(f"{call.split('/api/')[1].replace('{token}', 'T').replace('part=', '')} {cost.total:.2f}s")
            lines.append(f"{title:22} scorer's next pick {pick.total:.2f}s | " + "  ".join(row))
    finally:
        other.close()
        server.shutdown()
        server.server_close()
    return "\n".join(lines)


def report(rows: list[dict]) -> str:
    lines = []
    for n, row in enumerate(rows):
        calls = "  ".join(f"{p.split('/api/')[1]} {row['seconds'][p]:.1f}s" if p in row["seconds"]
                          else f"{p.split('/api/')[1]} failed" for p in CALLS)
        lines.append(f"{'cold' if n == 0 else 'warm':5} {calls}  (filter passes: {row['passes']}, "
                     f"writes meanwhile: {row['writes']})")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs", type=int, default=20_000, help="board jobs in the made-up state file")
    ap.add_argument("--every", type=float, default=0.5, help="seconds between writes (0: none)")
    ap.add_argument("--runs", type=int, default=2, help="times Today is loaded (the first is cold)")
    ap.add_argument("--copy", action="store_true", help="the real watchlist, over a copy of its store")
    ap.add_argument("-c", "--config", help="the watchlist for --copy (default: the usual one)")
    ap.add_argument("--cpu", action="store_true", help="CPU seconds of each call, one at a time, instead of the clock")
    ap.add_argument("--profile", action="store_true", help="with --cpu: where each call after a write spends its time")
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        if args.copy:
            path = config.locate(args.config)
            state = copied = timing.copy_store(config.load(path).state, Path(tmp) / "state.db")
        else:
            path = Path(tmp) / "jobwatch.yaml"
            seed(path, args.jobs)
            state, copied = config.load(path).state, None
        if hasattr(os, "getloadavg"):
            print(f"load average {os.getloadavg()[0]:.1f} on {os.cpu_count()} cores")
        if args.cpu:
            print(cpu_table(path, copied))
            for call in CALLS[:2] if args.profile else ():
                print(f"-- where {call} spends its time after a write\n"
                      + timing.profile_cold(path, state, call, top=18, after_write=True,
                                            after=(CALLS[0],) if "extra" in call else ()))
            return 0
        print(report(measure(path, copied, state, args.every, args.runs)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
