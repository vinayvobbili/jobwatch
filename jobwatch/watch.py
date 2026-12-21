"""The pipeline: check every board, then build a ranked digest of new matches."""

from __future__ import annotations

import sqlite3
import sys
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path
from urllib.parse import urlparse

from . import (
    alerts,
    boardfirst,
    boardmerge,
    challenge,
    closed_notice,
    credit,
    dupes,
    estimate,
    failures,
    filltext,
    gapjudge,
    jobpass,
    lca,
    levels,
    linkedin,
    managejudge,
    quiet,
    scorecontext,
    scoreread,
    searchwords,
    sources,
    suggest,
    textfetch,
)
from .ai import INSTALL_SCORE
from .config import AGE_DECAY, UNKNOWN_SOURCE, AgeDecay, Board, Config, fallback_entry
from .contacts import Contacts, company_key
from .filters import (
    KINDS,
    Filters,
    board_reads,
    company_note,
    focus_hits,
    office_nearby,
    place_rejection,
    red_flags,
    reject_reason,
    rejection,
    relevance,
    remote_offered,
    staffing_firm,
    staffing_warning,
    title_ok,
    word_limited,
)
from .fitorder import NO_TIEBREAK, Tiebreak
from .localday import local_day
from .models import Job
from .score import (
    UNTIL_RESUMED,
    ScoringUnavailable,
    addon_hint,
    brief,
    collecting_usage,
    paused_until,
    resume_id,
    score_jobs,
)
from .scorestate import marked
from .scorestats import default_model
from .store import CONFIRM_AFTER, ENDED, IN_PROGRESS, MANUAL, STAGES, Store, closed_state
from .text import local_salary, names_one_role


@dataclass
class FetchReport:
    boards: int = 0
    jobs: int = 0
    new: list[str] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)  # "source:board" -> error
    warnings: dict[str, str] = field(default_factory=dict)  # "source:board" -> what to do about it
    duplicates: dict[str, dupes.Match] = field(default_factory=dict)  # new job's key -> the job acted on it matches
    emails: int | None = None  # job-alert emails read from the mailbox (alerts.imap); None: no mailbox set
    not_due: list[str] = field(default_factory=list)  # slow boards left for a later check (see slow_boards)
    watching: list[str] = field(default_factory=list)  # boards added by this check (see suggest.auto_watch)
    quiet: list[str] = field(default_factory=list)  # boards that just went quiet (see QUIET_CHECKS)
    kinds: dict[str, str] = field(default_factory=dict)  # "source:board" -> why it failed (see failures.classify)
    paused: list[str] = field(default_factory=list)  # boards this check paused (see failures.should_pause)
    resumed: list[str] = field(default_factory=list)  # paused boards whose weekly retry found them answering
    cut: dict[str, str] = field(default_factory=dict)  # "source:board" -> its read was cut (searchwords.cut_line)


MAILBOX = "alerts.imap"  # the errors key for a mailbox that couldn't be read

# A board that has failed or come back empty this many checks in a row, over at least this long, is said once to
# have gone quiet. A bad network morning or an empty week at a small company doesn't get that far.
QUIET_CHECKS = 3
QUIET_FOR = timedelta(days=3)


def boards_due(cfg: Config, store: Store, again: set[str] = frozenset(), now: datetime | None = None,
               every_board: bool = False) -> list[Board]:
    """The boards to read now: all but the slow ones (slow_boards) read within the last every_days days (every_board:
    those too). A board that isn't answering is always due, and so are the ones named in `again`. A paused board (see
    failures.should_pause) is left alone, but for its weekly retry and when it is named in `again`."""
    every = timedelta(days=cfg.slow_boards.every_days)
    now, checks = now or datetime.now(UTC), store.board_checks()

    def due(b: Board) -> bool:
        c = checks.get(b.entry)
        named = bool(again & {b.entry.lower(), b.board.lower(), (b.name or "").lower()})
        if c and c["paused_at"]:
            return named or failures.retry_due(c, now)
        return (not every or every_board or not c or not c["read_at"] or c["quiet"] > 0
                or c["seconds"] < cfg.slow_boards.seconds
                or now - datetime.fromisoformat(c["read_at"]) >= every or named)
    return [b for b in cfg.boards if due(b)]


def just_quiet(store: Store, boards: list[Board], now: datetime | None = None) -> list[str]:
    """The boards that have just gone quiet (see QUIET_CHECKS), marked as told: each is said once, until it answers
    with jobs again."""
    now, checks, out = now or datetime.now(UTC), store.board_checks(), []
    for b in boards:
        c = checks.get(b.entry)
        if (c and not c["told"] and c["quiet"] >= QUIET_CHECKS
                and (not c["read_at"] or now - datetime.fromisoformat(c["read_at"]) >= QUIET_FOR)):
            store.set_board_told(b.entry)
            out.append(b.entry)
    return out


HOSTED_KEEP = timedelta(days=1)  # how long an answer about a board's hosted job pages is trusted


class HostedPages:
    """Whether boards' hosted job pages are up (see sources.Hosted): each board's own page is read at most once a
    day, where robots.txt allows, and the answer kept in the store. When it can't be read now, the last answer
    stands (or none, the first time): a network error changes nothing. Use the store from one thread; `ask`, the
    one request, can run in others."""

    def __init__(self, store: Store, page=None):
        self.store, self.page = store, page
        self._robots = None

    def due(self, boards: list[tuple[str, str]]) -> set[tuple[str, str]]:
        """The (source, board) pairs to ask about now: a source with the check, not asked in the last day, and
        robots.txt allows reading the page (it's read once per site)."""
        now, out = datetime.now(UTC), set()
        for source, board in boards:
            if not (url := sources.hosted_url(source, board)):
                continue
            kept = self.store.hosted_page(source, board)
            if kept and now - kept[1] < HOSTED_KEEP:
                continue
            if self._robots is None:
                from .alerts import Robots  # alerts reads job pages the same careful way
                self._robots = Robots(self.page)
            if self._robots.allowed(url):
                out.add((source, board))
        return out

    def ask(self, source: str, board: str) -> bool | None:
        return sources.hosted_up(source, board, self.page)

    def answer(self, source: str, board: str, fresh: bool | None) -> bool | None:
        """Keep a fresh answer; return it, or the last one kept when there's none (None: never known)."""
        if fresh is not None:
            self.store.save_hosted_page(source, board, fresh)
            return fresh
        kept = self.store.hosted_page(source, board)
        return kept[0] if kept else None

    def check(self, source: str, board: str) -> bool | None:
        """due, ask and answer for one board."""
        fresh = self.ask(source, board) if (source, board) in self.due([(source, board)]) else None
        return self.answer(source, board, fresh)


def offline_note(job: Job, careers: str = "") -> str:
    """The line shown with a job whose board's hosted pages are offline: where to apply instead."""
    system, company = sources.SOURCES[job.source].hosted.name, job.display_company
    if careers:
        return f"{company}'s {system} job pages are offline: this job's link goes to {company}'s own careers site."
    return (f"{company}'s {system} job pages are offline (its link shows \"Page not found\"): apply through "
            f"{company}'s own careers site.")


def mark_hosted(job: Job, up: bool | None, careers: str = "") -> bool:
    """Point a job at the company's careers site (`careers`, when the watchlist gives one) and say why, when its
    board's hosted pages are offline; put it back when they're up again. None (not known) changes nothing.
    Without `careers`, a careers link the job was given before is kept. Returns whether the job changed."""
    before = (job.url, job.posting_url, job.link_note)
    if up is not None:
        own, careers = job.posting_url or job.url, careers or (job.url if job.posting_url else "")
        if up:
            job.url, job.posting_url, job.link_note = own, "", ""
        else:
            job.url, job.posting_url, job.link_note = careers or own, own if careers else "", \
                offline_note(job, careers)
    return (job.url, job.posting_url, job.link_note) != before


def offline_warning(b: Board) -> str:
    """What `jobwatch fetch` says about a board whose hosted pages are offline and has no careers link."""
    system = sources.SOURCES[b.source].hosted.name
    return (f"its {system} job pages are offline (\"Page not found\") though its jobs are still listed: add the "
            f"company's careers site to the watchlist, {{board: {b.entry}, careers: https://...}}")


def _read_mailbox(cfg: Config, store: Store, report: FetchReport, mail, page, by: str) -> None:
    """The job-alert emails in the mailbox, into `report` and the Activity log, then a look for alert jobs' postings."""
    if cfg.imap:
        try:
            got = alerts.intake(cfg, store, alerts.imap_messages(cfg.imap, connect=mail))
        except alerts.AlertError as e:
            report.errors[MAILBOX] = str(e)
            store.log("mail", f"Couldn't read job-alert emails from {cfg.imap.host}", ok=False, detail=[str(e)], by=by,
                      notable=True)
        else:
            report.emails = got.emails
            report.new += [f.key for f in got.found if f.result == "new"]  # intake marks their duplicates
            fresh = [f for f in got.found if f.result == "new"]
            yours = for_you(cfg, [f.job for f in fresh if f.job])
            store.log("mail", f"Read {plural(got.emails, 'job-alert email')}: {found_line(len(yours))}",
                      detail=[*[f"New: {j.display_company}: {j.title}" for j in yours][:ACTIVITY_LINES],
                              f"From {cfg.imap.host}: {plural(len(got.found), 'job')}, {len(fresh)} new, "
                              f"{len(fresh) - len(yours)} hidden by your filters"],
                      by=by, jobs=[j.key for j in yours][:ACTIVITY_LINES])
    # Jobs that came in from alerts with no posting text are looked for again on their companies' boards (a few
    # a run, none more than once a day), so the page can score them.
    try:
        filled = alerts.backfill(cfg, store, page)
    except Exception as e:  # a better copy of a job is a nicety: it never fails a check
        report.warnings["alerts.backfill"] = str(e)
    else:
        if filled.filled:
            store.log("mail", alerts.backfill_line(filled),
                      detail=[f"{j.display_company}: {j.title}" for j in filled.filled][:ACTIVITY_LINES], by=by,
                      jobs=filled.keys[:ACTIVITY_LINES])
    # The same for the jobs that matter (queued, under way, Today's good fits) whose text the browser extension already
    # read: the company's own posting becomes their link, and its text too when it is at least as complete. A score
    # of a job whose text changed is marked stale (scored again by a decision, never here).
    try:
        text = boardfirst.backfill_text(cfg, store, page)
    except Exception as e:  # a better link is a nicety: it never fails a check
        report.warnings["boardfirst.backfill_text"] = str(e)
    else:
        if text.keys:
            store.log("mail", boardfirst.text_line(text),
                      detail=[f"{j.display_company}: {j.title}" for j in text.filled][:ACTIVITY_LINES], by=by,
                      jobs=text.keys[:ACTIVITY_LINES])
    # Jobs still linked to LinkedIn or Indeed, whose text is kept, get the company's own posting as their link when a
    # watched board's kept postings have it (asks no board): the title opens the source of truth.
    try:
        moved = boardfirst.relink(store, cfg.boards)
    except Exception as e:  # a better link is a nicety: it never fails a check
        report.warnings["boardfirst.relink"] = str(e)
    else:
        if moved:
            n = len(moved)
            store.log("mail", f"Linked {n} LinkedIn/Indeed job{'s' * (n != 1)} to the company's own posting",
                      detail=[f"{j.display_company}: {j.title}" for j, _ in moved][:ACTIVITY_LINES], by=by,
                      jobs=[j.key for j, _ in moved][:ACTIVITY_LINES])


def read_mail(cfg: Config, store: Store, page=None, mail=None, by: str = "") -> FetchReport:
    """Only the mailbox, between checks for new jobs (alerts.imap.every): no board is asked, and it doesn't count as
    a check, so the boards' schedule is unchanged."""
    report = FetchReport()
    _read_mailbox(cfg, store, report, mail, page, by)
    return report


def _merge_alert_entries(cfg: Config, store: Store, report: FetchReport, read: set[tuple[str, str]],
                         new: list[Job], by: str) -> list[Job]:
    """Make one entry of each job tracked twice (an alert's words, a portfolio board's copy or an application, and
    the posting on a company's board: boardmerge.py), when its board was just read; into `report` and the Activity
    log. The new jobs left: without the merged entries, and without a posting merged into an entry already seen."""
    if not read:
        return new
    try:
        merged = boardmerge.run(cfg, store, read)
    except Exception as e:  # one entry instead of two is a nicety: it never fails a check
        report.warnings["boardmerge"] = str(e)
        return new
    if not merged:
        return new
    keys = list(dict.fromkeys(m.new.key for m in merged))
    fresh = set(report.new)
    gone = {m.old.key for m in merged} | {m.new.key for m in merged if m.old.key not in fresh}
    report.new = [k for k in report.new if k not in gone]
    n = len(merged)
    store.log("boards", f"Merged {n} job{'s' * (n != 1)} tracked twice into one entry for each opening",
              detail=[boardmerge.line(m) for m in merged][:ACTIVITY_LINES], by=by, jobs=keys[:ACTIVITY_LINES])
    return [j for j in new if j.key not in gone]


def _keep_unread(known: Mapping[str, Job], jobs: list[Job]) -> None:
    """For a searched board read again (fetch_all's reread, which reads it without what is stored): a job this read
    only listed (the board rate-limited, or its title isn't wanted now) stays as stored, text and all."""
    for i, j in enumerate(jobs):
        if not j.description and (stored := known.get(j.key)) and stored.description and stored.key == j.key:
            jobs[i] = stored


def fetch_all(cfg: Config, store: Store, workers: int = 8, get=None, page=None, mail=None,
              reread: tuple[str, ...] = (), by: str = "", every_board: bool = False, only: str = "",
              added: tuple[str, ...] = ()) -> FetchReport:
    """Pull the boards in the watchlist that are due (see boards_due; every_board: all of them) and record what is
    new. Boards that fail are reported and skipped, each failure said in plain words (see failures.py) the first time
    and when it changes, not at every check; a board whose address is gone is paused after a few checks and asked
    again once a week; one that keeps failing or coming back empty is said once to have gone quiet (see just_quiet).
    With suggestions.auto_watch on, boards that meet its rules join the watchlist at the end, read from the next
    check on (see suggest.auto_watch).

    `only`: read just this board (by entry, board or name), paused or not, and nothing else (no mailbox, no other
    postings checked): the page's "Retry now". A paused board that answers is resumed. `added`: the same for these
    entries, boards added since the last check, which the page reads soon after. Neither counts as a check.

    A searched board's postings are read in full once; the boards named in `reread` (by entry, board or name) have
    every matching posting read again, as after a fix to how their pages are read.

    With a mailbox set (alerts.imap), the job-alert emails in it (LinkedIn's, Indeed's and the rest) are read
    too, the same as `jobwatch alerts --imap`, so their jobs come in with every check; `mail` replaces the IMAP
    connection. A mailbox that can't be read is reported like a failed board.

    For a source whose hosted job pages a company can switch off (Ashby), the board's own page is read too, once
    a day at most (see HostedPages; `page` replaces that HTTP call): when it's offline, the board's jobs link to
    its careers: site, or say to apply there. The check is recorded in the store (Store.last_fetch), and so is
    what it did, for the Activity tab (Store.log, started `by` the schedule, the page...). A new post in a thread of
    many companies' posts (HN) that passes the filters, from a company whose board isn't watched, makes that
    company a suggestion to watch (see suggest.py)."""
    report = FetchReport()
    partly = bool(only or added)  # some boards by name: nothing else is read, and no check is recorded
    for b in () if partly else cfg.unknown:  # a source this version can't read: say so, and check the rest
        report.errors[b.entry] = UNKNOWN_SOURCE
        report.kinds[b.entry] = "unsupported"
    # Big boards are searched for the watchlist's titles (a board's own, when its entry has filters), and a
    # posting is read in full once: the store has it.
    again = {r.lower() for r in reread}
    if missing := again - {n.lower() for b in cfg.boards for n in (b.entry, b.board, b.name) if n}:
        raise ValueError(f"no watched board named {', '.join(sorted(missing))}: see `jobwatch list`")
    checks = store.board_checks()
    if only:
        to_read = [b for b in cfg.boards if only.lower() in {b.entry.lower(), b.board.lower(), (b.name or "").lower()}]
        if not to_read:
            raise ValueError(f"no watched board named {only}: see `jobwatch list`")
    elif added:
        to_read = [b for b in cfg.boards if b.entry in added]
    else:
        to_read = boards_due(cfg, store, again, every_board=every_board)
    # the slow boards left for a later check; a paused board isn't one of them (it waits for its weekly retry)
    report.not_due = [b.entry for b in cfg.boards
                      if b not in to_read and not partly and not (checks.get(b.entry) or {}).get("paused_at")]
    paused_before = {b.entry for b in to_read if (checks.get(b.entry) or {}).get("paused_at")}
    known = {b: store.known_jobs(b.source, b.board) for b in to_read if sources.SOURCES[b.source].search
             and not again & {b.entry.lower(), b.board.lower(), (b.name or "").lower()}}
    hosted = HostedPages(store, page)
    due = hosted.due([(b.source, b.board) for b in to_read])
    # Boards whose bot check the person passed in a browser window (challenge.solve) are read in that browser's
    # profile, headless, while the site lets it in; a `get` given (tests, a solve's own window) reads them itself.
    cleared = {e for e, c in checks.items() if c.get("cleared_at")} if get is None else set()

    def one(b: Board):
        f, started = cfg.filters_of(b), time.monotonic()
        meter = None

        def read(reader):
            nonlocal meter
            if b.search_words:  # each word is more pages and postings: the board's read is held to a time limit
                reader = meter = sources.Meter(reader or sources.default_get(b.source), searchwords.CHECK_LIMIT)
            return sources.fetch(b.source, b.board, reader, **board_reads(b, f), wanted=lambda t: title_ok(t, f),
                                 known=known.get(b))
        try:
            jobs = challenge.read_cleared(cfg, b, read) if b.entry in cleared else read(get)
        except sources.Partial as e:  # rate-limited partway: keep what was read, close nothing
            partial[b.entry] = str(e)
            took[b.entry] = time.monotonic() - started
            return b, e.jobs, None, None
        except sources.SourceError as e:
            report.kinds[b.entry] = failures.classify(e)
            return b, None, str(e), None
        took[b.entry] = time.monotonic() - started
        if meter and meter.spent:  # the list is whole, but not every new posting on it was read
            unread[b.entry] = f"{meter.spent}: some new postings were left unread, for a later check"
        return b, jobs, None, hosted.ask(b.source, b.board) if (b.source, b.board) in due else None

    new: list[Job] = []
    partial: dict[str, str] = {}
    unread: dict[str, str] = {}
    took: dict[str, float] = {}
    answered: list[tuple[Board, int]] = []  # how many jobs each read: the jobs themselves aren't held past their sync
    with ThreadPoolExecutor(max_workers=workers) as pool:
        def read_boards():  # a few boards ahead of the one synced, in order: early finishers don't pile up
            for i in range(0, len(to_read), workers * 2):
                yield from pool.map(one, to_read[i:i + workers * 2])
        for b, jobs, err, up in read_boards():
            if err:
                report.errors[b.entry] = err
                continue
            answered.append((b, len(jobs)))
            if b.entry in partial:
                report.warnings[b.entry] = f"read partway: {partial[b.entry]}"
            elif b.entry in unread:
                report.warnings[b.entry] = unread[b.entry]
            up = hosted.answer(b.source, b.board, up) if sources.SOURCES[b.source].hosted else None
            src = sources.SOURCES[b.source]
            if src.search and again & {b.entry.lower(), b.board.lower(), (b.name or "").lower()}:
                _keep_unread(store.known_jobs(b.source, b.board), jobs)
            for j in jobs:
                # A searched board's name is only its tenant id ("acme"): the watchlist's name reads better. A
                # thread of many companies' posts (HN) names each post's own.
                if not src.many_companies:
                    j.company_name = (b.name or j.company_name) if src.search else (j.company_name or b.name)
                mark_hosted(j, up, b.careers)
                # Pay listed by place: the tier for the home state, which the pay filter and the display use.
                if (home := cfg.filters_for(j).home_state) and (pay := local_salary(j.description, home)):
                    j.set_pay(*pay, j.currency or "USD")  # a yearly tier: not a rate
            if up is False and not b.careers:
                report.warnings[b.entry] = offline_warning(b)
            report.boards += 1
            report.jobs += len(jobs)
            if line := searchwords.cut_line(b, jobs):
                report.cut[b.entry] = line
            # a read that isn't the whole board (stopped, cut, or asked by words alone) closes nothing it left out
            words_only = word_limited(b, board_reads(b, cfg.filters_of(b)))
            whole = not (b.entry in partial or src.newest_first or getattr(jobs, "cut", False) or words_only)
            keys = set(found := store.sync(b.source, b.board, jobs, close_missing=whole,
                                           spare=FOLLOWED if src.search else ()))
            report.new += found
            new += [j for j in jobs if j.key in keys]
            if src.many_companies and keys:
                # A matching post from a company whose board isn't watched: a suggestion to watch it (see
                # suggest.py). Only what the post says is kept; nothing is looked for here.
                try:
                    suggest.record_posts(store, cfg, [j for j in jobs if j.key in keys])
                except Exception as e:  # a suggestion is a hint: it never fails a check
                    report.warnings[b.entry] = f"companies to watch not noted: {e}"
    new = _merge_alert_entries(cfg, store, report, {(b.source, b.board) for b, _ in answered}, new, by)
    checked = len(report.new)  # the boards' new jobs; the mailbox's come next
    if not partly:
        _read_mailbox(cfg, store, report, mail, page, by)
        # The candidates that have no posting text (a read a board refused, text prune dropped, a title the watchlist
        # didn't want when it was listed) get it from their own links, newest first, so the scorer can take them.
        try:
            read = textfetch.fetch(cfg, store, get)
        except Exception as e:  # a missing text is read again at the next check: it never fails this one
            report.warnings["textfetch"] = str(e)
        else:
            if read.filled or read.gone:
                store.log("boards", textfetch.line(read), detail=[f"{j.display_company}: {j.title}"
                                                                 for j in read.filled][:ACTIVITY_LINES], by=by,
                          jobs=[j.key for j in [*read.filled, *read.gone]][:ACTIVITY_LINES])
        # Queued jobs, open applications and Today's alert and hand-added jobs are checked to still be posted (a few a
        # run, none more than once a day): a posting taken down leaves Today, as a watched board's jobs do.
        try:
            closed = [c for c in check_daily(store, get, page, cfg.boards, cfg=cfg)
                      if c.result == "closed" and not c.detail.startswith("since ")]
        except Exception as e:  # a closed posting noticed a day later is fine: it never fails a check
            report.warnings["check_postings"] = str(e)
        else:
            if closed:
                store.log("boards", f"Found {plural(len(closed), 'posting')} taken down",
                          detail=[f"{c.job.display_company}: {c.job.title}" for c in closed][:ACTIVITY_LINES], by=by,
                          jobs=[c.job.key for c in closed][:ACTIVITY_LINES])
        try:  # a posting of yours taken down (by this check or a board's own fetch) becomes a notice (closed_notice.py)
            closed_notice.collect(store)
        except Exception as e:
            report.warnings["closed_notices"] = str(e)
    # A new posting of a job already applied to (or queued, or skipped) is marked as its duplicate.
    report.duplicates = dupes.record(store, new) if new else {}
    # How each board's read went. With no board answering the network is down: that says nothing about any board
    # (a retry of one board is asked for, so it counts).
    recorded = bool(answered) or partly
    if recorded:
        for b, count in answered:
            store.save_board_read(b.entry, took.get(b.entry, 0.0), count)
        for entry in [b.entry for b in to_read] + [b.entry for b in cfg.unknown if not partly]:
            if entry in report.errors:
                store.save_board_failure(entry, report.kinds.get(entry) or failures.classify(report.errors[entry]),
                                         report.errors[entry])
        report.resumed = [b.entry for b, _ in answered if b.entry in paused_before]
        _lose_clearances(store, report, cleared, by)
        report.paused = _pause_dead_boards(store, report, by)
        for entry in report.resumed:
            store.log("boards", f"Resumed {entry}: it answers again", by=by, notable=True)
    report.quiet = just_quiet(store, to_read) if answered else []
    if report.quiet:
        for entry in report.quiet:
            report.warnings[entry] = "has failed or come back empty for days: its company may have moved to " \
                                     "another job system"
        store.log("boards", f"{plural(len(report.quiet), 'board')} went quiet", ok=False,
                  detail=[f"{e}: {report.errors.get(e, 'no open roles')}" for e in report.quiet], by=by, notable=True)
    # Boards that meet the rules join the watchlist, read from the next check on (see suggest.auto_watch).
    if not partly:
        try:
            _, joined = suggest.auto_watch(cfg, store, get, page)
        except Exception as e:  # a board watched a day later is fine: it never fails a check
            report.warnings["suggestions.auto_watch"] = str(e)
        else:
            report.watching = [s.entry for s in joined]
            if joined:
                store.log("boards", f"Now watching {plural(len(joined), 'more board')}",
                          detail=[f"{s.name}: {s.entry} ({suggest.why_watched(cfg, s)})" for s in joined], by=by)
        store.record_fetch(report.boards, report.jobs, len(report.new), report.errors, report.warnings)
    boards = {k: v for k, v in report.errors.items() if k != MAILBOX}
    failed, repeated = failure_lines(store, report, recorded, paused_before)
    # What the check found that Today shows leads; the thousands of new postings the filters hide are a detail.
    yours = for_you(cfg, new)
    head = (f"Retried {to_read[0].entry}" if only else
            f"Read {plural(report.boards, 'newly added board')}: {found_line(len(yours))}" if added and report.boards
            else "Couldn't read the newly added boards" if added
            else f"Checked {plural(report.boards, 'board')}: {found_line(len(yours))}" if report.boards
            else "Couldn't check the boards")
    if only and report.boards:
        head += f": {found_line(len(yours))}"
    elif only:
        head += ": still failing"
    store.log("boards", head + (f", {len(boards)} failed" if boards and not only else ""),
              ok=bool(report.boards) or not boards,
              detail=[f"New: {j.display_company}: {j.title}" for j in yours][:ACTIVITY_LINES]
              + failed
              + ([f"{plural(len(repeated), 'board')} still failing the same way as before: {', '.join(repeated)}. "
                  "They are listed under Boards needing attention."] if repeated else [])
              + [f"Look at: {b}: {w}" for b, w in report.warnings.items()]
              + [f"Cut: {b}: {line}" for b, line in report.cut.items()]
              + ([f"{report.jobs:,} open jobs, {checked} new, {checked - len(yours)} hidden by your filters"]
                 if report.boards else []), by=by,
              notable=not report.boards and bool(boards) and not partly,  # every board failed: no network, or worse
              jobs=[j.key for j in yours][:ACTIVITY_LINES])
    return report


def _lose_clearances(store: Store, report: FetchReport, cleared: set[str], by: str):
    """The cleared boards (challenge.read_cleared) that the site challenged again: their clearance is over, said once
    in Activity, and the board is Blocked with Solve in browser offered again. Nothing opens by itself."""
    for entry in sorted(cleared & set(report.errors)):
        if failures.challenged(report.kinds.get(entry) or failures.classify(report.errors[entry]),
                               report.errors[entry]):
            store.lose_clearance(entry)
            store.log("boards", f"{entry} asks again to prove you are human: the check you passed in a browser window "
                      "no longer lets jobwatch in. Press Solve in browser under Boards needing attention to pass it "
                      "again.", ok=False, detail=[f"Details: {report.errors[entry]}"], by=by, notable=True)


def _pause_dead_boards(store: Store, report: FetchReport, by: str, now: datetime | None = None) -> list[str]:
    """Pause the boards whose address has been gone for long enough (see failures.should_pause), each said once in
    Activity with what to do. Nothing is deleted: the board stays on the watchlist, Resume or Remove is the person's."""
    now, paused = now or datetime.now(UTC), []
    for entry, c in store.board_checks().items():
        if entry in report.errors and failures.should_pause(c, now):
            store.pause_board(entry, now)
            paused.append(entry)
            why = failures.label(c["fail_kind"], c["fail_raw"]).split(" (")[0].lower()
            n = c["fail_streak"]
            store.log("boards", f"Paused {entry}: {why} for {n} check{'' if n == 1 else 's'}. Resume or Remove it "
                                "under Boards needing attention.", ok=False,
                      detail=[failures.plain(c["fail_kind"], c["fail_raw"]), f"Details: {c['fail_raw']}",
                              "It stays on your watchlist and is asked again once a week, in case the company "
                              "is back."],
                      by=by, notable=True)
    return paused


def failure_lines(store: Store, report: FetchReport, recorded: bool, retried: set[str]) -> tuple[list[str], list[str]]:
    """The failed boards of a check as Activity lines, plain words first and the raw error after: (lines, repeated).
    A board failing the way Activity already said (fail_told) isn't listed again: it is `repeated` (a count in the
    entry, and a row under Boards needing attention). It is listed when it starts failing, when its kind changes
    and at its weekly retry (`retried`: paused boards read this time). `recorded`: what is said is remembered; with
    no network nothing is, and every failure is listed."""
    checks = store.board_checks() if recorded else {}
    lines, repeated = [], []
    for entry, raw in report.errors.items():
        if entry == MAILBOX:
            continue
        kind = report.kinds.get(entry) or failures.classify(raw)
        if recorded and (checks.get(entry) or {}).get("fail_told") == kind and entry not in retried:
            repeated.append(entry)
            continue
        lead = "Still failing at its weekly retry" if entry in retried else "Failed"
        lines.append(f"{lead}: {entry}: {failures.plain(kind, raw)} (details: {raw})")
        if recorded:
            store.set_failure_told(entry, kind)
    return lines, repeated


ACTIVITY_LINES = 25  # at most this many jobs named in one Activity entry


def for_you(cfg: Config, jobs: list[Job]) -> list[Job]:
    """The ones of these new jobs that pass their filters: what a check brought in that Today shows."""
    return [j for j in jobs if not rejection(j, cfg.filters_for(j))]


def found_line(n: int) -> str:
    """What a check found, for its Activity line: "3 new jobs for you", or "nothing new for you"."""
    return f"{plural(n, 'new job')} for you" if n else "nothing new for you"


def plural(n: int, what: str) -> str:
    return f"{n:,} {what}" + ("" if n == 1 else "s")


@dataclass
class Entry:
    job: Job
    record: dict
    relevance: float
    keywords: list[str]
    fit: dict | None = None
    reading: dict | None = None  # the fit score's stored reading of the posting ({"reading": ...}, Store.reading_of)
    same_title: list[Job] = field(default_factory=list)  # the company's other postings with this title
    contacts: list[dict] = field(default_factory=list)  # people you know there
    warnings: list[str] = field(default_factory=list)  # reasons to look twice before applying (queue)
    pay: object = None  # expected pay from Levels.fyi (levels.Estimate, PENDING, REFUSED or None; queue only)
    lca: lca.Estimate | None = None  # base pay filed for H-1B hires (queue only)
    est: estimate.PayEstimate | None = None  # a guess at the base when the posting lists none (queue only)
    duplicate: dupes.Match | None = None  # a job acted on that it's (maybe) the same opening as; also in warnings
    # the company's earlier applications (company_history, one of the warnings) and the keys of its open ones
    history: str = ""
    history_keys: list[str] = field(default_factory=list)
    focus: int = 0  # how many of the watchlist's focus patterns its title matches: the work wanted most, ranked first
    # "marked" (you marked its company a staffing firm), "guessed" (its posting looks like an agency's) or None; the
    # warning is among `warnings` where those are made (see filters.staffing_source)
    staffing: str | None = None
    # must-haves the posting states that your files say you'd answer No to (knockout.Hit), and whether you chose to
    # keep the job in the picks anyway; filled where the picks are made (knockout.mark)
    knockouts: list = field(default_factory=list)
    knockout_kept: bool = False

    @property
    def keys(self) -> list[str]:
        return [self.job.key] + [j.key for j in self.same_title]


@dataclass
class Digest:
    entries: list[Entry]          # best first
    rejected: dict[str, int]      # reason -> count
    scored: int = 0
    score_errors: dict[str, str] = field(default_factory=dict)
    note: str = ""
    total: int = 0                # how many matched, before the limit: more than len(entries) when it cut some
    # matches left out of entries for a must-have you'd answer No to (knockout.py), in the same order: Today still
    # shows them, flagged, after the others
    flagged: list[Entry] = field(default_factory=list)


def pace(cfg: Config, store: Store, today: date | None = None) -> dict | None:
    """How many applications went out today (the local day) against the watchlist's pace: applied, daily, max,
    met (daily reached), at_max, and a line to show. None when pace.daily is 0 (off). It's advice: nothing is
    held back when it's met."""
    p = cfg.pace
    if not p.daily:
        return None
    n = store.applied_on(today or date.today())
    if n >= p.max:
        line = f"Applied today: {n}. That's a strong day: rest up, the rest can wait until tomorrow."
    elif n >= p.daily:
        line = f"Applied today: {n}. That's your {p.daily} for today. Well done!"
    elif n:
        line = f"Applied today: {n} of {p.daily}. Good going."
    else:
        line = f"Applied today: {n} of {p.daily}"  # no nudge: a day off is fine
    return {"applied": n, "daily": p.daily, "max": p.max, "met": n >= p.daily, "at_max": n >= p.max, "line": line}


def load_contacts(cfg: Config, store: Store | None = None) -> Contacts | None:
    """The people you know: the watchlist's connections file, if it has one, and whoever was added by hand (kept in the
    state file, so they are listed with or without a connections file). A missing file only warns: it's a hint,
    not a filter. None when there is nobody. `store`: the state file already open (else it is opened here)."""
    try:
        own = store or Store(cfg.state)
        try:
            feedback = own.contact_feedback()  # whom to use and not to, from the page, CLI or an assistant
            added = own.added_people()
        finally:
            if own is not store:
                own.close()
        if cfg.connections:
            try:
                return Contacts.load(cfg.connections, cfg.connections_skip, feedback, cfg.employer, added)
            except (OSError, ValueError) as e:
                print(f"jobwatch: connections skipped: {e}", file=sys.stderr)
        return Contacts([], None, cfg.connections_skip, feedback, cfg.employer, added) if added else None
    except (OSError, ValueError, sqlite3.Error) as e:
        print(f"jobwatch: connections skipped: {e}", file=sys.stderr)
        return None


def quiet_applications(cfg: Config, store: Store, rows: list[tuple[Job, dict]] | None = None,
                       today: date | None = None, known: Contacts | None = None) -> dict[str, dict]:
    """{key: quiet.assess(...)} for the applications that have gone quiet or cold (every application when `rows`
    is None), with the people you know counted: the one place each list, count and tool gets what decides whether
    an application is a follow-up due (report.follow_up_due), so they agree. `known`: the contacts, when the caller
    has loaded them already (else they are loaded here)."""
    return quiet.find(store.applications() if rows is None else rows, cfg.quiet, today,
                      known=known or load_contacts(cfg, store))


def queue(cfg: Config, store: Store, pay_budget: int = 0) -> list[Entry]:
    """Jobs queued to apply to, in the order they were queued, with fit scores, contacts where known, and
    warnings: a job queued by hand never passed the filters, and a posting can close while it waits. With
    pay.levels on, each has its expected pay (see levels.py), asking Levels.fyi for up to `pay_budget` pages. The
    first warning says when a queued job is (maybe) the same opening as one applied to, queued or skipped. Snoozed
    jobs whose time is up join it first."""
    store.wake_snoozed()
    rows = sorted(store.jobs(("queued",), include_closed=True), key=lambda r: r[1]["status_at"] or "")
    from . import knockout  # (it reads postings with prep.py, which needs this module)

    entries = entries_for(cfg, store, rows, pay_budget)
    knockout.mark(cfg, store, entries)  # Apply next leaves a must-have you'd answer No to out of its order
    return entries


def entries_for(cfg: Config, store: Store, rows: list[tuple[Job, dict]], pay_budget: int = 0) -> list[Entry]:
    """Any tracked jobs as the queue describes its own (see queue), whatever their status."""
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id) if cfg.resume and cfg.resume.is_file() else None
    contacts = load_contacts(cfg)
    reader = levels.Reader(store, pay_budget) if cfg.pay.levels else None
    index = jobpass.acted_index(store)
    applications = store.applications()
    filings = lca.Index.open(lca.cache_path(cfg))
    kept = store.comps()
    out = []
    for job, rec in rows:
        rel, hits = relevance(job, cfg.keywords)
        e = Entry(job, rec, rel, hits, fit=brief(store.score(job.key, rid)) if rid else None)
        e.reading = store.reading_of(job.key)
        e.contacts = contacts.at(job.display_company, job.company) if contacts else []
        e.warnings = warnings(job, cfg.filters_for(job), e.reading)
        e.staffing = cfg.staffing(job)
        e.duplicate = index.match(job, rec)
        if e.duplicate:  # first: applying twice is the costliest mistake here
            e.warnings.insert(0, e.duplicate.line)
        if history := company_history(job, applications):
            e.warnings.insert(1 if e.duplicate else 0, history)
            e.history, e.history_keys = history, company_open_keys(job, applications)
        if reader:
            e.pay = levels.expected(cfg, store, job, reader=reader)
            if warn := levels.below(e.pay, cfg.filters_for(job).min_salary):
                e.warnings.append(warn)
        e.lca = lca.for_job(filings, job, cfg.filters_for(job).home_state, unposted_only=True)
        e.est = estimate.for_job(cfg, store, job, comps=kept, filings=e.lca, result=e.pay)
        out.append(e)
    if filings:
        filings.close()
    return out


def _month_day(stamp: str | None) -> str:
    if not stamp:
        return "?"
    d = datetime.fromisoformat(stamp).astimezone().date() if "T" in stamp else date.fromisoformat(stamp[:10])
    return f"{d.month}/{d.day}"


def _company_others(job: Job, applications: list[tuple[Job, dict]]) -> list[tuple[Job, dict]]:
    """The other applications at the job's company, oldest first."""
    mine = dupes.companies(job)
    return [(other, rec) for other, rec in sorted(applications, key=lambda r: r[1]["status_at"] or "")
            if other.key != job.key and dupes.companies(other) & mine]


def company_open_keys(job: Job, applications: list[tuple[Job, dict]]) -> list[str]:
    """The keys of the applications company_history counts as open (oldest first), so a page can link its "1 open"."""
    return [other.key for other, rec in _company_others(job, applications) if rec["status"] not in ENDED]


def company_history(job: Job, applications: list[tuple[Job, dict]]) -> str | None:
    """What the other applications at the job's company came to: "at Initech before: 3 rejected (9/16, 10/29,
    11/1), 1 open (applied 10/30)". Rejected and withdrawn ones are dated by when they ended, open ones by when
    they went out. None when there are none."""
    ended: dict[str, list[str]] = {}
    open_ = []
    for _, rec in _company_others(job, applications):
        if rec["status"] in ENDED:
            ended.setdefault(rec["status"], []).append(_month_day(rec["status_at"]))
        else:
            open_.append(_month_day(rec["applied_at"]))
    parts = [f"{len(days)} {status} ({', '.join(days)})" for status, days in ended.items()]
    if open_:
        parts.append(f"{len(open_)} open (applied {', '.join(open_)})")
    return f"at {job.display_company} before: {', '.join(parts)}" if parts else None


def place_problem(job: Job, f: Filters, fit: dict | None = None) -> str | None:
    """Why the job's place is not one of the person's (see filters.place_rejection), or None when it is, or when
    it can't be judged: a job added by hand has its place as typed ("Remote (CO)"), which the rules can't read.
    `fit`: the job's fit score, or just its stored reading (Store.reading_of), for the states the posting limits to."""
    if job.source == MANUAL or not job.locations:
        return None
    return place_rejection(job, f, fit)


def warnings(job: Job, f: Filters, fit: dict | None = None) -> list[str]:
    """What a person should know before applying: pay below the watchlist's minimum, a location it doesn't
    want, and the posting text's red flags (filters.flags: clearance, on-site...). Not filters: the person
    queued it anyway, maybe for a reason."""
    out = []
    if f.min_salary and job.salary_min is not None and (job.salary_max or job.salary_min) < f.min_salary:
        out.append(f"pay {job.pay()} is below ${f.min_salary / 1000:.0f}K")
    if why := place_problem(job, f, fit):
        # job.places, as the card's chips say them ("Canada (Remote)" when the board's flag says remote), never a bare
        # "location: Canada" beside a Remote chip
        where = f"location: {'; '.join(job.places[:3])}" + (f" ({why})" if why != "location" else "")
        if office := office_nearby(job, f):
            where += f"; {office} has an office near you: ask the recruiter about working from it in the phone screen"
        if offer := remote_offered(job, f):
            where += f"; the posting offers remote by arrangement (\"{offer}\"): ask the recruiter about it"
        out.append(where)
    out += red_flags(job, f)
    if note := company_note(job, f):
        out.append(note)
    if staffing := staffing_firm(job, f.staffing_firms, f.not_staffing_firms):
        out.append(staffing)
    return out


@dataclass
class Check:
    job: Job
    result: str        # open, closed, reopened, or unknown
    detail: str = ""


def _never(title: str) -> bool:
    return False


def _listed(job: Job, get, boards: dict) -> list[Job]:
    """The jobs open on a job's board now, as listed: a whole board is listed once per check, a searched one is
    searched for the job's title (nothing is read in full). An HN thread is read whole, once."""
    src = sources.SOURCES[job.source]
    searched = bool(src.search) and not src.many_companies
    k = (job.source, job.company, job.listed_title if searched else "")
    if k not in boards:
        try:
            boards[k] = sources.fetch(job.source, job.company, get, search=[job.listed_title], wanted=_never)
        except sources.NotFound:  # the board is gone (a company that moved to another ATS): nothing open on it
            boards[k] = []
        else:
            if not boards[k] and not searched:  # a whole board with no roles at all is an outage, not a clean sweep
                del boards[k]
                raise sources.Unavailable(f"{job.company}'s board listed no jobs: not taken as closed")
    return boards[k]


def _on_board(job: Job, get, boards: dict) -> bool | None:
    """Whether the job is in its board's list now; None when it isn't but the list was cut, so it may be past it."""
    listed = _listed(job, get, boards)
    if any(j.id == job.id for j in listed):
        return True
    return None if getattr(listed, "cut", False) else False


# A posting tracked this long before the job it might repost closed was open alongside it: another opening.
_ALONGSIDE = timedelta(days=1)


def find_repost(store: Store, job: Job, note: str = "", get=None, boards: dict | None = None,
                closed: str | None = None) -> list[Job]:
    """A closed job's opening posted again on its board: the open postings there with the same title (see
    dupes.title_key) under another id, the way a req that's taken down comes back under a new one, leaving out
    the ones tracked since before it closed (`closed`, ISO; default now): a board can post one title many times,
    one per opening, and those were open alongside it. Each one found is kept (read in full when the board lists
    it without its text). When just one is, it's taken as the repost: the old job's note says it was reposted as
    the new id (`note`: what the note says now, so that's said once), which makes the two the same opening (see
    dupes: "Reposted: you applied ..."). Several are only returned, for the person to tell which (if any) it is.
    Empty when there's none, for a job added by hand or an HN post, and when the board can't be read now."""
    src = sources.SOURCES.get(job.source)
    if not src or src.many_companies:
        return []
    want = dupes.title_key(job.listed_title)
    if len(want[0].split()) < 2:  # just "Engineer": too common to say it's the same opening (as dupes says)
        return []
    try:
        listed = _listed(job, get, {} if boards is None else boards)
    except sources.SourceError:
        return []
    before = (datetime.fromisoformat(closed) if closed else datetime.now(UTC)) - _ALONGSIDE
    found = [j for j in listed if j.id != job.id and dupes.title_key(j.title) == want
             and not ((seen := store.first_seen(j.key)) and datetime.fromisoformat(seen) < before)]
    for i, new in enumerate(found):
        if not new.description.strip():
            try:
                found[i] = new = sources.posting(new.url, get) or new
            except sources.SourceError:
                pass  # kept as listed: a later fetch or check reads it
        new.company_name = job.company_name or new.company_name  # a searched board names only its tenant
        store.keep(new)
    if len(found) == 1 and found[0].id not in note:
        store.add_note(job.key, f"Reposted as {found[0].id}: {found[0].url}")
    dupes.record(store, found)
    return found


def _guarded(read):
    """`read` (a page or JSON reader), raising sources.Unavailable for a text answer that is a maintenance, outage
    or challenge page, and sources.NotFound for a short page that says the posting is gone ('position filled').
    None stays None: the sources then use their own readers (get_text raises Unavailable the same way)."""
    if read is None:
        return None

    def guarded(*args, **kwargs):
        got = read(*args, **kwargs)
        where = args[0] if args else ""
        if why := sources.unavailable_page(got):
            raise sources.Unavailable(f"{where}: {why}")
        if said := sources.closed_page(got):
            raise sources.NotFound(f"{where}: the page says {said!r}")
        return got
    return guarded


# The boards whose postings still_open reads one by one, by their link; the rest of the watched boards are read whole.
BY_PAGE = ("workday", "eightfold", "rippling", "amazon", "oracle", "smartrecruiters", "avature", "icims", "jobvite",
           "taleo", "sitemap")


def still_open(job: Job, get=None, page=None, boards: dict | None = None,
               robots: alerts.Robots | None = None) -> bool | None:
    """Whether a job's posting still takes applications: on its board, at its link (a supported board or a job
    site's page that robots.txt allows reading: see alerts.page_open), or None when jobwatch can't tell (a
    LinkedIn job: LinkedIn's robots.txt doesn't allow reading it). Raises SourceError when the board can't be
    read now, or answers with a maintenance, outage or challenge page or a redirect home (sources.Unavailable): that
    says nothing about the posting. Closed only on positive evidence: a 404/410 at its link, its page's own words
    or end date, or its absence from a board listing that loaded and had jobs."""
    boards = {} if boards is None else boards
    if get is None and job.source in ("avature", "icims", "jobvite", "smartrecruiters", "sitemap"):
        get = sources.get_text  # these boards' postings are web pages: read as text, guarded below
    get, page = _guarded(get), _guarded(page or sources.get_text)
    # one posting can be read by its link: surer than a title search (the board's own link, when the job's link
    # is the company's careers site: see mark_hosted)
    if job.source in BY_PAGE:
        try:
            found = sources.posting(job.posting_url or job.url, get, hosts=(job.company,))
        except sources.NotFound:
            return False
        # an Eightfold link that names no posting id says nothing about the posting (the board is a big one)
        return None if found is None and job.source == "eightfold" else found is not None
    if job.source == "vc":  # a portfolio board lists only its newest roles: the company's own posting says
        if not sources.detect(job.url):
            return None
        try:
            return sources.posting(job.url, get) is not None or None
        except sources.NotFound:
            return False
    if job.source in sources.SOURCES:
        return _on_board(job, get, boards)
    if not job.url or linkedin.job_id(job.url):
        return None
    if not sources.detect(job.url):
        if sources.zoho_job(job.url):  # a Zoho Recruit page carries the job as data: gone or not is plain
            try:
                return sources.posting(job.url, page) is not None
            except sources.NotFound:
                return False
        return alerts.page_open(job, page, robots)
    try:
        return sources.posting(job.url, get) is not None or None
    except sources.NotFound:
        return False


CHECKED = ("queued", "applied", "screening", "interviewing")  # the statuses whose postings are checked
FOLLOWED = (*CHECKED, "offer")  # jobs you follow: a searched board's listing never closes them (Store.sync)
CHECK_CAP = 40  # postings checked per scheduled run: each costs a request or two, and the rest wait for the next
CHECK_EVERY = timedelta(days=1)  # a posting isn't checked again sooner


def _unclosed_today(cfg: Config, store: Store, watched: list[Board]) -> set[str]:
    """The keys of Today's jobs on a watched, searched board (Workday, Eightfold, Amazon, a careers site's sitemap...),
    which that board's own fetch can't close: it lists only the roles matching the watchlist's words (or a capped
    part of them), so a role missing from the list may only not match, and Store.sync closes none of them."""
    searched = {(b.source, b.board) for b in watched if (s := sources.SOURCES.get(b.source)) and s.search}
    return {e.job.key for e in _matching(cfg, store, ("new", "shown"))[0]
            if (e.job.source, e.job.company) in searched and not sources.SOURCES[e.job.source].many_companies}


def check_daily(store: Store, get=None, page=None, watched: list[Board] = (), limit: int = CHECK_CAP,
                every: timedelta = CHECK_EVERY, cfg: Config | None = None) -> list[Check]:
    """check_postings for the scheduled check: the queued jobs and open applications, and the open jobs on Today
    that came from an alert or were added by hand (source MANUAL) with a link jobwatch can read, or are on a
    board that isn't watched (one alerts matched them to, or one taken off the watchlist when the company moved
    to another ATS: no fetch closes those). With `cfg`, also Today's jobs on a watched board that is searched by
    words (_unclosed_today): its listing doesn't close them either, so each one's own posting is read, once a day.
    Also Today's jobs found closed once more than a day ago that no later
    look has settled (a board that fails every read, or one no longer read): their page is looked at, and one that
    can't be read settles after SETTLE_AFTER (see check_postings). Up to `limit` jobs a run, none checked within
    `every`, the longest unchecked first. Returns the ones checked."""
    done, now = store.posting_checked(), datetime.now(UTC)
    on = {(b.source, b.board) for b in watched}
    readable = lambda j: bool(j.url) and not linkedin.job_id(j.url) and not any(  # noqa: E731
        s in j.url for s in alerts.UNREAD_SITES)
    fresh = lambda k: not (t := done.get(k)) or now - datetime.fromisoformat(t) >= every  # noqa: E731
    # only as many as a run checks are read: a store can hold many thousands of such marks
    stuck = store.rows([k for k in store.checking_keys(("new", "shown"), (now - CHECK_EVERY).isoformat(
        timespec="microseconds")) if fresh(k)][:limit])
    searched = _unclosed_today(cfg, store, watched) if cfg else set()
    rows = store.jobs(CHECKED, include_closed=True) + [
        (j, r) for j, r in store.iter_jobs(("new", "shown"))
        if (j.source == MANUAL and readable(j)) or j.key in searched
        or (j.source in sources.SOURCES and not sources.SOURCES[j.source].many_companies
            and (j.source, j.company) not in on)] + [(j, r) for j, r in stuck.values() if readable(j)]
    due = [(j, r) for j, r in rows if fresh(j.key)]
    due.sort(key=lambda p: (p[1]["status"] not in CHECKED, done.get(p[0].key, "")))  # yours first, then Today's
    checks = check_postings(store, get=get, page=page, watched=watched, jobs=due[:limit])
    for c in checks:
        store.set_posting_checked(c.job.key)
    return checks


# A posting found closed once whose page then can't be read (a site that refuses robots, an outage that lasts) is
# taken as closed once its mark is this old: the first look was positive evidence, and nothing since said otherwise.
SETTLE_AFTER = timedelta(days=3)


def _seen_closed_before(stamp: str | None, after: timedelta = CONFIRM_AFTER) -> bool:
    """Whether a posting's closed mark (ISO, UTC) is old enough that a check finding it closed again is a second,
    separate look (a manual `jobwatch check` run twice in a row doesn't count as two)."""
    return bool(stamp) and datetime.now(UTC) - datetime.fromisoformat(stamp) >= after


def check_postings(store: Store, statuses: tuple[str, ...] = CHECKED,
                   get=None, page=None, watched: list[Board] = (),
                   jobs: list[tuple[Job, dict]] | None = None, settle: bool = True,
                   reposts: bool = True) -> list[Check]:
    """Check that the postings of queued jobs and open applications are still up, and record the ones that
    closed (or came back). Jobs from watched boards are checked by every fetch too; this also covers jobs added
    by hand from a link, and boards that aren't watched. For a closed one, its board is searched for the same
    opening posted again (see find_repost): its detail then says what it was reposted as.
    A job whose board's hosted pages are offline (see HostedPages) is still open while the board's API lists it:
    its detail says where to apply, and it links to the careers site its board has in `watched`, if any.
    A job found closed twice, at least CONFIRM_AFTER apart (the mark, then a later check), is confirmed: only
    confirmed closures become notices (closed_notice.py). A page that isn't the posting's (maintenance, an outage, a
    challenge, a redirect home) or a refusal or server error is 'unknown': nothing is marked or noticed. With
    `settle`, a job already found closed once (its board's listing left it out, its page said so) whose page still
    can't be read once that mark is SETTLE_AFTER old is closed (how 'unreachable'), so no mark stays 'checking'
    for good; without it (notify-closed --recheck, which keeps only positive evidence) it stays unknown.
    `jobs` (job, record) pairs are checked instead of every job with one of the `statuses`."""
    boards: dict = {}
    hosted, pages, robots = HostedPages(store, page), {}, alerts.Robots(page)
    careers = {(b.source, b.board): b.careers for b in watched}
    out = []
    for job, rec in store.jobs(statuses, include_closed=True) if jobs is None else jobs:
        try:
            up = still_open(job, get, page, boards, robots)
        except sources.SourceError as e:
            if settle and closed_state(rec) == "checking" and _seen_closed_before(rec["closed"], SETTLE_AFTER):
                store.confirm_closed([job.key], how="unreachable")
                out.append(Check(job, "closed", f"since {local_day(rec['closed'])}; its page can't be read ({e}), "
                                 f"so after {SETTLE_AFTER.days} days it counts as closed"))
            else:
                out.append(Check(job, "unknown", str(e)))
            continue
        if up:
            store.set_posting_open(job.key)
        if up and sources.hosted_url(job.source, job.company):
            if (job.source, job.company) not in pages:
                pages[job.source, job.company] = hosted.check(job.source, job.company)
            if mark_hosted(job, pages[job.source, job.company], careers.get((job.source, job.company), "")):
                store.update(job)
        if up is None and job.source in sources.SOURCES and job.source not in (*BY_PAGE, "vc"):
            out.append(Check(job, "unknown", "its board has more roles than a read takes, and it isn't among those "
                             "read: check it yourself"))
        elif up is None:
            out.append(Check(job, "unknown", "no link jobwatch can read" if not job.url else "jobwatch can't read "
                             "that site: check it yourself"))
        elif store.set_closed(job.key, not up):
            out.append(Check(job, "reopened" if up else "closed", job.link_note if up else ""))
        else:
            out.append(Check(job, "open" if up else "closed",
                             job.link_note if up else f"since {local_day(rec['closed'])}"))
            if not up and _seen_closed_before(rec["closed"]):  # the second look: one blip never notifies
                read_whole = job.source in sources.SOURCES and job.source not in (*BY_PAGE, "vc")
                store.confirm_closed([job.key], how="listing" if read_whole else "page")
        if reposts and out[-1].result == "closed" and (new := find_repost(store, job, rec["note"] or "", get, boards,
                                                                        rec["closed"])):
            said = (f"reposted as {new[0].id}: {new[0].url}" if len(new) == 1 else
                    "same title posted again as " + ", ".join(f"{j.id}: {j.url}" for j in new)
                    + ": check which, if any, is the one you applied to")
            out[-1].detail = "; ".join(d for d in (out[-1].detail, said) if d)
    return out


def watched_name(cfg: Config, link: str) -> str:
    """The watchlist's name for the board a link is on, if it's watched: a Workday link names only a tenant."""
    found = sources.detect(link) if link.strip() else None
    return next((b.name for b in cfg.boards if found and (b.source, b.board) == found and b.name), "")


def save_job(store: Store, link: str = "", company: str = "", title: str = "", text: str = "",
             status: str = "queued", note: str | None = None, applied: str | None = None, location: str = "",
             get=None, page=None, boards: list[Board] = (), find_board: bool = True,
             came: str = "") -> tuple[Job, bool]:
    """Add a job found somewhere else: (the job, whether its posting was read from the link).
    find_board=False keeps a LinkedIn job as given without looking for it on the company's own board (that is
    network reads, so a caller that must answer quickly looks later: see autofill.find_on_board).
    came: where the person's find was made when it's more than a link or a paste of theirs ("mygreenhouse-list"),
    kept as the job's source (origin.py).

    A link to one job on a supported board (Greenhouse, Lever, Ashby, Workable, Workday, Rippling, Google,
    Amazon, Oracle, SmartRecruiters, Avature, iCIMS, Jobvite, Taleo, or a careers site's job page with JobPosting
    markup)
    is read in full, so the job can be scored and prepped like any other; its board needn't be watched.
    A LinkedIn job link isn't read (LinkedIn's robots.txt disallows its job pages), so it needs the company and
    the title too; the same job is looked for on the company's own board (a watched one in `boards` under the
    company's name first): found, that posting is tracked, since it's where the application goes; not found, the
    job is kept with the LinkedIn link and the pasted text. Anything else (a company's own site) needs the
    company, the title and, to be scored, the posting's text pasted. An application already further along
    keeps its stage. When it's the same opening as a job already applied to, queued or skipped (see dupes.py),
    that's recorded on it; dupes.check says which, to warn. Status "new" adds it as a fresh find, as a board fetch
    would (in the digest, no day applied); a job already tracked keeps its status.
    A company whose board isn't in `boards` becomes a suggestion to watch (see suggest.py)."""
    job, read = _save_job(store, link, company, title, text, status, note, applied, location, get, page, boards,
                          find_board, came)
    dupes.record(store, [job])
    suggest.record(store, boards, job)
    return job, read


def _save_job(store: Store, link: str, company: str, title: str, text: str, status: str, note: str | None,
              applied: str | None, location: str, get, page, boards: list[Board],
              find_board: bool = True, came: str = "") -> tuple[Job, bool]:
    link, job = link.strip(), None
    if pid := linkedin.job_id(link):
        if not (company.strip() and title.strip()):
            raise ValueError("LinkedIn's robots.txt doesn't allow reading its job postings: give the company and "
                             "the job title too, and paste the posting's text to score it")
        p = linkedin.Posting(id=pid, title=title.strip(), company=company.strip(), location=location,
                             description=text.strip())
        job = linkedin.on_board(p, [(b.source, b.board, b.name) for b in boards], get, page) if find_board else None
        why = f"Found on LinkedIn: {p.url}"
        if job is None:
            job = store.add(p.company, p.title, url=p.url, status=status, note=note, applied=applied,
                            location=location, description=p.description, came=came)
            store.add_note(job.key, why)
            return job, False
        if sources.SOURCES[job.source].search:  # a searched board names only its tenant ("acme")
            job.company_name = p.company
        note = f"{note} {why}" if note else why
    elif link:
        job = sources.posting(link, get, hosts=[b.board for b in boards if b.source == "sitemap"])
    if job is None:
        if link and not (company.strip() and title.strip()):
            raise ValueError("jobwatch can't read that link: give the company and the job title too, and paste "
                             "the posting's text to score it")
        return store.add(company, title, url=link, status=status, note=note, applied=applied, location=location,
                         description=text, came=came), False
    if company.strip():
        job.company_name = company.strip()
    store.keep(job, came=came or "link", url=link)
    if linkedin.job_id(link):
        store.set_alert_url(job.key, link)  # the title opens the company's posting; LinkedIn stays a second link
        store.saw(job.key, "board", url=job.url)  # it was looked for, and found, there
    _, rec = store.find(job.key)
    if status == "new" and rec["status"] != "new":  # a fresh find never moves a job already shown or acted on
        if note:
            store.add_note(job.key, note)
    elif not (rec["status"] in STAGES and status not in STAGES):
        store.set_status([job.key], status, note, on=applied)
    elif note:
        store.add_note(job.key, note)
    return job, True


def set_link(store: Store, key: str, url: str, get=None) -> str:
    """Give a job added by hand its link and, when it has no posting text yet and the link is to one job on a
    supported board, read the posting from there (as add_application does): its text, and the pay and places
    the job has none of. Says what happened, in a few words; a link that can't be read is kept all the same.

    A job that came from LinkedIn or Indeed has the text their page showed, and that page can't be read again: given
    the company's own posting (a link that isn't LinkedIn's or Indeed's), it takes that posting's link, text, pay and
    places in place of them, and keeps the LinkedIn or Indeed link as the second link (see adopt_company_link)."""
    job, _ = store.find(key)
    url = sources.zoho_link(url.strip())  # a Zoho Recruit link opens only with its query
    if url and job.description.strip() and filltext.browser_site(job.url) and not filltext.browser_site(url):
        return adopt_company_link(store, job, url, get)
    store.set_url(key, url)
    job, _ = store.find(key)
    if not url.strip() or job.description.strip():
        return "link saved"
    try:
        posting = sources.posting(url, get)
    except sources.SourceError as e:
        return f"link saved; couldn't read the posting there: {e}"
    if posting is None or not posting.description.strip():
        return "link saved; jobwatch can't read postings on that site: paste the text to score it"
    store.set_description(key, posting.description, posting)
    return "link saved; posting read from it"


def adopt_company_link(store: Store, job: Job, url: str, get=None) -> str:
    """A job whose link is LinkedIn's or Indeed's, and whose text that page showed, is given the company's own posting
    at `url`: read there, its text, pay and places replace what the site showed (the company's page is the source of
    truth, and the pay field the site leaves out is on it) and its link becomes the job's. The LinkedIn or Indeed link
    stays with the job as its second link, with a note. A link that can't be read is kept all the same, the text
    from LinkedIn or Indeed staying. Says what happened, in a few words."""
    site = filltext.SITES[filltext.browser_site(job.url)]
    try:
        posting = sources.posting(url, get)
        why = "" if posting and posting.description.strip() else f"jobwatch can't read postings on {_host(url)}"
    except sources.SourceError as e:
        posting, why = None, f"couldn't read the posting there: {e}"
    if why:
        store.add_note(job.key, f"Posting link given; the {site} link was {job.url}")
        store.set_alert_url(job.key, job.url)
        store.set_url(job.key, url)
        return f"link saved, with the {site} link as the second; {why}; the text from {site} stays"
    alerts.fill_from_board(store, job, posting)
    return f"link saved; posting read from it, in place of the text from {site} (its link stays as the second)"


def _host(url: str) -> str:
    return urlparse(url if "//" in url else f"https://{url}").netloc.lower().removeprefix("www.")


class BotCheck(ValueError):
    """read_text's failure when the posting's site answered with a bot check ("prove you are human"): a person can
    pass it, in their own browser (the extension's Save this posting) or in a window of jobwatch's own
    (challenge.read_posting), and the posting is read then."""


def is_bot_check(e: Exception) -> bool:
    """Whether a read failed on a bot check a person can pass, not a plain refusal (HTTP 403, robots.txt)."""
    return isinstance(e, sources.Refused) and sources.CHALLENGED in str(e)


def _embedded(store: Store, job: Job, url: str, get) -> Job | None:
    """For a company's careers page embedding its job system's board ("?gh_jid="), the posting it names: as already
    read from the company's board, else from the job system's API. None for any other link, or when neither has it."""
    ref = sources.posting_ref(url)
    if not ref or ref[1]:
        return None
    for key in store.open_keys(ref[0]):
        if key.split(":", 2)[2].lower() == ref[2].lower():
            other, _ = store.find(key)
            if other.description.strip() and dupes.companies(job) & dupes.companies(other):
                return other
    return sources.embedded_posting(url, get, names=(job.display_company,))


def read_text(store: Store, key: str, url: str, get=None) -> str:
    """Give a job from a board that has no posting text (a VC portfolio board lists a job with its link alone) the
    text of the posting at `url`: a supported board's posting, else a page that carries the job as schema.org
    JobPosting markup (a company's own careers page). Only the text, pay, places and posted day come from the page:
    the job's link stays the board's. Says what happened, in a few words. Raises ValueError, in plain words, when
    the job has its text already or the page can't be read (the person pastes the text instead)."""
    job, _ = store.find(key)
    who = f"{job.display_company}: {job.title}"
    if job.description.strip():
        raise ValueError(f"{who} already has its posting text")
    url = url.strip()
    host = urlparse(url if "//" in url else f"https://{url}").netloc.lower().removeprefix("www.")
    if not host:
        raise ValueError(f"{url!r} isn't a web address: give the link to the posting itself, or paste its text")
    if site := filltext.browser_site(url):
        raise ValueError(f"{filltext.SITES[site]} shows a posting only to a signed-in browser, so jobwatch can't read "
                         f"it: open {who} there and press Read posting with the jobwatch extension, or paste the "
                         "text here")
    try:
        posting = _embedded(store, job, url, get) or sources.posting(url, get) or sources.page_posting(url, get)
    except sources.NotFound as e:
        # The job's own link answering 404 or 410 says the posting is gone: a first look (checking), not scored. An
        # address the person typed that answers 404 says nothing about the job (a typo): the old message, no mark.
        if url.rstrip("/") != (job.url or "").split("#")[0].rstrip("/"):
            raise ValueError(f"Couldn't read the posting for {who} from {host}: {str(e).removeprefix(f'{url}: ')}. "
                             "Paste its text here instead.") from None
        if store.set_closed(key, True):
            store.add_note(key, f"Posting read: {host} answers not found (404 or 410), so it looks closed")
        raise ValueError(f"Couldn't read the posting for {who} from {host}: its page is gone (404 or 410), so the "
                         "job looks closed and is not scored. Paste its text here if it is still open.") from e
    except sources.SourceError as e:
        why = f"Couldn't read the posting for {who} from {host}: {str(e).removeprefix(f'{url}: ')}. "
        if is_bot_check(e):
            raise BotCheck(why + "Get past the check to read it, or paste its text here instead.") from None
        raise ValueError(why + "Paste its text here instead.") from None
    if not posting.description.strip():
        raise ValueError(f"The page at {host} has no posting text for {who}. Paste the text here instead.")
    store.set_description(key, posting.description, posting)
    return (f"Read {len(posting.description.strip()):,} characters from {host}; the job's link stays the board's")


NO_RESUME = ("no_resume", "No resume to score against: add yours in Settings")
NO_TEXT = filltext.NO_TEXT  # a job from LinkedIn or Indeed gets filltext.no_text_why's more specific line
MANY_ROLES = ("many_roles", "Not scored: a post listing several roles; watch the company's board to score each one")
STALE = ("stale", "Marked stale: press ↻ or run `jobwatch score --rescore` to score it again")
NO_SCORER = ("no_addon", f"No scoring add-on: {INSTALL_SCORE}")


def scorable(job: Job) -> bool:
    """Can this job be fit-scored? Not a post from a thread of many companies' posts (HN's Who is hiring) that
    lists several roles: scored as one posting, their places and asks all turn into must-haves ("Located in SF
    (Hybrid)"), so its score would say nothing. Its company's board, once watched, has each role. A post for
    one role reads like any other posting, and small companies that post only there are scored with it. A VC
    portfolio board's job is one posting, scored like any other."""
    src = sources.SOURCES.get(job.source)
    return not (src and src.posts) or names_one_role(job.listed_title)


def closed_why(rec: dict | None) -> dict | None:
    """Why a job's posting being closed keeps it from being scored, or None when it isn't closed. `code` is 'closed'
    (found closed on two looks) or 'checking' (found closed once: not yet sure); `text` is the line the card shows
    and `said` the clause for a message ("the posting is closed (Nov 28), so it was not scored"). Nothing automatic
    scores such a job (nobody can apply to it, and every score costs a call); pressing Score on that one job, or
    `jobwatch score KEY --force`, still does. A job found open again is scoreable again: this reads its record as it
    is now."""
    state = closed_state(rec or {})
    if not state:
        return None
    d = local_day((rec or {}).get("closed"))
    day = f"{date.fromisoformat(d):%b} {date.fromisoformat(d).day}" if d else ""
    again = "Press Score to score it anyway."
    if state == "closed":
        return {"code": "closed", "text": f"Closed{f' {day}' if day else ''}: not scored. {again}",
                "said": f"the posting is closed{f' ({day})' if day else ''}, so it was not scored"}
    return {"code": "checking",
            "text": f"Found closed once{f' ({day})' if day else ''}, being checked: not scored. {again}",
            "said": f"the posting looks closed{f' ({day})' if day else ''} and is being checked, so it was not scored"}


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def unscored_reasons(cfg: Config, store: Store, failed: dict[str, str] | None = None, current: str = "",
                     stopped: str = "") -> dict[str, dict]:
    """Why each queued and Today's job has no fit score: {job key: {"code", "text"}}. Codes: no_resume, no_text (a job
    from an alert email may have only its title), failed (with the error), scoring (now), queued (in the
    background scorer's line: "3rd of 4"), no_addon (the scoring add-on isn't installed), stopped (background
    scoring stopped, and why), manual (background
    scoring is off), company_cap (its company is at scoring.per_company for today: press Score, or tomorrow),
    same_role (another posting of the same role was scored before this one came in),
    many_roles (a post listing several roles, never scored: see scorable). A job that has a score, stale or not,
    has no reason: the score shows, flagged when it is stale (see scorestate).
    `failed` (job key -> error), `current` (the key being scored) and `stopped` come from the page's background
    scorer; without them, a job is described by where it stands in the scorer's line."""
    failed = {**failed_scores(cfg, store), **(failed or {})}
    has_resume = bool(cfg.resume and cfg.resume.is_file())
    fits = store.scores(resume_id(cfg.resume, cfg.prompts, cfg.context_id)) if has_resume else {}
    groups = scoring_line(cfg, store)  # the scorer's order
    line = [e.job.key for e in groups if _scorable(e) and e.job.key not in failed and e.job.key != current]
    line, capped = _split_capped(cfg, store, groups, line)
    out: dict[str, dict] = {}
    for e in groups:
        head = _why_unscored(e, has_resume, cfg.auto_score, failed, current, stopped, line, capped)
        for job in (e.job, *e.same_title):
            if job.key in fits:
                continue
            why = head
            # its group's score was saved before this posting came in
            if job is not e.job and e.fit and not marked(e.fit):
                why = ("same_role", f"Same role as another posting here, which scored {e.fit['score']}: press "
                       "Score to score this one")
            if why:
                out[job.key] = {"code": why[0], "text": why[1]}
    return out


def _why_unscored(e: Entry, has_resume: bool, auto: bool, failed: dict[str, str], current: str, stopped: str,
                  line: list[str], capped: dict[str, str] | None = None) -> tuple[str, str] | None:
    """Why a group's first posting (the one scored for all of them) has no fit score to show or is to be scored
    again; None when it has one that stands (a stale score made under an older resume stands: see scorestate)."""
    if e.fit is not None and not marked(e.fit):
        return None
    if not scorable(e.job):
        return MANY_ROLES
    if not has_resume:
        return NO_RESUME
    if not e.job.description.strip():
        return filltext.no_text_why(e.job)
    if closed := closed_why(e.record):
        return closed["code"], closed["text"]
    if addon_hint():
        return NO_SCORER
    if e.job.key in failed:
        return "failed", f"Scoring failed: {failed[e.job.key]}"
    if e.job.key == current:
        return "scoring", "Being scored now"
    if not auto:
        return "manual", "Background scoring is off: press Score"
    if stopped:
        return "stopped", f"Background scoring stopped: {stopped}"
    if capped and e.job.key in capped:
        return "company_cap", capped[e.job.key]
    if e.job.key not in line:  # marked stale, but not in the line (it scored a moment ago, say)
        return STALE
    return "queued", f"In line to score · {_ordinal(line.index(e.job.key) + 1)} of {len(line)}"


def unscored_reason(cfg: Config, store: Store, job: Job, reasons: dict[str, dict] | None = None,
                    record: dict | None = None) -> dict | None:
    """Why this job, on Today or not, has no fit score (see unscored_reasons; pass `reasons` when you have them
    already, and `record` (its record) to save a read); None when it has one. A job that's neither queued, an open
    application nor on Today (an ended one, hidden by the filters) isn't scored in the background, and a closed
    one (closed_why) isn't scored by anything automatic."""
    if (why := (unscored_reasons(cfg, store) if reasons is None else reasons).get(job.key)) is not None:
        return why
    has_resume = bool(cfg.resume and cfg.resume.is_file())
    if has_resume and store.score(job.key, resume_id(cfg.resume, cfg.prompts, cfg.context_id)):
        return None
    if record is None:
        record = store.rows([job.key]).get(job.key, (job, {}))[1]
    closed = closed_why(record)
    code, text = (MANY_ROLES if not scorable(job) else NO_RESUME if not has_resume
                  else filltext.no_text_why(job) if not job.description.strip()
                  else (closed["code"], closed["text"]) if closed
                  else NO_SCORER if addon_hint()
                  else ("manual", "Only queued, open and Today's jobs are scored in the background: press Score"))
    return {"code": code, "text": text}


def _rank(e: Entry, decay: AgeDecay = AGE_DECAY, tie: Callable[[Entry], tuple] = NO_TIEBREAK):
    """The order of Today's Best fit (and the digest's): postings older than decay.cutoff_days last, then the
    focus work first, then the fit score less the age penalty (see AgeDecay; a job with no score follows every
    scored one), then, among equal fits, `tie` (fitorder.Tiebreak: must-haves met, pay against your floor, people you
    know, the newer, then keyword relevance). The fit score itself is never changed."""
    age = e.job.age_days()
    fit = e.fit["score"] - decay.penalty(age) if e.fit else -1e9
    return (decay.aged_out(age), -e.focus, -fit, *tie(e))


def _ranker(cfg: Config) -> Callable[[Entry], tuple]:
    """_rank as a sort key under the watchlist's display.age_decay and your pay numbers (the tiebreak)."""
    return partial(_rank, decay=cfg.age_decay, tie=Tiebreak.of(cfg))


PER_COMPANY = 2  # Today leads with at most this many jobs from one company
STALE_DAYS = 7  # a job shown this long ago without being acted on goes below the newer ones


def _stale(e: Entry, now: datetime) -> bool:
    """Shown in an earlier digest, first seen over STALE_DAYS ago, and still not queued, applied to or skipped."""
    seen = e.record.get("first_seen")
    if e.record.get("status") != "shown" or not seen:
        return False
    when = datetime.fromisoformat(seen)
    if when.tzinfo is None:  # a stamp with no zone ("2026-01-05", as scripts/time_queue.py seeds): read as UTC
        when = when.replace(tzinfo=UTC)
    return now - when > timedelta(days=STALE_DAYS)


def _spread(entries: list[Entry], now: datetime | None = None, decay: AgeDecay = AGE_DECAY) -> list[Entry]:
    """Ranked entries reordered so one company's high scores don't fill the top: the newer jobs first, then the
    stale ones (see _stale), each company's first PER_COMPANY of them; then every company's others, in the same
    order. Each part keeps the rank order. Postings past decay.cutoff_days stay below every younger one."""
    now = now or datetime.now(UTC)
    stale = {id(e): _stale(e, now) for e in entries}
    aged = {id(e): decay.aged_out(e.job.age_days(now)) for e in entries}
    ordered = sorted(entries, key=lambda e: (aged[id(e)], stale[id(e)]))  # stable: the rank order within each
    count: dict[str, int] = {}
    over = {}
    for e in ordered:
        c = e.job.display_company.lower()
        count[c] = count.get(c, 0) + 1
        over[id(e)] = count[c] > PER_COMPANY
    return sorted(ordered, key=lambda e: (aged[id(e)], over[id(e)]))


def _fits(store: Store, rid: str, keys: list[str] | None = None) -> dict[str, dict]:
    """The fit scores to list and filter jobs by: each job's newest, whatever resume made it, flagged "stale" when
    it was made under an older resume or marked (see scorestate), so a rebuilt resume doesn't make every job
    look unscored. A stale score counts as any other: it filters, ranks and advises. `keys`: only these jobs'."""
    return store.scores(rid, keys)


def job_fits(cfg: Config, store: Store) -> dict[str, dict]:
    """Every job's fit score as the page shows it (see _fits), read once for a list; none without a resume."""
    if not (cfg.resume and cfg.resume.is_file()):
        return {}
    return _fits(store, resume_id(cfg.resume, cfg.prompts, cfg.context_id))


def job_fit(cfg: Config, store: Store, key: str) -> dict | None:
    """One job's fit score as the page shows it: its newest, flagged "stale" when it is (see _fits)."""
    if not (cfg.resume and cfg.resume.is_file()):
        return None
    return _fits(store, resume_id(cfg.resume, cfg.prompts, cfg.context_id)).get(key)


def judged_pass(cfg: Config, store: Store) -> jobpass.Pass:
    """Every new and shown job judged by the filters with its stored fit score, run once and remembered until
    something is written (see jobpass.py): what Today, hidden, the scorer's line, Skills and Referrals share."""
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id) if cfg.resume and cfg.resume.is_file() else None
    return jobpass.judged(cfg, store, rid, lambda keys: _fits(store, rid, keys))


def _matching(cfg: Config, store: Store, statuses: tuple[str, ...],
              redo_passes: bool = False) -> tuple[list[Entry], dict[str, int]]:
    """Jobs with these statuses that pass the filters, with stored fit scores for the current resume, and
    how many were filtered out (reason -> count). A job that's (maybe) the same opening as one acted on stays,
    flagged: its `duplicate` says which, and its first warning says so (see dupes.py). redo_passes: a score
    the fallback made, or one marked stale, doesn't count against filters.min_fit (for the scorer, which scores
    it again; without it, a marked score under min_fit would keep its job hidden for good). A stale score made
    under an older resume counts as any other."""
    rejected: dict[str, int] = {}
    entries = []
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id) if cfg.resume and cfg.resume.is_file() else None
    fits = _fits(store, rid) if rid else {}
    index = jobpass.acted_index(store)
    # The filters have judged every job already (see jobpass.py, remembered until something is written). Only
    # the jobs that pass, and the ones whose verdict a second look can change, are read in full: a req posted
    # again (below) and, with redo_passes, a min_fit rejection that a marked score caused.
    verdicts = judged_pass(cfg, store).in_status(statuses)
    again = {v.key for v in verdicts if v.kind is None or v.why.startswith("posted")
             or (redo_passes and v.kind == "fit")}
    rows = store.rows(again)
    for v in verdicts:
        if v.key not in again:
            kind = v.why.split()[0]  # title, department, location, pay, posted, fit
            rejected[kind] = rejected.get(kind, 0) + 1
            continue
        if v.key not in rows:
            continue
        job, record = rows[v.key]
        fit = fits.get(job.key)
        f = cfg.filters_for(job)
        judged = None if redo_passes and fit and (fit.get("fallback") or marked(fit)) else fit
        seen = record.get("first_seen")
        reason, same = reject_reason(job, f, judged, first_seen=seen), None
        # A req applied to that ended and is now posted again (see dupes.Match.back) may keep its first posted
        # date: its age doesn't count against it.
        if reason and reason.startswith("posted") and (same := index.match(job, record)) and same.back:
            reason = reject_reason(job, replace(f, max_age_days=None), judged, first_seen=seen)
        if reason:
            kind = reason.split()[0]  # title, department, location, pay, posted, fit
            rejected[kind] = rejected.get(kind, 0) + 1
            continue
        same = same or index.match(job, record)
        rel, hits = relevance(job, cfg.keywords)
        entries.append(e := Entry(job, record, rel, hits, fit=brief(fits.get(job.key)), duplicate=same,
                                  focus=focus_hits(job, cfg.focus), staffing=cfg.staffing(job)))
        if same:
            e.warnings.append(same.line)
        if e.staffing:  # Today's card says it too, with the warning the queue has
            e.warnings.append(staffing_warning(e.staffing, job.agency))
    return entries, rejected


SCORE_RETRY = timedelta(days=3)  # a job that failed to score is tried again after this, or at once after a change


def failed_scores(cfg: Config, store: Store) -> dict[str, str]:
    """{job key: error} for jobs that failed to score for the current resume, prompts and model within SCORE_RETRY:
    left alone until then (a restart doesn't try them again), unless the resume, the prompts or the model change."""
    if not (cfg.resume and cfg.resume.is_file()):
        return {}
    return store.score_failures(resume_id(cfg.resume, cfg.prompts, cfg.context_id), cfg.score_model, SCORE_RETRY)


def unscored(cfg: Config, store: Store, skip: set[str] = frozenset(), again: set[str] = frozenset()) -> list[Entry]:
    """Queued and Today's jobs with no fit score, in the scorer's order (see scoring_line). Keys in `skip`, and
    ones that failed lately (see failed_scores), are left out. `again`: jobs asked to be scored again (`score
    --redo-kept`, `--incomplete`), in line even with an older scorer's score showing."""
    if not (cfg.resume and cfg.resume.is_file()):
        return []
    limit = at_daily_limit(cfg, store)
    if limit and not cfg.score_fallback:
        return []  # nothing can score until tomorrow
    skip = {*skip, *failed_scores(cfg, store)}
    todo = [e for e in scoring_line(cfg, store) if e.job.key not in skip and not closed_why(e.record) and (
        _scorable(e) or (e.job.key in again and scorable(e.job) and bool(e.job.description.strip())))]
    kept, _ = _split_capped(cfg, store, todo, [e.job.key for e in todo])
    return [e for e in todo if e.job.key in set(kept)]


def _company(e: Entry) -> str:
    return e.job.display_company.strip().lower()


def _split_capped(cfg: Config, store: Store, entries: list[Entry], line: list[str]
                  ) -> tuple[list[str], dict[str, str]]:
    """The keys in `line` (in order) that fit under scoring.per_company today, and {key: reason} for the rest: a
    company's jobs past the cap wait for tomorrow (pressing Score still scores them). Counts what the
    background scorer scored for the company today (Store.company_usage). No cap: the line as it is."""
    cap = cfg.score_per_company
    if not cap:
        return line, {}
    used = store.company_usage()
    wanted = set(line)
    kept, capped = [], {}
    for e in entries:
        if e.job.key not in wanted:
            continue
        c = _company(e)
        if used.get(c, 0) >= cap:
            capped[e.job.key] = (f"{e.job.display_company} hit today's cap of {cap} background scores: press Score, "
                                 "or it's scored tomorrow")
        else:
            used[c] = used.get(c, 0) + 1
            kept.append(e.job.key)
    return kept, capped


def made_elsewhere(cfg: Config, fit: dict | None) -> bool:
    """A score not made by the backend (and scoring.model, when set) now in use: by the other backend, as a
    fallback, or before scores said who made them. One by a scorer in scoring.same_as (the same model through
    another backend, say) counts as the backend's own, made as a fallback or not."""
    if not fit:
        return False
    by = str(fit.get("scored_by") or "")
    if by in cfg.score_same_as:
        return False
    backend, _, model = by.partition(":")
    return backend != cfg.backend or bool(cfg.score_model and model != cfg.score_model) or bool(fit.get("fallback"))


def counts_as_main(cfg: Config, entry: str) -> bool:
    """A scoring.fallback entry whose scores count as the backend's own (scoring.same_as): `score --rescore` keeps
    it, since what it makes is no stand-in."""
    return scorer_id(fallback_entry(entry)[0], fallback_model(cfg, entry)) in cfg.score_same_as


def rescore_line(cfg: Config, store: Store, at_least: float = 0) -> list[Entry]:
    """Queued and Today's jobs whose score another model made (see made_elsewhere) or that is marked stale (see
    scorestate), scoring at least `at_least`, best first: `jobwatch score --rescore` scores them again with the
    backend in use. Nothing else scores a job twice: a score made under an older resume waits for that decision."""
    if not (cfg.resume and cfg.resume.is_file()):
        return []
    line = [e for e in scoring_line(cfg, store) if (made_elsewhere(cfg, e.fit) or marked(e.fit))
            and e.fit["score"] >= at_least and scorable(e.job) and e.job.description.strip()
            and not closed_why(e.record)]
    return sorted(line, key=lambda e: -e.fit["score"])


def at_daily_limit(cfg: Config, store: Store) -> bool:
    """The backend has scored scoring.daily jobs today (the local day): the fallback scores the rest."""
    return bool(cfg.score_daily) and store.score_usage(cfg.backend) >= cfg.score_daily


def scoring_line(cfg: Config, store: Store) -> list[Entry]:
    """The jobs the background scorer works through, in its order: the open queued ones first, oldest first,
    since they're the ones about to be applied to (queued by hand, they never passed the filters), then the open
    applications (applied, screening, interviewing, offer), the latest first: one added by link or marked applied
    never sits in Today, so without this it would never be scored; then Today's, most relevant first, one per company
    and title (the same role posted per region scores the same)."""
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id) if cfg.resume and cfg.resume.is_file() else None
    fits = _fits(store, rid) if rid else {}
    queued, applications = [], []
    for job, rec in sorted(store.jobs(("queued",)), key=lambda r: r[1]["status_at"] or ""):
        rel, hits = relevance(job, cfg.keywords)
        queued.append(Entry(job, rec, rel, hits, fit=brief(fits.get(job.key))))
    for job, rec in sorted(store.jobs(IN_PROGRESS), key=lambda r: r[1]["status_at"] or "", reverse=True):
        rel, hits = relevance(job, cfg.keywords)
        applications.append(Entry(job, rec, rel, hits, fit=brief(fits.get(job.key))))
    entries, _ = _matching(cfg, store, ("new", "shown"), redo_passes=True)
    return [*queued, *applications, *_group(_newest_first(cfg, sorted(entries, key=_ranker(cfg))))]


def _newest_first(cfg: Config, entries: list[Entry]) -> list[Entry]:
    """The scorer's order for Today's jobs: the focus work first, then the newest posting (a job with no posting
    date counts from when it was first seen), whatever its keyword relevance, since a posting that waits for its score
    may be gone when it lands (the daily limit scores only some of them a day). Postings past the age cutoff stay
    last. Stable: jobs equally new keep their rank order."""
    def key(e: Entry):
        age = e.job.least_age_days(e.record.get("first_seen"))
        return cfg.age_decay.aged_out(e.job.age_days()), -e.focus, age if age is not None else 10_000
    return sorted(entries, key=key)


def _scorable(e: Entry) -> bool:
    """Without any fit score, or with one marked stale (see scorestate), scorable, and with a posting's text to
    score (a job from an alert email may have only its title). A score is never made again on its own: one from
    a fallback stays, saying who made it, until `jobwatch score --rescore`; one made under an older resume stays
    until it is marked stale or kept (every score made again is paid for again). A job whose posting is closed or
    being checked (closed_why) is none of these: nothing automatic scores it."""
    return ((e.fit is None or marked(e.fit)) and scorable(e.job) and bool(e.job.description.strip())
            and not closed_why(e.record))


DAILY_LIMIT = "daily limit"  # the start of a fallback score's reason when the backend was at scoring.daily


def _only_limit(reason: str) -> bool:
    """The reason is just the daily limit: the fallback is no failure to remember, and the backend takes the job
    up tomorrow. With "; local: ..." after it the fallback failed too (that is kept, so the job isn't tried again
    and again with the model held in memory)."""
    return reason.startswith(DAILY_LIMIT) and "; " not in reason


def _score_jobs(store: Store, *args, on_usage: Callable[[dict], None] | None = None, **kwargs):
    """score_jobs, keeping a Claude run's token usage in the store (Store.add_score_cost) as it's paid for: each
    batch's when it's collected, so a run that fails or is stopped part way still counts what it cost. on_usage
    gets each part too (the credit ledger's)."""
    def record(u: dict):
        store.add_score_cost(**u)
        if on_usage:
            on_usage(u)

    with collecting_usage(record=record):
        return score_jobs(*args, **kwargs)


def score_with_fallback(cfg: Config, store: Store, jobs: list[Job], progress: Callable[[str], None] | None = None,
                        background: bool = False, batch: bool = False,
                        credit_only: bool = False,
                        on_usage: Callable[[dict], None] | None = None) -> tuple[dict[str, dict], dict[str, str]]:
    """Score with the backend, at most scoring.daily jobs a day, and what it can't (the limit reached, no key, no
    credit, a failure) with scoring.fallback (one backend, or several tried in order, each taking what the one
    before couldn't), each such result marked with why ("fallback"; its scored_by says which backend).
    ({key: result}, {key: error}). Without a fallback, ScoringUnavailable and the limit come back as they are.
    A dated Claude entry in scoring.fallback (see credit.py) goes first, and what it scores isn't marked a fallback.
    batch: the Claude steps (a dated entry, or scoring.backend when it is Claude) through the Message Batches API, at
    half price (see score_jobs); a job that falls to any other scorer is scored as usual.
    credit_only: only the dated entries (`jobwatch credit --test`): nothing else is tried for a job they leave.
    on_usage: gets the token usage of scoring.backend's own step (a Score again on a dated entry's model keeps its
    spend in the credit ledger with it: see credit.record)."""
    dated = [e for e in cfg.score_fallback if credit.is_dated(e)]
    chain = [e for e in cfg.score_fallback if not credit.is_dated(e)]
    results, errors = {}, {}
    seen: dict = {}  # with llm.order, what this run learned of the cloud models (cloudcredits.note)
    for entry in dated:  # an API credit that ends scores first (see credit.py); what it can't, the chain takes
        results, errors = _credit_step(cfg, store, jobs, entry, results, errors, progress, batch=batch, seen=seen)
    if credit_only:
        return results, errors
    todo = [j for j in jobs if j.key not in results]
    room = max(cfg.score_daily - store.score_usage(cfg.backend), 0) if cfg.score_daily else len(todo)
    first = todo[:room]
    if first:
        try:
            more, more_errors = _step(cfg, store, first, cfg.backend, cfg.score_model, progress=progress,
                                      batch=batch and cfg.backend == "claude",  # only Claude takes a batch
                                      on_usage=on_usage, seen=seen)
        except ScoringUnavailable as e:
            if not chain:
                raise
            more, more_errors = {}, {j.key: str(e) for j in first}
        results.update(more)
        for key in more:
            errors.pop(key, None)  # a credit step's error for a job scored since is no news
        errors.update({k: f"{errors[k]}; {v}" if k in errors else v for k, v in more_errors.items()})
        store.add_score_usage(cfg.backend, len(more))
    limited = f"{DAILY_LIMIT}: {cfg.score_daily} jobs a day with {cfg.backend} (scoring.daily)"
    errors.update({j.key: limited for j in todo[room:]})
    rest = [j for j in jobs if j.key not in results]
    if not (rest and chain):
        return results, errors
    for entry in chain:  # in order; a backend that can't score (or fails a job) leaves it to the next
        name = fallback_entry(entry)[0]
        try:
            more, more_errors = _step(cfg, store, rest, name, fallback_model(cfg, entry), progress=progress,
                                      seen=seen)
        except ScoringUnavailable as e:
            more, more_errors = {}, {j.key: str(e) for j in rest}
        if more and name == "local" and _flagged(cfg):
            from . import cloudcredits  # it imports this module
            cloudcredits.local_answered(cfg, store, seen, by="score")
        for key, r in more.items():
            results[key] = {**r, "fallback": errors.pop(key, f"{cfg.backend} didn't score it")}
        errors.update({k: f"{errors[k]}; {entry}: {v}" if k in errors else v for k, v in more_errors.items()})
        rest = [j for j in rest if j.key not in results]
        if not rest:
            break
    return results, errors


_CREDIT_SAID: set[tuple[str, str]] = set()  # (entry, why) logged by this process: each said once, not per run


def _credit_said(store: Store, entry: str, why: str):
    """One Activity line per reason (per process), so a skipped credit step doesn't log on every run."""
    if (entry, why) not in _CREDIT_SAID:
        _CREDIT_SAID.add((entry, why))
        store.log("score", f"Claude credit step: {why}", ok=True, by="credit")


def _credit_step(cfg: Config, store: Store, jobs: list[Job], entry: str, results: dict, errors: dict, progress=None,
                 now: datetime | None = None, batch: bool = False,
                 seen: dict | None = None) -> tuple[dict, dict]:
    """One dated Claude entry (see credit.py) over the jobs that have no score yet in `results`: a few at a time,
    each time after checking the end day and the spend caps. A step that is skipped, paused or refused by the account
    (no credit, a key refused, rate limited) just stops: the jobs go on to the next scorer, none marked failed, and
    the pause keeps later runs from calling again. A job it failed on for its own reason keeps that error, for
    the scorer that takes it next. What it scores is not marked a fallback: it is the first scorer, not a stand-in.
    (results, errors) with this step's added."""
    backend, model = fallback_entry(entry)
    results, errors = dict(results), dict(errors)
    todo = [j for j in jobs if j.key not in results]
    for start in range(0, len(todo) + credit.CHUNK if todo else 0, credit.CHUNK):
        if why := credit.skip_reason(cfg, store, entry, now):
            hold_credit(cfg, store, entry, now)
            _credit_said(store, entry, why)
            break
        hold_credit(cfg, store, entry, now)  # a cap raised in the watchlist frees the step it paused
        chunk = todo[start:start + credit.CHUNK]
        if not chunk:  # the last chunk's check, so a cap that run reached pauses the step now, not next run
            break
        try:
            more, more_errors = _step(cfg, store, chunk, backend, model, progress=progress, batch=batch,
                                      on_usage=lambda u: credit.record(store, u, now), seen=seen)
        except ScoringUnavailable as e:
            _credit_said(store, entry, f"can't score now ({e}): the next scorer takes the jobs")
            break
        results.update(more)
        # an error of the account is no job's failure: the pause is set (see _step) and the chain goes on
        errors.update({k: f"{entry}: {v}" for k, v in more_errors.items() if not paused_until(v)})
        if any(paused_until(v) for v in more_errors.values()):  # _step paused it
            _credit_said(store, entry, "refused by the account (credit, key or rate limit): the next scorer "
                         "takes the jobs")
            break
    return results, errors


def hold_credit(cfg: Config, store: Store, entry: str, now: datetime | None = None):
    """Pause a dated entry's step while a cap is reached (credit.cap_pause: the daily cap to midnight Eastern, the
    total cap until resumed), and free one a cap paused once none is (a new day, a cap raised in the watchlist).
    A pause for another reason (the account refused it) is left as it is."""
    pid = pool_id(pool_of(scorer_id(*fallback_entry(entry))))  # the credit is Claude's API: the claude_api pool
    if found := credit.cap_pause(cfg, store, entry, now):
        store.set_scorer_down(pid, *found)
    elif store.scorers_down().get(pid, {}).get("reason", "").startswith(credit.CAPS):
        store.clear_scorer_down(pid)


def claude_scores_first(cfg: Config, store: Store, now: datetime | None = None) -> bool:
    """Whether Claude's API scores first right now, so scoring.batch_api applies: a dated Claude entry that may
    score (its end day not come, no cap reached, not paused, as credit.skip_reason and the pool pauses say) goes
    ahead of scoring.backend, else scoring.backend is Claude. A job that falls to another scorer is never batched."""
    down = store.scorers_down()
    if _flagged(cfg):
        from . import cloudcredits  # it imports this module
        if cloudcredits.held(store, "claude", cfg.score_model, now):
            return False
    for entry in cfg.score_fallback:
        if credit.is_dated(entry) and not credit.skip_reason(cfg, store, entry, now) \
                and not step_pause(down, scorer_id(*fallback_entry(entry))):
            return True
    return cfg.backend == "claude" and not step_pause(down, scorer_id(cfg.backend, cfg.score_model))


def _flagged(cfg: Config) -> bool:
    """Whether this chain follows the cloud-credits flag (cloudcredits.py): llm.order, with the local model in the
    chain to go to. A Score again on one picked model has none, so the pick is asked."""
    if not cfg.llm.order:
        return False
    from . import cloudcredits  # it imports this module
    return cloudcredits.applies(cfg) and "local" in (cfg.backend, *(fallback_entry(e)[0] for e in cfg.score_fallback))


def scorer_id(backend: str, model: str) -> str:
    """A scoring chain step's name in the store (Store.scorers_down) and on Settings' chain: "agy:gemini-...",
    "claude:" for a backend on its default model."""
    return f"{backend}:{model}"


def chain_steps(cfg: Config) -> list[str]:
    """The scoring chain's steps as scorer_id names, in the order a job meets them: a dated Claude entry, then
    scoring.backend, then the rest of scoring.fallback (a step named twice is listed once)."""
    dated = [e for e in cfg.score_fallback if credit.is_dated(e)]
    ids = [scorer_id(*fallback_entry(e)) for e in dated]
    ids.append(scorer_id(cfg.backend, cfg.score_model))
    ids += [scorer_id(fallback_entry(e)[0], fallback_model(cfg, e)) for e in cfg.score_fallback
            if not credit.is_dated(e)]
    return list(dict.fromkeys(ids))


HELD = "held by hand"  # the start of the reason of a pause set with `jobwatch scorers --pause`, not by a run


def hold_step(store: Store, step: str, until: datetime, reason: str = ""):
    """Pause a chain step by hand (or a whole pool, as pool_id(name)), as a run does when its quota is out: _step
    skips it, with no call, until then."""
    store.set_scorer_down(step, f"{HELD}: {reason}" if reason else HELD, until)


def _step(cfg: Config, store: Store, jobs: list[Job], backend: str, model: str, progress=None, batch: bool = False,
          on_usage: Callable[[dict], None] | None = None, seen: dict | None = None):
    """One step of the scoring chain: skipped, with no call, while it's paused (out of credit or quota: see
    score.paused_until), else tried; a run where any job failed for such a reason pauses it (one that scored some
    jobs and then hit the limit too: the time the error names, the latest if several do), and one that scores
    with no such failure ends a pause. ScoringUnavailable when it can't score at all. With llm.order, a cloud step
    is also skipped while the cloud models are out (cloudcredits.held), and `seen` collects what its failure says
    of them."""
    sid = scorer_id(backend, model)
    if pause := step_pause(store.scorers_down(), sid):
        pool = f" ({pause['pool']})" if pause.get("pool") else ""
        raise ScoringUnavailable(f"{backend} {pause['reason']}{pool}, paused until {pause_end(pause['until'])}")
    flagged = backend != "local" and bool(cfg.llm.order)
    if flagged:
        from . import cloudcredits  # it imports this module
        if _flagged(cfg) and (why := cloudcredits.held(store, backend, model)):
            raise ScoringUnavailable(f"{backend}: {why}")

    def told(text: str):
        if flagged:
            cloudcredits.note({} if seen is None else seen, backend, model,
                              cloudcredits.failed(cfg, store, backend, model, text))

    jobs, resume, sent = _scoring_inputs(cfg, backend, jobs, cfg.prompts)
    if cfg.llm.order and backend == "claude" and on_usage is None:  # not the credit's step: its caps all the same
        on_usage = _capped_claude(cfg, store, model)
    try:
        results, errors = _score_jobs(store, jobs, resume, backend, cfg.cache, workers=cfg.score_workers,
                                      progress=progress, model=model, keychain=cfg.api_keychain,
                                      batch=batch, key_command=cfg.api_key_command, on_usage=on_usage,
                                      **_provider_kwarg(cfg, backend), **sent)
    except ScoringUnavailable as e:
        if found := paused_until(str(e)):
            _pause(store, sid, *found)
        told(str(e))
        raise
    if found := [p for err in errors.values() if (p := paused_until(err))]:
        _pause(store, sid, *max(found, key=lambda p: p[1]))
        told(next(err for err in errors.values() if paused_until(err)))
    elif results:  # it scored: its pool is up (a pause set too long heals here)
        store.clear_scorer_down(sid)
        store.clear_scorer_down(pool_id(pool_of(sid)))
        if flagged:
            cloudcredits.succeeded(store, by="score")
    elif errors:
        told(next(iter(errors.values())))
    return results, errors


# Quota pools: steps that draw on one account's quota or credit, so one out of it means all of them are. agy's Claude
# and GPT models share one quota and its Gemini models another (each with a weekly and a five-hour limit).
POOLS = ("claude_api", "agy_claude_gpt", "agy_gemini", "local")
POOL = "pool:"  # a pool's pause is a scorers_down row named pool:<name>, beside the steps' own
STEP_ONLY = ("model not served",)  # a refusal of one model, not of its account: only that step is paused


def pool_of(step: str) -> str:
    """The quota pool a chain step (scorer_id) draws on: claude_api for Claude's API, agy_gemini for an agy Gemini
    model, agy_claude_gpt for agy's others (its default, Sonnet, included), local, or a scoring.providers API's own
    name."""
    backend, _, model = step.partition(":")
    if backend == "claude":
        return "claude_api"
    if backend == "agy":
        return "agy_gemini" if model.lower().startswith("gemini") else "agy_claude_gpt"
    return backend


def pool_id(pool: str) -> str:
    return f"{POOL}{pool}"


def _pause(store: Store, step: str, reason: str, until: datetime):
    """A run's pause: on the step's whole pool (every step that draws on that quota is skipped), or on the step alone
    for a refusal of its model."""
    store.set_scorer_down(step if reason in STEP_ONLY else pool_id(pool_of(step)), reason, until)


def step_pause(down: dict[str, dict], step: str) -> dict | None:
    """A step's pause now, from Store.scorers_down: its own (held by hand, a model refused) or its pool's, whichever
    ends later; a pool's carries "pool". None when the step is up."""
    found = [p for p in (down.get(step), down.get(pool_id(pool_of(step))) and
                         {**down[pool_id(pool_of(step))], "pool": pool_of(step)}) if p]
    return max(found, key=lambda p: p["until"]) if found else None


def paused_steps(cfg: Config, store: Store) -> dict[str, dict]:
    """{step: pause} for the chain's steps paused now, by their own pause or their pool's (see step_pause), and
    for any other step paused on its own: what Settings dims and `jobwatch scorers` lists."""
    down = store.scorers_down()
    steps = chain_steps(cfg) + [s for s in down if not s.startswith(POOL)]
    return {s: p for s in dict.fromkeys(steps) if (p := step_pause(down, s))}


def pools(cfg: Config, store: Store) -> list[dict]:
    """Each quota pool as a flag: name, available (yes/no), and while it's paused until (ISO), reason, since and
    by_hand. The four POOLS first, then a scoring.providers API in the chain (its own pool)."""
    down = store.scorers_down()
    names = dict.fromkeys([*POOLS, *(pool_of(s) for s in chain_steps(cfg))])
    out = []
    for name in names:
        p = down.get(pool_id(name))
        out.append({"name": name, "available": p is None,
                    **({"until": p["until"], "reason": p["reason"].removeprefix(HELD).removeprefix(": "),
                        "since": p["since"], "by_hand": p["reason"].startswith(HELD)} if p else {})})
    return out


def pause_end(until: str) -> str:
    """When a paused step is tried again, as a line says it: "Tue Dec 1 9:50 PM", or "resumed" for a pause no
    clock ends (the credit's total cap)."""
    end = datetime.fromisoformat(until)
    return "resumed" if end >= UNTIL_RESUMED else end.astimezone().strftime("%a %b %-d %-I:%M %p")


def _scoring_inputs(cfg: Config, backend: str, jobs: list[Job], prompts) -> tuple[list[Job], Path, dict]:
    """(the jobs, the resume, score_jobs' prompts and context), with llm.order's secrets taken out of what leaves
    this computer (llmorder.scoring_inputs)."""
    sent = {"prompts": prompts, **context_kwargs(cfg)}
    if not cfg.llm.order:
        return jobs, cfg.resume, sent
    from . import llmorder  # it imports this module
    try:
        return llmorder.scoring_inputs(cfg, backend, jobs, sent)
    except llmorder.Skip as e:
        raise ScoringUnavailable(f"{backend} isn't sent anything: {e}") from None


def _capped_claude(cfg: Config, store: Store, model: str) -> Callable[[dict], None]:
    """With llm.order, a Claude run outside the credit's own step: held to its caps (ScoringUnavailable), and the
    function that keeps its spend in the ledger."""
    from . import llmorder
    if why := llmorder.claude_blocked(cfg, store, model or default_model("claude")):
        raise ScoringUnavailable(f"claude {why}")
    return lambda usage: credit.record(store, usage)


def context_kwargs(cfg: Config) -> dict:
    """score_jobs' context= and context_mode=, for a scoring.context beyond the resume (none for the resume alone,
    or when nothing passed the checks: see scorecontext)."""
    ctx = scorecontext.current(cfg)
    return {"context": ctx.text, "context_mode": ctx.mode} if ctx.text else {}


def _provider_kwarg(cfg: Config, backend: str) -> dict:
    """score_jobs' provider=, for a backend that is a scoring.providers entry (the built-in ones need none)."""
    provider = cfg.provider(backend)
    return {"provider": provider} if provider else {}


def fallback_model(cfg: Config, entry: str) -> str:
    """The model a scoring.fallback entry scores with: the one it names (agy:gemini-3.8-flash-medium), else agy's
    is scoring.agy_model and the others use shortlist-ai's own."""
    backend, model = fallback_entry(entry)
    return model or (cfg.agy_model if backend == "agy" else "")


def credit_entry(cfg: Config, backend: str, model: str) -> str:
    """The dated Claude entry of scoring.fallback (see credit.py) that scores with this backend and model, or ""."""
    return next((e for e in cfg.score_fallback
                 if credit.is_dated(e) and scorer_id(*fallback_entry(e)) == scorer_id(backend, model)), "")


def unavailable_now(cfg: Config, store: Store, backend: str, model: str) -> str:
    """Why this step can't score now, though it is set up (no call would be made): paused, by a run that met its
    quota, credit or rate limit, or by hand ("paused until Tue Dec 1 9:50 PM: out of quota"), or, for a dated Claude
    entry's model, its credit window or a spend cap (credit.skip_reason). "" when it can score."""
    if pause := step_pause(store.scorers_down(), scorer_id(backend, model)):
        return f"paused until {pause_end(pause['until'])}: {pause['reason']}"
    if (entry := credit_entry(cfg, backend, model)) and (why := credit.skip_reason(cfg, store, entry)):
        return why
    return ""


def rescore_label(backend: str, model: str) -> str:
    """A scorer as the page says it: "claude-sonnet-5-5 (Claude API)", "gemini-3.8-flash-medium (agy)", "local"."""
    where = "Claude API" if backend == "claude" else backend
    return f"{model.split('/')[-1] or backend} ({where})" if model else backend


NO_REQUIREMENTS = "produced no requirements"  # the scorer's word for a posting text with nothing to score


def reread_texts(store: Store, errors: dict[str, str], get=None) -> list[Job]:
    """The jobs whose scoring failed because their kept posting text has no requirements (a page read while it was
    only partly served keeps the company's boilerplate, and a board never reads a known job's text again): each is
    read again from its own page, and when the page now gives a fuller text, that replaces it. The jobs it did
    so for, with the new text, to be scored again; a page that can't be read leaves the job as it is."""
    again = []
    for key, error in errors.items():
        if NO_REQUIREMENTS not in error:
            continue
        job, _ = store.find(key)
        try:
            read = sources.posting(job.posting_url or job.url, get, hosts=(job.company,)) if job.url else None
        except sources.SourceError:
            continue
        if read and len(read.description.strip()) > len(job.description.strip()):
            store.replace_text(job.key, read.description)
            again.append(store.find(job.key)[0])
    return again


def without_closed(store: Store, entries: list[Entry], by: str = "",
                   skipped: dict[str, dict] | None = None) -> list[Entry]:
    """These entries without the jobs whose posting is closed or being checked now (closed_why), read from the
    store as it is at this moment: a job found closed after it was queued for scoring (a fetch or a posting just
    read) is dropped here, when its turn comes, not only when it was lined up. Each one dropped is counted
    (Store.add_score_skipped) and, in `skipped`, kept as {key: closed_why}."""
    records = store.rows(e.job.key for e in entries)
    keep = []
    for e in entries:
        if why := closed_why(records.get(e.job.key, (None, e.record))[1]):
            store.add_score_skipped(e.job.key, why["code"], by)
            if skipped is not None:
                skipped[e.job.key] = why
        else:
            keep.append(e)
    return keep


def score_entries(cfg: Config, store: Store, entries: list[Entry], progress: Callable[[str], None] | None = None,
                  background: bool = False, batch: bool = False, by: str = "", get=None, force: bool = False,
                  skipped: dict[str, dict] | None = None, asked: str = "",
                  on_usage: Callable[[dict], None] | None = None) -> tuple[int, dict[str, str]]:
    """Score these jobs against the resume and store each result, for the job and its same-title postings.
    (how many were scored, {job key: error}). A fallback score for a job the backend failed on records that
    failure too, so the backend tries it again only after SCORE_RETRY (one over the daily limit, tomorrow).
    What was scored, and by which model, goes in the Activity log (Store.log).
    Every way of scoring ends here, and a job whose posting is closed or being checked is not scored (see
    without_closed; it is no error: `skipped` gets {key: why}) unless `force`: one person's press of Score on that
    one job, or `jobwatch score KEY --force`. Nothing automatic passes force.
    asked: the scorer a person picked for these jobs (Score again, see rescore_label): a failure's Activity row says
    nothing else was tried. on_usage: see score_with_fallback."""
    if not force:
        entries = without_closed(store, entries, by, skipped)
    if not entries:
        return 0, {}
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    before = {e.job.key: store.score(e.job.key, rid) for e in entries}  # a re-score's old result, for news()
    progress = progress or (lambda m: print(f"  {m}", file=sys.stderr))
    results, errors = score_with_fallback(cfg, store, [e.job for e in entries], progress=progress,
                                          background=background, batch=batch, on_usage=on_usage)
    if again := reread_texts(store, errors, get):  # a text with no requirements may have been read in part
        more, more_errors = score_with_fallback(cfg, store, again, progress=progress, background=background,
                                                batch=batch, on_usage=on_usage)
        results.update(more)
        for j in again:
            errors.pop(j.key, None)
        errors.update(more_errors)
    for e in entries:
        if e.job.key in results:
            fit = results[e.job.key]
            if background:  # counts toward scoring.per_company; a score asked for by hand doesn't
                store.add_company_usage(_company(e), 1)
            for key in e.keys:
                store.save_score(key, rid, fit)
            if fit.get("fallback") and not _only_limit(fit["fallback"]):
                store.save_score_failure(e.job.key, rid, cfg.score_model, fit["fallback"])
            # as a read of the stored score gives it
            e.fit = brief(scoreread.as_read(fit, cfg.education))
        elif e.job.key in errors and not _only_limit(errors[e.job.key]):
            store.save_score_failure(e.job.key, rid, cfg.score_model, errors[e.job.key])
    gapjudge.after_scoring(cfg, store, [e.job.key for e in entries if e.job.key in results], rid, progress)
    managejudge.in_background(cfg, store, [e for e in entries if e.job.key in results], progress)
    if entries:
        text, ok, lines = _scored_text(entries, results, errors, batch, asked)
        strong = [e for e in entries if (results.get(e.job.key) or {}).get("score", 0) >= STRONG_FIT]
        if strong and len(entries) > 1:
            text += f": {plural(len(strong), 'strong fit')}"
        store.log("score", text, ok, lines, by=by,
                  notable=any(news(cfg, e, results[e.job.key], before[e.job.key]) for e in strong),
                  jobs=[e.job.key for e in entries if e.job.key in results or e.job.key in errors])
    _alert(cfg, store, [e for e in entries if e.job.key in results], results, before)
    return len(results), errors


def _alert(cfg: Config, store: Store, entries: list[Entry], results: dict[str, dict], before: dict) -> None:
    """The high-fit notice (instant.py) for the jobs just scored; a failure there never stops scoring."""
    from . import instant
    if not cfg.notify.fit_at:
        return
    found = [{"key": e.job.key, "title": e.job.title, "company": e.job.display_company, "url": e.job.url,
              "fit": results[e.job.key], "before": before[e.job.key], "rec": e.record,
              "shown": not rejection(e.job, cfg.filters_for(e.job), results[e.job.key],
                                     first_seen=e.record.get("first_seen"))}
             for e in entries if (results[e.job.key].get("score") or 0) >= cfg.notify.fit_at]
    if not found:
        return
    try:
        instant.scored(cfg, store, found)
    except Exception as e:
        print(f"  high-fit notice not sent: {type(e).__name__}: {e}", file=sys.stderr)


STRONG_FIT = 75  # a fit score from this on is a strong fit: the page tells you when one comes in


def news(cfg: Config, e: Entry, fit: dict, before: dict | None) -> bool:
    """A strong fit worth telling you about: a job Today shows (it passes your filters, its new fit too) that you
    haven't queued, applied to or skipped, strong for the first time. A re-score of a job that was already strong
    (the fallback's score done again by the backend, say) isn't news, and nor is a job your filters hide."""
    return (fit.get("score", 0) >= STRONG_FIT and (before or {}).get("score", 0) < STRONG_FIT
            and e.record.get("status", "new") in ("new", "shown")
            and not rejection(e.job, cfg.filters_for(e.job), fit, first_seen=e.record.get("first_seen")))


def asked_line(asked: str) -> str:
    """The detail line of a failed Score again: the scorer the person picked, and that nothing else was tried."""
    return f"You picked {asked} in Score again, so nothing else was tried; the score the job had stays."


def _scored_text(entries: list[Entry], results: dict[str, dict], errors: dict[str, str], batch: bool,
                 asked: str = "") -> tuple[str, bool, list[str]]:
    """An Activity entry for a scoring run: its line, whether anything was scored, and a line per job. A fallback's
    score says why the scorer before it didn't make it ("Fallback: ..."), and a failed Score again who was asked."""
    def model(fit: dict) -> str:
        name = str(fit.get("scored_by") or "").partition(":")[2] or "unknown model"
        return name.rsplit("/", 1)[-1] + (" (fallback)" if fit.get("fallback") else "")

    lines, why = [], {}
    for e in entries:
        role = f"{e.job.display_company}: {e.job.title}"
        if fit := results.get(e.job.key):
            lines.append(f"{round(fit['score'])}/100 {role} ({model(fit)})")
            if fit.get("fallback"):
                why[fit["fallback"]] = why.get(fit["fallback"], 0) + 1
        elif e.job.key in errors:
            lines.append(f"Failed: {role}: {errors[e.job.key]}")
    if len(entries) == 1:
        detail = [f"Fallback: {reason}" for reason in why]
        if asked and not results:
            detail.append(asked_line(asked))
        return f"Scored {lines[0]}" if results else lines[0] if lines else "Scored nothing", bool(results), detail
    failed = sum(e.job.key in errors and e.job.key not in results for e in entries)
    lines += [f"Fallback ({plural(n, 'job')}): {reason}" for reason, n in why.items()]
    return (f"Scored {plural(len(results), 'job')}" + (" through the Batches API" if batch else "")
            + (f", {failed} failed" if failed else ""), bool(results) or not failed, lines)


def compare_picks(cfg: Config, store: Store, n: int, by: str = "") -> list[tuple[Job, dict]]:
    """n open jobs with a fit score for the current resume (by: only ones that backend made), spread evenly from
    the lowest score to the highest, so a comparison with another model or prompts (see compare_scores) covers
    the whole range and filters.min_fit. One per company and title: the same role posted twice scores the same."""
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    fits = store.scores(rid)
    seen, scored = set(), []
    for job, _ in store.jobs():
        fit = fits.get(job.key)
        role = (job.display_company.lower(), job.title.lower())
        if (fit and role not in seen and scorable(job) and job.description.strip()
                and (not by or str(fit.get("scored_by") or "").startswith(f"{by}:"))):
            seen.add(role)
            scored.append((job, fit))
    scored.sort(key=lambda p: p[1]["score"])
    if n <= 0 or not scored:
        return []
    if n >= len(scored):
        return scored
    step = (len(scored) - 1) / max(n - 1, 1)
    return [scored[round(i * step)] for i in range(n)]


def compare_scores(cfg: Config, picks: list[tuple[Job, dict]], backend: str, model: str = "",
                   progress: Callable[[str], None] | None = None,
                   prompts: dict[str, str] | None = None,
                   batch: bool = False) -> tuple[dict[str, dict], dict[str, str]]:
    """These jobs scored again with another backend or model (or prompts to try in place of the watchlist's), to
    see how its scores line up with the stored ones before trusting them side by side (filters.min_fit is one
    cut-off for both). Nothing is stored. batch: Claude through the Message Batches API, at half price."""
    jobs, resume, sent = _scoring_inputs(cfg, backend, [job for job, _ in picks],
                                         cfg.prompts if prompts is None else prompts)
    args = dict(workers=cfg.score_workers, progress=progress, model=model, keychain=cfg.api_keychain, batch=batch,
                key_command=cfg.api_key_command, **_provider_kwarg(cfg, backend), **sent)
    if not (cfg.llm.order and backend == "claude"):
        return score_jobs(jobs, resume, backend, cfg.cache, **args)
    store = Store(cfg.state)  # for the credit's caps and ledger
    try:
        return _score_jobs(store, jobs, resume, backend, cfg.cache, on_usage=_capped_claude(cfg, store, model), **args)
    finally:
        store.close()


def build_digest(cfg: Config, store: Store, include_seen: bool = False, score_top: int | None = None,
                 limit: int | None = None, progress: Callable[[str], None] | None = None,
                 company: str = "") -> Digest:
    """Open jobs that pass the filters, ranked by fit score (when scored), then keyword relevance, and spread out
    (see _spread): at most PER_COMPANY from one company lead, and jobs seen over a week ago go below newer ones.

    Only jobs not yet shown are included unless include_seen. The `score_top` most relevant unscored
    jobs are scored with shortlist-ai first, when a resume is configured. company: only that company's jobs
    (its name or board, as company_key matches them), to pick among one company's roles."""
    entries, rejected = _matching(cfg, store, ("new", "shown") if include_seen else ("new",))
    if want := company_key(company):
        entries = [e for e in entries if want in (company_key(e.job.display_company), company_key(e.job.company))]
    digest = Digest(entries, rejected)
    contacts = load_contacts(cfg)
    if contacts:
        for e in entries:
            e.contacts = contacts.at(e.job.display_company, e.job.company)
    top = cfg.score_top if score_top is None else score_top
    if hint := addon_hint():  # said whether or not this digest scores: its scores are blank without it
        if any(e.fit is None for e in entries):
            digest.note = hint
    elif top:
        if not (cfg.resume and cfg.resume.is_file()):
            digest.note = "scoring skipped: set `resume:` in the config to a resume file"
        else:
            failed = failed_scores(cfg, store)
            todo = [e for e in _group(sorted(entries, key=_ranker(cfg))) if _scorable(e)
                    and e.job.key not in failed][:top]
            if todo:
                digest.scored, digest.score_errors = score_entries(cfg, store, todo, progress)
    entries.sort(key=_ranker(cfg))
    from . import knockout  # (it reads postings with prep.py, which needs this module)

    knockout.mark(cfg, store, entries)
    digest.flagged = _group([e for e in entries if knockout.flagged(e)])
    grouped = _spread(_group([e for e in entries if not knockout.flagged(e)]), decay=cfg.age_decay)
    digest.total = len(grouped)
    digest.entries = grouped[:limit] if limit else grouped
    return digest


def hidden(cfg: Config, store: Store, kind: str = "", limit: int = 100, since: datetime | None = None,
           source: str = "") -> dict:
    """What the filters hide from Today: how many, by which filter (filters.KINDS), and with `kind`, those
    jobs, newest first (`limit` of them). With `since`, only the jobs first seen since then, and all of them
    are listed (`kind` still narrows it): what a fetch or an alert email just brought in that you won't see.
    `source` counts only that source's jobs (manual: the ones from alert emails and links). "companies": each
    company left out (filters.exclude_companies, as written) -> the jobs it would bring back to Today, the ones
    every other filter passes (leftback.py adds what taking one off would ask of the scorer)."""
    if kind and kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    by: dict[str, int] = {}
    companies = dict.fromkeys(cfg.filters.exclude_companies, 0)
    listed = []
    for v in judged_pass(cfg, store).in_status(jobpass.STATUSES):  # Today's statuses: see build_digest
        if (since and datetime.fromisoformat(v.first_seen) < since) or (source and v.source != source) or not v.kind:
            continue
        by[v.kind] = by.get(v.kind, 0) + 1
        if v.kind == "company" and v.alone:
            companies[v.company] = companies.get(v.company, 0) + 1
        if v.kind == kind or (since and not kind):
            listed.append(v)
    listed.sort(key=lambda v: v.age_days if v.age_days is not None else 10_000)
    rows = store.rows(v.key for v in listed[:limit])  # only the jobs listed are read in full
    jobs = [{"key": job.key, "title": job.title, "company": job.display_company, "url": job.url,
             "locations": job.places, "pay": job.pay(), "age_days": v.age_days, "kind": v.kind, "why": v.why}
            for v in listed[:limit] if v.key in rows for job in [rows[v.key][0]]]
    return {"total": sum(by.values()), "by": {k: by[k] for k in KINDS if k in by}, "kind": kind or None,
            "jobs": jobs, "more": max(0, len(listed) - limit), "companies": companies}


def _group(entries: list[Entry]) -> list[Entry]:
    """One entry per company and title: many companies post a role once per region or city. A role on boards that list
    many companies' jobs (two VC funds' portfolio boards both carrying one company's posting) is one entry too."""
    first: dict[tuple, Entry] = {}
    out = []
    for e in entries:
        e.same_title = []
    for e in entries:
        src = sources.SOURCES.get(e.job.source)
        where = ("many", e.job.display_company.casefold()) if src and src.many_companies \
            else (e.job.source, e.job.company)
        k = (*where, " ".join(e.job.listed_title.lower().split()))
        if k in first:
            first[k].same_title.append(e.job)
        else:
            first[k] = e
            out.append(e)
    return out
