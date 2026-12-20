"""Prepare at half price: a job's Prepare run against a call book instead of the Claude API, for the Message Batches
API (prepbatch.py) to answer in bulk.

Prepare is a chain (bullet picks, the headline and summary, keywords, the letter, the final check), each call built
from the answers before it, so a batch can't hold a whole Prepare. Instead the chain runs inside `using(folder)`: a
Claude call whose answer is in the book is answered from it at once; one that isn't is written to the book's asks and
stops the run (`Deferred`). prepbatch.py sends every job's open asks in one batch, writes the answers back and runs
each chain again from the start of the step that stopped: the calls answered before replay in a moment, the run goes
one call further, and stops at the next new one. A few rounds and the chain is done.

A call is known by a fingerprint of its whole request (model, instructions, messages, limits), so an answer is only
ever used for the very request it was given for; what a call sends passes the same privacy filtering first
(llmorder.gated), so the batch sends exactly what a live Prepare would. resume-kit's own Claude calls use the same book
through $RESUME_KIT_CALL_BOOK (its callbook.py), and it ends with exit code DEFERRED_EXIT when one is new.

Nothing here spends: the batch's cost goes in the credit ledger when it is collected (prepbatch.py), and an answer
replayed here only joins "How this was made", at the batch's half price.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

ENV = "RESUME_KIT_CALL_BOOK"
DEFERRED_EXIT = 75  # resume-kit's exit code when it stopped at a call the book has no answer for
ASKS, ANSWERS, KEPT = "asks", "answers", "kept"  # KEPT: choices a run made that its replays must repeat

_BOOK: ContextVar[Path | None] = ContextVar("call_book", default=None)


class Deferred(BaseException):
    """A Claude call the book has no answer for yet: the run stops here and goes on once the batch has answered.

    A BaseException, so no `except Exception` on the way up (a fallback to the next model, a "the reading is only a
    help" guard) takes it for a failure and goes on without the answer."""


def active() -> Path | None:
    return _BOOK.get()


@contextmanager
def using(folder: Path):
    """Run the block against the call book in `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    token = _BOOK.set(folder)
    try:
        yield folder
    finally:
        _BOOK.reset(token)


def env() -> dict[str, str]:
    """What resume-kit is run with to use the same book; {} outside one."""
    return {ENV: str(book)} if (book := _BOOK.get()) else {}


def fingerprint(params: dict) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]


def _read(path: Path) -> dict | None:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return got if isinstance(got, dict) else None


def _write(path: Path, data: dict) -> None:
    from .filelock import write_json
    write_json(path, data, indent=None)


def once(name: str, run):
    """run()'s answer (plain data), kept in the book: a later replay of the step gets it without running again. For a
    call that changes what it reads (the final check fixes the resume, so asking again would be a new request, paid
    again). Its "How this was made" rows come back with it. Outside a book, just run()."""
    from . import callrec
    if not (book := _BOOK.get()):
        return run()
    path = book / KEPT / f"{name}.json"
    record = callrec.active()
    if got := _read(path):
        if record:
            record.rows.extend(got["rows"])
        return got["value"]
    start = len(record.rows) if record else 0
    value = run()
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, {"value": value, "rows": record.rows[start:] if record else []})
    return value


def forget(folder: Path) -> None:
    """A new run of the job starts: what `once` and resume-kit kept for the last one goes. Answers stay, each known by
    its whole request."""
    shutil.rmtree(folder / KEPT, ignore_errors=True)


def answer(params: dict, folder: Path | None = None) -> dict | None:
    """{text, usage, model} kept for this very request, or None."""
    book = folder or _BOOK.get()
    return _read(book / ANSWERS / f"{fingerprint(params)}.json") if book else None


def ask(params: dict) -> Deferred:
    """Write the request to the book's asks; the Deferred to raise."""
    book = _BOOK.get()
    key = fingerprint(params)
    if book and not (book / ASKS / f"{key}.json").is_file():
        _write(book / ASKS / f"{key}.json", {"params": params})
    return Deferred(key)


def replay(params: dict, model: str) -> Iterator[str | dict]:
    """A Claude call inside a book, in chat._claude's pieces: the kept answer's text, then what it says about itself.
    Deferred when the book has none."""
    from . import callrec
    got = answer(params)
    if got is None:
        raise ask(params)
    used = {k: int((got.get("usage") or {}).get(k) or 0) for k in
            ("input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens")}
    yield str(got.get("text") or "")
    callrec.usage(got.get("model") or model, used, batch=True)
    yield {"backend": "claude", "model": got.get("model") or model, "batch": True,
           "input_tokens": used["input_tokens"] + used["cache_write_tokens"] + used["cache_read_tokens"],
           "output_tokens": used["output_tokens"]}


def asks(folder: Path) -> dict[str, dict]:
    """{fingerprint: request} of the book's asks with no answer yet."""
    out = {}
    for path in sorted((folder / ASKS).glob("*.json")):
        if (folder / ANSWERS / path.name).is_file():
            continue
        if (got := _read(path)) and isinstance(got.get("params"), dict):
            out[path.stem] = got["params"]
    return out


def keep(folder: Path, key: str, text: str, usage: dict, model: str) -> None:
    """The batch's answer to one ask."""
    _write(folder / ANSWERS / f"{key}.json", {"text": text, "usage": usage, "model": model})
