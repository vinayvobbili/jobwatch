"""The Message Batches API for Prepare at half price (callbook.py): the open asks of every job in one batch, its
answers kept back in each job's call book, and its cost in the credit ledger, at the batch's half price, when it is
collected.

A batch answers within 24 hours, usually much sooner. An ask that comes back errored, expired or canceled is never sent
again at full price by itself: its job stops with the reason and a "Retry at normal price" for the person to press.
Only the Claude API answers here, with exactly the requests a live Prepare would send (the same model, settings and
privacy filtering: llmorder.gated and resume-kit's own run before a request is written to a book).
"""

from __future__ import annotations

import json
from datetime import datetime

from . import chat, credit
from .config import Config
from .scorestats import BATCH, cost_usd
from .store import Store

OUT_GUESS = 2500   # output tokens a Prepare call writes, thinking included, for the estimate before a batch is sent
CHARS_A_TOKEN = 3.5
WHY = {"errored": "Claude couldn't answer one of its requests ({detail})",
       "expired": "the overnight batch ran out of time (24 hours) before it answered",
       "canceled": "the overnight batch was canceled"}


class BatchUnavailable(Exception):
    """The Batches API can't be reached here: no Anthropic SDK or no API key."""


def _client(cfg: Config):
    c = cfg.chat
    try:
        chat.check("claude", c.keychain, c.key_command)  # puts the key from the keychain in the environment
    except chat.ChatUnavailable as e:
        raise BatchUnavailable(str(e)) from None
    try:
        import anthropic
    except ImportError:  # a plain install: the Claude SDK comes with the add-on
        from .ai import INSTALL_SCORE
        raise BatchUnavailable(f"the batch service needs the Claude add-on: {INSTALL_SCORE}") from None
    return anthropic.Anthropic()


def _sendable(params: dict) -> dict:
    """The request as a batch takes it: no streaming, and no prompt-cache write. A live call's cache_control pays 1.25
    times the input price for a prefix the next turn reads back; every batch request is asked once, so it would pay
    that and read nothing."""
    return {k: v for k, v in params.items() if k not in ("stream", "cache_control")}


def estimate(params: dict) -> float:
    """What one request should cost in a batch (half price), from its size: a guess, for the cap check before
    sending."""
    size = len(json.dumps([params.get("system", ""), params.get("messages", [])], ensure_ascii=False))
    return price(params.get("model", ""), {"input_tokens": int(size / CHARS_A_TOKEN),
                                           "output_tokens": min(int(params.get("max_tokens") or OUT_GUESS), OUT_GUESS)})


def price(model: str, usage: dict, batch: bool = True) -> float:
    """A call's dollars at list price, half of it in a batch; 0 for a model with no list price."""
    row = {"cache_write_tokens": 0, "cache_read_tokens": 0, **usage, "model": model, "batch": batch}
    return cost_usd(row) or 0.0


def submit(cfg: Config, requests: dict[str, dict]) -> str:
    """Send {custom id: request} as one batch; its id. The requests are the SDK's Request shape as plain dicts (its
    types are TypedDicts), so nothing here needs the SDK itself."""
    got = _client(cfg).messages.batches.create(requests=[
        {"custom_id": cid, "params": _sendable(p)} for cid, p in requests.items()])
    return got.id


def ended(cfg: Config, batch_id: str) -> bool:
    return _client(cfg).messages.batches.retrieve(batch_id).processing_status == "ended"


def _usage(u) -> dict[str, int]:
    return {"input_tokens": getattr(u, "input_tokens", 0) or 0, "output_tokens": getattr(u, "output_tokens", 0) or 0,
            "cache_write_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
            "cache_read_tokens": getattr(u, "cache_read_input_tokens", 0) or 0}


def read(result) -> dict:
    """One result as {ok, text, usage, model} or {ok: False, why}."""
    kind = result.result.type
    if kind == "succeeded":
        msg = result.result.message
        if getattr(msg, "stop_reason", "") == "refusal":
            return {"ok": False, "why": "Claude declined to answer one of its requests"}
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return {"ok": True, "text": text, "usage": _usage(msg.usage), "model": msg.model}
    detail = ""
    if kind == "errored":
        err = getattr(result.result, "error", None)
        detail = getattr(getattr(err, "error", None), "message", "") or getattr(err, "type", "") or "an error"
    why = WHY.get(kind, "the batch gave no answer ({detail})")
    return {"ok": False, "why": why.format(detail=detail[:160] or kind)}


def collect(cfg: Config, store: Store, batch_id: str) -> dict[str, dict]:
    """{custom id: read()} of an ended batch, each answer's cost put in the credit ledger at half price."""
    out = {}
    for result in _client(cfg).messages.batches.results(batch_id):
        got = out[result.custom_id] = read(result)
        if got["ok"]:
            credit.record(store, {"model": got["model"], "batch": True, **got["usage"]})
    return out


def spent(usage: dict, model: str) -> float:
    return price(model, usage)


def room(cfg: Config, store: Store, now: datetime | None = None) -> tuple[float, str, datetime | None]:
    """(dollars the Claude caps leave now, why there is none, when more comes): the credit entry's daily and cycle
    caps (credit.budget), else scoring.credit's daily and total caps, as llmorder.claude_caps reads them."""
    from .followup import credit_entry
    entry = credit_entry(cfg)
    if entry:
        if why := credit.skip_reason(cfg, store, entry, now):
            pause = credit.cap_pause(cfg, store, entry, now)
            return 0.0, why, pause[1] if pause and pause[1] < credit.UNTIL_RESUMED else None
        money = credit.budget(cfg, store, entry, now)
        day, whole = money.day_cap - money.day_spent, money.cap - money.spent
        lifts = credit.next_midnight(now) if day <= whole else credit.renewal(entry, now)
    else:
        today, total = store.credit_spent(credit.today_eastern(now))
        day, whole = cfg.score_credit_daily - today, cfg.score_credit_total - total
        lifts = credit.next_midnight(now) if day <= whole else None
    left = max(0.0, min(day, whole))
    why = "" if left > 0 else ("today's Claude cap is spent" if day <= whole else "the Claude credit's cap is spent")
    return left, why, lifts


DEFAULT_JOB_USD = 0.40  # a whole Prepare at the normal price, until this computer has batched some
DEFAULT_MINUTES = 40    # and how long its rounds take


def _middle(values: list) -> float:
    return sorted(values)[len(values) // 2]


def job_usd(store: Store) -> tuple[float, int]:
    """(what one Prepare's Claude calls cost at the normal price, how many past packets say so): twice the middle of
    what whole packets cost through the batch service (prepmany.made), else DEFAULT_JOB_USD. Only those are counted
    from the service's own token counts; "How this was made" keeps the calls of each step's last run alone."""
    from . import prepmany
    costs = [m["usd"] for m in prepmany.made(store)]
    if not costs:
        return DEFAULT_JOB_USD, 0
    return round(_middle(costs) / BATCH, 3), len(costs)


def quote(store: Store, jobs: int, batch: bool) -> dict:
    """{usd, each, from_n, batch, minutes}: what Preparing `jobs` jobs should cost, and for a batch how long it takes
    (the jobs share their rounds, so several take about as long as one), said before it starts."""
    from . import prepmany
    each, n = job_usd(store)
    each = each * BATCH if batch else each
    took = [m["minutes"] for m in prepmany.made(store) if m.get("minutes")]
    return {"usd": round(each * jobs, 2), "each": round(each, 3), "from_n": n, "batch": batch,
            "minutes": int(_middle(took)) if took else DEFAULT_MINUTES}
