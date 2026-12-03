"""MyGreenhouse (my.greenhouse.io), the job seekers' site that searches the jobs of every Greenhouse company board, in
two kinds of page the person has open in their own browser (jobwatch never fetches my.greenhouse.io):

- its job lists (a search's results, "Recommended jobs" on the dashboard): each job is the company's own Greenhouse
  posting, /jobs/<board>/<id>. They are taken in by joblist.py, like LinkedIn's and Indeed's, but read from that
  posting; this module has only the Applications page's part.
- its Applications page (my.greenhouse.io/applications): each application as a record {source: "mygreenhouse",
  kind: "application", id (the page's own application id), title, company, status ("Applied"), applied ("Last
  week": the page says how long ago, never a day), dream, active}. `reconcile` sets them against what jobwatch
  tracks and says which are missing or have another status there; it changes nothing unless told to add the
  missing ones, as applied.

The page's "applied" is relative ("12 minutes ago", "Last week", "4 months ago"), so the day applied is worked out
from it (applied_day) and said to be approximate for anything over a few days; with no day to work out, an
application is not added (an application added with no day would be dated today, which it was not).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import alerts, linkedin, watch
from .store import ENDED, OPEN, Store

VIA = "mygreenhouse-applications"
APPLICATION = "https://my.greenhouse.io/applications/{}"
# What jobwatch calls an application that is still going on (the page's Active tab), and one that is over (Inactive)
LIVE = (*OPEN, "offer")
_AGO = re.compile(r"^(\d+)\+?\s*(second|minute|hour|day|week|month|year)s?\s+ago$", re.I)
_UNIT_DAYS = {"second": 0, "minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}
_SAME_DAY = ("just now", "today", "now")


def applied_day(said: str, today: date) -> tuple[str | None, bool]:
    """(the day applied as YYYY-MM-DD, whether it is approximate) from how the page says it: "12 minutes ago" is today,
    "3 days ago" that many days back (exact), "Last week" a week back and "N weeks / months / years ago" that many
    (a month 30 days, a year 365: approximate). (None, True) for words that give no day."""
    text = " ".join(str(said or "").split()).lower().rstrip(".")
    if text in _SAME_DAY:
        return today.isoformat(), False
    if text == "yesterday":
        return (today - timedelta(days=1)).isoformat(), False
    if text in ("last week", "last month", "last year"):
        unit = text.split()[1]
        return (today - timedelta(days=_UNIT_DAYS[unit])).isoformat(), True
    if m := _AGO.match(text):
        unit = m.group(2).lower()
        days = int(m.group(1)) * _UNIT_DAYS[unit]
        return (today - timedelta(days=days)).isoformat(), unit not in ("second", "minute", "hour", "day")
    return None, True


_CARD_AGE = re.compile(r"^([A-Za-z][A-Za-z ]{1,30}?)\s*[·•]\s*(.+)$")


def records_from_text(text: str) -> list[dict]:
    """The Applications page's records from its visible text alone (what a browser tool's page-text read gives):
    each card runs title, company, then "Applied · Last week". The records have no application id (the text has no
    links). A status line is one whose right side reads as an age (see applied_day); anything else is skipped."""
    lines = [" ".join(line.split()) for line in str(text or "").splitlines()]
    lines = [line for line in lines if line]
    out = []
    for i, line in enumerate(lines):
        m = _CARD_AGE.match(line)
        if not m or i < 2 or applied_day(m.group(2), date(2000, 1, 1))[0] is None:
            continue
        out.append({"source": "mygreenhouse", "kind": "application", "id": "", "title": lines[i - 2],
                    "company": lines[i - 1], "status": m.group(1).strip(), "applied": m.group(2).strip(),
                    "active": True, "dream": False})
    return out


@dataclass
class Row:
    """One application on the page and what jobwatch has for it. outcome: same (tracked, in the stage the page
    shows), other (tracked, in another status), missing (not tracked), added (it was missing; now tracked as
    applied), repeated (the same role as an earlier one on the page)."""
    record: object  # the joblist.Record
    outcome: str
    key: str = ""
    status: str = ""          # jobwatch's status for it, when tracked
    jobwatch_day: str | None = None  # jobwatch's day applied, when tracked
    applied_on: str | None = None    # the day worked out from the page's words, for one not tracked
    approximate: bool = False
    why: str = ""             # missing: why it wasn't added

    def to_dict(self) -> dict:
        r = self.record
        return {"company": r.company, "title": r.title, "id": r.id, "portal_status": r.status, "applied": r.applied,
                "active": r.active, "dream": r.dream, "link": APPLICATION.format(r.id) if r.id else "",
                "outcome": self.outcome, "key": self.key, "jobwatch_status": self.status or None,
                "jobwatch_applied": self.jobwatch_day, "applied_on": self.applied_on,
                "approximate": self.approximate, "why": self.why or None}


@dataclass
class Reconciliation:
    rows: list[Row] = field(default_factory=list)
    today: str = ""
    dry_run: bool = False

    def counts(self) -> dict:
        n = {o: sum(r.outcome == o for r in self.rows) for o in ("same", "other", "missing", "added", "repeated")}
        return {"seen": len(self.rows), **n}

    def to_dict(self) -> dict:
        """counts; missing (not tracked: each with applied_on, the day worked out, to add it with), other (tracked
        under another status), added, and every row."""
        rows = [r.to_dict() for r in self.rows]
        pick = lambda outcome: [r for r in rows if r["outcome"] == outcome]  # noqa: E731
        return {"today": self.today, "counts": self.counts(), "missing": pick("missing"), "other": pick("other"),
                "added": pick("added"), "rows": rows}


def _norm(company: str, title: str) -> str:
    return f"{linkedin._bare(company)}|{' '.join(sorted(linkedin._words(title)))}"


def _note(said: str, approximate: bool, link: str, today: str, portal: str = "Applied") -> str:
    """The note on an application taken in from the page: what it said and when, and that the day is approximate."""
    return (f"From MyGreenhouse's Applications page on {today}: it showed \"{portal} · {said}\""
            + (", so the day applied is approximate" if approximate else "") + "."
            + (f" {link}" if link else ""))


def add_one(cfg, store: Store, company: str, title: str, applied_on: str, said: str = "", approximate: bool = False,
            link: str = "", today: str = "", portal: str = "Applied"):
    """Track one application the page lists as applied, on the day given (never today by default: the caller says
    which). No reminder is made and nothing is drafted: it is a record of what was done."""
    if not applied_on:
        raise ValueError("no day to record the application on")
    job, _ = watch.save_job(store, "", company, title, status="applied", applied=applied_on,
                            note=_note(said, approximate, link, today or date.today().isoformat(), portal),
                            boards=cfg.boards, came=VIA)
    store.set_via(job.key, VIA)
    return job


def reconcile(cfg, store: Store, apps, today: date | None = None, add: bool = False) -> Reconciliation:
    """Set each application (joblist.Record of kind application) against what jobwatch tracks, by company and title
    (the way an alert's job is told from one tracked). add: track the missing ones as applied, with the day worked
    out from the page's words (see applied_day); a missing one with no day to work out stays missing."""
    today = today or date.today()
    out = Reconciliation(today=today.isoformat())
    tracked = alerts._Tracked(store)
    seen: dict[str, Row] = {}
    for rec in apps:
        row = Row(rec, "missing")
        key = _norm(rec.company, rec.title)
        if key in seen:  # the same role listed again (a second application, or the page's lazy loading)
            row.outcome, row.key = "repeated", seen[key].key
            out.rows.append(row)
            continue
        found = tracked.match(rec.company, rec.title, longer=True)
        if found:
            job, state = store.find(found)
            row.key, row.status, row.jobwatch_day = found, state["status"], state.get("applied_at")
            over = rec.active is False
            row.outcome = "same" if (state["status"] in ENDED if over else state["status"] in LIVE) else "other"
        else:
            row.applied_on, row.approximate = applied_day(rec.applied, today)
            if not row.applied_on:
                row.why = f"no day to record it on ({rec.applied or 'the page gave none'})"
            elif add and rec.active is not False:
                job = add_one(cfg, store, rec.company, rec.title, row.applied_on, rec.applied, row.approximate,
                              APPLICATION.format(rec.id) if rec.id else "", today.isoformat(), rec.status or "Applied")
                tracked.add(job)
                row.outcome, row.key = "added", job.key
        seen[key] = row
        out.rows.append(row)
    return out


def add_missing(cfg, store: Store, rows: list[dict], today: date | None = None) -> dict:
    """Track the missing applications a reconcile reported (its `missing` rows, as the panel sends them back), each
    as applied on its applied_on day, unless it has been tracked since: {added: [{key, company, title}], skipped:
    [{company, title, why}]}."""
    today = today or date.today()
    tracked = alerts._Tracked(store)
    added, skipped = [], []
    for r in rows:
        company, title = str(r.get("company") or "").strip(), str(r.get("title") or "").strip()
        day = str(r.get("applied_on") or "").strip()
        if not (company and title):
            skipped.append({"company": company, "title": title, "why": "no company or title"})
        elif not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
            skipped.append({"company": company, "title": title, "why": "no day to record it on"})
        elif key := tracked.match(company, title, longer=True):
            skipped.append({"company": company, "title": title, "why": f"already tracked as {key}"})
        else:
            link = str(r.get("link") or "")
            if link and not link.startswith("https://my.greenhouse.io/applications/"):
                link = ""
            job = add_one(cfg, store, company, title, day, str(r.get("applied") or ""), bool(r.get("approximate")),
                          link, today.isoformat(), str(r.get("portal_status") or "Applied"))
            tracked.add(job)
            added.append({"key": job.key, "company": company, "title": title})
    return {"added": added, "skipped": skipped}


def summary(r: Reconciliation) -> list[str]:
    """The lines `import-list` prints for an Applications page: the counts, then what is missing and what has
    another status."""
    c = r.counts()
    out = [f"{'Dry run: nothing recorded. ' if r.dry_run else ''}MyGreenhouse applications: {c['seen']} on the page, "
           f"{c['same'] + c['repeated']} same in jobwatch, {c['other']} with another status, "
           f"{c['missing'] + c['added']} missing" + (f" ({c['added']} added as applied)" if c["added"] else "") + "."]
    missing = [x for x in r.rows if x.outcome in ("missing", "added")]
    if missing:
        todo = [x for x in missing if x.outcome == "missing"]
        if todo:
            out.append("Missing from jobwatch (--add-applications adds them as applied):")
        for x in missing:
            rec = x.record
            when = f"applied {rec.applied}" + (f", about {x.applied_on}" if x.applied_on and x.approximate else "")
            tail = f"  `{x.key}`" if x.key else f"  {x.why}" if x.why else ""
            out.append(f"  {rec.company}: {rec.title} ({when}){tail}")
    if other := [x for x in r.rows if x.outcome == "other"]:
        out.append("Another status in jobwatch:")
        out += [f"  {x.record.company}: {x.record.title} (applied {x.record.applied}; jobwatch: {x.status})  `{x.key}`"
                for x in other]
    return out
