"""Where a job came from: every way it was seen (its company's board, a job-alert email, a job list, a link or a paste
of your own) and when each first was, in the words the page, the CLI and the MCP tools say it with. "Ingested" is the
job's first_seen: when jobwatch first recorded it, whatever the posting's own date.

The jobs table's seen_from column keeps them, oldest first, as {"via", "at", "url"?, "source"?}: via is "board" (its
`source` names the system), "link", "pasted", "hand", or the sender of an alert or list ("linkedin-alert",
"indeed-list"). A job recorded before they were kept (and one only its board's read has seen) has none: they're
worked out from what its record does say (see sightings), with no time where none was kept."""

from __future__ import annotations

import json

from . import sources
from .models import Job

# The senders of alerts and lists.
LABELS = {"linkedin-alert": "LinkedIn", "builtin-alert": "Built In", "indeed-alert": "Indeed",
          # a list of jobs the site showed the person (joblist.py)
          "linkedin-list": "LinkedIn job list", "indeed-list": "Indeed job list", "ladders-list": "Ladders job list",
          "mygreenhouse-list": "MyGreenhouse job list"}

# What a system's board is called where "<System> board" doesn't read right: (kind, words).
_OWN_NAMES = {"hn": ("hn", "Hacker News"), "vc": ("vc", "VC portfolio board"), "google": ("board", "Google Careers"),
              "amazon": ("board", "amazon.jobs"), "sitemap": ("board", "Careers site")}
# Yours: "you" is a job added by hand before how was kept (a link, a paste or neither).
_BY_YOU = {"link": "Added by link", "pasted": "Pasted", "hand": "Added by hand", "you": "Added by you"}
MANUAL = "manual"  # store.MANUAL (the store imports this module)


def entry(via: str, at: str | None, url: str = "", source: str = "") -> dict:
    return {"via": via, "at": at, **({"url": url} if url else {}), **({"source": source} if source else {})}


def kind(via: str, source: str = "") -> str:
    """"board" (a company's own), "hn", "vc", "alert", "list", or yours: "link", "pasted", "hand", "you"."""
    if via == "board":
        return _OWN_NAMES.get(source, ("board", ""))[0]
    if via in _BY_YOU:
        return via
    return "list" if via.endswith("-list") else "alert"


def label(via: str, source: str = "") -> str:
    """The few words for one way a job was seen: "Greenhouse board", "LinkedIn alert", "Indeed list", "Pasted"."""
    if via == "board":
        from .report import BOARDS  # the job systems by name; report imports this module

        return _OWN_NAMES.get(source, ("", ""))[1] or f"{BOARDS.get(source, source.title())} board"
    if via in _BY_YOU:
        return _BY_YOU[via]
    what = kind(via)
    sender = LABELS.get(via, via.removesuffix(f"-{what}").replace("-", " ").title())
    return f"{sender.removesuffix(' job list')} {what}"


def stored(rec: dict) -> list[dict]:
    try:
        return [e for e in json.loads(rec.get("seen_from") or "[]") if isinstance(e, dict) and e.get("via")]
    except (ValueError, TypeError):
        return []


def sightings(job: Job, rec: dict) -> list[dict]:
    """The ways a job was seen, the first one first: the ones kept, else what its record says (`via`, the alert or
    list that brought it; its board, for a board's job; the company link an alert's job was given)."""
    if kept := stored(rec):
        return kept
    first, via, alert = rec.get("first_seen"), rec.get("via"), rec.get("alert_url") or ""
    if job.source != MANUAL:
        if via:  # the alert brought it; that it's on the board is its key, but no time was kept for that
            return [entry(via, first, alert), entry("board", None, source=job.source)]
        return [entry("board", first, source=job.source)]
    if not via:
        return [entry("you", first)]
    out = [entry(via, first, alert or job.url)]
    if alert and (found := sources.detect(job.url)):
        out.append(entry("board", None, job.url, found[0]))
    return out


def add(entries: list[dict], new: dict) -> list[dict]:
    """The sightings with one more: each way (a board by its system) is kept once, with the first time it was."""
    same = next((e for e in entries if (e["via"], e.get("source")) == (new["via"], new.get("source"))), None)
    return entries if same else [*entries, new]


def merged(*lists: list[dict]) -> list[dict]:
    """Two records' sightings as one, oldest first; one with no time kept goes after those with."""
    out: list[dict] = []
    for e in sorted((e for entries in lists for e in entries), key=lambda e: (e["at"] is None, e["at"] or "")):
        out = add(out, e)
    return out


def describe(job: Job, rec: dict) -> list[dict]:
    """sightings(), as said: {"kind", "label", "at" (ISO, UTC, or None), "url" (or None)}."""
    return [{"kind": kind(e["via"], e.get("source", "")), "label": label(e["via"], e.get("source", "")),
             "at": e.get("at"), "url": e.get("url") or None} for e in sightings(job, rec)]


def fields(job: Job, rec: dict) -> dict:
    """What every listing of a job carries: where it came from and when it was ingested."""
    return {"sources": describe(job, rec), "ingested": rec.get("first_seen")}


def line(job: Job, rec: dict) -> str:
    """"LinkedIn alert, also Greenhouse board"."""
    names = [s["label"] for s in describe(job, rec)]
    return names[0] + (f", also {', '.join(names[1:])}" if names[1:] else "")
