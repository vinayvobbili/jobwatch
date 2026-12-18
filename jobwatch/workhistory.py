"""Your work history as an application form asks for it: each role in the profile's `roles:` list (profile.yaml, as
degrees.profile_file finds it) as a job title, a company, that job's own location and its start and end month.

A role reads like resume-kit keeps it:

    - id: northwind
      title: Senior Security Engineer
      org: Northwind Traders, Denver, CO        # the company, then where that job was
      dates: Mar 2021 – Present                 # or "03/2021 - 08/2022", or "2017 – 2021" (years only)
      location: Denver, CO                      # optional: says the place when `org` doesn't

The extension fills a form's Work Experience entries from these (a split Month / Year date from `start` and `end`,
"I currently work here" from `current`, the Role Description from the role's own `bullets:`), so nothing here is
guessed: a month the profile doesn't give is left out (`month` is ""), and an `org` with no place after it gives no
location. Newest first, as the profile lists them.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_STATE_CODES = {"AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS",
                "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC",
                "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"}
_NOW = re.compile(r"^(present|current|now|today|ongoing)$", re.I)
# "Mar 2021", "March 2021", "03/2021", "3-2021", "2021-03", "2021"
_MONTH_YEAR = re.compile(r"^(?P<mname>[A-Za-z]{3,9})\.?\s+(?P<y1>\d{4})$|^(?P<m1>\d{1,2})\s*[/.-]\s*(?P<y2>\d{4})$"
                         r"|^(?P<y3>\d{4})\s*[/.-]\s*(?P<m2>\d{1,2})$|^(?P<y4>\d{4})$")


def _point(text: str) -> dict | None:
    """{month: "03" or "", year: "2021"} for one end of a date range, None when it doesn't read as one."""
    m = _MONTH_YEAR.match(" ".join(str(text).split()))
    if not m:
        return None
    year = m["y1"] or m["y2"] or m["y3"] or m["y4"]
    month = ""
    if m["mname"]:
        if m["mname"][:3].lower() not in MONTHS:
            return None
        month = f"{MONTHS.index(m['mname'][:3].lower()) + 1:02d}"
    elif m["m1"] or m["m2"]:
        n = int(m["m1"] or m["m2"])
        if not 1 <= n <= 12:
            return None
        month = f"{n:02d}"
    return {"month": month, "year": year}


def parse_dates(text: str) -> tuple[dict | None, dict | None, bool]:
    """(start, end, current) from a role's `dates`: "Mar 2021 – Present" is (Mar 2021, None, True). A range that
    doesn't read gives (None, None, False)."""
    text = re.sub(r"(?<=\d{4})-(?=\d{4}\b|[A-Za-z])", " - ", str(text or "").strip())  # "2017-2021", "04/2023-Present"
    parts = [p.strip() for p in re.split(r"\s+[–—-]+\s+|\s*[–—]\s*|\s+to\s+", text) if p.strip()]
    if len(parts) == 1 and (start := _point(parts[0])):
        return start, start, False  # one month or year: started and ended then
    if len(parts) != 2:
        return None, None, False
    start = _point(parts[0])
    if _NOW.match(parts[1]):
        return start, None, start is not None
    end = _point(parts[1])
    return (start, end, False) if start and end else (None, None, False)


def split_org(org: str) -> tuple[str, str]:
    """(company, location) from "Northwind Traders, Denver, CO": the place is the last two parts when they end in a
    US state, or a last part reading Remote. Anything else is all company ("Initech, Inc." stays whole)."""
    parts = [p.strip() for p in str(org or "").split(",") if p.strip()]
    if len(parts) >= 3 and parts[-1].upper().rstrip(".") in _STATE_CODES:
        return ", ".join(parts[:-2]), f"{parts[-2]}, {parts[-1]}"
    if len(parts) >= 2 and parts[-1].lower() == "remote":
        return ", ".join(parts[:-1]), "Remote"
    return ", ".join(parts), ""


DESCRIPTION_BULLETS = 4   # a role's first bullets: the profile lists the strongest first
DESCRIPTION_CHARS = 1000  # a form's Role Description box takes a few paragraphs, so a short one


_SMALL = set("a an the and or of to in on for with by from that as at into".split())


def _words(line: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", line.lower())) - _SMALL


def _same_fact(a: str, b: str) -> bool:
    """Whether two bullets are one, written twice: most of the shorter one's words are in the other (a short and a
    long wording of the same sentence)."""
    x, y = _words(a), _words(b)
    least = min(len(x), len(y))
    return x == y or (least >= 4 and len(x & y) / least >= 0.75)


def describe(bullets, picks: list[str] | None = None) -> str:
    """A role's Role Description from the person's own confirmed bullets (profile `bullets:`, an id: text mapping or a
    list): the first few, one per line, each as written and never cut; "" when the role has none. `picks` are the
    bullet ids a tailored resume shows for the role, in its order. Of two wordings of one bullet only the first goes.
    Nothing is written that the profile doesn't say."""
    if isinstance(bullets, dict):
        texts = [bullets[i] for i in picks or [] if i in bullets] or list(bullets.values())
    else:
        texts = bullets if isinstance(bullets, list) else []
    lines: list[str] = []
    for text in texts:
        line = " ".join(str(text or "").split())
        if not line or any(_same_fact(line, had) for had in lines):
            continue
        full = len(lines) == DESCRIPTION_BULLETS
        if full or (lines and sum(len(x) + 3 for x in lines) + len(line) > DESCRIPTION_CHARS):
            break
        lines.append(line)
    return "\n".join(f"- {x}" for x in lines)


def _variant(folder: Path, name: str) -> dict[str, list[str]]:
    """{role id: the bullet ids shown} of resume-kit's version `name` (variants/<name>.yaml, with what it `extends:`
    and `drop:`s); {} when there is none."""
    chain, seen = [], set()
    while name and name not in seen:
        seen.add(name)
        raw = _read(folder / f"{name}.yaml")
        if not raw:
            break
        chain.append(raw)
        name = str(raw.get("extends") or "")
    roles: dict = {}
    drop: set = set()
    for v in reversed(chain):
        roles.update(v["roles"] if isinstance(v.get("roles"), dict) else {})
        drop.update(v.get("drop") or [])
    return {r: [i for i in ids if i not in drop] for r, ids in roles.items() if isinstance(ids, list)}


def tailored(profile: Path | None, resume_stem: str, version: str) -> dict[str, list[str]]:
    """The bullets a job's tailored resume shows, by role id: those of the version beside `profile` that builds the
    file called `resume_stem`, else of the version named `version`; {} when the job has neither."""
    if not profile:
        return {}
    folder = profile.parent / "variants"
    built = next((p.stem for p in sorted(folder.glob("*.yaml"))
                  if resume_stem and _read(p).get("output") == resume_stem), "")
    return _variant(folder, built or version)


def _read(path: Path) -> dict:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def from_profile(raw, picks: dict | None = None) -> list[dict]:
    """Each role in a profile's `roles:` list as {title, company, location, description, start, end, current}."""
    roles = raw.get("roles") if isinstance(raw, dict) else None
    out = []
    for r in roles if isinstance(roles, list) else []:
        if not isinstance(r, dict) or not (r.get("title") or r.get("org")):
            continue
        company, place = split_org(r.get("org") or "")
        start, end, current = parse_dates(r.get("dates") or "")
        out.append({"title": " ".join(str(r.get("title") or "").split()), "company": company,
                    "location": " ".join(str(r.get("location") or "").split()) or place,
                    "description": describe(r.get("bullets"), (picks or {}).get(r.get("id"))),
                    "start": start, "end": end, "current": current})
    return out


def load(path: Path | None, picks: dict | None = None) -> list[dict]:
    """The work history in the profile at `path`; [] when there is none or it doesn't read. `picks`: see tailored."""
    return from_profile(_read(path), picks) if path else []
