"""Jobs whose saved posting text says more than their fields: `jobwatch text-gaps`. Read-only unless --apply.

Two gaps, each found from the text jobwatch already has (no network, no model):

  pay     the text states a pay (parse_pay) and the job has none: an alert or a list gave no pay, and the text came
          later. --apply sets it, the way `jobwatch repay KEY` does one job (a pay that is there is never changed).
  place   the job is tagged remote, and its text ties it to the company's offices (filters.remote_tied): "within
          commuting distance of any of our offices", "join our team in our Boulder or Tempe offices". Never changed:
          the card's advice says to confirm first, and the person decides.

A pay an Indeed page shows only in its header was never in the text (the extension's reader keeps it from its next
version on): no scan finds it. Reading the posting again with the extension fills it in, or `jobwatch repay KEY --text
FILE` with the page's pay line.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .filters import rejection, remote_tied
from .models import Job
from .store import Store
from .text import parse_pay

STATUSES = ("new", "shown", "queued")  # the jobs still to decide on or apply to
SHOWN = 20  # lines listed per gap in the text report


@dataclass
class Gaps:
    looked: int = 0
    pay: list[tuple[Job, str]] = field(default_factory=list)    # (job, the pay its text states)
    place: list[tuple[Job, str]] = field(default_factory=list)  # (job, the advice's note)
    applied: int = 0  # pays set (--apply)

    def to_dict(self) -> dict:
        def rows(found):
            return [{"key": j.key, "company": j.display_company, "title": j.title, "places": j.places, "found": what}
                    for j, what in found]
        return {"looked": self.looked, "pay": rows(self.pay), "place": rows(self.place), "applied": self.applied}


def _pay_words(pay: tuple[int, int, str]) -> str:
    low, high, per = pay
    span = f"${low:,}" if low == high else f"${low:,}–${high:,}"
    return span + (" a year (from an hourly wage)" if per == "hour" else " a year")


def scan(cfg, store: Store, statuses: tuple[str, ...] = STATUSES, every: bool = False, apply: bool = False) -> Gaps:
    """The pay and place gaps of the jobs in `statuses` that have posting text. Only the jobs your filters pass (and
    every queued one) unless `every`. `apply`: set each pay found (Store.read_pay)."""
    out = Gaps()
    for job, rec in store.iter_jobs(statuses):
        if not job.description.strip():
            continue
        f = cfg.filters_for(job)
        if not every and rec["status"] != "queued" and rejection(job, f):
            continue
        out.looked += 1
        if job.salary_min is None and (pay := parse_pay(job.description)):
            out.pay.append((job, _pay_words(pay)))
            if apply and store.read_pay(job.key):
                out.applied += 1
        if note := remote_tied(job, f):
            out.place.append((job, note))
    return out


def text(g: Gaps, apply: bool = False, most: int = SHOWN) -> str:
    def listed(found):
        lines = [f"  {j.display_company}: {j.title}  ({what})\n    `{j.key}`" for j, what in found[:most]]
        return lines + ([f"  ... and {len(found) - most} more (--format json lists them all)"]
                        if len(found) > most else [])
    out = [f"Looked at {g.looked:,} jobs with posting text."]
    out.append(f"Pay in the text, none on the job: {len(g.pay)}" + (f" ({g.applied} set)" if apply else ""))
    out += listed(g.pay)
    if g.pay and not apply:
        out.append("  To set them: `jobwatch text-gaps --apply` (or `jobwatch repay KEY` for one). A pay that is there "
                   "is never changed.")
    out.append(f"Tagged remote, text ties it to offices: {len(g.place)}")
    out += listed(g.place)
    if g.place:
        out.append("  Nothing to set: each card's advice now says to confirm the place first.")
    return "\n".join(out)
