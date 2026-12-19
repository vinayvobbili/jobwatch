"""The keywords you confirmed that a posting asks for go on its resume by themselves, with no click.

tailor.tailor asks before each build of a resume not yet applied with: the posting is read as the ATS check reads it
(a model, else the patterns), and each keyword that is one you confirmed (resume-kit's terms.yaml) goes to
`resume auto-terms` as a candidate only: resume-kit judges each (a model, else its patterns) and adds one only when
the posting really asks for it, outside its legal notices, and none that is limited (a personal project, coursework,
familiarity); they go on one "Key skills" line of the version, must-haves first. jobwatch adds nothing itself. What you
ignored for this job or marked a gap is sent as `off`, and what the posting requires as `must`.
Nothing you haven't confirmed is ever sent; resume-kit keeps off what you took off a version,
and takes a term off again when the build misses its page target or a fact check.
"""

from __future__ import annotations

import json

from . import ats, atsai, atsterms, callrec
from .config import Config
from .models import Job
from .store import Store

SAID = "Keywords added by themselves: "  # resume-kit's line in a build's output
TIMEOUT = 240  # resume-kit asks a model whether each is asked for and required (its termjudge.py)


def wanted(cfg: Config, store: Store, job: Job) -> tuple[list[str], list[str], list[str]] | None:
    """(the confirmed terms the posting asks for, the confirmed ones to keep off this job, those asked for that it
    requires); None when you have confirmed nothing."""
    known = atsterms.confirmed(atsterms.profile_of(cfg))
    if not known:
        return None
    posting = store.linked(job) or job
    with callrec.what("Reading the posting's keywords"):
        read, _ = atsai.terms(cfg, store, job, posting) or (None, "")
    data = atsterms.memory(store)
    off = {k for k, v in known.items()
           if k in data["gaps"] or atsterms.ignored_here(data, job.key, v["term"], False)}
    asked: dict[str, str] = {}
    must: set[str] = set()
    for row in ats.keywords(posting.title, posting.display_company, posting.description, read):
        names = row.get("members") or [row]
        hits = [k for n in names for k in (atsterms._key(n.get("as_written") or n["term"]), atsterms._key(n["term"]))
                if k in known]
        if not hits:
            continue
        if atsterms._ignored(data, job.key, row):
            off.update(hits)
        else:
            asked[hits[0]] = known[hits[0]]["term"]
            if row["kind"] == "must":
                must.add(hits[0])
    return ([t for k, t in asked.items() if k not in off], sorted(known[k]["term"] for k in off),
            [t for k, t in asked.items() if k in must and k not in off])


def posting_terms(cfg: Config, store: Store, job: Job) -> list[dict]:
    """The posting as the ATS check reads it, for `resume draft --terms`: [{term, kind, pattern}] with the check's own
    pattern (aliases and plurals count), without what you ignored for this job."""
    posting = store.linked(job) or job
    with callrec.what("Reading the posting's keywords"):
        read, _ = atsai.terms(cfg, store, job, posting) or (None, "")
    data = atsterms.memory(store)
    return [{"term": r["term"], "kind": r["kind"], "pattern": atsterms.regex_of(r["pattern"])}
            for r in ats.keywords(posting.title, posting.display_company, posting.description, read)
            if not atsterms._ignored(data, job.key, r)]


def ask(cfg: Config, store: Store, job: Job, argv: list[str], name: str) -> None:
    """Have resume-kit put them on the version. A resume-kit without `auto-terms`, or one that fails here, only
    means none are added: the resume still builds."""
    from .tailor import TailorError, _run
    if (got := wanted(cfg, store, job)) is None:
        return
    try:
        _run([*argv, "auto-terms", name], TIMEOUT, stdin=json.dumps({"asked": got[0], "off": got[1], "must": got[2]}))
    except TailorError:
        pass


def said(notes: list[str]) -> tuple[list[str], list[str]]:
    """(the terms a build says it added by itself, the other notes)."""
    added = [t for n in notes if n.startswith(SAID) for t in n.removeprefix(SAID).split("; ") if t]
    return added, [n for n in notes if not n.startswith(SAID)]
