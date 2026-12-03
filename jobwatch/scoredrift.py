"""Why the fit scores moved (`jobwatch scores --drift`): their spread week by week and what changed under them.
Read only: nothing is scored, saved or sent.

Every stored score says what made it: who (scored_by, "backend:model"), and in its resume id the resume's hash, the
scorer (shortlist-ai's version, prompts and math) and the context sent (scoring.context). A rise in the scores can
come from any of those, or from a different mix of jobs being scored. Four views tell them apart:

  by week     the median and the share of 80+ and 90+, for every score and for first scores only (a job scored again
              was picked for it, often for being high already), with the week's mix of scorers and contexts.
  by setup    the same spread per scorer (who) and per context (none, or facts and stories).
  pairs       jobs scored more than once: each score against the one before, grouped by what differed between them
              (who scored, the resume, the scorer, the context). The job is the same, so the change is the setup's.
  job mix     the spread per kind of role (rolekinds) before and after a day, and the after share of 90+ reweighted to
              the before mix: what is left is the scoring, not the jobs.

Then the high scores themselves (each job's newest, the one shown): how many have an earlier score, how many of those
were under 80, how few must-haves they rest on, and, with the context text, which met must-haves are backed only by
a quote from the profile facts or the project digest rather than the resume.

Copies (a kept or recomputed score: no new work) are left out of the counts, except as a job's newest score."""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from .rolekinds import role_kinds

if TYPE_CHECKING:
    from .store import Store

_RID = re.compile(r"^[^:]+:(?P<resume>[0-9a-f]{12})(?::scorer-(?P<scorer>[0-9a-f]{8}))?(?::prompts-[0-9a-f]{12})?"
                  r"(?::context-(?P<context>[0-9a-f]{12}))?$")
UNLABELLED = "unlabelled"
FACTORS = ("who", "resume", "scorer", "context")


@dataclass
class Row:
    key: str
    rid: str
    day: date
    at: str
    score: float
    who: str  # scored_by, or UNLABELLED for a score made before scores said
    resume: str  # the resume's hash part of the id
    scorer: str  # the scorer part ("" before ids had one)
    context: str  # the context id ("" for the resume alone)
    copy: bool  # kept or recomputed from another score: no new work
    fit: dict = field(repr=False, default_factory=dict)


def parse(key: str, rid: str, result: str, scored_at: str) -> Row:
    fit = json.loads(result)
    m = _RID.match(rid or "")
    at = datetime.fromisoformat(scored_at)
    return Row(key, rid, (at.astimezone() if at.tzinfo else at).date(), scored_at, float(fit.get("score") or 0),
               fit.get("scored_by") or UNLABELLED, m["resume"] if m else rid, (m and m["scorer"]) or "",
               (m and m["context"]) or "", bool(fit.get("kept_from") or fit.get("recomputed")), fit)


def rows(store: Store) -> list[Row]:
    """Every stored score, oldest first."""
    return [parse(r["key"], r["resume"], r["result"], r["scored_at"]) for r in store.db.execute(
        "SELECT key, resume, result, scored_at FROM scores WHERE json_extract(result, '$.score') IS NOT NULL "
        "ORDER BY scored_at, rowid")]


def newest(all_rows: list[Row]) -> dict[str, Row]:
    """Each job's newest score (a copy included: it is the one shown), as Store.newest_scores picks it."""
    out = {}
    for r in all_rows:
        out[r.key] = r
    return out


def week_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def spread(scores: list[float]) -> dict:
    """n, median, and the share (0-100) at 80 or more and at 90 or more."""
    n = len(scores)
    if not n:
        return {"n": 0, "median": None, "p80": None, "p90": None}
    return {"n": n, "median": round(statistics.median(scores), 1),
            "p80": round(100 * sum(s >= 80 for s in scores) / n), "p90": round(100 * sum(s >= 90 for s in scores) / n)}


def by_week(all_rows: list[Row]) -> list[dict]:
    """Per week (Monday): the spread of the scores made, of the first scores only, and the week's mix."""
    work = [r for r in all_rows if not r.copy]
    seen: set[str] = set()
    weeks: dict[date, dict] = defaultdict(lambda: {"all": [], "first": [], "who": Counter(), "context": 0})
    for r in work:
        w = weeks[week_of(r.day)]
        w["all"].append(r.score)
        if r.key not in seen:
            w["first"].append(r.score)
            seen.add(r.key)
        w["who"][r.who] += 1
        w["context"] += bool(r.context)
    return [{"week": wk, "all": spread(w["all"]), "first": spread(w["first"]), "who": w["who"].most_common(),
             "context": round(100 * w["context"] / len(w["all"]))} for wk, w in sorted(weeks.items())]


def by_setup(all_rows: list[Row], what) -> list[tuple[str, dict, date, date]]:
    """The spread per label `what(row)` gives, with the first and last day it scored, biggest first."""
    groups: dict[str, list[Row]] = defaultdict(list)
    for r in all_rows:
        if not r.copy:
            groups[what(r)].append(r)
    return sorted(((k, spread([r.score for r in g]), g[0].day, g[-1].day) for k, g in groups.items()),
                  key=lambda t: -t[1]["n"])


@dataclass
class Pair:
    old: Row
    new: Row

    @property
    def delta(self) -> float:
        return round(self.new.score - self.old.score, 1)

    @property
    def changed(self) -> tuple[str, ...]:
        """What differs between the two scores' setups (FACTORS); a context added reads "context added"."""
        out = []
        for f in FACTORS:
            if getattr(self.old, f) != getattr(self.new, f):
                out.append("context added" if f == "context" and not self.old.context else f)
        return tuple(out)


def pairs(all_rows: list[Row]) -> list[Pair]:
    """Each job's scores, each against the one made before it (copies left out)."""
    last: dict[str, Row] = {}
    out = []
    for r in all_rows:
        if r.copy:
            continue
        if r.key in last:
            out.append(Pair(last[r.key], r))
        last[r.key] = r
    return out


def pair_summary(ps: list[Pair]) -> list[tuple[str, dict]]:
    """Per combination of what changed: how many pairs, the mean and median change, and how many crossed into 90+
    from under 80. Biggest group first."""
    groups: dict[tuple, list[Pair]] = defaultdict(list)
    for p in ps:
        groups[p.changed].append(p)
    out = []
    for changed, g in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        out.append((" + ".join(changed) or "nothing recorded (same id)", _deltas(g)))
    return out


def _deltas(g: list[Pair]) -> dict:
    deltas = [p.delta for p in g]
    return {"n": len(g), "mean": round(statistics.mean(deltas), 1), "median": round(statistics.median(deltas), 1),
            "up10": sum(d >= 10 for d in deltas), "down10": sum(d <= -10 for d in deltas),
            "into90": sum(p.old.score < 80 and p.new.score >= 90 for p in g),
            "old90": sum(p.old.score >= 90 for p in g), "new90": sum(p.new.score >= 90 for p in g)}


def transitions(ps: list[Pair], factor: str, least: int = 5) -> list[tuple[str, dict]]:
    """The pairs where `factor` (a FACTORS name) changed, by "old -> new" value, the ones with at least `least`
    pairs, biggest first."""
    groups: dict[str, list[Pair]] = defaultdict(list)
    for p in ps:
        if (a := getattr(p.old, factor)) != (b := getattr(p.new, factor)):
            groups[f"{a or '(none)'} -> {b or '(none)'}"].append(p)
    return [(k, _deltas(g)) for k, g in sorted(groups.items(), key=lambda kv: -len(kv[1])) if len(g) >= least]


def kind(title: str) -> str:
    """A job's main kind of role: the first one rolekinds names (security comes first there)."""
    return role_kinds(title)[0]


def mix(all_rows: list[Row], titles: dict[str, str], split: date) -> dict:
    """First scores before `split` and from it, per kind of role: the spread, and the after share of 90+ reweighted
    to the before mix (what the after share would be with the jobs scored before)."""
    before: dict[str, list[float]] = defaultdict(list)
    after: dict[str, list[float]] = defaultdict(list)
    seen: set[str] = set()
    for r in all_rows:
        if r.copy or r.key in seen:
            continue
        seen.add(r.key)
        (before if r.day < split else after)[kind(titles.get(r.key, ""))].append(r.score)
    nb = sum(map(len, before.values())) or 1
    kinds = sorted(set(before) | set(after), key=lambda k: -len(before.get(k, [])))
    rows_ = [(k, spread(before.get(k, [])), spread(after.get(k, []))) for k in kinds]
    reweighted = sum(len(before[k]) / nb * (spread(after[k])["p90"] or 0) for k in before if after.get(k))
    covered = sum(len(before[k]) for k in before if after.get(k)) / nb
    return {"split": split, "kinds": rows_, "before": spread([s for v in before.values() for s in v]),
            "after": spread([s for v in after.values() for s in v]),
            "reweighted_p90": round(reweighted / covered) if covered else None}


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^0-9a-z]+", " ", (text or "").lower()).split())


def found_in(quote: str, text: str) -> bool:
    """The quote is in the text, ignoring case and punctuation; one elided with ... needs each part."""
    parts = [_norm(p) for p in re.split(r"\.{3}|…", quote or "") if _norm(p)]
    hay = _norm(text)
    return bool(parts) and all(p in hay for p in parts)


def source(evidence: list[str], sources: dict[str, str]) -> str:
    """Where a requirement's quotes come from: the first of `sources` (name: text, in order) that holds one."""
    for name, text in sources.items():
        if any(found_in(q, text) for q in evidence or []):
            return name
    return "not found"


def high(all_rows: list[Row], least: float = 90, sources: dict[str, str] | None = None) -> dict:
    """The newest scores of at least `least`: who and which context made them, their earlier scores, how many
    must-haves they rest on, and (with `sources`: resume first, then the context's parts) which have a met must-have
    backed only by a quote from outside the resume."""
    now = [r for r in newest(all_rows).values() if r.score >= least]
    earlier: dict[str, list[Row]] = defaultdict(list)
    for r in all_rows:
        if not r.copy:
            earlier[r.key].append(r)
    out = {"n": len(now), "who": Counter(r.who for r in now).most_common(),
           "context": sum(bool(r.context) for r in now), "rescored": 0, "was_under80": 0, "was_median": None,
           "few_musts": 0, "no_rows": 0, "partial_must": 0, "outside_resume": Counter(), "outside_jobs": 0,
           "doubtful": 0, "local_more": 0}
    was = []
    for r in now:
        prior = [p for p in earlier[r.key] if p.at < r.at]
        jumped = bool(prior) and prior[-1].score < 80
        if prior:
            out["rescored"] += 1
            was.append(prior[-1].score)
            out["was_under80"] += jumped
        reqs = r.fit.get("requirements") or []
        musts = [q for q in reqs if q.get("kind") == "must_have"]
        few = bool(reqs) and len(musts) <= 2
        out["no_rows"] += not reqs
        out["few_musts"] += few
        out["partial_must"] += any(q.get("verdict") == "partial" for q in musts)
        outside = []
        if sources and r.context:
            outside = [source(q.get("evidence"), sources) for q in musts if q.get("verdict") == "met"]
            outside = [s for s in outside if s != next(iter(sources))]
            out["outside_resume"].update(outside)
            out["outside_jobs"] += bool(outside)
        doubtful = jumped or few or bool(outside)
        out["doubtful"] += doubtful
        out["local_more"] += not doubtful and r.who.startswith("local:")
    out["was_median"] = round(statistics.median(was), 1) if was else None
    return out


def _pct(s: dict) -> str:
    return (f"n {s['n']:>4}  median {s['median']:>5}  80+ {s['p80']:>3}%  90+ {s['p90']:>3}%" if s["n"]
            else "n    0")


def _moves(s: dict) -> str:
    return (f"n {s['n']:>4}  mean {s['mean']:>+5}  median {s['median']:>+5}  up 10+ {s['up10']:>3}  "
            f"down 10+ {s['down10']:>3}  90+ {s['old90']:>3} -> {s['new90']:>3}  under 80 -> 90+ {s['into90']:>3}")


def render(all_rows: list[Row], titles: dict[str, str], split: date | None = None,
           sources: dict[str, str] | None = None, seen: dict[str, date] | None = None) -> list[str]:
    """The four views and the high scores, as lines. `seen`: each job's first day seen, to say how many of the jobs
    that came in were scored, before the split day and from it."""
    work = [r for r in all_rows if not r.copy]
    if not work:
        return ["No fit scores stored."]
    out = ["Fit scores by week made (all scores | first scores only), and the week's scorers and context:"]
    for w in by_week(all_rows):
        who = ", ".join(f"{k} {n}" for k, n in w["who"][:3])
        out.append(f"  {w['week']:%m/%d}  {_pct(w['all'])}  |  {_pct(w['first'])}  context {w['context']:>3}%  {who}")
    out.append("By who scored:")
    for label, s, a, b in by_setup(all_rows, lambda r: r.who):
        out.append(f"  {_pct(s)}  {a:%m/%d}-{b:%m/%d}  {label}")
    out.append("By context sent:")
    for label, s, a, b in by_setup(all_rows, lambda r: f"facts/stories {r.context}" if r.context else "resume alone"):
        out.append(f"  {_pct(s)}  {a:%m/%d}-{b:%m/%d}  {label}")
    out.append("By scorer (shortlist-ai version, prompts and math):")
    for label, s, a, b in by_setup(all_rows, lambda r: r.scorer or "(before scorer ids)"):
        out.append(f"  {_pct(s)}  {a:%m/%d}-{b:%m/%d}  {label}")
    ps = pairs(all_rows)
    out.append(f"Jobs scored more than once: {len(ps)} pairs (each score against the one before), by what changed:")
    for label, s in pair_summary(ps):
        out.append(f"  {_moves(s)}  {label}")
    for factor, title in (("who", "who scored"), ("scorer", "the scorer"), ("context", "the context")):
        if ts := transitions(ps, factor):
            out.append(f"  by {title} (whatever else changed):")
            out.extend(f"    {_moves(s)}  {label}" for label, s in ts[:8])
    if split is None:
        ctx = [r.day for r in work if r.context]
        split = min(ctx) if ctx else work[-1].day - timedelta(days=14)
    m = mix(all_rows, titles, split)
    out.append(f"Job mix, first scores before {split:%m/%d} | from it, by kind of role:")
    for k, b, a in m["kinds"]:
        out.append(f"  {k:<10} {_pct(b)}  |  {_pct(a)}")
    out.append(f"  all        {_pct(m['before'])}  |  {_pct(m['after'])}")
    if m["reweighted_p90"] is not None:
        out.append(f"  from {split:%m/%d}, 90+ with the earlier mix of roles: {m['reweighted_p90']}% "
                   f"(as scored: {m['after']['p90']}%)")
    if seen is not None:
        scored = {r.key for r in work}
        for label, keep in (("before", lambda d: d < split), ("from", lambda d: d >= split)):
            new = [k for k, d in seen.items() if keep(d)]
            out.append(f"  jobs first seen {label} {split:%m/%d}: {len(new)}, scored {sum(k in scored for k in new)}")
    h = high(all_rows, 90, sources)
    out.append(f"Newest scores of 90+: {h['n']} ({h['context']} with facts/stories sent); by "
               + ", ".join(f"{k} {n}" for k, n in h["who"]))
    out.append(f"  scored before: {h['rescored']} (under 80 then: {h['was_under80']}; median then {h['was_median']})")
    out.append(f"  2 must-haves or fewer: {h['few_musts']}; a must-have only partly met: {h['partial_must']}; "
               f"no requirement rows: {h['no_rows']}")
    if sources:
        out.append(f"  with a met must-have backed only from outside the resume: {h['outside_jobs']} ("
                   + ", ".join(f"{k} {n}" for k, n in h["outside_resume"].most_common()) + " must-haves)")
    out.append(f"  any of: under 80 before, 2 must-haves or fewer, a must-have met only from outside the resume: "
               f"{h['doubtful']}; none of those but made by a local model: {h['local_more']}")
    return out


def context_sources(cfg) -> dict[str, str]:
    """The texts a quote can come from, resume first: the resume, where you're based, the profile facts and the
    project digest (scorecontext.build, as the scorer is sent them today)."""
    from . import scorecontext

    ctx = scorecontext.build(cfg)
    return {"resume": ctx.resume, "where based": "\n".join(ctx.candidate),
            "facts": "\n".join(f.text for f in ctx.facts), "stories": "\n".join(s.line for s in ctx.stories if s.line)}
