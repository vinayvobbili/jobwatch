"""Where to look at a company's jobs near you: the link on the city in "Initech has an office near Denver; role is
on-site Austin, TX: ask if the Denver office is an option".

In order: (a) the company's own board's search page with the city in it, for a board type whose public page takes a
place in its address (BOARD_SEARCH below: only those, never a guess for the rest); else (b) a LinkedIn jobs search
for the company and the city. Nothing personal is in either: the company's name and the city only.
"""

from __future__ import annotations

from urllib.parse import quote, urlencode

from . import sources
from .config import Config
from .dupes import companies, company_key
from .models import Job

LINKEDIN_JOBS = "https://www.linkedin.com/jobs/search/"


def _query(params: dict) -> str:
    """A query string with spaces as %20 and every & or = in a value encoded (what encodeURIComponent gives)."""
    return urlencode(params, quote_via=quote)


def _avature(board: str, city: str) -> str:
    return f"{sources._avature_base(board)}/SearchJobs/?" + _query({"search": city})


# The board types whose public search page takes a place in its address, each as (board, city) -> the page. The
# others (Greenhouse, Lever, Ashby, Workday, iCIMS...) filter by ids or exact names, or not at all, so a company on
# one of them gets the LinkedIn search.
BOARD_SEARCH = {
    # the portal's keyword search matches a posting's place (see sources.fetch_avature)
    "avature": _avature,
    "amazon": lambda board, city: f"{sources.AMAZON_JOBS}/en/search?" + _query({"base_query": "", "loc_query": city}),
    "google": lambda board, city: f"{sources.GOOGLE_JOBS}?" + _query({"location": city}),
    "jibe": lambda board, city: f"https://{board}/careers-home/jobs?" + _query({"location": city}),
    "eightfold": lambda board, city: sources.careers_url("eightfold", board) + "&" + _query({"location": city}),
}


def board_search_url(source: str, board: str, city: str) -> str | None:
    """The company's own board's search for jobs in the city; None for a board type that can't be asked a place
    (or a board name that doesn't fit its type)."""
    if not (build := BOARD_SEARCH.get(source)) or not city.strip():
        return None
    try:
        return build(board, city.strip())
    except (KeyError, ValueError, IndexError, sources.SourceError):
        return None


def linkedin_jobs_url(company: str, city: str) -> str:
    """A LinkedIn jobs search for the company's jobs in the city, as the page's other LinkedIn job searches are
    written (keywords, then the place)."""
    return f"{LINKEDIN_JOBS}?keywords={quote(company, safe='')}&location={quote(city.strip(), safe='')}"


def search_place(city: str, state: str = "") -> str:
    """The place to search for: the city with the home state after it ("Denver, CO"), unless the city is written with
    one already or no state is set."""
    return f"{city}, {state}" if state and "," not in city else city


def _board_of(cfg: Config, job: Job) -> tuple[str, str] | None:
    """(type, board) of the company's own board: the one the job was read from, else a watched board named for the
    company. None for a job added by hand or from an alert whose company isn't watched, or on a board that lists
    many companies (Hacker News, a fund's portfolio)."""
    own = sources.SOURCES.get(job.source)
    if own and not own.many_companies:
        return job.source, job.company
    mine = companies(job)
    return next(((b.source, b.board) for b in cfg.boards if company_key(b.name or b.board) in mine
                 and not (sources.SOURCES.get(b.source) and sources.SOURCES[b.source].many_companies)), None)


def office_jobs_url(cfg: Config, job: Job, city: str) -> str:
    """Where to see the job's company's jobs in the city: its own board's search when that board type takes a place
    in its address, else a LinkedIn search."""
    if board := _board_of(cfg, job):
        if url := board_search_url(*board, city):
            return url
    return linkedin_jobs_url(job.display_company, city)
