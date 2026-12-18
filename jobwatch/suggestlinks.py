"""A company's board from links already saved with its jobs (see suggest.py), before anyone is asked for one.

A job that came in from a job site has that site's link, which is never read, but its second link or its posting
text often holds the company's own job link ("apply at https://..."). Only links to a supported board count, and
a board is taken only when it's verifiably the company's: the linked posting or one of its open roles is a tracked
job, or the board names the company as the employer. A posting can link to another company's board (a client, a
partner), and watching that would pull in all of its jobs.
"""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse

from . import dupes, linkedin, sources
from .models import Job
from .store import Store

LINKS_TRIED = 5  # a company's saved board links tried, at most: each takes a request or two
_URL = re.compile(r"https?://[^\s<>()\[\]\"']+[^\s<>()\[\]\"'.,;:!?]")


def board_links(store: Store, jobs: list[Job]) -> list[str]:
    """The links to supported boards saved with these jobs: their own links, second links, and the ones in their
    posting text. A link to LinkedIn, Indeed or any other site that's no board is left out."""
    second = store.second_links([j.key for j in jobs])
    out: dict[str, None] = {}
    for job in jobs:
        for link in (job.posting_url, job.url, second.get(job.key, ""), *_URL.findall(job.description or "")):
            found = sources.detect(link) if link else None
            src = sources.SOURCES.get(found[0]) if found else None
            if src and not src.many_companies and not _unread(link):
                out[link] = None
    return list(out)[:LINKS_TRIED]


def mark(links: list[str]) -> str:
    """What's kept on a company with no board once these links didn't give one, so they aren't read again until
    there are others."""
    return "links:" + hashlib.sha1("\n".join(sorted(links)).encode()).hexdigest()[:12]


def _unread(link: str) -> bool:
    host = urlparse(link).netloc.lower()
    return any(host == u or host.endswith(f".{u}") for u in sources.UNREAD_SITES)


def _theirs(company: str, link: str, titles: list[str], get) -> str | None:
    """The board a link is on (source:board) when it's verifiably this company's, else None."""
    from .suggest import GUESS_TITLE_WORDS, titled_on  # suggest imports this module

    source, board = sources.detect(link)
    entry = f"{source}:{board}"
    try:
        posted = sources.posting(link, get)
    except sources.SourceError:  # taken down, or unreadable: the board's other roles may still tell
        posted = None
    # The very job: any title will do, since the link came with it
    if posted and dupes.title_key(posted.title) in {dupes.title_key(t) for t in titles}:
        return entry
    long_titles = [t for t in titles if len(dupes.title_key(t)[0].split()) >= GUESS_TITLE_WORDS]
    if long_titles and titled_on(entry, long_titles, get):
        return entry
    try:
        listed = sources.fetch(source, board, get, wanted=lambda _: False, cap=sources.PROBE_CAP)
    except sources.SourceError:
        return None
    # A board that only gives its own address as the employer (a pod code) names nobody
    owners = {j.company_name for j in listed if j.company_name not in ("", j.company, j.company.partition(".")[0])}
    return entry if owners and all(linkedin.same_company(company, o) for o in owners) else None


def find_in_links(company: str, links: list[str], titles: list[str], get=None, page=None) -> str | None:
    """The company's board (source:board) from the first of these links that is verifiably on it, else None.
    robots.txt is kept to for each link's site."""
    from .alerts import Robots  # alerts imports suggest, which imports this module

    robots = Robots(page)
    for link in links:
        if robots.allowed(link) and (entry := _theirs(company, link, titles, get)):
            return entry
    return None
