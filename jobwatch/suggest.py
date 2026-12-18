"""Companies to watch: the ones whose jobs keep coming in from job-alert emails (or `add`, or Hacker News' Who is
hiring thread) while their board isn't on the watchlist. A company that's never watched is never checked, however
good its jobs; alerts and HN posts show which.

Each job that comes in that way is recorded with its company (a thread's new posts only when they pass the
filters: a thread has hundreds). Its board is kept when it's known: the board the job itself was found on (the
alert import matched it there, its link was to one, or the HN post links to one), else one a saved link of its
jobs is on (a second link, or a link in the posting's text: see suggestlinks.py), else a board found under the
company's name, the way `jobwatch find` looks (each source's official API; robots.txt for any page). A company is
looked for once: what's found, or that nothing was, is kept in the state file, and looked for again only when
its jobs bring other links. jobwatch never reads LinkedIn or Indeed for it.

Companies are ranked by how many of their jobs pass the watchlist's filters, a recent one counting more than an
old one. A company with an application in flight (applied to, and no no heard yet) comes first, whatever the
filters say of its jobs: they're in the middle of something there, and a req that's taken down often comes
back under a new one, which only watching its board catches. Accepting one adds its board the way add_board
does; a dismissed one isn't suggested again.

With suggestions.auto_watch on, each check does the accepting (see auto_watch): a board goes on the watchlist when
one of the company's jobs is on it and the person has applied there, the company has an office near them, or it has
suggestions.min_jobs matching jobs (2 unless set; 1 watches every company with a matching job). A board only guessed
from the company's name never does: it can be another company's. Nor does a staffing or recruiting agency's, a
college's, or one on suggestions.never_watch or marked in staffing_firms, unless the person applied there (see
unwatchable). Companies named on suggestions.watch_always are watched with no matching job needed (never_watch and
staffing_firms still win). `jobwatch suggest
--preview-auto` shows what a min_jobs would do, adding nothing.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from urllib.parse import urlparse

from . import config, dupes, linkedin, repostsites, sources, suggestlinks
from .config import Board, Config
from .filters import excluded_company, reject_reason, staffing_firm
from .localday import local_day
from .models import Job
from .store import ENDED, MANUAL, STAGES, Store

# How the ranking fades with age (suggestions.half_life) and how many are listed (suggestions.limit): see
# config.Suggestions.

# Where the person is in the middle of something: applied, and not turned down or withdrawn. (Queued isn't: a job
# added by hand is queued unless told otherwise, filtered out or not.)
ENGAGED = tuple(s for s in STAGES if s not in ENDED)

AUTO_ADDS = 10     # boards added per check: a long list of suggestions joins the watchlist over a few days
AUTO_LOOKS = 10    # companies looked into per check: looking one up can take dozens of requests
AUTO_RETRY = timedelta(days=7)  # a company looked into isn't looked into again sooner
TITLES_TRIED = 5   # a company's job titles searched for on a board, at most
GUESS_TITLE_WORDS = 3  # a board guessed from the name must have a title this long to count as theirs: "Software
#                        Engineer" is on anybody's board


@dataclass
class Suggestion:
    company: str                 # the company's bare name, its id here ("umbrella")
    name: str                    # as the jobs name it ("Umbrella LLC")
    entry: str | None            # its board (source:board); "" looked for and none found; None not looked for yet
    found_by: str | None = None  # posting: one of its jobs is on that board; name: found under its name
    jobs: list[Job] = field(default_factory=list)  # the ones that pass the filters, newest first
    last_seen: str = ""          # when the newest of those came in (YYYY-MM-DD)
    weight: float = 0.0          # the ranking: each job counts 1, halving every half_life days since it came in
    engaged: list[Job] = field(default_factory=list)  # the person's applications there in flight (ENGAGED)
    looked_at: str | None = None  # when a check last looked for which board its jobs are on (see auto_watch)
    links_read: bool = False  # its saved links have been tried (see look_in_links)

    @property
    def sample_titles(self) -> list[str]:
        return list(dict.fromkeys(j.title for j in self.jobs or self.engaged))[:3]

    @property
    def careers(self) -> str:
        return sources.careers_url(*self.entry.split(":", 1)) if self.entry else ""

    @property
    def board_name(self) -> str:
        """The name to watch the board under: the company's, without a job site's star rating (a company noted before
        record took it off can still carry one, and every job on the board would go by it), except Google's, whose
        roles keep their own employer (Google, YouTube, DeepMind)."""
        return "" if (self.entry or "").startswith("google:") else linkedin.unrated(self.name)

    @property
    def command(self) -> str:
        """What to run next: add it, or, with no board found, look for one with a link to its careers page."""
        if self.entry == "":
            return f"jobwatch find {shlex.quote(self.name)}"
        return f"jobwatch suggest --add {shlex.quote(self.name)}"

    def to_dict(self) -> dict:
        return {"company": self.name, "matching_jobs": len(self.jobs), "last_seen": self.last_seen,
                "applied_to": list(dict.fromkeys(j.title for j in self.engaged)),
                "board": self.entry or None, "board_found": self.found_by if self.entry else None,
                "looked_up": self.entry is not None, "careers": self.careers or None,
                "sample_titles": self.sample_titles, "command": self.command,
                "add_board": {"entry": self.entry, "name": self.board_name} if self.entry else None}


def company_id(name: str) -> str:
    return linkedin._bare(name)


class Watching:
    """The watchlist's boards by what a company can match: the board itself (source:board) and the company names
    they go by, normalised once (linkedin.same_company's reading, and dupes.name_key's: a "The" and the company's
    initials beside its name aside, so "Initech Data Systems / IDS" is watched as "The Initech Data Systems"), so
    asking about a company is a few set lookups instead of comparing its name with every board's."""

    def __init__(self, boards):
        self.entries = {sources.entry_key(b.entry) for b in boards}
        self.names = {n for b in boards for n in (linkedin._bare(b.name or b.board), linkedin._bare(b.board)) if n}
        self.keys = {k: b for b in reversed(boards) if b.name and (k := dupes.name_key(b.name))}

    def has(self, name: str, entry: str = "") -> bool:
        return (bool(entry and sources.entry_key(entry) in self.entries) or linkedin._bare(name) in self.names
                or dupes.name_key(name) in self.keys)

    def board_for(self, name: str) -> Board | None:
        """The watched board a company's name goes by, when one is named so (see has)."""
        return self.keys.get(dupes.name_key(name))


@lru_cache(maxsize=4)
def _watching(boards: tuple) -> Watching:
    return Watching(boards)


def watching(boards: list[Board]) -> Watching:
    """The index of these boards, built once while the watchlist stays the same."""
    return _watching(tuple(boards))


def watched(boards: list[Board], name: str, entry: str = "") -> bool:
    """Is this company's board on the watchlist: the same board, or one under the company's name."""
    return watching(boards).has(name, entry)


def posted_on(job: Job) -> list[str]:
    """The boards a job is on (source:board each): the one it was found on, or for a post in a thread of many
    companies' posts (HN), the ones the post links to, or for a job added by hand (or from an alert), the board
    its link is on. None for a link to no supported board, or a post that links none."""
    if (src := sources.SOURCES.get(job.source)) and src.many_companies:
        return list(job.boards)
    if job.source == MANUAL:
        on = [sources.detect(u) for u in (job.posting_url, job.url) if u]
        return list(dict.fromkeys(f"{b[0]}:{b[1]}" for b in on if b))
    return [f"{job.source}:{job.company}"]


def record(store: Store, boards: list[Board], job: Job, found: list[tuple] | None = None,
           at: str | None = None) -> bool:
    """Note a job that came in from an alert, `add` or an HN post, when its company's board isn't watched. found:
    the boards already looked for under the company's name ((source, board, ...) each; empty: none found), or
    None when nobody looked. at: when it came in (default now). Returns whether it's newly noted."""
    name, on = linkedin.unrated(job.display_company), posted_on(job)
    if not company_id(name) or any(watched(boards, name, e) for e in on or [""]):
        return False
    if on:
        entry, by = on[0], "posting"
    elif found:
        entry, by = f"{found[0][0]}:{found[0][1]}", "name"
    else:
        entry, by = None if found is None else "", None
    return store.note_unwatched(company_id(name), name, job.key, entry, by, at)


def record_posts(store: Store, cfg: Config, jobs: list[Job], at: dict[str, str] | None = None) -> set[str]:
    """Note the companies of a thread's new posts (HN), the ones that pass the filters, as record does. Nothing is
    looked for (no request is made): a post that links no board leaves its company to be looked for later. at:
    when each came in, by key (default now). Returns the companies (their ids) with a post newly noted."""
    at = at or {}
    return {company_id(job.display_company) for job in jobs
            if reject_reason(job, cfg.filters_for(job)) is None
            and record(store, cfg.boards, job, None, at.get(job.key))}


def record_engaged(store: Store, boards: list[Board]) -> dict[str, list[Job]]:
    """Note the person's applications in flight (ENGAGED) whose company's board isn't watched, as record does,
    each from when it was first seen: however they came in, and closed ones too. Returns them by company (its
    id), watched ones aside."""
    out: dict[str, list[Job]] = {}
    for job, rec in store.jobs(ENGAGED, include_closed=True):
        name = job.display_company
        if company_id(name) and not any(watched(boards, name, e) for e in posted_on(job) or [""]):
            record(store, boards, job, None, rec["first_seen"])
            out.setdefault(company_id(name), []).append(job)
    return out


def rescan(cfg: Config, store: Store) -> int:
    """Note the companies of the posts already kept from each watched thread (HN), the ones still open, as
    record_posts does for new ones: posts fetched before they were noted, or that pass the filters only since
    they changed. Each counts from when it was first seen. Nothing is read from the web, and a post already noted
    isn't noted again. Returns how many companies had a post newly noted, dismissed ones aside."""
    noted = set()
    for b in cfg.boards:
        if (src := sources.SOURCES.get(b.source)) and src.many_companies:
            kept = store.open_board_jobs(b.source, b.board)
            noted |= record_posts(store, cfg, [j for j, _ in kept], at={j.key: seen for j, seen in kept})
    return len(noted - {r["company"] for r in store.unwatched(dismissed=True) if r["dismissed_at"]})


def _company_jobs(s: Suggestion) -> list[Job]:
    return list({j.key: j for j in [*s.engaged, *s.jobs]}.values())


def look_in_links(store: Store, s: Suggestion, get=None, page=None) -> bool:
    """Look for a company's board among the links saved with its jobs (see suggestlinks.py), once for this
    Suggestion, and keep it. Returns whether it was found there."""
    if s.links_read:
        return False
    s.links_read = True
    jobs = _company_jobs(s)
    links = suggestlinks.board_links(store, jobs)
    titles = list(dict.fromkeys(j.listed_title for j in jobs if j.title))
    if not (entry := links and suggestlinks.find_in_links(s.name, links, titles, get, page)):
        return False
    s.entry, s.found_by = entry, "posting"
    store.set_unwatched_board(s.company, s.entry, s.found_by)
    return True


def _keep_links_read(store: Store, s: Suggestion):
    """No board, and these links didn't give one: not to be tried again (see suggestlinks.mark)."""
    if links := suggestlinks.board_links(store, _company_jobs(s)):
        store.set_unwatched_links_read(s.company, suggestlinks.mark(links))


def look_up(store: Store, s: Suggestion, page=None):
    """Look for a company's board: among its jobs' saved links, else under its name, as `jobwatch find` does. What's
    found (or that nothing was) is kept, so it's not looked for again."""
    if look_in_links(store, s, page=page):
        return
    hits = []
    for name in [] if repostsites.listed(s.name, repostsites.sites(store)) else linkedin.company_names(s.name):
        if hits := sources.probe(name, None, page):
            break
    s.entry, s.found_by = (f"{hits[0][0]}:{hits[0][1]}", "name") if hits else ("", None)
    store.set_unwatched_board(s.company, s.entry, s.found_by)
    if not s.entry:
        _keep_links_read(store, s)


def _age(at: str, now: datetime) -> float:
    return max(0.0, (now - datetime.fromisoformat(at)).total_seconds() / 86400)


def suggestions(cfg: Config, store: Store, limit: int | None = None, look: bool = False, page=None,
                now: datetime | None = None) -> list[Suggestion]:
    """Unwatched companies with jobs that pass the filters, or with an application in flight (see
    record_engaged), best first: those with one, then by weight. `limit` of them (None:
    suggestions.limit; 0: all). look: look for the board of each one listed that hasn't been looked for yet (see
    look_up); one found that's already watched drops it."""
    now, out = now or datetime.now(UTC), []
    limit = cfg.suggest.limit if limit is None else limit
    half_life = cfg.suggest.half_life
    engaged = record_engaged(store, cfg.boards)
    on_list = watching(cfg.boards)
    reposts = repostsites.sites(store)
    for row in store.unwatched():
        if on_list.has(row["name"], row["entry"] or ""):
            continue
        # A job site posing as the company has no board to offer (an agency's stays listed, as agencies are)
        if not row["entry"] and repostsites.listed(row["name"], reposts) and not agency_named(row["name"]):
            continue
        jobs = [(j, at) for j, at in row["jobs"] if reject_reason(j, cfg.filters_for(j), client=False) is None]
        mine = engaged.get(row["company"], [])
        if not (jobs or mine):
            continue
        out.append(Suggestion(row["company"], row["name"], row["entry"], row["found_by"], [j for j, _ in jobs],
                              last_seen=local_day((jobs or row["jobs"])[0][1]),
                              weight=sum(0.5 ** (_age(at, now) / half_life) for _, at in jobs), engaged=mine,
                              looked_at=row["looked_at"]))
    # None found earlier, with links saved that haven't been tried: not looked for yet, after all
    for s in out:
        if s.entry == "" and (links := suggestlinks.board_links(store, _company_jobs(s))) \
                and s.found_by != suggestlinks.mark(links):
            s.entry = None
    out.sort(key=lambda s: s.name.lower())
    out.sort(key=lambda s: (bool(s.engaged), s.weight, s.last_seen), reverse=True)
    if not look:
        return out[:limit] if limit else out
    shown = []
    for s in out:
        if limit and len(shown) >= limit:
            break
        if s.entry is None:
            look_up(store, s, page)
        if not watched(cfg.boards, s.name, s.entry or ""):
            shown.append(s)
    return shown


def find(store: Store, which: str) -> Suggestion:
    """A recorded company, dismissed or not, by its name (any case, suffixes aside) or its board's entry."""
    rows = store.unwatched(dismissed=True)
    row = next((r for r in rows if r["company"] == company_id(which)), None) or next(
        (r for r in rows if r["entry"] and r["entry"] == which.strip()), None)
    if not row:
        raise KeyError(f"no suggested company matches {which!r}")
    return Suggestion(row["company"], row["name"], row["entry"], row["found_by"], [j for j, _ in row["jobs"]],
                      looked_at=row["looked_at"])


class BoardNotFound(ValueError):
    """A company's board isn't found from its name. Many boards (Workday, Oracle, Jibe, Avature, an iCIMS or sitemap
    one on the company's own host) can't be: the tenant isn't guessable, only a link to the careers page or to one of
    the jobs names it. The message is plain words for any caller; the CLI adds what to run."""
    code = "board_not_found_by_name"

    def __init__(self, company: str):
        super().__init__(f"I couldn't find {company}'s job board from its name. Many companies' boards can only be "
                         "found from a link: paste a link to the company's careers page or to any one of its jobs.")
        self.company = company


class AlreadyWatched(ValueError):
    """A company's board is already on the watchlist, under another spelling of its name ("The Initech Data Systems"
    for "Initech Data Systems / IDS"): nothing is looked up or added, so the watchlist never gets it twice."""

    def __init__(self, company: str, board: Board):
        super().__init__(f"{company}'s board is already watched, as {board.name}.")
        self.company, self.entry, self.watched_as = company, board.entry, board.name


def accept(cfg: Config, store: Store, which: str, page=None, create: bool = False) -> tuple[Config, Suggestion]:
    """Add a suggested company's board to the watchlist (as add_board does: the file is rewritten, the old one
    kept as .bak), looking for it first if nobody has. create: a company not recorded yet is recorded (as
    `suggest --add` does for watch_always), so its name is looked up too. Raises BoardNotFound when nothing is found
    under the name, and AlreadyWatched when its board is watched under another spelling of the name. Returns the new
    watchlist and the suggestion."""
    if board := watching(cfg.boards).board_for(which):
        raise AlreadyWatched(which.strip(), board)
    s = always_suggestion(store, which) if create else find(store, which)
    # A job of theirs linked to its posting since (a LinkedIn alert's job, found on the company's own board)
    if not s.entry and (linked := next((e for j in s.jobs for e in posted_on(j)), None)):
        s.entry, s.found_by = linked, "posting"
        store.set_unwatched_board(s.company, s.entry, s.found_by)
    if s.entry is None:
        look_up(store, s, page)
    elif not s.entry and not look_in_links(store, s, page=page):
        _keep_links_read(store, s)
    if not s.entry:
        raise BoardNotFound(s.name)
    return config.add_board(cfg.path, s.entry, s.board_name), s


_BOARD_WORDS = {"jibe": "Jibe careers site", "oracle": "Oracle Recruiting Cloud board",
                "smartrecruiters": "SmartRecruiters board", "avature": "Avature careers portal",
                "icims": "iCIMS careers site", "taleo": "Taleo career section", "google": "Google Careers board",
                "sitemap": "careers site",
                "hn": "Hacker News hiring thread", "vc": "venture fund's portfolio board"}


def board_words(source: str) -> str:
    """What a kind of board is called to a person: "Workday board", "careers site" (never the key). A system named
    as its key is written with a capital ("Greenhouse board")."""
    return _BOARD_WORDS.get(source) or f"{source.capitalize()} board"


# Sites that list jobs without being the company's own posting: a link there doesn't name the company's board
_LISTING_SITES = ("ziprecruiter.com", "glassdoor.com", "simplyhired.com", "builtin.com", "builtinsf.com",
                  "wellfound.com", "monster.com", "dice.com", "jooble.org", "adzuna.com", "careerbuilder.com",
                  "lensa.com", "workatastartup.com", "ycombinator.com")


def watch_offer(cfg: Config, job: Job, link: str | None, declined: set[str] = frozenset(),
                by_name: bool = True) -> dict | None:
    """What the page offers after a job was added by hand: to watch the company's board, so its future roles come in
    on their own. link: the job's link when it can lead to the board, "" when the board is looked for by the
    company's name (no link given, or LinkedIn, Indeed or a listing site's). entry: the board, when the link names it
    outright (a Greenhouse or Workday job link: the job was read from it) so a click adds it; None when it has to be
    found first. None when the company's board is watched, or the person said no to watching it (`declined`, see
    decline), or when the link can't lead to the board and by_name is off. Never watches anything itself: boards join
    by suggestions.auto_watch's rule, or by the person's click."""
    from .alerts import UNREAD_SITES  # alerts imports this module

    name = job.display_company
    if not company_id(name) or company_id(name) in declined \
            or any(watched(cfg.boards, name, e) for e in posted_on(job) or [""]):
        return None
    link = (link or "").strip()
    host = urlparse(link if "//" in link else f"https://{link}").netloc.lower()
    if not link or not host or any(host == u or host.endswith(f".{u}") for u in (*UNREAD_SITES, *_LISTING_SITES)):
        return {"company": name, "link": "", "entry": None} if by_name else None
    found = sources.detect(link)
    return {"company": name, "link": link, "entry": f"{found[0]}:{found[1]}" if found else None}


def decline(store: Store, name: str) -> str:
    """The person said no to watching a company's board: it isn't offered again (watch_offer), nor suggested.
    Returns the company's id."""
    cid = company_id(name)
    if cid:
        store.note_company(cid, name)
        store.dismiss_unwatched(cid)
    return cid


def declined(store: Store) -> set[str]:
    """The companies whose boards the person said no to (decline), or stopped being suggested."""
    return {r["company"] for r in store.unwatched(dismissed=True) if r["dismissed_at"]}


def dismiss(store: Store, which: str) -> Suggestion:
    """Stop suggesting a company. Its jobs stay tracked."""
    s = find(store, which)
    store.dismiss_unwatched(s.company)
    return s


def titled_on(entry: str, titles: list[str], get=None) -> bool:
    """Is one of these job titles open on that board? Listed only: nothing is read in full."""
    source, _, board = entry.partition(":")
    src = sources.SOURCES.get(source)
    if not src or src.many_companies:
        return False
    titles, want = titles[:TITLES_TRIED], {dupes.title_key(t) for t in titles}
    for title in titles if src.search else titles[:1]:  # a board that lists every role answers for all the titles
        try:
            listed = sources.fetch(source, board, get, search=(title,), wanted=lambda _: False)
        except sources.SourceError:
            return False
        if any(dupes.title_key(j.title) in want for j in listed):
            return True
    return False


def find_job_board(store: Store, s: Suggestion, get=None, page=None):
    """Work out the board a company's jobs are on, and keep it as the one they're on: from its jobs' saved links (see
    look_in_links), from where its jobs link (a careers site on the company's own domain included), else by checking
    that the board found under its name has one of its titles. Robots.txt is kept to, and LinkedIn and Indeed are
    never read, as for any page."""
    from .alerts import UNREAD_SITES, Robots  # alerts imports this module

    if look_in_links(store, s, get, page):
        return
    jobs = [*s.jobs, *s.engaged]
    titles = list(dict.fromkeys(j.listed_title for j in jobs if j.title))  # as a board would list them
    robots = Robots(page)
    for link in dict.fromkeys(j.posting_url or j.url for j in jobs if j.posting_url or j.url):
        host = urlparse(link).netloc.lower()
        if any(host == u or host.endswith(f".{u}") for u in UNREAD_SITES) or not robots.allowed(link):
            continue
        try:
            hits = sources.probe(link, get, page)
        except sources.SourceError:
            continue
        for source, board, listed in hits:
            if listed and titled_on(f"{source}:{board}", titles, get):
                s.entry, s.found_by = f"{source}:{board}", "posting"
                store.set_unwatched_board(s.company, s.entry, s.found_by)
                return
    if s.entry is None:
        look_up(store, s, page)
    long_titles = [t for t in titles if len(dupes.title_key(t)[0].split()) >= GUESS_TITLE_WORDS]
    if s.entry and s.found_by == "name" and long_titles and titled_on(s.entry, long_titles, get):
        s.found_by = "posting"
        store.set_unwatched_board(s.company, s.entry, s.found_by)


# Companies whose boards aren't watched without being asked, however many of their jobs come in: staffing and
# recruiting agencies (their jobs are a client's, posted again under their name) and colleges and universities (a
# board of campus jobs). Told by the name, by an industry the jobs name, or (agencies) by the jobs' text.
_AGENCY_NAME = re.compile(r"\b(?:staff\w*|recruit(?:ing|ment|ers?)|headhunt\w*|personnel|placements?|"
                          r"search (?:group|partners|firm)|workforce (?:solutions|group)|"
                          r"employment (?:agency|services)|\w*talent\w*|teksystems|insight global|"
                          r"robert half|randstad|adecco|kforce|apex systems|aerotek|kelly services|manpower\w*|hays|"
                          r"michael page|motion recruitment|jobot|"
                          r"collabera|beacon hill|harnham|hired|ladders)\b|\(agency\)", re.I)
_COLLEGE_NAME = re.compile(r"\b(?:universit(?:y|ies)|colleges?|community college|school district|public schools|"
                           r"academy|polytechnic|institute of technology)\b", re.I)
_AGENCY_INDUSTRY = re.compile(r"\bstaffing (?:and|&) recruiting\b|\bstaffing agency\b", re.I)
_COLLEGE_INDUSTRY = re.compile(r"\bhigher education\b", re.I)


def agency_named(name: str) -> bool:
    """A staffing or recruiting agency's name ("Initech Staffing", "Globex Talent Partners"), by the name alone."""
    return bool(_AGENCY_NAME.search(name))


def unwatchable(cfg: Config, s: Suggestion) -> str | None:
    """Why auto_watch leaves a company's board alone whatever its jobs: on suggestions.never_watch, marked by you as a
    staffing firm (staffing_firms), a staffing or recruiting agency, or a college or university. None: it may be
    watched."""
    if any(linkedin.same_company(n, s.name) for n in cfg.suggest.never_watch):
        return "on suggestions.never_watch"
    if any(linkedin.same_company(n, s.name) for n in cfg.staffing_firms):
        return "marked by you as a staffing firm"
    industries = " ".join(j.department or "" for j in [*s.jobs, *s.engaged])
    cleared = any(linkedin.same_company(n, s.name) for n in cfg.not_staffing_firms)
    if not cleared and (_AGENCY_NAME.search(s.name) or _AGENCY_INDUSTRY.search(industries) or any(
            staffing_firm(j) for j in s.jobs)):
        return "a staffing or recruiting agency"
    if _COLLEGE_NAME.search(s.name) or _COLLEGE_INDUSTRY.search(industries):
        return "a college or university"
    return None


def worth_watching(cfg: Config, s: Suggestion) -> bool:
    """The rules for watching a company's board without being asked: an application in flight there, an office near
    the person, or suggestions.min_jobs matching jobs; never an agency's or a college's (see unwatchable), unless
    the person applied there."""
    if not s.engaged and unwatchable(cfg, s):
        return False
    return bool(s.engaged) or len(s.jobs) >= cfg.suggest.min_jobs or any(
        excluded_company(j, cfg.filters_for(j).nearby_offices) for j in s.jobs)


def always_named(cfg: Config) -> list[str]:
    """The companies named on suggestions.watch_always that are to be watched: not on never_watch or marked as a
    staffing firm (staffing_firms), which win."""
    return [n for n in cfg.suggest.watch_always
            if not any(linkedin.same_company(n, x) for x in (*cfg.suggest.never_watch, *cfg.staffing_firms))]


def is_always(cfg: Config, name: str) -> bool:
    return any(linkedin.same_company(n, name) for n in always_named(cfg))


def always_suggestion(store: Store, name: str) -> Suggestion:
    """A company on watch_always as `suggest --add` resolves a name: the one recorded (dismissed or not), else a new
    record for it, so that what's found of its board under its name is kept."""
    try:
        return find(store, name)
    except KeyError:
        store.note_company(company_id(name), name)
        return Suggestion(company_id(name), name, None)


def auto_preview(cfg: Config, store: Store, min_jobs: int | None = None, now: datetime | None = None) -> dict:
    """What auto_watch would do with suggestions.min_jobs at `min_jobs` (default: as set), with nothing read from the
    web and nothing added: the companies it would watch, by where their board stands. ready: a board one of their
    jobs is on (added at the next check, AUTO_ADDS a check); to_check: a board guessed from the name, or not looked
    for yet (a check looks, AUTO_LOOKS companies a time, and adds the board only when one of their titles is on it);
    no_board: looked for, and none found. excluded: the ones unwatchable leaves out, with why."""
    if min_jobs is not None:
        cfg = replace(cfg, suggest=replace(cfg.suggest, min_jobs=min_jobs))
    out: dict = {"min_jobs": cfg.suggest.min_jobs, "ready": [], "to_check": [], "no_board": [], "excluded": [],
                 "watch_always": []}
    recorded = {r["company"]: r for r in store.unwatched(dismissed=True)}
    for name in always_named(cfg):
        row = recorded.get(company_id(name))
        if not watched(cfg.boards, name, (row or {}).get("entry") or ""):
            out["watch_always"].append({"company": name, "matching_jobs": len((row or {}).get("jobs", [])),
                                        "board": (row or {}).get("entry") or None})
    for s in suggestions(cfg, store, limit=0, now=now):
        if watched(cfg.boards, s.name, s.entry or "") or is_always(cfg, s.name):
            continue
        if not s.engaged and (why := unwatchable(cfg, s)):
            if len(s.jobs) >= cfg.suggest.min_jobs:
                out["excluded"].append({"company": s.name, "why": why, "matching_jobs": len(s.jobs)})
            continue
        if not worth_watching(cfg, s):
            continue
        item = {"company": s.name, "matching_jobs": len(s.jobs), "board": s.entry or None}
        group = ("ready" if s.entry and s.found_by == "posting" else "no_board" if s.entry == "" else "to_check")
        out[group].append(item)
    return out


def preview_text(p: dict, sample: int = 15) -> str:
    groups = (("ready", "would be added (one of their jobs is on the board)"),
              ("to_check", "would be looked into (board guessed from the name, or not looked for yet)"),
              ("no_board", "have no board found"),
              ("watch_always", "would be watched whatever their jobs (suggestions.watch_always)"),
              ("excluded", "are left out"))
    n = sum(len(p[g]) for g in ("ready", "to_check", "no_board", "watch_always"))
    out = [f"auto_watch with min_jobs {p['min_jobs']}: {n} compan{'y' if n == 1 else 'ies'} worth watching, nothing "
           "added (a preview)."]
    for g, label in groups:
        rows = p[g]
        if not rows:
            continue
        out.append(f"\n{len(rows)} {label}:")
        for r in rows[:sample]:
            out.append(f"  {r['company']}" + (f"  ({r['why']})" if g == "excluded" else
                                              f"  {r['board']}" if r.get("board") else ""))
        if len(rows) > sample:
            out.append(f"  ... and {len(rows) - sample} more (--format json lists them)")
    return "\n".join(out)


def auto_watch(cfg: Config, store: Store, get=None, page=None,
               now: datetime | None = None) -> tuple[Config, list[Suggestion]]:
    """suggestions.auto_watch: add the boards of the companies worth watching (see worth_watching) when one of their
    jobs is on the board, best first: up to AUTO_ADDS a check, looking into up to AUTO_LOOKS companies, each at most
    once every AUTO_RETRY. The watchlist is rewritten as add_board does, the old one kept as .bak; a dismissed
    company is left alone. Returns the watchlist as it now is and the companies added."""
    if not cfg.suggest.auto_watch:
        return cfg, []
    now, added, looked = now or datetime.now(UTC), [], 0
    for s in suggestions(cfg, store, limit=0, now=now):
        if len(added) >= AUTO_ADDS:
            break
        if not worth_watching(cfg, s) or watched(cfg.boards, s.name, s.entry or ""):
            continue
        due = not s.looked_at or now - datetime.fromisoformat(s.looked_at) >= AUTO_RETRY
        if s.found_by != "posting" and due and looked < AUTO_LOOKS:
            looked += 1
            find_job_board(store, s, get, page)
            store.set_unwatched_looked(s.company)
        if s.entry and s.found_by == "posting" and not watched(cfg.boards, s.name, s.entry):
            cfg = config.add_board(cfg.path, s.entry, s.board_name)
            added.append(s)
    # The companies the person named: the same, with no matching job needed, and a board found under the name counts
    # (they asked for this company, as `suggest --add` does)
    for name in always_named(cfg):
        if len(added) >= AUTO_ADDS:
            break
        s = always_suggestion(store, name)
        if watched(cfg.boards, s.name, s.entry or "") or watched(cfg.boards, name):
            continue
        due = not s.looked_at or now - datetime.fromisoformat(s.looked_at) >= AUTO_RETRY
        if not s.entry and due and looked < AUTO_LOOKS:
            looked += 1
            s.entry = None  # looked for before and none found: once a week again
            find_job_board(store, s, get, page)
            store.set_unwatched_looked(s.company)
        if s.entry and not watched(cfg.boards, s.name, s.entry):
            cfg = config.add_board(cfg.path, s.entry, s.board_name)
            added.append(s)
    return cfg, added


def why_watched(cfg: Config, s: Suggestion) -> str:
    """Why auto_watch added a company's board, for the Activity tab."""
    if is_always(cfg, s.name):
        return "on suggestions.watch_always"
    if s.engaged:
        return "you applied there"
    if any(excluded_company(j, cfg.filters_for(j).nearby_offices) for j in s.jobs):
        return "an office near you"
    return f"{len(s.jobs)} matching job{'s' if len(s.jobs) != 1 else ''}"


def text(found: list[Suggestion]) -> str:
    if not found:
        return ("No companies to suggest: none of the jobs from alerts, `add` or HN posts that pass your filters are "
                "from a company you don't watch.")
    out = ["Companies to watch: their jobs came in from alerts, `add` or HN posts, and their board isn't on your "
           "watchlist."]
    for s in found:
        n = len(s.jobs)
        out.append(f"\n{s.name}: " + (f"{n} matching job{'s' if n != 1 else ''}, the latest on {s.last_seen}" if n
                                      else f"last seen {s.last_seen}"))
        if s.engaged:
            out.append(f"  you applied to: {' · '.join(dict.fromkeys(j.title for j in s.engaged))} "
                       "(watch it to catch a repost)")
        if s.entry:
            how = "one of its jobs is there" if s.found_by == "posting" else "found under its name: check it's theirs"
            out.append(f"  board: {s.entry}  ({how})  {s.careers}")
        else:
            out.append("  board: none found under its name" if s.entry == "" else "  board: not looked for yet")
        out.append(f"  e.g. {' · '.join(s.sample_titles)}")
        out.append(f"  {s.command}")
    out.append("\nNot interested in one: jobwatch suggest --dismiss NAME")
    return "\n".join(out)
