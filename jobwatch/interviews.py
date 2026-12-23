"""The Interviews tab: the interviews and calls your open applications' next steps name, today's first, then the
days ahead, each with the one prep sheet to open first.

A next step is read the way the calendar feed reads it (ics.meetings): a date and a time it can be sure of, and
one card for each meeting it names (a step with two calls is on the tab twice). One
that names a meeting but no time it can read ("panel interview, the recruiter to schedule") is listed as not scheduled
yet while its follow-up day is today or ahead, so it isn't lost, once the application is past applied (before
that, "wait for a recruiter screen" is a hope, not an interview). Under them the page lists the other applications in
screening or interviewing, as waiting to hear back (`waiting`). A card's prep sheet is the one written for its round
(roundsheets.for_interview), among the application's sheets: the .html files in the watchlist's prep.sheets folder
whose name starts with the company's ("acme-onsite.html" for Acme) and the ones its note or next step names. An
application with no round ahead has a main sheet instead (sheet_fields): the one its note or next step names ("Prep
sheet: prep/acme-onsite.html": the last labelled one, else the first named), else the newest that doesn't name another
posting's number. Only a page whose role is "sheet" can be either. A page says its role in
`<meta name="jobwatch-prep-role">`: "module" (one
drill clip's page), "playlist" (the clips in order) or "rehearse" (the practice page `jobwatch rehearse` writes); a
page without the marker is a sheet, except a rehearse page by its title or name, a playlist by its name and a
"companion" page (`<meta name="prep-sheet" content="companion">`). Playlist and practice pages are reached from the
main sheet itself. The page serves that folder at an address with a secret in it, so a sheet's stylesheet, images
and drill video next to it load as they do from disk, and sandboxed: a sheet can't reach the page's token. Its web
links open in new tabs, outside the sandbox, so the sheet stays open during the call.
"""

from __future__ import annotations

import html as _html
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from . import ics, origin, rounds
from .boardfirst import alert_link
from .models import Job
from .store import ENDED

LOOK_DAYS = 14  # days on the tab lists
SHEET_TYPES = (".html", ".htm")
# What the page serves from the sheets folder: the sheets, and what a sheet shows from next to it.
FILE_TYPES = {".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".css": "text/css",
              ".js": "text/javascript; charset=utf-8",
              ".mp4": "video/mp4", ".webm": "video/webm", ".m4a": "audio/mp4", ".mp3": "audio/mpeg",
              ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
              ".webp": "image/webp", ".svg": "image/svg+xml", ".pdf": "application/pdf"}
# A sheet's own scripts (player.js: the theme pills, video keys, the Edit pill) run, but it stays in an opaque origin
# (no allow-same-origin): it can't read this page, its token or its storage. Modals are allowed for the browser's
# "leave with unsaved edits?" question. Its links may open a normal tab: a site opened from it isn't sandboxed.
SHEET_POLICY = "sandbox allow-scripts allow-modals allow-popups allow-popups-to-escape-sandbox"
_WEB_LINK = re.compile(r"""<a\b(?![^>]*\btarget\s*=)(?=[^>]*\bhref\s*=\s*["']?https?:)""", re.I)


@dataclass(frozen=True)
class Interview:
    job: Job
    rec: dict
    meeting: ics.Meeting | None  # None: the next step names a meeting with no time that could be read
    day: date                    # the day it's on, on this computer's clock (the follow-up day when no time)
    follow_only: bool = False    # nothing is booked: `day` is only when to follow up


def _local_day(m: ics.Meeting) -> date:
    return m.start.astimezone().date() if m.zoned else m.start.date()


def _dated_rounds(stored: list[dict], rec: dict) -> list[tuple[ics.Meeting | None, date]]:
    """The rounds of an application that are scheduled with a day (the day and time its person added, which its next
    step's words don't give) as (meeting, day): the meeting is None for a round with a day and no time. A round
    that has ended is left out."""
    now, out = datetime.now(), []
    for r in stored:
        if r.get("state") != "scheduled" or not r.get("day"):
            continue
        on = date.fromisoformat(r["day"])
        if not r.get("time"):
            out.append((None, on))
            continue
        start = datetime.combine(on, datetime.strptime(r["time"], "%H:%M").time())
        end = start + timedelta(minutes=r.get("length") or rounds.length_of(rec)
                                or rounds.default_length(r.get("kind") or rec.get("round")))
        if end >= now:
            out.append((ics.Meeting(start, end, False, rounds.kind(r["kind"]) or "Interview",
                                    rounds.label(r["kind"])), on))
    return out


def upcoming(rows: list[tuple[Job, dict]], today: date | None = None, ahead: int = LOOK_DAYS,
             stored: dict[str, list[dict]] | None = None) -> list[Interview]:
    """The interviews and calls open applications' next steps name, from today to `ahead` days on, soonest first
    (an application naming two is listed twice), then those not scheduled yet (by follow-up day). A next step that
    gives no time is read from the application's rounds (`stored`, by job key) when one is scheduled with a day:
    its day and time, not "time not set"."""
    today = today or date.today()
    last = today + timedelta(days=ahead)
    timed, untimed = [], []
    for job, rec in rows:
        if rec.get("status") in ENDED:
            continue
        step, round_id = rec.get("next_step"), rec.get("round")
        if found := ics.meetings(step, today, round_id, rounds.length_of(rec)):
            timed += [Interview(job, rec, m, on) for m in found if today <= (on := _local_day(m)) <= last]
        elif dated := _dated_rounds((stored or {}).get(job.key, []), rec):
            for m, on in dated:
                if today <= on <= last:
                    (timed if m else untimed).append(Interview(job, rec, m, on))
        elif rec.get("status") != "applied" and ics.names_meeting(step, round_id) and (follow := rec.get("follow_up")):
            if today <= (on := date.fromisoformat(follow)) <= last:
                untimed.append(Interview(job, rec, None, on, follow_only=True))
    timed.sort(key=lambda i: i.meeting.start.astimezone())  # a floating time is read as this computer's
    untimed.sort(key=lambda i: i.day)
    return timed + untimed


def waiting(rows: list[tuple[Job, dict]], listed: set[str]) -> list[dict]:
    """The applications in screening or interviewing with no meeting on the tab (`listed`: the job keys that have
    one), as its quiet "Waiting to hear back" group takes them: soonest follow-up first, those with none last."""
    found = [(j, rec) for j, rec in rows if rec.get("status") in ("screening", "interviewing") and j.key not in listed]
    found.sort(key=lambda r: (r[1].get("follow_up") or "9999", r[0].display_company.lower()))
    return [{"key": j.key, "title": j.title, "company": j.display_company, "pay": j.pay(),
             **{k: rec.get(k) for k in ("status", "next_step", "follow_up")}} for j, rec in found]


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def sheets(folder: Path | None, *names: str) -> list[str]:
    """The prep sheets in `folder` for a company known by any of `names`, newest first."""
    if not folder or not folder.is_dir():
        return []
    slugs = {s for s in map(_slug, names) if s}
    found = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SHEET_TYPES
             and any(p.stem.lower() == s or p.stem.lower().startswith(s + "-") for s in slugs)]
    return [p.name for p in sorted(found, key=lambda p: (-p.stat().st_mtime, p.name))]


_REQ = re.compile(r"(?<!\d)\d{5,}(?!\d)")  # a req or posting number in a sheet's name ("initech-40125-dana")


ROLE_BYTES = 2048  # how much of a page is read for its role and title: the <head> is at the top
_ROLE = re.compile(r"""<meta\b[^>]*\bname=["']?jobwatch-prep-role["']?[^>]*\bcontent=["']?([a-z]+)""", re.I)
_COMPANION = re.compile(r"""<meta\b[^>]*\bname=["']?prep-sheet["']?[^>]*\bcontent=["']?companion""", re.I)
_TITLE = re.compile(r"<title>(.*?)</title>", re.I | re.S)
ROLES = ("sheet", "module", "playlist", "rehearse", "companion")


def sheet_info(path: Path) -> tuple[str, str]:
    """(role, title) of a page in the sheets folder, from its first ROLE_BYTES: its role is the one it says in
    `<meta name="jobwatch-prep-role">` (one of ROLES), else a rehearse page by its title or name, a playlist by its
    name, a "companion" page by its prep-sheet marker, and anything else a "sheet". The title is its <title>, else
    its file name read as words."""
    try:
        with open(path, "rb") as f:
            top = f.read(ROLE_BYTES).decode("utf-8", "replace")
    except OSError:
        top = ""
    title = _html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if (m := _TITLE.search(top)) else ""
    stem = Path(path).stem
    if (said := _ROLE.search(top)) and said.group(1).lower() in ROLES:
        role = said.group(1).lower()
    elif title.startswith("Rehearse:") or stem.endswith("-rehearse"):
        role = "rehearse"
    elif stem.endswith("-playlist"):
        role = "playlist"
    else:
        role = "companion" if _COMPANION.search(top) else "sheet"
    return role, title or stem.replace("-", " ")


def sheet_role(path: Path) -> str:
    return sheet_info(path)[0]


# "Prep sheet: prep/acme-onsite.html" in a note: the sheet its writer calls the main one.
_LABELLED = re.compile(r"prep sheet:?\s*(?:[^\s,;()]*/)?([^\s,;()/]+\.html?)", re.I)


def job_sheet(folder: Path | None, job: Job, rec: dict) -> str | None:
    """The one prep sheet an application's card links. The sheet its note or next step names by file name (any
    page in the folder, so a sheet named for the interviewer, not the company, works): the last one labelled
    "Prep sheet:" (a note's newest line comes last), else the first named. None named, or none of them a sheet (a
    rehearse page, a playlist, a module): the company's newest that doesn't name another posting's number (a company
    you apply to often has a sheet per opening)."""
    found = sheets(folder, job.display_company, job.company)
    for name in named_sheets(folder, rec):
        if sheet_role(folder / name) == "sheet":
            return name
    own = " ".join((job.id, *job.titles, job.url or ""))
    return next((s for s in found if all(n in own for n in _REQ.findall(Path(s).stem))
                 and sheet_role(folder / s) == "sheet"), None)


def named_sheets(folder: Path | None, rec: dict) -> list[str]:
    """The pages of the folder an application's note or next step names by file name, whatever the name starts with
    ("acme-sam-screen.html" for Acme Corp): the ones labelled "Prep sheet:" (the last first), then the others in the
    order they are named."""
    text = " ".join(rec.get(k) or "" for k in ("note", "next_step"))
    anywhere = sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SHEET_TYPES) \
        if folder and folder.is_dir() else []
    labelled = [n for n in (m.group(1) for m in _LABELLED.finditer(text)) if n in anywhere]
    named = [(m.start(), s) for s in anywhere if (m := re.search(rf"(?<![\w.-]){re.escape(s)}", text))]
    return [*reversed(labelled), *(s for _, s in sorted(named))]


def job_sheets(folder: Path | None, job: Job, rec: dict) -> list[str]:
    """job_sheet as a list: the card's one prep sheet, or none."""
    return [name] if (name := job_sheet(folder, job, rec)) else []


def sheet_fields(folder: Path | None, job: Job, rec: dict) -> dict:
    """What a card or the details view needs of the main prep sheet: its name, its title, and `sheets`, the same
    name as a list (the one chip's name, or none)."""
    sheet = job_sheet(folder, job, rec)
    return {"sheets": [sheet] if sheet else [], "sheet": sheet,
            "sheet_title": sheet_info(folder / sheet)[1] if sheet else None}


def sheet_file(folder: Path | None, name: str) -> tuple[Path, str]:
    """(path, content type) of a file the page serves from the sheets folder: one directly in it (not in a
    folder inside it, nor one it links to elsewhere), of a type in FILE_TYPES."""
    if not folder or not folder.is_dir():
        raise FileNotFoundError("no prep sheets folder is set (prep.sheets in the watchlist)")
    path = (folder / name).resolve()
    ctype = FILE_TYPES.get(path.suffix.lower())
    if Path(name).name != name or path.parent != folder.resolve() or not ctype or not path.is_file():
        raise FileNotFoundError(f"no prep sheet file named {name!r}")
    return path, ctype


def new_tab_links(sheet: bytes) -> bytes:
    """A sheet with its web links set to open in new tabs. In-page links and a link with its own target stay."""
    return _WEB_LINK.sub('<a target="_blank" rel="noopener"', sheet.decode("utf-8", "replace")).encode()


def to_dict(i: Interview, folder: Path | None, booked: dict | None = None) -> dict:
    """A meeting as the Interviews tab takes it. `booked` is the round kept for it (roundsheets.meeting_round): with no
    round set on the next step, the badge (and an unscheduled card's label) say that round's kind."""
    j, rec, m = i.job, i.rec, i.meeting
    kind_id = rec.get("round") if rounds.label(rec.get("round")) else (booked or {}).get("kind")
    return {"key": j.key, "title": j.title, "posted_as": j.posted_as or None, "company": j.display_company,
            "url": j.url, "pay": j.pay(), **origin.fields(j, rec),
            "alert_url": alert_link(rec) or None, "day": i.day.isoformat(), "scheduled": m is not None,
            "follow_only": i.follow_only,
            "start": m.start.isoformat() if m else None, "end": m.end.isoformat() if m else None,
            "zoned": bool(m and m.zoned), "label": m.label if m else rounds.kind(kind_id) or "Interview",
            "round": rec.get("round") or None, "round_label": rounds.label(kind_id),
            "length": rounds.length_of(rec),
            **sheet_fields(folder, j, rec),
            **{k: rec.get(k) for k in ("status", "next_step", "follow_up", "note")}}


def with_booked_round(meeting: dict | None, items: list[dict]) -> dict | None:
    """A details view's meeting (meeting_dict) with, when the next step set no round, the kind of the round booked
    that day (`items`: the application's timeline) as its round_label."""
    if meeting and not meeting["round_label"]:
        booked = next((r["kind"] for r in items
                       if r.get("day") == meeting["day"] and r.get("state") != "done" and r.get("kind")), None)
        meeting["round_label"] = rounds.label(booked)
    return meeting


def meeting_dict(next_step: str | None, today: date | None = None, round_id: str | None = None,
                 length: int | None = None, stored: list[dict] | None = None) -> dict | None:
    """A next step's interview time for the details view, or None: the next one that hasn't ended, else the last.
    `length` is the application's own, in minutes (see ics.meeting). When the step gives no time, the first of the
    application's rounds (`stored`) that is scheduled with a day: its day and time, or the day alone."""
    today = today or date.today()
    found = ics.meetings(next_step, today, round_id, length)
    if not found and (dated := _dated_rounds(stored or [], {"length": length})):
        m, on = dated[0]
        return {"start": m.start.isoformat(), "end": m.end.isoformat(), "zoned": False, "label": m.label,
                "round_label": m.round, "day": on.isoformat()} if m else {
            "start": None, "end": None, "zoned": False, "label": rounds.kind(round_id) or "Interview",
            "round_label": rounds.label(round_id), "day": on.isoformat()}
    now = datetime.now(UTC)
    m = next((m for m in found if (m.end if m.zoned else m.end.astimezone()) >= now), found[-1] if found else None)
    return m and {"start": m.start.isoformat(), "end": m.end.isoformat(), "zoned": m.zoned, "label": m.label,
                  "round_label": m.round, "day": _local_day(m).isoformat()}
