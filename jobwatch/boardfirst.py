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

A job whose text the extension already read, at a company whose board isn't watched, is looked up the same way
(`backfill_text`, at every check after the textless backfill): same resolver, same pacing, same memory of what was
tried lately, same skip of an agency's listing, same rule of exactly one title match. Only the jobs that matter are
looked at (TEXT_SCOPES). A match gives the job the company's posting as its link, keeps LinkedIn or Indeed as the
second link (alert_url) and the company page's text only when it is at least as complete as the one read; an applied
or in-process job keeps its text and its notes, and only its link moves. `relink` still gives the rest of the jobs
with text the link of a posting kept from a watched board.

`held` keeps a job the backfill hasn't looked for yet out of the read queue for a while (HOLD), so the board is
always tried first. `report` is `jobwatch board-first`: how the jobs the extension would read fall, read-only.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from . import alerts, filltext, linkedin, scorestate, sources, suggest
from .models import Job
from .store import MANUAL, STAGES, Store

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


_LISTED_LINK = re.compile(r"Listed on an? [^:\n]*: (https?://[^\s\"'<>]+)")


def alert_link(rec: dict) -> str:
    """The LinkedIn or Indeed link a job came in by, when its own link is now the company's posting, else "": the one
    kept with the job (store.set_alert_url), or for a job matched before that was kept, the link in the note saying so.
    The card shows it as a second link; the title opens the company's posting."""
    if kept := str(rec.get("alert_url") or "").strip():
        return kept
    note = str(rec.get("note") or "")
    found = _NOTED_LINK.search(note)
    if found and filltext.browser_site(found.group(1)):
        return found.group(1)
    # A job a list page (Ladders) only references: its page is in the note, never the job's link (alerts.reference_note)
    listed = _LISTED_LINK.search(note)
    return listed.group(1).rstrip(".,;)") if listed else ""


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


# -- the backfill for jobs that already have text: `jobwatch board-first --text`

IN_PROCESS = ("applied", "screening", "interviewing", "offer")  # an application under way
TEXT_SCOPES = {  # which jobs with text the backfill looks at
    "mine": "the queued ones, applications under way, and Today's new or shown jobs at or above a good fit",
    "queued": "the queued ones",
    "all": "every new, shown, queued or under-way one",
}


def text_scope(cfg, store: Store, scope: str = "mine") -> list[tuple[Job, dict]]:
    """(job, record) pairs of the open jobs added by hand or from an alert or list that have their posting text
    and a LinkedIn or Indeed link, in this scope (TEXT_SCOPES). `mine`'s Today jobs are the new or shown ones the
    filters pass with a fit score at or above the good fit (referrals.good_fit: filters.min_fit, else the fit chip)."""
    if scope not in TEXT_SCOPES:
        raise ValueError(f"the scope is one of {', '.join(TEXT_SCOPES)}")
    rows = [(j, rec) for j, rec in store.linkedin_indeed_jobs() if filltext.browser_site(j.url)]
    if scope == "queued":
        return [(j, rec) for j, rec in rows if rec["status"] == "queued"]
    if scope == "all":
        return [(j, rec) for j, rec in rows if rec["status"] in (*filltext.STATUSES, *IN_PROCESS)]
    from . import referrals, watch  # watch imports this module

    today = [j for j, rec in rows if rec["status"] in ("new", "shown")]
    good: set[str] = set()
    if today:
        fits, cut = watch.job_fits(cfg, store), referrals.good_fit(cfg)
        passing = {v.key for v in watch.judged_pass(cfg, store).verdicts if v.kind is None}
        good = {j.key for j in today if j.key in passing and ((fits.get(j.key) or {}).get("score") or 0) >= cut}
    return [(j, rec) for j, rec in rows if rec["status"] in ("queued", *IN_PROCESS) or j.key in good]


@dataclass
class TextBackfill:
    scope: str = "mine"
    candidates: int = 0      # jobs in scope
    tried: int = 0           # looked for on the company's board this run (asking it)
    waiting: int = 0         # not tried: looked for lately, past the cap, or their company wasn't looked up
    would_look: int = 0      # without `live`: jobs the backfill would ask a board for
    agency: int = 0          # an agency's listing that doesn't name its client: no board is the client's
    new_board: int = 0       # of the matches, the ones on a board that isn't watched (a suggestion to watch it)
    keys: list[str] = field(default_factory=list)         # the jobs matched (relinked)
    filled: list[Job] = field(default_factory=list)       # their postings as found on the company's board
    text_taken: list[str] = field(default_factory=list)   # of those, the jobs that took the page's text
    stale: int = 0           # scored jobs marked stale because their text changed
    dry_run: bool = False
    live: bool = True        # False: only the postings already kept for watched boards were looked at (asks nothing)
    buckets: Counter = field(default_factory=Counter)     # the jobs in scope by BUCKETS


def _bucket(resolver: alerts._Resolver, job: Job) -> tuple[str, str]:
    """(the BUCKETS key, the board known for the company as source:board or "") of a job: what jobwatch knows of its
    company's board, asking nothing."""
    if alerts.unresolvable(job):
        return "agency", ""
    if watched := resolver.watched(job.display_company):
        return "watched", f"{watched[0][0]}:{watched[0][1]}"
    key = linkedin._bare(job.display_company)
    if known := resolver.known.get(key):
        return "known", known
    return ("none" if key in resolver.none_found else "unknown"), ""


def backfill_text(cfg, store: Store, page=None, scope: str = "mine", limit: int = alerts.BACKFILL_CAP,
                  dry_run: bool = False, every: timedelta = alerts.BACKFILL_EVERY,
                  lookups: int = alerts.BACKFILL_LOOKUPS, live: bool = True) -> TextBackfill:
    """Look for the LinkedIn and Indeed jobs that already have text (TEXT_SCOPES) on their companies' own boards, as
    alerts.backfill does for the ones with none: a watched board's kept postings first (asking nothing), else the
    board, found by looking up the company under its name (up to `lookups` companies a run; what's found, or that
    nothing is, is kept, and a company with none isn't looked up again for alerts.LOOKUP_AGAIN), searched for the
    title. Up to `limit` jobs a run, none looked for within `every` (the backfill's memory of what it tried).
    An agency's listing that doesn't name its client is left alone (alerts.unresolvable), and so is a job whose title
    matches two postings, or one in another place (the same rules as the textless backfill).

    A job matched gets the posting as its link, keeps its LinkedIn or Indeed link as alert_url, and gets a note saying
    so. It takes the posting's text, pay and places only when the page's text is at least as complete as the one it
    has (and not an applied or in-process job's: the posting seen then is the one that matters; those keep their notes
    and status too, and only their link moves). A job whose text changed has its score marked stale (scored again by
    a decision, never here). dry_run: nothing is recorded. live=False: asks no board (a read-only report)."""
    out = TextBackfill(scope=scope, dry_run=dry_run, live=live)
    resolver = alerts._Resolver(cfg.boards, page, store, lookups=lookups, remember=not dry_run)
    tried_at, now, changed = store.backfill_tried(), datetime.now(UTC), []
    jobs = text_scope(cfg, store, scope)
    out.candidates = len(jobs)

    def take(job: Job, rec: dict, found: Job, watched: bool):
        page_text, read = found.description.strip(), job.description.strip()
        acted = rec["status"] in STAGES
        new_text = not acted and bool(page_text) and page_text != read and len(page_text) >= len(read)
        out.keys.append(job.key)
        out.filled.append(found)
        out.new_board += not watched
        if new_text:
            out.text_taken.append(job.key)
        if dry_run:
            return
        how = (" (its text, pay and place now come from the posting)" if new_text else
               " (kept the text already read: the posting's is no fuller)" if page_text and page_text != read else "")
        store.set_alert_url(job.key, job.url)
        if not acted:  # an application under way keeps its notes untouched
            store.add_note(job.key, f"Posting found on the company's board; the alert's link was {job.url}{how}")
        store.set_url(job.key, alerts.board_link(found))
        if new_text:
            store.set_description(job.key, found.description, found)
            changed.append(job.key)
        if not watched and (filled := store.job(job.key)):
            suggest.record(store, cfg.boards, filled)  # its board, with a job of theirs on it: a suggestion

    for job, rec in jobs:
        bucket, _ = _bucket(resolver, job)
        out.buckets[bucket] += 1
        if bucket == "agency":
            out.agency += 1
            continue
        # A watched board's jobs are kept: the one with the title is found there at once, asking nothing
        if bucket == "watched" and (kept := alerts.kept_match(store, resolver.watched(job.display_company), job)[1]) \
                and kept.url:
            take(job, rec, kept, True)
            if not dry_run:
                store.set_backfill_tried(job.key)
            continue
        if ((tried := tried_at.get(job.key)) and now - datetime.fromisoformat(tried) < every) or out.tried >= limit:
            out.waiting += 1
            continue
        if not live:
            out.would_look += 1
            continue
        try:
            found = resolver.on_board(job.listed_title, job.display_company, ", ".join(job.locations), strict=True)
        except sources.SourceError:
            found = None  # the board didn't answer: both the link and the text stay
        if not found and linkedin._bare(job.display_company) in resolver.deferred:
            out.waiting += 1  # its company wasn't looked up: next run
            continue
        out.tried += 1
        if found and not linkedin.places_agree(job.locations, found.locations):
            found = None  # the same title somewhere else: another opening, or nobody can tell
        if not dry_run:
            store.set_backfill_tried(job.key)
        if found and found.url:
            take(job, rec, found, bool(resolver.watched(job.display_company)))
    if changed:
        out.stale = scorestate.mark_text_changed(cfg, store, changed, "the posting's text changed: taken from the "
                                                                      "company's own board")
    return out


def text_line(r: TextBackfill) -> str:
    """The Activity line for what the text backfill did: "Matched 2 LinkedIn/Indeed jobs that already had text to the
    company's own board (1 took its text)"."""
    n = len(r.keys)
    return (f"Matched {n} LinkedIn/Indeed job{'s' * (n != 1)} that already had text to the company's own board"
            + (f" ({len(r.text_taken)} took its text)" if r.text_taken else ""))


def text_summary(r: TextBackfill) -> str:
    """What the text backfill did (`jobwatch board-first --text`), in a line or two, then each job matched."""
    n, would = len(r.keys), "would be " if r.dry_run else ""
    out = (f"{'Dry run: nothing recorded. ' if r.dry_run else ''}{r.candidates} LinkedIn/Indeed job(s) with text "
           f"in scope ({TEXT_SCOPES[r.scope]}). Looked for {r.tried} on their companies' boards: {n} {would}relinked"
           f" ({len(r.text_taken)} {would}taking the page's text)")
    out += f", {r.waiting} waiting for a later run (tried lately, or past the cap)" if r.waiting else ""
    out += f", {r.agency} agency listing(s) skipped." if r.agency else "."
    return "\n".join([out, *(f"  {f.display_company}: {f.title}  ({f.url})"
                             + ("  [text from the page]" if k in r.text_taken else "")
                             for k, f in zip(r.keys, r.filled, strict=True))])


def text_section(r: TextBackfill) -> list[str]:
    """The report's lines for the jobs that already have text: what the backfill would do, asking nothing."""
    out = ["", f"{r.candidates} job(s) that already have text, in the text backfill's scope "
               f"({r.scope}: {TEXT_SCOPES[r.scope]}):"]
    if not r.candidates:
        return out
    out += [f"  {len(r.keys):4}  would be relinked now, from the postings kept for watched boards "
            f"({len(r.text_taken)} taking the page's text)",
            f"  {r.would_look:4}  would be looked for on their companies' boards at a check, a few a run "
            "(`jobwatch board-first --text` looks now, writing nothing)",
            f"  {r.waiting:4}  looked for lately, or tried the past day",
            f"  {r.agency:4}  an agency's listing that doesn't name its client: skipped",
            "        by what is known of the company's board: "
            + (", ".join(f"{r.buckets[b]} {b}" for b in BUCKETS if r.buckets[b]) or "none")]
    return out


def text_dict(r: TextBackfill) -> dict:
    return {"scope": r.scope, "dry_run": r.dry_run, "live": r.live, "candidates": r.candidates, "tried": r.tried,
            "waiting": r.waiting, "would_look": r.would_look, "agency": r.agency, "new_board": r.new_board,
            "would_relink": len(r.keys), "stale": r.stale, "buckets": dict(r.buckets),
            "relinked": [{"key": k, "company": f.display_company, "title": f.title, "url": f.url,
                          "text_taken": k in r.text_taken} for k, f in zip(r.keys, r.filled, strict=True)]}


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
    text: TextBackfill | None = None  # what the backfill would do for the jobs that already have text (asks nothing)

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
           scope: str = "textless", text: str = "mine") -> Report:
    """How the open jobs with a LinkedIn or Indeed link (by default the ones with no posting text: new, shown or
    queued, what the extension would read; `scope` widens it, see SCOPES) fall: by what jobwatch knows of their
    company's board (BUCKETS), and for a watched board, whether the jobs kept from it have the title (OUTCOMES). A job
    whose link is already the company's posting isn't here. Nothing is written. `probe`: look up to this many companies
    (not agencies; of `bucket` alone, when given) live, as the backfill would (their boards' listings, a look-up under
    the name for one with none known; polite: robots.txt and the sources' own pacing), writing nothing either. `text`:
    the scope (TEXT_SCOPES) of the jobs that already have text, which the report says what the backfill would do for
    from what is kept, asking no board."""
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
    out.text = backfill_text(cfg, store, page, scope=text, dry_run=True, live=False)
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
            found = resolver.on_board(job.listed_title, job.display_company, ", ".join(job.locations))
        except sources.SourceError:
            row.live = "error"
            continue
        boards = resolver.looked(job.display_company) or []
        row.found = f"{boards[0][0]}:{boards[0][1]}" if boards else ""
        if not boards:
            row.live = "no board"
        elif not found:
            row.live = "not listed"
        elif why := resolver.refused(job.display_company, job.listed_title, found):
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
    if r.text:
        out += text_section(r.text)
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
            "text": text_dict(r.text) if r.text else None,
            "jobs": [{"key": x.job.key, "company": x.job.display_company, "title": x.job.title, "site": x.site,
                      "has_text": x.has_text, "queued": x.queued, "bucket": x.bucket, "board": x.board or None,
                      "outcome": x.outcome or None, "live": x.live or None, "found": x.found or None,
                      "via": x.via or None, "backfill_tried": x.tried or None} for x in r.rows]}
