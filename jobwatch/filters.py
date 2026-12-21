"""Which jobs are worth a look: title, place, pay and age rules, plus keyword relevance."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import homecountry, money, returnship, sources, titlematch, travel

# The agency and place rules have their own modules; their names are still read from here.
from .agencyfirm import (  # noqa: F401
    STAFFING_GUESSED,
    STAFFING_MARKED,
    STAFFING_TAG,
    STAFFING_VIA,
    STAFFING_WARNING,
    STAFFING_WHY,
    agency_name,
    guessed_staffing,
    marked_staffing,
    staffing_evidence,
    staffing_firm,
    staffing_label,
    staffing_source,
    staffing_warning,
)
from .dupes import companies, company_key, excluded_company
from .models import Job
from .placefit import (  # noqa: F401
    _country,
    _office_company,
    _remote_ok,
    foreign_pay,
    office_city,
    office_nearby,
    office_shown,
    onsite_elsewhere,
    place_rejection,
    remote_offered,
    remote_states,
    remote_tied,
)
from .text import state_code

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


def company_note(job: Job, f: Filters) -> str | None:
    """The filters.company_notes note for the job's company, as "Initech: no referral asks"; None if none."""
    if not f.company_notes:
        return None
    mine = companies(job)
    name = next((n for n in f.company_notes if company_key(str(n)) in mine), None)
    return f"{name}: {f.company_notes[name]}" if name is not None else None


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
    if (why := place_rejection(job, f, fit)) and not _office_company(job, f) and not remote_offered(job, f):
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


# relevance's answers by (keywords, title, posting text): every list (Today, the queue, the scorer's line) asks again
# of the same postings, which only change when the text or the keywords do, and either is a new key.
_RELEVANCE: dict[tuple, tuple[float, tuple[str, ...]]] = {}
_RELEVANCE_MOST = 20_000  # answers kept before starting afresh


def relevance(job: Job, keywords: dict[str, float]) -> tuple[float, list[str]]:
    """A cheap, explainable ranking: the weights of the keywords the posting mentions, doubled in the title.

    Keywords are case-insensitive whole words or phrases, plural included ("agent" matches "agents";
    "C++" is fine). Prefix one with "re:" to write a regex instead."""
    asked = (tuple(keywords.items()), job.listed_title, job.description)
    if (hit := _RELEVANCE.get(asked)) is None:
        if len(_RELEVANCE) >= _RELEVANCE_MOST:
            _RELEVANCE.clear()
        score, hits = _relevance(job, keywords)
        hit = _RELEVANCE[asked] = (score, tuple(hits))
    return hit[0], list(hit[1])


def _relevance(job: Job, keywords: dict[str, float]) -> tuple[float, list[str]]:
    score, hits = 0.0, []
    for kw, weight in keywords.items():
        pattern = kw[3:] if kw.startswith("re:") else r"(?<!\w)" + re.escape(kw) + r"(?:s|es)?(?!\w)"
        in_title = re.search(pattern, job.listed_title, re.I)
        if in_title or re.search(pattern, job.description, re.I):
            score += weight * (2 if in_title else 1)
            hits.append(kw)
    return score, hits
