"""Where the model's verdicts on a job's missing keywords (atsjudge.py) are kept, and how they are asked for without
the page waiting.

They are kept beside the job's letters (covers/<job>/ats-judged.json) per keyword, with a fingerprint of the facts
and the version of the verdicts: a reopened or repeated check asks nothing, a new keyword is asked about alone, and
when the facts change (or the file holds an older kind of verdict) the keywords are asked about again.

With wait=False (the page) the keywords not judged yet are asked about on a thread of its own, one per job at a time,
and the check answers at once with the word match for those; the page asks `running` until it is done and checks
again. With wait=True (the CLI, an agent) the check waits for the answer, or for the thread already asking.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Callable
from pathlib import Path

from . import cover
from .models import Job
from .store import Store

FILE = "ats-judged.json"
VERSION = 2   # 1: shown or not; 2: shown, implied, absent or unsure

_LOCK = threading.Lock()
_RUNNING: dict[Path, threading.Thread] = {}


def norm(text: str) -> str:
    """Text as a quote is compared: case, spacing, curly quotes and dash kinds don't matter."""
    text = text.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"}))
    return " ".join(text.lower().split()).strip(" .,;:\"'")


def facts_digest(facts: list[dict]) -> str:
    return hashlib.sha256(json.dumps([[f["id"], f["text"]] for f in facts]).encode("utf-8")).hexdigest()[:16]


def path(store: Store, job: Job) -> Path:
    return cover.folder_of(store, job.key) / FILE


def _load(where: Path, digest: str) -> tuple[dict, str]:
    """(the kept {keyword: verdict}, who judged them) while the facts and the version are the same, else ({}, "")."""
    try:
        kept = json.loads(where.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, ""
    if not isinstance(kept, dict) or kept.get("v") != VERSION or kept.get("facts") != digest \
            or not isinstance(kept.get("judged"), dict):
        return {}, ""
    return kept["judged"], str(kept.get("by") or "")


def _save(where: Path, digest: str, judged: dict, by: str) -> None:
    try:
        where.parent.mkdir(parents=True, exist_ok=True)
        tmp = where.with_name(FILE + ".new")
        tmp.write_text(json.dumps({"v": VERSION, "facts": digest, "by": by, "judged": judged}, indent=1,
                                  ensure_ascii=False), encoding="utf-8")
        tmp.replace(where)
    except OSError:
        pass  # asked again next time


def _ask(where: Path, digest: str, new: list[str], work: Callable) -> None:
    """Ask about `new` and keep the answer with what is kept already (nothing, when no model answered)."""
    got = work(new)
    if got is not None:
        with _LOCK:
            judged, _ = _load(where, digest)
            _save(where, digest, {**judged, **got[0]}, got[1])


def running(where: Path, wait: float = 0) -> bool:
    """Whether the keywords kept at `where` are being asked about, after waiting up to `wait` seconds for it to end."""
    with _LOCK:
        t = _RUNNING.get(where)
    if t and wait:
        t.join(wait)
    return bool(t and t.is_alive())


def judged(where: Path, digest: str, terms: list[str], work: Callable[[list[str]], tuple[dict, str] | None],
           wait: bool) -> tuple[dict, str]:
    """(the verdicts kept for `terms` and the rest, who judged them). `work(new)` asks the model about the keywords
    not judged yet: ({keyword lowercased: verdict}, who) or None when no model answered."""
    kept, by = _load(where, digest)
    new = [t for t in terms if t.lower() not in kept]
    if not new:
        return kept, by
    from . import callbook
    wait = wait or callbook.active() is not None  # an overnight Prepare asks inline: its calls go to the batch
    with _LOCK:
        busy = _RUNNING.get(where)
        busy = busy if busy and busy.is_alive() else None
        if not busy and not wait:
            busy = _RUNNING[where] = threading.Thread(target=_ask, args=(where, digest, new, work),
                                                      name="jobwatch-ats-facts", daemon=True)
            busy.start()
            return kept, by
    if busy:
        if not wait:
            return kept, by
        busy.join()
        kept, by = _load(where, digest)
        new = [t for t in terms if t.lower() not in kept]
        if not new:
            return kept, by
    _ask(where, digest, new, work)
    return _load(where, digest)
