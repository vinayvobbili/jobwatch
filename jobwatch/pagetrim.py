"""`jobwatch trim-pages`: saved posting texts that run on into a job site's own sidebar and footer (a page read while
its lower sections were still loading), listed, and cut with --apply.

New text is cut as it is stored (text.without_site_chrome); this cleans what was kept before. Applying changes the
text alone (the key, status, notes and fit score stay), in the job and in the posting kept with an application, after
a copy of the database."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from . import prune
from .package import POSTING
from .store import Store
from .text import without_site_chrome


@dataclass
class Found:
    key: str
    company: str
    title: str
    status: str
    cut: int  # characters of the site's own text after the posting


def plan(store: Store) -> list[Found]:
    """The jobs whose saved text holds a site's own footer. Changes nothing."""
    out = []
    for job, rec in store.iter_jobs(include_closed=True):
        if cut := len(job.description) - len(without_site_chrome(job.description)):
            out.append(Found(job.key, job.display_company, job.title, rec["status"], cut))
    return sorted(out, key=lambda f: (f.company.lower(), f.key))


def apply(store: Store, found: list[Found]) -> str | None:
    """Cut each of `found`'s texts. Returns where the copy of the database made first is, or None when there was
    nothing to cut."""
    if not found:
        return None
    copy = prune.copy_before(store)
    for f in found:
        job, _ = store.find(f.key)
        store.replace_text(job.key, without_site_chrome(job.description))
        kept = store.package(job.key).dir / POSTING
        if kept.is_file():  # the posting kept with an application: its saved day stays, the site's text goes
            kept.write_text(without_site_chrome(kept.read_text(encoding="utf-8")).rstrip() + "\n", encoding="utf-8")
    store.log("mail", f"Cut a job site's own sidebar and footer off {len(found)} saved posting"
              f"{'s' * (len(found) != 1)}", detail=[f"{f.company}: {f.title}" for f in found],
              jobs=[f.key for f in found])
    return str(copy)


def to_dict(found: list[Found], applied: bool, copy: str | None = None) -> dict:
    return {"applied": applied, "copy": copy, "jobs": [asdict(f) for f in found]}


def text(found: list[Found], applied: bool, copy: str | None = None) -> str:
    """What `jobwatch trim-pages` prints."""
    if not found:
        return "No saved posting text holds a job site's footer."
    out = [f"{f.company}: {f.title} ({f.status}): {f.cut:,} characters  `{f.key}`" for f in found]
    n = f"{len(found)} saved posting{'s' * (len(found) != 1)}"
    out.append(f"Cut {n}. Copy of the database: {copy}" if applied
               else f"Nothing was changed: --apply cuts {n}, after a copy of the database.")
    return "\n".join(out)
