"""What has been seen, shown, queued, applied to or skipped, how each application is going, and fit scores:
one SQLite file."""

from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from . import (
    actjobs,
    aireading,
    applylimit,
    copymark,
    gapjudge,
    gaptier,
    intermediary,
    interviewerdb,
    lazyfit,
    linkedin,
    modelpay,
    notestore,
    origin,
    passlog,
    rounds,
    scoreread,
    scorestate,
    storyfit,
)
from .contacts import clean_link, clean_person, company_key, link_keys, person_key
from .degrees import unmet_degree
from .models import Job, shown_company
from .notestore import NoteEntries
from .package import POSTING, Package
from .score import resume_family, unjudged
from .sources import SOURCES, candidate_home, detect, posting_ref
from .text import names_one_role, parse_pay, without_site_chrome

# queued: to apply to next. After applying: applied, then screening, interviewing, offer, or it ends: rejected (they
# said no), withdrawn (you ended it) or closed (the company took the posting down: "Closed by company").
STAGES = ("applied", "screening", "interviewing", "offer", "rejected", "withdrawn", "closed")
ENDED = ("rejected", "withdrawn", "closed")
# Over for good: the company said no, or you ended it. Such an application keeps no next step, follow-up day or
# unfinished round. Closed by company is left out: a posting taken down can still be an application with an interview
# ahead.
OVER = ("rejected", "withdrawn")
OPEN = ("applied", "screening", "interviewing")
IN_PROGRESS = tuple(s for s in STAGES if s not in ENDED)
TALKING = tuple(s for s in IN_PROGRESS if s != "applied")  # someone replied: screening, interviewing, offer
# snoozed: wanted, but waiting for the other roles at its company (queued, or an application in progress) to be
# settled. It's queued again then, or after SNOOZE_DAYS (its follow_up day), since many companies never say no
# (wake_snoozed).
STATUSES = ("new", "shown", "queued", *STAGES, "skipped", "snoozed")
SNOOZE_DAYS = 21
VERDICTS = ("use", "skip")  # what can be said of a person to ask for a referral
# What a recruiter said about pay, then what the job is for your career: its role (ROLES) and a few words on why.
COMP_FIELDS = ("base", "bonus", "equity", "signon", "asked", "offered", "note", "role", "career_note",
               "glassdoor",  # a figure typed in by hand, never fetched
               "likelihood")  # the person's own read of the odds of an offer (LIKELIHOODS), never computed
LIKELIHOODS = ("low", "medium", "high")
ROLES = ("product", "customer", "internal")  # builds the company's product; customer-facing engineering; internal tools
# What is known of a company's health, per company: public or private, stage and last round, total raised, revenue
# or growth, headcount trend, recent layoffs, employee rating, a risk note, source links, and the day it was true;
# and the kind of company it is (COMPANY_KINDS), for the career part of the Comps suggestion. lca_page is the address of
# the company's page on h1bgrader.com (pasted by the person: its slug has an id the site makes), for the LCA chip.
HEALTH_FIELDS = ("listing", "stage", "raised", "revenue", "headcount", "layoffs", "rating", "risk", "sources", "as_of",
                 "kind", "lca_page")
NO_AGE = ("kind", "lca_page")  # what a company is and where its page is don't age: changing them leaves as_of alone
LISTINGS = ("public", "private")
# a technology company; consulting; a non-tech business whose IT builds for itself
COMPANY_KINDS = ("tech", "consulting", "enterprise")
MANUAL = "manual"  # the source of applications added by hand (found elsewhere, not on a watched board)
# A note line naming the application form a job's posting opens on another board (formjob.keep): with_req finds it
FORM_NOTE = "Its application form: "
# A post listing several roles in a thread of many companies' posts (HN's Who is hiring) isn't fit-scored (see
# watch.scorable): a score saved for one before that is left out when scores are read (it stays in the file, unused).
# A post for one role is scored, so its score counts. one_role is names_one_role, added to each connection.
_LISTED_TITLE = "COALESCE(json_extract(data, '$.posted_title'), json_extract(data, '$.title'))"  # Job.listed_title
_SCORED = ("key NOT IN (SELECT key FROM jobs WHERE source IN ({}) "
           "AND NOT one_role({}))").format(
    ", ".join(f"'{s.name}'" for s in SOURCES.values() if s.posts) or "''", _LISTED_TITLE)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    key TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    company TEXT NOT NULL,
    data TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    closed TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    status_at TEXT,
    note TEXT,
    applied_at TEXT,
    next_step TEXT,
    follow_up TEXT,
    round TEXT,
    length TEXT,
    via TEXT,
    duplicate_of TEXT,
    alert_url TEXT,
    seen_from TEXT
);
CREATE INDEX IF NOT EXISTS jobs_board ON jobs (source, company);
CREATE TABLE IF NOT EXISTS merged_keys (
    old TEXT PRIMARY KEY,
    new TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scores (
    key TEXT NOT NULL,
    resume TEXT NOT NULL,
    result TEXT NOT NULL,
    scored_at TEXT NOT NULL,
    PRIMARY KEY (key, resume)
);
CREATE TABLE IF NOT EXISTS score_failures (
    key TEXT NOT NULL,
    resume TEXT NOT NULL,
    model TEXT NOT NULL,
    error TEXT NOT NULL,
    failed_at TEXT NOT NULL,
    PRIMARY KEY (key, resume)
);
CREATE TABLE IF NOT EXISTS score_usage (
    day TEXT NOT NULL,
    backend TEXT NOT NULL,
    jobs INTEGER NOT NULL,
    PRIMARY KEY (day, backend)
);
CREATE TABLE IF NOT EXISTS company_usage (
    day TEXT NOT NULL,
    company TEXT NOT NULL,
    jobs INTEGER NOT NULL,
    PRIMARY KEY (day, company)
);
CREATE TABLE IF NOT EXISTS score_skipped (
    day TEXT NOT NULL,
    key TEXT NOT NULL,
    why TEXT NOT NULL,
    by TEXT NOT NULL,
    PRIMARY KEY (day, key)
);
CREATE TABLE IF NOT EXISTS scorer_down (
    scorer TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    since TEXT NOT NULL,
    until TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS score_cost (
    day TEXT NOT NULL,
    backend TEXT NOT NULL,
    model TEXT NOT NULL,
    batch INTEGER NOT NULL,
    jobs INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cache_write_tokens INTEGER NOT NULL,
    cache_read_tokens INTEGER NOT NULL,
    PRIMARY KEY (day, backend, model, batch)
);
CREATE TABLE IF NOT EXISTS credit_spend (
    day TEXT NOT NULL,
    model TEXT NOT NULL,
    jobs INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cache_write_tokens INTEGER NOT NULL,
    cache_read_tokens INTEGER NOT NULL,
    usd REAL NOT NULL,
    PRIMARY KEY (day, model)
);
CREATE TABLE IF NOT EXISTS pay_pages (
    url TEXT PRIMARY KEY,
    body TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    gone INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS fetches (
    at TEXT NOT NULL,
    boards INTEGER NOT NULL,
    jobs INTEGER NOT NULL,
    new INTEGER NOT NULL,
    errors TEXT NOT NULL,
    warnings TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hosted_pages (
    source TEXT NOT NULL,
    board TEXT NOT NULL,
    up INTEGER NOT NULL,
    checked_at TEXT NOT NULL,
    PRIMARY KEY (source, board)
);
CREATE TABLE IF NOT EXISTS unwatched (
    company TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    entry TEXT,
    found_by TEXT,
    found_at TEXT,
    dismissed_at TEXT,
    looked_at TEXT
);
CREATE TABLE IF NOT EXISTS board_checks (
    entry TEXT PRIMARY KEY,
    read_at TEXT,
    seconds REAL NOT NULL DEFAULT 0,
    quiet INTEGER NOT NULL DEFAULT 0,
    told INTEGER NOT NULL DEFAULT 0,
    fail_kind TEXT,
    fail_raw TEXT,
    fail_since TEXT,
    fail_streak INTEGER NOT NULL DEFAULT 0,
    fail_told TEXT,
    history TEXT NOT NULL DEFAULT '',
    paused_at TEXT,
    paused_kind TEXT,
    retried_at TEXT,
    cleared_at TEXT,
    clearance_lost TEXT
);
CREATE TABLE IF NOT EXISTS unwatched_jobs (
    company TEXT NOT NULL,
    key TEXT NOT NULL,
    seen_at TEXT NOT NULL,
    PRIMARY KEY (company, key)
);
CREATE TABLE IF NOT EXISTS backfill_tried (
    key TEXT PRIMARY KEY,
    tried_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS read_tried (
    key TEXT PRIMARY KEY,
    tried_at TEXT NOT NULL,
    outcome TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS list_unplaced (
    key TEXT PRIMARY KEY,
    why TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS repost_judged (
    company TEXT PRIMARY KEY,
    repost INTEGER NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS posting_checked (
    key TEXT PRIMARY KEY,
    checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS posting_open (
    key TEXT PRIMARY KEY,
    seen_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS closed_notices (
    key TEXT PRIMARY KEY,
    closed TEXT NOT NULL,
    found_at TEXT NOT NULL,
    notified_at TEXT,
    dismissed_at TEXT
);
CREATE TABLE IF NOT EXISTS closed_confirmed (
    key TEXT PRIMARY KEY,
    closed TEXT NOT NULL,
    confirmed_at TEXT NOT NULL,
    how TEXT
);
CREATE TABLE IF NOT EXISTS drafts (
    key TEXT NOT NULL,
    inputs TEXT NOT NULL,
    reply TEXT NOT NULL,
    made_at TEXT NOT NULL,
    PRIMARY KEY (key, inputs)
);
CREATE TABLE IF NOT EXISTS morning_digests (
    day TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    items TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS logos (
    company TEXT PRIMARY KEY,
    site TEXT NOT NULL,
    ctype TEXT NOT NULL,
    body BLOB NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS secrets (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS referral_feedback (
    person TEXT PRIMARY KEY,
    verdict TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    set_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS added_people (
    person TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    company TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    reach TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile_links (
    company_key TEXT NOT NULL,
    name_key TEXT NOT NULL,
    name TEXT NOT NULL,
    company TEXT NOT NULL,
    url TEXT NOT NULL,
    set_at TEXT NOT NULL,
    PRIMARY KEY (company_key, name_key)
);
CREATE TABLE IF NOT EXISTS comps (
    key TEXT PRIMARY KEY,
    base TEXT,
    bonus TEXT,
    equity TEXT,
    signon TEXT,
    asked TEXT,
    offered TEXT,
    note TEXT,
    role TEXT,
    career_note TEXT,
    glassdoor TEXT,
    likelihood TEXT,
    set_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS company_health (
    company TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    listing TEXT,
    stage TEXT,
    raised TEXT,
    revenue TEXT,
    headcount TEXT,
    layoffs TEXT,
    rating TEXT,
    risk TEXT,
    sources TEXT,
    as_of TEXT,
    kind TEXT,
    lca_page TEXT,
    set_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity (
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    ok INTEGER NOT NULL,
    detail TEXT NOT NULL,
    by TEXT NOT NULL,
    notable INTEGER NOT NULL DEFAULT 0,
    job_keys TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS note_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    note TEXT NOT NULL,
    replaced_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS note_history_key ON note_history (key);
CREATE TABLE IF NOT EXISTS status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    status TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS status_history_key ON status_history (key);
CREATE TABLE IF NOT EXISTS interview_rounds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'scheduled',
    day TEXT,
    time TEXT NOT NULL DEFAULT '',
    length INTEGER,
    who TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT '',
    outcome TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'you',
    final INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS interview_rounds_key ON interview_rounds (key);
CREATE TABLE IF NOT EXISTS round_declined (
    key TEXT NOT NULL,
    day TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT '',
    why TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (key, day, kind)
);
CREATE TABLE IF NOT EXISTS story_evidence (
    key TEXT PRIMARY KEY,
    result TEXT NOT NULL,
    checked_at TEXT NOT NULL
);
-- A job's place as you set it by hand (`jobwatch place`): its places as JSON and its remote flag, NULL where you
-- didn't say. The triggers put them back after any write of the job, so they hold against a copy read before the
-- correction and against a process still running an older jobwatch, which knows nothing of this table.
CREATE TABLE IF NOT EXISTS place_by_hand (
    key TEXT PRIMARY KEY,
    locations TEXT,
    remote INTEGER,
    set_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS place_by_hand_locations AFTER UPDATE OF data ON jobs
WHEN EXISTS (SELECT 1 FROM place_by_hand p WHERE p.key = NEW.key AND p.locations IS NOT NULL
             AND json_extract(NEW.data, '$.locations') IS NOT json(p.locations))
BEGIN
    UPDATE jobs SET data = json_set(data, '$.locations',
                                    json((SELECT locations FROM place_by_hand WHERE key = NEW.key)))
    WHERE key = NEW.key;
END;
CREATE TRIGGER IF NOT EXISTS place_by_hand_remote AFTER UPDATE OF data ON jobs
WHEN EXISTS (SELECT 1 FROM place_by_hand p WHERE p.key = NEW.key AND p.remote IS NOT NULL
             AND json_extract(NEW.data, '$.remote') IS NOT p.remote)
BEGIN
    UPDATE jobs SET data = json_set(data, '$.remote', json((SELECT CASE remote WHEN 1 THEN 'true' ELSE 'false' END
                                                          FROM place_by_hand WHERE key = NEW.key)))
    WHERE key = NEW.key;
END;
CREATE TRIGGER IF NOT EXISTS place_by_hand_gone AFTER DELETE ON jobs
BEGIN
    DELETE FROM place_by_hand WHERE key = OLD.key;
END;
-- A job flagged for a must-have you'd answer No to (knockout.py) that you chose to keep in the picks anyway: it stays
-- kept whatever the posting or your files say later, until you take it back.
CREATE TABLE IF NOT EXISTS knockout_kept (
    key TEXT PRIMARY KEY,
    kept_at TEXT NOT NULL
);
-- What jobwatch remembers about itself, each under a name, as JSON: are_cloud_model_credits_available
-- (cloudcredits.py).
CREATE TABLE IF NOT EXISTS flags (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""
FETCHES_KEPT = 200  # the checks for new jobs remembered (when, and what they found)
ACTIVITY_KEPT = 1000  # the things done in the background remembered, of each kind (see Store.log)
BUSY = 30  # seconds to wait for another thread or process writing the state file, instead of "database is locked"


def slimmed(data: dict) -> dict:
    """A job's stored data without its heavy parts (the posting's text, the boards an HN post links to): what is
    left still names and links the job, and lets a fetch see it as already seen."""
    return {**data, "description": "", "boards": []}


def _name_words(text: str | None) -> list[str]:
    """A company's name as its words of letters and digits, in lower case; "&" and the word "and" are left out."""
    return re.findall(r"[^\W_]+", re.sub(r"&|\band\b", " ", (text or "").lower()))


def _letters(text: str | None) -> str:
    """A company's name with only its letters and digits, in lower case, to match it however it's punctuated.
    "&" and the word "and" are left out, so "Pied & Piper", "Pied and Piper" and "Pied Piper" read the same."""
    return "".join(_name_words(text))


# A job's record carries closed_confirmed: 1 when its closed mark was seen again by a later check (the second look
# a closed posting needs before it counts as closed: see closed_notices), else 0: the mark alone is still 'checking'.
# and has_rounds: 1 when any interview round is stored for it (a recruiter call or later round, held or booked), else 0:
# an application still at applied with none is cold (quiet.uncontacted).
_ROW = ("SELECT *, EXISTS (SELECT 1 FROM closed_confirmed c WHERE c.key=jobs.key AND c.closed=jobs.closed) "
        "AS closed_confirmed, EXISTS (SELECT 1 FROM interview_rounds r WHERE r.key=jobs.key) AS has_rounds FROM jobs")
ITER_CHUNK = 500  # jobs read per query by Store.iter_jobs: the posting text held at once is this many jobs'
_ROW_ID = _ROW.replace("SELECT *,", "SELECT rowid AS rid, *,", 1)  # the same, with when it was recorded (the order)

def closed_state(rec: dict) -> str | None:
    """What a job's record says about its posting: 'closed' (the mark was confirmed by a second look), 'checking'
    (marked once, not yet confirmed: shown amber, not as closed) or None (open)."""
    return None if not rec.get("closed") else "closed" if rec.get("closed_confirmed") else "checking"


CONFIRM_AFTER = timedelta(hours=6)  # a closed mark is confirmed by a look at least this long after it was made
# How a closed mark was confirmed (closed_confirmed.how), as a job's line says it: its page said so on a second look,
# its board's listing still left it out on a later read, or its page could not be read for SETTLE_DAYS after the
# listing left it out (watch.check_postings settles it: a mark is never 'checking' for good).
CLOSED_HOW = {"page": "its page says so", "listing": "gone from its board's listing",
              "unreachable": "listing gone, page unreachable"}


# Columns added after the first release, and how to fill them in an older state file.
_ADDED = {"applied_at": "UPDATE jobs SET applied_at=substr(status_at, 1, 10) WHERE status='applied'",
          "next_step": None, "follow_up": None, "round": None, "length": None, "via": None,  # round, length: rounds.py
          "duplicate_of": None,
          "slim": None,  # '1': the posting's text was dropped to save space (prune.py), and a fetch keeps it dropped
          "alert_url": None,  # the LinkedIn or Indeed link a job came in by, once its link is the company's own posting
          "seen_from": None}  # every way the job was seen, when its record can't say them by itself (origin.py)


# The columns a state file from before failures were classified (failures.py) lacks in board_checks
_BOARD_CHECK_COLUMNS = (("board_checks", "fail_kind", "TEXT"), ("board_checks", "fail_raw", "TEXT"),
                        ("board_checks", "fail_since", "TEXT"),
                        ("board_checks", "fail_streak", "INTEGER NOT NULL DEFAULT 0"),
                        ("board_checks", "fail_told", "TEXT"), ("board_checks", "history", "TEXT NOT NULL DEFAULT ''"),
                        ("board_checks", "paused_at", "TEXT"), ("board_checks", "paused_kind", "TEXT"),
                        ("board_checks", "retried_at", "TEXT"),
                        # a bot check passed in a browser window (challenge.py), and when that stopped working
                        ("board_checks", "cleared_at", "TEXT"), ("board_checks", "clearance_lost", "TEXT"))
# Columns added to the other tables after they were first made (a state file from before lacks them), in the order they
# were added: (table, column, how it is declared). A column put in a CREATE TABLE of _SCHEMA (or scorestate.SCHEMA)
# after its table first shipped needs a line here, or `CREATE TABLE IF NOT EXISTS` leaves an older file without it
# (tests/test_store_migrations.py fails until it has one). jobs' own are _ADDED, activity.job_keys is added by hand.
_LATER_COLUMNS = (("pay_pages", "gone", "INTEGER NOT NULL DEFAULT 0"),
                  ("activity", "notable", "INTEGER NOT NULL DEFAULT 0"),
                  ("comps", "role", "TEXT"), ("comps", "career_note", "TEXT"), ("comps", "glassdoor", "TEXT"),
                  ("comps", "likelihood", "TEXT"),
                  ("company_health", "kind", "TEXT"), ("company_health", "lca_page", "TEXT"),
                  ("unwatched", "looked_at", "TEXT"), *_BOARD_CHECK_COLUMNS,
                  ("morning_digests", "total", "INTEGER NOT NULL DEFAULT 0"),
                  ("closed_confirmed", "how", "TEXT"),
                  ("interview_rounds", "final", "INTEGER NOT NULL DEFAULT 0"))  # the last round of the process
# What fills such a column in the rows already there (the default fits the others)
_LATER_BACKFILLS = {("morning_digests", "total"): "UPDATE morning_digests SET total=json_array_length(items)"}
# Every table, index and trigger a state file has, each made by name `IF NOT EXISTS`: a file holding all of them (and
# every later column) needs no change, so opening it takes no write lock.
_FULL_SCHEMA = _SCHEMA + scorestate.SCHEMA + notestore.SCHEMA + interviewerdb.SCHEMA + passlog.SCHEMA \
    + applylimit.SCHEMA
_SCHEMA_NAMES = frozenset(re.findall(r"CREATE (?:TABLE|INDEX|TRIGGER) IF NOT EXISTS (\w+)", _FULL_SCHEMA))
HISTORY_KEPT = 10  # how many checks of a board's outcomes are remembered (the page shows the last 5)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")  # orders actions within a second


# A role that first shows up on a board listing every role, already read before, dated more than this many days back,
# was reposted: it is new there, so it counts as posted that day. Not on a searched board (see `searched`).
REPOST_DAYS = 14


def searched(source: str) -> bool:
    """A source read by its own fetch (Source.search), not as one list of every role: an old role new to the store
    there may only now match the search, so its date is the board's, or unknown, and never the day it was read."""
    return bool((s := SOURCES.get(source)) and s.search)


def day(value: str | date | None, today: date | None = None) -> str | None:
    """A calendar day as YYYY-MM-DD, from "2026-10-05", "today", "tomorrow", "yesterday", "+7" (days from today)
    or "-7" (days ago). Empty or "none" means none."""
    if value is None or isinstance(value, date):
        return value.isoformat() if value else None
    v, today = value.strip().lower(), today or date.today()
    if not v or v == "none":
        return None
    if v in ("today", "tomorrow", "yesterday"):
        return (today + timedelta(days={"today": 0, "tomorrow": 1, "yesterday": -1}[v])).isoformat()
    if m := re.fullmatch(r"([+-])(\d+)d?", v):
        return (today + timedelta(days=int(m.group(2)) * (1 if m.group(1) == "+" else -1))).isoformat()
    try:
        return date.fromisoformat(v).isoformat()
    except ValueError:
        raise ValueError(f"{value!r} isn't a date: use YYYY-MM-DD, today, tomorrow, yesterday, +N or -N "
                         "days") from None


def day_start(d: date) -> str:
    """The start of a local calendar day as the store's UTC timestamps write it, to compare them with."""
    return datetime.combine(d, datetime.min.time()).astimezone().astimezone(UTC).isoformat(
        timespec="microseconds")


# A requisition id: R0123456, REQ-4711, JR12345, WD00104836, Job 20769 (at least four digits).
_REQ = re.compile(r"(?<![a-z0-9])((?:req|jr|wd|job|r)?[-_ #]?\d{4,}(?:-\d{1,2})?)(?![a-z0-9])", re.I)


def _same_req(req: str, posting_id: str) -> bool:
    """Does a requisition id from a title name this posting? Letters and separators aside the numbers must match;
    a posting's copy suffix (R0123456-1) still counts."""
    a, b = re.sub(r"\D", "", req.split("-")[0] if re.search(r"\d-\d{1,2}$", req) else req), posting_id
    b = re.sub(r"-\d{1,2}$", "", b)
    return bool(a) and a == re.sub(r"\D", "", b) and len(re.sub(r"[^A-Za-z]", "", b)) <= 3


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "job"


# A job's link opens in the browser, from the page, the digest and the extension: never a script or a local file.
_NOT_WEB = re.compile(r"(?:javascript|vbscript|data|file|blob):", re.I)


def _web_link(url: str) -> str:
    """The link as given, stripped; ValueError for one that isn't a web page's address. "java\\nscript:" counts too."""
    url = url.strip()
    if _NOT_WEB.match(re.sub(r"[\x00-\x20\x7f]+", "", url)):
        raise ValueError("a job's link must be a web address (https://...)")
    return url


class Scores(Mapping):
    """Fit scores by job key, kept as the stored JSON text and read when a key is asked for: a list of a hundred
    thousand jobs asks for a few hundred, and parsed they'd take several times the text's size in memory.

    Each job's newest score, whatever resume made it. One made under an older resume than `resume` (and not kept as
    the baseline), or marked stale, reads as stale (see scorestate.flag); it is a score all the same."""

    def __init__(self, raw: dict[str, tuple[str, str]] | None = None, education: tuple = (), resume: str = "",
                 kept: dict[str, str] | None = None, marks: dict[str, tuple[str, str]] | None = None,
                 evidence: dict[str, str] | None = None, story_fit: bool = False, gap_rules: tuple = (),
                 gap_judged: dict[str, bool] | None = None):
        self._raw = raw or {}  # key -> (result JSON, the resume id it was made under)
        self._education = education  # degrees.reconcile's: met degree requirements leave the gaps
        self._gap_rules = gap_rules  # gaptier.annotate's: the guardrails that make a gap hard
        self._gap_judged = gap_judged or {}  # gapjudge.load's: what a model said of a tripping gap
        self._current = resume_family(resume) if resume else ""
        self._kept, self._marks = kept or {}, marks or {}
        self._evidence, self._story_fit = evidence or {}, story_fit  # storyfit.annotate's: key -> evidence JSON

    def __getitem__(self, key: str) -> dict:
        text, rid = self._raw[key]
        fit = scorestate.flag(gaptier.annotate(scoreread.as_read(json.loads(text), self._education), self._gap_rules,
                                               self._gap_judged), rid,
                              self._current, self._kept, self._marks.get(key))
        ev = self._evidence.get(key)
        return storyfit.annotate(fit, json.loads(ev), self._story_fit) if ev else fit

    def for_min_fit(self, key: str) -> dict | None:
        """What the filters' fit minimum reads of a job's fit (filters.rejection): its score, and the story score
        where there is one. The stored number is changed by the reads above only where a quote check downgraded a
        verdict (quotedrop.py) or a degree you hold was one unmet (degrees.py), so otherwise it is all there is
        without story evidence, and it costs a JSON parse where the whole read costs about a millisecond; a job with
        evidence or one of those gets the full read. None for a job with no score, as get() gives. The score's stored
        reading of the posting (aireading.py) comes along: the JSON is parsed for the score anyway."""
        if key not in self._raw:
            return None
        if self._evidence.get(key) or "; downgraded " in self._raw[key][0]:
            return self[key]
        data = json.loads(self._raw[key][0])
        if unmet_degree(data, self._education):
            return self[key]
        return {"score": data.get("score"), "reading": data.get("reading")}

    def lazy_min_fit(self, key: str) -> Mapping | None:
        """for_min_fit, read only when a filter asks (lazyfit.py); None for a job with no score."""
        return lazyfit.LazyFit(lambda: self.for_min_fit(key)) if key in self._raw else None

    def __iter__(self):
        return iter(self._raw)

    def __len__(self) -> int:
        return len(self._raw)


def _posting(data: str) -> Job:
    """A stored job as its board posts it: a title the person gave it (Job.posted_title) set aside."""
    job = Job.from_dict(json.loads(data))
    job.retitle("")
    return job


class KnownJobs(Mapping):
    """A board's stored jobs by key, each read from the database when asked for, as the board posts it (under the
    posting's title: a read of the board hands these back to Store.sync). A board's reads run in worker threads, so
    each thread reads through a connection of its own. folded: keys merged into another entry (Store.folded), each
    read as that entry under its own key, so the board's read doesn't fetch the role again."""

    def __init__(self, path: Path, keys: set[str], board: tuple[str, str] = ("", ""), folded: dict | None = None):
        self._path, self._keys, self._board, self._local = path, keys | set(folded or ()), board, threading.local()
        self._folded = folded or {}

    def values(self):
        """Each job, one at a time, in one query (not a read per key)."""
        for row in self._db().execute("SELECT data FROM jobs WHERE source=? AND company=?", self._board):
            yield _posting(row[0])

    def _db(self) -> sqlite3.Connection:
        if (db := getattr(self._local, "db", None)) is None:
            db = self._local.db = sqlite3.connect(self._path, timeout=BUSY)
        return db

    def __getitem__(self, key: str) -> Job:
        if key not in self._keys:
            raise KeyError(key)
        row = self._db().execute("SELECT data FROM jobs WHERE key=?", (self._folded.get(key, key),)).fetchone()
        if not row:
            raise KeyError(key)
        job = _posting(row[0])
        if key in self._folded:
            job.source, job.company, job.id = key.split(":", 2)
        return job

    def __contains__(self, key) -> bool:
        return key in self._keys

    def __iter__(self):
        return iter(self._keys)

    def __len__(self) -> int:
        return len(self._keys)


# Set by the dev page (`jobwatch dev`, see devmode.py) to the real store's folder: a dev process opens no store in it,
# whatever its watchlist says, so a test on dev can't change the real data.
PROD_STATE_ENV = "JOBWATCH_PROD_STATE"


def refuse_prod_state(path: Path):
    """Raise when this process is a dev page and `path` is in the real store's folder (PROD_STATE_ENV)."""
    if not (prod := os.environ.get(PROD_STATE_ENV)):
        return
    if Path(path).expanduser().resolve().is_relative_to(Path(prod).expanduser().resolve()):
        raise ValueError(f"this is the dev page: it never opens the real store ({path}); `jobwatch dev --refresh-data` "
                         "copies it instead")


class Store(NoteEntries):
    def __init__(self, path: Path | str, read_only: bool = False, education: tuple = (), story_fit: bool = False,
                 gap_rules: tuple = ()):
        """read_only opens an existing state file without changing it, not even to add a newer version's columns
        (`jobwatch dupes` reads with it). education: the profile's degrees (Config.education): a fit score read
        back has the degree requirements they meet taken out of its gaps (degrees.reconcile). story_fit
        (display.story_fit): a fit score read back with story evidence also carries the score with your stories,
        which the fit minimum compares (storyfit.annotate); without it the evidence is shown, never counted.
        gap_rules (Config.gap_rules): the guardrails that make a gap read back as a hard one (gaptier.annotate)."""
        path = Path(path).expanduser()
        refuse_prod_state(path)
        self.path = path
        self.education = education
        self.story_fit = story_fit
        self.gap_rules = gap_rules  # the profile's guardrails: a gap that trips one is a hard gap (gaptier.py)
        self.packages = path.parent / "packages"  # what was sent with each application (see package.py)
        self._titles: dict[str, str | None] = {}  # titles() remembers what it resolved, until a job is written
        if read_only:
            self.db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
            self.db.row_factory = sqlite3.Row
            self.db.create_function("one_role", 1, names_one_role, deterministic=True)
            if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='closed_confirmed'").fetchone():
                # an older file has no confirmations: an empty temp table (the file itself isn't touched) makes
                # every closed mark 'checking' for the _ROW queries
                self.db.execute(
                    "CREATE TEMP TABLE closed_confirmed (key TEXT, closed TEXT, confirmed_at TEXT, how TEXT)")
            if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='interview_rounds'").fetchone():
                self.db.execute("CREATE TEMP TABLE interview_rounds (key TEXT)")  # none recorded: has_rounds is 0
            if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='round_declined'").fetchone():
                self.db.execute("CREATE TEMP TABLE round_declined (key TEXT, day TEXT, kind TEXT, why TEXT)")
            if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='merged_keys'").fetchone():
                self.db.execute("CREATE TEMP TABLE merged_keys (old TEXT, new TEXT, at TEXT)")  # none merged
            copymark.register(path, self.db)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=BUSY)
        self.db.row_factory = sqlite3.Row
        self.db.create_function("one_role", 1, names_one_role, deterministic=True)
        # Write-ahead logging: a long read (the page drawing Today) and a write (a score, a logo) don't wait on
        # each other. Kept in the file, so this only changes it the first time.
        try:
            if self.db.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
                self.db.execute("PRAGMA journal_mode=WAL")
        except sqlite3.OperationalError:  # another connection is switching it, or using it: a later open will
            pass
        copymark.register(path, self.db)  # a copy made by jobwatch's helpers: nothing may be shown from this process
        activity_keyless = False
        if not self._schema_current():
            activity_keyless = self._migrate()
        if activity_keyless:  # rows from before they kept their jobs: the ones they name, when one job matches
            try:
                actjobs.backfill(self.db)
            except Exception as e:  # a link missing from an old row is no reason to stop
                print(f"jobwatch: activity rows not linked to their jobs: {type(e).__name__}: {e}", file=sys.stderr)

        if self.db.execute("PRAGMA user_version").fetchone()[0] < 1:  # jobs from before pay kept its rate
            try:
                self.backfill_pay_per()
                self.db.execute("PRAGMA user_version=1")
            except Exception as e:  # a rate left unlabelled on an old job is no reason to stop
                print(f"jobwatch: hourly pay not labelled on older jobs: {type(e).__name__}: {e}", file=sys.stderr)
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 2:  # from before status changes were kept
            try:
                self.seed_status_history()
                self.db.execute("PRAGMA user_version=2")
            except Exception as e:  # history missing for an old application is no reason to stop
                print(f"jobwatch: status history not started: {type(e).__name__}: {e}", file=sys.stderr)
        if self.db.execute("PRAGMA user_version").fetchone()[0] == 2:  # from before a guessed board's owner was read
            try:
                self.forget_guessed_boards("recruitee")
                self.db.execute("PRAGMA user_version=3")
            except Exception as e:  # a wrong suggestion left standing is no reason to stop
                print(f"jobwatch: guessed boards not forgotten: {type(e).__name__}: {e}", file=sys.stderr)
        if self.db.execute("PRAGMA user_version").fetchone()[0] < notestore.NOTES_VERSION:  # notes were one text
            try:
                self.migrate_notes()
            except Exception as e:  # the notes stay as text, which every reader still reads; the next open tries again
                print(f"jobwatch: notes not split into entries yet: {type(e).__name__}: {e}", file=sys.stderr)
        if not self.flag("intermediaries_named"):  # jobs kept under the intermediary that posted them
            try:
                self.name_employers()
                self.set_flag("intermediaries_named", 1)
            except Exception as e:  # a job left under its poster's name is no reason to stop
                print(f"jobwatch: employers not named on older jobs: {type(e).__name__}: {e}", file=sys.stderr)

    def name_employers(self) -> int:
        """Name the employer of every job added by hand or from an alert whose posting says an intermediary put it
        up (intermediary.py). Returns how many were."""
        rows = self.db.execute("SELECT key FROM jobs WHERE source=? AND (instr(data, 'ollaborating with') OR "
                               "instr(data, 'artnering with') OR instr(data, 'artnered with'))", (MANUAL,)).fetchall()
        return sum(self.name_employer(r["key"]) for r in rows)

    def agencies(self) -> list[str]:
        """The firms tracked jobs came through (Job.agency), each once."""
        return [r[0] for r in self.db.execute("SELECT DISTINCT json_extract(data, '$.agency') AS agency FROM jobs "
                                              "WHERE agency <> ''")]

    def name_employer(self, key: str, fit: dict | None = None) -> bool:
        """intermediary.name_employer on a stored job, with a note saying so; True when the job changed."""
        job, rec = self.find(key)
        if intermediary.CLEARED in (rec.get("note") or "") or not intermediary.name_employer(job, fit):
            return False
        self.update(job, titles=True)
        self.add_note(job.key, intermediary.note(job))
        return True

    def _columns(self, table: str) -> set[str]:
        return {r["name"] for r in self.db.execute(f"PRAGMA table_info({table})")}

    def _schema_current(self) -> bool:
        """Whether the file already has every table, index, trigger and later column: then opening it only reads."""
        if not _SCHEMA_NAMES <= {r["name"] for r in self.db.execute("SELECT name FROM sqlite_master")}:
            return False
        return (set(_ADDED) <= self._columns("jobs") and "job_keys" in self._columns("activity")
                and all(column in self._columns(table) for table, column, _ in _LATER_COLUMNS))

    def _migrate(self) -> bool:
        """Make the tables a new file lacks and add an older one's columns, in one write transaction: the page's
        threads and a command can open the same file at once, and DDL from two connections interleaved fails with
        "database schema has changed" (CI, 12/19). BEGIN IMMEDIATE takes the write lock before the schema is read, so
        the second opener waits (BUSY), then finds everything made. Returns whether activity rows lacked their jobs."""
        older = not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='unwatched_jobs'").fetchone()
        with self.db:  # (executescript leaves the transaction open; the block commits it, or rolls it back)
            self.db.executescript("BEGIN IMMEDIATE;\n" + _FULL_SCHEMA)
            have = self._columns("jobs")
            for column, backfill in _ADDED.items():
                if column not in have:
                    self.db.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")
                    if backfill:
                        self.db.execute(backfill)
            activity_keyless = "job_keys" not in self._columns("activity")
            if activity_keyless:
                self.db.execute("ALTER TABLE activity ADD COLUMN job_keys TEXT NOT NULL DEFAULT '[]'")
            for table, column, kind in _LATER_COLUMNS:
                if column not in self._columns(table):
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
                    if (table, column) in _LATER_BACKFILLS:
                        self.db.execute(_LATER_BACKFILLS[table, column])
            if older:  # a state file from before suggestions: what alerts and `add` brought in so far counts
                self._backfill_unwatched()
        return activity_keyless

    def forget_guessed_boards(self, source: str) -> int:
        """Forget the boards of one source that were only found under a company's name, so each is looked for again
        (a lookup now leaves out a board that names another owner: sources.another_companys). Returns how many."""
        with self.db:
            return self.db.execute("UPDATE unwatched SET entry=NULL, found_by=NULL, found_at=NULL, looked_at=NULL "
                                   "WHERE found_by='name' AND entry LIKE ?", (f"{source}:%",)).rowcount

    def seed_status_history(self) -> int:
        """Start each application's status history with the stage it is at and the day it got there (status_at), the
        one fact an older state file has. Earlier stages were never kept, so none are made up. Returns how many."""
        with self.db:
            cur = self.db.execute(
                f"INSERT INTO status_history (key, status, at) SELECT key, status, status_at FROM jobs WHERE status IN "
                f"({','.join('?' * len(STAGES))}) AND status_at IS NOT NULL AND key NOT IN "
                "(SELECT key FROM status_history)", STAGES)
        return cur.rowcount

    def _record_status(self, key: str, status: str, at: str):
        """Keep a status change in the job's history, unless the status is the one it was already at."""
        last = self.db.execute("SELECT status FROM status_history WHERE key=? ORDER BY id DESC LIMIT 1",
                               (key,)).fetchone()
        if not last or last["status"] != status:
            self.db.execute("INSERT INTO status_history (key, status, at) VALUES (?, ?, ?)", (key, status, at))

    def status_history(self, keys: list[str] | None = None) -> dict[str, list[dict]]:
        """The statuses each job went through, oldest first, by job key (all jobs when `keys` is None): status and
        at (when it was set). Only changes from the day history was started on are here, plus the stage each
        application was at then."""
        out: dict[str, list[dict]] = {}
        where, args = ("", ()) if keys is None else (f" WHERE key IN ({','.join('?' * len(keys))})", tuple(keys))
        try:
            for r in self.db.execute(f"SELECT key, status, at FROM status_history{where} ORDER BY id", args):
                out.setdefault(r["key"], []).append({"status": r["status"], "at": r["at"]})
        except sqlite3.OperationalError as e:  # a file opened read-only that an older jobwatch made
            if "no such table" not in str(e):
                raise
        return out

    def backfill_pay_per(self) -> int:
        """Mark the jobs whose posted pay was an hourly wage worked out as a year's, from before a job kept the rate
        (so the page said "$83K–$166K" for "$40 - $80 per hour"): the ones whose text still gives that wage.
        Returns how many were marked. A board's job gets its rate again from the board at its next fetch."""
        n = 0
        rows = self.db.execute("SELECT key, data FROM jobs WHERE data LIKE '%\"salary_min\": %' "
                               "AND data NOT LIKE '%\"salary_min\": null%'").fetchall()
        with self.db:
            for r in rows:
                job = Job.from_dict(json.loads(r["data"]))
                found = parse_pay(job.description) if job.description and not job.pay_per else None
                if found and found[2] and found[:2] == (job.salary_min, job.salary_max or job.salary_min):
                    job.pay_per = found[2]
                    self.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))
                    n += 1
        return n

    def close(self):
        self.db.close()

    # Indexes that only make reads quicker. A posting's text sits in `data`, before status in each row, so without
    # one a lookup by status reads every posting's text: ten seconds and more on a store with years of postings,
    # for each of the queue, the snoozed list, the counts and the application list. Building one takes that same
    # pass, once, so it isn't in _SCHEMA (every open runs that): the page makes it after its first answer
    # (App.warm) and `jobwatch timing` shows what it saves.
    INDEXES = (("jobs_status", "jobs (status, first_seen)"),)

    def ensure_indexes(self) -> list[str]:
        """Builds the INDEXES this store lacks (nothing, quickly, when it has them): the names it built."""
        have = {r["name"] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        built = []
        for name, on in self.INDEXES:
            if name not in have:
                with self.db:
                    self.db.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {on}")
                built.append(name)
        return built

    def stamp(self) -> tuple:
        """What changes whenever anything is written to the state file, by this process or another one, and
        nothing else: a cheap stamp (three stat calls and a 24-byte read) to key remembered work on, so it's
        used again until a write. It is the file's and the write-ahead log's size and time, and the commit
        counter in the log's index (SQLite bumps that on every commit, so two writes in one clock tick still
        differ). An empty log has no time: SQLite makes a new one each time the first connection opens, which
        isn't a write."""
        out = []
        for suffix in ("", "-wal"):
            try:
                st = Path(f"{self.path}{suffix}").stat()
                out += [st.st_mtime_ns if st.st_size or not suffix else None, st.st_size]
            except OSError:
                out += [None, 0]
        try:
            with open(f"{self.path}-shm", "rb") as f:
                out.append(f.read(24))
        except OSError:
            out.append(None)
        return tuple(out)

    def data_version(self) -> int:
        """SQLite's count of commits made by OTHER connections (this process's others too) since this one began:
        it doesn't move for this connection's own writes. Read before and after a write of its own, equal means
        nothing else was written meanwhile (see jobpass.set_status)."""
        return self.db.execute("PRAGMA data_version").fetchone()[0]

    def rowids(self, keys: list[str]) -> dict[str, int]:
        """{key: its place in the table (the order jobs were recorded in)} for the jobs that exist."""
        out = {}
        for i in range(0, len(keys), 500):  # SQLite's limit on query variables
            chunk = keys[i:i + 500]
            out.update(self.db.execute(
                f"SELECT key, rowid FROM jobs WHERE key IN ({','.join('?' * len(chunk))})", chunk).fetchall())
        return out

    def pass_mark(self) -> int | None:
        """Where the log of jobs whose filter verdict may have changed stands (passlog.py); None: this file has none."""
        return passlog.mark(self.db)

    def pass_changes(self, seen: int, now: int) -> set[str] | None:
        """The keys of the jobs whose verdict may have changed between two marks, None when too many or unknown."""
        return passlog.since(self.db, seen, now)

    def catalog_stamp(self) -> tuple:
        """What changes when a job comes in, goes, or is read again by a check of its board (its title, places and
        company are only ever written then), and not when a score, a status or a note is written: how many jobs
        there are and the newest time one was seen. For work on what the postings say, not on what was done with
        them (see jobpass.remembered's `by`)."""
        return tuple(self.db.execute("SELECT COUNT(*), MAX(last_seen) FROM jobs").fetchone())

    def newest_first(self, statuses: tuple[str, ...]) -> list[str]:
        """The keys of the jobs with these statuses (closed ones too), in the order jobs() lists them: newest first
        seen, a tie by when it was recorded. Only keys are read, not the postings."""
        return [r[0] for r in self.db.execute(
            f"SELECT key FROM jobs WHERE status IN ({','.join('?' * len(statuses))}) ORDER BY first_seen DESC",
            statuses)]

    def board_rows(self, boards, statuses: tuple[str, ...] | None = None, closed_only: bool = False,
                   title_ok: Callable[[str, str, str], bool] | None = None) -> list[tuple[Job, dict]]:
        """(job, record) for every job, closed ones too, on any of these (source, company) boards, in the order
        jobs() lists them (newest first seen, a tie by when it was recorded): each board is read by its index.
        statuses: only jobs with one of these; closed_only: only those marked closed; title_ok(source, company,
        title): only jobs it says yes to, decided in the query from the title alone, so a board's thousands of
        postings aren't each read in full to be turned away."""
        where, args = "", []
        if statuses:
            where += f" AND status IN ({','.join('?' * len(statuses))})"
            args += list(statuses)
        if closed_only:
            where += " AND closed IS NOT NULL"
        if title_ok:
            self.db.create_function("title_ok", 3, lambda *a: int(bool(title_ok(*a))))
            where += f" AND title_ok(source, company, {_LISTED_TITLE})"
        found = []
        for source, company in boards:
            for r in self.db.execute(f"{_ROW_ID} WHERE source=? AND company=?{where}", (source, company, *args)):
                found.append((r["first_seen"], r["rid"], Job.from_dict(json.loads(r["data"])),
                              {k: r[k] for k in r.keys() if k not in ("data", "rid")}))
        found.sort(key=lambda f: f[1])
        found.sort(key=lambda f: f[0], reverse=True)  # stable: a tie stays in the order recorded
        return [(job, rec) for _, _, job, rec in found]

    def rows(self, keys) -> dict[str, tuple[Job, dict]]:
        """{key: (job, record)} for the jobs with exactly these keys (those that exist), in the order the keys
        are given, a chunk of keys per query."""
        keys, got = list(dict.fromkeys(keys)), {}
        for i in range(0, len(keys), 500):  # SQLite's limit on query variables
            chunk = keys[i:i + 500]
            for r in self.db.execute(f"{_ROW} WHERE key IN ({','.join('?' * len(chunk))})", chunk):
                got[r["key"]] = Job.from_dict(json.loads(r["data"])), {k: r[k] for k in r.keys() if k != "data"}
        return {k: got[k] for k in keys if k in got}

    def sync(self, source: str, company: str, jobs: list[Job], close_missing: bool = True,
             spare: tuple[str, ...] = ()) -> list[str]:
        """Record one board's current roles; returns the keys seen for the first time.

        Roles that have disappeared from the board are marked closed (and reopened if they come back), unless
        `close_missing` is off: a board read only partway (sources.Partial, or a search cut at the cap: a
        sources.Listed's `cut`) says nothing about the rest, and a board that listed no roles at all closes none. A
        role already marked that this read leaves out again, at least CONFIRM_AFTER after the mark, is confirmed
        closed (how 'listing'): the later read is the second look, so a role gone from a board is never 'checking'
        for good. Roles with a status in `spare` are never closed by a listing: a searched board (Workday, a careers
        site's sitemap) lists only the roles matching the watchlist's words, up to a cap, so a role you follow that
        isn't in it may simply not match; the daily check of the posting itself decides (watch.check_postings).
        Roles a board listed past the cap of those it returns (`jobs` is a sources.Listed: its `also`) are still on
        the board, so reopened if marked and never closed."""
        now, new = _now(), []
        listed = set(getattr(jobs, "also", ()))
        self._titles.clear()
        with self.db:
            self._begin_write()
            rows = self.db.execute("SELECT key, slim, status, closed, via, seen_from FROM jobs "
                                   "WHERE source=? AND company=?", (source, company)).fetchall()
            known = {r["key"] for r in rows}
            slim = {r["key"] for r in rows if r["slim"] and r["status"] == "new"}  # not acted on: text stays dropped
            # a job that came in by your link or an alert before the board was ever read doesn't make this a later read
            read_before = any('"via": "board"' in r["seen_from"] if r["seen_from"] else not r["via"] for r in rows)
            own = self._own_titles([j.key for j in jobs])
            reposts = read_before and not searched(source)
            folded = self.folded(source, company)
            # the fit scorer's pay read stays while the text is the one it read (modelpay.carry)
            model_paid = {r["key"]: Job.from_dict(json.loads(r["data"])) for r in self.db.execute(
                "SELECT key, data FROM jobs WHERE source=? AND company=? AND json_extract(data, '$.pay_read')=?",
                (source, company, modelpay.MODEL))}
            for job in jobs:
                if job.key in folded:  # one entry for one opening: it lives under the other key now
                    continue
                if old := model_paid.get(job.key):
                    modelpay.carry(old, job)
                if reposts and job.key not in known and job.posted and \
                        (datetime.now(UTC) - job.posted).days > REPOST_DAYS:
                    job.posted = datetime.now(UTC)  # reposted: new to the board today, not months old
                job.retitle(own.get(job.key, ""))  # the job as kept: a title the person gave it stays theirs
                data = json.dumps(slimmed(job.to_dict()) if job.key in slim else job.to_dict())
                try:
                    # The key is unique across the whole table, so a role already recorded is updated whoever
                    # recorded it: a key listed twice by one board, or one kept under another source or company
                    # (an alert's copy), is an update, never a second insert that fails the board's whole sync.
                    if job.key not in known and self.db.execute(
                            "INSERT OR IGNORE INTO jobs (key, source, company, data, first_seen, last_seen) "
                            "VALUES (?, ?, ?, ?, ?, ?)", (job.key, source, company, data, now, now)).rowcount:
                        new.append(job.key)
                    else:
                        self.db.execute("UPDATE jobs SET data=?, last_seen=?, closed=NULL, slim=? WHERE key=?",
                                        (data, now, "1" if job.key in slim else None, job.key))
                    known.add(job.key)
                except sqlite3.Error as e:  # one bad role never fails the board's other roles, or the check
                    print(f"jobwatch: skipped {job.key}: {type(e).__name__}: {e}", file=sys.stderr)
            # a job that came in another way first (an alert, your link): the board's listing it is one more
            listing = {j.key for j in jobs} | listed
            for r in self.db.execute("SELECT key, seen_from FROM jobs WHERE source=? AND company=? AND seen_from IS "
                                     "NOT NULL AND instr(seen_from, '\"via\": \"board\"')=0",
                                     (source, company)).fetchall():
                if r["key"] in listing:
                    seen = origin.add(origin.stored(dict(r)), origin.entry("board", now, source=source))
                    self.db.execute("UPDATE jobs SET seen_from=? WHERE key=?", (json.dumps(seen), r["key"]))
            # a board that lists nothing at all is down or changed, not empty: it closes nothing (a posting that
            # really went is found by the daily check of the ones you follow)
            spared = {r["key"] for r in rows if r["status"] in spare}
            still = listed & {r["key"] for r in rows}
            self.db.executemany("UPDATE jobs SET last_seen=?, closed=NULL WHERE key=?", [(now, k) for k in still])
            gone = (known - {j.key for j in jobs} - spared - listed) if close_missing and jobs else set()
            self.db.executemany("UPDATE jobs SET closed=? WHERE key=? AND closed IS NULL", [(now, k) for k in gone])
            cutoff = (datetime.now(UTC) - CONFIRM_AFTER).isoformat(timespec="microseconds")
            again = [r["key"] for r in rows if r["key"] in gone and r["closed"] and r["closed"] < cutoff]
        if again:
            self.confirm_closed(again, how="listing", only_new=True)
        return new

    def keep(self, job: Job, came: str = "", url: str = "") -> bool:
        """Record one job read from its link, leaving the rest of its board alone (it may not be watched).
        Returns whether it's new. came: how it came in, when not by a read of its board ("link", "linkedin-alert";
        `url` the link it came by), kept with the ways it was seen (origin.py)."""
        now = _now()
        self._titles.clear()
        with self.db:
            self._begin_write()
            job.retitle(self._own_titles([job.key]).get(job.key, ""))
            new = self.db.execute("INSERT OR IGNORE INTO jobs (key, source, company, data, first_seen, last_seen) "
                                  "VALUES (?, ?, ?, ?, ?, ?)", (job.key, job.source, job.company,
                                                                json.dumps(job.to_dict()), now, now)).rowcount
            if not new:
                self.db.execute("UPDATE jobs SET data=?, last_seen=?, closed=NULL, slim=NULL WHERE key=?",
                                (json.dumps(job.to_dict()), now, job.key))
            if came:
                self._saw(job.key, came, url, fresh=bool(new))
        return bool(new)

    def saw(self, key: str, via: str, url: str = "", source: str = ""):
        """The job was seen one more way (an alert or list that names it, your link to it; "board" with the
        board's `source`): kept once for each way, with the first time (origin.py)."""
        with self.db:
            self._begin_write()
            self._saw(key, via, url, source)

    def _saw(self, key: str, via: str, url: str = "", source: str = "", fresh: bool = False):
        """saw(), inside a write already begun. fresh: the job was recorded by this, so it's the only way yet."""
        if not (r := self.db.execute("SELECT * FROM jobs WHERE key=?", (key,)).fetchone()):
            return
        rec = dict(r)
        have = [] if fresh else origin.sightings(Job.from_dict(json.loads(rec["data"])), rec)
        if via == "board" and not source:
            source = rec["source"]
        seen = origin.add(have, origin.entry(via, rec["first_seen"] if fresh else _now(), url, source))
        if seen != origin.stored(rec):
            self.db.execute("UPDATE jobs SET seen_from=? WHERE key=?", (json.dumps(seen), key))

    def _begin_write(self) -> None:
        """Take the write lock now (inside `with self.db`), so what is read next can't change before it is
        written over."""
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")

    def _own_titles(self, keys: list[str]) -> dict[str, str]:
        """{key: title} of those of these jobs the person gave a title of their own (Job.posted_title)."""
        own = {}
        for i in range(0, len(keys), 500):  # SQLite's limit on query variables
            chunk = keys[i:i + 500]
            for r in self.db.execute(f"SELECT key, data FROM jobs WHERE key IN ({','.join('?' * len(chunk))}) "
                                     "AND instr(data, '\"posted_title\"')", chunk):
                if (d := json.loads(r["data"])).get("posted_title"):
                    own[r["key"]] = d["title"]
        return own

    def set_title(self, key: str, title: str) -> tuple[Job, str]:
        """Give a job a title of the person's own (a candidacy moved to another role during the process), shown
        everywhere in place of the posting's, which stays on the job as posted_title and survives every later read
        of the posting. An empty title, or the posting's own, goes back to the posting's. The posting kept with an
        application (see package.py) is left as it was. Returns the job and the title it showed before."""
        self._titles.clear()
        with self.db:
            self._begin_write()
            job = self.find(key)[0]
            before, own = job.title, " ".join(title.split())
            job.retitle("" if own == job.listed_title else own)
            self.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))
        return job, before

    def has(self, key: str) -> bool:
        """Whether a job with exactly this key is recorded."""
        return self.db.execute("SELECT 1 FROM jobs WHERE key=?", (key,)).fetchone() is not None

    def first_seen(self, key: str) -> str | None:
        """When the job with exactly this key was first recorded (ISO, UTC), or None when it isn't."""
        row = self.db.execute("SELECT first_seen FROM jobs WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set_via(self, key: str, via: str):
        """Record where a job was first found when it didn't come from a watched board ("linkedin-alert": a
        LinkedIn job-alert email). The first one recorded stays."""
        with self.db:
            self.db.execute("UPDATE jobs SET via=COALESCE(via, ?) WHERE key=?", (via or None, key))

    def set_alert_url(self, key: str, url: str):
        """Keep the LinkedIn or Indeed link a job came in by, once its own link became the company's posting (the card
        shows it as a second link). The first one kept stays."""
        if url and url.strip():
            with self.db:
                self.db.execute("UPDATE jobs SET alert_url=COALESCE(alert_url, ?) WHERE key=?", (url.strip(), key))

    def clear_alert_url(self, key: str):
        """Forget the second link (a link given for the job has become its first)."""
        with self.db:
            self.db.execute("UPDATE jobs SET alert_url=NULL WHERE key=?", (key,))

    def keys_with_url(self, urls: list[str]) -> list[str]:
        """The keys of the jobs whose own link is exactly one of these, in key order."""
        if not urls:
            return []
        rows = self.db.execute("SELECT key FROM jobs WHERE json_extract(data, '$.url') IN "
                               f"({','.join('?' * len(urls))}) ORDER BY key", urls)
        return [r["key"] for r in rows]

    def linkedin_indeed_jobs(self) -> list[tuple[Job, dict]]:
        """(job, record) pairs of the open jobs added by hand or from an alert whose link goes to LinkedIn or Indeed
        (the caller tells a posting's link from another page there) and that have their posting text: the ones the
        backfill gives the company's own link when a kept posting there has the title (alerts.relink)."""
        rows = self.db.execute(f"{_ROW} WHERE source=? AND closed IS NULL AND "
                               "(json_extract(data, '$.url') LIKE '%linkedin.com%' OR "
                               "json_extract(data, '$.url') LIKE '%indeed.com%')", (MANUAL,))
        out = []
        for r in rows:
            job = Job.from_dict(json.loads(r["data"]))
            if job.description.strip():
                out.append((job, {k: r[k] for k in r.keys() if k != "data"}))
        return out

    def textless_alert_jobs(self) -> list[tuple[Job, dict]]:
        """(job, record) pairs of the open jobs added from a job-alert email (via ends in "-alert") or a list of
        jobs LinkedIn showed (via ends in "-list") that are still kept as emailed or listed, with no posting text.
        Oldest tried first (never tried first); the record has tried_at, when the backfill (alerts.backfill) last
        looked for the job on its company's board."""
        rows = self.db.execute("SELECT j.*, t.tried_at FROM jobs j LEFT JOIN backfill_tried t ON t.key=j.key "
                               "WHERE j.source=? AND j.closed IS NULL AND (j.via LIKE '%-alert' OR j.via LIKE "
                               "'%-list') "
                               "ORDER BY t.tried_at IS NOT NULL, t.tried_at, j.first_seen DESC", (MANUAL,))
        out = []
        for r in rows:
            job = Job.from_dict(json.loads(r["data"]))
            if not job.description.strip():
                out.append((job, {k: r[k] for k in r.keys() if k != "data"}))
        return out

    def set_unplaced(self, key: str, why: str):
        """Note why an import-list job was tracked from the list's text alone (no board found under the company's
        name, or not on its board), as of the latest import."""
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO list_unplaced (key, why, at) VALUES (?, ?, ?)",
                            (key, why, _now()))

    def repost_verdicts(self) -> dict[str, bool]:
        """What a model said of each company name it was asked about: is it a job site reposting others' jobs
        (see repostsites.py)."""
        try:
            return {r["company"]: bool(r["repost"]) for r in self.db.execute("SELECT * FROM repost_judged")}
        except sqlite3.OperationalError as e:  # a file opened read-only that an older jobwatch made
            if "no such table" not in str(e):
                raise
            return {}

    def set_repost_verdicts(self, verdicts: dict[str, bool]):
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO repost_judged (company, repost, at) VALUES (?, ?, ?)",
                                [(company, int(repost), _now()) for company, repost in verdicts.items()])

    def unplaced_list_jobs(self, since: str | None = None) -> list[tuple[Job, dict]]:
        """(job, record) pairs of the jobs a list import (via ends in "-list") tracked from the list's text alone:
        still kept as listed, with no posting text, closed ones too; newest first. since: only those first seen on
        or after that local day (YYYY-MM-DD). The record has why, when set_unplaced recorded one."""
        sql = ("SELECT j.*, u.why FROM jobs j LEFT JOIN list_unplaced u ON u.key=j.key WHERE j.source=? "
               "AND j.via LIKE '%-list'")
        args: list = [MANUAL]
        if since:
            sql += " AND j.first_seen >= ?"
            args.append(day_start(date.fromisoformat(since)))
        out = []
        for r in self.db.execute(sql + " ORDER BY j.first_seen DESC", args):
            job = Job.from_dict(json.loads(r["data"]))
            if not job.description.strip():
                out.append((job, {k: r[k] for k in r.keys() if k != "data"}))
        return out

    def set_backfill_tried(self, key: str):
        """Note that the backfill looked for this job on its company's board now."""
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO backfill_tried (key, tried_at) VALUES (?, ?)", (key, _now()))

    def backfill_tried(self) -> dict[str, str]:
        """{job key: when the backfill last looked for it on its company's board} (ISO, UTC), for every job it has."""
        return {r["key"]: r["tried_at"] for r in self.db.execute("SELECT key, tried_at FROM backfill_tried")}

    def set_read_tried(self, key: str, outcome: str):
        """Note that the browser extension tried to read this job's LinkedIn or Indeed page by itself now, and how it
        went (no_text, trouble, cancelled), so the same job isn't handed to it again at once (see autoread.queue)."""
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO read_tried (key, tried_at, outcome) VALUES (?, ?, ?)",
                            (key, _now(), outcome))

    def read_tried(self) -> dict[str, str]:
        """{job key: when} the extension last tried to read its page by itself."""
        return {r["key"]: r["tried_at"] for r in self.db.execute("SELECT key, tried_at FROM read_tried")}

    def posting_checked(self) -> dict[str, str]:
        """When each job's posting was last checked (watch.check_daily), by key."""
        return {r["key"]: r["checked_at"] for r in self.db.execute("SELECT key, checked_at FROM posting_checked")}

    def set_posting_checked(self, key: str):
        """Note that this job's posting was checked now."""
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO posting_checked (key, checked_at) VALUES (?, ?)", (key, _now()))

    def posting_open(self, key: str) -> str | None:
        """When this job's posting was last seen open (a check, the extension, or the person said so), or None. Unlike
        posting_checked, a look that couldn't tell is not recorded here."""
        row = self.db.execute("SELECT seen_at FROM posting_open WHERE key=?", (key,)).fetchone()
        return row["seen_at"] if row else None

    def set_posting_open(self, key: str):
        """Note that this job's posting was seen open now."""
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO posting_open (key, seen_at) VALUES (?, ?)", (key, _now()))

    # Closed-posting notices (closed_notice.py): a job you care about whose posting came down, kept until you
    # dismiss it, and told once in the daily popup. `closed` is the job's own closed stamp, so a posting that
    # reopens and closes again is a new notice.

    def record_closed_notices(self, statuses: tuple[str, ...], since: str) -> list[str]:
        """Note the jobs with one of these statuses whose posting closed at or after `since` (an ISO stamp) and
        have no notice yet; drop the notices of jobs that reopened or left these statuses. Returns the new keys."""
        marks = ",".join("?" * len(statuses))
        new = []
        with self.db:
            self.db.execute("DELETE FROM closed_notices WHERE key NOT IN (SELECT key FROM jobs WHERE closed IS NOT "
                            f"NULL AND status IN ({marks}))", statuses)
            have = {r["key"]: r["closed"] for r in self.db.execute("SELECT key, closed FROM closed_notices")}
            for r in self.db.execute(f"SELECT key, closed FROM jobs WHERE closed >= ? AND status IN ({marks})",
                                     (since, *statuses)).fetchall():
                if have.get(r["key"]) == r["closed"]:
                    continue
                self.db.execute("INSERT OR REPLACE INTO closed_notices (key, closed, found_at) VALUES (?, ?, ?)",
                                (r["key"], r["closed"], _now()))
                new.append(r["key"])
        return new

    def confirm_closed(self, keys: list[str], how: str = "page", only_new: bool = False):
        """A second look found these postings still closed: the mark they have now counts as confirmed (see
        closed_notices), `how` saying what looked (CLOSED_HOW). A job that reopens and closes again has a new mark,
        and needs confirming again. only_new: a mark already confirmed keeps when and how it was."""
        if how not in CLOSED_HOW:
            raise ValueError(f"how must be one of {', '.join(CLOSED_HOW)}")
        skip = (" AND NOT EXISTS (SELECT 1 FROM closed_confirmed c WHERE c.key=jobs.key AND c.closed=jobs.closed)"
                if only_new else "")
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO closed_confirmed (key, closed, confirmed_at, how) "
                f"SELECT key, closed, ?, ? FROM jobs WHERE key=? AND closed IS NOT NULL{skip}",
                [(_now(), how, k) for k in keys])

    def closed_how(self, key: str) -> str | None:
        """How the job's current closed mark was confirmed (a key of CLOSED_HOW), or None: not confirmed, not
        closed, or confirmed before jobwatch kept how (a read-only older file has no such column)."""
        try:
            row = self.db.execute("SELECT c.how FROM closed_confirmed c JOIN jobs j ON j.key=c.key AND "
                                  "j.closed=c.closed WHERE c.key=?", (key,)).fetchone()
        except sqlite3.OperationalError:
            return None
        return row[0] if row else None

    def checking_keys(self, statuses: tuple[str, ...], before: str) -> list[str]:
        """The jobs with these statuses whose closed mark is older than `before` (ISO, UTC) and not confirmed: the
        'checking' marks no later look has settled. Only keys are read."""
        marks = ",".join("?" * len(statuses))
        return [r[0] for r in self.db.execute(
            f"SELECT key FROM jobs WHERE status IN ({marks}) AND closed IS NOT NULL AND closed < ? AND NOT EXISTS "
            "(SELECT 1 FROM closed_confirmed c WHERE c.key=jobs.key AND c.closed=jobs.closed) ORDER BY closed",
            (*statuses, before))]

    def closed_notices(self, untold: bool = False, pending: bool = False) -> list[dict]:
        """The notices not dismissed (only those not yet told in the popup, if `untold`), newest closed first: key,
        closed (ISO), found_at, notified_at, status, company, title, url. Only confirmed ones (the closed mark was
        seen again by a later check: one blip never notifies), or with `pending`, the unconfirmed ones instead."""
        rows = self.db.execute(
            "SELECT n.key, n.closed, n.found_at, n.notified_at, j.status, j.data FROM closed_notices n "
            "JOIN jobs j ON j.key=n.key WHERE n.dismissed_at IS NULL AND "
            + ("NOT " if pending else "")
            + "EXISTS (SELECT 1 FROM closed_confirmed c WHERE c.key=n.key AND c.closed=n.closed)"
            + (" AND n.notified_at IS NULL" if untold else "") + " ORDER BY n.closed DESC")
        out = []
        for r in rows:
            job = Job.from_dict(json.loads(r["data"]))
            out.append({"key": r["key"], "closed": r["closed"], "found_at": r["found_at"],
                        "notified_at": r["notified_at"], "status": r["status"], "company": job.display_company,
                        "title": job.title, "url": job.url})
        return out

    def mark_closed_notified(self, keys: list[str]):
        """The popup told about these notices."""
        with self.db:
            self.db.executemany("UPDATE closed_notices SET notified_at=? WHERE key=?", [(_now(), k) for k in keys])

    def dismiss_closed_notices(self, keys: list[str] | None = None) -> int:
        """Dismiss these notices (every undismissed one, with no keys). Returns how many were."""
        with self.db:
            if keys is None:
                return self.db.execute("UPDATE closed_notices SET dismissed_at=? WHERE dismissed_at IS NULL",
                                       (_now(),)).rowcount
            return sum(self.db.execute("UPDATE closed_notices SET dismissed_at=? WHERE key=? AND dismissed_at IS "
                                       "NULL", (_now(), k)).rowcount for k in keys)

    def restore_closed_notices(self, keys: list[str]):
        """Bring cleared notices back (an undo)."""
        with self.db:
            self.db.executemany("UPDATE closed_notices SET dismissed_at=NULL WHERE key=?", [(k,) for k in keys])

    def set_duplicate(self, key: str, other: str):
        """Record that a job is the same opening as another one already acted on (see dupes.py), by its key."""
        with self.db:
            self.db.execute("UPDATE jobs SET duplicate_of=? WHERE key=?", (other or None, key))

    def board_jobs(self, source: str, company: str) -> dict[str, Job]:
        """Every job ever seen on one board, open or closed, by key."""
        rows = self.db.execute("SELECT key, data FROM jobs WHERE source=? AND company=?", (source, company))
        return {r["key"]: Job.from_dict(json.loads(r["data"])) for r in rows}

    def known_jobs(self, source: str, company: str) -> KnownJobs:
        """board_jobs, with each job read when it's asked for (from any thread): a check holds the keys of every
        searched board's jobs, not their postings' text."""
        keys = {r["key"] for r in self.db.execute("SELECT key FROM jobs WHERE source=? AND company=?",
                                                  (source, company))}
        return KnownJobs(self.path, keys, (source, company), self.folded(source, company))

    def folded(self, source: str, company: str) -> dict[str, str]:
        """{old key: new key} for one board's roles merged into an entry that is still there (merge_jobs): a portfolio
        board's copy of a company's posting. The board may list the role for weeks; it isn't recorded again."""
        prefix = f"{source}:{company}:"
        rows = self.db.execute("SELECT old, new FROM merged_keys WHERE old>=? AND old<? AND new IN "
                               "(SELECT key FROM jobs)", (prefix, prefix[:-1] + ";"))
        return {r[0]: r[1] for r in rows}

    def open_keys(self, source: str) -> list[str]:
        """The keys of every open job of one source."""
        return [r[0] for r in self.db.execute("SELECT key FROM jobs WHERE source=? AND closed IS NULL", (source,))]

    def board_keys(self) -> list[tuple[str, str]]:
        """(key, source) of every job a board listed, open or closed."""
        return [tuple(r) for r in self.db.execute("SELECT key, source FROM jobs WHERE source!=?", (MANUAL,))]

    def portfolio_copies(self) -> list[tuple[Job, dict]]:
        """(job, record) of the open roles from VC portfolio boards whose link may name a company's own posting
        (boardmerge.py reads only these in full), oldest first."""
        rows = self.db.execute("SELECT key, json_extract(data, '$.url') FROM jobs WHERE source='vc' AND closed IS "
                               "NULL ORDER BY first_seen").fetchall()
        return self.jobs_with_keys([key for key, url in rows if url])

    def from_alerts(self) -> list[tuple[Job, dict]]:
        """(job, record) for the open jobs still tracked from a job alert's or list's own words (source manual),
        oldest first: the ones that may turn up on a watched board (boardmerge.py)."""
        rows = self.db.execute(f"{_ROW} WHERE source=? AND closed IS NULL AND (via LIKE '%-alert' OR via LIKE "
                               "'%-list') ORDER BY first_seen", (MANUAL,)).fetchall()
        return [(Job.from_dict(json.loads(r["data"])), {k: r[k] for k in r.keys() if k != "data"}) for r in rows]

    def open_links(self, source: str, company: str) -> list[tuple[str, str, str, str | None]]:
        """(key, listed title, link, second link) of each open job on one board: enough to look for one among a
        board's thousands without reading every posting (boardmerge.py)."""
        rows = self.db.execute(f"SELECT key, {_LISTED_TITLE}, json_extract(data, '$.url'), alert_url FROM jobs "
                               "WHERE source=? AND company=? AND closed IS NULL", (source, company))
        return [tuple(r) for r in rows]

    def merge_jobs(self, old: str, new: str, old_leads: bool):
        """Make two entries for one opening one, on `new`'s key (a board's posting: its reads keep it). old_leads:
        the tracking (status and its day, day applied, next step, follow-up, round) is `old`'s; else `new`'s. Both
        notes, histories, rounds, scores, pay details and sources are kept; `old` still finds it (merged_keys).
        The saved package, a folder, is the caller's to move (boardmerge.apply)."""
        with self.db:
            self._begin_write()
            rows = {r["key"]: dict(r) for r in self.db.execute("SELECT * FROM jobs WHERE key IN (?, ?)", (old, new))}
            if old == new or len(rows) != 2:
                raise KeyError(f"two jobs to merge are needed: {old}, {new}")
            ar, br = rows[old], rows[new]
            a, b = Job.from_dict(json.loads(ar["data"])), Job.from_dict(json.loads(br["data"]))
            seen = origin.merged(origin.sightings(a, ar), origin.sightings(b, br))
            if not b.description.strip():
                b.description = a.description
            if b.salary_min is None:
                b.salary_min, b.salary_max, b.currency, b.pay_per = a.salary_min, a.salary_max, a.currency, a.pay_per
                b.pay_from_card = a.pay_from_card
            if not b.posted and a.posted:
                b.posted, b.posted_approx = a.posted, a.posted_approx
            b.remote = True if a.remote else b.remote
            if a.posted_title:  # the title you gave it
                b.retitle(a.title)
            if a.agency:
                b.agency, b.company_name = a.agency, a.company_name
            first, then = sorted((ar, br), key=lambda r: r["first_seen"])
            tracking = ("status", "status_at", "applied_at", "next_step", "follow_up", "round", "length")
            kept = {k: (ar if old_leads else br)[k] for k in tracking}
            if not old_leads and br["status"] == "new" and ar["status"] == "shown":
                kept.update(status="shown", status_at=ar["status_at"])
            link = a.url if a.url and a.url != b.url and not detect(a.url) else None  # a job site's: a second link
            kept.update(
                data=json.dumps(b.to_dict()), first_seen=first["first_seen"], via=first["via"] or then["via"],
                note=" ".join(r["note"] for r in (first, then) if r["note"]) or None,
                alert_url=br["alert_url"] or ar["alert_url"] or link, seen_from=json.dumps(seen),
                duplicate_of=next((r["duplicate_of"] for r in (br, ar) if r["duplicate_of"] not in (None, old, new)),
                                  None))
            self.db.execute(f"UPDATE jobs SET {', '.join(f'{k}=?' for k in kept)} WHERE key=?", (*kept.values(), new))
            self._note_sync(new, kept["note"], "jobwatch", also=self._note_rows(old) if old != new else None)
            if br["source"] == MANUAL:  # a place set by hand goes along; a board's job takes its board's
                self.db.execute("UPDATE OR IGNORE place_by_hand SET key=? WHERE key=?", (new, old))
                self.db.execute("UPDATE jobs SET data=data WHERE key=?", (new,))  # its triggers apply it
            self._move_records(old, new)
            self.db.execute("DELETE FROM jobs WHERE key=?", (old,))

    def _move_records(self, old: str, new: str):
        """Give `new` everything kept under `old` outside the jobs table (inside merge_jobs' write)."""
        db = self.db
        scored = db.execute("SELECT 1 FROM scores WHERE key=?", (new,)).fetchone()
        for r in db.execute("SELECT resume, scored_at FROM scores WHERE key=?", (old,)).fetchall():
            theirs = db.execute("SELECT scored_at FROM scores WHERE key=? AND resume=?", (new, r["resume"])).fetchone()
            if not theirs or theirs["scored_at"] < r["scored_at"]:  # the newer score of one resume stands
                db.execute("DELETE FROM scores WHERE key=? AND resume=?", (new, r["resume"]))
                db.execute("UPDATE scores SET key=? WHERE key=? AND resume=?", (new, old, r["resume"]))
        moved = ["score_failures", "score_skipped", "drafts", "comps", "story_evidence", "note_history",
                 "status_history", "interview_rounds", "round_declined", "knockout_kept",
                 *([] if scored else ["score_stale"])]
        for table in moved:  # OR IGNORE: where `new` has its own, that one stands
            db.execute(f"UPDATE OR IGNORE {table} SET key=? WHERE key=?", (new, old))
        for table in ("scores", "score_stale", *moved, "backfill_tried", "read_tried", "list_unplaced",
                      "posting_checked", "posting_open", "closed_notices", "closed_confirmed", "unwatched_jobs",
                      "job_notes"):
            db.execute(f"DELETE FROM {table} WHERE key=?", (old,))
        db.execute("UPDATE activity SET job_keys=replace(job_keys, ?, ?) WHERE instr(job_keys, ?)>0",
                   (json.dumps(old), json.dumps(new), json.dumps(old)))
        db.execute("UPDATE jobs SET duplicate_of=? WHERE duplicate_of=? AND key!=?", (new, old, new))
        db.execute("UPDATE merged_keys SET new=? WHERE new=?", (new, old))
        db.execute("INSERT OR REPLACE INTO merged_keys (old, new, at) VALUES (?, ?, ?)", (old, new, _now()))

    def manual_jobs(self) -> list[Job]:
        """Every job added by hand or from an alert email (source MANUAL), at any status, open or closed."""
        rows = self.db.execute("SELECT data FROM jobs WHERE source=?", (MANUAL,))
        return [Job.from_dict(json.loads(r["data"])) for r in rows]

    def form_links(self) -> list[tuple[Job, str]]:
        """(job, link) for every application form a job added by hand or from an alert was seen to go to (FORM_NOTE)."""
        rows = self.db.execute("SELECT data, note FROM jobs WHERE source=? AND instr(COALESCE(note, ''), ?)",
                               (MANUAL, FORM_NOTE))
        return [(Job.from_dict(json.loads(r["data"])), u) for r in rows
                for u in re.findall(rf"{re.escape(FORM_NOTE)}(\S+)", r["note"])]

    def open_board_jobs(self, source: str, company: str) -> list[tuple[Job, str]]:
        """One board's jobs still open, newest first, each with when it was first seen."""
        rows = self.db.execute("SELECT data, first_seen FROM jobs WHERE source=? AND company=? AND closed IS NULL "
                               "ORDER BY first_seen DESC", (source, company))
        return [(Job.from_dict(json.loads(r["data"])), r["first_seen"]) for r in rows]

    def set_closed(self, key: str, closed: bool) -> bool:
        """Record whether a job's posting is gone, as found by checking it (`jobwatch check`); a watched board's
        jobs are also kept up to date by every fetch. Returns whether that changed anything."""
        with self.db:
            if closed:
                cur = self.db.execute("UPDATE jobs SET closed=? WHERE key=? AND closed IS NULL", (_now(), key))
            else:
                cur = self.db.execute("UPDATE jobs SET closed=NULL WHERE key=? AND closed IS NOT NULL", (key,))
            return bool(cur.rowcount)

    def jobs(self, statuses: tuple[str, ...] | None = None, include_closed: bool = False) -> list[tuple[Job, dict]]:
        """(job, record) pairs; the record has status, first_seen, closed, note, and for applications applied_at,
        next_step and follow_up."""
        return list(self.iter_jobs(statuses, include_closed))

    def job(self, key: str) -> Job | None:
        """The job with exactly this key, or None."""
        row = self.db.execute("SELECT data FROM jobs WHERE key=?", (key,)).fetchone()
        return Job.from_dict(json.loads(row["data"])) if row else None

    def titles(self, keys) -> dict[str, str]:
        """{key: title} for the jobs these keys name, as find() reads a key (the full key, else a unique ending):
        a key that names no job, or several, is left out. The full keys are read in one indexed query that skips
        the postings' text; only the rest go through find(). What was looked up stays for this connection, so a
        page of jobs resolves the same comp keys once, not once a job."""
        known = self._titles
        todo = [k for k in dict.fromkeys(keys) if k not in known]
        for i in range(0, len(todo), 500):  # SQLite's limit on query variables
            chunk = todo[i:i + 500]
            for r in self.db.execute(f"SELECT key, json_extract(data, '$.title') AS title FROM jobs WHERE key IN "
                                     f"({','.join('?' * len(chunk))})", chunk):
                known[r["key"]] = r["title"]
        for k in todo:
            if k not in known:
                try:
                    known[k] = self.find(k)[0].title
                except KeyError:
                    known[k] = None
        return {k: known[k] for k in keys if known[k] is not None}

    def iter_jobs(self, statuses: tuple[str, ...] | None = None, include_closed: bool = False
                  ) -> Iterator[tuple[Job, dict]]:
        """jobs(), one pair at a time: a caller that keeps only some of them (the filters pass a few hundred of a
        hundred thousand) never holds the rest, with their postings' text, in memory at once."""
        sql, args = _ROW + " WHERE 1=1", []
        if statuses:
            sql += f" AND status IN ({','.join('?' * len(statuses))})"
            args += list(statuses)
        if not include_closed:
            sql += " AND closed IS NULL"
        # (jobs first seen together: in the order they were recorded)
        # Never a cursor held open across a yield: an open read cursor pins a read snapshot, and a caller that writes
        # in its loop, once another connection (the page) commits, is refused at once with "database is locked"
        # (the busy timeout never applies to that upgrade). The order is read whole (row ids only), then the rows
        # in chunks, each fetched completely before its first job is handed out.
        order = [r[0] for r in self.db.execute(sql.replace(_ROW, "SELECT rowid FROM jobs", 1)
                                               + " ORDER BY first_seen DESC, rowid", args).fetchall()]
        for i in range(0, len(order), ITER_CHUNK):
            chunk = order[i:i + ITER_CHUNK]
            rows = {r["rid"]: r for r in self.db.execute(
                f"{_ROW_ID} WHERE rowid IN ({','.join('?' * len(chunk))})", chunk).fetchall()}
            for rid in chunk:
                if (r := rows.get(rid)) is not None:  # (a job deleted since the order was read is skipped)
                    yield Job.from_dict(json.loads(r["data"])), {k: r[k] for k in r.keys() if k not in ("data", "rid")}

    def iter_where(self, include_closed: bool = False) -> Iterator[Job]:
        """Every job with only what says where it is and who posts it (source, board, company name, title and
        places; no link, pay or text), in no order: for a count over all of them, which would read every
        posting's text for nothing. SQLite picks the fields out, so no posting is parsed here."""
        sql = (f"SELECT key, source, company, json_extract(data, '$.company_name'), {_LISTED_TITLE}, "
               "json_extract(data, '$.locations') FROM jobs" + ("" if include_closed else " WHERE closed IS NULL"))
        # (fetched whole, no cursor open while the caller works: see iter_jobs; there is no text, so it is small)
        for key, source, company, name, title, places in self.db.execute(sql).fetchall():
            yield Job(source, company, key.removeprefix(f"{source}:{company}:"), title or "", "",
                      company_name=name or "", locations=json.loads(places) if places else [])

    def company_names(self, statuses: tuple[str, ...], include_closed: bool = False) -> list[tuple[str, str, str, str]]:
        """(key, source, board company, the company name its posting gives or "") of the jobs at these statuses,
        in iter_jobs' order, reading no posting's text: a caller that wants only the jobs at one company reads
        these, then jobs_with_keys for the few it keeps."""
        sql = ("SELECT key, source, company, COALESCE(json_extract(data, '$.company_name'), '') FROM jobs WHERE status "
               f"IN ({','.join('?' * len(statuses))})" + ("" if include_closed else " AND closed IS NULL") +
               " ORDER BY first_seen DESC")
        return [tuple(r) for r in self.db.execute(sql, statuses)]

    def jobs_with_keys(self, keys: list[str]) -> list[tuple[Job, dict]]:
        """(job, record) pairs for these full keys, in the order given (a key that names no job is left out)."""
        found: dict[str, tuple[Job, dict]] = {}
        for i in range(0, len(keys), 500):  # SQLite's limit on query variables
            chunk = keys[i:i + 500]
            for r in self.db.execute(f"{_ROW} WHERE key IN ({','.join('?' * len(chunk))})", chunk):
                found[r["key"]] = (Job.from_dict(json.loads(r["data"])), {k: r[k] for k in r.keys() if k != "data"})
        return [found[k] for k in keys if k in found]

    def search(self, text: str) -> list[tuple[Job, dict]]:
        """Jobs at any status, closed too, whose note, next step, via, title, company, key or link contains the
        text (any case), newest first: "which application did the recruiter call about?", or a req id from a
        posting's link. instr, not LIKE: the text is taken literally ("$101/hr", "100%")."""
        text = text.strip().lower()
        if not text:
            return []
        fields = ("note", "next_step", "via", "json_extract(data, '$.title')", "json_extract(data, '$.posted_title')",
                  "company", "json_extract(data, '$.company_name')", "key", "json_extract(data, '$.url')")
        rows = self.db.execute(f"{_ROW} WHERE {' OR '.join(f'instr(lower({f}), ?)' for f in fields)} "
                               "ORDER BY first_seen DESC", [text] * len(fields)).fetchall()
        return [(Job.from_dict(json.loads(r["data"])), {k: r[k] for k in r.keys() if k != "data"}) for r in rows]

    def mentioning(self, text: str) -> list[tuple[Job, dict]]:
        """Jobs at any status, closed too, newest first, whose kept data (link included) or note holds this text
        exactly: a posting id or key to be checked by the caller. A plain substring test over the stored rows, which
        is much cheaper than search(): it reads no JSON fields and builds no Job but the few that match."""
        if not text:
            return []
        rows = self.db.execute(f"{_ROW} WHERE instr(data, ?) OR instr(COALESCE(note, ''), ?) "
                               "ORDER BY first_seen DESC", (text, text)).fetchall()
        return [(Job.from_dict(json.loads(r["data"])), {k: r[k] for k in r.keys() if k != "data"}) for r in rows]

    def company_counts(self) -> list[dict]:
        """How many jobs each company has, by status and whether closed, without reading any posting: source,
        company (the board), name (what its jobs call it), status, closed (bool) and n."""
        return [dict(r) for r in self.db.execute(
            "SELECT source, company, json_extract(data, '$.company_name') AS name, status, closed IS NOT NULL AS "
            "closed, COUNT(*) AS n FROM jobs GROUP BY source, company, name, status, closed IS NOT NULL")]

    def applications(self) -> list[tuple[Job, dict]]:
        """Everything applied to. Open applications come first, those with the soonest follow-up day at the top,
        then the most recent; rejected, withdrawn and closed-by-company ones last. Each open one's record carries
        `next_round` when a round is scheduled (appstatus.annotate), so a follow-up day before it is never due."""
        from . import appstatus  # appstatus reads this module's ENDED

        rows = self.jobs(STAGES, include_closed=True)
        rows.sort(key=lambda r: r[1]["applied_at"] or "", reverse=True)
        rows.sort(key=lambda r: (r[1]["status"] in ENDED, r[1]["follow_up"] is None, r[1]["follow_up"] or ""))
        return appstatus.annotate(self, rows)

    def applied_on(self, on: str | date) -> int:
        """How many applications went out on this day, whatever stage they're at now. applied_at is the local
        calendar day (see set_status), so "today" is the day on this computer's clock, not UTC's."""
        return self.db.execute(f"SELECT COUNT(*) FROM jobs WHERE applied_at=? AND status IN "
                               f"({','.join('?' * len(STAGES))})", (day(on), *STAGES)).fetchone()[0]

    def find(self, key: str, prefer_open: bool = False) -> tuple[Job, dict]:
        """A job by its full key, by a unique ending of it (the posting id is enough), or else by its company's
        name or part of it, in any case, when that names one job: the one queued or applied to there, or the only
        one there at all. prefer_open: when a company still names several jobs, the one open application (applied,
        screening or interviewing) among them wins."""
        # The full key is one lookup in the key's index. Only a partial key (an ending, or a company's name) reads
        # every row for LIKE: an exact match always wins over the endings, so it never needs that scan.
        rows = self.db.execute(f"{_ROW} WHERE key=?", (key,)).fetchall()
        if not rows:  # an entry merged into another (merge_jobs) is that one now
            rows = self.db.execute(f"{_ROW} WHERE key=(SELECT new FROM merged_keys WHERE old=?)", (key,)).fetchall()
        if not rows:
            # the ending must be a whole posting id: it starts right after a ":" or "/", so "567" never finds
            # the job whose id is "1234567"; LIKE ignores case, so the whole key in another case is found too
            rows = [r for r in self.db.execute(f"{_ROW} WHERE key LIKE ?", (f"%{key}",)).fetchall()
                    if len(r["key"]) == len(key) or r["key"][-len(key) - 1] in ":/"]
        by_company = not rows
        if by_company:
            rows = self._at_company(key)
            if prefer_open and len(live := [r for r in rows if r["status"] in OPEN]) == 1:
                rows = live
        if by_company and len(rows) > 1:
            listed = "\n".join(f"  {r['key']}  {self._label(r)}" for r in rows[:10])
            more = f"\n  and {len(rows) - 10} more" if len(rows) > 10 else ""
            raise KeyError(f"{key!r} matches {len(rows)} jobs; give the key of one:\n{listed}{more}")
        if len(rows) != 1:
            raise KeyError(f"no job matches {key!r}" if not rows else
                           f"{key!r} matches {len(rows)} jobs: {', '.join(r['key'] for r in rows[:5])}")
        r = rows[0]
        return Job.from_dict(json.loads(r["data"])), {k: r[k] for k in r.keys() if k != "data"}

    def with_url(self, urls: list[str]) -> tuple[Job, dict] | None:
        """The job whose link is one of these, exactly as kept: the one queued or applied to when several are."""
        if not urls:
            return None
        rows = self.db.execute(f"{_ROW} WHERE json_extract(data, '$.url') IN ({','.join('?' * len(urls))})"
                               " ORDER BY key", urls).fetchall()
        rows = [r for r in rows if r["status"] in ("queued", *STAGES)] or rows
        if not rows:
            return None
        return Job.from_dict(json.loads(rows[0]["data"])), {k: rows[0][k] for k in rows[0].keys() if k != "data"}

    def with_form_link(self, links: list[str]) -> tuple[Job, dict] | None:
        """The job whose note names one of these as its application form (FORM_NOTE): a form on any host, kept
        when the person opened it from the job's Apply (formjob.adopt). The first link of `links` any note names wins
        (the page's own address before the same without its query); of several jobs, the one queued or applied to."""
        for link in links:
            tag = FORM_NOTE + link
            rows = self.db.execute(f"{_ROW} WHERE instr(COALESCE(note, ''), ?) ORDER BY key", (tag,)).fetchall()
            rows = [r for r in rows if re.search(re.escape(tag) + r"(?=\s|$)", r["note"] or "")]
            rows = [r for r in rows if r["status"] in ("queued", *STAGES)] or rows
            if rows:
                row = rows[0]
                return Job.from_dict(json.loads(row["data"])), {k: row[k] for k in row.keys() if k != "data"}
        return None

    def with_req(self, source: str, board: str, pid: str) -> tuple[Job, dict] | None:
        """The job a board's posting id names written another way: a key or a link on that board with the same
        requisition, its copy suffix aside (the form says R0123456-1 where the job was kept as R0123456), or
        under another locale (/en-US/); or a job kept from another board whose note names it as its application form
        (FORM_NOTE). The one queued or applied to when several are."""
        digits = re.sub(r"\D", "", re.sub(r"-\d{1,2}$", "", pid))
        if len(digits) < 4:
            return None
        found = []
        for r in self.db.execute(f"{_ROW} WHERE instr(key, ?) OR instr(json_extract(data, '$.url'), ?) "
                                 "OR instr(COALESCE(note, ''), ?) ORDER BY key", (digits, digits, digits)).fetchall():
            job = Job.from_dict(json.loads(r["data"]))
            ref = (job.source, job.company, job.id) if job.source != MANUAL else posting_ref(job.url or "")
            forms = [posting_ref(u) for u in re.findall(rf"{re.escape(FORM_NOTE)}(\S+)", r["note"] or "")]
            if any(f and f[:2] == (source, board) and _same_req(pid, f[2]) for f in [ref, *forms]):
                found.append((job, {k: r[k] for k in r.keys() if k != "data"}))
        return next((f for f in found if f[1]["status"] in ("queued", *STAGES)), found[0] if found else None)

    def open_at(self, name: str) -> list[tuple[Job, dict]]:
        """The open (not closed) jobs whose company's name or board holds `name`, spaces and punctuation aside, at any
        status: the candidates for telling which of a company's jobs a page is for."""
        bare = _letters(name)
        if not bare:
            return []
        self.db.create_function("letters", 1, _letters, deterministic=True)
        rows = self.db.execute(f"{_ROW} WHERE closed IS NULL AND (instr(letters(company), ?) "
                               "OR instr(letters(json_extract(data, '$.company_name')), ?)) ORDER BY key",
                               (bare, bare)).fetchall()
        return [(Job.from_dict(json.loads(r["data"])), {k: r[k] for k in r.keys() if k != "data"}) for r in rows]

    def _at_company(self, name: str) -> list[sqlite3.Row]:
        """Jobs whose company name or board contains `name` (any case), or failing that, contains it once spaces
        and punctuation are ignored ("Smith Wesson" for Smith & Wesson): the ones queued or applied to, if any."""
        name = name.strip().lower()
        if not name:
            return []
        rows = self.db.execute(f"{_ROW} WHERE instr(lower(company), ?) "
                               "OR instr(lower(json_extract(data, '$.company_name')), ?) ORDER BY key",
                               (name, name)).fetchall()
        if not rows and (bare := _letters(name)):
            self.db.create_function("letters", 1, _letters, deterministic=True)
            rows = self.db.execute(f"{_ROW} WHERE instr(letters(company), ?) "
                                   "OR instr(letters(json_extract(data, '$.company_name')), ?) ORDER BY key",
                                   (bare, bare)).fetchall()
        return [r for r in rows if r["status"] in ("queued", *STAGES)] or rows

    @staticmethod
    def _label(row: sqlite3.Row) -> str:
        job = Job.from_dict(json.loads(row["data"]))
        return f"{job.display_company}: {job.title} ({row['status']})"

    def ever_queued(self) -> bool:
        """Whether any job is, or was, queued or an application (skipped or unqueued since included)."""
        wanted = ("queued", *STAGES)
        marks = ",".join("?" * len(wanted))
        return self.db.execute(f"SELECT 1 FROM jobs WHERE status IN ({marks}) UNION ALL "
                               f"SELECT 1 FROM status_history WHERE status IN ({marks}) LIMIT 1",
                               wanted * 2).fetchone() is not None

    def set_status(self, keys: list[str], status: str,note: str | None = None, on: str | None = None):
        """Move jobs to a status. Moving to an application stage records the day applied: `on` when given (it
        corrects an earlier day), else today unless a day is already recorded. It also saves the posting as it
        reads then; moving back before applying clears the day. Snoozing needs another role at the job's company,
        queued or applied to, to wait for (waiting_on), and sets the day it comes back at the latest (see
        wake_snoozed)."""
        if status not in STATUSES:
            raise ValueError(f"status must be one of {', '.join(STATUSES)}")
        if status == "snoozed":
            for key in keys:
                job, _ = self.find(key)
                if not self.waiting_on(job):
                    raise ValueError(f"nothing else at {job.display_company} is queued or applied to, so {job.key} "
                                     "has nothing to wait for: queue it or skip it")
        with self.db:
            for key in keys:
                self._keep_replaced(key, note)
                at = _now()
                self.db.execute("UPDATE jobs SET follow_up=CASE WHEN ? THEN ? WHEN status='snoozed' THEN NULL "
                                "ELSE follow_up END, status=?, status_at=?, note=COALESCE(?, note), applied_at="
                                "CASE WHEN ? THEN COALESCE(?, applied_at, ?) END WHERE key=?",
                                (status == "snoozed", day(f"+{SNOOZE_DAYS}"), status, at, note, status in STAGES,
                                 day(on), date.today().isoformat(), key))
                if note is not None:
                    self._note_sync(key, note, "you")
                self._record_status(key, status, at)
                if status in OVER:
                    self._clear_live_items(key)
        if status in STAGES:
            for key in keys:
                job, _ = self.find(key)
                self.package(job.key).keep_posting(job)
        self.wake_snoozed()

    # -- an application that ended carries nothing that belongs to a live one

    def live_items(self, key: str) -> dict:
        """What this application carries that only a live one should: its next step, follow-up day, the round and
        length that go with the step, and its unfinished rounds still ahead or never dated (`rounds_dropped`: they
        will not happen), as a dict of what is there (empty when nothing). A scheduled round whose time has passed
        stays as it is: it may or may not have been held, and the history shows it as "not marked done" (reached.py).
        Read-only."""
        from . import timeline  # a function-level import: timeline reads ics, which reads this module
        row = self.db.execute("SELECT next_step, follow_up, round, length FROM jobs WHERE key=?", (key,)).fetchone()
        out = {k: row[k] for k in ("next_step", "follow_up", "round", "length") if row and row[k]}
        now = datetime.now()
        for r in self.rounds_for([key]).get(key, []):
            if r["state"] == "scheduled" and not timeline.held(r, now):
                out.setdefault("rounds_dropped", []).append(r["id"])
        return out

    def _clear_live_items(self, key: str) -> dict:
        """Clear what live_items finds: the step, day, round and length go, and the rounds still ahead go. Done
        rounds, past rounds, the note and the status history stay. Part of a transaction."""
        found = self.live_items(key)
        if found:
            self.db.execute("UPDATE jobs SET next_step=NULL, follow_up=NULL, round=NULL, length=NULL WHERE key=?",
                            (key,))
            for round_id in found.get("rounds_dropped", ()):
                self.db.execute("DELETE FROM interview_rounds WHERE id=?", (round_id,))
        return found

    def clear_live_items(self, keys: list[str]) -> dict[str, dict]:
        """Clear the live items of these applications (see live_items), whatever their status, as marking one
        rejected, withdrawn or closed does; returns what each had, by key (only the ones that had any)."""
        with self.db:
            return {key: found for key in keys if (found := self._clear_live_items(key))}

    def tidy(self, dry_run: bool = False) -> list[dict]:
        """Clear the live items of every application that is over (rejected or withdrawn; never a closed-by-company
        one), the ones an older version left them on. Returns, for each one it changed (or would change, with
        dry_run), its key, company, title, status and what it had (see live_items). Running it again finds none."""
        found = []
        for job, rec in self.jobs(OVER, include_closed=True):
            if items := self.live_items(job.key):
                found.append({"key": job.key, "company": job.display_company, "title": job.title,
                              "status": rec["status"], **items})
        if found and not dry_run:
            self.clear_live_items([f["key"] for f in found])
        return found

    def pending(self) -> dict[str, list[dict]]:
        """The roles not settled yet, by company (each name it goes by, dupes.companies): the queued ones whose
        posting is still up and the applications still open. Each one's key, title and status."""
        from .dupes import companies  # dupes reads this module

        out: dict[str, list[dict]] = {}
        for job, rec in self.jobs(("queued", *IN_PROGRESS), include_closed=True):  # an application can outlive
            if rec["status"] == "queued" and rec["closed"]:  # its posting; a queued role gone with it is settled
                continue
            entry = {"key": job.key, "title": job.title, "status": rec["status"]}
            for name in companies(job):
                out.setdefault(name, []).append(entry)
        return out

    def waiting_on(self, job: Job, open_now: dict[str, list[dict]] | None = None) -> list[dict]:
        """What this job can be snoozed for: the other roles at its company not settled yet (pass `open_now` when you
        have pending()). An application waits only on other applications, never on a role still queued."""
        from .dupes import companies

        found = self.pending() if open_now is None else open_now
        at = {a["key"]: a for name in sorted(companies(job)) for a in found.get(name, [])}
        mine = at.pop(job.key, None)
        applied = mine is not None and mine["status"] != "queued"
        return [a for a in at.values() if not (applied and a["status"] == "queued")]

    def wake_snoozed(self) -> list[str]:
        """Queue the snoozed jobs whose company has nothing left unsettled (see pending), or whose day to come back
        has come (many companies never say no), and note why. Returns their keys."""
        rows = self.jobs(("snoozed",), include_closed=True)
        if not rows:
            return []
        open_now, today = self.pending(), date.today().isoformat()
        why = {}
        for job, rec in rows:
            if not self.waiting_on(job, open_now):
                why[job.key] = "nothing else there is queued or open any more"
            elif rec["follow_up"] and rec["follow_up"] <= today:
                why[job.key] = "its time was up, with the other roles there still unsettled"
        with self.db:
            for key in why:
                at = _now()
                self.db.execute("UPDATE jobs SET status='queued', status_at=?, follow_up=NULL WHERE key=?", (at, key))
                self._record_status(key, "queued", at)
        for key, reason in why.items():
            self.add_note(key, f"Back from snooze: {reason}, so it's in the queue again.")
        return list(why)

    def package(self, key: str) -> Package:
        """What was sent with the application for this job (key or posting id)."""
        return Package(self.packages, self.find(key)[0].key, self.education)

    def track(self, key: str, *, note: str | None = None, next_step: str | None = None,
              follow_up: str | None = None, applied: str | None = None, round: str | None = None,
              length: str | int | None = None, note_source: str = "you"):
        """Update an application's note, next step, follow-up day, day applied, interview round (an id in
        rounds.ROUNDS) or the meeting's length ("15m", whole minutes: rounds.check_length). None leaves a field as
        it is; an empty string clears it. A note given is the whole text: the entries in it that are new are
        written by `note_source` (see notelog.SOURCES), the ones already there stay as they are."""
        fields = {"note": note, "next_step": next_step, "round": None if round is None else rounds.check(round),
                  "length": None if length is None else rounds.check_length(length)}
        fields = {k: v.strip() or None for k, v in fields.items() if v is not None}
        if follow_up is not None:
            fields["follow_up"] = day(follow_up)
        if applied is not None:
            fields["applied_at"] = day(applied)
        if fields:
            moves = bool({"next_step", "round", "length"} & fields.keys())
            if moves:
                self.sync_rounds(key)  # what the step says now is kept as a round before it changes
            with self.db:
                if note is not None:
                    self._keep_replaced(key, note)
                self.db.execute(f"UPDATE jobs SET {', '.join(f'{k}=?' for k in fields)} WHERE key=?",
                                (*fields.values(), key))
                if note is not None:
                    self._note_sync(key, fields.get("note"), note_source)
            if moves:
                self.sync_rounds(key)

    def set_url(self, key: str, url: str):
        """Give an application added by hand its link: the posting, or the company's careers site once the posting
        is gone (a Workday site's link is enough for its sign-in page). A fetched posting keeps the board's link."""
        job, _ = self.find(key)
        if job.source != MANUAL:
            raise ValueError(f"{job.display_company}: {job.title} comes from its board, which sets its link, so "
                             "jobwatch keeps the board's link (a page you give for it is only read for its text)")
        job.url = _web_link(url)
        with self.db:
            self.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))

    def drop_remote(self, key: str):
        """Take off a remote tag nothing supports, from a job added by hand or from an alert, claiming nothing in its
        place (unlike set_place's on-site, nothing is held: a later card that itself says remote may tag it)."""
        job, _ = self.find(key)
        if job.source != MANUAL:
            raise ValueError(f"{job.display_company}: {job.title} comes from its board, which sets its place")
        job.remote = None
        with self.db:
            self.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))

    def set_place(self, key: str, locations: list[str] | None, remote: bool | None = None):
        """Set where an application added by hand, or a job from an alert or a list, is: its places, and whether it
        is remote (None: as it was, for either). What is given here holds from then on, whatever writes the job
        later: it is kept in place_by_hand, whose triggers put it back. See setplace.py."""
        job, _ = self.find(key)
        if job.source != MANUAL:
            raise ValueError(f"{job.display_company}: {job.title} comes from its board, which sets its place")
        if locations is not None:
            job.locations = list(locations)
        if remote is not None:
            job.remote = remote
        with self.db:
            self._begin_write()
            self.db.execute(
                "INSERT INTO place_by_hand (key, locations, remote, set_at) VALUES (?, ?, ?, ?) ON CONFLICT(key) "
                "DO UPDATE SET locations=coalesce(excluded.locations, locations), "
                "remote=coalesce(excluded.remote, remote), set_at=excluded.set_at",
                (job.key, None if locations is None else json.dumps(job.locations), remote, _now()))
            self.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))

    def knockouts_kept(self) -> set[str]:
        """The jobs you chose to keep in the picks although a must-have you'd answer No to flags them."""
        return {r[0] for r in self.db.execute("SELECT key FROM knockout_kept")}

    def keep_knockout(self, key: str, keep: bool = True) -> bool:
        """Keep a flagged job in the picks anyway (keep), or flag it again; whether that changed anything. KeyError
        for a key that names no job."""
        job, _ = self.find(key)
        with self.db:
            if keep:
                done = self.db.execute("INSERT OR IGNORE INTO knockout_kept (key, kept_at) VALUES (?, ?)",
                                       (job.key, _now()))
            else:
                done = self.db.execute("DELETE FROM knockout_kept WHERE key=?", (job.key,))
        return done.rowcount > 0

    def replace_text(self, key: str, text: str):
        """Replace the posting text kept for a job from its board with a fuller one read again (a text that was
        read while the page was only partly served), keeping everything else about it."""
        job, _ = self.find(key)
        job.description = text.strip()
        with self.db:
            self.db.execute("UPDATE jobs SET data=?, slim=NULL WHERE key=?", (json.dumps(job.to_dict()), job.key))

    def set_description(self, key: str, text: str, posting: Job | None = None):
        """Give an application added by hand the posting's text, pasted (found later, or from a copy once the
        posting is gone), so it can be scored and prepped. The pay is read from it if none is set, and the
        posting kept with the application is replaced: what was kept had no text to keep. With `posting` (the
        job read from its link later), its pay, places, remote flag, department and posted day fill in what
        the application has none of, and its pay and day replace ones only a job site showed (pagecard.py). A job
        from a board takes text only when its board gave none (a VC portfolio board lists a job with its link
        alone); it never changes the board's link."""
        job, rec = self.find(key)
        if job.source != MANUAL and job.description.strip():
            raise ValueError(f"{job.display_company}: {job.title} comes from its board, which gave its text, so "
                             "jobwatch keeps that")
        job.description = without_site_chrome(text.strip())
        if posting:
            if posting.salary_min is not None and (job.salary_min is None or job.pay_from_card):
                job.set_pay(posting.salary_min, posting.salary_max, posting.currency, posting.pay_per)
            job.locations = job.locations or list(posting.locations)
            job.remote = posting.remote if job.remote is None else job.remote
            job.department = job.department or posting.department
            if posting.posted and (not job.posted or job.posted_approx):
                job.posted, job.posted_approx = posting.posted, posting.posted_approx
        if (job.salary_min is None or (posting and job.pay_from_card)) and (pay := parse_pay(job.description)):
            job.set_pay(*pay[:2], "USD", pay[2], read="text")
        with self.db:
            # slim=NULL: text dropped by prune that is read again stays (sync keeps a slim job's text dropped)
            self.db.execute("UPDATE jobs SET data=?, slim=NULL WHERE key=?", (json.dumps(job.to_dict()), job.key))
        if self.name_employer(job.key):
            job = self.find(job.key)[0]
        kept = self.package(job.key)
        if rec["status"] in STAGES or (kept.dir / POSTING).is_file():  # applied before, queued again for a reposting
            kept.keep_posting(job, again=True)

    def posted_rows(self) -> list[sqlite3.Row]:
        """Every job's posting date and how it came in, no posting's text read: what posteddates.py looks through."""
        return self.db.execute("SELECT key, source, company, json_extract(data, '$.posted') AS posted, "
                               "json_extract(data, '$.posted_approx') AS posted_approx, first_seen, last_seen, "
                               "coalesce(json_extract(data, '$.description'), '') <> '' AS has_text, closed, status, "
                               "via, seen_from, alert_url FROM jobs").fetchall()

    def reset_posted(self, key: str, was: str, posted: datetime | None) -> bool:
        """Replace a job's posting date (None: unknown) when it still is `was`, as stored; nothing else on the job
        changes. False when the date has changed since it was read."""
        with self.db:
            self._begin_write()
            row = self.db.execute("SELECT data FROM jobs WHERE key=?", (key,)).fetchone()
            data = json.loads(row["data"]) if row else {}
            if not row or data.get("posted") != was:
                return False
            data["posted"] = posted.isoformat() if posted else None
            self.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(data), key))
        return True

    def read_pay(self, key: str, text: str | None = None) -> bool:
        """Read the posted pay again from the job's saved text, when it has none (a pay that is there is never
        changed: it may be a board's, or set by hand). `text`: read it from this instead (the posting's page read
        again, with the pay its header shows), leaving the saved text as it is. True when one was found and kept."""
        job, rec = self.find(key)
        # (the saved text has the fit scorer's reading of it, when it has one: aifields.py)
        fit = self.reading_of(key) if text is None else None
        posting = job.description if text is None else text
        if fit and job.pay_read != modelpay.MODEL and modelpay.keep(job, fit):
            pass  # the scorer's own read: replaces a pattern's (modelpay.py)
        elif job.salary_min is not None or not (pay := parse_pay(posting)):
            return False
        else:
            job.set_pay(*pay[:2], "USD", pay[2], read="text")
        with self.db:
            self.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))
        kept = self.package(job.key)
        if rec["status"] in STAGES or (kept.dir / POSTING).is_file():
            kept.keep_posting(job, again=True)
        return job.salary_min is not None

    def fill_card_facts(self, key: str, pay: tuple[int, int, str] | None, posted: datetime | None,
                        where: str) -> list[str]:
        """Keep what a job site showed beside a posting (pagecard.py) on a job added by hand or from an alert or a
        list: the pay (low, high, per) and about when it was posted, each only where the job has none, so a board's
        or a stated figure is never changed. A job from a board is left alone: its board says. `where` says, in the
        note, where it was seen. Returns what was set, in words."""
        job, rec = self.find(key)
        if job.source != MANUAL:
            return []
        said = []
        if pay and job.salary_min is None:
            job.set_pay(*pay[:2], "USD", pay[2])
            if job.salary_min is not None:
                job.pay_from_card = True
                said.append(f"posted pay {job.pay()}")
        if posted and not job.posted:
            job.posted, job.posted_approx = posted, True
            said.append(f"posted about {posted.date().isoformat()}")
        if not said:
            return []
        self.update(job)
        self.add_note(job.key, f"Set {' and '.join(said)}, from {where}")
        kept = self.package(job.key)
        if rec["status"] in STAGES or (kept.dir / POSTING).is_file():
            kept.keep_posting(job, again=True)
        return said

    def would_replace(self, key: str, new: str | None) -> int:
        """How many characters of the job's note setting it to `new` would drop: 0 when `new` is None (the note stays),
        when there's no note, or when `new` keeps it (add_note writes the note followed by a line)."""
        row = self.db.execute("SELECT note FROM jobs WHERE key=?", (key,)).fetchone()
        old = (row["note"] or "").strip() if row else ""
        return 0 if new is None or not old or new.strip().startswith(old) else len(old)

    def _keep_replaced(self, key: str, new: str | None):
        """Before a note is replaced (not added to), keep the one there in note_history, so `jobwatch notes KEY --undo`
        brings it back: `mark --note` once wiped four applications' long histories at once."""
        if self.would_replace(key, new):
            old = self.db.execute("SELECT note FROM jobs WHERE key=?", (key,)).fetchone()["note"]
            self.db.execute("INSERT INTO note_history (key, note, replaced_at) VALUES (?, ?, ?)", (key, old, _now()))

    def note_history(self, key: str) -> list[dict]:
        """The notes replaced on this job, newest first: id, note, replaced_at."""
        return [dict(r) for r in self.db.execute(
            "SELECT id, note, replaced_at FROM note_history WHERE key=? ORDER BY id DESC", (key,))]

    def undo_note(self, key: str) -> tuple[str, int]:
        """Bring back the note the last replacement dropped. The note there now goes into the history in its place, so
        undoing again goes back. Returns the note restored and the length of the note it replaced."""
        job, rec = self.find(key)
        if not (history := self.note_history(job.key)):
            raise ValueError(f"{job.key} has no replaced note to bring back")
        last = history[0]
        with self.db:
            self.db.execute("DELETE FROM note_history WHERE id=?", (last["id"],))
        self.track(job.key, note=last["note"])
        return last["note"], len((rec.get("note") or "").strip())

    def reword_note(self, key: str, old: str, new: str, dry_run: bool = False) -> tuple[str, str]:
        """Change one passage of a job's note and leave every other character as it is (a sentence that reads as
        something it isn't, a typo). The passage has to be there exactly once. The note as it was goes to the history,
        so `notes KEY --undo` brings it back. Returns the note before and after."""
        job, rec = self.find(key)
        before = rec.get("note") or ""
        if not old.strip() or not new.strip():
            raise ValueError("give the passage as it is and what it should say")
        if (found := before.count(old)) != 1:
            raise ValueError(f"{job.key}: that passage is in the note {found} times, not once: nothing changed")
        after = before.replace(old, new)
        if after != before and not dry_run:
            with self.db:
                self.db.execute("INSERT INTO note_history (key, note, replaced_at) VALUES (?, ?, ?)",
                                (job.key, before, _now()))
                self.db.execute("UPDATE jobs SET note=? WHERE key=?", (after, job.key))
                self._note_sync(job.key, after, "you")
        return before, after

    def add_note(self, key: str, text: str, source: str = "jobwatch"):
        """Add a dated entry to the note, keeping what's there (the recruiter's name, what was said before). A line
        that starts with its own date keeps that one: news recorded a few days late. `source` says who wrote it
        (notelog.SOURCES): "jobwatch" for what jobwatch records by itself; "you" for the person's own (the page, the
        CLI, an agent acting for them), "email" for a status email's, "round" for an interview round's."""
        text = text.strip()
        if not text:
            return
        _, rec = self.find(key)
        line = text if re.match(r"\d{4}-\d{2}-\d{2}\b", text) else f"{date.today().isoformat()}: {text}"
        self.track(key, note=f"{rec['note']} {line}" if rec.get("note") else line, note_source=source)

    # -- interview rounds (timeline.py): structured records, one row for each round of an application

    def rounds_for(self, keys: list[str] | None = None) -> dict[str, list[dict]]:
        """The stored rounds by job key (all jobs when `keys` is None), oldest first: id, kind, state, day, time,
        length, who, mode, outcome, note, source."""
        out: dict[str, list[dict]] = {}
        where, args = ("", ()) if keys is None else (f" WHERE key IN ({','.join('?' * len(keys))})", tuple(keys))
        for r in self.db.execute(f"SELECT * FROM interview_rounds{where} ORDER BY day IS NULL, day, time, id", args):
            out.setdefault(r["key"], []).append({k: r[k] for k in r.keys() if k not in ("key", "created_at")})
        return out

    def get_round(self, key: str, round_id: int) -> dict:
        row = self.db.execute("SELECT * FROM interview_rounds WHERE id=? AND key=?", (round_id, key)).fetchone()
        if not row:
            raise ValueError(f"{key} has no round {round_id}")
        return dict(row)

    @staticmethod
    def _round_fields(fields: dict) -> dict:
        """The round fields as stored, checked: kind (rounds.ROUNDS or ""), state, day, time (HH:MM), length (minutes),
        who, mode, outcome, note, final (the last round of the process: stored as 0 or 1). Only the ones given."""
        from . import timeline  # a function-level import: timeline reads ics, which reads this module
        out = {}
        for name, value in fields.items():
            if value is None:
                continue
            if name == "kind":
                out[name] = rounds.check(value)
            elif name == "state":
                if value not in timeline.STATES:
                    raise ValueError(f"state must be one of {', '.join(timeline.STATES)}")
                out[name] = value
            elif name == "day":
                out[name] = day(value)
            elif name == "time":
                out[name] = timeline.clock(value)
            elif name == "length":
                out[name] = int(rounds.check_length(value) or 0) or None
            elif name in ("who", "mode", "outcome", "note"):
                out[name] = " ".join(str(value).split())
            elif name == "final":
                out[name] = int(bool(value))
            else:
                raise ValueError(f"unknown round field {name!r}")
        return out

    def add_round(self, key: str, source: str = "you", **fields) -> int:
        """Record a round of an application (kind, state, day, time, length, who, mode, outcome, note). A round
        added as done needs a day; one with a state left out is scheduled, or done when its day is past."""
        clean = self._round_fields(fields)
        if "state" not in clean:
            clean["state"] = "done" if clean.get("day") and clean["day"] < date.today().isoformat() else "scheduled"
        if clean["state"] == "done" and not clean.get("day"):
            raise ValueError("a round that is done needs the day it was held")
        cols = {"kind": "", "day": None, "time": "", "length": None, "who": "", "mode": "", "outcome": "",
                "note": "", "final": 0, **clean}
        with self.db:
            cur = self.db.execute(
                f"INSERT INTO interview_rounds (key, source, created_at, {', '.join(cols)}) "
                f"VALUES (?, ?, ?, {', '.join('?' * len(cols))})", (key, source, _now(), *cols.values()))
        return cur.lastrowid

    def edit_round(self, key: str, round_id: int, **fields) -> dict:
        """Change a round's fields; a round proposed from the notes (source inferred) becomes the person's own,
        and so does one from the next step once its day or time is changed. Returns the round."""
        old, clean = self.get_round(key, round_id), self._round_fields(fields)
        if clean.get("state") == "done" and not (clean.get("day") or old["day"]):
            raise ValueError("a round that is done needs the day it was held")
        if not clean:
            return old
        own = old["source"] == "inferred" or (old["source"] == "next_step" and bool(
            {"day", "time"} & {k for k, v in clean.items() if v != old[k]}))
        with self.db:
            self.db.execute(f"UPDATE interview_rounds SET {', '.join(f'{k}=?' for k in clean)}"
                            f"{', source=?' if own else ''} WHERE id=?",
                            (*clean.values(), *(("you",) if own else ()), round_id))
        return self.get_round(key, round_id)

    def finish_round(self, key: str, round_id: int, outcome: str = "", note: str | None = None) -> dict:
        """Mark a round done (it happened), with how it went."""
        old = self.get_round(key, round_id)
        return self.edit_round(key, round_id, state="done", outcome=outcome or None, note=note,
                               day=None if old["day"] else date.today().isoformat())

    def delete_round(self, key: str, round_id: int):
        """Delete a round the person doesn't want: its day and kind are remembered, so the notes that say it was held
        don't propose it again."""
        old = self.get_round(key, round_id)
        with self.db:
            self.db.execute("DELETE FROM interview_rounds WHERE id=?", (round_id,))
        if old["day"]:
            self.decline_rounds([(key, old["day"], old["kind"])], "deleted")

    def decline_rounds(self, items: list[tuple[str, str, str]], why: str):
        """Remember rounds the person said no to, each (job key, day, kind): `why` is "deleted" (they removed the
        round, so its line doesn't propose it again; it stays deleted). "dismissed" rows are what an earlier version
        kept when an unasked offer was put away; nothing reads them now."""
        with self.db:
            self.db.executemany(
                "INSERT INTO round_declined (key, day, kind, why, at) VALUES (?, ?, ?, ?, ?) ON CONFLICT "
                "(key, day, kind) DO UPDATE SET why=excluded.why, at=excluded.at WHERE round_declined.why!='deleted'",
                [(*item, why, _now()) for item in items])

    def declined_rounds(self, keys: list[str] | None = None, why: str | None = None) -> dict[str, list[dict]]:
        """The rounds said no to, by job key (all jobs when `keys` is None; only those with this `why`, when given):
        day, kind, why."""
        out: dict[str, list[dict]] = {}
        wanted = None if keys is None else set(keys)
        for r in self.db.execute("SELECT key, day, kind, why FROM round_declined"):
            if (wanted is None or r["key"] in wanted) and (why is None or r["why"] == why):
                out.setdefault(r["key"], []).append({"day": r["day"], "kind": r["kind"], "why": r["why"]})
        return out

    def sync_rounds(self, key: str):
        """Keep the meetings the application's next step names as scheduled rounds (source next_step). A scheduled
        round of the step that the step no longer names became done when its time has passed (the step was
        replaced by what came after), else it was moved or dropped and goes. Running it again changes nothing."""
        from . import timeline
        row = self.db.execute(f"{_ROW} WHERE key=?", (key,)).fetchone()
        if not row:
            return
        rec = {k: row[k] for k in row.keys() if k != "data"}
        live, now = timeline.live_meetings(rec), datetime.now()
        mine = [r for r in self.rounds_for([key]).get(key, []) if r["source"] == "next_step"]
        with self.db:
            for r in mine:
                if r["state"] == "scheduled" and not any(timeline._same(r, m) for m in live):
                    if timeline.held(r, now):
                        self.db.execute("UPDATE interview_rounds SET state='done' WHERE id=?", (r["id"],))
                    else:
                        self.db.execute("DELETE FROM interview_rounds WHERE id=?", (r["id"],))
            for m in live:
                if m["day"] is None:
                    continue  # no day to keep: shown from the step while it stands, kept once it has one
                have = next((r for r in self.rounds_for([key]).get(key, []) if timeline._same(r, m)), None)
                if not have:
                    self.db.execute(
                        "INSERT INTO interview_rounds (key, kind, state, day, time, length, who, mode, source, "
                        "created_at) VALUES (?, ?, 'scheduled', ?, ?, ?, ?, ?, 'next_step', ?)",
                        (key, m["kind"], m["day"], m["time"], m["length"], m["who"], m["mode"], _now()))
                elif have["state"] == "scheduled" and have["source"] == "next_step":
                    self.db.execute("UPDATE interview_rounds SET kind=?, length=? WHERE id=?",
                                    (m["kind"] or have["kind"], m["length"], have["id"]))

    def snooze(self, key: str, days: int = 7) -> str:
        """Push an open application's follow-up day `days` out from today, leaving its stage alone, and note it
        ("Snoozed 7 days": quiet.py doesn't count that line as news, so a snoozed application stays quiet).
        Returns the new day."""
        job, rec = self.find(key, prefer_open=True)
        if rec["status"] not in STAGES or rec["status"] in ENDED:
            raise ValueError(f"{job.key} isn't an open application ({rec['status']})")
        if days < 1:
            raise ValueError("snooze for at least a day")
        until = day(f"+{days}")
        self.add_note(job.key, f"Snoozed {days} day{'s' * (days != 1)}: follow up {until}.")
        self.track(job.key, follow_up=until)
        return until

    def follow_up_done(self, key: str) -> dict:
        """The follow-up is done: a dated line in the note says which one, and the follow-up day is cleared (the next
        one, if any, is for the person to pick). Returns {"follow_up": the day it was, "line": the line added}, which
        is what follow_up_undo takes back."""
        job, rec = self.find(key, prefer_open=True)
        if not (due := rec.get("follow_up")):
            raise ValueError(f"{job.key} has no follow-up day")
        was = date.fromisoformat(due)  # said in words: an ISO day in the line would read as a second dated entry
        line = f"{date.today().isoformat()}: Followed up (it was due {was:%b} {was.day})."
        self.add_note(job.key, line)
        self.track(job.key, follow_up="")
        return {"follow_up": due, "line": line}

    def follow_up_undo(self, key: str, line: str, follow_up: str):
        """Take back follow_up_done: its line comes out of the note and the follow-up day is the one it was (whatever
        was picked since)."""
        job, rec = self.find(key, prefer_open=True)
        note = rec.get("note") or ""
        if not line or line not in note:
            raise ValueError("the note has changed since: nothing to undo")
        before, _, after = note.rpartition(line)
        left = f"{before.rstrip()} {after.lstrip()}" if before.strip() and after.strip() else (before + after).strip()
        self.track(job.key, note=left, follow_up=follow_up)

    def add(self, company: str, title: str, url: str = "", status: str = "applied", applied: str | None = None,
            location: str = "", note: str | None = None, next_step: str | None = None,
            follow_up: str | None = None, description: str = "", came: str = "") -> Job:
        """Track a job found somewhere jobwatch doesn't read (a referral, a recruiter, LinkedIn...): an application,
        or one to consider (status queued). description: the posting's text, pasted, so it can be scored. came: where
        it was found, when something more is known than that you added it by a link, a paste or by hand."""
        company, title, url = company.strip(), title.strip(), _web_link(url)
        if not company or not title:
            raise ValueError("an application needs a company and a job title")
        self._titles.clear()
        if status not in STATUSES:
            raise ValueError(f"status must be one of {', '.join(STATUSES)}")
        if url and (row := self.db.execute("SELECT key FROM jobs WHERE json_extract(data, '$.url')=?",
                                            (url,)).fetchone()):
            raise ValueError(f"already tracked as {row['key']}: update that one instead")
        board, base = _slug(company), _slug(title)
        taken = {r["key"] for r in self.db.execute("SELECT key FROM jobs WHERE source=? AND company=?",
                                                    (MANUAL, board))}
        taken |= {r["old"] for r in self.db.execute("SELECT old FROM merged_keys")}  # still stands for its merge
        id_, n = base, 1
        while f"{MANUAL}:{board}:{id_}" in taken:
            n += 1
            id_ = f"{base}-{n}"
        job = Job(source=MANUAL, company=board, id=id_, title=title, url=url, company_name=company,
                  locations=[location.strip()] if location.strip() else [],
                  description=without_site_chrome(description.strip()))
        if job.description and (pay := parse_pay(job.description)):
            job.set_pay(*pay[:2], "USD", pay[2], read="text")
        now = _now()
        how = came or ("link" if url else "pasted" if job.description else "hand")
        with self.db:
            self.db.execute("INSERT INTO jobs (key, source, company, data, first_seen, last_seen, seen_from) VALUES "
                            "(?, ?, ?, ?, ?, ?, ?)", (job.key, MANUAL, board, json.dumps(job.to_dict()), now, now,
                                                      json.dumps([origin.entry(how, now, url)])))
        self.set_status([job.key], status, note, on=applied)
        self.track(job.key, next_step=next_step, follow_up=follow_up)
        if self.name_employer(job.key):
            job = self.find(job.key)[0]
        return job

    def linked(self, job: Job, boards: list[tuple[str, str]] | None = None) -> Job | None:
        """For an application added by hand, the posting a watched board has for the same job: same company, and
        the requisition id in the title or link ("R0123456", "REQ-4711", "Job 20769") is the posting's id.
        boards: look only on these (source, company) boards, each found by its index."""
        if job.source != MANUAL:
            return None
        found = {}
        boards_ = None if boards is None else {f"{source}:{company}:" for source, company in boards}
        for req in {m.group(1).upper() for m in _REQ.finditer(f"{' '.join(job.titles)} {job.url} {job.id}")}:
            digits = re.sub(r"\D", "", req)
            # The key (source:company:id) ends in the posting's id. Only the keys are read first, from the key's own
            # index (a filter on another column would read every row of a big table), and a posting's JSON is read
            # only when its source, board and id fit.
            keys = [k for (k,) in self.db.execute("SELECT key FROM jobs WHERE key LIKE ?", (f"%{digits}%",))
                    if (parts := k.split(":", 2))
                    and (parts[0] != MANUAL if boards_ is None else f"{parts[0]}:{parts[1]}:" in boards_)
                    and _same_req(req, parts[-1])]
            rows = [r for k in keys for r in self.db.execute("SELECT data FROM jobs WHERE key=?", (k,))]
            for r in rows:
                other = Job.from_dict(json.loads(r["data"]))
                same_company = job.company.replace("-", "") in (_slug(other.display_company).replace("-", "")
                                                                + other.company.replace("-", ""))
                if same_company and _same_req(req, other.id):
                    found[other.key] = other
        return next(iter(found.values())) if len(found) == 1 else None

    def candidate_home(self, job: Job) -> str | None:
        """The company's page for checking an application's status (Workday), from the job's link or, for one
        added by hand without a link, from the posting it's linked to by requisition id."""
        return candidate_home(job.url) or ((other := self.linked(job)) and candidate_home(other.url)) or None

    def score(self, key: str, resume: str) -> dict | None:
        """The job's newest fit score, whatever resume made it; stale (see scorestate.flag) when it was made under
        an older resume than `resume` or marked. A new resume doesn't hide it: scoring it again is a decision (see
        scorestate). A kept score has its source's day: of the two, the one saved later (the kept one) is the newest."""
        row = self.db.execute(f"SELECT resume, result FROM scores WHERE key=? AND {_SCORED} "
                              "ORDER BY scored_at DESC, rowid DESC LIMIT 1", (key,)).fetchone()
        if not row:
            return None
        fit = scorestate.flag(gaptier.annotate(scoreread.as_read(json.loads(row["result"]), self.education),
                                               self.gap_rules, gapjudge.load(self.path) if self.gap_rules else None),
                              row["resume"], resume_family(resume), scorestate.kept_map(self.db),
                              scorestate.marks(self.db, [key]).get(key))
        ev = self._story_evidence([key]).get(key)
        return storyfit.annotate(fit, json.loads(ev), self.story_fit) if ev else fit

    def reading_of(self, key: str) -> dict | None:
        """The job's newest fit score with only its stored reading of the posting (aireading.py): what the places
        that read a posting's pay, place or must-haves take the model's answer from, with no resume to name."""
        row = self.db.execute(f"SELECT result FROM scores WHERE key=? AND {_SCORED} "
                              "ORDER BY scored_at DESC, rowid DESC LIMIT 1", (key,)).fetchone()
        reading = json.loads(row["result"]).get("reading") if row else None
        return {"reading": reading} if reading else None

    def scores(self, resume: str, keys: list[str] | None = None) -> Scores:
        """Every job's newest fit score by job key, one query for a whole list of jobs (see score). `keys`: only
        these jobs' (the filter pass judging the few jobs a write touched, not every score again)."""
        return Scores({r["key"]: (r["result"], r["resume"]) for r in self.newest_scores(keys)}, self.education, resume,
                      scorestate.kept_map(self.db), scorestate.marks(self.db), self._story_evidence(keys),
                      self.story_fit, self.gap_rules, gapjudge.load(self.path) if self.gap_rules else None)

    def _story_evidence(self, keys: list[str] | None = None) -> dict[str, str]:
        """The stored story evidence (storyfit.check) by job key, as JSON text: of these jobs, or of every job."""
        try:
            if keys is None:
                return {r["key"]: r["result"] for r in self.db.execute("SELECT key, result FROM story_evidence")}
            marks = ",".join("?" * len(keys))
            return {r["key"]: r["result"] for r in self.db.execute(
                f"SELECT key, result FROM story_evidence WHERE key IN ({marks})", keys)}
        except sqlite3.OperationalError:  # a read-only open of a file from before story evidence
            return {}

    def story_evidence(self, key: str) -> dict | None:
        """One job's stored story evidence (storyfit.check), or None."""
        ev = self._story_evidence([key]).get(key)
        return json.loads(ev) if ev else None

    def save_story_evidence(self, key: str, evidence: dict | None):
        """Keep what the story check found for a job, beside its fit score (never in it); None removes it."""
        with self.db:
            if evidence and evidence.get("items"):
                self.db.execute("INSERT OR REPLACE INTO story_evidence (key, result, checked_at) VALUES (?, ?, ?)",
                                (key, json.dumps(evidence), _now()))
            else:
                self.db.execute("DELETE FROM story_evidence WHERE key=?", (key,))

    def newest_scores(self, keys: list[str] | None = None) -> list[sqlite3.Row]:
        """Per job with a score, its newest: key, resume (the id it was made under), result (JSON), score and
        scored_at. On a tie of day (a kept score, see score) the one saved later. `keys`: only these jobs'."""
        only = f" AND key IN ({','.join('?' * len(keys))})" if keys is not None else ""
        return self.db.execute(
            f"SELECT key, resume, result, json_extract(result, '$.score') AS score, scored_at FROM ("
            f"SELECT *, ROW_NUMBER() OVER (PARTITION BY key ORDER BY scored_at DESC, rowid DESC) AS n "
            f"FROM scores WHERE {_SCORED}{only}) WHERE n=1", list(keys or ())).fetchall()

    def open_scores(self) -> list[float]:
        """The newest fit score of every job whose posting isn't marked closed, in one query: what a score's standing
        among your own jobs is counted from (fitstanding.py)."""
        return [r[0] for r in self.db.execute(
            f"SELECT json_extract(s.result, '$.score') FROM (SELECT key, result, ROW_NUMBER() OVER (PARTITION BY key "
            f"ORDER BY scored_at DESC, rowid DESC) AS n FROM scores WHERE {_SCORED}) s "
            f"JOIN jobs j ON j.key = s.key WHERE s.n = 1 AND j.closed IS NULL") if r[0] is not None]

    def drop_incomplete_scores(self, resume: str) -> list[str]:
        """Remove this resume's current scores whose model left requirements unjudged (see score.unjudged), saved
        before such results counted as failures, so the jobs are scored again. Returns their keys."""
        return self._drop_scores(resume, lambda fit: bool(unjudged(fit.get("flags"))))

    def drop_kept_scores(self, resume: str) -> list[str]:
        """Remove this resume's current scores that keep_old_scores kept from an earlier scorer, so the jobs are
        scored by the one in use (until then their old score shows as stale). Returns their keys."""
        return self._drop_scores(resume, lambda fit: "kept_from" in fit)

    def _drop_scores(self, resume: str, drop: Callable[[dict], bool]) -> list[str]:
        keys = [r["key"] for r in self.db.execute("SELECT key, result FROM scores WHERE resume=?", (resume,))
                if drop(json.loads(r["result"]))]
        with self.db:
            self.db.executemany("DELETE FROM scores WHERE key=? AND resume=?", [(k, resume) for k in keys])
        return keys

    def keep_old_scores(self, resume: str, scorer: str = "") -> tuple[int, str]:
        """Make the scores one earlier scorer made for this resume and prompts current scores for `resume`, for a
        scorer change that doesn't change what a score means (a prompt reordered for caching): those jobs aren't
        scored again, and the rest are scored by the new scorer as usual. Only that one scorer's scores are kept,
        so ones from a scorer replaced on purpose stay set aside. `scorer` is its id (the 8 characters after
        "scorer-"); by default the one in use just before, which made the newest of the old scores. A kept score
        keeps the day it was made and says, under "kept_from", which resume id made it. Jobs already scored are
        left alone. Returns how many were kept, and the scorer they came from ("" when there was none)."""
        family = resume_family(resume)
        old = [dict(r) for r in self.db.execute(
            f"SELECT key, resume, result, scored_at FROM scores WHERE resume!=? AND resume LIKE ? AND {_SCORED} "
            f"ORDER BY scored_at", (resume, ":".join(family.split(":")[:2]) + "%"))
            if resume_family(r["resume"]) == family]
        if not scorer:
            ids = [m.group(1) for r in old if (m := re.search(r":scorer-([0-9a-f]{8})", r["resume"]))]
            scorer = ids[-1] if ids else ""
        if not scorer:
            return 0, ""
        current = {r["key"] for r in self.db.execute("SELECT key FROM scores WHERE resume=?", (resume,))}
        newest = {r["key"]: r for r in old if f":scorer-{scorer}" in r["resume"] and r["key"] not in current}
        kept = [(key, resume, json.dumps({**json.loads(r["result"]), "kept_from": r["resume"]}), r["scored_at"])
                for key, r in newest.items()]
        with self.db:
            self.db.executemany("INSERT INTO scores (key, resume, result, scored_at) VALUES (?, ?, ?, ?)", kept)
        return len(kept), scorer

    def add_scores(self, rows: list[tuple[str, str, dict, str]]):
        """Save scores made from others without a model (key, resume id, result, when the source was made: see
        recompute.py), in one transaction. Unlike save_score, a mark or failure on the job stays: no model judged
        it again."""
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO scores (key, resume, result, scored_at) VALUES (?, ?, ?, ?)",
                                [(key, resume, json.dumps(result), at) for key, resume, result, at in rows])

    def drop_recomputed_scores(self, tag: str = "") -> int:
        """Remove every score recompute.py saved, so the ones they were made from are each job's newest again (the
        undo of `scores --recompute --apply`); with a tag, only those of that run (`--years-short`). Returns how
        many."""
        where, args = "json_extract(result, '$.recomputed') = 1", ()
        if tag:
            where, args = where + " AND json_extract(result, '$.recomputed_for') = ?", (tag,)
        with self.db:
            return self.db.execute(f"DELETE FROM scores WHERE {where}", args).rowcount

    def save_score(self, key: str, resume: str, result: dict):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO scores (key, resume, result, scored_at) VALUES (?, ?, ?, ?)",
                            (key, resume, json.dumps(result), _now()))
            self.db.execute("DELETE FROM score_failures WHERE key=? AND resume=?", (key, resume))
            self.db.execute("DELETE FROM score_stale WHERE key=?", (key,))  # scored again: no longer marked
        if aireading.asks(result, "employer") and self.has(key):
            self.name_employer(key, result)
        if aireading.asks(result, "pay") and self.has(key):
            self.keep_model_pay(key, result)

    def keep_model_pay(self, key: str, fit: dict | None) -> bool:
        """Keep the pay the fit scorer's reading gives as the job's (modelpay.py): no model call, only what a score
        already holds. True when the job's pay changed."""
        job, rec = self.find(key)
        if not modelpay.keep(job, fit):
            return False
        with self.db:
            self.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(job.to_dict()), job.key))
        kept = self.package(job.key)
        if rec["status"] in STAGES or (kept.dir / POSTING).is_file():
            kept.keep_posting(job, again=True)
        return True

    def save_score_failure(self, key: str, resume: str, model: str, error: str):
        """A job that failed to score for this resume (and prompts) with this model, and why, so a restart doesn't
        try it again at once (see score_failures)."""
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO score_failures (key, resume, model, error, failed_at) "
                            "VALUES (?, ?, ?, ?, ?)", (key, resume, model, error, _now()))

    def score_failures(self, resume: str, model: str, within: timedelta) -> dict[str, str]:
        """{job key: error} for the jobs that failed to score for this resume with this model in the last `within`.
        A new resume, edited prompts, another model or the time passing leaves a job out: it's tried again."""
        since = (datetime.now(UTC) - within).isoformat(timespec="microseconds")
        return {r["key"]: r["error"] for r in self.db.execute(
            "SELECT key, error FROM score_failures WHERE resume=? AND model=? AND failed_at>=?",
            (resume, model, since))}

    def add_score_usage(self, backend: str, jobs: int, day: date | None = None):
        """Count jobs scored with this backend on this local day (default today), for scoring.daily."""
        if jobs:
            with self.db:
                self.db.execute("INSERT INTO score_usage (day, backend, jobs) VALUES (?, ?, ?) ON CONFLICT (day, "
                                "backend) DO UPDATE SET jobs = jobs + excluded.jobs",
                                ((day or date.today()).isoformat(), backend, jobs))

    def set_scorer_down(self, scorer: str, reason: str, until: datetime):
        """A scoring chain step ("backend:model") that can't score until `until` (out of credit or quota): it's
        skipped without a call until then, and Settings shows it paused, with why."""
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self.db:
            self.db.execute("INSERT INTO scorer_down (scorer, reason, since, until) VALUES (?, ?, ?, ?) ON CONFLICT "
                            "(scorer) DO UPDATE SET reason = excluded.reason, until = excluded.until",
                            (scorer, reason, now, until.astimezone(UTC).isoformat(timespec="seconds")))

    def flag(self, name: str):
        """What was kept under this name (set_flag), or None."""
        row = self.db.execute("SELECT value FROM flags WHERE name=?", (name,)).fetchone()
        return json.loads(row["value"]) if row else None

    def set_flag(self, name: str, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO flags (name, value) VALUES (?, ?)", (name, json.dumps(value)))

    def clear_scorer_down(self, scorer: str):
        with self.db:
            self.db.execute("DELETE FROM scorer_down WHERE scorer=?", (scorer,))

    def scorers_down(self, now: datetime | None = None) -> dict[str, dict]:
        """{scorer: {reason, since, until}} for the steps (and pools: pool:<name>) paused now, read from the state
        file at each call: a pause outlives a restart, and one whose time is up (the wall clock past its UTC `until`)
        is left out, so it is tried again with nothing to clear. A row whose time can't be read counts as no pause:
        the step is tried, and a refusal pauses it again properly."""
        now = now or datetime.now(UTC)
        down = {}
        for r in self.db.execute("SELECT * FROM scorer_down"):
            try:
                until = datetime.fromisoformat(r["until"])
                until = until if until.tzinfo else until.replace(tzinfo=UTC)
                if until > now:
                    down[r["scorer"]] = {"reason": r["reason"], "since": r["since"],
                                         "until": until.astimezone(UTC).isoformat(timespec="seconds")}
            except (TypeError, ValueError):
                continue
        return down

    def score_usage(self, backend: str, day: date | None = None) -> int:
        """Jobs scored with this backend on this local day (default today)."""
        row = self.db.execute("SELECT jobs FROM score_usage WHERE day=? AND backend=?",
                              ((day or date.today()).isoformat(), backend)).fetchone()
        return row["jobs"] if row else 0

    def add_score_skipped(self, key: str, why: str, by: str = "", day: date | None = None):
        """A scoring call spared because the job's posting is closed (why: 'closed' or 'checking', see
        watch.closed_why), counted once a job a day however often something asked for its score."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO score_skipped (day, key, why, by) VALUES (?, ?, ?, ?)",
                            ((day or date.today()).isoformat(), key, why, by))

    def scores_skipped(self, since: date | None = None) -> dict[str, int]:
        """{why: jobs spared} from this local day on (default: ever), jobs counted once a day each."""
        sql, args = "SELECT why, COUNT(*) AS n FROM score_skipped", ()
        if since:
            sql, args = sql + " WHERE day>=?", (since.isoformat(),)
        return {r["why"]: r["n"] for r in self.db.execute(sql + " GROUP BY why", args)}

    def add_company_usage(self, company: str, jobs: int, day: date | None = None):
        """Count jobs of this company the background scorer scored on this local day (default today), for
        scoring.per_company."""
        if jobs:
            with self.db:
                self.db.execute("INSERT INTO company_usage (day, company, jobs) VALUES (?, ?, ?) ON CONFLICT (day, "
                                "company) DO UPDATE SET jobs = jobs + excluded.jobs",
                                ((day or date.today()).isoformat(), company, jobs))

    def company_usage(self, day: date | None = None) -> dict[str, int]:
        """{company: jobs the background scorer scored} on this local day (default today)."""
        return {r["company"]: r["jobs"] for r in self.db.execute(
            "SELECT company, jobs FROM company_usage WHERE day=?", ((day or date.today()).isoformat(),))}

    def add_score_cost(self, backend: str, model: str, batch: bool, jobs: int, input_tokens: int, output_tokens: int,
                       cache_write_tokens: int = 0, cache_read_tokens: int = 0, day: date | None = None):
        """Tokens a scoring run used (from the API replies), by local day, backend, model and whether it went
        through the Batches API, with the jobs it scored. Prices are applied when read (see scorestats.py)."""
        with self.db:
            self.db.execute(
                "INSERT INTO score_cost (day, backend, model, batch, jobs, input_tokens, output_tokens, "
                "cache_write_tokens, cache_read_tokens) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (day, backend, model, batch) DO UPDATE SET jobs = jobs + excluded.jobs, "
                "input_tokens = input_tokens + excluded.input_tokens, "
                "output_tokens = output_tokens + excluded.output_tokens, "
                "cache_write_tokens = cache_write_tokens + excluded.cache_write_tokens, "
                "cache_read_tokens = cache_read_tokens + excluded.cache_read_tokens",
                ((day or date.today()).isoformat(), backend, model, int(batch), jobs, input_tokens, output_tokens,
                 cache_write_tokens, cache_read_tokens))

    def add_credit_spend(self, day: date, model: str, jobs: int, input_tokens: int, output_tokens: int,
                         cache_write_tokens: int, cache_read_tokens: int, usd: float):
        """What a dated Claude entry in scoring.fallback spent (see credit.py): tokens from the API replies and the
        dollars they come to at list price, by Eastern day and model. The caps are checked against this."""
        with self.db:
            self.db.execute(
                "INSERT INTO credit_spend (day, model, jobs, input_tokens, output_tokens, cache_write_tokens, "
                "cache_read_tokens, usd) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (day, model) DO UPDATE SET "
                "jobs = jobs + excluded.jobs, input_tokens = input_tokens + excluded.input_tokens, "
                "output_tokens = output_tokens + excluded.output_tokens, "
                "cache_write_tokens = cache_write_tokens + excluded.cache_write_tokens, "
                "cache_read_tokens = cache_read_tokens + excluded.cache_read_tokens, usd = usd + excluded.usd",
                (day.isoformat(), model, jobs, input_tokens, output_tokens, cache_write_tokens, cache_read_tokens,
                 usd))

    def credit_spent(self, day: date, since: date | None = None) -> tuple[float, float]:
        """(dollars spent on this day, dollars spent in all, or from `since` on) from the credit ledger, across
        models."""
        today = self.db.execute("SELECT COALESCE(SUM(usd), 0) AS n FROM credit_spend WHERE day=?",
                                (day.isoformat(),)).fetchone()["n"]
        total = self.db.execute("SELECT COALESCE(SUM(usd), 0) AS n FROM credit_spend WHERE day>=?",
                                ((since or date.min).isoformat(),)).fetchone()["n"]
        return float(today), float(total)

    def credit_ledger(self) -> list[dict]:
        """The credit ledger's rows, oldest day first."""
        return [dict(r) for r in self.db.execute("SELECT * FROM credit_spend ORDER BY day, model")]

    def score_costs(self, since: date | None = None) -> list[dict]:
        """The recorded token usage (see add_score_cost) from this local day on (default: all of it)."""
        return [dict(r) for r in self.db.execute("SELECT * FROM score_cost WHERE day>=? ORDER BY day",
                                                 ((since or date.min).isoformat(),))]

    def scored_by_day(self, since: date) -> list[tuple[date, str]]:
        """(local day, scored_by) of every fit score made from this local day on, whatever the resume, for counting
        what each backend scored. Scores kept from an earlier scorer (keep_old_scores) aren't new work."""
        edge = (datetime.combine(since, datetime.min.time()).astimezone() - timedelta(hours=1)).astimezone(
            UTC).isoformat(timespec="microseconds")
        out = []
        for r in self.db.execute("SELECT result, scored_at FROM scores WHERE scored_at>=?", (edge,)):
            day = datetime.fromisoformat(r["scored_at"]).astimezone().date()
            fit = json.loads(r["result"])
            if day >= since and "kept_from" not in fit:
                out.append((day, str(fit.get("scored_by") or "")))
        return out

    def scored_since(self, resume: str, since: date) -> list[tuple[str, datetime, dict]]:
        """(job key, when in local time, the fit) of every score for this resume made from this local day on, the
        newest first; scores kept from an earlier scorer (keep_old_scores) aren't new and are left out."""
        rows = self.db.execute(f"SELECT key, result, scored_at FROM scores WHERE resume=? AND scored_at>=? AND "
                               f"{_SCORED} ORDER BY scored_at DESC", (resume, day_start(since)))
        return [(r["key"], datetime.fromisoformat(r["scored_at"]).astimezone(), fit) for r in rows
                if "kept_from" not in (fit := json.loads(r["result"]))]

    # Drafted prep-sheet answers (see drafts.py): the model's reply as it came, under a hash of everything it was
    # sent, so opening a sheet again doesn't ask again. It's checked again each time it's read.

    def secret(self, name: str) -> str:
        """A random string made the first time it's asked for and kept in this file: it stays the same for as long
        as the state does (the calendar feed's address, which an app subscribes to, relies on that)."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO secrets (name, value) VALUES (?, ?)",
                            (name, secrets.token_urlsafe(24)))
        return self.db.execute("SELECT value FROM secrets WHERE name=?", (name,)).fetchone()[0]

    def draft(self, key: str, inputs: str) -> str | None:
        row = self.db.execute("SELECT reply FROM drafts WHERE key=? AND inputs=?", (key, inputs)).fetchone()
        return row["reply"] if row else None

    def save_draft(self, key: str, inputs: str, reply: str):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO drafts (key, inputs, reply, made_at) VALUES (?, ?, ?, ?)",
                            (key, inputs, reply, _now()))

    def update(self, job: Job, titles: bool = False):
        """Save a recorded job's posting data as it is now (a fetch does this for a watched board's jobs). A title
        the person gave it is the stored one's, whatever this copy holds (it may have been read before the change),
        unless `titles`: the caller read the job just now and means to write its titles too."""
        self._titles.clear()
        with self.db:
            self._begin_write()
            if not titles:
                job.retitle(self._own_titles([job.key]).get(job.key, ""))
            self.db.execute("UPDATE jobs SET data=?, slim=NULL WHERE key=?", (json.dumps(job.to_dict()), job.key))

    def other_company_names(self) -> list[str]:
        """The company names kept apart from the jobs: suggested boards, health notes, people added, profile links."""
        return [r[0] for r in self.db.execute(
            "SELECT name FROM unwatched UNION SELECT name FROM company_health UNION SELECT company FROM added_people "
            "UNION SELECT company FROM profile_links")]

    def rename_company(self, old: str, new: str):
        """Give every job, suggested board, health note, person added, profile link and interviewer's role kept
        under the company name `old` the name `new`. Job keys stay. Where something is already kept under the new
        name, that stays and the old one's is left as it is."""
        self._titles.clear()
        with self.db:
            self._begin_write()
            rows = self.db.execute("SELECT key, data FROM jobs WHERE json_extract(data, '$.company_name')=?",
                                   (old,)).fetchall()
            self.db.executemany("UPDATE jobs SET data=? WHERE key=?",
                                [(json.dumps({**json.loads(r["data"]), "company_name": new}), r["key"]) for r in rows])
            self.db.execute("UPDATE unwatched SET name=? WHERE name=?", (new, old))
            self.db.execute("UPDATE added_people SET company=? WHERE company=?", (new, old))
            self.db.execute("UPDATE OR IGNORE company_health SET company=?, name=? WHERE name=?",
                            (company_key(new), new, old))
            self.db.execute("UPDATE OR IGNORE profile_links SET company_key=?, company=? WHERE company=?",
                            (company_key(new), new, old))
            interviewerdb.rename_company(self.db, old, new, company_key(new))
            applylimit.rename(self.db, old, new)

    # Checks for new jobs: when each ran and what it found, so the page can say when the boards were last checked
    # and the next check can be planned from it, whoever ran the last one (the page, `jobwatch fetch`, MCP).

    def record_fetch(self, boards: int, jobs: int, new: int, errors: dict[str, str], warnings: dict[str, str]):
        with self.db:
            self.db.execute("INSERT INTO fetches (at, boards, jobs, new, errors, warnings) VALUES (?, ?, ?, ?, ?, ?)",
                            (_now(), boards, jobs, new, json.dumps(errors), json.dumps(warnings)))
            self.db.execute("DELETE FROM fetches WHERE rowid NOT IN (SELECT rowid FROM fetches ORDER BY at DESC "
                            "LIMIT ?)", (FETCHES_KEPT,))

    # What jobwatch did on its own or when asked (checked the boards, read job-alert mail, scored jobs, looked up
    # pay), for the page's Activity tab: kind (boards, mail, score, pay), a line saying what happened, whether it
    # worked, detail lines, what started it (by: schedule, page, background; empty when not known), and whether
    # it's worth a look (notable: a strong fit, a mailbox it couldn't read...), which the page tells you about.
    # jobs: the keys of the jobs the entry is about, so the page links it to their cards (a prep sheet's entry,
    # with none given, is about the application its file belongs to: see actjobs.sheet_jobs).

    def log(self, kind: str, text: str, ok: bool = True, detail: list[str] | tuple[str, ...] = (), by: str = "",
            notable: bool = False, jobs: list[str] | tuple[str, ...] | None = None):
        if jobs is None:
            jobs = ()
            if kind == "prep":
                try:
                    rows = list(self.iter_jobs(actjobs.APPLIED, include_closed=True))
                    jobs = [k for s in actjobs.sheets_in(text) for k in actjobs.sheet_jobs(rows, s)]
                except Exception as e:  # a link is a nicety: the entry is still kept
                    print(f"jobwatch: activity not linked: {type(e).__name__}: {e}", file=sys.stderr)
        jobs = list(dict.fromkeys(jobs))[:actjobs.KEPT]
        with self.db:
            self.db.execute("INSERT INTO activity (at, kind, text, ok, detail, by, notable, job_keys) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (_now(), kind, text, int(ok), json.dumps(list(detail)), by, int(notable),
                             json.dumps(jobs)))
            # kept per kind, so hundreds of jobs scored don't push the board checks and emails out
            self.db.execute("DELETE FROM activity WHERE kind=? AND rowid NOT IN (SELECT rowid FROM activity "
                            "WHERE kind=? ORDER BY at DESC LIMIT ?)", (kind, kind, ACTIVITY_KEPT))

    def log_merged(self, kind: str, by: str, since: str, merge) -> None:
        """One Activity entry for what one source does all day: `merge(previous)` gets the newest entry of this kind
        and `by` made at or after `since` (an ISO stamp: its text, ok, detail, notable and job keys), or None, and
        returns the entry's new (text, detail, jobs, notable). The previous one is rewritten, or a first one logged."""
        row = self.db.execute("SELECT rowid, * FROM activity WHERE kind=? AND by=? AND at>=? "
                              "ORDER BY at DESC LIMIT 1", (kind, by, since)).fetchone()
        prev = None if not row else {"text": row["text"], "detail": json.loads(row["detail"]),
                                     "jobs": json.loads(row["job_keys"]), "notable": bool(row["notable"])}
        text, detail, jobs, notable = merge(prev)
        jobs = list(dict.fromkeys(jobs))[:actjobs.KEPT]
        if not row:
            return self.log(kind, text, detail=detail, by=by, notable=notable, jobs=jobs)
        with self.db:
            self.db.execute("UPDATE activity SET text=?, detail=?, notable=?, job_keys=? WHERE rowid=?",
                            (text, json.dumps(list(detail)), int(notable), json.dumps(jobs), row["rowid"]))

    def activity(self, limit: int = 200, kind: str = "", since: str = "", notable: bool = False) -> list[dict]:
        """The newest first: at (ISO), kind, text, ok, detail (lines), by, notable and jobs (the jobs it is about, each
        {key, company, title, status}; one that is gone from the store is left out). kind: only that kind, or those
        kinds ("score,pay"); since: only ones after that time (ISO); notable: only the ones worth a look."""
        kinds = [k for k in kind.split(",") if k]
        among = ",".join("?" * len(kinds)) or "NULL"
        rows = self.db.execute(f"SELECT * FROM activity WHERE (? OR kind IN ({among})) AND at>? AND notable>=? "
                               "ORDER BY at DESC LIMIT ?", (not kinds, *kinds, since, int(notable), limit)).fetchall()
        keys = [json.loads(r["job_keys"]) if "job_keys" in r.keys() else [] for r in rows]
        refs = self.job_refs([k for ks in keys for k in ks])
        return [{"at": r["at"], "kind": r["kind"], "text": r["text"], "ok": bool(r["ok"]),
                 "detail": json.loads(r["detail"]), "by": r["by"], "notable": bool(r["notable"]),
                 "jobs": [refs[k] for k in ks if k in refs]} for r, ks in zip(rows, keys, strict=True)]

    def job_refs(self, keys: list[str]) -> dict[str, dict]:
        """{key: {key, company, title, status}} for the jobs with these keys that are in the store, to name and link
        them (the page: which tab a job's card is on follows its status)."""
        out: dict[str, dict] = {}
        keys = list(dict.fromkeys(keys))
        for i in range(0, len(keys), 500):
            chunk = keys[i:i + 500]
            for r in self.db.execute("SELECT key, company, status, json_extract(data, '$.company_name') AS name, "
                                     "json_extract(data, '$.source') AS source, "
                                     f"json_extract(data, '$.title') AS title FROM jobs WHERE key IN "
                                     f"({','.join('?' * len(chunk))})", chunk):
                out[r["key"]] = {"key": r["key"], "company": shown_company(r["source"], r["company"], r["name"] or ""),
                                 "title": r["title"], "status": r["status"]}
        return out

    def last_fetch(self) -> dict | None:
        """The last check that read at least one board: at (a datetime), boards, jobs, new, and errors and
        warnings (board -> text). One where every board failed (no network) doesn't count: nothing was checked."""
        row = self.db.execute("SELECT * FROM fetches WHERE boards > 0 ORDER BY at DESC LIMIT 1").fetchone()
        if not row:
            return None
        return {"at": datetime.fromisoformat(row["at"]), "boards": row["boards"], "jobs": row["jobs"],
                "new": row["new"], "errors": json.loads(row["errors"]), "warnings": json.loads(row["warnings"])}

    # Whether a board's hosted job pages are up (see sources.Hosted), as last found: (up, when it was checked).

    def hosted_page(self, source: str, board: str) -> tuple[bool, datetime] | None:
        row = self.db.execute("SELECT up, checked_at FROM hosted_pages WHERE source=? AND board=?",
                              (source, board)).fetchone()
        return (bool(row["up"]), datetime.fromisoformat(row["checked_at"])) if row else None

    def save_hosted_page(self, source: str, board: str, up: bool):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO hosted_pages (source, board, up, checked_at) VALUES (?, ?, ?, ?)",
                            (source, board, int(up), _now()))

    # Pay pages (see levels.py), kept on this computer only. An empty body records an empty answer; `gone`, that
    # there's no such page (or robots.txt says not to read it).

    def pay_page(self, url: str) -> tuple[str, datetime, bool] | None:
        row = self.db.execute("SELECT body, fetched_at, gone FROM pay_pages WHERE url=?", (url,)).fetchone()
        return (row["body"], datetime.fromisoformat(row["fetched_at"]), bool(row["gone"])) if row else None

    def save_pay_page(self, url: str, body: str, gone: bool = False):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO pay_pages (url, body, fetched_at, gone) VALUES (?, ?, ?, ?)",
                            (url, body, _now(), int(gone)))

    # Company logos (see logos.py) under logos.key of the company's name: the domain it came from, its content type
    # and its bytes. An empty body records a look that found none.

    def logo(self, company: str) -> tuple[str, str, bytes, datetime] | None:
        row = self.db.execute("SELECT site, ctype, body, fetched_at FROM logos WHERE company=?",
                              (company,)).fetchone()
        if not row:
            return None
        return row["site"], row["ctype"], bytes(row["body"]), datetime.fromisoformat(row["fetched_at"])

    def save_logo(self, company: str, site: str, ctype: str, body: bytes):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO logos (company, site, ctype, body, fetched_at) "
                            "VALUES (?, ?, ?, ?, ?)", (company, site, ctype, body, _now()))

    # Companies whose jobs came in from alerts, `add` or HN posts while their board isn't watched (see suggest.py),
    # one row each under the company's bare name ("umbrella" for "Umbrella LLC"). entry is its board, source:board,
    # once known; an empty one: looked for and none found; NULL: not looked for yet. found_by says how it's known:
    # posting (one of its jobs is on that board, or its HN post links to it) or name (a board found under its name).

    def note_unwatched(self, company: str, name: str, key: str, entry: str | None = None,
                       found_by: str | None = None, seen_at: str | None = None) -> bool:
        """Record a job that came in from a company whose board isn't watched (at seen_at, default now), and its
        board when known. Returns whether the job is newly recorded: one already recorded keeps when it came in."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO unwatched (company, name) VALUES (?, ?)", (company, name))
            self.db.execute("UPDATE unwatched SET name=? WHERE company=?", (name, company))
            new = self.db.execute("INSERT OR IGNORE INTO unwatched_jobs (company, key, seen_at) VALUES (?, ?, ?)",
                                  (company, key, seen_at or _now())).rowcount
        if entry is not None:
            self.set_unwatched_board(company, entry, found_by)
        return bool(new)

    def note_company(self, company: str, name: str):
        """Record a company named by the person (suggestions.watch_always) that no job of theirs has been recorded
        for, so that what's found of its board is kept. It isn't suggested until a job of theirs comes in."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO unwatched (company, name) VALUES (?, ?)", (company, name))

    def set_unwatched_board(self, company: str, entry: str, found_by: str | None = None):
        """Keep what's been found of a company's board: a board one of its jobs is on beats one found under its
        name, and either beats none found. A later find that's no better leaves it as it is."""
        def rank(e, by):
            return -1 if e is None else 0 if not e else 2 if by == "posting" else 1
        row = self.db.execute("SELECT entry, found_by FROM unwatched WHERE company=?", (company,)).fetchone()
        if row and rank(entry, found_by) > rank(row["entry"], row["found_by"]):
            with self.db:
                self.db.execute("UPDATE unwatched SET entry=?, found_by=?, found_at=? WHERE company=?",
                                (entry, found_by if entry else None, _now(), company))

    def set_board_lookup(self, company: str, name: str, entry: str):
        """Keep what looking a company up under its name found (alerts._Resolver): its board (source:board), or ""
        for none, as of now, so the look-up isn't repeated daily. A board already known is kept (set_unwatched_board);
        none found again moves found_at to now, which is what holds the next look-up off."""
        self.note_company(company, name)
        self.set_unwatched_board(company, entry, "name" if entry else None)
        if not entry:
            with self.db:
                self.db.execute("UPDATE unwatched SET found_at=? WHERE company=? AND entry=''", (_now(), company))

    def unwatched(self, dismissed: bool = False) -> list[dict]:
        """The companies recorded (not the dismissed ones, unless asked): company, name, entry, found_by,
        dismissed_at, and jobs: (job, when it came in) pairs, newest first."""
        rows = [dict(r) for r in self.db.execute("SELECT * FROM unwatched" + ("" if dismissed else
                                                 " WHERE dismissed_at IS NULL"))]
        jobs: dict[str, list[tuple[Job, str]]] = {}
        for r in self.db.execute("SELECT u.company, u.seen_at, j.data FROM unwatched_jobs u JOIN jobs j "
                                 "ON j.key=u.key ORDER BY u.seen_at DESC"):
            jobs.setdefault(r["company"], []).append((Job.from_dict(json.loads(r["data"])), r["seen_at"]))
        return [{**r, "jobs": jobs.get(r["company"], [])} for r in rows]

    def dismiss_unwatched(self, company: str) -> bool:
        """Stop suggesting a company. Returns whether it was there."""
        with self.db:
            return bool(self.db.execute("UPDATE unwatched SET dismissed_at=COALESCE(dismissed_at, ?) "
                                        "WHERE company=?", (_now(), company)).rowcount)

    def set_unwatched_links_read(self, company: str, mark: str):
        """Keep on a company with no board found which saved links were tried (suggestlinks.mark)."""
        with self.db:
            self.db.execute("UPDATE unwatched SET found_by=? WHERE company=? AND entry=''", (mark, company))

    def second_links(self, keys: list[str]) -> dict[str, str]:
        """{key: second link (alert_url)} for those of these jobs that have one."""
        marks = ",".join("?" * len(keys))
        return {r["key"]: r["alert_url"] for r in self.db.execute(
            f"SELECT key, alert_url FROM jobs WHERE alert_url IS NOT NULL AND key IN ({marks})", keys)}

    def set_unwatched_looked(self, company: str):
        """A check looked for which board this company's jobs are on (see suggest.auto_watch), found or not."""
        with self.db:
            self.db.execute("UPDATE unwatched SET looked_at=? WHERE company=?", (_now(), company))

    # How each watched board's reads go, for the check: when it last answered with jobs, how long that read took,
    # how many checks since found it failing or empty, and whether the person has been told it went quiet.

    # A failed read (see failures.py) also keeps what kind it was, its raw error, since when the board has been failing
    # that way and in how many checks in a row, what Activity was last told about it (fail_told: a kind), and the
    # outcome of its last few checks (history: "ok,slow,ok"). A board whose address is gone is paused (paused_at):
    # it isn't read until it is resumed, or its weekly retry (retried_at) finds it answering. A board whose bot check
    # the person passed in a browser window (challenge.py) has cleared_at: it is read in jobwatch's own browser from
    # then on, until the site asks again (clearance_lost: when it did).

    def board_checks(self) -> dict[str, dict]:
        """{entry: {read_at (ISO, or None), seconds, quiet, told, fail_kind, fail_raw, fail_since, fail_streak,
        fail_told, history (a list of "ok" and failure kinds, oldest first), paused_at, paused_kind, retried_at,
        cleared_at, clearance_lost}}."""
        return {r["entry"]: {"read_at": r["read_at"], "seconds": r["seconds"], "quiet": r["quiet"],
                             "told": bool(r["told"]), "fail_kind": r["fail_kind"], "fail_raw": r["fail_raw"] or "",
                             "fail_since": r["fail_since"], "fail_streak": r["fail_streak"],
                             "fail_told": r["fail_told"], "history": [h for h in r["history"].split(",") if h],
                             "paused_at": r["paused_at"], "paused_kind": r["paused_kind"],
                             "retried_at": r["retried_at"], "cleared_at": r["cleared_at"],
                             "clearance_lost": r["clearance_lost"]}
                for r in self.db.execute("SELECT * FROM board_checks")}

    def set_clearance(self, entry: str, now: datetime | None = None):
        """The person passed the board's bot check in jobwatch's browser window: read it there from now on."""
        at = (now or datetime.now(UTC)).isoformat(timespec="microseconds")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO board_checks (entry) VALUES (?)", (entry,))
            self.db.execute("UPDATE board_checks SET cleared_at=?, clearance_lost=NULL WHERE entry=?", (at, entry))

    def lose_clearance(self, entry: str, now: datetime | None = None):
        """The site asks again: the check passed before no longer lets jobwatch in. The board is read with jobwatch's
        own client again (and is Blocked) until the person passes the check once more."""
        at = (now or datetime.now(UTC)).isoformat(timespec="microseconds")
        with self.db:
            self.db.execute("UPDATE board_checks SET cleared_at=NULL, clearance_lost=? WHERE entry=? "
                            "AND cleared_at IS NOT NULL", (at, entry))

    def drop_clearance(self, entry: str):
        """A solve that read nothing: no clearance is kept for the board (an earlier one neither), and none is said
        to be lost: later checks read it with jobwatch's own client."""
        with self.db:
            self.db.execute("UPDATE board_checks SET cleared_at=NULL WHERE entry=?", (entry,))

    def board_job_count(self, source: str, company: str) -> int:
        """How many jobs jobwatch has ever read from one board, open or closed."""
        return self.db.execute("SELECT COUNT(*) FROM jobs WHERE source=? AND company=?",
                               (source, company)).fetchone()[0]

    def _remember(self, entry: str, outcome: str):
        old = self.db.execute("SELECT history FROM board_checks WHERE entry=?", (entry,)).fetchone()["history"]
        kept = ([h for h in old.split(",") if h] + [outcome])[-HISTORY_KEPT:]
        self.db.execute("UPDATE board_checks SET history=? WHERE entry=?", (",".join(kept), entry))

    def save_board_read(self, entry: str, seconds: float, jobs: int):
        """A read that came back, with jobs or none, ends a run of failures and un-pauses the board. One with jobs
        clears what's held against the board; an empty one counts against it."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO board_checks (entry) VALUES (?)", (entry,))
            self.db.execute("UPDATE board_checks SET fail_kind=NULL, fail_raw=NULL, fail_since=NULL, fail_streak=0, "
                            "fail_told=NULL, paused_at=NULL, paused_kind=NULL, retried_at=NULL WHERE entry=?", (entry,))
            self._remember(entry, "ok")
            if jobs:
                self.db.execute("UPDATE board_checks SET read_at=?, seconds=?, quiet=0, told=0 WHERE entry=?",
                                (_now(), seconds, entry))
            else:
                self.db.execute("UPDATE board_checks SET seconds=?, quiet=quiet+1 WHERE entry=?", (seconds, entry))

    def save_board_failure(self, entry: str, kind: str = "error", raw: str = "", now: datetime | None = None):
        """A read that failed, of this kind (failures.classify) with this error: a run of the same kind goes on
        (fail_streak), a different kind starts a new run. A paused board that fails its weekly retry stays paused."""
        at = (now or datetime.now(UTC)).isoformat(timespec="microseconds")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO board_checks (entry) VALUES (?)", (entry,))
            row = self.db.execute("SELECT fail_kind, paused_at FROM board_checks WHERE entry=?", (entry,)).fetchone()
            if row["fail_kind"] == kind:
                self.db.execute("UPDATE board_checks SET fail_streak=fail_streak+1, fail_raw=? WHERE entry=?",
                                (raw, entry))
            else:
                self.db.execute("UPDATE board_checks SET fail_kind=?, fail_raw=?, fail_since=?, fail_streak=1 "
                                "WHERE entry=?", (kind, raw, at, entry))
            if row["paused_at"]:
                self.db.execute("UPDATE board_checks SET retried_at=? WHERE entry=?", (at, entry))
            self.db.execute("UPDATE board_checks SET quiet=quiet+1 WHERE entry=?", (entry,))
            self._remember(entry, kind)

    def set_board_told(self, entry: str):
        with self.db:
            self.db.execute("UPDATE board_checks SET told=1 WHERE entry=?", (entry,))

    def set_failure_told(self, entry: str, kind: str):
        """Activity has said that this board is failing this way: it isn't said again while it goes on."""
        with self.db:
            self.db.execute("UPDATE board_checks SET fail_told=? WHERE entry=?", (kind, entry))

    def pause_board(self, entry: str, now: datetime | None = None, kind: str = "", raw: str = ""):
        """Stop reading a board whose address is gone, until it is resumed or its weekly retry finds it back. The
        watchlist is untouched. `kind` and `raw`: why, for a board paused by hand (Undo of a Resume); a board paused
        by a check keeps the failure it has."""
        at = (now or datetime.now(UTC)).isoformat(timespec="microseconds")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO board_checks (entry) VALUES (?)", (entry,))
            if kind:
                self.db.execute("UPDATE board_checks SET fail_kind=?, fail_raw=?, fail_since=COALESCE(fail_since, ?), "
                                "fail_streak=MAX(fail_streak, 1), fail_told=? WHERE entry=?",
                                (kind, raw, at, kind, entry))
            self.db.execute("UPDATE board_checks SET paused_at=?, paused_kind=fail_kind, retried_at=NULL, told=1 "
                            "WHERE entry=?", (at, entry))

    def resume_board(self, entry: str):
        """Read a paused board again from the next check on, with a clean slate."""
        with self.db:
            self.db.execute("UPDATE board_checks SET paused_at=NULL, paused_kind=NULL, retried_at=NULL, "
                            "fail_kind=NULL, fail_raw=NULL, fail_since=NULL, fail_streak=0, fail_told=NULL, quiet=0, "
                            "told=0 WHERE entry=?", (entry,))

    def forget_board(self, entry: str):
        """A board taken off the watchlist keeps no counts: added again later, it starts afresh."""
        with self.db:
            self.db.execute("DELETE FROM board_checks WHERE entry=?", (entry,))

    def set_board_state(self, entry: str, c: dict):
        """Put a board's counts back as board_checks() gave them (the Undo of a removal)."""
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO board_checks (entry, read_at, seconds, quiet, told, fail_kind, fail_raw, "
                "fail_since, fail_streak, fail_told, history, paused_at, paused_kind, retried_at, cleared_at, "
                "clearance_lost) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (entry, c.get("read_at"), c.get("seconds") or 0, c.get("quiet") or 0, int(bool(c.get("told"))),
                 c.get("fail_kind"), c.get("fail_raw"), c.get("fail_since"), c.get("fail_streak") or 0,
                 c.get("fail_told"), ",".join(c.get("history") or []), c.get("paused_at"), c.get("paused_kind"),
                 c.get("retried_at"), c.get("cleared_at"), c.get("clearance_lost")))

    # -- compensation details learned from recruiters, per job (see comps.py)

    def set_comp(self, key: str, **fields: str | None):
        """Keep what a recruiter said about pay for a job (base, bonus, equity, signon, asked, offered, note), as
        written ("165-195K", "10% target"), and what the job is for your career: its role (see ROLES) and a
        career_note, and the person's own read of the odds of an offer: likelihood (see LIKELIHOODS), set by hand and
        never computed. None leaves a field as it is; an empty string clears it."""
        if unknown := set(fields) - set(COMP_FIELDS):
            raise ValueError(f"unknown compensation field: {', '.join(sorted(unknown))}")
        if fields.get("role") and fields["role"].strip().lower() not in ROLES:
            raise ValueError(f"role must be {', '.join(ROLES[:-1])} or {ROLES[-1]}")
        if fields.get("likelihood") and fields["likelihood"].strip().lower() not in LIKELIHOODS:
            raise ValueError(f"likelihood must be {', '.join(LIKELIHOODS[:-1])} or {LIKELIHOODS[-1]}")
        key = self.find(key)[0].key
        given = {k: v.strip() or None for k, v in fields.items() if v is not None}
        for name in ("role", "likelihood"):
            if given.get(name):
                given[name] = given[name].lower()
        have = self.comp(key) or {}
        merged = {k: given.get(k, have.get(k)) for k in COMP_FIELDS}
        with self.db:
            if any(merged.values()):
                self.db.execute(f"INSERT OR REPLACE INTO comps (key, {', '.join(COMP_FIELDS)}, set_at) "
                                f"VALUES (?, {', '.join('?' * len(COMP_FIELDS))}, ?)",
                                (key, *merged.values(), _now()))
            else:  # nothing left: forget the row
                self.db.execute("DELETE FROM comps WHERE key=?", (key,))

    def comp(self, key: str) -> dict | None:
        """The compensation details kept for a job (full key), or None."""
        r = self.db.execute("SELECT * FROM comps WHERE key=?", (key,)).fetchone()
        return {k: r[k] for k in (*COMP_FIELDS, "set_at")} if r else None

    def comps(self) -> dict[str, dict]:
        """{job key: details} for every job that has some."""
        return {r["key"]: {k: r[k] for k in (*COMP_FIELDS, "set_at")} for r in self.db.execute("SELECT * FROM comps")}

    # -- company health, per company (matched like contacts are: "Acme, Inc." and "acme" are one)

    def set_health(self, company: str, **fields: str | None):
        """Keep what is known of a company's health (see HEALTH_FIELDS), as written. None leaves a field as it is;
        an empty string clears it; as_of is a day (YYYY-MM-DD, today, +N), today when other fields change and it
        isn't given. Clearing the last field forgets the company. Nothing is looked up: the values come
        from the person, or from Claude through the set_company_health tool."""
        if unknown := set(fields) - set(HEALTH_FIELDS):
            raise ValueError(f"unknown company health field: {', '.join(sorted(unknown))}")
        if not (key := company_key(company)):
            raise ValueError("a company's health needs a company name")
        if fields.get("listing") and fields["listing"].strip().lower() not in LISTINGS:
            raise ValueError(f"listing must be {' or '.join(LISTINGS)}")
        if fields.get("kind") and fields["kind"].strip().lower() not in COMPANY_KINDS:
            raise ValueError(f"kind must be {', '.join(COMPANY_KINDS[:-1])} or {COMPANY_KINDS[-1]}")
        if fields.get("lca_page") and fields["lca_page"].strip():
            from .lca import grader_page  # a pasted address, kept as the company's page without its year tail
            fields = {**fields, "lca_page": grader_page(fields["lca_page"])}
        given = {k: v.strip() or None for k, v in fields.items() if v is not None}
        if given.get("listing"):
            given["listing"] = given["listing"].lower()
        if given.get("kind"):
            given["kind"] = given["kind"].lower()
        if "as_of" in given:
            given["as_of"] = day(given["as_of"])
        elif any(v for k, v in given.items() if k not in NO_AGE):  # new facts are true as of today unless the person
            # says when they were read (what kind of company it is, and where its page is, don't age)
            given["as_of"] = date.today().isoformat()
        have = self.health(company) or {}
        merged = {k: given.get(k, have.get(k)) for k in HEALTH_FIELDS}
        with self.db:
            if any(v for k, v in merged.items() if k != "as_of"):
                self.db.execute(f"INSERT OR REPLACE INTO company_health (company, name, "
                                f"{', '.join(HEALTH_FIELDS)}, set_at) VALUES (?, ?, "
                                f"{', '.join('?' * len(HEALTH_FIELDS))}, ?)",
                                (key, have.get("name") or company.strip(), *merged.values(), _now()))
            else:
                self.db.execute("DELETE FROM company_health WHERE company=?", (key,))

    def health(self, company: str) -> dict | None:
        """What is kept of this company's health (any spelling of its name), or None."""
        r = self.db.execute("SELECT * FROM company_health WHERE company=?", (company_key(company),)).fetchone()
        return {k: r[k] for k in ("name", *HEALTH_FIELDS)} if r else None

    def healths(self) -> dict[str, dict]:
        """{company key: health} for every company with some (company_key spells the key)."""
        return {r["company"]: {k: r[k] for k in ("name", *HEALTH_FIELDS)}
                for r in self.db.execute("SELECT * FROM company_health")}

    # -- the morning digest (see morning.py): one row a local day, with the matches it listed (none: a quiet day)

    def save_morning_digest(self, day: str, items: list[dict], total: int | None = None, at: datetime | None = None):
        """The matches a digest listed, and how many there were in all (`total`, default the ones listed)."""
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO morning_digests (day, at, items, total) VALUES (?, ?, ?, ?)",
                            (day, (at or datetime.now(UTC)).isoformat(), json.dumps(items),
                             len(items) if total is None else total))

    def morning_digest(self, day: str | None = None) -> dict | None:
        """The digest of that local day, else the latest one: {day, at (a datetime), items, total}."""
        row = self.db.execute("SELECT * FROM morning_digests WHERE day=?", (day,)).fetchone() if day else \
            self.db.execute("SELECT * FROM morning_digests ORDER BY day DESC LIMIT 1").fetchone()
        if not row:
            return None
        items = json.loads(row["items"])
        # (a read-only open doesn't upgrade an older file: no `total` there yet)
        return {"day": row["day"], "at": datetime.fromisoformat(row["at"]), "items": items,
                "total": row["total"] if "total" in row.keys() else len(items)}

    # -- referral feedback: whom to use and whom not to, per person (contacts.person_key: profile slug, else name)

    def rate_contact(self, person: str, verdict: str, note: str = ""):
        """Use or skip a person when suggesting who to ask for a referral, with a short note ("doesn't check
        LinkedIn; reach on WhatsApp"). Setting it again replaces both."""
        if verdict not in VERDICTS:
            raise ValueError(f"verdict must be one of {', '.join(VERDICTS)}")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO referral_feedback (person, verdict, note, set_at) "
                            "VALUES (?, ?, ?, ?)", (person, verdict, note.strip(), _now()))

    def clear_contact(self, person: str) -> bool:
        """Forget what was said about a person. Returns whether there was anything."""
        with self.db:
            return bool(self.db.execute("DELETE FROM referral_feedback WHERE person=?", (person,)).rowcount)

    def contact_feedback(self) -> dict[str, dict]:
        """{person: {verdict, note, set_at}} for everyone rated."""
        return {r["person"]: {"verdict": r["verdict"], "note": r["note"], "set_at": r["set_at"]}
                for r in self.db.execute("SELECT * FROM referral_feedback")}

    # -- people added by hand (a friend, an ex-colleague: not in LinkedIn's export, which a fresh export would
    # overwrite): keyed like the feedback about them (contacts.person_key), so their choice and note go with them

    def add_person(self, name: str, company: str, title: str = "", note: str = "", reach: str = "", url: str = "",
                   email: str = "", phone: str = "", added_at: str | None = None) -> dict:
        """Keep someone you know at a company. Returns them as Contacts lists them (key, name, company, position,
        about, reach, url, email, phone, added_at). Raises ValueError for a missing name or company, a bad link,
        email or reach, or someone already added (same name and link)."""
        p = clean_person(name, company, title, note, reach, url, email, phone)
        key = person_key(p)
        try:
            with self.db:
                self.db.execute("INSERT INTO added_people (person, name, company, title, note, reach, url, email, "
                                "phone, added_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (key, p["name"], p["company"], p["position"], p["about"], p["reach"], p["url"],
                                 p["email"], p["phone"], added_at or _now()))
        except sqlite3.IntegrityError:
            raise ValueError(f"{p['name']} is already added by hand: edit them instead") from None
        return self.added_person(key)

    def update_person(self, key: str, **fields: str | None) -> dict:
        """Change what is kept of a person added by hand (name, company, title, note, reach, url, email, phone:
        one left out stays; an empty one is cleared). Their key follows a changed name or link, with the choice
        made about them. Returns the person."""
        old = self.added_person(key)
        if not old:
            raise ValueError("no one added by hand matches that")
        mine = {"name": old["name"], "company": old["company"], "title": old["position"], "note": old["about"],
                "reach": old["reach"], "url": old["url"], "email": old["email"], "phone": old["phone"]}
        new = clean_person(**mine | {k: v for k, v in fields.items() if v is not None})
        new_key = person_key(new)
        try:
            with self.db:
                self.db.execute("UPDATE added_people SET person=?, name=?, company=?, title=?, note=?, reach=?, url=?, "
                                "email=?, phone=? WHERE person=?",
                                (new_key, new["name"], new["company"], new["position"], new["about"], new["reach"],
                                 new["url"], new["email"], new["phone"], key))
                if new_key != key:  # the choice and note made about them follow
                    self.db.execute("UPDATE OR REPLACE referral_feedback SET person=? WHERE person=?", (new_key, key))
        except sqlite3.IntegrityError:
            raise ValueError(f"{new['name']} is already added by hand") from None
        return self.added_person(new_key)

    def remove_person(self, key: str) -> bool:
        """Forget someone added by hand, and what was said about them. Returns whether there was one."""
        with self.db:
            self.db.execute("DELETE FROM referral_feedback WHERE person=?", (key,))
            return bool(self.db.execute("DELETE FROM added_people WHERE person=?", (key,)).rowcount)

    def added_person(self, key: str) -> dict | None:
        r = self.db.execute("SELECT * FROM added_people WHERE person=?", (key,)).fetchone()
        return self._added(r) if r else None

    def added_people(self) -> list[dict]:
        """Everyone added by hand, the first added first."""
        return [self._added(r) for r in self.db.execute("SELECT * FROM added_people ORDER BY added_at, person")]

    # -- profile links kept on their own (an interviewer's): not contacts, so never listed or suggested for a referral

    def set_profile_link(self, name: str, company: str, url: str) -> dict:
        """Keep a person's LinkedIn profile link, replacing any saved for that name at that company (however either
        is spelled). Returns {name, company, url}. Raises ValueError for a missing name or company, or a bad link."""
        p = clean_link(name, company, url)
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO profile_links (company_key, name_key, name, company, url, set_at) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (*link_keys(p["name"], p["company"]), p["name"], p["company"], p["url"], _now()))
        return p

    def remove_profile_link(self, name: str, company: str) -> bool:
        """Forget the profile link saved for this name at this company. Returns whether there was one."""
        with self.db:
            return bool(self.db.execute("DELETE FROM profile_links WHERE company_key=? AND name_key=?",
                                        link_keys(name, company)).rowcount)

    def profile_links(self) -> list[dict]:
        """Every profile link kept on its own: {name, company, url}."""
        return [dict(r) for r in self.db.execute("SELECT name, company, url FROM profile_links "
                                                 "ORDER BY company_key, name_key")]

    @staticmethod
    def _added(r: sqlite3.Row) -> dict:
        return {"key": r["person"], "name": r["name"], "company": r["company"], "position": r["title"],
                "about": r["note"],
                "reach": r["reach"], "url": r["url"], "email": r["email"], "phone": r["phone"],
                "added_at": r["added_at"]}

    def _backfill_unwatched(self):
        """Fill in the companies from jobs recorded before there were suggestions: those from job-alert emails
        (via) or added by hand. Whether a company is watched is told when listing them."""
        for r in self.db.execute("SELECT key, source, company, data, first_seen FROM jobs "
                                 "WHERE via IS NOT NULL OR source=?", (MANUAL,)).fetchall():
            name = Job.from_dict(json.loads(r["data"])).display_company
            if not (company := linkedin._bare(name)):
                continue
            self.db.execute("INSERT OR IGNORE INTO unwatched (company, name) VALUES (?, ?)", (company, name))
            self.db.execute("INSERT OR IGNORE INTO unwatched_jobs (company, key, seen_at) VALUES (?, ?, ?)",
                            (company, r["key"], r["first_seen"]))
            if r["source"] != MANUAL:
                self.db.execute("UPDATE unwatched SET entry=?, found_by='posting', found_at=? WHERE company=? AND "
                                "(entry IS NULL OR found_by IS NOT 'posting')",
                                (f"{r['source']}:{r['company']}", r["first_seen"], company))
