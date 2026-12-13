"""Which jobs are worth a look: title, place, pay and age rules, plus keyword relevance."""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field

from . import homecountry, money, otherpay, returnship, sources, titlematch, travel
from .countries import countries_in
from .dupes import companies, company_key
from .models import Job
from .text import (
    bare_remote,
    dollar_pay,
    in_us,
    is_remote,
    names_a_region,
    office_tie,
    office_time,
    offices_named,
    remote_abroad,
    remote_in_listed_countries,
    remote_offer,
    remote_states_in_text,
    remote_title,
    remote_us_wide,
    state_code,
    state_list,
    us_states,
)

_TEXT_LISTS =("exclude_companies", "locations", "nearby_offices", "known_offices")


def _unbool(d: dict) -> dict:
    """The filters with the words YAML misread put back. An unquoted NO (Norway) or ON (Ontario) in locations or
    remote_country reads as false or true, so a boolean there is that code; a boolean in another text setting is
    refused by name, with the fix (quotes), rather than turned into "True"."""
    d = dict(d)
    for key in _TEXT_LISTS:
        items = d.get(key)
        if not isinstance(items, list):
            continue
        for x in items:
            if isinstance(x, bool) and key != "locations":
                raise ValueError(f"filters.{key} holds text, got {x!r}{_QUOTE_HINT}")
        d[key] = [("ON" if x else "NO") if isinstance(x, bool) else x for x in items]
    if d.get("remote_country") is False:
        d["remote_country"] = "NO"
    for key in ("remote_country", "home_state"):
        if isinstance(d.get(key), bool):
            raise ValueError(f"filters.{key} is text, got {d[key]!r}{_QUOTE_HINT}")
    return d


_QUOTE_HINT = ' (YAML reads an unquoted yes, no, on or off as true or false: write it in quotes, like "no")'


@dataclass
class Filters:
    # The title must match one (none: any title): plain words in any order, or a regex or "quoted phrase" as
    # written (titlematch.py).
    titles: list[str] = field(default_factory=list)
    exclude_titles: list[str] = field(default_factory=list)  # regexes; a match rejects the job
    # Regexes on the posting's text (title and description); a match rejects the job: kinds of work you never
    # want ("penetration test\w*|red team"). Only text that's there can exclude: a job listed but not read in
    # full has an empty description, so it passes (its title still counts).
    exclude_text: list[str] = field(default_factory=list)
    # Companies whose jobs you never want ("Initech"), by name: case, punctuation and "Inc." aside. Not
    # patterns: Today's Companies list hides one in a click.
    exclude_companies: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)       # "remote", or text to find in a location (none: anywhere)
    # Where a remote job must be open: "US", "any", or another country or region by name or code ("Canada", "UK",
    # "IN", "EU"): see homecountry.py.
    remote_country: str = "US"
    # The US state the person lives in ("CO" or "Colorado"): a remote job open only in some states is left
    # out unless it's one of them. Empty: any US remote job passes.
    home_state: str = ""
    # Companies with an office in your places ("Initech"), by name like exclude_companies: their jobs pass the
    # place rules wherever they're posted, with a warning to ask the recruiter about working from that office.
    # `jobwatch offices` finds them from the jobs seen in your places.
    nearby_offices: list[str] = field(default_factory=list)
    # The ones you know have a tech office near you (jobwatch sees only some of a company's postings): `offices`
    # doesn't doubt them for having no tech job seen there. `jobwatch offices --known NAME`.
    known_offices: list[str] = field(default_factory=list)
    min_salary: int | None = None                           # a listed range must reach this; unlisted pay passes
    require_salary: bool = False                             # reject jobs that don't list pay
    # The currency min_salary is in ("EUR"); empty: remote_country's own (CAD for Canada), USD for the US or any.
    currency: str = ""
    # Your own exchange rates, used instead of the bundled ones: what one unit of a currency is worth in yours
    # ({"EUR": 1.6} with CAD as yours). See money.py.
    fx_rates: dict[str, float] = field(default_factory=dict)
    # Hide jobs posted longer ago than this, among the ones jobwatch can't tell are still up (added by hand, from an
    # alert's link, HN posts): a job on a company's board is open while it shows (kept_open).
    max_age_days: int | None = None
    # Hide jobs whose fit score is below this (0-100; 0: off). Jobs not scored yet still show.
    min_fit: int = 0
    # The most travel you'll accept, in percent (None: off); see travel.py for what above it does.
    max_travel: int | None = None
    exclude_departments: list[str] = field(default_factory=list)  # regexes
    # regex -> why it matters, found in a posting's text: a warning on queued jobs, not a filter (boilerplate
    # can say "clearance" too). e.g. {"active (?:TS|top secret)": "clearance", "on-?site 5 days": "on-site"}
    flags: dict[str, str] = field(default_factory=dict)
    # pattern -> a name for it, shown on its card in Settings ("Senior security titles"): for a rule too intricate to
    # read as words (plainrules.py). Names only: matching never reads them.
    labels: dict[str, str] = field(default_factory=dict)
    # company -> a note shown as a warning on its jobs, by name like exclude_companies:
    # {"Initech": "downgraded 11/1: no new applications or referral asks"}
    company_notes: dict[str, str] = field(default_factory=dict)
    # The companies you marked as staffing firms (the watchlist's own staffing_firms list, copied here by config.load
    # so every filter set knows them), by name like exclude_companies. Never a filter: see staffing_source.
    staffing_firms: list[str] = field(default_factory=list)
    # The ones you said are not (not_staffing_firms, copied the same way): the guess is off for them.
    not_staffing_firms: list[str] = field(default_factory=list)
    # Coming back after a career break (goals.returning, copied the same way): a return-to-work program passes the
    # title rules, whatever its title (see returnship.py).
    returning: bool = False

    @classmethod
    def from_dict(cls, d: dict | None) -> Filters:
        d = d or {}
        for own in ("staffing_firms", "not_staffing_firms"):
            if own in d:
                raise ValueError(f"{own} is a setting of its own, not one of filters: put it at the top of the "
                                 "watchlist, beside filters")
        if "returning" in d:
            raise ValueError("returning is one of goals (goals: {returning: true}), not one of filters")
        unknown = set(d) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(f"unknown filter setting(s): {', '.join(sorted(unknown))}")
        d = _unbool(d)
        if not isinstance(d.get("flags") or {}, dict):
            raise ValueError("filters.flags maps a pattern to why it matters, e.g. {'TS/SCI': clearance}")
        if not isinstance(d.get("labels") or {}, dict):
            raise ValueError("filters.labels maps a pattern to a name for it, e.g. {'^(?!.*sales).*engineer': "
                             "'engineers, not sales'}")
        if not isinstance(d.get("company_notes") or {}, dict):
            raise ValueError("filters.company_notes maps a company to a note, e.g. {'Initech': 'no referral asks'}")
        # A pattern that doesn't compile ("c++") is refused when saved, rather than breaking every digest later.
        for key in ("titles", "exclude_titles", "exclude_text", "exclude_departments", "flags"):
            for p in d.get(key) or []:
                try:
                    re.compile(p)
                except (re.error, TypeError) as e:
                    hint = _QUOTE_HINT if isinstance(p, bool) else ""
                    raise ValueError(f"filters.{key}: {p!r} isn't a valid pattern: {e}{hint}") from None
        return cls(**d)

    def __post_init__(self):
        if self.home_state:  # kept as its code: "Colorado" -> "CO"
            code = state_code(str(self.home_state))
            if not code:
                raise ValueError(f"filters.home_state: {self.home_state!r} isn't a US state "
                                 "(e.g. CO or Colorado)")
            self.home_state = code
        homecountry.parse(self.remote_country)  # refused here when it names no country
        if self.currency:
            if not money.is_code(self.currency):
                raise ValueError(f"filters.currency: {self.currency!r} isn't a currency code (e.g. EUR, GBP, INR)")
            self.currency = self.currency.strip().upper()
        if not isinstance(self.fx_rates or {}, dict):
            raise ValueError("filters.fx_rates maps a currency to what one of it is worth in yours, e.g. {EUR: 1.6}")
        rates = {}
        for code, rate in (self.fx_rates or {}).items():
            if not money.is_code(code) or isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate <= 0:
                raise ValueError(f"filters.fx_rates: {code!r}: {rate!r} isn't a currency code and a rate above 0 "
                                 "(e.g. EUR: 1.6)")
            rates[code.strip().upper()] = float(rate)
        self.fx_rates = rates
        try:
            fit = int(self.min_fit or 0)
        except (TypeError, ValueError):
            fit = -1
        if not 0 <= fit <= 100:
            raise ValueError(f"filters.min_fit: {self.min_fit!r} isn't a fit score from 0 to 100")
        self.min_fit = fit
        self.max_travel = travel.limit(self.max_travel)
        self.max_age_days = age_limit(self.max_age_days)

    @property
    def country(self) -> str:
        """remote_country as the place rules read it: "US", "any", or a country's name ("canada"): homecountry.parse."""
        return _country(self.remote_country)

    @property
    def pay_currency(self) -> str:
        """The currency min_salary is in: `currency`, else the country's own, else USD."""
        return self.currency or money.country_currency(self.country)


MAX_AGE_LIMIT = 365


def age_limit(value) -> int | None:
    """filters.max_age_days as written: a whole number of days from 1 to 365, or None (blank or off: no limit)."""
    if value is None or value is False or str(value).strip().lower() in ("", "off"):
        return None
    try:
        n = int(str(value).strip())
    except ValueError:
        n = 0
    if isinstance(value, bool) or not 1 <= n <= MAX_AGE_LIMIT:
        raise ValueError(f"filters.max_age_days: {value!r} isn't a whole number of days from 1 to {MAX_AGE_LIMIT}; "
                         "leave it out for no limit")
    return n


@functools.cache
def _country(value: str) -> str:
    return homecountry.parse(value)


def _any(patterns: list[str], text: str) -> str | None:
    return next((p for p in patterns if re.search(p, text, re.I)), None)


# Which of the patterns a job's title or text matched, under the patterns and the text's hash and length: Today
# and the scoring line run every open job through the same title and text patterns on each look, and a job's
# title and text rarely change. Cleared when it gets big.
_SEEN: dict[tuple, str | None] = {}
SEEN_MAX = 200_000


def _any_text(patterns: list[str], text: str) -> str | None:
    """_any, remembered (see _SEEN)."""
    k = (tuple(patterns), hash(text), len(text))
    if k not in _SEEN:
        if len(_SEEN) >= SEEN_MAX:
            _SEEN.clear()
        _SEEN[k] = _any(patterns, text)
    return _SEEN[k]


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


def remote_states(job: Job) -> list[str]:
    """The US states a remote job is open in, when it's open only in some (as codes); [] when it's open across the
    US or doesn't say. From its places ("Remote - Texas"; or, with the remote flag, a list of states alone:
    "California, USA; Nevada, USA") and its text ("Remote locations: ...", "must reside in ...").
    One place alone with the remote flag doesn't count: "New York, United States" is often the office of a
    remote job, and New York and Washington are cities too."""
    places = [loc for loc in job.locations if is_remote(loc)]
    out: list[str] = []
    if not any(remote_us_wide(loc) or bare_remote(loc) for loc in places):
        out += [s for loc in places if names_a_region(loc) for s in us_states(loc)]
        lists = [state_list(loc) for loc in job.locations if not is_remote(loc)]
        if job.remote and len(lists) >= 2 and all(lists):
            out += [s for states in lists for s in states]
    out += remote_states_in_text(job.description)
    return list(dict.fromkeys(out))


def focus_hits(job: Job, focus: list[str]) -> int:
    """How many of the watchlist's focus patterns (the work wanted most) the job's title matches: 0 is none.
    The more it hits, the higher it's listed: "Cybersecurity AI Engineer" (security and AI) above "AI Engineer"."""
    return sum(bool(_any([p], job.listed_title)) for p in focus)


def title_ok(title: str, f: Filters) -> bool:
    """The title rules alone: what a searched board (Workday, Eightfold) reads in full. A wanted title in plain words
    matches in any order (titlematch.py); exclusions match as written."""
    return (not f.titles or bool(titlematch.first(f.titles, title))) and not _any(f.exclude_titles, title)


def search_terms(f: Filters) -> list[str]:
    """What to search a big board for: the title filters that are plain words ("engineer", "data platform"), a quoted
    one without its quotes, and the short words `set_search` saves to be matched whole (WHOLE_WORD).

    A title written as any other regex, r"\\bengineer\\b" included, can't be searched for; with none plain, the whole
    board is listed (capped)."""
    words = (titlematch.exact(WHOLE_WORD.sub(r"\1", t)) for t in f.titles)
    return [t for t in words if not re.search(r"[\\^$.*+?()\[\]{}|]", t)]


# How `set_search` writes a short word said in plain words ("RN"): matched whole in a title, and still searched for.
WHOLE_WORD = titlematch.WHOLE_WORD


# Sources whose keyword search also matches where a posting is (an Avature portal's search reads the whole posting,
# its place included), so a board with no plain title words can be asked for the places the person wants.
PLACE_SEARCH = ("avature",)
# What a big board is also searched for, for a person coming back after a career break (Filters.returning).
RETURNER_WORDS = ("returnship", "return to work", "reentry")


def place_terms(f: Filters) -> list[str]:
    """The location filters that are plain words ("remote", "Boulder"), to search a big board for."""
    return [t for t in f.locations if isinstance(t, str) and t and not re.search(r"[\\^$.*+?()\[\]{}|]", t)]


def board_reads(b, f: Filters) -> dict:
    """What a board's reader (sources.fetch) is asked for under these filters: `search` (title words), else, for a
    source that finds places by keyword, `places` (the plain words of the location filters), and the board's own
    page limit. A job those leave in is still checked by the filters: this only keeps a board of thousands from
    being read, and saved, whole.

    The board's own search_words are asked for besides, never instead: with no plain title word, the whole board
    ("") is still asked for first, so its newest roles are read whatever their titles."""
    reads: dict = {"search": search_terms(f)}
    if b.source in PLACE_SEARCH and not reads["search"] and (places := place_terms(f)):
        reads["places"] = places
    if f.returning and reads["search"]:  # a program's title may have none of the title words
        reads["search"] = reads["search"] + [w for w in RETURNER_WORDS if w not in reads["search"]]
    if b.max_pages:
        reads["max_pages"] = b.max_pages
    if b.words_only and b.search_words:  # only the board's own words: never the whole board
        reads["search"] = list(b.search_words)
    elif b.search_words:
        asked = reads["search"] or [""]
        have = {t.lower() for t in asked}
        reads["search"] = asked + [w for w in b.search_words if w.lower() not in have]
    return reads


def word_limited(b, reads: dict) -> bool:
    """Whether a board with search_words is read by words alone, never asked for its whole list: a role missing
    from such a read may only not match the words, so it isn't taken as closed."""
    return bool(b.search_words) and "" not in reads.get("search", ())


# Which filter a job failed, in the order they're checked: what rejection() names first.
KINDS = ("company", "client", "title", "excluded", "department", "place", "pay", "age", "fit")


def excluded_company(job: Job, names: list[str]) -> str | None:
    """Which of the names left out the job's company goes by (dupes.companies), as written; None if none."""
    if not names:
        return None
    mine = companies(job)
    return next((n for n in names if company_key(str(n)) in mine), None)


def company_note(job: Job, f: Filters) -> str | None:
    """The filters.company_notes note for the job's company, as "Initech: no referral asks"; None if none."""
    if not f.company_notes:
        return None
    mine = companies(job)
    name = next((n for n in f.company_notes if company_key(str(n)) in mine), None)
    return f"{name}: {f.company_notes[name]}" if name is not None else None


def place_rejection(job: Job, f: Filters) -> str | None:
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
    states = remote_states(job) if remote and f.home_state else []
    # Remote only in the home state ("Remote - Colorado") is remote for this person.
    if not ((remote_wanted and _remote_ok(job, f.remote_country)) or f.home_state in states):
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
    if not (name := excluded_company(job, f.nearby_offices)):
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


def onsite_elsewhere(job: Job, f: Filters) -> str | None:
    """Why a job is a place to go to somewhere that isn't the person's ("on-site in Austin; Chicago, not Denver or
    remote"); None when it is in one of their places, says remote in words, or is a company's nearby office (see
    office_shown).
    place_rejection lets a job through on the board's remote flag alone, and queued or added jobs skip it: this
    is the second look the advice takes. The flag over one place is taken as remote from there (often the office
    of a remote job); over two or more places, or with a posting that asks for office time, it's not."""
    if not (there := _elsewhere(job, f)) or _office_company(job, f):
        return None  # a nearby office: office_shown says so, as a reason to ask
    if remote_offer(job.description) and any(w.lower() == "remote" for w in f.locations):
        return None  # remote by arrangement: the queue says to ask
    places, home = there
    if _flagged(job):  # the card's own chip says (Remote): don't say on-site beside it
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


def office_shown(job: Job, f: Filters) -> str | None:
    """For a job that passes the place rules only because its company is in nearby_offices, yet is on-site somewhere
    else: a short note on why it shows ("Initech has an office near Denver; role is on-site Austin, TX: ask if the
    Denver office is an option"). None for any other job."""
    if not (name := _office_company(job, f)) or not (there := _elsewhere(job, f)):
        return None
    places, home = there
    how = f"marked remote by its board, but listed in {places}" if _flagged(job) else f"role is on-site {places}"
    return f"{name} has an office near {home}; {how}: ask if the {home} office is an option"


def office_city(job: Job, f: Filters) -> str | None:
    """The place office_shown calls home ("Denver"), as the location filter writes it: the city its note can link to.
    None when there is no note, or it says "your area" for want of a place."""
    return _wanted(f)[0] if office_shown(job, f) and _wanted(f) else None


def _wanted(f: Filters) -> list[str]:
    return [w for w in f.locations if w.lower() != "remote"]


def _flagged(job: Job) -> bool:
    """Whether the board's remote flag is what makes the card say "(Remote)" (job.places) for the job's places, and
    the posting's own text asks for no office time: the one case where "on-site" would sit beside a Remote chip."""
    return bool(job.remote) and not office_time(job.description)


def _elsewhere(job: Job, f: Filters) -> tuple[str, str] | None:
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
    if job.remote and not office_time(job.description) and \
            (len(job.locations) < 2 or any(in_us(loc) and not names_a_region(loc) for loc in job.locations)):
        return None
    places ="; ".join(job.locations[:3]) + (f" and {len(job.locations) - 3} more" if len(job.locations) > 3 else "")
    return places, wanted[0] if wanted else "your area"


def kept_open(job: Job) -> bool:
    """A job on a company's own board: each check of its board (or, for a board not watched, the daily posting
    check) closes it once it's taken down, so it's open while it shows, however old (one open for months is an
    evergreen req, still hiring). max_age_days doesn't hide these, only a job added by hand or from an alert's
    link, an HN post and a VC portfolio board's job: jobwatch can't always tell those are still up."""
    src = sources.SOURCES.get(job.source)
    return bool(src) and not src.many_companies


# How far under the floor a pay converted at a bundled rate must be to hide its job: a rate of one day drifts, and a
# job is never hidden on a comparison that drift could turn. A rate of your own (filters.fx_rates) is taken as given.
FX_MARGIN = 0.10


def pay_below(job: Job, f: Filters) -> str | None:
    """Why the job's listed pay is under min_salary ("pay $120K–$160K"; in another currency, "pay €60K–€70K, about
    $70K–$82K"), or None when it reaches it, lists none, or can't be compared: a posting in another currency is
    converted (money.convert) and, at a bundled rate, hidden only when more than FX_MARGIN under; with no rate for
    its currency it is never hidden. A posting with no currency is in US dollars, as jobwatch has always read it."""
    if not f.min_salary or job.salary_min is None:
        return None
    top, mine, theirs = job.salary_max or job.salary_min, f.pay_currency, (job.currency or "USD").upper()
    if theirs == mine:
        return f"pay {job.pay()}" if top < f.min_salary else None
    if not (got := money.convert(top, theirs, mine, f.fx_rates)):
        return None
    value, own = got
    if value * (1 if own else 1 + FX_MARGIN) >= f.min_salary:
        return None
    low = money.convert(job.salary_min, theirs, mine, f.fx_rates)[0] if job.salary_min else 0
    about = money.pay_span(low, value, mine)
    return f"pay {job.pay()}, about {about}"


def pay_top(job: Job, f: Filters) -> tuple[int, bool] | None:
    """(the job's top posted pay in the person's own currency, f.pay_currency; whether it was converted at a bundled
    rate, only roughly today's: see FX_MARGIN), to set beside their target, floor and Today's pay chips. None with no
    posted pay, or posted in a currency with no rate: ₹96L is never read as $9,600K."""
    top = job.salary_max or job.salary_min
    if not top:
        return None
    got = money.convert(top, (job.currency or "USD").upper(), f.pay_currency, f.fx_rates)
    return (round(got[0]), not got[1]) if got else None


def rejection(job: Job, f: Filters, fit: dict | None = None, client: bool = True,
              first_seen: str | None = None) -> tuple[str, str] | None:
    """(which filter, why) for a job that fails the filters, or None if it passes. client=False leaves out the
    "client not named" rule (suggest.py counts an agency's rows to say why its board isn't watched). first_seen:
    when jobwatch first recorded the job, for max_age_days on a posting with no date (Job.least_age_days); a job
    just read, not recorded yet, has none.
    The filter is one of KINDS:
    ("company", "company 'Initech'"), ("title", "title"), ("excluded", "title matches 'manager'"),
    ("excluded", "text matches 'red team'"), ("place", "location"), ("place", "remote only in CA, NV"),
    ("pay", "pay $120K–$160K"), ("age", "posted 45 days ago"),
    ("fit", "fit 55/100"). `fit` is the job's stored fit score; a job without one passes min_fit."""
    if name := excluded_company(job, f.exclude_companies):
        return "company", f"company {name!r}"
    if client and unnamed_client(job):
        return "client", CLIENT_NOT_NAMED
    program = f.returning and (f.titles or f.exclude_titles) and returnship.is_returnship(job)
    if f.titles and not program and not titlematch.first(f.titles, job.listed_title):
        return "title", "title"
    if not program and (p := _any_text(f.exclude_titles, job.listed_title)):
        return "excluded", f"title matches {p!r}"
    if f.exclude_text and (p := _any_text(f.exclude_text, f"{job.listed_title}\n{job.description}")):
        return "excluded", f"text matches {p!r}"
    if job.department and (p := _any(f.exclude_departments, job.department)):
        return "department", f"department matches {p!r}"
    if (why := place_rejection(job, f)) and not _office_company(job, f) and not remote_offered(job, f):
        return "place", why
    if job.salary_min is None:
        if f.require_salary:
            return "pay", "pay not listed"
    elif f.min_salary and (why := pay_below(job, f)):
        return "pay", why
    if f.max_age_days is not None and not kept_open(job) and (age := job.least_age_days(first_seen)) is not None \
            and age > f.max_age_days:
        return "age", f"posted {age} days ago" if job.posted else \
            f"posted at least {age} days ago (no posting date: first seen then)"
    # story_score: the fit with your stories, there only when display.story_fit counts them (storyfit.annotate)
    if f.min_fit and fit and fit.get("score") is not None and fit.get("story_score", fit["score"]) < f.min_fit:
        return "fit", f"fit {fit['score']:.0f}/100" + (f" ({fit['story_score']:.0f} with your stories)"
                                                       if "story_score" in fit else "")
    return None


# What `rejection` calls a reason when it is only the filter's own name, in words a person reads.
_PLAIN_WHY = {"title": "the title matches none of your titles", "location": "the location matches none of your places"}


def hidden_line(kind: str, why: str) -> str:
    """The sentence that says why a job isn't on Today (`jobwatch show`, a card on a company's page)."""
    return f"Hidden from Today by your {kind} filter: {_PLAIN_WHY.get(why, why)}"


def hidden_short(kind: str, why: str) -> str:
    """The same in a chip's few words: "fit 38/100", "pay $90K", or the filter's name when the reason is only that."""
    return kind if why in _PLAIN_WHY else why


def reject_reason(job: Job, f: Filters, fit: dict | None = None, client: bool = True,
                  first_seen: str | None = None) -> str | None:
    """Why the job fails the filters, or None if it passes. client and first_seen: see rejection."""
    r = rejection(job, f, fit, client, first_seen)
    return r[1] if r else None


def red_flags(job: Job, f: Filters) -> list[str]:
    """The filters.flags a posting's text matches: "clearance: “active TS/SCI clearance required”"."""
    out = []
    for pattern, why in f.flags.items():
        if m := re.search(pattern, f"{job.listed_title}\n{job.description}", re.I):
            out.append(f"{why}: “{' '.join(m.group(0).split())}”")
    return out


STAFFING_WARNING = "staffing firm: ask the client's name, and full-time vs contract (W-2, C2C)"

# What only an agency's posting says: it speaks for a client, names the contract terms agencies sell, or says the
# company is an agency. "Staffing agency" or "talent solutions" alone say nothing: an employer turns agencies away in
# those words, asks for time at one, or has a team of that name.
_AGENCY_PHRASE = re.compile(
    r"(?P<behalf>on behalf of (?:our|its|their) client)|our client(?: is (?:seeking|looking|hiring)|,? an?\b)|"
    r"\bfor our client,? we are (?:seeking|looking|hiring)|"
    r"\bfor our client(?: in [\w ]{1,30})?,\s*an? (?:\w+ ){0,3}leader in the [^.\n]{1,60}\bspace\b|"
    r"(?P<terms>(?<![\w-])c2c\b|corp(?:oration)?[- ]to[- ]corp(?:oration)?|\bw-?2 (?:contract|only|or c2c)|"
    r"contract[- ]to[- ]hire)|"
    r"(?:we are|we['’]re|\bis) an? (?:[\w-]+ ){0,3}(?:staffing|recruiting) (?:firm|agency|company)|"
    r"\bas an? (?:[\w-]+ ){0,3}(?:staffing|recruiting) (?:firm|agency), (?:we|our)\b|"
    r"\((?:an? )?(?:staffing|recruiting) (?:firm|agency)\)|"
    r"\b(?:staffing|talent) solutions(?:,? (?:inc|llc|ltd)\b| (?:firm|company|provider|agency)\b|"
    r"[^.\n]{0,40}\b(?:connects|matches|places)\b[^.\n]{0,60}\b(?:employers|clients|companies)\b)|"
    r"(?:\bwe (?:provide|offer|deliver|speciali[sz]e in)|\bspeciali[sz]es in(?: providing)?|\bprovider of)"
    r"(?: [\w&/-]+,?){0,5}? (?:staffing|talent) solutions\b", re.I)
_CLAUSE_END = re.compile(r"[.;!?\n]|\bbut\b")
# Terms a posting turns away ("No agencies or C2C", "C2C arrangements are not accepted").
_REFUSED_BEFORE = re.compile(r"\b(?:no|not|cannot|unable)\b|n['’]t\b", re.I)
_CHIP = re.compile(r"\b(?:chip|die)[- ]to[- ](?:chip|die)\b|\b(?:PCIe|NVLink|SerDes)\b", re.I)  # a chip's C2C link
_REFUSED_AFTER = re.compile(r"(?:\b(?:not|never)|n['’]t)\s+(?:be(?:ing)?\s+)?(?:accepted|available|considered|"
                            r"eligible|offered|supported|permitted|allowed|an option)\b", re.I)
_HIRING = re.compile(r"\b(?:hir|recruit|seek|search|looking|position|role|opening|opportunit|candidate)", re.I)
# Names that are an agency's alone, and ones (Talent, Solutions...) that any company might have.
_AGENCY_NAME = re.compile(r"\b(?:staffing|recruiting|recruitment)(?: (?:group|inc\.?|llc|solutions))?$|"
                          r"^(?:the )?ladders(?:,? (?:inc|llc)\.?)?$", re.I)  # Ladders doesn't name its clients
_MAYBE_AGENCY_NAME = re.compile(r"\b(?:talent|consulting group|solutions)$", re.I)
_CONTRACT_WORDS = re.compile(r"\bstaffing\b|\bcontract\b|\bclient\b", re.I)


STAFFING_TAG = "Staffing firm"
# What the tag says it rests on, for its tooltip: the person's own mark, or the guess below.
STAFFING_MARKED = "marked"
STAFFING_GUESSED = "guessed"
STAFFING_VIA = "via"  # the end client is named; the firm it came through is kept on the job (`jobwatch client`)
STAFFING_WHY = {STAFFING_MARKED: "Marked by you as a staffing firm.",
                STAFFING_VIA: "Found through a staffing firm: the end client is named, the firm is in the title "
                              "(via ...).",
                STAFFING_GUESSED: "Guessed from the posting (the company's name, or wording such as “our client” or "
                                  "C2C). Mark the company as a staffing firm to be sure."}


def marked_staffing(job: Job, names: list[str] | tuple[str, ...] = ()) -> str | None:
    """Which of the companies marked as staffing firms (the watchlist's staffing_firms) the job's company goes by, as
    written; None if none. Matched on the normalised name, like exclude_companies (case, punctuation, "Inc." aside)."""
    return excluded_company(job, list(names))


def staffing_evidence(job: Job) -> tuple[str, str, str] | None:
    """What a guess that the posting is an agency's rests on: (rule, the wording that matched, the text around it).
    The rule is "text" (what only an agency's posting says), "name" (a name that is an agency's alone) or "name and
    text" (an ambiguous name, with a contract word in the posting). None: no guess."""
    name = job.display_company.strip()
    text = f"{job.listed_title}\n{job.description}"
    if m := _agency_wording(text):
        return "text", " ".join(m.group(0).split()), _around(text, m)
    if m := _AGENCY_NAME.search(name):
        return "name", m.group(0), name
    if _MAYBE_AGENCY_NAME.search(name) and (m := _CONTRACT_WORDS.search(text)):
        return "name and text", m.group(0), _around(text, m)
    return None


def _agency_wording(text: str) -> re.Match | None:
    """The first wording in a posting that only an agency's would use (_AGENCY_PHRASE). Not counted: contract terms
    the posting turns away ("No C2C"), a chip's C2C link, and "on behalf of our client" said of work done for
    clients, not of hiring."""
    for m in _AGENCY_PHRASE.finditer(text):
        before = _CLAUSE_END.split(text[max(0, m.start() - 80):m.start()])[-1]
        after = _CLAUSE_END.split(text[m.end():m.end() + 80])[0]
        if m["terms"] and (_REFUSED_BEFORE.search(before) or _REFUSED_AFTER.search(after)
                           or _CHIP.search(f"{before} {after}")):
            continue
        if m["behalf"] and before.strip(" \t*•·-–\"'(") and not _HIRING.search(f"{before} {after}"):
            continue
        return m
    return None


def _around(text: str, m: re.Match, side: int = 80) -> str:
    """A match with up to `side` characters of the text on each side of it, on one line."""
    return " ".join(text[max(0, m.start() - side):m.end() + side].split())


def guessed_staffing(job: Job) -> bool:
    """True when the posting looks like an agency's, by its text or its company's name alone (see staffing_firm)."""
    return staffing_evidence(job) is not None


def staffing_source(job: Job, names: list[str] | tuple[str, ...] = (),
                    cleared: list[str] | tuple[str, ...] = ()) -> str | None:
    """Why the job counts as a staffing firm's: "marked" (its company is on the staffing_firms you keep), "via" (its
    end client was named and the firm kept on the job: Job.agency), "guessed" (the posting looks like an agency's:
    staffing_firm) or None. A job with its client named is "via" the firm (its board name is the firm's, so only a
    mark of the client's own name makes it "marked"); otherwise a mark wins over a guess. No guess is made for a
    company on `cleared` (not_staffing_firms: you said it isn't one)."""
    if job.agency:
        mine = company_key(job.display_company)
        return STAFFING_MARKED if any(company_key(str(n)) == mine for n in names) else STAFFING_VIA
    if marked_staffing(job, names):
        return STAFFING_MARKED
    return STAFFING_GUESSED if not excluded_company(job, list(cleared)) and guessed_staffing(job) else None


def staffing_label(kind: str | None, agency: str = "") -> str:
    """What the staffing tag reads: "Staffing firm", or "via Initech Staffing" for a job whose client is named."""
    return f"via {agency}" if kind == STAFFING_VIA and agency else STAFFING_TAG


def staffing_warning(kind: str | None, agency: str = "") -> str:
    """The warning for a staffing firm's job (STAFFING_WARNING), or, once its client is named, only what is left to
    ask: "via Initech Staffing: ask full-time vs contract (W-2, C2C)"."""
    if kind == STAFFING_VIA and agency:
        return f"via {agency}: ask full-time vs contract (W-2, C2C)"
    return STAFFING_WARNING


def staffing_firm(job: Job, names: list[str] | tuple[str, ...] = (),
                  cleared: list[str] | tuple[str, ...] = ()) -> str | None:
    """The warning for a posting from a staffing or recruiting agency (never a filter: it stays visible), or None.
    A company you marked (`names`, the watchlist's staffing_firms) always counts. Otherwise, sure signs: the text
    speaks for "our client", or says C2C, W2 contract, contract-to-hire, or that the company is a staffing firm; or
    a name ending in Staffing/Recruiting. A name ending in Talent, Solutions or Consulting Group counts only with
    the word staffing, contract or client in the text. One "contract" elsewhere, or a big employer's "Talent
    Acquisition" team, says nothing."""
    return staffing_warning(kind, job.agency) if (kind := staffing_source(job, names, cleared)) else None


CLIENT_NOT_NAMED = "client not named"
# A posting that names its client on a line of its own: "Client: Globex Corporation" ("Client: confidential" doesn't).
_CLIENT_NAMED = re.compile(r"(?i:\bclient(?: name)?)\s*:\s*(?!(?i:confidential|undisclosed|unnamed|anonymous|n/?a|"
                           r"tbd|not (?:named|disclosed))\b)[A-Z0-9]")


def unnamed_client(job: Job) -> bool:
    """True for a row from an agency whose client isn't named: its company is the agency's own name (Ladders, or a
    name ending in Staffing or Recruiting) on a job from an alert, a list or a link, not one on the agency's own
    board; and nothing names the client: not the company (rename it to the client's), not a "Client: Globex" line in
    the posting. Today hides these (see rejection); the company page and search still list them."""
    return not kept_open(job) and agency_name(job.display_company) and not _CLIENT_NAMED.search(job.description)


def agency_name(name: str) -> bool:
    """True for a name that is an agency's alone (see staffing_firm): Ladders, or ending in Staffing or Recruiting."""
    return bool(_AGENCY_NAME.search(name.strip()))


def relevance(job: Job, keywords: dict[str, float]) -> tuple[float, list[str]]:
    """A cheap, explainable ranking: the weights of the keywords the posting mentions, doubled in the title.

    Keywords are case-insensitive whole words or phrases, plural included ("agent" matches "agents";
    "C++" is fine). Prefix one with "re:" to write a regex instead."""
    score, hits = 0.0, []
    for kw, weight in keywords.items():
        pattern = kw[3:] if kw.startswith("re:") else r"(?<!\w)" + re.escape(kw) + r"(?:s|es)?(?!\w)"
        in_title = re.search(pattern, job.listed_title, re.I)
        if in_title or re.search(pattern, job.description, re.I):
            score += weight * (2 if in_title else 1)
            hits.append(kw)
    return score, hits
