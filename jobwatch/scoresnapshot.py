"""`scores --save FILE` and `--since FILE`: every job's fit score as read, kept before a change to how scores are
read or worked out, and compared after it: how many moved, and which crossed a cut. Read only but for the file."""

from __future__ import annotations

import json
from pathlib import Path

from . import scoreread


def read_now(rows, education) -> dict[str, float]:
    """{job key: score as read} of Store.newest_scores()."""
    return {r["key"]: scoreread.as_read(json.loads(r["result"]), education).get("score") for r in rows}


def save(path: Path, scores: dict[str, float]) -> None:
    path.write_text(json.dumps(scores), encoding="utf-8")


def compare(before: dict, after: dict, cut: float, names: dict[str, str]) -> list[str]:
    """The lines saying what moved from `before` to `after`; names: {key: "Company: title"}."""
    moved = {k: (before[k], v) for k, v in after.items() if k in before and before[k] != v}
    up = sorted(((k, a, b) for k, (a, b) in moved.items() if a < cut <= b), key=lambda m: -m[2])
    down = sorted(((k, a, b) for k, (a, b) in moved.items() if b < cut <= a), key=lambda m: -m[2])
    out = [f"{len(moved)} scores changed ({sum(b > a for a, b in moved.values())} up, "
           f"{sum(b < a for a, b in moved.values())} down); {len(up)} moved to {cut:g} or above, {len(down)} below it."]
    out += [f"  {a:g} -> {b:g}  {names.get(k, k)}" for k, a, b in up + down]
    return out
