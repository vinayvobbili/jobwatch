"""Prepare's steps for one job, run here instead of from the dialog: for "Prepare selected" and the overnight batch
(prepmany.py). `missing` is the dialog's "Do what's missing" (prepare-dialog.js), and `run` does one step the way the
dialog's own request does it (web.py's handlers), with the same model setting and call record ("How this was made").

Nothing here applies to a job or marks it: each step only makes or checks a document.
"""

from __future__ import annotations

from . import (
    ats,
    callrec,
    cover,
    prepare,
    prepcheck,
    prepgate,
    prepset,
    redonote,
    resumeredo,
    resumescore,
    stillopen,
    tailor,
)
from .config import Config
from .package import Package
from .store import Store

ORDER = ("tailor", "ats", "gate", "cover", "check", "score")
WORDS = {"open": "open check", "tailor": "resume", "ats": "ATS check", "gate": "ready bar", "cover": "cover letter",
         "check": "final check", "score": "resume score"}
NO_BATCH = ("score",)  # shortlist-ai scores the resume with no batch path: left for a press in the morning


class StepFailed(Exception):
    """A step that didn't make its document; the message says why, in plain words."""


def missing(cfg: Config, store: Store, key: str) -> list[str]:
    """What has no result, or an outdated one, in the order a Prepare runs them (the dialog's `missing()`). Never a
    cover letter: few forms ask for one, so the extension drafts it when a form does (coverlive.py); the dialog's own
    button still drafts one on request."""
    job, _ = store.find(key)
    kept = Package(store.packages, job.key).resume()
    s = prepare.state(cfg, store, job, kept.name if kept else None)
    score = resumescore.state(store.package(job.key))
    builds = tailor.ready(cfg.resume_kit) and not kept
    ats_, letter, check = s.get("ats"), s.get("cover"), s.get("check")
    out = ["tailor"] if builds else []
    if (kept or builds) and (builds or not ats_ or ats_.get("older")):  # never a keyword check of the general resume
        out.append("ats")
    if "ats" in out or ((kept or builds) and prepgate.missing(cfg, store, job.key)):
        if cfg.prepare.ats_floor:
            out.append("gate")
    if builds or ((kept or letter) and (not check or check.get("older"))):
        out.append("check")
    if (builds or (kept and not score["score"])) and not score["running"]:
        out.append("score")
    return out


def redo_steps(what: list[str]) -> list[str]:
    """The steps of a redo with a note: the resume (then the keyword check), a new letter, then the final check."""
    return (["tailor", "ats", "gate"] if "resume" in what else []) + (["cover"] if "cover" in what else []) + ["check"]


def is_open(cfg: Config, store: Store, key: str) -> tuple[bool, str]:
    """(go on, what to say): a posting found closed stops its Prepare; "couldn't tell" goes on, said."""
    got = stillopen.check(cfg, store, key)
    if got["state"] == "closed":
        return False, "The posting is closed: " + (got.get("say") or "nothing to apply to")
    if got["state"] == "sent":
        return False, "Already applied to"
    return True, got.get("say") or "" if got["state"] == "unknown" else ""


def _recording(cfg: Config, store: Store, key: str, step: str):
    first, effort = prepset.choice(cfg, step)
    return callrec.recording(cover.folder_of(store, store.find(key)[0].key), step, first, effort)


def redo_live(cfg: Config, store: Store, key: str, note: str) -> dict:
    """A redo with the person's note from the page (POST /api/tailor): the rebuild, then the keyword check and the
    ready bar, as Prepare and the night run do after one (redo_steps), so a redo never leaves the resume under the bar
    without its confirmed keywords put back. resumeredo.redo's answer with `gate`: the bar's few words, or why it
    didn't run (the rebuild stands either way). Raises what resumeredo.redo raises."""
    with _recording(cfg, store, key, "resume"):
        got = resumeredo.redo(cfg, store, key, note)
    try:
        run(cfg, store, key, "ats")
        got["gate"] = run(cfg, store, key, "gate")
    except StepFailed as e:
        got["gate"] = f"The ready bar didn't run: {e}"
    return got


def run(cfg: Config, store: Store, key: str, step: str, notes: dict[str, str] | None = None,
        redo: bool = False) -> str:
    """Do one step; a few words on what it made. `notes`: the person's note for the "resume" and the "cover" letter
    (redonote.py), and `redo` rebuilds a resume there is with its note. StepFailed with why when it couldn't;
    callbook.Deferred passes through (the batch answers it)."""
    notes = notes or {}
    try:
        if step == "tailor":
            note = notes.get("resume") or ""
            with _recording(cfg, store, key, "resume"):
                if redo and note:
                    got = resumeredo.redo(cfg, store, key, note)
                else:
                    with redonote.using(cfg, note):
                        got = tailor.tailor(cfg, store, key)
            return f"Built {got['pdf']}" + (" (needs your review)" if got.get("auto_draft") else "")
        if step == "ats":
            got = ats.check(cfg, store, key, wait=True, general=False)
            return "The posting names no keywords" if got.get("score") is None else \
                f"{got.get('found_n', 0)} of {got.get('total', 0)} keywords"
        if step == "gate":
            return prepgate.run(cfg, store, key)
        if step == "cover":
            with _recording(cfg, store, key, "cover"), callrec.what("Cover letter"):
                got = cover.draft(cfg, store, key, tone=cover.DEFAULT_TONE,
                                  emphasis=redonote.clean(notes.get("cover") or ""))
            if not got.get("letter"):
                said = "; ".join(got.get("warnings") or []) or "no model answered"
                raise StepFailed(f"No letter was written: {said}")
            return f"Letter v{got.get('version', '?')}"
        if step == "check":
            got = prepcheck.run(cfg, store, key)
            counts = got.get("counts") or {}
            kw = got.get("keywords")  # the resume changed after the keyword check: its count now
            return f"{counts.get('fixed', 0)} fixed, {counts.get('open', 0)} to look at" + \
                (f"; now {kw['found']} of {kw['total']} keywords" if kw and kw.get("total") else "")
        if step == "score":
            resumescore.start_background(cfg, store, key)
            return "Scoring in the background"
    except KeyError:
        raise StepFailed("The job is no longer tracked") from None
    except (tailor.TailorError, resumescore.ResumeScoreError, ValueError) as e:
        raise StepFailed(str(e)) from None
    raise StepFailed(f"no step {step!r}")
