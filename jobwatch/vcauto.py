"""The weekly `vc-gap` (vcgap.py), run by itself after a scheduled check when suggestions.auto_watch is on and a VC
portfolio board is watched (suggestions.vc_gap: false turns it off): the companies seen only on those lists whose own
board is verifiably theirs and has suggestions.min_jobs jobs that pass the filters join the watchlist, and Activity
says which and why.

The same companies are left alone as by auto_watch (never_watch, staffing firms and agencies, colleges, dismissed),
and a board is never taken on its name alone (vcgap.Looker). One added here and taken off the watchlist since isn't
added again. When it last ran, and what it added, is kept in <cache>/vcauto.json; the look-ups are vcgap's cache."""

from __future__ import annotations

import json
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import config, sources, suggest, vcgap
from .config import Config
from .store import Store

EVERY = timedelta(days=7)
RETRY = timedelta(days=1)  # a run that failed, or that no model answered, is tried again this much later
ONE_EMPLOYER = ("google", "amazon")  # a link to a big employer's jobs isn't a smaller company's board
_running = threading.Lock()


def on(cfg: Config) -> bool:
    return cfg.suggest.auto_watch and cfg.suggest.vc_gap and any(b.source == "vc" for b in cfg.boards)


def _file(cfg: Config) -> Path:
    return Path(cfg.cache).expanduser() / "vcauto.json"


def _state(cfg: Config) -> dict:
    try:
        return json.loads(_file(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _keep(cfg: Config, state: dict) -> None:
    _file(cfg).parent.mkdir(parents=True, exist_ok=True)
    tmp = _file(cfg).with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    tmp.replace(_file(cfg))


def due(cfg: Config, now: datetime | None = None) -> bool:
    if not on(cfg):
        return False
    now, state = now or datetime.now(UTC), _state(cfg)
    return all(not state.get(key) or now - datetime.fromisoformat(state[key]) >= wait
               for key, wait in (("done", EVERY), ("tried", RETRY)))


def _theirs(f: vcgap.Found) -> bool:
    """Not a board that can't be one company's own: a list of many companies, a big employer's, or a job system's own
    board linked from a "powered by" footer."""
    source, _, board = f.entry.partition(":")
    if sources.SOURCES[source].many_companies or source in ONE_EMPLOYER:
        return False
    return board.lower() != source or suggest.company_id(f.name).startswith(source)


def _watch(cfg: Config, store: Store, found: list[vcgap.Found], state: dict) -> list[vcgap.Found]:
    added, declined = [], suggest.declined(store)
    cfg = config.load(cfg.path)  # read again: the look-ups took minutes
    if not on(cfg):
        return added
    for f in found:
        cid = suggest.company_id(f.name)
        if (f.entry in state.get("added", ()) or len(f.matches) < cfg.suggest.min_jobs or cid in declined
                or not _theirs(f) or suggest.watched(cfg.boards, f.name, f.entry)
                or suggest.unwatchable(cfg, suggest.Suggestion(cid, f.name, f.entry))):
            continue
        cfg = config.add_board(cfg.path, f.entry, f.name)
        state["added"] = [*state.get("added", ()), f.entry]
        _keep(cfg, state)
        added.append(f)
    return added


def _why(f: vcgap.Found) -> str:
    n = len(f.matches)
    theirs = f.why if f.why == vcgap.LINKS else f"found by name and verified: {f.why}"
    return f"{f.name}: {f.entry} ({f.kind}; {n} matching job{'s' * (n != 1)}; {theirs})"


def run(cfg: Config, store: Store, *, by: str = "schedule", get=None, page=None, pause: float = vcgap.PAUSE,
        say: Callable[[str], None] | None = None, now: datetime | None = None) -> list[vcgap.Found]:
    """Do it when it's due (and not already running): the companies whose boards were added. Takes minutes, so it is
    never part of a check itself."""
    if not _running.acquire(blocking=False):
        return []
    try:
        now = now or datetime.now(UTC)
        if not due(cfg, now):
            return []
        state = _state(cfg) | {"tried": now.isoformat()}
        _keep(cfg, state)
        result = vcgap.run(cfg, store, get=get, page=page, pause=pause,
                           say=say or (lambda s: print(f"vc-gap: {s}", file=sys.stderr, flush=True)))
        added = _watch(cfg, store, result.found, state)
        if added:
            n = len(added)
            store.log("boards", f"Now watching {n} more board{'s' * (n != 1)} of companies seen only on your VC lists",
                      detail=[_why(f) for f in added], by=by, notable=True)
        if result.judged or not result.companies:  # no model answered at all: tomorrow, not next week
            _keep(cfg, state | {"done": now.isoformat()})
        return added
    finally:
        _running.release()
