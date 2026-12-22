"""An application's three numbers (the fit score, the resume score and the ATS check's keyword pass): for each one it
lacks, why, and what the page can offer to work it out. The Applications table shows these, and `jobwatch applications
--coverage` counts them. Reads only what is kept: nothing is scored or checked here.

An offer is something the person may press, never something run by itself: "score" for the fit (the page's Score again
dialog, where a model is picked) and for the resume score (resume-kit, minutes), "check" for the keyword pass (on this
computer, no model)."""

from __future__ import annotations

from datetime import date
from statistics import median

from . import prepare, resumescore, tailor
from .config import Config
from .localday import local_day
from .models import Job
from .score import resume_id
from .store import Store
from .watch import MANY_ROLES, scorable


def _why(why: str, offer: str = "", **more) -> dict:
    return {"why": why, **({"offer": offer} if offer else {}), **more}


def _fit(cfg: Config, job: Job) -> dict:
    if not scorable(job):
        return _why(MANY_ROLES[1] + ".")
    if not (cfg.resume and cfg.resume.is_file()):
        return _why("Not scored: no general resume is set (Settings > Resume).")
    if not job.description.strip():
        return _why("Not scored: no posting text was read for this job.")
    return _why("Never scored.", "score")


def _resume(cfg: Config, store: Store, job: Job) -> dict:
    state = resumescore.state(store.package(job.key))
    if state["running"]:
        return _why("Being scored now: it records itself when done.", running=True, since=state["since"])
    if not state["file"]:
        return _why("Not scored: no resume built for this job is kept, and the resume score reads one.")
    if not tailor.ready(cfg.resume_kit):
        return _why("Not scored: the resume score needs resume-kit, which isn't set up.")
    return _why(state["error"] or f"Never scored: {state['file']} is kept for this job.", "score")


def _ats(cfg: Config, store: Store, job: Job, ats: dict | None) -> dict:
    if ats and ats.get("tailored") is not False:
        return _why("The posting names no keywords.")
    if not (store.linked(job) or job).description.strip():
        return _why("Not checked: no posting text was read for this job, so there are no keywords to look for.")
    if not store.package(job.key).resume():  # a keyword pass is only of the job's own resume, never the general
        return _why("Not checked: General resume, not this job's. Build the resume first.")
    return _why("Never checked.", "check")


def missing(cfg: Config, store: Store, job: Job, fit: dict | None, resume_score: dict | None,
            ats: dict | None) -> dict:
    """{fit?, resume?, ats?}: one entry ({why, offer?, running?, since?}) for each number the application lacks.
    `fit`: its fit score as kept; `resume_score`: resumescore.compact's; `ats`: prepare.saved_ats's."""
    out = {}
    if not fit:
        out["fit"] = _fit(cfg, job)
    if not resume_score:
        out["resume"] = _resume(cfg, store, job)
    if not ats or ats.get("score") is None or ats.get("tailored") is False:
        out["ats"] = _ats(cfg, store, job, ats)
    return out


def keyword_figure(ats: dict | None) -> tuple[int, int] | None:
    """(found, total) keywords of a kept check, as the page counts them; None with no figure (also for a check of the
    general resume, which is not the job's)."""
    if not ats or ats.get("score") is None or ats.get("tailored") is False:
        return None
    total = ats.get("total", len(ats["found"]) + len(ats["missing"]))
    return (ats.get("found_n", len(ats["found"])), total) if total else None


def coverage(cfg: Config, store: Store, rows: list[tuple], skip: tuple[str, ...] = ()) -> list[str]:
    """Counts only, no names: how many of these applications ((job, record) pairs) have each number, the median of
    the ones that do, and how many of the rest could be worked out now. With the days to rejection, when recorded.
    A job whose key contains any of `skip` (in any case) is never opened, only counted as left out."""
    found = len(rows)
    rows = [r for r in rows if not any(s and s.lower() in r[0].key.lower() for s in skip)]
    fits = store.scores(resume_id(cfg.resume, cfg.prompts, cfg.context_id)) \
        if cfg.resume and cfg.resume.is_file() else {}
    values: dict[str, list[float]] = {"fit": [], "resume": [], "ats": []}
    lacking: dict[str, list[dict]] = {"fit": [], "resume": [], "ats": []}
    days = []
    for job, rec in rows:
        fit = fits.get(job.key)
        resume = resumescore.compact(store.package(job.key).resume_score())
        ats = prepare.saved_ats(cfg, store, job)
        if fit:
            values["fit"].append(fit["score"])
        if resume:
            values["resume"].append(resume["score"])
        if figure := keyword_figure(ats):
            values["ats"].append(100 * figure[0] / figure[1])
        for name, entry in missing(cfg, store, job, fit, resume, ats).items():
            lacking[name].append(entry)
        applied, ended = rec.get("applied_at"), local_day(rec.get("status_at"))
        if rec["status"] == "rejected" and applied and ended:
            gone = (date.fromisoformat(ended) - date.fromisoformat(applied[:10])).days
            if gone >= 0:
                days.append(gone)
    skipped = found - len(rows)
    out = [f"{len(rows)} applications" + (f" ({skipped} more skipped, never opened)" if skipped else "")]
    for name, label, unit in (("fit", "Fit score", ""), ("resume", "Resume score", ""), ("ats", "Keyword pass", "%")):
        had, gone = values[name], lacking[name]
        line = f"{label}: {len(had)} have one"
        if had:
            line += f", median {median(had):.0f}{unit}"
        line += f"; {len(gone)} lack one"
        if can := sum(1 for e in gone if e.get("offer")):
            line += f" ({can} can be worked out now)"
        out.append(line)
    if rows:
        out.append(f"Days to rejection: recorded for {len(days)}" + (f", median {median(days):.0f}" if days else ""))
    return out
