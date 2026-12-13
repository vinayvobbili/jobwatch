"""TalentBrew (Radancy) careers sites, read as `sitemap:` boards: what their job links and pages say that the
common sitemap reading misses.

A job link is /job/<city>/<title-slug>/<organization>/<id>. The page's JobPosting markup names a department, not
the employer, as the hiring organization, and leaves out that the job can be done from home: both are elsewhere
on the page."""

from __future__ import annotations

import html
import re
from urllib.parse import urlparse

_TELECOMMUTE = re.compile(r'"IsTelecommute"\s*:\s*"Yes"')
_OG_TITLE = re.compile(r"""<meta\s+property=["']og:title["']\s+content=["']([^"']*)["']""", re.I)


def job_link(url: str) -> tuple[str, str] | None:
    """(id, title slug) of a TalentBrew job link; None for any other link."""
    parts = [p for p in urlparse(url if "//" in url else f"https://{url}").path.split("/") if p]
    for i, part in enumerate(parts):
        if part.lower() == "job" and len(parts) == i + 5 and parts[i + 3].isdigit() and parts[i + 4].isdigit():
            return parts[i + 4], parts[i + 2]
    return None


def is_page(page: str) -> bool:
    return "talentbrew" in page


def remote(page: str) -> bool:
    """Whether a TalentBrew job page marks its job as one that can be done from home."""
    return is_page(page) and bool(_TELECOMMUTE.search(page))


def employer(page: str) -> str:
    """The employer a TalentBrew job page names in its social title ("Security Analyst at Initech"), or ""."""
    if not is_page(page) or not (m := _OG_TITLE.search(page)):
        return ""
    _, at, name = html.unescape(m.group(1)).rpartition(" at ")
    return name.strip() if at else ""
