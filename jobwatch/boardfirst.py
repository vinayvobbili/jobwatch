"""The company's own board first: LinkedIn and Indeed jobs with no posting text, matched to the company's posting.

A job from a LinkedIn or Indeed alert or list has no text until something reads it, and jobwatch never reads
linkedin.com or indeed.com itself: the browser extension can (autoread.py), signed in as the person. The company's
own posting is better on every count: it is the canonical text, its link is where the application goes (not Easy
Apply), the board check closes it when it comes down, and reading it costs the person's LinkedIn account nothing.
So the alerts backfill (alerts.backfill, at every check) looks for each such job on the company's own board first,
and the extension reads only what it can't place:

- a company whose board is watched: the board is searched for the title (alerts._Resolver, linkedin.on_board);
- a company with no watched board: the board found for it before (suggest.py's), else one looked up under its
  name, a few companies a run (alerts.BACKFILL_LOOKUPS), and what's found, or that nothing is, kept for days
  (alerts.LOOKUP_AGAIN), so a company isn't looked up daily;
- a recruiter's or staffing agency's listing that doesn't name its client is never looked up (alerts.unresolvable):
  no board is its client's.

A match takes the same company and the one posting there whose title agrees (linkedin.title_tier; a board only
guessed from the name needs a title of three words or more), in a place that doesn't contradict the alert's
(linkedin.places_agree); two candidates is no match. A matched job gets the posting's text and link
(alerts.fill_from_board) and keeps a note with the alert's link; with its link on the board, it drops out of the
extension's read queue and its re-check list, and the posting check closes it when it comes down.

`held` keeps a job the backfill hasn't looked for yet out of the read queue for a while (HOLD), so the board is
always tried first. `report` is `jobwatch board-first`: how the jobs the extension would read fall, read-only.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from . import alerts, filltext, linkedin, sources
from .models import Job
from .store import MANUAL, Store

HOLD = timedelta(days=2)  # a job not yet looked for on its company's board waits this long, at most, for the backfill
SAMPLE = 8                # jobs listed under each bucket in the report's text

BUCKETS = {  # report buckets, in the order the report gives them
    "watched": "the company's board is watched",
    "known": "a board was found for the company before (not watched)",
    "none": "looked up before: no board found",
    "unknown": "no board looked up yet",
    "agency": "a recruiter's or agency's listing that doesn't name its client: can't be placed",
}
OUTCOMES = {  # for a watched board, what its jobs kept in the store say; with --probe, what a live look says
    "listed": "one open posting there has the title: it would be matched",
    "ambiguous": "two or more postings there could be it: left to the extension",
    "elsewhere": "the title is there, in another place: left to the extension",
    "closed": "the title was there, and has closed",
    "not listed": "no posting there has the title",
}


def held(store: Store, now: datetime | None = None) -> set[str]:
    """The keys of the jobs from alerts or lists with no posting text that the backfill hasn't looked for on their
    company's board yet, first seen within HOLD: the read queue leaves them out until it has (or HOLD has passed, so
    a backfill that can't run never keeps a job from being read). An agency's listing is never held: it can't be
    placed."""
    now = now or datetime.now(UTC)
    return {job.key for job, rec in store.textless_alert_jobs()
            if not rec["tried_at"] and not alerts.unresolvable(job)
            and rec.get("first_seen") and now - datetime.fromisoformat(rec["first_seen"]) < HOLD}


def company_posting(job: Job, rec: dict) -> str:
    """The company's own posting of a job that came from a LinkedIn or Indeed alert or list and was matched to its
    board (sent with the card, which no longer shows a chip for it), else "". A job tracked from the board itself
    counts, as does one filled in from it (its link is now the board's), or one given its posting on the company's own
    Zoho Recruit page."""
    came_by_site = str(rec.get("via") or "").startswith(("linkedin", "indeed")) or bool(alert_link(rec))
    if not came_by_site or filltext.browser_site(job.url):
        return ""
    return job.url if job.url and (job.source != MANUAL or sources.detect(job.url) or sources.zoho_job(job.url)) \
        else ""


# The notes jobwatch wrote, before the alert's link had a place of its own, when a job's link became the board's.
_NOTED_LINK = re.compile(r"(?:the alert's link was|Found on LinkedIn:|From an? [^:\n]*:) (https?://[^\s\"'<>]+)")


def alert_link(rec: dict) -> str:
    """The LinkedIn or Indeed link a job came in by, when its own link is now the company's posting, else "": the one
    kept with the job (store.set_alert_url), or for a job matched before that was kept, the link in the note saying so.
    The card shows it as a second link; the title opens the company's posting."""
    if kept := str(rec.get("alert_url") or "").strip():
        return kept
    found = _NOTED_LINK.search(str(rec.get("note") or ""))
    return found.group(1) if found and filltext.browser_site(found.group(1)) else ""


def relink(store: Store, boards: list, dry_run: bool = False) -> list[tuple[Job, Job]]:
    """Give the jobs still linked to LinkedIn or Indeed, whose text is already kept (read by the extension, or pasted),
    the company's own posting as their link when the postings kept from a watched board have the one with their title,
    in a place that agrees (alerts.kept_match: two candidates is none). Asks no board and reads nothing, so it runs
    at every check as new postings arrive. The LinkedIn or Indeed link stays with the job (alert_link), and a note
    says so. Returns (the tracked job, its posting as found on the board). `boards`: the watchlist's."""
    resolver = alerts._Resolver(boards, None, store)
    done = []
    for job, _ in store.linkedin_indeed_jobs():
        if not filltext.browser_site(job.url) or alerts.unresolvable(job):
            continue
        if not (watched := resolver.watched(job.display_company)):
            continue
        how, found = alerts.kept_match(store, watched, job)
        if how != "listed" or not found or not found.url:
            continue
        done.append((job, found))
        if not dry_run:
            store.set_alert_url(job.key, job.url)
            store.add_note(job.key, f"Posting found on the company's board; the alert's link was {job.url}")
            store.set_url(job.key, alerts.board_link(found))
    return done


# -- the report: `jobwatch board-first`

@dataclass
class Row:
    job: Job
    site: str                # linkedin or indeed: where the extension would read it
    queued: bool             # in the extension's read queue now (autoread.candidates)
    bucket: str              # see BUCKETS
    board: str = ""          # the board known for it (source:board), watched or not
    outcome: str = ""        # see OUTCOMES: from the jobs kept for a watched board
    live: str = ""           # with probe: what looking now says (an OUTCOMES or LIVE key)
    found: str = ""          # with probe: the board the live look used (source:board)
    via: str = ""            # where it came from (linkedin-alert, indeed-list...); "" added by hand: no backfill
    tried: str = ""          # when the backfill last looked for it on its company's board, if it has
    has_text: bool = False   # its posting's text is kept (read by the extension, or pasted)


@dataclass
class Report:
    rows: list[Row] = field(default_factory=list)
    probed: int = 0          # companies looked at live
    scope: str = "textless"  # which jobs: see SCOPES

    def count(self, **match) -> int:
        return sum(all(getattr(r, k) == v for k, v in match.items()) for r in self.rows)

    def by_source(self, attr: str, **match) -> Counter:
        """How many rows have a board on each system (greenhouse, workday...), by the board in `attr`."""
        return Counter(getattr(r, attr).partition(":")[0] for r in self.rows
                       if getattr(r, attr) and all(getattr(r, k) == v for k, v in match.items()))


SCOPES = {  # which jobs the report looks at
    "textless": "the open ones with no posting text (new, shown or queued: what the extension would read)",
    "queued": "the queued ones, with or without posting text",
    "all": "every new, shown or queued one, with or without posting text",
}


def _in_scope(store: Store, scope: str) -> list[Job]:
    """The open jobs added by hand or from an alert or list in this scope (SCOPES)."""
    if scope == "textless":
        return filltext.textless(store)
    statuses = ("queued",) if scope == "queued" else filltext.STATUSES
    return [j for j, _ in store.iter_jobs(statuses) if j.source == MANUAL]


def report(cfg, store: Store, probe: int = 0, page=None, now: datetime | None = None, bucket: str = "",
           scope: str = "textless") -> Report:
    """How the open jobs with a LinkedIn or Indeed link (by default the ones with no posting text: new, shown or
    queued, what the extension would read; `scope` widens it, see SCOPES) fall: by what jobwatch knows of their
    company's board (BUCKETS), and for a watched board, whether the jobs kept from it have the title (OUTCOMES). A job
    whose link is already the company's posting isn't here. Nothing is written. `probe`: look up to this many companies
    (not agencies; of `bucket` alone, when given) live, as the backfill would (their boards' listings, a look-up under
    the name for one with none known; polite: robots.txt and the sources' own pacing), writing nothing either."""
    if bucket and bucket not in BUCKETS:
        raise ValueError(f"the bucket is one of {', '.join(BUCKETS)}")
    if scope not in SCOPES:
        raise ValueError(f"the scope is one of {', '.join(SCOPES)}")
    from . import autoread  # autoread imports this module

    queued = {e.job.key for e in autoread.candidates(cfg, store, now)}
    resolver = alerts._Resolver(cfg.boards, page, store, now=now)
    backfilled = {job.key: rec for job, rec in store.textless_alert_jobs()}
    out = Report(scope=scope)
    for job in _in_scope(store, scope):
        if not (site := filltext.browser_site(job.url)):
            continue
        rec = backfilled.get(job.key) or {}
        row = Row(job, site, job.key in queued, "agency", via=rec.get("via") or "", tried=rec.get("tried_at") or "",
                  has_text=bool(job.description.strip()))
        key = linkedin._bare(job.display_company)
        if not alerts.unresolvable(job):
            if watched := resolver.watched(job.display_company):
                row.bucket, row.board = "watched", f"{watched[0][0]}:{watched[0][1]}"
                row.outcome = alerts.kept_match(store, watched, job)[0]
            elif known := resolver.known.get(key):
                row.bucket, row.board = "known", known
            else:
                row.bucket = "none" if key in resolver.none_found else "unknown"
        out.rows.append(row)
    if probe:
        _probe(cfg, store, out, probe, page, now, bucket)
    return out


LIVE = {  # what a live look says (--probe), past OUTCOMES' listed and elsewhere
    "not listed": "the board has no one posting with the title (none, or two that could be it)",
    "guess: short title": "the board is only a guess from the name, and the title is under three words",
    "guess: not word for word": "the board is only a guess from the name, and its title isn't the same word for word",
    "no board": "no board found for the company",
    "error": "the board didn't answer",
    "past the cap": "not looked at: past --probe",
}


def _probe(cfg, store: Store, out: Report, most: int, page, now, bucket: str = "") -> None:
    """Look at up to `most` companies live (of one bucket, when given), the way the backfill would (a company looked up
    lately with no board found isn't looked up again), each row's answer in its `live`: an OUTCOMES or LIVE key.
    Nothing is kept."""
    resolver = alerts._Resolver(cfg.boards, page, store, now=now)
    seen: set[str] = set()
    for row in sorted(out.rows, key=lambda r: (not r.queued, list(BUCKETS).index(r.bucket))):
        if row.bucket == "agency" or (bucket and row.bucket != bucket):
            continue
        job, key = row.job, linkedin._bare(row.job.display_company)
        if key not in seen and len(seen) >= most:
            row.live = "past the cap"
            continue
        seen.add(key)
        try:
            found = resolver.on_board(job.title, job.display_company, ", ".join(job.locations))
        except sources.SourceError:
            row.live = "error"
            continue
        boards = resolver.looked(job.display_company) or []
        row.found = f"{boards[0][0]}:{boards[0][1]}" if boards else ""
        if not boards:
            row.live = "no board"
        elif not found:
            row.live = "not listed"
        elif why := resolver.refused(job.display_company, job.title, found):
            row.live = f"guess: {why}"
        else:
            row.live = "listed" if linkedin.places_agree(job.locations, found.locations) else "elsewhere"
    out.probed = len(seen)


def text(r: Report) -> str:
    """`jobwatch board-first`'s output: the counts by bucket, then a few jobs of each."""
    def systems(c: Counter) -> str:
        return ", ".join(f"{n} {s}" for s, n in c.most_common()) or "none"
    total, queued = len(r.rows), r.count(queued=True)
    if r.scope == "textless":
        head = (f"{total} open LinkedIn/Indeed job(s) with no posting text; {queued} in the extension's read queue now "
                "(the rest are filtered out of Today, at a watched company, or tried lately).")
    else:
        what = "queued" if r.scope == "queued" else "new, shown or queued"
        head = (f"{total} {what} LinkedIn/Indeed job(s) ({r.count(has_text=True)} with posting text), the ones whose "
                f"title doesn't open the company's own posting yet; {queued} in the extension's read queue now.")
    out = [head,
           f"{sum(bool(x.via) for x in r.rows)} came from an alert or a list, which the backfill looks for on the "
           f"company's board; {sum(bool(x.via) and not x.tried for x in r.rows)} of those it hasn't looked for yet.",
           ""]
    for b, said in BUCKETS.items():
        n = r.count(bucket=b)
        companies = len({linkedin._bare(x.job.display_company) for x in r.rows if x.bucket == b})
        out.append(f"{n:4}  {said}  ({companies} companies; {r.count(bucket=b, queued=True)} in the read queue)")
        if b == "watched" and n:
            for o in OUTCOMES:
                if m := r.count(bucket=b, outcome=o):
                    out.append(f"        {m:4}  {o}: {OUTCOMES[o]}")
            out.append(f"        boards: {systems(r.by_source('board', bucket=b))}")
        if b == "known" and n:
            out.append(f"        boards: {systems(r.by_source('board', bucket=b))}")
    if r.probed:
        out += ["", f"Looked at {r.probed} companies live, as the backfill would:"]
        for o in dict.fromkeys((*OUTCOMES, *LIVE)):  # "not listed" is in both: once, in LIVE's words
            if m := r.count(live=o):
                out.append(f"{m:4}  {o}: {LIVE.get(o) or OUTCOMES[o]}")
        out.append(f"      boards found: {systems(r.by_source('found'))}")
        out += [f"  {x.job.display_company}: {x.job.title}  [{x.found or 'no board'}]  [{x.live}]"
                for x in r.rows if x.live and x.live != "past the cap"]
    shown = SAMPLE if r.scope == "textless" else len(r.rows)  # a wider scope is a worklist: every job
    for b in BUCKETS:
        rows = [x for x in r.rows if x.bucket == b]
        if rows:
            out += ["", f"{BUCKETS[b]}:"]
            out += [f"  {x.job.display_company}: {x.job.title}"
                    + "".join(f"  [{v}]" for v in (x.board, x.outcome, x.live and f"live: {x.live}") if v)
                    + ("" if x.has_text or r.scope == "textless" else "  [no text]")
                    for x in rows[:shown]]
            if len(rows) > shown:
                out.append(f"  ... and {len(rows) - shown} more")
    return "\n".join(out)


def to_dict(r: Report) -> dict:
    return {"scope": r.scope, "total": len(r.rows), "in_read_queue": r.count(queued=True), "probed": r.probed,
            "buckets": {b: r.count(bucket=b) for b in BUCKETS},
            "watched": {o: r.count(bucket="watched", outcome=o) for o in OUTCOMES},
            "live": {o: r.count(live=o) for o in (*OUTCOMES, *LIVE) if r.count(live=o)},
            "jobs": [{"key": x.job.key, "company": x.job.display_company, "title": x.job.title, "site": x.site,
                      "has_text": x.has_text, "queued": x.queued, "bucket": x.bucket, "board": x.board or None,
                      "outcome": x.outcome or None, "live": x.live or None, "found": x.found or None,
                      "via": x.via or None, "backfill_tried": x.tried or None} for x in r.rows]}
