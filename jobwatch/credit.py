"""A capped Claude step in the scoring chain, for an API credit that ends or renews monthly.

Fit scoring runs on free scorers (agy, then the local model). When there is API credit to use up, a
`scoring.fallback` entry can name Claude with the day the credit ends, or the day of the month it renews:

    fallback: ["claude:claude-sonnet-5-5 until 2026-12-20", agy:gemini-4-argon-high, local]
    fallback: ["claude:claude-sonnet-5-5 monthly 15", agy:gemini-4-argon-high, local]

Either scores first, ahead of scoring.backend (the credit is lost unspent, the free scorers aren't). While it runs, a
ledger (Store.add_credit_spend) adds up what its calls cost at list price, from the tokens the API reports, and it
stops at a daily cap (scoring.credit.daily_usd, $3) and a bigger one:

- A dated entry runs until that day in Eastern time (the credit's own clock): on the day itself and after, it is
  skipped, so the chain is the free scorers again. Its total cap (scoring.credit.total_usd, $90) stops it for good.
- A monthly entry's credit renews on that day and what is left of it expires. Its cap (scoring.credit.monthly_usd,
  $90) is for each cycle, and as the renewal nears, what the cycle hasn't spent is spread over the days left, raising
  the day's cap above daily_usd so the credit isn't lost. "until DAY" after it ends it for good (a plan cancelled).

jobwatch can't see an account's balance: the caps are what keeps spending inside the credit, so set them under it.
Either cap pauses the step in the store (cap_pause), as an exhausted quota does, so Settings and `jobwatch scorers`
say so. A failure of the account (no credit, a key refused, a rate limit) skips it without marking any job failed:
the next scorer takes the job.
"""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone

from .config import Config, entry_until, fallback_entry, is_credit_entry, renews_day
from .score import UNTIL_RESUMED
from .scorestats import PRICES, cost_usd
from .store import Store

try:
    from zoneinfo import ZoneInfo
    EASTERN = ZoneInfo("America/New_York")
except Exception:  # no tz database (Windows without tzdata): a fixed offset, an hour off in summer at worst
    EASTERN = timezone(timedelta(hours=-5))

CHUNK = 5  # jobs scored between cap checks, so a run can pass a cap by one chunk's cost at most


def today_eastern(now: datetime | None = None) -> date:
    """The date in America/New_York (`now` given in any time zone; naive means UTC)."""
    now = now or datetime.now(UTC)
    return (now if now.tzinfo else now.replace(tzinfo=UTC)).astimezone(EASTERN).date()


def _renewal(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, monthrange(year, month)[1]))  # the 31st is a shorter month's last day


def cycle(day: int, today: date) -> tuple[date, date]:
    """(the renewal day that started the cycle `today` is in, the next one) for a credit renewing on `day` of each
    month."""
    here = _renewal(today.year, today.month, day)
    year, month = divmod(today.year * 12 + today.month - 1 + (1 if today >= here else -1), 12)
    other = _renewal(year, month + 1, day)
    return (here, other) if today >= here else (other, here)


def ends(entry: str, today: date) -> date:
    """The day the credit there is now is gone: a dated entry's end; a monthly one's next renewal, or its end if
    that comes first."""
    until, day = entry_until(entry), renews_day(entry)
    if day is None:
        if until is None:
            raise ValueError(f"{entry!r} has no end date")
        return until
    renews = cycle(day, today)[1]
    return min(renews, until) if until else renews


@dataclass(frozen=True)
class Budget:
    """Where a credit entry's money stands today: spent today and the day's cap, spent and the cap in all (a dated
    entry) or in this cycle (a monthly one, which started on `since`), and the day this credit is gone."""
    day_spent: float
    day_cap: float
    spent: float
    cap: float
    since: date | None
    ends: date


def budget(cfg: Config, store: Store, entry: str, now: datetime | None = None) -> Budget:
    today = today_eastern(now)
    day = renews_day(entry)
    if day is None:
        spent_today, total = store.credit_spent(today)
        return Budget(spent_today, cfg.score_credit_daily, total, cfg.score_credit_total, None, ends(entry, today))
    since, end = cycle(day, today)[0], ends(entry, today)
    spent_today, total = store.credit_spent(today, since)
    # What this cycle had left this morning, spread over the days it has left (today among them): never less than
    # the day's own cap, and more as the renewal nears with money unspent
    share = (cfg.score_credit_monthly - (total - spent_today)) / max((end - today).days, 1)
    return Budget(spent_today, max(cfg.score_credit_daily, share), total, cfg.score_credit_monthly, since, end)


def _day(d: date) -> str:
    return f"{d:%b} {d.day}"


def note(entry: str, today: date) -> str:
    """A credit entry in a few words: "on the credit, until Dec 20" or "on the credit, renews Dec 15"."""
    until, end = entry_until(entry), ends(entry, today)
    return f"on the credit, {'until' if renews_day(entry) is None or end == until else 'renews'} {_day(end)}"


def _name(entry: str) -> str:
    return ":".join(fallback_entry(entry))


def skip_reason(cfg: Config, store: Store, entry: str, now: datetime | None = None) -> str:
    """Why a credit entry isn't used now, or "" when it may score: its end day has come (on that day and after),
    its model has no list price (so its spend can't be capped), or a cap is reached."""
    _, model = fallback_entry(entry)
    until = entry_until(entry)
    if until and today_eastern(now) >= until:
        return f"credit window ended ({until.isoformat()}): {_name(entry)} is skipped"
    if model not in PRICES:
        return f"no list price for {model} (scorestats.PRICES): its spend can't be capped, so it is skipped"
    money = budget(cfg, store, entry, now)
    if money.spent >= money.cap:
        if money.since is None:
            return f"credit total cap ${money.cap:.2f} reached (${money.spent:.2f} spent): skipped for good"
        return (f"credit monthly cap ${money.cap:.2f} reached (${money.spent:.2f} since {_day(money.since)}): "
                f"skipped until {_day(money.ends)}")
    if money.day_spent >= money.day_cap:
        return f"credit daily cap ${money.day_cap:.2f} reached (${money.day_spent:.2f} today): skipped until tomorrow"
    return ""


CAPS = ("daily cap", "total cap", "monthly cap")  # how the reason of a pause cap_pause sets starts


def _midnight(day: date) -> datetime:
    return datetime.combine(day, datetime.min.time(), EASTERN)


def next_midnight(now: datetime | None = None) -> datetime:
    """The next midnight Eastern, when a daily cap starts over."""
    return _midnight(today_eastern(now) + timedelta(days=1))


def renewal(entry: str, now: datetime | None = None) -> datetime | None:
    """When a monthly credit entry's money comes back (midnight Eastern of its renewal day), or None: a dated entry,
    or a monthly one that ends first."""
    today = today_eastern(now)
    day, until = renews_day(entry), entry_until(entry)
    if day is None or (until and until <= cycle(day, today)[1]):
        return None
    return _midnight(cycle(day, today)[1])


def cap_pause(cfg: Config, store: Store, entry: str, now: datetime | None = None) -> tuple[str, datetime] | None:
    """The pause a reached cap puts on the entry's chain step (Store.set_scorer_down), so Settings and `jobwatch
    scorers` show it paused and no run calls it: the daily cap until the next midnight Eastern, a monthly cap until
    the credit renews, the total cap until a human resumes it (UNTIL_RESUMED). None when no cap is reached."""
    money = budget(cfg, store, entry, now)
    if money.spent >= money.cap:
        if money.since is None:
            return (f"total cap ${money.cap:.2f} reached (${money.spent:.2f} spent): until resumed "
                    f"(jobwatch scorers --resume {_name(entry)})", UNTIL_RESUMED)
        return (f"monthly cap ${money.cap:.2f} reached (${money.spent:.2f} since {_day(money.since)}): back when "
                f"it renews", _midnight(money.ends))
    if money.day_spent >= money.day_cap:
        return (f"daily cap ${money.day_cap:.2f} reached (${money.day_spent:.2f} today): back at midnight Eastern",
                next_midnight(now))
    return None


def record(store: Store, usage: dict, now: datetime | None = None) -> float:
    """Add one run's token usage (a collecting_usage part) to the credit ledger at list price; the dollars."""
    row = {"batch": False, "jobs": 0, "input_tokens": 0, "output_tokens": 0, "cache_write_tokens": 0,
           "cache_read_tokens": 0, **usage}
    usd = cost_usd(row) or 0.0
    store.add_credit_spend(today_eastern(now), row["model"], row["jobs"], row["input_tokens"], row["output_tokens"],
                           row["cache_write_tokens"], row["cache_read_tokens"], usd)
    return usd


def status(cfg: Config, store: Store, now: datetime | None = None) -> list[dict]:
    """Each credit entry of scoring.fallback: entry, model, until (the day this credit is gone: its end, or a
    monthly one's next renewal), monthly, renews (more comes on that day), since (the cycle's first day, "" for a dated
    entry), skipped (why it isn't used now, or ""), and the ledger's spend today and in all (or this cycle) next to the
    caps."""
    out = []
    for e in cfg.score_fallback:
        if not is_dated(e):
            continue
        money = budget(cfg, store, e, now)
        out.append({"entry": e, "model": fallback_entry(e)[1], "until": money.ends.isoformat(),
                    "monthly": money.since is not None, "since": money.since.isoformat() if money.since else "",
                    "renews": money.since is not None and money.ends != entry_until(e),
                    "skipped": skip_reason(cfg, store, e, now), "spent_today": money.day_spent,
                    "spent_total": money.spent, "daily_cap": money.day_cap, "total_cap": money.cap})
    return out


def is_dated(entry: str) -> bool:
    """A scoring.fallback entry that is the credit step: it carries an end date or a monthly renewal day."""
    return is_credit_entry(entry)


def window_open(entry: str, today: date) -> bool:
    """Whether a credit entry's end day, if it has one, is still ahead."""
    until = entry_until(entry)
    return until is None or today < until
