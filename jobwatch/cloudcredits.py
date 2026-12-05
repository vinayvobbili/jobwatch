"""Whether the cloud models of `llm.order` have credit left: one flag in the state file,
are_cloud_model_credits_available, true until shown otherwise. Without llm.order nothing here does anything.

- It turns false when the model on this computer answers (a chat reply, a draft, a fit score) because every cloud step
  of the order is out for credit, a quota, a spend cap or its key. A network failure or a provider's server error on
  any of them doesn't turn it.
- While false, requests go straight to the local model. A cloud step whose return time is known (a quota reset its
  error named, a daily cap at midnight Eastern, a monthly credit's renewal) is tried again once that time has passed;
  one with none waits for the check.
- Any answer from a cloud model turns it true.
- check() asks each cloud step one tiny made-up question (nothing of yours is in it), its cost counted in the credit
  ledger, whatever pause a failed run left on it; not a step jobwatch's own caps or end date hold, nor one held by
  hand. Any answer turns the flag true and clears that step's pauses. The page runs it daily at CHECK_AT, local time,
  while the flag is false (when the computer slept through that, at its next start); `jobwatch cloud-check` and the
  page's Check now run it any time.

The state is kept by quota pool (watch.pool_of): steps that draw on one account run out together.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, time, timedelta

from . import credit, scorestate
from .config import Config, entry_until, fallback_entry
from .score import _NO_CREDIT, _QUOTA, NO_TIME, UNTIL_RESUMED, reset_wait
from .scorestats import PRICES
from .store import Store
from .watch import HELD, hold_credit, pause_end, pool_id, pool_of, rescore_line, scorer_id, step_pause

FLAG = "are_cloud_model_credits_available"
CHECK_AT = time(8, 0)  # local time: the daily check while the flag is false
RESCORE_WHY = "scored on this computer while the cloud models were out"

# The kinds of trouble that count, first match wins, as the page and the command say them. Anything else (a network
# failure, a 5xx, a rate limit that names no quota, a model refused) leaves the flag alone.
_KINDS = (
    ("out of credit", re.compile(rf"credit balance|out of credit|no credit left|{_NO_CREDIT.pattern}", re.I)),
    ("credit window ended", re.compile(r"credit window ended", re.I)),
    ("spend cap reached", re.compile(r"\b(?:daily|total|monthly) cap\b|Claude cap of|no list price", re.I)),
    ("quota used up", _QUOTA),
    ("API key missing or refused", re.compile(r"API key|ANTHROPIC_API_KEY|keychain item|key_command|refused the key|"
                                              r"AuthenticationError|PermissionDeniedError", re.I)),
)


def trouble(text: str) -> str:
    """Which credit, quota, cap or key trouble a step's error or pause is, in a few words; "" for anything else."""
    if HELD in text:
        return ""
    return next((kind for kind, pattern in _KINDS if pattern.search(text)), "")


def cloud_steps(cfg: Config) -> list[tuple[str, str]]:
    """llm.order's steps off this computer, as (backend, model)."""
    from . import llmorder  # it imports this module
    return [s for s in llmorder.steps(cfg) if s[0] != "local"]


def applies(cfg: Config) -> bool:
    """Whether there is a flag to keep: llm.order with a cloud step and `local` to go to."""
    backends = [fallback_entry(e)[0] for e in cfg.llm.order]
    return "local" in backends and any(b != "local" for b in backends)


def read(store: Store) -> dict:
    """{value, since, pools: {pool: {name, why, until}}, checked, result}. value true when nothing was ever kept."""
    return {"value": True, "since": "", "pools": {}, "checked": "", "result": [], **(store.flag(FLAG) or {})}


def _time(stamp: str) -> datetime | None:
    return datetime.fromisoformat(stamp) if stamp else None


def _comes_back(cfg: Config, store: Store, backend: str, model: str, text: str, now: datetime) -> datetime | None:
    """When a step that is out is known to be back, or None: a Claude cap's midnight or renewal, the end of a pause
    that names its time, the wait the error asks for, or, for Claude out of credit on a monthly credit, its renewal."""
    from . import followup, llmorder
    if backend == "claude":
        why, until = llmorder.claude_caps(cfg, store, model, now)
        if why:
            return until
    pause = step_pause(store.scorers_down(now), scorer_id(backend, model))
    if pause and NO_TIME not in pause["reason"] and trouble(pause["reason"]) == "quota used up":
        until = datetime.fromisoformat(pause["until"])
        if until < UNTIL_RESUMED:
            return until
    if wait := reset_wait(text):
        return now + wait
    if backend == "claude" and trouble(text) == "out of credit" and (entry := followup.credit_entry(cfg)):
        return credit.renewal(entry, now)
    return None


def verdict(cfg: Config, store: Store, backend: str, model: str, text: str, now: datetime | None = None) -> dict | None:
    """{name, why, until} when this error or reason says the step is out (see trouble), else None."""
    from . import llmorder
    now = now or datetime.now(UTC)
    if not (why := trouble(text)):
        return None
    until = _comes_back(cfg, store, backend, model, text, now)
    return {"name": llmorder.name(backend, model), "why": why,
            "until": until.astimezone(UTC).isoformat(timespec="seconds") if until else ""}


def current(cfg: Config, store: Store, backend: str, model: str, now: datetime | None = None) -> dict | None:
    """The verdict on a step without calling it: Claude's caps and dates, else a pause on it or its pool."""
    from . import llmorder
    now = now or datetime.now(UTC)
    if backend == "claude" and (why := llmorder.claude_caps(cfg, store, model, now)[0]):
        return verdict(cfg, store, backend, model, why, now)
    if pause := step_pause(store.scorers_down(now), scorer_id(backend, model)):
        return verdict(cfg, store, backend, model, pause["reason"], now)
    return None


def held(store: Store, backend: str, model: str, now: datetime | None = None) -> str:
    """Why a cloud step isn't asked while the flag is false, or "": a step it doesn't list, or one whose return time
    has passed, is tried."""
    state = read(store)
    found = state["pools"].get(pool_of(scorer_id(backend, model)))
    if state["value"] or found is None:
        return ""
    now = now or datetime.now(UTC)
    until = _time(found["until"])
    if until and now >= until:
        return ""
    when = f"tried again {pause_end(found['until'])}" if until else f"next check {_said(next_check(state))}"
    return f"cloud models are out ({found['why']}), so it isn't asked: {when}"


def failed(cfg: Config, store: Store, backend: str, model: str, text: str, now: datetime | None = None) -> dict | None:
    """A cloud step's failure: its verdict, kept for the step while the flag is false (its new return time)."""
    found = verdict(cfg, store, backend, model, text, now)
    state = read(store)
    if found and not state["value"]:
        state["pools"][pool_of(scorer_id(backend, model))] = found
        store.set_flag(FLAG, state)
    return found


def succeeded(store: Store, by: str = "") -> bool:
    """A cloud model answered: the flag is true. Whether that changed it."""
    state = read(store)
    if state["value"]:
        return False
    store.set_flag(FLAG, {**state, "value": True, "since": "", "pools": {}})
    store.log("score", "Cloud models are back: llm.order asks them again", by=by or "cloud")
    return True


def note(seen: dict[str, dict | None], backend: str, model: str, found: dict | None):
    """Keep a step's verdict in `seen` for local_answered: a pool with any other kind of failure stays None."""
    pool = pool_of(scorer_id(backend, model))
    if not (pool in seen and seen[pool] is None):
        seen[pool] = found


def local_answered(cfg: Config, store: Store, seen: dict[str, dict | None], by: str = "",
                   now: datetime | None = None) -> bool:
    """The local model answered. The flag turns false when every cloud step of the order is out: as this request met
    it (`seen`: {pool: its verdict, None for another kind of failure}), else as it stands now (current). Whether it
    turned."""
    if not applies(cfg) or not read(store)["value"]:
        return False
    now = now or datetime.now(UTC)
    pools = {}
    for backend, model in cloud_steps(cfg):
        pool = pool_of(scorer_id(backend, model))
        found = seen[pool] if pool in seen else current(cfg, store, backend, model, now)
        if not found:
            return False
        pools[pool] = found
    store.set_flag(FLAG, {"value": False, "since": now.isoformat(timespec="seconds"), "pools": pools,
                          "checked": "", "result": []})
    store.log("score", "Cloud models are out: the model on this computer answers until they're back", ok=False,
              detail=[f"{p['name']}: {p['why']}" for p in pools.values()], by=by or "cloud")
    return True


def next_check(state: dict) -> datetime:
    """The first CHECK_AT (local time) after the flag turned false or the last check, whichever is later."""
    last = max(filter(None, (_time(state["since"]), _time(state["checked"]))), default=datetime.now(UTC)).astimezone()
    at = datetime.combine(last.date(), CHECK_AT).astimezone()
    return at if at > last else datetime.combine(last.date() + timedelta(days=1), CHECK_AT).astimezone()


def _said(at: datetime) -> str:
    return at.astimezone().strftime("%a %b %-d %-I:%M %p")


def due(cfg: Config, store: Store, now: datetime | None = None) -> bool:
    """Whether the daily check is to run: the flag is false and its time has come."""
    if not applies(cfg):
        return False
    state = read(store)
    return not state["value"] and (now or datetime.now(UTC)) >= next_check(state)


def own_limit(cfg: Config, store: Store, model: str, now: datetime | None = None) -> str:
    """Which of jobwatch's own limits holds Claude back, naming the setting and what to do, or "". Credit bought on
    the account changes none of them."""
    from . import followup
    entry = followup.credit_entry(cfg)
    if model not in PRICES:
        return f"jobwatch has no list price for {model}, so it can't cap its spend: name another model in llm.order"
    today = credit.today_eastern(now)
    if entry:
        if (until := entry_until(entry)) and today >= until:
            return (f"jobwatch's end date: the scoring.fallback entry \"{entry}\" ended on {until.isoformat()}. A "
                    "top-up doesn't move it: set a later day there")
        money = credit.budget(cfg, store, entry, now)
        spent, cap, day_spent, day_cap = money.spent, money.cap, money.day_spent, money.day_cap
        whole = "scoring.credit.total_usd" if money.since is None else "scoring.credit.monthly_usd"
    else:
        day_spent, spent = store.credit_spent(today)
        day_cap, cap, whole = cfg.score_credit_daily, cfg.score_credit_total, "scoring.credit.total_usd"
    top_up = "A top-up doesn't raise jobwatch's caps:"
    if spent >= cap:
        renews = "" if whole.endswith("total_usd") else " or wait for the renewal"
        return (f"jobwatch's own spend cap, ${spent:.2f} of ${cap:.2f} ({whole}). {top_up} raise that setting"
                f"{renews}, then Check now")
    if day_spent >= day_cap:
        return (f"jobwatch's own daily cap, ${day_spent:.2f} of ${day_cap:.2f} today (scoring.credit.daily_usd). "
                f"{top_up} raise that setting, then Check now, or wait for midnight Eastern")
    return ""


def check(cfg: Config, store: Store, by: str = "", now: datetime | None = None) -> dict:
    """Ask each cloud step of llm.order the tiny made-up question (llmorder.probe), whatever pause a run left on it.
    {available, steps: [{name, state: "back", "out" or "held", why}]}: held, not asked, by jobwatch's own cap or end
    date (own_limit), a hold made by hand, or an unreadable never-send file. A cap's pause with room again (the total
    cap's too, which no clock ends) is cleared."""
    from . import followup, llmorder
    now = now or datetime.now(UTC)
    store.set_flag(FLAG, {**read(store), "checked": now.isoformat(timespec="seconds")})  # claimed: not run twice
    if entry := followup.credit_entry(cfg):
        hold_credit(cfg, store, entry, now)
    out = []
    for backend, model in cloud_steps(cfg):
        step = scorer_id(backend, model)
        pool = pool_id(pool_of(step))
        row = {"name": llmorder.name(backend, model), "state": "held", "why": ""}
        out.append(row)
        if backend == "claude":
            if why := own_limit(cfg, store, model, now):
                row["why"] = why
                failed(cfg, store, backend, model, llmorder.claude_caps(cfg, store, model, now)[0], now)
                continue
            if store.scorers_down(now).get(pool, {}).get("reason", "").startswith(credit.CAPS):
                store.clear_scorer_down(pool)  # the cap has room now
        pause = step_pause(store.scorers_down(now), step)
        if pause and pause["reason"].startswith(HELD):
            what = f"--pool {pause['pool']}" if pause.get("pool") else step.removesuffix(":")
            row["why"] = (f"held by hand until {pause_end(pause['until'])}: free it with `jobwatch scorers --resume "
                          f"{what}`")
            continue
        try:
            llmorder.probe(cfg, backend, model)
        except llmorder.Skip as e:
            row["why"] = str(e)
            failed(cfg, store, backend, model, str(e), now)
            continue
        except Exception as e:  # whatever the client raised: said, and the flag stays as it is
            row.update(state="out", why=llmorder.plain(e))
            failed(cfg, store, backend, model, f"{type(e).__name__}: {e}", now)
            continue
        row.update(state="back", why="it answered")
        for sid in (step, pool):
            if not store.scorers_down(now).get(sid, {}).get("reason", "").startswith(HELD):
                store.clear_scorer_down(sid)
    if any(r["state"] == "back" for r in out):
        succeeded(store, by)
    state = read(store)
    store.set_flag(FLAG, {**state, "checked": now.isoformat(timespec="seconds"), "result": out})
    return {"available": state["value"], "steps": out}


def line(row: dict) -> str:
    """One of check()'s steps in plain words."""
    if row["state"] != "held":
        return f"{row['name']}: {'back' if row['state'] == 'back' else 'still out'}: {row['why']}"
    lead = "not asked, held by" if row["why"].startswith("jobwatch's ") else "not asked,"
    return f"{row['name']}: {lead} {row['why']}"


def local_scored(cfg: Config, store: Store) -> list:
    """Today's and queued jobs whose score the local model made as a stand-in, open ones not already marked to be
    scored again: what the page offers to rescore once the cloud models are back (never done by itself)."""
    return [e for e in rescore_line(cfg, store)
            if str(e.fit.get("scored_by") or "").startswith("local:") and not e.fit.get("stale")]


def mark_local_scored(cfg: Config, store: Store) -> int:
    """Mark local_scored()'s scores stale, so they are scored again: asked for, by button or command. How many."""
    keys = [k for e in local_scored(cfg, store) for k in e.keys]
    return scorestate.mark_text_changed(cfg, store, keys, RESCORE_WHY, scope="jobs the local model stood in for")


def status(cfg: Config, store: Store) -> dict:
    """For the page and the command: {ordered (llm.order has a cloud step), available, since, checked, next_check (""
    while available or with no local step), out: the steps that are out [{name, why, until}], result: the last check's
    steps, each with its `line`}."""
    state = read(store)
    coming = next_check(state).isoformat(timespec="seconds") if applies(cfg) and not state["value"] else ""
    return {"ordered": bool(cfg.llm.order and cloud_steps(cfg)), "available": state["value"],
            "since": state["since"], "checked": state["checked"],
            "result": [{**r, "line": line(r)} for r in state["result"]],
            "next_check": coming, "out": list(state["pools"].values())}
