"""Public job boards: Greenhouse, Lever, Ashby, Workable, Workday, Eightfold, Jibe, Rippling, Google, Amazon,
Oracle Recruiting Cloud, SmartRecruiters, Avature, iCIMS, Jobvite, Comeet, Gem, Recruitee and any careers site with a
job sitemap.

Each publishes a company's open roles as JSON, without an API key: it's what their careers pages are built
on. Google Careers publishes its roles as an XML feed for job sites instead. Greenhouse, Lever, Ashby and
Google return a whole board in one response, and a parser turns it into Jobs. Rippling lists a board in one
response too, but its postings' text is read one at a time.
Workday, Eightfold and Oracle boards at large companies list thousands of roles, so those are searched for the
watchlist's job titles, and only the new postings whose titles match are read in full (see fetch). Amazon's
own search (amazon.jobs) is searched the same way, and answers with each role's full text. SmartRecruiters is
searched too, from its careers site's pages (its API is closed to crawlers by robots.txt): a list of titles a
page at a time, then each posting's page.
Avature careers portals list every posting in the sitemap their robots.txt names; the ones whose titles match
are read from their public pages, as robots.txt allows.
iCIMS careers sites list their roles a page at a time (the page for the site's iframe, which is plain HTML); the ones
whose titles match are read from their job pages, each carrying schema.org JobPosting markup.
Jobvite careers sites list every role on one page; the ones whose titles match are read from their job pages.
Comeet careers pages carry every role, text included, as JSON in the page: one request reads a board.
A careers site that links every posting in its sitemap (sitemap:careers.example.com) is listed from there, when
its job pages carry schema.org JobPosting markup; the ones whose titles match are read from those pages.
Hacker News' monthly "Ask HN: Who is hiring?" thread is a board of many companies' posts, read whole from HN's
search API: each post is one job. A VC fund's portfolio job board (Consider, Getro, or the fund's own page) is
another board of many companies' jobs, read newest first.
"""

from __future__ import annotations

import contextvars
import html
import http.client
import ipaddress
import json
import random
import re
import socket
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from functools import cache
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlparse

from . import __version__, otherpay, searchpage, srpay, talentbrew, titlematch
from .countries import COUNTRY_FORMS, normalize
from .models import Job
from .text import (
    annual,
    hiring_locations,
    html_to_text,
    in_us,
    is_remote,
    pay_period,
    sane_pay,
    split_locations,
)

USER_AGENT = f"jobwatch/{__version__} (+https://github.com/vinayvobbili/jobwatch)"

UNREAD_SITES = ("linkedin.com", "indeed.com", "theladders.com")  # never read, whatever their robots.txt says


class SourceError(RuntimeError):
    """A board or page couldn't be read. `kind` says how, in a word failures.py puts in plain words ("slow",
    "not_found", "blocked"...); "" when the message is all there is (failures.classify then reads the message)."""
    kind = ""


class NotFound(SourceError):
    kind = "not_found"


class ListPage(SourceError):
    """The link is to a page listing several postings, not to one: never read as the first of them."""


class Refused(SourceError):
    """The site won't answer jobwatch (HTTP 401 or 403, or a bot challenge): asking again soon won't help."""
    kind = "blocked"


class BotChecked(Refused):
    """HTTP 429 with a bot challenge header (`cf-mitigated: challenge`): not "slow down", so never asked
    again within the run, and the board is paused to one attempt a week (failures.py)."""
    kind = "bot_check"


class Unavailable(SourceError):
    """The site answered, but not with the page: maintenance, an outage, a bot challenge, or a redirect to its home
    page. It says nothing about whether a posting is still up (see unavailable_page)."""
    kind = "unavailable"


class Slow(SourceError):
    """The site didn't answer in time (a timeout, after the retries)."""
    kind = "slow"


class Busy(SourceError):
    """The site kept saying slow down (HTTP 429, or 503 busy) after the retries."""
    kind = "busy"


class ServerError(SourceError):
    """The site answered with an error of its own (HTTP 5xx) after the retries."""
    kind = "server"


class Unreachable(SourceError):
    """No connection to the site (a dropped or refused connection, a name that doesn't resolve)."""
    kind = "network"


class Unreadable(SourceError):
    """The site answered, but what it sent can't be read as the job list it should be (a malformed file)."""
    kind = "unreadable"


class NotPublic(SourceError):
    """A link to a file, to this computer or to its local network, not to a page on the internet. Links come from
    postings, emails and other sites' pages, so none of them, nor a redirect, may make jobwatch open a router's page,
    a local service or a file (see _public)."""


# Pages that stand in for the real one while a site is down or wary of us. Read from the page's title and, when the
# page is short (a real posting is long), its text: a posting that merely mentions "try again later" isn't one.
_DOWN_TITLE = re.compile(r"^\s*(maintenance|under maintenance|site maintenance|service unavailable|temporarily "
                         r"unavailable|access denied|just a moment\.*|attention required.*|403 forbidden|"
                         r"429 too many requests|50\d\b.*|we'll be right back|be right back|error)\s*$", re.I)
_DOWN_TEXT = re.compile(
    r"undergoing (scheduled )?maintenance|down for (scheduled )?maintenance|temporarily unavailable|"
    r"service (is )?unavailable|try again later|we'?re sorry,? (the|our) (system|site|website|service)|"
    r"will be back (shortly|soon)|be right back|checking your browser|verify you are (a )?human|"
    r"enable javascript and cookies|are you a robot|unusual traffic|access denied|too many requests", re.I)
_SHORT_PAGE = 3000  # characters of visible text: longer than this and the page is a real one

# A bot-protection challenge (AWS WAF, DataDome, PerimeterX and the like) is served in place of the page, often with
# HTTP 200 or 202, so a file that should be XML or JSON arrives as a short HTML page of scripts. Its headers or its
# markup give it away.
_CHALLENGE_HEADERS = (("x-amzn-waf-action", ("challenge", "captcha")), ("cf-mitigated", ("challenge",)))
_CHALLENGE_MARKUP = re.compile(
    r"AwsWafIntegration|awswaf\.com|challenge-container|_cf_chl_opt|cdn-cgi/challenge-platform|"
    r"captcha-delivery\.com|px-captcha|Incapsula incident|<title>\s*Radware Page\s*</title>|validate\.perfdrive\.com",
    re.I)
CHALLENGED = "the site asks visitors to prove they are human (a bot challenge), so jobwatch can't read it"


def challenge_page(text: str) -> bool:
    """Whether this is a bot-protection challenge page rather than the page asked for."""
    return isinstance(text, str) and bool(_CHALLENGE_MARKUP.search(text[:20000]))


def _challenged(headers) -> bool:
    """Whether an answer's headers say it is a bot challenge (none, for a test double that has no headers)."""
    return bool(headers) and any((headers.get(name) or "").lower() in values for name, values in _CHALLENGE_HEADERS)


_CLOSED_TEXT = re.compile(
    r"no longer (available|accepting applications|open)|position (has been |is |was )?(now )?(filled|closed)|"
    r"(job|posting|position|role|requisition)( you (are|were) looking for)? (was |has been |is )?not found|"
    r"(job|posting|position|role) (has |have )?(expired|been removed|been closed)|"
    r"this (job|position|posting|role) is (closed|no longer)", re.I)


def _visible(text: str) -> str:
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.I | re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def unavailable_page(text: str) -> str:
    """Why this page is a maintenance, outage or challenge page rather than the one asked for (else '')."""
    if not isinstance(text, str):
        return ""
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    if title and _DOWN_TITLE.match(html.unescape(title.group(1)).strip()):
        return f"the page is titled {html.unescape(title.group(1)).strip()!r}"
    visible = _visible(text)
    if len(visible) <= _SHORT_PAGE and (found := _DOWN_TEXT.search(visible)):
        return f"the page says {found.group(0)!r}"
    return ""


def closed_page(text: str) -> str:
    """The words of a short page that says the posting is gone ('this position has been filled', 'job not found',
    'no longer available'), else ''. Positive evidence of closure, like a 404: a long page is a real posting, which
    may say such things in passing, and a maintenance or challenge page (unavailable_page) says nothing."""
    if not isinstance(text, str) or unavailable_page(text):
        return ""
    visible = _visible(text)
    found = _CLOSED_TEXT.search(visible) if len(visible) <= _SHORT_PAGE else None
    return found.group(0) if found else ""


class Partial(SourceError):
    """The board stopped answering partway through (rate-limited): `jobs` are the roles read before it did, newest
    first. They are kept, and nothing missing from them is taken as closed (see Store.sync's `close_missing`)."""

    def __init__(self, message: str, jobs: list):
        super().__init__(message)
        self.jobs = jobs


class Listed(list):
    """A board's roles as read, when it listed more than the cap it reads. `also` holds the keys of the roles it
    listed past the cap: they are still on the board, so Store.sync neither closes them nor leaves them marked (a
    big careers site's sitemap lists every role in one file, and the ones past the cap had read as closed). `cut`:
    the rest of the list was never asked for (a searched board with more results than the cap), so which roles it
    still holds isn't known and a role missing from the read isn't taken as closed. `cut_terms`: the search terms
    whose results were cut ("" is the whole board), for a board read by searching. `stopped`: why a paged search
    ended before its last page (a Meter's limit), else None."""

    def __init__(self, jobs, also=(), cut=False, cut_terms=(), stopped=None, quiet=False):
        super().__init__(jobs)
        self.quiet = quiet  # cut by how the board is always read: nothing for a check to tell (searchwords.cut_line)
        self.also = frozenset(also)
        self.cut_terms = tuple(cut_terms)
        self.stopped = stopped
        self.cut = bool(cut or self.cut_terms or stopped)


class OutOfTime(Slow):
    """A Meter's limit ran out: its time, or the board saying slow down again and again. Nothing more is asked."""


# When the request under way must be over (time.monotonic), set by a Meter around each of its requests: it is given
# no longer a timeout than that, and no new try is waited for past it.
_until: contextvars.ContextVar[float | None] = contextvars.ContextVar("until", default=None)
BUSY_STOP = 3  # requests in a row refused with "slow down", each after its retries, before a Meter stops asking


class Meter:
    """`get`, for the reads of one board: counts its requests and holds them to `seconds` in all. Once the time is up,
    or the board has said slow down BUSY_STOP requests running, no further request is made: each raises OutOfTime, so
    a listing keeps what it has read (see Partial) and the postings left stay unread. `spent` says why, "" while it
    still asks."""

    def __init__(self, get: Callable, seconds: float):
        self.get, self.seconds = get, seconds
        self.until = time.monotonic() + seconds
        self.requests = 0
        self.spent = ""
        self._busy = 0
        self._lock = threading.Lock()

    def stop(self, why: str):
        self.spent = self.spent or why

    def _check(self):
        if time.monotonic() >= self.until:
            self.stop(f"its {self.seconds:,.0f}-second time limit ran out")
        if self.spent:
            raise OutOfTime(f"stopped reading: {self.spent}")

    def __call__(self, *args, **kwargs):
        self._check()
        with self._lock:
            self.requests += 1
        token = _until.set(self.until)
        try:
            got = self.get(*args, **kwargs)
        except Busy as e:
            with self._lock:
                self._busy += 1
                if self._busy >= BUSY_STOP:
                    self.stop("the board kept saying slow down (HTTP 429)")
            if self.spent:
                raise OutOfTime(f"stopped reading: {self.spent}") from e
            raise
        except BotChecked:
            self.stop("the site's bot check blocked jobwatch")  # not a single request more this run
            raise
        except (Slow, ServerError, Unreachable):
            if time.monotonic() >= self.until:  # the limit cut this one short
                self._check()
            raise
        else:
            self._busy = 0
            return got
        finally:
            _until.reset(token)


RETRIES = 5  # a board that says "slow down" (429) or "busy" (503) is asked again, waiting longer each time (~1 min)
MAX_WAIT = 30
# A lookup by a guessed name (probe) asks dozens of boards, most of them wrong guesses: one that says "slow down" is
# asked once more after a short wait, not waited out, or a single `find` ran past ten minutes (11/10, "Globex")
PROBE_RETRIES, PROBE_WAIT = 1, 5
_patience: contextvars.ContextVar[tuple[int, float]] = contextvars.ContextVar("patience", default=(RETRIES, MAX_WAIT))


def _impatient(fn):
    """fn run as a lookup's guess: a rate-limited board gets PROBE_RETRIES, not RETRIES. Set in the thread that runs
    it, since a thread pool's workers don't share the caller's context."""
    def run(*args, **kwargs):
        token = _patience.set((PROBE_RETRIES, PROBE_WAIT))
        try:
            return fn(*args, **kwargs)
        finally:
            _patience.reset(token)
    return run


def _wait(e: urllib.error.HTTPError, attempt: int, most: float = MAX_WAIT) -> float:
    """Seconds to wait before asking again: the server's Retry-After if it gives one, else 2, 4, 8..."""
    after = (e.headers or {}).get("Retry-After", "")
    return min(float(after) if after.strip().isdigit() else 2 ** (attempt + 1), most)


# A timeout, a dropped connection or a server error (HTTP 500, 502, 503, 504) is asked again, twice at most, after a few
# seconds that double and are jittered, so a board that just hiccuped isn't failed, and boards that all hiccup at once
# (the network came back) don't all ask again at the same moment. The server's Retry-After is honoured, up to MAX_WAIT.
# A 404 or 410 (the board is gone), a 401 or 403 (a refusal) and an unreadable answer are never asked again.
TRANSIENT_RETRIES = 2
HICCUP_WAIT = 3.0  # seconds before the first new try, doubled for the second


def _hiccup_wait(e: urllib.error.HTTPError | None, attempt: int, most: float = MAX_WAIT) -> float:
    """Seconds to wait before a transient failure's retry: the server's Retry-After if it gives one, else ~3 then ~6,
    each +-25% so concurrent boards spread out."""
    after = ((e.headers if e is not None else None) or {}).get("Retry-After", "")
    if after.strip().isdigit():
        return min(float(after), most)
    return min(HICCUP_WAIT * 2 ** attempt * random.uniform(0.75, 1.25), most)


def _pause(seconds: float) -> bool:
    """Wait before a new try, unless the wait would run past the read's limit (see Meter): then False, and no wait."""
    until = _until.get()
    if until is not None and time.monotonic() + seconds >= until:
        return False
    time.sleep(seconds)
    return True


def _no_such_host(e: Exception) -> bool:
    """Whether this connection failure says the name doesn't exist (a typo, a closed site): asking again won't help."""
    reason = getattr(e, "reason", e)
    missing = (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", -1))
    return isinstance(reason, socket.gaierror) and reason.errno in missing


def _not_home(asked: str, answered: str):
    """Raise Unavailable when a link to one page was answered by the site's home page (a redirect): a site that
    can't serve a page often sends everyone home, so it is no sign the page was taken down."""
    path = lambda u: urlparse(u).path.strip("/")  # noqa: E731
    if path(asked) and not path(answered) and urlparse(asked).netloc == urlparse(answered).netloc:
        raise Unavailable(f"{asked}: redirected to the site's home page")


def _never_read(url: str):
    """Raise SourceError for a page on one of UNREAD_SITES: jobwatch doesn't read those, however the link got here
    (a lookup of a pasted link included)."""
    host = (urlparse(url).hostname or "").rstrip(".")
    if site := next((s for s in UNREAD_SITES if host == s or host.endswith(f".{s}")), None):
        raise SourceError(f"{url}: jobwatch never reads {site}: give the employer's name or its own careers page, or "
                          "paste the text")


def public_page(url: str) -> None:
    """Raise NotPublic unless `url` is an http(s) page on a host the internet reaches: not a file, this computer, the
    local network or a link-local address (a cloud's metadata server). A name that doesn't resolve is let through,
    for the connection to say so as before."""
    parts = urlparse(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise NotPublic(f"{url}: jobwatch reads only web pages (http or https)")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError, ValueError):
        return
    for *_, address in found:
        ip = ipaddress.ip_address(str(address[0]).split("%", 1)[0])
        if not (getattr(ip, "ipv4_mapped", None) or ip).is_global:
            raise NotPublic(f"{url}: {parts.hostname} is this computer or on its local network: jobwatch reads only "
                            "pages on the internet")


class _PublicOnly(urllib.request.BaseHandler):
    """Every request _read makes, each redirect's included, is checked by public_page before it is sent."""
    handler_order = 100

    def http_request(self, req):
        public_page(req.full_url)
        return req

    https_request = http_request

    def _other(self, req):
        raise NotPublic(f"{req.full_url}: jobwatch reads only web pages (http or https)")

    file_request = ftp_request = data_request = _other


@cache
def _opener() -> urllib.request.OpenerDirector:
    """Made at the first request, never at import: an HTTPS handler makes its certificate context as it is made,
    which must come after tls.use_system_trust."""
    return urllib.request.build_opener(_PublicOnly)


def _urlopen(req: urllib.request.Request, timeout: float):
    """urllib's urlopen, through _opener (see _PublicOnly). The tests put a fake web in its place."""
    return _opener().open(req, timeout=timeout)


def _read(url: str, timeout: float, body: dict | None, accept: str, headers: dict | None = None,
          cookies: dict | None = None) -> bytes:
    """`cookies`, when given, are sent with the request and take the ones the answer sets (see _Visit)."""
    _never_read(url)
    headers = {"User-Agent": USER_AGENT, "Accept": accept, **(headers or {})}
    data = None
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    if cookies:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    req = urllib.request.Request(url, data=data, headers=headers)
    retries, most = _patience.get()
    flaky = TRANSIENT_RETRIES if retries > PROBE_RETRIES else 0  # a guess or a turn-taking source isn't asked twice
    busy = hiccups = 0
    while True:
        patience = timeout
        if (until := _until.get()) is not None:
            if (left := until - time.monotonic()) <= 0:
                raise OutOfTime(f"{url}: stopped reading: the time limit ran out")
            patience = min(timeout, max(left, 1.0))
        try:
            with _urlopen(req, timeout=patience) as resp:
                if cookies is not None:
                    for c in resp.headers.get_all("Set-Cookie") or []:
                        name, _, value = c.split(";", 1)[0].partition("=")
                        cookies[name.strip()] = value.strip()
                answered = getattr(resp, "geturl", lambda: url)()
                _never_read(answered)  # another site's redirect there: what came back isn't read either
                _not_home(url, answered)
                if _challenged(getattr(resp, "headers", None)):  # a challenge page often arrives as HTTP 200 or 202
                    raise Refused(f"{url}: {CHALLENGED}")
                return _unzipped(resp.read(), url)
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):  # 410: iCIMS's answer for a job that has closed
                raise NotFound(f"{url}: HTTP {e.code}") from None
            if e.code in (401, 403):
                raise Refused(f"{url}: {CHALLENGED if _challenged(e.headers or {}) else f'HTTP {e.code}'}") from None
            if e.code == 429 and _challenged(e.headers or {}):  # a bot check, not "slow down": no retries
                raise BotChecked(f"{url}: HTTP 429, the site's bot check (cf-mitigated: challenge)") from None
            if e.code in (429, 503) and busy < retries and _pause(_wait(e, busy, most)):
                busy += 1
                continue
            if e.code in (500, 502, 504) and hiccups < flaky and _pause(_hiccup_wait(e, hiccups, most)):
                hiccups += 1
                continue
            raise (Busy if e.code == 429 else ServerError if e.code >= 500 else SourceError)(
                f"{url}: HTTP {e.code}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            # a dropped connection (RemoteDisconnected) is one too
            if hiccups < flaky and not _no_such_host(e) and _pause(_hiccup_wait(None, hiccups, most)):
                hiccups += 1
                continue
            slow = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError) \
                or "timed out" in str(e)
            raise (Slow if slow else Unreachable)(f"{url}: {e}") from None
        except UnicodeError as e:  # a host the resolver can't encode (a label over 63 characters, an empty one)
            why = e.reason if isinstance(e, UnicodeEncodeError) else e
            raise SourceError(f"{url}: not a valid host ({why})") from None


def _unzipped(raw: bytes, url: str) -> bytes:
    """A gzipped file (a sitemap.xml.gz, or a reply compressed without being asked) as the bytes inside it. A file cut
    short gives what could be read of it: a sitemap missing its end still lists the postings before it."""
    if raw[:2] != b"\x1f\x8b":
        return raw
    try:
        out = zlib.decompressobj(31).decompress(raw)
    except zlib.error as e:
        raise Unreadable(f"{url}: can't unzip the file ({e})") from None
    if not out:
        raise Unreadable(f"{url}: the zipped file is empty or cut short")
    return out


def get_json(url: str, timeout: float = 30, body: dict | None = None, headers: dict | None = None):
    """GET a JSON document, or POST `body` as JSON and read the reply."""
    raw = _read(url, timeout, body, "application/json", headers)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        if challenge_page(raw[:20000].decode("utf-8", "replace")):  # HTML where JSON should be
            raise Refused(f"{url}: {CHALLENGED}") from None
        raise Unreadable(f"{url}: {e}") from None


def get_text(url: str, timeout: float = 30) -> str:
    """A web page, as text (a careers page to look for job-board links in, say). Raises Unavailable
    for a maintenance, outage or challenge page (see unavailable_page): that isn't the page."""
    text = _read(url, timeout, None, "text/html,application/xhtml+xml,*/*").decode("utf-8", "replace")
    if challenge_page(text):
        raise Refused(f"{url}: {CHALLENGED}")
    if why := unavailable_page(text):
        raise Unavailable(f"{url}: {why}")
    return text


def get_bytes(url: str, timeout: float = 30) -> bytes:
    """A file as it comes (a site's icon)."""
    return _read(url, timeout, None, "image/*,*/*")


def _time(value) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):  # Lever: milliseconds since the epoch
        return datetime.fromtimestamp(value / 1000, UTC)
    try:
        t = datetime.fromisoformat(str(value))  # reads "Z" and Jibe's "+0000" since Python 3.11
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def _salary(job: Job, text: str) -> None:
    """Fill the pay range from free text when the board has no structured field for it: in dollars, or in the
    currency the text gives it in (otherpay)."""
    if job.salary_min is None and (found := otherpay.pay_in(text)):
        low, high, per, currency = found
        job.set_pay(low, high, currency if currency != "USD" else job.currency or "USD", per, read="text")


def parse_greenhouse(data: dict, board: str) -> list[Job]:
    jobs = []
    for j in data.get("jobs", []):
        meta = {m.get("name"): m.get("value") for m in j.get("metadata") or []}
        location_type = str(meta.get("Location Type") or "")
        offices = [o.get("location") or o.get("name") or "" for o in j.get("offices") or []]
        job = Job(
            source="greenhouse", company=board, id=str(j["id"]), title=j.get("title", "").strip(),
            url=j.get("absolute_url", ""), company_name=j.get("company_name") or "",
            locations=split_locations((j.get("location") or {}).get("name", ""), *offices),
            remote=True if "remote" in location_type.lower() else None,
            department=((j.get("departments") or [{}])[0] or {}).get("name") or "",
            posted=_time(j.get("first_published") or j.get("updated_at")),
            description=html_to_text(j.get("content") or ""),
        )
        _salary(job, job.description)
        jobs.append(job)
    return jobs


def parse_lever(data: list, board: str) -> list[Job]:
    jobs = []
    for j in data:
        cats = j.get("categories") or {}
        sections = [f"{s.get('text', '').strip()}\n{html_to_text(s.get('content', ''))}" for s in j.get("lists") or []]
        description = "\n\n".join(p for p in [j.get("descriptionPlain") or html_to_text(j.get("description", "")),
                                              *sections, j.get("additionalPlain", "")] if p and p.strip())
        job = Job(
            source="lever", company=board, id=j["id"], title=j.get("text", "").strip(),
            url=j.get("hostedUrl", ""),
            locations=split_locations(*(cats.get("allLocations") or [cats.get("location") or ""])),
            remote=True if j.get("workplaceType") == "remote" else None,
            department=cats.get("department") or cats.get("team") or "",
            posted=_time(j.get("createdAt")), description=description,
        )
        pay = j.get("salaryRange") or {}
        if (per := pay_period(pay.get("interval"))) and pay.get("min"):  # an hourly wage as the year's pay
            job.set_pay(annual(pay["min"], per), annual(pay.get("max") or pay["min"], per),
                        pay.get("currency") or "USD", per)
        elif not pay:
            _salary(job, j.get("salaryDescriptionPlain") or job.description)
        jobs.append(job)
    return jobs


def parse_ashby(data: dict, board: str) -> list[Job]:
    jobs = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        where = [j.get("location") or ""] + [s.get("location") or "" for s in j.get("secondaryLocations") or []]
        country = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")
        if country and where[0] and country not in where[0]:
            where[0] = f"{where[0]}, {country}"
        job = Job(
            source="ashby", company=board, id=j["id"], title=j.get("title", "").strip(), url=j.get("jobUrl", ""),
            locations=split_locations(*where),
            # isRemote is also true for hybrid roles on some boards; workplaceType is the reliable signal.
            remote=True if j.get("workplaceType") == "Remote" else None,
            department=j.get("department") or j.get("team") or "",
            posted=_time(j.get("publishedAt")),
            description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", "")),
        )
        comp = j.get("compensation") or {}
        salaries = _ashby_salaries(comp)
        # A tier whose minimum is missing, zero or a typo ("$195" for $195,000) doesn't say where the range
        # starts: the other tiers do, and only when none does is the top shown alone (set_pay keeps it as 0).
        used = [s for s in salaries if (sane_pay(s[0], s[1]) or (0, 0))[0]] or salaries
        if used:
            pers = {s[3] for s in used}
            job.set_pay(min(s[0] for s in used), max(s[1] for s in used), used[0][2],
                        pers.pop() if len(pers) == 1 else "")  # "1 YEAR", or a rate ("1 HOUR") as the year's pay
        if job.salary_min is None:
            _salary(job, comp.get("scrapeableCompensationSalarySummary") or job.description)
        jobs.append(job)
    return jobs


def _ashby_salaries(comp: dict) -> list[tuple[int, int, str, str]]:
    """(yearly min, yearly max, currency, period) of each Salary component of an Ashby posting's compensation,
    its tiers' equity and bonus components left out; a missing figure is 0."""
    found = []
    for tier in comp.get("compensationTiers") or []:
        for c in tier.get("components") or []:
            per = pay_period(c.get("interval"))
            if c.get("compensationType") == "Salary" and per and (c.get("minValue") or c.get("maxValue")):
                low, high = c.get("minValue") or 0, c.get("maxValue") or c.get("minValue") or 0
                found.append((annual(low, per), annual(high, per), c.get("currencyCode") or "USD",
                              per if per != "year" else ""))
    return found


def parse_workable(data: dict, board: str) -> list[Job]:
    jobs, seen = [], {}
    for j in data.get("jobs", []):
        places = j.get("locations") if isinstance(j.get("locations"), list) else []
        where = [", ".join(p for p in (loc.get("city"), loc.get("region"), loc.get("country")) if p)
                 for loc in places if not loc.get("hidden")] or \
                [", ".join(p for p in (j.get("city"), j.get("state"), j.get("country")) if p)]
        job = Job(
            source="workable", company=board, id=j["shortcode"], title=(j.get("title") or "").strip(),
            url=f"https://apply.workable.com/{board}/j/{j['shortcode']}/", company_name=data.get("name") or "",
            locations=split_locations(*where), remote=True if str(j.get("telecommuting")).lower() == "true" else None,
            department=j.get("department") or "", posted=_time(j.get("published_on") or j.get("created_at")),
            description=html_to_text(j.get("description") or ""),
        )
        _salary(job, job.description)
        if same := seen.get(job.id):  # a role in several places is listed once each: one job, all its places
            same.locations = split_locations(*same.locations, *job.locations)
            same.remote = same.remote or job.remote
            continue
        seen[job.id] = job
        jobs.append(job)
    return jobs


# -- Workday: board "tenant.wdN/site", from https://tenant.wdN.myworkdayjobs.com/site

WORKDAY_BACKFILL = 100  # stored postings per board re-read each run to add the country they were stored without

WORKDAY_PAGE = 20          # the most Workday returns at once
SEARCH_CAP = 1000          # postings read per search term, at most: a broad term can match thousands


def _workday_parts(board: str) -> tuple[str, str, str]:
    """(api base, public base, tenant) for a board like "acme.wd1/Acme_Careers"."""
    host, _, site = board.partition("/")
    tenant, _, pod = host.partition(".")
    if not (tenant and pod.startswith("wd") and site):
        raise SourceError(f"a Workday board looks like tenant.wd1/Site, got {board!r}")
    root = f"https://{tenant}.{pod}.myworkdayjobs.com"
    return f"{root}/wday/cxs/{tenant}/{site}", f"{root}/{site}", tenant


def _workday_posted(text: str) -> datetime | None:
    """ "Posted Today", "Posted Yesterday", "Posted 3 Days Ago", "Posted 30+ Days Ago" (at least 30)."""
    text = (text or "").lower()
    days = 0 if "today" in text else 1 if "yesterday" in text else None
    if days is None and (m := re.search(r"(\d+)\+? days? ago", text)):
        days = int(m.group(1))
    return None if days is None else datetime.now(UTC) - timedelta(days=days)


def _search_all(page: Callable[[int], tuple[list, int]], size: int, cap: int = SEARCH_CAP,
                workers: int = 4) -> Listed:
    """Every result of a paged search, up to `cap`: page(offset) -> (results, total).

    The first page says how many there are; the rest are asked for at once. `cut` says there were more than `cap`,
    or that a Meter's limit ran out partway (`stopped`)."""
    found, total = page(0)
    offsets = range(size, min(total, cap), size) if found else ()

    def rest(offset):
        try:
            return page(offset)[0], None
        except OutOfTime as e:
            return [], e
    stopped = None
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for results, why in pool.map(rest, offsets):
            found += results
            stopped = stopped or why
    return Listed(found[:cap], cut=total > cap, stopped=stopped)


def _searched(search, page: Callable[[str, int], tuple[list, int]], size: int, cap: int,
              workers: int = 4) -> tuple[list, list[str], SourceError | None]:
    """Every term's results of a paged search, page(term, offset) -> (results, total): (the results, the terms whose
    results were cut, why a Meter's limit stopped the reading after some were read, else None)."""
    found, cut = [], []
    for term in search or [""]:
        try:
            results = _search_all(lambda offset, term=term: page(term, offset), size, cap, workers)
        except OutOfTime as e:
            if not found:
                raise
            return found, cut, e
        found += results
        if results.stopped:
            return found, cut, results.stopped
        if results.cut:
            cut.append(term)
    return found, cut, None


def _read_so_far(jobs: list, cut: list[str], stopped: SourceError | None) -> Listed:
    """A searched board's jobs as a read returns them; raises Partial with them when the reading stopped early."""
    if stopped:
        raise Partial(f"{stopped}; kept the {len(jobs):,} roles read, the rest stay as they were", jobs)
    return Listed(jobs, cut_terms=cut)


def _unread_if_refused(read: Callable[[], Job], listed: Job) -> Job:
    """One posting that can't be read right now (the board rate-limits a first big fetch) doesn't fail its whole
    board: the job is kept as listed, without its text, and the next fetch reads it (see `known`)."""
    try:
        return read()
    except SourceError:
        return listed


def _paced(get: Callable, gap: float) -> Callable:
    """`get`, with at least `gap` seconds between the starts of its calls: for a board that rate-limits a run that
    reads it back to back (a big Eightfold board answered HTTP 429 a few pages in, every run)."""
    lock, last = threading.Lock(), [-gap]

    def paced(*args, **kwargs):
        with lock:
            wait = last[0] + gap - time.monotonic()
            if wait > 0 and not getattr(get, "spent", ""):  # a spent Meter asks nothing: no turn to wait for
                time.sleep(wait)
            last[0] = time.monotonic()
        return get(*args, **kwargs)
    return paced


def _details(items: list, read: Callable, workers: int = 4) -> list:
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(read, items))


def fetch_workday(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    get = get or get_json
    api, public, tenant = _workday_parts(board)

    def page(term, offset):
        d = get(f"{api}/jobs", body={"appliedFacets": {}, "limit": WORKDAY_PAGE, "offset": offset,
                                     "searchText": term})
        return d.get("jobPostings") or [], d.get("total") or 0
    results, cut, stopped = _searched(search, page, WORKDAY_PAGE, cap)
    postings = {}
    for p in results:
        if p.get("externalPath"):
            postings.setdefault(p["externalPath"].rsplit("_", 1)[-1], p)

    def kept(pid: str) -> Job | None:
        return known.get(f"workday:{board}:{pid}") if known else None

    def unplaced(pid: str) -> bool:
        """Read in full before the country (and the other ways of saying remote) were read."""
        s = kept(pid)
        return bool(s and s.description and s.country is None and (not wanted or wanted(s.title)))

    # chosen before the readers start, so which postings this run reads again doesn't depend on their timing
    reread = set([pid for pid in postings if unplaced(pid)][:WORKDAY_BACKFILL])

    def job(item) -> Job:
        pid, p = item
        stored = kept(pid)
        if stored and stored.description and pid not in reread:
            return stored  # read in full before: postings rarely change
        j = Job(source="workday", company=board, id=pid, title=(p.get("title") or "").strip(),
                url=public + p["externalPath"], company_name=tenant,
                locations=split_locations(p.get("locationsText") or ""), posted=_workday_posted(p.get("postedOn")))
        if wanted and not wanted(j.title):
            return j  # listed, not read: the title filter drops it anyway
        read = _unread_if_refused(lambda: _workday_read(j, api, p["externalPath"], get), j)
        return stored if stored and stored.description and not read.description else read
    return _read_so_far(_details(list(postings.items()), job), cut, stopped)


def search_totals(source: str, board: str, terms: list[str], get=None) -> dict[str, int] | None:
    """How many postings the board says it lists for each search term ("" is the whole board), one request a term,
    to set against how many a read takes (SEARCH_CAP a term); None for a source whose list doesn't say. A Jibe site
    has no search: only the whole board ("") is counted."""
    get = get or default_get(source)
    if source == "workday":
        api = _workday_parts(board)[0]

        def total(term):
            return get(f"{api}/jobs", body={"appliedFacets": {}, "limit": WORKDAY_PAGE, "offset": 0,
                                            "searchText": term}).get("total")
    elif source == "eightfold":
        api, domain = _eightfold_parts(board)

        def total(term):
            return ((get(_eightfold_search(api, domain, term, 0)) or {}).get("data") or {}).get("count")
    elif source == "oracle":
        api, site, _ = _oracle_parts(board)

        def total(term):
            return _oracle_page(get, api, site, term, 0).get("TotalJobsCount")
    elif source == "taleo":
        portal = _taleo_portal(board, get)

        def total(term):
            return (_taleo_page(get, board, portal, term, 1).get("pagingData") or {}).get("totalCount")
    elif source == "amazon":
        anywhere = _amazon_anywhere(board)

        def total(term):
            return _amazon_page(get, term, 0, anywhere).get("hits")
    elif source == "jibe":
        def total(term):
            return (get(_jibe_url(board, 0)) or {}).get("totalCount")
        terms = [""]
    else:
        return None
    return {term: total(term) or 0 for term in terms}


_REMOTE_WORDS = {"remote", "virtual"}


def _workday_remote(kind: str | None) -> bool | None:
    """Whether a Workday remote type says the job is remote. Each company names its own ("Remote", "Remote/Virtual",
    "Fully Remote"): it counts only when it says nothing else, so "Hybrid/Remote" and "Non-Remote" don't."""
    words = set(re.findall(r"[a-z]+", (kind or "").lower()))
    return True if words & _REMOTE_WORDS and words <= _REMOTE_WORDS | {"fully", "worker", "employee"} else None


def _workday_read(j: Job, api: str, path: str, get) -> Job:
    """Fill a Workday job from its posting (path: /job/<place>/<title>_<id>)."""
    info = (get(f"{api}{path}") or {}).get("jobPostingInfo") or {}
    j.title = j.title or (info.get("title") or "").strip()
    j.locations = split_locations(info.get("location") or "", *(info.get("additionalLocations") or [])) \
        or j.locations
    j.remote = _workday_remote(info.get("remoteType"))
    country = info.get("country") or (info.get("jobRequisitionLocation") or {}).get("country") or {}
    j.country = (country.get("descriptor") or "").strip()
    j.posted = _time(info.get("startDate")) or j.posted
    j.url = info.get("externalUrl") or j.url
    j.description = html_to_text(info.get("jobDescription") or "")
    _salary(j, j.description)
    return j


# -- Eightfold: board "tenant" or "tenant/domain", from https://tenant.eightfold.ai/careers?domain=domain

EIGHTFOLD_PAGE = 10
EIGHTFOLD_BACKFILL = 100  # stored jobs per board re-read each run to add the work site they were stored without
EIGHTFOLD_WORKERS = 1  # pages are 10 roles, so a big board is hundreds of requests: parallel ones get HTTP 429
EIGHTFOLD_GAP = 1.0  # seconds between requests: a big board answered HTTP 429 a few pages in back to back, ~45 at 0.5


def _eightfold_parts(board: str) -> tuple[str, str]:
    tenant, _, domain = board.partition("/")
    return f"https://{tenant}.eightfold.ai/api/pcsx", domain or f"{tenant}.com"


def _listish(value) -> list[str]:
    """Eightfold sends some lists as their Python repr: "['Denver, CO', 'Remote, United States']"."""
    if isinstance(value, list):
        return [str(v) for v in value]
    return re.findall(r"'([^']*)'", value or "") or ([value] if value else [])


def _worksite_remote(text: str) -> bool | None:
    """Whether an Eightfold work-site value ("0 days / week in-office – remote", "Up to 50% work from home") says the
    role is remote: True, not remote: False, or None when it doesn't say."""
    t = text.lower()
    days = re.search(r"(\d+)\s*days?\s*/?\s*(?:a |per )?(?:week\s*)?in[- ]office", t)
    if days:
        return int(days.group(1)) == 0
    home = re.search(r"(\d+)\s*%\s*(?:work(?:ing)? from home|remote)", t)
    if home:
        return int(home.group(1)) >= 100
    return True if "remote" in t else None


def _eightfold_job(board: str, pid: str, p: dict) -> Job:
    """A posting as the board's search lists it (or position_details, which has the same fields): no text yet."""
    _, domain = _eightfold_parts(board)
    tenant = board.partition("/")[0]
    where = p.get("workLocationOption") or ""
    posted = p.get("postedTs") or p.get("creationTs")
    return Job(source="eightfold", company=board, id=pid, title=(p.get("name") or "").strip(),
               url=f"https://{tenant}.eightfold.ai/careers/job/{pid}?domain={domain}", company_name=tenant,
               locations=split_locations(*_listish(p.get("locations"))), department=p.get("department") or "",
               remote=True if where == "remote" or (where == "remote_local" and not _listish(p.get("locations")))
               else None,
               posted=datetime.fromtimestamp(int(posted), UTC) if str(posted or "").isdigit() else None)


# Fields some tenants show on a job's page apart from its text, each kept as a line of it (knockout.py reads the
# final clearance): the line's label and the field's key.
EIGHTFOLD_FIELDS = (("Final clearance", "efcustomTextFinalclearancefortherole"),
                    ("Clearance required to start", "efcustomTextCustclearancepriortostart"),
                    ("Telework", "efcustomTextCustteleworklocation"))


def _eightfold_read(j: Job, info: dict) -> Job:
    """The posting's text, work site, travel, EIGHTFOLD_FIELDS and pay from its position_details."""
    j.url = info.get("publicUrl") or j.url
    site = " ".join(_listish(info.get("efcustomTextWorkSite")))
    travel = " ".join(_listish(info.get("efcustomTextRequiredTravel")))
    remote = _worksite_remote(site)  # the work site is the posting's own word: it beats workLocationOption
    j.remote = j.remote if remote is None else remote
    j.description = html_to_text(info.get("jobDescription") or "")
    _salary(j, j.description)
    # Always a first line, so a stored job without one is known to be unread (see fetch_eightfold's backfill).
    fields = [f"{label}: {value}" for label, key in EIGHTFOLD_FIELDS
              if (value := ", ".join(v.strip() for v in _listish(info.get(key)) if v.strip()))]
    j.description = "\n".join([f"Work site: {site or 'not stated'}"]
                              + ([f"Required travel: {travel}"] if travel else []) + fields + ["", j.description])
    return j


def _eightfold_posting(board: str, pid: str, get) -> Job:
    """One posting read on its own (position_details), rather than by listing the whole board."""
    api, domain = _eightfold_parts(board)
    info = (get(f"{api}/position_details?position_id={pid}&domain={quote(domain)}") or {}).get("data") or {}
    if not info.get("name"):
        raise NotFound(f"the eightfold board {board!r} doesn't list that job any more")
    return _eightfold_read(_eightfold_job(board, pid, info), info)


def fetch_eightfold(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    get = _paced(get or get_json, EIGHTFOLD_GAP)
    api, domain = _eightfold_parts(board)
    positions, cut = {}, []
    stopped = None  # the error a rate-limited board stopped with, once some pages were read
    for term in search or [""]:
        offset, total = 0, 1
        while offset < min(total, cap) and not stopped:
            try:
                d = (get(_eightfold_search(api, domain, term, offset)) or {}).get("data") or {}
            except SourceError as e:
                if not positions or isinstance(e, (NotFound, Refused)):
                    raise
                stopped = e  # newest first, so what was read is what's new: keep it, ask for the rest next run
                break
            found, total = d.get("positions") or [], d.get("count") or 0
            for p in found:
                positions.setdefault(str(p["id"]), p)
            offset = offset + EIGHTFOLD_PAGE if found else total
        if total > cap:
            cut.append(term)

    backfill = [EIGHTFOLD_BACKFILL]  # re-reads left this run: a big board's stored jobs are caught up over a few runs

    def job(item) -> Job:
        pid, p = item
        key = f"eightfold:{board}:{pid}"
        stored = known.get(key) if known else None
        if stored and stored.description:
            # Stored before the work site was read (it is the first line of the text): read again, a few per run.
            if stored.description.startswith("Work site:") or (wanted and not wanted(stored.title)) \
                    or backfill[0] <= 0:
                return stored
            backfill[0] -= 1
        j = _eightfold_job(board, pid, p)
        if wanted and not wanted(j.title):
            return j

        def read() -> Job:
            return _eightfold_read(j, (get(f"{api}/position_details?position_id={pid}&domain={quote(domain)}")
                                       or {}).get("data") or {})
        if stopped:  # the board is rate-limiting: keep the listing, read the posting next run
            return stored or j
        return _unread_if_refused(read, j) if not stored else _unread_if_refused(read, stored)
    jobs = _details(list(positions.items()), job, EIGHTFOLD_WORKERS)
    if stopped:
        raise Partial(f"{stopped}; kept the {len(jobs)} newest roles, older ones stay as they were", jobs)
    return Listed(jobs, cut_terms=cut)


def _eightfold_search(api: str, domain: str, term: str, offset: int) -> str:
    return f"{api}/search?domain={quote(domain)}&query={quote(term)}&start={offset}&sort_by=timestamp"


# -- Jibe (Google's careers-site product, over iCIMS and others): board is the site's host, e.g.
# careers.acme.com. The site's own /api/jobs lists every role with its full text, 100 a page.

JIBE_PAGE = 100


def _squash(text: str) -> str:
    return " ".join(text.split()).lower()


# How a posting whose place is just a country ("United States") says it's remote: a "Remote" line of its own, a
# "remote opportunity/role/position/work arrangement", or LinkedIn's #LI-Remote tag. Unless it says it isn't.
_REMOTE_TEXT = re.compile(r"^\s*remote\s*$|\b(?:fully )?remote (?:opportunity|role|position|work arrangement)\b"
                          r"|#LI-Remote\b", re.I | re.M)
_NOT_REMOTE_TEXT = re.compile(r"\b(?:not|isn't|is not) (?:a |eligible for )?(?:fully )?remote\b", re.I)


def _text_remote(text: str) -> bool:
    return bool(_REMOTE_TEXT.search(text)) and not _NOT_REMOTE_TEXT.search(text)


def _jibe_url(board: str, offset: int) -> str:
    return f"https://{board}/api/jobs?page={offset // JIBE_PAGE + 1}&limit={JIBE_PAGE}"


def fetch_jibe(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """Every role on a Jibe careers site. Small enough to read whole, so `search` and `wanted` aren't needed."""
    get = get or get_json

    def page(offset):
        d = get(_jibe_url(board, offset)) or {}
        if not isinstance(d, dict):  # some other site's /api/jobs: not a Jibe site (see probe)
            raise SourceError(f"{board}: not a Jibe careers site")
        return [j.get("data") or {} for j in d.get("jobs") or []], d.get("totalCount") or 0
    results = _search_all(page, JIBE_PAGE, cap)
    jobs = Listed([], cut=results.cut)
    for d in results:
        rid = str(d.get("req_id") or d.get("slug") or "")
        if not rid:
            continue
        text = html_to_text(d.get("description") or "")
        for k in ("responsibilities", "qualifications"):  # separate fields, or already in the description
            part = html_to_text(d.get(k) or "")
            if part and _squash(part.splitlines()[0]) not in _squash(text):
                text += "\n\n" + part
        where = d.get("location_name") or ""
        place = d.get("full_location") or where
        # Some sites list a remote role under the country alone and say "remote" only in the text
        country_only = _squash(place) in (_squash(d.get("country") or ""), "united states", "united states of america")
        j = Job(source="jibe", company=board, id=rid, title=(d.get("title") or "").strip(),
                # the site's own link when it gives one: not every Jibe site has /careers-home
                url=d.get("canonical_url") or (d.get("meta") or {}).get("canonical_url")
                or f"https://{board}/careers-home/jobs/{d.get('slug') or rid}",
                company_name=d.get("hiring_organization") or "",
                locations=split_locations(place),
                remote=True if "remote" in (where + " " + " ".join(d.get("tags6") or [])).lower()
                or (country_only and _text_remote(text)) else None,
                department=", ".join(c.get("name", "") for c in d.get("categories") or [] if c.get("name")),
                posted=_time(d.get("posted_date")), description=text.strip())
        _salary(j, j.description)
        jobs.append(j)
    return jobs


# -- Rippling: board is the slug in https://ats.rippling.com/<board>/jobs. The list names each role (once per
# place it's open in); the text is per posting, so only new postings whose titles match are read in full.

RIPPLING_API = "https://api.rippling.com/platform/api/ats/v1/board/{board}/jobs"


def fetch_rippling(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """Every role on a Rippling board. Small boards: `search` isn't needed, `wanted` and `known` save reads."""
    get = get or get_json
    api = RIPPLING_API.format(board=board)
    listed: dict[str, list[dict]] = {}
    for p in (get(api) or [])[:cap]:
        if p.get("uuid"):
            listed.setdefault(p["uuid"], []).append(p)

    def job(item) -> Job:
        pid, ps = item
        key = f"rippling:{board}:{pid}"
        if known and key in known and known[key].description:
            return known[key]
        p = ps[0]
        places = [(x.get("workLocation") or {}).get("label") or "" for x in ps]
        j = Job(source="rippling", company=board, id=pid, title=(p.get("name") or "").strip(),
                url=p.get("url") or f"https://ats.rippling.com/{board}/jobs/{pid}",
                locations=split_locations(*places), department=(p.get("department") or {}).get("label") or "")
        if wanted and not wanted(j.title):
            return j
        return _unread_if_refused(lambda: _rippling_read(j, f"{api}/{pid}", get), j)
    return _details(list(listed.items()), job)


def _rippling_read(j: Job, url: str, get) -> Job:
    info = get(url) or {}
    parts = info.get("description") or {}
    j.title = (info.get("name") or j.title).strip()
    j.company_name = (info.get("companyName") or "").strip()
    j.locations = split_locations(*(info.get("workLocations") or [])) or j.locations
    j.remote = True if any(is_remote(loc) for loc in j.locations) else None
    j.department = (info.get("department") or {}).get("name") or j.department
    j.posted = _time(info.get("createdOn"))
    j.description = "\n\n".join(t for t in (html_to_text(v) for v in parts.values() if isinstance(v, str)) if t)
    _salary(j, j.description)
    return j


# -- SmartRecruiters: board is the company id in https://careers.smartrecruiters.com/<board> (any case). Its
# Posting API (api.smartrecruiters.com) is closed to crawlers by that host's robots.txt, so this reads what the
# careers site itself shows, where robots.txt allows it: the site's list of roles (an HTML fragment, a page at a
# time: each names a role's title and link) and each role's own page on jobs.smartrecruiters.com, which carries
# its details as schema.org JobPosting markup. Only new postings whose titles match are read in full.

SMARTRECRUITERS_LIST = "https://careers.smartrecruiters.com/{board}/api/more"
SMARTRECRUITERS_JOB = "https://jobs.smartrecruiters.com/{board}/{id}"
_SR_LINK = re.compile(r'<a\s[^>]*href="(https://jobs\.smartrecruiters\.com/[^/"]+/(\d+)[^"]*)"[^>]*>.*?'
                      r'<h4[^>]*>(.*?)</h4>', re.S)


def _sr_listed(board: str, term: str, get, cap: int, found: dict | None = None) -> list[tuple[str, str, str]]:
    """(id, title, link) of every role the careers site lists for a search term (all of them for ""), up to cap.
    Pages are asked for one at a time until one adds nothing new: the site doesn't say how many there are. `found`,
    when given, is filled page by page, so it holds what was read when a page fails."""
    found = {} if found is None else found
    page = 0
    while len(found) < cap:
        query = f"search={quote(term)}&page={page}" if term else f"page={page}"
        before = len(found)
        for link, pid, title in _SR_LINK.findall(get(f"{SMARTRECRUITERS_LIST.format(board=board)}?{query}") or ""):
            found.setdefault(pid, (pid, html.unescape(re.sub(r"<[^>]+>", "", title)).strip(), link))
        if len(found) == before:
            break
        page += 1
    return list(found.values())[:cap]


def fetch_smartrecruiters(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """The roles on a SmartRecruiters careers site that the site's own search finds for each of `search` (every
    role, up to `cap`, with no terms), reading in full the ones whose titles pass `wanted` and aren't `known`."""
    get = get or get_text
    listed: dict[str, tuple[str, str, str]] = {}
    cut, stopped = [], None
    for term in search or [""]:
        found: dict[str, tuple[str, str, str]] = {}
        try:
            _sr_listed(board, term, get, cap, found)
        except OutOfTime as e:
            if not (listed or found):
                raise
            stopped = e
        if len(found) >= cap:
            cut.append(term)
        for item in list(found.values())[:cap]:
            listed.setdefault(item[0], item)
        if stopped:
            break

    def job(item) -> Job:
        pid, title, link = item
        key = f"smartrecruiters:{board}:{pid}"
        if known and key in known and known[key].description:
            return known[key]
        j = Job(source="smartrecruiters", company=board, id=pid, title=title, url=link)
        if wanted and not wanted(j.title):
            return j
        return _unread_if_refused(lambda: _sr_read(j, get), j)
    return _read_so_far(_details(list(listed.values()), job), cut, stopped)


def _sr_meta(page: str, prop: str) -> str:
    m = re.search(rf'<meta\s+itemprop="{prop}"\s+content="([^"]*)"', page)
    return html.unescape(m.group(1)).strip() if m else ""


def _sr_read(j: Job, get) -> Job:
    """Fill a SmartRecruiters job from its page's JobPosting markup. Raises NotFound when the job has expired
    (the page stays up, saying so)."""
    page = get(SMARTRECRUITERS_JOB.format(board=j.company, id=j.id)) or ""
    title = re.search(r'itemprop="title"[^>]*>(.*?)</h1>', page, re.S)
    if not title or "jobad--empty-state" in page:
        raise NotFound(f"that SmartRecruiters posting ({j.id}) has expired")
    j.title = html.unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip() or j.title
    j.company_name = _sr_meta(page, "name")
    if url := re.search(r'<meta\s+property="og:url"\s+content="(https://jobs\.smartrecruiters\.com/[^"]+)"', page):
        j.url = html.unescape(url.group(1))
    where = ", ".join(p for p in (_sr_meta(page, k) for k in ("addressLocality", "addressRegion", "addressCountry"))
                      if p)
    j.locations = split_locations(where)
    j.remote = True if re.search(r'workplaceType="remote"', page, re.I) else None
    j.posted = _time(_sr_meta(page, "datePosted"))
    start = page.find('itemprop="description"')
    if start >= 0:
        start = page.find(">", start) + 1
        ends = [i for i in (page.find(m, start) for m in ('class="video-disclaimer"', 'class="job-apply',
                                                            "</main>")) if i >= 0]
        j.description = html_to_text(page[start:min(ends) if ends else len(page)])
    if shown := srpay.page_pay(page):  # the details list's own pay line, outside the description
        j.set_pay(shown[0], shown[1], shown[3], shown[2])
    _salary(j, j.description)
    return j


# -- Oracle Recruiting Cloud (Oracle Fusion HCM's careers sites): board "<pod>.fa.<region>/<site>", from
# https://<pod>.fa.<region>.oraclecloud.com/hcmUI/CandidateExperience/en/sites/<site>. The site is built on a
# public REST API: searched like Workday, a page of requisitions at a time, and a new posting whose title matches
# is read in full from its own record.

ORACLE_PAGE = 100     # requisitions a search asks for at once (the careers site itself asks for 25)
ORACLE_WORKERS = 2
_ORACLE_HOST = re.compile(r"([\w-]+\.fa(?:\.[\w-]+)?)\.oraclecloud\.com")


def _oracle_parts(board: str) -> tuple[str, str, str]:
    """(API base, site, pod) for a board like "eeho.fa.us2/CX_45001"."""
    pod, _, site = board.partition("/")
    if not (re.fullmatch(r"[\w-]+\.fa(?:\.[\w-]+)?", pod) and re.fullmatch(r"[\w-]+", site)):
        raise SourceError(f"an Oracle board looks like pod.fa.region/SiteNumber, got {board!r}")
    return f"https://{pod}.oraclecloud.com/hcmRestApi/resources/latest", site, pod


def _oracle_url(board: str, pid: str) -> str:
    return f"{careers_url('oracle', board)}/job/{pid}"


def _oracle_places(r: dict) -> list[str]:
    return split_locations(r.get("PrimaryLocation") or "", *(s.get("Name") or "" for s in r.get("secondaryLocations")
                                                             or []))


def _oracle_remote(r: dict, places: list[str]) -> bool | None:
    return True if r.get("WorkplaceTypeCode") == "ORA_REMOTE" or any(is_remote(p) for p in places) else None


def fetch_oracle(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    get = get or get_json
    api, site, pod = _oracle_parts(board)

    def page(term, offset):
        d = _oracle_page(get, api, site, term, offset)
        return d.get("requisitionList") or [], d.get("TotalJobsCount") or 0
    results, cut, stopped = _searched(search, page, ORACLE_PAGE, cap, ORACLE_WORKERS)
    reqs = {}
    for r in results:
        if r.get("Id"):
            reqs.setdefault(str(r["Id"]), r)

    def job(item) -> Job:
        pid, r = item
        key = f"oracle:{board}:{pid}"
        if known and key in known and known[key].description:
            return known[key]
        places = _oracle_places(r)
        j = Job(source="oracle", company=board, id=pid, title=(r.get("Title") or "").strip(),
                url=_oracle_url(board, pid), company_name=pod.partition(".")[0], locations=places,
                remote=_oracle_remote(r, places), posted=_time(r.get("PostedDate")))
        if wanted and not wanted(j.title):
            return j
        return _unread_if_refused(lambda: _oracle_read(j, api, site, get), j)
    return _read_so_far(_details(list(reqs.items()), job, ORACLE_WORKERS), cut, stopped)


def _oracle_page(get, api: str, site: str, term: str, offset: int) -> dict:
    """One page of the requisitions a keyword finds ("": all of them), with how many there are (TotalJobsCount)."""
    # the finder's own separators (, ;) and quotes can't be in a keyword
    keyword = quote(" ".join(re.sub(r'[",;]', " ", term).split()), safe="")
    return ((get(f"{api}/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
                 f"&finder=findReqs;siteNumber={site},limit={ORACLE_PAGE},offset={offset}"
                 + (f",keyword={keyword}" if keyword else "")) or {}).get("items") or [{}])[0]


def _oracle_read(j: Job, api: str, site: str, get) -> Job:
    """Fill an Oracle job from its requisition's record."""
    d = (get(f"{api}/recruitingCEJobRequisitionDetails?expand=secondaryLocations,requisitionFlexFields"
             f"&onlyData=true&finder=ById;Id=%22{quote(j.id, safe='')}%22,siteNumber={site}") or {}).get("items") or []
    if not d:
        raise NotFound("that Oracle posting isn't open any more")
    info = d[0]
    j.title = (info.get("Title") or j.title).strip()
    j.locations = _oracle_places(info) or j.locations
    j.remote = _oracle_remote(info, j.locations)
    j.department = info.get("Category") or info.get("JobFunction") or j.department
    j.posted = _time(info.get("ExternalPostedStartDate")) or j.posted
    # the company's own fields: "Base Pay/Salary: New York,NY $137,750.00-$196,000.00", "Years: 3 to 5+ years"
    fields = "\n".join(f"{f['Prompt'].strip()}: {html_to_text(str(f['Value']))}"
                       for f in info.get("requisitionFlexFields") or [] if f.get("Prompt") and f.get("Value"))
    j.description = "\n\n".join(t for t in (*(html_to_text(info.get(k) or "") for k in (
        "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr",
        "OrganizationDescriptionStr")), fields) if t)
    _salary(j, j.description)
    return j


# -- Google (with YouTube and DeepMind): board "google" for its roles in the US, "google/any" for all of them.
# Google Careers publishes every open role, worldwide and with its full text, as one XML feed for job sites
# (~20 MB): one request a run, kept for a few minutes so a run's other reads of it don't fetch it again.

GOOGLE_FEED = "https://www.google.com/about/careers/applications/jobs/feed.xml"
GOOGLE_JOBS = "https://www.google.com/about/careers/applications/jobs/results/"
GOOGLE_KEEP = 600  # seconds a downloaded feed is used again (Google's own cache time is 25 minutes)
_google_feed_cache: list = []  # [(downloaded at, feed text)]
_google_lock = threading.Lock()
_US_PAY = re.compile(r"US: \$[\d,]+ - \$[\d,]+")  # pay is given per country; this is the US line
# Another country's line: "Canada: $86000 - $88000 (CAD)"
_OTHER_PAY = re.compile(r"\b[A-Z][\w .]*: \S{0,3}[\d,]+ - \S{0,3}[\d,]+ \([A-Z]{3}\)")
# Countries the feed sometimes names by a code that is also a US state's ("Alberta, CA")
_COUNTRY_CODES = {"CA": "Canada", "AU": "Australia", "DE": "Germany", "IN": "India", "ID": "Indonesia",
                  "IL": "Israel", "AR": "Argentina", "CO": "Colombia"}


def _google_feed(get) -> ET.Element:
    if get:  # tests, or a caller with its own cache
        text = get(GOOGLE_FEED)
    else:
        with _google_lock:
            if not _google_feed_cache or time.monotonic() - _google_feed_cache[0][0] > GOOGLE_KEEP:
                _google_feed_cache[:] = [(time.monotonic(), get_text(GOOGLE_FEED, timeout=120))]
            text = _google_feed_cache[0][1]
    _not_a_page(text, GOOGLE_FEED, "a feed")
    try:
        return ET.fromstring(text)
    except ET.ParseError as e:
        raise Unreadable(f"{GOOGLE_FEED}: the feed isn't readable ({e})") from None


def _google_anywhere(board: str) -> bool:
    if board not in ("google", "google/any"):
        raise SourceError(f"the Google board is google (its US roles) or google/any, got {board!r}")
    return board == "google/any"


def _google_places(e: ET.Element) -> list[str]:
    """Each <location> as "City, ST, USA": the feed spreads it over city, state and country however it likes."""
    places = []
    for loc in e.iter("location"):
        city, state, country = ((loc.findtext(k) or "").strip() for k in ("city", "state", "country"))
        places.append(", ".join(p for p in (city, state, _COUNTRY_CODES.get(country, country)) if p))
    return split_locations(*places)


def _google_job(e: ET.Element, board: str, read: bool = True) -> Job:
    """A Job from one feed entry; `read` False keeps it without its text, like a searched board's unread one."""
    jid = (e.findtext("jobid") or "").strip()
    slug = urlparse(e.findtext("url") or "").path.rstrip("/").rsplit("/", 1)[-1]
    j = Job(source="google", company=board, id=jid, title=(e.findtext("title") or "").strip(),
            url=GOOGLE_JOBS + (slug if slug.startswith(f"{jid}-") else jid), company_name=e.findtext("employer") or "",
            locations=_google_places(e), remote=True if (e.findtext("isRemote") or "").lower() == "yes" else None,
            department=", ".join((c.text or "").replace("_", " ").title() for c in e.iter("category")
                                 if c.text and c.text != "JOB_CATEGORY_UNSPECIFIED"),
            posted=_time(e.findtext("published")))
    if read:
        j.description = html_to_text(e.findtext("description") or "")
        if us := _US_PAY.search(j.description):
            _salary(j, us.group(0))
        elif lines := _OTHER_PAY.findall(j.description):  # pay in another country's currency isn't a US range
            _google_other_pay(j, lines)
        else:
            _salary(j, j.description)
    return j


def _google_other_pay(j: Job, lines: list[str]) -> None:
    """The pay of a role outside the US, from the feed's line for a country it is in ("Canada: $86000 - $88000
    (CAD)"), in the currency the line names. No pay is set when no line is for one of its places."""
    places = " ".join(j.locations).lower()
    for line in lines:
        country, _, rest = line.partition(":")
        if country.strip().lower() in places and (found := otherpay.pay_in(rest)):
            j.set_pay(found[0], found[1], rest.rstrip()[-4:-1], found[2])
            return


def _title_has(title: str, terms) -> bool:
    """A search term's words are all in the title ("platform engineer" finds "Senior Platform Engineer")."""
    title = title.lower()
    return any(all(w in title for w in re.findall(r"\w+", t.lower())) for t in terms)


def fetch_google(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """Google's roles (its US ones, for board "google") whose titles have one of the `search` terms' words, all
    of them with no terms. One request whatever the size, so `cap` and `known` aren't needed. A role whose title
    fails `wanted` is kept without its text, as a searched board keeps one it didn't read."""
    anywhere, jobs = _google_anywhere(board), []
    for e in _google_feed(get).iter("job"):
        title = e.findtext("title") or ""
        if not (e.findtext("jobid") or "").strip() or (search and not _title_has(title, search)):
            continue
        if not (anywhere or any(in_us(p) for p in _google_places(e))):
            continue
        jobs.append(_google_job(e, board, read=not (wanted and not wanted(title.strip()))))
    return jobs


def _google_posting(pid: str, board: str, get) -> Job:
    for e in _google_feed(get).iter("job"):
        if (e.findtext("jobid") or "").strip() == pid:
            return _google_job(e, board)
    raise NotFound("Google Careers doesn't list that job any more")


# -- Avature: board "host/portal", from a link like https://jobs.acme.com/en_US/careers/JobDetail/<title>/<id>
# (on the company's own domain, or acme.avature.net). The portal's sitemap, which its robots.txt points search
# engines to, lists every posting's link with its title in it, so the titles are matched from there and only the
# new postings that match are read, from their public pages. A portal whose sitemap lists no postings is read
# from its RSS job feed instead, one search per term; the feed gives a search's 20 oldest roles at most. A portal
# whose sitemap and feed both answer empty (some do, with HTTP 200) is read from its public search page,
# SearchJobs, the one a visitor sees: each result's JobDetail link and title, page by page (jobOffset).
# robots.txt rules out links with qtvc= on every Avature portal: they're never asked for.

STEPS: list[dict] | None = None  # when a list (`jobwatch solve --trace`), the strategies note what each step read


def note(step: str, **fields):
    """Note what a step of a strategy read, when a trace is being kept (STEPS): never cookies or headers' values."""
    if STEPS is not None:
        STEPS.append({"step": step, **fields})


def _page_title(text: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title\s*>", text or "", re.S | re.I)
    return " ".join(html.unescape(m.group(1)).split())[:200] if m else ""


def _around_job_link(text: str, size: int = 1500) -> str:
    """The page's markup around its first JobDetail link: how a result is laid out, for a trace. What a form's
    fields hold (a typed search, a hidden token) is left out."""
    at = (text or "").find("JobDetail")
    return without_field_values(text[max(0, at - size // 3):at + size] if at >= 0 else "")


def without_field_values(markup: str) -> str:
    """The markup without what its form fields hold (a typed search, a hidden token): for a trace."""
    return re.sub(r"(<(?:input|textarea)\b[^>]*?)\s\bvalue\s*=\s*(\"[^\"]*\"|'[^']*')", r"\1", markup, flags=re.I)


def trace_pages(source: str, board: str) -> list[str]:
    """The pages of a board a trace has the window look at once the read is done, as a visitor sees them (a page
    can fill its list in with a script that a plain read of its address never runs)."""
    return [f"{_avature_base(board)}/SearchJobs/?jobRecordsPerPage={AVATURE_PER_PAGE}"] if source == "avature" else []


AVATURE_WORKERS = 2  # postings are web pages: read a couple at a time
AVATURE_FEED_MAX = 20
AVATURE_PER_PAGE = 50   # results asked for per search page (a portal may show fewer)
AVATURE_PAGES = 20      # search pages read per term, at most
_ANCHOR = re.compile(r'<a\b[^>]*?\bhref\s*=\s*"([^"]+)"[^>]*>(.*?)</a\s*>', re.S | re.I)
_AVATURE_LOCALE = re.compile(r"^[a-z]{2}_[A-Z]{2}$")  # Avature links often start /en_US/
_AVATURE_FIELD = re.compile(r'<div class="article__content__view__field\b([^"]*)"[^>]*>')
_AVATURE_LABEL = re.compile(r'<div class="article__content__view__field__label[^"]*"[^>]*>')
_AVATURE_VALUE = re.compile(r'<div class="article__content__view__field__value[^"]*"[^>]*>')
_DIV = re.compile(r"<(/?)div\b[^>]*>", re.I)
# Other portals lay a field out as <div class="article__view__item"> holding a field-title and a
# field-value <span>, and list a posting's places in the header, one paragraph each.
_AVATURE_ITEM = re.compile(r'<div class="article__view__item\b([^"]*)"[^>]*>')
_AVATURE_ITEM_PART = re.compile(r'<span\b[^>]*\bclass="field-(title|value)"[^>]*>')
_SPAN = re.compile(r"<(/?)span\b[^>]*>", re.I)
_AVATURE_PLACES = re.compile(r'<div class="article__header--locations\b[^"]*"[^>]*>')
_PARAGRAPH = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S)
_AVATURE_DEPARTMENT = ("career area", "business area", "career field", "department", "category", "job family",
                       "job category", "function", "area")
_AVATURE_POSTED = ("date", "posted", "posted date", "date posted", "posting date", "publish date")
_AVATURE_DATES = ("%A, %B %d, %Y", "%B %d, %Y", "%d-%b-%Y", "%Y-%m-%d", "%m/%d/%Y", "%d %B %Y")
# Most portals leave the posting's text unlabeled; some label it ("Job Description and Requirements")
_AVATURE_TEXT = re.compile(r"\b(description|requirements|responsibilities|qualifications|about the (role|job))\b", re.I)


def _avature_base(board: str) -> str:
    host, _, portal = board.partition("/")
    if not (host and portal) or "/" in portal:
        raise SourceError(f"an Avature board is a careers site's host and portal, like jobs.acme.com/careers, "
                          f"got {board!r}")
    return f"https://{host}/{portal}"


def _avature_board(url: str) -> str | None:
    """ "host/portal" from any link on an Avature portal: the portal is the path's first part after a locale."""
    parsed = urlparse(url if "//" in url else f"https://{url}")
    parts = [p for p in parsed.path.split("/") if p and not _AVATURE_LOCALE.match(p)]
    return f"{parsed.netloc.lower()}/{parts[0]}" if parts else None


def _avature_company(board: str) -> str:
    """The company a portal's host names: acme for acme.avature.net or jobs.acme.com."""
    labels = board.partition("/")[0].split(".")
    return labels[0] if board.partition("/")[0].endswith(".avature.net") or len(labels) < 2 else labels[-2]


def _avature_get(url: str, get) -> str:
    if "qtvc=" in url:  # robots.txt: not for robots
        raise SourceError(f"{url}: Avature asks robots not to read links with qtvc=")
    return get(url)


def _avature_id(url: str) -> str | None:
    """A posting's number, from .../JobDetail/<title>/<id> (or .../JobDetail?jobId=<id>)."""
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]
    if "JobDetail" not in parts:
        return None
    rest = parts[parts.index("JobDetail") + 1:]
    if rest and rest[-1].isdigit():
        return rest[-1]
    jid = parse_qs(parsed.query).get("jobId", [""])[0]
    return jid if jid.isdigit() else None


def _avature_slug_title(url: str) -> str:
    """The title in a JobDetail link ("Sr-Platform-Engineer-REMOTE"), as words."""
    parts = [p for p in urlparse(url).path.split("/") if p]
    rest = parts[parts.index("JobDetail") + 1:] if "JobDetail" in parts else []
    return " ".join(rest[0].split("-")).strip() if len(rest) == 2 else ""


_LOC = re.compile(r"<(?:\w+:)?loc\b[^>]*>\s*(?:<!\[CDATA\[(.*?)\]\]>|(.*?))\s*</(?:\w+:)?loc\s*>", re.S | re.I)
_HTML_START = re.compile(r"\s*(?:<\?xml[^>]*>\s*)?(?:<!doctype\s+html|<html\b)", re.I)


def _not_a_page(text: str, url: str, what: str):
    """Raise for what came back where an XML file was asked for, when it is a web page: a bot challenge is Blocked,
    any other page is Unreadable (an error page served with a 200, say). Does nothing for XML."""
    if challenge_page(text):
        raise Refused(f"{url}: {CHALLENGED}")
    if _HTML_START.match(text[:300]):
        why = unavailable_page(text)
        raise Unreadable(f"{url}: a web page came back, not {what}" + (f" ({why})" if why else ""))


def _sitemap_locs(text: str, url: str) -> list[str]:
    """The links in a sitemap (or an index of sitemaps). A file that isn't well-formed XML (cut short, a stray
    character, an unclosed tag, which big careers sites' generators produce) is still read: the <loc> entries are
    taken from the text, the standard fallback. A web page in its place is Blocked or Unreadable, not an XML error."""
    if not (text or "").strip():  # some portals answer with an empty sitemap
        return []
    _not_a_page(text, url, "a sitemap")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        if locs := [html.unescape(cdata or plain).strip() for cdata, plain in _LOC.findall(text)]:
            return [loc for loc in locs if loc]
        raise Unreadable(f"{url}: the sitemap isn't readable ({e})") from None
    return [(e.text or "").strip() for e in root.iter() if e.tag.rsplit("}", 1)[-1] == "loc"]


def _avature_sitemap(base: str, get) -> list[str]:
    """Every posting link in the portal's sitemap (the en_US one, when there's one per language)."""
    url = f"{base}/sitemap_index.xml"
    text = _avature_get(url, get)
    locs = _sitemap_locs(text, url)
    maps = [loc for loc in locs if loc.endswith(".xml")]
    note("sitemap index", url=url, chars=len(text or ""), links=len(locs), sitemaps=len(maps))
    if maps:  # an index of sitemaps, one per language
        url = next((m for m in maps if "/en_US/" in m), maps[0])
        text = _avature_get(url, get)
        locs = _sitemap_locs(text, url)
        note("sitemap", url=url, chars=len(text or ""), links=len(locs))
    found = [loc for loc in locs if _avature_id(loc) and "qtvc=" not in loc]
    note("sitemap postings", postings=len(found))
    return found


def _avature_feed(base: str, term: str, get) -> list[tuple[str, str, datetime | None]]:
    """(link, title, posted) for a search's roles in the portal's RSS feed: its 20 oldest, at most."""
    url = f"{base}/SearchJobs/feed/" + (f"?search={quote(term)}" if term else "")
    text = _avature_get(url, get)
    note("feed", url=url, chars=len(text or ""))
    if not (text or "").strip():  # a portal that lists its roles elsewhere (Intuit's) answers with nothing
        return []
    _not_a_page(text, url, "a feed")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise Unreadable(f"{url}: the feed isn't readable ({e})") from None
    found = []
    for item in root.iter("item"):
        link = (item.findtext("link") or "").strip()
        try:
            posted = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError):
            posted = None
        if _avature_id(link) and "qtvc=" not in link:
            found.append((link, (item.findtext("title") or "").strip(), posted))
    note("feed roles", url=url, roles=len(found))
    return found


_HEADING = re.compile(r"<h[1-4]\b[^>]*>.*?</h[1-4]\s*>", re.S | re.I)
_AVATURE_TOTAL = re.compile(r"\bof\s+([\d,]+\+?)\s+results?\b", re.I)  # "1-9 of 10+ results" over a page's results


def _avature_results(markup: str, url: str, known: dict) -> dict[str, tuple[str, str]]:
    """{posting number: (link, title)} for the postings `markup` links to (`url` is where it was read) that aren't
    in `known` already, each titled by the longest text among its links."""
    out: dict[str, tuple[str, str]] = {}
    for href, inner in _ANCHOR.findall(markup):
        link = urljoin(url, html.unescape(href))
        pid, title = _avature_id(link), html_to_text(inner).strip()
        if pid and title and "qtvc=" not in link and pid not in known and len(title) > len(out.get(pid, ("", ""))[1]):
            out[pid] = (link, title)
    return out


def _avature_search(base: str, term: str, get, cap: int = SEARCH_CAP, pages: int = 0,
                    limits: list | None = None) -> list[tuple[str, str, None]]:
    """(link, title, None) for a search's roles on the portal's public search page, page after page until a page
    brings nothing new, `cap` roles or `pages` pages (AVATURE_PAGES unless a board says more). A portal with no
    search page (404) has none here. A list that stops at a limit before the portal's own total is reached is
    noted in `limits` (what stopped it, how many were read, of how many the portal says there are)."""
    found: dict[str, tuple[str, str, None]] = {}
    offset, pages, total, stopped = 0, pages or AVATURE_PAGES, "", ""
    for _ in range(pages):
        params = {"search": term} if term else {}
        url = f"{base}/SearchJobs/?" + urlencode({**params, "jobRecordsPerPage": AVATURE_PER_PAGE, "jobOffset": offset})
        try:
            text = _avature_get(url, get) or ""
        except NotFound:
            note("search page", url=url, not_found=True)
            break
        if challenge_page(text):
            note("search page", url=url, chars=len(text), title=_page_title(text), challenged=True)
            raise Refused(f"{url}: {CHALLENGED}")
        # A result links to its posting more than once (its category, its title, its place, "Apply"): its title is the
        # link in its heading, else the longest text among them.
        titles = _avature_results(text, url, found)
        titles.update(_avature_results(" ".join(_HEADING.findall(text)), url, found))  # a heading's link is the title
        anchors = job_anchors = 0
        for href, _ in _ANCHOR.findall(text):
            anchors += 1
            job_anchors += bool(_avature_id(urljoin(url, html.unescape(href))))
        if STEPS is not None:
            note("search page", url=url, chars=len(text), title=_page_title(text),
                 text=" ".join(html_to_text(text).split())[:300], anchors=anchors, job_links=job_anchors,
                 jobdetail_mentions=text.count("JobDetail"), new_roles=len(titles),
                 roles_so_far=len(found) + len(titles), markup=_around_job_link(text))
        for pid, (link, title) in titles.items():
            found[pid] = (link, title, None)
        if m := _AVATURE_TOTAL.search(text):
            total = m.group(1)
        if not titles:
            if total.isdigit() and int(total) > len(found):  # it says there are more than its pages gave
                stopped = "a page with nothing new"
            break
        if len(found) >= cap:
            stopped = f"the {cap:,}-role limit" if cap >= SEARCH_CAP else ""
            break
        offset += len(titles)
    else:  # a portal with more results than `pages` pages hold is listed only that far
        stopped = f"the {pages}-page limit"
    if stopped and not (total.isdigit() and int(total) <= len(found)):  # unless the portal's own total was reached
        note("search page limit", term=term, pages=pages, roles=len(found), of=total)
        if limits is not None:
            limits.append({"why": stopped, "read": len(found), "of": total})
    return list(found.values())[:cap]


def fetch_avature(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP, places=(),
                  max_pages: int = 0) -> list[Job]:
    """The roles on an Avature portal whose titles have one of the `search` terms' words (all of them, with no
    terms), listed from its sitemap, else its feed, else its search page; only the ones whose titles pass `wanted`
    and that aren't in `known` are read in full, from their pages. With no title words, `places` (plain words of
    the person's location filters) are what the feed and the search page are asked for, and any title they list
    stays: the portal's own keyword search matches a posting's place. A search page is read `max_pages` pages deep
    (AVATURE_PAGES without it); a list that stops at that limit, or at `cap` roles, short of the portal's own
    total is raised as Partial, so it is kept but never taken as the whole board. So is a feed that is full
    (AVATURE_FEED_MAX roles) when the search page doesn't list everything. A list asked for by place is cut: a role
    elsewhere is missing from it, not closed."""
    get = get or get_text
    base = _avature_base(board)
    asked = list(search) or list(places) or [""]
    limits: list[dict] = []
    note("avature", board=board, terms=list(search), places=list(places), max_pages=max_pages)
    links = _avature_sitemap(base, get)
    via, found = "sitemap", []
    if links:
        found = [(link, _avature_slug_title(link), None) for link in links]
    else:
        via = "feed"
        for term in asked:
            feed = _avature_feed(base, term, get)
            found += feed
            if len(feed) >= AVATURE_FEED_MAX and cap >= SEARCH_CAP:  # the feed stops there: there may be more
                found += _avature_past_feed(base, term, feed, get, cap, max_pages, limits)
    if not found:
        via = "search page"
        found = [f for term in asked for f in _avature_search(base, term, get, cap, max_pages, limits)]
    listed: dict[str, tuple] = {}
    for link, title, posted in found:
        if title and (not search or _title_has(title, search)):
            listed.setdefault(_avature_id(link), (link, title, posted))
    note("avature listed", via=via, found=len(found), with_the_terms=len(listed))

    def job(item) -> Job:
        pid, (link, title, posted) = item
        key = f"avature:{board}:{pid}"
        if known and key in known and known[key].description:
            kept = known[key]  # read before its text's hiring locations counted
            kept.locations = split_locations(*kept.locations, *hiring_locations(kept.description))
            return kept
        j = Job(source="avature", company=board, id=pid, title=title, url=link,
                company_name=_avature_company(board), posted=posted)
        if wanted and not wanted(j.title):
            return j
        return _unread_if_refused(lambda: _avature_read(j, get), j)
    jobs = _details(list(listed.items())[:cap], job, AVATURE_WORKERS)
    if limits and cap >= SEARCH_CAP:  # a caller that asked for a few roles (a look at the list) knows it is partial
        first = limits[0]
        of = f" of {first['of']}" if first["of"] else ""
        raise Partial(f"read {first['read']:,}{of} results ({first['why']} stopped it); raise this board's max_pages "
                      "in the watchlist, or narrow its location filter", jobs)
    if places and not search and via != "sitemap":
        return Listed(jobs, cut=True, quiet=True)
    return jobs


def _avature_past_feed(base: str, term: str, feed: list, get, cap: int, max_pages: int, limits: list) -> list:
    """What a term's search page lists, for a feed that is full. Unless the page lists all of the feed's roles and
    reads to its end, the read is noted in `limits`: it isn't the whole list."""
    try:
        pages = _avature_search(base, term, get, cap, max_pages, limits)
    except SourceError as e:  # the feed did answer: keep it
        note("search page", term=term, error=str(e))
        pages = []
    if not {_avature_id(link) for link, _, _ in feed} <= {_avature_id(link) for link, _, _ in pages}:
        limits.append({"why": f"the feed's {AVATURE_FEED_MAX}-role limit, with a search page that lists no more,",
                       "read": len(feed), "of": ""})
    return pages


def _inner_div(page: str, start: int, tag: re.Pattern = _DIV) -> str:
    """What's inside the <div> (or other `tag`) whose opening tag ends at `start`, up to its own closing tag."""
    depth = 1
    for m in tag.finditer(page, start):
        depth += -1 if m.group(1) else 1
        if not depth:
            return page[start:m.start()]
    return page[start:]


def _avature_fields(page: str) -> list[tuple[str, str]]:
    """(label, text) for each field a posting's page shows, in order; the long ones have no label."""
    fields = []
    for m in _AVATURE_FIELD.finditer(page):
        if "visibility--hidden" in m.group(1):  # copies of a field, for the page's own scripts
            continue
        body = _inner_div(page, m.end())
        label, value = _AVATURE_LABEL.search(body), _AVATURE_VALUE.search(body)
        text = html_to_text(_inner_div(body, value.end())) if value else ""
        if text:
            fields.append((html_to_text(_inner_div(body, label.end())).rstrip(":").strip() if label else "", text))
    for m in _AVATURE_ITEM.finditer(page):
        if "visibility--hidden" in m.group(1):
            continue
        body = _inner_div(page, m.end())
        parts: dict[str, str] = {}
        for part in _AVATURE_ITEM_PART.finditer(body):
            parts.setdefault(part.group(1), html_to_text(_inner_div(body, part.end(), _SPAN)))
        if parts.get("value"):
            fields.append((parts.get("title", "").rstrip(":").strip(), parts["value"]))
    return fields


def _avature_header_places(page: str) -> list[str]:
    """The places a posting's header lists ("Same job available in 40 locations"), one paragraph each."""
    m = _AVATURE_PLACES.search(page)
    return [t for p in _PARAGRAPH.findall(_inner_div(page, m.end())) if (t := html_to_text(p))] if m else []


def _postings_in(data) -> list[dict]:
    if isinstance(data, list):
        return [p for item in data for p in _postings_in(item)]
    if not isinstance(data, dict):
        return []
    kind = data.get("@type")
    found = [data] if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind) else []
    return found + _postings_in(data.get("@graph", []))


def job_postings(page: str) -> list[dict]:
    """Every schema.org JobPosting on the page, in order."""
    found = []
    for m in re.finditer(r"<script[^>]*type=[\"']?application/ld(?:\+|&#x2B;|&#43;)json[\"']?[^>]*>(.*?)</script>",
                         page, re.S | re.I):
        try:
            # strict=False: some sites write a description's line breaks into the string as they are
            found += _postings_in(json.loads(m.group(1).strip(), strict=False))
        except json.JSONDecodeError:
            continue
    return found


def job_posting_data(page: str) -> dict | None:
    """The page's schema.org JobPosting, if it has one."""
    return next(iter(job_postings(page)), None)


def _ld_text(value) -> str:
    """A JobPosting's text field as plain text: HTML or plain, with its lines' stray indentation dropped."""
    text = html.unescape(str(value or ""))
    if re.search(r"<[a-z][^>]*>", text, re.I):
        return html_to_text(text)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line.strip() for line in text.splitlines())).strip()


def _avature_date(text: str) -> datetime | None:
    for fmt in _AVATURE_DATES:
        try:
            return datetime.strptime(text.strip(), fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def _meta(page: str, name: str) -> str:
    m = re.search(r'<meta (?:property|name)="' + re.escape(name) + r'" content="([^"]*)"', page)
    return html.unescape(html.unescape(m.group(1))).strip() if m else ""  # Avature escapes these twice


def _avature_read(j: Job, get) -> Job:
    """Fill an Avature job from its posting's page: labeled fields (place, date, area) and the text, or the page's
    JobPosting markup where it has one (its text then leaves out the portal's stock sections)."""
    page = _avature_get(j.url, get)
    fields = _avature_fields(page)
    named = {label.lower(): text for label, text in fields if label}
    # og:title is the title the page shows, or (some portals) "Check out this job at <company>, <title>"; a page can
    # carry two JobPostings, one named by an internal requisition title: the one og:title ends with is the shown one
    postings, og = job_postings(page), _meta(page, "og:title")
    shown = next((p for p in postings if (t := _ld_text(p.get("title"))) and og.endswith(t)), None)
    data = shown or (postings[0] if postings else {})
    j.title = _ld_text(shown["title"]) if shown else (og or _ld_text(data.get("title")) or j.title)
    j.url = _meta(page, "og:url") or j.url
    places = [line for label, text in named.items() if label.startswith("location") or label.endswith(" location")
              for line in text.splitlines()]
    places += _avature_header_places(page)
    parts = [named.get(k, "") for k in ("city", "state", "state/province", "country/region", "country")]
    places += [", ".join(p for p in parts if p)]
    for label, text in fields:  # "Additional Locations: * United States of America - Colorado - Golden"
        if not label and text.lower().startswith("additional locations"):
            places += [", ".join(reversed(line[2:].split(" - "))) for line in text.splitlines() if line[:2] == "* "]
    j.locations = split_locations(*places) or j.locations
    workplace = " ".join(t for k, t in named.items() if "remote" in k or "workplace" in k)
    j.remote = True if is_remote(workplace) or any(is_remote(p) for p in j.locations) else None
    j.department = next((named[k] for k in _AVATURE_DEPARTMENT if k in named), j.department)
    j.company_name = named.get("company") or j.company_name
    created = re.search(r"\bcreated (\d{1,2}-\w{3}-\d{4})", _meta(page, "Description"))
    j.posted = next((d for k in _AVATURE_POSTED if k in named and (d := _avature_date(named[k]))), None) \
        or (_avature_date(created.group(1)) if created else None) or _time(data.get("datePosted")) or j.posted
    j.description = _ld_text(data.get("description")) or "\n\n".join(
        text for label, text in fields if not label or _AVATURE_TEXT.search(label))
    # "HIRING LOCATIONS: Dayton - OH, Boise - ID" in the text, where the Location field names only Dayton
    j.locations = split_locations(*j.locations, *hiring_locations(j.description))
    _salary(j, j.description)
    return j


# -- iCIMS: board is the company's slug in https://careers-<slug>.icims.com, or the whole host for a site on another
# one (jobs-acme.icims.com, acme.icims.com). The site's pages show their content in an iframe; asked for with
# in_iframe=1 they're plain HTML: the list of roles a page at a time (each names a role's title, link and place)
# and each role's own page, which carries its details as schema.org JobPosting markup. Only new postings whose
# titles match are read in full. robots.txt closes only the sign-in, referral and candidate pages.

ICIMS_LIST = "https://{host}/jobs/search?ss=1&in_iframe=1&pr={page}"
ICIMS_JOB = "https://{host}/jobs/{id}/job?in_iframe=1"
ICIMS_WORKERS = 2  # postings are web pages: read a couple at a time
ICIMS_TIMEOUT = 60  # seconds: a tenant's list page can be slow to build (a 30 s read timed out, 11/27), and is retried
_ICIMS_HOST = re.compile(r"([\w-]+)\.icims\.com")
_ICIMS_NOT_SITES = {"www", "api", "login", "app", "admin", "static"}
_ICIMS_CARD = re.compile(r'<li class="iCIMS_JobCardItem">(.*?)</li>', re.S)
_ICIMS_LINK = re.compile(r'<a href="([^"]*/jobs/(\d+)/[^"]*?/job)[^"]*"[^>]*>.*?<h3[^>]*>(.*?)</h3>', re.S)
_ICIMS_PLACE = re.compile(r'Job Locations</span>\s*<span[^>]*>(.*?)</span>', re.S)
_ICIMS_PAGES = re.compile(r"Page \d+ of (\d+)")
_ICIMS_SITE = re.compile(r"<title>\s*Job Listings at (.+?)\s*</title>", re.S)


def _icims_host(board: str) -> str:
    host = board if "." in board else f"careers-{board}.icims.com"
    if not re.fullmatch(r"[\w-]+\.icims\.com", host):
        raise SourceError(f"an iCIMS board is a careers site's name, like acme (careers-acme.icims.com), or its "
                          f"whole host, like jobs-acme.icims.com, got {board!r}")
    return host


def _icims_board(url: str) -> str | None:
    """The board from any link on an iCIMS careers site: the slug of a careers-<slug> host, else the whole host."""
    host = urlparse(url if "//" in url else f"https://{url}").netloc.lower()
    m = _ICIMS_HOST.fullmatch(host)
    if not m or m.group(1) in _ICIMS_NOT_SITES:
        return None
    return m.group(1).removeprefix("careers-") if m.group(1).startswith("careers-") else host


def _icims_company(board: str) -> str:
    """The company a site's host names: acme for careers-acme.icims.com or jobs-acme.icims.com."""
    name = board.partition(".")[0]
    return re.sub(r"^(?:careers|jobs)-", "", name)


def _icims_place(text: str) -> list[str]:
    """Places from a page's "US-MA-Boston | US-Remote" (country-region-city) as "Boston, MA, US", "Remote, US"."""
    places = []
    for raw in re.split(r"\||\n", html.unescape(text)):
        parts = raw.strip().split("-")
        if len(parts) > 1 and re.fullmatch(r"[A-Z]{2}", parts[0]):
            region = parts[1] if len(parts) > 2 and re.fullmatch(r"[A-Z]{2}", parts[1]) else ""
            city = "-".join(parts[2 if region else 1:])
            places.append(", ".join(p for p in (city, region, parts[0]) if p))
        elif raw.strip():
            places.append(raw.strip())
    return split_locations(*places)


def _icims_listed(host: str, get, cap: int) -> tuple[list[tuple[str, str, str, list[str]]], str]:
    """(id, title, link, places) of every role the site lists, up to cap, and the company its pages are titled
    with ("Job Listings at Initech"), "" if they aren't. Pages are asked for one at a time until the last the first
    one names (or one with no roles, if it doesn't say how many there are)."""
    found: dict[str, tuple[str, str, str, list[str]]] = {}
    page, pages, name = 0, 1, ""
    while len(found) < cap and page < pages:
        text = get(ICIMS_LIST.format(host=host, page=page)) or ""
        if not name and (site := _ICIMS_SITE.search(text)):
            name = html.unescape(site.group(1))
        if m := _ICIMS_PAGES.search(text):
            pages = int(m.group(1))
        else:
            pages = page + 2  # not said: go on until a page has no roles
        before = len(found)
        for card in _ICIMS_CARD.findall(text):
            if link := _ICIMS_LINK.search(card):
                where = _ICIMS_PLACE.search(card)
                title = html.unescape(re.sub(r"<[^>]+>", "", link.group(3))).strip()
                found.setdefault(link.group(2), (link.group(2), title, link.group(1),
                                                 _icims_place(re.sub(r"<[^>]+>", "", where.group(1))) if where else []))
        if len(found) == before:
            break
        page += 1
    return list(found.values())[:cap], name


def fetch_icims(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """Every role on an iCIMS careers site (up to `cap`), reading in full the ones whose titles pass `wanted` and
    aren't `known`. The site's list has no title search of its own, so `search` isn't used."""
    get = get or (lambda url: get_text(url, timeout=ICIMS_TIMEOUT))
    listed, name = _icims_listed(_icims_host(board), get, cap)
    name = name or _icims_company(board)

    def job(item) -> Job:
        pid, title, link, places = item
        key = f"icims:{board}:{pid}"
        if known and key in known and known[key].description:
            return known[key]
        j = Job(source="icims", company=board, id=pid, title=title, url=link, company_name=name,
                locations=places, remote=True if any(is_remote(p) for p in places) else None)
        if wanted and not wanted(j.title):
            return j
        return _unread_if_refused(lambda: _icims_read(j, get), j)
    return Listed(_details(listed, job, ICIMS_WORKERS), cut=len(listed) >= cap)


def _icims_read(j: Job, get) -> Job:
    """Fill an iCIMS job from its page's JobPosting markup. Raises NotFound when the job has closed (the site
    answers 410, or a page saying the job couldn't be found), SourceError when the page has no posting on it."""
    page = get(ICIMS_JOB.format(host=_icims_host(j.company), id=j.id)) or ""
    if "requested job could not be found" in page:
        raise NotFound(f"that iCIMS posting ({j.id}) has closed")
    data = job_posting_data(page)
    if not data:
        raise SourceError(f"{j.url}: couldn't read that iCIMS posting's page (no posting found on it)")
    j.title = _ld_text(data.get("title")) or j.title
    j.url = data.get("url") or j.url
    j.company_name = _ld_text((data.get("hiringOrganization") or {}).get("name")) or j.company_name
    where = _ICIMS_PLACE.search(page)
    j.locations = _icims_place(re.sub(r"<[^>]+>", "", where.group(1))) if where else j.locations
    j.remote = True if any(is_remote(p) for p in j.locations) else None
    j.department = _ld_text(data.get("occupationalCategory")) or j.department
    j.posted = _time(data.get("datePosted")) or j.posted
    j.description = _ld_text(data.get("description"))
    _salary(j, j.description)
    return j


# -- Jobvite: board is the company's slug in https://jobs.jobvite.com/<slug>. The site's pages are server-rendered:
# the list of every open role on one page (each names a role's title, link and department, and its place when it has
# only one) and each role's own page, with its place, department and text. Only new postings whose titles match are
# read in full. jobs.jobvite.com has no robots.txt.

JOBVITE_LIST = "https://jobs.jobvite.com/{board}/jobs"
JOBVITE_JOB = "https://jobs.jobvite.com/{board}/job/{id}"
JOBVITE_WORKERS = 2  # postings are web pages: read a couple at a time
_JOBVITE_NOT_BOARDS = {"search", "api", "static", "support"}
_JOBVITE_CARD = re.compile(r'<li class="row">\s*<a href="[^"]*/job/(\w+)[^"]*">(.*?)</li>', re.S)
_JOBVITE_NAME = re.compile(r'class="jv-job-list-name">(.*?)</div>', re.S)
_JOBVITE_SPANS = re.compile(r'class="[^"]*jv-job-list-location">(.*?)</div>', re.S)
# The older table layout: each department's heading, then a table of its roles (a link, then a place cell)
_JOBVITE_DEPARTMENT = re.compile(r'<h3 class="h2">(.*?)</h3>', re.S)
_JOBVITE_ROW = re.compile(r'<td class="jv-job-list-name">\s*<a href="[^"]*/job/(\w+)[^"]*">(.*?)</a>.*?'
                          r'<td class="jv-job-list-location">(.*?)</td>', re.S)
_JOBVITE_TITLE = re.compile(r"<title>\s*(.+?)\s*</title>", re.S)
_JOBVITE_HEADER = re.compile(r'<h2 class="jv-header">(.*?)</h2>', re.S)
_JOBVITE_META = re.compile(r'<p class="jv-job-detail-meta">(.*?)</p>', re.S)
_JOBVITE_END = ('class="jv-job-detail-bottom-actions"', 'class="jv-job-detail-apply"', '<p style="font-size:0.75rem"')


def _jobvite_board(slug: str) -> str:
    if not re.fullmatch(r"[\w-]+", slug):
        raise SourceError(f"a Jobvite board is a company's name on jobs.jobvite.com, like acme, got {slug!r}")
    return slug


def _jobvite_company(page: str) -> str:
    """The company a page is titled with: Acme for "Acme Careers" and "Acme Careers - Platform Engineer"."""
    m = _JOBVITE_TITLE.search(page)
    return html.unescape(m.group(1).partition(" Careers")[0]).strip() if m and " Careers" in m.group(1) else ""


def _jobvite_listed(board: str, get, cap: int) -> tuple[list[tuple[str, str, str, list[str]]], str]:
    """(id, title, department, places) of every role the site lists, up to cap, and the company its page is titled
    with, "" if it isn't. A role with several places is listed as "3 Locations": its places are on its own page."""
    text = get(JOBVITE_LIST.format(board=board)) or ""
    found: dict[str, tuple[str, str, str, list[str]]] = {}
    for pid, card in _JOBVITE_CARD.findall(text):
        name = _JOBVITE_NAME.search(card)
        if not name:
            continue
        where = _JOBVITE_SPANS.search(card)
        spans = [" ".join(html.unescape(re.sub(r"<[^>]+>", "", s)).split())
                 for s in re.findall(r"<span>(.*?)</span>", where.group(1), re.S)] if where else []
        place = spans[1] if len(spans) > 1 and not re.fullmatch(r"\d+ Locations?", spans[1]) else ""
        found.setdefault(pid, (pid, " ".join(html.unescape(re.sub(r"<[^>]+>", "", name.group(1))).split()),
                               spans[0] if spans else "", split_locations(place)))
    if not found:
        for row in _jobvite_table_rows(text):
            found.setdefault(row[0], row)
    return list(found.values())[:cap], _jobvite_company(text)


def _jobvite_table_rows(text: str):
    """(id, title, department, places) of each role in the older table layout, where a department's heading comes
    before a table of its roles, each with its place or "3 Locations"."""
    def plain(s: str) -> str:
        return " ".join(html.unescape(re.sub(r"<[^>]+>", "", s)).split())
    parts = _JOBVITE_DEPARTMENT.split(text)  # what comes before the first heading, then heading, roles, heading...
    for department, chunk in zip(["", *parts[1::2]], parts[0::2], strict=True):
        for pid, title, where in _JOBVITE_ROW.findall(chunk):
            place = plain(where)
            yield (pid, plain(title), plain(department),
                   [] if re.fullmatch(r"\d+ Locations?", place) else split_locations(place))


def fetch_jobvite(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """Every role on a Jobvite careers site (up to `cap`), reading in full the ones whose titles pass `wanted` and
    aren't `known`. The site's list has no title search of its own, so `search` isn't used."""
    get = get or get_text
    listed, name = _jobvite_listed(_jobvite_board(board), get, cap)

    def job(item) -> Job:
        pid, title, department, places = item
        key = f"jobvite:{board}:{pid}"
        if known and key in known and known[key].description:
            return known[key]
        j = Job(source="jobvite", company=board, id=pid, title=title, url=JOBVITE_JOB.format(board=board, id=pid),
                company_name=name or board, department=department, locations=places,
                remote=True if any(is_remote(p) for p in places) else None)
        if wanted and not wanted(j.title):
            return j
        return _unread_if_refused(lambda: _jobvite_read(j, get), j)
    return _details(listed, job, JOBVITE_WORKERS)


def _jobvite_read(j: Job, get) -> Job:
    """Fill a Jobvite job from its page. Raises NotFound when the job has closed (the site sends the link on to
    its list of roles), SourceError when the page has no text on it."""
    page = get(JOBVITE_JOB.format(board=_jobvite_board(j.company), id=j.id)) or ""
    header = _JOBVITE_HEADER.search(page)
    start = page.find('class="jv-job-detail-description"')
    if not header or start < 0:
        raise NotFound(f"that Jobvite posting ({j.id}) has closed")
    j.title = " ".join(html.unescape(re.sub(r"<[^>]+>", "", header.group(1))).split()) or j.title
    j.company_name = _jobvite_company(page) or j.company_name
    if meta := _JOBVITE_META.search(page):  # a department, then a place after each separator
        parts = [" ".join(html.unescape(re.sub(r"<[^>]+>", "", p)).split())
                 for p in re.split(r"<span[^>]*jv-inline-separator[^>]*></span>", meta.group(1))]
        parts = [p for p in parts if p]
        j.department = parts[0] if len(parts) > 1 else j.department
        j.locations = split_locations(*parts[1:]) if len(parts) > 1 else split_locations(*parts)
        j.remote = True if any(is_remote(p) for p in j.locations) else None
    start = page.find(">", start) + 1
    ends = [i for i in (page.find(m, start) for m in _JOBVITE_END) if i >= 0]
    j.description = html_to_text(re.sub(r"<img[^>]*>", "", page[start:min(ends) if ends else len(page)]))
    if not j.description:
        raise SourceError(f"{j.url}: couldn't read that Jobvite posting's page (no posting text found on it)")
    _salary(j, j.description)
    return j


# -- Taleo Enterprise: board "<tenant>/<career section>", from
# https://<tenant>.taleo.net/careersection/<section>/jobsearch.ftl. The search page names its portal number; the list
# comes from the JSON search the page itself calls (25 roles or so a page, newest first, searched like Workday), and
# a new posting whose title matches is read from its own page, which carries its fields as data in a script. The
# columns of a list and the fields of a posting are each company's own choice, so both are found by what they are.
# taleo.net serves no robots.txt. Taleo Business Edition (*.tbe.taleo.net) is another product and isn't read.

TALEO_SECTION = "https://{tenant}.taleo.net/careersection/{section}"
TALEO_API = "https://{tenant}.taleo.net/careersection/rest/jobboard/searchjobs?lang=en&portal={portal}"
TALEO_HEADERS = {"tz": "GMT+00:00", "tzname": "UTC"}  # the search answers HTTP 500 without a time zone
TALEO_WORKERS = 2
TALEO_GAP = 0.5  # seconds between requests
TALEO_SECTIONS = ("ex", "external", "2", "1")  # common names of a public career section, tried by a lookup by name
_TALEO_HOST = re.compile(r"([\w-]+)\.taleo\.net")
_TALEO_NOT_TENANTS = {"www"}
_TALEO_NOT_SECTIONS = {"rest", "theme"}
_TALEO_PORTAL = re.compile(r"""portalNo\s*[:=]\s*['"](\d+)|[?&;]portal=(\d+)""")
_TALEO_GONE_JOB = "requisitionUnavailableInterface"
_TALEO_FIELDS = re.compile(r"descRequisition:\s*\{.*?_hlid:\s*\[([^\]]*)\]", re.S)
_TALEO_VALUES = re.compile(r"api\.fillList\(\s*'requisitionDescriptionInterface'\s*,\s*'descRequisition'\s*,\s*\[")
_TALEO_VALUE = re.compile(r"\s*'((?:[^'\\]|\\.)*)'\s*(,?)", re.S)
_TALEO_AMOUNT = re.compile(r"[$€£]?\s?\d[\d,]*(?:\.\d+)?")
_TALEO_DATES = ("%b %d, %Y", "%B %d, %Y", "%m/%d/%Y", "%d/%m/%Y", "%d-%b-%Y", "%Y-%m-%d")
_TALEO_DATE = re.compile(r"[A-Z][a-z]+\.? \d{1,2}, \d{4}|\d{1,2}/\d{1,2}/\d{4}|\d{1,2}-[A-Z][a-z]{2}-\d{4}|"
                         r"\d{4}-\d{2}-\d{2}")


def _taleo_parts(board: str) -> tuple[str, str]:
    """(tenant, career section) for a board like "acme/ex"."""
    tenant, _, section = board.partition("/")
    if not (re.fullmatch(r"[\w-]+", tenant) and re.fullmatch(r"[\w-]+", section)):
        raise SourceError(f"a Taleo board looks like company/section, as in "
                          f"company.taleo.net/careersection/section, got {board!r}")
    return tenant, section


def _taleo_board(url: str) -> str | None:
    """The board from a link into a company's Taleo career section."""
    parsed = urlparse(url if "//" in url else f"https://{url}")
    m = _TALEO_HOST.fullmatch(parsed.netloc.lower())
    parts = [p for p in parsed.path.split("/") if p]
    if not m or m.group(1) in _TALEO_NOT_TENANTS or len(parts) < 2 or parts[0] != "careersection" \
            or parts[1] in _TALEO_NOT_SECTIONS or not re.fullmatch(r"[\w-]+", parts[1]):
        return None
    return f"{m.group(1)}/{parts[1]}"


def _taleo_url(board: str, pid: str) -> str:
    tenant, section = _taleo_parts(board)
    return f"{TALEO_SECTION.format(tenant=tenant, section=section)}/jobdetail.ftl?job={quote(pid, safe='')}&lang=en"


def _taleo_get(url: str, timeout: float = 30, body: dict | None = None):
    """A Taleo career section's pages as text; with `body`, its search, answered in JSON."""
    if body is None:
        return get_text(url, timeout=timeout)
    return get_json(url, timeout=timeout, body=body, headers=TALEO_HEADERS)


def _taleo_portal(board: str, get) -> str:
    """The portal number a career section's search page names, which its search asks for."""
    tenant, section = _taleo_parts(board)
    url = f"{TALEO_SECTION.format(tenant=tenant, section=section)}/jobsearch.ftl?lang=en"
    try:
        page = get(url) or ""
    except Unavailable as e:  # "Career Section Unavailable": a name that isn't a section, or one switched off
        raise Unavailable(f"{e} (is {section!r} the career section in the company's link?)") from None
    if not (m := _TALEO_PORTAL.search(page)):
        raise Unreadable(f"{url}: couldn't read that Taleo career section (no portal number on its search page)")
    return m.group(1) or m.group(2)


def _taleo_page(get, board: str, portal: str, term: str, number: int) -> dict:
    """One page (from 1) of the roles a keyword finds ("": all of them), newest first, with how many there are."""
    url = TALEO_API.format(tenant=_taleo_parts(board)[0], portal=portal)
    data = get(url, body={
        "multilineEnabled": False,
        "sortingSelection": {"sortBySelectionParam": "3", "ascendingSortingOrder": "false"},
        "fieldData": {"fields": {"KEYWORD": " ".join(term.split()), "LOCATION": ""}, "valid": True},
        "filterSelectionParam": {"searchFilterSelections": []},
        "advancedSearchFiltersSelectionParam": {"searchFilterSelections": []},
        "pageNo": number})
    if not isinstance(data, dict) or not isinstance(data.get("requisitionList"), list) \
            or data.get("careerSectionUnAvailable"):
        raise Unreadable(f"{url}: that Taleo search didn't answer with a list of roles")
    return data


def _taleo_place(text: str) -> str:
    """A place as Taleo writes it, broadest first ("US-Colorado-Boulder", "Germany-Bonn"), as "Boulder, Colorado,
    US". Anything that doesn't start with a country stays as it is; a count ("Multiple Locations") is no place."""
    text = " ".join(str(text).split())
    if re.fullmatch(r"(?:multiple|various|\d+) locations?", text, re.I):
        return ""
    parts = [p.strip() for p in text.split("-")]
    plain = unicodedata.normalize("NFKD", parts[0]).encode("ascii", "ignore").decode()
    if len(parts) < 2 or not (re.fullmatch(r"[A-Z]{2}", parts[0]) or normalize(plain) in COUNTRY_FORMS):
        return text
    rest = [parts[1], "-".join(parts[2:])] if len(parts) > 2 else parts[1:]
    return ", ".join(p for p in (*reversed(rest), parts[0]) if p)


def _taleo_date(text: str) -> datetime | None:
    """A date as a career section shows it ("Mar 2, 2026", "03/02/2026, 7:06:12 PM"): month first unless that can't
    be, or would put a posting in the future."""
    if not (m := _TALEO_DATE.search(str(text))):
        return None
    found = []
    for form in _TALEO_DATES:
        try:
            found.append(datetime.strptime(m.group(0).replace(".", ""), form).replace(tzinfo=UTC))
        except ValueError:
            continue
    soon = datetime.now(UTC) + timedelta(days=1)
    return next((d for d in found if d <= soon), found[0] if found else None)


def _taleo_listed(board: str, r: dict) -> Job | None:
    """One role of a search's list: its columns are the section's own choice, so the title is the linked one, the
    places are the ones named as such, and the posting date is the earliest date that has come (a closing date is
    ahead)."""
    columns = r.get("column") or []
    pid = str(r.get("contestNo") or r.get("jobId") or "").strip()
    linked = r.get("linkedColumn")
    if not pid or not isinstance(linked, int) or not 0 <= linked < len(columns):
        return None
    places, where = [], set(r.get("locationsColumns") or [])
    for i in sorted(where):
        if isinstance(i, int) and 0 <= i < len(columns):
            try:
                named = json.loads(columns[i])
            except (ValueError, TypeError):
                named = columns[i]
            places += [_taleo_place(p) for p in _as_list(named)]
    places = split_locations(*places)
    now = datetime.now(UTC) + timedelta(days=1)
    dates = [d for i, c in enumerate(columns) if i != linked and i not in where
             and _TALEO_DATE.match(str(c).strip()) and (d := _taleo_date(c)) and d <= now]
    return Job(source="taleo", company=board, id=pid, title=" ".join(str(columns[linked]).split()),
               url=_taleo_url(board, pid), company_name=_taleo_parts(board)[0], locations=places,
               remote=True if any(is_remote(p) for p in places) else None, posted=min(dates) if dates else None)


def fetch_taleo(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    get = _paced(get or _taleo_get, TALEO_GAP)
    portal = _taleo_portal(board, get)
    first = (search or [""])[0]
    start = _taleo_page(get, board, portal, first, 1)
    size = (start.get("pagingData") or {}).get("pageSize") or len(start["requisitionList"]) or 1

    def page(term, offset):
        number = offset // size + 1
        d = start if (term, number) == (first, 1) else _taleo_page(get, board, portal, term, number)
        return d["requisitionList"], (d.get("pagingData") or {}).get("totalCount") or 0
    results, cut, stopped = _searched(search, page, size, cap, TALEO_WORKERS)
    listed = {}
    for r in results:
        if j := _taleo_listed(board, r):
            listed.setdefault(j.id, j)

    def job(j: Job) -> Job:
        stored = known.get(j.key) if known else None
        if stored and stored.description:
            return stored
        if wanted and not wanted(j.title):
            return j
        return _unread_if_refused(lambda: _taleo_read(replace(j), get), j)
    return _read_so_far(_details(list(listed.values()), job, TALEO_WORKERS), cut, stopped)


def _taleo_data(page: str) -> list[tuple[str, str]]:
    """(field, value) pairs of the posting a Taleo page carries, in the page's order: its script names the fields
    ("reqlistitem.title") and fills them from a list of percent-encoded strings, rich text marked with a "!*!"."""
    fields, values = _TALEO_FIELDS.search(page), _TALEO_VALUES.search(page)
    if not fields or not values:
        return []
    found, at = [], values.end()
    while m := _TALEO_VALUE.match(page, at):
        found.append(unquote(_js_string(m.group(1))).replace("\\:", ":"))
        at = m.end()
        if not m.group(2):
            break
    return list(zip((f.rpartition(".")[2] for f in re.findall(r"'([^']*)'", fields.group(1))), found, strict=False))


def _taleo_text(pairs: list[tuple[str, str]]) -> str:
    """The posting's text: its description and qualifications, then the section's own fields that hold prose (a pay
    range, benefits), whose names are codes. A sentence left open there ("the pay range is") is finished by the bare
    amounts in the fields right after it: one, or the low and the high of a range."""
    blocks: list[str] = []
    amounts: int | None = None  # None: no sentence is open; else how many amounts finish it so far
    for name, value in pairs:
        own = bool(re.fullmatch(r"G\d+", name))
        if name not in ("description", "qualification") and not own:
            continue
        rich = value.startswith("!*!")
        text = html_to_text(value[3:]) if rich else " ".join(value.split())
        if own and amounts is not None and _TALEO_AMOUNT.fullmatch(text):
            blocks[-1] += f" - {text}" if amounts else f" {text}"
            amounts = None if amounts else 1
        elif text and (not own or rich or len(text) >= 60) and text not in blocks:
            blocks.append(text)
            amounts = 0 if own and not rich and not text.endswith((".", "!", "?")) else None
    return "\n\n".join(blocks)


def _taleo_read(j: Job, get) -> Job:
    """Fill a Taleo job from its page. Raises NotFound when the job has closed (the page says it is no longer
    available), SourceError when the page carries no posting."""
    url = _taleo_url(j.company, j.id)
    page = get(url) or ""
    pairs = _taleo_data(page)
    if not pairs:
        if _TALEO_GONE_JOB in page:
            raise NotFound(f"that Taleo posting ({j.id}) has closed")
        raise SourceError(f"{url}: couldn't read that Taleo posting's page (no posting found on it)")

    def values(*names) -> list[str]:
        """The fields' values, without the flags that sit beside them ("true", "false")."""
        return [" ".join(v.split()) for n, v in pairs
                if n in names and v.strip() not in ("", "true", "false") and not v.startswith("!*!")]
    j.title = next(iter(values("title")), j.title)
    places = [_taleo_place(p) for v in values("primarylocation", "otherlocations", "location")
              for p in re.split(r",\s*(?=[^,]*-)", v)]
    j.locations = split_locations(*places) or j.locations
    j.remote = True if any(is_remote(p) for p in j.locations) else None
    j.department = next(iter(values("jobfield") or values("organization")), j.department)
    j.posted = j.posted or next((d for v in values("postingdate") if (d := _taleo_date(v))), None)
    j.description = _taleo_text(pairs)
    if not j.description:
        raise SourceError(f"{url}: couldn't read that Taleo posting's page (no posting text found on it)")
    _salary(j, j.description)
    return j


def parse_gem(data: list, board: str) -> list[Job]:
    jobs = []
    for j in data:
        offices = [(o.get("location") or {}).get("name") or o.get("name") or "" for o in j.get("offices") or []]
        kind = str(j.get("location_type") or "").lower()
        job = Job(
            source="gem", company=board, id=str(j["id"]), title=(j.get("title") or "").strip(),
            url=j.get("absolute_url") or f"https://jobs.gem.com/{board}/{j['id']}",
            locations=split_locations((j.get("location") or {}).get("name", ""), *offices),
            remote=True if kind == "remote" else None,
            department=((j.get("departments") or [{}])[0] or {}).get("name") or "",
            posted=_time(j.get("first_published_at") or j.get("created_at")),
            description=j.get("content_plain") or html_to_text(j.get("content") or ""),
        )
        _salary(job, job.description)
        jobs.append(job)
    return jobs


# -- Recruitee: a careers site at <company>.recruitee.com lists every open role, with its text, as public JSON
# (/api/offers/). A posting's link names it by its slug (/o/<slug>), which is its id here.

RECRUITEE_API = "https://{board}.recruitee.com/api/offers/"
_RECRUITEE_NOT_BOARDS = {"www", "app", "api", "help", "blog", "careers", "support", "status"}


def parse_recruitee(data: dict, board: str) -> list[Job]:
    jobs = []
    for o in data.get("offers") or []:
        if not o.get("slug"):
            continue
        places = [", ".join(p for p in (loc.get("city") or loc.get("name"), loc.get("state"), loc.get("country")) if p)
                  for loc in o.get("locations") or []] or [o.get("location") or ""]
        text = "\n\n".join(html_to_text(o[k]) for k in ("description", "requirements") if o.get(k))
        job = Job(
            source="recruitee", company=board, id=o["slug"], title=(o.get("title") or "").strip(),
            url=o.get("careers_url") or f"https://{board}.recruitee.com/o/{o['slug']}",
            company_name=o.get("company_name") or "", locations=split_locations(*places),
            remote=True if o.get("remote") is True else None, department=o.get("department") or "",
            # "2026-09-22 13:43:34 UTC"
            posted=_time(str(o.get("published_at") or o.get("created_at") or "").replace(" UTC", "Z")),
            description=text,
        )
        pay = o.get("salary") or {}
        if (per := pay_period(pay.get("period"))) and pay.get("min"):
            try:
                low, high = float(pay["min"]), float(pay.get("max") or pay["min"])
                job.set_pay(annual(low, per), annual(high, per), pay.get("currency") or "USD", per)
            except (TypeError, ValueError):
                _salary(job, text)
        else:
            _salary(job, text)
        jobs.append(job)
    return jobs


# -- Comeet:a careers page at comeet.com/jobs/<company>/<uid> carries every open role, with its text, as JSON in the
# page itself (COMPANY_POSITIONS_DATA), so one request reads a whole board. Comeet's Careers API needs the company's
# token, which only the company can hand out. The board is <company>/<uid> (cyera/17.008): the uid is in the
# careers link and can't be guessed from a name.

COMEET_PAGE = "https://www.comeet.com/jobs/{board}"
_COMEET_BOARD = re.compile(r"[\w-]+/\w+\.\w+")
_COMEET_DATA = re.compile(r"COMPANY_POSITIONS_DATA\s*=\s*")


def _comeet_board(board: str) -> str:
    if not _COMEET_BOARD.fullmatch(board):
        raise SourceError(f"a Comeet board is a company's name and uid from comeet.com/jobs, like initech/12.345, "
                          f"got {board!r}")
    return board


def parse_comeet(page: str, board: str) -> list[Job]:
    """The roles a Comeet careers page carries as JSON, each with its text. Raises SourceError when it has none."""
    m = _COMEET_DATA.search(page or "")
    try:
        data = json.JSONDecoder().raw_decode(page, m.end())[0] if m else None
    except ValueError:
        data = None
    if not isinstance(data, list):
        raise SourceError(f"{COMEET_PAGE.format(board=board)}: couldn't read the Comeet careers page (no positions)")
    jobs = []
    for p in data:
        where = p.get("location") or {}
        place = ", ".join(x for x in (where.get("city"), where.get("state"), where.get("country")) if x) \
            or where.get("name") or ""
        details = (p.get("custom_fields") or {}).get("details") or []
        text = "\n\n".join(f"{d.get('name', '')}\n{html_to_text(d.get('value') or '')}".strip()
                           for d in sorted(details, key=lambda d: d.get("order") or 0))
        job = Job(
            source="comeet", company=board, id=str(p.get("uid") or ""), title=(p.get("name") or "").strip(),
            url=p.get("url_comeet_hosted_page") or p.get("url_active_page") or "",
            company_name=p.get("company_name") or "", locations=split_locations(place),
            remote=True if where.get("is_remote") or str(p.get("workplace_type") or "").lower() == "remote" else None,
            department=p.get("department") or "", posted=_time(p.get("time_updated")), description=text,
        )
        _salary(job, text)
        if job.id and job.title:
            jobs.append(job)
    return jobs


def fetch_comeet(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """Every role on a Comeet careers page, in full: the page is one request."""
    board = _comeet_board(board)
    return parse_comeet((get or get_text)(COMEET_PAGE.format(board=board)), board)[:cap]


# -- Sitemap: a careers site that lists its job pages in a sitemap, each carrying schema.org JobPosting markup.
# The board is the site's host (sitemap:careers.example.com). A site's own search page can answer a crawler with
# the same first few roles whatever it's asked, so the roles are listed from the sitemap its robots.txt names (else
# /sitemap.xml), which links every open posting (.../jobs/<id>/<slug>/) with its title as a slug. Only new
# postings whose titles match are read in full, from their pages: the markup has every place, the career area, the
# date posted and the text. robots.txt is read first, and what it closes is left alone.

SITEMAP_WORKERS = 2  # postings are web pages: read a couple at a time
SITEMAP_READS = 8  # sitemap files read for one site: an index of sitemaps names one per language or section
SITEMAP_SAMPLE = 2  # job pages looked at to tell that a site's sitemap is a board
_SITEMAP_ID = re.compile(r"((?:[a-z]{1,5}[-_]?)?\d+)(?=[-_]|$)", re.I)
_SITEMAP_LONG_ID = re.compile(r"\d{6,}")
_SITEMAP_LOCALE = re.compile(r"[a-z]{2}(?:[-_][a-z]{2})?", re.I)
_SITEMAP_CLOSED = re.compile(r"<title>[^<]*\b(?:(?:now|been|has|is) closed|no longer (?:available|open|accepting)"
                             r"|expired)", re.I)
_SITEMAP_SUFFIX = re.compile(r"(?:jobs|careers)$")


def _sitemap_board(board: str) -> str:
    if not re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", board):
        raise SourceError(f"a sitemap board is a careers site's host, like careers.example.com, got {board!r}")
    return board.lower()


def _sitemap_company(board: str) -> str:
    """The company a site's host names: Initech for careers.initech.com or initechjobs.com."""
    labels = board.lower().split(".")
    while len(labels) > 2 and labels[0] in ("www", "career", "careers", "job", "jobs"):
        labels.pop(0)
    return (_SITEMAP_SUFFIX.sub("", labels[0]) or labels[0]).replace("-", " ").title()


def _slug_title(slug: str) -> str:
    """A link's slug as words: capitalized when it is written all in small letters, else as written ("QA", "CO")."""
    slug = unquote(slug)
    plain = slug == slug.lower()
    return " ".join(w.capitalize() if plain else w for w in re.split(r"[-_\s]+", slug) if w)


def _sitemap_job(url: str) -> tuple[str, str] | None:
    """(id, title) from a link to one job: a path with a `job` or `jobs` segment, then an id (r-1234, 1234, JR0012)
    and, after it, the title as a slug ("senior-engineer"); or the slug first and a long numeric id last, as SAP
    SuccessFactors writes it (/job/Boulder-Senior-Engineer-CO-80301/123456789/). TalentBrew's links, city first,
    are read by talentbrew.job_link. None for a link to anything else."""
    if found := talentbrew.job_link(url):
        return found[0], _slug_title(found[1])
    parts = [p for p in urlparse(url if "//" in url else f"https://{url}").path.split("/") if p]
    for i, part in enumerate(parts[:-1]):
        if part.lower() not in ("job", "jobs"):
            continue
        if len(parts) == i + 3 and _SITEMAP_LONG_ID.fullmatch(parts[i + 2]) and not _SITEMAP_ID.fullmatch(parts[i + 1]):
            return parts[i + 2], _slug_title(parts[i + 1])
        if m := _SITEMAP_ID.match(parts[i + 1]):
            slug = parts[i + 1][m.end():].strip("-_") or (parts[i + 2] if len(parts) > i + 2 else "")
            return m.group(1).upper(), _slug_title(slug)
    return None


def _sitemap_english(url: str) -> bool:
    """Whether a link isn't a copy in another language (a first path segment like /fr/ or /de-DE/)."""
    parts = [p for p in urlparse(url).path.split("/") if p]
    return not parts or not _SITEMAP_LOCALE.fullmatch(parts[0]) or parts[0].lower().startswith("en")


def _site_robots(host: str, get) -> tuple[list[str], Callable[[str], bool]]:
    """(the sitemaps its robots.txt names, whether it allows a link). No robots.txt allows everything; one that
    can't be read raises SourceError, as it allows nothing."""
    from .alerts import robots_allows, robots_rules  # alerts imports sources
    try:
        text = get(f"https://{host}/robots.txt") or ""
    except NotFound:
        text = ""
    rules = robots_rules(text)
    return re.findall(r"(?im)^\s*sitemap:\s*(\S+)", text), lambda url: robots_allows(rules, url)


def _sitemap_links(host: str, get, named: list[str]) -> list[str]:
    """The links on the host that its sitemaps list (those robots.txt names, else /sitemap.xml). An index of
    sitemaps is followed, to the ones named for jobs if any are."""
    queue, seen, links = named or [f"https://{host}/sitemap.xml"], set(), []
    bare = host.removeprefix("www.")
    while queue and len(seen) < SITEMAP_READS:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            locs = _sitemap_locs(get(url), url)
        except NotFound:
            continue
        maps = [loc for loc in locs if urlparse(loc).path.lower().endswith(".xml")]
        queue += [m for m in maps if "job" in m.lower()] or maps
        links += [loc for loc in locs if loc not in maps and urlparse(loc).netloc.lower().removeprefix("www.") == bare]
    return links


def _sitemap_listed(host: str, get, allows: Callable[[str], bool], named: list[str]) -> list[tuple[str, str, str]]:
    """(id, title, link) of every job the sitemaps link, in English when a job has copies in other languages."""
    found: dict[str, tuple[str, str, str]] = {}
    for link in _sitemap_links(host, get, named):
        if (job := _sitemap_job(link)) and allows(link):
            if job[0] not in found or (_sitemap_english(link) and not _sitemap_english(found[job[0]][2])):
                found[job[0]] = (*job, link)
    return list(found.values())


def fetch_sitemap(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """The roles on a careers site whose titles have one of the `search` terms' words (all of them, with no
    terms), listed from its sitemap; only the ones whose titles pass `wanted` and that aren't in `known` are
    read in full, from their pages. `cap` of them are returned, the wanted ones first; a sitemap that lists more
    returns a Listed whose `also` has the keys of the rest: the sitemap is the whole board, so they are still open.
    A site whose sitemap
    links no job pages is read from its job search page (searchpage.py)."""
    get = get or get_text
    host = _sitemap_board(board)
    named, allows = _site_robots(host, get)
    every = _sitemap_listed(host, get, allows, named)
    if not every:
        if (jobs := searchpage.fetch(board, host, get, allows, search, wanted, known, cap)) is not None:
            return jobs
        raise SourceError(f"{host}: no job pages in its sitemap (robots.txt names none or /sitemap.xml has none) "
                          "or on a job search page")
    listed = [item for item in every if not search or _title_has(item[1], search)]
    if wanted and len(listed) > cap:  # a sitemap isn't newest first: the cap must not leave a wanted role out
        listed.sort(key=lambda item: not wanted(item[1]))

    def job(item) -> Job:
        pid, title, link = item
        key = f"sitemap:{board}:{pid}"
        if known and key in known and known[key].description:
            return known[key]
        j = Job(source="sitemap", company=board, id=pid, title=title, url=link, company_name=_sitemap_company(host))
        if wanted and not wanted(j.title):
            return j
        return _unread_if_refused(lambda: _sitemap_read(j, get), j)
    jobs = _details(listed[:cap], job, SITEMAP_WORKERS)
    return Listed(jobs, (f"sitemap:{board}:{pid}" for pid, _, _ in listed[cap:])) if len(listed) > cap else jobs


def _sitemap_places(data: dict) -> list[str]:
    """A posting's places from its markup, which may write a city in capitals: "San Jose, California"; a place
    outside the US ends with its country."""
    places = []
    for place in _as_list(data.get("jobLocation")):
        for a in _as_list(place.get("address") if isinstance(place, dict) else place):
            if not isinstance(a, dict):
                places.append(str(a))
                continue
            country = a.get("addressCountry")
            if isinstance(country, dict):  # {"@type": "Country", "name": "US"}
                country = country.get("name")
            country = "" if str(country).lower() in ("united states of america", "united states", "us", "usa") \
                else country
            city = a.get("addressLocality") or ""
            parts = [city.title() if city.isupper() else city, a.get("addressRegion"), country]
            places.append(", ".join(p for p in parts if p))
    return split_locations(*places)


def _as_list(value) -> list:
    return value if isinstance(value, list) else [] if value is None else [value]


# Countries a page's microdata names by two letters, several of which are also US states ("IN", "DE", "CA")
_ISO_COUNTRIES = {
    "AE": "United Arab Emirates", "AR": "Argentina", "AT": "Austria", "AU": "Australia", "BE": "Belgium",
    "BG": "Bulgaria", "BR": "Brazil", "CA": "Canada", "CH": "Switzerland", "CL": "Chile", "CN": "China",
    "CO": "Colombia", "CZ": "Czechia", "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "EG": "Egypt",
    "ES": "Spain", "FI": "Finland", "FR": "France", "GB": "United Kingdom", "GR": "Greece", "HK": "Hong Kong",
    "HR": "Croatia", "HU": "Hungary", "ID": "Indonesia", "IE": "Ireland", "IL": "Israel", "IN": "India",
    "IT": "Italy", "JP": "Japan", "KE": "Kenya", "KR": "South Korea", "LT": "Lithuania", "LU": "Luxembourg",
    "LV": "Latvia", "MA": "Morocco", "MX": "Mexico", "MY": "Malaysia", "NG": "Nigeria", "NL": "Netherlands",
    "NO": "Norway", "NZ": "New Zealand", "PE": "Peru", "PH": "Philippines", "PK": "Pakistan", "PL": "Poland",
    "PT": "Portugal", "RO": "Romania", "RS": "Serbia", "SA": "Saudi Arabia", "SE": "Sweden", "SG": "Singapore",
    "SI": "Slovenia", "SK": "Slovakia", "TH": "Thailand", "TR": "Turkey", "TW": "Taiwan", "UA": "Ukraine",
    "VN": "Vietnam", "ZA": "South Africa"}
_MICRODATA_TYPE = re.compile(r"""itemtype=["']https?://schema\.org/JobPosting["']""", re.I)
_MICRODATA_ADDRESS = re.compile(r"""itemtype=["']https?://schema\.org/PostalAddress["'][^>]*>(.*?)</span>""",
                                re.I | re.S)
_MICRODATA_DATE = "%a %b %d %H:%M:%S %Z %Y"  # SuccessFactors: "Mon Mar 02 00:00:00 UTC 2026"
_SF_CLOSED = re.compile(r"this job posting is no longer available", re.I)


def _itemprop(page: str, prop: str) -> str:
    """What a microdata property says: a <meta>'s content, or the inside of the <span> carrying it ("" if neither)."""
    if m := re.search(rf"""<meta\s+itemprop=["']{prop}["']\s+content=["']([^"'>]*)["']""", page, re.I):
        return html.unescape(m.group(1)).strip()
    m = re.search(rf"""<span\b[^>]*\bitemprop=["']{prop}["'][^>]*>""", page, re.I)
    return _inner_div(page, m.end(), _SPAN).strip() if m else ""


def _one_line_address(line: str) -> tuple[str, str, str]:
    """(city, region, country) from an address written as one line, "Boulder, CO, US, 80301" or "Lyon, FR, 69001";
    empty when the line doesn't end in a two-letter country (a street alone names no place)."""
    parts = [p.strip() for p in line.split(",") if p.strip()]
    while parts and any(c.isdigit() for c in parts[-1]):  # the postal code
        parts.pop()
    if len(parts) < 2 or not (parts[-1] == "US" or parts[-1] in _ISO_COUNTRIES):
        return "", "", ""
    country = parts.pop()
    return parts[0], parts[1] if len(parts) > 1 else "", country


def _microdata_posting(page: str) -> dict | None:
    """A schema.org JobPosting written as microdata (itemprop attributes, as SAP SuccessFactors career sites write
    it) rather than JSON-LD, in the shape job_posting_data gives; None when the page has none."""
    if not _MICRODATA_TYPE.search(page):
        return None
    places = []
    for block in _MICRODATA_ADDRESS.findall(page):
        city, region, country = (_itemprop(block, p) for p in ("addressLocality", "addressRegion", "addressCountry"))
        if not city:
            city, region, country = _one_line_address(_itemprop(block, "streetAddress"))
        if country.upper() in _ISO_COUNTRIES:  # the region goes: "SC" or "PR" would read as a US state
            region, country = "", _ISO_COUNTRIES[country.upper()]
        places.append({"address": {"addressLocality": city, "addressRegion": region, "addressCountry": country}})
    posted = _itemprop(page, "datePosted")
    try:
        posted = datetime.strptime(posted, _MICRODATA_DATE).replace(tzinfo=UTC).isoformat()
    except ValueError:
        pass
    return {"title": html_to_text(_itemprop(page, "title")), "description": _itemprop(page, "description"),
            "datePosted": posted, "jobLocation": places,
            "hiringOrganization": {"name": _itemprop(page, "hiringOrganization")
                                   if re.search(r"""<meta\s+itemprop=["']hiringOrganization""", page, re.I) else ""}}


def _posting_markup(page: str) -> dict | None:
    """A job page's schema.org JobPosting, written as JSON-LD or as microdata."""
    return job_posting_data(page) or _microdata_posting(page)


def _sitemap_read(j: Job, get) -> Job:
    """Fill a job from its page. Raises NotFound when the job has closed (HTTP 404, or a page that says so),
    SourceError when the page has no posting markup."""
    page = get(j.url) or ""
    data = _posting_markup(page)
    if len({_ld_text(p.get("title")) for p in job_postings(page)}) > 1:
        raise ListPage(f"{j.url} is a list of several postings, not one: paste the link of the posting itself "
                       "(open it, then copy its address), or add each posting on its own")
    numbered = searchpage.job_id(j.url)  # a search page's job: see searchpage.py
    if numbered and searchpage.page_id(page) not in ("", numbered):  # a closed job's link shows another job
        raise NotFound(f"that posting ({j.id}) has closed")
    if not data:
        if _SITEMAP_CLOSED.search(page) or ("jobDisplayShell" in page and _SF_CLOSED.search(page)):
            raise NotFound(f"that posting ({j.id}) has closed")
        raise SourceError(f"{j.url}: couldn't read that posting's page (no JobPosting markup found on it)")
    j.title = _ld_text(data.get("title")) or j.title
    organization = _ld_text((data.get("hiringOrganization") or {}).get("name"))
    employer = talentbrew.employer(page)  # there the organization is a department
    j.company_name = employer or organization or j.company_name
    j.department = next(iter(_as_list(data.get("industry"))), None) or _ld_text(data.get("occupationalCategory")) \
        or (employer and organization) or j.department
    j.posted = _time(data.get("datePosted")) or (numbered and searchpage.posted(data.get("datePosted"))) or j.posted
    j.locations = (numbered and searchpage.page_places(page)) or _sitemap_places(data) or j.locations
    j.remote = True if any(is_remote(p) for p in j.locations) or talentbrew.remote(page) \
        or str(data.get("jobLocationType")).upper() == "TELECOMMUTE" else None
    j.description = _ld_text(data.get("description"))
    if not j.description:
        raise SourceError(f"{j.url}: couldn't read that posting's page (no posting text found on it)")
    _salary(j, j.description)
    return j


def _sitemap_posting(url: str, get, hosts=()) -> Job | None:
    """One job on a careers site, read from its link: a site named in `hosts` (watched boards), or else one whose
    robots.txt allows the page. None when the link isn't to a job page, or (for a site not in `hosts`, which may
    be anything) the page isn't one."""
    numbered = searchpage.job_id(url)
    found = (numbered, "") if numbered else _sitemap_job(url)
    parsed = urlparse(url if "//" in url else f"https://{url}")
    if not found or not parsed.netloc:
        return None
    host = parsed.netloc.lower()
    link = parsed._replace(scheme="https", query=f"jobId={numbered}" if numbered else "", fragment="").geturl()
    watched = host in {h.lower() for h in hosts}
    get = get or get_text
    try:
        if not _site_robots(host, get)[1](link):
            raise SourceError(f"{host}'s robots.txt doesn't allow reading {link}")
        return _sitemap_read(Job(source="sitemap", company=host, id=found[0], title=found[1], url=link,
                                 company_name=_sitemap_company(host)), get)
    except SourceError as e:
        if watched or isinstance(e, ListPage):
            raise
        return None


_ZOHO_HOST = re.compile(r"[\w-]+\.zohorecruit\.(?:com|eu|in|jp|sa|ca|com\.au|com\.cn)")
# The page's own data: the open jobs as one JSON array in a quoted script string (\x22 for a quote, \/ for a slash)
_ZOHO_DATA = re.compile(r"JSON\.parse\('(\[\{.*?\}\])'\)", re.S)
_JS_ESCAPE = re.compile(r"\\(x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|.)", re.S)
_JS_PLAIN = {"n": "\n", "t": "\t", "r": "\r"}
_PAGE_TITLE = re.compile(r"<title[^>]*>\s*(.*?)\s*</title>", re.I | re.S)


def zoho_job(url: str) -> tuple[str, str] | None:
    """(host, job id) from a link to one job on a company's Zoho Recruit careers page,
    <tenant>.zohorecruit.com/jobs/Careers/<id>/<slug>; None for any other link, the list of roles included."""
    parsed = urlparse(url if "//" in url else f"https://{url}")
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    if _ZOHO_HOST.fullmatch(host) and len(parts) > 2 and parts[0].lower() == "jobs" and parts[2].isdigit():
        return host, parts[2]
    return None


def _js_string(literal: str) -> str:
    """What a single-quoted JavaScript string's source says: \\x22 and \\u2019 as the characters, \\/ as a slash."""
    def char(m: re.Match) -> str:
        code = m.group(1)
        return chr(int(code[1:], 16)) if code[0] in "xu" and len(code) > 1 else _JS_PLAIN.get(code, code)
    return _JS_ESCAPE.sub(char, literal)


def _zoho_read(j: Job, get) -> Job:
    """Fill a job from its Zoho Recruit page, which the browser draws from data embedded in it: title, place, the
    job-information fields (type, industry, experience, Salary) and the description. Raises NotFound when the page
    says the job is no longer available, SourceError when it carries no job. The text starts with the job
    information as label and value lines (the layout of the page itself, so the pay parser reads it the same
    way), without the zip code and dates."""
    page = get(j.url) or ""
    if not (m := _ZOHO_DATA.search(page)):
        if closed_page(page):
            raise NotFound(f"that posting ({j.id}) is no longer available")
        raise SourceError(f"{j.url}: couldn't read that posting's page (no job data found on it)")
    try:
        rec = json.loads(_js_string(m.group(1)))[0]
    except (ValueError, IndexError, TypeError):
        raise SourceError(f"{j.url}: couldn't read that posting's page (its job data is not readable)") from None
    j.title = _ld_text(rec.get("Posting_Title") or rec.get("Job_Opening_Name")) or j.title
    title_tag = html.unescape(t.group(1)) if (t := _PAGE_TITLE.search(page)) else ""
    if f" - {j.title}" in title_tag and (company := title_tag.partition(f" - {j.title}")[0].strip()):
        j.company_name = company
    city, state = (str(rec.get(k) or "").strip() for k in ("City", "State"))
    j.locations = split_locations(", ".join(p for p in (city, state) if p)) or j.locations
    j.remote = True if rec.get("Remote_Job") is True else j.remote
    j.posted = _time(rec.get("Date_Opened")) or j.posted
    info = [(label, str(rec.get(field) or "").strip()) for label, field in (
        ("Job Type", "Job_Type"), ("Industry", "Industry"), ("Work Experience", "Work_Experience"),
        ("Salary", "Salary"), ("City", "City"), ("State/Province", "State"), ("Country", "Country"))]
    block = "\n".join(f"{label}\n{value}" for label, value in info if value)
    body = _ld_text(rec.get("Job_Description"))
    if not body:
        raise SourceError(f"{j.url}: couldn't read that posting's page (no posting text found on it)")
    j.description = f"Job Information\n{block}\n\n{body}" if block else body
    _salary(j, j.description)
    return j


def zoho_link(url: str) -> str:
    """A Zoho Recruit posting's link as it opens: Zoho answers a link without its query (?source=...) with "no longer
    available", so one without gets source=Careers. Any other link comes back as it was."""
    if not zoho_job(url):
        return url
    parsed = urlparse(url if "//" in url else f"https://{url}")
    return parsed._replace(scheme="https", fragment="", query=parsed.query or "source=Careers").geturl()


def _zoho_posting(url: str, get) -> Job:
    """One job read from its Zoho Recruit link (see zoho_link), where robots.txt allows."""
    host, pid = zoho_job(url)
    link = zoho_link(url)
    get = get or get_text
    if not _site_robots(host, get)[1](link):
        raise SourceError(f"{host}'s robots.txt doesn't allow reading {link}")
    return _zoho_read(Job(source="sitemap", company=host, id=pid, title="", url=link,
                          company_name=host.partition(".")[0].capitalize()), get)


def page_posting(url: str, get=None) -> Job:
    """The one job a company's own page for it carries (schema.org JobPosting markup), whatever the page's address
    looks like (/job-detail/4711/, /careers/engineering/...): for text to go with a job whose board gave none. Read
    where robots.txt allows. Raises SourceError, saying why, when the page can't be read or carries no posting."""
    parsed = urlparse(url if "//" in url else f"https://{url}")
    if not parsed.netloc:
        raise SourceError(f"{url} isn't a web address")
    host, link = parsed.netloc.lower(), parsed._replace(scheme="https", fragment="").geturl()
    get = get or get_text
    if not _site_robots(host, get)[1](link):
        raise SourceError(f"{host}'s robots.txt doesn't allow reading {link}")
    return _sitemap_read(Job(source="sitemap", company=host, id="page", title="", url=link,
                             company_name=_sitemap_company(host)), get)


PAGE_TEXT_MIN = 200  # a page with less readable text than this is not a posting
# What a page holds that isn't its text: scripts, styles, the head, menus, the site's header and footer, comments
_NOT_PAGE_TEXT = re.compile(r"<(script|style|head|noscript|svg|nav|footer|header)\b.*?</\1\s*>|<!--.*?-->",
                            re.I | re.S)


def page_text(url: str, get=None) -> str:
    """The readable text of a posting's page on a site jobwatch has no reader for and whose page carries no JobPosting
    markup (a hiring tool's own page, as Breezy's is: the description is in the page's body): for a job whose
    link was given by hand. Read where robots.txt allows, once. Raises SourceError, saying why, when the page can't be
    read, or has no more text than a menu and a footer."""
    parsed = urlparse(url if "//" in url else f"https://{url}")
    if not parsed.netloc:
        raise SourceError(f"{url} isn't a web address")
    host, link = parsed.netloc.lower(), parsed._replace(scheme="https", fragment="").geturl()
    get = get or get_text
    if not _site_robots(host, get)[1](link):
        raise SourceError(f"{host}'s robots.txt doesn't allow reading {link}")
    text = html_to_text(_NOT_PAGE_TEXT.sub(" ", get(link) or ""))
    if len(text) < PAGE_TEXT_MIN:
        raise SourceError(f"{link}: the page has no posting text on it (it may need a script or a sign-in to show it)")
    return text


def _sitemap_peek(host: str, get) -> list[Job]:
    """The roles on a site if its sitemap links job pages and a few of them carry JobPosting markup, else []."""
    get = get or get_text
    jobs = fetch_sitemap(host, get, wanted=_never, cap=PROBE_CAP)
    for j in jobs[:SITEMAP_SAMPLE]:
        try:
            if _posting_markup(get(j.url) or ""):
                return jobs
        except SourceError:
            continue  # a closed job, or one that can't be read now: the next one says
    return []


# -- Amazon (with AWS and its subsidiaries): board "amazon" for its roles in the US, "amazon/any" for all of them.
# amazon.jobs answers its own search in JSON, each role with its full text, 100 a page; its robots.txt closes
# only /internal pages. It lists tens of thousands of roles, so like a Workday board it's searched for the
# watchlist's title words, newest first.

AMAZON_JOBS = "https://www.amazon.jobs"
AMAZON_SEARCH = AMAZON_JOBS + "/en/search.json"
AMAZON_PAGE = 100
AMAZON_WORKERS = 1  # one page at a time: a search term is at most SEARCH_CAP / AMAZON_PAGE requests
# Pay is a line per place: "USA, CA, Mountain View - 193,300.00 - 261,500.00 USD annually"
_AMAZON_PAY = re.compile(r"(\d[\d,]*(?:\.\d+)?) - (\d[\d,]*(?:\.\d+)?) USD annually")


def _amazon_anywhere(board: str) -> bool:
    if board not in ("amazon", "amazon/any"):
        raise SourceError(f"the Amazon board is amazon (its US roles) or amazon/any, got {board!r}")
    return board == "amazon/any"


def _amazon_url(term: str, offset: int, anywhere: bool, size: int = AMAZON_PAGE) -> str:
    country = "" if anywhere else "&normalized_country_code%5B%5D=USA"
    return f"{AMAZON_SEARCH}?base_query={quote(term)}&offset={offset}&result_limit={size}&sort=recent{country}"


def _amazon_places(p: dict) -> tuple[list[str], bool | None]:
    """(places, remote): each place as "Boston, Massachusetts, USA", a virtual one as "Remote - Texas, USA"
    (remote for people there); remote is True for a role that's virtual anywhere in its country."""
    places, remote = [], None
    for raw in p.get("locations") or []:
        try:
            loc = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            continue
        where = loc.get("normalizedLocation") or loc.get("location") or ""
        if loc.get("type") == "VIRTUAL":
            where = f"Remote - {where}"
            remote = True if not loc.get("region") else remote
        places.append(where)
    return split_locations(*places) or split_locations(p.get("normalized_location") or p.get("location") or ""), \
        remote


def _amazon_posted(text: str) -> datetime | None:
    """ "August 27, 2026" (or "October  8, 2026")."""
    try:
        return datetime.strptime(" ".join((text or "").split()), "%B %d, %Y").replace(tzinfo=UTC)
    except ValueError:
        return None


def _amazon_job(p: dict, board: str, read: bool = True) -> Job:
    """A Job from one search result; `read` False keeps it without its text, like a searched board's unread one."""
    pid = str(p.get("id_icims") or "")
    places, remote = _amazon_places(p)
    j = Job(source="amazon", company=board, id=pid, title=(p.get("title") or "").strip(),
            url=AMAZON_JOBS + (p.get("job_path") or f"/en/jobs/{pid}"), company_name="Amazon", locations=places,
            remote=remote, department=p.get("job_category") or "", posted=_amazon_posted(p.get("posted_date")))
    if read:
        parts = [html_to_text(p.get("description") or "")]
        for heading, key in (("Basic qualifications", "basic_qualifications"),
                             ("Preferred qualifications", "preferred_qualifications")):
            if text := html_to_text(p.get(key) or ""):
                parts.append(f"{heading}\n{text}")
        j.description = "\n\n".join(t for t in parts if t)
        pay = [(float(low.replace(",", "")), float(high.replace(",", "")))
               for low, high in _AMAZON_PAY.findall(j.description)]
        # the lowest-paid place's floor to the highest-paid one's top
        _salary(j, f"${min(low for low, _ in pay):,.0f} - ${max(high for _, high in pay):,.0f}" if pay
                else j.description)
    return j


def fetch_amazon(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """Amazon's roles (its US ones, for board "amazon") that amazon.jobs finds for each of `search`, newest
    first and up to `cap` a term; its newest with no terms. A result has the role's full text, so nothing more
    is read and `known` isn't needed; a role whose title fails `wanted` is kept without its text."""
    get = get or get_json
    anywhere = _amazon_anywhere(board)

    def page(term, offset):
        d = _amazon_page(get, term, offset, anywhere)
        return d.get("jobs") or [], d.get("hits") or 0
    results, cut, stopped = _searched(search, page, AMAZON_PAGE, cap, AMAZON_WORKERS)
    found = {}
    for p in results:
        if p.get("id_icims"):
            found.setdefault(str(p["id_icims"]), p)
    return _read_so_far([_amazon_job(p, board, read=not (wanted and not wanted((p.get("title") or "").strip())))
                         for p in found.values()], cut, stopped)


def _amazon_page(get, term: str, offset: int, anywhere: bool) -> dict:
    d = get(_amazon_url(term, offset, anywhere)) or {}
    if d.get("error"):
        raise SourceError(f"amazon.jobs: {d['error']}")
    return d


def _amazon_posting(pid: str, board: str, get) -> Job:
    """One role, found by searching amazon.jobs for its id (worldwide: a link can be to a role outside the US)."""
    for p in (get(_amazon_url(pid, 0, True, size=10)) or {}).get("jobs") or []:
        if str(p.get("id_icims")) == pid:
            return _amazon_job(p, board)
    raise NotFound("amazon.jobs doesn't list that job any more")


# -- Hacker News' "Ask HN: Who is hiring?": board "whoishiring" for the latest monthly thread, "whoishiring/N" for
# the last N months' (up to 12). The account whoishiring posts it at the start of each month; each top-level
# comment is one company's post, its first line usually "Company | Role(s) | Place | Remote/Onsite | Pay | link".
# Read from HN's search API (hn.algolia.com), where robots.txt allows it: one request finds the threads, and one
# reads a thread whole, every post with its text. A deleted or flagged post isn't in it, so its job closes; an
# edited one is read again. One post is one job, with every role its first line names in the title.

HN_API = "https://hn.algolia.com/api/v1"
HN_ITEM = "https://news.ycombinator.com/item?id={id}"
HN_MONTHS = 12
HN_TITLE_MAX = 150
_HN_BOARD = re.compile(r"whoishiring(?:/(\d{1,2}))?")
_HN_THREAD = re.compile(r"Ask HN: Who is hiring\?", re.I)
_HN_NAMES = {"hn", "hackernews", "whoishiring", "whoshiring", "hnwhoishiring", "hnwhoshiring", "askhnwhoishiring"}
_HN_ANCHOR = re.compile(r'<a\s[^>]*?href="([^"]*)"[^>]*>.*?</a>', re.I | re.S)
_HN_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_HN_DOMAIN = re.compile(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?")  # "acme.example" written out, not linked
_HN_ROLE = re.compile(
    r"\b(?:engineers?|engineering|developers?|devs?|swes?|sres?|devops|designers?|scientists?|researchers?|"
    r"managers?|pms?|architects?|analysts?|leads?|head of|directors?|vp|cto|founding|interns?|internships?|"
    r"recruiters?|marketers?|account executives?|specialists?|consultants?|administrators?|technicians?|writers?|"
    r"programmers?|hackers?|counsel|accountants?|coordinators?|gtm|bizops|roles?|positions?|openings?)\b", re.I)
_HN_WORKPLACE = re.compile(r"\b(?:remote|hybrid|on-?\s?site|in[- ](?:office|person)|wfh|anywhere|worldwide|global|"
                           r"time\s?zones?|utc|gmt|cet)\b", re.I)
_HN_CITY = re.compile(r"\b[A-Z][a-z]+(?:[ .-][A-Z][a-z]+)*,\s*[A-Z]{2}\b")  # "Austin, TX", "Utrecht, NL"
_HN_PLACE = re.compile(
    r"\b(?:SF|NYC|LA|DC|Bay Area|Silicon Valley|London|Berlin|Paris|Amsterdam|Toronto|Vancouver|Montreal|Dublin|"
    r"Munich|Zurich|Singapore|Tokyo|Sydney|Melbourne|Bangalore|Bengaluru|Tel Aviv|Stockholm|Copenhagen|Barcelona|"
    r"Madrid|Lisbon|Seattle|Boston|Austin|Chicago|Denver|Atlanta|Miami|Portland|Los Angeles|San Francisco|New York|"
    r"Canada|Germany|UK|United Kingdom|Netherlands|France|Spain|India|Europe|EU|EMEA|APAC|LATAM|Ireland|"
    r"Switzerland|Sweden|Israel|Japan|Australia|Brazil|Mexico|Poland|Portugal|Finland|Norway|Denmark|Austria|"
    r"Belgium|Italy|Greece|Czechia|Czech Republic|Romania|Hungary|Estonia|Latvia|Lithuania|Ukraine|Croatia|Serbia|"
    r"Turkey|Egypt|Nigeria|Kenya|South Africa|UAE|Dubai|Korea|China|Taiwan|Hong Kong|Vietnam|Thailand|Indonesia|"
    r"Philippines|New Zealand|Argentina|Chile|Colombia|Peru|Uruguay)\b")
_HN_PAY = re.compile(r"[$€£]\s?\d|\d\s?[kK]?\s?(?:USD|EUR|GBP|CAD|CHF)\b|\b\d{2,3}\s?[kK]\b|\bsalary\b|\bOTE\b|"
                     r"\bcompensation\b", re.I)
_HN_OTHER_PAY = re.compile(r"[€£]|\b(?:EUR|GBP|CAD|CHF|AUD|INR)\b")  # pay in another currency: not a US range
_HN_TYPE = re.compile(r"\b(?:full[- ]?time|part[- ]?time|contract(?:or)?|freelance|permanent|perm|employment|1099|"
                      r"w-?2|ft|pt)\b", re.I)
_HN_NO_REMOTE = re.compile(r"\(?\b(?:no|not)\s+remote\b\)?", re.I)
_HN_SENTENCE = re.compile(r"^(?:we|we['’]re|we are|i|i['’]m|i am|our|my|this|it|it['’]s|there|hi|hello|hey)\b", re.I)
_HN_SEGMENT = 120  # longer, a piece of the first line is a sentence, not roles or a place
_HN_LINE = 80  # longer, a line further on is a sentence, not a role's title
# A link to the company's own job pages, short of a board jobwatch reads: a careers path, or a hiring tool's host.
_HN_CAREERS = re.compile(
    r"career|\bjobs?\b|\bjoin\b|hiring|work-?with-?us|open-?(?:roles|positions)|positions|apply|vacanc|recruit|"
    r"talent|workatastartup\.com|wellfound\.com|breezy\.hr|bamboohr\.com|recruitee\.com|teamtailor\.com|personio\.|"
    r"homerun\.co|jobvite\.com|icims\.com|applytojob\.com|pinpointhq\.com|grnh\.se", re.I)
# Hosts that aren't the company's own (short links, social sites): a post isn't named after them.
_HN_NOT_COMPANY = re.compile(r"(?:^|\.)(?:ycombinator\.com|grnh\.se|bit\.ly|lnkd\.in|linkedin\.com|github\.com|"
                             r"google\.com|forms\.gle|calendly\.com|x\.com|twitter\.com|youtube\.com|usajobs\.gov)$")
_HN_NOT_JOBS = re.compile(r"(?:^|\.)(?:ycombinator\.com|linkedin\.com)$")  # never a post's job link
# A post without the usual first line: "Acme is hiring", "At Acme (acme.com) we're hiring", "hiring ... at Acme".
_HN_PROSE = (re.compile(r"^(?:At\s+)?(?P<c>[A-Z][\w.&'+-]*(?:\s+[A-Z0-9][\w.&'+-]*){0,3})\s*(?:\([^)]*\))?\s*,?\s*"
                        r"(?:is|are|we['’]re|we are)\s+(?:hiring|looking|building|recruiting)\b", re.M),
             re.compile(r"\b(?i:hiring)\b[^.\n]{0,60}?\bat\s+(?:the\s+)?"
                        r"(?P<c>[A-Z][\w.&'+-]*(?:\s+[A-Z0-9][\w.&'+-]*){0,3})"))
_HN_SEEKER = re.compile(r"willing to relocate\s*:", re.I)  # a "Who wants to be hired?" post in the wrong thread
_HN_BULLET = re.compile(r"^(?:[-*•–·+>]+|\d{1,2}[.)])\s*")


def _hn_months(board: str) -> int:
    m = _HN_BOARD.fullmatch(board)
    if not m or not 1 <= int(m.group(1) or 1) <= HN_MONTHS:
        raise SourceError(f"the HN board is whoishiring (this month's thread) or whoishiring/N (the last N months, "
                          f"up to {HN_MONTHS}), got {board!r}")
    return int(m.group(1) or 1)


def _hn_plain(markup: str) -> str:
    """A post's HTML as text, each link written out in full (HN shortens a long link's text with "...")."""
    return html_to_text(_HN_ANCHOR.sub(lambda m: f" {html.unescape(m.group(1))} ", markup))


def _hn_text(c: dict, thread: str) -> str:
    """A post's text as its job's description, ending with where it was posted."""
    return f"{_hn_plain(c.get('text') or '')}\n\nPosted in {thread}: {HN_ITEM.format(id=c['id'])}".strip()


def _hn_segments(head: str) -> list[str]:
    """A first line's pieces: split at "|", or at spaced dashes or bullets when it has none."""
    parts = head.split("|") if "|" in head else re.split(r"\s+[—–-]\s+|\s+[•·]\s+", head)
    return [" ".join(p.split()) for p in parts if p.strip()]


def _hn_bare(text: str) -> tuple[str, list[str]]:
    """(the text without its links and bracketed parts, the bracketed parts)."""
    text = _HN_URL.sub(" ", text)
    inner = [" ".join(p.split()) for p in re.findall(r"\(([^()]*)\)", text) if p.strip()]
    return " ".join(re.sub(r"\([^()]*\)", " ", text).split()).strip(" ,;:-–—/"), inner


def _hn_place(text: str, strict: bool = False) -> bool:
    """Whether a piece of a first line says where the work is ("Remote (US)", "Austin, TX", "ONSITE"). strict: for
    the bracketed part of a role ("Engineer (Remote)"), where "(Python, ML)" isn't a "City, ST"."""
    return bool(_HN_WORKPLACE.search(text) or _HN_PLACE.search(text) or in_us(text) or
                (not strict and _HN_CITY.search(text)))


def _hn_roleish(text: str) -> bool:
    """A first line's first piece that names roles ("Senior Engineer"), not a company that happens to ("Writer")."""
    return bool(_HN_ROLE.search(text)) and len(text.split()) >= 2


def _hn_body_roles(lines: list[str]) -> list[str]:
    """The lines of a post's text that are role titles ("- Senior Engineer", "Designer | $150k | Remote"): short,
    naming a role, and not a sentence."""
    out = []
    for line in lines:
        role = _HN_BULLET.sub("", line).strip()
        if "|" in role:
            role = next((p.strip() for p in role.split("|") if _HN_ROLE.search(p)), "")
        if role and len(role) <= _HN_LINE and _HN_ROLE.search(role) and not _HN_SENTENCE.match(role) \
                and not re.search(r"[.!?]\s|[.!?:]$|https?://", role) \
                and (_HN_BULLET.match(line) or len(role.split()) <= 8) and role not in out:
            out.append(role)
    return out


def _hn_company_from_text(text: str, links: list[str]) -> str:
    """The company of a post without the usual first line: named in a sentence, else its first link's site."""
    for pattern in _HN_PROSE:
        if m := pattern.search(text[:400]):
            return m.group("c").strip(" .,")
    for href in links:
        host = urlparse(href).netloc.lower().removeprefix("www.")
        if host and not _HN_NOT_COMPANY.search(host) and not detect(href):
            return re.sub(r"^(?:careers|jobs|apply)\.", "", host)
    return ""


def _hn_link(links: list[str]) -> tuple[str, list[str]]:
    """(the post's best link, the boards jobwatch reads that it links to): a job on such a board first, then the
    board, then the company's own job pages (a careers path, a hiring tool); "" when there's none of those."""
    best, rank, boards = "", 3, []
    for href in links:
        p = urlparse(href)
        if p.scheme not in ("http", "https") or _HN_NOT_JOBS.search(p.netloc.lower()):
            continue
        found = detect(href)
        if found and found[0] != "hn":
            if (entry := f"{found[0]}:{found[1]}") not in boards:
                boards.append(entry)
            r = 0 if _posting_id(found[0], href) or "/job/" in p.path else 1
        else:
            r = 2 if _HN_CAREERS.search(p.netloc + p.path) else 3
        if r < rank:
            best, rank = href, r
    return best, boards


def _hn_post(c: dict, board: str, description: str) -> Job | None:
    """One job from a top-level comment; None when it isn't a company's post (a remark, a job seeker's)."""
    markup = c.get("text") or ""
    if _HN_SEEKER.search(description):
        return None
    # its first line, past a line that's only a link; the rest
    lines = [line for line in _hn_plain(markup).splitlines() if _HN_URL.sub("", line).strip()]
    head, rest = (lines[0], lines[1:]) if lines else ("", [])
    links = [html.unescape(h) for h in _HN_ANCHOR.findall(markup)]
    pieces = _hn_segments(head)
    company, places, roles, other, pay = "", [], [], [], ""
    structured = len(pieces) >= 2
    if structured:  # "Acme | Senior Engineer, Designer | Remote (US) | $150k-$180k | https://acme.example/jobs"
        name, inner = _hn_bare(pieces[0])
        if _hn_roleish(name) or len(name) > 60 or _HN_SENTENCE.match(name):
            name = ""  # "Senior Engineer — Remote — US only", the company named further on
        else:
            pieces = pieces[1:]
            places += [p for p in inner if _hn_place(p)]  # "Acme (Remote US)"
        for piece in pieces:
            bare, inner = _hn_bare(piece)
            if not bare or len(piece) > _HN_SEGMENT or _HN_SENTENCE.match(bare):
                continue
            if _HN_PAY.search(bare):
                pay = pay or piece
            elif _HN_ROLE.search(bare):
                roles.append(bare if _HN_URL.search(piece) else piece)
                places += [p for p in inner if _hn_place(p, strict=True)]  # "Founding Engineer (Remote)"
            elif _hn_place(bare):
                places.append(bare if _HN_URL.search(piece) else piece)
            elif not (_HN_TYPE.search(bare) or _HN_DOMAIN.fullmatch(bare)):
                other.append(bare)
        company = name or (other.pop(0) if other else "") or _hn_company_from_text(description, links)
    elif _HN_ROLE.search(description) or "hiring" in description.lower():
        company = _hn_company_from_text(description, links)
    if not company:
        return None
    body = _hn_body_roles(rest)
    title = ", ".join(roles) or "; ".join(body[:4]) + (" and more" if len(body) > 4 else "") or \
        (other[0] if other else "") or "Open roles (see the post)"
    if len(title) > HN_TITLE_MAX:
        title = title[:HN_TITLE_MAX - 1].rstrip(" ,;") + "…"
    # "ONSITE" or "Hybrid" alone isn't a place: it's kept when it says remote or names somewhere
    places = [p for p in (" ".join(_HN_NO_REMOTE.sub(" ", p).split()) for p in places)
              if is_remote(p) or _HN_PLACE.search(p) or _HN_CITY.search(p) or in_us(p)]
    # a post without the usual first line: does its first line say remote?
    remote = any(is_remote(p) for p in places) or (not structured and bool(re.search(r"\bremote\b", head, re.I))
                                                   and not _HN_NO_REMOTE.search(head))
    url, boards = _hn_link(links)
    hn = HN_ITEM.format(id=c["id"])
    posted = datetime.fromtimestamp(c["created_at_i"], UTC) if isinstance(c.get("created_at_i"), int) \
        else _time(c.get("created_at"))
    job = Job(source="hn", company=board, id=str(c["id"]), title=title, url=url or hn, company_name=company,
              locations=split_locations(*places), remote=True if remote else None, posted=posted,
              description=description, posting_url=hn if url else "", boards=boards)
    if pay and (found := otherpay.pay_in(pay, labelled=True)):  # "$150k-$180k", "€80k", "£70-90k"
        job.set_pay(*found[:2], found[3], found[2])
    elif not _HN_OTHER_PAY.search(pay or head):  # "$150k CAD" unread: not a range in dollars
        _salary(job, description)
    return job


def fetch_hn(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """The posts in the latest Who is hiring thread (the last N months' for board whoishiring/N), up to `cap`, one
    job each. A thread is read whole, so `search` and `wanted` aren't needed; a post in `known` whose text hasn't
    changed is kept as it was read. robots.txt is checked before each request."""
    from .alerts import Robots  # alerts reads web pages the same careful way

    get, months, robots = get or get_json, _hn_months(board), Robots()

    def read(url: str) -> dict:
        if not robots.allowed(url):
            raise SourceError(f"{urlparse(url).netloc}'s robots.txt doesn't allow reading {url}")
        return get(url) or {}

    hits = read(f"{HN_API}/search_by_date?tags=story,author_whoishiring&hitsPerPage={4 * months + 4}")
    threads = [h for h in hits.get("hits") or [] if _HN_THREAD.match(h.get("title") or "")][:months]
    if not threads:
        raise SourceError("no \"Ask HN: Who is hiring?\" thread found on HN")
    jobs: list[Job] = []
    for t in threads:
        for c in read(f"{HN_API}/items/{t['objectID']}").get("children") or []:
            if len(jobs) >= cap:
                return jobs
            if c.get("type") != "comment" or not c.get("text") or not c.get("author") or not c.get("id"):
                continue  # deleted or flagged: not in the thread any more
            description, old = _hn_text(c, t.get("title") or ""), (known or {}).get(f"hn:{board}:{c['id']}")
            if old and old.description == description:
                jobs.append(old)
            elif job := _hn_post(c, board, description):
                jobs.append(job)
    return jobs


# -- VC portfolio job boards: a fund's board lists the open roles at its portfolio companies (hundreds of them,
# thousands of roles). It's read as a feeder, the way HN's thread is: each job names its own company, and the
# company's own board its link is on (the Greenhouse, Lever, Ashby... posting it applies through) is noted with it,
# not watched, so a company whose jobs pass the filters shows up under Companies to watch with that board. The
# board is the host of the fund's jobs page (vc:jobs.example.vc, its list at /jobs), or host/path when the list is
# elsewhere (vc:example.vc/portfolio/jobs/). What the page is built on says how it's read:
# - Consider: the page hands its visitor a session and a CSRF token, with which its search API answers in JSON,
#   CONSIDER_SIZE roles a page, newest first (the board's featured roles ahead of the rest).
# - Getro: its JSON API is closed to crawlers by robots.txt, so its list page is searched for each title term
#   (?q=), and the page carries the newest matches as JSON (Next.js data).
# - The fund's own Next.js page: the roles come in the page's React data. A list that's numbered (?page=2) is
#   read a page at a time, newest first, else it's searched for each title term (?q=).
# A list read newest first stops at a page of roles older than the newest one kept before (or VC_NEW_DAYS), or
# after VC_PAGES pages: one board is thousands of roles, and it's new ones a feeder is for, so only the roles
# posted within VC_NEW_DAYS whose titles have a title term's words are kept, and a role missing from a read
# hasn't closed (Source.newest_first). New ones whose titles pass `wanted` are read in full from their own
# posting when it's on a board jobwatch reads (VC_READS a check; a board that says slow down isn't asked again
# that check), else kept as listed. robots.txt is read first.

VC_PAGES = 10        # pages of a list read newest first, at most a check
VC_NEW_DAYS = 14     # a role new to the store and older than this isn't a new one: left out
VC_SLACK = timedelta(days=2)  # a list read newest first isn't strictly in order: featured roles come first
VC_READS = 40        # new roles read in full from their own postings a check; the rest wait for the next
VC_WORKERS = 2
CONSIDER_SIZE = 100
_VC_BOARD = re.compile(r"([\w-]+(?:\.[\w-]+)+)(/[\w./-]*)?")
_VC_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_VC_FLIGHT = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
_VC_CONSIDER = re.compile(r'"csrfToken"\s*:\s*"([^"]+)"\s*,\s*"board"\s*:\s*(\{[^{}]*\})')
_VC_OBJECT = re.compile(r'\{"(?:id|_id|jobId|title)"')
_VC_PAGED = re.compile(r'[?&]page=2\b|"pageCount"\s*:\s*\d')
_VC_TRACKING = re.compile(r"utm_|lever-source", re.I)  # a link's query parameters that only say where it was seen


def _vc_board(board: str) -> tuple[str, str]:
    """(host, the link to its list of jobs) for a board like jobs.example.vc or example.vc/portfolio/jobs/."""
    m = _VC_BOARD.fullmatch(board.strip())
    if not m:
        raise SourceError(f"a VC portfolio board is the host of its jobs page, like jobs.example.vc (host/path when "
                          f"the list isn't at /jobs), got {board!r}")
    host = m.group(1).lower()
    return host, f"https://{host}{m.group(2) or '/jobs'}"


class _Visit:
    """One site read as a browser reads it: the cookies its pages set go back with each later request (a Consider
    board's search answers only a visitor its page gave a session). `get` (tests) answers instead."""

    def __init__(self, get=None):
        self.get, self.cookies = get, {}

    def text(self, url: str) -> str:
        if self.get:
            return self.get(url)
        return _read(url, 30, None, "text/html,application/xhtml+xml,*/*", cookies=self.cookies).decode(
            "utf-8", "replace")

    def post(self, url: str, body: dict, headers: dict) -> dict:
        if self.get:
            return self.get(url, body=body)
        raw = _read(url, 30, body, "application/json", headers, self.cookies)
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise SourceError(f"{url}: {e}") from None


def _vc_flight(page: str) -> str:
    """A Next.js page's React data: the strings it pushes to self.__next_f, joined."""
    out = []
    for s in _VC_FLIGHT.findall(page):
        try:
            out.append(json.loads(s))
        except json.JSONDecodeError:
            continue
    return "".join(out)


def _vc_link(d: dict) -> str:
    return str(d.get("applyUrl") or d.get("apply_url") or d.get("url") or "")


def _vc_objects(data: str) -> list[dict]:
    """The roles in a page's React data: each object with a title and a link."""
    found, decoder, end = [], json.JSONDecoder(), 0
    for m in _VC_OBJECT.finditer(data):
        if m.start() < end:  # inside a role already read
            continue
        try:
            obj, stop = decoder.raw_decode(data, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("title") and _vc_link(obj):
            found.append(obj)
            end = stop
    return found


def _vc_getro(page: str) -> list[dict] | None:
    """The roles a Getro board's page carries (its Next.js data); None when it isn't one."""
    m = _VC_NEXT_DATA.search(page)
    try:
        jobs = json.loads(m.group(1))["props"]["pageProps"]["initialState"]["jobs"] if m else None
    except (ValueError, KeyError, TypeError):
        return None
    return jobs.get("found") or [] if isinstance(jobs, dict) else None


def _vc_posted(d: dict) -> datetime | None:
    value = d.get("createdAt") or d.get("posted_at") or d.get("postedAt") or d.get("timeStamp")
    if isinstance(value, (int, float)) and value < 1e11:  # Getro: seconds since the epoch
        return datetime.fromtimestamp(value, UTC)
    return _time(value)


def _vc_pay(d: dict) -> tuple[int, int, str, str] | None:
    """(yearly min, max, currency, period) from a role's pay, as each kind of board writes it."""
    s = d.get("salary") if isinstance(d.get("salary"), dict) else {}
    low, high, cur, per = s.get("minValue", s.get("min")), s.get("maxValue", s.get("max")), s.get("currency"), \
        s.get("period")
    if low is None:  # a16z's page
        low, high, cur, per = d.get("salary_min"), d.get("salary_max"), d.get("salary_currency"), d.get("salary_period")
    if low is None and d.get("compensationAmountMinCents"):  # Getro
        low, high = d["compensationAmountMinCents"] / 100, (d.get("compensationAmountMaxCents") or 0) / 100
        cur, per = d.get("compensationCurrency"), d.get("compensationPeriod")
    cur, per = (x.get("value") if isinstance(x, dict) else x for x in (cur, per))
    if not isinstance(low, (int, float)) or low <= 0:
        return None
    high = high if isinstance(high, (int, float)) and high >= low else low
    per = pay_period(per or "") or ("hour" if low < 1000 else "year")
    return annual(low, per), annual(high, per), str(cur or "USD").upper(), per


def _vc_job(d: dict, board: str) -> Job | None:
    """One role as a portfolio board lists it, or None when it doesn't name its company or link."""
    org = d.get("organization") if isinstance(d.get("organization"), dict) else {}
    company = " ".join(str(d.get("companyName") or d.get("company_name") or org.get("name") or "").split())
    title = " ".join(str(d.get("title") or "").split())
    link = _vc_link(d)
    pid = d.get("id") or d.get("_id") or (f"{d.get('companySlug') or company}-{d['jobId']}" if d.get("jobId") else "")
    if not (company and title and link.startswith("http") and pid):
        return None
    p = urlparse(link)
    query = "&".join(q for q in p.query.split("&") if q and not _VC_TRACKING.match(q))
    found = detect(link)
    work = str(d.get("workMode") or d.get("workplace_type") or "").lower()
    departments = d.get("departments") or d.get("functions") or []
    job = Job(source="vc", company=board, id=re.sub(r"[^\w.-]+", "-", str(pid)).strip("-"), title=title,
              url=p._replace(query=query, fragment="").geturl(), company_name=company,
              locations=split_locations(*[str(x) for x in d.get("locations") or [] if x]),
              remote=True if d.get("remote") is True or work == "remote" else None,
              department=str(departments[0] if departments else d.get("department") or ""),
              posted=_vc_posted(d), boards=[f"{found[0]}:{found[1]}"] if found else [])
    if pay := _vc_pay(d):
        job.set_pay(*pay)
    return job


def _vc_pages(url: str, first: str, visit: _Visit, read: Callable[[str], str], allowed: Callable[[str], None],
              search, pages: int = VC_PAGES):
    """The roles a board lists, a page at a time: (rows, whether the list is newest first), its first page read.
    `allowed` raises when robots.txt doesn't allow a link; `read` checks it first."""
    host = urlparse(url).netloc
    if m := _VC_CONSIDER.search(first):
        token, which = m.group(1), json.loads(m.group(2))
        api, sequence = f"https://{host}/api-boards/search-jobs", None
        allowed(api)
        for _ in range(pages):
            meta = {"size": CONSIDER_SIZE, **({"sequence": sequence} if sequence else {})}
            d = visit.post(api, {"meta": meta, "board": which, "query": {}, "grouped": False},
                           {"x-csrf-token": token}) or {}
            yield d.get("jobs") or [], True
            sequence = (d.get("meta") or {}).get("sequence")
            if not d.get("jobs") or not sequence:
                return
        return
    join = "&" if "?" in url else "?"
    if (rows := _vc_getro(first)) is not None:
        yield rows, False
        for term in search:
            yield _vc_getro(read(f"{url}{join}q={quote(term)}")) or [], False
        return
    flight = _vc_flight(first)
    if not (rows := _vc_objects(flight)):
        raise SourceError(f"{url}: no jobs found on that page (jobwatch reads Consider and Getro boards, and a "
                          f"fund's own Next.js page listing jobs)")
    paged = bool(_VC_PAGED.search(first) or _VC_PAGED.search(flight))
    yield rows, paged
    for n in range(2, pages + 1) if paged else ():
        yield _vc_objects(_vc_flight(read(f"{url}{join}page={n}"))), True
    for term in () if paged else search:
        yield _vc_objects(_vc_flight(read(f"{url}{join}q={quote(term)}"))), False


def _vc_read(j: Job, get, limited: set[str]) -> Job | None:
    """A role filled in from its own posting, on a board jobwatch reads; None when that board says it has closed.
    One whose board said slow down (now or earlier this check) is kept as listed."""
    found = detect(j.url)
    if not found or found[0] in limited:
        return j
    try:
        posted = _impatient(posting)(j.url, get)
    except NotFound:
        return None
    except SourceError as e:
        if "HTTP 429" in str(e):
            limited.add(found[0])
        return j
    if posted:
        j.description = posted.description
        j.department = j.department or posted.department
        j.locations = j.locations or posted.locations
        j.remote = j.remote or posted.remote
        j.posted = j.posted or posted.posted
        if j.salary_min is None:
            j.salary_min, j.salary_max, j.currency = posted.salary_min, posted.salary_max, posted.currency
    return j


def fetch_vc(board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP) -> list[Job]:
    """The newest roles on a VC fund's portfolio job board whose titles have one of the `search` terms' words (all
    of them, with no terms), each under its own company; the new ones whose titles pass `wanted` read in full from
    their own postings. A role in `known` read before is kept as it was. Raises Partial when the board stopped
    answering partway."""
    host, url = _vc_board(board)
    visit, known = _Visit(get), known or {}
    _, allows = _site_robots(host, visit.text)

    def allowed(link: str) -> None:
        if not allows(link):
            raise SourceError(f"{host}'s robots.txt doesn't allow reading {link}")

    def read(link: str) -> str:
        allowed(link)
        return visit.text(link)

    now = datetime.now(UTC)
    oldest = now - timedelta(days=VC_NEW_DAYS)
    newest = max((j.posted for j in known.values() if j.posted), default=None)
    since = max(oldest, newest - VC_SLACK) if newest else oldest
    jobs: dict[str, Job] = {}
    stopped = None
    try:
        for rows, in_order in _vc_pages(url, read(url), visit, read, allowed, search):
            for r in rows:
                j = _vc_job(r, board)
                if not j or j.key in jobs or (search and not _title_has(j.title, search)) or \
                        (j.key not in known and j.posted and j.posted < oldest):
                    continue
                jobs[j.key] = j
            if in_order and rows and all((t := _vc_posted(r)) and t < since for r in rows):
                break
    except SourceError as e:
        if not jobs or isinstance(e, Refused):
            raise
        stopped = e
    limited: set[str] = set()
    reads = iter(range(VC_READS))
    lock = threading.Lock()

    def one(j: Job) -> Job | None:
        if (old := known.get(j.key)) and old.description:
            return old
        if wanted is None or not wanted(j.title):
            return j
        with lock:
            if next(reads, None) is None:
                return j
        return _vc_read(j, get, limited)
    out = [j for j in _details(list(jobs.values())[:cap], one, VC_WORKERS) if j]
    if stopped:
        raise Partial(f"{host} stopped answering: {stopped}", out)
    return out


@dataclass(frozen=True)
class Hosted:
    """How to tell that a board's own job pages are up, for a source whose pages a company can switch off while
    its API still lists the jobs (their links then show "Page not found"). One page is read: the board's own
    page (`url`, formatted with board=), and `up` reads its text: True (up), False (offline), or None when the
    page doesn't say."""
    name: str                       # the system's name, for messages: "Ashby"
    url: str
    up: Callable[[str], bool | None]


# A hosted Ashby board's page carries the app's data for the browser. A live board's names its organization; one
# switched off still answers (200), with "organization":null and "jobBoard":null, and the page says "Page not
# found".
_ASHBY_ORG = re.compile(r'window\.__appData\s*=\s*\{.*?"organization"\s*:\s*(null|\{)', re.S)


def ashby_up(page: str) -> bool | None:
    """Whether a hosted Ashby board's page (jobs.ashbyhq.com/<board>) is up; None when it doesn't say."""
    m = _ASHBY_ORG.search(page)
    return None if not m else m.group(1) == "{"


ASHBY_HOSTED = Hosted("Ashby", "https://jobs.ashbyhq.com/{board}", ashby_up)


@dataclass(frozen=True)
class Source:
    name: str
    api: str                       # formatted with board=; empty for a searched source
    parse: Callable[..., list[Job]] | None
    careers: str                   # public job-board page, formatted with board= (or the parts of it)
    search: Callable[..., list[Job]] | None = None  # a searched source's fetch: (board, get, search, wanted, known)
    hosted: Hosted | None = None   # how to tell its hosted job pages are up, when a company can switch them off
    # A thread of many companies' posts (HN's Who is hiring) or a VC fund's portfolio board, not one company's
    # board: each job names its own company.
    many_companies: bool = False
    # Each job is a post that can name several roles (HN's), not one posting: see watch.scorable.
    posts: bool = False
    # Read newest first, only partway (a VC portfolio board): a job missing from a read hasn't closed.
    newest_first: bool = False
    # The board's own search is asked for each search term, so a watchlist entry may add search_words to them.
    word_search: bool = False
    # Settings its fetch takes besides the common ones (fetch's keyword arguments): the places to search for, the
    # most search pages to read. A source that doesn't list one is never passed it.
    options: tuple[str, ...] = ()


SOURCES = {
    "greenhouse": Source("greenhouse", "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true",
                         parse_greenhouse, "https://job-boards.greenhouse.io/{board}"),
    "lever": Source("lever", "https://api.lever.co/v0/postings/{board}?mode=json", parse_lever,
                    "https://jobs.lever.co/{board}"),
    "ashby": Source("ashby", "https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true",
                    parse_ashby, "https://jobs.ashbyhq.com/{board}", hosted=ASHBY_HOSTED),
    "workable": Source("workable", "https://apply.workable.com/api/v1/widget/accounts/{board}?details=true",
                       parse_workable, "https://apply.workable.com/{board}/"),
    "workday": Source("workday", "", None, "https://{tenant}.{pod}.myworkdayjobs.com/{site}", fetch_workday,
                      word_search=True),
    "eightfold": Source("eightfold", "", None, "https://{tenant}.eightfold.ai/careers?domain={domain}",
                        fetch_eightfold, word_search=True),
    "jibe": Source("jibe", "", None, "https://{board}/careers-home/jobs", fetch_jibe),
    "rippling": Source("rippling", "", None, "https://ats.rippling.com/{board}/jobs", fetch_rippling),
    "google": Source("google", "", None, GOOGLE_JOBS, fetch_google),
    "amazon": Source("amazon", "", None, AMAZON_JOBS + "/en/search", fetch_amazon, word_search=True),
    "oracle": Source("oracle", "", None, "https://{pod}.oraclecloud.com/hcmUI/CandidateExperience/en/sites/{site}",
                     fetch_oracle, word_search=True),
    "smartrecruiters": Source("smartrecruiters", "", None, "https://careers.smartrecruiters.com/{board}",
                              fetch_smartrecruiters, word_search=True),
    "avature": Source("avature", "", None, "https://{board}/SearchJobs", fetch_avature,
                      options=("places", "max_pages")),
    "icims": Source("icims", "", None, "https://{host}/jobs/search", fetch_icims),
    "jobvite": Source("jobvite", "", None, JOBVITE_LIST, fetch_jobvite),
    "taleo": Source("taleo", "", None, TALEO_SECTION + "/jobsearch.ftl", fetch_taleo, word_search=True),
    "gem": Source("gem", "https://api.gem.com/job_board/v0/{board}/job_posts/", parse_gem, "https://jobs.gem.com/{board}"),
    "recruitee": Source("recruitee", RECRUITEE_API, parse_recruitee, "https://{board}.recruitee.com/"),
    "comeet": Source("comeet", "", None, COMEET_PAGE, fetch_comeet),
    "sitemap": Source("sitemap", "", None, "https://{board}/", fetch_sitemap),
    "hn": Source("hn", "", None, "https://news.ycombinator.com/submitted?id=whoishiring", fetch_hn,
                 many_companies=True, posts=True),
    "vc": Source("vc", "", None, "https://{board}", fetch_vc, many_companies=True, newest_first=True),
}


def apply_url(url: str) -> str:
    """The page with a posting's application form: Lever's /apply and Ashby's /application pages; elsewhere the
    posting itself, which has the form on it or a button to it (Greenhouse's form is on the posting's page)."""
    if not url:
        return ""
    parts = urlparse(url)
    path = parts.path.rstrip("/")
    if parts.netloc in ("jobs.lever.co", "jobs.eu.lever.co") and path.count("/") == 2:
        return parts._replace(path=path + "/apply", query="", fragment="").geturl()
    if parts.netloc == "jobs.ashbyhq.com" and path.count("/") == 2:
        return parts._replace(path=path + "/application", query="", fragment="").geturl()
    return url


def careers_url(source: str, board: str) -> str:
    if source == "workday":
        host, _, site = board.partition("/")
        tenant, _, pod = host.partition(".")
        return SOURCES[source].careers.format(tenant=tenant, pod=pod, site=site)
    if source == "eightfold":
        return SOURCES[source].careers.format(tenant=board.partition("/")[0], domain=_eightfold_parts(board)[1])
    if source == "oracle":
        pod, _, site = board.partition("/")
        return SOURCES[source].careers.format(pod=pod, site=site)
    if source == "icims":
        return SOURCES[source].careers.format(host=_icims_host(board))
    if source == "taleo":
        tenant, section = _taleo_parts(board)
        return SOURCES[source].careers.format(tenant=tenant, section=section)
    if source == "vc":
        return _vc_board(board)[1]
    return SOURCES[source].careers.format(board=board)


def hosted_url(source: str, board: str) -> str | None:
    """The board's own page that says whether its hosted job pages are up (see Hosted); None for a source
    without such a check."""
    hosted = SOURCES[source].hosted if source in SOURCES else None
    return hosted.url.format(board=board) if hosted else None


def hosted_up(source: str, board: str, page=None) -> bool | None:
    """Whether a board's hosted job pages are up, from its own page (`page` replaces the HTTP call): True, False
    (switched off, while its API may still list the jobs), or None when jobwatch can't tell: no check for this
    source, the page doesn't say, or it can't be read now. Check robots.txt first (see watch.HostedPages)."""
    url = hosted_url(source, board)
    if not url:
        return None
    try:
        return SOURCES[source].hosted.up((page or get_text)(url) or "")
    except SourceError:
        return None


def candidate_home(url: str) -> str | None:
    """Where the applicant signs in to see their applications, for a job on a board that has such a page.
    Each company's Workday site keeps its own accounts, so this is that company's page. Only Workday for now."""
    found = detect(url) if url else None
    if not found or found[0] != "workday":
        return None
    return careers_url(*found) + "/userHome"


_PAGE_READ = ("smartrecruiters", "avature", "jobvite", "comeet", "sitemap")  # read as web pages, not JSON
PACE = {"eightfold": EIGHTFOLD_GAP, "amazon": 1.0,  # seconds between a dry run's requests, for sites that mind
        "taleo": TALEO_GAP}


def default_get(source: str) -> Callable:
    """The reader a source's fetch and posting use when none is given: JSON, or web pages."""
    if source == "icims":
        return lambda url, timeout=ICIMS_TIMEOUT: get_text(url, timeout=timeout)
    if source == "taleo":
        return _taleo_get
    return get_text if source in _PAGE_READ else get_json


def metered(source: str, get, seconds: float, gap: float = 0) -> Meter:
    """A Meter for several reads of one board in a row (a dry run), its requests `gap` seconds apart, and never closer
    than a site that minds needs (PACE)."""
    get = get or default_get(source)
    gap = max(gap, PACE.get(source, 0))
    return Meter(_paced(get, gap) if gap else get, seconds)


def fetch(source: str, board: str, get=None, search=(), wanted=None, known=None, cap=SEARCH_CAP,
          **options) -> list[Job]:
    """The open roles on one company's board. `get` replaces the HTTP call (tests, caching).

    Greenhouse, Lever, Ashby, Workable and Jibe return every role; Google every role whose title has a `search`
    term's words, from its whole feed, and Avature the same from a portal's sitemap. Workday, Eightfold, Amazon,
    Oracle and SmartRecruiters are searched for each of `search` (plain title words; nothing searches for
    everything), reading in full only the postings whose
    title passes `wanted` and that aren't in `known` (key -> Job, read before) already. HN's Who is hiring returns
    every post in its thread, one job each, for many companies. `options` (places, max_pages) go to the sources that
    take them (Source.options) and are left out for the rest."""
    src = SOURCES[source]
    if src.search:
        mine = {k: v for k, v in options.items() if k in src.options}
        return src.search(board, get, search=search, wanted=wanted, known=known, cap=cap, **mine)
    return src.parse((get or get_json)(src.api.format(board=board)), board)


_HOSTS = {
    "boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse",
    "boards-api.greenhouse.io": "greenhouse", "jobs.lever.co": "lever", "jobs.eu.lever.co": "lever",
    "api.lever.co": "lever", "jobs.ashbyhq.com": "ashby", "api.ashbyhq.com": "ashby",
}
_API_PREFIX = {"boards-api.greenhouse.io": 2, "api.lever.co": 2, "api.ashbyhq.com": 2}
_SR_HOSTS = {"jobs.smartrecruiters.com", "careers.smartrecruiters.com", "api.smartrecruiters.com"}
_SR_NOT_BOARDS = {"api", "sr-jobs", "cdn-cgi", "static"}


_LOCALE = re.compile(r"^[a-z]{2}-[A-Z]{2}$")  # Workday links often start /en-US/


def detect(url: str) -> tuple[str, str] | None:
    """(source, board) from a job or careers link on one of the supported boards, else None."""
    try:
        parsed = urlparse(url if "//" in url else f"https://{url}")
    except ValueError:  # brackets where an address would be: a company's name ("[24]7.ai"), not a link
        return None
    host = parsed.netloc.lower().removeprefix("www.")
    parts = [p for p in parsed.path.split("/") if p]
    if m := re.fullmatch(r"([\w-]+)\.(wd\d+)\.myworkdayjobs\.com", host):
        site = [p for p in parts if not _LOCALE.match(p)][:1]
        return ("workday", f"{m.group(1)}.{m.group(2)}/{site[0]}") if site and site[0] != "wday" else None
    if m := re.fullmatch(r"(wd\d+)\.myworkdaysite\.com", host):
        site = [p for p in parts if not _LOCALE.match(p)]  # shared links start /en-US/recruiting/...
        return ("workday", f"{site[1]}.{m.group(1)}/{site[2]}") if len(site) >= 3 and site[0] == "recruiting" else None
    if m := re.fullmatch(r"([\w-]+)\.eightfold\.ai", host):
        domain = parse_qs(parsed.query).get("domain", [""])[0]
        return "eightfold", m.group(1) + (f"/{domain}" if domain and domain != f"{m.group(1)}.com" else "")
    if host == "apply.workable.com":
        return ("workable", parts[0]) if parts and parts[0] not in ("j", "api") else None
    if (m := re.fullmatch(r"([\w-]+)\.workable\.com", host)) and m.group(1) not in ("apply", "jobs", "www"):
        return "workable", m.group(1)
    if parts[:1] == ["careers-home"]:  # a Jibe site, on the company's own domain
        return "jibe", parsed.netloc.lower()
    if host == "ats.rippling.com":
        parts = [p for p in parts if not _LOCALE.match(p)]
        return ("rippling", parts[0]) if parts and parts[0] != "api" else None
    if host == "api.rippling.com" and "board" in parts[:-1]:
        return "rippling", parts[parts.index("board") + 1]
    if host in _SR_HOSTS:
        if parts[:1] == ["oneclick-ui"]:  # the apply form: .../oneclick-ui/company/<board>/publication/<uuid>
            return ("smartrecruiters", parts[2]) if len(parts) > 2 and parts[1] == "company" else None
        if host == "api.smartrecruiters.com":  # .../v1/companies/<board>/postings: a link, not read from there
            return ("smartrecruiters", parts[2]) if len(parts) > 2 and parts[1] == "companies" else None
        return ("smartrecruiters", parts[0]) if parts and parts[0] not in _SR_NOT_BOARDS else None
    if host == "careers.google.com" or (host == "google.com" and parts[:2] == ["about", "careers"]):
        return "google", "google"
    if host in ("amazon.jobs", "account.amazon.jobs"):  # account.: the sign-in side, never read; its links name the job
        return "amazon", "amazon"
    # HN's Who is hiring, from the account that posts it (news.ycombinator.com/submitted?id=whoishiring); a link to
    # one HN item doesn't say whether it's that thread
    if host == "news.ycombinator.com" and parts[:1] in (["submitted"], ["user"]) and \
            parse_qs(parsed.query).get("id") == ["whoishiring"]:
        return "hn", "whoishiring"
    if m := _ORACLE_HOST.fullmatch(host):  # .../hcmUI/CandidateExperience/<lang>/sites/<site>/job/<id>
        return ("oracle", f"{m.group(1)}/{parts[parts.index('sites') + 1]}") if "sites" in parts[:-1] else None
    if host == "jobs.jobvite.com":  # /<company>/jobs, /<company>/job/<id>, or the older /careers/<company>/jobs
        slug = parts[1:2] if parts[:1] == ["careers"] else parts[:1]
        return ("jobvite", slug[0]) if slug and slug[0] not in _JOBVITE_NOT_BOARDS | {"careers"} else None
    if host == "jobs.gem.com":  # /<board>, /<board>/<job id>
        return ("gem", parts[0]) if parts and re.fullmatch(r"[\w-]+", parts[0]) else None
    if host == "api.gem.com":  # /job_board/v0/<board>/job_posts/
        return ("gem", parts[2]) if parts[:2] == ["job_board", "v0"] and len(parts) > 2 else None
    if (m := re.fullmatch(r"([\w-]+)\.recruitee\.com", host)) and m.group(1) not in _RECRUITEE_NOT_BOARDS:
        return "recruitee", m.group(1)  # /, /o/<slug>, /api/offers/
    if host in ("comeet.com", "comeet.co") and parts[:1] == ["jobs"]:  # /jobs/<company>/<uid>[/<slug>/<position uid>]
        board = "/".join(parts[1:3])
        return ("comeet", board) if _COMEET_BOARD.fullmatch(board) else None
    if board := _icims_board(url):  # any link on careers-<slug>.icims.com (or another iCIMS host)
        return "icims", board
    if board := _taleo_board(url):  # <tenant>.taleo.net/careersection/<section>/...
        return "taleo", board
    # Avature: acme.avature.net/<portal>, or a portal on the company's own domain, known by its page names
    portal = [p for p in parts if not _AVATURE_LOCALE.match(p)]
    if (host.endswith(".avature.net") and portal) or (portal[1:2] and portal[1] in ("JobDetail", "SearchJobs")):
        return "avature", _avature_board(url)
    if host == "my.greenhouse.io":  # MyGreenhouse, the job seekers' site (its emails link there): /jobs/<board>/<id>
        return ("greenhouse", parts[1]) if parts[:1] == ["jobs"] and len(parts) > 1 else None
    source = _HOSTS.get(host)
    if not source:
        return None
    query = parse_qs(parsed.query)
    if "for" in query:  # Greenhouse embed: boards.greenhouse.io/embed/job_board?for=<board>
        return source, query["for"][0]
    skip = _API_PREFIX.get(host, 0)
    return (source, parts[skip]) if len(parts) > skip and parts[skip] != "embed" else None


def _posting_id(source: str, url: str) -> str | None:
    """The posting's id in a link to one job on a board, or None for a link to the whole board."""
    parsed = urlparse(url if "//" in url else f"https://{url}")
    parts = [p for p in parsed.path.split("/") if p]
    if source == "greenhouse":
        if jid := parse_qs(parsed.query).get("gh_jid"):
            return jid[0]
        if parsed.netloc.lower() == "my.greenhouse.io":  # /jobs/<board>/<id>: the board comes first
            return parts[2] if len(parts) > 2 and parts[0] == "jobs" else None
        return parts[parts.index("jobs") + 1] if "jobs" in parts[:-1] else None
    if source in ("lever", "ashby"):
        return parts[1] if len(parts) > 1 else None
    if source == "eightfold":  # /careers/job/<id>, or /careers?pid=<id>
        if pid := parse_qs(parsed.query).get("pid"):
            return pid[0] if pid[0].isdigit() else None
        return parts[2] if len(parts) > 2 and parts[:2] == ["careers", "job"] and parts[2].isdigit() else None
    if source == "jibe":
        return parts[2] if len(parts) > 2 and parts[1] == "jobs" else None
    if source == "rippling":
        return parts[parts.index("jobs") + 1] if "jobs" in parts[:-1] else None
    if source == "smartrecruiters":  # .../<board>/<id>-<slug>, or the API's .../postings/<id>
        after = parts[parts.index("postings") + 1] if "postings" in parts[:-1] else parts[1] if len(parts) > 1 \
            and parts[0] != "oneclick-ui" else ""
        m = re.match(r"\d+(?=-|$)", after)
        return m.group(0) if m else None
    if source == "google":  # .../jobs/results/<id>-<slug>; an .../apply/<uuid> link doesn't name the posting
        m = re.match(r"\d+(?=-|$)", parts[parts.index("results") + 1]) if "results" in parts[:-1] else None
        return m.group(0) if m else None
    if source == "amazon":  # /en/jobs/<id>/<slug>, or account.amazon.jobs/jobs/<id>/apply
        pid = parts[parts.index("jobs") + 1] if "jobs" in parts[:-1] else ""
        return pid if pid.isdigit() else None
    if source == "oracle":  # .../sites/<site>/job/<id>, or .../sites/<site>/requisitions/preview/<id>
        after = next((parts[i + 1] for i in range(len(parts) - 1) if parts[i] in ("job", "preview")), "")
        return after if after.isdigit() else None
    if source == "avature":
        return _avature_id(url if "//" in url else f"https://{url}")
    if source == "icims":  # .../jobs/<id>/<title-slug>/job; /jobs/search and the like don't name a posting
        return parts[1] if len(parts) > 1 and parts[0] == "jobs" and parts[1].isdigit() else None
    if source == "jobvite":  # /<company>/job/<id>, with /apply after it for the apply form
        rest = parts[1:] if parts[:1] == ["careers"] else parts
        return rest[2] if len(rest) > 2 and rest[1] == "job" else None
    if source == "taleo":  # .../<section>/jobdetail.ftl?job=<number>, or jobapply.ftl for the apply form
        page = parts[-1] if parts else ""
        return parse_qs(parsed.query).get("job", [None])[0] if page in ("jobdetail.ftl", "jobapply.ftl") else None
    if source == "gem":  # jobs.gem.com/<board>/<job id>
        return parts[1] if len(parts) > 1 and parsed.netloc.lower() == "jobs.gem.com" else None
    if source == "recruitee":  # /o/<slug>, with /c/new after it for the apply form
        return parts[1] if len(parts) > 1 and parts[0] == "o" else None
    if source == "comeet":  # /jobs/<company>/<uid>/<title-slug>/<position uid>
        return parts[4] if len(parts) > 4 and parts[0] == "jobs" else None
    if source == "workable":
        for marker in ("j", "view"):
            if marker in parts[:-1]:
                return parts[parts.index(marker) + 1].removesuffix(".md")
    return None


# The query parameters a company's own careers page names a posting with when it embeds its job system's board
# ("initech.com/careers?gh_jid=1234567"): the link names the posting, not the board. With the board's hosted page.
_EMBEDDED = {"gh_jid": ("greenhouse", re.compile(r"\d{4,}"), "https://job-boards.greenhouse.io/{}/jobs/{}"),
             "ashby_jid": ("ashby", re.compile(r"[0-9a-fA-F-]{36}"), "https://jobs.ashbyhq.com/{}/{}")}


def posting_ref(url: str) -> tuple[str, str, str] | None:
    """(source, board, posting id) a link to one job names: a link on a supported board, or a company's own careers
    page embedding one (board "" then: the link doesn't say it). None for any other link."""
    found = detect(url)
    parsed = urlparse(url if "//" in url else f"https://{url}")
    if not found:
        for name, value in (q.partition("=")[::2] for q in parsed.query.split("&")):
            if name in _EMBEDDED and _EMBEDDED[name][1].fullmatch(value):
                return _EMBEDDED[name][0], "", value
        return None
    source, board = found
    if source == "workday":  # .../job/<place>/<title>_R0123456, then /apply/applyManually and the like on the form
        parts = [p for p in parsed.path.split("/") if p]
        parts = parts[:parts.index("apply")] if "apply" in parts else parts
        pid = parts[-1].rsplit("_", 1)[-1] if "job" in parts[:-1] and "_" in parts[-1] else None
    else:
        pid = _posting_id(source, url)
    return (source, board, pid) if pid else None


def embedded_posting(url: str, get=None, names=()) -> Job | None:
    """The posting a company's own careers page embeds (a posting_ref with no board), read from its job system's API:
    the board is guessed from `names` (the company's) and the page's domain, and counts only when it lists that very
    id. None when the link isn't such a page or no guess has the posting."""
    ref = posting_ref(url)
    if not ref or ref[1]:
        return None
    source, _, pid = ref
    hosted = next(page for kind, _, page in _EMBEDDED.values() if kind == source)
    labels = (urlparse(url if "//" in url else f"https://{url}").hostname or "").split(".")
    guesses = [n for name in names for n in board_names(name)] + labels[-2:-1]
    for board in list(dict.fromkeys(guesses))[:4]:
        try:
            if found := posting(hosted.format(board, pid), get):
                return found
        except SourceError:
            continue
    return None


def _eightfold_on_own_domain(url: str, get) -> Job | None:
    """A link to one job on a company's own careers domain in front of Eightfold (jobs.initech.com/careers/job/<id>,
    which is initech.eightfold.ai's): the posting, read from the tenant named by the domain; None when the link
    isn't shaped like one or that tenant doesn't have the job (the site is something else)."""
    parsed = urlparse(url if "//" in url else f"https://{url}")
    m = re.fullmatch(r"/careers/job/(\d+)/?", parsed.path)
    labels = (parsed.hostname or "").split(".")
    if not m or len(labels) < 2:
        return None
    tenant = labels[-2]
    try:
        return _eightfold_posting(tenant if f"{tenant}.{labels[-1]}" == f"{tenant}.com" else f"{tenant}/"
                                  f"{tenant}.{labels[-1]}", m.group(1), get)
    except SourceError:
        return None


def posting(url: str, get=None, hosts=()) -> Job | None:
    """One job, read from its link on a supported board; None when the link isn't to one job on one.
    Raises SourceError when the board can't be read or no longer lists the job.

    A link on a host that is no known board but looks like a job page (.../jobs/<id>/...) is read from its page,
    where robots.txt allows, when the page carries JobPosting markup (a careers site with a job sitemap): else
    None. For a host in `hosts` (watched sitemap boards) that page's failures are raised instead."""
    found = detect(url)
    if not found and zoho_job(url):  # a company's own Zoho Recruit page: its data is in the page, no board behind it
        return _zoho_posting(url, get)
    if not found:
        return (embedded_posting(url, get) or _eightfold_on_own_domain(url, get or get_json)
                or _sitemap_posting(url, get, hosts))
    source, board = found
    if source == "eightfold":  # read on its own: a big board is thousands of roles
        pid = _posting_id(source, url)
        return _eightfold_posting(board, pid, _paced(get or get_json, EIGHTFOLD_GAP)) if pid else None
    if source == "google":  # looked up in the whole feed (an XML one): a link can be to a role outside the US
        pid = _posting_id(source, url)
        return _google_posting(pid, board, get) if pid else None
    if source == "avature":  # read from the posting's own page (without a query: qtvc= is off limits)
        pid = _posting_id(source, url)
        if not pid:
            return None
        parsed = urlparse(url if "//" in url else f"https://{url}")
        link = parsed._replace(query="" if parsed.path.endswith(f"/{pid}") else f"jobId={pid}", fragment="").geturl()
        j = _avature_read(Job(source="avature", company=board, id=pid, title=_avature_slug_title(link), url=link,
                              company_name=_avature_company(board)), get or get_text)
        if not j.description:  # a closed posting's link answers with the portal's error page, a 404 (NotFound)
            raise SourceError(f"{link}: couldn't read that Avature posting's page (no posting text found on it)")
        return j
    if source == "icims":  # read from its own page (a web page); the site's list isn't searched for one job
        pid = _posting_id(source, url)
        parsed = urlparse(url if "//" in url else f"https://{url}")
        return _icims_read(Job(source="icims", company=board, id=pid, title="", url=f"https://{parsed.netloc}/jobs/{pid}/job",
                               company_name=_icims_company(board)), get or get_text) if pid else None
    if source == "jobvite":  # read from its own page (a web page); the site's list isn't searched for one job
        pid = _posting_id(source, url)
        return _jobvite_read(Job(source="jobvite", company=board, id=pid, title="",
                                 url=JOBVITE_JOB.format(board=board, id=pid), company_name=board),
                             get or get_text) if pid else None
    if source == "taleo":  # read from its own page; the section's search isn't asked for one job
        pid = _posting_id(source, url)
        return _taleo_read(Job(source="taleo", company=board, id=pid, title="", url=_taleo_url(board, pid),
                               company_name=_taleo_parts(board)[0]), get or _taleo_get) if pid else None
    if source == "smartrecruiters":  # read from its own page (a web page): the board's list names only the title
        pid = _posting_id(source, url)
        return _sr_read(Job(source="smartrecruiters", company=board, id=pid, title="",
                            url=SMARTRECRUITERS_JOB.format(board=board, id=pid)), get or get_text) if pid else None
    get = get or get_json
    if source == "amazon":
        pid = _posting_id(source, url)
        return _amazon_posting(pid, board, get) if pid else None
    if source == "workday":
        path = urlparse(url if "//" in url else f"https://{url}").path
        if "/job/" not in path:
            return None
        path = path[path.index("/job/"):]
        api, public, tenant = _workday_parts(board)
        j = _workday_read(Job(source="workday", company=board, id=path.rsplit("_", 1)[-1], title="",
                              url=public + path, company_name=tenant), api, path, get)
        if not j.description:
            raise NotFound("that Workday posting isn't open any more")
        return j
    pid = _posting_id(source, url)
    if not pid:
        return None
    if source == "rippling":  # one posting is read on its own; the board's list doesn't have the text
        j = _rippling_read(Job(source="rippling", company=board, id=pid, title="",
                               url=f"https://ats.rippling.com/{board}/jobs/{pid}"),
                           f"{RIPPLING_API.format(board=board)}/{pid}", get)
        if not j.title:
            raise NotFound("that Rippling posting isn't open any more")
        return j
    if source == "oracle":  # one requisition is read on its own, by its id
        api, site, pod = _oracle_parts(board)
        return _oracle_read(Job(source="oracle", company=board, id=pid, title="", url=_oracle_url(board, pid),
                                company_name=pod.partition(".")[0]), api, site, get)
    for j in fetch(source, board, get):
        if j.id.lower() == pid.lower():
            return j
    raise NotFound(f"the {source} board {board!r} doesn't list that job any more")


def board_entry(text: str) -> tuple[str, str] | None:
    """(source, board) when the text is a watchlist entry ("ashby:initech"), else None. It names exactly that board:
    nothing is guessed from it."""
    source, _, board = text.strip().partition(":")
    source, board = source.strip().lower(), board.strip()
    return (source, board) if source in SOURCES and board and not board.startswith("//") else None


# Job systems that read a board's name the same in any letter case (tried live: Lever, Rippling, Gem and Workable
# don't), and the ones whose board is a host name
CASE_BLIND = frozenset({"greenhouse", "ashby", "smartrecruiters", "workday", "recruitee", "icims", "jibe", "sitemap"})


def entry_key(entry: str) -> str:
    """A watchlist entry as compared with another: two with the same key are one board."""
    source, _, board = entry.partition(":")
    return f"{source}:{board.casefold()}" if source in CASE_BLIND else entry


def _first_word(words: list[str]) -> str:
    """A name's first word, as a board to guess; '' when it is an ATS's own name with more of the company's name
    after it, which would find the ATS vendor's board ("Greenhouse Initech" is not Greenhouse)."""
    if not words:
        return ""
    vendor = words[0] in SOURCES and words[0] not in ("google", "amazon", "hn", "vc", "sitemap")
    return "" if vendor and set(words[1:]) - {"inc", "llc", "ltd", "corp", "co", "hq"} else words[0]


def board_names(company: str) -> list[str]:
    """Likely board names for a company name: "Scale AI" -> scaleai, scale-ai, scale."""
    words = re.findall(r"[a-z0-9]+", company.lower())
    names = ["".join(words), "-".join(words), _first_word(words)]
    # a careers site's address given as the name: "careers" and "jobs" are other companies' boards
    return [n for i, n in enumerate(names) if n and n not in names[:i] and n not in _HOST_WORDS]


_HOST_WORDS = ("careers", "jobs", "www")


# "Wiz" -> wizinc, "Clay" -> claylabs, "Mistral" -> mistral.ai, "Initech" -> initechsecurity
_SUFFIXES = ("inc", "hq", "labs", "ai", ".ai", "security")
_BRANDS = {"anysphere": ["cursor"]}  # a legal name whose board carries the product's: nothing to guess it from


def board_variants(company: str) -> list[str]:
    """Less likely board names, tried after board_names on the sources that can take the extra requests:
    the brand a legal name goes by, and the name with a company-style suffix."""
    words = re.findall(r"[a-z0-9]+", company.lower())
    if not words:
        return []
    base = board_names(company)
    stems = [w for w in dict.fromkeys((_first_word(words), "".join(words))) if w and w not in _HOST_WORDS]
    names = [*_BRANDS.get(words[0], []), *(f"{w}{x}" for w in stems for x in _SUFFIXES)]
    return [n for i, n in enumerate(names) if n not in base and n not in names[:i]]


# Long shots go only to the sources where a wrong guess costs one small JSON answer (a 404)
LONG_SHOT_SOURCES = ("greenhouse", "lever", "ashby", "gem", "recruitee")
_DIGITS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def board_long_shots(company: str) -> list[str]:
    """Board names less likely still, tried after board_variants on LONG_SHOT_SOURCES, most likely first: the name
    with its digits spelled out ("7 AI" -> sevenai), then the whole name with "-ai" ("StackAI" -> stack-ai,
    "Hebbia" -> hebbia-ai), "careers" (xbowcareers) or "-com" (its domain as a slug: initech-com) after it."""
    words = re.findall(r"[a-z0-9]+", company.lower())
    if not words:
        return []
    whole = "".join(words)
    spelled = re.sub(r"\d", lambda m: _DIGITS[int(m.group())], whole)
    ai = (f"{spelled[:-2]}-ai" if len(spelled) > 4 else "") if spelled.endswith("ai") else f"{whole}-ai"
    names = [spelled, ai, f"{whole}careers", f"{whole}-com"]
    taken = {*board_names(company), *board_variants(company)}
    return [n for i, n in enumerate(names) if n and n not in taken and n not in names[:i]]


CAREERS_TLDS = (".com", ".ai", ".io")
CAREERS_PATHS = ("/careers", "/jobs")
CAREERS_TIMEOUT = 10  # seconds: a guessed host can be a parked domain that never answers
_DOMAIN = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}")


def careers_hosts(company: str, tlds: tuple[str, ...] = CAREERS_TLDS) -> list[str]:
    """Where a company's own site may be, to look for its careers page on: a name that is a domain ("acme.dev")
    as it is, then the whole name at .com, .ai and .io (or `tlds`: a hospital's is often .org)."""
    name = company.strip().lower()
    words = re.findall(r"[a-z0-9]+", name)
    hosts = [name] if _DOMAIN.fullmatch(name) else []
    hosts += [f"{''.join(words)}{tld}" for tld in tlds] if words else []
    return list(dict.fromkeys(hosts))


class _Turns:
    """Guesses at one source from every lookup in this process, taken in turn: one at a time, `gap` seconds apart.
    After the source says slow down (HTTP 429) none is made for `pause` seconds, twice that after the next 429, and
    so on, until it answers again. A guess whose turn is more than `most` seconds off isn't made: the source is
    untested for that company."""

    def __init__(self, gap: float, pause: float, most: float):
        self.gap, self.pause, self.most = gap, pause, most
        self.lock = threading.Lock()
        self.next = 0.0     # time.monotonic() when the next guess may go
        self.strikes = 0    # 429s in a row

    def take(self) -> bool:
        """Wait for a guess's turn; False when it's too far off to wait for."""
        with self.lock:
            now = time.monotonic()
            at = max(now, self.next)
            if at - now > self.most:
                return False
            self.next = at + self.gap
        if at > now:
            time.sleep(at - now)
        return True

    def answered(self, refused: bool) -> None:
        with self.lock:
            if refused:
                self.next = max(self.next, time.monotonic() + self.pause * 2 ** self.strikes)
            self.strikes = self.strikes + 1 if refused else 0


# Workable answered HTTP 429 to every request from one Mac for a whole day after a 95-company `find` (11/10), so
# guessing a company's Workable board comes last (when no other board turned up), once, and takes its turn
WORKABLE_TURNS = _Turns(gap=2.0, pause=60.0, most=30.0)


PROBE_CAP = 100  # open roles listed (not read) to show what a board is: a sample, not the count


def open_roles(jobs: list[Job]) -> str:
    """How many roles a probe saw: "12", or "100+" when it stopped at the sample size."""
    return f"{len(jobs)}+" if len(jobs) >= PROBE_CAP else str(len(jobs))


def roles_matching(source: str, board: str, text: str, sample: list[Job], get=None) -> list[Job]:
    """A board's open roles with the text in the title (any case; its words in any order, as the title filters match:
    titlematch.py), newest first. A board that returns every role in full (`sample` is what probe saw) is just
    filtered; a searched one (Workday, Eightfold...) is searched for the text and the matching postings read in full,
    so their pay is there."""
    pattern = re.escape(text.strip())

    def wanted(title: str) -> bool:
        return titlematch.matches(pattern, title)
    search = titlematch.exact(text.strip()).lower()
    jobs = fetch(source, board, get, search=(search,), wanted=wanted) if SOURCES[source].search else sample
    return sorted((j for j in jobs if wanted(j.title)),
                  key=lambda j: j.posted or datetime.min.replace(tzinfo=UTC), reverse=True)


def _never(title: str) -> bool:
    return False


def _peek(source: str, board: str, get) -> list[Job]:
    return fetch(source, board, get, wanted=_never, cap=PROBE_CAP)


# Workday spreads companies over numbered data centers (wd1, wd5, ...) and each names its careers site.
WORKDAY_PODS = ("wd1", "wd3", "wd5", "wd10", "wd12", "wd101", "wd103", "wd501", "wd503")


def _workday_sites(tenant: str) -> list[str]:
    t = tenant.capitalize()
    names = ["External", "Careers", tenant, t, f"{t}_Careers", f"{t}Careers", "External_Careers", "careers"]
    return [n for i, n in enumerate(names) if n not in names[:i]]


def probe_workday(tenant: str, get=None) -> list[tuple[str, list[Job]]]:
    """A company's Workday site by its likely tenant name: (board, open roles), or nothing.

    Workday answers 200 for a site that exists, 404 when the tenant is in that data center but the site is
    named something else, and 422 when the tenant isn't there."""
    @_impatient
    def at(pod):
        board = f"{tenant}.{pod}/External"
        try:
            return pod, _peek("workday", board, get)
        except NotFound:
            return pod, None    # here, under another site name
        except SourceError:
            return None, None   # not here
    with ThreadPoolExecutor(max_workers=len(WORKDAY_PODS)) as pool:
        pods = [(pod, jobs) for pod, jobs in pool.map(at, WORKDAY_PODS) if pod]
    hits = []
    for pod, jobs in pods:
        if jobs:
            hits.append((f"{tenant}.{pod}/External", jobs))
            continue
        for site in _workday_sites(tenant)[1:]:
            try:
                if jobs := _peek("workday", f"{tenant}.{pod}/{site}", get):
                    hits.append((f"{tenant}.{pod}/{site}", jobs))
                    break
            except SourceError:
                continue
    return hits


def probe_avature(name: str, get=None) -> list[tuple[str, list[Job]]]:
    """A company's Avature careers portal by its likely name, name.avature.net/careers: (board, open roles), or
    nothing. A portal that lives on the company's own domain (jobs.acme.com/careers) is named by that."""
    board = f"{name}.avature.net/careers"
    try:
        url = f"https://{board}/sitemap_index.xml"
        locs = _sitemap_locs(_avature_get(url, get or get_text), url)
        board = (_avature_board(locs[0]) if locs else None) or board
        jobs = _peek("avature", board, get)
    except SourceError:
        return []
    return [(board, jobs)] if jobs else []


def probe_taleo(name: str, get=None) -> list[tuple[str, list[Job]]]:
    """A company's Taleo career section by its likely name, name.taleo.net and a common section name: the first with
    open roles, (board, open roles), else nothing. A section named otherwise is found from a link to it."""
    for section in dict.fromkeys((*TALEO_SECTIONS, name)):
        try:
            if jobs := _peek("taleo", f"{name}/{section}", get):
                return [(f"{name}/{section}", jobs)]
        except (NotFound, Unreadable, Unavailable):
            continue  # no such section
        except SourceError:
            break  # no such site, or it won't answer: asking for other sections won't help
    return []


_LINK = re.compile(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+/")
_HREF = re.compile(r"https?://[\w.-]+\.[a-z]{2,}(?:/[^\s\"'<>\\]*)?", re.I)


# Applicant tracking systems jobwatch doesn't read, by a host their job links are on: a careers page that links one
# says why no board was found for that employer
UNREAD_ATS = {"ultipro.com": "UKG", "ukg.net": "UKG", "dayforcehcm.com": "Dayforce", "paycomonline.net": "Paycom",
              "brassring.com": "BrassRing", "csod.com": "Cornerstone", "applicantpro.com": "ApplicantPro",
              "healthcaresource.com": "HealthcareSource", "silkroad.com": "SilkRoad", "pageuppeople.com": "PageUp",
              "paylocity.com": "Paylocity", "workforcenow.adp.com": "ADP", "myjobs.adp.com": "ADP",
              "applytojob.com": "JazzHR", "bamboohr.com": "BambooHR", "governmentjobs.com": "NEOGOV",
              "usajobs.gov": "USAJOBS", "hirebridge.com": "Hirebridge", "paradox.ai": "Paradox",
              "inforcloudsuite.com": "Infor", "cloud.infor.com": "Infor"}


def unread_ats(links: list[str]) -> set[str]:
    """The ATSs jobwatch doesn't read (UNREAD_ATS) that these links go to: {"UKG"}."""
    hosts = {urlparse(link).netloc.lower() for link in links}
    return {name for host in hosts for end, name in UNREAD_ATS.items() if host == end or host.endswith("." + end)}


def boards_on_page(url: str, page=None, unread: set[str] | None = None) -> list[tuple[str, str]]:
    """The supported boards a web page links to: a company's careers page often hands off to its ATS
    ("Open roles" → ats.rippling.com/acme/jobs, or a Greenhouse embed), under a board name nobody would guess.
    `unread`, when given, gets the ATSs jobwatch doesn't read that the page links to (see unread_ats)."""
    text = html.unescape((page or get_text)(url if "//" in url else f"https://{url}")).replace("\\/", "/")  # JSON
    found: list[tuple[str, str]] = []
    links = _HREF.findall(text)
    for link in links:
        if (board := detect(link)) and board not in found:
            found.append(board)
    if unread is not None:
        unread |= unread_ats(links)
    return found


# Boards whose postings give the name the board's owner goes by: a guessed slug can be anyone's
_SELF_NAMED = ("workable", "recruitee")


def _same_owner(company: str, owner: str) -> bool:
    """Could `owner`, the name a board gives itself, be the company looked for? The same name, a longer one starting
    with it ("Initech" and "Initech Nederland"), a shorter one of two words or more, the one with a suffix a board
    name takes, its initials or its brand. The first word of a longer name alone isn't enough."""
    from .dupes import company_words  # dupes imports this module

    host = company.strip().lower()
    wanted = [company_words(company)]
    if _DOMAIN.fullmatch(host):
        wanted.append(company_words(host.split(".")[0]))
    theirs = company_words(owner)
    b = "".join(theirs)
    if not b:
        return True  # nothing to go by (a name in another script)
    for mine in filter(None, wanted):
        a = "".join(mine)
        spelled = re.sub(r"\d", lambda m: _DIGITS[int(m.group())], a)
        extra = {x.lstrip(".") for x in _SUFFIXES}
        if (b in (a, spelled) or theirs[:len(mine)] == mine
                or (len(theirs) > 1 and mine[:len(theirs)] == theirs)
                or (a.startswith(b) and a[len(b):] in extra)
                or (b.startswith(a) and b[len(a):] in extra)
                or any(len(x) > 2 and len(y) == len(x) and x == "".join(w[0] for w in y)
                       for x, y in ((a, theirs), (b, mine)))
                or b in _BRANDS.get(mine[0], [])):
            return True
    return False


def another_companys(company: str, source: str, jobs: list[Job]) -> bool:
    """Is a board found by guessing its name from the company's plainly someone else's: every one of its roles gives
    an owner's name, and none could be this company (see _same_owner)."""
    if source not in _SELF_NAMED or not jobs:
        return False
    return all(j.company_name and j.company_name != j.company and not _same_owner(company, j.company_name)
               for j in jobs)


def probe(company: str, get=None, page=None, limited: set[str] | None = None,
          untested: set[str] | None = None, unread: set[str] | None = None,
          tlds: tuple[str, ...] = CAREERS_TLDS) -> list[tuple[str, str, list[Job]]]:
    """Find a company's boards by trying likely board names on every source: (source, board, open roles).
    A link to the company's own careers page is read for links to a board instead (`page` fetches it). With no board
    under its name, the company's own careers page is looked for (see careers_hosts) and read for links to a board;
    with none there either, its Workable board is guessed, once and in turn (see WORKABLE_TURNS).

    `limited`, when given, gets the sources that said "slow down" to a guess, and a source already in it isn't asked:
    share one set across a list of companies, since every further guess at a source that said slow down keeps it
    saying so. `untested`, when given, gets the sources this company's guesses got no answer from (they said slow
    down, or were asked too often already): "no board found" isn't a no there (see untested_note). `unread`, when
    given, gets the ATSs jobwatch doesn't read that the company's careers page links to (see unread_ats); `tlds` are
    the endings its own site is looked for at (see careers_hosts).

    A guessed name can belong to a different company: a board that names another as its owner is left out (see
    another_companys), but not every board says, so check a role or two before adding one. Roles on
    a searched board (Workday, Eightfold, Avature, iCIMS, Jobvite, a sitemap) are listed, not read in full: a
    sample of up to PROBE_CAP. A careers page or job link whose page links to no board with open roles (a company
    can leave an old ATS's links behind) is tried as a Jibe site on its host. One whose page links to no board at all
    is last tried as a sitemap board: its host's sitemap links job pages, and sampled ones carry JobPosting markup."""
    if found := board_entry(company) or detect(company):
        source, board = found
        return [(source, board, _peek(source, board, get))]
    if _LINK.match(company):  # the company's own careers page: look for links to a board on it
        hits, unread = [], None
        try:
            boards = boards_on_page(company, page)
        except SourceError as e:  # a closed job's link: its host may still have a sitemap
            boards, unread = [], e
        for source, board in boards:
            try:
                hits.append((source, board, _peek(source, board, get)))
            except SourceError:
                continue
        if not any(jobs for _, _, jobs in hits):
            host = urlparse(company if "//" in company else f"https://{company}").netloc.lower()
            try:
                if jobs := fetch_jibe(host, get, cap=PROBE_CAP):
                    return [("jibe", host, jobs)]
            except SourceError:
                pass
        if not hits:  # no board linked, or none of those linked can be read (an apply portal with no list)
            host = urlparse(company if "//" in company else f"https://{company}").netloc.lower()
            try:
                if jobs := _sitemap_peek(host, page):
                    return [("sitemap", host, jobs)]
            except SourceError:
                pass
            if unread:
                raise unread
        return hits
    names = board_names(company)
    # jibe: sites on their own domains; google, amazon: the company's own board ("Google DeepMind", "AWS" find them);
    # oracle: a site's host is a pod code ("eeho.fa.us2") nobody can guess from the name, so it's found from a link;
    # avature: tried as name.avature.net/careers below; hn: one board, HN's Who is hiring ("Hacker News" finds it)
    # sitemap: a careers site's host, found from a link to its careers page or a job
    # comeet: a board is <company>/<uid>, and the uid is only in a careers link; vc: a fund's portfolio board
    # workable: guessed last, once (see WORKABLE_TURNS)
    # taleo: tried below as name.taleo.net and a common career section
    skip = ("workday", "jibe", "google", "amazon", "oracle", "avature", "taleo", "sitemap", "hn", "comeet", "vc",
            "workable")
    guessable = [s for s in SOURCES if s not in skip]
    tries = [(s, n) for n in names for s in guessable]
    tries += [(s, v) for v in board_variants(company) for s in guessable]
    tries += [(s, v) for v in board_long_shots(company) for s in LONG_SHOT_SOURCES]
    tries += [("google", "google")] if "google" in names else []
    tries += [("amazon", "amazon")] if {"amazon", "aws"} & set(names) else []
    tries += [("hn", "whoishiring")] if _HN_NAMES & set(names) else []

    limited = set() if limited is None else limited  # sources that said "slow down": no answer there, not a "no"
    untested = set() if untested is None else untested

    @_impatient
    def guess(source: str, board: str) -> list[Job]:
        """The board's open roles; [] when it has none, isn't there, or didn't answer (`untested` then has it)."""
        workable = source == "workable"
        if (workable and not WORKABLE_TURNS.take()) or (not workable and source in limited):
            untested.add(source)
            return []
        token = _patience.set((0, 0)) if workable else None  # its turns are the waiting: a 429 isn't asked again
        try:
            jobs = _peek(source, board, get)
            refused = False
        except SourceError as e:  # not found, or that board is unreachable right now
            jobs, refused = [], "HTTP 429" in str(e)
            if refused:
                untested.add(source)
                if not workable:
                    limited.add(source)
        finally:
            if token:
                _patience.reset(token)
        if workable:
            WORKABLE_TURNS.answered(refused)
        return jobs

    with ThreadPoolExecutor(max_workers=8) as pool:
        hits = [(s, n, jobs) for (s, n), jobs in zip(tries, pool.map(lambda t: guess(*t), tries), strict=True)
                if jobs and not another_companys(company, s, jobs)]
        for found in pool.map(_impatient(lambda n: probe_workday(n, get)), [n for n in names if "-" not in n]):
            hits += [("workday", board, jobs) for board, jobs in found]
        for found in pool.map(_impatient(lambda n: probe_avature(n, get)), [n for n in names if "-" not in n]):
            hits += [("avature", board, jobs) for board, jobs in found]
        for found in pool.map(_impatient(lambda n: probe_taleo(n, get)), [n for n in names if "-" not in n]):
            hits += [("taleo", board, jobs) for board, jobs in found]
    if hits or not names:
        return hits
    # a test hands one fake web for boards and pages alike
    read = page or get or (lambda url: get_text(url, CAREERS_TIMEOUT))
    hits, linked = _careers_boards(company, read, guess, unread, tlds)
    if hits or "workable" in linked:
        return hits
    if hits := _careers_sitemap(company, read):
        return hits
    jobs = guess("workable", names[0])
    return [("workable", names[0], jobs)] if jobs and not another_companys(company, "workable", jobs) else []


def _careers_sitemap(company: str, read) -> list[tuple[str, str, list[Job]]]:
    """The careers site on a host of its own named for the company (jobs.initech.com, careers.initech.com), as a
    sitemap board: the first whose sitemap links job pages carrying posting markup. Two hosts at most."""
    name = company.strip().lower()
    domain = name if _DOMAIN.fullmatch(name) else f"{''.join(re.findall(r'[a-z0-9]+', name))}.com"
    for label in ("jobs", "careers"):
        host = f"{label}.{domain}"
        try:
            if jobs := _sitemap_peek(host, read):
                return [("sitemap", host, jobs)]
        except SourceError:
            continue
    return []


def _careers_boards(company: str, read, guess, unread: set[str] | None = None,
                    tlds: tuple[str, ...] = CAREERS_TLDS) -> tuple[list[tuple[str, str, list[Job]]], set[str]]:
    """The boards with open roles that the company's own careers page links to (see careers_hosts): the first
    page, /careers or /jobs, that links one, where robots.txt allows reading it. `read` fetches a page; `guess`
    reads a board. Also the sources of every board those pages linked, open roles or none. `unread` gets the ATSs
    jobwatch doesn't read that they link to."""
    linked: set[str] = set()
    for host in careers_hosts(company, tlds):
        try:
            allows = _site_robots(host, read)[1]
        except SourceError:  # no site there; or its robots.txt can't be read, which allows nothing
            continue
        for path in CAREERS_PATHS:
            url = f"https://{host}{path}"
            if not allows(url):
                continue
            try:
                boards = [(s, b) for s, b in boards_on_page(url, read, unread) if not SOURCES[s].many_companies
                          and s not in ("google", "amazon")]  # a link to a big employer's jobs isn't theirs
            except SourceError:
                continue
            linked |= {s for s, _ in boards}
            if hits := [(s, b, jobs) for s, b in boards if (jobs := guess(s, b))]:
                return hits, linked
    return [], linked


# What a lookup by name looks for, by name: every source with a board name to guess, and the company's own site
GUESSED = ("Greenhouse, Lever, Ashby, Workable, Workday, Eightfold, Rippling, SmartRecruiters, Avature, iCIMS, "
           "Jobvite, Taleo, Gem or Recruitee board")
_SHOWN = {"smartrecruiters": "SmartRecruiters", "icims": "iCIMS"}


def untested_note(untested: set[str]) -> str:
    """Why a lookup's "no board found" isn't a no, from probe's `untested`: "untested (Workable rate-limited)";
    "" when every source answered."""
    shown = sorted(_SHOWN.get(s, s.capitalize()) for s in untested)
    return f"untested ({', '.join(shown)} rate-limited)" if shown else ""
