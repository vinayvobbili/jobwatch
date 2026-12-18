"""`scores --degrees`: what reading stored fit scores with your degrees changes (degrees.py). Read only, no model.

Each job's newest score is read twice, without your education and with it: which degree requirements it then
counts as met, which numbers move and which of those cross a cut. The degree lines still unmet although you hold a
degree at their level are listed too, so a wording the patterns miss can be seen.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field

from . import degrees, scoreread


@dataclass
class Audit:
    scored: int = 0
    reconciled: list[str] = field(default_factory=list)  # jobs with a degree requirement now met
    moved: list[tuple[str, float, float]] = field(default_factory=list)  # (key, score before, score with degrees)
    missed: Counter = field(default_factory=Counter)  # unmet degree lines at or below your level: how many jobs

    def crossed(self, cut: float) -> list[tuple[str, float, float]]:
        return [m for m in self.moved if m[1] < cut <= m[2]]


def audit(rows, education) -> Audit:
    """rows: Store.newest_scores()."""
    out = Audit()
    held = max((d.level for d in education), default=0)
    for row in rows:
        out.scored += 1
        stored = json.loads(row["result"])
        before, after = scoreread.as_read(stored, ()), scoreread.as_read(stored, education)
        if after.get("reconciled"):
            out.reconciled.append(row["key"])
        if after.get("score") != before.get("score"):
            out.moved.append((row["key"], before["score"], after["score"]))
        for line in _unmet(after):
            if degrees.asks_degree(line) and min(degrees.level_in(line) or {1}) <= held:
                out.missed[line] += 1
    return out


def _unmet(fit: dict) -> set[str]:
    rows = fit.get("requirements") or []
    if not rows:
        return {str(g) for g in fit.get("gaps") or []}
    return {str(r.get("requirement", "")) for r in rows if r.get("verdict") != "met"}


def render(a: Audit, cut: float, missed: bool = False, limit: int = 20) -> list[str]:
    crossed = a.crossed(cut)
    out = [f"{a.scored} scored jobs. {len(a.reconciled)} list a degree you hold as a gap (read as met), "
           f"{len(a.moved)} of them get a different number, {len(crossed)} of those move to {cut:g} or above."]
    for key, old, new in sorted(crossed, key=lambda m: -m[2])[:limit or None]:
        out.append(f"  {old:g} -> {new:g}  {key}")
    if missed:
        out.append(f"Degree lines still a gap: {sum(a.missed.values())} ({len(a.missed)} wordings)")
        out += [f"  {n}x {line}" for line, n in a.missed.most_common(limit or None)]
    return out
