"""Which prep sheet a round's "Prep sheet" button opens. An application can have a hand-written sheet per round
("Initech Panel Interview, Mon 11/30", "Initech SR VP Round with Sam, Mon 12/7"), and the one the card links
(interviews.job_sheet) is only the application's main one, so each round picks its own, in this order:

1. the sheet whose file name or <title> carries the round's date (12/7, Dec 7, December 7th, 7 Dec, 2026-12-07; a
   year, when it names one, must be the round's) or, when the date ties between sheets, the round's interviewer;
2. with no sheet dated for it, the sheet that names the interviewer ("with Sam Ortiz");
3. for the next round (or one whose time has passed with no outcome kept): the sheet its note or next step names,
   else the only sheet left that isn't dated for another day;
4. otherwise (several sheets and nothing tells them apart, or every sheet is dated for another day) no sheet is
   picked: `sheet_menu` is set and `sheet_choices` lists all of them, newest first, for the page to offer as a menu.

A sheet dated for another day than the round's (a past date in its title against a future round) is never picked on
its own account: it is clearly for a different round. A done or later round shows a button only for a match of
steps 1 and 2 (no menu); a done round prefers the sheet of its own date, as the next one does.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from . import interviews
from .models import Job

_MON = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
        r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_ISO = re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
_SLASH = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?(?![\d/])")
_DASH = re.compile(r"(?<!\d)(\d{1,2})-(\d{1,2})(?:-(\d{4}|\d{2}))?(?!\d)")  # "12-7" in a file name
_MONTH_DAY = re.compile(rf"\b{_MON}\.?[\s_-]*(\d{{1,2}})(?:st|nd|rd|th)?(?!\d)", re.I)
_DAY_MONTH = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?[\s_-]*{_MON}\b", re.I)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
Day = tuple[int, int, int | None]  # month, day, and the year when the text says one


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


def _is_day(dates: set[Day], day: str | None) -> bool:
    """Whether one of the days is this ISO day."""
    if not day:
        return False
    on = date.fromisoformat(day)
    return any((m, d) == (on.month, on.day) and y in (None, on.year) for m, d, y in dates)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def names_in(who: str | None) -> list[str]:
    """The words of the names of the people a round is with ("Dana Lee, Sam Ortiz and Pat"), short ones left out."""
    parts = re.split(r"[,;&/]|\band\b", who or "", flags=re.I)
    return [t for p in parts for t in re.findall(r"[a-z]+", p.lower()) if len(t) >= 3]


@dataclass(frozen=True)
class Sheet:
    name: str
    title: str
    modified: float
    dates: set[Day] = field(default_factory=set, hash=False, compare=False)
    words: set[str] = field(default_factory=set, hash=False, compare=False)

    def on(self, day: str | None) -> bool:
        return _is_day(self.dates, day)

    def with_one_of(self, who: str | None) -> bool:
        return bool(set(names_in(who)) & self.words)


def application_sheets(folder: Path | None, job: Job, rec: dict) -> list[Sheet]:
    """The prep sheets (pages whose role is "sheet") of an application, newest first: the company's, less one whose
    name carries another posting's number, and the ones its note or next step names."""
    if not folder or not folder.is_dir():
        return []
    own = " ".join((job.id, *job.titles, job.url or ""))
    ours = [n for n in interviews.sheets(folder, job.display_company, job.company)
            if all(r in own for r in interviews._REQ.findall(Path(n).stem))]
    out = []
    for name in dict.fromkeys([*ours, *interviews.named_sheets(folder, rec)]):
        role, title = interviews.sheet_info(folder / name)
        if role != "sheet":
            continue
        stem = Path(name).stem
        out.append(Sheet(name, title, (folder / name).stat().st_mtime, dates_in(title, stem),
                         _words(f"{title} {stem}")))
    return sorted(out, key=lambda s: (-s.modified, s.name))


def choose(sheets: list[Sheet], r: dict, others: list[str], named: list[str]) -> tuple[Sheet | None, str, bool]:
    """(the sheet this round opens or None, why, whether to offer the menu of all of them) for one round `r`, given
    the days of the application's other rounds and the sheet names its note or next step gives."""
    day, who, state = r.get("day"), r.get("who"), r.get("state")
    # a round that is done, or later than the next, shows a button only for a sheet written for it
    open_round = state in ("next", "held")
    on = [s for s in sheets if s.on(day)]
    if on:
        if len(on) == 1:
            return on[0], f"its title or name has the round's date, {day}", False
        by_who = [s for s in on if s.with_one_of(who)]
        if len(by_who) == 1:
            return by_who[0], f"it has the round's date, {day}, and the name of who it is with", False
        return None, "several sheets have this round's date", open_round
    # clearly another round's: dated, and not for this day (a round with no day: for the day of another round)
    elsewhere = {s.name for s in sheets if s.dates and (day or any(s.on(o) for o in others))}
    free = [s for s in sheets if s.name not in elsewhere]
    by_who = [s for s in free if s.with_one_of(who)]
    if len(by_who) == 1:
        return by_who[0], "it has the name of who the round is with", False
    if not open_round:
        return None, "", False
    if len(by_who) > 1:
        return None, "several sheets name who the round is with", True
    if state == "next":
        pick = next((s for n in named for s in free if s.name == n), None)
        if pick:
            return pick, "your note or next step names it", False
    if len(free) == 1:
        return free[0], "the only sheet not written for another day", False
    return None, "nothing tells the sheets apart", bool(sheets)


def round_sheets(folder: Path | None, job: Job, rec: dict, timeline: dict) -> dict:
    """Give each round of a timeline payload (rounds.build / timeline.payload) its `sheet` (file name or None),
    `sheet_title`, `sheet_why` and `sheet_menu`, and the payload the application's sheets as `sheet_choices`
    ({name, title, modified}, newest first)."""
    sheets = application_sheets(folder, job, rec)
    named = interviews.named_sheets(folder, rec)
    items = timeline["items"]
    for i, r in enumerate(items):
        others = [o["day"] for j, o in enumerate(items) if j != i and o.get("day")]
        sheet, why, menu = choose(sheets, r, others, named)
        r.update(sheet=sheet.name if sheet else None, sheet_title=sheet.title if sheet else None,
                 sheet_why=why if sheet or menu else "", sheet_menu=menu)
    timeline["sheet_choices"] = [{"name": s.name, "title": s.title,
                                  "modified": datetime.fromtimestamp(s.modified).date().isoformat()} for s in sheets]
    return timeline


def for_card(folder: Path | None, job: Job, rec: dict, tl: dict) -> dict:
    """What an application card's Prep field needs: the sheet this module picks for the card's NEXT round (the round
    its Next event block shows), as `sheet`, `sheet_title`, `sheet_why`, and `sheet_choices` ({name, title, modified},
    newest first) when the rule gives a menu of several sheets instead. A menu of one sheet is not offered: that sheet
    is clearly written for another day, so the field shows nothing. With no round ahead, the application's main sheet
    (interviews.sheet_fields) as before. `tl` is timeline.build's."""
    nxt = tl.get("next")
    if not nxt:
        return {**interviews.sheet_fields(folder, job, rec), "sheet_why": "", "sheet_choices": []}
    own = {"items": [dict(r) for r in tl["items"]]}
    round_sheets(folder, job, rec, own)
    r = next(own["items"][i] for i, o in enumerate(tl["items"]) if o is nxt)
    choices = own["sheet_choices"] if r["sheet_menu"] and len(own["sheet_choices"]) > 1 else []
    return {"sheet": r["sheet"], "sheet_title": r["sheet_title"], "sheet_why": r["sheet_why"] if r["sheet"] else "",
            "sheet_choices": choices}
