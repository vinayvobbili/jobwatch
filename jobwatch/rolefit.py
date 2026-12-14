"""Coaching's Roles section: which kinds of role fit you, from the fit scores already stored. No model is asked for a
number here: each kind's fit is the average of its jobs' scores, its pay the middle of what their postings list, and
its main gaps the requirements their scores found missing most often. Only the naming of kinds may ask a model, once
per title (rolegroups.py).

Every scored job counts, whatever its status: a score says how the role fits your resume whether or not you went on.
A gap the skills catalog knows (learn.py) is counted under its name, so "Kubernetes in production" and "K8s" add up;
one no course closes (a clearance, a degree) under its kind; any other as written.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from statistics import median

from . import gaplist, learn, money, rolegroups
from .config import Config
from .models import shown_company
from .score import resume_id
from .store import Store

STRONG = 75          # a score this high is a strong fit (score-badges.js's fitWord)
FEW = 3              # a kind with fewer scored jobs is listed after the rest: its average says little yet
GAPS_SHOWN = 4
EXAMPLES = 3
GAP_CHARS = 70
_FIELDS = ("title", "company", "company_name", "source", "salary_min", "salary_max", "currency")


def _jobs(store: Store, keys: list[str]) -> dict[str, dict]:
    """{key: the fields read here} for these jobs, without reading their postings' text."""
    out: dict[str, dict] = {}
    cols = ", ".join(f"json_extract(data, '$.{f}') AS {f}" for f in _FIELDS)
    for i in range(0, len(keys), 500):  # SQLite's limit on query variables
        chunk = keys[i:i + 500]
        for r in store.db.execute(f"SELECT key, {cols} FROM jobs WHERE key IN ({','.join('?' * len(chunk))})", chunk):
            out[r["key"]] = {f: r[f] for f in _FIELDS}
    return out


def gap_name(gap: str, skills: tuple) -> str:
    """What a gap is counted as: a blocker's kind, a catalog skill's name, else the gap as written (shortened)."""
    if label := learn.blocker(gap):
        return label
    if hit := next((s for s in skills if s.found_in(gap)), None):
        return hit.name
    text = " ".join(gap.split())
    return text if len(text) <= GAP_CHARS else text[:GAP_CHARS - 1].rstrip() + "…"


def _pay(rows: list[dict], to: str) -> dict | None:
    """The middle of the posted pay ranges, in `to`; None when no job lists pay that converts."""
    lows, highs = [], []
    for r in rows:
        high = r["salary_max"] or r["salary_min"]
        if not high:
            continue
        low = r["salary_min"] or high  # only a top given: count it as both ends
        got = [money.convert(v, r["currency"] or "USD", to) for v in (low, high)]
        if None in got:
            continue
        lows.append(got[0][0])
        highs.append(got[1][0])
    if not lows:
        return None
    low, high = median(lows), median(highs)
    return {"low": round(low), "high": round(high), "currency": to, "jobs": len(lows),
            "span": money.pay_span(low, max(low, high), to)}


def _kind(name: str, rows: list[dict], to: str) -> dict:
    scores = [r["score"] for r in rows]
    gaps = Counter(g for r in rows for g in r["gaps"])
    best = sorted(rows, key=lambda r: -r["score"])[:EXAMPLES]
    return {"name": name, "jobs": len(rows), "average": round(sum(scores) / len(scores)), "best": max(scores),
            "strong": sum(s >= STRONG for s in scores), "pay": _pay(rows, to),
            "gaps": [{"name": g, "jobs": n} for g, n in gaps.most_common(GAPS_SHOWN)],
            "titles": len({rolegroups.norm(r["title"]) for r in rows}),
            "examples": [{"key": r["key"], "title": r["title"], "company": r["company"], "score": r["score"]}
                         for r in best]}


def build(rows: list[dict], kinds: dict[str, str]) -> list[dict]:
    """The kinds, best fitting first (those with fewer than FEW jobs after the rest). rows: [{key, title, company,
    score, gaps (names), salary_min, salary_max, currency}]; kinds: {normalized title: kind}."""
    by_kind: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_kind[kinds.get(rolegroups.norm(r["title"])) or rolegroups.pattern_kind(r["title"])].append(r)
    paid = Counter((r["currency"] or "USD").upper() for r in rows if r["salary_max"] or r["salary_min"])
    to = paid.most_common(1)[0][0] if paid else "USD"
    out = [_kind(name, items, to) for name, items in by_kind.items()]
    return sorted(out, key=lambda k: (k["jobs"] < FEW, -k["average"], -k["jobs"], k["name"]))


def rows(cfg: Config, store: Store) -> list[dict]:
    """Every scored job, as build reads it."""
    newest = [(r["key"], r["score"]) for r in store.newest_scores() if isinstance(r["score"], int | float)]
    if not newest:
        return []
    has_resume = cfg.resume and cfg.resume.is_file()
    scores = store.scores(resume_id(cfg.resume, cfg.prompts, cfg.context_id) if has_resume else "")
    jobs = _jobs(store, [k for k, _ in newest])
    skills = learn.catalog()
    out = []
    for key, score in newest:
        if not (job := jobs.get(key)) or not job["title"]:
            continue
        try:
            fit = scores[key]
        except (KeyError, ValueError, json.JSONDecodeError):
            continue
        names = dict.fromkeys(gap_name(g, skills) for g in gaplist.gap_items(fit.get("gaps")))
        out.append({"key": key, "title": job["title"], "score": round(score), "gaps": list(names),
                    "company": shown_company(job["source"] or "", job["company"] or "", job["company_name"] or ""),
                    "salary_min": job["salary_min"], "salary_max": job["salary_max"],
                    "currency": job["currency"] or ""})
    return out


def report(cfg: Config, store: Store, fresh: bool = False) -> dict:
    """The Roles section: {jobs (scored), kinds: [{name, jobs, average, best, strong, pay, gaps, titles, examples}],
    reader: {kind: ai | pattern | mixed, by}, strong_at}. fresh: name the kinds afresh."""
    got = rows(cfg, store)
    kinds, reader = rolegroups.kinds(cfg, [r["title"] for r in got], fresh) if got else ({}, {"kind": "", "by": ""})
    return {"jobs": len(got), "kinds": build(got, kinds), "reader": reader, "strong_at": STRONG}
