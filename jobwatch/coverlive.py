"""The cover letter a form asks for, made on the go: few forms ask for one, so Prepare no longer drafts a letter ahead
of time, and the extension asks here only when the form it fills has a cover letter field (POST /ext/cover with
`peek` or `reuse`, see autofill.cover_letter).

- `peek` says whether the job has a letter to use, with no model: the newest version, unless it was written before
  the resume kept for the job was built (it would tell another story than the resume that goes in).
- `reuse` answers that letter when it can be used, else drafts one the way Prepare's Cover letter step does (cover.py:
  the same prompt, rules, claim checks and LLM order, recorded as the job's "How this was made") and keeps it as the
  job's next version, so later runs and the application package find it.

Either way the letter half of the final check (prepcheck.letter_check) says what still needs your eye.
"""

from __future__ import annotations

from . import callrec, cover, prepcheck, prepset
from .config import Config
from .models import Job
from .prepare import older_than
from .store import Store


def kept(store: Store, job: Job) -> dict | None:
    """The job's newest letter: {letter, version, older (written before the kept resume was built)}; None with none."""
    got = cover.latest(store, job.key)
    if not got:
        return None
    try:
        text = (cover.folder_of(store, job.key) / f"v{got['version']}.md").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    pkg = store.package(job.key)
    resume = pkg.resume()
    built = pkg.file(resume.name).get("added", "") if resume else ""
    return {"letter": text, "version": got["version"], "older": older_than(got["made"], built)}


def _draft(cfg: Config, store: Store, job: Job, tone: str, emphasis: str) -> dict:
    first, effort = prepset.choice(cfg, "cover")
    with callrec.recording(cover.folder_of(store, job.key), "cover", first, effort), callrec.what("Cover letter"):
        return cover.draft(cfg, store, job.key, tone=tone or cover.DEFAULT_TONE, emphasis=emphasis)


def for_form(cfg: Config, store: Store, job: Job, peek: bool, tone: str = "", emphasis: str = "") -> dict:
    """The letter for the form: {letter ("" with none), version, kept (an earlier letter, not drafted now), older,
    drafted, warnings, model, local, check (what the final check says still needs your eye)}. `peek`: never drafts.
    ValueError (from cover.draft) for a job with no posting text."""
    have = kept(store, job)
    if have and not have["older"]:
        return {**have, "kept": True, "drafted": False, "warnings": [], "model": None, "local": True,
                "check": prepcheck.letter_check(store, job)}
    if peek:
        return {"letter": "", "version": have["version"] if have else None, "older": bool(have), "kept": False,
                "drafted": False, "warnings": [], "model": None, "local": True, "check": []}
    got = _draft(cfg, store, job, tone, emphasis)
    return {**got, "kept": False, "older": False, "check": prepcheck.letter_check(store, job) if got["letter"] else []}
