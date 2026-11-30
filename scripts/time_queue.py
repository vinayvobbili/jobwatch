#!/usr/bin/env python3
"""Time the Queue tab's second call (GET /api/queue?part=extra: pay, advice, the Why row and bottom line of every
card), cold and warm, and say where the time goes.

    scripts/time_queue.py [--jobs 20000] [--queued 31] [--unscored 6] [--runs 3] [--profile]
    scripts/time_queue.py --copy [-c WATCHLIST] [--runs 3] [--profile]

By default it seeds a throwaway watchlist with N board jobs (Initech, Globex and Umbrella, in invented towns) and a
queue of Q jobs, some of them unscored and some at a company with a nearby office (what makes the advice look through
every job it has seen). With --copy it reads the real watchlist's store through a copy made in a temporary folder
(`jobwatch timing --copy` does the same), so the real files are never written. The first run is the cold one: this
process is new and nothing is remembered. The next ones are warm. The seconds are CPU seconds (they don't grow when
the computer is busy with something else). --profile adds how long each stage of the call took.
"""

import argparse
import cProfile
import json
import pstats
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from jobwatch import config, timing
from jobwatch.models import Job
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.web import App

COMPANIES = ("initech", "globex", "umbrella")
BOARDS = 100  # companies the jobs are spread over: initech0, globex1, umbrella2, initech3...
HOME = "Springfield"
TOWNS = (HOME, "Shelbyville", "Ogdenville", "Capital City")
POSTING = "Build and run machine learning services. " * 150  # a posting's text, about 6 KB
TITLES = ("Automation Engineer", "Account Executive", "Cloud Engineer", "Office Manager")
WATCHLIST = (
    "companies:\n  - greenhouse:initech\nstate: state.db\ncache: cache\nfetch_every: off\nresume: cv.md\n"
    f"keywords:\n  Python: 2\nfilters:\n  locations: [{HOME}, remote]\n  nearby_offices: [Globex]\n"
    "pay: {target: 170000-240000, floor: 150000}\n")
# What the advice and the Why row read, as stages of the call: (label, a function the profile lists them by)
STAGES = (("tech jobs seen at each company (nearby offices)", "tech_seen"),
          ("why each job has no score", "unscored_reasons"),
          ("pay sources", "_pay"), ("worth", "worth"), ("advice and bottom line", "_advice"),
          ("what Prepare saved", "state"))


def board(i: int) -> str:
    """The job's board: each fifth is the company's own (globex), the rest numbered (globex7), so a company's tech
    jobs in your town are counted for it (a numbered board is a company of its own)."""
    return COMPANIES[i % 3] if i % 5 == 0 else f"{COMPANIES[i % 3]}{i % BOARDS}"


def seed(path: Path, jobs: int, queued: int, unscored: int) -> None:
    """A watchlist at `path` and, next to it, a state file with `jobs` board jobs, `queued` of them queued (the
    first `unscored` with no fit score; every third is at Globex, on-site elsewhere, so advice asks for the office
    proof)."""
    path.write_text(WATCHLIST)
    (path.parent / "cv.md").write_text("Python, machine learning, services")
    cfg = config.load(path)
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    store = Store(cfg.state)
    posted = datetime.now(UTC) - timedelta(days=5)
    try:
        with store.db:
            for i in range(jobs):
                far = i < queued and i % 3 == 0
                job = Job(source="greenhouse", company="globex" if far else board(i), id=str(i),
                          company_name="Globex" if far else "", title=TITLES[i % 4] if i >= queued else f"Engineer {i}",
                          url=f"https://boards.example/{i}", locations=["Austin, TX"] if far else [TOWNS[i % 4]],
                          description=POSTING, posted=posted, salary_max=200_000 if i % 2 else None)
                status = "queued" if i < queued else "new"
                store.db.execute("INSERT INTO jobs (key, source, company, data, first_seen, last_seen, status, "
                                 "status_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                 (job.key, job.source, job.company, json.dumps(job.to_dict()),
                                  f"2026-01-{i % 28 + 1:02d}", "2026-11-25", status, f"2026-11-{i % 28 + 1:02d}"))
        for i in range(unscored, queued):
            store.save_score(f"greenhouse:{'globex' if i % 3 == 0 else board(i)}:{i}", rid,
                             {"score": 60 + i % 35, "must_haves_met": 3, "must_haves_total": 4, "gaps": [],
                              "summary": f"Covers the services work in posting {i}."})
    finally:
        store.close()


def stage_times(stats: pstats.Stats) -> dict[str, float]:
    """Seconds spent in (and under) each of STAGES' functions, by their label; 0 for one that never ran."""
    out = dict.fromkeys((label for label, _ in STAGES), 0.0)
    for (_, _, name), (_, _, _, cum, _) in stats.stats.items():
        for label, func in STAGES:
            if name == func:
                out[label] = max(out[label], cum)
    return out


def call(app: App) -> dict:
    return app.get_queue({"part": ["extra"]})


def run(app: App, runs: int, profile: bool) -> list[tuple[float, dict[str, float]]]:
    """(seconds, the stages' seconds) for each run of the second call, the first being the cold one. Seconds of this
    process's CPU, not the clock's: the call is one thread's work, and the clock also counts whatever else the
    computer is busy with."""
    out = []
    for _ in range(runs):
        prof = cProfile.Profile(time.process_time)
        start = time.process_time()
        if profile:
            prof.runcall(call, app)
        else:
            call(app)
        took = time.process_time() - start
        out.append((took, stage_times(pstats.Stats(prof)) if profile else {}))
    return out


def report(rows: list[tuple[float, dict[str, float]]], cards: int) -> str:
    lines = []
    for n, (took, stages) in enumerate(rows):
        lines.append(f"{'cold' if n == 0 else 'warm':5} {took:6.2f}s  ({cards} cards)")
        lines += [f"        {s:5.2f}s  {label}" for label, s in stages.items() if s >= 0.005]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs", type=int, default=20_000, help="board jobs in the made-up state file")
    ap.add_argument("--queued", type=int, default=31, help="of them, jobs on the queue")
    ap.add_argument("--unscored", type=int, default=6, help="of the queued, jobs with no fit score")
    ap.add_argument("--runs", type=int, default=3, help="times the call is made (the first is cold)")
    ap.add_argument("--profile", action="store_true", help="also say how long the stages of the call took "
                    "(the profiler slows every call down)")
    ap.add_argument("--copy", action="store_true", help="the real watchlist, over a copy of its store")
    ap.add_argument("-c", "--config", help="the watchlist for --copy (default: the usual one)")
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        if args.copy:
            path = config.locate(args.config)
            copied = timing.copy_store(config.load(path).state, Path(tmp) / "state.db")
            app = timing.copy_app(path, copied)
        else:
            path = Path(tmp) / "jobwatch.yaml"
            seed(path, args.jobs, min(args.queued, args.jobs), min(args.unscored, args.queued))
            app = App(path)
        rows = run(app, args.runs, args.profile)
        print(report(rows, len(call(app))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
