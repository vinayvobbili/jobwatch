"""Why a board's read failed, in plain words, and what jobwatch does about it.

A failed read is classified into a kind (classify): not found, slow, busy, a server error, blocked, unreadable...
Activity and Settings say it in plain words (plain, status) and keep the raw error for the details. A board whose
own address says "not found" (or that blocks jobwatch) check after check is dead, not unlucky: it is paused (see
should_pause), skipped from then on and asked again gently once a week (see retry_due), until it answers or the
person resumes or removes it. A slow or erroring board is never paused: it shows how often it failed lately
(history_note). The counts live in the store (Store.board_checks); the rules and the words live here."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from .config import UNKNOWN_SOURCE

# A board that fails the same hard way (not found, blocked) in PAUSE_CHECKS checks in a row, over at least PAUSE_FOR,
# is paused: a bad network morning or one flaky night doesn't get that far, a board that no longer exists does.
PAUSE_KINDS = ("not_found", "blocked")
PAUSE_CHECKS = 3
PAUSE_FOR = timedelta(days=2)
RETRY_PAUSED = timedelta(days=7)  # a paused board is asked again this often, in case the company is back
HISTORY = 5  # how many recent checks "slow 2 of last 5 checks" looks at

# kind -> (label, what it means). {code} is the HTTP status in the error, when it names one.
KINDS: dict[str, tuple[str, str]] = {
    "not_found": ("Not found{code}", "this board no longer exists at that address"),
    "slow": ("Slow", "timed out"),
    "busy": ("Busy{code}", "the site asked jobwatch to slow down"),
    "server": ("Server error{code}", "the site had a problem on its side"),
    "blocked": ("Blocked{code}", "the site refuses to be read by programs"),
    "bot_check": ("Blocked by the site's bot check", "jobwatch asks again once a week"),
    "unreadable": ("Unreadable", "the site's job list is malformed"),
    "unavailable": ("Unavailable", "the site is down for maintenance or sent a different page"),
    "network": ("No connection", "jobwatch couldn't reach the site"),
    "invalid": ("Wrong address", "the board's name isn't in the form this source expects"),
    "unsupported": ("Unknown source", "this version of jobwatch can't read it: update jobwatch or remove the board"),
    "error": ("Failed", ""),
}
# Failures that come and go: counted and retried, never a reason to pause or to give up on the board.
TRANSIENT = ("slow", "busy", "server", "network", "unavailable")

_CHALLENGE = re.compile(r"bot challenge|prove they are human|captcha", re.I)
_BLOCKED_WHY = (
    (_CHALLENGE,
     "the site asks visitors to prove they are human, so jobwatch can't read its job list"),
    (re.compile(r"robots\.txt|asks robots", re.I), "the site's robots.txt asks programs not to read this"),
    (re.compile(r"HTTP 40[13]\b"), "the site refuses jobwatch"))
_RULES = (
    ("unsupported", re.compile(re.escape(UNKNOWN_SOURCE), re.I)),
    ("not_found", re.compile(r"HTTP 4(04|10)\b")),
    ("bot_check", re.compile(r"HTTP 429\b.*bot check", re.I)),  # an error kept as text (sources.BotChecked)
    ("blocked", re.compile(r"HTTP 40[13]\b|bot challenge|prove they are human|robots\.txt|asks robots", re.I)),
    ("busy", re.compile(r"HTTP 429\b|too many requests", re.I)),
    ("server", re.compile(r"HTTP 5\d\d\b")),
    ("slow", re.compile(r"timed out|timeout", re.I)),
    ("unreadable", re.compile(r"mismatched tag|not well-formed|isn't readable|can't unzip|a web page came back|"
                              r"Expecting value|Expecting property|Unterminated string|Extra data|"
                              r"not a valid sitemap|couldn't read the .* (careers )?page|no jobs found", re.I)),
    ("unavailable", re.compile(r"redirected to the site's home page|the page (is titled|says)|maintenance", re.I)),
    ("network", re.compile(r"Name or service not known|nodename nor servname|Connection (refused|reset)|"
                           r"Network is unreachable|No route to host|RemoteDisconnected|temporary failure in name|"
                           r"Errno|SSL|urlopen error", re.I)),
    ("invalid", re.compile(r"\bboard (looks like|is a|is [\w ]+, like)|not a valid host|isn't a web address", re.I)))


def classify(error: object) -> str:
    """The kind of a failure, from the error that was raised (its `kind`, when a source set one) or, failing that,
    from its message (an error kept as text). "error" when nothing says more."""
    kind = getattr(error, "kind", "")
    if kind in KINDS:
        return kind
    text = str(error)
    return next((k for k, rule in _RULES if rule.search(text)), "error")


def _code(raw: str) -> str:
    found = re.search(r"HTTP (\d{3})", raw or "")
    return f" ({found.group(1)})" if found else ""


def label(kind: str, raw: str = "") -> str:
    """The kind in a word or two, with the HTTP status when the error names one: "Not found (404)", "Slow"."""
    return KINDS.get(kind, KINDS["error"])[0].format(code=_code(raw))


def meaning(kind: str, raw: str = "") -> str:
    """What the kind means for this board, in a plain sentence without a final stop ("this board no longer exists at
    that address"). A blocked board says how it is blocked; an error with no kind of its own gives its message."""
    if kind == "blocked":
        return next((why for rule, why in _BLOCKED_WHY if rule.search(raw or "")), KINDS["blocked"][1])
    if kind == "error":
        return re.sub(r"^https?://\S+?: ", "", raw or "").strip() or "it didn't work, for a reason jobwatch can't name"
    return KINDS.get(kind, KINDS["error"])[1]


def plain(kind: str, raw: str = "") -> str:
    """One line for Activity and Settings: "Not found (404): this board no longer exists at that address"."""
    return f"{label(kind, raw)}: {meaning(kind, raw)}"


def challenged(kind: str, raw: str = "") -> bool:
    """Whether the board is blocked by a bot check a person can pass in a browser window (challenge.solve), rather
    than refused outright (HTTP 403, robots.txt)."""
    return kind == "blocked" and bool(_CHALLENGE.search(raw or ""))


def should_pause(c: dict, now: datetime) -> bool:
    """Whether a board with these counts (Store.board_checks) is dead enough to pause: not paused already, and
    PAUSE_CHECKS checks in a row failed with a kind in PAUSE_KINDS, over at least PAUSE_FOR. A bot check
    (sources.BotChecked) pauses at once: asking again soon only digs the hole deeper."""
    if c and not c.get("paused_at") and c.get("fail_kind") == "bot_check":
        return True
    return bool(c and not c.get("paused_at") and c.get("fail_kind") in PAUSE_KINDS
                and c.get("fail_streak", 0) >= PAUSE_CHECKS and c.get("fail_since")
                and now - datetime.fromisoformat(c["fail_since"]) >= PAUSE_FOR)


def retry_due(c: dict, now: datetime) -> bool:
    """Whether a paused board is due its gentle weekly retry: RETRY_PAUSED since it was paused or last retried."""
    last = (c or {}).get("retried_at") or (c or {}).get("paused_at")
    return bool(last and now - datetime.fromisoformat(last) >= RETRY_PAUSED)


def history_note(c: dict) -> str:
    """How often a board has failed lately, for one that fails now and then: "slow 2 of last 5 checks". Empty for a
    board that never failed lately, or whose failures are all of kinds that don't come and go."""
    recent = (c or {}).get("history", [])[-HISTORY:]
    counts = {k: recent.count(k) for k in TRANSIENT if k in recent}
    if not counts:
        return ""
    kind = max(counts, key=counts.get)
    return f"{label(kind).split(' (')[0].lower()} {counts[kind]} of last {len(recent)} checks"


def attention(boards, checks: dict[str, dict]) -> list[dict]:
    """The status of every board (config.Board) that needs a look, failing ones first, then the paused ones."""
    found = [s for b in boards if (s := status(b.entry, b.name or b.board, checks.get(b.entry)))]
    return sorted(found, key=lambda s: (s["state"] == "paused", s["since"] or ""))


def status(entry: str, name: str, c: dict) -> dict | None:
    """What to show for one board: None when it has nothing to say, else {entry, name, state (paused or failing),
    kind, label, plain, raw, since, streak, history, next_try (ISO: a paused board's weekly retry), challenge (a bot
    check a person can pass: see challenged), clearance_lost (ISO: when a check passed before stopped letting
    jobwatch in)}. A board that failed once and answers again shows nothing, and neither does one that was slow or
    erroring for a single check: that is the weather. A board that is gone, blocked or unreadable is shown from the
    first check."""
    if not c or not (c.get("paused_at") or c.get("fail_kind")):
        return None
    if not c.get("paused_at") and c["fail_kind"] in TRANSIENT and c.get("fail_streak", 0) < 2:
        return None
    kind = c.get("paused_kind") or c.get("fail_kind") or "error"
    raw = c.get("fail_raw", "")
    paused = bool(c.get("paused_at"))
    return {"entry": entry, "name": name, "state": "paused" if paused else "failing", "kind": kind,
            "label": label(kind, raw), "plain": plain(kind, raw), "raw": raw,
            "since": c.get("paused_at") if paused else c.get("fail_since"), "streak": c.get("fail_streak", 0),
            "history": history_note(c), "challenge": challenged(kind, raw),
            "clearance_lost": c.get("clearance_lost") if challenged(kind, raw) else None,
            "next_try": (datetime.fromisoformat(c.get("retried_at") or c["paused_at"]) + RETRY_PAUSED).isoformat()
            if paused else None}
