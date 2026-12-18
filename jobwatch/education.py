"""Your schooling as an application form asks for it: each entry in the profile's `education:` list (profile.yaml, as
degrees.profile_file finds it) as a school, a degree level, a field of study and a year.

    education:
    - school: Springfield State University
      degree: BS in Computer Science          # or "Master's", with `field: Cybersecurity` apart
      field: Computer Science                 # optional: says the subject when `degree` doesn't
      dates: '2017'                           # the year it ended (the last year in it)
      gpa: '3.5'                              # optional: a form's GPA or Overall Result box

The extension fills a form's Education entries from these (a school search box, a Degree dropdown, a Field of Study
search box), so nothing is guessed: a degree whose level isn't named has `level` "", and a missing field is "".
Newest first, as the profile lists them. Read from the person's own profile on their computer; nothing is sent on.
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
        out.append({"school": " ".join(str(e.get("school") or "").split()), "degree": text,
                    "level": LEVEL_NAMES.get(parsed.level, "") if parsed else "",
                    "field": " ".join(str(e.get("field") or "").split()) or field_of(text),
                    "year": years[-1] if years else "", "gpa": " ".join(str(e.get("gpa") or "").split())})
    return out


def load(path: Path | None) -> list[dict]:
    """The education in the profile at `path`; [] when there is none or it doesn't read."""
    if not path:
        return []
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return []
    return from_profile(raw)
