"""The watchlist file: which company boards to check, and what counts as a match."""

from __future__ import annotations

import functools
import io
import json
import os
import re
import shutil
import threading
from dataclasses import asdict, dataclass, field, replace
from datetime import date, time, timedelta
from pathlib import Path
from string import Formatter
from urllib.parse import urlsplit

import yaml
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import DoubleQuotedScalarString, LiteralScalarString
from ruamel.yaml.util import load_yaml_guess_indent

from . import GUIDE, degrees, dupes, titlematch
from .filters import Filters, staffing_source
from .instant import Notify
from .instant import parse as _notify
from .prepset import Prepare
from .prepset import parse as _prepare
from .score import Provider, check_prompts
from .sources import SOURCES, entry_key

DEFAULT_PATHS = (Path("jobwatch.yaml"), Path.home() / ".config" / "jobwatch" / "config.yaml")
DEFAULT_STATE = Path.home() / ".local" / "share" / "jobwatch" / "state.db"
DEFAULT_CACHE = Path(os.environ.get("JOBWATCH_CACHE", Path.home() / ".cache" / "jobwatch"))


class ConfigError(ValueError):
    pass


# A watchlist without `state:` reads the default database. One being created anywhere but the usual place, when that
# database already holds data, is another search (a test page, a second watchlist): it gets a database of its own,
# written into the file, rather than reading and writing that data without a word. `jobwatch init --share-data` says
# to share it.
OWN_DATA_COMMENT = ("This watchlist's own database and cache, beside it: the default database already held another "
                    "watchlist's data.\nDelete these lines to share that one.")


def own_databases(path: Path) -> tuple[Path, Path]:
    """The state and cache of a watchlist that keeps its own: a folder beside it, named after it."""
    folder = path.parent / f"{path.stem}-data"
    return folder / "state.db", folder / "cache"


def gets_own_data(path: Path) -> bool:
    """Whether the watchlist about to be created at path gets its own database: there's no file there yet, it isn't
    ~/.config/jobwatch/config.yaml (where a run without -c creates one) and the default database exists."""
    path = Path(path).expanduser()
    return (not path.is_file() and DEFAULT_STATE.is_file()
            and path.resolve() != DEFAULT_PATHS[1].expanduser().resolve())


def new_state(path: Path) -> Path:
    """The database of the watchlist that doesn't exist yet, as it will be once created."""
    return own_databases(Path(path).expanduser())[0] if gets_own_data(path) else DEFAULT_STATE


def _own_settings(path: Path) -> dict[str, str]:
    """The state: and cache: values written into such a watchlist, relative to it. $JOBWATCH_CACHE, when set, still
    says where the cache goes."""
    state, cache = (p.relative_to(path.parent).as_posix() for p in own_databases(path))
    return {"state": state} if os.environ.get("JOBWATCH_CACHE") else {"state": state, "cache": cache}


def example(path: Path, share_data: bool = False) -> str:
    """What `jobwatch init` writes at path: EXAMPLE, with the state: and cache: lines of the file it replaces, or
    those of a database of its own (see gets_own_data). share_data: neither, so it reads the default database."""
    if share_data:
        return EXAMPLE
    if path.is_file():  # --force starts the settings over, not the history
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if re.match(r"(state|cache)\s*:", line)]
        comment = "Where this watchlist's data was before `jobwatch init --force`."
    elif gets_own_data(path):
        lines = [f"{k}: {json.dumps(v)}" for k, v in _own_settings(path).items()]
        comment = OWN_DATA_COMMENT
    else:
        return EXAMPLE
    if not lines:
        return EXAMPLE
    return EXAMPLE.rstrip("\n") + "\n\n" + "".join(f"# {c}\n" for c in comment.splitlines()) + "\n".join(lines) + "\n"


MAX_PAGES = 5000  # the most search pages of one Avature portal a board may ask to read
# The most search_words one board may have: each is a search of its own, up to sources.SEARCH_CAP results a check.
MAX_SEARCH_WORDS = 10


@dataclass(frozen=True)
class Board:
    source: str
    board: str
    name: str = ""
    # The company's own careers site, for a board whose hosted job pages may be offline (see sources.Hosted): its
    # jobs link there then. Not part of what makes two entries the same board.
    careers: str = field(default="", compare=False)
    # Filter settings for this board's jobs only, as written under the entry's filters: (a college's adjunct
    # openings: other titles, hourly pay); each replaces the watchlist's own. Config.filters_for has them merged.
    filters: dict = field(default_factory=dict, compare=False)
    # An Avature portal lists its results a few at a time: how many search pages of it are read at most (0: the
    # default, sources.AVATURE_PAGES). A list that stops at the limit is said not to be the whole board.
    max_pages: int = field(default=0, compare=False)
    # Words the board's own search is asked for too, besides what the filters ask for (filters.board_reads): for a
    # board with more roles than one read returns. Only for a source with a search (Source.word_search).
    search_words: tuple[str, ...] = field(default=(), compare=False)
    # Read the board by its search_words alone, never asking for the whole board or the filters' title words: for a
    # giant board whose roles you want only under a few words (filters.board_reads).
    words_only: bool = field(default=False, compare=False)

    @property
    def label(self) -> str:
        return self.name or self.board

    @property
    def entry(self) -> str:
        return f"{self.source}:{self.board}"


ALERT_SENDERS = ("jobalerts-noreply@linkedin.com", "builtin.com", "jobalert.indeed.com", "match.indeed.com",
                 "noreply@jobright.ai")


@dataclass(frozen=True)
class Imap:
    """Where `jobwatch alerts --imap` reads job-alert emails (alerts.imap in the watchlist; off unless set).
    The password is never in the watchlist: it comes from the environment variable named by password_env, or
    from the macOS keychain item named by keychain (`security find-generic-password -s <keychain> -a <user>`)."""
    host: str
    user: str
    port: int = 993
    folder: str = "INBOX"
    password_env: str = ""
    keychain: str = ""
    senders: tuple[str, ...] = ALERT_SENDERS  # FROM searches: an address or a domain
    days: int = 3                             # emails from the last N days
    every: timedelta | None = None            # the page reads it this often too, between checks; None: only with them
    mark_read: bool = False                   # mark the alert emails it read as read (off: the folder is read-only)


MAIL_LEAST = timedelta(minutes=15)  # alerts.imap.every's floor: alerts come a few times a day, not by the minute


def _mail_every(raw, path: Path) -> timedelta | None:
    """alerts.imap.every: "2h", "90m"; unset, 0 or off: the mailbox is read with each check for new jobs only."""
    if raw is None or raw is False or str(raw).strip().lower() in _OFF:
        return None
    every = duration(raw) if not isinstance(raw, bool) else None
    if every is None:
        raise ConfigError(f"{path}: alerts.imap.every looks like 2h or 90m (or off), got {raw!r}")
    if every and every < MAIL_LEAST:
        raise ConfigError(f"{path}: alerts.imap.every must be at least 15m, got {raw!r}")
    return every or None


def _imap(raw, path: Path) -> Imap | None:
    if not raw:
        return None
    if not isinstance(raw, dict) or not raw.get("host") or not raw.get("user"):
        raise ConfigError(f"{path}: alerts.imap needs host and user (and password_env or keychain)")
    if "password" in raw:
        raise ConfigError(f"{path}: alerts.imap doesn't take a password: put it in an environment variable "
                          "(password_env) or the macOS keychain (keychain), and remove it from the file")
    unknown = set(raw) - set(Imap.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown alerts.imap setting(s): {', '.join(sorted(unknown))}")
    if not (raw.get("password_env") or raw.get("keychain")):
        raise ConfigError(f"{path}: alerts.imap needs password_env (an environment variable's name) or keychain "
                          "(a macOS keychain item's name) for the password")
    senders = raw.get("senders") or ALERT_SENDERS
    try:
        return Imap(host=str(raw["host"]), user=str(raw["user"]), port=int(raw.get("port", 993)),
                    folder=str(raw.get("folder", "INBOX")), password_env=str(raw.get("password_env", "")),
                    keychain=str(raw.get("keychain", "")),
                    senders=tuple(str(s) for s in ([senders] if isinstance(senders, str) else senders)),
                    days=int(raw.get("days", 3)), every=_mail_every(raw.get("every"), path),
                    mark_read=raw.get("mark_read") is True)
    except (TypeError, ValueError) as e:
        raise ConfigError(f"{path}: alerts.imap: {e}") from None


def _section(raw, name: str, cls, path: Path, example: str) -> dict:
    """A mapping of settings (pay, chat...): checked for names `cls` doesn't have. A setting left empty is unset."""
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: {name} looks like {example}, got {raw!r}")
    unknown = set(raw) - set(cls.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown {name} setting(s): {', '.join(sorted(unknown))}")
    return {k: v for k, v in raw.items() if v is not None and v != ""}


def _whole(raw, name: str, path: Path, zero: str) -> int:
    """A setting that's a whole number, 0 or more; `zero` says what 0 means."""
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        raise ConfigError(f"{path}: {name} must be a whole number, 0 or more ({zero}), got {raw!r}")
    return raw


CREDIT_DAILY_USD = 3.0   # a dated Claude entry (scoring.fallback) spends at most this a day...
CREDIT_TOTAL_USD = 90.0  # ...and this in all, unless scoring.credit says otherwise
CREDIT_MONTHLY_USD = 90.0  # a monthly entry spends at most this a cycle, unless scoring.credit says otherwise


def _dollars(raw, name: str, path: Path) -> float:
    """A spending cap in dollars: a number above 0."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw <= 0:
        raise ConfigError(f"{path}: {name} is a number of dollars above 0, got {raw!r}")
    return float(raw)


def _between(raw, name: str, path: Path, low: float, high: float | None = None, means: str = "",
             whole: bool = True):
    """A number from low to high (no top without high); `means` says what it is."""
    kinds = int if whole else (int, float)
    if isinstance(raw, bool) or not isinstance(raw, kinds) or raw < low or (high is not None and raw > high):
        span = f"from {low} to {high}" if high is not None else f"{low} or more"
        raise ConfigError(f"{path}: {name} must be a {'whole ' if whole else ''}number {span}"
                          f"{f' ({means})' if means else ''}, got {raw!r}")
    return raw


@dataclass(frozen=True)
class Pay:
    """pay in the watchlist: what a job's level pays at its company, from Levels.fyi (see levels.py). Off unless
    levels is true; off, nothing is ever asked of Levels.fyi."""
    levels: bool = False
    years: int | None = None   # your years of experience: a title without a seniority word gets the level they fit
    region: str = ""           # a Levels.fyi location slug (as in its links), for remote jobs and those near you
    ask_over: float = 10       # percent over the level's median base to ask for: room to meet in the middle
    round: int = 5000          # the ask is rounded up to this (0: not rounded)
    today: int = 15            # Today's jobs (most relevant first) whose pay is looked up
    # Your own numbers, for the prep sheet (annual base, in the posting's currency; 0: not set). The floor is
    # private: it is shown on your own sheet and never put in anything sent to Claude (see prep.py). The target is
    # a BASE (a year): the Comps pay part scores a job's base against it. The total a year (base + bonus + equity)
    # is only shown beside it; target_total, when set, says how that total compares (shown, never scored).
    target: int = 0            # the base you'd like to be offered (the low end when target_max is set)
    target_max: int = 0        # the top of a target range (0: a single target); `target: 180000-210000` sets both
    target_total: int = 0      # the total a year (base + bonus + equity) you'd like; a range works the same way
    target_total_max: int = 0
    floor: int = 0             # the least you'd accept


def _target(raw, path: Path, name: str = "pay.target") -> tuple[int, int]:
    """pay.target as (low, high): a whole number, or a range written 180000-210000 or 180K-210K; (n, 0) for one."""
    if isinstance(raw, str):
        parts = [p.strip().lower().replace(",", "").replace("$", "") for p in re.split(r"\s*[-–—]\s*|\s+to\s+", raw)]
        try:
            n = [int(float(p[:-1]) * 1000) if p.endswith("k") else int(p) for p in parts]
        except ValueError:
            n = []
        if len(n) == 2 and 0 < n[0] <= n[1]:
            return n[0], n[1]
        raise ConfigError(f"{path}: {name} must be a whole number or a range like 180000-210000 "
                          f"(low first), got {raw!r}")
    return _whole(raw, name, path, "0 leaves it unset"), 0


def _pay(raw, path: Path) -> Pay:
    raw = _section(raw, "pay", Pay, path, "{levels: true, years: 10}")
    if not isinstance(raw.get("levels", False), bool):
        raise ConfigError(f"{path}: pay.levels must be true or false, got {raw['levels']!r}")
    try:
        years = None if raw.get("years") is None else int(raw["years"])
    except (TypeError, ValueError):
        raise ConfigError(f"{path}: pay.years must be a number of years, got {raw['years']!r}") from None
    target, top = _target(raw.get("target", Pay.target), path)
    if "target_max" in raw:
        top = _whole(raw["target_max"], "pay.target_max", path, "0 means a single target")
    if top and top < target:
        raise ConfigError(f"{path}: pay.target_max ({top}) is below pay.target ({target}): the range goes low to high")
    total, total_top = _target(raw.get("target_total", Pay.target_total), path, "pay.target_total")
    if "target_total_max" in raw:
        total_top = _whole(raw["target_total_max"], "pay.target_total_max", path, "0 means a single target")
    if total_top and total_top < total:
        raise ConfigError(f"{path}: pay.target_total_max ({total_top}) is below pay.target_total ({total}): "
                          "the range goes low to high")
    return Pay(levels=raw.get("levels", False), years=years, region=str(raw.get("region") or "").strip(),
               ask_over=_between(raw.get("ask_over", Pay.ask_over), "pay.ask_over", path, 0, 100,
                                 "percent over the level's median base", whole=False),
               round=_whole(raw.get("round", Pay.round), "pay.round", path, "0 doesn't round"),
               today=_whole(raw.get("today", Pay.today), "pay.today", path, "0 looks up none of Today's"),
               target=target, target_max=top if top != target else 0,
               target_total=total, target_total_max=total_top if total_top != total else 0,
               floor=_whole(raw.get("floor", Pay.floor), "pay.floor", path, "0 leaves it unset"))


BACKENDS = ("claude", "local", "agy")  # Anthropic's API, the on-device model (Apple Silicon), or Google's agy CLI
CHAT_BACKENDS = ("claude", "local")  # what the assistant can run on (agy only scores)
# What the fit scorer reads about you (scoring.context, see scorecontext.py): the resume alone, the resume and your
# profile's confirmed facts, or those and a sanitized digest of your stories.
SCORE_CONTEXTS = ("resume", "resume_facts", "resume_facts_stories")


_UNTIL = re.compile(r"\s+until\s+(\S+)\s*$")
_MONTHLY = re.compile(r"\s+monthly\s+(\S+)\s*$")  # matched once the " until DATE" is off


def split_until(entry: str) -> tuple[str, str]:
    """A scoring.fallback entry without its " until YYYY-MM-DD" end, and that date as written ("" when none)."""
    m = _UNTIL.search(entry)
    return (entry[:m.start()].strip(), m[1]) if m else (entry.strip(), "")


def split_monthly(entry: str) -> tuple[str, str]:
    """A scoring.fallback entry without its " monthly DAY" (and any " until DATE"), and that day as written ("" when
    none): an API credit that renews on that day of each month."""
    bare = split_until(entry)[0]
    m = _MONTHLY.search(bare)
    return (bare[:m.start()].strip(), m[1]) if m else (bare, "")


def renews_day(entry: str) -> int | None:
    """The day of the month a monthly entry's credit renews on, or None. config.load refuses a day that isn't one."""
    day = split_monthly(entry)[1]
    return int(day) if day.isdigit() and 1 <= int(day) <= 31 else None


def is_credit_entry(entry: str) -> bool:
    """A scoring.fallback entry that spends an API credit: it ends on a day (until) or renews on one (monthly)."""
    return bool(split_until(entry)[1] or split_monthly(entry)[1])


def entry_until(entry: str) -> date | None:
    """The day a dated scoring.fallback entry (claude:claude-sonnet-5-5 until 2026-12-20) ends, or None. A date that
    isn't one is None too: config.load refuses such an entry, so no entry in a loaded Config has one."""
    try:
        return date.fromisoformat(split_until(entry)[1])
    except ValueError:
        return None


def fallback_entry(entry: str) -> tuple[str, str]:
    """A scoring.fallback entry's (backend, model): "agy" is ("agy", ""), "agy:gemini-3.8-flash-medium" names the
    model, so one backend can be tried again with another model (its own quota) before the next backend. A credit
    entry's " until DATE" and " monthly DAY" are left out (see entry_until, renews_day)."""
    backend, _, model = split_monthly(entry)[0].partition(":")
    return backend.strip(), model.strip()


def credit_entry(entry: str, where: str = "scoring.fallback") -> str:
    """A credit entry (claude:<model> until YYYY-MM-DD, or claude:<model> monthly DAY, with or without an until)
    checked and written out the one way; ConfigError otherwise. Only Claude's API takes either (a promotional
    credit), and it needs its model, to price its calls."""
    until, monthly = split_until(entry)[1], split_monthly(entry)[1]
    backend, model = fallback_entry(entry)
    if monthly and renews_day(entry) is None:
        raise ConfigError(f"{where} entry {entry!r}: monthly takes the day of the month the credit renews, 1 to 31, "
                          "as 'claude:claude-sonnet-5-5 monthly 15'")
    if (until or not monthly) and (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", until) or entry_until(entry) is None):
        raise ConfigError(f"{where} entry {entry!r}: the end is a date, as 'claude:claude-sonnet-5-5 until 2026-12-20'")
    if backend != "claude" or not model:
        word = "a 'monthly' day" if monthly else "an 'until' date"
        raise ConfigError(f"{where} entry {entry!r}: only Claude's API takes {word}, and it needs its model "
                          "(claude:claude-sonnet-5-5 until 2026-12-20, or claude:claude-sonnet-5-5 monthly 15)")
    days = [f"monthly {renews_day(entry)}" if monthly else "", f"until {until}" if until else ""]
    return " ".join([f"claude:{model}", *filter(None, days)])


CHAT_PLACEHOLDERS = ("today", "context")  # what chat.prompt must keep: today's date, and the data it reads


@dataclass(frozen=True)
class Chat:
    """chat in the watchlist: the assistant's model and how long it goes on (see chat.py)."""
    backend: str = ""          # claude or local; unset: scoring.backend's (load fills it in)
    claude_model: str = "claude-sonnet-5-5"  # quick, conversational replies; fit scores keep their own model
    essay_model: str = ""      # written answers (form essays, prep answer outlines) by Claude; unset: claude_model's
    local_model: str = ""      # chat.local_model: read and ignored (the local model server runs whichever model it has)
    max_tokens: int = 1500     # the longest reply
    max_turns: int = 24        # the most recent messages of a conversation sent with each question
    prompt: str = ""           # the edited system prompt; unset: chat.SYSTEM
    keychain: str = ""         # macOS keychain item with the Anthropic API key; unset: scoring.keychain's
    key_command: str = ""      # a command that prints the key, in place of the keychain; unset: scoring.key_command's

    @property
    def model(self) -> str:
        return self.claude_model if self.backend == "claude" else self.local_model


def _template(text: str, name: str, fields: tuple[str, ...], path: Path) -> str:
    """An edited prompt filled in with str.format: it must keep each of `fields`, and only those."""
    try:
        found = {f for _, f, _, _ in Formatter().parse(text) if f is not None}
    except ValueError as e:
        raise ConfigError(f"{path}: {name}: {e} (write a literal brace as {{{{ or }}}})") from None
    braces = ", ".join("{" + f + "}" for f in fields)
    if missing := [f for f in fields if f not in found]:
        raise ConfigError(f"{path}: {name} must keep {', '.join('{' + f + '}' for f in missing)}: the data goes "
                          "there")
    if unknown := sorted(found - set(fields)):
        raise ConfigError(f"{path}: {name} has unknown placeholder(s) {', '.join('{' + f + '}' for f in unknown)} "
                          f"(it takes {braces}; write a literal brace as {{{{ or }}}})")
    try:
        text.format(**{f: "" for f in fields})
    except (ValueError, KeyError, IndexError) as e:
        raise ConfigError(f"{path}: {name}: {e}") from None
    return text


def _chat(raw, backend: str, path: Path, keychain: str = "", key_command: str = "") -> Chat:
    raw = _section(raw, "chat", Chat, path, "{backend: local, max_tokens: 1500}")
    chosen = str(raw.get("backend") or (backend if backend in CHAT_BACKENDS else "local"))
    if chosen not in CHAT_BACKENDS:
        raise ConfigError(f"{path}: chat.backend must be one of {', '.join(CHAT_BACKENDS)} (or left out for "
                          f"scoring.backend's), got {chosen!r}")
    prompt = raw.get("prompt") or ""
    if not isinstance(prompt, str):
        raise ConfigError(f"{path}: chat.prompt is the assistant's instructions, as text, got {prompt!r:.80}")
    return Chat(backend=chosen, claude_model=str(raw.get("claude_model", Chat.claude_model)).strip(),
                essay_model=str(raw.get("essay_model") or "").strip(),
                local_model=str(raw.get("local_model", Chat.local_model)).strip(),
                max_tokens=_between(raw.get("max_tokens", Chat.max_tokens), "chat.max_tokens", path, 1, 64000,
                                    "the longest reply, in tokens"),
                max_turns=_between(raw.get("max_turns", Chat.max_turns), "chat.max_turns", path, 1, 200,
                                   "the latest messages sent with each question"),
                prompt=_template(prompt, "chat.prompt", CHAT_PLACEHOLDERS, path) if prompt.strip() else "",
                keychain=str(raw.get("keychain") or keychain).strip(),
                key_command=str(raw.get("key_command") or key_command).strip())


PREP_PLACEHOLDERS = ("context",)  # what prep.prompt must keep: the posting, resume and stories it reads


@dataclass(frozen=True)
class Prep:
    """prep in the watchlist: drafted questions and answers on a prep sheet (see drafts.py). They use the chat's
    backend and model."""
    max_tokens: int = 4000     # the longest draft: eight or so questions with outlines, as JSON
    prompt: str = ""           # the edited instructions; unset: drafts.PROMPT
    sheets: Path | None = None  # a folder of prep sheets you wrote (acme-onsite.html), linked from Interviews
    # a folder of your own helper scripts that rehearse and a sheet's edits run (say_rules.py, say_scoped.py,
    # drill_pace.py, round_links.py, prep_blocks.py); unset: none run, whatever sits beside a sheet
    scripts: Path | None = None
    cache_max: str = ""     # slidecast's clip cache cap when an edit re-renders a drill video (12G, 800M)
    # Who's interviewing you (interviewer.py): when neither the invite nor their profile says what an interviewer
    # does, look the name and company up with Claude's web search. Off by default: the name leaves this computer.
    interviewer_search: bool = False


def _prep(raw, path: Path) -> Prep:
    raw = _section(raw, "prep", Prep, path, "{max_tokens: 4000}")
    prompt = raw.get("prompt") or ""
    if not isinstance(prompt, str):
        raise ConfigError(f"{path}: prep.prompt is the drafting instructions, as text, got {prompt!r:.80}")
    if not isinstance(raw.get("sheets", ""), str):
        raise ConfigError(f"{path}: prep.sheets is a folder, got {raw['sheets']!r}")
    if not isinstance(raw.get("scripts", ""), str):
        raise ConfigError(f"{path}: prep.scripts is a folder, got {raw['scripts']!r}")
    cache_max = str(raw.get("cache_max") or "").strip()
    if cache_max and not re.fullmatch(r"\d+[GgMm]?", cache_max):
        raise ConfigError(f"{path}: prep.cache_max is a size like 15G or 800M, got {cache_max!r}")
    search = raw.get("interviewer_search", False)
    if not isinstance(search, bool):
        raise ConfigError(f"{path}: prep.interviewer_search is true (look an interviewer's role up on the web, "
                          f"through Claude) or false, got {search!r}")
    return Prep(interviewer_search=search,
                max_tokens=_between(raw.get("max_tokens", Prep.max_tokens), "prep.max_tokens", path, 500, 64000,
                                    "the longest draft, in tokens"),
                prompt=_template(prompt, "prep.prompt", PREP_PLACEHOLDERS, path) if prompt.strip() else "",
                sheets=_path(raw["sheets"], path.parent) if raw.get("sheets") else None,
                scripts=_path(raw["scripts"], path.parent) if raw.get("scripts") else None, cache_max=cache_max)


REPLY_BACKENDS = ("local", "chat")


@dataclass(frozen=True)
class Reply:
    """reply in the watchlist: the extension's Draft reply (see reply.py). A recruiter's thread is private, so by
    default it goes only to the shared local model, whatever the chat is set to. `chat` is the opt-in: the draft is
    written by the chat's backend and model instead (claude: the thread goes to Anthropic).
    `followup` is who writes the follow-up and thank-you drafts (see followup.py): claude (default) from a short
    allowlist of fields, with the local model as the fallback; local keeps them on this computer. `deny` is more
    words (your employer's name, a project) that a note line must not hold to be sent.
    `followup_agy: true` lets agy (Google's Antigravity CLI) write those drafts, and the contact notes, when Claude
    can't, from the same allowlist, before the local model; off unless asked for. `followup_agy_model` names its
    model (unset: the one the fit scores use on agy, see followup.agy_model)."""
    backend: str = "local"
    followup: str = "claude"
    deny: tuple[str, ...] = ()
    followup_agy: bool = False
    followup_agy_model: str = ""


FOLLOWUP_WRITERS = ("claude", "local")


def _reply(raw, path: Path) -> Reply:
    raw = _section(raw, "reply", Reply, path, "{backend: local}")
    chosen = str(raw.get("backend") or Reply.backend).strip().lower()
    if chosen not in REPLY_BACKENDS:
        raise ConfigError(f"{path}: reply.backend must be one of {', '.join(REPLY_BACKENDS)} (local keeps a thread "
                          f"on this computer; chat uses the chat's backend), got {chosen!r}")
    writer = str(raw.get("followup") or Reply.followup).strip().lower()
    if writer not in FOLLOWUP_WRITERS:
        raise ConfigError(f"{path}: reply.followup must be one of {', '.join(FOLLOWUP_WRITERS)} (claude writes "
                          f"follow-up drafts from an allowlist of fields; local keeps them on this computer), "
                          f"got {writer!r}")
    deny = raw.get("deny") or []
    if not (isinstance(deny, list) and all(isinstance(w, str) and w.strip() for w in deny)):
        raise ConfigError(f"{path}: reply.deny is a list of words, such as [Initech], got {deny!r}")
    agy = raw.get("followup_agy", False)
    if not isinstance(agy, bool):
        raise ConfigError(f"{path}: reply.followup_agy is true (agy writes the drafts when Claude can't, from the "
                          f"same allowlist) or false, got {agy!r}")
    model = str(raw.get("followup_agy_model") or "").strip()
    if model and not re.fullmatch(r"[A-Za-z0-9][\w.-]*", model):  # it goes on agy's command line: never a flag
        raise ConfigError(f"{path}: reply.followup_agy_model is a model `agy models` lists, got {model!r}")
    return Reply(backend=chosen, followup=writer, deny=tuple(w.strip() for w in deny), followup_agy=agy,
                 followup_agy_model=model)


@dataclass(frozen=True)
class Llm:
    """llm in the watchlist (see llmorder.py). `order`: the AIs asked, first to last, for what jobwatch has a model
    write ("claude", "agy:gemini-...", "local"); empty (the default): each feature keeps its own setting.
    `never_send`: a private file of patterns whose lines never go to claude or agy (see neversend.py)."""
    order: tuple[str, ...] = ()
    never_send: Path | None = None


def _llm(raw, path: Path) -> Llm:
    raw = _section(raw, "llm", Llm, path, "{order: [claude, agy, local]}")
    order = raw.get("order") or []
    example = 'llm.order is a list such as [claude, "agy:gemini-4-hydrogen-high", local]'
    if not isinstance(order, list) or not all(isinstance(e, str) for e in order):
        raise ConfigError(f"{path}: {example}, got {order!r:.80}")
    steps = []
    for entry in order:
        backend, model = fallback_entry(entry)
        if is_credit_entry(entry):
            raise ConfigError(f"{path}: llm.order entry {entry!r}: a credit's end or renewal stays in "
                              "scoring.fallback; llm.order keeps to it")
        if backend not in BACKENDS or (backend == "local" and model):
            raise ConfigError(f"{path}: {example} (claude or agy, with :model to name one, or local), got {entry!r}")
        if model and not re.fullmatch(r"[A-Za-z0-9][\w.-]*", model):  # it goes on agy's command line: never a flag
            raise ConfigError(f"{path}: llm.order entry {entry!r} doesn't name a model")
        steps.append(f"{backend}:{model}" if model else backend)
    if len(set(steps)) != len(steps):
        raise ConfigError(f"{path}: llm.order names a step twice: {order!r:.120}")
    never = raw.get("never_send") or ""
    if not isinstance(never, str):
        raise ConfigError(f"{path}: llm.never_send is a file, got {never!r:.80}")
    return Llm(order=tuple(steps), never_send=_path(never, path.parent) if never else None)


def _scoring_by_order(cfg: Config) -> Config:
    """llm.order as the fit scorer's chain. Claude scores only through scoring.fallback's credit entry, which goes
    first as it always does (its end day and caps apply). The other steps score in order: the first as
    scoring.backend (scoring.daily applies to it), the rest as its fallback. With Claude the only step, it is
    scoring.backend, under scoring.credit's caps (watch._step checks them)."""
    credits = [e for e in cfg.score_fallback if is_credit_entry(e)]
    steps, claude = [], ""
    for entry in cfg.llm.order:
        backend, model = fallback_entry(entry)
        if backend == "claude":
            claude = model or cfg.chat.claude_model
            continue
        if not model and backend == cfg.backend:
            model = cfg.score_model
        if not model and backend == "agy":
            model = cfg.agy_model
        steps.append((backend, model))
    fallback = credits if claude else []
    if not steps:
        steps = [("claude", fallback_entry(credits[0])[1] if credits else claude)]
    (backend, model), rest = steps[0], steps[1:]
    fallback += [":".join(p for p in step if p) for step in rest]
    return replace(cfg, backend=backend, score_model=model, score_fallback=tuple(fallback))


@dataclass(frozen=True)
class Suggestions:
    """suggestions in the watchlist: Companies to watch (see suggest.py)."""
    half_life: int = 30  # days: a job that came in this long ago counts half as much as one that came in today
    limit: int = 10      # companies listed, and so the most looked for at once
    auto_watch: bool = False  # each check adds the boards that meet the rules (see suggest.auto_watch)
    min_jobs: int = 2         # matching jobs that make a company worth watching on their own
    never_watch: tuple[str, ...] = ()  # companies auto_watch leaves alone (agencies and colleges it tells itself)
    watch_always: tuple[str, ...] = ()  # companies auto_watch watches whether or not a job of theirs passes today
    vc_gap: bool = True       # with auto_watch: once a week, watch the boards VC lists don't show enough of (vcauto.py)


def _suggestions(raw, path: Path) -> Suggestions:
    raw = _section(raw, "suggestions", Suggestions, path, "{half_life: 30, limit: 10}")
    if not isinstance(raw.get("auto_watch", False), bool):
        raise ConfigError(f"{path}: suggestions.auto_watch is true or false, got {raw['auto_watch']!r}")
    if not isinstance(raw.get("vc_gap", True), bool):
        raise ConfigError(f"{path}: suggestions.vc_gap is true or false, got {raw['vc_gap']!r}")
    never = raw.get("never_watch") or []
    if not isinstance(never, list) or not all(isinstance(n, str) and n.strip() for n in never):
        raise ConfigError(f"{path}: suggestions.never_watch is a list of company names, got {never!r:.80}")
    always = raw.get("watch_always") or []
    if not isinstance(always, list) or not all(isinstance(n, str) and n.strip() for n in always):
        raise ConfigError(f"{path}: suggestions.watch_always is a list of company names, got {always!r:.80}")
    return Suggestions(
        half_life=_between(raw.get("half_life", Suggestions.half_life), "suggestions.half_life", path, 1, 3650,
                           "days until a job counts half"),
        limit=_between(raw.get("limit", Suggestions.limit), "suggestions.limit", path, 1, 50,
                       "companies listed"),
        auto_watch=raw.get("auto_watch", False),
        min_jobs=_between(raw.get("min_jobs", Suggestions.min_jobs), "suggestions.min_jobs", path, 1, 20,
                          "matching jobs that make a company worth watching"),
        never_watch=tuple(n.strip() for n in never),
        watch_always=tuple(n.strip() for n in always),
        vc_gap=raw.get("vc_gap", True))


@dataclass(frozen=True)
class SlowBoards:
    """slow_boards in the watchlist: a board whose last read took `seconds` or more is read only every `every_days`
    days, so one huge board doesn't hold up every check. every_days 0: every board on every check."""
    seconds: int = 120
    every_days: int = 2


def _slow_boards(raw, path: Path) -> SlowBoards:
    raw = _section(raw, "slow_boards", SlowBoards, path, "{seconds: 120, every_days: 2}")
    return SlowBoards(
        seconds=_between(raw.get("seconds", SlowBoards.seconds), "slow_boards.seconds", path, 1, 86400,
                         "seconds a read takes before a board counts as slow"),
        every_days=_between(raw.get("every_days", SlowBoards.every_days), "slow_boards.every_days", path, 0, 30,
                            "days between reads of a slow board"))


@dataclass(frozen=True)
class ActivityLog:
    """One entry of ui.activity_logs: a text log (a program's, one line per event, often starting with a
    date and time) that Activity shows beside jobwatch's own. Read only; `path` is expanded per user."""
    name: str
    path: Path


@dataclass(frozen=True)
class Ui:
    """ui in the watchlist: activity_logs, other programs' log files Activity also shows (each last lines)."""
    activity_logs: tuple[ActivityLog, ...] = ()


def _ui(raw, path: Path) -> Ui:
    raw = _section(raw, "ui", Ui, path, "{activity_logs: [{name: Globex watcher, path: ~/logs/globex.log}]}")
    logs = raw.get("activity_logs", [])
    example = "activity_logs: [{name: Globex watcher, path: ~/logs/globex.log}]"
    if not isinstance(logs, list):
        raise ConfigError(f"{path}: ui.activity_logs looks like {example}, got {logs!r}")
    out: list[ActivityLog] = []
    for entry in logs:
        if not isinstance(entry, dict):
            raise ConfigError(f"{path}: ui.activity_logs entries look like {{name: Globex watcher, path: "
                              f"~/logs/globex.log}}, got {entry!r}")
        unknown = set(entry) - {"name", "path"}
        if unknown:
            raise ConfigError(f"{path}: unknown ui.activity_logs setting(s): {', '.join(sorted(unknown))}")
        name, where = entry.get("name"), entry.get("path")
        if not isinstance(name, str) or not name.strip() or not isinstance(where, str) or not where.strip():
            raise ConfigError(f"{path}: each ui.activity_logs entry needs a name and a path, got {entry!r}")
        if any(name.strip() == x.name for x in out):
            raise ConfigError(f"{path}: ui.activity_logs names {name.strip()} twice")
        out.append(ActivityLog(name.strip(), Path(os.path.expandvars(where)).expanduser()))
    return Ui(tuple(out))


INCOMING_SOURCES = ("texts", "whatsapp", "gmail", "linkedin")  # what jw-incoming (toolbelt) can poll


@dataclass(frozen=True)
class Incoming:
    """incoming in the watchlist: which sources jw-incoming polls for new personal messages (sources: a true or
    false for each of INCOMING_SOURCES; one left out is on) and the Gmail address it reads. jobwatch itself
    never polls them: jw-incoming reads this section. The app password is in the Keychain, never here."""
    sources: tuple[str, ...] = INCOMING_SOURCES  # the ones that are on
    gmail_account: str = ""


def _incoming(raw, path: Path) -> Incoming:
    example = "{sources: {texts: true, whatsapp: true, gmail: true, linkedin: true}, gmail_account: you@example.com}"
    raw = _section(raw, "incoming", Incoming, path, example)
    sources = raw.get("sources", {})
    if not isinstance(sources, dict):
        raise ConfigError(f"{path}: incoming.sources looks like {{texts: true, whatsapp: true, gmail: true, "
                          f"linkedin: true}}, got {sources!r}")
    unknown = set(sources) - set(INCOMING_SOURCES)
    if unknown:
        raise ConfigError(f"{path}: unknown incoming.sources setting(s): {', '.join(sorted(map(str, unknown)))} "
                          f"(sources are {', '.join(INCOMING_SOURCES)})")
    for name, on in sources.items():
        if not isinstance(on, bool):
            raise ConfigError(f"{path}: incoming.sources.{name} is true or false, got {on!r}")
    account = raw.get("gmail_account", "")
    if not isinstance(account, str) or (account.strip() and "@" not in account):
        raise ConfigError(f"{path}: incoming.gmail_account is an email address like you@example.com, got {account!r}")
    return Incoming(tuple(n for n in INCOMING_SOURCES if sources.get(n, True)), account.strip())


# What the Comps suggestion weighs (see comps.py), as a share of its score, when the watchlist doesn't say.
COMP_WEIGHTS = {k: w / 90 for k, w in {"career": 25, "pay": 30, "fit": 20, "health": 15}.items()}
# A weight for how far along an application is, which the suggestion once had: how far along it is doesn't change how
# jobs compare (it only says when and how likely), so a watchlist that still names it is read and the weight ignored.
RETIRED_COMP_WEIGHTS = ("progress",)


@dataclass(frozen=True)
class Comps:
    """comps in the watchlist: how much each part of the Comps suggestion counts (career, pay, fit, health). Written
    as any numbers 0 or more; they are scaled to add up to 1. A part left out keeps its default."""
    weights: dict = field(default_factory=lambda: dict(COMP_WEIGHTS))


def _comps(raw, path: Path) -> Comps:
    raw = _section(raw, "comps", Comps, path, "{weights: {career: 25, pay: 30}}")
    given = raw.get("weights") or {}
    if not isinstance(given, dict):
        raise ConfigError(f"{path}: comps.weights looks like {{career: 25, pay: 30, fit: 20}}, got {given!r}")
    given = {k: v for k, v in given.items() if k not in RETIRED_COMP_WEIGHTS}
    if unknown := set(given) - set(COMP_WEIGHTS):
        raise ConfigError(f"{path}: unknown comps.weights name(s): {', '.join(sorted(map(str, unknown)))} "
                          f"(use {', '.join(COMP_WEIGHTS)})")
    weights = {k: _between(given.get(k, COMP_WEIGHTS[k]), f"comps.weights.{k}", path, 0, whole=False)
               for k in COMP_WEIGHTS}
    if not (total := sum(weights.values())):
        raise ConfigError(f"{path}: comps.weights can't all be 0: the suggestion would weigh nothing")
    return Comps(weights={k: w / total for k, w in weights.items()})


@dataclass(frozen=True)
class Pace:
    """pace in the watchlist: how many applications to send a day (daily), and the most (max). Today and the
    queue say how many went out today. A few good ones a day beat a burst; daily 0 turns it off, for someone
    fully in the job market."""
    daily: int = 3
    max: int = 5


def _pace(raw, path: Path) -> Pace:
    if raw is None:
        return Pace()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: pace looks like {{daily: 3, max: 5}}, got {raw!r}")
    unknown = set(raw) - set(Pace.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown pace setting(s): {', '.join(sorted(unknown))}")
    daily = _whole(raw.get("daily", Pace.daily), "pace.daily", path, "0 turns the pace off")
    most = _whole(raw["max"], "pace.max", path, "the most a day") if "max" in raw else max(Pace.max, daily)
    if daily and most < daily:
        raise ConfigError(f"{path}: pace.max (the most a day) can't be less than pace.daily, got "
                          f"daily {daily} and max {most}")
    return Pace(daily, most)


UNKNOWN_AGE_DAYS = 14  # a posting with no date ranks as if this old: never penalised past a month old's penalty


@dataclass(frozen=True)
class AgeDecay:
    """display.age_decay in the watchlist: how a posting's age lowers where it ranks under Today's Best fit order
    (and the digest's), never the fit score itself. No penalty for the first grace_days; after that per_day fit
    points off the rank score for each day, so a month-old posting needs a clearly better fit than a fresh one; a
    posting older than cutoff_days sorts below every younger one (0: no cutoff). per_day 0 turns the decay off.
    A posting with no date ranks as UNKNOWN_AGE_DAYS old."""
    grace_days: int = 7
    per_day: float = 0.5
    cutoff_days: int = 120

    def penalty(self, age: int | None) -> float:
        """Fit points a posting of this age (None: no date) loses from its rank score."""
        age = min(UNKNOWN_AGE_DAYS, self.cutoff_days or UNKNOWN_AGE_DAYS) if age is None else age
        return max(0, age - self.grace_days) * self.per_day

    def aged_out(self, age: int | None) -> bool:
        """Older than cutoff_days: sorts below every younger posting. A posting with no date never is."""
        return bool(self.cutoff_days) and age is not None and age > self.cutoff_days


AGE_DECAY = AgeDecay()  # the settings when display.age_decay is left out


def _age_decay(raw, path: Path) -> AgeDecay:
    if raw is None:
        return AgeDecay()
    if not isinstance(raw, dict) or set(raw) - set(AgeDecay.__dataclass_fields__):
        raise ConfigError(f"{path}: display.age_decay is {{grace_days: 7, per_day: 0.5, cutoff_days: 120}}, "
                          f"got {raw!r}")
    per_day = raw.get("per_day", AgeDecay.per_day)
    if isinstance(per_day, bool) or not isinstance(per_day, (int, float)) or per_day < 0:
        raise ConfigError(f"{path}: display.age_decay.per_day must be a number, 0 or more (fit points lost a day; "
                          f"0 turns the decay off), got {per_day!r}")
    return AgeDecay(
        _whole(raw.get("grace_days", AgeDecay.grace_days), "display.age_decay.grace_days", path, "0 starts at once"),
        float(per_day),
        _whole(raw.get("cutoff_days", AgeDecay.cutoff_days), "display.age_decay.cutoff_days", path, "0 has no cutoff"))


@dataclass(frozen=True)
class Calendar:
    """calendar in the watchlist: remind, the minutes before an interview or call that the calendar feed has a
    reminder (see ics.py); 0 for none. Follow-up days are all-day events and never have one. hours: your working
    hours on this computer's clock, the times "Suggest times" offers (slots.py)."""
    remind: int = 0
    hours: str = "09:00-17:00"


def _calendar(raw, path: Path) -> Calendar:
    if raw is None:
        return Calendar()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: calendar looks like {{remind: 30, hours: \"09:00-17:00\"}}, got {raw!r}")
    unknown = set(raw) - set(Calendar.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown calendar setting(s): {', '.join(sorted(unknown))}")
    hours = str(raw.get("hours") or Calendar.hours).strip()
    from .slots import hours as read_hours
    try:
        read_hours(hours)
    except ValueError as e:
        raise ConfigError(f"{path}: {e}") from None
    return Calendar(_between(raw.get("remind", Calendar.remind), "calendar.remind", path, 0, 10080,
                             "minutes before an interview; 0 for no reminder"), hours)


@dataclass(frozen=True)
class Speech:
    """speech in the watchlist: url, the OpenAI-style speech-to-text endpoint (…/v1/audio/transcriptions) that a
    spoken answer is sent to, from the voice mock interview and the rehearsal page's mic. Unset: LOCAL_STT_URL, else
    the local model server's (see speech.speech_url). jobwatch never loads a speech model itself."""
    url: str = ""


def _speech(raw, path: Path) -> Speech:
    raw = _section(raw, "speech", Speech, path, "{url: http://127.0.0.1:8010/v1/audio/transcriptions}")
    url = raw.get("url", "")
    if not url:
        return Speech()
    parts = urlsplit(url) if isinstance(url, str) else None
    if (not parts or parts.scheme not in ("http", "https") or not parts.hostname
            or not parts.path.rstrip("/").endswith("/audio/transcriptions") or parts.query or parts.fragment):
        raise ConfigError(f"{path}: speech.url is an OpenAI-style speech-to-text endpoint, http(s)://host:port/v1/"
                          f"audio/transcriptions, got {url!r}")
    try:
        parts.port  # noqa: B018  (a port that isn't a number raises here)
    except ValueError:
        raise ConfigError(f"{path}: speech.url has a port that isn't a number: {url!r}") from None
    return Speech(url.rstrip("/"))


REFERRAL_DAYS = 365  # apply_next.referral_days: a contact counts for the Apply next order if messaged this recently


@dataclass(frozen=True)
class ApplyNext:
    """apply_next in the watchlist: the order of the queue (see applynext.py). `referral_days`: a contact counts as a
    referral for the order only when you messaged them in this many days (someone added by hand counts from the day
    you added them); 0 counts everyone you know there, however long ago. Every contact still shows on the card."""
    referral_days: int = REFERRAL_DAYS


def _apply_next(raw, path: Path) -> ApplyNext:
    if raw is None:
        return ApplyNext()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: apply_next looks like {{referral_days: {REFERRAL_DAYS}}}, got {raw!r}")
    unknown = set(raw) - set(ApplyNext.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown apply_next setting(s): {', '.join(sorted(unknown))}")
    return ApplyNext(_whole(raw.get("referral_days", REFERRAL_DAYS), "apply_next.referral_days", path,
                            "0 counts everyone you know there"))


@dataclass(frozen=True)
class Knockouts:
    """knockouts in the watchlist: which must-haves you'd answer No to keep a job out of the picks (see
    knockout.py). `location`: also a posting's on-site, office-days or relocation requirement when your answers say
    you won't relocate (off unless set: many people say yes to the place and talk about it later; `jobwatch init`
    writes it on)."""
    location: bool = False


def _knockouts(raw, path: Path) -> Knockouts:
    if raw is None:
        return Knockouts()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: knockouts looks like {{location: on}}, got {raw!r}")
    unknown = set(raw) - set(Knockouts.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown knockouts setting(s): {', '.join(sorted(unknown))}")
    location = raw.get("location", Knockouts.location)
    if not isinstance(location, bool):
        raise ConfigError(f"{path}: knockouts.location must be on or off, got {location!r}")
    return Knockouts(location)


ATS_AUTO_ADD = ("off", "facts")


def _ats_auto_add(raw, path: Path) -> str:
    """ats.auto_add in the watchlist: `facts` puts a keyword you already confirmed on a tailored resume by itself
    (atsauto.py), the default: nothing is confirmed without your click, and nothing is sent anywhere. `off` leaves
    every add to a click."""
    if raw is None:
        return "facts"
    if not isinstance(raw, dict) or set(raw) - {"auto_add"}:
        raise ConfigError(f"{path}: ats looks like {{auto_add: facts}}, got {raw!r}")
    value = raw.get("auto_add", "facts")
    value = "off" if value is False else "facts" if value is True else value
    if value not in ATS_AUTO_ADD:
        raise ConfigError(f"{path}: ats.auto_add must be one of {', '.join(ATS_AUTO_ADD)}, got {value!r}")
    return value


@dataclass(frozen=True)
class Updates:
    """updates in the watchlist (see updatecheck.py). `check`: look at PyPI once a day for a newer jobwatch and show a
    notice (on by default; off fetches nothing)."""
    check: bool = True


def _updates(raw, path: Path) -> Updates:
    if raw is None:
        return Updates()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: updates looks like {{check: false}}, got {raw!r}")
    unknown = set(raw) - set(Updates.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown updates setting(s): {', '.join(sorted(unknown))}")
    check = raw.get("check", Updates.check)
    if not isinstance(check, bool):
        raise ConfigError(f"{path}: updates.check must be on or off, got {check!r}")
    return Updates(check)


@dataclass(frozen=True)
class Quiet:
    """quiet in the watchlist: days without news (a stage change or a note) before an application counts as
    gone quiet, by stage; 0 never counts that stage. `long`: days after which a quiet one stops crowding the
    follow-ups due (it sorts below the fresh ones). The days a stage waits shrink as it gets closer to an offer.
    `cold`: days with no reply after which an application still at applied, with nobody involved (no recent contact
    there) and no follow-up day ahead, is cold: it goes under Gone quiet by itself and is never a follow-up due;
    0 never turns one cold."""
    applied: int = 21
    screening: int = 14
    interviewing: int = 10
    long: int = 45
    cold: int = 14


QUIET_ZERO = {"long": "0 never sorts them below", "cold": "0 never turns one cold"}


def _quiet(raw, path: Path) -> Quiet:
    if raw is None:
        return Quiet()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: quiet looks like {{applied: 21, screening: 14, interviewing: 10, long: 45, "
                          f"cold: 14}}, got {raw!r}")
    unknown = set(raw) - set(Quiet.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown quiet setting(s): {', '.join(sorted(unknown))}")
    return Quiet(**{k: _whole(raw.get(k, getattr(Quiet, k)), f"quiet.{k}", path, QUIET_ZERO.get(k, "0 never counts it"))
                    for k in Quiet.__dataclass_fields__})


@dataclass(frozen=True)
class Morning:
    """morning in the watchlist: the morning digest (see morning.py). notify: a macOS notification and a digest page
    after the day's first scheduled check when there are new matches (default on; `off` for none); top: the matches
    the notification names (the page lists up to MORNING_PAGE)."""
    notify: bool = True
    top: int = 3


MORNING_PAGE = 10  # the matches the digest page lists


def _morning(raw, path: Path) -> Morning:
    if raw is None:
        return Morning()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: morning looks like {{notify: on, top: 3}}, got {raw!r}")
    unknown = set(raw) - set(Morning.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown morning setting(s): {', '.join(sorted(unknown))}")
    notify = raw.get("notify", Morning.notify)
    if not isinstance(notify, bool):
        raise ConfigError(f"{path}: morning.notify must be on or off, got {notify!r}")
    return Morning(notify, _between(raw.get("top", Morning.top), "morning.top", path, 1, MORNING_PAGE,
                                    "matches named in the notification"))


# Automatic reading of LinkedIn and Indeed postings by the browser extension (see autoread.py). These limits protect the
# person's signed-in account from looking automated: the defaults are the safe ones, a setting may tighten them freely
# and loosen them only up to the hard ceilings, which the extension (chrome-extension/auto-read.js) enforces again.
AUTOREAD_PER_DAY = 25     # reads a day, per site (the default)
AUTOREAD_DAILY_MAX = 50   # no setting reads more than this a day, the two sites together
AUTOREAD_PAUSE_MIN = 120  # seconds between reads, at least (the default)...
AUTOREAD_PAUSE_MAX = 180  # ...and at most: each pause is a random time in between
AUTOREAD_PAUSE_FLOOR = 60  # no setting pauses less than this
AUTOREAD_SPREAD = 30      # the pauses always differ by at least this much, so there is never a fixed interval


@dataclass(frozen=True)
class AutoRead:
    """autoread in the watchlist: let the browser extension read the postings of jobs from LinkedIn and Indeed alerts
    and lists that have no text, slowly, one at a time, in the background. Off until `enabled` (a new user opts in
    after reading the note in Settings). per_day: reads a day for each site; pause_min and pause_max: the seconds
    between two reads (a random time in between)."""
    enabled: bool = False
    per_day: int = AUTOREAD_PER_DAY
    pause_min: int = AUTOREAD_PAUSE_MIN
    pause_max: int = AUTOREAD_PAUSE_MAX


def _autoread(raw, path: Path) -> AutoRead:
    if raw is None:
        return AutoRead()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: autoread looks like "
                          f"{{enabled: true, per_day: 25, pause_min: 120, pause_max: 180}}, got {raw!r}")
    unknown = set(raw) - set(AutoRead.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"{path}: unknown autoread setting(s): {', '.join(sorted(unknown))}")
    enabled = raw.get("enabled", AutoRead.enabled)
    if not isinstance(enabled, bool):
        raise ConfigError(f"{path}: autoread.enabled must be on or off, got {enabled!r}")
    per_day = _between(raw.get("per_day", AUTOREAD_PER_DAY), "autoread.per_day", path, 1, AUTOREAD_DAILY_MAX,
                       "reads a day for each site, never more than 50 in all")
    low = _between(raw.get("pause_min", AUTOREAD_PAUSE_MIN), "autoread.pause_min", path, AUTOREAD_PAUSE_FLOOR, 3600,
                   "the fewest seconds between two reads")
    high = _between(raw.get("pause_max", max(AUTOREAD_PAUSE_MAX, low + AUTOREAD_SPREAD)), "autoread.pause_max", path,
                    low + AUTOREAD_SPREAD, 7200, f"the most seconds between two reads, at least {AUTOREAD_SPREAD} "
                    "more than pause_min so the pace is never a fixed interval")
    return AutoRead(enabled, per_day, low, high)


FOLLOW_UPS = ("off", "reminders", "reminders-all")


def _follow_ups(raw, path: Path) -> str:
    """follow_ups: where follow-up days go besides jobwatch's own pages: off (the default), reminders (only where
    there's something to do) or reminders-all (every follow-up day)."""
    text = "off" if raw is None or raw is False else str(raw).strip().lower()
    if text in _OFF:
        return "off"
    if text not in FOLLOW_UPS:
        raise ConfigError(f"{path}: follow_ups must be one of {', '.join(FOLLOW_UPS)}, got {raw!r}")
    return text


def _prompts(raw, path: Path) -> dict[str, str]:
    """scoring.prompts: {name: text} for the fit-score prompts that were edited; one left out is shortlist-ai's own.
    Checked by the installed shortlist-ai, when it takes edited prompts (see score.check_prompts)."""
    if not raw:
        return {}
    if not isinstance(raw, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in raw.items()):
        raise ConfigError(f"{path}: scoring.prompts maps a prompt's name to its text, got {raw!r:.80}")
    if problem := check_prompts(raw):
        raise ConfigError(f"{path}: scoring.prompts: {problem}")
    return dict(raw)


_PROVIDER_NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")
_PROVIDER_KEYS = {"url", "keychain", "workers", "response_format", "account_url"}


def _providers(raw, path: Path) -> tuple[Provider, ...]:
    """scoring.providers: {name: {url, keychain, workers, response_format}} for OpenAI-compatible APIs. A name is
    then a backend in scoring.backend and scoring.fallback entries (acme:<model>); it can't be a built-in one."""
    if not raw:
        return ()
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: scoring.providers maps a provider's name to its url (and keychain), "
                          f"got {raw!r:.80}")
    out = []
    for name, block in raw.items():
        where = f"{path}: scoring.providers.{name}"
        if not isinstance(name, str) or not _PROVIDER_NAME.fullmatch(name) or name in BACKENDS:
            raise ConfigError(f"{path}: a provider's name is lowercase letters, digits, dashes and underscores, "
                              f"and not {', '.join(BACKENDS)}, got {name!r}")
        if not isinstance(block, dict) or set(block) - _PROVIDER_KEYS or not str(block.get("url") or "").strip():
            raise ConfigError(f"{where} is a block with url (the API's /v1 base) and optionally keychain, workers "
                              f"and response_format, got {block!r:.80}")
        url = str(block["url"]).strip().rstrip("/")
        if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname:
            raise ConfigError(f"{where}.url is an http(s) address, got {url!r}")
        keychain = str(block.get("keychain") or "").strip()
        if keychain and not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", keychain):
            raise ConfigError(f"{where}.keychain is letters, digits, dots, dashes and underscores, got {keychain!r}")
        response_format = str(block.get("response_format") or "json_schema")
        if response_format not in ("json_schema", "json_object", "none"):
            raise ConfigError(f"{where}.response_format is json_schema, json_object or none, got {response_format!r}")
        workers = _whole(block.get("workers", 1), f"scoring.providers.{name}.workers", path,
                         "1 makes one call at a time")
        account = str(block.get("account_url") or "").strip()
        if account and (urlsplit(account).scheme not in ("http", "https") or not urlsplit(account).hostname):
            raise ConfigError(f"{where}.account_url is an http(s) address, got {account!r}")
        out.append(Provider(name, url, keychain, max(1, workers), response_format, account))
    return tuple(out)


# What you want next, which the Comps suggestion's career part scores jobs against (see comps._career).
GOAL_KINDS = ("tech", "consulting", "enterprise")  # kinds of company, as Comps keeps them
GOAL_ROLES = ("product", "customer", "internal")   # what the job builds, as Comps keeps it
GOAL_TRACKS = ("ic", "manager", "either")          # an individual contributor, a people manager, or both
GOAL_STAGES = ("startup", "growth", "public")      # seed to Series B, Series C and later, listed (Comps reads health)


@dataclass(frozen=True)
class Goals:
    """goals in the watchlist: who you are and what you want next. company_kinds, roles and stages are in order of
    preference (first is best; ("any",) cares about none); the career part of the Comps suggestion scores from them
    (a stage only for a company whose health says its stage). about, track and horizon are in your own words: shown
    beside the suggestion and read by "Suggest titles from my resume", they change no score."""
    about: str = ""
    company_kinds: tuple = ()
    roles: tuple = ()
    stages: tuple = ()
    track: str = "either"
    horizon: str = ""
    # Coming back after a career break: return-to-work programs (returnships) pass the title filters, and a big board
    # is searched for them too (see returnship.py). No score changes.
    returning: bool = False

    @property
    def scores(self) -> bool:
        """Whether the career part follows these goals (a kind, role or stage preference is set) or the fixed
        rules."""
        return bool(self.company_kinds or self.roles or self.stages)


def _preferences(raw, name: str, allowed: tuple, path: Path) -> tuple:
    """goals.company_kinds or goals.roles: a list (or text with commas) of `allowed` names, best first, or "any"
    alone. A name left out ranks after the ones listed."""
    if isinstance(raw, str):
        raw = [p for p in re.split(r"[,\s]+", raw) if p]
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise ConfigError(f"{path}: goals.{name} looks like [{', '.join(allowed[:2])}] (best first), got {raw!r}")
    names = tuple(x.strip().lower() for x in raw)
    bad = [x for x in names if x not in (*allowed, "any")]
    if bad:
        raise ConfigError(f"{path}: goals.{name} can only name {', '.join(allowed)} or any, got {', '.join(bad)}")
    if len(set(names)) != len(names):
        raise ConfigError(f"{path}: goals.{name} names {next(x for x in names if names.count(x) > 1)} twice")
    if "any" in names and len(names) > 1:
        raise ConfigError(f"{path}: goals.{name}: any means no preference, so it stands alone")
    return names


def _goals(raw, path: Path) -> Goals:
    raw = _section(raw, "goals", Goals, path, "{company_kinds: [tech, consulting], roles: [product], track: ic}")
    track = str(raw.get("track", Goals.track)).strip().lower()
    if track not in GOAL_TRACKS:
        raise ConfigError(f"{path}: goals.track must be one of {', '.join(GOAL_TRACKS)}, got {raw['track']!r}")
    text = {}
    for k in ("about", "horizon"):
        if not isinstance(raw.get(k, ""), str):
            raise ConfigError(f"{path}: goals.{k} is text in your own words, got {raw[k]!r}{quote_hint(raw[k])}")
        text[k] = raw.get(k, "").strip()
    returning = raw.get("returning", False)
    if not isinstance(returning, bool):
        raise ConfigError(f"{path}: goals.returning is true (coming back after a career break) or false, "
                          f"got {returning!r}")
    return Goals(company_kinds=_preferences(raw.get("company_kinds", []), "company_kinds", GOAL_KINDS, path),
                 roles=_preferences(raw.get("roles", []), "roles", GOAL_ROLES, path),
                 stages=_preferences(raw.get("stages", []), "stages", GOAL_STAGES, path), track=track,
                 returning=returning, **text)


@dataclass(frozen=True)
class Applicant:
    """applicant in the watchlist: your details as application forms ask for them, for the browser extension to
    fill (see autofill.py and chrome-extension/API.md). All text; one left empty is never filled. The voluntary
    self-identification questions (gender and the rest) are "decline" unless set: the form's "I don't wish to
    answer". salary unset is your pay target."""
    first_name: str = ""
    last_name: str = ""
    preferred_name: str = ""
    email: str = ""
    phone: str = ""
    address_line_1: str = ""    # street address: filled into forms only, never sent to a scorer or model
    address_line_2: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    postal_code: str = ""
    linkedin: str = ""
    github: str = ""
    website: str = ""
    work_authorized: str = ""   # yes or no: allowed to work in `country` (the job's when that isn't set)
    needs_sponsorship: str = ""  # yes or no: now or in the future
    relocate: str = ""          # yes or no
    notice_period: str = ""
    salary: str = ""
    gender: str = "decline"
    race: str = "decline"
    hispanic: str = "decline"
    veteran: str = "decline"
    disability: str = "decline"


APPLICANT_YES_NO = ("work_authorized", "needs_sponsorship", "relocate")
# A bare NO, ON and the like are codes here, not booleans: the country Norway, the province Ontario.
APPLICANT_CODES = {("country", False): "NO", ("state", True): "ON"}


def quote_hint(value) -> str:
    """What to add to a "wrong type" error when the value is a boolean: YAML 1.1 (PyYAML, and so this file's
    reader) reads an unquoted yes, no, on, off, y or n as true or false, and the fix is quotes."""
    if isinstance(value, bool):
        return ' (YAML reads an unquoted yes, no, on or off as true or false: write it in quotes, like "No")'
    return ""


def applicant_text(key: str, value):
    """An applicant field's value as text. YAML reads an unquoted No or Yes (or on, off) as false or true, so a
    boolean stands for the word it was: yes or no for the yes/no questions, NO and ON for a country and a state
    code, else Yes or No (the voluntary self-identification answers: hispanic: No). Anything else is returned
    as it came."""
    if not isinstance(value, bool):
        return value
    if (key, value) in APPLICANT_CODES:
        return APPLICANT_CODES[key, value]
    if key in APPLICANT_YES_NO:
        return "yes" if value else "no"
    return "Yes" if value else "No"


def _applicant(raw, path: Path) -> Applicant:
    raw = _section(raw, "applicant", Applicant, path, "{first_name: Jordan, email: jordan@example.com}")
    out = {}
    for k, v in raw.items():
        if v is None:  # a key left empty (`hispanic:`) is a field left blank
            v = ""
        v = applicant_text(k, v)
        if not isinstance(v, (str, int, float)):
            raise ConfigError(f"{path}: applicant.{k} is text, got {v!r}; write it as text, like "
                              f"{k}: \"Jordan\" (a list or a mapping isn't one value)")
        out[k] = str(v).strip()
        if k in APPLICANT_YES_NO and out[k].lower() not in ("yes", "no", ""):
            raise ConfigError(f"{path}: applicant.{k} must be yes or no, got {v!r}")
    return Applicant(**out)


@dataclass
class Config:
    path: Path
    boards: list[Board]
    filters: Filters = field(default_factory=Filters)
    keywords: dict[str, float] = field(default_factory=dict)
    focus: list[str] = field(default_factory=list)  # title regexes for the work wanted most: first on Today
    resume: Path | None = None
    connections: Path | None = None  # LinkedIn Connections.csv, for "you know someone there"
    connections_skip: list[str] = field(default_factory=list)  # people never to suggest: names or profile links
    employer: list[str] = field(default_factory=list)  # where you work now: colleagues there aren't referrals
    stories: Path | None = None      # your projects, for drafted interview answers (see stories.py)
    resume_kit: str = ""             # resume-kit's command to tailor a resume (see tailor.py); unset: `resume`
    backend: str = "local"
    score_providers: tuple[Provider, ...] = ()  # scoring.providers: OpenAI-compatible APIs, each a backend by its name
    score_model: str = ""      # scoring.model: the model fit scores use; unset: shortlist-ai's for the backend
    api_keychain: str = ""     # scoring.keychain: macOS keychain item with the Anthropic API key (for Claude)
    api_key_command: str = ""  # scoring.key_command: a command that prints the key, in place of the keychain read
    score_fallback: tuple[str, ...] = ()  # scoring.fallback: backends tried in turn when this can't score
    score_same_as: tuple[str, ...] = ()   # scoring.same_as: other scorers (backend:model) whose scores count as its own
    score_credit_daily: float = 3.0    # scoring.credit.daily_usd: what a credit Claude entry may spend a day
    score_credit_total: float = 90.0   # scoring.credit.total_usd: ...and in all (an entry that ends)
    score_credit_monthly: float = 90.0  # scoring.credit.monthly_usd: ...and in each cycle (a monthly entry)
    agy_model: str = ""        # scoring.agy_model: agy's model as a fallback (scoring.model as the backend)
    score_daily: int = 0       # scoring.daily: the most jobs the backend scores a day, then the fallback (0: no cap)
    score_per_company: int = 0  # scoring.per_company: the most jobs from one company scored in the background a day
    score_workers: int = 4    # scoring.workers: Claude calls at once (the local model takes one at a time)
    score_top: int = 0
    auto_score: bool = True    # the page scores new matches in the background (default: on for local only)
    score_batch: int = 10      # scoring.batch: jobs the page scores in a row before it rests (0: no rests)
    score_batch_api: bool = False  # scoring.batch_api: background scoring in half-price batches (Claude first)
    score_rest: int = 10       # scoring.rest: minutes it rests between batches
    unload_after: int = 5      # scoring.unload_after: read and ignored (the local model server unloads when idle)
    prompts: dict[str, str] = field(default_factory=dict)  # the edited fit-score prompts (promptfiles, scoring.prompts)
    # the other edited prompts by name (promptbook.py), from the prompts folder beside the watchlist (promptfiles.py);
    # the chat's and prep's are in chat.prompt and prep.prompt
    prompt_edits: dict[str, str] = field(default_factory=dict)
    # scoring.context: what the fit scorer reads about you (see scorecontext.py): resume (the default), resume_facts
    # or resume_facts_stories; scoring.context_deny: words no fact or story line may carry to it (beside the
    # profile's guardrails).
    score_context: str = "resume"
    context_deny: tuple[str, ...] = ()
    chat: Chat = field(default_factory=lambda: Chat(backend="local"))
    prep: Prep = field(default_factory=Prep)
    reply: Reply = field(default_factory=Reply)
    llm: Llm = field(default_factory=Llm)
    prepare: Prepare = field(default_factory=Prepare)  # prepare: which step of llm.order Prepare tries first (prepset)
    timeline: str = "quarter"  # how soon you want to close a skill gap: see TIMELINES
    near: str = ""             # a city, for certificate programs at colleges nearby
    learn_jobs: int = 5        # learning.jobs: example jobs listed with each skill
    suggest: Suggestions = field(default_factory=Suggestions)
    slow_boards: SlowBoards = field(default_factory=SlowBoards)
    ui: Ui = field(default_factory=Ui)
    incoming: Incoming = field(default_factory=Incoming)
    theme: str = "system"      # the page: see THEMES, WIDTHS and STYLES
    width: str = "standard"
    style: str = "vivid"       # display.style: how much colour the page has
    today: int = 10            # display.today: Today and the digest lead with this many of the best (0: all)
    today_fit: int = 0         # display.today_defaults.fit: the fit-score chip Today loads on (0: Any)
    today_pay: int = 0         # display.today_defaults.pay: the top-pay chip Today loads on (0: Any)
    today_posted: int = 7      # display.today_defaults.posted: the Posted within chip Today loads on, in days (0: Any)
    age_decay: AgeDecay = field(default_factory=AgeDecay)  # display.age_decay: how age lowers Best fit's order
    list_view: str = "cards"   # display.list: Today's and the Queue's jobs as cards or a table (LIST_VIEWS)
    company_view: str = "matches"  # display.company: which open roles a company's page lists (COMPANY_VIEWS)
    story_fit: bool = False    # display.story_fit: count your stories' evidence toward the fit minimum (storyfit.py)
    mascot: bool = True        # display.mascot: Pip at the top right of tabs and on empty pages (false: a quiet page)
    gloss: bool = True         # display.gloss: the shine on buttons, chips, tiles and cards (false: flat surfaces)
    animations: bool = True    # display.animations: motion on the page (false: still; reduced motion is always still)
    tips: bool = True          # display.tips: the rotating tips on loading panels (false: the bar and seconds only)
    pace: Pace = field(default_factory=Pace)
    calendar: Calendar = field(default_factory=Calendar)
    morning: Morning = field(default_factory=Morning)
    notify: Notify = field(default_factory=Notify)  # notify: a notification when a new job scores a high fit
    quiet: Quiet = field(default_factory=Quiet)
    apply_next: ApplyNext = field(default_factory=ApplyNext)
    knockouts: Knockouts = field(default_factory=Knockouts)
    updates: Updates = field(default_factory=Updates)  # the once-a-day look at PyPI for a newer jobwatch
    autoread: AutoRead = field(default_factory=AutoRead)  # the extension reads postings by itself, slowly (off)
    ats_auto_add: str = "facts"  # ats.auto_add: your facts' own words go on a resume by themselves
    follow_ups: str = "off"   # follow_ups: reminders puts each follow-up day in Apple Reminders (see reminders.py)
    speech: Speech = field(default_factory=Speech)
    state: Path = DEFAULT_STATE
    cache: Path = DEFAULT_CACHE
    imap: Imap | None = None   # alerts.imap: read job-alert emails from a mailbox (off unless set)
    pay: Pay = field(default_factory=Pay)
    comps: Comps = field(default_factory=Comps)
    goals: Goals = field(default_factory=Goals)
    applicant: Applicant = field(default_factory=Applicant)
    # How often `jobwatch ui` checks the boards by itself (fetch_every); None: only when asked. Or the times of
    # day it checks (fetch_every: 8am, 2pm, 8pm), this computer's clock; then fetch_every is None.
    fetch_every: timedelta | None = None
    fetch_at: tuple[time, ...] = ()
    # Boards from a source this jobwatch doesn't know (a newer version's, or a typo): kept in the file and
    # shown as errors, skipped when checking for jobs, so one bad entry doesn't stop everything else.
    unknown: list[Board] = field(default_factory=list)
    # (source, board) -> the filters for that board's jobs, for the entries with their own (see Board.filters)
    board_filters: dict[tuple[str, str], Filters] = field(default_factory=dict)
    # (title regexes, filters) per tracks: entry: a kind of job judged by other rules wherever it comes from
    tracks: list[tuple[list[str], Filters]] = field(default_factory=list)

    @property
    def education(self) -> tuple[degrees.Degree, ...]:
        """The degrees in your profile (profile.yaml: see degrees.py), whose requirements a fit score's gaps
        drop; none when there is no profile or it has no education."""
        return degrees.load(degrees.profile_file(self.path))

    @property
    def gap_rules(self) -> tuple:
        """The `forbidden` rules of the guardrails.yaml beside your profile: a fit score's gap that trips one is a
        hard gap, whatever the scorer said (gaptier.py); none when there is no profile or no guardrails."""
        from .gaptier import load_rules

        return load_rules(degrees.profile_file(self.path))

    @property
    def context_id(self) -> str:
        """The id of what scoring.context adds to the resume, "" for the resume alone (scorecontext.context_id): the
        last part of the id each fit score is stored under (score.resume_id)."""
        from .scorecontext import context_id

        return context_id(self)

    @property
    def backends(self) -> tuple[str, ...]:
        """Every scoring backend this watchlist can use: the built-in ones, then its scoring.providers."""
        return (*BACKENDS, *(p.name for p in self.score_providers))

    def provider(self, backend: str) -> Provider | None:
        """The scoring.providers entry that is this backend, if it is one."""
        return next((p for p in self.score_providers if p.name == backend), None)

    @property
    def staffing_firms(self) -> list[str]:
        """The companies you marked as staffing firms (the watchlist's staffing_firms)."""
        return self.filters.staffing_firms

    @property
    def not_staffing_firms(self) -> list[str]:
        """The companies you said aren't staffing firms (the watchlist's not_staffing_firms)."""
        return self.filters.not_staffing_firms

    def staffing(self, job) -> str | None:
        """Why the job counts as a staffing firm's: "marked" (you marked its company), "guessed" (its posting looks
        like an agency's) or None (see filters.staffing_source)."""
        return staffing_source(job, self.staffing_firms, self.not_staffing_firms)

    def filters_for(self, job) -> Filters:
        """The filters a job is judged by: its board's own (a watchlist entry's filters:), else the first track
        whose titles its title matches (tracks:), else the watchlist's. A track is how a job from a board that
        isn't watched (an alert email's, one added by link) gets other rules."""
        if own := self.board_filters.get((job.source, job.company)):
            return own
        return next((f for titles, f in self.tracks if titlematch.first(titles, job.title)),
                    self.filters)

    def filters_of(self, b: Board) -> Filters:
        """The filters for a watched board's jobs: what it's searched for and which postings are read in full."""
        return self.board_filters.get((b.source, b.board), self.filters)


UNKNOWN_SOURCE = "unknown source: update jobwatch or remove this board"
_LINK = re.compile(r"https?://[\w-]+(?:\.[\w-]+)+(?:[/?#]\S*)?", re.I)


def _board(entry, path: Path, strict: bool = True) -> Board:
    """ "greenhouse:globex", or {source: greenhouse, board: globex, name: Globex}, or the board as
    source:board in a mapping: {board: "ashby:acme", careers: https://acme.example/careers}. careers is the
    company's own careers site, for when the board's hosted job pages are offline; filters, settings that
    replace the watchlist's filters for this board's jobs ({titles: [adjunct], min_salary: 0}).
    Not strict: a source this version doesn't know is let through (see Config.unknown)."""
    if isinstance(entry, str):
        entry = {"board": entry}
    if isinstance(entry, dict) and not entry.get("source") and ":" in str(entry.get("board") or ""):
        source, _, board = str(entry["board"]).partition(":")
        entry = {**entry, "source": source, "board": board}
    if not isinstance(entry, dict) or not entry.get("source") or not entry.get("board"):
        raise ConfigError(f"{path}: companies entries look like 'greenhouse:globex', got {entry!r}")
    if strict and entry["source"] not in SOURCES:
        raise ConfigError(f"{path}: unknown source {entry['source']!r} (supported: {', '.join(SOURCES)})")
    careers = str(entry.get("careers") or "").strip()
    if careers and not _LINK.fullmatch(careers):
        raise ConfigError(f"{path}: {entry['source']}:{entry['board']}: careers is a link to the company's own "
                          f"careers site (https://...), got {careers!r}")
    for k in ("board", "name"):  # a company called On or No, a board slug: unquoted, YAML reads it as true or false
        if isinstance(entry.get(k), bool):
            raise ConfigError(f"{path}: companies entry {k} is text, got {entry[k]!r}{quote_hint(entry[k])}")
    own = entry.get("filters") or {}
    if not isinstance(own, dict):
        raise ConfigError(f"{path}: {entry['source']}:{entry['board']}: filters are settings like the watchlist's "
                          f"own, e.g. {{titles: [adjunct, instructor], min_salary: 0}}, got {own!r}")
    if unknown := set(own) - set(Filters.__dataclass_fields__):
        raise ConfigError(f"{path}: {entry['source']}:{entry['board']}: unknown filter setting(s): "
                          f"{', '.join(sorted(map(str, unknown)))}")
    pages = entry.get("max_pages", 0)
    if pages and entry["source"] != "avature":
        raise ConfigError(f"{path}: {entry['source']}:{entry['board']}: max_pages is for an Avature board only")
    if isinstance(pages, bool) or not isinstance(pages, int) or not 0 <= pages <= MAX_PAGES:
        raise ConfigError(f"{path}: {entry['source']}:{entry['board']}: max_pages is how many search pages of a "
                          f"portal are read at most, a whole number from 1 to {MAX_PAGES}, got {pages!r}")
    words = _search_words(entry.get("search_words"), entry, path)
    name = str(entry.get("name") or "").strip()
    if "://" in name:  # the link pasted to find the board isn't the company's name (12/5: "https://jobs.ashbyhq.com/...")
        name = ""
    only = entry.get("words_only", False)
    if not isinstance(only, bool):
        raise ConfigError(f"{path}: {entry['source']}:{entry['board']}: words_only is true or false, got {only!r}")
    if only and not words:
        raise ConfigError(f"{path}: {entry['source']}:{entry['board']}: words_only needs search_words to read by")
    return Board(str(entry["source"]), str(entry["board"]), name, careers, dict(own), pages, words, only)


def _search_words(raw, entry: dict, path: Path) -> tuple[str, ...]:
    """search_words: a word or a list of them ([AI, security automation]), each said once whatever its case."""
    if raw is None or raw == []:
        return ()
    where = f"{path}: {entry['source']}:{entry['board']}"
    source = SOURCES.get(entry["source"])
    if not (source and source.word_search):
        takes = ", ".join(n for n, s in SOURCES.items() if s.word_search)
        raise ConfigError(f"{where}: search_words is for a board with a search of its own ({takes})")
    listed = [raw] if isinstance(raw, str) else raw
    if isinstance(listed, list):
        words = [" ".join(w.split()) for w in _texts(listed, f"{entry['source']}:{entry['board']}: search_words", path)]
    if not isinstance(listed, list) or any(isinstance(w, (list, dict, type(None))) for w in listed) or not all(words):
        raise ConfigError(f"{where}: search_words are words to search the board for, such as "
                          f"[AI, security automation], got {raw!r:.80}")
    seen: dict[str, str] = {}
    for w in words:
        seen.setdefault(w.lower(), w)
    once = tuple(seen.values())
    if len(once) > MAX_SEARCH_WORDS:
        raise ConfigError(f"{where}: at most {MAX_SEARCH_WORDS} search_words (each is a search of its own, at every "
                          f"check), got {len(once)}")
    return once


def _texts(raw, name: str, path: Path) -> list[str]:
    """A list of text values (focus, employer...) as strings. A boolean in it is a word YAML misread (a company
    called On, a pattern no): refused by name, with the fix, rather than turned into "True"."""
    out = []
    for x in raw or []:
        if isinstance(x, bool):
            raise ConfigError(f"{path}: {name} holds text, got {x!r}{quote_hint(x)}")
        out.append(str(x))
    return out


def _company_names(raw, name: str, path: Path) -> list[str]:
    """A list of company names (staffing_firms), trimmed, each with a name left once case, punctuation and "Inc." are
    set aside (see dupes.company_key). A boolean in it is a word YAML misread (a company called On): refused by name."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ConfigError(f"{path}: {name} is a list of company names, such as [Globex Staffing], got {raw!r:.80}")
    names = [s for e in _texts(raw, name, path) if (s := e.strip())]
    if (any(isinstance(e, (list, dict)) for e in raw) or len(names) != len(raw)
            or not all(dupes.company_key(n) for n in names)):
        raise ConfigError(f"{path}: {name} is a list of company names, such as [Globex Staffing], got {raw!r:.80}")
    return names


def _focus(raw, path: Path) -> list[str]:
    """focus: title regexes for the work you want most ("security", "\\bai\\b"): a job whose title matches one
    leads Today and the scoring line, ahead of better scores outside it; one that matches more leads one that
    matches fewer."""
    focus = [raw] if isinstance(raw, str) else _texts(raw, "focus", path)
    for x in focus:
        try:
            re.compile(x)
        except re.error as e:
            raise ConfigError(f"{path}: focus: {x!r} isn't a regex: {e}") from None
    return focus


def _tracks(raw, base: dict, path: Path) -> list[tuple[list[str], Filters]]:
    """tracks: a list of {titles: [regex, ...], filters: {...}}: a job whose title matches one of a track's titles
    is judged by the watchlist's filters with the track's replacing them one by one, like a board's own."""
    out = []
    for n, t in enumerate(raw or [], 1):
        where = f"{path}: tracks entry {n}"
        if not isinstance(t, dict) or set(t) - {"name", "titles", "filters"} or not t.get("titles"):
            raise ConfigError(f"{where} looks like {{titles: ['\\badjunct\\b'], filters: {{min_salary: 0}}}}, "
                              f"got {t!r:.80}")
        titles = [t["titles"]] if isinstance(t["titles"], str) else [str(x) for x in t["titles"]]
        for x in titles:
            try:
                re.compile(x)
            except re.error as e:
                raise ConfigError(f"{where}: {x!r} isn't a regex: {e}") from None
        own = t.get("filters") or {}
        if not isinstance(own, dict) or (unknown := set(own) - set(Filters.__dataclass_fields__)):
            raise ConfigError(f"{where}: filters are settings like the watchlist's own"
                              + (f"; unknown: {', '.join(sorted(map(str, unknown)))}" if isinstance(own, dict)
                                 else f", got {own!r:.80}"))
        try:
            out.append((titles, Filters.from_dict({**base, **own})))
        except (TypeError, ValueError) as e:
            raise ConfigError(f"{where}: {e}") from None
    return out


def _item(b: Board) -> str | dict:
    """A board as the watchlist writes it: "greenhouse:stripe", or a mapping when it has a name, careers link or
    filters of its own."""
    if not (b.name or b.careers or b.filters or b.max_pages or b.search_words):
        return b.entry
    return {"source": b.source, "board": b.board, **({"name": b.name} if b.name else {}),
            **({"careers": b.careers} if b.careers else {}), **({"filters": b.filters} if b.filters else {}),
            **({"max_pages": b.max_pages} if b.max_pages else {}),
            **({"search_words": list(b.search_words)} if b.search_words else {}),
            **({"words_only": True} if b.words_only and b.search_words else {})}


FETCH_EVERY = timedelta(hours=6)  # fetch_every's default
FETCH_LEAST = timedelta(hours=1)  # every check asks every board again: no more often than this
_OFF = ("0", "off", "no", "never", "false")
_EVERY = re.compile(r"(\d+(?:\.\d+)?)\s*(m|mins?|minutes?|h|hrs?|hours?|d|days?)?", re.I)


def duration(raw) -> timedelta | None:
    """"6h", "90m", "1d", or a number of hours, as a timedelta; None if it isn't one."""
    if not (m := _EVERY.fullmatch(str(raw).strip())):
        return None
    n, unit = float(m.group(1)), (m.group(2) or "h")[0].lower()
    return timedelta(minutes=n) if unit == "m" else timedelta(days=n) if unit == "d" else timedelta(hours=n)


def _every(raw, path: Path) -> timedelta | None:
    """fetch_every: "6h", "90m", "1d", or a number of hours; 0 or off: never (YAML reads a bare off as false)."""
    if raw is None:
        return FETCH_EVERY
    if raw is False or str(raw).strip().lower() in _OFF:
        return None
    every = duration(raw) if not isinstance(raw, bool) else None
    if every is None:
        raise ConfigError(f"{path}: fetch_every looks like 6h, 90m or 1d (or off), got {raw!r}")
    if not every:
        return None
    if every < FETCH_LEAST:
        raise ConfigError(f"{path}: fetch_every must be at least 1h (each check asks every board again), "
                          f"got {raw!r}")
    return every


_CLOCK = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.I)


def _at(raw, path: Path) -> tuple[time, ...]:
    """fetch_every as times of day: "8am, 2pm, 8pm", "08:00, 14:00, 20:00" or a list of them; () when it's an
    interval. A list in YAML may come as numbers: 8 is 8 o'clock, and an unquoted 14:00 reads as 840 (minutes)."""
    if isinstance(raw, (list, tuple)):
        items = list(raw)
    elif isinstance(raw, str) and re.search(r"am|pm|:", raw, re.I):
        items = [p for p in re.split(r"[,\s]+(?![ap]m)", raw.strip()) if p]
    else:
        return ()
    times = []
    for item in items:
        if isinstance(item, int) and not isinstance(item, bool):
            hour, minute = (item, 0) if item < 24 else divmod(item, 60)
        elif (m := _CLOCK.fullmatch(str(item).strip())):
            hour, minute = int(m.group(1)), int(m.group(2) or 0)
            if m.group(3):
                hour = hour % 12 + (12 if m.group(3).lower() == "pm" else 0) if 1 <= hour <= 12 else 99
        else:
            hour = minute = 99
        if not (0 <= hour < 24 and 0 <= minute < 60):
            raise ConfigError(f"{path}: fetch_every's times look like 8am, 2pm, 8pm or 08:00, 14:00, got {item!r}")
        times.append(time(hour, minute))
    if not times:
        raise ConfigError(f"{path}: fetch_every lists no times, got {raw!r}")
    return tuple(sorted(set(times)))


def _path(value, base: Path) -> Path:
    p = Path(os.path.expandvars(str(value))).expanduser()
    return p if p.is_absolute() else base / p


def find_config(explicit: str | Path | None = None) -> Path:
    candidates = [Path(explicit)] if explicit else (
        [Path(os.environ["JOBWATCH_CONFIG"])] if os.environ.get("JOBWATCH_CONFIG") else list(DEFAULT_PATHS))
    for p in candidates:
        p = p.expanduser()
        if p.is_file():
            return p
    raise ConfigError(f"no config found (looked for {', '.join(map(str, candidates))}); "
                      "create one with `jobwatch init`")


def locate(explicit: str | Path | None = None) -> Path:
    """The watchlist to use, even if it doesn't exist yet (then: where a new one goes)."""
    try:
        return find_config(explicit)
    except ConfigError:
        if explicit or os.environ.get("JOBWATCH_CONFIG"):
            return Path(explicit or os.environ["JOBWATCH_CONFIG"]).expanduser()
        return DEFAULT_PATHS[1]


SETTINGS = ("companies", "filters", "staffing_firms", "not_staffing_firms", "keywords", "focus", "resume",
            "connections", "connections_skip", "employer", "stories", "resume_kit", "scoring",
            "chat", "prep", "reply", "llm", "prepare",
            "learning", "display", "pace", "calendar", "morning", "notify", "pay", "comps", "goals", "applicant",
            "alerts",
            "suggestions", "slow_boards", "ui", "incoming", "speech", "fetch_every", "follow_ups", "autoread",
            "apply_next", "knockouts", "updates", "ats")
TIMELINES = ("week", "month", "quarter", "any")  # this week, this month, the next few months, no rush
THEMES = ("system", "light", "dark")          # the page's colors; system follows the computer's setting
WIDTHS = ("standard", "wide", "full")         # how wide the page grows on a big monitor
STYLES = ("vivid", "calm", "mono")            # full colour, soft and muted, or black, white and greys
# The page's look (Settings → UI), each on by default: display.<name>, true or false, and what it turns on.
# display.mascot is the one the Chrome extension reads too (/ext/ping's look).
LOOK = {"mascot": "Pip, the page's mascot", "gloss": "the shine on buttons, chips and cards",
        "animations": "motion on the page", "tips": "the rotating tips on loading panels"}
# A company's page lists the open roles you haven't acted on that pass every filter Today uses (matches), or all
# of them (all). Postings you queued, applied to or skipped are listed either way.
COMPANY_VIEWS = ("matches", "all")
# How the page lists jobs (display.list, also the Cards/Table switch over the list): cards, or a plain table.
LIST_VIEWS = ("cards", "table")


def _command(value, path: Path) -> str:
    """resume_kit: the command to run, as text ("~/tools/resume-kit/.venv/bin/resume"); unset: "" (`resume` on PATH)."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ConfigError(f"{path}: resume_kit is the resume-kit command, as text, got {value!r}")
    return value.strip()


def _near(learning: dict, filters: Filters) -> str:
    """The city for nearby programs: as set, else the first place in the location filter that isn't remote."""
    if "near" in learning:
        if isinstance(learning["near"], bool):
            raise ConfigError(f"learning.near is a city, got {learning['near']!r}{quote_hint(learning['near'])}")
        return str(learning["near"] or "").strip()
    return next((loc.strip() for loc in filters.locations if loc.strip() and "remote" not in loc.lower()
                 and not re.search(r"[\\^$*+?()[\]{}|]", loc)), "")


HEADER = "# jobwatch watchlist, saved by jobwatch. Docs: https://github.com/vinayvobbili/jobwatch\n"


def _round_trip(text: str):
    """A reader-writer for this file that keeps its comments, quotes and indentation (ruamel.yaml's round trip)."""
    dash = (load_yaml_guess_indent(text)[2] or 0) if text.strip() else 0  # where list dashes sit under their key
    rt = YAML()
    rt.preserve_quotes = True
    rt.width = 4096  # never re-wrap a long line
    rt.indent(mapping=2, sequence=dash + 2, offset=dash)
    return rt


def _misread(text) -> bool:
    """Whether this text, written bare, reads back as something else: No, off and NO as false, 2 as a number,
    null as nothing. ruamel (YAML 1.2) writes No bare, but the reader of this file (PyYAML, YAML 1.1) takes it
    for false, so the settings page's own save would break the file it just wrote."""
    if not isinstance(text, str) or "\n" in text or not text.strip():
        return False
    try:
        return yaml.safe_load(text) != text
    except yaml.YAMLError:
        return False


def _fresh(value):
    """A new value as the round trip writes it: text of several lines (an edited prompt) as a block, text a bare
    reader would misread (No, off, NO) in double quotes."""
    if isinstance(value, dict):
        return {(DoubleQuotedScalarString(k) if _misread(k) else k): _fresh(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_fresh(v) for v in value]
    if _misread(value):
        return DoubleQuotedScalarString(value)
    return LiteralScalarString(value) if isinstance(value, str) and "\n" in value else value


def _same_scalar(old, new) -> bool:
    if _misread(new) and type(old) is str:  # kept bare, a misread word stays a trap: rewrite it quoted
        return False
    return (old == new and isinstance(old, bool) == isinstance(new, bool)
            and isinstance(old, str) == isinstance(new, str))


def _merge(old, new):
    """new, written into old's place: what didn't change keeps its comments and layout, and so does the rest
    around what did."""
    if isinstance(old, CommentedMap) and isinstance(new, dict):
        for key in [k for k in old if k not in new]:
            del old[key]
        for key, value in new.items():
            old[key] = _merge(old[key], value) if key in old else _fresh(value)
        return old
    if isinstance(old, CommentedSeq) and isinstance(new, list):
        if old == new:
            return old
        seq, used = CommentedSeq(), set()
        if old.fa.flow_style():  # [remote, Denver] stays on one line
            seq.fa.set_flow_style()
        for value in new:  # an item kept keeps its own comment; a new one comes as given
            at = next((i for i, item in enumerate(old) if i not in used and item == value), None)
            if at is None:
                seq.append(_fresh(value))
                continue
            used.add(at)
            seq.append(old[at])
            if at in old.ca.items:  # after the append: append moves comments at or past its index on by one
                seq.ca.items[len(seq) - 1] = old.ca.items[at]
        seq.ca.comment = old.ca.comment
        return seq
    if not isinstance(new, (dict, list)) and _same_scalar(old, new):
        return old
    return _fresh(new)


def _sections(rt, text: str) -> tuple[str, dict[str, str]]:
    """The file's text before its first key (a header), and each top-level key's own lines, in order."""
    data = rt.load(text) if text.strip() else None
    if not isinstance(data, CommentedMap) or not data:
        return text, {}
    lines = text.splitlines(keepends=True)
    starts = sorted((data.lc.key(key)[0], key) for key in data)
    ends = [line for line, _ in starts[1:]] + [len(lines)]
    return "".join(lines[:starts[0][0]]), {key: "".join(lines[start:end])
                                           for (start, key), end in zip(starts, ends, strict=True)}


def _means(section: str):
    try:
        return yaml.safe_load(section)
    except yaml.YAMLError:
        return section


def _splice(rt, old_text: str, new_text: str) -> str:
    """new_text, but each section that means what it did before keeps its old lines byte for byte, so a value
    wrapped or quoted by hand (or by an older jobwatch) isn't rewritten when it didn't change."""
    head, old = _sections(rt, old_text)
    _, new = _sections(rt, new_text)
    kept = [old[key] if key in old and _means(old[key]) == _means(section) else section for key, section in new.items()]
    return head + "".join(s if s.endswith("\n") else s + "\n" for s in kept)


# One read-modify-write of a watchlist at a time in this process: a save, or a board added by a check for new jobs
# (suggest.auto_watch) while the page saves a setting. Each reads the file afresh under it, so neither writes back
# what the other changed. Held only around the file's read and write, never over network work; reentrant, so a caller
# can hold it around its own check and a save (the page's file_version check, see web.App.post_settings).
WRITING = threading.RLock()


def _one_writer(fn):
    @functools.wraps(fn)
    def held(*args, **kwargs):
        with WRITING:
            return fn(*args, **kwargs)
    return held


@_one_writer
def save(path: Path, settings: dict) -> Config:
    """Update the watchlist's settings (other keys, such as state, are kept) and write it.

    The new file is checked before it replaces the old one, which is kept as <name>.bak.
    Comments, quotes and indentation in a hand-written file are kept; only the changed values change.
    A file this creates may get state: and cache: of its own (see gets_own_data)."""
    unknown = set(settings) - set(SETTINGS)
    if unknown:
        raise ConfigError(f"unknown setting(s): {', '.join(sorted(unknown))}")
    old_text = path.read_text(encoding="utf-8") if path.is_file() else ""
    rt = _round_trip(old_text)
    raw = rt.load(old_text) if old_text.strip() else None
    if not isinstance(raw, CommentedMap):
        raw = CommentedMap()
    for key, value in settings.items():
        if value in (None, "", [], {}):
            raw.pop(key, None)
        else:
            raw[key] = _merge(raw[key], value) if key in raw else _fresh(value)
    if gets_own_data(path):
        for key, value in _own_settings(path).items():
            raw[key] = _fresh(value)
        raw.yaml_set_comment_before_after_key("state", before=OWN_DATA_COMMENT)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = io.StringIO()
    rt.dump(raw, out)
    text = _splice(rt, old_text, out.getvalue()) if raw else out.getvalue()
    if not old_text.lstrip().startswith("#"):
        text = HEADER + text
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(text, encoding="utf-8")
    try:
        cfg = load(tmp)
    except ConfigError as e:
        tmp.unlink()
        raise ConfigError(str(e).replace(str(tmp), str(path))) from None
    except Exception:
        tmp.unlink()
        raise
    if path.is_file():  # copied, not moved: a request reading the watchlist meanwhile always finds one
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    tmp.replace(path)
    cfg.path = path
    return cfg


def _companies(path: Path) -> list:
    return list(((yaml.safe_load(path.read_text()) or {}) if path.is_file() else {}).get("companies") or [])


def _same(entry, board: Board, path: Path) -> bool:
    b = _board(entry, path, strict=False)
    return (b.source, b.board) == (board.source, board.board)


@_one_writer
def add_board(path: Path, entry: str, name: str = "", careers: str = "",
              search_words: list[str] | None = None) -> Config:
    """Add a board ("greenhouse:stripe", as find_board gives it) to the watchlist, creating the file if needed.
    careers: the company's own careers site, for a board whose hosted job pages are offline. search_words: words its
    own search is asked for too (None: left as they are; []: none). Adding one that's already there only updates its
    name, careers link and search words, when given; the rest of its entry is kept. Where the job system ignores letter
    case (sources.CASE_BLIND), an entry differing only in that is already there: it keeps its spelling and its name."""
    # checks the careers link and the search words too
    new = _board({"board": entry, "careers": careers, "search_words": search_words}, path)
    companies = _companies(path)
    at = next((i for i, e in enumerate(companies) if _same(e, new, path)), None)
    respelled = at is None
    if respelled:
        at = next((i for i, e in enumerate(companies)
                   if entry_key(_board(e, path, strict=False).entry) == entry_key(new.entry)), None)
    if at is None:
        companies.append(_item(Board(new.source, new.board, name, new.careers, search_words=new.search_words)))
    elif name or new.careers or search_words is not None:
        old = _board(companies[at], path, strict=False)
        name = old.name if respelled else name or old.name
        companies[at] = _item(Board(old.source, old.board, name, new.careers or old.careers, old.filters,
                                    old.max_pages, old.search_words if search_words is None else new.search_words,
                                    old.words_only))
    return save(path, {"companies": companies})


@_one_writer
def keep_looking(path: Path, name: str) -> Config:
    """Name a company on suggestions.watch_always: one whose board jobwatch couldn't find or can't read yet. Its jobs
    are added by link or pasted text meanwhile, and each check looks for its board again (suggest.auto_watch), from
    its name and from the links of the jobs added. Naming one that's there already changes nothing."""
    name = " ".join(name.split())
    if not name:
        raise ConfigError("Say which company.")
    raw = (yaml.safe_load(path.read_text()) or {}) if path.is_file() else {}
    sug = dict(raw.get("suggestions") or {})
    always = list(sug.get("watch_always") or [])
    if any(str(n).casefold() == name.casefold() for n in always):
        return load(path)
    return save(path, {"suggestions": {**sug, "watch_always": [*always, name]}})


@_one_writer
def set_search_words(path: Path, entry: str, words: list[str]) -> Config:
    """Replace a watched board's search_words ([]: take them off); the rest of its entry is kept."""
    wanted = _board(entry, path, strict=False)
    if not any(_same(e, wanted, path) for e in _companies(path)):
        raise ConfigError(f"{entry!r} isn't on the watchlist")
    return add_board(path, entry, search_words=list(words))


@_one_writer
def remove_board(path: Path, entry: str) -> Config:
    """Take a board ("greenhouse:stripe") off the watchlist. Jobs already recorded from it are kept.
    One from a source this version doesn't know can be taken off too."""
    gone = _board(entry, path, strict=False)
    companies = _companies(path)
    kept = [e for e in companies if not _same(e, gone, path)]
    if len(kept) == len(companies):
        raise ConfigError(f"{entry!r} isn't on the watchlist")
    return save(path, {"companies": kept})


@_one_writer
def mark_staffing(path: Path, name: str, on: bool | None = True) -> tuple[Config, bool]:
    """Say a company is a staffing firm (on: the watchlist's staffing_firms list) or isn't one (False: the
    not_staffing_firms list, which turns jobwatch's guess off for it), or neither (None: off both, so only the guess
    is left); the name is the company as a card shows it. Matched on the normalised name (dupes.company_key: case,
    punctuation and "Inc." aside), so "initech, inc." marks or unmarks "Initech". Returns the new config and whether
    the file changed: saying what is already said changes nothing. The file keeps its comments and layout (see
    save)."""
    name = name.strip()
    key = dupes.company_key(name)
    if not key:
        raise ConfigError("Say which company.")
    raw = (yaml.safe_load(path.read_text()) or {}) if path.is_file() else {}
    changes = {}
    for setting, wanted in (("staffing_firms", on is True), ("not_staffing_firms", on is False)):
        have = list(raw.get(setting) or [])
        if wanted != any(dupes.company_key(str(n)) == key for n in have):
            changes[setting] = [*have, name] if wanted else [n for n in have if dupes.company_key(str(n)) != key]
    if not changes:
        return (load(path) if path.is_file() else Config(path=path, boards=[], state=new_state(path))), False
    return save(path, changes), True


def load(explicit: str | Path | None = None) -> Config:
    path = find_config(explicit)
    raw = yaml.safe_load(path.read_text()) or {}
    base = path.parent
    try:
        filters = Filters.from_dict(raw.get("filters"))
    except (TypeError, ValueError) as e:
        raise ConfigError(f"{path}: {e}") from None
    scoring = raw.get("scoring") or {}
    providers = _providers(scoring.get("providers"), path)
    known = (*BACKENDS, *(p.name for p in providers))
    backend = scoring.get("backend") or "local"
    if backend not in known:
        raise ConfigError(f"{path}: scoring.backend must be one of {', '.join(known)}, got {backend!r}")
    if backend in (p.name for p in providers) and not str(scoring.get("model") or "").strip():
        raise ConfigError(f"{path}: scoring.backend {backend} is an API from scoring.providers: set scoring.model")
    # On by default only for the on-device model: with Claude every score is a paid API call.
    auto_score = scoring.get("auto", backend == "local")
    if not isinstance(auto_score, bool):
        raise ConfigError(f"{path}: scoring.auto must be true or false, got {auto_score!r}")
    batch_api = scoring.get("batch_api", False)
    if not isinstance(batch_api, bool):
        raise ConfigError(f"{path}: scoring.batch_api must be true or false, got {batch_api!r}")
    fallback = scoring.get("fallback") or []
    fallback = [fallback] if isinstance(fallback, str) else fallback
    # Claude scores first with scoring.backend: claude, or with a credit Claude entry in fallback (an API credit that
    # ends or renews monthly), which runs ahead of scoring.backend. Whether that entry has ended is a matter for run
    # time: a date past must not make the watchlist unreadable.
    if batch_api and backend != "claude" and not any(
            isinstance(b, str) and is_credit_entry(b) and fallback_entry(b)[0] == "claude" for b in fallback):
        raise ConfigError(f"{path}: scoring.batch_api is for Claude's Batches API: it needs Claude to score first, "
                          f"with scoring.backend: claude or a claude credit entry in scoring.fallback "
                          f"(claude:<model> until YYYY-MM-DD, or monthly DAY), not {backend}")
    others = ", ".join(b for b in known if b != backend)
    main_model = str(scoring.get("model") or "").strip()

    def same_as_main(entry: str) -> bool:
        b, m = fallback_entry(entry)
        return b == backend and (not m or m == main_model)

    if (not isinstance(fallback, list) or any(not isinstance(b, str) for b in fallback)
            or any(fallback_entry(b)[0] not in known or same_as_main(b) for b in fallback)
            or len({fallback_entry(b) for b in fallback}) != len(fallback)):
        raise ConfigError(f"{path}: scoring.fallback is a backend other than scoring.backend ({others}), or a "
                          f"backend:model (agy:gemini-3.8-flash-medium, even scoring.backend's with another model), or "
                          f"a list of them in the order to try, or left out, got {scoring.get('fallback')!r}")
    named = {p.name for p in providers}
    if bare := [b for b in fallback if fallback_entry(b)[0] in named and not fallback_entry(b)[1]]:
        raise ConfigError(f"{path}: scoring.fallback entry {bare[0]!r} is an API from scoring.providers: "
                          f"name its model, as {bare[0]}:<model>")
    fallback = [credit_entry(b) if is_credit_entry(b) else ":".join(p for p in fallback_entry(b) if p)
                for b in fallback]
    credit = scoring.get("credit") or {}
    if not isinstance(credit, dict) or set(credit) - {"daily_usd", "total_usd", "monthly_usd"}:
        raise ConfigError(f"{path}: scoring.credit is {{daily_usd: 3, total_usd: 90}} (an entry that ends) or "
                          "{daily_usd: 3, monthly_usd: 90} (a monthly one): the dollars a credit entry in "
                          f"scoring.fallback may spend a day and in all or each cycle, got {scoring.get('credit')!r}")
    credit_caps = [_dollars(credit.get(k, d), f"scoring.credit.{k}", path)
                   for k, d in (("daily_usd", CREDIT_DAILY_USD), ("total_usd", CREDIT_TOTAL_USD),
                                ("monthly_usd", CREDIT_MONTHLY_USD))]
    credits = [b for b in fallback if is_credit_entry(b)]
    monthly = [b for b in credits if renews_day(b)]
    if monthly and len(credits) > 1:  # one ledger: a second credit's spend couldn't be told apart
        raise ConfigError(f"{path}: scoring.fallback takes one credit entry when it is monthly, got {credits}")
    if monthly and "total_usd" in credit:
        raise ConfigError(f"{path}: scoring.credit.total_usd is for a credit that ends; a monthly credit is capped "
                          "by scoring.credit.monthly_usd, in each cycle")
    if "monthly_usd" in credit and not monthly:
        raise ConfigError(f"{path}: scoring.credit.monthly_usd is for a monthly entry in scoring.fallback "
                          "(claude:<model> monthly DAY)")
    same_as = scoring.get("same_as") or []
    same_as = [same_as] if isinstance(same_as, str) else same_as
    if not isinstance(same_as, list) or any(not isinstance(s, str) or fallback_entry(s)[0] not in known
                                            or not fallback_entry(s)[1] for s in same_as):
        raise ConfigError(f"{path}: scoring.same_as is a backend:model (claude:claude-sonnet-5-5) whose scores count "
                          f"as scoring.backend's, or a list of them, got {scoring.get('same_as')!r}")
    same_as = [":".join(fallback_entry(s)) for s in same_as]
    score_context = str(scoring.get("context") or "resume")
    if score_context not in SCORE_CONTEXTS:
        raise ConfigError(f"{path}: scoring.context is what the fit scorer reads about you: "
                          f"{', '.join(SCORE_CONTEXTS)} (see `jobwatch scores --show-context`), got {score_context!r}")
    context_deny = _texts(scoring.get("context_deny"), "scoring.context_deny", path)
    learning = raw.get("learning") or {}
    timeline = str(learning.get("timeline", "quarter"))
    if timeline not in TIMELINES:
        raise ConfigError(f"{path}: learning.timeline must be one of {', '.join(TIMELINES)}, got {timeline!r}")
    display = raw.get("display") or {}
    theme, width = str(display.get("theme", "system")), str(display.get("width", "standard"))
    if theme not in THEMES:
        raise ConfigError(f"{path}: display.theme must be one of {', '.join(THEMES)}, got {theme!r}")
    if width not in WIDTHS:
        raise ConfigError(f"{path}: display.width must be one of {', '.join(WIDTHS)}, got {width!r}")
    style = str(display.get("style", "vivid"))
    if style not in STYLES:
        raise ConfigError(f"{path}: display.style must be one of {', '.join(STYLES)}, got {style!r}")
    list_view = str(display.get("list", "cards"))
    if list_view not in LIST_VIEWS:
        raise ConfigError(f"{path}: display.list must be one of {', '.join(LIST_VIEWS)}, got {list_view!r}")
    today =_whole(display.get("today", 10), "display.today", path, "0 shows every match")
    chips = display.get("today_defaults") or {}
    if not isinstance(chips, dict) or set(chips) - {"fit", "pay", "posted"}:
        raise ConfigError(f"{path}: display.today_defaults is {{fit: 80, pay: 175000, posted: 7}}, got {chips!r}")
    today_posted = _whole(chips.get("posted", Config.today_posted), "display.today_defaults.posted", path,
                          "0 starts on Any")
    today_fit = _whole(chips.get("fit", 0), "display.today_defaults.fit", path, "0 starts on Any")
    today_pay = _whole(chips.get("pay", 0), "display.today_defaults.pay", path, "0 starts on Any")
    story_fit = display.get("story_fit", False)
    if not isinstance(story_fit, bool):
        raise ConfigError(f"{path}: display.story_fit is true (count your stories toward must-haves and the fit "
                          f"minimum) or false, got {story_fit!r}")
    look = {k: display.get(k, True) for k in LOOK}  # each on unless set to false
    for k, v in look.items():
        if not isinstance(v, bool):
            raise ConfigError(f"{path}: display.{k} is true ({LOOK[k]}) or false, got {v!r}")
    company_view = str(display.get("company", "matches"))
    if company_view not in COMPANY_VIEWS:
        raise ConfigError(f"{path}: display.company must be one of {', '.join(COMPANY_VIEWS)}, got {company_view!r}")
    listed = [_board(e, path, strict=False) for e in raw.get("companies") or []]
    dupes = {b for b in listed if listed.count(b) > 1}
    if dupes:
        raise ConfigError(f"{path}: listed twice: {', '.join(f'{b.source}:{b.board}' for b in dupes)}")
    alerts = raw.get("alerts") or {}
    if not isinstance(alerts, dict) or set(alerts) - {"imap"}:
        raise ConfigError(f"{path}: alerts has one setting, imap (see {GUIDE}/applying.md#job-alert-emails)")
    boards = [b for b in listed if b.source in SOURCES]
    own: dict[tuple[str, str], Filters] = {}
    for b in boards:
        if b.filters:  # the board's settings replace the watchlist's, one by one
            try:
                own[(b.source, b.board)] = Filters.from_dict({**(raw.get("filters") or {}), **b.filters})
            except (TypeError, ValueError) as e:
                raise ConfigError(f"{path}: {b.entry}: {e}") from None
    employer = _texts([raw["employer"]] if isinstance(raw.get("employer"), (str, bool)) else raw.get("employer"),
                      "employer", path)
    connections_skip = _texts(raw.get("connections_skip"), "connections_skip", path)
    staffing = _company_names(raw.get("staffing_firms"), "staffing_firms", path)
    not_staffing = _company_names(raw.get("not_staffing_firms"), "not_staffing_firms", path)
    tracks = _tracks(raw.get("tracks"), raw.get("filters") or {}, path)
    goals = _goals(raw.get("goals"), path)
    for f in (filters, *own.values(), *(t[1] for t in tracks)):  # every filter set knows who you marked
        f.staffing_firms = list(staffing)
        f.not_staffing_firms = list(not_staffing)
        f.returning = goals.returning
    cfg = Config(
        path=path, boards=boards, unknown=[b for b in listed if b.source not in SOURCES], filters=filters,
        board_filters=own, tracks=tracks,
        keywords={str(k): float(v) for k, v in (raw.get("keywords") or {}).items()},
        focus=_focus(raw.get("focus"), path),
        resume=_path(raw["resume"], base) if raw.get("resume") else None,
        connections=_path(raw["connections"], base) if raw.get("connections") else None,
        connections_skip=[s for e in connections_skip if (s := e.strip())],
        employer=[s for e in employer if (s := e.strip())],
        stories=_path(raw["stories"], base) if raw.get("stories") else None,
        resume_kit=_command(raw.get("resume_kit"), path),
        backend=backend, score_providers=providers, score_model=str(scoring.get("model") or "").strip(),
        score_top=_whole(scoring.get("top", 0), "scoring.top", path, "0 scores none when the digest is made"),
        auto_score=auto_score, prompts=_prompts(scoring.get("prompts"), path),
        score_context=score_context, context_deny=tuple(s for e in context_deny if (s := e.strip())),
        score_batch=_whole(scoring.get("batch", 10), "scoring.batch", path, "0 scores everything in one go"),
        score_batch_api=batch_api,
        score_rest=_whole(scoring.get("rest", 10), "scoring.rest", path, "0 rests not at all"),
        unload_after=_whole(scoring.get("unload_after", 5), "scoring.unload_after", path, "0 keeps the model loaded"),
        api_keychain=str(scoring.get("keychain") or "").strip(), score_fallback=tuple(fallback),
        score_same_as=tuple(same_as), score_credit_daily=credit_caps[0], score_credit_total=credit_caps[1],
        score_credit_monthly=credit_caps[2],
        api_key_command=str(scoring.get("key_command") or "").strip(),
        agy_model=str(scoring.get("agy_model") or "").strip(),
        score_daily=_whole(scoring.get("daily", 0), "scoring.daily", path, "0 sets no daily limit"),
        score_per_company=_whole(scoring.get("per_company", 0), "scoring.per_company", path,
                                 "0 sets no cap per company"),
        score_workers=max(1, _whole(scoring.get("workers", 4), "scoring.workers", path, "1 makes one call at a time")),
        chat=_chat(raw.get("chat"), backend, path, str(scoring.get("keychain") or "").strip(),
                   str(scoring.get("key_command") or "").strip()),
        prep=_prep(raw.get("prep"), path), reply=_reply(raw.get("reply"), path), llm=_llm(raw.get("llm"), path),
        prepare=_prepare(raw.get("prepare"), path),
        timeline=timeline, near=_near(learning, filters),
        learn_jobs=_whole(learning.get("jobs", 5), "learning.jobs", path, "0 lists none"),
        suggest=_suggestions(raw.get("suggestions"), path),
        slow_boards=_slow_boards(raw.get("slow_boards"), path), ui=_ui(raw.get("ui"), path),
        incoming=_incoming(raw.get("incoming"), path),
        theme=theme, width=width, style=style, today=today, today_fit=today_fit, today_pay=today_pay,
        today_posted=today_posted, age_decay=_age_decay(display.get("age_decay"), path), company_view=company_view,
        list_view=list_view,
        story_fit=story_fit, **look,
        pace=_pace(raw.get("pace"), path), calendar=_calendar(raw.get("calendar"), path),
        morning=_morning(raw.get("morning"), path), notify=_notify(raw.get("notify"), path),
        quiet=_quiet(raw.get("quiet"), path), apply_next=_apply_next(raw.get("apply_next"), path),
        knockouts=_knockouts(raw.get("knockouts"), path), updates=_updates(raw.get("updates"), path),
        autoread=_autoread(raw.get("autoread"), path),
        ats_auto_add=_ats_auto_add(raw.get("ats"), path),
        follow_ups=_follow_ups(raw.get("follow_ups"), path),
        speech=_speech(raw.get("speech"), path),
        state=_path(raw["state"], base) if raw.get("state") else DEFAULT_STATE,
        cache=_path(raw["cache"], base) if raw.get("cache") else DEFAULT_CACHE,
        imap=_imap(alerts.get("imap"), path), pay=_pay(raw.get("pay"), path),
        comps=_comps(raw.get("comps"), path), goals=goals,
        applicant=_applicant(raw.get("applicant"), path),
        fetch_every=None if (at := _at(raw.get("fetch_every"), path)) else _every(raw.get("fetch_every"), path),
        fetch_at=at,
    )
    from . import promptfiles  # the prompts it reads import this module
    cfg = promptfiles.overlay(cfg)
    return _scoring_by_order(cfg) if cfg.llm.order else cfg


def defaults() -> dict:
    """What each setting is when the watchlist leaves it out, as Settings shows it (by section, as written)."""
    imap = Imap("", "")
    return {"scoring": {"backend": "local", "top": 0, "context": "resume"},
            "chat": {k: v for k, v in asdict(Chat()).items()
                     if k not in ("backend", "prompt", "keychain", "key_command")},
            "learning": {"timeline": "quarter", "jobs": Config.learn_jobs},
            "display": {"theme": "system", "width": "standard", "style": "vivid", "today": Config.today,
                        "company": "matches", "list": "cards", "story_fit": False, **dict.fromkeys(LOOK, True),
                        "today_defaults": {"posted": Config.today_posted}, "age_decay": asdict(AgeDecay())},
            "pace": asdict(Pace()),
            "autoread": asdict(AutoRead()),
            "calendar": asdict(Calendar()),
            "morning": asdict(Morning()),
            "notify": asdict(Notify()),
            "knockouts": asdict(Knockouts()),
            "updates": asdict(Updates()),
            "speech": asdict(Speech()),
            "incoming": {"sources": dict.fromkeys(INCOMING_SOURCES, True), "gmail_account": ""},
            "pay": {k: v for k, v in asdict(Pay()).items()
                    if k not in ("years", "target", "target_max", "target_total", "target_total_max", "floor")},
            "comps": {"weights": dict(COMP_WEIGHTS)},
            "goals": {"track": Goals.track},
            "applicant": {k: v for k, v in asdict(Applicant()).items() if v},
            "suggestions": asdict(Suggestions()),
            "alerts": {"imap": {"port": imap.port, "folder": imap.folder, "days": imap.days,
                                "senders": list(imap.senders), "mark_read": imap.mark_read}},
            "fetch_every": "6h", "state": str(DEFAULT_STATE), "cache": str(DEFAULT_CACHE)}


EXAMPLE = """\
# jobwatch watchlist. Docs: https://github.com/vinayvobbili/jobwatch
#
# Watch a company's board with:  jobwatch find --add "Company Name"   (or paste a careers/job link)

companies:
  - lever:spotify   # a real board, so the first `jobwatch run` shows something; take it off when you add yours
  # - greenhouse:globex                          # the entries `jobwatch find` prints go here
  # - {source: greenhouse, board: stripe, name: Stripe}
  # - {board: ashby:acme, careers: https://acme.example/careers}   # its Ashby pages are offline: link here
  # - {board: greenhouse:initech, filters: {titles: [adjunct, instructor], min_salary: 0}}  # its own filters
  # - {board: workday:initech.wd5/External, search_words: [robotics]}  # more roles than a read takes: search too

# A kind of job judged by other filters wherever it comes from (an alert email's too), by its title:
# tracks:
#   - {titles: [adjunct, lecturer], filters: {titles: [cyber, computer], min_salary: 0}}

# `jobwatch ui` checks every board by itself this often (6h, 90m, 1d; off: only when you press the button),
# or at set times of day: fetch_every: 8am, 2pm, 8pm
fetch_every: 6h

filters:
  # titles: ["data analyst"]                   # the title must match one: plain words in any order ("backend
                                               # engineer" finds "Engineer, Backend"), "in quotes" or a regex as written
                                               # (none: any title; the page's first questions ask for yours)
  # exclude_titles: ["intern"]
  # exclude_text: ["red team|offensive security"]  # regexes on the posting's text; a match rejects the job
  # exclude_companies: ["Initech"]             # companies whose jobs you never want: not shown, scored or in digests
  # locations: ["remote", "Boulder, CO"]       # "remote" = remote in remote_country; other text is matched
  remote_country: US                           # or "any", or your country: Canada, UK, IN, DE... (pay is then in
                                               # its currency: CAD, GBP, INR, EUR...; or set currency: EUR)
  # home_state: NY                             # leave out remote jobs open only in other states
  # nearby_offices: ["Initech"]                # companies with an office near you: their jobs anywhere show, to
  #                                            # ask the recruiter about that office (`jobwatch offices` finds them)
  # known_offices: ["Initech"]                 # ones you know have a tech office near you: never doubted
  # min_salary: 150000                        # listed pay must reach this; jobs without pay still pass
  max_age_days: 30
  # min_fit: 70                                # hide jobs whose fit score is below this; unscored ones still show
  # max_travel: 25                             # the most travel (%) you'll accept; "up to" figures are only flagged
  # company_notes:                             # a note shown on a company's jobs
  #   Initech: "downgraded 11/1: no new applications or referral asks"
  # flags:                                   # not filters: warnings on queued jobs whose posting says this
  #   "active (TS|top secret)": clearance
  # labels:                                  # a name for a pattern, shown on its card in Settings
  #   "^(?!.*sales).*engineer": engineers, not sales

# Companies you say are staffing firms (agencies, a job board that reposts other companies' jobs): by name, case,
# punctuation and "Inc." aside. Their jobs get a "Staffing firm" tag and the warning to ask for the client's name, rank
# after other jobs in Apply next (never left out), and their boards are never watched on their own. jobwatch also
# guesses from a posting's wording; this list is for the ones it misses. `jobwatch company NAME --staffing` adds one,
# and so does the toggle on a job's card.
# staffing_firms: [Acme Tech Group, Globex Staffing]
# Companies the guess gets wrong: `--no-staffing` (or taking the mark off) adds one here.
# not_staffing_firms: [Initech]

# Today (and `jobwatch digest`) lead with your best few matches; the rest are a click (or --all) away.
# display:
#   today: 10            # how many picks a day; 0 shows every match
#   company: matches     # a company's page lists the open roles your filters pass; all lists every one
#   list: table          # Today and the Queue as a plain table (sort, pick columns, download CSV); cards is the default
#   today_defaults: {fit: 80, pay: 175000}   # the Fit score and Top pay chips Today opens on (0: Any)
#   story_fit: true      # count your stories (`jobwatch scores --story-check --apply`) toward the fit minimum
#   style: calm          # calm: soft and muted. mono: black and white, no Pip or pictures. vivid: full colour
#   mascot: false        # a quiet page: no Pip, the little bird at the top right of each tab and on empty pages
#   gloss: false         # flat surfaces: no shine on buttons, chips, tiles and cards
#   animations: false    # a still page (your computer's reduce-motion setting stills it anyway)
#   tips: false          # loading panels show the bar and seconds, without the rotating tips

# How many applications to send a day: a few good ones beat a burst. Today and the queue say how many went
# out today. Nothing is ever blocked. daily: 0 turns it off (when looking for work is your full-time job).
# pace:
#   daily: 3
#   max: 5

# The browser extension can read the postings of LinkedIn and Indeed jobs that have no text, by itself, slowly:
# one at a time, a random 2 to 3 minutes apart, at most 25 a day for each site (50 in all, whatever you set),
# only for jobs that pass your filters. LinkedIn may restrict accounts that look automated: off until you turn it on.
# autoread:
#   enabled: true
#   per_day: 25
#   pause_min: 120     # seconds; never below 60
#   pause_max: 180     # at least 30 more than pause_min

# `jobwatch calendar` writes your follow-up days and interviews as a .ics file; the page serves the same feed
# to subscribe to. remind: minutes before an interview or call to be reminded (0: no reminder).
# hours: your working hours, the times "Suggest times" offers for an interview (weekdays, this computer's clock).
# calendar:
#   remind: 30
#   hours: "09:00-17:00"

# The morning digest: after the day's first scheduled check, a macOS notification names the best new matches
# (the ones Today shows, not applied to or skipped) and opens a digest page. Nothing new, no notification.
# notify: off turns it off; top: how many matches the notification names (1 to 10). `jobwatch digest --notify`.
# morning:
#   notify: on
#   top: 3

# A notification as soon as a new job scores at or above fit_at (0: off), any time of day: one per job, several
# that land together as one, none for jobs you queued, applied to, skipped or that closed, none from before it was
# on. During the quiet hours they wait and come after.
# notify:
#   fit_at: 85
#   quiet: "22:00-07:00"

# An application with no news (a stage change or a note) for this many days has gone quiet: the Applications
# page groups them, `jobwatch quiet` lists them with what to do next, and one that's quiet for `long` days
# stops crowding the follow-ups due. Nothing is ever changed for you. 0 never counts that stage.
# cold: an application still at applied with no reply for this many days, nobody involved and no follow-up day
# ahead, is cold: it sits under Gone quiet by itself and is never a follow-up due. 0 never turns one cold.
# quiet:
#   applied: 21
#   screening: 14
#   interviewing: 10
#   long: 45
#   cold: 14

# Apply next, the order of the queue (the Queue tab, `jobwatch queue`): only a contact you messaged in the past
# referral_days days counts as a referral for the order (someone added by hand counts from the day you added them);
# the rest still show on the card. 0 counts everyone you know there, however long ago.
# apply_next:
#   referral_days: 365

# Knockouts (`jobwatch knockouts`): a job whose posting states a must-have your own files say you'd answer No to
# (years managing people, a tool you've never used, a clearance) is flagged with the posting's words and left out of
# the picks, the digest and Apply next; it stays on the page, and "Apply anyway" on its card keeps it. location: also
# an on-site, office-days or relocation requirement when applicant.relocate is no. Off: you say yes to the place
# and talk about it later.
knockouts:
  location: on

# follow_ups: reminders keeps one Apple Reminders reminder (9:00, with an alert) per application that has a
# follow-up day and something to do: a live stage (screening, interviewing, offer) or a next step set. Moved
# or deleted as that changes (macOS only; the first run asks to control Reminders). reminders-all: every open
# application's follow-up day, snoozed ones too. `jobwatch reminders sync` makes Reminders match. Off by default.
# follow_ups: reminders

# Relevance: keyword -> weight. Title hits count double. Prefix "re:" for a regex.
keywords:
  Python: 2
  machine learning: 2
  distributed systems: 1

# The work you want most, as title regexes: these jobs lead Today and are scored first, ahead of better
# scores outside them (the rest still show, after). A title that matches more of them ranks higher.
# focus: [security, '\\bml\\b', machine learning]

# Optional fit scoring with shortlist-ai (pip install 'jobwatch[score]').
# resume: ~/Documents/resume.pdf
scoring:
  backend: claude        # claude (ANTHROPIC_API_KEY), local (a model server: LOCAL_LLM_URL) or agy (Antigravity CLI)
  # The voice mock interview turns speech into text at LOCAL_LLM_URL's /audio/transcriptions (or LOCAL_STT_URL).
  top: 0                # score this many of the most relevant new jobs per digest
  # model: ""            # the model fit scores use; leave out for shortlist-ai's own for the backend
  # keychain: anthropic  # macOS keychain item holding the API key, when ANTHROPIC_API_KEY isn't set (chat too)
  # key_command: op read op://Private/Anthropic/credential  # or a command that prints the key, run in its place
  # fallback: [agy, local]  # other backends, tried in order, when this can't score (no key, no credit) or is at...
  # daily: 40            # ...the most jobs it scores a day (0: no limit); the fallback's are scored again later
  # per_company: 25      # the most jobs from one company the page scores a day (0: no cap); the rest wait for tomorrow
  # An API credit that ends: a dated Claude entry scores first until that day (Eastern), then is skipped, and
  # stops at a daily and a total spend cap (see `jobwatch credit`):
  #   fallback: ["claude:claude-sonnet-5-5 until 2026-12-20", local]
  #   credit: {daily_usd: 3, total_usd: 90}
  # One that renews each month and doesn't roll over (a plan's included credit): name the day of the month it
  # renews (a day after the charge, so it has arrived). It is capped each cycle, and what's unspent near the
  # renewal raises the day's cap so it isn't lost. jobwatch can't see your balance: set the cap under the credit,
  # and add "until DAY" (or take the entry out) if the plan ends.
  #   fallback: ["claude:claude-sonnet-5-5 monthly 15", local]
  #   credit: {daily_usd: 3, monthly_usd: 90}
  # agy_model: claude-sonnet-5-5-medium  # agy's model as a fallback (`agy models`); as backend: `model`
  # An entry can name its model, so one backend is tried again on another model's quota first:
  #   backend: agy, model: claude-sonnet-5-5-medium, fallback: [agy:gemini-3.8-flash-medium, local]
  # An OpenAI-compatible API (a free tier, say) is a provider; its name is then a backend in fallback entries:
  #   providers: {acme: {url: "https://api.example.com/v1", keychain: jobwatch-acme}}
  #   fallback: [acme:<model>, local]
  # workers: 4           # Claude calls at once (the local model takes one at a time)
  # auto: true          # `jobwatch ui` scores every new match in the background (default: on for local)
  # batch: 10            # ...this many jobs in a row, then rests (0: no rests)
  # rest: 10             # ...for this many minutes
  # prompts: {}          # older edits of the fit-score prompts; edit any prompt with `jobwatch prompts` instead
  # context: resume      # what the scorer reads about you: resume, resume_facts (+ your profile's confirmed facts)
  #                      # or resume_facts_stories (+ a sanitized digest of your stories); see
  #                      # `jobwatch scores --show-context`
  # context_deny: []     # words no fact or story line may carry to the scorer (internal tool names, say)

# The assistant (`jobwatch ask`, Ask Pip on the page). Leave a setting out for its default.
# chat:
#   backend: local                                  # claude or local; default: scoring.backend
#   claude_model: claude-sonnet-5-5
#   max_tokens: 1500                                # the longest reply
#   max_turns: 24                                   # the latest messages sent with each question
#   # prompt: |                                     # older edit of its instructions; now `jobwatch prompts edit chat`

# One order of AIs, tried first to last, for every model call (docs/guide/chat.md); unset, each feature keeps its own
# setting. Set, Ask Pip, drafts, answers, stories, letters, prep and fit scores send what they need (your resume,
# notes and stories in full, postings) to the first that can answer. claude keeps to the API credit's dates and caps
# (scoring.fallback, scoring.credit); agy runs with every tool denied. Passwords, keys, ID and account numbers are
# taken out first, and so is any line matching the never_send file.
# llm:
#   order: [claude, "agy:claude-sonnet-5-5-high", "agy:gemini-4-hydrogen-high", local]
#   # never_send: ~/Documents/never-send.txt        # one phrase (or re:pattern) per line; keep it out of any repo

# Optional: your projects in your own words (see examples/stories.yaml in the repo). `jobwatch prep KEY --draft`
# drafts likely questions and answer outlines from them and your resume only, with the chat's model.
# stories: ~/Documents/stories.yaml
# prep:
#   max_tokens: 4000                                # the longest draft
#   # prompt: |                                     # older edit; now `jobwatch prompts edit prep_answers`
#   # sheets: ~/Documents/prep                      # prep sheets you wrote (acme-onsite.html), on Interviews
#   # scripts: ~/Documents/prep-scripts             # your own helper scripts rehearse may run; unset: none run
#   # cache_max: 15G                                # slidecast's clip cache cap when an edit re-renders a drill video

# The extension's Draft reply (a recruiter's message thread you opened on LinkedIn). local (default): the thread goes
# only to the local model server on this computer. chat: the chat's backend and model write it instead; with
# chat.backend: claude the thread goes to Anthropic.
# reply:
#   backend: local
#   # followup: claude   # who writes follow-up and thank-you drafts: claude (a few allowlisted fields only: company,
#   #                    # title, stage, day applied, a first name, dated note lines without pay, employer, visa,
#   #                    # health or contact details) or local (never leaves this computer)
#   # followup_agy: true # when Claude can't write one (or a contact note), agy (Google's Antigravity CLI) does,
#   #                    # from the same few fields and with no tool or file in reach, before the local model
#   # followup_agy_model: claude-sonnet-5-5-medium  # unset: the model the fit scores use on agy
#   # deny: [Initech]    # more words (your employer's name, say): a note line holding one is never sent

# Where a spoken answer is turned into text (the voice mock interview, the rehearsal page's mic): an OpenAI-style
# endpoint. Default: LOCAL_STT_URL, else the local model server's (LOCAL_LLM_URL) /audio/transcriptions.
# speech:
#   url: http://127.0.0.1:8010/v1/audio/transcriptions

# Optional: tailor a resume to a job from its card with resume-kit (https://github.com/vinayvobbili/resume-kit).
# Its `resume` command is found on PATH; name it here when it isn't.
# resume_kit: ~/tools/resume-kit/.venv/bin/resume

# The ATS keyword check. auto_add: facts puts a keyword you already confirmed on a tailored resume by itself (never
# one with a limit); each is listed in the check, with an Undo. A new keyword waits for your click, even when a fact
# says it in the same words. On by default (nothing leaves this computer); `off` makes every add a click.
# ats:
#   auto_add: off

# Expected pay from Levels.fyi (off unless levels is true). See docs/guide/watchlist.md in jobwatch's repo.
# pay:
#   levels: true
#   years: 10              # your years of experience
#   ask_over: 10           # ask this many percent over the level's median base
#   round: 5000            # rounded up to this
#   today: 15              # how many of Today's jobs get looked up
#   target: 180000         # your target BASE a year: the Comps pay score and the prep sheet use it
#   # target: 180000-210000  # or a range (or target_max: 210000 beside target: 180000)
#   # target_total: 196000   # optional: the total a year (base + bonus + equity) you'd like; Comps shows how a job's
#   #                        # total compares, never scores on it (a range works too: 186000-196000)
#   floor: 150000          # your private floor: on your own sheet only, never sent to Claude (unless llm.order
#                          # is set: drafted answers then send it)

# What you want next: the Comps tab's career part scores jobs against it. Best first; "any" cares about none.
# Leave company_kinds and roles out and the career part keeps its fixed rules (tech 80, consulting 55,
# enterprise 40; product +15, customer +5, internal -5).
# goals:
#   about: "Staff engineer, ten years in security tooling, ready to build product again."
#   company_kinds: [tech, consulting, enterprise]   # or: any
#   roles: [product, customer, internal]            # what the job builds; or: any
#   stages: [growth, startup, public]               # seed-Series B, Series C+, listed; for companies whose
#                                                   # Company health says it; or: any
#   track: ic                                       # ic, manager or either
#   horizon: "take risks for the next 3-5 years"
#   returning: true                                 # coming back after a career break: return-to-work programs
#                                                   # (returnships) show whatever their title

# How the Comps tab ranks your opportunities (any numbers, scaled to add up to 1). See docs/guide/comps.md.
# comps:
#   weights: {career: 25, pay: 30, fit: 20, health: 15}

# Companies to watch (from alerts, `add` and HN posts):
# suggestions:
#   half_life: 30          # days: a job this old counts half as much as one from today
#   limit: 10              # how many companies are listed
#   auto_watch: false      # true: each check adds a board when one of the company's jobs is on it and you've
#                          # applied there, it has an office near you, or it has min_jobs matching jobs
#   min_jobs: 2            # matching jobs that make a company worth watching on their own (1: any matching job;
#                          # `jobwatch suggest --preview-auto --min-jobs 1` shows what that would add)
#   never_watch: [Globex Staffing]  # companies auto_watch leaves alone; staffing and recruiting agencies and
#                          # colleges are left alone anyway, unless you applied there; so is every company
#                          # you marked in staffing_firms
#   watch_always: [Initech]  # companies auto_watch watches even when none of their jobs passes your filters today
#                          # (a good role there later is then seen); never_watch and staffing_firms win
#   vc_gap: true           # with auto_watch and a vc: board: once a week, after a scheduled check, read the own boards
#                          # of the AI and security companies seen only there (see `jobwatch vc-gap`) and watch the
#                          # ones verified as theirs that have min_jobs matching jobs

# A board this slow to read is read less often (0 days: every board on every check; `fetch --all` reads them all):
# slow_boards:
#   seconds: 120
#   every_days: 2

# Other programs' log files, shown on Activity beside jobwatch's own (the last 50 lines, newest first; read only):
# ui:
#   activity_logs:
#     - {name: Globex watcher, path: "~/Library/Logs/globex-watcher.log"}

# Which sources jw-incoming (toolbelt) polls for new personal messages; a source left out is on. The Gmail
# app password is in the Keychain (`jw-incoming --set-password you@example.com`), never here:
# incoming:
#   sources: {texts: true, whatsapp: true, gmail: true, linkedin: true}
#   gmail_account: you@example.com

# Skills to build:
# learning:
#   timeline: quarter      # week, month, quarter or any
#   jobs: 5                # example jobs listed with each skill

# Optional: LinkedIn's Connections.csv, to show who you know at each company (a referral beats applying cold).
# connections: ~/Downloads/Connections.csv
# People never to suggest, by name or LinkedIn profile link:
# connections_skip: [Jane Doe, https://www.linkedin.com/in/example-john]
# Where you work now: your colleagues there aren't listed as people you know (an internal move needs no referral).
# employer: Initech

# state: ~/.local/share/jobwatch/state.db
"""
