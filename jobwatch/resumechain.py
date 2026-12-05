"""Which scorers a resume score tries, and why a Claude API credit is or isn't one of them.

resume-kit picks the scorers itself ($RESUME_KIT_BACKEND, else the scoring: block of jobwatch.yaml in its content
folder), but it keeps no spend ledger, knows only an entry with an `until` day, and refuses a bare `claude`. So when
the watchlist has a credit entry (credit.py), jobwatch decides about Claude and passes resume-kit the chain: wherever
the list names Claude in any form, the watchlist's credit entry goes first, written the way resume-kit takes it,
while jobwatch's caps and pauses allow; otherwise Claude is left out. Either way the reason is kept with the score
(`passed_over`), and what Claude spends goes in the ledger (resumescore.run). A `resume score` run without jobwatch
asks the same through `jobwatch resume-credit` when the watchlist's credit renews monthly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

from . import credit
from .config import Config, entry_until, fallback_entry
from .store import Store
from .watch import pause_end, scorer_id, step_pause

ENV = "RESUME_KIT_BACKEND"


def content_dir() -> Path:
    """resume-kit's content folder, as resume-kit finds it."""
    return Path(os.environ.get("RESUME_KIT_CONTENT") or "~/.config/resume-kit/content").expanduser()


def asked(content: Path, env: str = "") -> list[str]:
    """The entries as written where resume-kit reads them: $RESUME_KIT_BACKEND, else the scoring: block of
    jobwatch.yaml in its content folder. [] when neither says: resume-kit's own default."""
    if entries := [e.strip() for e in env.split(",") if e.strip()]:
        return entries
    try:
        block = (yaml.safe_load((content / "jobwatch.yaml").read_text()) or {}).get("scoring") or {}
        first = str(block.get("backend") or "")
    except (OSError, yaml.YAMLError, AttributeError):
        return []
    if not first:
        return []
    if block.get("model") and ":" not in first:
        first = f"{first}:{block['model']}"
    more = block.get("fallback") or []
    return [first, *map(str, [more] if isinstance(more, str) else more)]


def as_resume_kit(entries: list[str], now: datetime | None = None) -> list[str]:
    """What resume-kit makes of a list on its own: agy and local, and a Claude entry only with an `until` day still
    ahead, which then goes first."""
    today = credit.today_eastern(now)

    def open_credit(e: str) -> bool:
        until = entry_until(e)
        return fallback_entry(e)[0] == "claude" and bool(until and today < until)

    return sorted((e for e in entries if fallback_entry(e)[0] in ("agy", "local") or open_credit(e)),
                  key=lambda e: not open_credit(e))


def name(entry: str) -> str:
    """An entry as a scorer: "claude:claude-sonnet-5-5", "agy", without its credit's days."""
    return ":".join(p for p in fallback_entry(entry) if p)


@dataclass(frozen=True)
class Plan:
    backend: str = ""                 # what to pass `resume score` as --backend ("": let resume-kit choose)
    steps: tuple[str, ...] = ()       # the entries it will try, in order (() : resume-kit's own default)
    credit: str = ""                  # the watchlist's credit entry this run may spend, or ""
    passed: tuple[dict, ...] = field(default=())  # {scorer, why}: a preferred scorer left out before it starts


def unusable(cfg: Config, store: Store, entry: str, now: datetime | None = None) -> str:
    """Why this credit entry can't score now: its window or a cap (credit.skip_reason), or a pause a run or a hand
    set. A pause a cap set counts only while the cap still holds. "" when it can."""
    if why := credit.skip_reason(cfg, store, entry, now):
        return why
    pause = step_pause(store.scorers_down(), scorer_id(*fallback_entry(entry)))
    if pause and not pause["reason"].startswith(credit.CAPS):
        return f"paused until {pause_end(pause['until'])}: {pause['reason']}"
    return ""


def plan(cfg: Config, store: Store, backend: str = "", now: datetime | None = None) -> Plan:
    """The chain for one resume score. backend: what the person asked for (`resume-score --backend`). Without a
    credit entry in the watchlist, nothing is changed."""
    env = os.environ.get(ENV, "")
    listed = [e.strip() for e in backend.split(",") if e.strip()] if backend else asked(content_dir(), env)
    credits = [e for e in cfg.score_fallback if credit.is_dated(e)]
    if not credits or not listed:
        return Plan(backend, tuple(as_resume_kit(listed, now)))
    reasons = [(e, unusable(cfg, store, e, now)) for e in credits]
    entry, why = next((r for r in reasons if not r[1]), reasons[0])
    rest = [e for e in listed if fallback_entry(e)[0] != "claude"]
    if len(rest) == len(listed):  # Claude isn't asked for: the choice stands, and is said
        where = "--backend" if backend else f"${ENV}" if env.strip() else "resume-kit's jobwatch.yaml"
        return Plan(backend, tuple(rest), passed=({"scorer": name(entry), "why": f"{where} leaves Claude out"},))
    if why:
        return Plan(",".join(rest), tuple(rest), passed=({"scorer": name(entry), "why": why},))
    until = credit.ends(entry, credit.today_eastern(now))
    chain = (f"{name(entry)} until {until.isoformat()}", *rest)
    return Plan(",".join(chain), chain, credit=entry)
