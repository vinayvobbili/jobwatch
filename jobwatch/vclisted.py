"""What a VC portfolio board itself lists for one company, read as far as the list goes: to tell a role the fund's
board lacks from one jobwatch's reader left out (see sources.fetch_vc, which keeps only the newest)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from . import sources
from .suggest import company_id

PAGES = 100  # of a list read newest first


def listed(board: str, company: str, get=None, pages: int = PAGES) -> tuple[list[dict], int]:
    """(the company's roles as the board lists them: title, posted, url; how many roles were read in all)."""
    host, url = sources._vc_board(board)
    visit = sources._Visit(get)
    _, allows = sources._site_robots(host, visit.text)

    def allowed(link: str) -> None:
        if not allows(link):
            raise sources.SourceError(f"{host}'s robots.txt doesn't allow reading {link}")

    def read(link: str) -> str:
        allowed(link)
        return visit.text(link)

    want, seen, mine = company_id(company), set(), []
    for rows, _ in sources._vc_pages(url, read(url), visit, read, allowed, (company,), pages):
        for row in rows:
            job = sources._vc_job(row, board)
            if not job or job.key in seen:
                continue
            seen.add(job.key)
            if company_id(job.display_company) == want:
                mine.append({"title": job.title, "posted": job.posted, "url": job.url})
    return sorted(mine, key=lambda r: r["posted"] or datetime.min.replace(tzinfo=UTC), reverse=True), len(seen)


def text(board: str, company: str, rows: list[dict], total: int, now: datetime | None = None) -> str:
    oldest = (now or datetime.now(UTC)) - timedelta(days=sources.VC_NEW_DAYS)
    out = [f"{board}: {len(rows)} roles listed for {company}, of {total} read"]
    for r in rows:
        day = f"{r['posted']:%Y-%m-%d}" if r["posted"] else "no date"
        old = "  (older than a check keeps)" if r["posted"] and r["posted"] < oldest else ""
        out.append(f"  {day}  {r['title']}{old}\n      {r['url']}")
    return "\n".join(out)
