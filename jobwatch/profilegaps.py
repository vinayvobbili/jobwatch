"""Gaps the fit scorer keeps finding that your own profile says you have: what to put on the resume, and what's real.

A fit score reads only the resume file (`resume:` in the watchlist), never resume-kit's fact library (profile.yaml)
or the story file. So a skill the profile states but the resume leaves out is scored a gap, job after job. This reads
the gaps of every scored job (each job's newest score), pulls the skill and tool names out of them (a skill from the
learning catalog, data/learning.yaml, or a name in a list: "Production Python: FooQL, Barpy, bazkit"), counts the jobs
that list each, and checks each name against the profile's facts (by id) and the resume's text:

- in your profile, not on your resume: fix candidates (pick the fact into the base resume);
- on your resume, still a gap: the scorer wants more than the name (depth, daily use, a number);
- in neither: real gaps (never add one to the profile unless it's true).

Nothing is scored, sent or changed.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from .learn import YEARS, blocker, catalog

# A slash inside an acronym pair (CI/CD, TCP/IP) is part of the name, not a list separator.
ACRONYM_SLASH = re.compile(r"\b([A-Z][A-Za-z0-9]{0,4})/([A-Z][A-Za-z0-9]{0,4})\b")
SLASH = "∕"  # stands in for the protected slash while a gap is split
SPLIT = re.compile(r"[,;:()\[\]/]|\s+(?:and/or|and|or|e\.g\.|i\.e\.|including|such as|like|plus|via|with|using)\s+"
                   r"|\s[-–—]\s", re.I)
LEAD = re.compile(r"^(?:(?:and|or|e\.g\.|i\.e\.|strong|deep|solid|proven|hands-on|production|production-grade|"
                  r"professional|advanced|expert|extensive|working|practical|demonstrated|modern|"
                  r"experience|experienced|expertise|proficiency|proficient|knowledge|familiarity|familiar|"
                  r"understanding|skills?|background|in|with|of|using|the|a|an)\s+)+", re.I)
YEARS_LEAD = re.compile(r"^\d+\+?\s*(?:or more\s+)?(?:years?|yrs)\b(?:\s+of)?(?:\s+(?:experience|hands-on))?"
                        r"(?:\s+(?:in|with))?\s*", re.I)
TRAIL = re.compile(r"(?:\s+(?:experience|expertise|knowledge|skills?|proficiency))+$", re.I)
# List words that name no skill: "..., or similar", "and others".
STOP = {"similar", "others", "other", "etc", "equivalent", "related", "more", "any", "various", "both", "all",
        "same", "comparable", "alternatives", "tools", "frameworks", "languages", "platforms", "experience",
        "expertise", "knowledge", "skills", "exposure", "familiarity", "proficiency", "understanding", "ability",
        "background", "e.g", "i.e", "eg", "ie", "plus", "strong", "deep", "hands-on",
        # one word that names a field or a team, not a skill ("HR, Finance, Legal")
        "engineering", "security", "development", "design", "legal", "finance", "hr", "marketing", "sales",
        "operations", "product", "business", "data", "cloud", "software", "systems", "system", "platform",
        "infrastructure", "management", "leadership", "strategy", "research", "support", "technology", "technical",
        "services", "enterprise", "production", "testing", "architecture", "compliance", "governance", "risk"}
# A lowercase word with an everyday English ending (routing, integration, security, protocols) is a word, not a
# tool's name; bazkit and foo-cli aren't.
ENGLISH = re.compile(r"(?:ing|tion|sion|ity|ment|ance|ence|ness|ship|ure|age|ics|ous|ive|ial|ual|ary|ery|ed|ly|"
                     r"[lnrtkdmpe]s)$")
MOST_WORDS = 3
WORDS = Path("/usr/share/dict/words")  # where there is one (macOS, most Linux): everyday words, never tool names


@lru_cache(maxsize=1)
def _dictionary() -> frozenset[str]:
    try:
        return frozenset(w.strip().lower() for w in WORDS.read_text(encoding="utf-8", errors="replace").split())
    except OSError:
        return frozenset()


def _everyday(word: str) -> bool:
    """A lowercase word that is a plain English word (cost, process, two), not a tool's name (bazkit)."""
    return bool(ENGLISH.search(word)) or word in _dictionary()


def _termy(word: str, first: bool) -> bool:
    """Whether a word looks like a name: inner capitals (FooQL), an acronym (ABC), letters mixed with digits or
    .+# (Foo.js, C++), or a capital that doesn't start the gap."""
    core = word.strip(".'\"")
    if len(core) < 2 and core not in ("C", "R"):
        return False
    if any(c.isupper() for c in core[1:]) or re.search(r"[A-Za-z][0-9.+#]|[0-9+#][A-Za-z]", core):
        return True
    return core[:1].isupper() and not first


def terms(gap: str) -> list[str]:
    """The skill and tool names one gap names: list items and capitalized names of one to three words, with
    "strong", "experience in" and the like taken off. Lowercase words count only in a list of mostly names."""
    text = ACRONYM_SLASH.sub(rf"\1{SLASH}\2", gap.strip())
    raw = [p.strip() for p in SPLIT.split(text)]
    kinds = []  # (part, kind): name, first (a capital that starts the gap), lower (a lowercase word)
    for n, p in enumerate(raw):
        p = p.strip(" .'\"’")
        p = TRAIL.sub("", LEAD.sub("", YEARS_LEAD.sub("", p))).strip(" .'\"’").replace(SLASH, "/")
        words = p.split()
        if not words or len(words) > MOST_WORDS or YEARS.search(p) or p.lower() in STOP:
            continue
        starts = n == 0 and raw[0].startswith(words[0])
        if any(_termy(w, first=starts and i == 0) for i, w in enumerate(words)):
            kinds.append((p, "name"))
        elif starts and len(words) == 1 and _termy(p, first=False):
            # "Barpy and QuuxDB" names Barpy; "Pipelines: FooQL, Barpy" is a heading, not a name
            if not text[len(p):].lstrip().startswith(":"):
                kinds.append((p, "first"))
        elif len(words) == 1 and re.fullmatch(r"[a-z][a-z0-9_-]+", p) and not _everyday(p):
            kinds.append((p, "lower"))
    names = sum(k == "name" for _, k in kinds)
    lower = sum(k == "lower" for _, k in kinds)
    keep = {"name"}
    if names or len(kinds) == 1:  # a capital that starts a list of names, or a gap that is one name ("Barpy")
        keep.add("first")
    if lower and names >= lower:  # "FooQL, Barpy, bazkit": a list of names, so bazkit is one too
        keep.add("lower")
    return [p for p, k in kinds if k in keep]


def _pattern(term: str) -> re.Pattern:
    return re.compile(rf"(?<![\w.]){re.escape(term)}(?![\w])", re.I)


def facts(profile: object, at: str = "") -> list[tuple[str, str]]:
    """Every fact in a resume-kit profile as (id, text): a string's id is the key it sits under (resume-kit's ids
    are unique across skills, role bullets and open-source items); a list item's is its list's key."""
    if isinstance(profile, str):
        return [(at, profile)]
    if isinstance(profile, dict):
        return [f for k, v in profile.items() for f in facts(v, str(k))]
    if isinstance(profile, list):
        return [f for v in profile for f in facts(v, at)]
    return []


def load_facts(path: Path | None) -> list[tuple[str, str]]:
    if not path or not path.is_file():
        return []
    try:
        return facts(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return []


@dataclass
class Term:
    name: str
    pattern: re.Pattern
    jobs: set[str] = field(default_factory=set)
    example: str = ""          # one gap that names it
    fact_ids: list[str] = field(default_factory=list)
    on_resume: bool = False

    @property
    def in_profile(self) -> bool:
        return bool(self.fact_ids)

    @property
    def kind(self) -> str:
        if self.on_resume:
            return "on_resume"
        return "profile_only" if self.in_profile else "neither"

    def as_dict(self) -> dict:
        return {"term": self.name, "jobs": len(self.jobs), "kind": self.kind, "fact_ids": self.fact_ids,
                "on_resume": self.on_resume, "example": self.example}


KINDS = {"profile_only": "In your profile, not on your resume (fix candidates: pick the fact into the base resume)",
         "on_resume": "On your resume, still a gap (the scorer wants more than the name: depth, daily use, a number)",
         "neither": "In neither (real gaps: add one only if it's true and you confirm it)"}


def gap_lines(fit: dict | None) -> list[str]:
    """A fit score's gaps: its must-haves not met (or, saved without that list, its requirements judged missing)."""
    if not fit:
        return []
    if gaps := fit.get("gaps"):
        return [str(g) for g in gaps]
    return [str(r.get("requirement") or "") for r in fit.get("requirements") or [] if r.get("verdict") == "not_met"]


def names_in(gap: str) -> list[tuple[str, re.Pattern]]:
    """The names one gap asks for, each with the pattern that finds it: a catalog skill by its own name and
    patterns (so EKS counts as Kubernetes), else the name as written."""
    out, skills = [], [s for s in catalog() if s.found_in(gap)]
    for s in skills:
        out.append((s.name, s.pattern))
    for t in terms(gap):
        if not any(s.found_in(t) for s in skills):
            out.append((t, _pattern(t)))
    return out


def audit(scored: list[tuple[str, dict]], profile: list[tuple[str, str]], resume: str, min_jobs: int = 2) -> list[Term]:
    """scored: (job key, fit) per scored job. Every name its gaps ask for in at least min_jobs jobs, most jobs first,
    each checked against the profile's facts and the resume's text. Gaps no course or resume line closes (a
    clearance, a degree, travel) are left out."""
    found: dict[str, Term] = {}
    spelled: dict[str, Counter] = {}
    for key, fit in scored:
        for gap in gap_lines(fit):
            if blocker(gap):
                continue
            for name, pattern in names_in(gap):
                k = name.lower()
                t = found.setdefault(k, Term(name, pattern, example=gap))
                t.jobs.add(key)
                spelled.setdefault(k, Counter())[name] += 1
    out = []
    for k, t in found.items():
        if len(t.jobs) < min_jobs:
            continue
        t.name = spelled[k].most_common(1)[0][0]
        t.fact_ids = sorted({fid for fid, text in profile if t.pattern.search(text)})
        t.on_resume = bool(t.pattern.search(resume))
        out.append(t)
    out.sort(key=lambda t: (-len(t.jobs), t.name.lower()))
    return out


def job_view(fit: dict | None, profile: list[tuple[str, str]], resume: str) -> list[dict]:
    """One job's gaps, each with the names it asks for, where each one is (profile fact ids, resume) and, when the
    score kept it, the scorer's reason for its verdict."""
    rows = (fit or {}).get("requirements") or []
    why = {str(r.get("requirement") or ""): str(r.get("reasoning") or "") for r in rows}
    rows = []
    for gap in gap_lines(fit):
        names = []
        for name, pattern in names_in(gap):
            names.append({"term": name, "fact_ids": sorted({fid for fid, text in profile if pattern.search(text)}),
                          "on_resume": bool(pattern.search(resume))})
        rows.append({"gap": gap, "terms": names, "blocker": blocker(gap), "reasoning": why.get(gap, "")})
    return rows


def _where(fact_ids: list[str], on_resume: bool, most: int = 4) -> str:
    shown = ", ".join(fact_ids[:most]) + (f" and {len(fact_ids) - most} more" if len(fact_ids) > most else "")
    return (f"profile: {shown}" if fact_ids else "not in profile") + ("; on resume" if on_resume else "; not on resume")


def render(found: list[Term], jobs: int, top: int = 15) -> str:
    lines = [f"Names the fit scorer lists as gaps, across {jobs} scored jobs, checked against your profile and "
             "resume.", ""]
    for kind, title in KINDS.items():
        rows = [t for t in found if t.kind == kind]
        lines.append(f"{title}: {len(rows)}")
        for t in rows[:top]:
            lines.append(f"- {t.name}: {len(t.jobs)} jobs; {_where(t.fact_ids, t.on_resume)}")
        if len(rows) > top:
            lines.append(f"  ... and {len(rows) - top} more (--top)")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_job(key: str, rows: list[dict]) -> str:
    if not rows:
        return f"{key}: its fit score lists no gaps.\n"
    lines = [f"{key}: {len(rows)} gaps"]
    for r in rows:
        lines.append(f"- {r['gap']}" + (f" ({r['blocker']}: no resume line closes it)" if r["blocker"] else ""))
        for t in r["terms"]:
            lines.append(f"    {t['term']}: {_where(t['fact_ids'], t['on_resume'])}")
        if r.get("reasoning"):
            lines.append(f"    why: {r['reasoning']}")
    return "\n".join(lines) + "\n"


def to_json(found: list[Term], jobs: int) -> str:
    return json.dumps({"jobs": jobs, "terms": [t.as_dict() for t in found]}, indent=2, ensure_ascii=False)
