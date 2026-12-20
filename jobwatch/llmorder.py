"""One order of AIs for what jobwatch asks a model, `llm.order` in the watchlist (fit scores follow it too, through
config._scoring_by_order and scoring_inputs):

    llm:
      order: [claude, "agy:claude-sonnet-5-5-high", "agy:gemini-4-hydrogen-high", local]
      never_send: ~/Documents/never-send.txt

Unset (the default) changes nothing: every feature keeps its own setting. Set, each request goes to the first step
that can answer, and the answer says who wrote it and why an earlier step didn't. A step is tried next only before
the first words arrive.

- claude: Anthropic's API, on the API credit's terms: a dated or monthly claude entry of scoring.fallback must be
  open (see credit.py), and without one scoring.credit's daily_usd and total_usd cap it. Every call's cost goes in
  the same ledger as the fit scores'.
- agy: Google's Antigravity CLI, with every tool denied for the call (agytext.py), since the text it reads holds
  other people's words (postings, emails).
- local: the shared model server on this computer.

Whatever goes to claude or agy passes neversend.redact first: no password, key, token, ID or account number, and no
line the never-send file matches. If that file can't be read, nothing is sent and only `local` can answer.

When every cloud step is out of credit or quota, requests go straight to local until one is back: see cloudcredits.py.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from . import agytext, callbook, callrec, chat, cloudcredits, credit, followup, neversend, watch
from .config import Config, fallback_entry
from .models import Job
from .resume import resume_text
from .score import UNTIL_RESUMED
from .scorestats import PRICES
from .store import Store

AGY_TIMEOUT = 150  # seconds: a long prompt through a slow model, with someone waiting


class Skip(RuntimeError):
    """A step that isn't tried, with the reason as it's shown."""


@dataclass(frozen=True)
class Prompt:
    """One request: the instructions, the conversation, the longest reply. say: what a local model is about to do."""
    system: str
    messages: list[dict]
    max_tokens: int
    say: str = ""


def steps(cfg: Config) -> list[tuple[str, str]]:
    """llm.order as (backend, model), each model filled in ("" for the local server, which picks its own)."""
    out = []
    for entry in cfg.llm.order:
        backend, model = fallback_entry(entry)
        if backend == "claude":
            model = model or cfg.chat.claude_model
        elif backend == "agy":
            model = model or followup.agy_model(cfg)
        out.append((backend, model))
    want = callrec.first()  # a Prepare step's model setting (prepset.py): that step of the order goes first
    hit = next((s for s in out if want[0] and s[0] == want[0] and (not want[1] or s[1] == want[1])), None)
    return [hit, *[s for s in out if s != hit]] if hit else out


def name(backend: str, model: str = "") -> str:
    if backend == "local":
        return "this computer"
    return f"{'Claude' if backend == 'claude' else backend} ({model})"


def describe(cfg: Config) -> str:
    """ "Claude (claude-sonnet-5-5), then agy (...), then this computer"."""
    return ", then ".join(name(*s) for s in steps(cfg))


def where(cfg: Config) -> dict:
    """What the page shows about where a request goes, before anyone has answered (chat.where's shape)."""
    found = steps(cfg)
    if all(b == "local" for b, _ in found):
        return chat.where("local")
    labels = list(dict.fromkeys({"claude": "Claude", "agy": "agy", "local": "this computer"}[b] for b, _ in found))
    return {"backend": "order", "model": describe(cfg), "label": ", ".join(labels), "local": False}  # short: a header


def here(cfg: Config) -> dict:
    """where() with llm.order set, else the chat's own backend (chat.where)."""
    return where(cfg) if cfg.llm.order else chat.where(cfg.chat.backend, cfg.chat.model)


def state(cfg: Config) -> dict:
    """here() plus whether a question can be answered now (ready, else problem in plain words) and whether there is a
    resume to read (resume), so the page offers only what can work. With llm.order its steps decide when asked."""
    info = dict(here(cfg))
    info["resume"] = bool(cfg.resume and cfg.resume.is_file())
    info["ready"], info["problem"] = True, ""
    if not cfg.llm.order:
        try:
            chat.check(cfg.chat.backend, cfg.chat.keychain, cfg.chat.key_command)
        except chat.NoLocalServer:  # in the page's words: no address or env var
            info["ready"], info["problem"] = False, chat.NO_MODEL
        except chat.ChatUnavailable as e:
            info["ready"], info["problem"] = False, str(e)
    return info


def who(got: dict) -> str:
    """Who wrote something, from complete()'s dict; one saved earlier has none."""
    return got.get("label") or "an AI of your order (llm.order)"


def note(got: dict) -> str:
    """Why earlier steps didn't write it and what was kept back, as sentences for a draft's warnings; "" when the
    first step wrote it from the whole request."""
    out = [f"{why}." for why in got.get("skipped") or ()]
    if out:
        out.append(f"Written by {who(got)}.")
    if n := got.get("removed"):
        out.append(f"{n} private {'item was' if n == 1 else 'items were'} left out of what was sent.")
    return " ".join(out)


def claude_caps(cfg: Config, store: Store, model: str, now=None) -> tuple[str, datetime | None]:
    """(why jobwatch's own limits keep Claude from being asked, when that lifts by itself): the credit's dates and
    caps, or no list price to cap it by. ("", None) when they allow it."""
    entry = followup.credit_entry(cfg)
    if entry:
        if why := credit.skip_reason(cfg, store, entry, now):
            pause = credit.cap_pause(cfg, store, entry, now)
            lifts = pause and pause[1] < UNTIL_RESUMED and not why.startswith(("credit window", "no list price"))
            return why, pause[1] if lifts else None
    else:
        today, total = store.credit_spent(credit.today_eastern(now))
        if total >= cfg.score_credit_total:
            return f"the Claude cap of ${cfg.score_credit_total:.2f} (scoring.credit.total_usd) is spent", None
        if today >= cfg.score_credit_daily:
            return (f"today's Claude cap of ${cfg.score_credit_daily:.2f} (scoring.credit.daily_usd) is spent",
                    credit.next_midnight(now))
    if model not in PRICES:
        return f"no list price for {model}, so its spend can't be capped", None
    return "", None


def claude_blocked(cfg: Config, store: Store, model: str, now=None) -> str:
    """Why Claude isn't asked now, or "": the credit's dates and caps, no list price to cap it by, or a pause."""
    if why := claude_caps(cfg, store, model, now)[0]:
        return why
    entry = followup.credit_entry(cfg)
    step = watch.scorer_id(*fallback_entry(entry)) if entry else watch.scorer_id("claude", model)
    if pause := watch.step_pause(store.scorers_down(), step):
        return f"paused until {watch.pause_end(pause['until'])}: {pause['reason']}"
    return ""


def _with_store(cfg: Config, fn):
    store = Store(cfg.state)  # its own: a reply streams after the caller's store is closed
    try:
        return fn(store)
    finally:
        store.close()


def _record(cfg: Config, model: str, usage, wrote: int):
    """A Claude call's tokens in the credit ledger. A reply cut short reports no final count: about four
    characters a token."""
    row = {"model": model, "input_tokens": usage.input_tokens or 0,
           "output_tokens": max(usage.output_tokens or 0, wrote // 4),
           "cache_write_tokens": getattr(usage, "cache_creation_input_tokens", 0) or 0,
           "cache_read_tokens": getattr(usage, "cache_read_input_tokens", 0) or 0}
    _with_store(cfg, lambda store: credit.record(store, row))
    callrec.usage(model, row)


def gated(cfg: Config, prompt: Prompt) -> tuple[Prompt, int]:
    """(the request as it may leave this computer, how many things were taken out)."""
    never = _never(cfg)
    system, count = neversend.redact(prompt.system, never)
    messages = []
    for m in prompt.messages:
        text, n = neversend.redact(m["content"], never)
        count += n
        messages.append({**m, "content": text})
    return replace(prompt, system=system, messages=messages), count


def scoring_inputs(cfg: Config, backend: str, jobs: list[Job], kwargs: dict) -> tuple[list[Job], Path | None, dict]:
    """What the fit scorer reads, as it may leave this computer: (the jobs, the resume's file, score_jobs' context
    and prompts). The same as given without llm.order or for the local model. A resume with something to take out is
    scored from a cleaned copy in the cache. Skip when the never-send file or the resume can't be read."""
    if not cfg.llm.order or backend == "local":
        return jobs, cfg.resume, kwargs
    never = _never(cfg)
    jobs = [replace(j, description=neversend.redact(j.description, never)[0]) for j in jobs]
    resume = cfg.resume
    if resume and resume.is_file():
        if not (text := resume_text(resume)):
            raise Skip(f"{resume.name} can't be read here to check it for secrets (is shortlist-ai installed?)")
        clean, count = neversend.redact(text, never)
        if count:
            resume = cfg.cache / "redacted" / f"resume-{hashlib.sha256(clean.encode()).hexdigest()[:12]}.md"
            resume.parent.mkdir(parents=True, exist_ok=True)
            resume.write_text(clean, encoding="utf-8")
    kwargs = dict(kwargs)
    if kwargs.get("context"):
        kwargs["context"] = neversend.redact(kwargs["context"], never)[0]
    if kwargs.get("prompts"):
        kwargs["prompts"] = {k: neversend.redact(v, never)[0] for k, v in kwargs["prompts"].items()}
    return jobs, resume, kwargs


def _never(cfg: Config) -> tuple:
    try:
        return neversend.load(cfg.llm.never_send)
    except neversend.Unreadable as e:
        raise Skip(str(e)) from None


def _flat(prompt: Prompt) -> str:
    """The whole request as the one text agy takes."""
    parts = [prompt.system] if prompt.system else []
    if len(prompt.messages) == 1:
        parts.append(prompt.messages[0]["content"])
    else:
        parts += ["## The conversation",
                  *(f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content']}" for m in prompt.messages),
                  "Reply to the user's last message, as the assistant."]
    return "\n\n".join(parts)


def _ask_claude(cfg: Config, model: str, prompt: Prompt, pauses: bool = True) -> Iterator[str | dict]:
    """pauses=False: only jobwatch's own limits keep it from being asked (a check of whether it's back)."""
    gate = claude_blocked if pauses else lambda *a: claude_caps(*a)[0]
    effort = callrec.effort()
    # an answer a batch already paid for (callbook.py) is used whatever the caps say now: they counted it
    paid = callbook.active() and callbook.answer(chat.claude_params(prompt.system, prompt.messages, model,
                                                                    prompt.max_tokens, effort))
    if not paid and (why := _with_store(cfg, lambda store: gate(cfg, store, model))):
        raise Skip(why)
    chat.check("claude", cfg.chat.keychain or followup.KEYCHAIN, cfg.chat.key_command)
    return chat._claude(prompt.system, prompt.messages, model, prompt.max_tokens,
                        used=lambda usage, wrote: _record(cfg, model, usage, wrote),
                        **({"effort": effort} if effort else {}))


def _ask_agy(cfg: Config, model: str, prompt: Prompt, pauses: bool = True) -> Iterator[str]:
    step = watch.scorer_id("agy", model)
    if pauses and (pause := _with_store(cfg, lambda store: watch.step_pause(store.scorers_down(), step))):
        raise Skip(f"paused until {watch.pause_end(pause['until'])}: {pause['reason']}")

    def answer():
        yield followup._THINK.sub("", agytext.complete(_flat(prompt), model, timeout=AGY_TIMEOUT)).strip()
    return answer()


def _ask_local(prompt: Prompt) -> Iterator[str | dict]:
    chat.check("local")
    return chat.reply("local", prompt.system, prompt.messages, max_tokens=prompt.max_tokens,
                      **({"say": prompt.say} if prompt.say else {}))


PROBE = Prompt("This is a connection check.", [{"role": "user", "content": "Reply with the one word: ready"}], 16)


def probe(cfg: Config, backend: str, model: str):
    """One tiny made-up question to a cloud step, whatever pause is on it (cloudcredits.check): nothing of yours is
    sent, and Claude's cost goes in the ledger. Raises when no answer comes."""
    prompt, _ = gated(cfg, PROBE)
    pieces = (_ask_claude if backend == "claude" else _ask_agy)(cfg, model, prompt, pauses=False)
    if not [p for p in pieces if isinstance(p, str) and p]:  # read to its end, so its cost is counted
        raise RuntimeError("it gave no answer")


def plain(e: Exception) -> str:
    """Why a step didn't answer, in plain words."""
    kind, said = type(e).__name__, followup._scrub(str(e)).strip().rstrip(".")
    if isinstance(e, (Skip, chat.ChatUnavailable)):
        return said
    if kind == "AgyFailed" and said.startswith("agy's quota"):
        return "agy's quota or rate limit is used up"
    if "credit balance" in said.lower():
        return "the Claude account has no credit left"
    known = {"RateLimitError": "Claude's rate limit was reached", "AuthenticationError": "Claude refused the API key",
             "PermissionDeniedError": "Claude refused the API key", "APIConnectionError": "Claude couldn't be reached",
             "APITimeoutError": "Claude didn't answer in time", "OverloadedError": "Claude is overloaded"}
    return known.get(kind) or (said[:160] if kind == "AgyFailed" else f"{kind}: {said[:160]}")


def _held(cfg: Config, backend: str, model: str) -> str:
    return _with_store(cfg, lambda store: cloudcredits.held(store, backend, model))


def _learn_answered(cfg: Config, backend: str, seen: dict):
    """What an answer says of the cloud models: a cloud one's that they are back; the local one's, maybe, that they
    are all out (cloudcredits.local_answered)."""
    _with_store(cfg, lambda store: cloudcredits.local_answered(cfg, store, seen, by="llm") if backend == "local"
                else cloudcredits.succeeded(store, by="llm"))


def _learn_failed(cfg: Config, backend: str, model: str, e: Exception, seen: dict):
    said = f"{type(e).__name__}: {e}"
    cloudcredits.note(seen, backend, model, _with_store(
        cfg, lambda store: cloudcredits.failed(cfg, store, backend, model, said)))


def stream(cfg: Config, cloud: Prompt, local: Callable[[], Prompt] | None = None) -> Iterator[str | dict]:
    """The reply from the first step of llm.order that answers, in pieces as chat.reply gives them. Before the
    first words comes {"answered": who, "backend", "model", "local", "skipped": why each earlier step didn't,
    "removed": things not sent}; {"status"} lines say who is being asked. `cloud`: the request for claude and agy
    (gated here); `local`: the one for the model on this computer, when it should get something shorter.
    chat.ChatUnavailable when no step answers."""
    skipped: list[str] = []
    flagged = cloudcredits.applies(cfg)  # the flag of whether the cloud models have credit (cloudcredits.py)
    seen: dict[str, dict | None] = {}    # and what this request learned of each
    for backend, model in steps(cfg):
        who = name(backend, model)
        if flagged and backend != "local" and (why := _held(cfg, backend, model)):
            skipped.append(f"{who[0].upper()}{who[1:]} didn't answer: {why}")
            callrec.note(backend, model, failed=why)
            continue
        so_far = "".join(f"{s}. " for s in skipped)
        yield {"status": f"{so_far}Asking {who}"}
        answered = False
        pieces = None
        try:
            if backend == "local":
                prompt, removed = (local() if local else cloud), 0
                pieces = _ask_local(prompt)
            else:
                prompt, removed = gated(cfg, cloud)
                pieces = (_ask_claude if backend == "claude" else _ask_agy)(cfg, model, prompt)
            for piece in pieces:
                if isinstance(piece, str):
                    if not piece:
                        continue
                    if not answered:
                        answered = True
                        callrec.note(backend, model, effort=callrec.effort() if backend == "claude" else "")
                        if flagged:
                            _learn_answered(cfg, backend, seen)
                        yield {"answered": who, "backend": backend, "model": model or "local model",
                               "local": backend == "local", "skipped": list(skipped), "removed": removed}
                    yield piece
                elif "status" in piece:
                    yield {"status": so_far + piece["status"]}
                elif answered:  # what the model reports about its reply
                    yield piece
        except Exception as e:
            if answered:
                raise
            skipped.append(f"{who[0].upper()}{who[1:]} didn't answer: {plain(e)}")
            callrec.note(backend, model, failed=plain(e))
            if flagged and backend != "local":
                _learn_failed(cfg, backend, model, e, seen)
            continue
        finally:
            if close := getattr(pieces, "close", None):
                close()  # a reply stopped half way is still counted (see _record)
        if answered:
            return
        skipped.append(f"{who[0].upper()}{who[1:]} gave no answer")
        if flagged and backend != "local":
            cloudcredits.note(seen, backend, model, None)
    raise chat.ChatUnavailable("No model in llm.order could answer. " + " ".join(f"{s}." for s in skipped))


def complete(cfg: Config, cloud: Prompt, local: Callable[[], Prompt] | None = None) -> tuple[str, dict]:
    """stream() read to its end: (the text, where it ran: {backend, model, label, local, skipped, removed})."""
    text, got = [], {}
    for piece in stream(cfg, cloud, local):
        if isinstance(piece, str):
            text.append(piece)
        elif "answered" in piece:
            got = {"backend": piece["backend"], "model": piece["model"], "label": piece["answered"],
                   "local": piece["local"], "skipped": piece["skipped"], "removed": piece["removed"]}
    return followup._THINK.sub("", "".join(text)).strip(), got
