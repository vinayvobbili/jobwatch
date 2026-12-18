"""Recompute stored fit scores from their own verdicts, free, after shortlist-ai changes how verdicts become a
number (shortlist_ai.score.score_of: the weights and the core caps). No model is asked again.

A fit score keeps each requirement's verdict (score.requirement_rows), so its number can be worked out again by the
scorer in use. Two more things go in. Whether each requirement is core: a row says so itself (kept since rows carry
"core"); an older one is matched, by its requirements' ids and wording, to the posting's requirement list in
shortlist-ai's cache. And the model's own verdict where an evidence quote wasn't found, which the caps follow: the
score's flags say "downgraded met -> partial". Before a score is recomputed its verdicts are checked against it:
uncapped, they must give back the number the old scorer had before its caps (the score, or the first cap flag's
"was"), or the score is left as it is.

Each job's newest score is recomputed (`jobwatch scores --recompute`: a dry run unless --apply) and saved under the
same resume id with the scorer in use, keeping the day it was made, with "kept_from" (the id that made it: like a
score `score --keep-old` kept, it is no new work) and "recomputed". Nothing else changes: a score made under an
older resume stays flagged stale as before. Scores already made by the scorer in use are skipped, and so are ones
whose verdicts or requirement list can't be read; those keep their number until they are scored again."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .store import Store

_SCORER = re.compile(r":scorer-([0-9a-f]{8})")
# score.finalize's flags (shortlist-ai): a quote that wasn't found, and a core cap
_DOWNGRADED = re.compile(r"^'(?P<id>[^']+)': evidence not found in profile.*; downgraded (?P<was>met|partial) -> "
                         r"(?:partial|not_met)$", re.S)
_CAPPED = re.compile(r"^core requirement '(?P<id>[^']+)' (?:not met|partial): score capped at [\d.]+ "
                     r"\(was (?P<was>[\d.]+)\)$")

NO_ID = "its resume id isn't one jobwatch makes"
CURRENT = "already made by the scorer in use"
NO_ROWS = "no requirement verdicts kept"
NO_SPEC = "its posting's requirement list isn't in the cache"
MISMATCH = "its verdicts don't give back its score"


def scored_row(row: dict, core: bool, years: bool = True) -> SimpleNamespace:
    """A stored requirement row as score_of reads it, with what says it is short of years alone and by how much;
    years=False leaves that out, for the math from before it counted."""
    return SimpleNamespace(requirement_id=row["id"], kind=row["kind"], verdict=row["verdict"], core=core,
                           reasoning=row.get("reasoning", "") if years else "",
                           years_short=years and bool(row.get("years_short")),
                           years_share=row.get("years_share") if years else None)


def gives_back(rows: list[dict], score: float, score_of) -> bool:
    """Whether the uncapped verdicts give back a stored number, by the math with years lines in proportion or the
    one before it (a partial line a flat half)."""
    return any(abs(score_of([scored_row(r, False, years) for r in rows])[0] - score) <= 0.05
               for years in (True, False))


def years_lines(fit: dict, years_share, min_years) -> tuple[int, int]:
    """(partial years lines whose share can be read, ones that state years but keep nothing to read it from).
    years_share and min_years are shortlist_ai.years'."""
    read = unread = 0
    for row in fit.get("requirements") or []:
        if row.get("verdict") != "partial" or min_years(str(row.get("requirement", ""))) is None:
            continue
        if row.get("years_share") is not None or years_share(row.get("reasoning", "")) is not None:
            read += 1
        else:
            unread += 1
    return read, unread


def judged(flags) -> dict[str, str]:
    """The model's own verdict by requirement id, where the quote check downgraded it (from a score's flags)."""
    return {m["id"]: m["was"] for f in flags or [] if (m := _DOWNGRADED.match(f))}


def core_index(cache_dir: Path) -> dict[tuple, dict[str, bool] | None]:
    """Each requirement list in shortlist-ai's job cache (cache_dir/shortlist/jobs), by its (id, wording) pairs in
    order: {id: core}. None where two lists with the same requirements mark core differently (no telling which)."""
    out: dict[tuple, dict[str, bool] | None] = {}
    for path in sorted((cache_dir / "shortlist" / "jobs").glob("*.json")):
        try:
            reqs = json.loads(path.read_text(encoding="utf-8")).get("requirements") or []
            key = tuple((r["id"], r["description"]) for r in reqs)
            core = {r["id"]: bool(r.get("core")) for r in reqs}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if key in out and out[key] != core:
            out[key] = None
        else:
            out.setdefault(key, core)
    return out


def core_of(rows: list[dict], index: dict[tuple, dict[str, bool] | None]) -> dict[str, bool] | None:
    """{id: core} for a score's requirement rows: from the rows when they say, else from the cached list."""
    if all("core" in r for r in rows):
        return {r["id"]: bool(r["core"]) for r in rows}
    return index.get(tuple((r["id"], r["requirement"]) for r in rows))


def recompute(fit: dict, core: dict[str, bool], score_of) -> dict | None:
    """The fit with the number `score_of` (shortlist_ai.score.score_of) makes of its verdicts, its cap flags
    replaced and each row saying whether it is core; None when the verdicts don't give back its score."""
    rows = fit.get("requirements") or []
    reqs = [scored_row(r, core.get(r["id"], False)) for r in rows]
    flags = list(fit.get("flags") or [])
    was = [m["was"] for f in flags if (m := _CAPPED.match(f))]
    before = float(was[0]) if was else fit.get("score")
    if before is None or not gives_back(rows, float(before), score_of):
        return None
    score, capped = score_of(reqs, judged(flags))
    return {**fit, "score": score, "flags": [f for f in flags if not _CAPPED.match(f)] + capped,
            "requirements": [{**r, "core": core.get(r["id"], False)} for r in rows]}


def caps(fit: dict) -> list[str]:
    """The ids of the core requirements that capped a score, from its flags."""
    return [m["id"] for f in fit.get("flags") or [] if (m := _CAPPED.match(f))]


@dataclass
class Change:
    key: str
    resume: str  # the id it was made under
    new_resume: str  # the same with the scorer in use
    old: float
    new: float
    fit: dict  # as it will be saved
    scored_at: str
    old_caps: list[str] = field(default_factory=list)

    @property
    def new_caps(self) -> list[str]:
        """The caps the old score didn't have: a cap the change brought, not the same cap worked out anew."""
        return [c for c in caps(self.fit) if c not in self.old_caps]


@dataclass
class Plan:
    scorer: str
    changes: list[Change] = field(default_factory=list)  # every score recomputed, its number changed or not
    skipped: Counter = field(default_factory=Counter)  # why a score was left as it is: how many

    @property
    def moved(self) -> list[Change]:
        return sorted((c for c in self.changes if c.new != c.old), key=lambda c: c.new - c.old)


def plan(store: Store, cache_dir: Path, scorer: str, score_of, pick=None, tag: str = "") -> Plan:
    """What recomputing each job's newest score would do, changing nothing. pick: only the scores it takes
    (pick(fit)), and of those only the ones whose number changes; tag marks them, so they can be undone alone."""
    out = Plan(scorer)
    index = None
    for row in store.newest_scores():
        rid = row["resume"]
        if pick and not pick(json.loads(row["result"])):
            continue
        made = _SCORER.search(rid)
        if made and made[1] == scorer:
            out.skipped[CURRENT] += 1
            continue
        new_rid = with_scorer(rid, scorer)
        if not new_rid:
            out.skipped[NO_ID] += 1
            continue
        fit = json.loads(row["result"])
        rows = fit.get("requirements") or []
        if not rows:
            out.skipped[NO_ROWS] += 1
            continue
        if index is None:
            index = core_index(cache_dir)
        core = core_of(rows, index)
        if core is None:
            out.skipped[NO_SPEC] += 1
            continue
        new = recompute(fit, core, score_of)
        if new is None:
            out.skipped[MISMATCH] += 1
            continue
        if pick and new["score"] == float(fit["score"]):
            continue
        new = {**{k: v for k, v in new.items() if k != "kept_from"}, "kept_from": rid, "recomputed": True}
        if tag:
            new["recomputed_for"] = tag
        else:
            new.pop("recomputed_for", None)
        out.changes.append(Change(row["key"], rid, new_rid, float(fit["score"]), float(new["score"]), new,
                                  row["scored_at"], caps(fit)))
    return out


_NO_SCORER_PART = re.compile(r"^([^:]+:[0-9a-f]{12})(?=:|$)")


def with_scorer(rid: str, scorer: str) -> str:
    """The resume id with this scorer as its scorer part (one made before ids had the part gets it after the
    resume's hash, where score.resume_id puts it); "" for an id not in either form."""
    if _SCORER.search(rid):
        return _SCORER.sub(f":scorer-{scorer}", rid, count=1)
    return _NO_SCORER_PART.sub(rf"\1:scorer-{scorer}", rid, count=1) if _NO_SCORER_PART.match(rid) else ""


def apply(store: Store, p: Plan) -> int:
    """Save the recomputed scores (see the module docstring); how many."""
    store.add_scores([(c.key, c.new_resume, c.fit, c.scored_at) for c in p.changes])
    return len(p.changes)


BANDS = ((0, "unchanged"), (5, "down under 5"), (10, "down 5 to 10"), (20, "down 10 to 20"), (30, "down 20 to 30"),
         (float("inf"), "down 30 or more"))


def bands(p: Plan) -> dict[str, int]:
    """How far the scores move, in bands: unchanged, then by how much they drop (and up, if any rise)."""
    out = Counter()
    for c in p.changes:
        drop = round(c.old - c.new, 1)
        if drop < 0:
            out["up"] += 1
            continue
        out[next(label for top, label in BANDS if drop <= top)] += 1
    return {label: out[label] for _, label in (*BANDS, (0, "up")) if out[label]}


def render(store: Store, p: Plan, applied: bool, limit: int = 0) -> list[str]:
    """The plan in lines: how many scores were recomputed and moved, by how much, why the rest were left, and the
    moved ones biggest drop first (with each job's status and the cap that moved it); `limit` of them, 0 for all."""
    moved = p.moved
    verb = "Recomputed" if applied else "Would recompute"
    out = [f"{verb} {len(p.changes)} score{'s' * (len(p.changes) != 1)} with scorer {p.scorer}, no model call: "
           f"{len(moved)} change{'s' * (len(moved) != 1)}."]
    if p.changes:
        out.append("  " + ", ".join(f"{label}: {n}" for label, n in bands(p).items()))
    if moved:
        brought = [c for c in moved if c.new_caps]
        nice = sum(1 for c in brought if any(r["id"] in c.new_caps and r["kind"] == "nice_to_have"
                                             for r in c.fit["requirements"]))
        out.append(f"  {len(brought)} moved by a cap the old score didn't have ({nice} on a core nice-to-have), "
                   f"{len(moved) - len(brought)} by the same caps worked out anew")
    for why, n in p.skipped.most_common():
        out.append(f"  left as is, {why}: {n}")
    status = {r["key"]: r["status"] for r in store.db.execute("SELECT key, status FROM jobs")}
    for c in moved[:limit or None]:
        job = store.job(c.key)
        name = f"{job.display_company}: {job.title}" if job else c.key
        kinds = {r["id"]: r["kind"] for r in c.fit["requirements"]}
        said = "; ".join(f"{'new ' if cap in c.new_caps else ''}cap '{cap}'"
                         f"{' (nice-to-have)' if kinds.get(cap) == 'nice_to_have' else ''}" for cap in caps(c.fit))
        out.append(f"  {c.old:5.1f} -> {c.new:5.1f}  {status.get(c.key, '?'):<12} {name}  [{c.key}]"
                   + (f"  ({said})" if said else ""))
    if not applied and p.changes:
        out.append("A dry run: nothing was saved. `jobwatch scores --recompute --apply` saves them.")
    return out
