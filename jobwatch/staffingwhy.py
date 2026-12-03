"""`jobwatch staffing-why`: why jobs count as a staffing firm's on a guess (filters.staffing_evidence), with the
wording each guess rests on, grouped by company. Read-only.

The companies to look at come first: those with the most tracked jobs. A big direct employer there means the guess
is wrong, and its wording shows why: a line turning agencies away, or a job site's own menu kept with the posting."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from . import sources
from .config import Config
from .dupes import company_key
from .filters import STAFFING_GUESSED, staffing_evidence, staffing_source
from .store import Store

LIMIT = 40  # companies listed
SAMPLES = 3  # wordings shown per company


@dataclass
class Company:
    name: str
    jobs: int = 0                 # tracked jobs under the name
    guessed: int = 0              # of them, counted as a staffing firm's on a guess
    own_board: bool = False       # some of its jobs come from a job board of its own
    why: Counter = field(default_factory=Counter)              # (rule, matched wording, lowercased) -> jobs
    sample: dict = field(default_factory=dict)                 # the same -> (a job's key, the text around it)

    def to_dict(self) -> dict:
        return {"company": self.name, "jobs": self.jobs, "guessed": self.guessed, "own_board": self.own_board,
                "why": [{"rule": rule, "wording": wording, "jobs": n, "key": self.sample[rule, wording][0],
                         "text": self.sample[rule, wording][1]} for (rule, wording), n in self.why.most_common()]}


def scan(cfg: Config, store: Store, company: str = "", include_closed: bool = True) -> list[Company]:
    """The companies with a job guessed to be a staffing firm's, the ones with the most tracked jobs first. With
    `company`, only that one (matched like staffing_firms: case, punctuation and "Inc." aside)."""
    want = company_key(company) if company else ""
    found: dict[str, Company] = {}
    for job, _ in store.iter_jobs(include_closed=include_closed):
        key = company_key(job.display_company)
        if want and key != want:
            continue
        c = found.setdefault(key, Company(job.display_company))
        c.jobs += 1
        src = sources.SOURCES.get(job.source)
        c.own_board = c.own_board or bool(src and not src.many_companies)
        if staffing_source(job, cfg.staffing_firms, cfg.not_staffing_firms) != STAFFING_GUESSED:
            continue
        rule, wording, around = staffing_evidence(job)
        c.guessed += 1
        c.why[rule, wording.lower()] += 1
        c.sample.setdefault((rule, wording.lower()), (job.key, around))
    return sorted((c for c in found.values() if c.guessed), key=lambda c: (-c.jobs, c.name.lower()))


def text(found: list[Company], limit: int = LIMIT, samples: int = SAMPLES) -> str:
    """What `jobwatch staffing-why` prints."""
    if not found:
        return "No job counts as a staffing firm's on a guess."
    jobs = sum(c.guessed for c in found)
    out = [f"{jobs:,} job{'s' * (jobs != 1)} at {len(found):,} compan{'y' if len(found) == 1 else 'ies'} "
           "counted as a staffing firm's on a guess, most tracked jobs first."]
    for c in found[:limit]:
        board = ", has its own job board" if c.own_board else ""
        out.append(f"{c.name}: {c.guessed:,} of {c.jobs:,}{board}")
        for (rule, wording), n in c.why.most_common(samples):
            key, around = c.sample[rule, wording]
            out.append(f"  {rule} \"{wording}\" ({n:,}): {around}\n    `{key}`")
    if len(found) > limit:
        out.append(f"... and {len(found) - limit:,} more companies (--limit, or --format json for all).")
    return "\n".join(out)
