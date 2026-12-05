"""Stored jobs that read as "posted today" when they weren't: `jobwatch posted-dates`. Read-only unless --apply.

From 11/21/2026 until the fix, a board's first read kept the posting date of its first role only: every other role
posted more than REPOST_DAYS back was given the time of the read, as if it had been posted again (that rule is for a
role first seen on a board read before). A board that lists every role gives its real date back at the next read; a
searched board keeps the job it stored, and a role that closed in between is never read again, so those rows kept it.

--reposts is the other half: until the rule stopped applying to searched boards, a role newly matching such a search
was given the read's time at later reads too. Those rows are set to unknown, with no board read.

Which rows: a date taken from the read itself falls after the read began, which a board's own date, fetched before,
never does. So a row is affected when its posted time is within SLACK after its board's first read (the earliest
time the board's own listing is on record). The same shape at a later read is the repost rule at work, and is left.

What is true: the posting read again from its board (or its page). A board that no longer has it, a posting with no
date, or a date too late to be the one replaced (not REPOST_DAYS before that first read) leaves the date
unknown. A board that can't be read just now (busy, slow, down) leaves the job as it is, for another run; so does a
refusal for an open job, while a closed one's date is then set unknown. Only the job's posting date is ever
written: never its status, note, history or anything else.
"""

from __future__ import annotations

import json
import random
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import alerts, origin, sources
from .models import Job
from .store import REPOST_DAYS, Store, searched

# The commit that made a board's first read count its own earlier roles as "read before" (11/21/2026 13:19 -05:00):
# no first read before it rewrote a date.
BUG_SINCE = datetime(2026, 11, 21, 18, 19, tzinfo=UTC)
# The commit that brought in the repost rule (10/30/2026 13:19 -04:00): no read before it dated a role by the read.
REPOST_SINCE = datetime(2026, 10, 30, 17, 19, tzinfo=UTC)
STAMPED = "the stored date was the time jobwatch read it (the repost rule, no longer used on searched boards)"
SLACK = timedelta(minutes=15)  # from a read's start to the last role it recorded, a big board's included
STAMP = timedelta(minutes=1)  # --reposts: a stamp is written as the read records the job, within this of first_seen
# Boards read whole in one request or one listing: asked once, however many of their rows are affected.
LISTED = ("greenhouse", "lever", "ashby", "workable", "gem", "recruitee", "jibe", "comeet", "google", "hn")
GAP = 1.0  # seconds between requests to one system, at least (sources.PACE asks for more where a site minds)
BUDGET = 3600.0  # seconds of reading one system is allowed in a run
DATE, UNKNOWN, UNREAD = "date", "unknown", "unread"
# Failures that pass: the posting may well be readable another time, so its date is left for another run.
PASSING = (sources.Busy, sources.Slow, sources.ServerError, sources.Unreachable)


@dataclass
class Row:
    key: str
    source: str
    board: str
    company: str
    title: str
    url: str
    status: str
    closed: bool
    first_seen: str
    wrong: str                  # the stored posted time, as stored
    copy_of: str = ""           # the affected job this one's date was copied from (an entry merged or matched)
    verdict: str = ""           # DATE, UNKNOWN or UNREAD, once read
    posted: str | None = None   # the true date (DATE)
    why: str = ""
    said: str = ""              # the date the posting gave, kept whatever the verdict, to judge a saved read again
    said_by: str = ""           # where that date came from


@dataclass
class Found:
    looked: int = 0                                    # jobs with a posting date
    rows: list[Row] = field(default_factory=list)      # affected
    boards: int = 0                                    # boards first read since the bug
    reposts: int = 0                                   # the same shape at a later read: left
    # of those, by board: {board, rows, first_read, before (jobs on record when the first of them came), open}
    later: list[dict] = field(default_factory=list)
    later_keys: list[str] = field(default_factory=list)
    later_acted: list[str] = field(default_factory=list)  # of those, the ones queued or acted on
    applied: int = 0
    changed_meanwhile: int = 0                         # a row whose date was no longer the one read: left
    boards_own: int = 0                                # --reposts: of that shape, worded by the board since: left


def _when(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        t = datetime.fromisoformat(text)
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def _first_reads(records: Iterable[dict]) -> dict[tuple[str, str], datetime]:
    """{(source, board): when the board's own listing was first on record}: the earliest time a job there was first
    seen by the board's read, or was listed by it after coming in another way."""
    first: dict[tuple[str, str], datetime] = {}
    for r in records:
        job = Job(r["source"], r["company"], "", "", "")
        for seen in origin.sightings(job, r)[:1] + [e for e in origin.stored(r) if e["via"] == "board"]:
            if seen["via"] != "board" or not (at := _when(seen.get("at"))):
                continue
            board = (r["source"], r["company"])
            first[board] = min(at, first.get(board, at))
    return first


def find(store: Store, skip: Iterable[str] = ()) -> Found:
    """The affected rows, from what the state file holds (no network). skip: keys (or parts of keys) left unread."""
    skip = [s for s in skip if s]
    records = [dict(r) for r in store.posted_rows()]
    first = _first_reads(r for r in records if r["source"] != origin.MANUAL)
    out = Found(boards=sum(at >= BUG_SINCE for at in first.values()))
    hit: dict[str, dict] = {}
    again: dict[tuple[str, str], list[dict]] = {}  # the same shape at a later read
    for r in records:
        posted = _when(r["posted"])
        if not posted:
            continue
        out.looked += 1
        if r["posted_approx"] or r["source"] == origin.MANUAL:
            continue
        at = first.get((r["source"], r["company"]))
        seen = _when(r["first_seen"])
        # first seen at that read (or before it: an alert's entry merged onto the board's), not at a read after it
        if at and seen and at >= BUG_SINCE and seen <= at <= posted <= at + SLACK:
            hit[r["key"]] = r
            continue
        if seen and seen >= REPOST_SINCE and seen <= posted <= seen + SLACK:
            again.setdefault((r["source"], r["company"]), []).append(r)
    for board, rows in again.items():
        start = min(r["first_seen"] for r in rows)
        before = sum((r["source"], r["company"]) == board and r["first_seen"] < start for r in records)
        out.later.append({"board": ":".join(board), "rows": len(rows), "open": sum(not r["closed"] for r in rows),
                          "first_read": first[board].isoformat() if board in first else None,
                          "first_of_them": start, "before": before})
    out.later.sort(key=lambda b: -b["rows"])
    out.reposts = sum(b["rows"] for b in out.later)
    # the same instant, to the microsecond, on another job: that date was copied from an affected one
    wrong = {r["posted"]: key for key, r in hit.items()}
    copies = {r["key"]: wrong[r["posted"]] for r in records
              if r["key"] not in hit and r["posted"] in wrong and not r["posted_approx"]}
    out.later_keys = sorted(r["key"] for rows in again.values() for r in rows
                            if not any(s in r["key"] for s in skip))
    out.later_acted = sorted(r["key"] for rows in again.values() for r in rows
                             if r["status"] not in ("new", "shown") and not any(s in r["key"] for s in skip))
    out.rows = _rows(store, [k for k in [*hit, *copies] if not any(s in k for s in skip)], copies)
    return out


def _from_a_later_listing(r: dict) -> bool:
    """A role listed without its text, on a board that words its dates "Posted N Days Ago", takes the date of its
    latest listing: that many days before the read. Such a date falls whole days before the last read, give or take
    the read itself, and can land just after the job was first seen when reads run at the same hour every day. It is
    the board's date, not a stamp."""
    if r["source"] != "workday" or r["has_text"]:
        return False
    return (_when(r["last_seen"]) - _when(r["posted"])) % timedelta(days=1) <= SLACK


def stamped(store: Store, skip: Iterable[str] = ()) -> Found:
    """The rows the repost rule gave a read's time on a searched board, each proposed as unknown: the board's own date
    was written over, and nothing is read. A job that copied such a date goes with it. Rows of boards that list every
    role are left to the rule (counted in `reposts`), and a date the board itself worded since stays (`boards_own`)."""
    skip = [s for s in skip if s]
    found = find(store, skip)
    records = [dict(r) for r in store.posted_rows()]
    later = set(found.later_keys)
    shaped = [r for r in records if r["key"] in later and searched(r["source"])]
    hit = {r["key"]: r for r in shaped
           if _when(r["posted"]) - _when(r["first_seen"]) <= STAMP and not _from_a_later_listing(r)}
    wrong = {r["posted"]: key for key, r in hit.items()}
    taken = later | {r.key for r in found.rows}
    copies = {r["key"]: wrong[r["posted"]] for r in records
              if r["key"] not in taken and r["posted"] in wrong and not r["posted_approx"]
              and not any(s in r["key"] for s in skip)}
    rows = _rows(store, [*hit, *copies], copies)
    for row in rows:
        row.verdict, row.why = UNKNOWN, STAMPED
    return Found(looked=found.looked, rows=rows, boards=found.boards, reposts=len(later) - len(shaped),
                 boards_own=len(shaped) - len(hit))


def _after(r: Row) -> float:
    """Seconds from the job being first seen to its stored posting time."""
    return (_when(r.wrong) - _when(r.first_seen)).total_seconds()


def stamped_text(found: Found, applied: bool, shown: int = 20) -> str:
    rows = found.rows
    lines = [f"{found.looked:,} jobs have a posting date.",
             f"Dated by the time of a later read on a searched board, to read as unknown: {len(rows):,}"
             f" ({sum(r.closed for r in rows):,} closed, {sum(r.status not in ('new', 'shown') for r in rows):,} "
             f"queued or acted on, {sum(bool(r.copy_of) for r in rows):,} copies)",
             f"The same shape on boards that list every role (the repost rule, left): {found.reposts:,}",
             f"The same shape, but the board's own wording at a later listing (left): {found.boards_own:,}"]
    by: dict[str, int] = {}
    for r in rows:
        by[r.source] = by.get(r.source, 0) + 1
    if rows:
        lines.append("By system: " + ", ".join(f"{s} {n:,}" for s, n in sorted(by.items(), key=lambda kv: -kv[1])))
        furthest = max((_after(r) for r in rows if not r.copy_of), default=0)
        lines.append(f"First seen {min(r.first_seen for r in rows)[:10]} to {max(r.first_seen for r in rows)[:10]}; "
                     f"each stored date is after the job was first seen, by {furthest:.1f}s at most.")
    order = sorted(rows, key=lambda r: r.status in ("new", "shown"))
    lines += [_change(r) for r in order[:shown or len(order)]]
    if shown and len(rows) > shown:
        lines.append(f"  ... and {len(rows) - shown:,} more (--shown 0 lists all)")
    if applied:
        lines.append(f"Written: {found.applied:,} rows" + (f"; {found.changed_meanwhile:,} had changed since and were "
                                                           "left" if found.changed_meanwhile else "") + ".")
    else:
        lines.append("Nothing changed: add --apply to write these.")
    return "\n".join(lines)


def _rows(store: Store, keys: list[str], copies: dict[str, str]) -> list[Row]:
    out = []
    for key, (job, rec) in store.rows(keys).items():
        out.append(Row(key, rec["source"], rec["company"],job.display_company, job.title, job.url, rec["status"],
                       bool(rec["closed"]), rec["first_seen"], job.to_dict()["posted"] or "",
                       copies.get(key, "")))
    out.sort(key=lambda r: (r.source, r.board, r.key))
    return out


def later_sample(store: Store, found: Found, n: int, reader: Reader | None = None, seed: int = 1) -> list[Row]:
    """Read n of the rows left to the repost rule (every one acted on first), to see how old they really are.
    Nothing of theirs is ever written."""
    rest = sorted(set(found.later_keys) - set(found.later_acted))
    keys = (found.later_acted + random.Random(seed).sample(rest, len(rest)))[:n]
    reader = reader or Reader()
    return [reader.read(row) for row in _rows(store, keys, {})]


class Reader:
    """Reads a job's true posting date from its board or page, one system's requests paced together."""

    def __init__(self, get: Callable | None = None, gap: float = GAP, sleep: Callable[[float], None] = time.sleep):
        self.get, self.gap, self.sleep = get, gap, sleep
        self.meters: dict[str, Callable] = {}
        self.pages: dict[str, object] = {}  # a whole board's list, asked once
        self.boards: dict[tuple[str, str], dict[str, Job] | sources.SourceError] = {}

    def _meter(self, source: str) -> Callable:
        if source not in self.meters:
            meter = sources.metered(source, self.get, BUDGET, self.gap)
            if source in LISTED:
                def kept(url, *args, _ask=meter, **kwargs):
                    if args or kwargs:
                        return _ask(url, *args, **kwargs)
                    if url not in self.pages:
                        self.pages[url] = _ask(url)
                    return self.pages[url]
                self.meters[source] = kept
            else:
                self.meters[source] = meter
        return self.meters[source]

    def _listing(self, source: str, board: str) -> dict[str, Job]:
        if (source, board) not in self.boards:
            try:
                jobs = sources.fetch(source, board, self._meter(source))
                self.boards[source, board] = {j.key: j for j in jobs}
            except sources.SourceError as e:
                self.boards[source, board] = e
        got = self.boards[source, board]
        if isinstance(got, sources.SourceError):
            raise got
        return got

    def posting(self, row: Row) -> Job:
        """The job as its board or page has it now; sources.NotFound when it's gone."""
        if row.source in LISTED:
            if job := self._listing(row.source, row.board).get(row.key):
                return job
            raise sources.NotFound("the board doesn't list it any more")
        found = sources.detect(row.url)
        if found:
            get = self._meter(found[0])
        else:  # a careers site read from its page: robots.txt first, and its own reader
            self.sleep(self.gap)
            get = self.get
        job = sources.posting(row.url, get, hosts=(row.board,) if row.source == "sitemap" else ())
        if job is None:
            raise sources.NotFound("jobwatch can't read a posting from its link")
        return job

    def read(self, row: Row) -> Row:
        row.posted, row.said, row.said_by = None, "", ""  # nothing of an earlier read outlives this one
        try:
            judge(row, self.posting(row).posted)
        except sources.NotFound as e:
            row.verdict, row.why = UNKNOWN, f"the posting can't be found: {e}"
        except Exception as e:  # one odd posting never stops the others
            why = f"{type(e).__name__}: {e}"
            if row.closed and not isinstance(e, PASSING):
                row.verdict, row.why = UNKNOWN, f"closed, and its posting can't be read: {why}"
            else:
                row.verdict, row.why = UNREAD, why
        return row


def judge(row: Row, posted: datetime | None, source: str = "from the posting") -> Row:
    """What the date a posting gives now says about the row. Only a date more than REPOST_DAYS before the read that
    replaced it (the wrong date is that read's time) can be the one replaced: a later one means the posting has been
    dated again since. Not the job's first_seen: an alert's entry merged onto the board's keeps the alert's earlier
    day."""
    replaced = _when(row.wrong)
    row.posted = None
    row.said, row.said_by = (posted.isoformat(), source) if posted else ("", "")
    if posted is None:
        row.verdict, row.why = UNKNOWN, "the posting gives no date"
    elif replaced and replaced - posted < timedelta(days=REPOST_DAYS):
        row.verdict, row.why = UNKNOWN, (f"the posting is now dated {posted.date()}, too late to be the date replaced "
                                         f"when the board was first read on {replaced.date()}")
    else:
        row.verdict, row.posted, row.why = DATE, posted.isoformat(), source
    return row


def give(found: Found, key: str, value: str) -> Row:
    """Say one affected row's date by hand, as read on its posting's page: YYYY-MM-DD, or "unknown"."""
    row = next((r for r in found.rows if r.key == key), None)
    if row is None:
        raise ValueError(f"{key} is not one of the affected jobs")
    if value == UNKNOWN:
        row.verdict, row.posted, row.why = UNKNOWN, None, "said by hand"
        row.said, row.said_by = "", ""
        return row
    day = _when(value)
    if day is None:
        raise ValueError(f'not a date: "{value}" (YYYY-MM-DD, or unknown)')
    return judge(row, day, "read on the posting's page, given by hand")


def read(found: Found, reader: Reader | None = None, progress: Callable[[str], None] | None = None) -> Found:
    reader = reader or Reader()
    for n, row in enumerate(found.rows, 1):
        reader.read(row)
        if progress and (n % 25 == 0 or n == len(found.rows)):
            progress(f"read {n:,} of {len(found.rows):,}")
    return found


def rejudge(row: Row) -> Row:
    """A saved row judged by the rules as they are now, from the date its posting gave: no board is read."""
    if row.said:
        judge(row, _when(row.said), row.said_by)
    return row


def apply(store: Store, found: Found) -> Found:
    """Write each read row's date (or unknown). A row whose stored date isn't the wrong one any more is left."""
    for row in found.rows:
        if row.verdict not in (DATE, UNKNOWN):
            continue
        posted = _when(row.posted) if row.verdict == DATE else None
        if store.reset_posted(row.key, row.wrong, posted):
            found.applied += 1
        else:
            found.changed_meanwhile += 1
    return found


def save(found: Found, path: Path):
    path.write_text(json.dumps(asdict(found), indent=1), encoding="utf-8")


def load(path: Path) -> Found:
    d = json.loads(path.read_text(encoding="utf-8"))
    return Found(**{**d, "rows": [Row(**r) for r in d["rows"]]})


@dataclass
class PageCheck:
    row: Row
    page: str       # the date the posting's own page gives ("" when it gives none)
    result: str     # "match", "differs", "gone" (the page is gone), "no date", "unread"
    why: str = ""


def sample(rows: list[Row], n: int, seed: int = 1) -> list[Row]:
    """n rows with a proposed change, taken from each system and board in turn so no one board fills it."""
    rng = random.Random(seed)
    groups: dict[str, dict[str, list[Row]]] = {}
    for r in rows:
        if r.verdict in (DATE, UNKNOWN):
            groups.setdefault(r.source, {}).setdefault(r.board, []).append(r)
    queues = []
    for source in sorted(groups):
        boards = [rng.sample(v, len(v)) for _, v in sorted(groups[source].items())]
        rng.shuffle(boards)
        queues.append([b[i] for i in range(max(map(len, boards))) for b in boards if i < len(b)])
    out = [q[i] for i in range(max(map(len, queues), default=0)) for q in queues if i < len(q)]
    return out[:n]


def page_date(page: str) -> str:
    """The day a posting's page says it was posted, from its schema.org JobPosting ("" when it says none)."""
    data = sources.job_posting_data(page)
    return str((data or {}).get("datePosted") or "")[:10]


def check_pages(rows: list[Row], page: Callable[[str], str] | None = None, robots=None, gap: float = GAP,
                sleep: Callable[[float], None] = time.sleep) -> list[PageCheck]:
    """Each row's proposed date against what the posting's public page says (robots.txt allowing): a second look,
    apart from the API the date was read from."""
    page = page or sources.get_text
    robots = robots or alerts.Robots()
    out = []
    for row in rows:
        sleep(gap)
        if not robots.allowed(row.url):
            out.append(PageCheck(row, "", "unread", "robots.txt doesn't allow it"))
            continue
        try:
            said = page_date(page(row.url))
        except sources.NotFound as e:
            out.append(PageCheck(row, "", "gone", str(e)))
            continue
        except sources.SourceError as e:
            out.append(PageCheck(row, "", "unread", str(e)))
            continue
        if not said:
            out.append(PageCheck(row, "", "no date", "the page states none a program can read"))
            continue
        ours = _when(row.posted)
        close = ours is not None and said[:4].isdigit() and abs((ours.date() - _when(said).date()).days) <= 1
        out.append(PageCheck(row, said, "match" if close else "differs"))
    return out


def _change(r: Row) -> str:
    to = _when(r.posted).date().isoformat() if r.verdict == DATE else r.verdict or "not read"
    return (f"  {r.key}\n    {r.company}: {r.title} [{r.status}{', closed' if r.closed else ''}]  "
            f"{r.wrong[:10]} -> {to}" + (f"  ({r.why})" if r.verdict in (UNKNOWN, UNREAD) else "")
            + (f"  copied from {r.copy_of}" if r.copy_of else ""))


def text(found: Found, applied: bool, shown: int = 20, later: bool = False) -> str:
    """The report: counts, then the rows with an application or queued first."""
    rows = found.rows
    lines = [f"{found.looked:,} jobs have a posting date; {found.boards:,} boards were first read since the bug.",
             f"Read as posted on the day their board was first read: {len(rows):,}"
             f" ({sum(r.closed for r in rows):,} closed, {sum(r.status not in ('new', 'shown') for r in rows):,} "
             "queued or acted on)",
             f"The same shape at a later read (the repost rule, left as is): {found.reposts:,}"
             f" ({len(found.later_acted):,} queued or acted on)"]
    by: dict[str, int] = {}
    for r in rows:
        by[r.source] = by.get(r.source, 0) + 1
    if later and found.later:
        lines.append("Later reads, by board (rows, open, jobs on record before the first of them, board first read):")
        lines += [f"  {b['rows']:>5} {b['open']:>5} {b['before']:>6}  {(b['first_read'] or '-')[:10]}  "
                  f"{(b['first_of_them'])[:10]}  {b['board']}" for b in found.later[:shown or len(found.later)]]
    if by:
        lines.append("By system: " + ", ".join(f"{s} {n:,}" for s, n in sorted(by.items(), key=lambda kv: -kv[1])))
    if any(r.verdict for r in rows):
        n = {v: sum(r.verdict == v for r in rows) for v in (DATE, UNKNOWN, UNREAD)}
        lines.append(f"Read: {n[DATE]:,} get their true date, {n[UNKNOWN]:,} become unknown, {n[UNREAD]:,} couldn't "
                     "be read now and stay as they are.")
    slow = [r for r in rows if not r.copy_of and _after(r) > STAMP.total_seconds()]
    if slow:  # a read stamps a job as it records it: these may be a board's own wording of a later day
        lines.append(f"Stored more than a minute after the job was first seen: {len(slow):,}")
        lines += [f"  {_after(r):.0f}s  {r.verdict or 'not read'}  {r.key}" for r in slow]
    order = sorted(rows, key=lambda r: r.status in ("new", "shown"))
    lines += [_change(r) for r in order[:shown or len(order)]]
    if shown and len(rows) > shown:
        lines.append(f"  ... and {len(rows) - shown:,} more (--shown 0 lists all)")
    if applied:
        lines.append(f"Written: {found.applied:,} rows" + (f"; {found.changed_meanwhile:,} had changed since and were "
                                                           "left" if found.changed_meanwhile else "") + ".")
    else:
        lines.append("Nothing changed: add --apply to write these.")
    return "\n".join(lines)


def sample_text(rows: list[Row]) -> str:
    """The later-read sample: how many days before jobwatch first saw each one its posting says it was posted."""
    lines, days = [], []
    for r in rows:
        if r.verdict == DATE:
            days.append((_when(r.first_seen) - _when(r.posted)).days)
        lines.append(_change(r))
    old = sum(d > REPOST_DAYS for d in days)
    return "\n".join([f"Later-read sample (not written): {len(rows)} read, {len(days)} gave a date, {old} of those "
                      f"more than {REPOST_DAYS} days before jobwatch first saw the job.", *lines])


def check_text(checks: list[PageCheck]) -> str:
    lines = []
    for c in checks:
        ours = _when(c.row.posted).date().isoformat() if c.row.verdict == DATE else c.row.verdict
        lines.append(f"  {c.result:8} ours {ours:10}  page {c.page or '-':10}  {c.row.url}"
                     + (f"  ({c.why})" if c.why else ""))
    n: dict[str, int] = {}
    for c in checks:
        n[c.result] = n.get(c.result, 0) + 1
    return "\n".join([f"Checked {len(checks)} against the posting's own page: "
                      + ", ".join(f"{v} {k}" for k, v in sorted(n.items())), *lines])
