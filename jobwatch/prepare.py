"""What Prepare has saved for a job, so a page that loads later can show it again: the kept resume, the last ATS check
and the newest cover letter version. Only successes are saved, so a step that failed shows nothing here.

The resume and the letters are kept by package.py and cover.py. The ATS check (ats.py) was only ever shown, so its last
result is kept beside the letters, in covers/<job>/ats.json: the score, the keywords found and missing, which file
was read, when, and fingerprints of the posting text and the resume it was read from, so a later change to either
marks it older. Everything here is read from files: no model, no PDF reader.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from . import cover
from .autofill import resume_for
from .config import Config
from .models import Job
from .store import Store

ATS_FILE = "ats.json"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def posting_digest(posting: Job) -> str:
    return _digest(posting.description.strip().encode("utf-8"))


def file_digest(path: Path | None) -> str:
    try:
        return _digest(path.read_bytes()) if path else ""
    except OSError:
        return ""


# What a kept check holds; the ones after "checks" came with the keyword pass (atsterms.py) and may be missing from
# a check kept before it.
ATS_KEYS = ("file", "tailored", "read_with", "chars", "score", "found", "missing", "checks", "found_n", "total",
            "ignored", "hard", "before", "first")


def save_ats(store: Store, job: Job, posting: Job, result: dict, resume: Path) -> None:
    """Keep an ATS check (what ats.check returns) as the job's latest, with when it ran and what it read."""
    where = cover.folder_of(store, job.key)
    where.mkdir(parents=True, exist_ok=True)
    keep = {k: result[k] for k in ATS_KEYS if k in result}
    keep.update(at=datetime.now().astimezone().isoformat(timespec="seconds"),
                posting=posting_digest(posting), resume=file_digest(resume))
    tmp = where / (ATS_FILE + ".new")
    tmp.write_text(json.dumps(keep, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(where / ATS_FILE)


def drop_general_ats(store: Store, apply: bool = True) -> list[str]:
    """The folders (job keys, as kept) whose saved ATS check read the general resume, not the job's own: their saved
    result is removed (`apply`), so no card shows it as the job's. Only the result goes: what a model read from the
    posting (ats-terms.json) stays, so the real check later costs no second read."""
    root = cover.folder_of(store, "x").parent
    found = []
    for path in sorted(root.glob(f"*/{ATS_FILE}")):
        try:
            general = json.loads(path.read_text(encoding="utf-8")).get("tailored") is False
        except (OSError, ValueError, AttributeError):
            continue
        if general:
            found.append(path.parent.name)
            if apply:
                path.unlink(missing_ok=True)
    return found


def saved_ats(cfg: Config, store: Store, job: Job, raw: bool = False) -> dict | None:
    """The job's last ATS check, with `older` true when its posting text or its resume is not what was read
    ({score, found, missing, checks, file, tailored, read_with, chars, at, older}, and the keyword pass's keys when it
    has them); None when none is saved. raw: as kept, with the fingerprints of what it read (posting, resume)."""
    path = cover.folder_of(store, job.key) / ATS_FILE
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved["found"], saved["missing"], saved["checks"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if raw:
        return saved
    posting = store.linked(job) or job
    older = saved.get("posting") != posting_digest(posting) \
        or saved.get("resume") != file_digest(resume_for(cfg, store, job))
    return {**{k: v for k, v in saved.items() if k not in ("posting", "resume")}, "older": older}


def older_than(made: str, built: str) -> bool:
    """Whether something made at `made` is from before the resume built at `built` (ISO times; the rule
    resumescore.state goes by for a score). False when either time isn't known."""
    if not made or not built:
        return False
    # to the second: a letter's time is kept no finer than that
    return datetime.fromisoformat(made) < datetime.fromisoformat(built).replace(microsecond=0)


def state(cfg: Config, store: Store, job: Job, resume_name: str | None) -> dict:
    """The saved Prepare results of a job, one key per step that has one (none when nothing is saved):
    resume {state, label, name, auto_draft, wording, made (when the kept PDF was built)}, ats (see saved_ats), gate
    (only when the tailored resume is under the ready bar: prepgate.state), cover
    {version, tone, words, at (the day), made (the time), edited, flags (claim sentences that don't trace to the
    resume, see claims.py), behind_resume (written before the kept resume was built)}, check {counts: {fixed, open},
    older, at} (the final check, prepcheck.py). The resume's state is "review"
    while it is an auto draft: its headline and summary weren't written for this job and nobody approved them
    (tailor.py)."""
    out: dict = {}
    built = ""
    if resume_name:
        kept = store.package(job.key).file(resume_name)
        auto = bool(kept.get("auto_draft"))
        built = kept.get("added", "")
        out["resume"] = {"state": "review" if auto else "ok", "label": "Resume", "name": resume_name,
                         "auto_draft": auto, "wording": kept.get("wording"), "made": built}
    if ats := saved_ats(cfg, store, job):
        out["ats"] = ats
    if letter := cover.latest(store, job.key):
        out["cover"] = {"version": letter["version"], "tone": letter["tone"], "words": letter["words"],
                        "at": letter["drafted"], "edited": letter["edited"], "flags": letter["flags"],
                        "made": letter["made"], "behind_resume": older_than(letter["made"], built)}
    from .prepcheck import state as checked  # it reads this module's fingerprints
    if got := checked(store, job):
        out["check"] = {"counts": got["counts"], "older": got["older"], "at": got["at"]}
    from .prepgate import state as gate  # the same
    if resume_name and (under := gate(cfg, store, job.key)):
        out["gate"] = under
    return out
