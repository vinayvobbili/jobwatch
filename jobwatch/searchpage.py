"""A careers site (a `sitemap:` board) whose sitemap lists no job pages, read from its job search page instead.

Such a site renders its results on the server at /job-search/, a page at a time (?spage=2), each result a link to
/jobdetail/?jobId=<number> holding the title and "Department | City, ST; City, ST". The whole list is read (no
keyword is asked for), the titles are matched here, and only new matching roles are read from their pages, which
carry schema.org JobPosting markup. Two things that markup gets wrong are taken from the page itself: it names only
the first of the posting's places, and a link to a closed job answers with another job's page."""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urljoin, urlparse

from .models import Job
from .text import html_to_text, split_locations

SEARCH_PATH = "/job-search/"
PAGE_PARAM = "spage"
PAGES = 150  # result pages read at most

_ANCHOR = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*["']([^"']+)["'][^>]*>(.*?)</a>""", re.I | re.S)
_TITLE = (re.compile(r"<(h[1-6])\b[^>]*>(.*?)</\1>", re.I | re.S),
          re.compile(r"""<(\w+)\b[^>]*\bclass\s*=\s*["'][^"']*(?<![\w-])h[1-6](?![\w-])[^"']*["'][^>]*>(.*?)</\1>""",
                     re.I | re.S))
_DEPARTMENT_PLACES = re.compile(r">([^<>|]*)\|([^<>]*)<")
_TOTAL = re.compile(r"([\d,]+)\s*(?:</[^>]+>\s*)?results\b", re.I)
_PAGE_ID = re.compile(r"""\bid\s*=\s*["'][\w-]*job-?id["'][^>]*>\s*(\d+)\s*<""", re.I)
_PAGE_PLACES = re.compile(r"""<(\w+)\b[^>]*\bid\s*=\s*["'][\w-]*job-?location["'][^>]*>|"""
                          r"""<(\w+)\b[^>]*\bid\s*=\s*["']jd-location["'][^>]*>""", re.I)
_DATE = "%b %d, %Y"


def job_id(url: str) -> str | None:
    """The number in a link to one job's page, /jobdetail/?jobId=123; None for any other link."""
    parsed = urlparse(url if "//" in url else f"https://{url}")
    parts = [p.lower() for p in parsed.path.split("/") if p]
    if not parts or parts[-1] not in ("jobdetail", "job-detail"):
        return None
    return next((v for k, v in parse_qsl(parsed.query) if k.lower() == "jobid" and v.isdigit()), None)


def cards(page: str, url: str) -> list[tuple[str, str, str, str, str]]:
    """(id, title, link, department, places) for each result on a search page; `places` as written, "; " apart."""
    found = []
    for href, inner in _ANCHOR.findall(page):
        link = urljoin(url, html.unescape(href))
        if not (pid := job_id(link)) or urlparse(link).netloc.lower() != urlparse(url).netloc.lower():
            continue
        heading = next((m.group(2) for p in _TITLE if (m := p.search(inner))), inner)
        title = " ".join(html_to_text(heading).split())
        m = _DEPARTMENT_PLACES.search(inner)
        department, places = (" ".join(html.unescape(g).split()) for g in m.groups()) if m else ("", "")
        if title:
            found.append((pid, title, link, department, places))
    return found


def page_id(page: str) -> str:
    """The job number the posting's page shows ("" when it shows none)."""
    m = _PAGE_ID.search(page)
    return m.group(1) if m else ""


def page_places(page: str) -> list[str]:
    """Every place the posting's page lists ("City, ST; City, ST"); [] when it has no such list."""
    m = _PAGE_PLACES.search(page)
    if not m:
        return []
    return _places(page[m.end():].partition("<")[0])


def posted(value) -> datetime | None:
    """A posting date written "Dec 1, 2026"."""
    try:
        return datetime.strptime(str(value or "").strip(), _DATE).replace(tzinfo=UTC)
    except ValueError:
        return None


def _places(*written: str) -> list[str]:
    return split_locations(*(p.strip() for w in written for p in html.unescape(w).split(";") if p.strip()))


def listing(host: str, get, allows: Callable[[str], bool], keep: Callable[[str], bool],
            cap: int) -> tuple[dict[str, dict], int, bool, str]:
    """(roles by id, results read, cut, stopped) from the site's search page. A role listed on several results (its
    places split between them) is one role with them all. `cut`: `cap` matching roles were found with results
    still unread. `stopped`: why the list ended short of the count the site gives ("" when it didn't). A site with
    no search page, or no results on it, has none read."""
    from .sources import NotFound, SourceError, _page_title
    roles: dict[str, dict] = {}
    seen: set[tuple[str, str]] = set()
    results, total, end = 0, 0, ""
    for number in range(1, PAGES + 1):
        url = f"https://{host}{SEARCH_PATH}" + (f"?{PAGE_PARAM}={number}" if number > 1 else "")
        if not allows(url):
            return roles, results, False, f"robots.txt doesn't allow {url}" if results else ""
        try:
            page = get(url) or ""
        except NotFound as e:
            end = str(e)
            break
        except SourceError as e:
            if not results:
                raise
            return roles, results, False, str(e)
        found = cards(page, url)
        if not found:
            end = f"page {number} ({_page_title(page)}, {len(page):,} characters) had no results"
            break
        if not total and (m := _TOTAL.search(page)):
            total = int(m.group(1).replace(",", "") or 0)
        new = [c for c in found if (c[0], c[4]) not in seen]
        if not new:
            return roles, results, False, f"page {number} ({_page_title(page)}) repeated earlier results"
        for pid, title, link, department, places in new:
            seen.add((pid, places))
            if not keep(title) or not allows(link):
                continue
            role = roles.setdefault(pid, {"title": title, "link": link, "department": department, "places": []})
            role["places"].append(places)
        results += len(found)
        if total and results >= total:
            return roles, results, False, ""
        if len(roles) >= cap:
            return roles, results, True, ""
    else:
        return roles, results, False, f"the {PAGES}-page limit"
    return roles, results, False, f"{results:,} of {total:,} results; {end}" if results < total else ""


def fetch(board: str, host: str, get, allows: Callable[[str], bool], search=(), wanted=None, known=None,
          cap: int = 0) -> list[Job] | None:
    """The roles the search page lists whose titles have one of the `search` terms' words (all of them, with no
    terms), as fetch_sitemap gives them. None when the site has no search page that lists any role."""
    from .sources import (
        SEARCH_CAP,
        SITEMAP_WORKERS,
        Listed,
        Partial,
        _details,
        _sitemap_company,
        _sitemap_read,
        _title_has,
        _unread_if_refused,
    )
    cap = cap or SEARCH_CAP
    roles, results, cut, stopped = listing(host, get, allows, lambda t: not search or _title_has(t, search), cap)
    if not results:
        return None

    def job(item) -> Job:
        pid, role = item
        key = f"sitemap:{board}:{pid}"
        if known and key in known and known[key].description:
            return known[key]
        j = Job(source="sitemap", company=board, id=pid, title=role["title"], url=role["link"],
                company_name=_sitemap_company(host), department=role["department"] or None,
                locations=_places(*role["places"]))
        if wanted and not wanted(j.title):
            return j

        def read() -> Job:
            listed = list(j.locations)
            read_job = _sitemap_read(j, get)
            read_job.locations = split_locations(*listed, *read_job.locations)
            return read_job
        return _unread_if_refused(read, j)

    items = list(roles.items())
    jobs = _details(items[:cap], job, SITEMAP_WORKERS)
    if stopped and cap >= SEARCH_CAP:
        raise Partial(f"{host}: read {len(jobs):,} matching roles from its search page, then stopped ({stopped})", jobs)
    if cut or len(items) > cap:
        return Listed(jobs, (f"sitemap:{board}:{pid}" for pid, _ in items[cap:]), cut=cut)
    return jobs


def _count_saved(paths: list[str]) -> None:
    """`python -m jobwatch.searchpage PAGE.html ...`: what each saved search page reads as, to see why a site's
    count and jobwatch's differ."""
    from pathlib import Path
    for path in paths:
        page = Path(path).read_text(errors="replace")
        found = cards(page, "https://careers.example.com/job-search/")
        linked = [a for a in re.findall(r"""href=["']([^"']*)["']""", page) if "jobdetail" in a.lower()]
        read = {c[2] for c in found}
        base = "https://careers.example.com/job-search/"
        unread = [a for a in linked if urljoin(base, html.unescape(a)) not in read]
        print(f"{path}: {len(found)} results read, {len(linked)} job links",
              f"; not read: {unread}" if unread else "", sep="")


if __name__ == "__main__":
    import sys
    _count_saved(sys.argv[1:])
