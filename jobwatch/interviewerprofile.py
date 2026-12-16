"""An interviewer's role from their LinkedIn profile, read in the person's own browser by the extension's "Read this
profile" (chrome-extension/profile-read.js) and passed in: jobwatch never fetches linkedin.com. The page's text gives
their current role (profile.roles; the headline when the Experience part isn't on the page); the model judges what
that title makes them (interviewer.read_text, the job words when no model answers). The role is kept for every open
application whose rounds name them (by name, or by the profile link kept for them), with source "profile"; the
page's text is not kept.
"""
from __future__ import annotations

import re

from . import interviewer, interviewerdb, profile
from .contacts import link_keys, profile_key
from .store import ENDED, STAGES

MAX_TEXT = 60_000  # of the page text read


def current_role(headline: str, text: str) -> tuple[str, str]:
    """(title, company) now: the Experience part's role that runs to Present (else its newest), else the headline
    ("Talent Acquisition Advisor at Globex")."""
    found = profile.roles(text or "")
    now = next((r for r in found if r.end.strip().lower() == "present"), found[0] if found else None)
    if now:
        return now.title.strip(), now.company.strip()
    head = " ".join((headline or "").split())
    title, _, company = head.partition(" at ")
    return re.split(r"\s+[|•·]\s+", title)[0].strip(), re.split(r"\s+[|•·]\s+", company)[0].strip()


def matches(store, name: str, url: str) -> list[tuple]:
    """(job, rec, name as the round has it) for each open application whose rounds name this person, by their name
    or the profile link kept for them."""
    want, slug = link_keys(name, "x")[1], profile_key(url or "")
    linked = {(p["company"], link_keys(p["name"], "x")[1]) for p in store.profile_links()
              if slug and profile_key(p["url"]) == slug}
    out = []
    rounds = store.rounds_for(None)
    for job, rec in store.applications():
        if rec["status"] not in STAGES or rec["status"] in ENDED or job.key not in rounds:
            continue
        for nk, p in interviewer.names_of(rounds[job.key], job.display_company).items():
            if nk == want or (job.display_company, nk) in linked:
                out.append((job, rec, p["name"]))
    return out


def read(cfg, store, body: dict) -> dict:
    """POST /ext/interviewer-profile: {name, headline, text, url} from the profile tab. Keeps the role for each
    application whose rounds name them; says which, or that none does."""
    name = " ".join(str(body.get("name") or "").split())
    if not name:
        raise ValueError("the profile's name wasn't found on the page: open their LinkedIn profile and try again")
    headline, text = str(body.get("headline") or ""), str(body.get("text") or "")[:MAX_TEXT]
    title, company = current_role(headline, text)
    found = matches(store, name, str(body.get("url") or ""))
    if not title:
        return {"name": name, "title": "", "kind": "unknown", "matched": [],
                "message": f"{name}'s profile shows no current title: nothing was kept"}
    said = f"{name}\n{title}" + (f" at {company}" if company else "")
    read_by, by = interviewer.read_text(cfg, store, [name], said, ask_model=True)
    kind = read_by[0]["kind"] if read_by else interviewer.kind_from_title(title)
    kept = []
    for job, _rec, as_named in found:
        interviewerdb.set_role(store, as_named, job.display_company, title, "", kind, "profile", by)
        kept.append({"key": job.key, "company": job.display_company, "title": job.title})
    label = interviewer.KIND_LABEL[kind].lower()
    if kept:
        where = ", ".join(sorted({k["company"] for k in kept}))
        message = f"{name}: {title} ({label}). Kept for {where}."
    else:
        message = (f"{name}: {title} ({label}). No open application's rounds name {name}: add them to a round "
                   "first, then read the profile again.")
    return {"name": name, "title": title, "company": company, "kind": kind, "label": interviewer.KIND_LABEL[kind],
            "matched": kept, "message": message}
