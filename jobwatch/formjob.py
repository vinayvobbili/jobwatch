"""Telling an application form's job by the company and title the page shows, when its address names no job jobwatch
keeps (autofill.match's "name" step), and keeping the answer on the job so the form's address alone finds it again.

A company often posts one title several times (one per team or place). Of the open jobs with the page's name, the one
queued or applied to is the one being applied to, as when a link names several (Store.with_url); a job skipped or
never looked at is not. When that still leaves more than one, nothing is guessed: the extension shows them and the
person says which (POST /ext/choose). Either way, on a supported board the form's address is kept in the job's note
(Store.FORM_NOTE), where Store.with_req finds it on every later step, even one that shows no company or title."""

from __future__ import annotations

from urllib.parse import urlparse

from . import linkedin, sources
from .models import Job
from .store import FORM_NOTE, MANUAL, STAGES, Store

ACTIVE = ("queued", *STAGES)


def on_board(job: Job, board: tuple[str, str]) -> bool:
    """Whether the job is kept from this (source, board), or added by hand with a link to a posting on it."""
    ref = (job.source, job.company) if job.source != MANUAL else sources.posting_ref(job.url or "")
    return bool(ref) and tuple(ref[:2]) == board


def named(store: Store, company: str, title: str, board: tuple[str, str] | None = None) -> list[tuple[Job, dict]]:
    """The open jobs at this company with this title (the same words, what's in brackets aside). `board`: the
    (source, board) of the page's own posting; a job of that board with the name is another opening there, so then
    none is offered at all."""
    if not (company.strip() and title.strip()):
        return []
    like = [(j, r) for j, r in store.open_at(linkedin.company_names(company)[-1])
            if linkedin.same_company(j.display_company, company)
            and any(linkedin.same_words(t, title) for t in j.titles)]
    return [] if board and any(on_board(j, board) for j, _ in like) else like


def by_name(store: Store, company: str, title: str, board: tuple[str, str] | None = None) -> tuple[Job, dict] | None:
    """The one job `named` gives, or of several the one queued or applied to; None when that is still not one."""
    like = named(store, company, title, board)
    if len(like) > 1:
        like = [(j, r) for j, r in like if r["status"] in ACTIVE]
    return like[0] if len(like) == 1 else None


def _ref(url: str) -> tuple[str, str, str] | None:
    """The (source, board, posting id) the address names on a supported board, else None."""
    ref = sources.posting_ref(url)
    return tuple(ref[:3]) if ref and ref[1] and ref[2] else None


def _link(url: str) -> str:
    return url.strip().split("#")[0].split("?")[0]


def keep(store: Store, key: str, url: str) -> bool:
    """Keep the form's address (a posting on a supported board) in the job's note, so Store.with_req tells the job
    by it from now on. False when the address names no such posting, or already finds this job."""
    ref = _ref(url)
    if not ref:
        return False
    found = store.with_req(*ref)
    if found and found[0].key == key:
        return False
    store.add_note(key, f"{FORM_NOTE}{_link(url)}")
    return True


def opened(store: Store, key: str, url: str) -> tuple[Job, dict, str] | None:
    """The job the person opened this page for: its Apply button on jobwatch's page opened the tab (the extension says
    which job, `key`), so a form on any host belongs to it, even one whose address and words name no job jobwatch
    keeps (an applicant-profile page behind a company's own login). Its address is kept in the job's note (`adopt`),
    so every later step and Submit find the job by the address alone. None for a key jobwatch doesn't have, or a page
    that isn't an https form (jobwatch's own page, LinkedIn, Indeed)."""
    try:
        job, rec = store.find(key)
    except KeyError:
        return None
    if not adopt(store, job.key, url):
        return None
    return job, rec, "opened"


def adopt(store: Store, key: str, url: str) -> bool:
    """Keep the form's address (any https page that is not LinkedIn's or Indeed's) in the job's note, so
    Store.with_form_link tells the job by it from now on: without its query (a later step, or the same form with other
    tracking words, finds it) and, when the query is what tells two jobs' forms apart, with it too. True when the
    page is one a job may be kept for (also when its address was kept already)."""
    full = url.strip().split("#")[0]
    bare = _link(url)
    if not bare.startswith("https://") or urlparse(bare).netloc.lower().endswith(("linkedin.com", "indeed.com")):
        return False
    for link in dict.fromkeys([bare, full]):
        found = store.with_form_link([link])
        if not (found and found[0].key == key):
            store.add_note(key, f"{FORM_NOTE}{link}")
    return True


def choices(store: Store, url: str, company: str, title: str) -> list[dict]:
    """The jobs a form on a supported board could be for when its name fits several and none is queued or applied
    to alone: [{key, title, company, status, where}] for the person to pick from. [] otherwise (a page that names
    no posting keeps nothing, so it is offered no choice)."""
    ref = _ref(url)
    like = named(store, company, title, ref[:2]) if ref else []
    if len(like) < 2 or by_name(store, company, title, ref[:2]):
        return []
    return [{"key": j.key, "title": j.title, "company": j.display_company, "status": r["status"],
             "where": "; ".join(j.locations[:2]) + (f" +{len(j.locations) - 2}" if len(j.locations) > 2 else "")}
            for j, r in like]


def ambiguous(n: int, company: str, title: str) -> str:
    return (f"jobwatch has {n} open jobs at {company} named {title}: choose which one this form is for on the "
            "resume card")


def choose(store: Store, body: dict) -> dict:
    """What POST /ext/choose does: the person said which job the form at `url` is for (`key`, one of `choices`). Its
    address is kept on that job (see `keep`). ValueError for a key that isn't one of them."""
    url, key = str(body.get("url") or ""), str(body.get("key") or "")
    company, title = str(body.get("company") or ""), str(body.get("title") or "")
    if key not in {c["key"] for c in choices(store, url, company, title)}:
        raise ValueError("that job isn't one this form could be for: scan the form again")
    keep(store, key, url)
    job = store.find(key)[0]
    return {"key": key, "said": f"This form is for {job.display_company}: {job.title} ({key}), kept on the job"}
