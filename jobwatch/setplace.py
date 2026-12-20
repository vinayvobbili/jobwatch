"""`jobwatch place KEY [PLACE...] --onsite|--remote`: say where a job really is, when what an alert or a list said of
it is wrong (an on-site job tagged remote by a search for "remote").

Only a job added by hand or from an alert or a list: a board's job takes its place from the board at every fetch. The
places given replace the job's; --onsite takes the remote tag and any "(Remote)" off. What you set holds: no later
alert, page or merge puts the old place back, nor does a process still running an older jobwatch (Store.set_place).
The key, status, notes, text and score stay; a note says what the place was.

`jobwatch place --alert-tags [--apply]` corrects at once the jobs tagged remote on a LinkedIn alert's word alone while
naming a city (textgaps.only_an_alert_says_remote). Hybrid or on-site is set where the job's own places, title or
posting text say so; where nothing does, the Remote tag is dropped and nothing else is claimed; a job with no posting
text and no such word is left, since its posting can't be checked."""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import officescope
from .models import Job
from .store import MANUAL, Store
from .text import split_locations
from .textgaps import only_an_alert_says_remote

_TAG = re.compile(r"\s*\(\s*remote\s*\)", re.I)
_HYBRID_PLACE = re.compile(r"\(\s*hybrid\s*\)", re.I)
# What a job's own places, title and posting text say about working in an office. Narrow on purpose: "hybrid cloud"
# and "on-site customers" say nothing of where the job is.
_IN_PLACE = re.compile(r"\(\s*(?:hybrid|on-?site)\s*\)", re.I)
_IN_TITLE = re.compile(r"[(\[][^)\]]*\b(?:hybrid|on-?site|on-campus)\b[^)\]]*[)\]]|[-–|,]\s*(?:hybrid|on-?site)\s*$"
                       r"|^on-campus\b", re.I)
_IN_TEXT = re.compile(
    r"\bhybrid[\s-]+(?:work(?:ing|place)?\b|schedule|role\b|position\b|model\b|arrangement)"
    r"|\b(?:this|the)\s+(?:role|position|job)\s+is\s+(?:an?\s+)?(?:fully\s+)?(?:hybrid\b|on-?site\b|in[\s-]office\b)"
    r"|\b(?:on-?site|in[\s-]office)\s+(?:role|position)\b"
    r"|\b\d(?:\s*(?:-|to)\s*\d)?\+?\s+days?\s+(?:a|per|each)\s+week\s+(?:in|at|from)\s+(?:the|our|an?)\s+"
    r"(?:[\w-]+\s+){0,2}(?:office|campus)\b"
    r"|\bwork\s+(?:location|arrangement|type|model)\s*:\s*(?:hybrid|on-?site|in[\s-]office)\b"
    r"|\b(?:hybrid|on-?site)\s*[,|·•]\s*(?:full|part)[\s-]time\b", re.I)  # a header: "Boulder, CO, on-site, full-time"
_HINT = re.compile(r"\b(?:hybrid|on-?site|in[\s-]office|office|campus)\b", re.I)  # words to read before a drop


def set_place(store: Store, key: str, places: list[str] | tuple[str, ...] = (), remote: bool | None = None,
              reason: str = "") -> str:
    """Set the job's places and whether it is remote (None: as it was). Returns what changed, to print. ValueError for
    a board's job, or when nothing is given."""
    job, _ = store.find(key)
    label = f"{job.display_company}: {job.title}"
    if job.source != MANUAL:
        raise ValueError(f"{label} comes from its board, which sets its place at every fetch")
    if not places and remote is None:
        raise ValueError("give the places, --onsite or --remote")
    was = _said(job.places, job.remote)
    now = split_locations(*places) if places else list(job.locations)
    if remote is False:
        now = [q for p in now if (q := _TAG.sub("", p).strip()) and q.lower() != "remote"]
    store.set_place(job.key, now if places or now != job.locations else None, remote)
    job, _ = store.find(job.key)
    said = _said(job.places, job.remote)
    if said == was:
        return f"{job.key}: {label} is already {was}"
    store.add_note(job.key, f"Place set to {said}" + (f", {reason.strip()}" if reason.strip() else "")
                   + f" (it was {was})")
    return f"{job.key}: {label}\n  place: {was}\n     -> {said}"


def _said(places: list[str], remote: bool | None) -> str:
    said = "; ".join(places) or "no place"
    return said + (", on-site" if remote is False and not _HYBRID_PLACE.search(said) else "")


@dataclass
class AlertTag:
    """One job tagged remote on an alert's search alone, and what to do about it."""
    job: Job
    status: str
    verdict: str   # "hybrid", "on-site", "drop" (the tag, claiming nothing else) or "leave" (no posting text)
    evidence: str  # the words that decide it, or the ones near it that were read and don't


def _around(text: str, m: re.Match, wide: int = 60) -> str:
    return " ".join(text[max(0, m.start() - wide):m.end() + wide].split())


def _verdict(job: Job) -> tuple[str, str]:
    for where, text, rx in (("its place", "; ".join(job.locations), _IN_PLACE), ("its title", job.title, _IN_TITLE),
                            ("its posting", job.description, _IN_TEXT)):
        if m := next((m for m in rx.finditer(text) if rx is not _IN_TEXT or not officescope.scoped(text, m)), None):
            word = m.group(0).lower()
            kind = "hybrid" if "hybrid" in word or "week" in word else "on-site"
            return kind, f"{where} says: {_around(text, m)}"
    if not job.description.strip():
        return "leave", "no posting text to check"
    hints = [_around(job.description, m, 40) for m in list(_HINT.finditer(job.description))[:3]]
    return "drop", "nothing says where it is worked" + (f"; read and not counted: {' | '.join(hints)}" if hints else "")


def alert_tags(store: Store) -> list[AlertTag]:
    """The jobs, whatever their status, tagged remote on a LinkedIn alert's word alone while naming a city."""
    return [AlertTag(job, rec["status"], *_verdict(job))
            for job, rec in store.iter_jobs(include_closed=True) if only_an_alert_says_remote(job, rec)]


def fix_alert_tags(store: Store, apply: bool = False) -> str:
    """Correct them (apply), or say what would be done. Returns the report."""
    found = alert_tags(store)
    out = [f"Tagged remote on a LinkedIn alert's word alone, a city named: {len(found)}"]
    for t in found:
        what = {"hybrid": "set hybrid", "on-site": "set on-site", "drop": "drop the Remote tag",
                "leave": "left as it is"}[t.verdict]
        out.append(f"  {t.job.display_company}: {t.job.title}  [{t.status}] {what}\n    `{t.job.key}`\n"
                   f"    {t.evidence}")
        if not apply or t.verdict == "leave":
            continue
        if t.verdict == "drop":
            store.drop_remote(t.job.key)
            store.add_note(t.job.key, "Remote tag dropped: only a LinkedIn alert's search said remote, and nothing "
                                      f"here says where it is worked (it was {'; '.join(t.job.places)})")
            continue
        places = [_TAG.sub("", p).strip() for p in t.job.locations]
        if t.verdict == "hybrid":
            places = [p if _HYBRID_PLACE.search(p) else f"{p} (Hybrid)" for p in places]
        where = t.evidence.split(" says: ")[0]  # "its title", "its posting"
        set_place(store, t.job.key, places if places != t.job.locations else (), False,
                  f"only a LinkedIn alert's search said remote; {where} says {t.verdict}")
    if not apply and any(t.verdict != "leave" for t in found):
        out.append("To correct them: `jobwatch place --alert-tags --apply`")
    return "\n".join(out)
