"""Naming the end client of a job found through a staffing firm: `jobwatch client KEY NAME`.

A recruiter's posting is tracked under the firm's name ("Initech Staffing"); the real employer comes out later.
`client` makes the client the job's company (what its card, `comps`, `health`, `comp`, the calendar and the company
page show, and the name company health is kept under) and keeps the firm on the job as "via <Firm>": at the end of the
title ("Principal Engineer (via Initech Staffing)", the way a contract found through a firm is recorded by hand) and in
Job.agency, which keeps the Staffing firm tag and warning (filters.STAFFING_VIA). `client KEY --clear` (or an empty
name) puts the firm back as the company and takes the "via" off the title.

Only the company, the "via" on the title, Job.agency and a dated line in the note change. The key (it carries the firm's
name for good), status, rounds, notes already there, reminders, calendar entries, pay kept with `comp`, the package and
follow-ups are never touched. The firm's own health is no longer the job's: health is read under the client's name. For
jobs added by hand or from an alert; a board's job gets its company from the board on every fetch.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .dupes import company_key
from .models import Job
from .store import MANUAL, Store


@dataclass
class Client:
    key: str
    company: str          # the job's company before
    now: str              # and after: the client (set) or the firm (cleared)
    firm: str             # the staffing firm: kept as "via" (set) or put back as the company (cleared)
    title: str            # the title before
    new_title: str        # and after
    cleared: bool = False
    changed: bool = True  # False when the job was already as asked
    health: bool = False  # whether company health is kept under the client's name (set)


def _via(firm: str) -> str:
    return f" (via {firm})"


def _names_firm(title: str, firm: str) -> bool:
    """Whether the title already says it came via the firm ("... (contract, via Initech Staffing)")."""
    return bool(re.search(rf"\bvia\s+{re.escape(firm)}\b", title, re.I))


def name_client(store: Store, key: str, client: str, clear: bool = False) -> Client:
    """Make `client` the company of the job `key`, keeping the firm it was found through as its "via" (the firm the job
    is under, or the one it already has when the client is changed). clear (or an empty client) puts the firm back.
    ValueError when the job isn't one added by hand or from an alert, there is no client to clear, or the name is the
    firm's own."""
    job, _ = store.find(key)
    if job.source != MANUAL:
        raise ValueError(f"{job.display_company}: {job.title} comes from its board, which names its company on every "
                         "check; `client` is for jobs added by hand or from an alert")
    client = " ".join((client or "").split())
    if clear or not client:
        return _clear(store, job)
    firm = job.agency or job.display_company
    if company_key(client) == company_key(firm):
        raise ValueError(f"{client} is the staffing firm {job.key} was found through, not its client: "
                         "give the client's name (`jobwatch client KEY --clear` puts the firm back)")
    out = Client(job.key, job.display_company, client, firm, job.title, job.title)
    if job.display_company == client and job.agency == firm:
        out.changed = False
    else:
        if not _names_firm(job.title, firm):
            out.new_title = job.title + _via(firm)
        job.company_name, job.agency, job.title = client, firm, out.new_title
        if job.posted_title and not _names_firm(job.posted_title, firm):  # the posting's title came the same way
            job.posted_title += _via(firm)
        store.update(job, titles=True)
        store.add_note(job.key, f"client named: {client}, found through {firm}")
    out.health = bool(store.health(client))
    return out


def _clear(store: Store, job: Job) -> Client:
    if not job.agency:
        raise ValueError(f"{job.key} has no client named: nothing to clear")
    firm, suffix = job.agency, _via(job.agency)
    out = Client(job.key, job.display_company, firm, firm, job.title, job.title, cleared=True)
    if job.title.endswith(suffix):
        out.new_title = job.title[: -len(suffix)]
    job.company_name, job.agency, job.title = firm, "", out.new_title
    job.posted_title = job.posted_title.removesuffix(suffix)
    store.update(job, titles=True)
    store.add_note(job.key, f"client cleared: back to {firm} (the client was {out.company})")
    return out


def summary(c: Client) -> str:
    """What `client` did, a line each."""
    if not c.changed:
        return f"{c.key}: the client is already {c.now} (via {c.firm}); nothing changed"
    title = f"{c.title} -> {c.new_title}" if c.new_title != c.title else None
    if c.cleared:
        out = [f"{c.key}: client cleared",
               f"  company: {c.company} -> {c.now}",
               f"  title: {title or 'left as it was'}",
               "  staffing firm: its own marks and guesses apply again (no via)"]
    else:
        health = (f"kept for {c.now}, which `comps` reads" if c.health else
                  f"none kept for {c.now} yet (`jobwatch health \"{c.now}\" --listing ...`); "
                  f"the health of {c.firm} is no longer used for this job")
        out = [f"{c.key}: client named",
               f"  company: {c.company} -> {c.now} (what its card, comps, health, comp and the calendar show)",
               f"  title: {title or 'already says via ' + c.firm}",
               f"  via: {c.firm}, kept: the Staffing firm tag and warning stay",
               f"  company health: {health}"]
    out.append("  note line added; unchanged: key, status, applied day, earlier notes, rounds, package, follow-ups, "
               "reminders, calendar entries, kept pay")
    return "\n".join(out)
