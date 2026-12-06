"""Extra worlds for the plugin eval's held-back cases: the seeded world with a different offer (or two) in it.

The held-back cases were written before the compare-offers tuning began and are run only once the tuning is done,
to check that a change generalises. Made-up companies and round pay figures only.
"""

from __future__ import annotations

from datetime import date, timedelta

HELD = ("held-1", "held-2", "held-3", "held-4", "held-5")


def _offer(store, company: str, title: str, applied_days: int = 20, **fields):
    job = store.add(company, title, f"https://jobs.example.com/{company.lower().replace(' ', '')}/o1", "offer",
                    applied=(date.today() - timedelta(days=applied_days)).isoformat(), follow_up="+4",
                    next_step=fields.pop("next_step", "Decide on the offer"))
    health = fields.pop("health", None)
    store.set_comp(job.key, **fields)
    if health:
        store.set_health(company, **health)
    return job


def _withdraw_vandelay(store) -> None:
    for job, rec in store.jobs(include_closed=True):
        if job.display_company == "Vandelay Industries" and rec["status"] == "offer":
            store.set_status([job.key], "withdrawn")


def apply_held(world: str, store) -> None:
    """Change the seeded world's records for one held-back case."""
    if world == "held-1":  # a rich package, no sign-on, a public company
        _withdraw_vandelay(store)
        _offer(store, "Hooli", "Principal Engineer", base="230K", bonus="15% target", equity="120K RSUs over 4 years",
               offered="230K", role="product", career_note="Developer platform",
               health={"kind": "tech", "listing": "public", "headcount": "growing", "layoffs": "none",
                       "rating": "4.0 Glassdoor", "sources": "https://example.com/hooli"})
    elif world == "held-2":  # base only: nothing else about the pay is recorded
        _withdraw_vandelay(store)
        _offer(store, "Wonka", "Senior Backend Engineer", base="175K", offered="175K")
    elif world == "held-3":  # two offers at once
        _offer(store, "Stark Industries", "Staff Engineer", base="190K", bonus="12% target", signon="30K",
               offered="190K", role="product", career_note="Robotics software",
               health={"kind": "enterprise", "listing": "public", "headcount": "shrinking", "layoffs": "10% in 2026",
                       "sources": "https://example.com/stark"})
    elif world == "held-4":  # the note says a day; the person asked for more and was offered less
        _withdraw_vandelay(store)
        _offer(store, "Pied Piper", "Senior Platform Engineer", base="210K", bonus="10% target",
               equity="80K RSUs over 4 years", asked="230K", offered="210K", role="product",
               note="Recruiter said to answer by 12/12", next_step="Reply to the recruiter",
               health={"kind": "tech", "listing": "private", "stage": "Series B, $50M, 2025", "headcount": "growing",
                       "rating": "3.7 Glassdoor", "sources": "https://example.com/piedpiper"})
    elif world == "held-5":  # an offer with no pay recorded at all
        _withdraw_vandelay(store)
        _offer(store, "Cyberdyne", "AI Engineer", applied_days=15)
    else:
        raise ValueError(f"no such held-back world: {world}")
