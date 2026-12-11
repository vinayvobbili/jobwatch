"""`jobwatch rejections`: every application lined up by how it ended, to test a hunch such as "most of my rejections
were an ATS filter". For each: the day applied and the day rejected, the days between, whether a screen or interview
came first, the applicant system, whether someone referred you, where the job was found, a staffing firm or not, the
title's level and kind of work, the posted pay against your target, remote or not, the posting's age when you applied,
whether it was taken down, a cover letter or not, whose headline and summary the resume carried, the ATS keyword check
of the resume kept with the application (ats.py, on this computer), the stored fit and resume scores, and what the
posting states that a form could screen on (years, degree, place, clearance, citizenship, sponsorship).

The summary compares the applications rejected with no screen or interview against the ones that reached a person
(a screen or later, whatever happened next), with the still-open ones beside them: per measure, how many have it, and
its median and spread; per kind (system, channel, level...), how many of each reached a person. `--csv` writes one row
per application.

Read-only: nothing is changed, fetched or sent, and no model is asked anything. Of a package's form answers only the
yes/no questions about a requirement answered No are named (the answers a knockout rule rejects on), read with any
saved secret masked; the resume and a cover letter are found by the files' names, and `--skip KEY` leaves an
application's package folder alone entirely.

What jobwatch records as the day rejected is the day the application was marked, which can be well after the mail. A
facts file (--facts, YAML) gives what the mail says, and corrects a channel the notes don't tell:

    greenhouse:initech:4410001:
      applied: 2026-03-02T09:15:00-06:00    # the confirmation mail
      rejected: 2026-03-02T11:40:00-06:00   # the rejection mail
      channel: referral                     # referral, recruiter or cold
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from datetime import date, datetime
from importlib import resources
from math import comb
from pathlib import Path
from statistics import mean, median
from urllib.parse import urlparse

import yaml

from . import (
    ats,
    degrees,
    levels,
    origin,
    portals,
    prep,
    prepare,
    reached,
    rolekinds,
    secretfields,
    sources,
    tablecsv,
    tailor,
)
from .config import Config
from .localday import local_day
from .package import MANIFEST, RESUME_SCORE, _safe, kind_of
from .report import BOARDS
from .store import ENDED, Store

UNSEEN, SEEN, WAITING, TALKING, OTHER = "rejected_unseen", "rejected_after_interview", "open", "in_process", "other"
GROUPS = [(UNSEEN, "Rejected, no screen or interview"), (SEEN, "Rejected after a screen or interview"),
          (WAITING, "Still open, no answer"), (TALKING, "In process (screening, interviewing, offer)"),
          (OTHER, "Withdrawn or posting closed")]
REACHED = "reached_a_person"  # SEEN and TALKING, and a withdrawn one that had a round: a person looked
COMPARED = [(UNSEEN, "Rejected unseen"), (REACHED, "Reached a person"), (WAITING, "Still open")]
CHANNELS = ("referral", "recruiter", "cold", "not recorded")
MIN_KEYWORDS = 5            # a percentage of fewer keywords than this says little: left out of the comparison
BANDS = ((0, 50), (50, 65), (65, 80), (80, 101))
DAY_BUCKETS = (("same day", 0, 0), ("next day", 1, 1), ("2-3 days", 2, 3), ("4-7 days", 4, 7),
               ("8-14 days", 8, 14), ("15-30 days", 15, 30), ("31+ days", 31, 10**6))
RESUME_SUFFIXES = (".pdf", ".docx", ".doc", ".txt", ".md")
SYSTEMS = {**BOARDS, "google": "Google Careers", "amazon": "amazon.jobs"}
_HOSTS = (("greenhouse", BOARDS["greenhouse"]), ("gh_jid=", BOARDS["greenhouse"]), ("ashbyhq", BOARDS["ashby"]),
          ("lever.co", BOARDS["lever"]), ("myworkday", BOARDS["workday"]), ("icims", BOARDS["icims"]),
          ("successfactors", "SuccessFactors"), ("taleo", "Taleo"), ("oraclecloud", BOARDS["oracle"]),
          ("brassring", "BrassRing"), ("linkedin.com", "LinkedIn link"),
          ("indeed.com", "Indeed link"), ("dice.com", "Dice link"), ("ladders", "Ladders link"))

_NO_REFERRAL = re.compile(r"\bno referral\b|\bwithout (?:a )?referral\b|\bnot referred\b|\bcold appl\w*", re.I)
_REFERRAL = re.compile(r"\breferred (?:me |them |us )?(?:by|through)\b|\breferred (?:me|us)\b|\breferral (?:from|by)\b"
                       r"|\b(?:via|with|through) (?:an? |the )?(?:employee )?referral\b|\bapplied (?:through|via) "
                       r"[\w' ]{0,30}referral\b|\bsubmitted (?:a |the |my )?referral\b|\breferral submitted\b", re.I)
_RECRUITER = re.compile(r"\brecruiter (?:reached out|contacted|messaged|submitted|called|emailed)\b"
                        r"|\b(?:via|through) (?:a |the )?(?:recruiter|staffing)\b|\binbound\b|\bsubmitted by\b", re.I)

_YEARS = re.compile(r"\b(\d{1,2})\s*(?:\+|plus\b|or more\b)?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?"
                    r"(?:years?|yrs?)\b(?=[^.;]{0,80}?\b(?:experience|exp\b|in\b|of\b|building|working))", re.I)
_EQUIVALENT = re.compile(r"\bequivalent\b[^.;]{0,40}\bexperience\b|\bor equivalent\b", re.I)
_SCREENS = (
    ("must live in or near", re.compile(r"\b(?:must|required to|need to)\s+(?:be\s+)?(?:currently\s+)?(?:located|"
                                        r"reside|residing|live|living|based)\b[^.;\n]{0,60}", re.I)),
    ("office days", re.compile(r"\b(?:\d|one|two|three|four|five)\s*(?:\+\s*)?days?\s+(?:a|per|each|every|in)\s+"
                               r"(?:week|the office|office)\b[^.;\n]{0,30}", re.I)),
    ("hybrid or on-site", re.compile(r"\b(?:this (?:is a|role is|position is)\s+)(?:hybrid|on-?site)\b[^.;\n]{0,40}",
                                     re.I)),
    ("clearance", re.compile(r"\b(?:active\s+)?(?:security|secret|top secret|ts/sci|public trust)\s+clearance\b",
                             re.I)),
    ("citizenship", re.compile(r"\b(?:U\.?S\.?|United States)\s+citizen(?:ship)?\b[^.;\n]{0,30}", re.I)),
    ("no sponsorship", re.compile(r"\b(?:not|unable to|cannot|can't|no)\b[^.;\n]{0,30}\bsponsor(?:ship)?\b", re.I)),
)
NUMBERS = (("ats", "ATS keyword coverage of the resume sent (postings with 5+ keywords)", "%"),
           ("fit", "Fit score (your resume against the posting)", ""),
           ("resume_score", "Resume score (the tailored resume, as a screener reads it)", ""),
           ("posting_age", "Days the posting had been up when you applied", " days"))
KINDS = (("system", "Applicant system"), ("channel", "How you applied"), ("found", "Where the job was found"),
         ("staffing", "Staffing firm"), ("level", "Level in the title"), ("domain", "Kind of work"),
         ("pay", "Posted pay against your target"), ("place", "Remote"), ("cover", "Cover letter sent"),
         ("wording", "Resume headline and summary"), ("closed", "Posting taken down"),
         ("not_met", "A stated requirement you don't meet (years, degree)"),
         ("said_no", "Answered No to a form's requirement question (experience, skills)"), ("month", "Month applied"))


def knockouts(description: str, locations: list[str] | None = None, remote: bool | None = None,
              years: int | None = None, education: tuple = ()) -> dict:
    """What the posting states that an application form could screen on: {years (the highest "N+ years" among its
    requirement lines, else None), degree (the lowest level its required lines name, else ""), or_equivalent,
    place (remote, or its locations), screens ([(label, phrase)]), over (what of this you don't meet, as far as
    `years` and `education` tell)}."""
    asked = [line for line, kind in prep.asks(description, most=80) if kind != "nice"]
    stated = [int(m.group(1)) for line in asked for m in _YEARS.finditer(line) if 0 < int(m.group(1)) <= 25]
    need = max(stated, default=None)
    level, equivalent = None, False
    for line in asked:
        if found := degrees.level_in(line):
            level = min(found) if level is None else min(level, min(found))
            equivalent = equivalent or bool(_EQUIVALENT.search(line))
    screens = [(label, " ".join(m.group(0).split())) for label, rx in _SCREENS if (m := rx.search(description))]
    over = []
    if years is not None and need and need > years:
        over.append(f"asks {need}+ years")
    have = max((d.level for d in education), default=0)
    if level and have and level > have and not equivalent:
        over.append(f"asks a {degrees.LEVELS[level]} degree")
    place = ("remote" if remote else "") or "; ".join((locations or [])[:2])
    return {"years": need, "degree": degrees.LEVELS.get(level, ""), "or_equivalent": equivalent, "place": place,
            "screens": screens, "over": over}


def channel(*texts: str | None) -> tuple[str, str]:
    """(referral, recruiter, cold or "not recorded", the words that say so) from an application's note and the like.
    "No referral" and "cold application" outrank the rest."""
    text = " ".join(t for t in texts if t)
    for name, rx in (("cold", _NO_REFERRAL), ("referral", _REFERRAL), ("recruiter", _RECRUITER)):
        if m := rx.search(text):
            return name, m.group(0)
    return "not recorded", ""


def system_of(urls: list[str], source: str = "", board: str = "") -> str:
    """The applicant system an application went into: from its board, else its links. A job-site link (LinkedIn,
    Indeed) doesn't say which system the company uses."""
    if source in SYSTEMS:
        return SYSTEMS[source]
    fallback = ""
    for url in (u for u in urls if u):
        if (found := sources.detect(url)) and found[0] in SYSTEMS:
            return SYSTEMS[found[0]]
        low = url.lower()
        if name := next((label for part, label in _HOSTS if part in low), ""):
            if not name.endswith(" link"):
                return name
            fallback = fallback or name
        else:
            host = urlparse(url if "//" in url else f"https://{url}").netloc.removeprefix("www.")
            fallback = fallback if fallback and not fallback.endswith(" link") else host or fallback
    return fallback or "unknown"


# A form's yes/no question about what you have or can do ("Do you have 5+ years managing engineers?"), as opposed to
# one about who you are, what you consent to or your work authorization (sponsorship has an audit of its own).
_ASKS_HAVE = re.compile(r"^\W*(?:do|have|are|can|did|will|would|is|were)\s+you\b", re.I)
_NOT_A_REQUIREMENT = re.compile(
    r"sponsor|visa|authori[sz](?:ed|ation)|immigration|work permit|citizen|previously|former|before\W*$|in the past|"
    r"ever (?:been )?(?:employed|worked)|\bworked (?:at|for)\b|employ(?:ed|ee) (?:by|of|at)|employee id|"
    r"accepted an offer|current(?:ly)? (?:an? )?(?:employ|work|engaged|serving)|relative|related to|family|spouse|"
    r"know anyone|referr|heard of|non-?compete|conflict|side business|board position|convicted|criminal|"
    r"text messages?|\bsms\b|consent|privacy|acknowledge|agree|certify|government|veteran|armed forces|served|"
    r"disabilit|gender|hispanic|latino|race|pronoun|18 years|over 18|age\b|interviewed|applied|applying|"
    r"subscribe|newsletter|opt[ -]?in|accommodation|background check|drug|resident of|nmls", re.I)
_PLACE = re.compile(r"relocat|office|on-?site|hybrid|local to|commut|days? (?:a|per|each) week|in person", re.I)
_NO = re.compile(r"^\W*no\b", re.I)


def said_no(answers: list[dict]) -> list[tuple[str, str]]:
    """(question, "place" or "experience") for each question about a requirement that a form's answers say No to:
    where you'd work (office days, relocating), or what you have done or can do (years managing, a domain, a tool).
    These are the answers a knockout rule rejects on."""
    return [(secretfields.label(q), "place" if _PLACE.search(q) else "experience") for a in answers
            if _NO.match(str(a.get("answer") or "")) and _ASKS_HAVE.match(q := str(a.get("question") or ""))
            and not _NOT_A_REQUIREMENT.search(q)]


def said_no_kind(noes: list[tuple[str, str]]) -> str:
    kinds = {kind for _, kind in noes}
    return "experience and place" if len(kinds) == 2 else f"yes: {kinds.pop()}" if kinds else "no"


def domain_of(title: str) -> str:
    """The kind of work a title names, as one label: AI security, security, AI, the customer-facing kind (rolekinds'
    own label) or software/other."""
    kinds = set(rolekinds.role_kinds(title))
    if {"security", "ai"} <= kinds:
        return "AI security"
    labels = {key: label.lower() for key, label, _ in rolekinds.ROLE_KINDS} | {"security": "security", "ai": "AI"}
    return next((labels[kind] for kind in ("security", "ai", "forward") if kind in kinds), "software/other")


def pay_against(low: int | None, high: int | None, target: int, target_max: int = 0) -> str:
    """Where a posting's yearly pay range sits against your target base: under it, around it or over it."""
    top, bottom = high or low, low or 0
    if not top:
        return "no pay posted"
    if not target:
        return "no target set"
    if top < target:
        return "posted top under your target"
    if bottom > (target_max or target):
        return "posted bottom over your target"
    return "your target is in the range"


def place_of(remote: bool | None) -> str:
    return {True: "remote", False: "on-site or hybrid"}.get(remote, "not stated")


def resume_sent(folder: Path) -> Path | None:
    """The resume file kept with an application, found by name in its folder: the package's manifest is not opened,
    since it holds the form answers. The newest, one named as a resume ahead of other documents."""
    if not folder.is_dir():
        return None
    files = [p for p in folder.iterdir()
             if p.is_file() and p.suffix.lower() in RESUME_SUFFIXES and p.name not in (MANIFEST, RESUME_SCORE)
             and kind_of(p.name) != "letter" and not re.search(r"answer|posting", p.name, re.I)]
    named = [p for p in files if kind_of(p.name) == "resume"] or [p for p in files if p.suffix.lower() == ".pdf"]
    return max(named, key=lambda p: (p.stat().st_mtime, p.name), default=None)


def letter_sent(folder: Path) -> bool:
    return folder.is_dir() and any(p.is_file() and kind_of(p.name) == "letter" and p.suffix.lower() in RESUME_SUFFIXES
                                   for p in folder.iterdir())


def wording_of(resume: Path | None, versions: list[dict] | None) -> tuple[str, str, str]:
    """(version, whose headline and summary it carries, "own", "borrowed" or "unknown") for the resume sent: the
    resume-kit version whose output it is, from `resume list --json`."""
    if not resume or versions is None:
        return "", "", "unknown"
    v = next((v for v in versions if v.get("output") and f"{v['output']}.pdf" == resume.name), None)
    if not v:
        return "", "", "unknown"
    source = (v.get("wording") or {}).get("version") or ""
    if not source:
        return v["name"], "", "unknown"
    return v["name"], source, "own" if source == v["name"] or v.get("own_summary") else "borrowed"


def _when(value) -> datetime | None:
    """A facts file's time or day as a datetime on this computer's clock; None for a day with no time."""
    if isinstance(value, datetime):
        return value.astimezone()
    if isinstance(value, str) and len(value) > 10:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
    return None


def _day(value) -> str:
    if when := _when(value):
        return when.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return local_day(value)


def load_facts(path: Path | None) -> dict[str, dict]:
    if not path:
        return {}
    data = yaml.safe_load(Path(path).expanduser().read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict) or not all(isinstance(v, dict) for v in data.values()):
        raise ValueError(f"{path}: a facts file maps job keys to {{applied, rejected, channel}}")
    for key, row in data.items():
        if unknown := set(row) - {"applied", "rejected", "channel", "note"}:
            raise ValueError(f"{path}: {key}: unknown field(s) {', '.join(sorted(unknown))}")
        if row.get("channel") not in (None, *CHANNELS):
            raise ValueError(f"{path}: {key}: channel is one of {', '.join(CHANNELS)}")
    return data


def group_of(status: str, interviewed: bool) -> str:
    if status == "rejected":
        return SEEN if interviewed else UNSEEN
    if status in ENDED:
        return OTHER
    return TALKING if status != "applied" or interviewed else WAITING


NOT_CHECKED = "not checked yet"


class AtsCache:
    """The keyword check of each application's resume, kept in a file beside the store (keyword-coverage.json), so
    the Insights tab doesn't read every PDF again on each visit. An entry holds fingerprints of the posting text and
    the resume it read: a change to either makes it count as not checked. A check the page's Prepare kept for the same
    posting and the same file (prepare.saved_ats) counts too."""

    FILE = "keyword-coverage.json"

    def __init__(self, store: Store):
        self.path = Path(store.path).parent / self.FILE
        try:
            entries = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            entries = {}
        self.entries: dict[str, dict] = entries if isinstance(entries, dict) else {}
        self.changed = False

    def look(self, cfg: Config, store: Store, job, posting, resume: Path) -> dict | None:
        """{score, keywords} of a check of this resume against this posting text, if one is kept."""
        seen, sent = prepare.posting_digest(posting), prepare.file_digest(resume)
        e = self.entries.get(job.key)
        if isinstance(e, dict) and e.get("posting") == seen and e.get("resume") == sent:
            return {"score": e.get("score"), "keywords": e.get("keywords") or 0}
        kept = prepare.saved_ats(cfg, store, job, raw=True)
        if kept and kept.get("posting") == seen and kept.get("resume") == sent and kept.get("score") is not None:
            return {"score": kept["score"], "keywords": kept.get("total", len(kept["found"]) + len(kept["missing"]))}
        return None

    def keep(self, job, posting, resume: Path, score: int | None, keywords: int) -> None:
        self.entries[job.key] = {"posting": prepare.posting_digest(posting), "resume": prepare.file_digest(resume),
                                 "score": score, "keywords": keywords, "file": resume.name,
                                 "at": datetime.now().astimezone().isoformat(timespec="seconds")}
        self.changed = True

    def save(self) -> None:
        if not self.changed:
            return
        tmp = self.path.with_name(self.FILE + ".new")
        tmp.write_text(json.dumps(self.entries, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)
        self.changed = False


def _ats(cfg: Config, store: Store, job, posting, resume: Path | None, cache: AtsCache | None = None,
         check: bool = True) -> dict:
    """The keyword check of the resume sent: from `cache` when it holds one; else worked out now (and kept in the
    cache) when `check`, else "not checked yet"."""
    if not resume:
        return {"score": None, "keywords": 0, "file": None, "why": "no resume kept"}
    if not posting.description.strip():
        return {"score": None, "keywords": 0, "file": resume.name, "why": "no posting text"}
    if cache is not None and (hit := cache.look(cfg, store, job, posting, resume)):
        return {**hit, "file": resume.name, "why": ""}
    if not check:
        return {"score": None, "keywords": 0, "file": resume.name, "why": NOT_CHECKED}
    try:
        # with a file given, nothing is saved; the patterns read the keywords, so a report over many jobs asks no model
        got = ats.check(cfg, store, job.key, resume=resume, ai=False)
    except (ValueError, OSError) as e:
        why = "no posting text" if "no posting text" in str(e) else "resume can't be read"
        return {"score": None, "keywords": 0, "file": resume.name, "why": why}
    if cache is not None:
        cache.keep(job, posting, resume, got["score"], got["total"])
    return {"score": got["score"], "keywords": got["total"], "file": resume.name, "why": ""}


def _age(applied: str, posted: datetime | None, first_seen: str | None) -> tuple[int | None, str]:
    """Days the posting had been up on the day applied: from its own date, else from when jobwatch first saw it."""
    if not applied:
        return None, ""
    on = date.fromisoformat(applied[:10])
    if posted:
        return max(0, (on - posted.date()).days), "posted"
    if seen := local_day(first_seen):
        return max(0, (on - date.fromisoformat(seen)).days), "first seen"
    return None, ""


def application(cfg: Config, store: Store, job, rec: dict, history: list[dict], reach: dict | None,
                fit: dict | None, fact: dict, years: int | None, today: date, versions: list[dict] | None = None,
                skip: bool = False, check_ats: bool = True, ats_cache: AtsCache | None = None) -> dict:
    """One application's row. skip: its package folder is not opened (no resume, letter or resume score read).
    ats_cache: keyword checks kept from before are taken from it, and new ones kept in it; with check_ats False only
    the kept ones are read."""
    status, interviewed = rec["status"], reach is not None
    link = store.linked(job)
    posting = link or job
    applied = _day(fact.get("applied")) or rec.get("applied_at") or ""
    rejected, basis, hours, hour = "", "", None, None
    if status == "rejected":
        if fact.get("rejected"):
            rejected, basis = _day(fact["rejected"]), "mail"
            sent, back = _when(fact.get("applied")), _when(fact["rejected"])
            hour = back.hour if back else None
            if sent and back and back >= sent:
                hours = round((back - sent).total_seconds() / 3600, 1)
        else:
            marked = next((h["at"] for h in reversed(history) if h["status"] == "rejected"), rec.get("status_at"))
            rejected, basis = local_day(marked), "marked"
    days = (date.fromisoformat(rejected) - date.fromisoformat(applied[:10])).days if rejected and applied else None
    found = portals._where(job, store, link)
    urls = [job.url, getattr(posting, "url", ""), rec.get("alert_url") or ""]
    who, words = channel(rec.get("note"), rec.get("via"), rec.get("next_step"))
    if fact.get("channel"):
        who, words = fact["channel"], "facts file"
    folder = Path(store.packages) / _safe(job.key)
    resume = None if skip else resume_sent(folder)
    score = None if skip else store.package(job.key).resume_score()
    answers = [] if skip else store.package(job.key).data()["answers"]  # masked: a saved secret never comes out
    noes = said_no(answers)
    version, wording_from, wording = wording_of(resume, versions)
    age, age_basis = _age(applied, posting.posted or job.posted, rec.get("first_seen"))
    closed = local_day(rec.get("closed")) if rec.get("closed") else ""
    kinds = knockouts(posting.description, posting.locations, posting.remote, years, cfg.education)
    scored_at = str((score or {}).get("scored_at") or "")[:10]
    sightings = origin.describe(job, rec)
    rank = levels.seniority(job.title)
    return {"key": job.key, "company": job.display_company, "title": job.title, "status": status,
            "group": group_of(status, interviewed), "reached": interviewed or status in reached.LADDER,
            "applied": applied[:10], "rejected": rejected, "rejected_basis": basis, "days": days, "hours": hours,
            "rejected_hour": hour, "age": (today - date.fromisoformat(applied[:10])).days if applied else None,
            "interview": reached.LABELS[reach["stage"]] if reach else "",
            "stage": reach["stage"] if reach else reached.NONE,
            "went_through": sorted(({h["status"] for h in history} | {status}) & set(reached.LADDER)),
            "system": system_of(urls, *(found or (job.source, ""))), "channel": who, "channel_words": words,
            "found": sightings[0]["label"] if sightings else "unknown",
            "staffing": "yes" if job.agency or cfg.staffing(job) else "no",
            "level": rank[1] if rank else "none named", "domain": domain_of(job.title),
            "pay_min": job.salary_min or None, "pay_max": job.salary_max or None,
            "pay": pay_against(job.salary_min, job.salary_max, cfg.pay.target, cfg.pay.target_max),
            "place": place_of(posting.remote if posting.remote is not None else job.remote),
            "posting_age": age, "posting_age_basis": age_basis,
            "closed_on": closed, "closed": "yes" if closed else "no",
            "cover": "skipped" if skip else "yes" if letter_sent(folder) else "no",
            "version": version, "wording_from": wording_from, "wording": wording,
            "ats": _ats(cfg, store, job, posting, resume, ats_cache, check_ats)
            if check_ats or ats_cache is not None
            else {"score": None, "keywords": 0, "file": resume.name if resume else None, "why": "not checked"},
            "fit": (fit or {}).get("score"), "resume_score": (score or {}).get("score"),
            "resume_score_by": (score or {}).get("scored_by") or "", "resume_scored": scored_at,
            "resume_scored_after": bool(scored_at and applied and scored_at > applied[:10]),
            "not_met": "yes" if kinds["over"] else "no", "month": applied[:7] or "unknown",
            "said_no": "skipped" if skip else said_no_kind(noes) if answers else "no answers kept",
            "said_no_to": "; ".join(q for q, _ in noes),
            "knockouts": kinds}


def quartiles(values: list[float]) -> tuple[float, float]:
    ordered = sorted(values)

    def at(q: float) -> float:
        i = q * (len(ordered) - 1)
        low = int(i)
        high = min(low + 1, len(ordered) - 1)
        return ordered[low] + (ordered[high] - ordered[low]) * (i - low)

    return at(.25), at(.75)


def spread(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    low, high = quartiles(values)
    return {"n": len(values), "median": round(median(values), 1), "mean": round(mean(values), 1),
            "q1": round(low, 1), "q3": round(high, 1), "min": min(values), "max": max(values)}


def permutation_p(a: list[float], b: list[float], rounds: int = 20000, seed: int = 1) -> float | None:
    """The two-sided chance of a difference in means at least this large if the two groups were one: a permutation
    test, which asks nothing of the numbers' shape. None with fewer than three in a group."""
    if len(a) < 3 or len(b) < 3:
        return None
    seen, pool, rng = abs(mean(a) - mean(b)), [*a, *b], random.Random(seed)
    total, hits = sum(pool), 0
    for _ in range(rounds):
        first = sum(rng.sample(pool, len(a)))
        hits += abs(first / len(a) - (total - first) / len(b)) >= seen - 1e-9
    return round((hits + 1) / (rounds + 1), 3)


def fisher_p(a: int, b: int, c: int, d: int) -> float:
    """Fisher's exact test, two-sided, of the 2x2 table [[a, b], [c, d]]: the chance of a split at least this
    lopsided if the rows didn't differ. Exact for small counts, where a chi-square isn't."""
    row, col, n = a + b, a + c, a + b + c + d

    def prob(x: int) -> float:
        return comb(col, x) * comb(n - col, row - x) / comb(n, row)

    seen = prob(a)
    return round(min(1.0, sum(p for x in range(max(0, row + col - n), min(row, col) + 1)
                              if (p := prob(x)) <= seen * (1 + 1e-9))), 3)


def why_missing(r: dict, measure: str, scorer: str = "") -> str:
    """Why a row has no number for a measure ("" when it has one)."""
    if measure == "ats":
        a = r["ats"]
        if a["score"] is None:
            return a["why"] or "not checked"
        return "" if a["keywords"] >= MIN_KEYWORDS else f"under {MIN_KEYWORDS} keywords"
    if measure == "resume_score" and r["resume_score"] is not None and scorer and r["resume_score_by"] != scorer:
        return f"scored by {r['resume_score_by'] or 'unknown'}"
    if measure == "posting_age" and r["posting_age"] is not None and r["posting_age_basis"] != "posted":
        return "no posted date"
    return "" if r[measure] is not None else {"fit": "never scored", "resume_score": "never scored",
                                              "posting_age": "no posted date"}.get(measure, "none")


def value(r: dict, measure: str, scorer: str = "") -> float | None:
    """A row's number for a measure, as the comparison counts it: an ATS check of too few keywords is none, a
    posting's age only from its own posted date, and with `scorer`, a resume score only from that scorer."""
    if why_missing(r, measure, scorer):
        return None
    return r["ats"]["score"] if measure == "ats" else r[measure]


def in_group(r: dict, group: str) -> bool:
    return r["reached"] if group == REACHED else r["group"] == group and not r["reached"]


def _timing(rows: list[dict]) -> dict:
    days = [r["days"] for r in rows if r["days"] is not None and r["days"] >= 0]
    hours = [r["hours"] for r in rows if r["hours"] is not None]
    clock = [r["rejected_hour"] for r in rows if r["rejected_hour"] is not None]
    return {"n": len(days), "median": median(days) if days else None,
            "buckets": {label: sum(low <= d <= high for d in days) for label, low, high in DAY_BUCKETS},
            "from_mail": sum(r["rejected_basis"] == "mail" and r["days"] is not None for r in rows),
            "hours_known": len(hours), "within_1h": sum(h <= 1 for h in hours),
            "within_24h": sum(h <= 24 for h in hours),
            "clock_known": len(clock), "off_hours": sum(h < 7 or h >= 20 for h in clock)}


MIN_DECIDED = 8  # a kind and the rest each need this many decided either way before they're tested against each other


def kind_table(rows: list[dict], field: str) -> dict:
    """{value: {n, reached, unseen, open, other, rate, p}} for one kind: rate is the share that reached a person of
    the ones decided either way (reached a person, or rejected unseen), None when none were; p is Fisher's exact test
    of that share against all the other values' together, None when either side has under MIN_DECIDED decided."""
    table = {}
    all_reached = sum(r["reached"] for r in rows)
    all_unseen = sum(in_group(r, UNSEEN) for r in rows)
    for v in sorted({str(r[field]) for r in rows}):
        mine = [r for r in rows if str(r[field]) == v]
        got = {"n": len(mine), "reached": sum(r["reached"] for r in mine),
               "unseen": sum(in_group(r, UNSEEN) for r in mine), "open": sum(in_group(r, WAITING) for r in mine)}
        got["other"] = got["n"] - got["reached"] - got["unseen"] - got["open"]
        decided = got["reached"] + got["unseen"]
        got["rate"] = round(100 * got["reached"] / decided) if decided else None
        rest = (all_reached - got["reached"], all_unseen - got["unseen"])
        got["p"] = fisher_p(got["reached"], got["unseen"], *rest) \
            if decided >= MIN_DECIDED and sum(rest) >= MIN_DECIDED else None
        table[v] = got
    return dict(sorted(table.items(), key=lambda kv: -kv[1]["n"]))


def summarize(rows: list[dict], scorer: str = "") -> dict:
    """The comparison. scorer: count only the resume scores this scorer made (as `scored_by` names it), so one
    model's scores aren't mixed with another's."""
    out = {"applications": len(rows), "rejected": sum(r["status"] == "rejected" for r in rows),
           "groups": {g: sum(r["group"] == g for r in rows) for g, _ in GROUPS},
           "reached": sum(r["reached"] for r in rows),
           "timing": {"unseen": _timing([r for r in rows if r["group"] == UNSEEN]),
                      "after_interview": _timing([r for r in rows if r["group"] == SEEN])},
           "numbers": {}, "p": {}, "missing": {}, "why_missing": {}, "bands": [], "by": {}, "scorer": scorer,
           "scorers": dict(Counter(r["resume_score_by"] or "unknown" for r in rows if r["resume_score"] is not None))}
    def have(group: str, measure: str) -> list[float]:
        return [v for r in rows if in_group(r, group) and (v := value(r, measure, scorer)) is not None]

    for measure, _, _ in NUMBERS:
        out["numbers"][measure] = {g: spread(have(g, measure)) for g, _ in COMPARED}
        out["missing"][measure] = {g: sum(value(r, measure, scorer) is None for r in rows if in_group(r, g))
                                   for g, _ in COMPARED}
        out["why_missing"][measure] = {g: dict(Counter(why for r in rows if in_group(r, g)
                                                       and (why := why_missing(r, measure, scorer))))
                                       for g, _ in COMPARED}
        out["p"][measure] = permutation_p(have(REACHED, measure), have(UNSEEN, measure))
    for name, pool in (("all", rows), ("cold or not recorded", [r for r in rows if r["channel"] in
                                                                 ("cold", "not recorded")])):
        for low, high in BANDS:
            band = [r for r in pool if (v := value(r, "ats")) is not None and low <= v < high]
            decided = sum(r["reached"] or in_group(r, UNSEEN) for r in band)
            out["bands"].append({"pool": name, "band": f"{low}-{min(high - 1, 100)}%", "n": len(band),
                                 "reached": sum(r["reached"] for r in band),
                                 "unseen": sum(in_group(r, UNSEEN) for r in band),
                                 "open": sum(in_group(r, WAITING) for r in band),
                                 "rate": round(100 * sum(r["reached"] for r in band) / decided) if decided else None})
    out["by"] = {field: kind_table(rows, field) for field, _ in KINDS}
    out["by"]["screen"] = {label: kind_table([{**r, "screen": "yes" if any(s == label for s, _ in
                                                                            r["knockouts"]["screens"]) else "no"}
                                              for r in rows], "screen") for label, _ in _SCREENS}
    return out


def build(cfg: Config, store: Store, facts: dict[str, dict] | None = None, years: int | None = None,
          today: date | None = None, skip: tuple[str, ...] = (), versions: list[dict] | None = None,
          check_ats: bool = True, scorer: str = "") -> dict:
    """{"today", "years", "applications": every application, newest rejection first, "summary", "unmatched": facts
    keys that name no application}. versions: resume-kit's (`resume list --json`), to tell whose headline each resume
    carried; None leaves that unknown. skip: job keys (or endings of them) whose package folders stay closed. scorer:
    see summarize."""
    today, facts = today or date.today(), facts or {}
    years = years if years is not None else cfg.pay.years
    rows = applications(cfg, store, facts, years, today, skip, versions, check_ats)
    return {"today": today.isoformat(), "years": years, "applications": rows, "summary": summarize(rows, scorer),
            "unmatched": sorted(set(facts) - {r["key"] for r in rows})}


def applications(cfg: Config, store: Store, facts: dict[str, dict], years: int | None, today: date,
                 skip: tuple[str, ...] = (), versions: list[dict] | None = None, check_ats: bool = True,
                 ats_cache: AtsCache | None = None) -> list[dict]:
    """Every application's row (see application), newest rejection first."""
    pairs = store.applications()
    keys = [j.key for j, _ in pairs]
    history, reach, fits = store.status_history(keys), reached.find(store, pairs, today), store.scores("")
    rows = [application(cfg, store, job, rec, history.get(job.key, []), reach.get(job.key), fits.get(job.key),
                        facts.get(job.key, {}), years, today, versions,
                        skip=any(job.key == s or job.key.endswith(s) for s in skip), check_ats=check_ats,
                        ats_cache=ats_cache)
            for job, rec in pairs]
    rows.sort(key=lambda r: (r["rejected"], r["applied"]), reverse=True)
    return rows


def unscored(rows: list[dict]) -> list[str]:
    """The keys of the applications decided either way (reached a person, or rejected unseen) whose resume can be
    scored and has no score: a resume-kit version built it and the posting has text. `jobwatch resume-score` takes
    them, so both sides of the comparison get scores from one scorer."""
    return [r["key"] for r in rows if (r["reached"] or in_group(r, UNSEEN)) and r["version"]
            and r["resume_score"] is None and r["ats"]["why"] != "no posting text"]


def versions_of(cfg: Config) -> list[dict] | None:
    """resume-kit's versions, or None when resume-kit isn't there or can't list them."""
    try:
        return tailor._versions(tailor.command(cfg.resume_kit))
    except tailor.TailorError:
        return None


CSV_COLUMNS = ("key", "company", "title", "status", "group", "reached", "interview", "applied", "rejected",
               "rejected_basis", "days", "hours", "rejected_hour", "system", "channel", "channel_words", "found",
               "staffing", "level", "domain", "pay_min", "pay_max", "pay", "place", "posting_age", "posting_age_basis",
               "closed_on", "cover", "version", "wording_from", "wording", "ats_score", "ats_keywords", "ats_file",
               "ats_why", "fit", "resume_score", "resume_score_by", "resume_scored", "resume_scored_after",
               "asks_years", "asks_degree", "or_equivalent", "not_met", "screens", "said_no", "said_no_to")


def to_csv(rows: list[dict]) -> str:
    """One line per application, every column the summary reads."""
    lines = []
    for r in rows:
        k = r["knockouts"]
        flat = {**r, "ats_score": r["ats"]["score"], "ats_keywords": r["ats"]["keywords"],
                "ats_file": r["ats"]["file"], "ats_why": r["ats"]["why"], "asks_years": k["years"],
                "asks_degree": k["degree"], "or_equivalent": k["or_equivalent"], "not_met": "; ".join(k["over"]),
                "screens": "; ".join(label for label, _ in k["screens"])}
        lines.append([flat.get(c) for c in CSV_COLUMNS])
    return tablecsv.to_csv(CSV_COLUMNS, lines)


_ICONS = {"ats": "🔑", "fit": "🧩", "resume_score": "📄", "posting_age": "📅"}
_RANGES = {"ats": (0, 100), "fit": (0, 100), "resume_score": (0, 100)}


def html(view: dict) -> str:
    """A page of its own (no server, nothing fetched): each measure's values as dots per group with the median, the
    days to an unseen rejection, and each kind's share that reached a person."""
    s = view["summary"]
    points = {m: {g: [{"v": v, "label": f"{r['company']}: {r['title']}"} for r in view["applications"]
                      if in_group(r, g) and (v := value(r, m, s["scorer"])) is not None] for g, _ in COMPARED}
              for m, _, _ in NUMBERS}
    measures = [{"key": m, "title": title, "unit": unit.strip() if unit == "%" else "", "icon": _ICONS[m],
                 "min": _RANGES.get(m, (None, None))[0], "max": _RANGES.get(m, (None, None))[1]}
                for m, title, unit in NUMBERS]
    data = {"today": view["today"], "summary": s, "points": points, "measures": measures,
            "kinds": [list(k) for k in KINDS if k[0] != "month"]}
    page = resources.files("jobwatch").joinpath("data/rejections.html").read_text(encoding="utf-8")
    # </script> inside a title would end the script: JSON's < keeps it text
    return page.replace("/*DATA*/null", json.dumps(data, default=str).replace("<", "\\u003c"))


def _cell(v, width: int) -> str:
    text = "-" if v is None or v == "" else str(v)
    return (text if len(text) <= width else text[:width - 1] + "…").ljust(width)


def _md(day: str) -> str:
    return f"{int(day[5:7])}/{int(day[8:10])}" if day else ""


def table(rows: list[dict]) -> list[str]:
    columns = (("applied", 7), ("rejected", 8), ("days", 4), ("interview first", 20), ("system", 15),
               ("channel", 12), ("ATS", 8), ("fit", 3), ("res", 4), ("yrs", 3), ("degree", 10), ("place", 22))
    out = ["  ".join(_cell(n, w) for n, w in columns) + "  company: title"]
    for r in rows:
        a, k = r["ats"], r["knockouts"]
        days = None if r["days"] is None else f"{r['days']}" + ("" if r["rejected_basis"] == "mail" else "*")
        score = None if a["score"] is None else f"{a['score']}% /{a['keywords']}"
        degree = k["degree"] + ("~" if k["degree"] and k["or_equivalent"] else "")
        values = (_md(r["applied"]), _md(r["rejected"]), days, r["interview"] or "none", r["system"], r["channel"],
                  score, None if r["fit"] is None else round(r["fit"]),
                  None if r["resume_score"] is None else round(r["resume_score"]), k["years"], degree, k["place"])
        out.append("  ".join(_cell(v, w) for v, (_, w) in zip(values, columns, strict=True))
                   + f"  {r['company']}: {r['title']}")
        extra = [f"{label}: \"{phrase}\"" for label, phrase in k["screens"]]
        if k["over"]:
            extra.insert(0, "NOT MET: " + ", ".join(k["over"]))
        if a["why"]:
            extra.append(f"ATS: {a['why']}")
        if extra:
            out.append("      " + " | ".join(extra))
    return out


def _spread_line(label: str, s: dict, missing: int, unit: str = "") -> str:
    lack = f"  ({missing} without)" if missing else ""
    if not s["n"]:
        return f"  {label:<18} n=0{lack}"
    return (f"  {label:<18} n={s['n']:<4} median {s['median']}{unit}  middle half {s['q1']}-{s['q3']}  "
            f"range {s['min']}-{s['max']}{lack}")


def summary_lines(s: dict) -> list[str]:
    out = [f"{s['applications']} applications, {s['rejected']} rejected, {s['reached']} reached a person (a screen "
           "or later, whatever came next)"]
    out += [f"  {label}: {s['groups'][g]}" for g, label in GROUPS]
    for key, label in (("unseen", "no screen or interview"), ("after_interview", "after a screen or interview")):
        t = s["timing"][key]
        out += ["", f"Days from applying to rejection, {label} (n={t['n']}, median {t['median']}; "
                    f"{t['from_mail']} timed by the mail, the rest by the day marked):",
                "  " + ", ".join(f"{b}: {n}" for b, n in t["buckets"].items())]
        if t["hours_known"]:
            out.append(f"  of {t['hours_known']} with both mails' times: {t['within_1h']} within 1 hour, "
                       f"{t['within_24h']} within 24 hours")
        if t["clock_known"]:
            out.append(f"  of {t['clock_known']} rejection mails with a time: {t['off_hours']} sent before 7:00 or "
                       "after 20:00")
    for measure, title, unit in NUMBERS:
        p = s["p"][measure]
        out += ["", f"{title}:"]
        out += [_spread_line(label, s["numbers"][measure][g], s["missing"][measure][g], unit) for g, label in COMPARED]
        out.append(f"  reached vs unseen, chance of a gap in means this large with no real difference: "
                   f"{'too few to say' if p is None else p}")
        for g, label in COMPARED:
            if why := s["why_missing"][measure][g]:
                out.append(f"  without, {label.lower()}: " + ", ".join(f"{k} {n}" for k, n in
                                                                        sorted(why.items(), key=lambda kv: -kv[1])))
        if measure == "resume_score" and s["scorers"]:
            out.append("  resume scores kept, by scorer: " + ", ".join(f"{k} {n}" for k, n in s["scorers"].items())
                       + (f"; only {s['scorer']}'s are compared" if s["scorer"] else ""))
    out += ["", "By ATS band (reached: of those decided either way, the share that reached a person):"]
    for b in s["bands"]:
        rate = "-" if b["rate"] is None else f"{b['rate']}%"
        out.append(f"  {b['pool']:<22} {b['band']:<8} n={b['n']:<4} reached {b['reached']:<3} rejected unseen "
                   f"{b['unseen']:<3} open {b['open']:<3} reached {rate}")
    titles = dict(KINDS)
    for field, table_ in s["by"].items():
        if field == "screen":
            continue
        out += ["", f"{titles[field]}:"]
        out += [_kind_line(v, r) for v, r in table_.items()]
    out += ["", "What the posting states a form could screen on (yes: the posting says it):"]
    for label, table_ in s["by"]["screen"].items():
        out += [_kind_line(f"{label}: {v}", r) for v, r in table_.items()]
    tables = [t for field, t in s["by"].items() if field != "screen"] + list(s["by"]["screen"].values())
    # a yes/no kind's two lines are one test
    tests = sum(min(n, 1) if len(t) == 2 else n for t in tables if (n := sum(r["p"] is not None for r in t.values())))
    out +=["", f"p: Fisher's exact test of a kind's share that reached a person against all the rest's; {tests} were "
                f"tested, so about {round(tests * .05)} would come under 0.05 by chance alone.",
            "Small sample: read gaps of a few points, or groups under about 20, as noise. Open applications are "
            "newer than rejected ones; scores may be made after the day applied, by different models; the "
            "keyword check is jobwatch's own, not any employer's system."]
    return out


def _kind_line(v: str, r: dict) -> str:
    rate = "-" if r["rate"] is None else f"{r['rate']}%"
    p = "" if r["p"] is None else f"  p={r['p']}"
    return (f"  {v:<34} n={r['n']:<4} reached {r['reached']:<3} rejected unseen {r['unseen']:<3} open {r['open']:<3} "
            f"other {r['other']:<3} reached of decided {rate}{p}")


def render(view: dict, everything: bool = False) -> str:
    rows = [r for r in view["applications"] if everything or r["status"] == "rejected"]
    out = [f"Applications as of {view['today']}" + ("" if everything else ", rejected only"), "",
           *table(rows), "",
           "days: * = counted to the day it was marked rejected, not to a mail. ATS: percent / keywords checked. "
           "res: resume score. yrs, degree, place: what the posting states (~ or equivalent experience).", "",
           *summary_lines(view["summary"])]
    if view["unmatched"]:
        out += ["", "Facts for keys that name no application: " + ", ".join(view["unmatched"])]
    return "\n".join(out)
