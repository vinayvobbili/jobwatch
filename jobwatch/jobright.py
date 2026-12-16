"""Jobright job-alert emails (noreply@jobright.ai): what one job's card says.

Both kinds of email, the Instant Alert ("<Company> just posted a 88% match <Title> role 53 minutes ago": three jobs,
then "More Great Matches Posted in the Last 24 Hours": three more) and the digests ("Your job matches for ...",
"Latest ... jobs you might like", "<Company> is hiring for ... like you": up to ten), show each job as one card in
the same shape, each card inside a link to the job's page on jobright.ai (jobs/info/<id>), tracking in its query:

    <Company>
    <Industry> · <Stage>
    88%                                  (how well it matches the reader's Jobright profile)
    <Title>
    $140K/yr - $180K/yr               (only when listed; "CA$..." for another currency)
    Remote  or  Boulder, CO              (each chip on its own line)
    4+ referrals                         (only when there are people to ask)
    53 minutes ago · Be an early applicant
    APPLY NOW

The match, the referral count and the industry are Jobright's own and aren't kept: jobwatch scores the job itself.
alerts.py turns what's read here into an Alert."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

HOST = "jobright.ai"
_INFO = re.compile(r"/jobs/info/([0-9a-f]{12,})/?$", re.I)
_MATCH = re.compile(r"\d{1,3}\s?%")
_APPLY = re.compile(r"^apply now$", re.I)
_REFERRALS = re.compile(r"\d+\+?\s+referrals?$", re.I)
_USD = re.compile(r"\$\s?\d")
_AGE = re.compile(r"\bago\b|just now|today", re.I)
_HOW = re.compile(r"(?:in[ -]office|remote|hybrid|on-?site)$", re.I)
_PLACE = re.compile(r",\s*[A-Z]{2}\b|\bunited states\b|\busa\b", re.I)
_PREFIX = "Check out this job at "  # Jobright's own words on some titles: "Check out this job at Acme, Staff Engineer"


def job_path(url: str) -> str | None:
    """The job's page on Jobright without the tracking ("https://jobright.ai/jobs/info/<id>"); None for any other
    link of Jobright's (its recommendations page, preferences, the app)."""
    p = urlparse(url)
    host = p.netloc.lower().removeprefix("www.")
    if host != HOST or not (m := _INFO.search(p.path)):
        return None
    return f"https://{HOST}/jobs/info/{m.group(1).lower()}"


@dataclass
class Fields:
    company: str
    title: str
    place: str = ""
    pay: str = ""


def _title(text: str, company: str) -> str:
    if not text.startswith(_PREFIX):
        return text
    rest = text[len(_PREFIX):]
    if rest.lower().startswith(company.lower() + ","):
        return rest[len(company) + 1:].strip()
    return rest.partition(",")[2].strip() or text  # the company's own name may hold a comma: then the title is kept


def fields(lines: list[str]) -> Fields | None:
    """The job a card's lines tell, or None when they aren't in the shape above (no company, match or title)."""
    at = next((i for i, x in enumerate(lines) if _MATCH.fullmatch(x)), None)
    if not at or at + 1 >= len(lines):
        return None
    company = lines[at - 2] if at >= 2 else lines[0]
    after = lines[at + 1:]
    title = _title(after[0], company)
    end = next((i for i, x in enumerate(after) if _APPLY.match(x)), len(after))
    chips = []
    for x in after[1:end]:
        if _AGE.search(x):
            break  # the age line closes the chips
        if not _REFERRALS.fullmatch(x):
            chips.append(x)
    pay = next((x for x in chips if _USD.match(x)), "")  # "CA$128K/yr" is another currency: no pay
    how = next((x for x in chips if _HOW.fullmatch(x)), "")
    place = next((x for x in chips if x != how and _PLACE.search(x) and not _USD.search(x)), "")
    if how.lower() == "remote":
        place = f"Remote - {place}" if place else "Remote"
    elif how.lower() == "hybrid" and place:
        place = f"{place} (Hybrid)"
    return Fields(company, title, place, pay.replace("/yr", "")) if company and title else None
