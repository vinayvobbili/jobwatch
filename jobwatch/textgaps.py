"""Jobs whose saved posting text says more than their fields: `jobwatch text-gaps`. Read-only unless --apply.

Three gaps, each found from what jobwatch already has (no network, no model):

  pay     the text states a pay (parse_pay) and the job has none: an alert or a list gave no pay, and the text came
          later; or the fit scorer's stored reading gives a pay the job hasn't kept (modelpay.py: it replaces a
          pattern's read, never a board's field or one set by hand). --apply sets it, the way `jobwatch repay KEY`
          does one job. No model call: only scores already made are read.
  place   the job is tagged remote, and its text ties it to the company's offices (filters.remote_tied): "within
          commuting distance of any of our offices", "join our team in our Boulder or Tempe offices". Never changed:
          the card's advice says to confirm first, and the person decides.
  alert   a LinkedIn alert named the job, it is tagged remote and names a city, and neither its places, its title nor
          its text says remote: only the alert's search did. Never changed here: `jobwatch place --alert-tags` corrects
          them (setplace.py), `jobwatch place KEY --onsite` one of them.

A pay an Indeed page shows only in its header was never in the text (the extension's reader keeps it from its next
version on): no scan finds it. Reading the posting again with the extension fills it in, or `jobwatch repay KEY --text
FILE` with the page's pay line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import aifields, modelpay, origin
from .filters import rejection, remote_tied
from .models import Job
from .store import MANUAL, Store
from .text import cities, is_remote, remote_title

STATUSES = ("new", "shown", "queued")  # the jobs still to decide on or apply to
SHOWN = 20  # lines listed per gap in the text report
# Words in a posting's text that offer or speak of remote work ("anywhere" alone is anything at all).
_TEXT_REMOTE = re.compile(r"\bremote(?:ly)?\b|work(?:ing)?[\s-]+(?:from|at)[\s-]+home|telecommut", re.I)


@dataclass
class Gaps:
    looked: int = 0
    pay: list[tuple[Job, str]] = field(default_factory=list)    # (job, the pay its text states)
    place: list[tuple[Job, str]] = field(default_factory=list)  # (job, the advice's note)
    alert: list[tuple[Job, str]] = field(default_factory=list)  # (job, the places it names): remote on a search's word
    applied: int = 0  # pays set (--apply)

    def to_dict(self) -> dict:
        def rows(found):
            return [{"key": j.key, "company": j.display_company, "title": j.title, "places": j.places, "found": what}
                    for j, what in found]
        return {"looked": self.looked, "pay": rows(self.pay), "place": rows(self.place), "alert": rows(self.alert),
                "applied": self.applied}


def _pay_words(pay: tuple[int, int, str]) -> str:
    low, high, per = pay
    span = f"${low:,}" if low == high else f"${low:,}–${high:,}"
    return span + (" a year (from an hourly wage)" if per == "hour" else " a year")


def scan(cfg, store: Store, statuses: tuple[str, ...] = STATUSES, every: bool = False, apply: bool = False) -> Gaps:
    """The gaps of the jobs in `statuses` that have posting text. Only the jobs your filters pass (and
    every queued one) unless `every`. `apply`: set each pay found (Store.read_pay)."""
    out = Gaps()
    for job, rec in store.iter_jobs(statuses):
        if not job.description.strip():
            continue
        f = cfg.filters_for(job)
        if not every and rec["status"] != "queued" and rejection(job, f, first_seen=rec.get("first_seen")):
            continue
        out.looked += 1
        fit = store.reading_of(job.key)
        if (job.salary_min is None or modelpay.would_keep(job, fit)) and \
                (pay := aifields.parse_pay(job.description, fit)):
            out.pay.append((job, _pay_words(pay)))
        if note := remote_tied(job, f):
            out.place.append((job, note))
        if only_an_alert_says_remote(job, rec):
            out.alert.append((job, "; ".join(job.locations)))
    if apply:
        # Written only after the read above ends: a write made while iter_jobs' cursor is open holds a read snapshot,
        # and once the page (or anything else) commits, SQLite refuses the upgrade at once ("database is locked",
        # whatever the busy timeout) instead of waiting.
        out.applied = sum(1 for job, _ in out.pay if store.read_pay(job.key))
    return out


def only_an_alert_says_remote(job: Job, rec: dict) -> bool:
    """A job a LinkedIn alert named (first, or after it came another way), tagged remote and naming a city, with
    nothing of its own saying remote: the alert's search is all there is for the tag."""
    return bool(job.source == MANUAL and job.remote and cities(job.locations)
                and any(e["via"] == "linkedin-alert" for e in origin.sightings(job, rec))
                and not any(is_remote(p) for p in job.locations) and not remote_title(job.listed_title)
                and not _TEXT_REMOTE.search(job.description))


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
    out.append(f"Tagged remote on a LinkedIn alert's word alone, a city named: {len(g.alert)}")
    out += listed(g.alert)
    if g.alert:
        out.append("  To correct them: `jobwatch place --alert-tags` lists what it would set, `--apply` does it.")
    return "\n".join(out)
