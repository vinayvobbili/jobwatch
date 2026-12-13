"""`jobwatch text-cover`: how many of Today's candidate jobs have their posting text, a fit score and a recent look.

A job is a candidate when it is open and passes every filter Today uses (what `watch._matching` returns for new and
shown jobs). Each is counted by where it came from (a board's source, or the alert or list that named it), whether
it has posting text, whether text was dropped by prune (`slim`), whether it has a fit score, how old it is since
jobwatch first saw it, and whether its posting was ever checked to still be up. Counts only: no company, title or pay
is printed, so the report is safe to paste anywhere. Read-only.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

from . import filltext
from .store import MANUAL, Store

STALE_DAYS = 30  # a candidate first seen longer ago than this is counted as old


def kind(job, rec: dict) -> str:
    """Where a candidate came from: its board's source (workday, eightfold...), or for a job from an alert, a list or
    a link its `via` (linkedin-alert, ladders-list...), or the site its link opens."""
    if job.source != MANUAL:
        return job.source
    return str(rec.get("via") or "") or filltext.browser_site(job.url) or "manual"


@dataclass
class Count:
    total: int = 0
    no_text: int = 0        # no posting text
    pruned: int = 0         # of those, the text prune dropped (slim)
    unscored: int = 0       # no fit score at all
    unscored_text: int = 0  # unscored though it has text (the scorer is behind, or it failed)
    old: int = 0            # first seen more than STALE_DAYS ago
    old_unchecked: int = 0  # of those, never checked to still be posted
    no_date: int = 0        # no posting date

    def to_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class Cover:
    kinds: dict[str, Count] = field(default_factory=lambda: defaultdict(Count))

    def total(self) -> Count:
        out = Count()
        for c in self.kinds.values():
            for k, v in c.__dict__.items():
                setattr(out, k, getattr(out, k) + v)
        return out

    def to_dict(self) -> dict:
        return {"total": self.total().to_dict(), "kinds": {k: c.to_dict() for k, c in sorted(self.kinds.items())}}


def survey(cfg, store: Store, now: datetime | None = None) -> Cover:
    """Count Today's candidates (and the queued jobs, which are candidates by hand) as described above."""
    from .watch import _matching, closed_why  # watch imports a great deal: only when a report is asked for
    now = now or datetime.now(UTC)
    checked = store.posting_checked()
    entries, _ = _matching(cfg, store, ("new", "shown"))
    out = Cover()
    for e in entries:
        if closed_why(e.record):
            continue
        job, rec = e.job, e.record
        c = out.kinds[kind(job, rec)]
        c.total += 1
        text = bool(job.description.strip())
        if not text:
            c.no_text += 1
            c.pruned += bool(rec.get("slim"))
        if e.fit is None:
            c.unscored += 1
            c.unscored_text += text
        c.no_date += not job.posted
        seen = rec.get("first_seen")
        if seen and (now - datetime.fromisoformat(seen)).days > STALE_DAYS:
            c.old += 1
            c.old_unchecked += job.key not in checked
    return out


def text(cover: Cover) -> str:
    cols = [("candidates", "total"), ("no text", "no_text"), ("pruned", "pruned"), ("unscored", "unscored"),
            ("unscored with text", "unscored_text"), (f"first seen over {STALE_DAYS} days ago", "old"),
            ("of those never checked", "old_unchecked"), ("no posting date", "no_date")]
    out = ["Today's candidates (open, passing every filter), counted by where they came from:"]
    for name, c in [*sorted(cover.kinds.items(), key=lambda p: -p[1].total), ("all", cover.total())]:
        out.append(f"  {name}: " + ", ".join(f"{label} {getattr(c, attr)}" for label, attr in cols))
    return "\n".join(out)
