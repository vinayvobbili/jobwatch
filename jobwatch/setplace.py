"""`jobwatch place KEY [PLACE...] --onsite|--remote`: say where a job really is, when what an alert or a list said of
it is wrong (an on-site job tagged remote by a search for "remote").

Only a job added by hand or from an alert or a list: a board's job takes its place from the board at every fetch. The
places given replace the job's; --onsite takes the remote tag and any "(Remote)" off. What you set holds: no later
alert, page or merge puts the old place back, nor does a process still running an older jobwatch (Store.set_place).
The key, status, notes, text and score stay; a note says what the place was."""

from __future__ import annotations

import re

from .store import MANUAL, Store
from .text import split_locations

_TAG = re.compile(r"\s*\(\s*remote\s*\)", re.I)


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
    return ("; ".join(places) or "no place") + (", on-site" if remote is False else "")
