"""`jobwatch title-order`: what matching a wanted title's words in any order (titlematch.py) changes for a watchlist,
against the jobs already stored. Read-only: it reads the watchlist and the database and writes nothing.

For each open job judged by title rules (the watchlist's, a board's own or a track's; or the titles given with
--titles, to try some before saving them), it compares the rule as it was (each title found as written) with the
rule now. Added: titles that match now and didn't; of those, the ones that also pass every other filter (company,
exclusions, place, pay, age; not the fit score) would show on Today. Dropped: ones that matched and no longer do;
none are expected, as a title matched as written still matches."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import titlematch
from .filters import rejection
from .models import Job

SHOWN = 20  # titles listed per group in the text report


@dataclass
class Changes:
    looked: int = 0  # open jobs judged by title rules
    added: list[tuple[Job, str | None]] = field(default_factory=list)    # (job, why it's still hidden, None: shows)
    dropped: list[tuple[Job, str | None]] = field(default_factory=list)  # the same, for a title no longer matched

    @property
    def shows(self) -> list[Job]:
        return [j for j, why in self.added if why is None]

    def to_dict(self) -> dict:
        def rows(found):
            return [{"key": j.key, "company": j.display_company, "title": j.listed_title, "hidden_by": why}
                    for j, why in found]
        return {"looked": self.looked, "added": len(self.added), "added_and_shown": len(self.shows),
                "dropped": len(self.dropped), "added_jobs": rows(self.added), "dropped_jobs": rows(self.dropped)}


def compare(cfg, jobs, titles: list[str] | None = None, skip: tuple[str, ...] = ()) -> Changes:
    """The jobs (Job, the store's record) whose title rule comes out differently in any order than as written.
    titles: try these instead of each job's own. skip: leave out jobs whose key holds one of these."""
    out = Changes()
    for job, rec in jobs:
        if any(s and s.lower() in job.key.lower() for s in skip):
            continue
        f = cfg.filters_for(job)
        if titles is not None:
            f = replace(f, titles=list(titles))
        if not f.titles:
            continue
        out.looked += 1
        title = job.listed_title
        before = any(titlematch.in_order(p, title) for p in f.titles)
        now = titlematch.first(f.titles, title) is not None
        if before != now:
            # a dropped title: what hid it already, the title rule aside
            r = rejection(job, f if now else replace(f, titles=[]), first_seen=(rec or {}).get("first_seen"))
            (out.added if now else out.dropped).append((job, f"{r[0]}: {r[1]}" if r else None))
    return out


def text(c: Changes, most: int = SHOWN) -> str:
    def listed(found):
        lines = [f"  {j.display_company}: {j.listed_title}" + (f"  (still hidden by {why})" if why else "")
                 for j, why in (found[:most] if most else found)]
        return lines + ([f"  ... and {len(found) - most} more (--shown 0 or --format json lists them all)"]
                        if most and len(found) > most else [])
    out = [f"Looked at {c.looked:,} open jobs judged by title rules.",
           f"Added: {len(c.added):,} titles match in any order that didn't as written; {len(c.shows):,} of them pass "
           "every other filter too (not counting the fit score)."]
    # the ones that would show first: they're what a person sees change
    out += listed(sorted(c.added, key=lambda a: a[1] is not None))
    out.append(f"Dropped: {len(c.dropped):,}" + (" (expected only for a chip's \"SoC\", which isn't a security SOC)"
                                                  if c.dropped else ""))
    out += listed(c.dropped)
    return "\n".join(out)
