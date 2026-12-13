"""Reading the posting text of candidate jobs that have none, from their own links, so the scorer can take them.

A job can only be fit-scored with its posting's text. A board's job normally comes with it, but some do not: a board
that refused the read (the next check reads it again, only if its search still lists the job), a job whose title
the watchlist did not want when it was listed, one whose text `prune` dropped (prune.py), a job an alert named whose
link opens a company's posting. Left alone, such a job sits on Today unscored until the person reads it by hand,
often after the posting has closed.

`fetch` runs at every check (watch.fetch_all) and as `jobwatch text-fetch`: it takes the candidates (queued jobs and
Today's, which is open and passes every filter) with no text and a link to a company's board or careers page,
newest first, and reads each one's posting (sources.posting: one request). A posting that is gone marks the job closed
(the check's second look confirms it); one that can't be read is tried again after `every`. LinkedIn and Indeed links
are never read here (the person's browser reads those: autoread.py), and the scorer takes a job with text by
itself, so nothing here scores.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from . import alerts, filltext, linkedin, sources
from .models import Job
from .store import MANUAL, Store

CAP = 40                    # postings read per run: one request each, and the rest wait for the next run
TRIED_EVERY = timedelta(days=1)  # a posting that couldn't be read is not tried again sooner
_TRIED = "text:"            # read_tried's key prefix for a try here (the extension's tries are keyed by the job)


@dataclass
class Fetched:
    candidates: int = 0   # jobs with no text that could be read
    waiting: int = 0      # of those, tried lately or past the cap
    filled: list[Job] = field(default_factory=list)
    gone: list[Job] = field(default_factory=list)      # the posting is gone: marked closed
    unread: list[Job] = field(default_factory=list)    # couldn't be read now
    dry_run: bool = False

    def to_dict(self) -> dict:
        return {"candidates": self.candidates, "waiting": self.waiting, "filled": len(self.filled),
                "gone": len(self.gone), "unread": len(self.unread), "dry_run": self.dry_run}


def _readable(job: Job) -> bool:
    """A link jobwatch may read: a board's or a company's page, never LinkedIn's or Indeed's."""
    link = job.posting_url or job.url
    host = urlparse(link if "//" in link else f"https://{link}").netloc.lower()
    return bool(link) and not filltext.browser_site(link) and not linkedin.job_id(link) \
        and not any(host == s or host.endswith(f".{s}") for s in alerts.UNREAD_SITES)


def _newest(pair: tuple[Job, dict]) -> str:
    """Newest first (as a sort key on the reverse): the posting's date, else the day jobwatch first saw it."""
    job, rec = pair
    return (job.posted.isoformat() if job.posted else "") or rec.get("first_seen") or ""


def candidates(cfg, store: Store) -> list[tuple[Job, dict]]:
    """The jobs worth reading, queued ones first (about to be applied to), then Today's, each group newest first:
    open, no posting text, a link to read. Today's are the jobs that pass every filter."""
    from .watch import _matching, closed_why, scorable  # watch imports a great deal
    queued = [(j, r) for j, r in store.jobs(("queued",)) if not closed_why(r)]
    today = [(e.job, e.record) for e in _matching(cfg, store, ("new", "shown"))[0] if not closed_why(e.record)]
    out = []
    for group in (queued, today):
        out += sorted([(j, r) for j, r in group if not j.description.strip() and scorable(j) and _readable(j)
                       and (j.source != MANUAL or j.url)], key=_newest, reverse=True)
    return out


def fetch(cfg, store: Store, get=None, limit: int = CAP, dry_run: bool = False, every: timedelta = TRIED_EVERY,
          now: datetime | None = None) -> Fetched:
    """Read the postings of `candidates`, up to `limit`, none tried within `every`. dry_run: nothing is requested or
    recorded; the counts say how many would be read."""
    now = now or datetime.now(UTC)
    tried = store.read_tried()
    out = Fetched(dry_run=dry_run)
    taken = 0
    for job, _ in candidates(cfg, store):
        out.candidates += 1
        when = tried.get(_TRIED + job.key)
        if (when and now - datetime.fromisoformat(when) < every) or taken >= limit:
            out.waiting += 1
            continue
        taken += 1
        if dry_run:
            out.filled.append(job)  # would be read
            continue
        try:
            posting = sources.posting(job.posting_url or job.url, get)
        except sources.NotFound:
            store.set_closed(job.key, True)
            store.set_read_tried(_TRIED + job.key, "gone")
            out.gone.append(job)
            continue
        except sources.SourceError:
            posting = None
        if posting and posting.description.strip():
            store.set_description(job.key, posting.description, posting)
            out.filled.append(job)
        else:
            store.set_read_tried(_TRIED + job.key, "unread")
            out.unread.append(job)
    return out


def line(r: Fetched) -> str:
    """The Activity line: "Read the posting text of 12 jobs that had none (1 gone)"."""
    n = len(r.filled)
    return f"Read the posting text of {n} job{'s' * (n != 1)} that had none" + (f" ({len(r.gone)} gone)" if r.gone
                                                                              else "")


def text(r: Fetched, applied: bool = False) -> str:
    verb = "read" if applied else "would be read"
    out = [f"{r.candidates} candidate job(s) have no posting text and a link to a company's board or page "
           f"(LinkedIn and Indeed are never read here).",
           f"{len(r.filled)} {verb}" + (f", {len(r.gone)} gone, {len(r.unread)} couldn't be read" if applied else "")
           + f"; {r.waiting} wait for the next run (tried lately, or past the cap)."]
    if not applied and r.filled:
        out.append("To read them: `jobwatch text-fetch --apply` (up to --limit a run; the page scores them after).")
    return "\n".join(out)
