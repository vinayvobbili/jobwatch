"""Job-alert emails (LinkedIn, Built In, Indeed, Jobright and others) turned into tracked jobs.

The emails are handed to jobwatch: files (.eml, an .mbox, a folder of them), stdin, or raw messages from an
assistant that read them with its mail connector. jobwatch never asks for, keeps or logs a mail password; the
optional IMAP route (off unless `alerts.imap` is set) takes it from an environment variable or the macOS keychain
each time.

Each sender has a parser, with a generic one for the rest. Every job's link is cleaned of tracking parameters and
redirect wrappers. Then, for the jobs that pass the watchlist's filters on what the email says:

- a link to one posting on a supported board (Greenhouse, Workday...) is read from there (sources.posting);
- a LinkedIn link is never read (linkedin.com's robots.txt disallows every page): the email's title, company and
  place stand in for the posting, and the same job is looked for on the company's own board;
- any other site's page is read only when its robots.txt (the rules for every crawler, `User-agent: *`) allows it,
  for the posting's JobPosting data and a link to the company's board; then the company's board is looked for too.

A job found on its company's board is tracked there; otherwise from what the email (and the page) said. Jobs
already tracked, including the same job seen on its board, are left alone. New ones are status new, so they go
through the filters into the digest like any other, with `via` saying where they came from (linkedin-alert...).
A new one that's (maybe) the same opening as a job already applied to, queued or skipped (see dupes.py) says
so, and the same opening (a shared id) is recorded as its duplicate; it's still in the digest, flagged.
A new one from a company whose board isn't watched makes that company a suggestion to watch (see suggest.py),
with the board it was found on, or the ones looked for under its name, so they're not looked for again.
"""

from __future__ import annotations

import base64
import email
import html
import imaplib
import os
import re
import ssl
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from email.policy import default as default_policy
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlparse

from . import boardmatch, dupes, jobright, linkedin, pagecard, repostsites, sources, suggest
from .filters import reject_reason, rejection, unnamed_client
from .localday import local_day
from .models import Job
from .origin import LABELS
from .store import MANUAL, Store, _slug
from .text import annual, cities, html_to_text, parse_pay, parse_salary, pay_period, split_locations


class AlertError(RuntimeError):
    pass


# -- Links: redirect wrappers off, tracking parameters off, one canonical form per job on the big sites.

_TRACKING = re.compile(
    r"(utm_\w+|trk\w*|tracking\w*|refid|ref|lipi|midtoken|midsig|otptoken|eid|mc_[ce]id|fbclid|gclid|msclkid|"
    r"_hs\w+|mkt_tok|gh_src|lever-\w+|source|src|alid|tk|tmtk|from|qd|rd|bb|i|preference_id|email\w*|recipient\w*|"
    r"uid|user\w*|token|sig|campaign\w*|cmp|cid|sid|ssid|fmid|jobalert\w*)", re.I)


def _unwrap(url: str) -> str:
    """The link a click-tracking redirect stands for (Amazon SES, Google, Outlook safe links), without
    following it."""
    for _ in range(3):
        p = urlparse(url)
        host = p.netloc.lower()
        if host.endswith(".awstrack.me") and "/L0/" in p.path:  # /L0/<link, encoded>/<n>/<signature>
            url = unquote(p.path.split("/L0/", 1)[1].split("/", 1)[0])
        elif host in ("google.com", "www.google.com") and p.path == "/url":
            q = dict(parse_qsl(p.query))
            url = q.get("q") or q.get("url") or url
            if url == p.geturl():
                break
        elif host.endswith(".safelinks.protection.outlook.com"):
            url = dict(parse_qsl(p.query)).get("url", url)
            if url == p.geturl():
                break
        else:
            break
    return url


def clean_link(url: str) -> str:
    """A job link without tracking: LinkedIn and Indeed links become their plain posting link, Built In's lose
    their query, and other links lose tracking parameters (utm_*, ref, token...) and the fragment."""
    url = _unwrap(html.unescape(url.strip()))
    if pid := linkedin.job_id(url):
        return f"https://www.linkedin.com/jobs/view/{pid}/"
    p = urlparse(url if "//" in url else f"https://{url}")
    host = p.netloc.lower().removeprefix("www.")
    if host.endswith("indeed.com") and (jk := dict(parse_qsl(p.query)).get("jk")):
        return f"https://www.indeed.com/viewjob?jk={jk}"
    if host == "builtin.com" and p.path.startswith("/job/"):
        return f"https://builtin.com{p.path.rstrip('/')}"
    if host == jobright.HOST and (page := jobright.job_path(url)):
        return page
    query = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not _TRACKING.fullmatch(k)])
    return p._replace(query=query, fragment="").geturl()


def _ats_posting(url: str) -> bool:
    """A link to one posting on a supported board (not to the whole board)."""
    found = sources.detect(url)
    if not found:
        return False
    if found[0] == "workday":
        return "/job/" in urlparse(url).path
    return bool(sources._posting_id(found[0], url))  # the board's own reading of its links


def indeed_redirect(url: str) -> bool:
    """A click-tracking link in an Indeed company alert (engage.indeed.com/f/a/...) or job-match email
    (cts.indeed.com/v3/...): it carries no job id (jk), only a redirect to the posting."""
    p = urlparse(url)
    host = p.netloc.lower()
    return (host == "engage.indeed.com" and p.path.startswith("/f/a/")) or \
        (host == "cts.indeed.com" and p.path.startswith("/v3/"))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # stop at each hop: the next link is in the reply's Location
        return None


def resolve_redirect(url: str, timeout: float = 10, hops: int = 5) -> str:
    """The posting's link behind an Indeed click-tracking redirect: its hops are followed one by one, reading
    no page body, and the walk stops at the first link that isn't another redirect, without opening it."""
    opener = urllib.request.build_opener(_NoRedirect)
    for _ in range(hops):
        req = urllib.request.Request(url, headers={"User-Agent": sources.USER_AGENT})
        try:
            with opener.open(req, timeout=timeout):
                return url  # an answer, not a redirect: this is as far as it goes
        except urllib.error.HTTPError as e:
            where = e.headers.get("Location") if 300 <= e.code < 400 else None
            if not where:
                raise sources.SourceError(f"{url}: HTTP {e.code}") from None
            url = urljoin(url, where)
        except (urllib.error.URLError, TimeoutError) as e:
            raise sources.SourceError(f"{url}: {e}") from None
        if not indeed_redirect(url):
            return url
    raise sources.SourceError(f"{url}: too many redirects")


_JOB_PATH = re.compile(r"/(?:jobs?|careers?|positions?|openings?|vacanc\w*|job-listing|job-detail\w*)(?:/|$|[-_])",
                       re.I)


def job_link(url: str) -> tuple[str, str] | None:
    """(site, clean link) for a link to one job: linkedin, indeed, builtin, ats (a supported board) or other;
    None for anything else (a search page, settings, unsubscribe)."""
    if not url or not re.match(r"https?://", url.strip(), re.I):
        return None
    clean = clean_link(url)
    p = urlparse(clean)
    if p.scheme.lower() not in ("http", "https"):  # a tracker's wrapper can hold any link: only a web page is a job's
        return None
    host = p.netloc.lower().removeprefix("www.")
    if linkedin.job_id(clean):
        return "linkedin", clean
    if host.endswith("indeed.com"):
        # A job-match email's links are all cts redirects, its feedback and unsubscribe links too: only the one
        # labelled "View job" is a job's (see indeed_match)
        return ("indeed", clean) if p.path == "/viewjob" or (indeed_redirect(clean) and host != "cts.indeed.com") \
            else None
    if host == "builtin.com":
        return ("builtin", clean) if re.fullmatch(r"/job/[^/]+/\d+", p.path) else None
    if host == jobright.HOST:  # only a job's own page: its recommendations, preferences and app links aren't jobs
        return ("jobright", clean) if jobright.job_path(clean) else None
    if _ats_posting(clean):
        return "ats", clean
    if _JOB_PATH.search(p.path) and not re.search(r"search|alert|unsubscribe|preferences|settings", clean, re.I):
        return "other", clean
    return None


# -- Emails: one message, or many, from files, stdin, or strings.

_HEADERS = re.compile(rb"(?im)^(?:from|subject|received|return-path|mime-version|delivered-to|date|message-id|"
                      rb"content-type|to):")


_BASE64 = re.compile(rb"[A-Za-z0-9_\-+/=\s]+")


def _unbase64(data: bytes) -> bytes | None:
    """A whole message in base64 or base64url (Gmail's raw format, which mail connectors pass along), decoded;
    None when it isn't one."""
    s = data.strip()
    if len(s) < 64 or not _BASE64.fullmatch(s):
        return None
    s = re.sub(rb"\s+", b"", s).rstrip(b"=").replace(b"+", b"-").replace(b"/", b"_")
    try:
        out = base64.urlsafe_b64decode(s + b"=" * (-len(s) % 4))
    except ValueError:
        return None
    head = out.lstrip()[:8000]
    return out if re.match(rb"[!-9;-~]+:", head) and _HEADERS.search(head) else None


def message(raw: str | bytes) -> EmailMessage:
    """An email from its raw RFC822 text (base64-encoded too, as Gmail's API gives it), or from just its body
    (HTML or plain text) when that's all there is."""
    data = raw.encode("utf-8") if isinstance(raw, str) else raw
    data = _unbase64(data) or data
    head = data.lstrip()[:8000]
    if re.match(rb"[!-9;-~]+:", head) and _HEADERS.search(head.split(b"\r\n\r\n")[0].split(b"\n\n")[0]):
        return email.message_from_bytes(data.lstrip(), policy=default_policy)
    text = _decode(data)
    msg = EmailMessage()
    is_html = re.search(r"<(?:html|body|table|div|a|p)\b", text, re.I)
    msg.set_content(text, subtype="html" if is_html else "plain")
    return msg


def _split_mbox(data: bytes) -> list[bytes]:
    """The messages in an mbox file: each starts with a "From " line."""
    parts = re.split(rb"(?:^|\r?\n)From [^\n]*\n", data)
    return [re.sub(rb"(?m)^>(>*From )", rb"\1", p) for p in parts if p.strip()]


def _from_bytes(data: bytes) -> list[EmailMessage]:
    if data.startswith(b"From "):
        return [message(p) for p in _split_mbox(data)]
    return [message(data)] if data.strip() else []


MAIL_FILES = (".eml", ".mbox", ".msg", ".html", ".htm", ".txt")


def read(paths: list[str], stdin=None) -> list[EmailMessage]:
    """Emails from files (.eml, .mbox, or a saved body), folders of them (searched all the way down) and "-"
    (stdin: one message or an mbox)."""
    out: list[EmailMessage] = []
    for p in paths:
        if p == "-":
            data = stdin.buffer.read() if hasattr(stdin, "buffer") else stdin.read()
            out += _from_bytes(data.encode("utf-8") if isinstance(data, str) else data)
            continue
        path = Path(p).expanduser()
        if path.is_dir():
            for f in sorted(path.rglob("*")):
                if f.is_file() and f.suffix.lower() in MAIL_FILES:
                    out += _from_bytes(f.read_bytes())
        elif path.is_file():
            out += _from_bytes(path.read_bytes())
        else:
            raise AlertError(f"no such file or folder: {p}")
    return out


def _decode(data: bytes) -> str:
    """Text whose charset nobody named: UTF-8, else Latin-1 (which reads any bytes)."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


# Two or more characters Windows-1252 shows for bytes 0x80-0xFF: how UTF-8 reads when a sender decoded it wrong
_CP1252_HIGH = re.compile("[\x80-\xffŒœŠšŸŽžƒˆ˜–—"
                          "‘-‚“-„†-•…‰‹›€™]{2,}")


def unmangle(text: str) -> str:
    """Text a sender ran through the wrong charset ("â€“" for "–", "Ã©" for "é"), put right: each run that is
    valid UTF-8 once it's Windows-1252 bytes again. Strict UTF-8 rarely fits real text, so that's left alone."""
    def fix(m: re.Match) -> str:
        try:
            return m.group().encode("cp1252").decode("utf-8")
        except UnicodeError:
            return m.group()
    return _CP1252_HIGH.sub(fix, text)


def bodies(msg: EmailMessage) -> tuple[str, str]:
    """(HTML body, plain-text body): the first of each, attachments aside. A part that names no charset is read
    as UTF-8, not ASCII, so its em dashes and accents come through."""
    found = {"text/html": "", "text/plain": ""}
    for part in msg.walk():
        ct = part.get_content_type()
        if part.is_multipart() or ct not in found or found[ct] or part.get_content_disposition() == "attachment":
            continue
        try:
            if part.get_param("charset") is None:
                raise LookupError("no charset")
            found[ct] = part.get_content()
        except (LookupError, ValueError, AttributeError):
            found[ct] = _decode(part.get_payload(decode=True) or b"")
    return unmangle(found["text/html"]), unmangle(found["text/plain"])


# -- Cards: each job in an email, as its link and the lines of text that go with it.

@dataclass
class Card:
    site: str
    link: str
    lines: list[str]


_BLOCK = frozenset({"p", "div", "br", "tr", "td", "th", "li", "ul", "ol", "table", "section", "article", "h1", "h2",
                    "h3", "h4", "h5", "h6"})
_HIDDEN = frozenset({"style", "script", "head", "title"})


class _Lines(HTMLParser):
    """An email's HTML as lines of text, each with the link it's in (if any)."""
    BLOCK = _BLOCK
    HIDDEN = _HIDDEN

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: list[tuple[str, str]] = []
        self.links: list[str] = []
        self.text: list[str] = []
        self.hidden = 0

    def _flush(self):
        text = " ".join("".join(self.text).replace("͏", " ").replace("\xa0", " ").split())
        if text:
            self.lines.append((text, self.links[-1] if self.links else ""))
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden += 1
        elif tag == "a":
            self._flush()
            self.links.append(dict(attrs).get("href") or "")
        elif tag in self.BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.HIDDEN:
            self.hidden = max(0, self.hidden - 1)
        elif tag == "a":
            self._flush()
            if self.links:
                self.links.pop()
        elif tag in self.BLOCK:
            self._flush()

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def html_cards(markup: str) -> list[Card]:
    """Jobs in an email's HTML: a link to a job starts a card; the lines in that link, and the lines without a
    link after it, are the card's (Indeed puts the company and place after the title's link)."""
    parser = _Lines()
    parser.feed(markup)
    parser.close()
    parser._flush()
    cards: list[Card] = []
    current: Card | None = None
    for text, href in parser.lines:
        found = job_link(href) if href else None
        if found:
            if not (current and current.link == found[1]):
                current = Card(found[0], found[1], [])
                cards.append(current)
            current.lines.append(text)
        elif href:
            current = None  # a link somewhere else ends the card
        elif current:
            current.lines.append(text)
    return _unique(cards)


_URL = re.compile(r"https?://[^\s<>\"']+")
_RULE = re.compile(r"^\s*[-=_*]{5,}\s*$")


def text_cards(text: str) -> list[Card]:
    """Jobs in a plain-text email: each job's lines come before its link ("View job: https://..."). They're the
    last paragraph of two lines or more since the link before (a heading or a note about the job aside)."""
    cards: list[Card] = []
    since: list[str] = []
    for line in text.splitlines():
        urls = _URL.findall(line)
        if not urls:
            since.append("" if _RULE.match(line) else line.strip())
            continue
        found = next(((u, f) for u in urls if (f := job_link(u))), None)
        if found:
            url, found = found
            if found[0] == "builtin" and (lines := _builtin_line(line[:line.find(url)], found[1])):
                cards.append(Card(found[0], found[1], lines))
                since = []
                continue
            paragraphs, para = [], []
            for s in [*since, ""]:
                if s:
                    para.append(s)
                elif para:
                    paragraphs.append(para)
                    para = []
            lines = next((p for p in reversed(paragraphs) if len(p) >= 2), paragraphs[-1] if paragraphs else [])
            if lines:
                cards.append(Card(found[0], found[1], lines))
        since = []
    return _unique(cards)


_WORKED_FROM = re.compile(r"(In[ -]Office|Remote|Hybrid|On-?site)\b\s*", re.I)
_PAY_END = re.compile(r"\$\s?[\d,.]+\s*[kK]?(?:\s*(?:-|–|—|to)\s*\$?\s?[\d,.]+\s*[kK]?)?"
                      r"(?:\s*(?:/|per\s+|an?\s+)[a-z]+)?\s*$", re.I)


def _builtin_line(before: str, link: str) -> list[str] | None:
    """A Built In job squashed onto one line of plain text, before its link: "Acme Staff Engineer (Python)
    Remote United States $175,000-$220,000". The title is the link's (/job/<title>/<id>): what comes before it
    is the company, and what follows is where it's worked from, the place and the pay. None when the title
    isn't there."""
    text = re.sub(r"^[\s|]+|[\s\[\]()<|]+$", "", before)
    words = [w for w in urlparse(link).path.split("/")[2].split("-") if w]
    m = re.search(r"\b" + r"[^a-z0-9]+".join(map(re.escape, words)) + r"\b\)?", text, re.I) if words else None
    if not m or not text[:m.start()].strip():
        return None
    lines, rest = [text[:m.start()].strip(), m.group(0)], text[m.end():].strip()
    if how := _WORKED_FROM.match(rest):
        lines.append(how.group(1))
        rest = rest[how.end():]
    pay = _PAY_END.search(rest)
    tail = (rest[:pay.start()], pay.group(0)) if pay else (rest, "")
    return [*lines, *(x.strip() for x in tail if x.strip())]


def _unique(cards: list[Card]) -> list[Card]:
    seen, out = set(), []
    for c in cards:
        c.lines = [x for x in c.lines if x]
        if c.lines and c.link not in seen:
            seen.add(c.link)
            out.append(c)
    return out


# -- What each sender's cards say.

@dataclass
class Alert:
    title: str
    company: str
    location: str = ""
    pay: str = ""
    url: str = ""
    site: str = ""     # the link's site: linkedin, indeed, builtin, jobright, ats (a supported board) or other
    via: str = ""      # where it was found: linkedin-alert, builtin-alert, indeed-alert, jobright-alert, <site>-alert
    remote: bool = False  # the alert's search was for remote jobs only, whatever each card says
    reference: bool = False  # the link is an aggregator's page (Ladders): kept in a note, never as where to apply
    aside: str = ""    # what else the aggregator said (its own pay estimate), kept in that note
    chip: str = ""     # the card's pay line as written ("$150K/yr"): one figure for a year is read from this
    posted: str = ""   # how old the card says the posting is ("3 days ago"), and when it said so
    said_at: datetime | None = None

    def __post_init__(self):
        self.company = linkedin.unrated(self.company)  # Indeed puts the star rating after the name


_PAY = re.compile(r"\$\s?\d")
_PLACE = re.compile(r",\s*[A-Z]{2}\b|\b(?:remote|hybrid|on-?site|united states|usa|anywhere)\b", re.I)
_BUTTON = re.compile(r"^(?:view|apply|see|more|details|easy apply|learn more)\b", re.I)


_NOT_PAY = re.compile(r"\$\s?[\d,.]+\s*(?:[MB]\b|million|billion)", re.I)


def _pay(lines: list[str]) -> str:
    """The card's pay: a line that reads as a salary or a rate ("$150K - $190K", "$75 an hour"), or a short
    line with an amount ("Up to $175,000 a year"), not a sentence that mentions money ("$100M+ in energy
    savings")."""
    return next((x for x in lines[:8] if _PAY.search(x) and not _NOT_PAY.search(x)
                 and (parse_salary(x.replace("/yr", "")) or len(x) <= 60)), "")


def _split_company(line: str, seps=(" · ", " • ", " | ", " - ", " – ")) -> tuple[str, str]:
    """ "Acme - Austin, TX" -> ("Acme", "Austin, TX"): split where what follows reads as a place, else at the
    last separator. ("", "") when there's none."""
    for sep in seps:
        if sep not in line:
            continue
        pieces = line.split(sep)
        for i in range(1, len(pieces)):
            if _PLACE.search(sep.join(pieces[i:])):
                return sep.join(pieces[:i]).strip(), sep.join(pieces[i:]).strip()
        return sep.join(pieces[:-1]).strip(), pieces[-1].strip()
    return "", ""


def parse_linkedin(card: Card) -> Alert | None:
    """LinkedIn: the title, then "Company · Place" (HTML) or the company and the place on lines of their own
    (plain text); pay on a line of its own when listed."""
    title, rest = card.lines[0], card.lines[1:]
    company, place = _split_company(rest[0], (" · ", " • ")) if rest else ("", "")
    if not company and rest:
        company = rest[0]
        place = rest[1] if len(rest) > 1 and _PLACE.search(rest[1]) else ""
    return Alert(title, company, place, _pay(rest).replace("/yr", ""), card.link, card.site)


_WORKPLACE = {"remote": "Remote", "hybrid": "Hybrid", "in office": "", "in-office": "", "on-site": "", "onsite": ""}


def parse_builtin(card: Card) -> Alert | None:
    """Built In: the company, the title, then where it's worked from (Remote, Hybrid, In Office), the place and
    the pay."""
    if len(card.lines) < 2:
        return None
    company, title, rest = card.lines[0], card.lines[1], card.lines[2:]
    how = next((x for x in rest if x.lower() in _WORKPLACE), "")
    place = next((x for x in rest if x != how and not _PAY.search(x) and not _BUTTON.match(x)), "")
    if _WORKPLACE.get(how.lower()) == "Remote":
        place = f"Remote - {place}" if place else "Remote"
    elif _WORKPLACE.get(how.lower()) == "Hybrid" and place:
        place = f"{place} (Hybrid)"
    return Alert(title, company, place, _pay(rest), card.link, card.site)


def parse_jobright(card: Card) -> Alert | None:
    """Jobright: the company, its industry and stage, the match, the title, then chips for the pay, the place and the
    referrals, the age and the Apply button (see jobright.py)."""
    found = jobright.fields(card.lines)
    return Alert(found.title, found.company, found.place, found.pay, card.link, card.site) if found else None


def parse_indeed(card: Card) -> Alert | None:
    """Indeed: the title, then the company and the place on lines of their own (HTML) or as "Company - Place"
    (plain text), then the pay when listed."""
    title, rest = card.lines[0], card.lines[1:]
    if not rest:
        return None
    company, place = _split_company(rest[0], (" - ", " – "))
    if not company:
        company = rest[0]
        place = rest[1] if len(rest) > 1 and len(rest[1]) < 80 and not (_PAY.search(rest[1])
                                                                         or _NOTE.search(rest[1])) else ""
    return Alert(title, company, place, _pay(rest), card.link, card.site)


_NOTE = re.compile(r"\bago\b|just posted|easily apply|urgently hiring|responsive employer|\bnew\b", re.I)


def parse_generic(card: Card) -> Alert | None:
    """Any other sender: the link's text is the title (or the next line, when the link is a button), then
    "Company · Place" or the company and the place on lines of their own."""
    lines = [x for x in card.lines if not _BUTTON.match(x)] or card.lines
    title, rest = lines[0], lines[1:]
    company, place = _split_company(rest[0]) if rest else ("", "")
    if not company and rest:
        company = rest[0] if not _PAY.search(rest[0]) else ""
        place = rest[1] if len(rest) > 1 and _PLACE.search(rest[1]) else ""
    if not company and (board := sources.detect(card.link)):
        company = board[1].partition(".")[0].partition("/")[0]
    if not company:
        return None
    return Alert(title, company, place, _pay(rest), card.link, card.site)


PARSERS = {  # sender's domain -> (via, parser)
    "linkedin.com": ("linkedin-alert", parse_linkedin),
    "builtin.com": ("builtin-alert", parse_builtin),
    "indeed.com": ("indeed-alert", parse_indeed),
    "jobright.ai": ("jobright-alert", parse_jobright),
}
SITE_DOMAIN = {"linkedin": "linkedin.com", "builtin": "builtin.com", "indeed": "indeed.com",
               "jobright": "jobright.ai"}


def sender(msg: EmailMessage) -> str:
    return parseaddr(str(msg.get("From") or ""))[1].lower()


def _parser_for(domain: str, cards: list[Card]):
    """The sender's parser; for an email without one (just a body, or forwarded), the parser of the site most
    of its job links are on."""
    for d, (via, parse) in PARSERS.items():
        if domain == d or domain.endswith("." + d):
            return via, parse
    sites = [c.site for c in cards if c.site in SITE_DOMAIN]
    if not domain and sites:
        return PARSERS[SITE_DOMAIN[max(set(sites), key=sites.count)]]
    name = domain.rsplit(".", 2)[-2] if domain.count(".") >= 1 else ""
    return (f"{name}-alert" if name else "email-alert"), parse_generic


# A LinkedIn alert searching remote jobs only lists each by its country alone ("United States"); its "See all
# jobs" link carries the search: the workplace filter (f_WT=2), or the filters' names after the keywords. "remote"
# typed as a search word reads the same there, and such a search lists jobs in offices too: what it says counts only
# for a card that names no city and no other workplace (unplaced).
_REMOTE_SEARCH = re.compile(r"linkedin\.com/(?:comm/)?jobs/search[^\s\"'<>]*?"
                            r"(?:[?&]f_WT=(?:\d+(?:,|%2C))*2\b|(?:\+|%20)Remote(?=[&\s\"'<>]|$))", re.I)
_IN_OFFICE = re.compile(r"\((?:on-?site|hybrid)\)", re.I)


def remote_search(markup: str, text: str) -> bool:
    return bool(_REMOTE_SEARCH.search(html.unescape(markup + "\n" + text)))


def unplaced(location: str) -> bool:
    """Whether a card's place leaves it to the alert's search to say the job is remote: no place, a country or a
    state alone. A card that names a city, or says (On-site) or (Hybrid), speaks for itself."""
    return not _IN_OFFICE.search(location) and not cities([location])


_MATCH_SUBJECT = re.compile(r"^(?P<title>.+?)\s+@\s+(?P<company>[^@]+?)$")
_VIEW_JOB = re.compile(r"^view job\s*:?\s*(?P<url>https?://\S+)?$", re.I)


def indeed_match(subject: str, markup: str, text: str) -> list[Alert]:
    """The job in an Indeed job-match email (match.indeed.com), the email form of the Indeed app's job
    notifications: one job, "Title @ Company" in the subject, the place on the line after the company's, the
    pay on a "Salary:" line, and a "View job" link. That link is the only one taken: the email's others are
    feedback ("more jobs like this?"), settings and unsubscribe links, which following would act on."""
    m = _MATCH_SUBJECT.match(" ".join(subject.split()))
    if not m:
        return []
    if text:
        lines = [(x.strip(), "") for x in text.splitlines() if x.strip()]
        link = next((v["url"] for x, _ in lines if (v := _VIEW_JOB.match(x)) and v["url"]), "")
    else:
        parser = _Lines()
        parser.feed(markup)
        parser.close()
        parser._flush()
        lines = parser.lines
        link = next((href for x, href in lines if href and _VIEW_JOB.match(x)), "")
    link = html.unescape(link)
    if not (indeed_redirect(link) or (job_link(link) or ("",))[0] == "indeed"):
        return []
    title, company = m["title"], m["company"]
    texts = [x for x, _ in lines]
    at = next((i for i in range(1, len(texts)) if texts[i - 1] == title and texts[i].lower() == company.lower()),
              None)
    after = texts[at + 1] if at is not None and at + 1 < len(texts) else ""
    place = after if len(after) < 80 and not re.match(r"(?:salary|job type|work setting)\b", after, re.I) else ""
    pay = next((x.split(":", 1)[1].strip() for x in texts if re.match(r"salary\s*:", x, re.I)), "")
    url = link if indeed_redirect(link) else clean_link(link)
    return [Alert(title, company, place, pay, url, "indeed")]


def parse(msg: EmailMessage) -> list[Alert]:
    """The jobs in one alert email, with clean links."""
    markup, text = bodies(msg)
    domain = sender(msg).rpartition("@")[2]
    if domain == "match.indeed.com":
        out = indeed_match(str(msg.get("Subject") or ""), markup, text)
        for a in out:
            a.via = "indeed-alert"
        return out
    cards = html_cards(markup) if markup else []
    if not cards and text:
        cards = text_cards(text)
    via, parse_card = _parser_for(domain, cards)
    remote = via == "linkedin-alert" and remote_search(markup, text)
    sent = _sent(msg)
    out = []
    for card in cards:
        a = parse_card(card)
        if a and a.title and a.company and not _BUTTON.match(a.title):
            a.title, a.company, a.via = " ".join(a.title.split()), " ".join(a.company.split()), via
            a.remote = remote and unplaced(a.location)
            a.chip = next((x for x in card.lines[1:8] if pagecard.card_pay(x)), "")
            a.posted = next((w.strip() for x in card.lines[1:] for w in x.split("·") if pagecard.is_age(w.strip())), "")
            a.said_at = sent
            out.append(a)
    return out


def _sent(msg: EmailMessage) -> datetime | None:
    """When the email was sent, by its Date header; None without one that reads (an age in it can't be dated then)."""
    try:
        when = parsedate_to_datetime(str(msg.get("Date") or ""))
    except (TypeError, ValueError, IndexError):
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


# -- robots.txt: may jobwatch read this page?

def robots_rules(text: str, agent: str = "jobwatch") -> list[tuple[bool, str]]:
    """The (allow, path pattern) rules robots.txt gives a crawler: the group naming jobwatch if there is one,
    else the group for every crawler (User-agent: *)."""
    groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
    current, agents_line = None, False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        name, sep, value = line.partition(":")
        if not sep:
            continue
        name, value = name.strip().lower(), value.strip()
        if name == "user-agent":
            if not (current and agents_line):
                current = ([], [])
                groups.append(current)
            current[0].append(value.lower())
            agents_line = True
            continue
        agents_line = False
        if name in ("allow", "disallow") and current is not None:
            current[1].append((name == "allow", value))
    mine = [r for agents, rules in groups if agent in agents for r in rules]
    return mine or [r for agents, rules in groups if "*" in agents for r in rules]


def _matches(pattern: str, path: str) -> bool:
    end = pattern.endswith("$")
    rx = "".join(".*" if c == "*" else re.escape(c) for c in pattern.rstrip("$"))
    return re.match(rx + ("$" if end else ""), path) is not None


def robots_allows(rules: list[tuple[bool, str]], url: str) -> bool:
    """Whether the rules allow a link: the longest matching pattern decides, Allow on a tie (RFC 9309)."""
    p = urlparse(url)
    path = (p.path or "/") + (f"?{p.query}" if p.query else "")
    best: tuple[int, bool] | None = None
    for allow, pattern in rules:
        if pattern and _matches(pattern, path) and (best is None or len(pattern) > best[0]
                                                    or (len(pattern) == best[0] and allow)):
            best = (len(pattern), allow)
    return best is None or best[1]


class Robots:
    """Each site's robots.txt, read once. No robots.txt (404) allows everything; one that can't be read (an
    error, a refusal) allows nothing."""

    def __init__(self, page=None):
        self.page = page
        self.sites: dict[str, list[tuple[bool, str]] | None] = {}

    def allowed(self, url: str) -> bool:
        p = urlparse(url)
        site = f"{p.scheme}://{p.netloc}"
        if site not in self.sites:
            try:
                self.sites[site] = robots_rules((self.page or sources.get_text)(f"{site}/robots.txt") or "")
            except sources.NotFound:
                self.sites[site] = []
            except sources.SourceError:
                self.sites[site] = None
        rules = self.sites[site]
        return rules is not None and robots_allows(rules, url)


# -- A job site's page: its JobPosting data (schema.org), which most job pages carry for search engines.

job_posting_data = sources.job_posting_data

UNREAD_SITES = sources.UNREAD_SITES


def _past(stamp) -> bool:
    """Whether an ISO date or time (a JobPosting's validThrough) is behind us; a date alone ends at its day's end."""
    text = str(stamp or "").strip().replace("Z", "+00:00")
    try:
        when = datetime.fromisoformat(text)
    except ValueError:
        return False
    if len(text) <= 10:
        when += timedelta(days=1)
    return (when if when.tzinfo else when.replace(tzinfo=UTC)) < datetime.now(UTC)


def page_open(job: Job, page=None, robots: Robots | None = None) -> bool | None:
    """Whether a job site's page (Built In's, say) still shows the posting: False when the page is gone (404/410),
    or its JobPosting data has ended (validThrough is past: Built In's removed pages keep their data and say when
    it was removed there). None when the site's robots.txt doesn't allow reading it, it's LinkedIn's or Indeed's,
    or the page says nothing either way: a page with no JobPosting data isn't taken as closed, since many careers
    sites never had any. Raises SourceError when the page can't be read now."""
    host = urlparse(job.url).netloc.lower()
    if not job.url or any(host == s or host.endswith(f".{s}") for s in UNREAD_SITES):
        return None
    if not (robots or Robots(page)).allowed(job.url):
        return None
    try:
        text = (page or sources.get_text)(job.url)
    except sources.NotFound:
        return False
    data = job_posting_data(text)
    return None if data is None else not _past(data.get("validThrough"))


def _place(loc) -> str:
    address = (loc or {}).get("address") if isinstance(loc, dict) else None
    if isinstance(address, str):
        return address
    if not isinstance(address, dict):
        return ""
    return ", ".join(str(address[k]) for k in ("addressLocality", "addressRegion", "addressCountry")
                     if isinstance(address.get(k), str) and address[k])


def _fill(job: Job, data: dict):
    """Fill a job tracked from an email with what the page's JobPosting data says."""
    job.description = html_to_text(str(data.get("description") or "")) or job.description
    org = data.get("hiringOrganization")
    if not job.company_name and isinstance(org, dict) and org.get("name"):
        job.company_name = str(org["name"])
    if not job.locations:
        places = data.get("jobLocation")
        job.locations = split_locations(*(_place(p) for p in (places if isinstance(places, list) else [places])))
    if str(data.get("jobLocationType", "")).upper() == "TELECOMMUTE":
        job.remote = True
    pay = data.get("baseSalary")
    value = pay.get("value") if isinstance(pay, dict) else None
    per = pay_period(value.get("unitText")) if isinstance(value, dict) else None
    if job.salary_min is None and per:  # YEAR, or a rate (HOUR, MONTH) as the year's pay
        low, high = value.get("minValue"), value.get("maxValue") or value.get("minValue")
        if isinstance(low, (int, float)) and isinstance(high, (int, float)):
            job.set_pay(annual(low, per), annual(high, per), str(pay.get("currency") or "USD"), per)
    if job.salary_min is None and (found := parse_pay(job.description)):
        job.set_pay(*found[:2], "USD", found[2], read="text")
    try:
        posted = datetime.fromisoformat(str(data.get("datePosted", ""))[:10])
        job.posted = posted.replace(tzinfo=UTC)
    except ValueError:
        pass


def _board_links(page: str) -> list[str]:
    """Links on a page to one posting on a supported board."""
    found: list[str] = []
    for url in _URL.findall(html.unescape(page).replace("\\/", "/")):
        url = clean_link(url.rstrip(").,;"))
        if _ats_posting(url) and url not in found:
            found.append(url)
    return found


# -- Taking them in.

@dataclass
class Found:
    alert: Alert
    job: Job | None = None
    how: str = ""          # board (on the company's own board), posting (read from its link), page (the job
                           # site's page), email (what the email said)
    result: str = ""       # new, or known (already tracked), or duplicate (twice in these emails)
    reason: str | None = None  # why the filters leave it out of the digest; None: it passes
    notes: list[str] = field(default_factory=list)  # links not read (robots.txt), errors
    same: dupes.Match | None = None  # a new job that's (maybe) the same opening as one acted on
    repost: str | None = None  # a new job that's the live posting of a tracked job whose posting closed: its key

    @property
    def key(self) -> str:
        return self.job.key if self.job else ""


@dataclass
class Intake:
    emails: int = 0
    found: list[Found] = field(default_factory=list)
    empty: list[str] = field(default_factory=list)  # subjects of emails with no jobs found in them
    dry_run: bool = False

    def count(self, **match) -> int:
        return sum(all(getattr(f, k) == v for k, v in match.items()) for f in self.found)


# "Principal Engineer (Remote)", "Staff Engineer - Remote": not "Remote Sensing Engineer"
_REMOTE_TITLE = re.compile(r"\([^)]*\bremote\b[^)]*\)|[-–|,]\s*remote\s*$", re.I)


def email_job(a: Alert) -> Job:
    """A job from what the alert says, tracked like one added by hand."""
    job = Job(source=MANUAL, company=_slug(a.company), id=_slug(a.title), title=a.title,
              url="" if a.reference else a.url,
              company_name=a.company, locations=split_locations(a.location) if a.location else [])
    if a.remote or _says_remote(a):
        job.remote = True
    if found := parse_pay(a.pay):
        job.set_pay(*found[:2], "USD", found[2])
    if job.salary_min is None and not a.reference and (found := pagecard.card_pay(a.chip or a.pay)):
        job.set_pay(*found[:2], "USD", found[2])
        job.pay_from_card = job.salary_min is not None
    if a.said_at and not a.reference and (posted := pagecard.posted_ago(a.posted, a.said_at)):
        job.posted, job.posted_approx = posted, True
    return job


def _says_remote(a: Alert) -> bool:
    """Whether the job's own card says it is remote, in its place or its title (not only the alert's search)."""
    return bool(re.search(r"\bremote\b", a.location, re.I) or _REMOTE_TITLE.search(a.title))


def _takes_remote(known: Job, a: Alert) -> bool:
    """Whether an alert saying a job is remote may add that to the job as jobwatch has it. Not to one added by hand
    or from an alert that is set as not remote (by its posting, or by you), which a later alert never overrides; and
    on the word of a remote search alone, the card saying nothing, not to one that names a city: the fuller entry
    wins."""
    if known.remote or (known.source == MANUAL and known.remote is False):
        return False
    return _says_remote(a) or not cities(known.locations)


class _Tracked:
    """What the store already has, to tell a job seen before: by link, or by company and title."""

    def __init__(self, store: Store):
        self.links: dict[str, str] = {}
        self.names: dict[str, list[tuple[str, str]]] = {}
        self.labels: dict[str, str] = {}  # each of those names, as the job spells its company
        self.store = store
        self.added: dict[str, Job] = {}  # the jobs taken in since; the rest are read from the store when asked for
        self.closed: set[str] = set()  # the keys of the jobs whose posting is marked closed
        for job, rec in store.iter_jobs(include_closed=True):  # indexed one at a time: never all held (postings' text)
            self.index(job)
            if rec.get("alert_url"):  # the link it came in by, kept when its link became the company's posting
                self.links.setdefault(clean_link(rec["alert_url"]), job.key)
            if rec.get("closed"):
                self.closed.add(job.key)

    def get(self, key: str) -> Job | None:
        """The tracked job with this key (read from the store unless it came in since)."""
        return self.added.get(key) or self.store.job(key)

    def add(self, job: Job):
        self.added[job.key] = job
        self.index(job)

    def index(self, job: Job):
        if job.url:
            self.links.setdefault(clean_link(job.url), job.key)
        for name in {job.display_company, job.company}:
            bare = linkedin._bare(name.replace("-", " "))
            self.names.setdefault(bare, []).extend((t, job.key) for t in job.titles)
            self.labels.setdefault(bare, name.replace("-", " "))

    def _titled(self, bare: str, title: str) -> list[str]:
        # The same words, or the same once punctuation and seniority's spelling are set aside ("Sr." and "Senior")
        key = dupes.title_key(title)
        return [k for t, k in self.names.get(bare, [])
                if linkedin.same_words(t, title) or (key[0] and dupes.title_key(t) == key)]

    def match(self, company: str, title: str, url: str = "", longer: bool = False) -> str | None:
        """The tracked job at this company with this title. longer: a company whose name is another's with more
        words ("Initech United", "Initech") counts as the same, for a list that spells companies its own way."""
        if url and (key := self.links.get(clean_link(url))):
            return key
        same = self._titled(linkedin._bare(company), title)
        if not same and longer:
            for bare, label in self.labels.items():
                if dupes.company_extends(label, company):
                    same += self._titled(bare, title)
        # One whose posting is open before one marked closed: a job posted again is tracked beside the old one
        return next((k for k in same if k not in self.closed), same[0] if same else None)


LOOKUP_AGAIN = timedelta(days=7)  # a company looked up under its name with no board found isn't looked up sooner


class _Resolver:
    """Finds each alert's job where the application goes, reading as little as it can: robots.txt first for
    any job site's page, each company's boards looked for once.

    `lookups`: how many companies may be looked up under their name (sources.probe, dozens of requests each) this
    run; None for no limit. A company past it is `deferred`: no board is said for it, and it isn't kept as looked
    for. `remember`: keep what a look-up finds (a board, or that there is none) with the company's suggestion
    (suggest.py), so the next run doesn't look again: a board found is used from then on, and none found holds for
    LOOKUP_AGAIN."""

    def __init__(self, boards, page=None, store: Store | None = None, lookups: int | None = None,
                 remember: bool = False, now: datetime | None = None):
        self.boards = boards
        self.page = page
        self.robots = Robots(page)
        self.store, self.lookups, self.remember = store, lookups, remember
        self.found_boards: dict[str, list[tuple[str, str, str]]] = {}
        # The boards already known for companies that aren't watched, whose slug the name may not give away
        # ("initechusa"), by company id: first the board one of the company's jobs added by hand or from an alert
        # links to (a posting's own link is the surest), then the one suggest.py found for it
        self.known: dict[str, str] = {}
        self.guessed: set[str] = set()     # companies whose board is a guess from the name: no job of theirs is on it
        self.none_found: set[str] = set()  # looked up under the name lately, and no board found: not looked up again
        self.deferred: set[str] = set()    # not looked up this run: past `lookups`
        self.looked_up: set[str] = set()   # looked up under the name this run
        self.reposts = repostsites.sites(store) if store else set()  # job sites posing as companies: no board
        for job in store.manual_jobs() if store else []:
            for entry in suggest.posted_on(job):
                self.known.setdefault(linkedin._bare(job.display_company), entry)
        # The board an application form went to (the extension saw it): the surest sign of a slug no name gives away
        for job, link in store.form_links() if store else []:
            if (on := sources.detect(link)) and not self.watched(job.display_company):
                self.known.setdefault(linkedin._bare(job.display_company), f"{on[0]}:{on[1]}")
        lately = (now or datetime.now(UTC)) - LOOKUP_AGAIN
        for u in store.unwatched(dismissed=True) if store else []:
            if u["entry"] and u["company"] not in self.known:
                self.known[u["company"]] = u["entry"]
                if u["found_by"] != "posting":
                    self.guessed.add(u["company"])
            elif u["entry"] == "" and u["found_at"] and datetime.fromisoformat(u["found_at"]) > lately:
                self.none_found.add(u["company"])

    def watched(self, company: str) -> list[tuple[str, str, str]]:
        """The company's boards on the watchlist (source, board, company)."""
        return [(b.source, b.board, company) for b in self.boards
                if linkedin.same_company(b.name or b.board, company) or linkedin.same_company(b.board, company)]

    def company_boards(self, company: str) -> list[tuple[str, str, str]]:
        """The company's boards: watched ones under its name, else the one already found for it, else the ones
        found by looking (once a run, and not for a company looked up lately with none found)."""
        key = linkedin._bare(company)
        if key not in self.found_boards:
            hits = self.watched(company)
            source, _, board = self.known.get(key, "").partition(":")
            if not hits and repostsites.listed(company, self.reposts):
                pass  # a job site reposting others' jobs: no board of its own to look for
            elif not hits and source in sources.SOURCES and board:
                hits = [(source, board, company)]
            elif not hits and key and key not in self.none_found:
                if self.lookups is not None and self.lookups <= 0:
                    self.deferred.add(key)
                    return []
                if self.lookups is not None:
                    self.lookups -= 1
                for name in linkedin.company_names(company):
                    hits = [(s, b, company) for s, b, _ in sources.probe(name, None, self.page)]
                    if hits:
                        break
                self.looked_up.add(key)
                self.guessed.add(key)
                if self.remember and self.store:
                    self.store.set_board_lookup(key, linkedin.unrated(company),
                                                f"{hits[0][0]}:{hits[0][1]}" if hits else "")
            self.found_boards[key] = hits
        return self.found_boards[key]

    def looked(self, company: str) -> list[tuple[str, str, str]] | None:
        """The company's boards found this run, or None if they weren't looked for."""
        return self.found_boards.get(linkedin._bare(company))

    def on_board(self, title: str, company: str, location: str, description: str = "",
                 strict: bool = False) -> Job | None:
        """The job on the company's board (see linkedin.on_board), or None. `strict`: a board only guessed from the
        company's name (no job of theirs is known to be on it, and a guessed name can be another company's) counts
        only for a title of GUESS_TITLE_WORDS words or more ("Software Engineer" is on anybody's board) found there
        word for word."""
        boards = self.company_boards(company)
        if not boards or (strict and self.refused(company, title)):
            return None
        p = linkedin.Posting(id="", title=title, company=company, location=location, description=description)
        job = linkedin.on_board(p, boards, None, self.page)
        if job and strict and self.refused(company, title, job):
            return None
        if job and sources.SOURCES[job.source].search:  # a searched board names only its tenant ("acme")
            job.company_name = company
        return job

    def refused(self, company: str, title: str, found: Job | None = None) -> str:
        """Why a strict on_board turns down a title (or the posting `found` for it) on a board only guessed from the
        company's name: "short title", "not word for word", or "" when it doesn't."""
        if linkedin._bare(company) not in self.guessed or self.watched(company):
            return ""
        if len(dupes.title_key(title)[0].split()) < suggest.GUESS_TITLE_WORDS:
            return "short title"
        return "not word for word" if found and linkedin.title_tier(found.title, title) != 0 else ""

    def resolve(self, f: Found):
        a, job = f.alert, f.job
        if a.site == "ats":
            try:
                if posted := sources.posting(a.url):
                    f.job, f.how = posted, "posting"
                    posted.company_name = posted.company_name or a.company
                    return
            except sources.SourceError as e:
                f.notes.append(f"couldn't read {a.url}: {e}")
        elif a.site == "linkedin":  # never read: linkedin.com's robots.txt disallows every page
            f.notes.append("linkedin.com's robots.txt doesn't allow reading the posting: the email's details "
                           "are used")
        elif a.url and any((h := urlparse(a.url).netloc.lower()) == u or h.endswith(f".{u}") for u in UNREAD_SITES):
            f.notes.append(f"{urlparse(a.url).netloc} is never read: the job's details as given are used")
        elif a.url:
            if self.robots.allowed(a.url):
                self._read_page(f)
            else:
                f.notes.append(f"{urlparse(a.url).netloc}'s robots.txt doesn't allow reading {a.url}: the email's "
                               "details are used")
        if f.how == "posting":
            return
        try:
            found = self.on_board(a.title, a.company, a.location, job.description)
        except sources.SourceError as e:
            found = None
            f.notes.append(f"looking for {a.company}'s board: {e}")
        if found:
            f.job, f.how = found, "board"

    def _read_page(self, f: Found):
        try:
            page = (self.page or sources.get_text)(f.alert.url)
        except sources.SourceError as e:
            f.notes.append(f"couldn't read {f.alert.url}: {e}")
            return
        links = _board_links(page)
        if len(links) == 1:  # the page links to the company's own posting: read it from there
            try:
                posted = sources.posting(links[0])
                if posted and linkedin.same_title(posted.title, f.alert.title):
                    f.job, f.how = posted, "posting"
                    posted.company_name = posted.company_name or f.alert.company
                    return
            except sources.SourceError as e:
                f.notes.append(f"couldn't read {links[0]}: {e}")
        if data := job_posting_data(page):
            _fill(f.job, data)
            f.how = "page"


def _unsaid(job: Job, filters) -> bool:
    """The job fails the filters only on its place or its pay, and the email gave neither."""
    r = rejection(job, filters)
    return bool(r) and ((r[0] == "place" and not job.locations and not job.remote) or
                        (r[0] == "pay" and job.salary_min is None))


def intake(cfg, store: Store, messages: list[EmailMessage], follow: bool = True, dry_run: bool = False,
           page=None, redirect=None) -> Intake:
    """Track the jobs in these alert emails (see the module's docstring). follow=False reads no links: each job
    is kept as the email has it. dry_run: nothing is recorded, the result says what would be. An Indeed company
    alert's links are redirects with no job id: they're resolved (redirect, default resolve_redirect) to the
    posting's link, which keys the job; with follow=False, or when that fails, the job is skipped."""
    result = Intake(emails=len(messages), dry_run=dry_run)
    taker = Taker(cfg, store, result, follow=follow, dry_run=dry_run, page=page, redirect=redirect)
    for msg in messages:
        alerts = parse(msg)
        if not alerts:
            result.empty.append(str(msg.get("Subject") or "(no subject)"))
        for a in alerts:
            taker.take(a)
    return result


class Taker:
    """Takes jobs in one at a time, as intake does for an email's: a job already tracked is left alone (it's
    "known"), a new one is looked for where the application goes and tracked. every=True follows every new job,
    not only the ones that pass the filters: for a list of jobs the person was shown (see joblist.py), where the
    filters decide what the digest shows, not what's tracked."""

    def __init__(self, cfg, store: Store, result: Intake, follow: bool = True, dry_run: bool = False, page=None,
                 redirect=None, every: bool = False):
        self.cfg, self.store, self.result = cfg, store, result
        self.follow, self.dry_run, self.redirect, self.every = follow, dry_run, redirect, every
        self.tracked = _Tracked(store)
        self.acted = dupes.Index(store)
        self.resolver = _Resolver(cfg.boards, page, store)
        self.seen: dict[str, Found] = {}

    def take(self, a: Alert) -> Found | None:
        cfg, store, tracked, dry_run = self.cfg, self.store, self.tracked, self.dry_run
        f = Found(a, email_job(a), how="email")
        self.result.found.append(f)
        if indeed_redirect(a.url):
            if reason := _unredirect(f, (self.redirect or resolve_redirect) if self.follow else None):
                if reason == NOT_A_POSTING:  # not a job after all
                    self.result.found.pop()
                    return None
                f.result, f.reason = "skipped", reason
                return f
        same = f"{linkedin._bare(a.company)}|{' '.join(sorted(linkedin._words(a.title)))}"
        if twin := (a.url and self.seen.get(a.url)) or self.seen.get(same):  # a job in two alerts (LinkedIn, Indeed)
            f.job, f.how, f.result, f.reason = twin.job, twin.how, "duplicate", twin.reason
            if not dry_run:
                store.saw(f.job.key, a.via, a.url)  # nothing when the twin wasn't tracked
            return f
        if a.url:  # a job with no link is told by its company and title alone
            self.seen[a.url] = f
        self.seen[same] = f
        known = tracked.match(a.company, a.title, a.url)
        if not known:
            f.reason = reject_reason(f.job, cfg.filters_for(f.job))
            # Only jobs worth a look are followed (the rest stay as emailed), and jobs that fail only on what
            # the email didn't say: MyGreenhouse's name no place or pay, and the posting does
            if self.follow and (self.every or f.reason is None or _unsaid(f.job, cfg.filters_for(f.job))):
                self._follow(f)
            # The same job, already tracked from its board (or from another alert, under another name)
            known = (f.job.key if store.has(f.job.key) else None) or (
                f.how in ("board", "posting") and tracked.match(f.job.display_company, f.job.title, f.job.url))
        if known and known in tracked.closed:
            known = self._posted_again(f, known)
        if known:
            emailed = f.job
            f.result, f.job = "known", tracked.get(known) or store.find(known)[0]
            # A job tracked from an earlier email (or found from one on its company's board), which this one says
            # is remote (its card says so, or its alert searched only remote jobs)
            if emailed.remote and _takes_remote(f.job, a):
                f.job.remote = True
                if not dry_run:
                    store.update(f.job)
            if not dry_run:
                store.saw(f.job.key, a.via, a.url)  # one more place it was seen
                self._fill_gaps(f.job, a)
                f.job = store.find(f.job.key)[0]
            f.reason = reject_reason(f.job, cfg.filters_for(f.job))
            return f
        f.result = "new"
        f.same = self.acted.match(f.job)
        if not dry_run:
            _record(store, f)
            # A company whose board isn't watched: a suggestion to watch it (see suggest.py)
            suggest.record(store, cfg.boards, f.job, self.resolver.looked(f.alert.company))
        tracked.add(f.job)
        return f

    def _fill_gaps(self, job: Job, a: Alert):
        """A pay or an age this card carries, kept on the job already tracked where it has none: only when the card's
        link is that job's own, so another posting of the same title never lends its pay."""
        card = email_job(a)
        if card.salary_min is None and not card.posted:
            return
        links = {clean_link(u) for u in (job.url, self.store.find(job.key)[1].get("alert_url")) if u}
        if not a.url or clean_link(a.url) not in links:
            return
        pay = (card.salary_min, card.salary_max, card.pay_per) if card.salary_min is not None else None
        where = LABELS.get(a.via, "job site's list") if a.via.endswith("-list") else \
            f"{LABELS.get(a.via, 'a')} job alert"
        self.store.fill_card_facts(job.key, pay, card.posted, f"the {where}")

    def _follow(self, f: Found):
        emailed = f.job
        self.resolver.resolve(f)  # can find it on a watched board, with filters of its own
        # The board's job lists the country alone; that the alert's search was for remote jobs is lost
        # with the email's job, and the job then fails a place filter
        if f.job is not emailed and emailed.remote and _takes_remote(f.job, f.alert):
            f.job.remote = True
        f.reason = reject_reason(f.job, self.cfg.filters_for(f.job))

    def _posted_again(self, f: Found, old: str) -> str | None:
        """The alert's job matches `old`, a tracked job whose posting is marked closed. The alert proves nothing
        about that (the job site may list a posting for days after the company took it down), so the company's own
        board is asked (the email's job stays as tracked when it can't be, or isn't told apart there). Found there
        under `old`'s own key, it's open: reopened. Under another key not tracked yet, the company took the posting
        down and posted it again: the key to count the job as, None for a new job that says it was posted again
        (f.repost). Under another key already tracked, that one."""
        if f.how == "email" and self.follow:
            self._follow(f)
        if f.how not in ("board", "posting"):
            return old
        if f.job.key == old:
            if not self.dry_run:
                self.store.set_closed(old, False)
            self.tracked.closed.discard(old)
            return old
        if self.store.has(f.job.key):
            return f.job.key
        f.repost = old
        return None


NOT_A_POSTING = "the Indeed redirect doesn't lead to a posting"  # a footer link (settings, legal), not a job


def _unredirect(f: Found, resolve) -> str | None:
    """Point the job at the posting its Indeed redirect leads to (the job's id is in that link, never in the
    redirect, whose token differs in every email). Why it can't be, if it can't."""
    if resolve is None:
        return "an Indeed redirect link, not followed (--no-follow)"
    try:
        link = job_link(resolve(f.alert.url))
    except sources.SourceError as e:
        return f"couldn't follow the Indeed redirect: {e}"
    if not link or link[0] != "indeed" or indeed_redirect(link[1]):
        return NOT_A_POSTING
    f.alert.url = f.job.url = link[1]
    return None


def reference_note(f: Found) -> str:
    """The note on a job an aggregator (Ladders) listed: its page is only a reference, and where to apply is the
    company's own site, never the aggregator's (its Apply4Me is a paid service that applies for the person)."""
    a = f.alert
    label = LABELS.get(a.via, a.via.removesuffix("-alert"))
    where = "the company's own board posting (this job's link)" if f.how in ("board", "posting") else \
        "the company's own site (its posting wasn't found on a board yet)"
    return (f"Listed on a {label}" + (f": {a.url}" if a.url else "") + f" (a reference only). Apply on {where}, "
            "never through the aggregator." + (f" {a.aside}" if a.aside else ""))


def reposted_note(store: Store, f: Found) -> str:
    """The note on a job that's a closed job's live posting: the company took the old one down and posted it
    again under a new id, which is why a closed job and an open one share a title."""
    old, rec = store.find(f.repost)
    closed = f" (closed {day})" if (day := local_day(rec.get("closed"))) else ""
    link = f" {old.url}" if old.url else ""
    posted = f", posted {f.job.posted.date().isoformat()}" if f.job.posted else ""
    return f"Posted again: {f.repost}{closed}{link} had this title, its posting taken down; this one is live{posted}."


def _record(store: Store, f: Found):
    store.keep(f.job, came=f.alert.via, url=f.alert.url)
    store.set_via(f.job.key, f.alert.via)
    if f.how in ("board", "posting") and f.job.source != MANUAL:  # and it was read on the company's board
        store.saw(f.job.key, "board", url=board_link(f.job))
    if f.same and f.same.strong:
        store.set_duplicate(f.job.key, f.same.other.key)
    if f.repost:
        store.add_note(f.job.key, reposted_note(store, f))
    if f.alert.reference:
        store.add_note(f.job.key, reference_note(f))
    elif f.how in ("board", "posting") and f.alert.url and f.alert.url != f.job.url:
        label = LABELS.get(f.alert.via, f.alert.via.removesuffix("-alert"))
        what = "" if f.alert.via.endswith("-list") else " job alert"
        store.add_note(f.job.key, f"From a {label}{what}: {f.alert.url}")
        store.set_alert_url(f.job.key, f.alert.url)


BACKFILL_CAP = 25  # jobs looked for per run: each costs a few requests, and the rest wait for the next run
BACKFILL_EVERY = timedelta(days=1)  # a job not found isn't looked for again sooner


BACKFILL_LOOKUPS = 5  # companies with no known board looked up under their name per run: dozens of requests each


@dataclass
class Backfill:
    tried: int = 0
    filled: list[Job] = field(default_factory=list)  # the jobs, as found on the company's board
    keys: list[str] = field(default_factory=list)    # the tracked jobs filled in (theirs keep their keys)
    new_board: int = 0  # of those, the ones on a board that isn't watched (a suggestion to watch it)
    waiting: int = 0  # text-less jobs not tried: looked for lately, or past the cap
    agency: int = 0   # an agency's listing that doesn't name its client: no board is the client's, none looked for
    dry_run: bool = False
    vias: set[str] = field(default_factory=set)  # where the filled-in jobs came from (linkedin-alert, indeed-list...)


def kept_match(store: Store, boards: list[tuple[str, str, str]], job: Job) -> tuple[str, Job | None]:
    """The job among those kept from its company's watched boards, asking no board: (how it went, the posting).
    listed: the one open posting with the title (see linkedin.on_board's rules), in a place that agrees; ambiguous:
    two that can't be told apart; elsewhere: the title in another place; closed: the title only on closed ones; not
    listed: no posting kept there has the title (a searched board keeps only the watchlist's titles)."""
    title = job.listed_title
    rows = store.board_rows([(s, b) for s, b, _ in boards],
                            title_ok=lambda _s, _c, t: linkedin.title_tier(t, title) is not None)
    for j, _ in rows:
        j.retitle("")  # compared as its board posts it, whatever title the person gave it
    live = {j.key: (linkedin.title_tier(j.title, title), j) for j, rec in rows if not rec.get("closed")}
    if not live:
        return ("closed" if rows else "not listed"), None
    pick = linkedin._pick(live, ", ".join(job.locations), title)
    if not pick:
        return "ambiguous", None
    return ("listed", pick) if linkedin.places_agree(job.locations, pick.locations) else ("elsewhere", None)


def unresolvable(job: Job) -> bool:
    """A recruiter's or staffing agency's listing: its own name, not its client's (filters.unnamed_client, or an
    agency's name suggest.py knows). Its client's board is unknown, and the agency's isn't where the job is."""
    return (unnamed_client(job) or suggest.agency_named(job.display_company)
            or repostsites.listed(job.display_company))


def backfill(cfg, store: Store, page=None, limit: int = BACKFILL_CAP, dry_run: bool = False,
             every: timedelta = BACKFILL_EVERY, lookups: int = BACKFILL_LOOKUPS) -> Backfill:
    """Look again for the open jobs that came in from alert emails or lists with no posting text on their company's
    own board, before the browser extension reads them from LinkedIn or Indeed (see autoread.candidates): a watched
    board, the one already found for the company, or one looked up under its name (up to `lookups` companies a run;
    what's found, or that nothing is, is kept, and a company with none isn't looked up again for LOOKUP_AGAIN).
    Each one found, the one posting there with the same title (linkedin.on_board: two is none) in a place that
    doesn't contradict the alert's, gets its posting's text, pay, places and link, keeping its key, status and notes
    (fill_from_board); a board that isn't watched becomes a suggestion to watch it, with the job on it (suggest.py:
    auto_watch decides whether it joins the watchlist). An agency's listing that doesn't name its client is left
    alone (unresolvable). Up to `limit` jobs a run, none looked for within `every`; a job whose company was past
    `lookups` waits for the next run. dry_run: nothing is recorded."""
    result = Backfill(dry_run=dry_run)
    resolver = _Resolver(cfg.boards, page, store, lookups=lookups, remember=not dry_run)
    now = datetime.now(UTC)

    def fill(job: Job, rec: dict, found: Job):
        result.filled.append(found)
        result.keys.append(job.key)
        result.vias.add(rec.get("via") or "")
        watched = bool(resolver.watched(job.display_company))
        result.new_board += not watched
        if not dry_run:
            fill_from_board(store, job, found)
            if not watched and (filled := store.job(job.key)):
                suggest.record(store, cfg.boards, filled)  # its board, with a job of theirs on it: a suggestion

    asked = 0
    for job, rec in store.textless_alert_jobs():
        if unresolvable(job):
            result.agency += 1
            continue
        # A watched board's jobs are kept: the one with the title is found there at once, every run, asking nothing
        if (watched := resolver.watched(job.display_company)) and \
                (kept := kept_match(store, watched, job)[1]) and kept.description.strip():
            fill(job, rec, kept)
            if not dry_run:
                store.set_backfill_tried(job.key)
            continue
        if (rec["tried_at"] and now - datetime.fromisoformat(rec["tried_at"]) < every) or result.tried >= limit:
            result.waiting += 1
            continue
        try:
            found = resolver.on_board(job.listed_title, job.display_company, ", ".join(job.locations), strict=True)
        except sources.SourceError:
            found = None
        if not found and linkedin._bare(job.display_company) in resolver.deferred:
            result.waiting += 1  # its company wasn't looked up: next run
            continue
        result.tried += 1
        if found and not linkedin.places_agree(job.locations, found.locations):
            found = None  # the same title somewhere else: another opening, or nobody can tell
        if not found and watched and asked < boardmatch.ASKS and not dry_run:
            # the rules found none or two on a watched board (titles are worded differently on each site): a model
            # picks the same opening from the postings kept from that board, when it is sure (boardmatch.py)
            asked += 1
            found = boardmatch.match(cfg, store, watched, job)
        if not dry_run:
            store.set_backfill_tried(job.key)
        if found:
            fill(job, rec, found)
    return result


def backfill_line(r: Backfill) -> str:
    """The Activity line for what the backfill filled in: "Matched 3 LinkedIn/Indeed jobs to the company's own board
    (1 found a new board)"."""
    what = "LinkedIn/Indeed job" if r.vias and all(v.startswith(("linkedin", "indeed")) for v in r.vias) else \
        "alert job"
    n = len(r.filled)
    return (f"Matched {n} {what}{'s' * (n != 1)} to the company's own board"
            + (f" ({r.new_board} found a new board)" if r.new_board else ""))


def fill_from_board(store: Store, job: Job, found: Job):
    """Give a job tracked from an alert or list its posting as found on the company's board: the board's link,
    text, pay and places. The job keeps its key, status and notes."""
    if job.url and clean_link(job.url) != clean_link(found.url):
        store.add_note(job.key, f"Posting found on the company's board; the alert's link was {job.url}")
        store.set_alert_url(job.key, job.url)
    store.set_url(job.key, board_link(found))
    store.set_description(job.key, found.description, found)
    if found.source != MANUAL:
        store.saw(job.key, "board", url=board_link(found), source=found.source)


def board_link(job: Job) -> str:
    """A link to a board's posting that jobwatch can read again (to see it's still up): its own link, unless
    that's the company's careers page embedding a Greenhouse board ("acme.com/careers?gh_jid=123"), which names
    no board; then the board's hosted page for it."""
    if job.source == "greenhouse" and not sources.detect(job.url):
        return f"https://job-boards.greenhouse.io/{job.company}/jobs/{job.id}"
    return job.url


def backfill_summary(r: Backfill) -> str:
    """What the backfill did, in a line or two."""
    out = (f"{'Dry run: nothing recorded. ' if r.dry_run else ''}Looked for {r.tried} job(s) with no posting text "
           f"on their companies' boards: {len(r.filled)} {'would be ' if r.dry_run else ''}filled in")
    out += f", {r.waiting} waiting for a later run." if r.waiting else "."
    return "\n".join([out, *(f"  {j.display_company}: {j.title}  ({j.url})" for j in r.filled)])


HOW = {"board": "found on the company's board", "posting": "read from the posting's link",
       "page": "read from the job site's page", "email": "from the email"}


def summary(r: Intake, every: bool = False) -> str:
    """What came in: counts, then a line per new job that passes the filters (every new job with every=True)."""
    new = [f for f in r.found if f.result == "new"]
    passing = [f for f in new if f.reason is None]
    head = (f"{'Dry run: nothing recorded. ' if r.dry_run else ''}Read {r.emails} email(s): {len(r.found)} job(s), "
            f"{r.count(result='known')} already tracked, {r.count(result='duplicate')} repeated, {len(new)} new.")
    hows = ", ".join(f"{sum(f.how == h for f in new)} {HOW[h]}" for h in HOW if any(f.how == h for f in new))
    out = [head]
    if skipped := [f for f in r.found if f.result == "skipped"]:
        out.append(f"Skipped {len(skipped)}: " + "; ".join(sorted({f.reason for f in skipped})) + ".")
    if new:
        out.append(f"New: {hows}. {len(passing)} pass your filters" + (" and are in the digest." if not r.dry_run
                                                                       else "."))
    for f in (new if every else passing):
        j = f.job
        mark = "" if f.reason is None else f"  [filtered: {f.reason}]"
        out.append(f"  {j.key}  {j.display_company}: {j.title}  ({HOW[f.how]}; via {f.alert.via}){mark}")
        if f.same:
            out.append(f"    {f.same.line}")
        if f.repost:
            out.append(f"    posted again: its closed {f.repost} was taken down and posted under this id")
    # The new ones the filters leave out, named: once they're tracked, a second run can't list them
    if left := [] if every else [f for f in new if f.reason is not None]:
        out.append("Left out by your filters: " + "; ".join(
            f"{f.job.display_company}: {f.job.title} ({f.reason})" for f in left[:10])
            + (f"; and {len(left) - 10} more (--all lists them)" if len(left) > 10 else ""))
    if r.empty:
        out.append(f"No jobs found in {len(r.empty)} email(s): " + "; ".join(r.empty[:5])
                   + (" ..." if len(r.empty) > 5 else ""))
    return "\n".join(out)


def to_dict(r: Intake) -> dict:
    return {
        "dry_run": r.dry_run, "emails": r.emails, "jobs": len(r.found),
        "known": r.count(result="known"), "repeated": r.count(result="duplicate"), "new": r.count(result="new"),
        "skipped": r.count(result="skipped"),
        "new_passing_filters": sum(f.result == "new" and f.reason is None for f in r.found),
        "found": [{"key": f.key, "result": f.result, "how": f.how, "via": f.alert.via, "company": f.alert.company,
                   "title": f.alert.title, "location": f.alert.location, "pay": f.alert.pay, "link": f.alert.url,
                   "tracked_link": f.job.url if f.job else "", "filtered": f.reason, "notes": f.notes,
                   "duplicate_of": f.same.to_dict() if f.same else None, "posted_again": f.repost}
                  for f in r.found],
        "no_jobs_in": r.empty,
    }


# -- Optional: read alert emails straight from a mailbox over IMAP (alerts.imap in the watchlist).

def imap_password(settings) -> str:
    """The mailbox password, from the environment variable named in password_env or the macOS keychain item named
    in keychain. Never stored, printed or logged by jobwatch."""
    if settings.password_env and os.environ.get(settings.password_env):
        return os.environ[settings.password_env]
    if settings.keychain:
        try:
            r = subprocess.run(["security", "find-generic-password", "-s", settings.keychain, "-a", settings.user,
                                "-w"], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            r = None
        if r is not None and r.returncode == 0 and r.stdout.strip():
            return r.stdout.rstrip("\n")
        raise AlertError(f"no password in the keychain item {settings.keychain!r} for {settings.user}: add one "
                         f"with `security add-generic-password -s {settings.keychain} -a {settings.user} -w`")
    raise AlertError(f"set the environment variable {settings.password_env} to the mailbox's password (an app "
                     "password, for Gmail), or name a keychain item in alerts.imap.keychain")


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def imap_messages(settings, today: date | None = None, connect=None) -> list[EmailMessage]:
    """The alert emails from the last `days` days in the folder, from the configured senders. Messages are fetched
    with BODY.PEEK and nothing is moved or deleted. With mark_read, each one fetched is then flagged \\Seen, so the
    alerts jobwatch took don't sit unread; otherwise the folder is opened read-only. The search is by date, not by
    unread, so a message marked read is still read again on the next run within `days`."""
    day = (today or date.today()) - timedelta(days=settings.days)
    since = f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year}"
    password = imap_password(settings)
    try:
        conn = (connect or imaplib.IMAP4_SSL)(settings.host, settings.port, ssl_context=ssl.create_default_context())
    except (OSError, imaplib.IMAP4.error) as e:
        raise AlertError(f"couldn't reach {settings.host}:{settings.port}: {e}") from None
    try:
        try:
            conn.login(settings.user, password)
        except imaplib.IMAP4.error:
            raise AlertError(f"{settings.host} didn't accept the login for {settings.user}") from None
        status, _ = conn.select(f'"{settings.folder}"', readonly=not settings.mark_read)
        if status != "OK":
            raise AlertError(f"no folder {settings.folder!r} on {settings.host}")
        ids: list[bytes] = []
        for who in settings.senders:
            status, data = conn.search(None, "SINCE", since, "FROM", f'"{who}"')
            ids += [i for i in (data[0] or b"").split() if i not in ids] if status == "OK" else []
        out = []
        for i in ids:
            status, data = conn.fetch(i, "(BODY.PEEK[])")
            raw = next((part[1] for part in data or [] if isinstance(part, tuple)), None)
            if status == "OK" and raw:
                out.append(message(raw))
                if settings.mark_read:
                    conn.store(i, "+FLAGS", "\\Seen")
        return out
    finally:
        try:
            conn.logout()
        except (OSError, imaplib.IMAP4.error):
            pass
