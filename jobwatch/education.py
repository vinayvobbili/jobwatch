"""Your schooling as an application form asks for it: each entry in the profile's `education:` list (profile.yaml, as
degrees.profile_file finds it) as a school, a degree level, a field of study and a year.

    education:
    - school: Springfield State University
      degree: BS in Computer Science          # or "Master's", with `field: Cybersecurity` apart
      field: Computer Science                 # optional: says the subject when `degree` doesn't
      dates: '2017'                           # the year it ended (the last year in it)
      gpa: '3.5'                              # optional: a form's GPA or Overall Result box
      start_year: '2013'                      # optional: a form's From year; end_year (To) is `dates`' last year

The extension fills a form's Education entries from these (a school search box, a Degree dropdown, a Field of Study
search box), so nothing is guessed: a degree whose level isn't named has `level` "", and a missing field is "".
Newest first (by the year each ended, then the higher degree), whatever order the profile lists them; entry 1 of a
form is the first, and Add Another adds the rest in this order. Read from the person's own profile on their computer;
nothing is sent on.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from . import degrees

LEVEL_NAMES = {1: "Bachelor's", 2: "Master's", 3: "Doctorate"}
# the words of a degree's own name after "of" ("Bachelor of Technology", "Master of Business Administration"), never
# its subject
_DEGREE_NAME = (r"(?:science|arts|technology|engineering|business administration|commerce|laws?|education|philosophy"
                r"|fine arts|applied science)\b")
_FIELD = re.compile(rf"\b(?:in|of)\s+(?!{_DEGREE_NAME})(?P<f>[^,;(]+)", re.I)
_NAMED = re.compile(rf"^(?:bachelor|master|doctor|associate)\w*\s+of\s+{_DEGREE_NAME}\s*,\s*(?P<f>[^,;(]+)", re.I)
_YEAR = re.compile(r"(?:19|20)\d{2}")


def field_of(degree: str) -> str:
    """The subject in a degree line ("BS in Computer Science, Cybersecurity track" is "Computer Science", "Bachelor of
    Arts, Art History" is "Art History"); "" when it names none ("Master's" alone)."""
    m = _FIELD.search(degree) or _NAMED.search(degree)
    return " ".join(m["f"].split()) if m else ""


def from_profile(raw) -> list[dict]:
    """Each entry of a profile's `education:` list as {school, degree, level, field, year}."""
    items = raw.get("education") if isinstance(raw, dict) else None
    out = []
    for e in items if isinstance(items, list) else []:
        if not isinstance(e, dict) or not (e.get("school") or e.get("degree")):
            continue
        text = " ".join(str(e.get("degree") or "").split())
        parsed = degrees.parse_degree(text) if text else None
        years = _YEAR.findall(str(e.get("dates") or ""))
        # a form's From and To years: written ones win; the end falls back to the last year in `dates`
        start, end = (_YEAR.fullmatch(str(e.get(k) or "").strip()) for k in ("start_year", "end_year"))
        out.append({"start_year": start[0] if start else "",
                    "end_year": end[0] if end else (years[-1] if years else ""),
                    **{"school": " ".join(str(e.get("school") or "").split()), "degree": text,
                    "level": LEVEL_NAMES.get(parsed.level, "") if parsed else "",
                    "field": " ".join(str(e.get("field") or "").split()) or field_of(text),
                    "year": years[-1] if years else "", "gpa": " ".join(str(e.get("gpa") or "").split())}})
    return newest_first(out)


def newest_first(entries: list[dict]) -> list[dict]:
    """The most recent degree first, and of two that ended the same year the higher one: the order a form's Education
    entries are filled in, whatever order the profile lists them. With a degree's end year missing the profile's own
    order stands (it says newest first), since nothing says where that one belongs."""
    if not all(e["end_year"] for e in entries):
        return entries
    rank = {name: n for n, name in LEVEL_NAMES.items()}
    return sorted(entries, key=lambda e: (-int(e["end_year"]), -rank.get(e["level"], 0)))


def load(path: Path | None) -> list[dict]:
    """The education in the profile at `path`; [] when there is none or it doesn't read."""
    if not path:
        return []
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return []
    return from_profile(raw)
