"""Hard requirements: what a posting states that an application form can screen someone out on, shown apart from
the keywords.

Applicant tracking systems reject on answers, not on a resume's wording: Greenhouse's and Ashby's auto-reject rules
act on the answers to an application's questions, Workday and iCIMS move a candidate on or out by the screening
questions an employer sets, and Lever ranks rather than rejects. So a degree level, years of experience, a clearance,
work authorization and where the job is are not words to add to a resume: they are questions the form will ask, and
a keyword percentage can't say whether you pass them. This reads what the posting asks and, where your own files say,
whether you meet it:

- years and degree from its requirement lines (not the nice-to-haves): the most years any of them asks, and the
  lowest degree level any of them names ("a bachelor's or master's" is a bachelor's), with "or equivalent experience"
  noted; and years managing people ("5+ years managing engineers"), the most a requirement line asks;
- clearance, citizenship, sponsorship, being on site or near an office (office days among it) and relocating, from
  anywhere in the posting (relocation only as something asked of you, never a relocation package offered);
- you: the work history and degrees in the profile (profile.yaml, as degrees.profile_file finds it), the answers
  file's work_authorization and screening answers, and the watchlist's applicant.relocate. Nothing is sent anywhere;
  a requirement your files say nothing about is "check", never a guess.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from . import aifields, candidatefacts, degrees, prep, workhistory

MEETS, SHORT, CHECK = "meets", "short", "check"

_YEARS = re.compile(r"\b(\d{1,2})\s*(?:\+|plus\b|or more\b)?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?"
                    r"(?:years?|yrs?)\b(?=[^.;]{0,80}?\b(?:experience|exp\b|in\b|of\b|building|working|writing))", re.I)
_EQUIVALENT = re.compile(r"\bequivalent\b[^.;]{0,40}\bexperience\b|\bor equivalent\b", re.I)
_CLEARANCE = re.compile(r"\b(?:active\s+)?(?:security|secret|top secret|ts/sci|public trust)\s+clearance\b"
                        r"|\bTS/SCI\b|\bpolygraph\b", re.I)
_CITIZEN = re.compile(r"\b(?:U\.?S\.?|United States)\s+citizen(?:ship)?\b", re.I)
_NO_SPONSOR = re.compile(r"\b(?:not|unable to|cannot|can't|no|without)\b[^.;\n]{0,40}\bsponsor(?:ship)?\b"
                         r"|\bsponsorship\b[^.;\n]{0,30}\b(?:not|unavailable)\b", re.I)
_ON_SITE = re.compile(r"\b(?:must|required to|need to)\s+(?:be\s+)?(?:currently\s+)?(?:located|reside|residing|live"
                      r"|living|based)\b[^.;\n]{0,60}|\b(?:\d|one|two|three|four|five)\s*(?:\+\s*)?days?\s+(?:a|per|each"
                      r"|every|in)\s+(?:week|the office|office)\b[^.;\n]{0,30}|\b(?:this (?:is an?|role is|position is)"
                      r"\s+)(?:hybrid|on-?site|in-office)\b[^.;\n]{0,40}", re.I)
# Relocating asked of you, not offered: "must be willing to relocate", "relocation to Boulder is required".
_RELOCATE = re.compile(r"\b(?:must|required to|need to|willing(?:ness)? to|able to|open to|expected to)\s+(?:be\s+)?"
                       r"(?:willing\s+to\s+|able\s+to\s+)?relocate\b[^.;\n]{0,40}|\brelocation\b[^.;\n]{0,30}?\b(?:is|are)"
                       r"\s+(?:required|mandatory|expected)\b", re.I)
# Years managing people: "5+ years managing engineering teams", "3+ years of people management experience".
_MANAGING = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b(?:\s+(?:of|in|as|with))?(?:\s+[\w-]+){0,3}?\s+"
                       r"(?:managing|leading|supervising)\s+(?:[\w-]+\s+){0,2}?(?:people|engineers|teams?|reports|managers"
                       r"|developers|staff|organi[sz]ations?)\b|\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b(?:\s+(?:of|in))?"
                       r"(?:\s+[\w-]+){0,2}?\s+(?:people|engineering|team|direct)\s+(?:management|leadership)\b", re.I)


def _phrase(m: re.Match | None) -> str:
    return " ".join(m.group(0).split()) if m else ""


def asked(description: str, locations: list[str] | None = None, remote: bool | None = None,
          fit: dict | None = None) -> dict:
    """What the posting asks that a form screens on: {years (the most any requirement line asks, else None), degree
    (the lowest level a requirement line names: 1 bachelor's, 2 master's, 3 doctorate; else None), or_equivalent,
    managing (the most years managing people a requirement line asks, else None), clearance, citizenship,
    no_sponsorship, on_site, relocate (each the posting's words, else ""), places}. `fit`: the job's fit score, whose
    stored reading answers no_sponsorship, on_site and relocate (aifields.py) when it has a claim."""
    lines = [line for line, kind in prep.asks(description, most=80) if kind == "need"]
    stated = [int(m.group(1)) for line in lines for m in _YEARS.finditer(line) if 0 < int(m.group(1)) <= 25]
    managing = [int(m.group(1) or m.group(2)) for line in lines for m in _MANAGING.finditer(line)
                if 0 < int(m.group(1) or m.group(2)) <= 25]
    level, equivalent = None, False
    for line in lines:
        if found := degrees.level_in(line):
            level = min(found) if level is None else min(level, min(found))
            equivalent = equivalent or bool(_EQUIVALENT.search(line))
    return {"years": max(stated, default=None), "degree": level, "or_equivalent": equivalent,
            "managing": max(managing, default=None),
            "clearance": _phrase(_CLEARANCE.search(description)), "citizenship": _phrase(_CITIZEN.search(description)),
            "no_sponsorship": aifields.sponsorship_refused(description, fit)[0],
            "on_site": "" if remote else aifields.on_site_asked(description, fit)[0],
            "relocate": aifields.relocation_asked(description, fit)[0], "places": list(locations or [])[:3]}


def career_years(roles: list[dict], today: date | None = None) -> int | None:
    """Whole years from the first role's start to the last one's end (today for a current one); None without dates."""
    def months(point: dict | None) -> int | None:
        return int(point["year"]) * 12 + int(point["month"] or 1) - 1 if point else None
    today = today or date.today()
    starts = [m for r in roles if (m := months(r.get("start"))) is not None]
    ends = [today.year * 12 + today.month - 1 if r.get("current") else months(r.get("end")) for r in roles]
    ends = [e for e in ends if e is not None]
    if not starts or not ends:
        return None
    return max(0, (max(ends) - min(starts)) // 12)


def rows(ask: dict, profile: Path | None, answers: dict, today: date | None = None, relocate: str = "") -> list[dict]:
    """Each hard requirement the posting states, against your files: [{what, asks, you, status (meets | short |
    check)}]. Empty when it states none. `relocate`: the watchlist's applicant.relocate ("yes", "no" or "")."""
    out = []
    if need := ask["years"]:
        have = career_years(workhistory.load(profile), today)
        status = CHECK if have is None else MEETS if have >= need else SHORT
        you = f"about {have} years of work history" if have is not None else "no dated roles in your profile"
        out.append({"what": "Years of experience", "asks": f"{need}+ years", "you": you, "status": status})
    if lead := ask.get("managing"):
        out.append({"what": "Managing people", "asks": f"{lead}+ years managing people",
                    "you": "your files don't count these years", "status": CHECK})
    if level := ask["degree"]:
        held = degrees.load(profile)
        best = max(held, key=lambda d: d.level, default=None)
        status = CHECK if best is None else MEETS if best.level >= level else CHECK if ask["or_equivalent"] else SHORT
        out.append({"what": "Degree", "asks": f"a {degrees.LEVELS[level]} degree" +
                    (" or equivalent experience" if ask["or_equivalent"] else ""),
                    "you": best.text if best else "no degree in your profile", "status": status})
    screening = answers.get("screening") if isinstance(answers.get("screening"), dict) else {}
    if ask["clearance"]:
        has = screening.get("security_clearance")
        out.append({"what": "Security clearance", "asks": ask["clearance"],
                    "you": {True: "you hold one", False: "you don't hold one"}.get(has, "your answers don't say"),
                    "status": {True: MEETS, False: SHORT}.get(has, CHECK)})
    auth = answers.get("work_authorization") if isinstance(answers.get("work_authorization"), dict) else {}
    if ask["citizenship"]:
        out.append({"what": "Citizenship", "asks": ask["citizenship"], "you": "check this yourself", "status": CHECK})
    if ask["no_sponsorship"]:
        sponsor = auth.get("sponsorship_now_or_future") if auth.get("authorized_us") is True else None
        out.append({"what": "Work authorization", "asks": ask["no_sponsorship"],
                    "you": {False: "authorized, no sponsorship needed", True: "you will need sponsorship"}.get(
                        sponsor, "your answers don't say"), "status": {False: MEETS, True: SHORT}.get(sponsor, CHECK)})
    if ask["on_site"]:
        raw = candidatefacts.load(profile)
        place, code = candidatefacts._place(raw)
        state = re.compile(rf"\b{code}\b|{re.escape(candidatefacts._STATES[code])}") if code else None
        near = bool(state) and any(state.search(p) for p in ask["places"])
        where = f" ({'; '.join(ask['places'])})" if ask["places"] else ""
        out.append({"what": "Location", "asks": ask["on_site"] + where, "you": place or "no place in your profile",
                    "status": MEETS if near else CHECK})
    if ask.get("relocate"):
        said = (relocate or "").strip().lower()
        you = {"yes": "you would relocate", "no": "you won't relocate"}.get(said, "your answers don't say")
        out.append({"what": "Relocation", "asks": ask["relocate"], "you": you,
                    "status": {"yes": MEETS, "no": SHORT}.get(said, CHECK)})
    return out


def for_job(cfg, posting, fit: dict | None = None) -> list[dict]:
    """The hard requirements of a posting (a Job) against the person's files beside the watchlist."""
    profile = degrees.profile_file(Path(cfg.path))
    answers = candidatefacts.load(candidatefacts.answers_file(Path(cfg.path)))
    return rows(asked(posting.description, posting.locations, posting.remote, fit), profile, answers,
                relocate=cfg.applicant.relocate)
