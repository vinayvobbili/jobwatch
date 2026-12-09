"""Which prep sheet a round opens. An application can have a hand-written sheet per round ("Initech Panel Interview,
Mon 11/30", "Initech SR VP Round with Sam, Mon 12/7"), so each round picks its own, in this order:

1. the sheet whose file name or <title> carries the round's date (12/7, Dec 7, December 7th, 7 Dec, 2026-12-07; a
   year, when it names one, must be the round's) or, when the date ties between sheets, the round's interviewer;
2. with no sheet dated for it, the sheet that names the interviewer ("with Sam Ortiz");
3. for a round still ahead (or one whose time has passed with no outcome kept): the sheet its next step names, else
   the one whose title or file name says the round's kind ("system design", "hiring manager", "VP"), else the one the
   note names (the next round only), else the only sheet left that is not another round's;
4. several sheets left and nothing tells them apart: no sheet is picked, `sheet_menu` is set and the round's
   `sheet_choices` lists them, newest first, for the page to offer as a menu;
5. no sheet left: the round has none (`sheet_missing`, with `sheet_hint`: the file name and title that would link
   one). An earlier round's sheet is never opened for it; those are listed apart (`sheet_earlier`).

A sheet is another round's when it is dated for another day; when it says another kind of round; when it names the
people of an earlier round and none of this one's; or when it was last changed before an earlier round ended and
nothing in it says this round (its next step naming the sheet overrides all but the date). A done round shows a button
only for a match of steps 1 and 2; a later scheduled round also for its kind (step 3), never a menu.

Nothing writes a sheet: a round that moves up only changes which of the sheets in the folder is picked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from . import interviews, rounds
from .models import Job
from .store import ENDED

_MON = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
        r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_ISO = re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
_SLASH = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?(?![\d/])")
_DASH = re.compile(r"(?<!\d)(\d{1,2})-(\d{1,2})(?:-(\d{4}|\d{2}))?(?!\d)")  # "12-7" in a file name
_MONTH_DAY = re.compile(rf"\b{_MON}\.?[\s_-]*(\d{{1,2}})(?:st|nd|rd|th)?(?!\d)", re.I)
_DAY_MONTH = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?[\s_-]*{_MON}\b", re.I)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
Day = tuple[int, int, int | None]  # month, day, and the year when the text says one

# The words by which a sheet's title (or file name) says which kind of round it is for. HM, VP and HR count only in
# capitals in a title; a file name is all one case. "Executive Director" is a person's title, not the round.
_SHEET_KINDS = (
    ("system_design", r"(?i:system[- ]design)"),
    ("panel", r"(?i:\bpanel\b|\bon-?site\b|\bloop\b)"),
    ("offer_call", r"(?i:\boffer (?:call|discussion|conversation)\b)"),
    ("hiring_manager", r"(?i:hiring[- ]manager)|\bHM\b"),
    ("executive", r"(?i:\bexec(?:utive)?\b(?![- ]director))|\b[SE]?VP\b|\bC(?:EO|TO|IO|ISO|OO|FO)\b"),
    ("coding_assessment", r"(?i:coder ?pad|code ?signal|hacker ?rank|\bcoding\b|take-?home|online assessment)"),
    ("technical", r"(?i:\btechnical\b|\btech (?:round|screen|interview)\b)"),
    ("hr", r"\bHR\b"),
    ("informal", r"(?i:\bcoffee\b|\binformal\b)"),
    ("recruiter_screen", r"(?i:recruiter (?:screen|call|chat)|phone screen|\bscreen(?:ing)?\b|\bintro call\b)"),
)
_TITLE_KINDS = [(k, re.compile(p)) for k, p in _SHEET_KINDS]
_STEM_KINDS = [(k, re.compile(p, re.I)) for k, p in _SHEET_KINDS]
# The kinds a sheet may say and still be for a round of the kind (a kind not listed: only itself).
_FITS = {"technical": {"technical", "coding_assessment", "system_design"},
         "coding_assessment": {"coding_assessment", "technical"},
         "system_design": {"system_design", "technical"},
         "recruiter_screen": {"recruiter_screen", "hr"},
         "hr": {"hr", "recruiter_screen"}}
# Words of a person's role, which a round's `who` may carry next to the name: they name nobody.
_ROLE_WORDS = frozenset(
    "analyst architect chief cyber data director engineer engineering executive head hiring lead manager officer panel "
    "president principal product recruiter scientist security senior software staff team the vice with".split())
_NOT_INTERVIEWING = re.compile(r"\b(?:coordinat\w*|schedul\w*|optional|cc)\b", re.I)  # on the invite, not the round


def _day(month: int, day: int, year: int | None) -> Day | None:
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    return month, day, (year + 2000 if year is not None and year < 100 else year)


def dates_in(text: str, stem: str = "") -> set[Day]:
    """The days a sheet's title (and its file name, `stem`) names, in any common form. A day with no year is any
    year's."""
    found: set[Day] = set()
    for source, forms in ((text, (_SLASH,)), (stem, (_SLASH, _DASH))):
        for iso in _ISO.finditer(source):
            found.add(_day(int(iso[2]), int(iso[3]), int(iso[1])))
        rest = _ISO.sub(" ", source)  # "2026-12-07" is one date, not also "12-07" of any year
        for rx in forms:
            for m in rx.finditer(rest):
                found.add(_day(int(m[1]), int(m[2]), int(m[3]) if m[3] else None))
    for source in (text, stem):
        for m in _MONTH_DAY.finditer(source):
            found.add(_day(_MONTHS.index(m[1][:3].lower()) + 1, int(m[2]), None))
        for m in _DAY_MONTH.finditer(source):
            found.add(_day(_MONTHS.index(m[2][:3].lower()) + 1, int(m[1]), None))
    return {d for d in found if d}


def kinds_in(title: str, stem: str = "", ignore: tuple[str, ...] = ()) -> frozenset[str]:
    """The kinds of round a sheet's title and file name say it is for. `ignore` are the job's titles and company
    names, whose own words ("Technical Program Manager") say nothing about a round."""
    stem = " ".join(re.split(r"[-_.]+", stem.lower()))
    for words in sorted(filter(None, ignore), key=len, reverse=True):
        title = re.sub(re.escape(words), " ", title, flags=re.I)
        if plain := " ".join(re.findall(r"[a-z0-9]+", words.lower())):
            stem = re.sub(rf"\b{re.escape(plain)}\b", " ", stem)
    return frozenset([k for k, rx in _TITLE_KINDS if rx.search(title)] +
                     [k for k, rx in _STEM_KINDS if rx.search(stem)])


def _is_day(dates: set[Day], day: str | None) -> bool:
    """Whether one of the days is this ISO day."""
    if not day:
        return False
    on = date.fromisoformat(day)
    return any((m, d) == (on.month, on.day) and y in (None, on.year) for m, d, y in dates)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _people(who: str | None) -> list[str]:
    """The people a round is with, as written, less their roles in parentheses and the ones who only set it up."""
    plain = re.sub(r"\([^()]*\)", " ", who or "")
    each = (p for p in re.split(r"[,;&/]|\band\b", plain) if not _NOT_INTERVIEWING.search(p))  # "Pat - coordinating"
    parts = (" ".join(q.split()) for p in each for q in re.split(r"\s[-–—]\s", p))
    return [p for p in parts if any(w not in _ROLE_WORDS for w in re.findall(r"[a-z]+", p.lower()))]


def names_in(who: str | None) -> list[str]:
    """The words of the names of the people a round is with ("Dana Lee, Sam Ortiz and Pat"), short ones and the words
    of their roles left out."""
    return [t for p in _people(who) for t in re.findall(r"[a-z]+", p.lower()) if len(t) >= 3 and t not in _ROLE_WORDS]


@dataclass(frozen=True)
class Sheet:
    name: str
    title: str
    modified: float
    dates: set[Day] = field(default_factory=set, hash=False, compare=False)
    words: set[str] = field(default_factory=set, hash=False, compare=False)
    kinds: frozenset[str] = field(default=frozenset(), hash=False, compare=False)

    def on(self, day: str | None) -> bool:
        return _is_day(self.dates, day)

    def with_one_of(self, who: str | None) -> bool:
        return bool(set(names_in(who)) & self.words)

    def fits(self, kind: str | None) -> bool:
        """Whether it says a kind of round that a round of this kind can be."""
        return bool(kind) and bool(self.kinds & _FITS.get(kind, {kind}))

    def after(self, day: str | None) -> bool:
        """Whether every day it names is later than this one."""
        if not (day and self.dates):
            return False
        on = date.fromisoformat(day)
        return all((y or on.year, m, d) > (on.year, on.month, on.day) for m, d, y in self.dates)

    def listed(self) -> dict:
        return {"name": self.name, "title": self.title,
                "modified": datetime.fromtimestamp(self.modified).date().isoformat()}


def application_sheets(folder: Path | None, job: Job, rec: dict) -> list[Sheet]:
    """The prep sheets (pages whose role is "sheet") of an application, newest first: the company's, less one whose
    name carries another posting's number, and the ones its note or next step names."""
    if not folder or not folder.is_dir():
        return []
    own = " ".join((job.id, *job.titles, job.url or ""))
    ours = [n for n in interviews.sheets(folder, job.display_company, job.company)
            if all(r in own for r in interviews._REQ.findall(Path(n).stem))]
    ignore = (*job.titles, job.display_company, job.company)
    out = []
    for name in dict.fromkeys([*ours, *interviews.named_sheets(folder, rec)]):
        role, title = interviews.sheet_info(folder / name)
        if role != "sheet":
            continue
        stem = Path(name).stem
        out.append(Sheet(name, title, (folder / name).stat().st_mtime, dates_in(title, stem),
                         _words(f"{title} {stem}"), kinds_in(title, stem, ignore)))
    return sorted(out, key=lambda s: (-s.modified, s.name))


def _ended(r: dict) -> float:
    """When a dated round was over, as a file time: its end, or with no time the start of its day."""
    start = datetime.combine(date.fromisoformat(r["day"]), datetime.min.time())
    if r.get("time"):
        h, m = map(int, r["time"].split(":"))
        length = r.get("length") or rounds.default_length(r.get("kind"))
        start = start.replace(hour=h, minute=m) + timedelta(minutes=length)
    return start.timestamp()


def _anothers(s: Sheet, r: dict, before: list[dict], days: list[str], step: list[str]) -> bool:
    """Whether a sheet is clearly another round's than `r`: `before` are the rounds ahead of it in order, `days` the
    days of all the others, `step` the sheets its next step names."""
    day, kind = r.get("day"), r.get("kind")
    if s.dates and not s.on(day) and (day or any(s.on(o) for o in days)):
        return True  # dated, and not for this day (a round with no day: for the day of another round)
    if s.name in step:
        return False
    mine = s.with_one_of(r.get("who"))
    repeats = any(o.get("kind") in s.kinds for o in before)
    if s.kinds and kind and not s.fits(kind):
        return not mine or repeats
    had = [_ended(o) for o in before if o.get("state") in ("done", "held") and o.get("day")]
    if mine:
        # a name alone doesn't carry an old sheet to a round with no day yet: the recruiter's screen sheet is not the
        # prep for "check in with" the same recruiter after later rounds
        return not day and bool(had) and s.modified < max(had) and not s.fits(kind)
    if (not kind and repeats) or any(s.with_one_of(o.get("who")) for o in before):
        return True
    # not touched since an earlier round, and not saying a kind of round that only this one is
    return bool(had) and s.modified < max(had) and not (s.fits(kind) and not repeats)


@dataclass(frozen=True)
class Pick:
    sheet: Sheet | None = None
    why: str = ""
    menu: tuple[Sheet, ...] = ()     # the sheets to choose from, when several could be the round's
    earlier: tuple[Sheet, ...] = ()  # the sheets of other rounds, behind this one


def choose(sheets: list[Sheet], r: dict, items: list[dict], named: list[str], step: list[str]) -> Pick:
    """The sheet one round `r` opens, of the application's rounds `items` in order (`r` may be none of them: a meeting
    no round is kept for). `named` are the sheets its note or next step names, `step` the ones its next step does."""
    at = next((i for i, o in enumerate(items) if o is r), None)
    others = [o for o in items if o is not r]
    before = items[:at] if at is not None else [o for o in others if o.get("state") in ("done", "held")]
    later = [o for o in others if not any(o is b for b in before)]
    days = [o["day"] for o in others if o.get("day")]
    anothers = {s.name for s in sheets if _anothers(s, r, before, days, step)}

    def for_later(s: Sheet) -> bool:
        if s.after(r.get("day")):
            return True
        said = any(s.with_one_of(o.get("who")) or o.get("kind") in s.kinds for o in later)
        return said and not any(s.with_one_of(o.get("who")) or o.get("kind") in s.kinds for o in before)

    def picked(sheet: Sheet | None = None, why: str = "", menu: list[Sheet] | None = None) -> Pick:
        taken = {s.name for s in (menu or ())} | ({sheet.name} if sheet else set())
        earlier = tuple(s for s in sheets if s.name in anothers and s.name not in taken and not for_later(s))
        return Pick(sheet, why, tuple(menu or ()), earlier)

    day, who, kind, state = r.get("day"), r.get("who"), r.get("kind"), r.get("state")
    open_round = state in ("next", "held")
    on = [s for s in sheets if s.on(day)]
    if on:
        if len(on) == 1:
            return picked(on[0], f"its title or name has the round's date, {day}")
        by_who = [s for s in on if s.with_one_of(who)]
        if len(by_who) == 1:
            return picked(by_who[0], f"it has the round's date, {day}, and the name of who it is with")
        return picked(menu=by_who or on) if open_round else picked()
    free = [s for s in sheets if s.name not in anothers]
    by_who = [s for s in free if s.with_one_of(who)]
    if len(by_who) > 1:
        by_who = [s for s in by_who if kind in s.kinds] or by_who
    if len(by_who) == 1:
        return picked(by_who[0], "it has the name of who the round is with")
    if state == "done":
        return picked()
    exact = [s for s in free if kind in s.kinds]
    says = "its title or name says it is for this kind of round"
    if not open_round:  # a later round: only a sheet written for it
        return picked(exact[0], says) if len(exact) == 1 else picked()
    if by_who:
        return picked(menu=by_who)
    if told := next((s for n in step for s in free if s.name == n), None):
        return picked(told, "your next step names it")
    noted = next((s for n in named for s in (exact or free) if s.name == n), None) if state == "next" else None
    matched = exact or [s for s in free if s.fits(kind)]
    if len(matched) == 1:
        return picked(matched[0], says)
    if noted and (not matched or noted in matched):
        return picked(noted, "your note or next step names it")
    if matched:
        return picked(menu=matched)
    if len(free) == 1:
        return picked(free[0], "the only sheet not written for another round")
    return picked(menu=free)


def hint(job: Job, r: dict) -> dict:
    """The file name and <title> that would link a new sheet to this round."""
    company = job.display_company
    person = next(iter(_people(r.get("who"))), "")
    what = rounds.label(r.get("kind")) or "Interview"
    day = date.fromisoformat(r["day"]) if r.get("day") else None
    tail = next(iter(names_in(person)), "") or interviews._slug(rounds.label(r.get("kind")) or "interview")
    title = f"{company}: {what}" + (f" with {person}" if person else "") + (f", {day.month}/{day.day}" if day else "")
    return {"file": f"{interviews._slug(company)}-{tail}.html", "title": title}


def _fields(folder: Path | None, job: Job, r: dict, items: list[dict], got: Pick) -> dict:
    """One round's `sheet...` fields from what `choose` picked."""
    ahead = r.get("state") != "done"
    missing = ahead and not got.sheet and not got.menu
    had = any(o is not r and o.get("state") in ("done", "held") for o in items)
    return {"sheet": got.sheet.name if got.sheet else None,
            "sheet_title": got.sheet.title if got.sheet else None,
            "sheet_why": got.why if got.sheet else "nothing tells the sheets apart" if got.menu else "",
            "sheet_menu": bool(got.menu),
            "sheet_choices": [s.listed() for s in got.menu],
            "sheet_missing": missing,
            "sheet_hint": hint(job, r) if missing and folder else None,
            "sheet_earlier": [s.listed() for s in got.earlier] if ahead else [],
            "sheet_earlier_label": "Earlier sheets" if had else "Other sheets"}


def _named(folder: Path | None, rec: dict) -> tuple[list[str], list[str]]:
    """(the sheets the note or next step names, the ones the next step does)."""
    return (interviews.named_sheets(folder, rec),
            interviews.named_sheets(folder, {"next_step": rec.get("next_step")}))


def round_sheets(folder: Path | None, job: Job, rec: dict, timeline: dict) -> dict:
    """Give each round of a timeline payload (rounds.build / timeline.payload) its sheet fields (see _fields), and the
    payload all the application's sheets as `sheet_choices` ({name, title, modified}, newest first)."""
    sheets = application_sheets(folder, job, rec)
    named, step = _named(folder, rec)
    items = timeline["items"]
    picks = [choose(sheets, r, items, named, step) for r in items]  # all chosen before any round is written to
    for r, got in zip(items, picks, strict=True):
        r.update(_fields(folder, job, r, items, got))
    timeline["sheet_choices"] = [s.listed() for s in sheets]
    return timeline


def _view(fields: dict) -> dict:
    """A round's fields as a card or the details view takes them: with `sheets`, the one sheet as a list."""
    return {**fields, "sheets": [fields["sheet"]] if fields["sheet"] else [],
            "sheet_why": fields["sheet_why"] if fields["sheet"] else ""}


def _for_round(folder: Path | None, job: Job, rec: dict, items: list[dict], r: dict) -> dict:
    named, step = _named(folder, rec)
    got = choose(application_sheets(folder, job, rec), r, items, named, step)
    return _view(_fields(folder, job, r, items, got))


def for_card(folder: Path | None, job: Job, rec: dict, tl: dict) -> dict:
    """The sheet an application's card and details show: the one this module picks for its NEXT round (the round the
    card's Next event block shows), with the fields of _fields: a menu (`sheet_choices`) when several sheets could be
    its, `sheet_missing` when none is, and the other rounds' sheets as `sheet_earlier`. With no round ahead (or an
    application that has ended), the application's main sheet (interviews.sheet_fields). `tl` is timeline.build's."""
    if rec.get("status") not in ENDED and (nxt := tl.get("next")):
        return _for_round(folder, job, rec, tl["items"], nxt)
    return {**interviews.sheet_fields(folder, job, rec), "sheet_why": "", "sheet_menu": False, "sheet_choices": [],
            "sheet_missing": False, "sheet_hint": None, "sheet_earlier": [], "sheet_earlier_label": ""}


def meeting_round(i: interviews.Interview, tl: dict) -> dict:
    """The round one meeting on the Interviews tab is: the one booked for its day and time, else for that day, else an
    undated one; of two kept alike (one read off the next step, one added with its kind), the one that says its kind.
    A meeting no round is kept for is a round of the application's own kind with nobody named. `tl` is the
    application's timeline.build."""
    items, m = tl["items"], i.meeting
    day = i.day.isoformat()
    if not m and not any(r.get("day") == day for r in items):
        day = None  # not scheduled yet: `i.day` is only the day to follow up
    clock = (m.start.astimezone() if m.zoned else m.start).strftime("%H:%M") if m else ""
    ahead = sorted((r for r in items if r.get("state") != "done"), key=lambda r: not r.get("kind"))
    return (next((r for r in ahead if day and r.get("day") == day and (r.get("time") or "") == clock), None)
            or next((r for r in ahead if day and r.get("day") == day), None)
            or next((r for r in ahead if not r.get("day")), None)
            or next((r for r in items if day and r.get("day") == day), None)
            or {"day": day, "time": clock, "who": "", "kind": i.rec.get("round") or "", "state": "next"})


def for_interview(folder: Path | None, i: interviews.Interview, tl: dict) -> dict:
    """The sheet fields of one meeting on the Interviews tab: those of its round (meeting_round)."""
    return _for_round(folder, i.job, i.rec, tl["items"], meeting_round(i, tl))


def lines(tl: dict) -> list[str]:
    """What `jobwatch rounds KEY` says of the sheets of the rounds still ahead, after round_sheets."""
    out = []
    for r in tl["items"]:
        if r.get("state") not in ("next", "held"):
            continue
        which = f"Prep sheet for round {r.get('number') or '?'}"
        if r["sheet"]:
            out.append(f"  {which}: {r['sheet']} ({r['sheet_why']})")
        elif r["sheet_menu"]:
            out.append(f"  {which}: none is clearly its own, of {', '.join(c['name'] for c in r['sheet_choices'])}")
        elif h := r["sheet_hint"]:
            out.append(f"  {which}: none yet. Save one as {h['file']} with the title \"{h['title']}\"")
        if r["sheet_earlier"]:
            out.append(f"    {r['sheet_earlier_label']}: {', '.join(c['name'] for c in r['sheet_earlier'])}")
    return out
