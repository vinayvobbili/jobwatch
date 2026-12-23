"""Packets made overnight for the morning (`prepare.overnight`, off unless turned on): each night at its clock time the
best queued jobs with no packet yet get one through the Message Batches API at half price (prepmany.py), for the
person to review one by one in the morning and apply.

Which jobs: the Queue's apply order (applynext.py) without what isn't to be applied to now (closed, on hold, already
applied, a possible duplicate), at or above `min_fit`, best fit first, until `ready` packets wait for review: ready
ones not yet applied to count, as do jobs still being prepared. A packet under the ready bar (prepgate.py) doesn't
count and isn't made again: it is listed as needing work, with the keywords it misses. A job with a note of its own
for tonight (prepnotes.py) is redone with it whatever the count. The credit's caps bound it too (prepbatch.room): what
they leave out is said. The night's summary (what was picked, what was left out and why) is kept for the Queue to show.

A night missed while this computer was off or asleep runs at the next start, once: the run is due when the last
scheduled time is later than the last run. Turning it on doesn't run at once: the first run is the next scheduled
time.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from . import applynext, managejudge, prepbatch, prepgate, prepmany, prepnotes, prepsteps
from .config import Config
from .store import STAGES, Store

LEFT_SHOWN = 12  # jobs the summary names among those left out


def last_time(at: str, now: datetime) -> datetime:
    """The latest scheduled time at or before `now`."""
    h, m = (int(x) for x in at.split(":"))
    today = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return today if today <= now else today - timedelta(days=1)


def due(cfg: Config, night: dict, now: datetime) -> bool | None:
    """True when tonight's run is due; None when it was never on (the caller records now, and runs at the next
    time)."""
    if not cfg.prepare.overnight.on:
        return False
    last = night.get("last")
    if not last:
        return None
    return last_time(cfg.prepare.overnight.at, now) > datetime.fromisoformat(last)


def _packet_done(cfg: Config, store: Store, key: str) -> bool:
    """The job has a packet: a resume (only an update of a check or a score could be missing; a cover letter is drafted
    only when a form asks for one, coverlive.py)."""
    return "tailor" not in prepsteps.missing(cfg, store, key)


def pick(cfg: Config, store: Store, items: dict) -> dict:
    """{picked: [{key, company, title, fit}], redo: {key: documents}, left: [{company, title, why}], shelf, room}."""
    from .watch import queue
    o = cfg.prepare.overnight
    order = applynext.order(cfg, store, queue(cfg, store))
    redo = {k: w for k, w in prepnotes.redo_keys(store).items()
            if items.get(k, {}).get("state") not in prepmany.ACTIVE}
    moving = [k for k, it in items.items() if it["state"] in prepmany.ACTIVE]
    left = [{"company": p.entry.job.display_company, "title": p.entry.job.title, "why": p.not_now}
            for p in order.not_now]
    shelf, picked, weak = [], [], set()
    ranked = sorted(order.ranked, key=lambda p: -float((p.entry.fit or {}).get("score") or 0))
    for p in ranked:
        key = p.entry.job.key
        if key in moving or key in redo:
            continue
        if _packet_done(cfg, store, key):
            if gate := prepgate.state(cfg, store, key):  # under the bar: not ready, and not made again each night
                weak.add(key)
                left.append({"company": p.entry.job.display_company, "title": p.entry.job.title,
                             "why": prepgate.needs_work(gate)})
            else:
                shelf.append(key)
    room = max(0, o.ready - len(shelf) - len(moving))
    for p in ranked:
        job, key, fit = p.entry.job, p.entry.job.key, (p.entry.fit or {}).get("score")
        d = p.entry.duplicate
        say = {"company": job.display_company, "title": job.title}
        if key in moving or key in shelf or key in weak or key in redo or p.entry.record.get("status") in STAGES:
            continue
        if d and not d.back and not d.reposted:
            left.append({**say, "why": f"Possibly the same opening as {d.other.title}: check it first"})
        elif p.hold:  # rejected there after a call lately (cold rejections never leave a job out), or scattered
            # from every application in progress there (History.scattered)
            left.append({**say, "why": f"Hold off: {p.hold}"})
        elif fit is None or fit < o.min_fit:
            left.append({**say, "why": "No fit score yet" if fit is None else f"Fit {fit} is under {o.min_fit}"})
        elif len(picked) >= room:
            left.append({**say, "why": f"The ready shelf is full ({o.ready})"})
        else:
            picked.append({"key": key, **say, "fit": fit})
    return {"picked": picked, "redo": redo, "left": left, "shelf": len(shelf), "room": room}


def run(cfg: Config, store: Store, now: datetime) -> dict:
    """Tonight's run: pick the jobs, trim to what the caps leave, and hand them to prepmany as batch work. The
    night's summary."""
    data = prepmany.load(store)
    from .watch import queue
    managejudge.in_background(cfg, store, queue(cfg, store))  # the disputed management asks, before the picks read them
    got = pick(cfg, store, data["items"])
    left_usd, why, _ = prepbatch.room(cfg, store, now)
    each = prepbatch.quote(store, 1, batch=True)["each"]
    fits = max(0, int(left_usd // each)) if each else len(got["picked"])
    capped = got["picked"][fits:]
    picked = got["picked"][:fits]
    left = [{**{k: p[k] for k in ("company", "title")},
             "why": why or f"The Claude caps leave ${left_usd:.2f} tonight, about {fits} packet(s)"} for p in capped]
    left += got["left"]
    keys = [p["key"] for p in picked] + list(got["redo"])
    notes = {k: prepnotes.for_job(store, k) for k in keys}
    added = prepmany.add(cfg, store, keys, "batch", by="night", redo=got["redo"], notes=notes)["added"]
    prepnotes.used(store, sorted({n["id"] for k in added for n in notes[k]}))
    summary = {"at": now.isoformat(timespec="seconds"), "picked": [p for p in picked if p["key"] in added],
               "redo": [k for k in got["redo"] if k in added], "shelf": got["shelf"],
               "left": left[:LEFT_SHOWN], "left_n": len(left), "usd": round(each * len(added), 2)}
    prepmany.edit(store, lambda d: d["night"].update(last=now.isoformat(timespec="seconds"), summary=summary))
    return summary


def maybe(cfg: Config, store: Store, now: datetime | None = None) -> dict | None:
    """Run tonight's batch when it is due (prepmany.Runner's look every few seconds); its summary, else None."""
    now = now or datetime.now().astimezone()
    night = prepmany.load(store)["night"]
    if not cfg.prepare.overnight.on:
        if night.get("last"):  # off: turning it on again later starts from then, not from the nights it was off
            prepmany.edit(store, lambda d: d["night"].pop("last", None))
        return None
    is_due = due(cfg, night, now)
    if is_due is None:  # just turned on: the first run is the next scheduled time
        prepmany.edit(store, lambda d: d["night"].update(last=now.isoformat(timespec="seconds")))
        return None
    return run(cfg, store, now) if is_due else None
