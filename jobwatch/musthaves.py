"""How many stored fit scores read a posting's requirements as optional: counts only, nothing changed or sent.

A scorer marks each requirement it pulls from a posting must-have or nice-to-have, and a score with no must-have at
all ("must-haves 0/0") on a posting that has a requirements section most likely read that section as optional. Its
reading of the screening asks (aireading.py) then came from the same call, so a people-management ask the posting
requires can read as not required, and knockouts took its word (see knockout.disputed). This counts both over every
job's newest score, so the size of it is known before anything is scored again.
"""

from __future__ import annotations

import json
from collections import Counter

from . import aireading, knockout

# What each count means, in the order printed
LABELS = {
    "scores": "jobs with a fit score",
    "no_must": "with no must-have at all",
    "no_must_with_section": "  of them on a posting with a requirements section",
    "reading": "with the scorer's reading of the screening asks",
    "managing_not_required": "  reading a people-management ask as not required",
    "managing_disputed": "  while a requirement line asks it (the pattern), now checked by a model",
}


def row(fit: dict, description: str) -> dict[str, bool]:
    """What one score shows, as flags of LABELS' keys."""
    needs = knockout.need_lines(description or "")
    asks = aireading.asks(fit, "managing")
    no_must = not (fit.get("must_haves_total") or 0)
    return {"scores": True, "no_must": no_must, "no_must_with_section": no_must and bool(needs),
            "reading": aireading.of(fit) is not None,
            "managing_not_required": bool(asks) and not any(a.get("required") for a in asks),
            "managing_disputed": bool(knockout.disputed(description or "", fit))}


def tally(pairs) -> Counter:
    """Counts of LABELS' keys over (fit, posting text) pairs."""
    out: Counter = Counter({k: 0 for k in LABELS})
    for fit, text in pairs:
        out.update(k for k, on in row(fit, text).items() if on)
    return out


def detail(fit: dict, description: str) -> dict:
    """One job's: its must-have count, the reading's people-management asks and the disputed lines."""
    return {"must_haves": fit.get("must_haves_total") or 0, "reading": aireading.of(fit) is not None,
            "managing_asks": [{"required": bool(a.get("required")), "quote": a.get("quote")}
                              for a in aireading.asks(fit, "managing")],
            "disputed": knockout.disputed(description or "", fit)}


def for_store(store, statuses: tuple[str, ...] | None = None) -> Counter:
    """tally over every job's newest stored score (only jobs in these statuses, when given)."""
    rows = {r["key"]: r["result"] for r in store.newest_scores()}
    pairs = ((json.loads(rows[job.key]), job.description) for job, record in store.jobs_with_keys(list(rows))
             if statuses is None or record.get("status") in statuses)
    return tally(pairs)


def lines(counts: Counter) -> list[str]:
    return [f"{LABELS[k]}: {counts[k]}" for k in LABELS]
