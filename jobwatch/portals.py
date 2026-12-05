"""The weekly portal check. A company that rejects an application does not always send an email: its applicant portal
(a Workday candidate home, MyGreenhouse) can say "Process Completed" or "Not selected" while the inbox stays empty.
This lists the applications still open here, grouped by the portal that holds each, with the link to open and what to
look for. It reads only what jobwatch already keeps (job links, ids, dates): no network, no sign-in, nothing stored."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlparse

from . import sources
from .models import Job
from .quiet import snoozed_until
from .report import HIDDEN, follow_kind
from .store import MANUAL, OPEN

GREENHOUSE_HOME = "https://my.greenhouse.io/applications"
MARK_HINT = 'jobwatch mark rejected KEY --add-note "Portal shows it closed" --next none --follow-up none'

# What to look for in each kind of portal, in the order the groups are listed.
LOOK = {
    "workday": "Sign in to the company's candidate home and open My Applications. The Inactive tab, or a status of "
               "\"Process Completed\", means it is closed; Active with a stage (Review, Interview) means it is not.",
    "greenhouse": "Open MyGreenhouse and read the Status column: \"Not selected\" or \"Closed\" means it is over; "
                  "\"In review\" or \"Interviewing\" means it is not.",
    "icims": "Sign in on the careers site and open your profile's Submissions: a status of \"Not selected\", "
             "\"Closed\" or \"Position filled\" means it is over.",
    "lever": "Lever has no applicant account: the answer comes by email. Open the posting; if it is gone, the "
             "opening is closed.",
    "ashby": "Ashby has no applicant account: the answer comes by email. Open the posting; if it is gone, the "
             "opening is closed.",
    "other": "Open the application's own link or the company's careers site: a status of closed or not selected, "
             "or a posting that is gone, means it is over.",
}
LABELS = {"workday": "Workday", "greenhouse": "Greenhouse", "icims": "iCIMS", "lever": "Lever", "ashby": "Ashby",
          "other": "Other"}

_WORKDAY_REQ = re.compile(r"_([A-Za-z]{0,4}-?\d{4,}(?:-\d{1,2})?)/?$")
_COPY_SUFFIX = re.compile(r"^(.*\d{4,})-\d{1,2}$")  # R0123456-1: the posting's copy; the portal shows R0123456
_NAMED_REQ = re.compile(r"\b(?:req(?:uisition)?\.?(?:\s*(?:id|#|number|no\.?))?|job\s*(?:id|#|number|no\.?))"
                        r"\s*[:#-]?\s*([A-Za-z]{0,4}[-_]?\d{4,})\b", re.I)
_SHAPED_REQ = re.compile(r"(?<![A-Za-z0-9])((?:R|JR|REQ|WD|P)-?\d{4,})(?![A-Za-z0-9])")


_ASK = object()


def _where(job: Job, store, linked=_ASK) -> tuple[str, str] | None:
    """(source, board) of the board that holds the application: the job's own, or for one added by hand, the board
    its link is on, else of the posting it is linked to by requisition id. linked: store.linked(job) when the caller
    has it already (None for no posting), so it isn't looked up again."""
    if job.source != MANUAL:
        return job.source, job.company
    for url in (job.url, getattr(store.linked(job) if linked is _ASK else linked, "url", "")):
        if url and (found := sources.detect(url)):
            return found
    return None


def req_id(job: Job, source: str) -> str:
    """The posting id as the portal shows it: a Workday requisition (P748680, R0123456; a copy's "-1" left off), a
    Greenhouse job id, an iCIMS id. For a job added by hand, read from its link or title. "" when it has none."""
    if job.source != MANUAL:
        base = job.id
    else:
        base = ""
        if source == "workday" and (m := _WORKDAY_REQ.search(job.url.split("?")[0])):
            base = m.group(1)
        elif job.url and (found := sources._posting_id(source, job.url)):
            base = found
        elif m := _NAMED_REQ.search(job.title) or _SHAPED_REQ.search(job.title):
            base = m.group(1)
    if source == "workday" and (m := _COPY_SUFFIX.match(base)):
        base = m.group(1)
    return base


def _portal(source: str | None, board: str | None, url: str = "") -> tuple[str, str, str | None]:
    """(kind, portal id, link to open) for a board. Several applications at one Workday tenant or one iCIMS site share
    a portal; Greenhouse's is one for every company. Lever and Ashby have no applicant account; any other job is
    grouped by the site its link is on (LinkedIn, a company's careers site), and that site is the link."""
    if source == "workday":
        tenant = board.partition("/")[0]
        return "workday", f"workday:{tenant}", sources.careers_url("workday", board) + "/userHome"
    if source == "greenhouse":
        return "greenhouse", "greenhouse", GREENHOUSE_HOME
    if source == "icims":
        try:
            return "icims", f"icims:{board}", f"https://{sources._icims_host(board)}/jobs/login"
        except sources.SourceError:
            return "icims", f"icims:{board}", None
    if source in ("lever", "ashby"):
        return source, source, None
    site = urlparse(url if "//" in url else f"https://{url}")
    host = site.netloc.lower().removeprefix("www.")
    return ("other", f"other:{host}", f"{site.scheme}://{site.netloc}/") if url and host else ("other", "other", None)


def _days(applied: str | None, today: date) -> int | None:
    if not applied:
        return None
    try:
        return (today - date.fromisoformat(applied[:10])).days
    except ValueError:
        return None


def _matches(job: Job, name: str) -> bool:
    name = name.strip().lower()
    return name in job.display_company.lower() or name in job.company.lower()


def build(store, quiet: dict[str, dict] | None = None, company: str = "", everything: bool = False,
          today: date | None = None) -> dict:
    """{"today", "count", "portals": [{kind, label, id, link, look, applications: [...]}], "hint"}: the applications
    open here (applied, screening, interviewing), snoozed ones too with `everything`, at `company` when given, by
    portal; the oldest first inside each, since the longest unanswered is the likeliest to have closed. `quiet` is
    what quiet.find gives for them: those it names are marked."""
    today = today or date.today()
    groups: dict[str, dict] = {}
    for job, rec in store.applications():
        if rec["status"] not in OPEN or (company and not _matches(job, company)):
            continue
        if not everything and snoozed_until(rec, today):
            continue
        found = _where(job, store)
        kind, pid, link = _portal(*found, job.url) if found else _portal(None, None, job.url)
        label = LABELS[kind] + ("" if pid == kind else f": {pid.partition(':')[2]}")
        group = groups.setdefault(pid, {"kind": kind, "label": label, "id": pid, "link": link, "look": LOOK[kind],
                                        "applications": []})
        group["link"] = group["link"] or link
        group["applications"].append({
            "key": job.key, "company": job.display_company, "title": job.title,
            "req": req_id(job, found[0] if found else job.source) or None, "posting": job.url or None,
            "applied": rec.get("applied_at"), "days": _days(rec.get("applied_at"), today),
            "status": rec["status"], "next_step": rec.get("next_step") or None,
            "follow_up": (rec.get("follow_up") or None) if follow_kind(rec) != HIDDEN else None,  # none before a round
            "quiet": job.key in (quiet or {})})
    order = list(LABELS)
    portals = sorted(groups.values(), key=lambda g: (order.index(g["kind"]), g["id"]))
    for g in portals:
        g["applications"].sort(key=lambda a: (a["applied"] is None, a["applied"] or "", a["company"].lower()))
    return {"today": today.isoformat(), "count": sum(len(g["applications"]) for g in portals), "portals": portals,
            "hint": MARK_HINT}


def markdown(view: dict) -> str:
    if not view["count"]:
        return "No applications in flight to check in a portal.\n"
    n = len(view["portals"])
    out = [f"# Weekly portal check ({view['count']} in flight, {n} portal{'s' if n != 1 else ''})", ""]
    for g in view["portals"]:
        own = g["kind"] in ("lever", "ashby", "other")  # no applicant account: each application's own link opens it
        head = (f"{'Site' if g['kind'] == 'other' else 'Portal'}: {g['link']}" if g["link"]
                else "Portal: none (no applicant account)")
        out += [f"## {g['label']}", head, f"Look for: {g['look']}", ""]
        for a in g["applications"]:
            ago = "today" if a["days"] == 0 else f"{a['days']} day{'s' if a['days'] != 1 else ''} ago"
            when = "applied " + (f"{a['applied']} ({ago})" if a["days"] is not None and a["applied"]
                                 else "on a day not recorded")
            facts = [f"req {a['req']}" if a["req"] else "", when, f"jobwatch: {a['status']}",
                     "quiet" if a["quiet"] else ""]
            out.append(f"- **{a['company']}**: {a['title']} ({', '.join(f for f in facts if f)})")
            if a["next_step"] or a["follow_up"]:
                by = f" by {a['follow_up']}" if a["follow_up"] else ""
                out.append(f"  Next: {a['next_step'] or 'follow up'}{by}")
            if own and a["posting"]:
                out.append(f"  Posting: {a['posting']}")
            out.append(f"  `{a['key']}`")
        out.append("")
    out += ["If a portal shows one closed, record it (nothing here changes an application):", f"  {view['hint']}"]
    return "\n".join(out) + "\n"
