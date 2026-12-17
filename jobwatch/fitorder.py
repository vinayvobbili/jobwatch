"""Which of two equally scored jobs goes first: the one place every "best fit first" order settles a tie.

The fit scorer's numbers run generous (several jobs score 100 on one day), so the score alone can't rank the top.
Jobs with the same fit are ordered by, in this order: the must-haves the score found met (more first), the posted
pay against your pay floor and target (when you've set one and the posting lists pay), the people you know there
(more first), then the newer posting; keyword relevance comes last. A job with no fit score yet has no tie to
break, so it keeps the older order: relevance, then the newer.

The score itself is never changed. watch._rank puts this key right after the fit score; Today, the digest page,
`jobwatch digest`, the MCP get_digest and the scorer's line all sort through it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .filters import pay_top

if TYPE_CHECKING:
    from .config import Config
    from .watch import Entry

UNKNOWN_AGE = 10_000  # a posting with no date sorts after every dated one
# What the pay tier says: the top of the posted range against your numbers.
UNDER, UNKNOWN, REACHES_FLOOR, REACHES_TARGET = 0, 1, 2, 3


@dataclass(frozen=True)
class Tiebreak:
    """Your pay numbers, in your own currency, and the config that says which filters judge a job's pay."""
    floor: int = 0    # pay.floor, else filters.min_salary (per job: see tier), the least you'd accept
    target: int = 0   # pay.target: the base you'd like
    cfg: Config | None = None

    @classmethod
    def of(cls, cfg: Config) -> Tiebreak:
        return cls(cfg.pay.floor, cfg.pay.target, cfg)

    def tier(self, e: Entry) -> int:
        """UNKNOWN with no pay posted or none of your numbers set (nothing to compare), else UNDER, REACHES_FLOOR
        or REACHES_TARGET by the top of the posted range. The floor is pay.floor, else the job's filters.min_salary;
        with only a target, the target is the floor."""
        filters = self.cfg.filters_for(e.job) if self.cfg else None
        floor = self.floor or (filters.min_salary if filters and filters.min_salary else 0) or self.target
        if not floor or not filters or not (got := pay_top(e.job, filters)):
            return UNKNOWN
        top = got[0]
        if top < floor:
            return UNDER
        return REACHES_TARGET if self.target and top >= self.target else REACHES_FLOOR

    def __call__(self, e: Entry) -> tuple:
        """The sort key that follows the fit score (smaller sorts first); see the module's doc."""
        age = e.job.age_days()
        age = UNKNOWN_AGE if age is None else age
        if not e.fit:
            return 0, 0, 0, -e.relevance, age
        return (-(e.fit.get("must_haves_met") or 0), -self.tier(e), -len(e.contacts), age, -e.relevance)


NO_TIEBREAK = Tiebreak()  # no pay numbers: only must-haves, people, age and relevance count
