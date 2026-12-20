"""The filter pass: every open job Today could list (status new or shown), judged once by the filters.

Judging the whole table (63,000 jobs and their postings' text) takes seconds, and Today, the page's "hidden" count,
the scorer's line, Skills and Referrals all start from it. Each used to run it on its own, on every request. Here it
runs once and is remembered. When a job comes in or goes, or its row or fit score is written, the state file's change
log says so (passlog.py) and only those jobs are judged again and put in place (judged, merged): the scorer's
write after every job doesn't judge the table again. All of it is judged again when the watchlist file or the filters
in it, or the resume, change, at the hour (a job's age in days turns over then), or when too many jobs changed to patch.
While writes keep coming, calls that were waiting together share the next run (see remembered and one_view).

What's kept per job is small (a Verdict: why it was rejected, and what listing it needs), not the posting: the few
jobs a caller wants in full are read by key (Store.rows).
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections.abc import Callable, Iterable
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from typing import NamedTuple

from .config import Config
from .filters import Filters, excluded_company, rejection
from .models import Job
from .store import Store

STATUSES = ("new", "shown")  # what Today lists, see watch.build_digest


class Verdict(NamedTuple):
    key: str
    status: str
    source: str
    first_seen: str
    age_days: int | None
    kind: str | None       # the filter that rejected it (filters.KINDS), None: it passes
    why: str | None        # and why, in words: "title matches 'manager'", "posted 45 days ago"
    company: str | None    # for kind "company": the exclude_companies entry that matched
    alone: bool            # for kind "company": nothing else rejects it, so dropping that entry brings it back


class Pass(NamedTuple):
    verdicts: list[Verdict]   # newest first, as Store.iter_jobs lists them

    def in_status(self, statuses: Iterable[str]) -> list[Verdict]:
        """The verdicts of jobs with one of these statuses."""
        statuses = set(statuses)
        return [v for v in self.verdicts if v.status in statuses]


def _rejection(job: Job, f: Filters, fits: dict[str, dict], first_seen: str) -> tuple[str, str] | None:
    """filters.rejection with the job's stored fit score, read only when a rule asks: the place rule takes its
    stored reading of the posting (a remote job with a home state), min_fit is the last rule and takes the score, so
    a job turned away by another rule is judged without either, and reading a score (its gaps, tiers and story fit
    worked out) costs about a millisecond a job, most of the table's time when only a few hundred jobs get that far.
    Scores gives a fit that parses on first use (just what those two rules read); any other mapping is read whole,
    and only for a job that gets as far as min_fit."""
    if hasattr(fits, "lazy_min_fit"):
        return rejection(job, f, fits.lazy_min_fit(job.key), first_seen=first_seen)
    r = rejection(job, f, None, first_seen=first_seen)
    if r is None and f.min_fit:
        r = rejection(job, f, fits.get(job.key), first_seen=first_seen)
    return r


def judge_rows(cfg: Config, fits: dict[str, dict], rows: Iterable[tuple[Job, dict]]) -> list[Verdict]:
    """Run every filter over these jobs, one at a time (the postings are never all in memory)."""
    out = []
    for job, rec in rows:
        f = cfg.filters_for(job)
        r = _rejection(job, f, fits, rec["first_seen"])
        name = alone = None
        if r and r[0] == "company":
            name = excluded_company(job, f.exclude_companies)
            alone = not _rejection(job, replace(f, exclude_companies=[]), fits, rec["first_seen"])
        out.append(Verdict(job.key, rec["status"], job.source, rec["first_seen"], job.age_days(),
                           r[0] if r else None, r[1] if r else None, name, bool(alone)))
    return out


def judge(cfg: Config, store: Store, fits: dict[str, dict]) -> Pass:
    """Every open new or shown job judged (closed ones are no part of Today)."""
    return Pass(judge_rows(cfg, fits, store.iter_jobs(STATUSES)))


def config_stamp(cfg: Config) -> tuple:
    """What in the watchlist decides a job's verdict: the file's time and size, and the filters as loaded (a
    caller that built a Config in memory changes them without touching the file)."""
    try:
        st = cfg.path.stat()
        file = (st.st_mtime_ns, st.st_size)
    except OSError:
        file = None
    shape = repr((cfg.filters, sorted(cfg.board_filters.items(), key=lambda kv: kv[0]), cfg.tracks))
    return file, hashlib.sha256(shape.encode()).hexdigest()


# (state file, name, variant) -> (what it was made from, the work, when its making began: time.monotonic())
_kept: dict[tuple, tuple[tuple, object, float]] = {}
_guard = threading.Lock()
_making: dict[tuple, threading.Lock] = {}
_view = threading.local()  # one_view's: since, taken; and older, a count of results served older than the file


@contextmanager
def one_view():
    """One page request's reads agree and are never made twice: what it took once it keeps, though a write lands
    meanwhile, and it accepts a run another request began after it arrived. Today's second call read the pass twice,
    so during a check of the boards it judged the whole table twice over. A use inside another keeps the outer one."""
    if getattr(_view, "taken", None) is not None:
        yield
        return
    _view.since, _view.taken = time.monotonic(), {}
    try:
        yield
    finally:
        _view.taken = None


def remembered(store: Store, name: str, made_from: tuple, make: Callable[[], object], variant: tuple = (),
               by: tuple | Callable[[], tuple | None] | None = None,
               patch: Callable[[object, tuple, tuple], object | None] | None = None):
    """make()'s result, made again only when the state file was written or `made_from` changed since. Callers at
    the same moment (two tabs loading together) wait for one run instead of each making it. `by`: what the work
    depends on, in place of the state file and the hour (Store.catalog_stamp, for work that reads only what a check
    of the boards writes): a score or a status that lands doesn't make it again. A function gives it fresh each time
    it is needed; it may give None (then the state file and the hour stand). `patch(old result, its `by`, the new
    `by`)`: brings the last result up to date when it can (the jobs a write touched, judged again), instead of make();
    None: it can't, and make() runs.

    While something keeps writing (a check of the boards saves after each one), every caller would find the last
    result older than the file and make its own, one after another. So a run that began after a caller asked serves
    it too: it holds everything written before the ask. The stamp is read before the work starts, so a write during
    it leaves the result marked older than the file and the next ask makes it again."""
    asked = time.monotonic()
    where = (str(store.path), name, variant)
    taken = getattr(_view, "taken", None)
    since = asked if taken is None else _view.since

    def current() -> tuple:
        hour = datetime.now(UTC).strftime("%Y%m%d%H")  # a job's age in days turns over on the hour, near enough
        given = by() if callable(by) else by
        return (given if given is not None else (store.stamp(), hour), made_from)

    def took(value, stamp, now):
        if stamp != now:
            _view.older = getattr(_view, "older", 0) + 1
        if taken is not None:
            taken[where] = (value, stamp)
        return value

    def usable(now):
        got = _kept.get(where)
        return got if got and (got[0] == now or (got[0][1] == made_from and got[2] >= since)) else None

    now = current()
    if taken is not None and (had := taken.get(where)) and had[1][1] == made_from:
        return took(*had, now)
    with _guard:
        if got := usable(now):
            return took(got[1], got[0], now)
        lock = _making.setdefault(where, threading.Lock())
    with lock:
        now = current()  # (again: writes may have landed during the wait)
        with _guard:
            if got := usable(now):
                return took(got[1], got[0], now)
        began, older = time.monotonic(), getattr(_view, "older", 0)
        with _guard:
            last = _kept.get(where)
        value = patch(last[1], last[0][0], now[0]) if patch and last and last[0][1] == made_from else None
        if value is None:
            value = make()
        # made from something older than the file (a result this request already had): it is no newer than that
        stamp = now if getattr(_view, "older", 0) == older else (None, made_from)
        with _guard:
            _kept[where] = (stamp, value, began)
        return took(value, stamp, now)


def set_status(store: Store, keys: list[str], status: str):
    """store.set_status(keys, status). The remembered pass is brought up to date by judging just these jobs again (the
    change log notes them: passlog.py). Each visit to Today marks every job it lists as shown, and used to make the
    next call (the extra part, hidden, Referrals) judge the whole table again."""
    store.set_status(keys, status)


def forget():
    """Drop everything remembered (for tests: a state file that is deleted and made again)."""
    with _guard:
        _kept.clear()


def acted_index(store: Store):
    """dupes.Index over the jobs acted on, built once while the state file stays as it is: the queue, Today, a
    company's page and the scorer's line each built their own (every acted-on job read in full, 0.3 s)."""
    from .dupes import Index
    return remembered(store, "acted", (), lambda: Index(store))


def merged(old: Pass, fresh: dict[str, Verdict], touched: set[str], rowids: Callable[[list[str]], dict[str, int]]
           ) -> Pass:
    """The pass with the `touched` jobs' verdicts replaced by `fresh` ones (a touched job missing from `fresh` is no
    longer in it), listed as judging the whole table again would (Store.iter_jobs): newest first seen first, jobs first
    seen together in the order they were recorded (`rowids` says: key -> its place in the table)."""
    out, kept_place = [], set()
    for v in old.verdicts:
        if v.key not in touched:
            out.append(v)
        elif (nv := fresh.get(v.key)) and nv.first_seen == v.first_seen:
            out.append(nv)   # (a job gone from the pass, or first seen on another day, takes no place here)
            kept_place.add(v.key)
    new = [v for k, v in fresh.items() if k not in kept_place]
    if not new:
        return Pass(out)
    days = {v.first_seen for v in new}
    at = rowids([*(v.key for v in new), *(v.key for v in out if v.first_seen in days)])
    last = 1 << 62
    new.sort(key=lambda v: at.get(v.key, last))
    new.sort(key=lambda v: v.first_seen, reverse=True)
    placed, i = [], 0
    for v in out:
        while i < len(new) and (new[i].first_seen > v.first_seen or (
                new[i].first_seen == v.first_seen and at.get(new[i].key, last) < at.get(v.key, last))):
            placed.append(new[i])
            i += 1
        placed.append(v)
    return Pass([*placed, *new[i:]])


def judged(cfg: Config, store: Store, rid: str | None, fits: Callable[..., dict[str, dict]]) -> Pass:
    """The pass over the store's new and shown jobs, scored by the resume `rid` (None: no resume). `fits(keys)`: the
    fit scores, of just these jobs or (None) of all. Kept until the jobs, their scores, the filters or the hour change,
    and then only the jobs a write touched are judged again (Store.pass_changes), not the whole table."""
    made_from = (config_stamp(cfg), rid)

    def by():
        mark = store.pass_mark()
        return None if mark is None else (mark, datetime.now(UTC).strftime("%Y%m%d%H"))

    def patch(old: Pass, was: tuple | None, now: tuple | None) -> Pass | None:
        if not was or not now or was[1] != now[1]:   # (the hour: a job's age in days turns over then)
            return None
        touched = store.pass_changes(was[0], now[0])
        if touched is None:
            return None
        if not touched:
            return old
        live = [(job, rec) for job, rec in store.rows(touched).values()
                if rec["status"] in STATUSES and rec["closed"] is None]
        fresh = {v.key: v for v in judge_rows(cfg, fits(sorted(touched)) if rid else {}, live)}
        return merged(old, fresh, touched, store.rowids)

    return remembered(store, "pass", made_from, lambda: judge(cfg, store, fits(None) if rid else {}),
                      by=by, patch=patch)
