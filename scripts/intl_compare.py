#!/usr/bin/env python3
"""What international support (pay in other currencies, remote_country beyond the US) changes on a watchlist's stored
jobs: each open job judged by the filters under the code before it (a git ref) and under the code here. Counts only:
no job, company, place or figure is printed.

    scripts/intl_compare.py [--config WATCHLIST] [--before REF]

Each job is judged twice on each side: as stored, and with its pay read again from its posting's text (what a fresh
check of its board could give it: each board's own reader decides in the end, so that half is approximate). A change
is counted by what the job's pay is in, so a US watchlist can see that only jobs paid in another currency moved.

REF defaults to the commit before international support (the parent of the commit that added
jobwatch/homecountry.py). That code is unpacked to a temporary folder and run in a second Python. Both sides read one
copy of the state file, taken first (a check running meanwhile would otherwise change jobs between the two reads);
nothing is written to the watchlist's folder.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _verdict(r) -> list[str] | None:
    return list(r) if r else None


def _reread(job, sources):
    """The job with its pay read from its posting's text, when that text gives the pay it has (or it has none):
    a structured pay in another currency than the text's is kept as it is."""
    copy = type(job).from_dict(job.to_dict())
    copy.salary_min = copy.salary_max = None
    copy.currency, copy.pay_per = "", ""
    sources._salary(copy, copy.description)
    if job.salary_min is None:
        return copy
    same = (copy.salary_min, copy.salary_max) == (job.salary_min, job.salary_max)
    return copy if same and (job.currency or "USD") in ("", "USD") else job


def verdicts(config_path: str | None, state: str | None = None) -> dict[str, dict]:
    """{job key: the verdicts and pay labels} under whichever jobwatch this Python imports, from `state` (a copy of
    the state file) or the watchlist's own."""
    from jobwatch import config, filters, sources
    from jobwatch.store import Store

    cfg = config.load(config_path)
    out = {}
    for job, rec in Store(state or cfg.state, read_only=True).iter_jobs():
        f = cfg.filters_for(job)
        seen = (rec or {}).get("first_seen")
        again = _reread(job, sources)
        out[job.key] = {"stored": _verdict(filters.rejection(job, f, first_seen=seen)),
                        "reread": _verdict(filters.rejection(again, f, first_seen=seen)),
                        "label": job.pay(), "reread_label": again.pay(),
                        "currency": (job.currency or "USD") if job.salary_min is not None else "",
                        "reread_currency": (again.currency or "USD") if again.salary_min is not None else ""}
    return out


def _unpack(ref: str, into: Path) -> None:
    raw = subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", ref, "jobwatch"], check=True,
                         capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        tar.extractall(into, filter="data")


def default_before() -> str:
    """The parent of the commit that added jobwatch/homecountry.py."""
    added = subprocess.run(["git", "-C", str(REPO), "log", "--diff-filter=A", "--format=%H", "--",
                            "jobwatch/homecountry.py"], check=True, capture_output=True, text=True).stdout.split()
    if not added:
        raise SystemExit("intl_compare: no commit adds jobwatch/homecountry.py yet: pass --before REF")
    return f"{added[-1]}^"


def snapshot(config_path: str | None, into: Path) -> str:
    """A copy of the watchlist's state file in `into`, read from the original without writing to it."""
    from jobwatch import config

    copy = into / "state.db"
    with sqlite3.connect(f"{Path(config.load(config_path).state).resolve().as_uri()}?mode=ro", uri=True) as src, \
            sqlite3.connect(copy) as dst:
        src.backup(dst)
    return str(copy)


def before(ref: str, config_path: str | None, state: str | None = None) -> dict[str, dict]:
    """verdicts() under the code at `ref`, run in a second Python."""
    with tempfile.TemporaryDirectory() as tmp:
        _unpack(ref, Path(tmp))
        out = Path(tmp) / "verdicts.json"
        env = {**os.environ, "PYTHONPATH": tmp, "PYTHONDONTWRITEBYTECODE": "1"}
        cmd = [sys.executable, __file__, "--verdicts", str(out)] + (["--config", config_path] if config_path else []) \
            + (["--state", state] if state else [])
        subprocess.run(cmd, check=True, env=env, cwd=tmp)
        return json.loads(out.read_text(encoding="utf-8"))


def _paid(currency: str) -> str:
    return currency or "no pay"


def compare(old: dict[str, dict], new: dict[str, dict]) -> dict[str, Counter]:
    """Counts of what changed, per view ("stored", "reread"): verdicts by direction and by what the pay is in (its
    currency or no pay, and "no pay → EUR" or "USD → CAD" when the two sides differ), and pay labels the same way."""
    out = {"stored": Counter(), "reread": Counter()}
    for key in old.keys() & new.keys():
        a, b = old[key], new[key]
        for view, label, cur in (("stored", "label", "currency"), ("reread", "reread_label", "reread_currency")):
            c = out[view]
            c["jobs"] += 1
            was, now = _paid(a[cur]), _paid(b[cur])
            paid = was if was == now else f"{was} → {now}"
            if a[view] == b[view]:
                c["same"] += 1
            else:
                way = "now hidden" if a[view] is None else "now shown" if b[view] is None else "hidden by another rule"
                c[f"{way}, {paid}"] += 1
                c[f"{way}, filter {(b[view] or a[view])[0]}"] += 1
            if a[label] != b[label]:
                c[f"pay label changed, {paid}"] += 1
    return out


def report(counts: dict[str, Counter], ref: str) -> str:
    lines = [f"Compared with the code at {ref}."]
    for view, title in (("stored", "As stored"), ("reread", "With pay read again from each posting's text "
                                                            "(approximate)")):
        c = counts[view]
        lines.append(f"{title}: {c['jobs']:,} open jobs, {c['same']:,} judged the same.")
        lines += [f"  {k}: {n:,}" for k, n in sorted(c.items()) if k not in ("jobs", "same")]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", help="the watchlist (default: the one jobwatch finds)")
    p.add_argument("--before", help="the git ref to compare with (default: the commit before international support)")
    p.add_argument("--verdicts", help=argparse.SUPPRESS)  # the second Python's half: write the verdicts here
    p.add_argument("--state", help=argparse.SUPPRESS)  # ... from this copy of the state file
    args = p.parse_args(argv)
    if args.verdicts:
        Path(args.verdicts).write_text(json.dumps(verdicts(args.config, args.state)), encoding="utf-8")
        return 0
    ref = args.before or default_before()
    with tempfile.TemporaryDirectory() as tmp:
        state = snapshot(args.config, Path(tmp))
        print(report(compare(before(ref, args.config, state), verdicts(args.config, state)), ref))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
