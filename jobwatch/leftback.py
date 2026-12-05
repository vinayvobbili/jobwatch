"""`jobwatch hidden --without NAME`: what taking companies off "Leave out companies" (filters.exclude_companies) would
bring back, before doing it. Read-only: the watchlist is changed only in memory.

For each name: the jobs that would be back on Today (every other filter passes them), how many of those already have a
fit score, and how many scores the background scorer would then owe (one per company and title, as it scores them)."""

from __future__ import annotations

import copy

from .dupes import company_key
from .filters import excluded_company
from .store import Store
from .watch import _matching, _scorable, failed_scores, scoring_line


def preview(cfg, store: Store, names: list[str]) -> dict:
    """{"companies": [{name, listed, back, scored, to_score}], "to_score", "per_company"}. listed: the name is on the
    list; back: jobs it would bring back to Today; scored: of those, with a fit score; to_score: scores then owed (0
    without a resume); per_company: scoring.per_company, the most of them scored a day for one company (0: no cap)."""
    wanted = {company_key(n): n for n in names}
    without = copy.deepcopy(cfg)
    listed = set()
    for f in (without.filters, *without.board_filters.values(), *(t[1] for t in without.tracks)):
        listed |= {company_key(e) for e in f.exclude_companies} & set(wanted)
        f.exclude_companies = [e for e in f.exclude_companies if company_key(e) not in wanted]
    here = {e.job.key for e in _matching(cfg, store, ("new", "shown"))[0]}
    back = [e for e in _matching(without, store, ("new", "shown"))[0] if e.job.key not in here]
    owed = []
    if without.resume and without.resume.is_file():
        had = {e.job.key for e in scoring_line(cfg, store)} | set(failed_scores(without, store))
        owed = [e for e in scoring_line(without, store) if e.job.key not in had and _scorable(e)]
    rows = []
    for key, name in wanted.items():
        mine = [e for e in back if excluded_company(e.job, [name])]
        rows.append({"name": name, "listed": key in listed, "back": len(mine),
                     "scored": sum(1 for e in mine if e.fit),
                     "to_score": sum(1 for e in owed if excluded_company(e.job, [name]))})
    return {"companies": rows, "to_score": len(owed), "per_company": cfg.score_per_company}


def text(p: dict) -> str:
    out = ["If these came off \"Leave out companies\" (nothing is changed):"]
    for r in p["companies"]:
        if not r["listed"]:
            out.append(f"  {r['name']}: not on the list")
            continue
        out.append(f"  {r['name']}: {r['back']:,} jobs back on Today, {r['scored']:,} of them scored already; "
                   f"{r['to_score']:,} to score")
    cap = p["per_company"]
    out.append(f"{p['to_score']:,} fit scores would be waiting" + (f", at most {cap} a company a day "
               "(scoring.per_company)" if cap else " (no scoring.per_company cap)") + ".")
    return "\n".join(out)
