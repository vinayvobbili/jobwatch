"""How many open jobs each pay floor would keep, shown where the floor is set (static/page/floor-preview.js).

No second copy of the filters: the remembered filter pass (jobpass.py) already says which jobs fail a rule other than
pay, and those fail at any floor. The rest are judged by filters.rejection with the floor taken off, then
filters.pay_below, the rule rejection itself runs, at each floor asked about. A board's or track's own min_salary
stays whatever the watchlist's becomes."""

from __future__ import annotations

from dataclasses import replace

import yaml

from . import jobpass
from .config import Config
from .filters import Filters, pay_below
from .models import Job
from .store import Store
from .watch import job_fits, judged_pass

STEPS_DOWN, STEPS_UP = 2, 2  # floors shown under and over the saved one
_NICE = (1, 2, 2.5, 5, 10)


def _nice(n: float) -> int:
    """n rounded to 1, 2, 2.5 or 5 times a power of ten."""
    unit = 10 ** (len(str(max(int(n), 1))) - 1)
    return int(min((s * unit for s in _NICE), key=lambda s: abs(s - n)))


def ladder(current: int, tops: list[int]) -> list[int]:
    """The floors to show, 0 (no floor) first: steps of about 5% around the saved one; with none saved, round figures
    spread over the posted pay."""
    if current:
        step = _nice(current * 0.05)
        near = (current + k * step for k in range(-STEPS_DOWN, STEPS_UP + 1))
    else:
        have = sorted(tops)
        near = (round(have[len(have) * q // 100] / 10_000) * 10_000 for q in (10, 30, 50, 70, 90)) if have else ()
    return sorted({0, *(n for n in near if n > 0)})


def _own(cfg: Config, setting: str) -> set[int]:
    """The id() of each filter set with this setting of its own (a board's or a track's), which the watchlist's
    doesn't reach."""
    out = {id(cfg.board_filters[k]) for b in cfg.boards
           if setting in b.filters and (k := (b.source, b.board)) in cfg.board_filters}
    if cfg.tracks:
        raw = (yaml.safe_load(cfg.path.read_text()) or {}).get("tracks") or []
        out |= {id(f) for t, (_, f) in zip(raw, cfg.tracks, strict=True) if setting in (t.get("filters") or {})}
    return out


def _candidates(cfg: Config, store: Store) -> list[tuple[Job, str, bool]]:
    """(job, first seen, passes today) for each job pay could decide: the ones that pass, and the ones rejected for
    pay. A job rejected for anything else is rejected at every floor: pay is checked after the rules before it, and a
    job turned away for age or fit passed pay already."""
    verdicts = [v for v in judged_pass(cfg, store).in_status(jobpass.STATUSES) if v.kind in (None, "pay")]
    rows = store.rows(v.key for v in verdicts)
    return [(replace(job, description="") if v.kind is None else job, v.first_seen, v.kind is None)
            for v in verdicts if v.key in rows for job in [rows[v.key][0]]]


def preview(cfg: Config, store: Store, extra: int | None = None, listed: bool | None = None) -> dict:
    """{current, floors: [{floor, kept}], unposted, own}. current: the saved filters.min_salary (0: none). extra: one
    more floor to count (typed, not saved). listed: "Only jobs that list pay" as ticked now, saved or not. kept: the
    open jobs passing every filter at that floor. unposted: those of them with no posted pay, the same at any floor
    (0 when listed). own: those from a board or track with a floor of its own, which don't move."""
    saved = cfg.filters
    listed = saved.require_salary if listed is None else listed
    own_floor, own_listed = _own(cfg, "min_salary"), _own(cfg, "require_salary")
    fits = job_fits(cfg, store)
    loose: dict[int, Filters] = {}  # each filter set with the watchlist's floor off, made once
    unposted = own = own_posted = 0
    posted: list[tuple[Job, Filters]] = []
    for job, seen, passes in _candidates(cfg, store):
        f = cfg.filters_for(job)
        follows = id(f) not in own_floor
        if id(f) not in loose:
            loose[id(f)] = replace(f, min_salary=None if follows else f.min_salary,
                                   require_salary=f.require_salary if id(f) in own_listed else listed)
        judged_by = loose[id(f)]
        if job.salary_min is None and judged_by.require_salary:
            continue
        # a job that passes today passes with the watchlist's floor off too; only one pay turned away is judged again
        if not passes and jobpass._rejection(job, judged_by, fits, seen):
            continue
        own += not follows
        if job.salary_min is None:
            unposted += 1
        elif follows:
            posted.append((job, f))
        else:
            own_posted += 1  # judged by its own floor already
    current = saved.min_salary or 0
    tops = [job.salary_max or job.salary_min for job, _ in posted]
    floors = sorted({*ladder(current, tops), current, max(extra or 0, 0)})
    at: dict[tuple[int, int], Filters] = {}

    def keeps(job: Job, f: Filters, floor: int) -> bool:
        if (id(f), floor) not in at:
            at[id(f), floor] = replace(f, min_salary=floor)
        return not pay_below(job, at[id(f), floor])

    base = unposted + own_posted
    return {"current": current,
            "floors": [{"floor": n, "kept": base + sum(keeps(job, f, n) for job, f in posted)} for n in floors],
            "unposted": unposted, "own": own}
