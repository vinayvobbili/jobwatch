"""Insights' second flow card, "Where jobs went": every job on file, through your filters and the fit scorer, to what
happened to it. Read from the jobs table (nothing new is stored): a job's first seen day, its status and the day it was
acted on, whether its posting closed, and its newest fit score.

    ingested -> filtered out | passed your filters -> a fit band | not scored yet -> applied | queued | skipped |
    closed before action | still open

Honest limits, said on the card: the filters are today's (jobs are not re-judged by the filters of the day they came
in), so "filtered out" means it fails them now and was never scored or acted on; a job with a score, or that you queued,
skipped, snoozed or applied to counts as having passed (a score is only made for a job the filters let through, and the
rest were your choice). Jobs the state file no longer holds (see prune, discard) are not counted.

`view` gives two graphs of the same shape, {nodes, links, total}: the whole of it, and the zoom, which starts at the
scored jobs so the later stages are not a hairline next to everything ingested. Nodes carry `who` (the newest few,
[company, title]); `members` lists a node's jobs for the page's click.
"""

from __future__ import annotations

from itertools import pairwise
from typing import NamedTuple

from . import jobpass
from .insights import SCORE_BANDS
from .insightsflow import NAMES
from .store import STAGES, Store

LIST_CAP = 300  # jobs a node's list gives (newest); the node's n says how many there are
BANDS = tuple((f"band-{label}", f"Fit {label.replace('-100', '+')}", low, high)
              for label, low, high in reversed(SCORE_BANDS))  # the best fit first
UNSCORED = ("unscored", "Not scored yet")
OUTCOMES = (("applied", "Applied"), ("queued", "Queued"), ("skipped", "Skipped"),
            ("closed", "Closed before action"), ("open", "Still open"))
ACTED = ("queued", "skipped", "snoozed", *STAGES)  # a job someone chose to do something with: it passed


class Row(NamedTuple):
    key: str
    company: str
    title: str
    when: str      # the day it was applied to, else first seen: what "newest" means
    passed: bool
    band: str      # the node id of its fit band, UNSCORED's when it has no score
    outcome: str   # an id from OUTCOMES
    score: float | None
    status: str


def _band(score: float | None) -> str:
    if score is None:
        return UNSCORED[0]
    return next((id_ for id_, _, low, high in BANDS if low <= score < high), BANDS[-1][0])


def _outcome(status: str, closed: str | None) -> str:
    if status in STAGES:
        return "applied"
    if status in ("queued", "skipped"):
        return status
    return "closed" if closed else "open"  # new, shown or snoozed: nobody acted, the posting is gone or it is not


def rows(cfg, store: Store, fits) -> list[Row]:
    """A Row for each job on file. `fits`: the scores by key (Store.scores) the filters' fit minimum reads."""
    scores = {r["key"]: r["score"] for r in store.newest_scores()}
    out = []
    for job, rec in store.iter_jobs(None, include_closed=True):
        status, score = rec["status"], scores.get(job.key)
        passed = score is not None or status in ACTED
        if not passed:
            passed = jobpass.judge_rows(cfg, fits, [(job, rec)])[0].kind is None
        when = (rec.get("applied_at") if status in STAGES else None) or rec["first_seen"] or ""
        out.append(Row(job.key, job.company_name or job.company, job.title, str(when), passed, _band(score),
                       _outcome(status, rec["closed"]), score, status))
    return out


def path(r: Row, zoom: bool) -> list[str]:
    """The node ids a job passes. In the zoom only scored jobs have one (they start at "scored")."""
    if zoom:
        return ["scored", r.band, r.outcome] if r.score is not None else []
    return ["ingested", "passed", r.band, r.outcome] if r.passed else ["ingested", "filtered"]


def _who(rs: list[Row], cap: int = NAMES) -> list[list[str]]:
    newest = sorted(rs, key=lambda r: (r.when, r.company), reverse=True)
    return [[r.company, r.title] for r in newest[:cap]]


def graph(rs: list[Row], zoom: bool = False) -> dict:
    """{nodes: [{id, label, col, kind, n, who}], links: [{source, target, n}], total}, the nodes in the order drawn."""
    paths = [(r, path(r, zoom)) for r in rs]
    paths = [(r, p) for r, p in paths if p]
    at = {}
    links: dict[tuple[str, str], list[Row]] = {}
    for r, p in paths:
        for node in p:
            at[node] = at.get(node, 0) + 1
        for pair in pairwise(p):
            links.setdefault(pair, []).append(r)
    bands = 1 if zoom else 2  # the column of the fit bands
    layout = [("scored", "Scored", 0, "scored")] if zoom else [("ingested", "Ingested", 0, "ingested"),
                                                              ("filtered", "Filtered out", 1, "filtered"),
                                                              ("passed", "Passed your filters", 1, "passed")]
    layout += [(id_, label, bands, "band") for id_, label, _, _ in BANDS]
    layout += [] if zoom else [(UNSCORED[0], UNSCORED[1], bands, "unscored")]
    layout += [(id_, label, bands + 1, id_) for id_, label in OUTCOMES]
    nodes = [{"id": id_, "label": label, "col": c, "kind": kind, "n": at.get(id_, 0),
              "who": _who([r for r, p in paths if id_ in p])} for id_, label, c, kind in layout]
    return {"nodes": nodes, "total": len(paths),
            "links": [{"source": a, "target": b, "n": len(rs_), "who": _who(rs_)} for (a, b), rs_ in links.items()]}


def members(rs: list[Row], node: str, zoom: bool = False, cap: int = LIST_CAP) -> dict:
    """{n, jobs: [{key, company, title, when, score, status}]}: the newest `cap` jobs whose path passes `node`, or
    a link ("from>to": the jobs that go straight from one to the other)."""
    a, _, b = node.partition(">")

    def goes(r: Row) -> bool:
        p = path(r, zoom)
        return a in p if not b else (a, b) in pairwise(p)
    mine = [r for r in rs if goes(r)]
    mine.sort(key=lambda r: (r.when, r.company), reverse=True)
    return {"n": len(mine), "jobs": [{"key": r.key, "company": r.company, "title": r.title, "when": r.when[:10],
                                      "score": r.score, "status": r.status} for r in mine[:cap]]}


def view(rs: list[Row]) -> dict:
    """The card's data: the whole graph, the zoom, and the day of the first job on file."""
    first = min((r.when for r in rs if r.when), default="")
    return {"full": graph(rs), "zoom": graph(rs, True), "first": first[:10]}
