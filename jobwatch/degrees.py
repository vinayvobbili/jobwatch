"""Degree requirements a fit score called a gap, though your education meets them.

A fit score judges each requirement against the resume as the scorer's model read it, and it can lose a degree's
level on the way ("MS in Computer Science" read as a subject with no level), so a posting's "Bachelor's degree in
Computer Science or a related discipline" comes back partly met and lands among the gaps. The profile jobwatch
reads (profile.yaml, the facts resume-kit builds resumes from: next to the watchlist, else resume-kit's content
folder) lists the degrees themselves. Where a gap or a requirement row is a plain degree requirement and a degree in
the profile is at that level or above, in the field asked for (or a related one, when the posting says so), the gap
is dropped and the requirement counts as met, and the number is worked out again from the verdicts (shortlist-ai's
score_of). It happens when a score is read, so stored scores are corrected too: nothing stored is changed and nothing
is scored again. No model is asked: the lines are matched by pattern.

Conservative on purpose: a PhD requirement (one that offers no lower degree instead), a field the profile lacks, and
a line that also asks for years of experience, a certification or a clearance are left alone. With no education in
the profile nothing changes.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .gaplist import SEPARATOR, split_gap  # SEPARATOR: how a gap string can join several requirements
from .quotedrop import _flag, _score

LEVELS = {1: "bachelor's", 2: "master's", 3: "doctorate"}

# A level named in words, or by an abbreviation (case matters: "MS Office" is no degree).
_DOCTORATE = re.compile(r"ph\.?\s?d\b|doctor(?:ate|al)?\b", re.I)
_MASTER_WORD = re.compile(r"\bmaster(?:'?s)?\b|\bgraduate degree\b", re.I)
_BACHELOR_WORD = re.compile(r"\bbachelor(?:'?s)?\b|\bundergraduate\b", re.I)
# "MS" before a software product's name is its vendor, not a degree ("MS Project Management" is one).
_MS_PRODUCT = (r"(?!M\.?S\.?[\s-]+(?i:office|sql|excel|word|outlook|power ?point|power ?bi|power ?shell|access|teams|"
               r"windows|azure|visio|project(?!\s+management)|exchange|share ?point|dynamics|active directory|intune|"
               r"sentinel|defender|365|server|visual studio)\b)")
# BA and BE without dots are words too (a business analyst, a heading in capitals): in running text they count only
# before their subject ("BA in History", "BE in Electrical Engineering").
_BARE_BA_BE = r"BA(?=\s+in\s)|BE(?=\s+in\s+[A-Z][a-z])"
_MASTER_ABBR = re.compile(r"(?<![A-Za-z])" + _MS_PRODUCT + r"(?:M\.?S\.?c?|M\.?Tech|M\.?Eng|MBA)(?![A-Za-z])")
_BACHELOR_ABBR = re.compile(r"(?<![A-Za-z])(?:B\.?S\.?c?|B\.?Tech|B\.[AE]\.?|B\.?Eng|" + _BARE_BA_BE + r")(?![A-Za-z])")
# A profile's degree line is no running text: one that starts "BA" or "BE" names the degree.
_LEADING_BA_BE = re.compile(r"\s*(?:BA|BE)(?![A-Za-z])")
# What makes a gap a degree requirement: a word, or an abbreviation followed by its subject ("BS in Physics",
# "MS, Computer Science"). A comma counts only before a technical subject: "Jackson, MS, with travel" is a place.
_DEGREE_WORD = re.compile(r"\bdegrees?\b|\bbachelor|\bmaster(?:'?s)?\b|\bundergraduate\b|ph\.?\s?d\b|\bdoctorate\b",
                          re.I)
_ABBR_IN = re.compile(r"(?<![A-Za-z])(?:(?:B\.?S\.?c?|B\.[AE]|B\.?Tech|B\.?Eng|M\.?S\.?c?|M\.?Tech|M\.?Eng|MBA)\.?"
                      r"(?:\s+in\b|,\s*(?=(?:Comput|Software|Information|Cyber|Engineering|Electrical|Mathematics|"
                      r"Statistics|Data Science|Physics)))|" + _BARE_BA_BE + r")")
_EXPERIENCE_ALTERNATIVE = re.compile(r"\b(?:or\s+)?(?:equivalent|related|relevant|practical|work|professional)"
                                     r"(?:\s+(?:work|practical|advanced|technical|professional|industry))*"
                                     r"\s+experience\b", re.I)
# What says something else may stand in for the degree. It asks for nothing more, so it is set aside before a line
# is read: "(relevant experience may be considered in lieu)", "or an equivalent combination of education and ...".
_SUBSTITUTE = (r"(?:\bin lieu\b|\bequivalent (?:combination|(?:practical |work |professional )?experience"
               r"|(?:advanced )?(?:education|training))"
               r"|\bexperience (?:may|can|will) (?:be )?(?:considered|substitut|accepted)|\bsubstitut)")
_SUBSTITUTE_BRACKET = re.compile(r"\s*[(\[][^()\[\]]*?" + _SUBSTITUTE + r"[^()\[\]]*[)\]]", re.I)
# The same as the line's tail, from the comma, semicolon or "or" that starts it, or "or 8+ years ..." (another way
# in than the degree). A tail that goes on to ask for something more stays.
_TAIL_REST = r"(?:(?!\bplus\b|\bwith\b|\bmust\b|certif|clearance).)*$"
_SUBSTITUTE_TAIL = re.compile(
    r"(?:(?:[,;]|\s[-\u2013\u2014]|\bor\b)(?:(?![,;]|\bor\b).)*?" + _SUBSTITUTE
    + r"|[,;]?\s*\bor\s+(?:a\s+minimum\s+of\s+|at\s+least\s+)?\d+\s*\+?\s*years?\b)" + _TAIL_REST, re.I)
# What else a line asks for makes it more than a degree: dropping it would hide the rest.
_MORE_THAN_DEGREE = re.compile(r"\byears?\b|\byrs?\b|\bexperience\b|certif|clearance|licen[cs]e|proficien", re.I)
_QUALIFIER = re.compile(r"\brelated\b|\brelevant\b|\bequivalent\b|\bsimilar\b|\btechnical\b|\banalytical\b"
                        r"|\bquantitative\b|\bscientific\b|\bSTEM\b", re.I)
# Words that take any technical degree. Without them, "Computer Science or a related field" takes the fields next to
# computing only (computing and math families, electrical and computer engineering), not every kind of engineering.
_ANY_TECHNICAL = re.compile(r"\btechnical\b|\banalytical\b|\bquantitative\b|\bscientific\b|\bSTEM\b", re.I)
_NEAR_COMPUTING = frozenset({"computing", "math"})
_ELECTRICAL = re.compile(r"electri|electronic", re.I)
# A doctorate offered beside a lower degree ("Master's or Ph.D.", "BS/MS/PhD", "PhD or Master's") isn't required.
_LOWER = r"(?:master|bachelor|M\.?S\.?c?\b|B\.?S\.?c?\b|MBA\b)"
_DOCTORATE_OPTIONAL = re.compile(
    r"(?:\bor\b|/)\s*(?:an?\s+)?(?:ph\.?\s?d|doctor)"
    r"|(?:ph\.?\s?d\.?|doctorate)(?:\s+degree)?(?:\s+in\s+[^;.,]{1,60}?)?\s*(?:/|,?\s*\bor\b)\s*(?:an?\s+)?" + _LOWER,
    re.I)
_SUBJECT_FILLER = re.compile(r"\bof\s+(?:science|arts)\b", re.I)
_NAMED_FIELD = re.compile(r"\b(?:in|majoring in)\s+(?:an?\s+|the\s+)?(?!an?\b|the\b|related\b|relevant\b|technical\b"
                          r"|similar\b|equivalent\b|quantitative\b|analytical\b|scientific\b|STEM\b)([A-Za-z]+)", re.I)
# Subjects a technical posting means, by family: a degree in the same family as the posting's names it.
_FAMILIES = {
    "computing": re.compile(r"comput|software|informatic|information (?:technology|systems|science)|cyber|\bIT\b"
                            r"|(?-i:\b(?:CS|EECS)\b)", re.I),
    "engineering": re.compile(r"engineering|technology", re.I),
    "math": re.compile(r"mathemat|statistic|\bdata\b|analytic|quantitative|operations research", re.I),
    "physics": re.compile(r"physic", re.I),
}


@dataclass(frozen=True)
class Degree:
    level: int           # 1 bachelor's, 2 master's, 3 doctorate
    text: str            # as the profile writes it ("MS in Computer Science, ...")
    fields: frozenset    # the subject families it names (_FAMILIES)

    @property
    def technical(self) -> bool:
        return bool(self.fields)


def _families(text: str) -> frozenset:
    return frozenset(name for name, rx in _FAMILIES.items() if rx.search(text))


def level_in(text: str) -> set[int]:
    """The degree levels a text names."""
    found = set()
    if _DOCTORATE.search(text):
        found.add(3)
    if _MASTER_WORD.search(text) or _MASTER_ABBR.search(text):
        found.add(2)
    if _BACHELOR_WORD.search(text) or _BACHELOR_ABBR.search(text):
        found.add(1)
    return found


def parse_degree(text: str) -> Degree | None:
    """One degree line from the profile ("MS in Computer Science, Cybersecurity concentration"); None when it
    names no level jobwatch knows."""
    levels = level_in(text) | ({1} if _LEADING_BA_BE.match(text) else set())
    if not levels:
        return None
    return Degree(max(levels), " ".join(text.split()), _families(text))


def profile_file(watchlist: Path) -> Path | None:
    """The profile to read: profile.yaml next to the watchlist, else in resume-kit's content folder
    (RESUME_KIT_CONTENT, else ~/.config/resume-kit/content). None when there is none."""
    content = Path(os.environ.get("RESUME_KIT_CONTENT") or "~/.config/resume-kit/content").expanduser()
    for p in (watchlist.parent / "profile.yaml", content / "profile.yaml"):
        if p.is_file():
            return p
    return None


_CACHE: dict[Path, tuple[float, tuple[Degree, ...]]] = {}


def load(path: Path | None) -> tuple[Degree, ...]:
    """The degrees in the profile's `education:` list, each entry's `degree` (and `field`, if it has one); empty
    when there is no file, no section or a file that doesn't read. Kept until the file changes."""
    if not path:
        return ()
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return ()
    if (hit := _CACHE.get(path)) and hit[0] == stamp:
        return hit[1]
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        raw = None
    items = raw.get("education") if isinstance(raw, dict) else None
    out = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict):
            text = " ".join(str(item[k]) for k in ("degree", "field") if item.get(k))
        else:
            text = str(item)
        if text and (d := parse_degree(text)):
            out.append(d)
    _CACHE[path] = (stamp, tuple(out))
    return _CACHE[path][1]


def _without_substitutes(line: str) -> str:
    return _EXPERIENCE_ALTERNATIVE.sub("", _SUBSTITUTE_TAIL.sub("", _SUBSTITUTE_BRACKET.sub("", line)))


def asks_degree(line: str) -> bool:
    return bool(_DEGREE_WORD.search(line) or _ABBR_IN.search(line))


def required_level(requirement: str) -> int | None:
    """The degree level a requirement asks for (the lowest it names: "Bachelor's or Master's" is a bachelor's); None
    when it isn't a plain degree requirement, or asks for a doctorate only, years, a certification and the like."""
    if not asks_degree(requirement):
        return None
    requirement = _without_substitutes(requirement)
    if _MORE_THAN_DEGREE.search(requirement):
        return None
    levels = level_in(requirement)
    if 3 in levels and (len(levels) == 1 or not _DOCTORATE_OPTIONAL.search(requirement)):
        return None
    return min(levels) if levels else 1  # a "degree" with no level asks for a bachelor's


def meets(requirement: str, education: tuple[Degree, ...]) -> Degree | None:
    """The degree in the profile that meets a degree requirement, or None (it isn't one, or none does)."""
    if not (need := required_level(requirement)):
        return None
    # "or equivalent experience" is another way in, not another field: it widens nothing here.
    plain = _without_substitutes(_SUBJECT_FILLER.sub("", requirement))
    families = _families(plain)
    qualified = bool(_QUALIFIER.search(plain))
    named = _NAMED_FIELD.search(plain)
    enough = sorted((d for d in education if d.level >= need), key=lambda d: d.level)
    if not families:
        return None if named or not enough else enough[0]  # "a bachelor's degree": any field
    # The subject the posting names first, then (when it says "or related") a related one.
    return next((d for d in enough if d.fields & families), None) or next(
        (d for d in enough if qualified and _related(d, families, plain)), None)


def _related(degree: Degree, families: frozenset, requirement: str) -> bool:
    """Whether a degree outside the families a requirement names is in a related field."""
    if not families & _NEAR_COMPUTING or _ANY_TECHNICAL.search(requirement):
        return degree.technical
    return bool(degree.fields & _NEAR_COMPUTING or _ELECTRICAL.search(degree.text))


def _split_met(gaps: list, education: tuple[Degree, ...]) -> tuple[list[str], dict[str, Degree]]:
    """(the gaps left, {requirement: the degree that meets it}). A gap can join several requirements with " · ":
    only the degree part goes."""
    left, met = [], {}
    for gap in gaps:
        kept = []
        for part in split_gap(gap):
            if d := meets(part, education):
                met[part.strip()] = d
            else:
                kept.append(part)
        if kept:
            left.append(SEPARATOR.join(kept))
    return left, met


def reconcile(fit: dict | None, education: tuple[Degree, ...]) -> dict | None:
    """The fit with its met degree requirements taken out of the gaps, their rows (must-have or nice to have: a
    fit with no gaps lists its rows as soft gaps) made met, the must-haves counted and the number worked out again
    from the verdicts (the scorer's math, as quotedrop.py does it). A copy, with "reconciled": the notes saying which
    and why; the fit itself when nothing was met (or there's no education)."""
    if not fit or not education:
        return fit
    gaps, met = _split_met(fit.get("gaps") or [], education)
    musts = set(met)  # fit.gaps are must-haves
    rows = []
    for row in fit.get("requirements") or []:
        asked = str(row.get("requirement", "")).strip()
        if row.get("verdict") != "met" and (d := meets(asked, education)):
            row = {**row, "verdict": "met", "reconciled": f"met by your {d.text}"}
            met[asked] = d
            if row.get("kind") == "must_have":
                musts.add(asked)
        rows.append(row)
    if not met:
        return fit
    out = {**fit, "gaps": gaps}
    total = fit.get("must_haves_total") or 0
    out["must_haves_met"] = min(total, (fit.get("must_haves_met") or 0) + len(musts))  # never past the total
    redone = None
    if fit.get("requirements"):
        out["requirements"] = rows
        flags = [f for f in (_flag(f, {r.get("id"): r for r in rows if "reconciled" in r}) if f.startswith("missing ")
                             else f for f in fit.get("flags") or []) if f is not None]
        if redone := _score(fit, rows, flags):
            out["score"], out["flags"] = redone
    after = "" if redone else " (the score was not made again)"
    out["reconciled"] = [f"{asked}: met by your {d.text}{after}" for asked, d in met.items()]
    return out


def unmet_degree(fit: dict, education: tuple[Degree, ...]) -> bool:
    """Whether reading this fit would count a requirement row as met, and so may move its number: a cheap look
    before a full read."""
    return bool(education) and any(
        r.get("verdict") != "met" and meets(str(r.get("requirement", "")).strip(), education)
        for r in fit.get("requirements") or [])


def reconcile_resume(record: dict | None, education: tuple[Degree, ...]) -> dict | None:
    """The same for a kept resume score (resumescore.py), whose gaps are {gap, real} and are all must-haves."""
    if not record or not education:
        return record
    kept, dropped = [], 0
    for row in record.get("gaps") or []:
        left, met = _split_met([row.get("gap")], education)
        dropped += len(met)
        if left:
            kept.append({**row, "gap": left[0]})
    if not dropped:
        return record
    total = record.get("must_haves_total") or 0
    return {**record, "gaps": kept, "must_haves_met": min(total, (record.get("must_haves_met") or 0) + dropped)}
