"""A job posting, normalized across applicant-tracking systems."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from . import payplace
from .text import RATE_UNITS, is_remote, pay_label, repaired_top, sane_pay, spans_markets

TENANT_NAMED = ("workday", "eightfold", "oracle", "taleo")


def readable_name(slug: str) -> str:
    """A board's name ("initech", "initech-labs") with capitals. Anything else is left as it is: a name that has a
    capital or a space already, or that is a domain or a path."""
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*", slug):
        return slug
    return " ".join(word[:1].upper() + word[1:] for word in re.split(r"[-_]", slug))


def shown_company(source: str, company: str, company_name: str = "") -> str:
    """A job's company as shown: the name the board or you gave, else the board's name made readable
    ("initech-labs" reads "Initech Labs")."""
    if company_name:
        # boards that are only searched name their jobs by the tenant, itself a board name
        slug = company.partition(".")[0].partition("/")[0]
        return readable_name(slug) if source in TENANT_NAMED and company_name == slug else company_name
    return readable_name(company)


@dataclass
class Job:
    source: str                 # greenhouse | lever | ashby | workday | eightfold | ... | hn
    company: str                # the company's board name on that system, e.g. "globex"
    id: str                     # the posting's id on that system
    title: str
    url: str
    company_name: str = ""
    locations: list[str] = field(default_factory=list)
    remote: bool | None = None  # the posting's own remote flag, when it has one
    department: str = ""
    salary_min: int | None = None
    salary_max: int | None = None   # salary_min 0 with a max: the posting gave only its top
    currency: str = ""
    # The rate the posting gave when salary_min/max are the year it comes to: "hour" for "$40 - $80 per hour"
    # (also day, week, month). "" when the posting states a yearly pay.
    pay_per: str = ""
    posted: datetime | None = None
    description: str = ""
    # When the board's hosted job pages are offline (see sources.Hosted): a line to show with the job, saying so
    # and where to apply instead; and the board's own link for the posting, when `url` became the company's
    # careers site (or, for an HN post, its link on HN when `url` is the company's own job page).
    link_note: str = ""
    posting_url: str = ""
    # An HN post's links to boards jobwatch can read ("greenhouse:acme"): ones to suggest watching. Not read.
    boards: list[str] = field(default_factory=list)
    # The staffing firm a job was found through, once its end client is named (`jobwatch client KEY NAME`): company_name
    # is then the client's, and this is the firm's. "" for every other job.
    agency: str = ""
    # The posting's title, kept when the person set their own (`jobwatch mark KEY --title`: a candidacy moved to
    # another role during the process): `title` is then theirs, everywhere it shows, and every later write of the
    # posting keeps it (Store.sync, keep, update). "" for every other job.
    posted_title: str = ""
    # The posting's own country, when the board gives it apart from the places ("United States of America" beside an
    # office named only "HEADQUARTERS 42"): the place filter counts it. "": read, and none given. None: not read.
    country: str | None = None
    # The posted pay, or the posted date, is only what a job site showed beside the posting (see pagecard.py): the
    # date worked out from "2 weeks ago", so shown as "about". The company's own board, read later, replaces either.
    pay_from_card: bool = False
    posted_approx: bool = False
    # How a pay read from the posting's words was read: "model" (the fit scorer's reading, modelpay.py), "text" (the
    # pattern, text.dollar_pay); "" for a board's own pay field, a job site's card or one set by hand. A model's read
    # is kept, with a hash of the text it read (pay_text) and whether it said the range spans markets (pay_markets),
    # until the text changes: a later pattern read never replaces it.
    pay_read: str = ""
    pay_text: str = ""
    pay_markets: bool = False

    @property
    def key(self) -> str:
        return f"{self.source}:{self.company}:{self.id}"

    @property
    def listed_title(self) -> str:
        """What the posting calls the job, whatever title the person gave it: what filters judge, and what a board
        lists it as."""
        return self.posted_title or self.title

    @property
    def posted_as(self) -> str:
        """The posting's title when it isn't the one shown, else ""."""
        return self.posted_title if self.posted_title != self.title else ""

    @property
    def titles(self) -> tuple[str, ...]:
        """Every title the job goes by, the one shown first: what another listing or an email may call it."""
        return (self.title, self.posted_as) if self.posted_as else (self.title,)

    def retitle(self, own: str) -> None:
        """Show `own`, the person's title, keeping the posting's in posted_title; "" shows the posting's again."""
        listed = self.listed_title
        self.title, self.posted_title = (own, listed) if own else (listed, "")

    @property
    def display_company(self) -> str:
        """The company's name as shown (see shown_company)."""
        return shown_company(self.source, self.company, self.company_name)

    @property
    def places(self) -> list[str]:
        """The locations to show, each marked "(Remote)" when only the board's remote flag says so: an Ashby job
        listed in "San Francisco" and marked Remote is remote from that place, not "San Francisco or remote"."""
        if self.remote and not any(is_remote(loc) for loc in self.locations):
            return [f"{loc} (Remote)" for loc in self.locations] or ["Remote"]
        return list(self.locations)

    @property
    def where(self) -> list[str]:
        """How the job can be worked, for narrowing a list: "remote", "onsite" (a place to go to, hybrid
        included), or both when it lists a city and a remote option. Empty when no location is given."""
        places = self.places
        kinds = [("remote", any(is_remote(p) for p in places)), ("onsite", any(not is_remote(p) for p in places))]
        return [k for k, has in kinds if has]

    def set_pay(self, low: int, high: int | None, currency: str = "", per: str = "", read: str = "") -> None:
        """Keep a posted pay: the year's range, and the rate it was worked out from when it wasn't yearly. Every
        board's pay passes here, so an implausible one never shows (see sane_pay): a minimum under the floor is
        kept as 0, "only the top is known" (pay() reads "up to $415K"), and a range wholly under it is no pay.
        `read`: "text" when the pattern read it from the posting's words (see pay_read; modelpay.py sets "model")."""
        kept = sane_pay(low, high)
        self.salary_min, self.salary_max = kept if kept else (None, None)
        self.currency = currency or self.currency
        self.pay_per = per if kept and per in RATE_UNITS else ""
        self.pay_from_card = False
        self.pay_read, self.pay_text, self.pay_markets = (read if kept else ""), "", False

    @property
    def is_rate(self) -> bool:
        """True when the pay is a rate (an hourly contract wage) turned into a year's: not a salary."""
        return self.salary_min is not None and self.pay_per in RATE_UNITS

    def pay(self) -> str:
        """The posted pay as shown everywhere: "$150K–$196K", or for a rate "$40–$80/hr, about $83K–$166K a year"."""
        if self.salary_min is None:
            return ""
        high = self.salary_max or self.salary_min
        label = pay_label(self.salary_min, high, self.pay_per, self.currency)
        if place := payplace.elsewhere(self.description, self.salary_min, high, self.locations):
            return f"{label} ({place} range)"
        # a range from the lowest-paid market to the highest: the top is not the offer where the person lives
        markets = self.pay_markets or spans_markets(self.description, self.salary_min, high)
        return f"{label} (lowest to highest market)" if markets else label

    def age_days(self, now: datetime | None = None) -> int | None:
        if not self.posted:
            return None
        now = now or datetime.now(UTC)
        return max(0, (now - self.posted).days)

    def least_age_days(self, first_seen: str | None, now: datetime | None = None) -> int | None:
        """The youngest the posting can be, in days: its age, or for one with no posting date the days since
        jobwatch first saw it (`first_seen`, the record's): it can't have been posted after that. None when
        neither is known. What "posted within" goes by; it is not a posting date, and is never shown as one."""
        if self.posted or not first_seen:
            return self.age_days(now)
        now = now or datetime.now(UTC)
        return max(0, (now - datetime.fromisoformat(first_seen)).days)

    def to_text(self) -> str:
        """The posting as one document: what a scorer (or a person tailoring a resume) reads."""
        head = [f"# {self.title}", f"Company: {self.display_company}"]
        if self.posted_as:
            head.append(f"Posted as: {self.posted_as}")
        if self.places:
            head.append(f"Location: {'; '.join(self.places)}")
        if self.pay():
            head.append(f"Pay: {self.pay()}")
        if self.url:
            head.append(f"URL: {self.url}")
        return "\n".join(head) + "\n\n" + self.description.strip() + "\n"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["posted"] = self.posted.isoformat() if self.posted else None
        d["key"] = self.key
        if not self.posted_title:
            del d["posted_title"]  # only a job the person retitled carries it
        if self.country is None:
            del d["country"]
        for mark in ("pay_from_card", "posted_approx", "pay_read", "pay_text", "pay_markets"):
            if not d[mark]:
                del d[mark]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> Job:
        d = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        if d.get("posted"):
            d["posted"] = datetime.fromisoformat(d["posted"])
        if d.get("salary_max"):
            d["salary_max"] = repaired_top(d.get("salary_min"), d["salary_max"], d.get("currency") or "")
        return cls(**d)
