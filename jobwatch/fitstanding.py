"""Where a fit score stands among your own scored jobs ("top 4%"), for the label beside a score's ring.

The AI scorer's numbers run high, so a score of 92 may be nothing special among your own. What ranks is the order, so
the page says how a score ranks among every job of yours with a score that isn't marked closed. The score itself is
never changed. Scores that tie share the better standing (the rank of the first of them). Only the top TOP_SHARE
percent get a label, and none shows until MIN_SCORED jobs are scored: with fewer, the standing is noise.
"""

from __future__ import annotations

import math

MIN_SCORED = 20   # fewer scored jobs than this: no standing is shown
TOP_SHARE = 25    # a standing is shown only when it is in the top this many percent


def table(scores: list[float]) -> dict:
    """{"n": how many scores, "top": {whole score: percent}} for the whole scores that stand in the top TOP_SHARE
    percent ("top": 4 means the best 4% of your scored jobs). "top" is empty below MIN_SCORED scores."""
    n = len(scores)
    out: dict[int, int] = {}
    if n >= MIN_SCORED:
        whole = sorted((round(s) for s in scores), reverse=True)
        for rank, score in enumerate(whole, 1):
            pct = max(1, math.ceil(rank * 100 / n))
            if pct > TOP_SHARE:
                break
            out.setdefault(score, pct)  # the first of equal scores has the best rank: they share it
    return {"n": n, "top": out}
