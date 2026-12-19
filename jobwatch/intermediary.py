"""A posting put up by a hiring intermediary, not by the employer: "Globex is collaborating with Initech to connect
them with ... professionals for this role".

The job's company is then the employer (what its card, the notes about the company, the places and the duplicate
checks go by) and the poster is kept as Job.agency, so it reads "via Globex" and counts as a staffing firm
(agencyfirm.py), as a client named by hand does (client.py, whose `client KEY --clear` undoes this too).

The fit scorer's reading of the posting (aireading.py) judges it; until a job has one, the opening sentence's usual
wording does. Only for jobs added by hand or from an alert: a board names its job's company on every check.
"""

from __future__ import annotations

import re

from . import aireading
from .contacts import company_key
from .models import Job

# The posting's first sentence, naming who posts it and who they hire for. Anchored at the start: a sentence further
# down ("we are partnering with Initech to ...") is about the work, not about whose job this is.
_OPENING = re.compile(
    r"\A\W{0,4}(?:about (?:the|this) (?:job|role)\W+)?(?P<firm>[^\n]{2,60}?) (?:is|has) "
    r"(?:collaborating|partnering|partnered) with (?P<employer>[^\n]{2,80}?) to "
    r"(?:connect them with|help (?:them )?(?:find|hire|source)|find and hire)\b", re.I)
_UNNAMED = re.compile(r"(?:an?|the|one|our|leading|top)\s", re.I)  # "a leading bank": no employer to go by
CLEARED = "client cleared"  # client.py's note: the person put the poster back, so it isn't named again


def opening(text: str) -> re.Match | None:
    """The posting's opening sentence, when it says the poster hires for someone else (named or not)."""
    return _OPENING.match(text or "")


def stated(job: Job) -> str:
    """The employer the opening sentence names, when it is the job's own poster speaking; "" otherwise."""
    m = opening(job.description)
    if not m or company_key(m["firm"]) != company_key(job.agency or job.display_company):
        return ""
    name = m["employer"].strip(" ,")
    return "" if _UNNAMED.match(name) or not (name[:1].isupper() or name[:1].isdigit()) else name


def name_employer(job: Job, fit: dict | None = None) -> bool:
    """Make the employer the job's company and keep the poster as its agency; True when the job changed. A client
    already named stays, unless the opening sentence's wording named it and the model's reading says otherwise."""
    if job.source != "manual":
        return False
    claims = aireading.asks(fit, "employer")
    wording = stated(job)
    employer = claims[0].get("name", "") if len(claims) == 1 else wording
    if job.agency and not (claims and job.display_company == wording):
        return False
    firm = job.agency or job.display_company
    if not employer or company_key(employer) in (company_key(firm), company_key(job.display_company)):
        return False
    job.company_name, job.agency = employer, firm
    return True


def note(job: Job) -> str:
    """The line kept on a job whose employer was named from its posting."""
    return f"client named: {job.display_company}, found through {job.agency} (the posting says so)"
