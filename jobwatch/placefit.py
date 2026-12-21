"""The place rules: whether a job's places (remote, on-site, a nearby office) are ones the person can take, and
what to say when they're in doubt (filters.py re-exports these names)."""

from __future__ import annotations

import functools
import re
from typing import TYPE_CHECKING

from . import homecountry, money, otherpay
from .aifields import open_to_others, remote_states_in_text
from .arrangement import office_time
from .countries import countries_in
from .dupes import company_key, excluded_company
from .models import Job
from .text import (
    bare_remote,
    dollar_pay,
    in_us,
    is_remote,
    names_a_region,
    office_tie,
    offices_named,
    remote_abroad,
    remote_in_listed_countries,
    remote_offer,
    remote_rare,
    remote_title,
    remote_us_wide,
    state_list,
    us_states,
)

if TYPE_CHECKING:
    from .filters import Filters


@functools.cache
def _country(value: str) -> str:
    return homecountry.parse(value)


def _remote_ok(job: Job, country: str) -> bool:
    home = _country(country)
    if home not in (homecountry.US, homecountry.ANY):
        return _remote_ok_in(job, home)
    anywhere = home == homecountry.ANY
    others = [loc for loc in job.locations if not is_remote(loc)]
    remote_places = [loc for loc in job.locations if is_remote(loc)]
    # A bare "Remote" takes its country from the posting's other places: "India; Remote" is remote in India, and
    # "Remote; Remote Canada" (a board's location and its one office) in Canada.
    abroad = [loc for loc in remote_places if remote_abroad(loc)]
    here = others + [loc for loc in remote_places if abroad and in_us(loc)]
    bare_ok = not (others or abroad) or any(in_us(loc) for loc in here)
    # "Remote, ON, Canada" reads like a list with a bare "Remote" in it, but names its own country.
    bare = [loc for loc in remote_places if bare_remote(loc) and loc not in abroad]
    # "Remote - Washington D.C." is remote for people there: it counts only as a place (a wanted one or not).
    if any(anywhere or remote_us_wide(loc) or (loc in bare and bare_ok) for loc in remote_places):
        return True
    # "Remote - Canada: Select locations; Canada; US": open in each listed country, the US among them.
    if remote_in_listed_countries(job.locations):
        return True
    # The posting's own remote flag (or a title that says it: "... (remote)"), with the location saying where.
    return (bool(job.remote) or remote_title(job.listed_title)) and (anywhere or _in_the_us(job))


def _in_the_us(job: Job) -> bool:
    """A job placed in the US, by one of its places or the posting's own country; or one with no place given."""
    return not job.locations or any(in_us(loc) for loc in job.locations) or in_us(job.country or "")


def _remote_ok_in(job: Job, home: str) -> bool:
    """_remote_ok for a person in another country than the US (homecountry.parse's name for it): a remote place in
    it (or a region it's in, or worldwide) is theirs; a bare "Remote", or the board's remote flag, takes its country
    from the posting's other places, and passes unless every one of them is elsewhere (or there are none to go
    by). "Remote - US" is not theirs."""
    remote_places = [loc for loc in job.locations if is_remote(loc)]
    found = [homecountry.where(loc, home) for loc in remote_places]
    if "here" in found:
        return True
    flagged = bool(job.remote) or remote_title(job.listed_title)
    if "unknown" not in found and not (flagged and not remote_places):
        return False  # remote only elsewhere ("Remote - US"), or not remote at all
    around = [homecountry.where(loc, home) for loc in job.locations if not is_remote(loc)]
    around += [homecountry.where(job.country, home)] if job.country else []
    return "here" in around or "elsewhere" not in around


def _in_home(job: Job, f: Filters) -> bool:
    """A job placed in the person's country (_in_the_us for the US, every job for "any"); for another country, one
    with a place there or none placed elsewhere."""
    if f.country == homecountry.ANY:
        return True
    if foreign_pay(job, f):
        return False
    if f.country == homecountry.US:
        return _in_the_us(job)
    found = [homecountry.where(p, f.country) for p in [*job.locations, job.country or ""] if p]
    return "here" in found or "elsewhere" not in found


def remote_states(job: Job, fit: dict | None = None) -> list[str]:
    """The US states a remote job is open in, when it's open only in some (as codes); [] when it's open across the
    US or doesn't say. From its places ("Remote - Texas"; or, with the remote flag, a list of states alone:
    "California, USA; Nevada, USA") and its text ("Remote locations: ...", "must reside in ...").
    One place alone with the remote flag doesn't count: "New York, United States" is often the office of a
    remote job, and New York and Washington are cities too."""
    if open_to_others(job.description, fit):  # "other (US) locations will be considered": the listed ones limit nothing
        return []
    places = [loc for loc in job.locations if is_remote(loc)]
    out: list[str] = []
    if not any(remote_us_wide(loc) or bare_remote(loc) for loc in places):
        out += [s for loc in places if names_a_region(loc) for s in us_states(loc)]
        lists = [state_list(loc) for loc in job.locations if not is_remote(loc)]
        if job.remote and len(lists) >= 2 and all(lists):
            out += [s for states in lists for s in states]
    out += remote_states_in_text(job.description, fit)  # (the fit's stored reading, when it has one)
    return list(dict.fromkeys(out))


def place_rejection(job: Job, f: Filters, fit: dict | None = None) -> str | None:
    """Why the job's place isn't one of the person's ("location", "remote only in CA, NV"); None if it is.
    Says nothing of nearby_offices: rejection() lets those through."""
    if not f.locations:
        return None
    wanted = [w for w in f.locations if w.lower() != "remote"]
    remote_wanted = len(wanted) < len(f.locations)
    if any(w.lower() in loc.lower() for w in wanted for loc in job.locations):
        return None
    remote = remote_wanted and (job.remote or remote_title(job.listed_title)
                                or any(is_remote(loc) for loc in job.locations))
    states = remote_states(job, fit) if remote and f.home_state else []
    # Remote only in the home state ("Remote - Colorado") is remote for this person.
    # A remote job listed for some places that says others are considered is open across its country.
    open_ = remote and f.country == homecountry.US and _in_the_us(job) and open_to_others(job.description, fit)
    if not ((remote_wanted and (_remote_ok(job, f.remote_country) or open_)) or f.home_state in states):
        return "location"
    if states and f.home_state not in states:
        return f"remote only in {', '.join(states)}"
    if remote and f.home_state not in states:
        return foreign_pay(job, f)
    return None


_ANYWHERE = re.compile(r"anywhere|worldwide|global", re.I)


def foreign_pay(job: Job, f: Filters) -> str | None:
    """Why a job whose every location is a bare "Remote" looks to be abroad: its pay is stated only in a currency that
    isn't the person's ("pay is in INR, so it looks outside the US"). None otherwise, and for a posting that names
    their country (title, board's country or text), states pay in their currency too, or states none."""
    theirs = (job.currency or "").upper()
    if f.country == homecountry.ANY or not theirs or job.salary_min is None or not job.locations:
        return None
    if not all(is_remote(loc) and bare_remote(loc) and not _ANYWHERE.search(loc) for loc in job.locations):
        return None
    home = "united states" if f.country == homecountry.US else f.country
    countries = homecountry.members(home)
    own = {f.pay_currency} | {money.country_currency(c) for c in countries}
    if theirs in own:
        return None
    text = f"{job.listed_title}\n{job.description}"
    # A "$" with no mark is read as USD, but may be a Canadian's or an Australian's own dollar.
    if theirs == "USD" and own & money.DOLLARS and not re.search(r"\bUSD\b|\bUS\$", text):
        return None
    if f.country == homecountry.US:
        named = in_us(job.listed_title) or in_us(job.country or "")
    else:
        named = "here" in (homecountry.where(job.listed_title, home), homecountry.where(job.country or "", home))
    named = named or homecountry.CODES.get((job.country or "").strip().lower()) in countries  # Lever: "IN"
    if named or countries & set(countries_in(text)) or any(_pays_in(line, own) for line in text.splitlines()):
        return None
    return f"pay is in {theirs}, so it looks outside {homecountry.label(f.country)}"


_PAY_WORD = re.compile(r"\b(?:salary|pay|compensation|base|OTE)\b", re.I)
_US_DOLLARS = re.compile(r"\bUSD\b|(?<![A-Za-z])(?:US)?\$\s?\d{2,3}(?:,\d{3}|\s?[kK]\b)")


def _pays_in(line: str, own: set[str]) -> bool:
    """Whether a line of a posting states pay in one of these currencies."""
    if any(found and found[3] in own for found in (dollar_pay(line), otherpay.parse(line))):
        return True
    return "USD" in own and bool(_PAY_WORD.search(line) and _US_DOLLARS.search(line))


def _office_company(job: Job, f: Filters) -> str | None:
    """The name in nearby_offices the job's company goes by, when the job is in the person's country (remote_country:
    the US by default; any country for "any"): a recruiter may move a role to another office, rarely to another
    country."""
    offices = f.nearby_offices
    if job.agency:  # the firm it came through has no say in where the job is
        offices = [n for n in offices if company_key(n) != company_key(job.agency)]
    if not (name := excluded_company(job, offices)):
        return None
    return name if _in_home(job, f) else None


def office_nearby(job: Job, f: Filters) -> str | None:
    """The nearby office a job passes the place rules through (the name in nearby_offices, as written): it's
    posted elsewhere in the country, so ask the recruiter about working from that office. None for a job in your
    places, or abroad."""
    return _office_company(job, f) if place_rejection(job, f) else None


def remote_offered(job: Job, f: Filters) -> str | None:
    """The posting's words offering remote by arrangement ("unless designated remote"), for a job placed outside
    your places in your country, when remote is one of your places: it passes the place rules, and the queue
    says to ask about it. None otherwise."""
    if not any(w.lower() == "remote" for w in f.locations) or not place_rejection(job, f):
        return None
    return remote_offer(job.description) if _in_home(job, f) else None


def onsite_elsewhere(job: Job, f: Filters, fit: dict | None = None) -> str | None:
    """Why a job is a place to go to somewhere that isn't the person's ("on-site in Austin; Chicago, not Denver or
    remote"); None when it is in one of their places, says remote in words, or is a company's nearby office (see
    office_shown).
    place_rejection lets a job through on the board's remote flag alone, and queued or added jobs skip it: this
    is the second look the advice takes. The flag over one place is taken as remote from there (often the office
    of a remote job); over two or more places, or with a posting that asks for office time, it's not. `fit`: the job's
    fit score, whose reading of the posting says whether it asks for office time (see arrangement.py)."""
    if not (there := _elsewhere(job, f, fit)) or _office_company(job, f):
        return None  # a nearby office: office_shown says so, as a reason to ask
    places, home = there
    offered = remote_offer(job.description) and any(w.lower() == "remote" for w in f.locations)
    if offered and not remote_rare(job.description):
        return None  # remote by arrangement: the queue says to ask
    if offered:  # remote for exceptional candidates only: on-site, said plainly beside the offer
        return f"on-site in {places}, not {home} or remote; remote is only considered for exceptional candidates"
    if _flagged(job, fit):  # the card's own chip says (Remote): don't say on-site beside it
        return f"marked remote by its board, but listed in {places}, not {home}"
    return f"on-site in {places}, not {home}{' or remote' if len(f.locations) > len(_wanted(f)) else ''}"


def remote_tied(job: Job, f: Filters) -> str | None:
    """For a job tagged remote (its place says so, or its board's flag) whose text ties it to the company's offices
    ("within commuting distance of any of our offices", "join our team in our Boulder or Tempe offices"): a short
    note to confirm your place works ("tagged remote, but its text ties it to offices in Boulder or Tempe: confirm
    Denver works first"). None for any other job, when the text names one of your places (one of its offices may be
    yours), or when remote isn't one of your places (the place rules judge it then)."""
    wanted = _wanted(f)
    if not any(w.lower() == "remote" for w in f.locations) or not job.description:
        return None
    if not (job.remote or any(is_remote(loc) for loc in job.locations) or remote_title(job.listed_title)):
        return None
    if not (tie := office_tie(job.description)):
        return None
    if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", job.description, re.I) for w in wanted):
        return None
    where = offices_named(job.description)
    home = wanted[0] if wanted else "your area"
    said = f"offices in {where}" if where else f"its offices (\"{tie}\")"
    return f"tagged remote, but its text ties it to {said}: confirm {home} works first"


def office_shown(job: Job, f: Filters, fit: dict | None = None) -> str | None:
    """For a job that passes the place rules only because its company is in nearby_offices, yet is on-site somewhere
    else: a short note on why it shows ("Initech has an office near Denver; role is on-site Austin, TX: ask if the
    Denver office is an option"). None for any other job."""
    if not (name := _office_company(job, f)) or not (there := _elsewhere(job, f, fit)):
        return None
    places, home = there
    how = f"marked remote by its board, but listed in {places}" if _flagged(job, fit) else f"role is on-site {places}"
    return f"{name} has an office near {home}; {how}: ask if the {home} office is an option"


def office_city(job: Job, f: Filters, fit: dict | None = None) -> str | None:
    """The place office_shown calls home ("Denver"), as the location filter writes it: the city its note can link to.
    None when there is no note, or it says "your area" for want of a place."""
    return _wanted(f)[0] if office_shown(job, f, fit) and _wanted(f) else None


def _wanted(f: Filters) -> list[str]:
    return [w for w in f.locations if w.lower() != "remote"]


def _flagged(job: Job, fit: dict | None = None) -> bool:
    """Whether the board's remote flag is what makes the card say "(Remote)" (job.places) for the job's places, and
    the posting's own text asks for no office time: the one case where "on-site" would sit beside a Remote chip."""
    return bool(job.remote) and not office_time(job.description, fit)


def _elsewhere(job: Job, f: Filters, fit: dict | None = None) -> tuple[str, str] | None:
    """(the job's places, as a short list; the person's first place) for a job to go to somewhere that isn't the
    person's and says nothing of remote; None otherwise. The shared first look of onsite_elsewhere and office_shown."""
    if not f.locations or not job.locations:
        return None
    wanted = _wanted(f)
    if any(w.lower() in loc.lower() for w in wanted for loc in job.locations):
        return None
    if any(is_remote(loc) for loc in job.locations) or remote_title(job.listed_title):
        return None  # remote in words: place_rejection says where, and for whom
    # The board's remote flag (the card's chips say "(Remote)" for it) over one place is remote from there (often the
    # office of a remote job), and over several it is when one of them is the whole US ("United States; Canada"). With
    # office time in the text, or several places none of them the whole US, it isn't taken for remote.
    if job.remote and not office_time(job.description, fit) and \
            (len(job.locations) < 2 or any(in_us(loc) and not names_a_region(loc) for loc in job.locations)):
        return None
    places ="; ".join(job.locations[:3]) + (f" and {len(job.locations) - 3} more" if len(job.locations) > 3 else "")
    return places, wanted[0] if wanted else "your area"


