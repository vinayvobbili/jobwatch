"""Reading LinkedIn and Indeed postings by itself, slowly: which jobs the browser extension may open.

jobwatch never reads linkedin.com or indeed.com itself (the pages need the person's sign-in), and the Read posting
button has the extension read one job's page in a background tab when the person presses it. With `autoread.enabled`
the extension does the same for the jobs worth it, with nobody pressing anything, under limits that exist to keep the
person's signed-in account from looking automated (see the "Reading postings by itself" guide):

- only jobs worth reading: the server decides (`queue`) and hands the extension a short list. A job on it has no
  posting text, comes from an alert or a list, passes every filter Today uses (title, place, pay, age, fit), isn't a
  duplicate of a job already acted on, isn't snoozed, skipped, closed or being checked, wasn't tried lately and
  doesn't belong to a company whose own board jobwatch watches (that board gives the text). The company's own board
  comes first for the rest too (boardfirst.py): the alerts backfill looks for each job there, a board found under
  the company's name included, and a job it finds gets the board's text and link and so never reaches the queue; a
  job it hasn't looked for yet waits for it (boardfirst.held). The best come first.
- one job at a time, slowly and a few a day: the extension's scheduler (chrome-extension/auto-read.js) keeps the
  pace and the daily caps, and enforces the same hard ceilings as `limits` here, whatever any setting says.
- the text is stored exactly as Read posting stores it (POST /ext/posting, with `auto`), and scoring follows the
  scoring rules and caps as for any new text.

The scheduled daily posting check (watch.check_daily) can't read LinkedIn or Indeed pages either, so the same
extension also RE-CHECKS jobs it has already read (or never needed to), for being closed: `recheck_candidates`. A
re-check opens the page the same way, but only looks at its top card and its words (never saves the text or starts a
score), and reports whether the posting is closed. Rechecks share the reads' one daily budget and pace. The
order the server hands items over: open applications (re-check), queued jobs (re-check), unread jobs (read, queued
first, then Today's best), then Today's jobs (re-check, fit 70 and up first). A re-check never covers a job
verified closed, or one looked at in the last 24 hours (a re-check, or a read).

`report` takes what the extension says about a read that gave no text, a re-check's answer, a stop for the day and
the person's own pause or resume, and writes it in the Activity tab.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from . import boardfirst, closed_notice, dupes, filltext, jobpass
from .config import (
    AUTOREAD_DAILY_MAX,
    AUTOREAD_PAUSE_FLOOR,
    AUTOREAD_SPREAD,
    Config,
)
from .filters import relevance
from .localday import local_day
from .models import Job
from .store import CONFIRM_AFTER, IN_PROGRESS, MANUAL, Store, closed_state
from .watch import Entry, _group, _matching, _ranker, _seen_closed_before

RETRY = timedelta(days=3)  # a job the extension tried to read, in vain, is not handed to it again before this
RECHECK_EVERY = timedelta(hours=24)  # a posting is not looked at again (re-check or read) sooner than this
RECHECK_STRONG = 70        # a Today job with this fit or better is re-checked before the rest of Today's
QUEUE_MAX = 5              # the jobs handed over at once: the extension reads one, then asks again
SITE_LABELS = {"linkedin": "linkedin.com", "indeed": "indeed.com"}
OUTCOMES = ("no_text", "trouble", "cancelled")  # a read that gave no text, and why: all of them mark the job tried
GONE = "gone"  # the job's page says its posting was removed or can't be found: an answer about the job (_gone)
EVENTS = ("paused", "resumed", "off", "on")      # what the person or a sign of trouble did to the extension's reading
_UNKNOWN = "recheck:"  # read_tried's key prefix for a re-check that could not tell: it never holds a read off
RECHECK_LOG = "auto-read"  # the Activity entry's `by`: one entry a day, rewritten as re-checks come in
RECHECK_LINES = 30         # the closed postings an Activity entry lists


def limits(cfg: Config) -> dict:
    """What the extension may do, from the settings, never past the hard ceilings (the config already refuses a
    setting beyond them; this holds even for a Config built by hand)."""
    a = cfg.autoread
    low = max(AUTOREAD_PAUSE_FLOOR, a.pause_min)
    return {"enabled": a.enabled, "per_day": max(1, min(a.per_day, AUTOREAD_DAILY_MAX)),
            "daily_max": AUTOREAD_DAILY_MAX, "pause_min": low, "pause_max": max(low + AUTOREAD_SPREAD, a.pause_max)}


def _own_boards(cfg: Config) -> set[str]:
    """The company names (see dupes.company_key) whose own board jobwatch watches: a job there gets its text from
    the board."""
    return {n for b in cfg.boards for n in dupes.company_names(b.source, b.board, b.name)}


def _recent(tried: dict[str, str], key: str, now: datetime) -> bool:
    when = tried.get(key)
    return bool(when) and now - datetime.fromisoformat(when) < RETRY


def candidates(cfg: Config, store: Store, now: datetime | None = None) -> list[Entry]:
    """The jobs worth reading, best first: the open queued ones (oldest first: they are about to be applied to), then
    Today's, most relevant first, one per company and title (the same role posted per region reads the same). Each
    has no posting text and a LinkedIn or Indeed job page, and none is a duplicate, closed or being checked, tried
    lately, at a company whose own board is watched, or still waiting for the backfill to look for it on its
    company's board (boardfirst.held)."""
    now = now or datetime.now(UTC)
    tried = store.read_tried()
    boards = _own_boards(cfg)
    waiting = boardfirst.held(store, now)  # the company's own board is looked at first (see boardfirst.py)
    index = jobpass.acted_index(store)
    queued = []
    for job, rec in sorted(store.jobs(("queued",)), key=lambda r: r[1]["status_at"] or ""):
        rel, hits = relevance(job, cfg.keywords)
        queued.append(Entry(job, rec, rel, hits, duplicate=index.match(job, rec)))
    today, _ = _matching(cfg, store, ("new", "shown"))
    line = [*queued, *_group(sorted(today, key=_ranker(cfg)))]
    out = []
    for e in line:
        job = e.job
        if (job.source != MANUAL or job.description.strip() or not filltext.browser_site(job.url) or e.duplicate
                or e.record.get("closed") or _recent(tried, job.key, now) or job.key in waiting
                or dupes.companies(job) & boards):
            continue
        out.append(e)
    return out


def _due(job: Job, rec: dict, done: dict[str, str], tried: dict[str, str], now: datetime) -> bool:
    """Whether a job's posting may be re-checked now: a LinkedIn or Indeed job page, not verified closed (a mark seen
    once is still being checked: a second look settles it), not looked at in the last RECHECK_EVERY (a re-check, or a
    read of the posting), and not tried in vain today (an 'unknown' answer is tried again tomorrow)."""
    if not filltext.browser_site(job.url) or closed_state(rec) == "closed":
        return False
    if (at := done.get(job.key)) and now - datetime.fromisoformat(at) < RECHECK_EVERY:
        return False
    return not ((at := tried.get(_UNKNOWN + job.key)) and local_day(at) == local_day(now.isoformat()))


def recheck_candidates(cfg: Config, store: Store, now: datetime | None = None,
                       unread: set[str] = frozenset()) -> tuple[list[Job], list[Job]]:
    """The jobs to re-check for being closed: (yours, Today's). Yours: open applications first, then queued jobs, each
    the longest unlooked-at first. Today's (the jobs Today lists, past the filters, none a duplicate of a job acted
    on): fit 70 and up first, best first, then the rest, newest first, after the jobs Today left out for a closed mark
    not yet confirmed (a page that said its posting was removed: a second look settles it, see _gone), the oldest mark
    first. `unread`: jobs about to be read, which a read covers. Each is due (`_due`), and none is waiting for the check
    to look for it on its company's board (boardfirst.held): a job found there is the board check's to close."""
    now = now or datetime.now(UTC)
    done, tried = store.posting_checked(), store.read_tried()
    unread = set(unread) | boardfirst.held(store, now)

    def mine(statuses: tuple[str, ...]) -> list[Job]:
        rows = [(j, r) for j, r in store.jobs(statuses, include_closed=True)
                if j.key not in unread and _due(j, r, done, tried, now)]
        return [j for j, _ in sorted(rows, key=lambda p: (done.get(p[0].key, ""), p[0].key))]

    # Today's jobs marked closed once, on LinkedIn or Indeed (keys of jobs from an alert, a list or a link: MANUAL),
    # whose mark is old enough for a second look to count; Today itself leaves them out
    marked = store.checking_keys(("new", "shown"), (now - CONFIRM_AFTER).isoformat(timespec="microseconds"))
    settle = [j for j, r in store.rows(k for k in marked if k.startswith(f"{MANUAL}:") and k not in unread).values()
              if _due(j, r, done, tried, now)]
    today, _ = _matching(cfg, store, ("new", "shown"))
    due = [e for e in sorted(today, key=_ranker(cfg))
           if not e.duplicate and e.job.key not in unread and _due(e.job, e.record, done, tried, now)]
    strong = [e for e in due if (e.fit or {}).get("score", 0) >= RECHECK_STRONG]
    kept = {e.job.key for e in strong}
    rest = sorted((e for e in due if e.job.key not in kept), key=lambda e: e.record.get("first_seen") or "",
                  reverse=True)
    return [*mine(IN_PROGRESS), *mine(("queued",))], [*settle, *(e.job for e in [*strong, *rest])]


def queue(cfg: Config, store: Store, left: dict[str, int] | None = None, limit: int = QUEUE_MAX,
          now: datetime | None = None, recheck: bool = False) -> dict:
    """What GET /ext/read-queue answers: the limits, how many jobs wait, and up to `limit` of them, each {key, site,
    url, title, company, kind}. `left` is how many pages the extension has left today for each site (what its daily
    caps allow, reads and re-checks together: one budget): a site with none left gets no job. Off (autoread.enabled
    false): no jobs at all. The order: open applications and queued jobs to re-check, then jobs to read (queued
    first, then Today's best), then Today's jobs to re-check (kind 'recheck' items only for an extension that asks:
    `recheck`, since one that does not know the kind would read the page and save its text)."""
    lim = limits(cfg)
    out = {"enabled": lim["enabled"], "limits": lim, "waiting": 0, "jobs": []}
    if not lim["enabled"]:
        return out
    left = left or {}
    allowed = {site for site in SITE_LABELS if left.get(site, lim["per_day"]) > 0}
    reads = candidates(cfg, store, now)
    first, last = recheck_candidates(cfg, store, now, {e.job.key for e in reads}) if recheck else ([], [])
    jobs = []
    for kind, found in (("recheck", first), ("read", [e.job for e in reads]), ("recheck", last)):
        for job in found:
            site = filltext.browser_site(job.url)
            if site in allowed:
                jobs.append({"key": job.key, "site": site, "url": job.url, "title": job.title,
                             "company": job.display_company, "kind": kind})
    out["waiting"] = len(jobs)
    out["jobs"] = jobs[:max(1, min(limit, QUEUE_MAX))]
    return out


def _checked(store: Store, job: Job, closed: bool | None) -> None:
    """A re-check's answer for `job`: closed (the site's own page says so: marked closed and confirmed, as Read posting
    does, so a queued job or application becomes a notice), open (looked at: not again for 24 hours; a mark seen once
    that the site now contradicts is cleared), or unknown (nothing recorded but today's try: tomorrow again)."""
    if closed is None:
        store.set_read_tried(_UNKNOWN + job.key, "unknown")
        return
    store.set_posting_checked(job.key)
    name = filltext.SITES.get(filltext.browser_site(job.url), "The site")
    if closed:
        filltext.mark_closed(store, job.key, name)
        closed_notice.collect(store)
    else:
        store.set_posting_open(job.key)
        if store.set_closed(job.key, False):
            store.add_note(job.key, f"{name} shows it taking applications again: reopened")


def _log_recheck(store: Store, job: Job, closed: bool, said: str) -> None:
    """The day's one Activity entry for re-checks: 'Re-checked N LinkedIn/Indeed postings: M closed', with the closed
    ones listed, rewritten as each answer comes in."""
    midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)

    def merge(prev: dict | None):
        n, m = (int(x) for x in re.findall(r"\d+", prev["text"])[:2]) if prev else (0, 0)
        detail, jobs = (prev["detail"], prev["jobs"]) if prev else ([], [])
        n, m = n + 1, m + closed
        if closed:
            detail = [*detail, f"{job.display_company}: {job.title}" + (f" ({said})" if said else "")][:RECHECK_LINES]
            jobs = [*jobs, job.key]
        text = f"Re-checked {n} LinkedIn/Indeed posting{'s' * (n != 1)}: {m} closed"
        return text, detail, jobs, bool(m)
    store.log_merged("boards", RECHECK_LOG, midnight.astimezone(UTC).isoformat(timespec="microseconds"), merge)


def _report_recheck(store: Store, job: Job | None, body: dict, outcome: str, site: str, reason: str) -> dict:
    """A re-check's report: {checked: true, closed: true|false, closed_text, key, site} for a page that answered, or
    (closed missing or null, or an outcome as for a read) one that could not tell: a page that did not load, a
    sign-in or an interstitial. Only the first changes the job: an unknown page is never taken for a closed one, and the
    posting's text is never touched here."""
    if outcome and outcome not in OUTCOMES:
        raise ValueError(f"outcome is one of {', '.join(OUTCOMES)}")
    closed = body.get("closed") if body.get("checked") is True and isinstance(body.get("closed"), bool) else None
    if not job:
        return {"ok": True}
    _checked(store, job, closed)
    if closed is None:
        store.log("mail", f"Couldn't re-check {job.title} at {job.display_company}"
                  f"{f' on {site}' if site else ''}: {reason or outcome or 'the page did not say'}", ok=False,
                  jobs=[job.key])
    else:
        _log_recheck(store, job, closed, " ".join(str(body.get("closed_text") or "").split())[:120])
    return {"ok": True}


def _gone(store: Store, job: Job, said: str) -> dict:
    """The job's own page says its posting is gone (LinkedIn's "...the job posting has been removed", Indeed's "We
    can't find this page"), on a read or a re-check. The words hedge, so the first sighting marks the job as
    may-have-closed (closed, not confirmed: it leaves Today and the read queue, and the re-checks look again), and a
    later one, at least CONFIRM_AFTER after the mark, confirms it, as a board check confirms its marks. A page that
    later shows the posting again clears the mark (_checked). Never trouble, and never a read that gave no text."""
    rec = store.find(job.key)[1]
    name = filltext.SITES.get(filltext.browser_site(job.url), "The site")
    words = f' ("{said}")' if said else ""
    what = f"{job.title} at {job.display_company}"
    store.set_posting_checked(job.key)
    state = closed_state(rec)
    if state == "closed":
        return {"ok": True, "closed": "confirmed"}
    if state == "checking" and _seen_closed_before(rec["closed"]):
        store.confirm_closed([job.key])
        closed_notice.collect(store)
        store.log("mail", f"{name} still has no page for {what}{words}: closed", jobs=[job.key])
        return {"ok": True, "closed": "confirmed"}
    if store.set_closed(job.key, True):
        store.add_note(job.key, f"{name} says the posting was removed{words}: may have closed")
        store.log("mail", f"{name} no longer has {what}{words}: may have closed, looked at again in a day",
                  jobs=[job.key])
    return {"ok": True, "closed": "checking"}


def report(store: Store, body: dict) -> dict:
    """What the extension says happened, in the Activity tab (and for a read that gave no text, on the job, so it isn't
    handed over again at once): {outcome: no_text|trouble|cancelled, key, site, reason},
    {outcome: gone, key, site, gone_text} (the job's page says it was removed: see _gone; a read's or a re-check's) or
    {event: paused|resumed|off|on, reason}. A stop for the day is `paused` with the extension's own words, and is
    worth a look (notable)."""
    event, outcome = str(body.get("event") or ""), str(body.get("outcome") or "")
    reason = " ".join(str(body.get("reason") or "").split())[:300]
    site = SITE_LABELS.get(str(body.get("site") or ""), "")
    key = str(body.get("key") or "")
    job = store.job(key) if key else None
    if outcome == GONE:
        return _gone(store, job, " ".join(str(body.get("gone_text") or "").split())[:200]) if job else {"ok": True}
    if body.get("checked") is True or body.get("kind") == "recheck":
        return _report_recheck(store, job, body, outcome, site, reason)
    if outcome:
        if outcome not in OUTCOMES:
            raise ValueError(f"outcome is one of {', '.join(OUTCOMES)}")
        if job:
            store.set_read_tried(job.key, outcome)
        what = f"{job.title} at {job.display_company}" if job else "a posting"
        store.log("mail", f"Couldn't read {what}{f' from {site}' if site else ''}: {reason or outcome}", ok=False,
                  jobs=[job.key] if job else [])
        return {"ok": True}
    if event not in EVENTS:
        raise ValueError(f"send an outcome ({', '.join(OUTCOMES)}) or an event ({', '.join(EVENTS)})")
    said = {"paused": reason or "Auto-read paused", "resumed": "Auto-read resumed: reading postings again",
            "off": "Auto-read turned off in the browser extension",
            "on": "Auto-read turned on in the browser extension"}[event]
    trouble = event == "paused" and bool(reason)
    store.log("mail", said, ok=not trouble, notable=trouble)
    return {"ok": True}
