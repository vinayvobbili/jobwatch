"""`jobwatch ui`: the same watchlist, digest and queue in a browser page, served from this computer only.

The server listens on 127.0.0.1. Every API call must carry the token embedded in the page it served, and a
Host header naming this machine, so other websites open in the browser can't read or change anything. The
exceptions are the calendar feed and the prep sheets folder, whose addresses hold a secret instead (a calendar
app, or a sheet opened in a tab of its own, can't send the token), and company logos and the page's event stream
(/events), whose addresses hold the token (an <img> or an EventSource can't send it as a header). The rehearsal
page's mic (/rehearse/) takes no token either, since that page is a file: it only turns a recording into text and
counts how it sounded, and answers no other site's page. A rehearse page jobwatch built, opened from the page, moves to
an address of its own (REHEARSE_HOST, see _rehearse_site), which answers that page and its mic and nothing else.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import html as html_mod
import json
import os
import queue as queue_mod
import re
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from functools import cached_property
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import ClassVar
from urllib.parse import parse_qs, quote, unquote, urlparse

import yaml

from . import (
    APP_HOST,
    DEMO_MARK,
    DEV_HOST,
    REHEARSE_HOST,
    __version__,
    actjobs,
    advice,
    ai,
    applynext,
    appscores,
    appstatus,
    askedpay,
    ats,
    atsjudge,
    autofill,
    autoread,
    backup,
    boardfirst,
    briefvoice,
    callrec,
    cardfields,
    challenge,
    chat,
    closed_notice,
    cloudcredits,
    coachweb,
    company,
    comps,
    config,
    contacts,
    cover,
    credit,
    daybrief,
    deploy,
    discover,
    dupes,
    editor,
    estimate,
    extension_folder,
    failures,
    fitstanding,
    floorpreview,
    followup,
    formjob,
    hardreqs,
    ics,
    importruns,
    insights,
    insightsjobs,
    instant,
    interviewerweb,
    interviews,
    joblist,
    jobpass,
    knockout,
    lca,
    learn,
    learnedanswers,
    levels,
    llmorder,
    localmodel,
    logos,
    logtail,
    mock,
    morning,
    mygreenhouse,
    newerbuild,
    notesapi,
    offices,
    officewatch,
    onboard,
    origin,
    outreach,
    paysources,
    plainrules,
    prep,
    prepare,
    prepcheck,
    prepedit,
    prepmany,
    prepmanyweb,
    prepnight,
    prepnotes,
    prepready,
    prepset,
    prepsteps,
    preptrace,
    promptweb,
    providers,
    quiet,
    reached,
    referrals,
    rehearse,
    rejections,
    relinkweb,
    reminders,
    reply,
    report,
    resumeredo,
    resumescore,
    returnprograms,
    returnship,
    reuse,
    rolekinds,
    roundsheets,
    ruletry,
    scorecontext,
    scorestate,
    scorestats,
    slots,
    slotsweb,
    sources,
    speech,
    stillopen,
    stories,
    storyfind,
    suggest,
    tablecsv,
    tailor,
    timeline,
    travel,
    typed,
    uilog,
    updatecheck,
    vcauto,
    videos,
    watchfile,
    writers,
)
from .config import ConfigError
from .filters import KINDS, Filters, pay_top
from .homecountry import choices as country_choices
from .package import Package
from .rounds import ROUNDS, length_of
from .score import (
    Provider,
    ScoringUnavailable,
    addon_hint,
    brief,
    error_text,
    failure_reason,
    interactive_calls,
    provider_key,
    resume_id,
    soft_gaps,
)
from .store import COMP_FIELDS, ENDED, HEALTH_FIELDS, IN_PROGRESS, MANUAL, OVER, STAGES, STATUSES, Store, closed_state
from .watch import (
    MANY_ROLES,
    BotCheck,
    Entry,
    _fits,
    asked_line,
    build_digest,
    claude_scores_first,
    closed_why,
    credit_entry,
    entries_for,
    fallback_model,
    fetch_all,
    hidden,
    job_fit,
    load_contacts,
    pace,
    paused_steps,
    plural,
    pools,
    queue,
    quiet_applications,
    read_mail,
    read_text,
    rescore_label,
    save_job,
    scorable,
    score_entries,
    scoring_line,
    set_link,
    unavailable_now,
    unscored,
    unscored_reason,
    unscored_reasons,
    watched_name,
)

MAX_UPLOAD = 20 * 1024 * 1024
# Score again is watched while it runs: each model call may take this many seconds and is tried once more (a timeout,
# a dropped connection, a 5xx) before the run fails and the page says so (see score.interactive_calls). A call with
# Claude's adaptive thinking judging a long posting can take over a minute, so less would fail good calls.
RESCORE_CALL_TIMEOUT = 120
RESCORE_RETRIES = 1

# Starting up: the page is served at once and the work nobody is waiting for (the store's indexes, scoring what came in
# while the page was down, syncing Reminders, the first board check) waits for the page's first tab to be answered, so
# the first seconds go to what's on screen. With no page asking within STARTUP_WAIT seconds it starts anyway, and a tab
# that never answers holds it for STARTUP_DATA_WAIT at most. TAB_CALLS: the calls that fill a tab.
STARTUP_WAIT = 20.0
STARTUP_DATA_WAIT = 60.0
TAB_CALLS = ("/api/digest", "/api/queue", "/api/applications", "/api/interviews", "/api/company", "/api/comps",
             "/api/referrals", "/api/skills", "/api/activity", "/api/insights", "/api/coaching/resume",
             "/api/coaching/profile")
PREP_SAVE_MAX = 2 * 1024 * 1024  # the edits to one prep sheet
BRIEFS_KEPT = 4  # the morning briefs whose words are still held, for the audio asked for after them
EVENT_PING = 15  # seconds between keep-alive comments on /events
ATS_FACTS_WAIT = 60  # seconds /api/ats/facts?wait=1 holds for the model judging a job's missing keywords
GZIP_MIN = 1024  # a smaller reply isn't worth compressing
GZIP_TYPES = ("text/html", "application/json", "text/calendar", "text/javascript", "text/css")  # what compresses well
IN_LINE = ("queued", "new", "shown")  # the statuses of the jobs the background scorer works through
# a card with no advice yet, or past it
NO_ADVICE = {"advice": None, "verdict": None, "why_points": None, "apply_limit": None}
UPLOADS = {"resume": (".pdf", ".docx", ".txt", ".md"), "connections": (".csv", ".zip")}
# What the extension may offer beyond filling forms, named in /ext/ping: an extension paired with an older jobwatch
# hides a button whose call that jobwatch doesn't have, instead of failing when it's pressed.
EXT_FEATURES = ("posting", "import-list", "reply", "ats", "cover", "list-ladders", "auto-read", "auto-recheck",
                "list-mygreenhouse", "resume-score", "cover-pdf", "draft-choices",
                "ai-rules", "profile-read", "pick", "match", "cover-live")


# What the "posting-saved" event carries: the fields of a read's answer the page's card uses (afterRead)
POSTING_SAVED = ("key", "said", "has_text", "saved", "scoring", "closed", "reopened", "not_scored")
AWAIT_SECONDS = 330  # how long a card's wait for its posting from the person's browser holds (the page gives up at 300)


class ApiError(Exception):
    def __init__(self, message: str, status: int = HTTPStatus.BAD_REQUEST, code: str | None = None):
        super().__init__(message)
        self.status = status
        self.code = code  # a name the page keys on (board_not_found_by_name), beside the words it shows


def _pay_top(cfg, job) -> int | None:
    """A job's top posted pay in the person's own currency (filters.pay_top), as the page sorts and filters by it."""
    got = pay_top(job, cfg.filters_for(job))
    return got[0] if got else None


def _part(q) -> str:
    """The `part` of a call the page makes in two: "list" (the quick answer), "extra" (what takes longer, by job
    key) or "" (both together, as before)."""
    part = (q.get("part") or [""])[0]
    if part not in ("", "list", "extra"):
        raise ApiError("part must be list or extra")
    return part


class Scorer:
    """Scores queued and Today's jobs in the background, queued first, one at a time, so fit scores are there
    when you look. It runs when the page starts, after each check for new jobs and after a new resume, and
    saves each score as it lands. A chat reply or a Score click doesn't wait for it: the local model server
    queues every caller.

    It works in batches (scoring.batch jobs), then rests (scoring.rest minutes) so a long line of jobs doesn't
    keep the computer busy for hours. With nothing left to score it stops: no thread, no timer."""

    def __init__(self, app: App):
        self.app = app
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._again = False  # asked to run again while running: new jobs may have come in
        self._rest: threading.Timer | None = None  # runs the next batch when the rest is over
        self._failed: dict[str, str] = {}  # job key -> why it failed to score (also kept in the store)
        self.done = 0
        self.left = 0
        self.current = ""
        self.current_key = ""
        self.error = ""
        self.stopped = ""  # why background scoring stopped short, until it runs again

    def reasons(self, cfg, store) -> dict[str, dict]:
        """Why each queued and Today's unscored job has no score yet, with what this scorer knows (see
        unscored_reasons). Working them out reads the scorer's whole line (every job Today could list), so they are
        kept until the state file is written, the watchlist or the resume changes, or what this scorer knows does."""
        failed, stopped = dict(self._failed), "" if self._thread else self.stopped
        rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id) if cfg.resume and cfg.resume.is_file() else None
        made_from = (hashlib.sha256(repr(cfg).encode()).hexdigest(), rid, sorted(failed.items()), self.current_key,
                     stopped)
        kept = jobpass.remembered(store, "unscored-reasons", made_from,
                                  lambda: unscored_reasons(cfg, store, failed, self.current_key, stopped))
        out = {key: dict(why) for key, why in kept.items()}
        for key in list(self.app.rescoring):  # one being scored when asked: a posting just read, say
            if key in out:
                out[key] = {"code": "scoring", "text": "Being scored now"}
        return out

    def status(self) -> dict:
        return {"running": self._thread is not None, "done": self.done, "left": self.left,
                "current": self.current, "error": self.error}

    def kick(self):
        with self._lock:
            if self._thread:
                self._again = True
                return
            self._stop_rest()  # something new came in: no need to wait out the rest
            self._thread = threading.Thread(target=self._run, name="jobwatch-scorer", daemon=True)
            self._thread.start()

    def wait(self, timeout: float | None = None):
        if t := self._thread:
            t.join(timeout)

    def _stop_rest(self):
        if self._rest:
            self._rest.cancel()
            self._rest = None

    def _run(self):
        while True:
            self.stopped = ""
            rest = 0  # seconds to rest before the rest of the line, when a batch ends with jobs left
            try:
                batch = self.app._cfg().score_batch
                steps = 0
                while n := self._step():
                    steps += n
                    if batch and steps >= batch and self.left:
                        rest = self.app._cfg().score_rest * 60
                        break
            except Exception as e:  # never take the page down: say why scoring stopped
                self.error = f"{type(e).__name__}: {e}" if not isinstance(e, ScoringUnavailable) else str(e)
                self.stopped = self.error
                uilog.say(f"jobwatch: background scoring stopped: {self.error}")
                self.app.log("score", "Background scoring stopped", ok=False, detail=[self.error], by="background",
                             notable=True)
            with self._lock:
                if not self._again:
                    left = self.left
                    self._thread, self.current, self.current_key, self.left = None, "", "", (left if rest else 0)
                    if rest:
                        self._rest = threading.Timer(rest, self.kick)
                        self._rest.daemon = True
                        self._rest.start()
                    return
                self._again = False

    def _step(self) -> int:
        """Score the most relevant unscored job, or with scoring.batch_api as many as Claude may score today, as
        one batch (half price; it waits minutes to hours, which a background thread can). How many it tried: 0
        when there's nothing to do."""
        cfg = self.app._cfg()
        if not cfg.auto_score or addon_hint():
            return 0
        store = Store(cfg.state)
        try:
            todo = [e for e in unscored(cfg, store, self._failed)
                    if e.job.key not in self.app.rescoring]  # being scored already: not paid for twice
            self.left = len(todo)
            if not todo:
                return 0
            # scoring.batch_api: only while Claude scores first (scoring.backend, or a dated Claude entry ahead of
            # it); a job that falls to another scorer is scored as usual. Only this thread batches: a score asked
            # for in the page is one immediate call.
            batch = cfg.score_batch_api and claude_scores_first(cfg, store)
            if batch and cfg.backend == "claude":
                room = max(cfg.score_daily - store.score_usage(cfg.backend), 0) if cfg.score_daily else len(todo)
            else:
                room = len(todo)  # a dated entry is capped in dollars (credit.py), a chunk at a time
            batch = batch and room > 0
            group = todo[:room] if batch else todo[:1]
            e = group[0]
            self.current = (f"{len(group)} jobs through Claude's Batches API (half price)" if batch and len(group) > 1
                            else f"{e.job.display_company}: {e.job.title}")
            self.current_key = e.job.key
            scored, errors = score_entries(cfg, store, group, progress=lambda m: None, background=True,
                                           by="background", batch=batch)
        finally:
            store.close()
        self.done += scored
        self.left -= len(group)
        self.current_key = ""
        for g in group:
            if g.job.key in errors:
                self._failed[g.job.key] = errors[g.job.key]
                self.error = f"{g.job.display_company}: {g.job.title}: {errors[g.job.key]}"
        return len(group)


def slot(times, now: datetime, after: bool = False) -> datetime:
    """The latest of these times of day (this computer's clock) at or before `now`, or with `after` the first
    one after it, as an aware datetime."""
    local = now.astimezone()
    days = (0, 1) if after else (0, -1)
    near = [datetime.combine(local.date() + timedelta(days=d), t, local.tzinfo) for d in days for t in times]
    return min(s for s in near if s > local) if after else max(s for s in near if s <= local)


class Refresher:
    """Checks the boards for new jobs in the background, on the watchlist's schedule (fetch_every: every 6 hours
    unless it says otherwise; off: only when asked), so Today doesn't go stale while nobody presses the button.
    When the page starts it checks if the last check (from the page, `jobwatch fetch` or MCP: see
    Store.last_fetch) is older than that, and then again each time that long has passed. It looks at the clock
    every `tick` seconds rather than sleeping the whole interval, so a computer that slept checks soon after it
    wakes, and a new fetch_every applies without a restart. A check where every board failed (no network) is
    tried again after RETRY.

    One check at a time: pressing the button while one runs (scheduled or not) waits for it and gets its counts,
    so no board is asked twice. Each check is the same as pressing the button, and the background scorer picks
    up its new jobs. Boards added since the last check are read soon by themselves, only them (see due)."""

    RETRY = timedelta(minutes=15)
    NEW_BOARD_WAIT = timedelta(minutes=2)  # after a check, before a board added since is read: boards come in a row

    def __init__(self, app: App, tick: float = 60):
        self.app, self.tick = app, tick
        self._lock = threading.Lock()
        self._current: Future | None = None  # the check running now, which a second ask waits for
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.tried: datetime | None = None   # when the last scheduled check started
        self.tried_boards: frozenset[str] = frozenset()  # the watchlist's boards then
        self.tried_added: datetime | None = None  # when newly added boards were last read by themselves
        self.added: dict | None = None       # what that read found: {at, new}, for Today
        self._added_only = False             # whether the check running now reads only newly added boards
        self.error = ""                      # why the last scheduled check failed, until one works
        self.lca_tried: datetime | None = None  # when the LCA data was last refreshed (or tried)
        self.mail_read: datetime | None = None  # when the page last read the mailbox, alone or in a check

    @property
    def running(self) -> bool:
        return self._current is not None

    def fetch(self, by: str = "page", added_only: bool = False) -> dict:
        """Check every board now, or wait for the check already running; its counts, errors and summary. `by`:
        what started it, for the Activity log (page: the button; schedule). added_only: read just the boards never
        read yet, which counts as no check (a check asked for while that runs follows it)."""
        while True:
            with self._lock:
                mine = self._current is None
                if mine:
                    self._current, self._added_only = Future(), added_only
                current, partly = self._current, self._added_only
            if mine:
                break
            out = current.result()
            if added_only or not partly:
                return out
        if not added_only:
            self.mail_read = datetime.now(UTC)  # a check reads the mailbox too
        try:
            # (not the watchlist's lock: a save goes ahead meanwhile, and a board the check adds reads the file afresh)
            with self.app.checking:
                out = self.app._with_store(lambda cfg, store: self._fetch(cfg, store, by, added_only))
        except BaseException as e:
            with self._lock:
                self._current = None
            current.set_exception(e)
            raise
        if added_only:
            self.added = {"at": datetime.now(UTC).isoformat(), "new": out["new"]}
        with self._lock:
            self._current = None
        current.set_result(out)
        self.app.score_in_background()
        return out

    @staticmethod
    def _fetch(cfg, store, by: str = "", added_only: bool = False) -> dict:
        checks = store.board_checks() if added_only else {}
        added = tuple(b.entry for b in cfg.boards if b.entry not in checks) if added_only else ()
        if added_only and not added:  # taken off the watchlist since
            return {"boards": 0, "jobs": 0, "new": 0, "errors": {}, "warnings": {}, "cut": {}, "summary": ""}
        r = fetch_all(cfg, store, by=by, added=added)
        return {"boards": r.boards, "jobs": r.jobs, "new": len(r.new), "errors": r.errors, "warnings": r.warnings,
                "cut": r.cut, "summary": report.fetch_summary(r)}

    def mail_due(self, now: datetime | None = None) -> bool:
        """Whether the mailbox is due a read of its own (alerts.imap.every): none since that long ago, alone or in a
        check, and no check running now, since that reads it anyway. A failed read waits the same interval."""
        now = now or datetime.now(UTC)
        if not self.app.path.is_file() or self.running:
            return False
        try:
            cfg = self.app._cfg()
        except ConfigError:
            return False
        every = cfg.imap.every if cfg.imap else None
        return bool(every) and (self.mail_read is None or now - self.mail_read >= every)

    def read_mail(self, now: datetime | None = None, by: str = "schedule") -> int:
        """Read the mailbox alone, for the jobs that came in by email since; how many are new. Their scores follow."""
        self.mail_read = now or datetime.now(UTC)
        with self.app.checking:
            found = self.app._with_store(lambda cfg, store: read_mail(cfg, store, by=by))
        self.app.score_in_background()
        return len(found.new)

    def due(self, now: datetime | None = None) -> str:
        """What is due: "all", a scheduled check; "added", a read of the boards added since the last one; "", nothing.

        A check is due when fetch_every is on, there are boards, the last check is older than fetch_every (or
        there's none) and no scheduled check started in the last RETRY. With times of day (fetch_at), it's due once
        the latest of them has passed with no check since: one missed while the computer slept is caught up once,
        and a check by hand after it counts.

        A board added since the last check (never read) is read NEW_BOARD_WAIT after the last check or try, and
        only the new ones: onboarding adds boards while the first check runs, and they waited for the next one while
        Today said the boards were checked. (Reading everything for them meant a whole check after every restart
        and after every check that started watching a board.)"""
        now = now or datetime.now(UTC)
        if not self.app.path.is_file():
            return ""
        try:
            cfg = self.app._cfg()
        except ConfigError:  # the page shows what's wrong with the watchlist; check once it's fixed
            return ""
        if not (cfg.fetch_every or cfg.fetch_at) or not cfg.boards:
            return ""
        store = Store(cfg.state)
        try:
            last, checks = store.last_fetch(), store.board_checks()
        finally:
            store.close()
        if last is None:
            late = True
        elif cfg.fetch_at:
            late = last["at"] < slot(cfg.fetch_at, now)
        else:
            late = now - last["at"] >= cfg.fetch_every
        if late and not (self.tried and now - self.tried < self.RETRY):
            return "all"
        unread = {b.entry for b in cfg.boards if b.entry not in checks}
        if not unread or any(t and now - t < self.NEW_BOARD_WAIT
                             for t in (self.tried, self.tried_added, last and last["at"])):
            return ""
        if last is None:  # no check has read anything yet: a board added since the try is worth another at once
            return "all" if unread - self.tried_boards else ""
        return "added"

    def run_due(self, now: datetime | None = None):
        """Do what is due (see due), as the schedule's thread does."""
        what = self.due(now)
        if what == "all":
            self.tried = datetime.now(UTC)
            self.tried_boards = frozenset(b.entry for b in self.app._cfg().boards)
            out = self.fetch(by="schedule")
            self.error = "" if out["boards"] or not out["errors"] else "every board failed"
            self.after_scheduled(out)
        elif what:
            self.tried_added = datetime.now(UTC)
            self.fetch(by="schedule", added_only=True)

    def status(self, cfg, store) -> dict:
        """For Today: when the boards were last checked (at, ISO), running, how often they're checked by
        themselves (every_hours; None: off, at set times, or no schedule running), the set times (times, "14:00";
        next, ISO), the last check's new count, errors and warnings, and whether the daily backup has stopped."""
        last = store.last_fetch()
        every = cfg.fetch_every if self._thread else None
        times = cfg.fetch_at if self._thread else ()
        return {"running": self.running, "at": last["at"].isoformat() if last else None,
                "every_hours": every.total_seconds() / 3600 if every else None,
                "times": [t.strftime("%H:%M") for t in times],
                "next": slot(times, datetime.now(UTC), after=True).isoformat() if times else None,
                "new": last["new"] if last else 0, "errors": last["errors"] if last else {},
                "warnings": last["warnings"] if last else {}, "error": self.error, "backup": backup.overdue(),
                "added": self.added}  # the last read of newly added boards alone: {at, new}, or null

    def start(self):
        with self._lock:
            if self._thread:
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="jobwatch-refresher", daemon=True)
            self._thread.start()

    def stop(self, timeout: float | None = None):
        """Stop the schedule, waiting for a check that's running."""
        self._stop.set()
        if t := self._thread:
            t.join(timeout)
        self._thread = None

    def after_scheduled(self, out: dict) -> threading.Thread | None:
        """What follows a scheduled check that read a board: the morning digest (once a day, see morning.py), in a
        thread of its own, since it waits for the scorer and the schedule goes on meanwhile."""
        if not out["boards"]:
            return None
        t = threading.Thread(target=self.app.morning_digest, name="jobwatch-digest", daemon=True)
        t.start()
        threading.Thread(target=self.app.vc_gap, name="jobwatch-vcgap", daemon=True).start()
        return t

    def _run(self):
        while not self._stop.is_set():
            try:
                self.run_due()
            except Exception as e:  # never take the page down: say why, and try again later
                self.error = f"{type(e).__name__}: {e}"
                uilog.say(f"jobwatch: scheduled check for new jobs failed: {self.error}")
            try:  # high-fit notices that waited out the quiet hours or the gap since the last one (instant.py)
                self.app._with_store(instant.flush)
            except Exception as e:
                uilog.say(f"jobwatch: high-fit notice failed: {type(e).__name__}: {e}")
            try:
                if self.mail_due():
                    self.read_mail()
            except Exception as e:  # the same: the next read is a while off, and the next check reads it too
                uilog.say(f"jobwatch: reading job-alert emails failed: {type(e).__name__}: {e}")
            self.refresh_lca()
            try:
                self.check_cloud()
            except Exception as e:  # claimed before any call, so a failure here waits for tomorrow's
                uilog.say(f"jobwatch: checking the cloud models failed: {type(e).__name__}: {e}")
            self._stop.wait(self.tick)

    def check_cloud(self, now: datetime | None = None) -> bool:
        """The daily check of whether llm.order's cloud models are back, when it's due (cloudcredits.due: only while
        they're out; one slept through runs at the next start). Whether it ran."""
        if not self.app.path.is_file():
            return False
        try:
            if not self.app._with_store(lambda cfg, store: cloudcredits.due(cfg, store, now)):
                return False
        except (ApiError, ConfigError):  # the page says what's wrong with the watchlist
            return False
        self.app.cloud_check("schedule", now)
        return True

    LCA_RETRY = timedelta(days=1)

    def refresh_lca(self, now: datetime | None = None) -> bool:
        """Refreshes the H-1B LCA cache (lca.py) when it's older than lca.REFRESH, if `jobwatch lca update` made
        one: a download of several hundred MB, so a failed try waits LCA_RETRY. Whether it ran."""
        now = now or datetime.now(UTC)
        if not self.app.path.is_file():  # no watchlist, so no cache either: not a failed refresh, every tick
            return False
        if self.lca_tried and now - self.lca_tried < self.LCA_RETRY:
            return False
        try:
            path = lca.cache_path(self.app._cfg())
            if not lca.stale(path, now):
                return False
            self.lca_tried = now
            out = lca.update(path, say=lambda line: None)
            store = Store(self.app._cfg().state)
            try:
                store.log("pay", f"Refreshed the H-1B LCA data: {out['rows']:,} filings", by="schedule")
            finally:
                store.close()
            return True
        except Exception as e:  # never take the page down: tried again tomorrow
            uilog.say(f"jobwatch: refreshing the H-1B LCA data failed: {type(e).__name__}: {e}")
            return False


class PayLookup:
    """Looks up expected pay on Levels.fyi in the background for the jobs on the page (see levels.py), so the page
    never waits on it: up to levels.QUEUE pages a run, a couple of seconds apart. Only runs with pay.levels on."""

    def __init__(self, app: App):
        from .alerts import Robots
        self.app = app
        self.robots = Robots()  # Levels.fyi's robots.txt, read once
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._todo: list[str] = []

    @property
    def running(self) -> bool:
        return self._thread is not None

    def kick(self, keys: list[str]):
        with self._lock:
            self._todo = list(dict.fromkeys(self._todo + keys))
            if not self._thread:
                self._thread = threading.Thread(target=self._run, name="jobwatch-pay", daemon=True)
                self._thread.start()

    def wait(self, timeout: float | None = None):
        if t := self._thread:
            t.join(timeout)

    def _run(self):
        try:
            cfg = self.app._cfg()
            store = Store(cfg.state)
            looked, looked_keys, found = [], [], 0
            try:
                reader = levels.Reader(store, levels.QUEUE, robots=self.robots)
                while cfg.pay.levels and reader.budget > 0 and not reader.refused:
                    with self._lock:
                        if not self._todo:
                            break
                        key = self._todo.pop(0)
                    job = store.find(key)[0]
                    pay = levels.expected(cfg, store, job, reader=reader)
                    looked.append(f"{job.display_company}: {job.title}")
                    looked_keys.append(job.key)
                    found += isinstance(pay, levels.Estimate)
                if looked:
                    store.log("pay", f"Looked up expected pay on Levels.fyi for {plural(len(looked), 'job')}: "
                              f"{found} found", detail=looked, by="background", jobs=looked_keys)
            finally:
                store.close()
        except Exception as e:  # never take the page down
            uilog.say(f"jobwatch: pay lookup stopped: {type(e).__name__}: {e}")
        finally:
            with self._lock:
                self._thread, self._todo = None, []  # what's left is asked for on the page's next look


class LogoLookup:
    """Looks up company logos in the background (see logos.py) for the companies the page asked for and doesn't
    have yet, a second or so apart; the page shows them the next time it draws a company."""

    def __init__(self, app: App):
        self.app = app
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._todo: list[str] = []

    def kick(self, names: list[str]):
        with self._lock:
            self._todo = list(dict.fromkeys(self._todo + names))
            if not self._thread:
                self._thread = threading.Thread(target=self._run, name="jobwatch-logos", daemon=True)
                self._thread.start()

    def wait(self, timeout: float | None = None):
        if t := self._thread:
            t.join(timeout)

    def _run(self):
        from .alerts import Robots
        try:
            store = Store(self.app._cfg().state)
            try:
                robots = Robots()
                while True:
                    with self._lock:
                        names, self._todo = self._todo, []
                    if not names:
                        break
                    jobs = (j for j, _ in store.iter_jobs(include_closed=True))  # streamed: not all held at once
                    if found := logos.look_up(store, names, jobs, robots=robots):
                        store.log("logos", f"Found {plural(len(found), 'company logo')}", detail=found,
                                  by="background")
            finally:
                store.close()
        except Exception as e:  # never take the page down
            uilog.say(f"jobwatch: logo lookup stopped: {type(e).__name__}: {e}")
        finally:
            with self._lock:
                self._thread, self._todo = None, []


class Solver:
    """Passes a board's "prove you are human" check in a browser window (challenge.solve), one board at a time, in a
    thread of its own: the request that starts it answers at once, and the page asks how it goes (state) until it is
    done. The state of the last solve of each board is kept until the next one starts."""

    def __init__(self, app: App, solve: Callable | None = None):
        self.app, self._solve = app, solve  # None: challenge.solve
        self._lock = threading.Lock()
        self._states: dict[str, dict] = {}
        self._thread: threading.Thread | None = None
        self._cancel = threading.Event()  # set by cancel(): the running solve stops
        self._line: Callable = challenge.progress_line

    @property
    def running(self) -> str:
        """The board being solved now, or ""."""
        with self._lock:
            return next((e for e, s in self._states.items() if s["stage"] != "done"), "")

    def start(self, entry: str, work: Callable | None = None, line: Callable = challenge.progress_line) -> dict:
        """Start a solve. `work(cfg, cancel, tick)`, when given, is the solve (a posting's: post_posting_solve) and
        returns the fields of its done state; else the board `entry` is solved. `line(stage, seconds)` words the
        progress. One window at a time, whatever it is for."""
        with self._lock:
            if self._thread:
                raise ApiError("A browser window is already open for a site's check: finish that one first.",
                               HTTPStatus.CONFLICT)
            self._cancel = threading.Event()
            self._line = line
            self._states[entry] = {"entry": entry, "stage": "opening", "seconds": 0.0, "line": line("opening", 0)}
            self._thread = threading.Thread(target=self._run, args=(entry, work), name="jobwatch-solve", daemon=True)
            self._thread.start()
            return dict(self._states[entry])

    def cancel(self, entry: str) -> bool:
        """Stop the solve of `entry` (its window closes, nothing is read); whether it was running."""
        with self._lock:
            s = self._states.get(entry)
            if not (self._thread and s and s["stage"] != "done"):
                return False
            self._cancel.set()
            return True

    def state(self, entry: str) -> dict | None:
        with self._lock:
            s = self._states.get(entry)
            return dict(s) if s else None

    def wait(self, timeout: float | None = None):
        if t := self._thread:
            t.join(timeout)

    def _tick(self, entry: str, stage: str, seconds: float):
        with self._lock:
            self._states[entry].update(stage=stage, seconds=round(seconds, 1), line=self._line(stage, seconds))

    def _run(self, entry: str, work: Callable | None = None):
        done: dict = {"stage": "done", "ok": False}
        tick = lambda stage, seconds: self._tick(entry, stage, seconds)  # noqa: E731
        try:
            cfg = self.app._cfg()
            if work:
                done.update(work(cfg, self._cancel, tick))
            else:
                out = (self._solve or challenge.solve)(cfg, entry, tick=tick, by="page")
                done.update(ok=out.ok, said=out.said, jobs=out.jobs, new=out.new, seconds=round(out.seconds, 1))
                if out.new:
                    self.app.score_in_background()
        except (challenge.BrowserMissing, ValueError, ApiError) as e:
            done["said"] = str(e)
        except Exception as e:  # never take the page down
            done["said"] = f"The browser window stopped: {type(e).__name__}: {e}"
            uilog.say(f"jobwatch: solving {entry}'s check stopped: {type(e).__name__}: {e}")
        if not work:
            try:
                done["status"] = self.app._with_store(lambda cfg, store: failures.status(
                    entry, next((b.name or b.board for b in cfg.boards if b.entry == entry), entry),
                    store.board_checks().get(entry)))
            except Exception:  # the card redraws from Activity's own answer
                done["status"] = None
        with self._lock:
            self._states[entry].update(done)
            self._thread = None


class Discoverer:
    """Where should jobwatch look: the starter directory's boards read for the watchlist's titles and places
    (discover.run with add), in a thread of its own. The request that starts it answers at once; the page asks how
    it goes (state) while the person moves on, and Today fills as boards with matching jobs are kept. One run at a
    time; the last one's state is kept until the next starts."""

    def __init__(self, app: App, run: Callable | None = None):
        self.app, self._run_fn = app, run  # None: discover.run
        self._lock = threading.Lock()
        self._state: dict | None = None
        self._started = 0.0
        self._thread: threading.Thread | None = None

    def state(self) -> dict:
        """{"running", "seconds", "progress" (discover.Progress), "error"}; "why" says what's missing before a run
        can start (no title yet)."""
        with self._lock:
            s = dict(self._state or {"running": False, "progress": None, "error": ""})
            if self._state:
                s["seconds"] = round((s.pop("ended", None) or time.monotonic()) - self._started, 1)
        try:
            s["why"] = discover.why_not(self.app._cfg())
        except (ApiError, config.ConfigError) as e:
            s["why"] = str(e)
        return s

    def start(self) -> dict:
        with self._lock:
            if not (self._thread and self._thread.is_alive()):
                cfg = self.app._cfg()
                if why := discover.why_not(cfg):
                    raise ApiError(why)
                self._started = time.monotonic()
                self._state = {"running": True, "progress": discover.Progress().to_dict(), "error": ""}
                self._thread = threading.Thread(target=self._run, name="jobwatch-discover", daemon=True)
                self._thread.start()
        return self.state()

    def wait(self, timeout: float | None = None):
        if t := self._thread:
            t.join(timeout)

    def _heard(self, p: discover.Progress):
        with self._lock:
            self._state["progress"] = p.to_dict()
        if p.watching:
            self.app.events.publish("discover", p.to_dict())

    def _run(self):
        error = ""
        try:
            self.app._with_store(lambda cfg, store: (self._run_fn or discover.run)(
                cfg, store, add=True, progress=self._heard, by="page"))
            self.app.score_in_background()
        except Exception as e:  # never take the page down
            error = f"Looking for companies stopped: {type(e).__name__}: {e}"
            uilog.say(f"jobwatch: {error}")
        with self._lock:
            self._state.update(running=False, error=error, ended=time.monotonic())


class Events:
    """What the page hears without asking (Server-Sent Events on /events): each open page has a queue, and publish
    puts an event on every one. A page that goes away is dropped when its stream ends."""

    def __init__(self):
        self._lock = threading.Lock()
        self._queues: set[queue_mod.Queue] = set()

    def subscribe(self) -> queue_mod.Queue:
        q = queue_mod.Queue()
        with self._lock:
            self._queues.add(q)
        return q

    def unsubscribe(self, q: queue_mod.Queue):
        with self._lock:
            self._queues.discard(q)

    def publish(self, kind: str, data: dict):
        with self._lock:
            for q in self._queues:
                q.put((kind, data))


class App:
    """The API behind the page. Each method takes the request's query or JSON body and returns JSON data.
    With `background`, fit scores are worked out behind the scenes (see Scorer), and so is expected pay (PayLookup).
    The boards are checked on a schedule once `refresher.start()` is called (serve does)."""

    QUEUE_KEPT_FOR = 30 * 60  # seconds the queue's last answer may stand in for a new one during a check
    copy = False    # the page over a temporary copy of the store (timing.copy_app)
    demo = None     # demo mode (jobwatch/demo/session.py: Demo), set only on the page `jobwatch ui --demo` runs
    banded = True   # False only when asked: public screenshots and recordings (`jobwatch ui --no-band`)

    def __init__(self, config_path: Path, background: bool = False, role: str = "", note: str = ""):
        self.path = config_path
        # "prod": the page you use, run from the prod checkout (deploy.py): it offers the updates on origin/main.
        # "dev": the page for trying a change (devmode.py), on a copy of the data. Any page but the live one has a
        # strip across the top that says which it is (see strip); note: the dev page's words for it.
        self.role, self.note = role, note
        self._used_at = 0.0  # when the page was last marked used (mark_used)
        self._saved_jobs: tuple[float, tuple] | None = None  # (when, plainrules.saved()): a rule's examples read them
        self._deploy_proc: subprocess.Popen | None = None  # the deploy the page started, and where its output begins
        self._deploy_log_from = 0
        self._deploy_seen: tuple[float, dict] | None = None  # (when, status) of the last look at prod's checkout
        self._fetched_at = 0.0
        self._tests_seen: tuple[float, tuple[str, str], object] | None = None  # (when, (prod, target), cichecks.Checks)
        self._tests_reading = False
        self.posts = 0  # calls that changed something, counted: what get_queue's kept answers were made before
        self._queue_kept: dict[str, tuple[int, float, object]] = {}  # part -> (posts, when, the answer), see get_queue
        # A watchlist read-modify-write (and its file_version check) at a time: held for a file's read and write only,
        # so a save never waits on a check (config.WRITING, shared with a check's own writes: see suggest.auto_watch)
        self.lock = config.WRITING
        self.checking = threading.Lock()  # one check for new jobs or mailbox read at a time: minutes, network and all
        self.looking = threading.Lock()  # one look for suggested companies' boards at a time
        self.events = Events()
        self.lookups: list[threading.Thread] = []  # looks for a job on its company's own board (ext_posting)
        self.imports = importruns.Runs()  # the extension's list imports (ext_import_list)
        self.rescoring: set[str] = set()  # jobs being scored when asked (post_rescore, a posting just read), one each
        self.rescore_runs: dict[str, dict] = {}  # a Score again running: {key: {backend, model, since}}, for its dialog
        self.rescore_failed: dict[str, str] = {}  # why a job's last Score again got no score, until the next one
        self._rescore_again: set[str] = set()  # a posting's text replaced while its job was being scored: once more
        self._rescoring_lock = threading.Lock()
        self._cloud_lock = threading.Lock()  # one check of the cloud models at a time (cloud_check)
        self.awaiting: dict[str, float] = {}  # job key -> until when a card waits for its posting (post_posting_await)
        self.scorer = Scorer(self)
        self.pay = PayLookup(self)
        self.drills = prepedit.DrillQueue(lambda sheet, cap: prepedit.render_drill(sheet, cap, self.path), self.log)
        self.logos = LogoLookup(self)
        self.refresher = Refresher(self)
        self.solver = Solver(self)
        self.discoverer = Discoverer(self)
        self.office_boards = officewatch.OfficeBoards(self)
        # "Prepare several" and the nightly packets: one thread moves them along (prepmany.py)
        self.prep_runner = prepmany.Runner(self._with_store, night=prepnight.maybe)
        self.background = background
        self.port: int | None = None  # where the page listens, once serving (the digest's notification opens it)
        self._digest_kept: tuple | None = None  # (token, when, digest) of the last Today list, for its extra call
        # the morning brief: the words of the last few ({id: sentences}) and the audio of the last one made, held in
        # memory only; one voice at a time
        self._briefs: dict[str, list[dict]] = {}
        self._brief_audio: tuple[str, list[str]] | None = None
        self._voice_lock = threading.Lock()
        self.first_call = threading.Event()  # set by the first API answer sent, and first_data by the first tab's
        self.first_data = threading.Event()  # (see TAB_CALLS): the startup work waits for them
        self._background_lock = threading.Lock()  # start_background against stop_background
        self._closed = False
        # Insights' rows (insights.rows: a second or two on a big store) and the fingerprints of the files they were
        # read from (see _insights_rows); one build at a time
        self._insight_rows: tuple[tuple, list[dict]] | None = None
        self._insights_lock = threading.Lock()

    def score_in_background(self):
        if self.background:
            self.scorer.kick()

    def warm(self) -> list[str]:
        """What makes later reads quick, made after the page's first answers: the store's indexes (see
        Store.ensure_indexes). The names built; never raises."""
        try:
            return self._with_store(lambda cfg, store: store.ensure_indexes())
        except Exception as e:  # a convenience: the page works without it
            uilog.say(f"jobwatch: building the store's indexes stopped: {type(e).__name__}: {e}")
            return []

    def warm_queue(self):
        """What the Queue's second call reads that is slow to work out once and quick to reuse (see Scorer.reasons,
        offices.tech_seen), made as the page starts, not at its first visit: seconds on a big store, which the cards'
        Why rows and bottom lines would otherwise wait for. Callers at the same moment share one run (see
        jobpass.remembered). Never raises."""
        def run(cfg, store):
            self.scorer.reasons(cfg, store)
            if cfg.filters.nearby_offices:
                offices.tech_seen(cfg, store)
        try:
            self._with_store(run)
        except Exception as e:  # a convenience: the Queue works without it
            uilog.say(f"jobwatch: warming the Queue stopped: {type(e).__name__}: {e}")

    def stop_background(self, timeout: float | None = 10.0):
        """End the schedule for good, as the server closes: one still waiting to start (see start_background) never
        does, and a running check is waited for `timeout` seconds at most."""
        with self._background_lock:
            self._closed = True
        self.first_call.set()  # a start still waiting for the page's first answers goes on, and finds this closed
        self.first_data.set()
        self.prep_runner.stop()
        self.refresher.stop(timeout)

    def start_background(self):
        """The work nobody is waiting for, once the page has had its first answers (see STARTUP_WAIT): the indexes,
        scoring what came in while the page was down, syncing Reminders with the follow-up days, and the schedule
        (which checks the boards at once when the last check is older than fetch_every)."""
        if STARTUP_WAIT > 0 and self.first_call.wait(STARTUP_WAIT):
            self.first_data.wait(STARTUP_DATA_WAIT)
        with self._background_lock:  # a server closed while this waited starts nothing
            if self._closed:
                return
            if self.path.is_file():
                threading.Thread(target=self.warm, name="jobwatch-indexes", daemon=True).start()
                self.score_in_background()
                threading.Thread(target=self.sync_reminders, daemon=True).start()
                self.prep_runner.start()  # picks up where it was: jobs mid-Prepare, a batch sent before a restart
            self.refresher.start()

    def sync_reminders(self):
        """Make Reminders match the follow-up days (when follow_ups: reminders); never raises."""
        try:
            self._with_store(lambda cfg, store: reminders.sync_quietly(cfg, store))
        except ApiError:
            pass

    def strip(self, port: int) -> tuple[str, str] | None:
        """(name, words) for the strip across a page that must not be taken for the live one. None for the live page:
        prod's, or the page of a computer with no prod page set up, where it is the only one. None too when switched
        off (banded)."""
        if not self.banded or self.role == "prod":
            return None
        if self.role == "dev":
            name, words = "DEV", self.note or "Dev copy: not your real data"
        elif (self.path.parent / DEMO_MARK).exists():
            name, words = "DEMO", "Made-up demo data"
        elif self.copy:
            name, words = "TEST COPY", "A temporary copy of your store: nothing you do here changes your data"
        elif self._beside_prod:
            own = self._state() == config.own_databases(self.path)[0]
            name, words = "NOT LIVE", ("Not your prod page (started without --prod): "
                                       + ("this watchlist has its own database" if own
                                          else "it reads and writes your real data"))
        else:
            return None
        return name, f"{words} · port {port}"

    @cached_property
    def _beside_prod(self) -> bool:
        """A prod page is set up on this computer (`jobwatch deploy --install`)."""
        return deploy.prod_dir().is_dir()

    # -- helpers

    def _cfg(self) -> config.Config:
        if not self.path.is_file():
            raise ApiError("No watchlist yet. Add companies in Settings first.", HTTPStatus.CONFLICT)
        cfg = config.load(self.path)
        return cfg

    def _with_store(self, fn):
        cfg = self._cfg()
        store = Store(cfg.state, education=cfg.education, story_fit=cfg.story_fit, gap_rules=cfg.gap_rules)
        try:
            return fn(cfg, store)
        finally:
            store.close()

    @staticmethod
    def _entry(cfg, e) -> dict:
        j = e.job
        return {"key": j.key, "title": j.title, "posted_as": j.posted_as or None, "company": j.display_company,
                "url": j.url, "apply_url": sources.apply_url(j.url), "where": j.where,
                "locations": j.places, "pay": j.pay(), "age_days": j.age_days(), "department": j.department,
                "posted_approx": j.posted_approx or None,
                "status": e.record.get("status"), "note": e.record.get("note"), "closed": e.record.get("closed"),
                "closed_state": closed_state(e.record), "status_at": e.record.get("status_at"),
                "relevance": e.relevance, "keywords": e.keywords,
                "focus": e.focus, "roles": rolekinds.role_kinds(j.title), "fit": e.fit, "contacts": e.contacts,
                "same_title": len(e.same_title), "keys": e.keys,
                "find_referral": contacts.linkedin_search(j.display_company),
                # in your own currency, for Top pay and the pay chips (None: no posted pay, or a currency with no rate)
                "salary_max": _pay_top(cfg, j),
                "pay_per": j.pay_per or None, "warnings": e.warnings, "link_note": j.link_note or None,
                # the "at Initech before: ..." warning (one of `warnings`) and its open applications, to link
                "history": {"text": e.history, "keys": e.history_keys} if e.history_keys else None,
                "staffing": e.staffing,  # "marked" (by you), "via" (client named), "guessed" (posting) or null
                "agency": j.agency or None,  # the staffing firm, when "via"
                "returnship": returnship.returnship(j),  # a return-to-work program: the words that say so, or null
                "duplicate_of": e.duplicate.to_dict() if e.duplicate else None,
                # from a LinkedIn or Indeed alert or list, and found on the company's own board: its posting there
                "company_posting": boardfirst.company_posting(j, e.record) or None,
                # the LinkedIn or Indeed link it came in by, when `url` is the company's own posting
                "alert_url": boardfirst.alert_link(e.record) or None,
                # a must-have you'd answer No to: {hits: [{label, what, quote, you}], kept, out}, or null
                "knockout": knockout.as_dict(e),
                # the travel the posting asks for, against filters.max_travel (travel.py), or null when it says nothing
                "travel": travel.as_dict(j, cfg.filters_for(j), e.fit),
                **origin.fields(j, e.record)}  # every source it was seen from, and when it was ingested

    def _pay(self, cfg, store, rows: list[tuple], most: int = 1000) -> dict[str, dict]:
        """{key: {"expected_pay": …}} for (job, result) pairs from what's kept, asking Levels.fyi for nothing here.
        A result of None is looked up now, from what's kept. The first `most` jobs still to be looked up are,
        in the background; the rest show nothing. Without pay.levels there's no expected_pay. Each job also has
        lca_pay (H-1B filings, see lca.py) when the cache has an estimate for it: from the local cache, at once."""
        filings = lca.Index.open(lca.cache_path(cfg))
        try:
            ests = {job.key: lca.for_job(filings, job, cfg.filters_for(job).home_state, unposted_only=True)
                    for job, _ in rows}  # a job with posted pay has no H-1B estimate (an estimate only)
        finally:
            if filings:
                filings.close()
        out = {k: {"lca_pay": lca.as_dict(est)} for k, est in ests.items() if est}
        results = {}
        if cfg.pay.levels:
            waiting = []
            for job, result in rows:
                result = result or levels.expected(cfg, store, job)
                results[job.key] = result
                if result == levels.PENDING:
                    if len(waiting) >= most:
                        result, results[job.key] = None, paysources.LATER
                    else:
                        waiting.append(job.key)
                out[job.key] = {**out.get(job.key, {}), "expected_pay": levels.as_dict(result, job)}
            if waiting and self.background:
                self.pay.kick(waiting)
        kept = store.comps()
        for job, _ in rows:  # every pay source, as labelled chips (see paysources.py)
            out[job.key] = {**out.get(job.key, {}), "pay_sources": paysources.gather(
                cfg, store, job, results.get(job.key), ests[job.key])}
            if guess := estimate.for_job(cfg, store, job, comps=kept, filings=ests[job.key],
                                         result=results.get(job.key)):  # only a job whose posting lists no pay
                out[job.key]["est_pay"] = guess.to_dict()
        return out

    @staticmethod
    def _advice(cfg, e, history, pay: dict[str, dict]) -> dict:
        """Queue or skip this job, and why (advice.py), with its expected pay from `pay` (see _pay) when known;
        the card's bottom line (advice.verdict); and the Why row's bullets (advice.why_points), "beside" that line and
        "alone" for a card whose line is hidden. A job applied to or skipped is past advice (advice.past_advice): none
        of it."""
        if advice.past_advice(e.record):
            return dict(NO_ADVICE)
        said = advice.advise(cfg, e, history, (pay.get(e.job.key) or {}).get("expected_pay"))
        bottom = advice.verdict(e, history, said)
        queued = (e.record or {}).get("status") == "queued"
        why = {name: advice.why_points(said, e.fit, line, queued)
               for name, line in (("beside", (bottom or {}).get("text", "")), ("alone", ""))}
        limit = history.apply_limit(e)  # the company's limit on applications, for the card's chip (applylimit.py)
        return {"advice": said.to_dict() if said else None, "verdict": bottom, "why_points": why,
                "apply_limit": limit.to_dict() if limit else None}

    # -- endpoints

    def _file_version(self) -> str:
        """Names the watchlist as it is on disk now (a hash of its bytes; a missing file has its own). A page sends
        back the one it read, so a save can tell the file changed since (by hand, the CLI or another tab)."""
        return hashlib.sha256(self.path.read_bytes() if self.path.is_file() else b"\0missing").hexdigest()

    def get_settings(self, q) -> dict:
        raw = (yaml.safe_load(self.path.read_text()) or {}) if self.path.is_file() else {}
        try:  # how each board's reads have gone (failures.py): a state file that can't be read says nothing
            checks = self._with_store(lambda cfg, store: store.board_checks())
        except (ApiError, ConfigError):
            checks = {}
        companies = []
        for c in raw.get("companies") or []:
            # A source this version doesn't know shows as an error on that board, so it can be removed here.
            b = config._board(c, self.path, strict=False)
            health = failures.status(b.entry, b.name or b.board, checks.get(b.entry))
            companies.append({"source": b.source, "board": b.board, "name": b.name,
                              **({"careers": b.careers} if b.careers else {}),
                              **({"filters": b.filters} if b.filters else {}),
                              **({"search_words": list(b.search_words)} if b.search_words else {}),
                              **({"health": health} if health else {}),
                              **({} if b.source in sources.SOURCES else {"error": config.UNKNOWN_SOURCE})})
        every = raw.get("fetch_every")
        scoring = raw.get("scoring") or {}
        talk = raw.get("chat") if isinstance(raw.get("chat"), dict) else {}
        applicant = raw.get("applicant") if isinstance(raw.get("applicant"), dict) else {}
        try:  # the currency min_salary is in (filters.pay_currency): a filter the file refuses says USD
            pay_currency = Filters.from_dict(raw.get("filters") or {}).pay_currency
        except (TypeError, ValueError):
            pay_currency = "USD"
        return {"path": str(self.path), "exists": self.path.is_file(), "version": __version__,
                "install_score": ai.INSTALL_SCORE,  # the command that adds the scoring add-on to this install
                # a PDF or Word resume can be read (the add-on reads them; the Claude Desktop extension brings it)
                "reads_documents": ai._installed("shortlist_ai"),
                # the countries remote_country can name, and the currency the pay filter is in (homecountry.py)
                "countries": country_choices(), "pay_currency": pay_currency,
                "file_version": self._file_version(),
                "companies": companies, "filters": raw.get("filters") or {}, "keywords": raw.get("keywords") or {},
                # the title and text filters in words (plainrules.py): Settings, the Filters dialog, first run
                "rules": plainrules.views(raw["filters"] if isinstance(raw.get("filters"), dict) else {}),
                # the sources whose boards take search_words, and how many one may have
                "word_search": [n for n, s in sources.SOURCES.items() if s.word_search],
                "max_search_words": config.MAX_SEARCH_WORDS,
                "resume": raw.get("resume"), "connections": raw.get("connections"),
                "resume_kit": raw.get("resume_kit"), "tailor_setup": tailor.SETUP,
                "tailor_ready": tailor.ready(str(raw.get("resume_kit") or "")),
                "scoring": scoring, "chat": talk, "learning": raw.get("learning") or {},
                "display": raw.get("display") or {}, "pace": raw.get("pace") or {}, "pay": raw.get("pay") or {},
                "autoread": raw.get("autoread") or {},
                "alerts": raw.get("alerts") or {}, "goals": raw.get("goals") or {},
                # a bare No in the file is false to YAML: shown as the word it was, so a save writes text
                "applicant": {k: config.applicant_text(k, v) for k, v in (applicant or {}).items()},
                "suggestions": raw.get("suggestions") or {}, "incoming": raw.get("incoming") or {},
                "comps": raw.get("comps") or {},
                # as written: a card that changes one key (interviewer_search) sends the rest back unchanged
                "prep": raw.get("prep") if isinstance(raw.get("prep"), dict) else {},
                # Prepare's model and effort (prepset.py): as written, and the steps of llm.order it may pick from
                "prepare": prepset.written(raw.get("prepare")),
                "prepare_choices": self._prepare_choices(),
                # where the history is kept: shown, changed only in the file (a new path starts an empty history)
                "state": raw.get("state"), "cache": raw.get("cache"),
                "database": str(self._state()),  # the one this page is on, whether or not the file names it
                # what each setting left out is, for the page to show
                "defaults": config.defaults(),
                # (the prompts, edited or not, are /api/prompts': promptweb.py)
                # as written (YAML reads a bare off as false); unset: the default
                "fetch_every": "off" if every is False else ", ".join(map(str, every)) if isinstance(every, list)
                else str(every) if every is not None else None}

    def _prepare_choices(self) -> list[dict]:
        try:
            return prepset.choices(config.load(self.path)) if self.path.is_file() else []
        except ConfigError:
            return []

    def post_settings(self, body) -> dict:
        settings = {k: v for k, v in body.items() if k in config.SETTINGS}
        if "companies" in settings:  # each board's name, careers link and filters are kept (see config._item)
            # filters and max_pages are written in the file only: a board the page sends without them keeps the file's,
            # as one sent without search_words keeps those (sent empty: taken off)
            old = {(b.source, b.board): b for c in config._companies(self.path)
                   for b in [config._board(c, self.path, strict=False)]}
            kept = lambda c: old.get((c["source"], c["board"]), config.Board("", ""))  # noqa: E731
            words = lambda c: (config._search_words(c["search_words"], c, self.path) if "search_words" in c  # noqa: E731
                               else kept(c).search_words)
            settings["companies"] = [config._item(config.Board(
                c["source"], c["board"], c.get("name") or "", (c.get("careers") or "").strip(),
                c["filters"] if isinstance(c.get("filters"), dict) else kept(c).filters, kept(c).max_pages, words(c),
                kept(c).words_only))
                for c in settings["companies"]]
        talk = settings.get("chat")
        if isinstance(talk, dict) and str(talk.get("prompt") or "").strip() == chat.SYSTEM.strip():
            settings["chat"] = {k: v for k, v in talk.items() if k != "prompt"}  # only an edited one is kept
        with self.lock:
            # file_version: what the page read. A page that read before the file changed would write old values back.
            seen = body.get("file_version")
            if seen is not None and seen != self._file_version():
                raise ApiError("The watchlist changed since this page read it (by hand, the CLI or another tab). "
                               "Nothing was saved: reload Settings and make the change again.", HTTPStatus.CONFLICT)
            counted = config.load(self.path).filters.nearby_offices if self.path.is_file() else []
            cfg = config.save(self.path, settings)
            file_version = self._file_version()
        self.score_in_background()  # new filters, resume or scoring setting: maybe more to score
        if self.background and "filters" in settings:  # a company newly counted: look for its board (officewatch.py)
            self.office_boards.look(officewatch.newly_counted(counted, cfg.filters.nearby_offices))
        return {"saved": str(cfg.path), "companies": len(cfg.boards), "file_version": file_version}

    # -- the title and text filters in plain words (plainrules.py): read, added to, tried. None of these writes the
    # watchlist; Settings saves the patterns they give back with the rest of the filters.

    @staticmethod
    def _rule_kind(body) -> str:
        kind = str(body.get("kind") or "")
        if kind not in plainrules.KINDS:
            raise ApiError(f"kind must be one of {', '.join(plainrules.KINDS)}")
        return kind

    def post_rules_view(self, body) -> dict:
        """{kind, patterns: [...]} -> {rules: [view]}: each pattern read in plain words, as it is (never changed)."""
        kind = self._rule_kind(body)
        return {"rules": [plainrules.view(str(p), kind) for p in body.get("patterns") or []]}

    def post_rules_add(self, body) -> dict:
        """{kind, text} -> {pattern, rule}: words typed in plain words as a new pattern that matches them literally;
        {kind, pattern, at, text}: the pattern with them added beside the words of one of its parts."""
        kind = self._rule_kind(body)
        try:
            if body.get("pattern") is not None:
                pattern = plainrules.insert(str(body["pattern"]), kind, int(body.get("at", -1)),
                                            str(body.get("text") or ""))
            else:
                pattern = plainrules.add(kind, str(body.get("text") or ""))
        except (ValueError, TypeError) as e:
            raise ApiError(str(e)) from None
        return {"pattern": pattern, "rule": plainrules.view(pattern, kind)}

    def post_rules_examples(self, body) -> dict:
        """{kind, pattern} -> what the rule finds among the saved jobs (plainrules.examples)."""
        kind = self._rule_kind(body)
        try:
            now = time.monotonic()
            if not self._saved_jobs or now - self._saved_jobs[0] > 300:
                self._saved_jobs = (now, self._with_store(lambda cfg, store: plainrules.saved(store)))
            titles, postings = self._saved_jobs[1]
            return plainrules.examples(str(body.get("pattern") or ""), kind, titles, postings)
        except (ValueError, ConfigError) as e:
            raise ApiError(str(e)) from None

    def post_rules_try(self, body) -> dict:
        """{title, filters: {titles, exclude_titles, exclude_text}} -> whether a job with that title shows, and why
        (ruletry.py); {titles: [...], filters} -> {results: [one each, with its title]}."""
        filters = body.get("filters") if isinstance(body.get("filters"), dict) else {}
        try:
            if isinstance(body.get("titles"), list):
                return {"results": ruletry.try_titles(filters, body["titles"])}
            return ruletry.try_title(filters, str(body.get("title") or ""))
        except (ValueError, re.error) as e:
            raise ApiError(str(e)) from None

    def _keychain(self, setting: str = "keychain") -> str:
        raw = (yaml.safe_load(self.path.read_text()) or {}) if self.path.is_file() else {}
        scoring = raw.get("scoring") if isinstance(raw.get("scoring"), dict) else {}
        return str(scoring.get(setting) or "").strip()

    def get_ai(self, q) -> dict:
        """Where the AI can run on this computer: each choice, ready or what it still needs (see ai.py), with the
        models Settings' scoring chain offers for it (`models`: id and name) and its default model."""
        try:
            providers = self._with_store(lambda cfg, store: cfg.score_providers)
        except ApiError:  # no watchlist yet
            providers = ()
        st = ai.status(self._keychain(), self._keychain("key_command"), providers)
        newest = {}  # each Claude family's newest model: PRICES lists the newest first
        for m in scorestats.PRICES:
            newest.setdefault(m.split("-")[1], m)
        models = {"claude": [(m, m) for m in newest.values()],
                  "agy": ai.agy_models() if st["agy"]["ready"] else [], "local": []}
        for b, s in st.items():
            s["default_model"] = scorestats.default_model(b)
            s["models"] = [{"id": m, "name": name} for m, name in models.get(b, [])]
        raw = (yaml.safe_load(self.path.read_text()) or {}) if self.path.is_file() else {}
        scoring = raw.get("scoring") if isinstance(raw.get("scoring"), dict) else {}
        st["local"]["recommend"] = localmodel.recommend(
            localmodel.configured_model(scoring, st["local"]["default_model"]))
        st["local"]["recommend"]["running"] = localmodel.running_model(chat.local_url())  # what the server serves now
        return {**st, **self.pauses()}

    def get_watchlist_file(self, q) -> dict:
        """The watchlist file's own text for Settings' reader, read-only. Only the file this page was started with:
        nothing in the request picks a path. The value of a secret-looking key is hidden (watchfile.masked_text)."""
        if not self.path.is_file():
            raise ApiError("No watchlist file yet.", HTTPStatus.NOT_FOUND)
        text, hidden = watchfile.masked_text(self.path.read_text())
        return {"path": str(self.path), "text": text, "hidden": hidden}

    def open_watchlist(self, origin: str, host: str) -> dict:
        """Open the watchlist file in this computer's default text editor (Settings' pencil). Takes no path: it is the
        file this page was started with. Only the page's own origin may ask: a missing or foreign Origin is refused
        (the token and Host checks have already passed)."""
        if not host or origin != f"http://{host}":
            raise ApiError("Only this page can open the file.", HTTPStatus.FORBIDDEN)
        if not self.path.is_file():
            raise ApiError("No watchlist file yet.", HTTPStatus.NOT_FOUND)
        try:
            editor.open_file(self.path)
        except editor.EditorError as e:
            raise ApiError(str(e), HTTPStatus.CONFLICT) from e
        return {"opened": True}

    def get_writers(self, q) -> dict:
        """Settings' view of which model writes what (writers.overview): from the watchlist, the chain's pauses and
        the credit's ledger at each call. No key is read."""
        return self._with_store(writers.overview)

    def pauses(self) -> dict:
        """Settings' view of the scoring chain's pauses: `paused`, the steps paused now (out of credit or quota, by
        their own pause or their pool's), by "backend:model", and `pools`, each quota pool as a flag (available, or
        until when and why: see watch.pools). Read from the state file at each call: nothing kept in memory."""
        try:
            return self._with_store(lambda cfg, store: {"paused": paused_steps(cfg, store),
                                                        "pools": pools(cfg, store)})
        except ApiError:  # no watchlist yet
            return {"paused": {}, "pools": []}

    def post_ai_test(self, body) -> dict:
        """One small call to the chosen backend, to show it answers (the local model loads first)."""
        return ai.test(str(body.get("backend") or ""), str(body.get("model") or "").strip(), self._keychain(),
                       self._keychain("key_command"))

    def post_ai_key(self, body) -> dict:
        """Keeps an Anthropic API key in the macOS keychain and names that item in scoring.keychain: the key is
        never written to the watchlist."""
        try:
            item = ai.save_key(str(body.get("key") or ""), str(body.get("keychain") or "") or self._keychain())
        except ValueError as e:
            raise ApiError(str(e)) from None
        if item != self._keychain():
            raw = (yaml.safe_load(self.path.read_text()) or {}) if self.path.is_file() else {}
            scoring = raw.get("scoring") if isinstance(raw.get("scoring"), dict) else {}
            with self.lock:
                config.save(self.path, {"scoring": {**scoring, "keychain": item}})
        self.score_in_background()
        return {"keychain": item, "file_version": self._file_version()}

    # -- cloud providers (scoring.providers, see providers.py): none of these returns or logs a key

    def _scoring(self) -> dict:
        raw = (yaml.safe_load(self.path.read_text()) or {}) if self.path.is_file() else {}
        return dict(raw.get("scoring")) if isinstance(raw.get("scoring"), dict) else {}

    def _provider(self, body) -> Provider:
        name = str(body.get("name") or "").strip()
        try:
            cfg = self._cfg()
        except ConfigError as e:
            raise ApiError(str(e)) from None
        if not (p := cfg.provider(name)):
            raise ApiError(f"there is no provider named {name!r}: add it first", HTTPStatus.NOT_FOUND)
        return p

    def _provider_key(self, p: Provider) -> str:
        key, problem = provider_key(p)
        if not key:
            raise ApiError(problem or f"no API key for {p.name}")
        return key

    def _save_scoring(self, scoring: dict) -> dict:
        with self.lock:
            try:
                config.save(self.path, {"scoring": scoring})
            except ConfigError as e:
                raise ApiError(str(e)) from None
            return {"scoring": self._scoring(), "file_version": self._file_version()}

    def get_providers(self, q) -> dict:
        """The presets, the providers set up (key: "environment", "keychain" or "" for none; never the key) and
        whether this computer has a keychain to save one in."""
        try:
            have = self._cfg().score_providers
        except (ApiError, ConfigError):  # no watchlist yet
            have = ()
        return {"presets": list(providers.PRESETS), "keychain": sys.platform == "darwin",
                "providers": [{"name": p.name, "url": p.url, "env": p.env, "item": p.item,
                               "key": ai.provider_status(p, True)["key"], "links": providers.links(p)} for p in have]}

    def post_provider_add(self, body) -> dict:
        try:
            scoring = providers.add(self._scoring(), str(body.get("name") or ""), str(body.get("url") or ""))
        except ValueError as e:
            raise ApiError(str(e)) from None
        return self._save_scoring(scoring)

    def post_provider_remove(self, body) -> dict:
        """Takes the provider and its chain steps out of the watchlist. Its keychain item is left alone."""
        name = str(body.get("name") or "").strip()
        try:
            scoring = providers.remove(self._scoring(), name)
        except ValueError as e:
            raise ApiError(str(e)) from None
        return self._save_scoring(scoring)

    def post_provider_key(self, body) -> dict:
        """Keeps the provider's key in its keychain item (jobwatch-<name>). Answers only that it was saved."""
        p = self._provider(body)
        try:
            ai.save_key(str(body.get("key") or ""), p.item, env=p.env, pattern=providers.KEY)
        except ValueError as e:
            raise ApiError(str(e)) from None
        self.score_in_background()
        return {"saved": True, "item": p.item}

    def post_provider_models(self, body) -> dict:
        p = self._provider(body)
        try:
            return providers.group_models(providers.models(p, self._provider_key(p)), bool(body.get("free")))
        except providers.ProviderError as e:
            raise ApiError(str(e)) from None

    def post_provider_test(self, body) -> dict:
        p = self._provider(body)
        model = str(body.get("model") or "").strip()
        if not model:
            raise ApiError("pick or type a model first")
        return providers.check(p, self._provider_key(p), model)

    # -- the browser extension (see autofill.py)

    def _state(self) -> Path:
        """Where the history is kept (the extension's token is beside it): the watchlist's state, else the default
        one; with no watchlist yet, the one it will get (config.new_state)."""
        try:
            self._good_state = config.load(self.path).state if self.path.is_file() else config.new_state(self.path)
        except (ConfigError, yaml.YAMLError):  # a mistake in the file must not drop the extension's calls unanswered,
            return getattr(self, "_good_state", config.DEFAULT_STATE)  # or change the token while jobwatch runs
        return self._good_state

    def ext_token(self) -> str:
        return autofill.token(self._state())

    def ext_ping(self) -> dict:
        """What the extension asks first: this jobwatch's version, what it offers, and the page's look (ext_look:
        whether Pip, the mascot, is shown, and the rest of Settings → UI)."""
        return {"ok": True, "version": __version__, "features": list(EXT_FEATURES), "look": self.ext_look(),
                "drafts": self.ext_drafts()}

    def ext_drafts(self) -> dict:
        """Where a form draft is written ({label, local}), so the extension can say which AI the draft prompt goes to,
        and suggest answers without asking when nothing leaves this computer. Not local when it can't be told."""
        try:
            if self.path.is_file():
                from . import llmorder
                w = llmorder.here(config.load(self.path))
                return {"label": w.get("label") or "", "local": bool(w.get("local"))}
        except (ConfigError, yaml.YAMLError, OSError):
            pass
        return {"label": "", "local": False}

    def get_extension(self, q) -> dict:
        """The token to paste into the extension, and the address it calls."""
        return {"token": self.ext_token(), "token_file": str(autofill.token_path(self._state()))}

    def post_extension_token(self, body) -> dict:
        """A new token: the extension stops working until the new one is pasted in."""
        return {"token": autofill.token(self._state(), renew=True)}

    def ext_look(self) -> dict:
        """The page's look from Settings → UI, for the extension to match ({mascot, gloss, animations, tips}, each
        true or false): every one on when there is no watchlist yet or it doesn't load."""
        try:
            if self.path.is_file():
                cfg = config.load(self.path)
                return {k: getattr(cfg, k) for k in config.LOOK}
        except (ConfigError, yaml.YAMLError, OSError):  # a mistake in the file: pairing must still test fine
            pass
        return dict.fromkeys(config.LOOK, True)

    def ext_context(self, url: str, company: str = "", title: str = "", opened: str = "") -> dict:
        if not self.path.is_file():  # the panel has a Settings of its own: say which page to go to
            raise ApiError("jobwatch isn't set up yet. Open the jobwatch page (not these extension settings), finish "
                           "its setup with your companies and details, then press Fill again.", HTTPStatus.CONFLICT)
        return self._with_store(lambda cfg, store: autofill.context(cfg, store, url, company, title, opened))

    def ext_resume(self, url: str, company: str = "", title: str = "", general: bool = False) -> tuple[bytes, str, str]:
        return self._with_store(lambda cfg, store: autofill.resume_file(cfg, store, url, company, title, general))

    def ext_cert(self, cid: str) -> tuple[bytes, str, str]:
        """A certification's registered file, by its id in the profile (never by a path): for the extension to upload
        where a form asks for the certificate."""
        return self._with_store(lambda cfg, store: autofill.cert_file(cfg, cid))

    def ext_resume_score(self, body) -> dict:
        """The resume score of the job on the extension's page, started in the background when asked (see
        autofill.resume_score)."""
        return self._with_store(lambda cfg, store: autofill.resume_score(
            cfg, store, str(body.get("url") or ""), str(body.get("company") or ""), str(body.get("title") or ""),
            start=body.get("start") is True))

    def ext_draft(self, body) -> dict:
        return self._with_store(lambda cfg, store: autofill.draft(
            cfg, store, str(body.get("url") or ""), body.get("question") or "", body.get("words") or autofill.WORDS,
            body.get("others"), str(body.get("company") or ""), str(body.get("title") or ""), body.get("options"),
            body.get("many") is True, body.get("short") is True, str(body.get("help") or ""),
            body.get("no_ai") is True))

    def ext_pick(self, body) -> dict:
        """Which choice of each of a form's lists states a fact of the profile, as a model judges (optionpick.py)."""
        from . import optionpick
        return optionpick.pick(self._cfg(), body.get("asks"))

    def ext_match(self, body) -> dict:
        """Which earlier question each of a form's questions asks again, as a model judges (questionmatch.py)."""
        from . import questionmatch
        return questionmatch.match(self._cfg(), body)

    def ext_choose(self, body) -> dict:
        """The job a form is for, as the person chose it of the ones its name fits (see formjob.choose)."""
        def run(cfg, store):
            try:
                return formjob.choose(store, body)
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def ext_ats(self, body) -> dict:
        """The ATS check of the resume kept for the job on the extension's page (see autofill.ats_check)."""
        def run(cfg, store):
            try:
                return autofill.ats_check(cfg, store, str(body.get("url") or ""), str(body.get("company") or ""),
                                          str(body.get("title") or ""))
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
        return self._with_store(run)

    def ext_cover(self, body) -> dict:
        """A cover letter for the job on the extension's page, kept as that job's next version (see
        autofill.cover_letter)."""
        def run(cfg, store):
            try:
                return autofill.cover_letter(cfg, store, str(body.get("url") or ""), str(body.get("company") or ""),
                                             str(body.get("title") or ""), str(body.get("tone") or ""),
                                             str(body.get("emphasis") or ""), str(body.get("question") or ""),
                                             str(body.get("help") or ""), body.get("no_ai") is True,
                                             reuse=body.get("reuse") is True, peek=body.get("peek") is True)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
        return self._with_store(run)

    def ext_cover_pdf(self, body) -> dict:
        """The cover letter the person reviewed, as a PDF to attach to the form (see autofill.cover_pdf)."""
        def run(cfg, store):
            try:
                return autofill.cover_pdf(cfg, store, str(body.get("url") or ""), str(body.get("company") or ""),
                                          str(body.get("title") or ""), str(body.get("letter") or ""))
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except tailor.TailorError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def ext_reply(self, body) -> dict:
        """A drafted reply to the recruiter thread the extension read (see reply.draft)."""
        return self._with_store(lambda cfg, store: reply.draft(
            cfg, store, str(body.get("thread") or ""), str(body.get("sender") or ""), str(body.get("company") or ""),
            last=str(body.get("last") or ""), followup=body.get("followup") is True))

    def ext_answers(self, body) -> dict:
        """The form's answers at the person's Submit, kept in the job's package (see autofill.keep_answers)."""
        def run(cfg, store):
            try:
                return autofill.keep_answers(store, body)
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def ext_learn(self, body) -> dict:
        """Answers typed by hand into fields the extension left, merged into the job's package (see typed.py)."""
        def run(cfg, store):
            try:
                return typed.keep_typed(store, body)
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def ext_learned(self, url: str, key: str) -> dict:
        """What was learned from the person on this application, for the panel to list (see learnedanswers.py)."""
        return self._with_store(lambda cfg, store: learnedanswers.listing(store, url, key))

    def ext_learned_act(self, body) -> dict:
        """Edit, "Don't reuse" or Undo on one learned answer; the record of what was sent stays as it was."""
        def run(cfg, store):
            try:
                return learnedanswers.act(store, body)
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def ext_submitted(self, body) -> dict:
        def run(cfg, store):
            try:
                return autofill.submitted(cfg, store, body)
            except sources.SourceError as e:
                raise ApiError(f"couldn't read that posting: {e}") from None
        return self._with_store(run)

    def ext_tailor(self, body) -> dict:
        """Tailor a resume to the job on the extension's page (see autofill.tailored)."""
        def run(cfg, store):
            try:
                return autofill.tailored(cfg, store, str(body.get("url") or ""), str(body.get("company") or ""),
                                         str(body.get("title") or ""))
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except tailor.TailorError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def ext_read_queue(self, query: dict) -> dict:
        """The jobs the extension may read by itself now (see autoread.queue); `linkedin` and `indeed` are how many
        pages it has left today on each site (reads and re-checks together), `limit` how many jobs to hand over,
        `recheck=1` that it knows the 're-check' kind (see autoread.queue)."""
        def number(name: str, default: int) -> int:
            try:
                return int((query.get(name) or [default])[0])
            except ValueError:
                raise ApiError(f"{name} is a whole number") from None
        left = {site: number(site, autoread.limits(self._cfg())["per_day"]) for site in ("linkedin", "indeed")}
        limit = number("limit", autoread.QUEUE_MAX)
        recheck = number("recheck", 0) == 1
        return self._with_store(lambda cfg, store: autoread.queue(cfg, store, left, limit, recheck=recheck))

    def ext_read_report(self, body) -> dict:
        """What the extension says about its own reading: a read with no text, a stop, a pause (autoread.report)."""
        try:
            return self._with_store(lambda cfg, store: autoread.report(store, body))
        except ValueError as e:
            raise ApiError(str(e)) from None

    def ext_posting(self, body) -> dict:
        def run(cfg, store):
            if body.get("auto") is True and not cfg.autoread.enabled:
                raise ApiError("Reading postings automatically is off: turn it on in jobwatch's Settings.")
            try:
                return autofill.posting(cfg, store, body)
            except sources.SourceError as e:
                raise ApiError(f"couldn't read that posting: {e}") from None
        got = self._with_store(run)
        if got.pop("find_on_board", False):
            self.find_on_board_in_background(got["key"])  # the answer doesn't wait for network reads
        if got["has_text"]:
            self.score_in_background()  # it has text to score now
            if body.get("auto") is True:
                got["scoring"] = False  # nobody asked for this read: the scoring rules and caps decide, as for new text
            else:
                # Reading a posting is asking for its score: this job is scored now, whatever scoring.auto says,
                # unless its posting is closed (got["not_scored"], from this read or an earlier one): nobody can
                # apply to it. The check inside counts the score spared.
                got["scoring"] = self.score_posted_in_background(got["key"], replaced=got["saved"])
        self._publish_read_finished(got)
        # a card waiting for this posting from the person's own browser (it met a bot check) takes the answer
        with self._rescoring_lock:
            waited = self.awaiting.pop(got["key"], 0.0) > time.monotonic()
        if waited:
            self.events.publish("posting-saved", {k: got[k] for k in POSTING_SAVED if k in got})
        return got

    def post_posting_await(self, body) -> dict:
        """A card waits for its posting from the person's own browser (Read posting met a bot check; they open it there
        and press the extension's Save this posting): ext_posting then tells the page with a "posting-saved" event,
        once, within AWAIT_SECONDS. `stop` (Cancel) ends the wait."""
        key = self._with_store(lambda cfg, store: store.find(body.get("key") or "")[0].key)
        with self._rescoring_lock:
            if body.get("stop") is True:
                self.awaiting.pop(key, None)
            else:
                self.awaiting[key] = time.monotonic() + AWAIT_SECONDS
        return {"key": key, "waiting": body.get("stop") is not True}

    def _publish_read_finished(self, got: dict):
        """Tell every open page that this read ended without a score coming: the posting is closed (or being
        checked), it has no text, or nothing was lined up to score. The page stops the card's "scoring" spinner and
        shows why instead of waiting for a score event that will not come (a read that did start scoring ends with
        the score, or score-failed). An extension that does not pass `not_scored` on to the page needs this."""
        if got.get("scoring"):
            return
        why = got.get("not_scored") or {}
        self.events.publish("read-finished", {
            "key": got["key"], "scored": False, "closed": bool(got.get("closed") or why.get("code") == "closed"),
            "has_text": bool(got.get("has_text")), "code": why.get("code", ""), "text": why.get("text", ""),
            "said": why.get("said", "")})

    def score_posted_in_background(self, key: str, replaced: bool = True) -> bool:
        """Score one job whose posting text was just read, in the background, with the scoring chain (scoring.backend,
        then scoring.fallback, the dated Claude entry first, under its caps), whatever scoring.auto says: the person
        who reads a posting wants its score. Only this job. `replaced`: its text was just saved or replaced, so
        any score it has is of older text; else only a job with no score, or one marked stale, is scored. Not when it
        can't be scored (several roles, no resume, no text) or is being scored already (a text replaced meanwhile
        gets one more run after it). The score or why it failed comes as an event, as for post_rescore. Not when its
        posting is closed or being checked (closed_why: Score on the card still scores it). Whether it started."""
        def check(cfg, store):
            job, rec = store.find(key)
            if not (scorable(job) and job.description.strip() and cfg.resume and cfg.resume.is_file()):
                return False
            if why := closed_why(rec):
                store.add_score_skipped(job.key, why["code"], "read posting")
                return False
            fit = job_fit(cfg, store, key)
            return replaced or fit is None or scorestate.marked(fit)  # one made under an older resume stands
        try:
            if not self._with_store(check):
                return False
        except (ApiError, KeyError):
            return False
        with self._rescoring_lock:
            if key in self.rescoring:
                if replaced:
                    self._rescore_again.add(key)
                return False
            self.rescoring.add(key)
        threading.Thread(target=self._score_posted, args=(key,), name="jobwatch-score-posted", daemon=True).start()
        return True

    def _score_posted(self, key: str):
        """score_posted_in_background's run: the job through the whole scoring chain (the caps of the page's own
        scorer don't apply: asked for by hand), then the event; once more if its text was replaced meanwhile."""
        try:
            while True:
                try:
                    def run(cfg, store):
                        job, record = store.find(key)
                        entry = next((e for e in scoring_line(cfg, store) if key in e.keys), None) or \
                            Entry(job, record, 0.0, [])
                        # checked again here: the job may have been found closed since it was lined up
                        skipped: dict[str, dict] = {}
                        _, errors = score_entries(cfg, store, [entry], progress=lambda m: None, by="read posting",
                                                  skipped=skipped)
                        return entry, errors.get(key), skipped.get(entry.job.key)
                    entry, error, skipped = self._with_store(run)
                    if skipped:
                        self.events.publish("score-skipped", {"key": key, "code": skipped["code"],
                                                              "text": skipped["text"], "said": skipped["said"]})
                    else:
                        self._publish_score(key, entry, error)
                except Exception as e:  # never lose it silently: the page is waiting to hear
                    self._publish_score_failure(key, e)
                with self._rescoring_lock:
                    if key not in self._rescore_again:
                        return
                    self._rescore_again.discard(key)
        finally:
            with self._rescoring_lock:
                self.rescoring.discard(key)
                self._rescore_again.discard(key)

    def _publish_score(self, key: str, entry: Entry, error: str | None, note: str = "", asked: str = "",
                       why: str = ""):
        """The event for a job scored in the background: its new score, or why there is none. asked: the scorer a
        person picked in Score again (rescore_label), so the page offers to try again or pick another; why: the
        failure alone (score.failure_reason), for the page to name the model its own way."""
        if error or not entry.fit:
            self.events.publish("score-failed", {"key": key, "error": error or "scoring failed",
                                                 **({"asked": asked, "why": why} if asked else {})})
        else:
            self.events.publish("score", {"key": key, "keys": entry.keys, "fit": entry.fit, "note": note})

    def _publish_score_failure(self, key: str, e: Exception, asked: str = ""):
        why = str(e) if isinstance(e, ApiError | ScoringUnavailable) else f"{type(e).__name__}: {e}"
        self.events.publish("score-failed", {"key": key, "error": why, **({"asked": asked} if asked else {})})

    def find_on_board_in_background(self, key: str):
        """Look for the job on the company's own board behind the answer (see autofill.find_on_board), and score it
        again when it is there: the board's text replaces the page's."""
        if not self.background:
            return

        def look():
            try:
                said = self._with_store(lambda cfg, store: autofill.find_on_board(cfg, store, key))
            except Exception as e:  # never take the page down: the job keeps the text the page showed
                uilog.say(f"jobwatch ui: looking for {key} on its company's board: {type(e).__name__}: {e}")
                return
            if said:
                self.log("mail", f"Looked for {key}: {said}", jobs=[key])
                self.score_in_background()
                self.score_posted_in_background(key)  # the board's text replaced the page's: scored again
        t = threading.Thread(target=look, name="jobwatch-board-lookup", daemon=True)
        self.lookups = [x for x in self.lookups if x.is_alive()] + [t]  # kept so a test can wait for it
        t.start()

    def ext_import_list(self, body) -> dict:
        """The jobs on a LinkedIn or Indeed list page the extension read (see joblist.py): counts and coverage per
        site, the jobs added and the ones it couldn't place. A long list takes many minutes, so with `background` the
        answer is the run at once ({run, state, stage, done, total}), asked after with ext_import_status; without it
        (an older extension) the answer waits for the run. The same list sent again while it runs joins that run."""
        recs = joblist.records(body.get("records"))

        def failed(e: Exception) -> str:
            if isinstance(e, (ConfigError, sources.SourceError, ValueError)):
                return str(e)
            uilog.say(f"jobwatch ui: extension: list import: {type(e).__name__}: {e}")
            return f"{type(e).__name__}: {e}"
        run, thread = self.imports.start(recs, lambda run: self._import_list(recs, run.progress), failed)
        if thread:
            self.lookups = [x for x in self.lookups if x.is_alive()] + [thread]  # kept so a test can wait for it
        if body.get("background"):
            return run.to_dict()
        run.finished.wait()
        if run.exception:
            raise run.exception
        return run.result

    def ext_import_status(self, run_id: str) -> dict:
        """How far a list import is: {run, state: running|done|error, stage, done, total}, with `result` (what
        ext_import_list answers) once done, or `error` in words."""
        return self.imports.status(run_id)

    def _import_list(self, recs, progress) -> dict:
        r = self._with_store(lambda cfg, store: joblist.take(cfg, store, recs, progress=progress))
        if any(s.outcome in ("added", "unplaced", "repost") for s in r.seen):
            self.score_in_background()
        d = r.to_dict()
        return {**{k: v for k, v in d.items() if k != "jobs"}, "summary": joblist.summary(r),
                "added": [j for j in d["jobs"] if j["outcome"] == "added"],
                "unplaced": [j for j in d["jobs"] if j["outcome"] == "unplaced"],
                "reposts": [j for j in d["jobs"] if j["outcome"] == "repost"]}

    def ext_add_applications(self, body) -> dict:
        """The applications MyGreenhouse's Applications page lists that jobwatch was missing (the `missing` rows
        ext_import_list gave), tracked as applied on the day worked out from the page (see mygreenhouse.py). Ones
        tracked since are skipped, so a second click adds nothing."""
        rows = body.get("applications")
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ApiError("send the missing applications as a list")
        return self._with_store(lambda cfg, store: mygreenhouse.add_missing(cfg, store, rows))

    def get_returnships(self, q) -> dict:
        """The return-to-work programs jobwatch knows (data/returnships.yaml): each with its official page and the day
        it was last read. Needs no watchlist: a first run's setup shows them."""
        return {"programs": [p.to_dict() for p in returnprograms.load()]}

    def get_onboarding(self, q) -> dict:
        """Whether first-run onboarding can offer "Suggest titles from my resume": ready, or why not, and where the
        resume would go. Looks at settings only; no model is called."""
        if not self.path.is_file():
            return {"ready": False, "why": "Add your resume first.", "where": None}
        try:
            cfg = config.load(self.path)
        except ConfigError as e:
            return {"ready": False, "why": str(e), "where": None}
        why = onboard.ready(cfg)
        return {"ready": not why, "why": why, "where": llmorder.here(cfg)}

    def get_videos(self, q) -> dict:
        """The tutorial videos for the "About this tab" dialog (see videos.py): nothing is fetched from them here."""
        return {"videos": videos.load()}

    def get_apply_next_rules(self, q) -> dict:
        """How Apply next orders the queue, in plain words (applynext.rules): the Queue tab's "About this tab" dialog
        shows it. Made from the code's own constants and the watchlist's apply_next setting."""
        return applynext.rules(self._cfg()).to_dict()

    def post_onboarding_titles(self, body) -> dict:
        """Job titles and keywords the chat's model proposes from the resume and goals saved so far: suggestions
        only, nothing is saved (see onboard.py)."""
        try:
            return onboard.suggest(self._cfg())
        except ValueError as e:
            raise ApiError(str(e)) from None

    def get_discover(self, q) -> dict:
        """How the look for companies hiring for your titles goes (see Discoverer.state)."""
        return self.discoverer.state()

    def post_discover(self, body) -> dict:
        """Start looking for companies hiring for your titles and places (see discover.py); answers at once with the
        state. A run already going is left to go on."""
        return self.discoverer.start()

    def post_find(self, body) -> list[dict]:
        query = (body.get("company") or "").strip()
        if not query:
            raise ApiError("Type a company name or paste a job link.")
        try:
            found = sources.probe(query)
        except sources.SourceError:  # a pasted link that doesn't open: said in words, not as the bare link
            raise ApiError("I couldn't open that link to see which job board it's on. Check that it opens in your "
                           "browser, or paste the company's careers page instead.", code="link_unreadable") from None
        return [{"source": s, "board": b, "entry": f"{s}:{b}", "what": suggest.board_words(s),
                 "name": next((j.company_name for j in jobs if j.company_name), ""),
                 "open_roles": sources.open_roles(jobs), "careers": sources.careers_url(s, b),
                 "sample_titles": list(dict.fromkeys(j.title for j in jobs))[:5]}
                for s, b, jobs in found]

    def post_board_watch(self, body) -> dict:
        """Put a board on the watchlist (as add_board does: the file is rewritten, the old one kept as .bak, its
        comments and layout kept). `entry` is the board as post_find gives it, `name` the company's. added is false
        when it was on the list already (only its name is updated): the page offers Undo only for a board it added."""
        entry, name = (body.get("entry") or "").strip(), (body.get("name") or "").strip()
        if not entry:
            raise ApiError("Pick a board to watch.")
        with self.lock:
            cfg = self._cfg()
            new = config.add_board(cfg.path, entry, name)
        return {"added": len(new.boards) > len(cfg.boards), "entry": entry, "name": name, "companies": len(new.boards)}

    def post_company_staffing(self, body) -> dict:
        """Mark a company as a staffing firm, or say it isn't one (`company`: its name as a card shows it; `staffing`:
        true, false, or null to take back either): as `jobwatch company NAME --staffing` writes the watchlist (the file
        is rewritten, the old one kept as .bak, its comments and layout kept). changed is false when the company was
        in that state already: the page offers Undo only for a change, and sends back `was`."""
        name, on = body.get("company") or "", body.get("staffing")
        name = name.strip() if isinstance(name, str) else ""
        if not name:
            raise ApiError("Say which company.")
        if "staffing" not in body or not (on is None or isinstance(on, bool)):
            raise ApiError("staffing is true (mark the company), false (it isn't one) or null (take back either)")
        with self.lock:
            cfg = self._cfg()
            try:
                got = company.mark_staffing(cfg, name, on)
            except ValueError as e:
                raise ApiError(str(e)) from None
            return {**got, "file_version": self._file_version()}

    def post_company_keep(self, body) -> dict:
        """Keep a company whose board couldn't be found or read (`company`, its name): its jobs are added by link or
        pasted text, and each check looks for its board again (config.keep_looking)."""
        name = body.get("company") if isinstance(body.get("company"), str) else ""
        with self.lock:
            try:
                cfg = config.keep_looking(self._cfg().path, name)
            except ConfigError as e:
                raise ApiError(str(e)) from None
        return {"company": " ".join(name.split()), "kept": list(cfg.suggest.watch_always),
                "file_version": self._file_version()}

    def post_board_decline(self, body) -> dict:
        """The person said no thanks to watching a company's board (`company`, its name), offered after a job of
        theirs was added: it isn't offered again (suggest.decline)."""
        name = body.get("company").strip() if isinstance(body.get("company"), str) else ""
        if not name:
            raise ApiError("Say which company.")
        return self._with_store(lambda cfg, store: {"company": name, "declined": bool(suggest.decline(store, name))})

    def post_board_unwatch(self, body) -> dict:
        """Take a board off the watchlist: Undo of post_board_watch. Jobs already recorded from it are kept."""
        entry = (body.get("entry") or "").strip()
        with self.lock:
            cfg = self._cfg()
            try:
                new = config.remove_board(cfg.path, entry)
            except ConfigError:
                raise ApiError("That board isn't on your watchlist any more.") from None
        return {"entry": entry, "companies": len(new.boards)}

    def get_suggestions(self, q) -> dict:
        """Companies to watch (see suggest.py), the best `limit` (by default suggestions.limit, 5 at most: Today's
        panel). With lookup=1 the boards not looked for yet are looked for first: the page asks for that after
        showing what's known, so nothing waits on it."""
        look = (q.get("lookup") or [""])[0] == "1"

        def run(cfg, store):
            limit = int(q["limit"][0]) if q.get("limit") else min(5, cfg.suggest.limit)
            if not look:
                return {"companies": [s.to_dict() for s in suggest.suggestions(cfg, store, limit=limit)]}
            with self.looking:  # two pages open don't look for the same company's board twice
                return {"companies": [s.to_dict() for s in suggest.suggestions(cfg, store, limit=limit, look=True)]}
        return self._with_store(run)

    def post_suggestion_add(self, body) -> dict:
        """Watch a company's board, looked for under its name (a company jobwatch hasn't seen jobs from is recorded
        first): added to the watchlist the way add_board does. Nothing found under the name is the code
        board_not_found_by_name: the page then asks for a link to the company's careers page or to one of its jobs."""
        if not (body.get("company") or "").strip():
            raise ApiError("Say which company.")

        def run(cfg, store):
            # (not under the watchlist's lock: the look for the board is network work, and add_board takes the lock
            # for its own read and write)
            try:
                cfg, s = suggest.accept(cfg, store, body.get("company") or "", create=True)
            except suggest.BoardNotFound as e:
                raise ApiError(str(e), code=e.code) from None
            except suggest.AlreadyWatched as e:  # under another spelling: nothing added, nothing to undo
                return {"added": e.entry, "name": e.company, "already": True, "watched_as": e.watched_as,
                        "companies": len(cfg.boards)}
            return {"added": s.entry, "name": s.name, "companies": len(cfg.boards)}
        return self._with_store(run)

    def post_suggestion_dismiss(self, body) -> dict:
        def run(cfg, store):
            return {"dismissed": suggest.dismiss(store, body.get("company") or "").name}
        return self._with_store(run)

    def get_referrals(self, q) -> dict:
        """The people you know at companies with tracked jobs, and what you've said about each (see referrals.py)."""
        return self._with_store(lambda cfg, store: referrals.view(cfg, store))

    def get_comps(self, q) -> dict:
        """The Comps tab: open applications side by side (see comps.py). `stages` (comma-separated) picks which
        stages; the default is screening, interviewing and offer. Repeated `key` (jobs) and `company` (names, even
        ones with no job) parameters pick exactly what to compare instead."""
        stages = tuple(s for s in (q.get("stages") or [""])[0].split(",") if s) or comps.LIVE

        def run(cfg, store):
            try:
                return comps.view(cfg, store, stages, q.get("key"), q.get("company"))
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def post_comp(self, body) -> dict:
        """What a recruiter said about pay for one job: any of base, bonus, equity, signon, asked, offered,
        note, role (product, customer or internal), career_note and likelihood (low, medium or high: the person's
        own estimate of an offer); one left out stays, an empty one is cleared."""
        def run(cfg, store):
            try:
                store.set_comp(body.get("key") or "", **{f: body.get(f) for f in COMP_FIELDS})
            except ValueError as e:
                raise ApiError(str(e)) from None
            return {"key": store.find(body.get("key") or "")[0].key}
        return self._with_store(run)

    def post_health(self, body) -> dict:
        """What is known of one company's health (company: its name or a job's key): any of listing, stage, raised,
        revenue, headcount, layoffs, rating, risk, sources, as_of and kind (tech, consulting or
        enterprise); one left out stays, an empty one is cleared."""
        def run(cfg, store):
            name = comps.company_of(store, body.get("company") or "")
            try:
                store.set_health(name, **{f: body.get(f) for f in HEALTH_FIELDS})
            except ValueError as e:
                raise ApiError(str(e)) from None
            return {"company": name}
        return self._with_store(run)

    def post_referral_rate(self, body) -> dict:
        """Use or don't use a person (who: their name, link or key), or clear it; the note is kept with the verdict."""
        def run(cfg, store):
            try:
                p = referrals.rate(cfg, store, body.get("who") or "", body.get("verdict") or "", body.get("note") or "")
            except ValueError as e:
                raise ApiError(str(e)) from None
            return {"key": p["key"], "name": p["name"], "verdict": p["verdict"], "note": p["note"]}
        return self._with_store(run)

    PERSON = ("key", "name", "company", "position", "about", "reach", "note", "url", "email", "phone", "added_at",
              "by_hand", "verdict")

    def get_referral_duplicate(self, q) -> dict:
        """Whether someone is already listed with this name at this company (`name`, `company`): the add dialog asks
        as it is filled in. {"duplicate": {name, company, by_hand} or None}."""
        name, company = ((q.get(k) or [""])[0] for k in ("name", "company"))

        def run(cfg, store):
            dup = referrals.duplicate(cfg, name, company) if name.strip() and company.strip() else None
            return {"duplicate": dup and {k: dup[k] for k in ("name", "company", "by_hand")}}
        return self._with_store(run)

    def post_referral_add(self, body) -> dict:
        """Add someone who isn't a LinkedIn connection (see referrals.add): name and company, and any of title, note,
        reach, url, email, phone (and added_at, to put back someone just removed). 409 when already listed."""
        def run(cfg, store):
            try:
                fields = [str(body.get(k) or "") for k in ("name", "company", "title", "note", "reach", "url", "email",
                                                           "phone")]
                p = referrals.add(cfg, store, *fields, body.get("added_at") or None)
            except referrals.AlreadyKnown as e:
                raise ApiError(str(e), HTTPStatus.CONFLICT) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
            return {**{k: p[k] for k in self.PERSON}, "tracked": p["tracked"]}
        return self._with_store(run)

    def post_referral_person(self, body) -> dict:
        """Change someone added by hand (who: their key or name): any of name, company, title, note, reach, url,
        email, phone; one left out stays, an empty one is cleared."""
        def run(cfg, store):
            fields = {k: str(body[k]) for k in ("name", "company", "title", "note", "reach", "url", "email", "phone")
                      if body.get(k) is not None}
            try:
                p = referrals.update(cfg, store, body.get("who") or "", **fields)
            except ValueError as e:
                raise ApiError(str(e)) from None
            return {k: p[k] for k in self.PERSON}
        return self._with_store(run)

    def post_referral_remove(self, body) -> dict:
        """Forget someone added by hand (who: their key or name). 400 for a LinkedIn connection: they can only be
        skipped. Returns them, so the page can offer Undo."""
        def run(cfg, store):
            try:
                p = referrals.remove(cfg, store, body.get("who") or "")
            except ValueError as e:
                raise ApiError(str(e)) from None
            return {k: p[k] for k in self.PERSON}
        return self._with_store(run)

    def post_fetch(self, body) -> dict:
        """Check every board now; while a check is running already (the scheduled one), wait for it instead."""
        return self.refresher.fetch()

    def log(self, kind: str, text: str, ok: bool = True, detail: list[str] = (), by: str = "",
            notable: bool = False, jobs: list[str] | None = None):
        """An Activity entry from the background work (see Store.log); never fails the work it's about."""
        try:
            self._with_store(lambda cfg, store: store.log(kind, text, ok, detail, by, notable, jobs))
        except Exception as e:
            uilog.say(f"jobwatch: activity not logged: {type(e).__name__}: {e}")

    def get_activity(self, q) -> dict:
        """What jobwatch has been doing, newest first (kind: only one kind; since: only after that ISO time;
        notable: only what's worth a look, which the page tells you about), and what it's doing now."""
        def arg(name, default=""):
            return (q.get(name) or [default])[0]

        def run(cfg, store):
            return {"events": store.activity(int(arg("limit", "200")), arg("kind"), arg("since"),
                                             arg("notable") in ("1", "true")),
                    "attention": failures.attention([*cfg.boards, *cfg.unknown], store.board_checks()),
                    "now": {"boards": self.refresher.running, "score": self.scorer.status(),
                            "pay": self.pay.running}}
        return self._with_store(run)

    # -- boards that fail (see failures.py): retry one now, resume a paused one, remove one (and take it back)

    def _board_named(self, cfg, body) -> config.Board:
        entry = str(body.get("entry") or "")
        found = next((b for b in [*cfg.boards, *cfg.unknown] if b.entry == entry), None)
        if not found:
            raise ApiError(f"{entry or 'That board'} isn't on the watchlist.", HTTPStatus.NOT_FOUND)
        return found

    def post_board_retry(self, body) -> dict:
        """Read one board now ("Retry now"), paused or not, and nothing else. A paused board that answers is resumed.
        Returns whether it answered, the raw error if not, and the board's status (null when it needs nothing)."""
        if self.refresher.running:
            raise ApiError("A check is running now: try again when it finishes.", HTTPStatus.CONFLICT)

        def run(cfg, store):
            b = self._board_named(cfg, body)
            if b in cfg.unknown:
                raise ApiError("This version of jobwatch can't read that source: update jobwatch or remove the board.")
            started = time.monotonic()
            r = fetch_all(cfg, store, only=b.entry, by="page")
            checks = store.board_checks()
            return {"entry": b.entry, "ok": b.entry not in r.errors, "jobs": r.jobs, "new": len(r.new),
                    "error": failures.plain(r.kinds.get(b.entry, ""), r.errors[b.entry]) if b.entry in r.errors else "",
                    "seconds": round(time.monotonic() - started, 1),
                    "status": failures.status(b.entry, b.name or b.board, checks.get(b.entry))}
        out = self._with_store(run)
        if out["new"]:
            self.score_in_background()
        return out

    def post_board_solve(self, body) -> dict:
        """Solve in browser: open a Blocked board's careers page in a browser window of jobwatch's own, for the
        person to pass the site's "prove you are human" check, then read the board there (challenge.solve). Answers
        at once with the solve's state; GET /api/board/solve?entry= says how it goes. A missing Playwright is said
        here, before any window."""
        if self.refresher.running:
            raise ApiError("A check is running now: try again when it finishes.", HTTPStatus.CONFLICT)
        if why := challenge.missing():
            raise ApiError(why, HTTPStatus.CONFLICT, code="no_browser")
        b = self._with_store(lambda cfg, store: self._board_named(cfg, body))
        if b.source not in sources.SOURCES:
            raise ApiError("This version of jobwatch can't read that source: update jobwatch or remove the board.")
        return self.solver.start(b.entry)

    def get_board_solve(self, q) -> dict:
        """How the board's solve goes: {entry, stage (opening, waiting, reading, done), seconds, line}, and when it
        is done {ok, said, jobs, new, status (failures.status, null when the board needs nothing)}."""
        entry = (q.get("entry") or [""])[0]
        state = self.solver.state(entry)
        if not state:
            raise ApiError(f"No browser window was opened for {entry or 'that board'}.", HTTPStatus.NOT_FOUND)
        return state

    def post_posting_solve(self, body) -> dict:
        """Read posting met a bot check: open the posting in a browser window of jobwatch's own, for the person to
        pass the check there, then read it in that window and score it as Read posting does (challenge.read_posting).
        Answers at once; GET /api/posting/solve?key= says how it goes, POST /api/posting/solve/cancel stops it. The
        person's own browser is the other way (the extension's Save this posting: ext_posting's "posting-saved")."""
        if why := challenge.missing():
            raise ApiError(why, HTTPStatus.CONFLICT, code="no_browser")
        key = self._with_store(lambda cfg, store: store.find(body.get("key") or "")[0].key)
        url = str(body.get("url") or "").strip()  # the company's page given for the job, else its own link

        def work(cfg, cancel, tick) -> dict:
            out = challenge.read_posting(cfg, key, tick=tick, cancel=cancel, url=url)
            done = {"ok": out.ok, "said": out.said, "seconds": round(out.seconds, 1), "key": key}
            if out.ok:
                got = self._with_store(lambda cfg, store: autofill.not_scored(
                    store, {"key": key, "said": out.said, "has_text": True}))
                got["scoring"] = self.score_posted_in_background(key, replaced=True)
                self._publish_read_finished(got)
                done.update(got, ok=True)
            return done
        return self.solver.start(f"posting:{key}", work, challenge.posting_line)

    def get_posting_solve(self, q) -> dict:
        """How a posting's solve goes: {entry, stage (opening, waiting, reading, done), seconds, line}, and when it is
        done {ok, said} with, when it was read, what Read posting answers (has_text, scoring, not_scored)."""
        key = (q.get("key") or [""])[0]
        state = self.solver.state(f"posting:{key}")
        if not state:
            raise ApiError("No browser window was opened for that posting.", HTTPStatus.NOT_FOUND)
        return state

    def post_posting_solve_cancel(self, body) -> dict:
        """Stop a posting's solve: its window closes and nothing is read."""
        return {"cancelled": self.solver.cancel(f"posting:{body.get('key') or ''}")}

    def post_board_resume(self, body) -> dict:
        """Read a paused board again from the next check on."""
        def run(cfg, store):
            b = self._board_named(cfg, body)
            store.resume_board(b.entry)
            store.log("boards", f"Resumed {b.entry}", by="page")
            return {"resumed": b.entry}
        return self._with_store(run)

    def post_board_pause(self, body) -> dict:
        """Pause a board again (the Undo of Resume), for the `kind` and `raw` error it had."""
        def run(cfg, store):
            b = self._board_named(cfg, body)
            kind = str(body.get("kind") or "")
            store.pause_board(b.entry, kind=kind if kind in failures.KINDS else "error", raw=str(body.get("raw") or ""))
            return {"paused": b.entry}
        return self._with_store(run)

    def post_board_remove(self, body) -> dict:
        """Take a board off the watchlist (its jobs stay). Returns the entry as the file had it and where it was, for
        /api/board/restore, and the watchlist's new file_version."""
        def run(cfg, store):
            b = self._board_named(cfg, body)
            with self.lock:
                before = config._companies(self.path)
                at = next(i for i, e in enumerate(before) if config._same(e, b, self.path))
                config.remove_board(self.path, b.entry)
                version = self._file_version()
            state = store.board_checks().get(b.entry)
            store.forget_board(b.entry)
            store.log("boards", f"Removed {b.entry} from your watchlist", by="page")
            return {"removed": b.entry, "board": before[at], "at": at, "state": state, "file_version": version}
        return self._with_store(run)

    def post_board_restore(self, body) -> dict:
        """Put back a board /api/board/remove took off (`board`, `at` and `state` as it returned them): in its old
        place, with the counts it had, so a paused board comes back paused."""
        raw, at, state = body.get("board"), body.get("at"), body.get("state")
        if not isinstance(raw, (str, dict)) or not isinstance(at, int) or not isinstance(state, (dict, type(None))):
            raise ApiError("send the board, its place and state, as /api/board/remove gave them")

        def run(cfg, store):
            with self.lock:
                companies = config._companies(self.path)
                back = config._board(raw, self.path)
                if not any(config._same(e, back, self.path) for e in companies):
                    companies.insert(max(0, min(at, len(companies))), raw)
                    config.save(self.path, {"companies": companies})
                    if state:
                        store.set_board_state(back.entry, state)
                version = self._file_version()
            return {"restored": back.entry, "file_version": version}
        return self._with_store(run)

    def get_activity_logs(self, q) -> dict:
        """The last lines of each log the watchlist names (ui.activity_logs), newest first. Nothing in the
        request picks a file: only the configured ones are read. A line that names a job by its key (source:board:id)
        carries it as `jobs`, to link to its card."""
        def run(cfg, store):
            logs = logtail.activity_logs(cfg.ui.activity_logs)
            refs = store.job_refs([k for log in logs for line in log["lines"] for k in actjobs.line_keys(line["text"])])
            for log in logs:
                for line in log["lines"]:
                    line["jobs"] = [refs[k] for k in actjobs.line_keys(line["text"]) if k in refs]
            return {"logs": logs}
        return self._with_store(run)

    def get_checked(self, q) -> dict:
        """When the boards were last checked, and whether a check is running: see Refresher.status."""
        return self._with_store(self.refresher.status)

    # What a Today card has once the slow parts are worked out (see get_digest's `part`); before, these, empty.
    DIGEST_LATE: ClassVar[dict] = {"unscored": None, "worth": None, "waiting_on": [], **NO_ADVICE}

    def get_digest(self, q) -> dict:
        """Today. Called as the page does, in two: `part=list` is the jobs and the rest of the page's data at once
        (with a `token`), `part=extra` what takes longer for each job (why it has no score, pay, worth it, what it
        waits on, advice), by job key, which the page merges in as it lands; with no part, both together."""
        part = _part(q)

        def run(cfg, store):
            kept = self._digest_kept
            d = kept[2] if part == "extra" and kept and kept[0] == (q.get("token") or [""])[0] and \
                time.monotonic() - kept[1] < 120 else None
            fresh = d is None
            if fresh:
                d = build_digest(cfg, store, include_seen=True, score_top=0)
            late = {}
            shown = [*d.entries, *d.flagged]  # the flagged ones after the rest, each with its knockout
            if part != "list":
                why = self.scorer.reasons(cfg, store)
                pay = self._pay(cfg, store, [(e.job, None) for e in shown], most=cfg.pay.today)
                history = advice.History(store, quiet=cfg.quiet, cfg=cfg)
                worth = comps.worth(cfg, store, [(e.job, e.fit) for e in shown])
                open_now = store.pending()
                late = {e.job.key: {"unscored": why.get(e.job.key), **pay.get(e.job.key, {}),
                                    "worth": worth[e.job.key], "waiting_on": store.waiting_on(e.job, open_now),
                                    **self._advice(cfg, e, history, pay)} for e in shown}
                self._spread_later(history)
                if part == "extra":
                    return {"jobs": late}
            token = secrets.token_urlsafe(8)
            if part == "list":
                self._digest_kept = (token, time.monotonic(), d)  # the extra call that follows reads the same one
            out = {"jobs": [{**self._entry(cfg, e),
                             # past display.age_decay.cutoff_days: Best fit lists it below every younger job
                             "aged_out": cfg.age_decay.aged_out(e.job.age_days()),
                             **(late.get(e.job.key) or self.DIGEST_LATE)}
                            for e in shown],
                   "left_out": len(d.flagged),  # how many a must-have you'd answer No to keeps out of the picks
                   **({"token": token} if part == "list" else {}),
                   "rejected": d.rejected,
                   "can_score": bool(cfg.resume and cfg.resume.is_file()), "scoring": self.get_scoring({}),
                   "checked": self.refresher.status(cfg, store),
                   # Today leads with the top `picks` in the order picked (0: every match), and says the pace.
                   "picks": cfg.today, "pace": pace(cfg, store),
                   # the chips Today opens on (Posted within: 7 days unless set)
                   "defaults": {"fit": cfg.today_fit, "pay": cfg.today_pay, "posted": cfg.today_posted},
                   "pay_floor": cfg.filters.min_salary,  # what the Top pay chips step up from
                   "role_kinds": rolekinds.labels()}  # Today's Roles checkboxes; each job's "roles" are its kinds
            # "New" shows once: the next visit lists these as seen. Not the companies unticked on Today (the page sends
            # them as `hidden`): it leaves their cards off, so they're still new to you and the next digest.
            # `peek`: the page reading again on its own, which nobody may be looking at: nothing counts as seen.
            unticked = {n.casefold() for n in q.get("hidden") or []}
            if not q.get("peek"):
                new = [e for e in shown if e.record.get("status") == "new"]
                jobpass.set_status(store, [k for e in new if e.job.display_company.casefold() not in unticked
                                           for k in e.keys], "shown")
            return out
        with jobpass.one_view():  # a write meanwhile (a check of the boards) doesn't make one call judge twice
            return self._with_store(run)

    def get_hidden(self, q) -> dict:
        """What the filters hide from Today: how many, by which filter (filters.KINDS), and with `kind`, those
        jobs, newest first (`limit` of them, 100 by default)."""
        kind = (q.get("kind") or [""])[0]
        if kind and kind not in KINDS:
            raise ApiError(f"kind must be one of {', '.join(KINDS)}")
        limit = int((q.get("limit") or ["100"])[0])
        return self._with_store(lambda cfg, store: hidden(cfg, store, kind, limit))

    def get_floors(self, q) -> dict:
        """How many open jobs each pay floor would keep (floorpreview.preview). floor: one more to count, as typed;
        listed: "Only jobs that list pay" as ticked (1 or 0), saved or not. Changes nothing."""
        typed, listed = (q.get("floor") or [""])[0], (q.get("listed") or [""])[0]
        if (typed and not typed.isdecimal()) or listed not in ("", "0", "1"):
            raise ApiError("floor is a whole number; listed is 0 or 1")

        floor, ticked = int(typed) if typed else None, listed == "1" if listed else None
        return self._with_store(lambda cfg, store: floorpreview.preview(cfg, store, floor, ticked))

    def get_brief(self, q) -> dict:
        """Today's morning brief (daybrief.py): its sentences, an id to ask for its audio by, and `voice`: "kokoro"
        when this computer makes the sound (POST /api/brief/audio), else null and the page reads it with a browser
        voice that runs on this computer. Changes nothing."""
        sentences = self._with_store(daybrief.build)
        key = daybrief.brief_id(sentences)
        self._briefs.pop(key, None)
        self._briefs[key] = sentences
        while len(self._briefs) > BRIEFS_KEPT:
            self._briefs.pop(next(iter(self._briefs)), None)
        kokoro = briefvoice.available()
        return {"id": key, "sentences": sentences, "voice": "kokoro" if kokoro else None,
                "voice_name": briefvoice.LABEL if kokoro else None}

    def post_brief_audio(self, body) -> dict:
        """The sound of a brief GET /api/brief gave (`id`): `clips`, one WAV in base64 for each sentence, made on this
        computer by Kokoro. The last one made is kept in memory, so playing it again is at once."""
        key = str(body.get("id") or "")
        sentences = self._briefs.get(key)
        if sentences is None:
            raise ApiError("That brief is out of date (jobwatch restarted). Press Play again.", HTTPStatus.NOT_FOUND)
        if not briefvoice.available():
            raise ApiError("Kokoro isn't installed here.", HTTPStatus.CONFLICT)
        with self._voice_lock:
            if not self._brief_audio or self._brief_audio[0] != key:
                try:
                    wavs = briefvoice.speak([s["text"] for s in sentences], self._cfg().state.parent)
                except briefvoice.VoiceFailed as e:
                    uilog.say(f"jobwatch ui: the brief's voice failed: {e}")
                    raise ApiError(f"Kokoro couldn't make the voice: {e}", HTTPStatus.SERVICE_UNAVAILABLE) from None
                self._brief_audio = (key, [base64.b64encode(w).decode("ascii") for w in wavs])
            return {"id": key, "clips": self._brief_audio[1]}

    def get_pace(self, q) -> dict:
        """Applications sent today against the watchlist's pace (see watch.pace); null when it's off."""
        return {"pace": self._with_store(pace)}

    def get_fit_standing(self, q) -> dict:
        """Where a fit score stands among your scored, open jobs (fitstanding.table): the label by a score's ring."""
        return self._with_store(lambda cfg, store: fitstanding.table(store.open_scores()))

    # What a job card shows once the slow parts have been worked out (pay, advice, worth it, what's kept for the job,
    # why it has no score, what it waits on). A card drawn before they come has these, empty.
    LATE: ClassVar[dict] = {"worth": None, "resume": None, "resume_score": None, "prepare": {}, "unscored": None,
                            "waiting_on": [], **NO_ADVICE}

    def _cards(self, cfg, store, entries, most: int = 1000, line: bool = True, part: str = "") -> list[dict] | dict:
        """What a job card shows beyond _entry, for the Queue and a company's page: pay (looking up the first `most`
        in the background), advice, the resume, why it has no score, and the applications it could wait for. `line`:
        say where a job stands in the scorer's line, which reads every job through the filters (seconds).
        `part`: "list" gives the cards without the slow parts (LATE, empty), at once; "extra" gives only those, as
        {job key: the fields the cards lack}; the two merged are what the call with no part gives."""
        resume = bool(cfg.resume and cfg.resume.is_file())
        can_tailor = tailor.ready(cfg.resume_kit)
        quick = {e.job.key: {**self._entry(cfg, e), "can_tailor": can_tailor,
                             "tailor_setup": None if can_tailor else tailor.SETUP,
                             # A job added by hand can be scored once it has the posting's text.
                             "can_score": resume and scorable(e.job) and bool(e.job.description.strip())}
                 for e in entries}
        if part == "list":
            return [{**quick[e.job.key], **self.LATE} for e in entries]
        # only a job with no score has a reason (below), and working them out reads the scorer's whole line
        why = self.scorer.reasons(cfg, store) if line and not all(e.fit for e in entries) else {}
        pay = self._pay(cfg, store, [(e.job, e.pay) for e in entries], most=most)
        history = advice.History(store, quiet=cfg.quiet, cfg=cfg)
        worth = comps.worth(cfg, store, [(e.job, e.fit) for e in entries])
        open_now = store.pending()
        kept ={e.job.key: self._resume_name(store, e.job) for e in entries}
        # A job applied to or skipped is past advice (_advice gives it none).
        late = {e.job.key: {"worth": worth[e.job.key], "resume": kept[e.job.key],
                            # a second small badge beside the fit ring (None until a score is kept: no badge)
                            "resume_score": resumescore.compact(
                                Package(store.packages, e.job.key, store.education).resume_score()),
                            # What Prepare saved (resume, last ATS check, newest letter): the chips after a reload.
                            "prepare": prepare.state(cfg, store, e.job, kept[e.job.key]),
                            "unscored": None if e.fit else unscored_reason(cfg, store, e.job, why, e.record),
                            "waiting_on": store.waiting_on(e.job, open_now),
                            **pay.get(e.job.key, {}),
                            **self._advice(cfg, e, history, pay)} for e in entries}
        self._spread_later(history)
        if part == "extra":
            return late
        return [{**quick[e.job.key], **late[e.job.key]} for e in entries]

    def get_queue(self, q) -> list[dict] | dict:
        """The queue, each job with what a card shows. `part=list`: the cards without pay, advice and the other slow
        parts; `part=extra`: those parts alone, by job key (see _cards). Each card in the list also has `apply_next`:
        where the job stands in the order to apply in, and why (applynext.py): rank (null when not now), not_now,
        line, reasons and flags.
        While a check of the boards runs, its threads share this process, so building the answer takes many times as
        long (seconds, not a fraction of one). The last answer is given then instead, if nothing was changed through
        the page since (QUEUE_KEPT_FOR at most), less any job that has left the queue since, by any way (the
        extension, MCP, the command line): the page draws it at once, and the tab is drawn again when the check ends.
        A job queued since makes a new answer."""
        part = _part(q)
        kept = self._queue_kept.get(part)
        if (kept and self.refresher.running and kept[0] == self.posts
                and time.monotonic() - kept[1] < self.QUEUE_KEPT_FOR):
            queued = self._with_store(lambda cfg, store: {k for (k,) in store.db.execute(
                "SELECT key FROM jobs WHERE status='queued'")})
            shown = kept[2] if part == "extra" else {c["key"] for c in kept[2]}
            if queued <= set(shown):
                return ({k: v for k, v in kept[2].items() if k in queued} if part == "extra"
                        else [c for c in kept[2] if c["key"] in queued])

        def run(cfg, store):
            entries = queue(cfg, store)
            cards = self._cards(cfg, store, entries, part=part)
            if part == "extra":
                return cards
            ordered = applynext.order(cfg, store, entries)
            said = ordered.by_key()
            ready = prepready.packets(cfg, store, ordered)  # packets finished, for the Queue's first group
            notes = {e.job.key: e.record.get("note") for e in entries}
            return [{**c, "apply_next": said[c["key"]].to_dict(), "hold": applynext.hold(notes.get(c["key"])),
                     "ready": ready.get(c["key"])} for c in cards]
        posts = self.posts
        out = self._with_store(run)
        self._queue_kept[part] = (posts, time.monotonic(), out)
        return out

    def get_counts(self, q) -> dict:
        """The numbers on the tab bar, cheaply: how many jobs are queued (what /api/queue lists), how many
        applications are due a follow-up now (not the cold or long-quiet ones, as the Applied tab counts them), how
        many interviews have a time today, and how many applications there are. The page asks after every action and
        tab, so none of it reads a posting's text, scores a job or looks up pay.
        `version` changes when the tracked jobs, their rounds or the number of jobs do, by any way (the command line,
        MCP, the extension): the page then reads its list again. Looking at Today (new -> shown) doesn't change it."""
        def run(cfg, store):
            store.wake_snoozed()
            newerbuild.adopt_queued(cfg, store)
            rows = store.applications()
            found = quiet_applications(cfg, store, rows)
            today = date.today()
            tracked = store.db.execute(
                "SELECT key, status, status_at, note, applied_at, next_step, follow_up, round, via, closed, "
                "duplicate_of FROM jobs WHERE status NOT IN ('new', 'shown') ORDER BY key").fetchall()
            state = ([tuple(r) for r in tracked], store.rounds_for(),
                     tuple(store.db.execute("SELECT COUNT(*), COUNT(closed) FROM jobs").fetchone()),
                     newerbuild.kept_stamp(store))
            return {"version": hashlib.sha1(repr(state).encode()).hexdigest()[:16],
                    "queue": store.db.execute("SELECT COUNT(*) FROM jobs WHERE status='queued'").fetchone()[0],
                    "due": sum(1 for j, rec in rows if report.follow_up_due(rec, found.get(j.key))),
                    "interviews": sum(1 for i in interviews.upcoming(rows, stored=store.rounds_for())
                                      if i.meeting and i.day == today),
                    "applications": len(rows)}
        return self._with_store(run)

    def get_snoozed(self, q) -> list[dict]:
        """The jobs waiting for other roles at their company to be settled, and which roles those are."""
        def run(cfg, store):
            store.wake_snoozed()
            open_now = store.pending()
            return [{"key": j.key, "title": j.title, "company": j.display_company, "url": j.url,
                     "back_by": rec["follow_up"], "waiting_on": store.waiting_on(j, open_now), **origin.fields(j, rec)}
                    for j, rec in store.jobs(("snoozed",), include_closed=True)]
        return self._with_store(run)

    def get_jobs(self, q) -> list[dict]:
        status = (q.get("status") or [None])[0]
        if status and status not in STATUSES:
            raise ApiError(f"status must be one of {', '.join(STATUSES)}")

        def run(cfg, store):
            return [{"key": j.key, "title": j.title, "company": j.display_company, "url": j.url, "pay": j.pay(),
                     "closed_state": closed_state(rec), **origin.fields(j, rec),
                     **{k: rec.get(k) for k in ("status", "status_at", "note", "closed", "first_seen")}}
                    for j, rec in store.jobs((status,) if status else None, include_closed=True)]
        return self._with_store(run)

    def get_applications(self, q) -> dict:
        def run(cfg, store):
            rows = store.applications()
            known = load_contacts(cfg, store)  # once: the quiet check and the LinkedIn links read the same people
            found = quiet_applications(cfg, store, rows, known=known)
            closed_notice.collect(store)  # postings that closed since the page last asked
            notices = closed_notice.unseen(store)
            new = {n["key"] for n in notices}
            tls = timeline.timelines(store, rows)
            on_rounds = timeline.summaries(store, rows, tls)
            kept = store.comps()
            healths = store.healths()  # each company's public or private: a private one's equity is paper on its card
            links = store.profile_links()  # the interviewers' profiles, saved on their own
            today_on = date.today()
            interviewed = reached.find(store, [r for r in rows if r[1]["status"] in ENDED])  # how far the ended got
            fits = store.scores(resume_id(cfg.resume, cfg.prompts, cfg.context_id)) \
                if cfg.resume and cfg.resume.is_file() else {}  # the card's fit chip and the fit sort
            places = appstatus.for_store(store, rows, found, date.today().isoformat(), interviewed)
            note_lines = store.note_timelines({j.key: rec.get("note") for j, rec in rows})
            return {"stages": STAGES,
                    "reach_stages": reached.stages(), "layout": appstatus.layout(),
                    "today": date.today().isoformat(), "reminders": reminders.enabled(cfg),
                    "cold_days": cfg.quiet.cold, "sheets_base": self._sheets_base(store),
                    "closed_notices": [{**{k: n[k] for k in ("key", "company", "title", "status", "day", "application",
                                                             "action")}, **origin.fields(*store.find(n["key"]))}
                                       for n in notices],
                    "applications": comps.with_card_pay(cfg, store, [
                {"key": j.key, "title": j.title, "posted_as": j.posted_as or None, "company": j.display_company,
                 # the Applications table: why a number it shows is missing, and what could work it out
                 "gaps": appscores.missing(cfg, store, j, fits.get(j.key),
                                           resumescore.compact(store.package(j.key).resume_score()),
                                           prepare.saved_ats(cfg, store, j)),
                 "url": j.url, "pay": j.pay(), "alert_url": boardfirst.alert_link(rec) or None,
                 **origin.fields(j, rec),
                 "fit": (fits.get(j.key) or {}).get("score"), "salary_max": j.salary_max or j.salary_min,  # the sorts
                 "fit_info": fits.get(j.key),  # the whole score: the card draws the same ring a job card does
                 "manual": j.source == MANUAL, "has_text": bool(j.description.strip()),
                 "due": report.follow_up_due(rec, found.get(j.key)), "quiet": found.get(j.key),
                 "no_contact": quiet.uncontacted(rec),  # cold: applied, no round on record, no follow-up to draft
                 "group": report.group_of(rec, found.get(j.key)), "place": places[j.key],
                 "closed_day": closed_notice.local_day(rec.get("closed")), "closed_new": j.key in new,
                 "closed_state": closed_state(rec),
                 "snoozed_until": quiet.snoozed_until(rec), "rounds": on_rounds.get(j.key),
                 "card": cardfields.build(rec, tls[j.key], places[j.key]["follow"], today_on,
                                          None if rec["status"] in ENDED else roundsheets.for_card(
                                              cfg.prep.sheets, j, rec, tls[j.key]),
                                          askedpay.shown(store, j, rec, kept.get(j.key)),
                                          (j.salary_min, j.salary_max, j.pay()), (j.display_company, j.company), known,
                                          links, (healths.get(comps.company_key(j.display_company)) or {}).get(
                                              "listing")),
                 "note_entries": note_lines[j.key], "note_count": sum(1 for e in note_lines[j.key] if e["label"]),
                 "reached": interviewed.get(j.key) and {k: interviewed[j.key][k]
                                                        for k in ("stage", "rounds", "evidence")},
                 "package": Package(store.packages, j.key).summary(),
                 "resume_score": resumescore.compact(
                     Package(store.packages, j.key, store.education).resume_score()),
                 "ats": prepare.saved_ats(cfg, store, j),
                 **{k: rec.get(k) for k in ("status", "status_at", "applied_at", "next_step", "round", "follow_up",
                                            "note", "closed")}}
                for j, rec in quiet.order(rows, found)], {j.key: j for j, _ in rows})}
        return self._with_store(run)

    def post_closed_dismiss(self, body) -> dict:
        """Dismiss closed-posting notices: the one `key`, or every one when `all` is true (see closed_notice.py)."""
        key = body.get("key")
        if not (isinstance(key, str) and key) and body.get("all") is not True:
            raise ApiError("send a key, or all: true")
        return self._with_store(lambda cfg, store: {
            "dismissed": store.dismiss_closed_notices(None if body.get("all") is True else [key])})

    def post_closed_act(self, body) -> dict:
        """Mark an applied application Closed by company or skip a queued job whose posting closed: `action` close
        or skip, for the one `key`, or for every showing notice it applies to with `all` true. Returns how many and
        `undo`, what /api/closed/undo takes to put it back."""
        key, action = body.get("key"), body.get("action")
        if not (isinstance(key, str) and key) and body.get("all") is not True:
            raise ApiError("send a key, or all: true")

        def run(cfg, store):
            try:
                undo = closed_notice.act(store, action, None if body.get("all") is True else [key])
            except ValueError as e:
                raise ApiError(str(e)) from None
            reminders.refresh(cfg, store, [u["key"] for u in undo])
            return {"done": len(undo), "undo": undo}
        return self._with_store(run)

    def post_closed_undo(self, body) -> dict:
        """Put back what /api/closed/act changed: its `undo` records."""
        def run(cfg, store):
            try:
                done = closed_notice.undo(store, body.get("undo") or [])
            except (KeyError, ValueError) as e:
                raise ApiError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
            reminders.refresh(cfg, store, [r["key"] for r in body["undo"]])
            return {"restored": done}
        return self._with_store(run)

    def post_demo_start(self, body) -> dict:
        """"Try it with sample data": start demo mode (jobwatch/demo) beside this page: {url} of the demo page."""
        from .demo import launch

        if self.demo:
            raise ApiError("this is the demo already")
        try:
            return launch.start(self)
        except (OSError, RuntimeError) as e:
            raise ApiError(f"The sample data page didn't start: {e}", HTTPStatus.SERVICE_UNAVAILABLE) from None

    def post_demo_exit(self, body) -> dict:
        """"Exit demo", on the demo page: {url} of the page you use ("" when none is running); the demo ends."""
        from .demo import session

        if not self.demo:
            raise ApiError("this is not the demo", HTTPStatus.CONFLICT)
        return session.leave(self)

    def get_interviews(self, q) -> dict:
        """The Interviews tab: the interviews and calls coming up (see interviews.py)."""
        def run(cfg, store):
            folder, stored = cfg.prep.sheets, store.rounds_for()

            def shown(i):  # with the kind and the prep sheet of that meeting's round, not the application's main one
                tl = timeline.build(i.rec, stored.get(i.job.key, []), i.job.description)
                return {**interviews.to_dict(i, folder, roundsheets.meeting_round(i, tl)),
                        **roundsheets.for_interview(folder, i, tl)}

            rows = store.applications()
            coming = interviews.upcoming(rows, stored=stored)
            quiet = interviews.waiting(rows, {i.job.key for i in coming})
            return {"today": date.today().isoformat(), "sheets_folder": str(folder) if folder else None,
                    "sheets_base": self._sheets_base(store),
                    "waiting": comps.with_card_pay(cfg, store, quiet, {j.key: j for j, _ in rows}),
                    "interviews": comps.with_card_pay(cfg, store, [shown(i) for i in coming],
                                                      {i.job.key: i.job for i in coming})}
        return self._with_store(run)

    @staticmethod
    def _sheets_base(store) -> str:
        """Where the prep sheets folder is served: a path with this install's secret in it, since a sheet opens in
        a tab of its own, which can't send the page's token (see prep_file)."""
        return f"/prep/{store.secret('prep')}/"

    def prep_file(self, secret: str, name: str) -> tuple[Path, str] | None:
        """(path, content type) of a file in the prep sheets folder when `secret` is this install's, else None."""
        def run(cfg, store):
            if not secrets.compare_digest(secret, store.secret("prep")):
                return None
            try:
                return interviews.sheet_file(cfg.prep.sheets, name)
            except FileNotFoundError:
                return None
        return self._with_store(run)

    def rehearse_page(self, secret: str, name: str) -> dict | None:
        """What a rehearse page jobwatch built holds (rehearse.page_data), for a <name>-rehearse.html in the prep
        sheets folder when `secret` is this install's; None for any other file, or one that isn't such a page."""
        found = self.prep_file(secret, name) if name.endswith("-rehearse.html") else None
        return rehearse.page_data(found[0].read_text(encoding="utf-8", errors="replace")) if found else None

    def prep_save(self, secret: str, body: dict) -> dict:
        """Edits to a prep sheet from its own page (see prepedit.py): body is {sheet, edits: [{key, html}]}. The
        file is written with the old one kept as .bak; then the rehearse page is rebuilt, prep_blocks --check is
        read, and the drill video (when there is one) is queued to be rendered again."""
        def run(cfg, store):
            if not secrets.compare_digest(secret, store.secret("prep")):
                raise ApiError("not found", HTTPStatus.NOT_FOUND)
            try:
                path = prepedit.save(cfg.prep.sheets, body.get("sheet"), body.get("edits"))
            except prepedit.EditError as e:
                raise ApiError(str(e)) from None
            n = len(body["edits"])
            why = prepedit.rebuild_rehearse(path)
            problems = prepedit.check_blocks(path, cfg.prep.scripts)
            store.log("prep", f"Saved {plural(n, 'edit')} to {path.name}", detail=problems, by="page")
            if why:
                store.log("prep", f"The rehearse page for {path.name} was not rebuilt", ok=False, detail=[why],
                          by="page")
            queued = self.drills.kick(path, cfg.prep.cache_max)
            rebuilt = path.with_name(f"{path.stem}-rehearse.html").is_file() and not why
            return {"saved": n, "rehearse": rebuilt, "problems": ([why] if why else []) + problems,
                    "drill": queued, "applied": {str(e["key"]): prepedit.sanitize(e["html"]) for e in body["edits"]}}
        return self._with_store(run)

    def logo(self, name: str) -> tuple[bytes, str] | None:
        """A company's logo (see logos.py) as (image, content type); None when none is kept, and then, unless it
        was looked for lately, it's looked for in the background."""
        def run(cfg, store):
            kept = store.logo(logos.key(name))
            if kept and kept[2]:
                return kept[2], kept[1]
            if self.background and logos.due(kept):
                self.logos.kick([name])
            return None
        return self._with_store(run)

    def get_calendar(self, q) -> dict:
        """Where the follow-up and interview feed is served: a path with this install's secret in it, for a
        calendar app that can't send the page's token to subscribe to (see calendar_feed)."""
        return {"path": self._with_store(lambda cfg, store: f"/calendar/{store.secret('calendar')}.ics")}

    def calendar_feed(self, secret: str) -> bytes | None:
        """The feed (see ics.py) when `secret` is this install's, else None."""
        def run(cfg, store):
            if secrets.compare_digest(secret, store.secret("calendar")):
                return ics.calendar(store.applications(), remind=cfg.calendar.remind).encode()
        return self._with_store(run)

    def digest_page(self, secret: str) -> bytes | None:
        """The latest morning digest as a page (see morning.py) when `secret` is this install's, else None: the
        notification's click opens it in a tab that can't send the page's token."""
        def run(cfg, store):
            if secrets.compare_digest(secret, store.secret("digest")):
                return morning.page(store.morning_digest()).encode()
        return self._with_store(run)

    def morning_digest(self):
        """The morning digest (see morning.py), once a day after the day's first scheduled check; never raises. The
        background scorer is waited for, up to morning.SCORE_WAIT, so the fit scores are in the notification."""
        try:
            return self._with_store(lambda cfg, store: morning.run(
                cfg, store, scheduled=True, port=self.port, wait=lambda: self.scorer.wait(morning.SCORE_WAIT)))
        except Exception as e:  # a notification that can't show (no permission, not a Mac) is tried at the next check
            uilog.say(f"jobwatch: the morning digest failed: {type(e).__name__}: {e}")

    def vc_gap(self):
        """The weekly look past the VC lists (see vcauto.py), when it's due, after a scheduled check; never raises."""
        try:
            self._with_store(lambda cfg, store: vcauto.run(cfg, store))
        except Exception as e:  # tried again tomorrow
            uilog.say(f"jobwatch: the weekly vc-gap failed: {type(e).__name__}: {e}")

    def get_contact(self, q) -> dict:
        """Whom to contact about a job: who its posting and your notes name, who you know there and LinkedIn searches
        to open (see outreach.py). No model runs here; the note comes from post_contact."""
        def run(cfg, store):
            try:
                return outreach.who(cfg, store, (q.get("key") or [""])[0])
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
        return self._with_store(run)

    def post_contact(self, body) -> dict:
        """The note to one person about a job (see outreach.draft): `index` picks from the people listed, `to` and
        `role` name one you found yourself. Nothing is sent or saved."""
        index = body.get("index")
        if index is not None and not isinstance(index, int):
            raise ApiError("index must be a whole number")

        def run(cfg, store):
            try:
                return outreach.draft(cfg, store, body.get("key") or "", to=body.get("to") or "",
                                      role=body.get("role") or "", index=index)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def post_add(self, body) -> dict:
        def run(cfg, store):
            status = body.get("status") or "applied"
            # new: saved to be looked at, not queued (Today's "Score it": a job already tracked keeps its status)
            if status not in ("new", "queued", *STAGES):
                raise ApiError(f"status must be new, queued or one of {', '.join(STAGES)}")
            try:
                link = body.get("url") or ""
                job, read = save_job(store, link, body.get("company") or watched_name(cfg, link),
                                     body.get("title") or "", body.get("text") or "", status=status,
                                     note=body.get("note"), applied=body.get("applied_at") or None,
                                     boards=cfg.boards)
            except sources.SourceError as e:
                raise ApiError(f"couldn't read that posting: {e}") from None
            store.track(job.key, next_step=body.get("next_step"), follow_up=body.get("follow_up"),
                        round=body.get("round"))
            reminders.refresh(cfg, store, [job.key])
            if status in IN_PROGRESS:
                self.score_in_background()  # an application is in the scorer's line, after the queued jobs
            # only when there is one: the answer is as it was otherwise
            offer = suggest.watch_offer(cfg, job, link, suggest.declined(store))
            return {"key": job.key, "company": job.display_company, "title": job.title, "read": read,
                    **({"board_offer": offer} if offer else {})}
        return self._with_store(run)

    def post_track(self, body) -> dict:
        """One application: a new stage and/or its note, next step, follow-up day and day applied."""
        status = body.get("status")
        if status is not None and status not in STATUSES:
            raise ApiError(f"status must be one of {', '.join(STATUSES)}")
        if (round_id := body.get("round")) is not None and round_id not in (*ROUNDS, ""):
            raise ApiError(f"round must be one of {', '.join(ROUNDS)}")
        if (title := body.get("title")) is not None and not isinstance(title, str):
            raise ApiError("title must be text")

        def run(cfg, store):
            key = store.find(body.get("key") or "")[0].key
            if status:
                store.set_status([key], status)
            store.track(key, note=body.get("note"), next_step=body.get("next_step"),
                        follow_up=body.get("follow_up"), applied=body.get("applied_at"), round=round_id,
                        length=body.get("length"))
            if title is not None:  # your own title for the job; "" goes back to the posting's
                store.set_title(key, title)
            if body.get("add_note"):
                store.add_note(key, body["add_note"], source="you")
            reminders.refresh(cfg, store, [key])
            return {"key": key}
        return self._with_store(run)

    def post_note(self, body) -> dict:
        """One entry of an application's note: `action` add (`text`), edit (`id`, `text`, and a new `day` if it
        moves), delete (`id`) or restore (`entry`, what delete returned as `removed`). Returns the note's entries."""
        def run(cfg, store):
            try:
                return notesapi.change(store, body.get("key") or "", body.get("action") or "", body)
            except (ValueError, KeyError) as e:
                raise ApiError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
        return self._with_store(run)

    def post_rounds(self, body) -> dict:
        """Change one application's interview rounds: `action` add, edit, done or delete, the round's `id` (not for
        add) and `fields` (kind, state, day, time, length, who, mode, outcome, note). Returns the rounds as the
        Details dialog shows them (see timeline.payload), each with its prep sheet (see roundsheets)."""
        fields = body.get("fields") or {}
        if not isinstance(fields, dict):
            raise ApiError("fields must be an object")

        def run(cfg, store):
            try:
                done = timeline.change(store, body.get("key") or "", body.get("action") or "", body.get("id"),
                                       cfg=cfg, **fields)
            except (ValueError, KeyError, TypeError) as e:
                raise ApiError(str(e.args[0] if isinstance(e, KeyError) else e)) from None
            job, rec = store.find(body.get("key") or "")
            # a round set at a time something else holds: another application's round, or your calendar (slots.py)
            timed = body.get("action") in ("add", "edit") and {"day", "time"} & fields.keys()
            # next_step: the next step as it is now; next_step_offer: a line the page offers to put there
            return {**roundsheets.round_sheets(cfg.prep.sheets, job, rec, timeline.payload(store, job, rec)),
                    "next_step": rec.get("next_step") or "",
                    "clashes": slots.clashes(cfg, store, job.key) if timed else [],
                    **{k: v for k, v in done.items() if k == "next_step_offer"}}
        return self._with_store(run)

    def get_rounds_found(self, q) -> dict:
        """The done rounds one application's History lines could add, asked for from its Details dialog (see
        timeline.proposals): nothing is written until post_rounds_found says which."""
        key = (q.get("key") or [""])[0]

        def run(cfg, store):
            try:
                [(_, _, props)] = timeline.proposals(store, [key])
            except (ValueError, KeyError) as e:
                raise ApiError(str(e.args[0])) from None
            return {"rounds": [{**p, "label": timeline.label(p["kind"])} for p in props]}
        return self._with_store(run)

    def post_rounds_found(self, body) -> dict:
        """Write the proposals the person ticked (source inferred): `rounds`, each by its day and kind, of the
        application `key`."""
        key, picked = body.get("key"), body.get("rounds")
        if not (isinstance(key, str) and isinstance(picked, list) and picked and all(
                isinstance(p, dict) and isinstance(p.get("day"), str) and isinstance(p.get("kind"), str)
                for p in picked)):
            raise ApiError("send the application's key and the rounds to add, each by day and kind")
        wanted = {(p["day"], p["kind"]) for p in picked}

        def run(cfg, store):
            try:
                found = timeline.proposals(store, [key])
            except (ValueError, KeyError) as e:
                raise ApiError(str(e.args[0])) from None
            chosen = [(k, rec, [p for p in props if (p["day"], p["kind"]) in wanted]) for k, rec, props in found]
            return {"added": timeline.apply(store, chosen, unsure=True)}  # each one was ticked
        return self._with_store(run)

    def post_remind(self, body) -> dict:
        """A one-off reminder from an application's bell: title, due (YYYY-MM-DDTHH:MM, this computer's time) and an
        optional note; the posting's link is added to the note. Not a follow-up day, so a sync leaves it alone."""
        def run(cfg, store):
            if not reminders.enabled(cfg):
                raise ApiError("Reminders are off: set follow_ups: reminders in the watchlist (macOS only)")
            job, _ = store.find(body.get("key") or "")
            try:
                due = datetime.fromisoformat(str(body.get("due") or ""))
            except ValueError:
                raise ApiError("give the day and time as YYYY-MM-DDTHH:MM") from None
            notes = "\n".join(x for x in (str(body.get("note") or "").strip(), job.url) if x)
            try:
                made = reminders.add_once(str(body.get("title") or ""), due, notes)
            except reminders.RemindersError as e:
                raise ApiError(str(e)) from None
            return {"key": job.key, **made}
        return self._with_store(run)

    def post_snooze(self, body) -> dict:
        """One open application's follow-up pushed `days` out (7 if left out); its stage stays, and the note says so."""
        days = body.get("days", 7)
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            raise ApiError("days must be a whole number, 1 or more")

        def run(cfg, store):
            try:
                until = store.snooze(body.get("key") or "", days)
            except ValueError as e:
                raise ApiError(str(e)) from None
            reminders.refresh(cfg, store, [body.get("key") or ""])
            return {"follow_up": until}
        return self._with_store(run)

    def post_knockout_keep(self, body) -> dict:
        """Apply anyway (`keep`: true): a job flagged for a must-have you'd answer No to goes back in the picks, for
        good; false flags it again. Answers {kept}."""
        keep, key = body.get("keep", True), body.get("key")
        if not isinstance(keep, bool) or not isinstance(key, str) or not key:
            raise ApiError("knockout/keep needs a job's key and keep: true or false")

        def run(cfg, store):
            try:
                store.keep_knockout(key, keep)
            except KeyError:
                raise ApiError("no such job", HTTPStatus.NOT_FOUND) from None
            return {"kept": keep}
        return self._with_store(run)

    def post_followup_done(self, body) -> dict:
        """A follow-up is done: dated in the note, and its day cleared. Answers what /api/followup/undo needs."""
        def run(cfg, store):
            try:
                done = store.follow_up_done(body.get("key") or "")
            except ValueError as e:
                raise ApiError(str(e)) from None
            reminders.refresh(cfg, store, [body.get("key") or ""])
            return done
        return self._with_store(run)

    def post_followup_undo(self, body) -> dict:
        """Take a done follow-up back: `line` and `follow_up` as /api/followup/done answered them."""
        line, was = body.get("line"), body.get("follow_up")
        if not isinstance(line, str) or not isinstance(was, str) or not was:
            raise ApiError("undo needs the line and the follow-up day that /api/followup/done answered")

        def run(cfg, store):
            try:
                store.follow_up_undo(body.get("key") or "", line, was)
            except ValueError as e:
                raise ApiError(str(e)) from None
            reminders.refresh(cfg, store, [body.get("key") or ""])
            return {"follow_up": was}
        return self._with_store(run)

    def get_job(self, q) -> dict:
        """One job in full (the details dialog). Called as the dialog does, in two: `part=list` is everything but why
        the job has no score (`unscored`; `unscored_pending` says it is to be asked for), `part=extra` is that alone:
        working it out reads the scorer's whole line, seconds of CPU on a big store once a write has dropped what
        was kept, and the dialog must not wait for it. With no part, both together."""
        key, part = (q.get("key") or [""])[0], _part(q)

        def unscored(cfg, store, job, rec, fit):
            # Only queued and Today's jobs are in the scorer's line: working it out for any other (an
            # application) reads every job through the filters and tells nothing more.
            return None if fit else unscored_reason(
                cfg, store, job, self.scorer.reasons(cfg, store) if rec.get("status") in IN_LINE else {}, rec)

        def run(cfg, store):
            job, rec = store.find(key)
            known = load_contacts(cfg)
            resume = bool(cfg.resume and cfg.resume.is_file())
            fit = store.score(job.key, resume_id(cfg.resume, cfg.prompts, cfg.context_id)) if resume else None
            if part == "extra":
                return {"key": job.key, "unscored": unscored(cfg, store, job, rec, fit)}
            late = part == "list" and not fit and rec.get("status") in IN_LINE
            tl = timeline.for_job(store, job, rec)
            pay = self._pay(cfg, store, [(job, None)])
            now = self._advice_now(cfg, store, [(job, rec)], pay)[job.key]
            return {"key": job.key, "title": job.title, "posted_as": job.posted_as or None,
                    "company": job.display_company, "url": job.url,
                    "link_note": job.link_note or None, "staffing": cfg.staffing(job),
                    "agency": job.agency or None, "returnship": returnship.returnship(job),
                    "travel": travel.as_dict(job, cfg.filters_for(job), fit),
                    **origin.fields(job, rec),
                    "pay": job.pay(), "salary_max": _pay_top(cfg, job), "pay_per": job.pay_per or None,
                    "told_pay": comps.told_pay(job.pay(), store.comp(job.key)),
                    "comp": store.comp(job.key),  # what a recruiter said about pay: the Pay details form's values
                    "you_asked": askedpay.you_asked(store, job.key),
                    "locations": job.places, "text": job.to_text(),
                    "has_text": bool(job.description.strip()),  # the posting's own text, not just the lines above it
                    "contacts": known.at(job.display_company, job.company) if known else [],
                    "find_referral": contacts.linkedin_search(job.display_company),
                    "candidate_home": store.candidate_home(job),
                    "package": Package(store.packages, job.key, store.education).data(),
                    "ats": prepare.saved_ats(cfg, store, job),
                    # what a form could screen on (office days, relocating, years managing...): read from the posting
                    # with patterns, no model; the triage view shows it beside the fit
                    "must": hardreqs.for_job(cfg, job, fit),
                    "skills": learn.job_gaps(cfg, store, job),
                    "fit": {**fit, "soft_gaps": extra} if fit and (extra := soft_gaps(fit)) else fit,
                    "can_score": resume and scorable(job) and bool(job.description.strip()),
                    "unscored": None if late else unscored(cfg, store, job, rec, fit),
                    "unscored_pending": late,
                    "manual": job.source == MANUAL,
                    "duplicate_of": (same := dupes.check(store, job.key)) and same.to_dict(),
                    **roundsheets.for_card(cfg.prep.sheets, job, rec, tl),
                    "sheets_base": self._sheets_base(store),
                    "meeting": None if rec.get("status") in ENDED else interviews.with_booked_round(
                        interviews.meeting_dict(rec.get("next_step"), round_id=rec.get("round"), length=length_of(rec),
                                                stored=store.rounds_for([job.key]).get(job.key, [])), tl["items"]),
                    **pay.get(job.key, {}),
                    "rounds": roundsheets.round_sheets(cfg.prep.sheets, job, rec, timeline.payload(store, job, rec)),
                    "follow": appstatus.follow_for(store, job, rec),
                    "closed_state": closed_state(rec),
                    "closed_how": store.closed_how(job.key) if closed_state(rec) == "closed" else None,
                    # every Why bullet: a card folds a long list, and Details is where the rest is read
                    "why_points": (now["why_points"] or {}).get("alone", []),
                    # the place note's link ("has an office in <city>", the same one the card's Why row uses)
                    "advice": now["advice"],
                    "apply_limit": now["apply_limit"],  # the company's limit on applications (applylimit.py)
                    **{k: rec.get(k) for k in ("status", "status_at", "note", "closed", "first_seen", "next_step",
                                               "round", "follow_up", "applied_at")},
                    "length": length_of(rec)}
        return self._with_store(run)

    def get_companies(self, q) -> list[dict]:
        """The companies a name (or part of one, or a domain) matches among all tracked jobs, for the search box."""
        text = (q.get("q") or [""])[0]
        return self._with_store(lambda cfg, store: company.search(store, text))

    def get_company(self, q) -> dict:
        """One company's page: every tracked job there whatever its status (see company.view), each with what a job
        card shows, as on the Queue. Warnings about a job you've acted on come down to it being a duplicate."""
        text, every = (q.get("q") or [""])[0], (q.get("all") or [""])[0] == "1" or None

        def run(cfg, store):
            store.wake_snoozed()
            if not (v := company.view(cfg, store, text, every)):
                raise ApiError(f"no tracked job is at a company matching {text!r}", HTTPStatus.NOT_FOUND)
            return {**v, "jobs": self._company_cards(cfg, store, v["jobs"]),
                    "may_have_closed": self._company_cards(cfg, store, v["may_have_closed"])}
        return self._with_store(run)

    def _company_cards(self, cfg, store, jobs: list[dict]) -> list[dict]:
        """What a job card shows, for these jobs of a company's page (company.view's dicts, kept on the cards)."""
        found = [store.find(j["key"]) for j in jobs]
        entries = entries_for(cfg, store, found)
        for e in entries:
            if e.record.get("status") not in IN_LINE:
                e.warnings = e.warnings[:1] if e.duplicate else []
        cards = self._cards(cfg, store, entries, most=cfg.pay.today, line=False)
        on_rounds = timeline.summaries(store, found)
        return [{**card, **j, "rounds": on_rounds.get(j["key"])} for card, j in zip(cards, jobs, strict=True)]

    def get_company_hidden(self, q) -> dict:
        """A page of the open roles a company's page leaves out under your filters (see company.hidden_roles), each
        with its card and the filter that hid it: `key` the company's (the page's `key`), `offset`, `limit` (25) and
        `search` (words in the title)."""
        def number(name, default):
            try:
                return int((q.get(name) or [str(default)])[0])
            except ValueError:
                raise ApiError(f"{name} must be a number") from None

        key, search = (q.get("key") or [""])[0], (q.get("search") or [""])[0]
        offset, limit = number("offset", 0), number("limit", company.HIDDEN_PAGE)

        def run(cfg, store):
            if (v := company.hidden_roles(cfg, store, key, offset, limit, search)) is None:
                raise ApiError(f"no tracked job is at a company with the key {key!r}", HTTPStatus.NOT_FOUND)
            return {**v, "jobs": self._company_cards(cfg, store, v["jobs"])}
        return self._with_store(run)

    def post_posting(self, body) -> dict:
        """A job added by hand gets its posting: a link (read when it's to one job on a supported board) and/or
        the text, pasted. Says what happened, and whether the job now has text to score. A job from a board has
        its link set by the board, so a link sent for it is only read, for the posting's text (watch.read_text): the
        job's link never changes. Not read, in plain words, when its page can't be read: the text can be pasted."""
        def run(cfg, store):
            job = store.find(body.get("key") or "")[0]
            key = job.key
            if job.source != MANUAL:
                return self._board_posting(store, job, body)
            said = []
            try:
                if (text := (body.get("text") or "").strip()):
                    store.set_description(key, text)
                    said.append("text saved")
                if (url := (body.get("url") or "").strip()):
                    said.append(set_link(store, key, url))
            except ValueError as e:
                raise ApiError(str(e)) from None
            if not said:
                raise ApiError("send a link to the posting, or its text")
            job, _ = store.find(key)
            self.score_in_background()  # it may have text to score now (a closed job is left out of the line)
            offer = suggest.watch_offer(cfg, job, body.get("url"), suggest.declined(store), by_name=False)
            # the link was kept but its site answered with a bot check: the page offers to get past it
            checked = not job.description.strip() and sources.CHALLENGED in "; ".join(said)
            return autofill.not_scored(store, {"key": key, "said": "; ".join(said),
                                               "has_text": bool(job.description.strip()),
                                               **({"board_offer": offer} if offer else {}),
                                               **({"bot_check": True} if checked else {})})
        got = self._with_store(run)
        if got.pop("board", False):  # text was just read for a board job: asking for it is asking for its score
            got["scoring"] = self.score_posted_in_background(got["key"], replaced=True)
        return got

    def _board_posting(self, store, job, body) -> dict:
        """post_posting for a job from a board: pasted text is saved as its text, else the link sent is read for it."""
        who = f"{job.display_company}: {job.title}"
        text, url = (body.get("text") or "").strip(), (body.get("url") or "").strip()
        if not (text or url):
            raise ApiError(f"Give the link to the posting for {who}, or paste its text")
        try:
            if text:
                store.set_description(job.key, text)
                said = "Saved the pasted text; the job's link stays the board's"
            else:
                said = read_text(store, job.key, url)
        except BotCheck as e:  # the page offers to get past the check (post_posting_solve, or the person's browser)
            raise ApiError(str(e), code="bot_check") from None
        except ValueError as e:
            raise ApiError(str(e)) from None
        # a job whose posting is closed or being checked is read but not scored (not_scored says why)
        return autofill.not_scored(store, {"key": job.key, "said": said, "has_text": True, "board": True})

    def post_pay(self, body) -> dict:
        """Expected pay for these jobs (`keys`) from what's kept, while the ones not known yet are looked up in
        the background (`running`). The page asks again until none is pending. Each job found has its advice
        again (`advice`), now that its expected pay may be known."""
        def run(cfg, store):
            if not cfg.pay.levels:
                return {"enabled": False, "running": False, "pay": {}}
            found = []
            for k in (body.get("keys") or [])[:cfg.pay.today]:
                try:
                    found.append(store.find(k))
                except KeyError:
                    continue
            pay = self._pay(cfg, store, [(j, None) for j, _ in found])
            said = self._advice_now(cfg, store, found, pay, wait_for_pay=True)
            return {"enabled": True, "running": self.pay.running,
                    "pay": {k: v["expected_pay"] for k, v in pay.items()}, "advice": said,
                    "sources": {k: v["pay_sources"] for k, v in pay.items()}}
        return self._with_store(run)

    def _advice_now(self, cfg, store, found: list[tuple], pay: dict[str, dict], wait_for_pay: bool = False
                    ) -> dict[str, dict]:
        """{key: {"advice", "verdict", "why_points", "waiting_on"}} for these (job, record) pairs as their cards
        should read now, from the fit the cards show: the job's newest score, flagged when it's stale (see
        scorestate). A job applied to or further is past advice (all null). wait_for_pay: leave out a job whose
        expected pay is still being looked up (asked again then)."""
        rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id) if cfg.resume and cfg.resume.is_file() else None
        known, index, history = load_contacts(cfg), dupes.Index(store), advice.History(store, quiet=cfg.quiet, cfg=cfg)
        fits = _fits(store, rid) if rid else {}
        said = {}
        open_now = store.pending()
        for job, rec in found:
            if wait_for_pay and ((pay.get(job.key) or {}).get("expected_pay") or {}).get("pending"):
                continue
            if advice.past_advice(rec):
                said[job.key] = dict(NO_ADVICE)
                continue
            e = Entry(job, rec, 0, [], fit=brief(fits.get(job.key)),
                      contacts=known.at(job.display_company, job.company) if known else [],
                      duplicate=index.match(job, rec))
            # waiting_on: a card told to hold off needs it for its Snooze button
            said[job.key] = {**self._advice(cfg, e, history, pay), "waiting_on": store.waiting_on(job, open_now)}
        self._spread_later(history)
        return said

    def _spread_later(self, history: advice.History) -> None:
        """Ask a model, in the background, about the title pairs the advice just read by pattern (rolespread.py), so
        the next draw of those cards has its reading; never with background work off (tests, a demo)."""
        if self.background:
            history.spread.fill_later()

    def post_advice(self, body) -> dict:
        """The suggestion and bottom line of these jobs (`keys`) as their cards should read now: the page asks when a
        score comes in, since the card drawn before it was judged by pay alone ("Queue it") and the score (40, say)
        swaps only the rings. Unknown keys are left out."""
        def run(cfg, store):
            found = []
            for k in (body.get("keys") or [])[:50]:
                try:
                    found.append(store.find(k))
                except KeyError:
                    continue
            return {"advice": self._advice_now(cfg, store, found, self._pay(cfg, store, [(j, None) for j, _ in found]))}
        return self._with_store(run)

    def get_prep(self, q) -> dict:
        key = (q.get("key") or [""])[0]
        draft = (q.get("draft") or [""])[0] == "1"  # the model drafts questions from the stories (slow once)
        questions = (q.get("questions") or [""])[0] == "1"  # the model writes questions from the posting's asks

        def run(cfg, store):
            sheet = prep.build(cfg, store, key, draft=draft, questions=questions)
            return {**prep.to_dict(sheet), "markdown": prep.markdown(sheet),
                    "html": prep.html(sheet, cfg.theme, cfg.width)}
        return self._with_store(run)

    def get_skills(self, q) -> dict:
        timeline = (q.get("timeline") or [None])[0]
        if timeline and timeline not in config.TIMELINES:
            raise ApiError(f"timeline must be one of {', '.join(config.TIMELINES)}")
        return self._with_store(lambda cfg, store: learn.to_dict(learn.gather(cfg, store, timeline)))

    # -- insights: numbers, trends and comparisons from the applications (insights.py)

    def _insights_rows(self, check: bool = False) -> list[dict]:
        """Every application's row, read again only when the store, the watchlist or the packages changed since
        (so a change of the tab's date range or scorer is instant); check: work out the keyword checks not done yet
        first."""
        with self._insights_lock:
            cfg = self._cfg()
            state = Path(cfg.state).expanduser()
            sig = tuple((s.st_mtime_ns, s.st_size) if (s := _stat(p)) else None for p in
                        (state, state.with_name(state.name + "-wal"), self.path, state.parent / "packages"))
            kept = self._insight_rows
            if not check and kept and kept[0] == sig:
                return kept[1]
            got = self._with_store(lambda cfg, store: insights.rows(cfg, store, check=check))
            self._insight_rows = (sig, got)
            return got

    def _insights_jobs(self) -> list:
        """Every job on file as insightsjobs reads it (judged by the filters, scored, what became of it), made again
        only when the state file, the watchlist or the resume changed (jobpass.remembered): judging a big table takes
        seconds, so the card asks for it apart from the rest of the tab."""
        def make(cfg, store):
            rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id) if cfg.resume and cfg.resume.is_file() else None
            fits = lambda: insightsjobs.rows(cfg, store, store.scores(rid) if rid else {})  # noqa: E731
            return jobpass.remembered(store, "insights-jobs", (jobpass.config_stamp(cfg), rid), fits)
        return self._with_store(make)

    def get_insights_jobs(self, q) -> dict:
        """The "Where jobs went" card (insightsjobs.view)."""
        return insightsjobs.view(self._insights_jobs())

    def get_insights_jobs_list(self, q) -> dict:
        """The newest jobs at one node of that card (`node`, and `zoom` = 1 for the zoomed graph)."""
        node = (q.get("node") or [""])[0]
        if not node:
            raise ApiError("say which node (node=...)")
        return insightsjobs.members(self._insights_jobs(), node, (q.get("zoom") or [""])[0] == "1")

    @staticmethod
    def _insights_range(q) -> tuple[str, str]:
        days = tuple((q.get(name) or [""])[0] for name in ("from", "to"))
        for day in days:
            try:
                if day:
                    date.fromisoformat(day)
            except ValueError:
                raise ApiError(f"{day!r} isn't a day (YYYY-MM-DD)") from None
        return days

    def get_insights(self, q) -> dict:
        """The Insights tab (insights.view): `from` and `to` (days applied) narrow it, `scorer` picks whose resume
        scores are compared."""
        start, end = self._insights_range(q)
        return insights.view(self._insights_rows(), start=start, end=end, scorer=(q.get("scorer") or [""])[0])

    def post_insights_check(self, body) -> dict:
        """Work out the keyword checks not done yet (the resume kept with each application against its posting's
        keywords, on this computer: no model, nothing fetched) and keep them, so the tab counts them from now on."""
        before = time.monotonic()
        waiting = insights.checkable(self._insights_rows())
        rows = self._insights_rows(check=True)
        return {"checked": waiting - insights.checkable(rows), "left": insights.checkable(rows),
                "seconds": round(time.monotonic() - before, 1)}

    def insights_csv(self, q) -> tuple[bytes, str]:
        """One row per application in the tab's date range, as `jobwatch rejections --csv` writes it."""
        start, end = self._insights_range(q)
        rows = insights.in_range(self._insights_rows(), start, end)
        span = "-".join(d for d in (start, end) if d)
        return rejections.to_csv(rows).encode("utf-8"), f"jobwatch-applications{'-' + span if span else ''}.csv"

    def post_table_csv(self, body) -> dict:
        """The rows a table on the page shows (its columns, in its order), as a CSV file: {name, csv}."""
        name, columns, rows = body.get("name"), body.get("columns"), body.get("rows")
        if name not in ("today", "queue", "applications"):
            raise ApiError("name must be today, queue or applications")
        if not (isinstance(columns, list) and columns and isinstance(rows, list) and
                all(isinstance(r, list) and len(r) == len(columns) and
                    all(v is None or isinstance(v, (str, int, float)) for v in r) for r in rows)):
            raise ApiError("columns is the header row, and rows are lists of text or numbers of the same length")
        return {"name": f"jobwatch-{name}-{date.today().isoformat()}.csv", "csv": tablecsv.to_csv(columns, rows)}

    # -- what was sent with an application

    def post_package(self, body) -> dict:
        """Save the form answers and/or the note; returns the package."""
        def run(cfg, store):
            pkg = store.package(body.get("key") or "")
            pkg.write(answers=body.get("answers"), note=body.get("note"))
            askedpay.keep(store, pkg.key)
            return {**pkg.data(), "you_asked": askedpay.you_asked(store, pkg.key)}
        return self._with_store(run)

    @staticmethod
    def _resume_name(store, job) -> str | None:
        """The resume kept with this job's application (tailored for it), if any."""
        kept = Package(store.packages, job.key).resume()
        return kept.name if kept else None

    def post_tailor(self, body) -> dict:
        """Tailor a resume to the job with resume-kit (seconds) and keep its PDF in the job's package; see
        tailor.py. It is a draft for the person to review before applying."""
        note = str(body.get("note") or "").strip()  # "What should change?": a redo with the note (resumeredo.py)

        def run(cfg, store):
            try:
                if note:  # the rebuild, then the keyword check and the ready bar, as Prepare runs them
                    return prepsteps.redo_live(cfg, store, body.get("key") or "", note)
                with self._step(cfg, store, body.get("key") or "", "resume"):
                    return tailor.tailor(cfg, store, body.get("key") or "")
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except tailor.TailorError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    @staticmethod
    def _step(cfg, store, key: str, step: str):
        """A Prepare step's model calls kept for "How this was made", with its model setting (callrec, prepset)."""
        first, effort = prepset.choice(cfg, step)
        return callrec.recording(cover.folder_of(store, store.find(key)[0].key), step, first, effort)

    def post_prepare_check(self, body) -> dict:
        """Prepare's final check of the job's resume and newest letter (prepcheck.py): fixes what it can in the resume
        (built again), and says the rest. A minute or two: one model call and a rebuild."""
        def run(cfg, store):
            try:
                return prepcheck.run(cfg, store, body.get("key") or "")
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except tailor.TailorError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def post_tailor_wording(self, body) -> dict:
        """The headline and summary of the job's tailored resume: `approve` (they fit as they are: tailor.review) or
        your own `headline` and `summary` (tailor.edit, which builds the resume again)."""
        def run(cfg, store):
            key = body.get("key") or ""
            try:
                if body.get("approve"):
                    return tailor.review(cfg, store, key)
                return tailor.edit(cfg, store, key, str(body.get("headline") or ""), str(body.get("summary") or ""))
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except tailor.TailorError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def post_prepare_open(self, body) -> dict:
        """Before Prepare builds anything: is the job still open (stillopen.check's answer)? `did` records what the
        person found when they looked themselves: "open" or "closed"; "reopen" takes a closed mark back."""
        key, did = str(body.get("key") or ""), body.get("did")
        if did not in (None, "open", "closed", "reopen"):
            raise ApiError('did is "open", "closed" or "reopen"')

        def run(cfg, store):
            try:
                if did == "open":
                    stillopen.confirm(store, key)
                elif did == "closed":
                    stillopen.mark_closed(store, key)
                elif did == "reopen":
                    stillopen.reopen(store, key)
                else:
                    return stillopen.check(cfg, store, key)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            return {"ok": True}
        return self._with_store(run)

    def get_prepare(self, q) -> dict:
        """What is prepared for a job now, for the Prepare dialog: {key, company, title, can_tailor, tailor_setup,
        resume (its file, or None), resume_review (auto_draft and the wording of that file, see prepare.state), ats
        and cover (prepare.state), tones, score (resumescore.state), job (what its Apply button goes by now, named as
        on a card)}. Files only: no model, no resume-kit run."""
        key = (q.get("key") or [""])[0]

        def run(cfg, store):
            try:
                job, rec = store.find(key)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            newerbuild.adopt(cfg, store, job.key)
            name = self._resume_name(store, job)
            saved = prepare.state(cfg, store, job, name)
            can = tailor.ready(cfg.resume_kit)
            return {"key": job.key, "company": job.display_company, "title": job.title, "can_tailor": can,
                    "tailor_setup": None if can else tailor.SETUP, "resume": name,
                    "resume_review": {k: saved["resume"][k] for k in ("auto_draft", "wording")} if name else None,
                    "resume_made": saved["resume"]["made"] if name else None,
                    "ats": saved.get("ats"),
                    "cover": saved.get("cover"), "tones": list(cover.TONES),
                    "score": resumescore.state(store.package(job.key)),
                    # the final check (prepcheck.py) and how each step was made (preptrace.py)
                    "check": prepcheck.state(store, job), "made": preptrace.summary(cfg, store, job.key),
                    # the last redo with a note, the notes waiting for tonight, and what "Prepare several" made
                    "redo": resumeredo.state(store, job.key), "packet": prepmany.load(store)["items"].get(job.key),
                    "notes": [n for n in prepnotes.listing(store) if n["scope"] == "night" or n["key"] == job.key],
                    "night_on": cfg.prepare.overnight.on,
                    "job": {"url": job.url, "apply_url": sources.apply_url(job.url), "status": rec.get("status"),
                            "closed": rec.get("closed"), "closed_state": closed_state(rec)}}
        return self._with_store(run)

    def post_resume_score(self, body) -> dict:
        """Start the resume score of a job's built resume in the background (ten minutes or more; it records itself and
        says in the Activity tab how it went). {started, version}."""
        def run(cfg, store):
            try:
                name, _ = resumescore.start_background(cfg, store, body.get("key") or "")
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except (resumescore.ResumeScoreError, tailor.TailorError) as e:
                raise ApiError(str(e)) from None
            return {"started": True, "version": name}
        return self._with_store(run)

    def post_cover_keep(self, body) -> dict:
        """Keep an edit of the newest letter as the next version (cover.keep_edit). Nothing is sent."""
        def run(cfg, store):
            try:
                kept = cover.keep_edit(store, body.get("key") or "", str(body.get("letter") or ""))
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
            return {"version": kept["version"]}
        return self._with_store(run)

    def get_ats(self, q) -> dict:
        """The ATS check of the job's resume (see ats.py): missing keywords and what a parser would trip on."""
        key = (q.get("key") or [""])[0]
        general = (q.get("general") or [""])[0] == "1"  # only a press on a check button reads the general resume

        def run(cfg, store):
            try:
                # the facts are judged behind it: facts_pending
                return ats.check(cfg, store, key, wait=False, general=general)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def get_ats_facts(self, q) -> dict:
        """{pending}: whether the model is still judging the job's missing keywords against your facts (atsjudge.py),
        for the page to check again once it's done. ?wait=1 holds the answer until it is, up to ATS_FACTS_WAIT."""
        key, wait = (q.get("key") or [""])[0], (q.get("wait") or [""])[0] == "1"

        def where(cfg, store):
            try:
                return atsjudge.where(store, store.find(key)[0])
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
        # the store is closed again before the wait: nothing is held while the model answers
        return {"pending": atsjudge.running_at(self._with_store(where), ATS_FACTS_WAIT if wait else 0)}

    def post_ats_term(self, body) -> dict:
        """What the person chose for one missing keyword (add, confirm with their own words, remove, ignore, gap,
        undo; see ats.act), then the check again. Adding rebuilds the resume: seconds. `terms` (a list) instead of
        `term`: the same choice for each (ats.act_all; "Add all" of the keywords your facts show)."""
        def run(cfg, store):
            key, action, said = str(body.get("key") or ""), str(body.get("action") or ""), str(body.get("said") or "")
            try:
                if isinstance(terms := body.get("terms"), list):
                    return ats.act_all(cfg, store, key, action, [str(t) for t in terms], said=said, wait=False)
                return ats.act(cfg, store, key, action, str(body.get("term") or ""), said=said, wait=False)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def get_cover(self, q) -> dict:
        """A job's saved cover letter versions (see cover.py), and the tones to pick from."""
        key = (q.get("key") or [""])[0]

        def run(cfg, store):
            try:
                return {"versions": cover.versions(store, key), "tones": list(cover.TONES)}
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
        return self._with_store(run)

    def get_cover_compare(self, q) -> dict:
        """Two saved versions side by side: ?key=...&a=1&b=2, or the last two when a and b are left out."""
        key = (q.get("key") or [""])[0]
        try:
            a, b = [int(q[n][0]) if q.get(n) else None for n in ("a", "b")]
        except ValueError:
            raise ApiError("a and b are version numbers") from None

        def run(cfg, store):
            try:
                return cover.compare(store, key, a, b)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def post_cover(self, body) -> dict:
        """A cover letter draft for a job, kept as the next version (see cover.py). Nothing is sent."""
        stories_ = body.get("stories")
        if stories_ is not None and not (isinstance(stories_, list) and all(isinstance(s, str) for s in stories_)):
            raise ApiError("stories must be a list of story ids")

        def run(cfg, store):
            try:
                with self._step(cfg, store, body.get("key") or "", "cover"), callrec.what("Cover letter"):
                    return cover.draft(cfg, store, body.get("key") or "", tone=body.get("tone") or cover.DEFAULT_TONE,
                                       emphasis=str(body.get("emphasis") or ""), prefer=stories_)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def post_followup(self, body) -> dict:
        """A follow-up or thank-you email draft for an application (see followup.py). Nothing is sent or saved."""
        names = body.get("interviewers")
        if names is not None and not (isinstance(names, list) and all(isinstance(n, str) for n in names)):
            raise ApiError("interviewers must be a list of names")

        def run(cfg, store):
            try:
                return followup.draft(cfg, store, body.get("key") or "", thanks=bool(body.get("thanks")),
                                      interviewers=names)
            except KeyError as e:
                raise ApiError(e.args[0], HTTPStatus.NOT_FOUND) from None
            except ValueError as e:
                raise ApiError(str(e)) from None
        return self._with_store(run)

    def post_package_remove(self, body) -> dict:
        def run(cfg, store):
            pkg = store.package(body.get("key") or "")
            pkg.remove(body.get("name") or "")
            return pkg.data()
        return self._with_store(run)

    def attach(self, key: str, name: str, kind: str, data: bytes) -> dict:
        def run(cfg, store):
            pkg = store.package(key)
            pkg.attach(name, data, kind or None)
            return pkg.data()
        return self._with_store(run)

    def package_file(self, key: str, name: str) -> tuple[bytes, str, str]:
        """(bytes, content type, file name). PDFs, images and text open in the browser; anything else downloads,
        and nothing is ever served as a page that could run in this one's place."""
        path = self._with_store(lambda cfg, store: store.package(key).path(name))
        ctype = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8"}.get(
            path.suffix.lower(), "application/octet-stream")
        return path.read_bytes(), ctype, path.name

    def post_mark(self, body) -> dict:
        status, keys = body.get("status"), body.get("keys") or []
        if status not in STATUSES or not keys:
            raise ApiError(f"send keys and a status ({', '.join(STATUSES)})")

        def run(cfg, store):
            full = [store.find(k)[0].key for k in keys]
            first_queued = status == "queued" and not store.ever_queued()  # asked before this one is queued
            store.set_status(full, status, body.get("note"))
            if status in OVER:
                reminders.refresh(cfg, store, full)  # its follow-up day is gone: so is its reminder
            # Queued all the same, with a word when it's (maybe) the same opening as one acted on.
            same = dupes.check(store, full[0]) if status == "queued" else None
            if status == "queued" or status in IN_PROGRESS:
                self.score_in_background()  # queued jobs are scored first, then applications
            return {"keys": full, "status": status, "warning": same.line if same else None,
                    "follow_up": store.find(full[0])[1]["follow_up"], "first_queued": first_queued}
        return self._with_store(run)

    def post_score(self, body) -> dict:
        def run(cfg, store):
            job, record = store.find(body.get("key") or "")
            if not scorable(job):
                raise ApiError(MANY_ROLES[1] + ".")
            if not (cfg.resume and cfg.resume.is_file()):
                raise ApiError("Add your resume in Settings to score fit.")
            rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
            if (cached := store.score(job.key, rid)) and not cached.get("stale"):
                return cached  # a stale one is scored again: pressing Score on it is the decision
            if not job.description.strip():
                raise ApiError("This job has no posting text to score. Paste the posting's text first.")
            # through score_entries, so the score is an Activity row like every other (it saved none before).
            # force: pressing Score is the person's choice, even for a closed posting (one call, on that one job)
            try:
                done, errors = score_entries(cfg, store, [Entry(job, record, 0.0, [])], progress=lambda m: None,
                                             by="page", force=True)
            except ScoringUnavailable as e:  # no scorer that can run: its own words, not a crash
                raise ApiError(str(e), HTTPStatus.BAD_GATEWAY) from None
            if not done:
                raise ApiError(errors.get(job.key, "scoring failed"), HTTPStatus.BAD_GATEWAY)
            return store.score(job.key, rid)
        return self._with_store(run)

    def _choices(self, cfg, store) -> list[dict]:
        """ai.choices, each with `paused`: why it can't score now though it is set up (unavailable_now), or "". The
        chain in the order a job meets it (watch.chain_steps): a Claude credit entry first while it lasts."""
        st = ai.status(cfg.api_keychain, cfg.api_key_command, cfg.score_providers)
        defaults = {b: scorestats.default_model(b) for b in cfg.backends}
        today = credit.today_eastern()
        first = [e for e in cfg.score_fallback if credit.is_dated(e) and credit.window_open(e, today)]
        chain = [*((config.fallback_entry(e)[0], fallback_model(cfg, e)) for e in first),
                 (cfg.backend, cfg.score_model),
                 *((config.fallback_entry(e)[0], fallback_model(cfg, e)) for e in cfg.score_fallback)]
        out = ai.choices(chain, {b: s["ready"] for b, s in st.items()}, defaults)
        for c in out:
            c["paused"] = unavailable_now(cfg, store, c["backend"], c["model"]) if c["ready"] else ""
            if cfg.llm.order and c["backend"] == "claude" and c["ready"] and not c["paused"]:
                c["paused"] = llmorder.claude_blocked(cfg, store, c["model"])  # the credit's dates and caps
        return out

    @staticmethod
    def _order(cfg, choices: list[dict]) -> list[dict]:
        """llm.order's steps as the choices that stand for them, {backend, model}, in turn: what jw-rescore follows.
        Claude's is the credit entry's model when there is one; the local server picks its own."""
        credits = [config.fallback_entry(e)[1] for e in cfg.score_fallback if config.is_credit_entry(e)]
        out = []
        for backend, model in llmorder.steps(cfg):
            if backend == "claude" and credits:
                model = credits[0]
            offered = [c["model"] for c in choices if c["backend"] == backend]
            if model not in offered and offered and backend != "agy":
                model = offered[0]
            out.append({"backend": backend, "model": model or (cfg.agy_model if backend == "agy" else "")})
        return out

    def get_rescore(self, q) -> dict:
        """The Rescore dialog for one job: who made its score, the models it can be scored again with (see
        ai.choices), the scoring chain first, and the Score again running for it (`run`: backend, model and since,
        epoch seconds), if one is. `failed`: why the last Score again got no score, "" once one starts or works.
        `order`: llm.order's choices in turn (_order), [] without one."""
        def run(cfg, store):
            job, _ = store.find((q.get("key") or [""])[0])
            fit = job_fit(cfg, store, job.key) or {}
            choices = self._choices(cfg, store)
            return {"key": job.key, "scored_by": fit.get("scored_by", ""), "stale": bool(fit.get("stale")),
                    "stale_note": scorestate.wording(fit) if fit.get("stale") else "",
                    "running": job.key in self.rescoring, "run": self.rescore_runs.get(job.key),
                    "failed": self.rescore_failed.get(job.key, ""),
                    "order": self._order(cfg, choices) if cfg.llm.order else [],
                    "choices": choices, "timeout": RESCORE_CALL_TIMEOUT}
        return self._with_store(run)

    def post_rescore(self, body) -> dict:
        """Score one job again with the backend and model asked for, in the background. That one only: the person
        picked it, so a failure is never handed to another scorer (the page says why, and offers to try again or pick
        another). A model that can't score now (paused, or past a credit cap) is refused before any call. The new
        score, or why it failed, comes as an event (`score`, `score-failed`)."""
        def run(cfg, store):
            job, _ = store.find(body.get("key") or "")
            if not scorable(job) or not job.description.strip():
                raise ApiError(MANY_ROLES[1] + "." if not scorable(job) else "This job has no posting text to score.")
            if not (cfg.resume and cfg.resume.is_file()):
                raise ApiError("Add your resume in Settings to score fit.")
            pick = next((c for c in self._choices(cfg, store) if (c["backend"], c["model"]) ==
                         (body.get("backend"), body.get("model"))), None)
            if pick is None:  # only a model offered: what's sent goes on agy's command line
                raise ApiError("pick one of the models offered")
            if not pick["ready"]:
                raise ApiError(f"{pick['backend']} isn't set up here (Settings › Where the AI runs)")
            if pick["paused"]:
                raise ApiError(f"{rescore_label(pick['backend'], pick['model'])} can't score now ({pick['paused']}). "
                               "Pick another model.", HTTPStatus.CONFLICT)
            with self._rescoring_lock:
                if job.key in self.rescoring:
                    raise ApiError("It's being scored again already.", HTTPStatus.CONFLICT)
                self.rescoring.add(job.key)
                self.rescore_failed.pop(job.key, None)
                self.rescore_runs[job.key] = {"backend": pick["backend"], "model": pick["model"],
                                              "since": round(time.time(), 3)}
            threading.Thread(target=self._rescore, args=(job.key, pick["backend"], pick["model"]),
                             name="jobwatch-rescore", daemon=True).start()
            return {"started": True, "key": job.key, "backend": pick["backend"], "model": pick["model"]}
        return self._with_store(run)

    def _rescore(self, key: str, backend: str, model: str):
        """post_rescore's run: the model asked for and no other, each of its calls held to RESCORE_CALL_TIMEOUT (see
        score.interactive_calls). The new score is saved for the job and its same-title postings; a failure leaves
        the score the job had, and is an Activity row with its reason. Then the event. A dated Claude entry's model
        keeps its spend in the credit ledger, as when it scores first."""
        asked = rescore_label(backend, model)
        try:
            def run(cfg, store):
                job, record = store.find(key)
                entry = next((e for e in scoring_line(cfg, store) if key in e.keys), None) or \
                    Entry(job, record, 0.0, [])
                one = replace(cfg, backend=backend, score_model=model, score_fallback=(), score_daily=0)
                spend = {"on_usage": lambda u: credit.record(store, u)} if credit_entry(cfg, backend, model) else {}
                try:
                    with interactive_calls(RESCORE_CALL_TIMEOUT, RESCORE_RETRIES):
                        _, errors = score_entries(one, store, [entry], progress=lambda m: None, by="rescore",
                                                  force=True, asked=asked, **spend)  # the person's own choice
                    error = errors.get(job.key) or ("" if entry.fit else "no score came back")
                except Exception as e:  # paused (no call made), or the model's client raised: no Activity row yet
                    error = str(e) if isinstance(e, ScoringUnavailable) else error_text(e)
                    why = failure_reason(error, RESCORE_CALL_TIMEOUT)
                    store.log("score", f"Failed: {job.display_company}: {job.title}: {asked} failed: {why}",
                              ok=False, detail=[asked_line(asked)], by="rescore", jobs=[job.key])
                    return entry, why
                return entry, failure_reason(error, RESCORE_CALL_TIMEOUT) if error else ""
            entry, why = self._with_store(run)
            if why:  # before the run ends (below), so whoever sees it ended sees this
                self.rescore_failed[key] = f"{asked} failed: {why}"
            self._publish_score(key, entry, f"{asked} failed: {why}" if why else None, asked=asked, why=why)
        except Exception as e:  # never lose a rescore silently: the page is waiting to hear
            self.rescore_failed[key] = f"{asked} failed: {error_text(e)}"
            self._publish_score_failure(key, e, asked)
        finally:
            with self._rescoring_lock:
                self.rescoring.discard(key)
                self.rescore_runs.pop(key, None)

    # -- prod and dev (deploy.py, devmode.py)

    def post_used(self, body) -> dict:
        """The page saw the person's own input (mouse, keys, wheel, touch). No other call counts as use: an open tab
        keeps asking for things with nobody there."""
        self.mark_used()
        return {}

    def mark_used(self):
        """The prod page is being used: touch deploy.USED_FILE beside the store (at most every USED_EVERY seconds),
        so the daily `jobwatch deploy --if-idle` never restarts it under you. Never fails a request."""
        if self.role != "prod" or time.monotonic() - self._used_at < deploy.USED_EVERY:
            return
        self._used_at = time.monotonic()
        try:
            path = deploy.used_file(self._cfg().state)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        except (OSError, ApiError, ConfigError):
            pass

    def _fetch_quietly(self, tree: Path):
        deploy._run(["git", "-C", str(tree), "fetch", "--quiet", "origin"], timeout=120)
        self._deploy_seen = None  # look again with what came

    def _read_tests(self, tree: Path, key: tuple[str, str]):
        try:
            self._tests_seen = (time.monotonic(), key, deploy.ci_checks(tree, *key))
        finally:
            self._tests_reading = False

    def _tests_of(self, tree: Path, key: tuple[str, str]) -> dict:
        """The test state of the waiting changes (cichecks.py). GitHub is asked behind the answer, never in it: until
        it has said, the mode is "checking". Asked again after half a minute while something is still being tested (or
        has no run yet), a minute when it couldn't be read, five minutes otherwise. While the results for a newly
        arrived commit are read, the last ones for the same prod commit are answered, marked `reading`: what had passed
        still has, so the page's offer doesn't blink away at every push."""
        seen = self._tests_seen if self._tests_seen and self._tests_seen[1] == key else None
        if seen:
            report = seen[2]
            keep = 60 if report.mode == "unknown" else 30 if report.mode == "ci" and report.waiting() else 300
        if (not seen or time.monotonic() - seen[0] >= keep) and not self._tests_reading:
            self._tests_reading = True
            threading.Thread(target=self._read_tests, args=(tree, key), name="jobwatch-read-tests", daemon=True).start()
        if seen:
            return seen[2].as_dict()
        last = self._tests_seen
        if last and last[1][0] == key[0] and last[2].mode == "ci":
            return {**last[2].as_dict(), "reading": True}
        return {"mode": "checking", "changes": []}

    def get_update(self, q) -> dict:
        """A newer jobwatch on PyPI, for the header's notice (updatecheck.py): once a day, anonymous, silent when it
        fails. Off with `updates: {check: false}`, and never asked by the prod and dev pages (they have the deploy
        chip), except through the test hook file in the cache folder."""
        try:
            cfg = self._cfg()
            cache, on = cfg.cache, cfg.updates.check
        except (ApiError, ConfigError):
            cache, on = config.DEFAULT_CACHE, True
        return updatecheck.status(cache, enabled=on and self.role not in ("prod", "dev"))

    def get_deploy(self, q) -> dict:
        """The prod page's updates: how many commits origin/main has that prod hasn't, with their titles, their test
        state (`tests`, from GitHub, read behind the answer), and the deploy the page started (running, its exit code
        and its last lines), and `extension`: what to say when the extension's folder lacks code this page's version
        has. The commits are read from git here, no network: origin is fetched behind the answer at most every half
        hour, or every minute when asked with ?fresh=1 (the dialog is open). Nothing on any other page (dev, or a page
        not run as prod)."""
        if self.role != "prod":
            return {"role": self.role}
        out = {"role": "prod", "behind": 0, "changes": [], "commit": "", "error": ""}
        now = time.monotonic()
        tree = deploy.own_tree()
        if self._deploy_seen and now - self._deploy_seen[0] < 60:
            seen = self._deploy_seen[1]
        else:
            try:
                st = deploy.status(tree, fetch=False)
                seen = {"behind": 0 if st.ahead or st.dirty else len(st.behind), "changes": st.behind[:50],
                        "commit": st.commit[:7], "title": deploy.short(st.title, 80),
                        "page": st.page, "chrome": st.chrome, "range": (st.commit, st.target_commit)}
                if st.chrome:  # an update to the extension: say beforehand when its folder can't take it
                    ahead = extension_folder.sync(tree, st.target_commit, move=False)
                    if ahead and ahead.stale and ahead.blocked:
                        seen["extension_blocked"] = ahead.blocked
            except deploy.DeployError as e:
                seen = {"error": str(e)}
            self._deploy_seen = (now, seen)
        out.update({k: v for k, v in seen.items() if k != "range"})
        # the extension's two are not cached: they go as soon as you pull by hand or say you reloaded
        out["reload"] = extension_folder.reload_pending(deploy.history_path().parent)
        if "range" in seen:
            folder = extension_folder.sync(tree, seen["range"][0], move=False)  # only looks: the deploy moves it
            if folder and folder.stale:
                out["extension"] = folder.line
        if now - self._fetched_at > (60 if q.get("fresh") else 1800):
            self._fetched_at = now
            threading.Thread(target=self._fetch_quietly, args=(tree,), name="jobwatch-fetch-origin",
                             daemon=True).start()
        if out["behind"]:
            out["tests"] = self._tests_of(tree, seen["range"])
        proc = self._deploy_proc
        if proc:
            out["running"] = proc.poll() is None
            out["exit"] = proc.returncode
            try:
                with deploy.log_path().open("rb") as f:
                    f.seek(self._deploy_log_from)
                    out["output"] = f.read().decode("utf-8", "replace").strip().splitlines()[-30:]
            except OSError:
                out["output"] = []
        return out

    def post_extension_reloaded(self, body) -> dict:
        """You reloaded the extension: the page's reminder goes."""
        if self.role != "prod":
            raise ApiError("only the prod page reminds about the extension", HTTPStatus.CONFLICT)
        extension_folder.reloaded(deploy.history_path().parent)
        return {}

    def post_deploy(self, body) -> dict:
        """Deploy (the header's pill): `jobwatch deploy` in a process of its own, outside this page's process
        group, since it restarts this page. The page asks get_deploy until it's done or the page is back. `commit`: the
        full id the page showed, so nothing that arrived since comes along; `untested`: Settings' "Update anyway", for
        that commit, whose tests haven't passed. Without it, the deploy takes only what passed."""
        if self.role != "prod":
            raise ApiError("only the prod page deploys (jobwatch.localhost:8765)", HTTPStatus.CONFLICT)
        commit, untested = str(body.get("commit") or ""), body.get("untested") is True
        if commit and not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ApiError("commit: a full commit id")
        if untested and not commit:
            raise ApiError("updating without passed tests needs the commit you were shown")
        if self._deploy_proc and self._deploy_proc.poll() is None:
            return {"started": False, "running": True}
        log = deploy.log_path()
        log.parent.mkdir(parents=True, exist_ok=True)
        self._deploy_log_from = log.stat().st_size if log.exists() else 0
        with log.open("ab") as out:
            self._deploy_proc = subprocess.Popen(
                [sys.executable, "-m", "jobwatch.cli", "-c", str(self.path), "deploy",
                 *([commit] if commit else []), *(["--untested"] if untested else [])], cwd=deploy.own_tree(),
                stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
                env={**os.environ, deploy.PROD_ENV: os.environ.get(deploy.PROD_ENV) or str(deploy.own_tree())})
        self._deploy_seen = None
        return {"started": True, "running": True}

    def get_scoring(self, q) -> dict:
        """Background fit scoring: running, how many done and left, the job being scored, the last error. `hint`: how
        to add the scoring add-on when it's missing, else ""."""
        return {**self.scorer.status(), "enabled": self.background, "hint": addon_hint()}

    def get_scores(self, q) -> dict:
        """The resume against the scores (see scorestate.status), with the last few decisions: Settings' note and
        Today's, which offers Mark stale / Keep scores when some scores predate the resume."""
        return self._with_store(lambda cfg, store: {**scorestate.status(cfg, store),
                                                    "decisions": scorestate.decisions(store.db, 5)})

    def _decide_scores(self, decide: Callable) -> dict:
        def run(cfg, store):
            if not (cfg.resume and cfg.resume.is_file()):
                raise ApiError("Add your resume in Settings to score fit.")
            n = decide(cfg, store)
            return {"count": n, **scorestate.status(cfg, store), "decisions": scorestate.decisions(store.db, 5)}
        return self._with_store(run)

    def post_scores_stale(self, body) -> dict:
        """Decide that scores are stale: all of them, those at or above `min_score`, those of `queued` jobs (or
        either), with a `reason` for the log. They're scored again by the background scorer (when it's on), the Score
        button or `jobwatch score --rescore`."""
        min_score = body.get("min_score")
        if min_score is not None and not (isinstance(min_score, int | float) and not isinstance(min_score, bool)
                                          and 0 <= min_score <= 100):
            raise ApiError("min_score must be a fit score from 0 to 100")
        reason = str(body.get("reason") or "").strip()[:200]
        out = self._decide_scores(lambda cfg, store: scorestate.mark_stale(cfg, store, reason, min_score,
                                                                           bool(body.get("queued"))))
        self.score_in_background()
        return out

    def post_scores_keep(self, body) -> dict:
        """Decide that the scores made under older resumes stand: the current resume is their baseline."""
        reason = str(body.get("reason") or "").strip()[:200]
        return self._decide_scores(lambda cfg, store: scorestate.keep(cfg, store, reason))

    def post_scores_unmark(self, body) -> dict:
        """Take back the marks still waiting: those jobs' scores stand as they are."""
        return self._decide_scores(lambda cfg, store: scorestate.unmark(store))

    def get_scoring_context(self, q) -> dict:
        """What the fit scorer is sent about you (scorecontext.as_dict), for Settings' "What the scorer sees"
        preview: for scoring.context, or for `mode` (resume, resume_facts, resume_facts_stories) before it is
        switched on. Reads files only; nothing is sent."""
        mode = (q.get("mode") or [""])[0] or None
        if mode and mode not in config.SCORE_CONTEXTS:
            raise ApiError(f"mode is one of {', '.join(config.SCORE_CONTEXTS)}")
        cfg = self._cfg()
        return {**scorecontext.as_dict(scorecontext.build(cfg, mode)), "saved": cfg.score_context}

    def get_scoring_usage(self, q) -> dict:
        """Settings' Fit scoring panel: the backend in effect, what each backend scored and the Claude cost (see
        scorestats.summary)."""
        return self._with_store(lambda cfg, store: scorestats.summary(cfg, store, self.get_scoring({})))

    def get_cloud(self, q) -> dict:
        """Whether llm.order's cloud models are available (cloudcredits.status), for Ask Pip, Settings and a score
        the local model made; with `offer`, and once available, `local_scored`: how many jobs that model stood in for.
        Calls no model. {"ordered": false} without a watchlist or an order."""
        if not self.path.is_file():
            return {"ordered": False}

        def run(cfg, store):
            out = cloudcredits.status(cfg, store)
            if (q.get("offer") or [""])[0] and out["ordered"] and out["available"]:
                out["local_scored"] = len(cloudcredits.local_scored(cfg, store))
            return {**out, "checking": self._cloud_lock.locked()}
        return self._with_store(run)

    def cloud_check(self, by: str, now: datetime | None = None) -> dict:
        """Ask the cloud models now (cloudcredits.check), one check at a time; a back one is used by the next score
        and reply, and the background scorer is woken."""
        if not self._cloud_lock.acquire(blocking=False):
            raise ApiError("A check is running already.", HTTPStatus.CONFLICT)
        try:
            out = self._with_store(lambda cfg, store: cloudcredits.check(cfg, store, by=by, now=now))
        finally:
            self._cloud_lock.release()
        if any(r["state"] == "back" for r in out["steps"]):
            self.score_in_background()
        return out

    def post_cloud_check(self, body) -> dict:
        """Check now: ask each cloud model a tiny made-up question, whatever pause a run left on it; then get_cloud
        with what it learned of each."""
        if not self.get_cloud({}).get("ordered"):
            raise ApiError("llm.order in the watchlist names no cloud model.")
        self.cloud_check("page")
        return self.get_cloud({"offer": ["1"]})

    def post_cloud_rescore(self, body) -> dict:
        """Mark the scores the local model stood in for, to be made again: only ever when asked."""
        def run(cfg, store):
            if not (cfg.llm.order and cloudcredits.read(store)["value"]):
                raise ApiError("The cloud models are still out.", HTTPStatus.CONFLICT)
            return {"marked": cloudcredits.mark_local_scored(cfg, store),
                    "background": self.background and cfg.auto_score}
        out = self._with_store(run)
        self.score_in_background()
        return out

    def get_chat(self, q) -> dict:
        return llmorder.state(self._cfg())

    def chat(self, body) -> tuple[dict, object]:
        """({where replies come from}, the reply in pieces), about one job (`key`) or today's jobs, your queue and
        your applications (`company`: asked from that company's page). Everything that can fail does so here, before
        the reply starts streaming."""
        def run(cfg, store):
            messages = chat.clean(body.get("messages"), cfg.chat.max_turns)
            return chat.start(cfg, store, messages, body.get("key"), str(body.get("company") or "")[:200])
        return self._with_store(run)

    def get_mock(self, q) -> dict:
        """A mock interview for one job (`key`): its questions, where feedback comes from, and the answers kept."""
        key = (q.get("key") or [""])[0]

        def run(cfg, store):
            session = mock.start(cfg, store, key)
            return {"key": session.key, "questions": session.questions, "where": session.where,
                    "sheet": session.sheet, "saved": store.package(session.key).practised()}
        return self._with_store(run)

    def post_mock_next(self, body) -> dict:
        """The next question of a voice session for a job (`key`), given the transcript so far (`asked`, each
        {question, answer}) and, to practise some again, the questions to keep to (`among`): {question} or null
        when it is over, and how many questions the session has."""
        asked, among = body.get("asked") or [], body.get("among") or None
        if not isinstance(asked, list) or not all(isinstance(a, dict) for a in asked):
            raise ApiError("asked is a list of {question, answer}")
        if among is not None and not (isinstance(among, list) and all(isinstance(q, str) for q in among)):
            raise ApiError("among is a list of questions")

        def run(cfg, store):
            session = mock.start(cfg, store, str(body.get("key") or ""))
            total = len([q for q in session.questions if not among or q["question"] in among])
            return {"question": mock.next_question(session, asked, among), "total": total}
        return self._with_store(run)

    def mock_transcribe(self, audio: bytes, content_type: str, name: str) -> dict:
        """{text, duration, segments} for one recording of a spoken answer, from the local speech-to-text server.
        The audio is forwarded from memory and not kept. 503 when the server is down or busy: the page then lets
        the answer be typed."""
        if not audio:
            raise ApiError("no audio was sent")
        try:
            return speech.transcribe(audio, content_type, name, self._speech_url())
        except speech.SpeechUnavailable as e:
            raise ApiError(str(e), e.status) from None

    def _speech_url(self) -> str:
        """Where a recording is transcribed: the watchlist's speech.url, else speech.speech_url's default."""
        return speech.speech_url(config.load(self.path).speech.url if self.path.is_file() else "")

    # -- the rehearsal page's mic (rehearse.py): a page opened from a file, so these take no token (see _rehearse)

    def rehearse_status(self) -> dict:
        """{endpoint, reachable}: where recordings go, and whether something listens there (no request is sent to
        it, so no model loads), for the page to say what to start before you speak."""
        url = self._speech_url()
        return {"endpoint": url, "reachable": speech.reachable(url)}

    def rehearse_feedback(self, body) -> dict:
        """How one spoken try sounded (rehearse.feedback), from its `transcript`, the sheet's `answer`, the
        `seconds` it ran and the transcription's `segments`."""
        transcript, answer = body.get("transcript"), body.get("answer")
        segments, seconds = body.get("segments") or [], body.get("seconds") or 0
        if not isinstance(transcript, str) or not isinstance(answer, str):
            raise ApiError("transcript and answer are text")
        if not isinstance(segments, list) or isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            raise ApiError("segments is a list and seconds a number")
        return rehearse.feedback(transcript, answer, seconds, segments)

    def mock_report(self, body) -> tuple[dict, object]:
        """({where the content comes from, delivery}, the report in pieces) for a voice session of a job (`key`):
        its `answers`, each {question, answer, seconds}. Delivery is counted in code and is there even when the
        model is not; the last piece reports {report, note}, the model's view after vetting."""
        answers = body.get("answers")
        if not isinstance(answers, list) or not all(isinstance(a, dict) for a in answers):
            raise ApiError("send the answers, as a list of {question, answer, seconds}")
        answers = [a for a in answers if str(a.get("answer") or "").strip()]
        if not answers:
            raise ApiError(mock.NO_ANSWERS)
        delivery = mock.delivery_report(answers)

        def run(cfg, store):
            try:
                session = mock.start(cfg, store, str(body.get("key") or ""))
            except chat.ChatUnavailable as e:
                unavailable = e

                def down():
                    raise unavailable
                    yield
                return {"delivery": delivery}, down()
            return {**session.where, "delivery": delivery}, mock.report(session, answers)
        return self._with_store(run)

    def post_mock_report_save(self, body) -> dict:
        """Keep a voice session (`answers`, `report`) with the job (`key`): only when the page asks."""
        def run(cfg, store):
            key = store.find(str(body.get("key") or ""))[0].key
            mock.save_session(store, key, body.get("answers"), body.get("report"))
            return {"sessions": len(store.package(key).sessions())}
        return self._with_store(run)

    def mock_feedback(self, body) -> tuple[dict, object]:
        """({where feedback comes from}, the feedback in pieces) on one answer (`answer`) to one question
        (`question`) for a job (`key`). The last piece reports {improved, note}: the tightened answer, vetted."""
        def run(cfg, store):
            session = mock.start(cfg, store, str(body.get("key") or ""))
            question = str(body.get("question") or "").strip()
            if not question:
                raise ApiError("send the question being answered")
            return session.where, mock.feedback(session, question, str(body.get("answer") or ""))
        return self._with_store(run)

    def post_mock_save(self, body) -> dict:
        """Keep a tightened answer on the job's prep sheet; returns every answer kept for it."""
        def run(cfg, store):
            key = store.find(str(body.get("key") or ""))[0].key
            mock.save(store, key, str(body.get("question") or ""), str(body.get("answer") or ""),
                      str(body.get("improved") or ""))
            return {"saved": store.package(key).practised()}
        return self._with_store(run)

    def get_storyfind(self, q) -> dict:
        """Find a story for one job (`key`): what a story would help with on its prep sheet, where the interview's
        replies come from, and the story file (with how many stories it has)."""
        key = (q.get("key") or [""])[0]

        def run(cfg, store):
            sheet = prep.build(cfg, store, key)
            return {"key": sheet.key, "title": sheet.title, "company": sheet.company, "gaps": storyfind.gaps(sheet),
                    "nothing": storyfind.NOTHING, "where": llmorder.here(cfg),
                    "file": str(storyfind.story_file(cfg)), "stories": len(stories.load(cfg.stories))}
        return self._with_store(run)

    def storyfind_talk(self, body) -> tuple[dict, object]:
        """({where replies come from}, the reply in pieces) in an interview about one gap (`gap`) of a job (`key`),
        given the conversation so far (`messages`, none at the start). The last piece reports {story, note}: the
        story proposed, checked, or None and why."""
        def run(cfg, store):
            session = storyfind.start(cfg, store, str(body.get("key") or ""), str(body.get("gap") or ""))
            return session.where, storyfind.talk(session, body.get("messages") or [])
        return self._with_store(run)

    def get_story(self, q) -> dict:
        """One story from your story file (`id`), for the dialog a "Covered by your story" chip opens."""
        sid = (q.get("id") or [""])[0]
        found = next((s for s in stories.load(self._cfg().stories) if s.id == sid), None)
        if not found:
            raise ApiError(f"No story {sid!r} in your story file: it may have been renamed or removed since the "
                           "last story check.", HTTPStatus.NOT_FOUND)
        return {"story": found.to_dict()}

    def get_cite(self, q) -> dict:
        """What a "From you" tag on a form cites (autofill.draft's `cites`), to read: {title, parts: [[heading,
        text]]}. `kind` 'story' (`id` the story's), 'resume' (`id` the job drafted for, or ''), 'answer' (`id` the
        job it was given to, `at` the question)."""
        kind, ident, at = ((q.get(k) or [""])[0] for k in ("kind", "id", "at"))
        if kind == "story":
            s = self.get_story({"id": [ident]})["story"]
            parts = (("What you did", s.get("did")), ("The hard part", s.get("hard")),
                     ("What came of it", s.get("result")))
            return {"title": f"Your story: {s['title']}", "parts": [list(p) for p in parts if p[1]]}

        def run(cfg, store):
            if kind == "resume":
                path = autofill.resume_for(cfg, store, store.find(ident)[0] if ident else None)
                if path:
                    return {"title": "Your resume", "parts": [[path.name, autofill.resume_text(path)]]}
            if kind == "answer" and ident:
                job, _ = store.find(ident)
                pkg, rules = Package(store.packages, job.key), reuse.Rules(store.path.parent)
                for a in reuse.current(pkg.data()["answers"], reuse.log(pkg.dir)):
                    said = rules.offered(a["question"], a["answer"])[0]  # what the draft was given
                    if said is not None and " ".join(a["question"].split()) == at:
                        return {"title": f"Your earlier answer to {job.display_company}",
                                "parts": [[a["question"], said]]}
            raise ApiError("That source is no longer there.", HTTPStatus.NOT_FOUND)
        return self._with_store(run)

    def post_story(self, body) -> dict:
        """Add a story you've checked (`story`: id, title, did, hard, result, optional skills and avoid) to your
        story file; returns it as saved, the file and how many stories it now has."""
        cfg = self._cfg()
        with self.lock:  # the watchlist may be written too, when it names no story file yet
            saved, path = storyfind.save(cfg, body.get("story"))
        return {"story": saved.to_dict(), "file": str(path), "stories": len(stories.load(path))}

    def upload(self, kind: str, filename: str, data: bytes) -> dict:
        """Save an uploaded resume or LinkedIn export next to the watchlist and point the watchlist at it."""
        suffix = Path(filename).suffix.lower()
        if kind not in UPLOADS:
            raise ApiError(f"can't upload {kind!r}")
        if suffix not in UPLOADS[kind]:
            raise ApiError(f"{kind} must be one of: {', '.join(UPLOADS[kind])}")
        if not data:
            raise ApiError("the file is empty")
        extra = {}
        if kind == "resume":
            target = self.path.parent / ("resume" + suffix)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        elif suffix == ".zip":
            # The full archive: keep only Connections.csv and the tie counts, never the messages.
            try:
                target, people, known = contacts.import_archive(data, self.path.parent)
            except ValueError as e:
                raise ApiError(str(e)) from None
            extra = {"people": people, "known": known}
        else:
            try:
                people = len(contacts.parse_connections(data.decode("utf-8-sig", errors="replace"), filename))
            except ValueError as e:
                raise ApiError(str(e)) from None
            target = self.path.parent / "Connections.csv"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            (self.path.parent / contacts.TIES_FILE).unlink(missing_ok=True)  # stale counts from an older archive
            extra = {"people": people}
        with self.lock:
            config.save(self.path, {kind: target.name})
            file_version = self._file_version()
        if kind == "resume":
            self.score_in_background()  # scores belong to a resume: a new one is scored afresh
        return {kind: target.name, **extra, "file_version": file_version}


ROUTES = {
    ("GET", "/api/settings"): App.get_settings,
    ("POST", "/api/settings"): App.post_settings,
    ("POST", "/api/rules/view"): App.post_rules_view,
    ("POST", "/api/rules/add"): App.post_rules_add,
    ("POST", "/api/rules/examples"): App.post_rules_examples,
    ("POST", "/api/rules/try"): App.post_rules_try,
    ("GET", "/api/update"): App.get_update,
    ("GET", "/api/deploy"): App.get_deploy,
    ("POST", "/api/deploy"): App.post_deploy,
    ("POST", "/api/extension-reloaded"): App.post_extension_reloaded,
    ("POST", "/api/used"): App.post_used,
    ("GET", "/api/ai"): App.get_ai,
    ("GET", "/api/writers"): App.get_writers,
    ("GET", "/api/watchlist/file"): App.get_watchlist_file,
    ("POST", "/api/ai/test"): App.post_ai_test,
    ("POST", "/api/ai/key"): App.post_ai_key,
    ("GET", "/api/ai/providers"): App.get_providers,
    ("POST", "/api/ai/providers/add"): App.post_provider_add,
    ("POST", "/api/ai/providers/remove"): App.post_provider_remove,
    ("POST", "/api/ai/providers/key"): App.post_provider_key,
    ("POST", "/api/ai/providers/models"): App.post_provider_models,
    ("POST", "/api/ai/providers/test"): App.post_provider_test,
    ("GET", "/api/extension"): App.get_extension,
    ("POST", "/api/extension/token"): App.post_extension_token,
    ("GET", "/api/onboarding"): App.get_onboarding,
    ("GET", "/api/returnships"): App.get_returnships,
    ("GET", "/api/videos"): App.get_videos,
    ("GET", "/api/apply-next/rules"): App.get_apply_next_rules,
    ("POST", "/api/onboarding/titles"): App.post_onboarding_titles,
    ("GET", "/api/discover"): App.get_discover,
    ("POST", "/api/discover"): App.post_discover,
    ("POST", "/api/find"): App.post_find,
    ("GET", "/api/suggestions"): App.get_suggestions,
    ("POST", "/api/suggestions/add"): App.post_suggestion_add,
    ("POST", "/api/boards/watch"): App.post_board_watch,
    ("POST", "/api/boards/unwatch"): App.post_board_unwatch,
    ("POST", "/api/boards/decline"): App.post_board_decline,
    ("POST", "/api/companies/keep"): App.post_company_keep,
    ("POST", "/api/suggestions/dismiss"): App.post_suggestion_dismiss,
    ("GET", "/api/referrals"): App.get_referrals,
    ("POST", "/api/referrals/rate"): App.post_referral_rate,
    ("GET", "/api/referrals/duplicate"): App.get_referral_duplicate,
    ("POST", "/api/referrals/add"): App.post_referral_add,
    ("POST", "/api/referrals/person"): App.post_referral_person,
    ("POST", "/api/referrals/remove"): App.post_referral_remove,
    ("GET", "/api/comps"): App.get_comps,
    ("POST", "/api/comp"): App.post_comp,
    ("POST", "/api/company/staffing"): App.post_company_staffing,
    ("POST", "/api/health"): App.post_health,
    ("POST", "/api/fetch"): App.post_fetch,
    ("GET", "/api/checked"): App.get_checked,
    ("GET", "/api/activity"): App.get_activity,
    ("POST", "/api/board/retry"): App.post_board_retry,
    ("POST", "/api/board/solve"): App.post_board_solve,
    ("GET", "/api/board/solve"): App.get_board_solve,
    ("POST", "/api/posting/solve"): App.post_posting_solve,
    ("GET", "/api/posting/solve"): App.get_posting_solve,
    ("POST", "/api/posting/solve/cancel"): App.post_posting_solve_cancel,
    ("POST", "/api/posting/await"): App.post_posting_await,
    ("POST", "/api/board/resume"): App.post_board_resume,
    ("POST", "/api/board/pause"): App.post_board_pause,
    ("POST", "/api/board/remove"): App.post_board_remove,
    ("POST", "/api/board/restore"): App.post_board_restore,
    ("GET", "/api/activity-logs"): App.get_activity_logs,
    ("GET", "/api/digest"): App.get_digest,
    ("GET", "/api/contact"): App.get_contact,
    ("POST", "/api/contact"): App.post_contact,
    ("GET", "/api/hidden"): App.get_hidden,
    ("GET", "/api/floors"): App.get_floors,
    ("GET", "/api/queue"): App.get_queue,
    ("GET", "/api/counts"): App.get_counts,
    ("GET", "/api/pace"): App.get_pace,
    ("GET", "/api/fit-standing"): App.get_fit_standing,
    ("GET", "/api/brief"): App.get_brief,
    ("POST", "/api/brief/audio"): App.post_brief_audio,
    ("GET", "/api/jobs"): App.get_jobs,
    ("GET", "/api/job"): App.get_job,
    ("GET", "/api/companies"): App.get_companies,
    ("GET", "/api/company"): App.get_company,
    ("GET", "/api/company/hidden"): App.get_company_hidden,
    ("GET", "/api/snoozed"): App.get_snoozed,
    ("POST", "/api/mark"): App.post_mark,
    ("GET", "/api/applications"): App.get_applications,
    ("GET", "/api/calendar"): App.get_calendar,
    ("GET", "/api/interviews"): App.get_interviews,
    ("POST", "/api/add"): App.post_add,
    ("POST", "/api/track"): App.post_track,
    ("POST", "/api/note"): App.post_note,
    ("POST", "/api/rounds"): App.post_rounds,
    ("GET", "/api/rounds/found"): App.get_rounds_found,
    ("POST", "/api/rounds/found"): App.post_rounds_found,
    ("POST", "/api/snooze"): App.post_snooze,
    ("POST", "/api/knockout/keep"): App.post_knockout_keep,
    ("POST", "/api/followup/done"): App.post_followup_done,
    ("POST", "/api/followup/undo"): App.post_followup_undo,
    ("POST", "/api/remind"): App.post_remind,
    ("POST", "/api/score"): App.post_score,
    ("GET", "/api/rescore"): App.get_rescore,
    ("POST", "/api/rescore"): App.post_rescore,
    ("POST", "/api/posting"): App.post_posting,
    ("POST", "/api/closed/dismiss"): App.post_closed_dismiss,
    ("POST", "/api/closed/act"): App.post_closed_act,
    ("POST", "/api/closed/undo"): App.post_closed_undo,
    ("POST", "/api/demo/start"): App.post_demo_start,
    ("POST", "/api/demo/exit"): App.post_demo_exit,
    ("POST", "/api/pay"): App.post_pay,
    ("POST", "/api/advice"): App.post_advice,
    ("GET", "/api/scoring"): App.get_scoring,
    ("GET", "/api/scoring/usage"): App.get_scoring_usage,
    ("GET", "/api/scores"): App.get_scores,
    ("GET", "/api/scoring-context"): App.get_scoring_context,
    ("POST", "/api/scores/stale"): App.post_scores_stale,
    ("POST", "/api/scores/keep"): App.post_scores_keep,
    ("POST", "/api/scores/unmark"): App.post_scores_unmark,
    ("GET", "/api/chat"): App.get_chat,
    ("GET", "/api/cloud"): App.get_cloud,
    ("POST", "/api/cloud/check"): App.post_cloud_check,
    ("POST", "/api/cloud/rescore"): App.post_cloud_rescore,
    ("GET", "/api/skills"): App.get_skills,
    ("GET", "/api/insights"): App.get_insights,
    ("GET", "/api/insights/jobs"): App.get_insights_jobs,
    ("GET", "/api/insights/jobs/list"): App.get_insights_jobs_list,
    ("POST", "/api/insights/check"): App.post_insights_check,
    ("POST", "/api/table/csv"): App.post_table_csv,
    ("GET", "/api/prep"): App.get_prep,
    ("GET", "/api/mock"): App.get_mock,
    ("POST", "/api/mock/save"): App.post_mock_save,
    ("POST", "/api/mock/next"): App.post_mock_next,
    ("POST", "/api/mock/report/save"): App.post_mock_report_save,
    ("GET", "/api/storyfind"): App.get_storyfind,
    ("POST", "/api/stories/add"): App.post_story,
    ("GET", "/api/story"): App.get_story,
    ("GET", "/api/cite"): App.get_cite,
    ("POST", "/api/tailor"): App.post_tailor,
    ("POST", "/api/tailor/wording"): App.post_tailor_wording,
    ("GET", "/api/ats"): App.get_ats,
    ("GET", "/api/ats/facts"): App.get_ats_facts,
    ("POST", "/api/ats/term"): App.post_ats_term,
    ("GET", "/api/prepare"): App.get_prepare,
    ("POST", "/api/prepare/open"): App.post_prepare_open,
    ("POST", "/api/prepare/check"): App.post_prepare_check,
    ("POST", "/api/resume-score"): App.post_resume_score,
    ("POST", "/api/cover/keep"): App.post_cover_keep,
    ("GET", "/api/cover"): App.get_cover,
    ("GET", "/api/cover/compare"): App.get_cover_compare,
    ("POST", "/api/cover"): App.post_cover,
    ("POST", "/api/followup"): App.post_followup,
    ("POST", "/api/package"): App.post_package,
    ("POST", "/api/package/remove"): App.post_package_remove,
    **promptweb.ROUTES,  # Settings > Prompts
    **coachweb.ROUTES,  # the Coaching tab's Resume and Profile sections
    **interviewerweb.ROUTES,  # Who's interviewing you, on the Details dialog's rounds
    **prepmanyweb.ROUTES,  # Prepare several, the nightly packets and the notes for tonight
    **slotsweb.ROUTES,  # Suggest times on an application's rounds
    **relinkweb.ROUTES,  # Details: the company's own link for a job that came in by an alert email
}


# Served from jobwatch/static as they are; the PNGs come from the SVGs (scripts/make_icons.py).
APP_FILES = {
    "icon.svg": "image/svg+xml", "icon-192.png": "image/png", "icon-512.png": "image/png",
    "icon-maskable-512.png": "image/png", "apple-touch-icon.png": "image/png",
    "manifest.webmanifest": "application/manifest+json", "icon-dev.svg": "image/svg+xml",
    # the chat window, shared with other apps (copied in from chatdock: static/chatdock/chatdock.json says which)
    "chatdock/chatdock.js": "text/javascript; charset=utf-8", "chatdock/chatdock.css": "text/css; charset=utf-8",
}
# The page's stylesheet and script, in parts (static/page), which index.html links in order at /page/<name>.
PAGE_PARTS = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
PART_NAME = re.compile(r"[a-z0-9-]+\.(?:js|css)")
# Where index.html links a part: each link gets the part's version (?v=), so a browser that kept an older part never
# runs it with a newer page (see page and page_part).
PART_LINK = re.compile(r'(?<=")/page/([a-z0-9-]+\.(?:js|css))(?=")')
# The names a request may give as its Host (see _host_ok): this machine's, the page's own, and the dev page's.
HOSTS = ("127.0.0.1", "localhost", APP_HOST, DEV_HOST)
# The page holds its token: another site may not show it in a frame of its own and steer your clicks there.
PAGE_POLICY = "frame-ancestors 'none'"
# The morning digest page (morning.py) has no script and loads nothing: it may run none, nor be framed.
DIGEST_POLICY = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
# A rehearse page on its own address (see _rehearse_site), which has the mic: only the template's one script runs (it
# carries the nonce, so markup in a card can't add one), it loads nothing but its own data: and the recording's blob:,
# it talks only to its own address, and no other site may frame it.
REHEARSE_POLICY = ("default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src data:; "
                   "media-src data: blob:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                   "frame-ancestors 'none'")


def _stat(path: Path) -> os.stat_result | None:
    try:
        return path.stat()
    except OSError:
        return None


def accepts_gzip(header: str) -> bool:
    """Whether an Accept-Encoding header allows gzip ("gzip, deflate, br" does; "gzip;q=0" and "identity" don't)."""
    for part in header.split(","):
        name, _, params = part.strip().partition(";")
        if name.strip().lower() in ("gzip", "x-gzip"):
            q = re.search(r"q\s*=\s*(\d+(?:\.\d*)?|\.\d+)", params)
            return not q or float(q.group(1)) > 0
    return False


def page_part(name: str) -> tuple[bytes, str, str] | None:
    """A part of the page (static/page/<name>, a .js or .css file): its bytes, its version (the start of its sha256)
    and its content type; None for any other name, so nothing else in the package can be asked for this way."""
    if not PART_NAME.fullmatch(name):
        return None
    part = resources.files("jobwatch").joinpath("static", "page", name)
    if not part.is_file():
        return None
    body = part.read_bytes()
    return body, hashlib.sha256(body).hexdigest()[:16], PAGE_PARTS[Path(name).suffix]


def page(token: str, role: str = "", strip: tuple[str, str] | None = None, demo: bool = False) -> bytes:
    """The page, with its token and role. With `strip` (name, words: see App.strip) it is dressed so it is never taken
    for the live one: "jobwatch (dev)" in the tab, say, an amber icon, and a strip across the top with the name and
    the words (where its data is from, its port). demo: the demo page (App.demo): the page turns its tour on
    (data-demo), and its strip has the Exit demo button."""
    html = resources.files("jobwatch").joinpath("static/index.html").read_text(encoding="utf-8")
    html = html.replace("__JOBWATCH_TOKEN__", token).replace("__JOBWATCH_ROLE__", role)
    # Each part's link names its version: an updated server's page links new addresses, which no browser has
    # cached, so it never runs with a part kept from before (see the /page/ route).
    html = PART_LINK.sub(lambda m: f"{m.group(0)}?v={part[1]}" if (part := page_part(m.group(1))) else m.group(0),
                         html)
    if strip:
        name, words = strip
        html = (html.replace("<title>jobwatch</title>", f"<title>jobwatch ({name.lower()})</title>", 1)
                .replace('<link rel="icon" href="/icon.svg"', '<link rel="icon" href="/icon-dev.svg"', 1)
                .replace('<link rel="icon" href="/icon-192.png" sizes="192x192" type="image/png">\n', "", 1)
                .replace('name="theme-color" content="#5a5cf2"', 'name="theme-color" content="#e8590c"', 1)
                .replace("<html lang=\"en\">", '<html lang="en" data-role="dev">', 1)
                .replace("<body>\n", f'<body>\n<div class="devstrip" role="note"><b>{html_mod.escape(name)}</b><span>'
                         f"{html_mod.escape(words)}</span>"
                         + ('<button type="button" id="exitDemo">Exit demo</button>' if demo else "")
                         + "</div>\n", 1))
    if demo:
        html = html.replace('<html lang="en"', '<html lang="en" data-demo="on"', 1)
    return html.encode()


def make_handler(app: App, token: str, port_ref: list[int]):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"jobwatch/{__version__}"

        def log_message(self, fmt, *args):  # quiet: the terminal shows only errors
            pass

        _started = 0.0  # when _handle began this request (time.monotonic)
        _call: uilog.Call | None = None  # the draft request being logged (see _extension)
        _gone = False  # the caller hung up before the answer was written

        def _send(self, status: int, body: bytes, ctype: str, filename: str | None = None, policy: str = "",
                  cache: str = "no-store"):
            try:
                self._send_now(status, body, ctype, filename, policy, cache)
            except uilog.CLIENT_GONE:  # the caller gave up waiting (the extension does after DRAFT_TIMEOUT_MS)
                self.close_connection = True
                self._gone = True
                if self._call is None:  # a logged draft request says so in its own line
                    uilog.say(f"jobwatch ui: client gone after {time.monotonic() - self._started:.1f} s")

        def _send_now(self, status: int, body: bytes, ctype: str, filename: str | None = None, policy: str = "",
                      cache: str = "no-store"):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            if policy:  # a page of this server's own (see PAGE_POLICY): never inside another site's frame
                self.send_header("Content-Security-Policy", policy)
                self.send_header("X-Frame-Options", "DENY")
            if filename:  # a stored file: named for saving, and sandboxed so it can't script this page's origin
                inline = ctype.startswith(("application/pdf", "image/", "text/plain"))
                self.send_header("Content-Disposition", f"{'inline' if inline else 'attachment'}; "
                                 f"filename*=UTF-8''{quote(filename)}")
                self.send_header("Content-Security-Policy", "sandbox")
            elif (len(body) >= GZIP_MIN and ctype.startswith(GZIP_TYPES)
                  and accepts_gzip(self.headers.get("Accept-Encoding", ""))):
                # The page is 450 KB and Today's list a megabyte: a fifth of that over loopback or a tunnel, for a
                # few milliseconds. Not a stored file (it's sent as it is) nor a ranged video (_send_file).
                body = gzip.compress(body, compresslevel=5)
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self._cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _cors_headers(self):
            """For a /rehearse/ call from an allowed page (see _rehearse): let that page read the answer."""
            if origin := getattr(self, "cors_origin", ""):
                # Header names are case-insensitive: these are written in lower case, as HTTP/2 sends them.
                self.send_header("access-control-allow-origin", origin)
                self.send_header("vary", "origin")

        def _rehearse_origin(self) -> str | None:
            """The origin a /rehearse/ call may come from: none (a program on this computer), "null" (the rehearsal
            page, opened from a file) or this server's own page; None for any other site's page. On the rehearse pages'
            own address (see _rehearse_site): none, or that address only."""
            origin = self.headers.get("origin", "")  # the lookup ignores case
            if self._on_rehearse_host():
                return origin if origin in ("", self._rehearse_address()) else None
            own = {f"http://{h}:{port_ref[0]}" for h in HOSTS}
            return origin if origin in ("", "null") or origin in own else None

        def _rehearse(self, method: str, url):
            """The rehearsal page's mic (rehearse.py). The page is a file, so it can't hold the token: these calls
            only turn a recording into text and count how it sounded, and read nothing that's kept. Another site's
            page can't call them (its origin is refused, and the Host check still stands)."""
            origin = self._rehearse_origin()
            if origin is None:
                return self._json(HTTPStatus.FORBIDDEN, {"error": "only the rehearsal page can call this"})
            self.cors_origin = origin
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_UPLOAD:
                    raise ApiError("that recording is too long (20 MB at most)", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                raw = self.rfile.read(length) if length else b""
                if method == "GET" and url.path == "/rehearse/status":
                    data = app.rehearse_status()
                elif method == "POST" and url.path == "/rehearse/transcribe":
                    name = (parse_qs(url.query).get("name") or ["answer.webm"])[0]
                    data = app.mock_transcribe(raw, self.headers.get("Content-Type", ""), name)
                elif method == "POST" and url.path == "/rehearse/feedback":
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ApiError("send a JSON object")
                    data = app.rehearse_feedback(body)
                else:
                    raise ApiError("not found", HTTPStatus.NOT_FOUND)
                self._json(HTTPStatus.OK, data)
            except ApiError as e:
                self._json(e.status, {"error": str(e)})
            except (ConfigError, ValueError) as e:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            except Exception as e:
                uilog.say(f"jobwatch ui: rehearse: {type(e).__name__}: {e}")
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(e).__name__}: {e}"})

        def _prep_save(self, url):
            """A prep sheet's Edit pill saving (prepedit.py): POST /prep/<secret>/_save. A sheet is sandboxed, so its
            page has no token and an origin of "null"; the secret in its address stands in for the token, as it does
            for reading the sheet. Another site's page is refused by its origin (and the Host check still stands)."""
            origin = self._rehearse_origin()
            if origin is None:
                return self._json(HTTPStatus.FORBIDDEN, {"error": "only a prep sheet can call this"})
            self.cors_origin = origin
            secret, _, name = url.path[len("/prep/"):].partition("/")
            if name != "_save":
                return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > PREP_SAVE_MAX:
                    raise ApiError("that is too much to save at once", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                body = json.loads(self.rfile.read(length) if length else b"{}")
                if not isinstance(body, dict):
                    raise ApiError("send a JSON object")
                self._json(HTTPStatus.OK, app.prep_save(secret, body))
            except ApiError as e:
                self._json(e.status, {"error": str(e)})
            except (ConfigError, ValueError) as e:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            except Exception as e:
                uilog.say(f"jobwatch ui: prep save: {type(e).__name__}: {e}")
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(e).__name__}: {e}"})

        def do_OPTIONS(self):
            """The browser's check before the rehearsal page posts a recording or a prep sheet its edits (a CORS
            preflight): /rehearse/ and /prep/ only."""
            origin = self._rehearse_origin() if self._host_ok() else None
            path = urlparse(self.path).path
            if origin is None or not path.startswith(("/rehearse/", "/prep/")):
                return self._json(HTTPStatus.FORBIDDEN, {"error": "not allowed"})
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("access-control-allow-origin", origin or "*")
            self.send_header("access-control-allow-methods", "GET, POST")
            self.send_header("access-control-allow-headers", "Content-Type")
            self.send_header("access-control-allow-private-network", "true")
            self.send_header("access-control-max-age", "600")
            self.send_header("vary", "origin")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _send_logo(self, body: bytes, ctype: str, cache: str = "private, max-age=86400"):
            """A logo or the app's icon: cached a day by the browser, and sandboxed (an SVG opened on its own can't
            run scripts)."""
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("Content-Security-Policy", "sandbox")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, ctype: str, policy: str = "sandbox", edit=None):
            """A file from disk, whole or the one byte range asked for (a video player seeks with ranges).
            Sandboxed: a page served this way can't run scripts or read this page's origin. edit, when given,
            changes the file's bytes before they're sent."""
            edited = edit(path.read_bytes()) if edit else None
            size, start, end = path.stat().st_size if edited is None else len(edited), 0, None
            if m := re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip()):
                if m.group(1):
                    start, end = int(m.group(1)), int(m.group(2)) if m.group(2) else size - 1
                elif m.group(2):  # the last n bytes
                    start, end = max(0, size - int(m.group(2))), size - 1
                if start >= size or (end is not None and end < start):
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            end = min(size - 1, end if end is not None else size - 1)
            if edited is not None:
                body = edited[start:end + 1]
            else:
                with path.open("rb") as f:
                    f.seek(start)
                    body = f.read(end - start + 1) if size else b""
            self.send_response(HTTPStatus.PARTIAL_CONTENT if m and (m.group(1) or m.group(2)) else HTTPStatus.OK)
            if m and (m.group(1) or m.group(2)):
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Security-Policy", policy)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def _stream(self, info: dict, pieces):
            """A reply as it's written: one JSON object per line ({"info"}, {"text"}..., then {"done", "stats"}
            or {"error"}), each sent as soon as it's ready. The connection closes at the end. stats: the model,
            seconds taken, seconds to the first words, and what the model reports (tokens, speed)."""
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.close_connection = True

            def line(obj):
                self.wfile.write(json.dumps(obj, ensure_ascii=False).encode() + b"\n")
                self.wfile.flush()
            start, first, stats = time.monotonic(), None, {"backend": info.get("backend"), "model": info.get("model")}
            try:
                line({"info": info})
                for piece in pieces:
                    if isinstance(piece, dict):  # what it's waiting for, or what the model reports at the end
                        if "status" in piece:
                            line({"status": piece["status"]})
                        else:
                            stats.update(piece)
                        continue
                    first = first if first is not None else time.monotonic() - start
                    line({"text": piece})
                took = time.monotonic() - start
                stats.update(seconds=round(took, 1), first_seconds=round(first or 0, 1))
                if stats.get("output_tokens") and "tokens_per_sec" not in stats and took > (first or 0):
                    stats["tokens_per_sec"] = round(stats["output_tokens"] / (took - (first or 0)), 1)
                line({"done": True, "stats": stats})
            except (BrokenPipeError, ConnectionResetError):
                pass  # the page stopped the reply or went away
            except Exception as e:
                uilog.say(f"jobwatch ui: chat: {type(e).__name__}: {e}")
                try:
                    line({"error": f"{type(e).__name__}: {e}"})
                except OSError:
                    pass
            finally:
                if hasattr(pieces, "close"):
                    pieces.close()  # stops generating and frees the model for the next question

        def _json(self, status: int, data):
            self._send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _events(self):
            """Server-Sent Events: what the page hears without asking (a rescore's new score, see App.post_rescore),
            for as long as it stays open. A comment every EVENT_PING seconds finds out when the page has gone."""
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.close_connection = True
            q = app.events.subscribe()
            try:
                self.wfile.write(b"retry: 3000\n\n")
                self.wfile.flush()
                while True:
                    try:
                        kind, data = q.get(timeout=EVENT_PING)
                    except queue_mod.Empty:
                        self.wfile.write(b": ping\n\n")
                    else:
                        self.wfile.write(f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
                    self.wfile.flush()
            except OSError:  # the page went away
                pass
            finally:
                app.events.unsubscribe(q)

        def _host_ok(self) -> bool:
            # Blocks DNS rebinding: a page on evil.example resolving to 127.0.0.1 still sends its own Host.
            # APP_HOST and DEV_HOST are as safe: browsers and macOS send every *.localhost name to this machine, never
            # the web.
            return self.headers.get("Host", "") in {f"{h}:{port_ref[0]}" for h in HOSTS}

        def _on_rehearse_host(self) -> bool:
            # Not one of HOSTS: this name answers only _rehearse_site, checked as strictly.
            return self.headers.get("Host", "") == f"{REHEARSE_HOST}:{port_ref[0]}"

        def _rehearse_address(self) -> str:
            return f"http://{REHEARSE_HOST}:{port_ref[0]}"

        def _rehearse_site(self, method: str, url):
            """Everything the rehearse pages' own address answers: a rehearse page jobwatch built, under the prep
            secret as on the page's address, and its mic (/rehearse/). A sheet is sandboxed (no origin, so no mic and
            no storage) to keep its script from the page; this address is an origin of its own, apart from the page's
            (no token, no API, no saving, no other file), and runs only rehearse.py's template, filled again with the
            values read back from the file (rehearse.page_data) and held to its one script by REHEARSE_POLICY."""
            if url.path.startswith("/rehearse/"):
                return self._rehearse(method, url)
            if method == "GET" and url.path.startswith("/prep/"):
                secret, _, name = url.path[len("/prep/"):].partition("/")
                if data := app.rehearse_page(secret, unquote(name)):
                    nonce = secrets.token_urlsafe(18)
                    return self._send(HTTPStatus.OK, rehearse.served(data, self._rehearse_address(), nonce).encode(),
                                      "text/html; charset=utf-8", policy=REHEARSE_POLICY.format(nonce=nonce))
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def _redirect(self, location: str):
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()

        def _handle(self, method: str):
            self._started = time.monotonic()
            if self._on_rehearse_host():
                return self._rehearse_site(method, urlparse(self.path))
            if not self._host_ok():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "unexpected Host"})
            url = urlparse(self.path)
            if method == "GET" and url.path in ("/", "/index.html"):
                return self._send(HTTPStatus.OK, page(token, app.role, app.strip(port_ref[0]), bool(app.demo)),
                                  "text/html; charset=utf-8", policy=PAGE_POLICY)
            if method == "GET" and url.path.startswith("/calendar/") and url.path.endswith(".ics"):
                # A calendar app can't send the token header: the secret in the address stands in for it.
                feed = app.calendar_feed(url.path[len("/calendar/"):-len(".ics")])
                if feed is None:
                    return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return self._send(HTTPStatus.OK, feed, "text/calendar; charset=utf-8")
            if method == "GET" and url.path.startswith("/digest/"):
                # The morning notification's click opens this in a tab, which can't send the token header either.
                digest = app.digest_page(url.path[len("/digest/"):])
                if digest is None:
                    return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return self._send(HTTPStatus.OK, digest, "text/html; charset=utf-8", policy=DIGEST_POLICY)
            if method == "GET" and url.path.startswith("/prep/"):
                # A prep sheet opened in its own tab, or the stylesheet or video beside it: the secret in the
                # address stands in for the token, which a tab can't send.
                secret, _, name = url.path[len("/prep/"):].partition("/")
                found = app.prep_file(secret, unquote(name))
                if found is None:
                    return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                if found[1].startswith("text/html") and app.rehearse_page(secret, unquote(name)):
                    # A rehearse page jobwatch built opens from its own address, where it has the mic and storage
                    # (see _rehearse_site); any other page, or one whose values aren't what jobwatch writes, stays
                    # sandboxed here.
                    return self._redirect(self._rehearse_address() + url.path)
                if found[1].startswith("text/html"):
                    return self._send_file(*found, policy=interviews.SHEET_POLICY, edit=interviews.new_tab_links)
                return self._send_file(*found)
            if method == "POST" and url.path.startswith("/prep/"):
                return self._prep_save(url)
            if method == "GET" and url.path.startswith("/page/"):
                # The page's stylesheet and script parts: no token (a <script src> can't send it; nothing personal in
                # them), under the page's own policy. Kept a year at the version the page asked for, which changes
                # with the file; any other address (no version, or a page from before an update) is never kept.
                part = page_part(url.path[len("/page/"):])
                if part is None:
                    return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                body, version, ctype = part
                kept = (parse_qs(url.query).get("v") or [""])[0] == version
                return self._send(HTTPStatus.OK, body, ctype, policy=PAGE_POLICY,
                                  cache="private, max-age=31536000, immutable" if kept else "no-store")
            if method == "GET" and (ctype := APP_FILES.get(url.path.lstrip("/"))):
                # The page's own icons and manifest, for the tab and for installing it as an app: no token (the
                # browser fetches them on its own), nothing personal in them.
                # The chat window's script and stylesheet are asked again each time: they change with the page.
                return self._send_logo(resources.files("jobwatch").joinpath("static", *url.path[1:].split("/"))
                                       .read_bytes(), ctype,
                                       "no-cache" if url.path.startswith("/chatdock/") else "private, max-age=86400")
            if method == "GET" and url.path.startswith("/logo/"):
                # A company's logo for an <img>, which can't send the token header: the token is in the address.
                tok, _, name = url.path[len("/logo/"):].partition("/")
                if not secrets.compare_digest(tok, token):
                    return self._json(HTTPStatus.FORBIDDEN, {"error": "missing or wrong token; reload the page"})
                found = app.logo(unquote(name))
                if found is None:
                    # 204, not 404: the <img> still fires `error` (the page falls back to initials), but the
                    # browser console doesn't log a red failed request for every company without a logo.
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.send_header("Content-Length", "0")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                return self._send_logo(*found)
            if method == "GET" and url.path == "/events":
                # The page's EventSource can't send the token header: the token is in the address, as for logos.
                if not secrets.compare_digest((parse_qs(url.query).get("t") or [""])[0], token):
                    return self._json(HTTPStatus.FORBIDDEN, {"error": "missing or wrong token; reload the page"})
                return self._events()
            if url.path.startswith("/ext/"):
                return self._extension(method, url)
            if url.path.startswith("/rehearse/"):
                return self._rehearse(method, url)
            if not url.path.startswith("/api/"):
                return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            if not secrets.compare_digest(self.headers.get("X-Jobwatch-Token", ""), token):
                return self._json(HTTPStatus.FORBIDDEN, {"error": "missing or wrong token; reload the page"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_UPLOAD:
                    raise ApiError("that file is too large (20 MB at most)", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                raw = self.rfile.read(length) if length else b""
                q = parse_qs(url.query)
                arg = lambda name: (q.get(name) or [""])[0]  # noqa: E731
                if method == "POST" and url.path == "/api/upload":
                    data = app.upload(arg("kind"), arg("name"), raw)
                elif method == "POST" and url.path == "/api/package/file":
                    data = app.attach(arg("key"), arg("name"), arg("kind"), raw)
                elif method == "GET" and url.path == "/api/package/file":
                    body, ctype, name = app.package_file(arg("key"), arg("name"))
                    return self._send(HTTPStatus.OK, body, ctype, name)
                elif method == "GET" and url.path == "/api/insights/csv":
                    body, name = app.insights_csv(q)
                    return self._send(HTTPStatus.OK, body, "text/csv; charset=utf-8", name)
                elif method == "POST" and url.path == "/api/chat":
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ApiError("send a JSON object")
                    return self._stream(*app.chat(body))
                elif method == "POST" and url.path == "/api/mock/feedback":
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ApiError("send a JSON object")
                    return self._stream(*app.mock_feedback(body))
                elif method == "POST" and url.path == "/api/mock/report":
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ApiError("send a JSON object")
                    return self._stream(*app.mock_report(body))
                elif method == "POST" and url.path == "/api/mock/transcribe":
                    data = app.mock_transcribe(raw, self.headers.get("Content-Type", ""), arg("name"))
                elif method == "POST" and url.path == "/api/watchlist/open":
                    data = app.open_watchlist(self.headers.get("Origin", ""), self.headers.get("Host", ""))
                elif method == "POST" and url.path == "/api/storyfind":
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ApiError("send a JSON object")
                    return self._stream(*app.storyfind_talk(body))
                elif (route := ROUTES.get((method, url.path))) is None:
                    raise ApiError("not found", HTTPStatus.NOT_FOUND)
                elif method == "POST":
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ApiError("send a JSON object")
                    try:
                        data = route(app, body)
                    finally:
                        if url.path != "/api/fetch":  # the check itself is what the kept answers cover
                            app.posts += 1
                else:
                    data = route(app, q)
                self._json(HTTPStatus.OK, data)
                app.first_call.set()
                if url.path in TAB_CALLS:
                    app.first_data.set()
            except ApiError as e:
                self._json(e.status, {"error": str(e), **({"code": e.code} if e.code else {})})
            except KeyError as e:
                self._json(HTTPStatus.NOT_FOUND, {"error": e.args[0]})
            except (ConfigError, ScoringUnavailable, chat.ChatUnavailable, sources.SourceError, ValueError) as e:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            except Exception as e:  # show it in the page rather than hang the request
                at = traceback.extract_tb(e.__traceback__)[-1]  # where it broke, so the log alone can find it
                uilog.say(f"jobwatch ui: {type(e).__name__}: {e} (at {Path(at.filename).name}:{at.lineno}, {at.name})")
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(e).__name__}: {e}"})

        @staticmethod
        def _backend(endpoint: str) -> str:
            try:
                return uilog.backend_for(endpoint, app._cfg())
            except Exception:  # no watchlist or a mistake in it: the line says so rather than not coming
                return "unknown"

        def _extension(self, method: str, url):
            """The browser extension's calls (see chrome-extension/API.md): its own token, kept across restarts, and
            never a web page's request (a page names its own site in the request; the extension's background names
            none, or the extension). The Origin check only keeps web pages out (a browser won't let a page forge
            it); the extension's id isn't pinned, since an unpacked install has an id of its own and any local
            program can send whatever Origin it likes: the token is the gate."""
            origin = self.headers.get("Origin", "")
            if origin and not origin.startswith("chrome-extension://"):
                return self._json(HTTPStatus.FORBIDDEN, {"error": "only the jobwatch extension can call this"})
            if not secrets.compare_digest(self.headers.get("X-Jobwatch-Extension", ""), app.ext_token()):
                return self._json(HTTPStatus.FORBIDDEN, {"error": "missing or wrong token: copy it from jobwatch's "
                                                                  "Settings > Browser extension"})
            # A draft waits on a model, for seconds or minutes: its line says how long, with which backend and how it
            # ended (uilog.py), so a "Drafting..." that failed can be told from one the caller gave up on.
            call = self._call = uilog.Call(url.path) if method == "POST" and url.path in uilog.ENDPOINTS else None
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_UPLOAD:
                    raise ApiError("too large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                raw = self.rfile.read(length) if length else b""
                query = parse_qs(url.query)
                page, company, title = ((query.get(k) or [""])[0] for k in ("url", "company", "title"))
                if method == "GET" and url.path == "/ext/ping":
                    data = app.ext_ping()
                elif method == "GET" and url.path == "/ext/context":
                    data = app.ext_context(page, company, title, (query.get("job") or [""])[0])
                elif method == "GET" and url.path == "/ext/resume":
                    return self._send(HTTPStatus.OK, *app.ext_resume(page, company, title,
                                                                     (query.get("general") or [""])[0] == "1"))
                elif method == "GET" and url.path == "/ext/cert":
                    return self._send(HTTPStatus.OK, *app.ext_cert((query.get("id") or [""])[0]))
                elif method == "GET" and url.path == "/ext/learned":
                    data = app.ext_learned(page, (query.get("key") or [""])[0])
                elif method == "GET" and url.path == "/ext/import-status":
                    data = app.ext_import_status((query.get("run") or [""])[0])
                elif method == "GET" and url.path == "/ext/read-queue":
                    data = app.ext_read_queue(query)
                elif method == "POST" and url.path in ("/ext/draft", "/ext/submitted", "/ext/answers", "/ext/posting",
                                                       "/ext/tailor", "/ext/import-list", "/ext/reply", "/ext/ats",
                                                       "/ext/cover", "/ext/read-report", "/ext/add-applications",
                                                       "/ext/resume-score", "/ext/cover-pdf", "/ext/learn",
                                                       "/ext/interviewer-profile", "/ext/pick", "/ext/learned",
                                                       "/ext/match", "/ext/choose"):
                    body = json.loads(raw or b"{}")
                    if not isinstance(body, dict):
                        raise ApiError("send a JSON object")
                    data = {"/ext/draft": app.ext_draft, "/ext/submitted": app.ext_submitted,
                            "/ext/answers": app.ext_answers,
                            "/ext/posting": app.ext_posting, "/ext/tailor": app.ext_tailor,
                            "/ext/import-list": app.ext_import_list, "/ext/reply": app.ext_reply,
                            "/ext/ats": app.ext_ats, "/ext/cover": app.ext_cover,
                            "/ext/read-report": app.ext_read_report,
                            "/ext/add-applications": app.ext_add_applications,
                            "/ext/resume-score": app.ext_resume_score,
                            "/ext/cover-pdf": app.ext_cover_pdf, "/ext/learn": app.ext_learn,
                            "/ext/pick": app.ext_pick, "/ext/learned": app.ext_learned_act,
                            "/ext/match": app.ext_match, "/ext/choose": app.ext_choose,
                            "/ext/interviewer-profile": lambda b: interviewerweb.ext_profile(app, b)}[url.path](body)
                else:
                    raise ApiError("not found", HTTPStatus.NOT_FOUND)
                if call:
                    call.answered(data)
                self._json(HTTPStatus.OK, data)
            except ApiError as e:
                call and call.failed(e)
                self._json(e.status, {"error": str(e)})
            except KeyError as e:
                call and call.failed(e)
                self._json(HTTPStatus.NOT_FOUND, {"error": e.args[0]})
            except (ConfigError, sources.SourceError, ValueError) as e:
                call and call.failed(e)
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            except Exception as e:
                call and call.failed(e)
                uilog.say(f"jobwatch ui: extension: {type(e).__name__}: {e}")
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(e).__name__}: {e}"})
            finally:
                if call:
                    call.finish(self._backend(url.path), self._gone)

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

    return Handler


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # How many connections wait to be taken. A page opens several at once; socketserver's 5 overflowed on a busy
    # machine, and a request that was reset (the "updates ready" check) never reached the page.
    request_queue_size = 128

    def server_bind(self):
        # HTTPServer looks up the host's full DNS name here, which can take seconds; it isn't needed.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def server_close(self):
        super().server_close()
        if app := getattr(self, "app", None):  # none yet when binding the port failed
            app.stop_background()

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], uilog.CLIENT_GONE):  # a page or the extension went away mid-answer
            uilog.say("jobwatch ui: client gone")
        else:
            super().handle_error(request, client_address)


def serve(config_path: Path, port: int = 8765, open_browser: bool = True, token: str | None = None,
          role: str = "", background: bool = True, note: str = "", band: bool = True) -> ThreadingHTTPServer:
    """Start the server (port 0 picks a free one), and the background work: fit scores, and checking the boards
    on the watchlist's schedule (see Refresher). Call serve_forever() on the result; its `app` is the App.
    role: "prod" or "dev" (see App). Without `background` (the dev page) there is none of that work: only the
    store's indexes are built. band: False leaves off the strip a page that isn't the live one has (see App.strip),
    for public screenshots and recordings only."""
    token = token or secrets.token_urlsafe(24)
    port_ref = [port]
    app = App(config_path, background=background, role=role, note=note)
    app.banded = band
    server = _Server(("127.0.0.1", port), make_handler(app, token, port_ref))
    server.app = app
    port_ref[0] = app.port = server.server_address[1]
    url = f"http://{DEV_HOST if role == 'dev' else APP_HOST}:{port_ref[0]}/"
    try:
        database = f", database: {app._state()}"
    except Exception:  # a watchlist that can't be read: the page itself says what's wrong
        database = ""
    uilog.say(f"jobwatch{' (dev)' if role == 'dev' else ''} is running at {url}  (watchlist: {config_path}{database}). "
              "Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.3, webbrowser.open, (url,)).start()
    if not background:
        threading.Thread(target=app.warm, name="jobwatch-indexes", daemon=True).start()
    else:
        # the Queue's cards wait on this at the first visit: start it now, not after the page's first answers
        threading.Thread(target=app.warm_queue, name="jobwatch-warm-queue", daemon=True).start()
        if STARTUP_WAIT > 0:  # the page first: the rest of the work follows its first answers
            threading.Thread(target=app.start_background, name="jobwatch-startup", daemon=True).start()
        else:
            app.start_background()
    return server
