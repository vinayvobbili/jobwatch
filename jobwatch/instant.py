"""A notification as soon as a newly scored job is a high fit (`notify:` in the watchlist), any time of day, instead of
waiting for the morning digest (morning.py) or a look at Today.

It fires on the score, not the fetch: watch.score_entries, where every way of scoring ends, calls `scored` with the
jobs it just scored. A job is worth a notice when:
- its fit is at or above `fit_at` (default 85) and was under it before (a rescore of a job already high is no news);
- it is still new or shown (never queued, applied to, skipped, snoozed or on hold), its posting not found closed, and
  your filters show it;
- it was first seen in the last RECENT hours and after the alert was first on (the page's first look with it on, or
  the first score): turning it on, or a new resume that scores everything again, never floods you with old jobs;
- it was never noticed before: one notice per job, ever.

Notices wait, never drop: through quiet hours (`quiet`, default 22:00-07:00 on this computer's clock) and for GAP
minutes after the last one, so jobs that land together come as one notification ("3 high-fit jobs"). The page's
schedule (web.Refresher) calls `flush` every minute to send what waited. Scoring is bounded by the Claude caps and
`scoring.top`, so a job scoring never reaches never alerts. It needs no credentials and nothing leaves this
computer: the notification is the morning digest's (macOS; elsewhere it is skipped).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from . import filelock

FILE = "instant-alerts.json"
RECENT = timedelta(hours=36)   # a job first seen longer ago than this is no news, whatever it scores
GAP = timedelta(minutes=20)    # between two notifications: what lands meanwhile waits and comes as one
NAMED = 3                      # jobs a grouped notification names
KEPT = 500                     # noticed job keys remembered (the oldest go first)


@dataclass(frozen=True)
class Notify:
    """notify in the watchlist: fit_at (0: off) and quiet hours ("22:00-07:00"; "" for none)."""
    fit_at: int = 85
    quiet: str = "22:00-07:00"


def parse(raw, path: Path) -> Notify:
    from .config import ConfigError
    if raw is None:
        return Notify()
    if raw is False:
        return Notify(fit_at=0)
    shape = 'notify looks like {fit_at: 85, quiet: "22:00-07:00"}'
    if not isinstance(raw, dict) or set(raw) - set(Notify.__dataclass_fields__):
        raise ConfigError(f"{path}: {shape}, got {raw!r:.80}")
    fit = raw.get("fit_at", Notify.fit_at)
    fit = 0 if fit is False else fit
    if isinstance(fit, bool) or not isinstance(fit, int) or not 0 <= fit <= 100:
        raise ConfigError(f"{path}: notify.fit_at is a whole number from 0 to 100 (0: off), got {fit!r}")
    quiet = raw.get("quiet", Notify.quiet)
    quiet = "" if quiet in (None, False) else str(quiet).strip()
    if quiet and _hours(quiet) is None:
        raise ConfigError(f'{path}: notify.quiet is two times like "22:00-07:00", or "" for none, got {quiet!r}')
    return Notify(fit_at=fit, quiet=quiet)


def _minutes(text: str) -> int | None:
    h, _, m = text.strip().partition(":")
    if not (h.isdigit() and m.isdigit() and int(h) < 24 and int(m) < 60):
        return None
    return int(h) * 60 + int(m)


def _hours(text: str) -> tuple[int, int] | None:
    a, _, b = text.partition("-")
    start, end = _minutes(a), _minutes(b)
    return None if start is None or end is None else (start, end)


def quiet_now(setting: str, now: datetime) -> bool:
    """Whether `now` (this computer's clock) is inside the quiet hours; they may run past midnight."""
    span = _hours(setting) if setting else None
    if not span or span[0] == span[1]:
        return False
    at = now.hour * 60 + now.minute
    start, end = span
    return start <= at < end if start < end else at >= start or at < end


# -- what is kept: {since, sent: {key: at}, pending: [{key, title, company, fit, url}], last}

def _path(store) -> Path:
    return Path(store.path).parent / FILE


def load(store) -> dict:
    try:
        got = json.loads(_path(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    return {"since": got.get("since", ""), "sent": got.get("sent") or {}, "pending": got.get("pending") or [],
            "last": got.get("last", "")}


def _edit(store, fn):
    with filelock.locked(_path(store)):
        data = load(store)
        out = fn(data)
        filelock.write_json(_path(store), data)
        return out


def worth(fit_at: int, fit: dict, before: dict | None, rec: dict, shown: bool, since: datetime,
          now: datetime) -> bool:
    """Whether one freshly scored job is news (see the module's docstring). `shown`: your filters show it."""
    if not fit_at or (fit.get("score") or 0) < fit_at or (before or {}).get("score", 0) >= fit_at:
        return False
    if rec.get("status", "new") not in ("new", "shown") or not shown:
        return False
    try:
        first = datetime.fromisoformat(rec["first_seen"])
    except (KeyError, TypeError, ValueError):
        return False
    first = first if first.tzinfo else first.astimezone()
    return first >= max(since, now - RECENT)


def scored(cfg, store, found: list[dict], now: datetime | None = None,
           show: Callable[[str, str, str], None] | None = None) -> int:
    """Line up the high-fit jobs just scored (`found`: {key, title, company, url, fit, before, rec, shown}) and send
    what may go now. How many were lined up."""
    fit_at = cfg.notify.fit_at
    if not fit_at:
        return 0
    now = now or datetime.now().astimezone()

    def add(data):
        if not data["since"]:  # the first scored job with the alert on: from now on, nothing from before
            data["since"] = now.isoformat(timespec="seconds")
        since = datetime.fromisoformat(data["since"])
        waiting = {p["key"] for p in data["pending"]}
        new = [f for f in found if f["key"] not in data["sent"] and f["key"] not in waiting
               and worth(fit_at, f["fit"], f.get("before"), f["rec"], f["shown"], since, now)]
        data["pending"] += [{"key": f["key"], "title": f["title"], "company": f["company"], "url": f.get("url", ""),
                             "fit": round(f["fit"]["score"])} for f in new]
        return len(new)
    lined = _edit(store, add)
    if lined:
        flush(cfg, store, now, show)
    return lined


def message(items: list[dict]) -> tuple[str, str]:
    """(title, body): one job by name, or several as "3 high-fit jobs" with the best few named."""
    items = sorted(items, key=lambda i: -i["fit"])
    if len(items) == 1:
        i = items[0]
        return f"jobwatch: a {i['fit']} fit just came in", f"{i['title']}, {i['company']}"
    lines = [f"{i['title']}, {i['company']} ({i['fit']})" for i in items[:NAMED]]
    if len(items) > NAMED:
        lines.append(f"+{len(items) - NAMED} more")
    return f"jobwatch: {len(items)} high-fit jobs just came in", "\n".join(lines)


def flush(cfg, store, now: datetime | None = None, show: Callable[[str, str, str], None] | None = None,
          still: Callable[[str], bool] | None = None) -> int:
    """Send what waits, as one notification, unless it is quiet hours or the last one went under GAP ago. `still`
    says whether a job is still worth it (not queued, applied, skipped or closed since); without it, store.find.
    How many jobs it named."""
    now = now or datetime.now().astimezone()
    data = load(store)
    if not data["since"] and cfg.notify.fit_at:  # the page started with the alert on: jobs seen from now on count
        _edit(store, lambda d: d.update(since=d["since"] or now.isoformat(timespec="seconds")))
    if not data["pending"] or quiet_now(cfg.notify.quiet, now):
        return 0
    if data["last"] and now - datetime.fromisoformat(data["last"]) < GAP:
        return 0
    still = still or (lambda key: _still(store, key))
    items = [p for p in data["pending"] if still(p["key"])]
    if items:
        title, body = message(items)
        (show or _show)(title, body, _url(store, items))
    stamp = now.isoformat(timespec="seconds")

    def done(d):
        sent = {**d["sent"], **{p["key"]: stamp for p in d["pending"]}}
        d.update(pending=[], sent=dict(sorted(sent.items(), key=lambda kv: kv[1])[-KEPT:]),
                 last=stamp if items else d["last"])
    _edit(store, done)
    return len(items)


def _still(store, key: str) -> bool:
    from .watch import closed_why
    try:
        _, rec = store.find(key)
    except KeyError:
        return False
    return rec.get("status", "new") in ("new", "shown") and not closed_why(rec)


def _url(store, items: list[dict]) -> str:
    """A click opens the posting of a single job, else the page."""
    if len(items) == 1 and items[0].get("url"):
        return items[0]["url"]
    from . import APP_HOST, service
    return f"http://{APP_HOST}:{service.installed_port() or 8765}/"


def _show(title: str, body: str, url: str) -> None:
    from . import copymark, morning
    from .closed_notice import NoticeError
    if copymark.reason():  # a copy or dev: say it, show nothing
        print(copymark.said(f"{title}\n{body}"))
        return
    try:
        morning.notify(title, body, url)
    except NoticeError:
        pass  # not macOS, or no way to show one: the job is on Today all the same
