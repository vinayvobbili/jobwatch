"""The first "employers near you" plug-in (nearby.py): hospitals and health systems, for titles of work done where
patients are (a nurse, a medical assistant, a pharmacy technician, a therapist: discover.CLINICAL).

The list is CMS's "Hospital General Information" (data.cms.gov, public domain, no key): every hospital registered
with Medicare, with its town, ZIP code and county. It's asked for one state at a time, as a place's state needs it,
and kept in the cache for FRESH_DAYS (data.cms.gov's robots.txt is read first, and it asks for 10 seconds between
requests: one state is one request). It isn't shipped with jobwatch. With no answer, a list kept from before is used;
with none kept, the hospitals are left out in plain words (OFFLINE) and the rest of a look goes on.

Near a town is the hospitals in its county or its ZIP area (the first three digits of a ZIP code: a mail region),
from the hospitals in that town; a town with none, or a state named alone, gets the state's largest systems. The list
has no system names, so hospitals are grouped by how their names start ("Riverbend Health Northside" and "Riverbend
Health Millbrook Campus" are Riverbend Health; see system_key). The list has no web addresses either, so each
system's board is looked up by its name (its own site at .org, then .com). VA and military hospitals hire through
USAJOBS, which jobwatch doesn't read: they're listed, not looked up.

What's sent: the state's two-letter code to data.cms.gov; each system's name as any board lookup sends it.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

from . import sources
from .nearby import Employer, Nearby, named_for
from .text import STATES

SITE = "https://data.cms.gov"
DATASET = "xubh-q36u"  # Hospital General Information
API = f"{SITE}/provider-data/api/1/datastore/query/{DATASET}/0"
FIELDS = ("facility_name", "citytown", "state", "zip_code", "countyparish", "hospital_type")
PAGE = 1500             # rows a request, the API's most (a state has a few hundred at most)
CRAWL_DELAY = 10        # seconds between requests, as its robots.txt asks
FRESH_DAYS = 30         # a state's list kept this long; CMS updates it every few months

OFFLINE = ("Couldn't reach the public hospital list (data.cms.gov) just now, so hospitals near you are left out "
           "this time. jobwatch tries again on the next look; the other employers are still searched.")
FEDERAL = re.compile(r"veterans|department of defense", re.I)
USAJOBS = "hires through USAJOBS, which jobwatch doesn't read"

# Words a name can start with that don't tell one system from another: "St Elizabeth", "University of Millbrook"
LEAD = {"THE", "ST", "UNIVERSITY", "UNIV", "OF", "COUNTY", "REGIONAL", "COMMUNITY", "MEMORIAL", "GENERAL", "NORTH",
        "SOUTH", "EAST", "WEST", "NORTHERN", "SOUTHERN", "EASTERN", "WESTERN", "CENTRAL", "NEW", "MOUNT", "MT",
        "LAKE", "FORT", "FT", "SAN", "SANTA", "LOS", "LAS", "EL", "LA", "PORT", "GREATER", "CHILDRENS"}
# Words that say what a place is, not whose: a name that has nothing else first ("Memorial Hospital") is its own
PLAIN = {"HOSPITAL", "MEDICAL", "CENTER", "CENTRE", "HEALTH", "HEALTHCARE", "CLINIC", "SYSTEM", "INC", "LLC",
         "REHABILITATION", "SPECIALTY", "BEHAVIORAL", "SURGICAL", "SURGERY", "CARE", "PSYCHIATRIC", "AND"}
# Words a system's name doesn't end on: "Riverbend Health Medical Center" is Riverbend Health
TRAIL = {"OF", "THE", "AND", "AT", "HOSPITAL", "MEDICAL", "CENTER", "CENTRE", "CAMPUS", "REGIONAL", "INC", "LLC",
         "CORP", "CORPORATION", "ST"}
_SMALL = {"OF", "AND", "AT", "THE", "IN", "ON", "FOR"}
# A state's name says no more than a town's does ("Millbrook Childrens", "Ohio State"): the next word is needed too
_STATE_WORDS = {n.upper() for n in STATES.values() if " " not in n}


class Offline(sources.SourceError):
    """The hospital list couldn't be read and none is kept: the message is for the person."""


@dataclass(frozen=True)
class Hospital:
    name: str
    town: str
    state: str
    zip: str = ""
    county: str = ""
    kind: str = ""     # CMS's hospital type: "Acute Care Hospitals", "Critical Access Hospitals"...

    @property
    def federal(self) -> bool:
        return bool(FEDERAL.search(self.kind))


# -- grouping into systems


def words(name: str) -> list[str]:
    """A name as CMS writes it, in words: "St. Mary's Hospital-Westside" -> ST MARYS HOSPITAL WESTSIDE."""
    name = re.sub(r"\bSAINT\b", "ST", name.upper().replace("'", "").replace("’", ""))
    return re.findall(r"[A-Z0-9&]+", name)


def _stem(word: str) -> str:
    """A word to compare, without a plural's or a possessive's S: "St Agathas" and "St Agatha" are one name."""
    return word[:-1] if len(word) > 3 and word.endswith("S") and not word.endswith("SS") else word


def system_key(h: Hospital, towns: set[str]) -> str:
    """Which system a hospital belongs to, by how its name starts: the words up to the first that tells it apart
    (past LEAD words). A name whose first such word is a town's or a state's ("Millbrook Childrens" and "Millbrook
    VA") takes the next word too. A name with nothing distinctive ("Memorial Hospital") is its own, in its own town."""
    w = words(h.name)
    i = 0
    while i < len(w) - 1 and w[i] in LEAD:
        i += 1
    if not w or w[i] in PLAIN:
        return f"{' '.join(w)}|{h.town.upper()}"
    if (w[i] in towns or w[i] in _STATE_WORDS) and i + 1 < len(w):
        i += 1
    return " ".join(map(_stem, w[:i + 1])) + ("|federal" if h.federal else "")


def _title(ws: list[str]) -> str:
    """CMS's capitals in a name's own case: ST MARYS HOSPITAL OF MILLBROOK -> St Marys Hospital of Millbrook."""
    out = []
    for n, x in enumerate(ws):
        out.append(x.lower() if n and x in _SMALL else x if len(x) <= 2 and x not in ("ST", "MT") else x.capitalize())
    return " ".join(out)


def system_name(hospitals: list[Hospital]) -> str:
    """A system's name: the words its hospitals' names start with, without a trailing HOSPITAL, CENTER and the like;
    a hospital alone keeps its own name (without INC or LLC)."""
    names = [words(h.name) for h in hospitals]
    if len(names) == 1:
        common = [x for x in names[0] if x not in ("INC", "LLC", "CORP")]
    else:
        common = []
        for parts in zip(*names, strict=False):
            if len({_stem(p) for p in parts}) > 1:
                break
            common.append(min(parts, key=len))
        while len(common) > 1 and common[-1] in TRAIL:
            common.pop()
        # "Summa Health System" and "Summa Western Reserve": the system goes by Summa Health
        n = len(common)
        if n == 1 and (after := [w[n] for w in names if len(w) > n and w[n] in ("HEALTH", "HEALTHCARE")]):
            common.append(after[0])
    while len(common) > 1 and common[0] == "THE":
        common.pop(0)
    return _title(common)


def group(hospitals: list[Hospital], here: set[str] = frozenset()) -> list[Employer]:
    """The hospitals as health systems (see system_key): those with a hospital in a town in `here` first, then the
    largest, then by name. A federal one says why it isn't looked up (USAJOBS)."""
    towns = {h.town.upper() for h in hospitals}
    by: dict[str, list[Hospital]] = {}
    for h in hospitals:
        by.setdefault(system_key(h, towns), []).append(h)
    out = [Employer(system_name(m), len(m), list(dict.fromkeys(_title(h.town.split()) for h in m)), "hospital",
                    why=USAJOBS if all(h.federal for h in m) else "", here=any(h.town.upper() in here for h in m),
                    source="hospitals")
           for m in by.values()]
    return sorted(out, key=lambda e: (not e.here, -e.sites, e.name))


def near(hospitals: list[Hospital], town: str) -> tuple[list[Hospital], bool]:
    """The hospitals near a town: in the county or ZIP area of a hospital in it. (all of them, False) when the town
    has none, or none is named."""
    here = [h for h in hospitals if town and h.town.upper() == town.upper()]
    if not here:
        return hospitals, False
    counties, areas = {h.county for h in here if h.county}, {h.zip[:3] for h in here if h.zip}
    return [h for h in hospitals if h.county in counties or (h.zip and h.zip[:3] in areas)], True


# -- the list


def _cached(file: Path) -> tuple[list[Hospital], str]:
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
        return [Hospital(**h) for h in raw["hospitals"]], str(raw["day"])
    except (OSError, ValueError, KeyError, TypeError):
        return [], ""


def _fetch(state: str, get=None, page=None) -> list[Hospital]:
    """One state's hospitals from data.cms.gov, where its robots.txt allows it."""
    from .alerts import robots_allows, robots_rules  # alerts imports sources

    try:
        rules = robots_rules((page or sources.get_text)(f"{SITE}/robots.txt") or "")
    except sources.NotFound:
        rules = []
    query = {"conditions[0][property]": "state", "conditions[0][value]": state, "conditions[0][operator]": "=",
             "limit": PAGE, "count": "true", "schema": "false", **{f"properties[{n}]": f for n, f in enumerate(FIELDS)}}
    if not robots_allows(rules, f"{API}?{urlencode(query)}"):
        raise sources.SourceError("data.cms.gov's robots.txt asks robots not to read its hospital list")
    rows: list[dict] = []
    while True:
        data = (get or sources.get_json)(f"{API}?{urlencode({**query, 'offset': len(rows)})}")
        if not isinstance(data, dict):
            raise sources.Unreadable("data.cms.gov's hospital list came back in a shape jobwatch doesn't know")
        batch = data.get("results") or []
        rows += batch
        if not batch or len(rows) >= int(data.get("count") or 0):
            break
        time.sleep(CRAWL_DELAY)
    return [Hospital(name=str(r.get("facility_name") or "").strip(), town=str(r.get("citytown") or "").strip(),
                     state=str(r.get("state") or state).strip(), zip=str(r.get("zip_code") or "").strip()[:5],
                     county=str(r.get("countyparish") or "").strip(), kind=str(r.get("hospital_type") or "").strip())
            for r in rows if r.get("facility_name")]


def state_list(state: str, cache: Path, get=None, page=None, today: date | None = None) -> tuple[list[Hospital], str]:
    """A state's hospitals, from the cache while fresh (FRESH_DAYS), else data.cms.gov; and "" or a plain note when
    an older list kept had to do. Raises Offline when there's no answer and nothing kept."""
    today = today or date.today()
    file = cache / "hospitals" / f"{state}.json"
    kept, day = _cached(file)
    if kept and day and date.fromisoformat(day) > today - timedelta(days=FRESH_DAYS):
        return kept, ""
    try:
        fresh = _fetch(state, get, page)
    except sources.SourceError as e:
        if kept:
            return kept, f"data.cms.gov didn't answer, so this is the hospital list from {day}."
        raise Offline(OFFLINE) from e
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"day": today.isoformat(), "hospitals": [asdict(h) for h in fresh]}), encoding="utf-8")
    return fresh, ""


# -- the plug-in


class Hospitals:
    """nearby.Source for hospitals and health systems. `get` and `page` stand in for the web in tests."""
    name = "hospitals"
    tlds = (".org", ".com")  # hospitals' own sites are mostly .org

    def __init__(self, get=None, page=None, today: date | None = None):
        self.get, self.page, self.today = get, page, today

    def wanted(self, titles: list[str]) -> bool:
        from .discover import CLINICAL  # discover imports nearby, which imports this module

        return any(CLINICAL.search(t) for t in titles)

    def find(self, places: list[tuple[str, str]], cache: Path) -> Nearby:
        found: dict[str, Hospital] = {}
        here: set[str] = set()
        notes = []
        for town, state in places:
            try:
                rows, note = state_list(state, cache, self.get, self.page, self.today)
            except Offline as e:
                return Nearby(note=str(e))
            notes += [note] if note else []
            close, has = near(rows, town)
            if town and not has:
                notes.append(f"No hospital in {town} is on Medicare's list, so these are {STATES.get(state, state)}'s "
                             "largest health systems.")
            here |= {town.upper()} if has else set()
            found.update((f"{h.name}|{h.town}|{h.state}", h) for h in close)
        return Nearby(employers=group(list(found.values()), here), note=" ".join(dict.fromkeys(notes)))

    def keep(self, name: str, source: str, board: str, roles: list) -> bool:
        """Named for the system (nearby.named_for), with clinical roles among those it lists."""
        from .discover import CLINICAL

        return named_for(name, board, {w.lower() for w in LEAD}) and any(CLINICAL.search(j.title or "") for j in roles)


SOURCE = Hospitals()
