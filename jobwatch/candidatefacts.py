"""Where you live and may work, as the fit scorer is told it (always, whatever scoring.context says).

shortlist-ai's blind profile drops the home location on purpose, and a resume says nothing about work
authorization, so a posting's "Based in the United States", "remote within the US" or "no visa sponsorship"
requirement had nothing to be checked against and came back as an unmet gap. These lines are those facts, read at
run time from files that stay on this computer:

  the profile (profile.yaml, as degrees.profile_file finds it): a `location:` text or a `contact:` entry that
      reads "Town, ST" (or "Town, State") with a US state. Only that place and its state are sent, never an address.
  the answers file (answers.yaml beside the watchlist, else in resume-kit's content folder): work_authorization's
      authorized_us and sponsorship_now_or_future. The status, citizenship and dates are never sent.

A place in another country ("Toronto, Ontario, Canada", "Pune, India") says that country, and that remote work
within it is fine. A place that names no country (a town alone) makes no claim, and an answer that isn't there
makes no claim about authorization (the answers file's fields are about the US): nothing is guessed. scorecontext
puts the lines in front of the scorer as its own section.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import yaml

from . import homecountry
from .countries import REGIONS

US = "the United States"
_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "the District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
_BY_NAME = {name.lower().removeprefix("the "): code for code, name in _STATES.items()}
_PLACE = re.compile(r"^(?P<town>[^,\n]{2,60}),\s*(?P<state>[A-Za-z][A-Za-z .]{1,24})\.?$")


def answers_file(watchlist: Path) -> Path | None:
    """answers.yaml next to the watchlist, else in resume-kit's content folder (RESUME_KIT_CONTENT, else
    ~/.config/resume-kit/content). None when there is none."""
    content = Path(os.environ.get("RESUME_KIT_CONTENT") or "~/.config/resume-kit/content").expanduser()
    for p in (watchlist.parent / "answers.yaml", content / "answers.yaml"):
        if p.is_file():
            return p
    return None


def load(path: Path | None) -> dict:
    """A YAML file as a dict; {} when there is no file or it doesn't read."""
    if not path:
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _state(text: str) -> str:
    """The US state code a "Town, ST" or "Town, State" place ends in, "" when it names none."""
    m = _PLACE.match(text.strip())
    if not m:
        return ""
    state = m["state"].strip().rstrip(".")
    if len(state) == 2:  # a code is written in capitals: "Denver, in" is not Indiana
        return state if state in _STATES else ""
    return _BY_NAME.get(state.lower(), "")


def _place(profile: dict) -> tuple[str, str]:
    """(place as the profile writes it, state code) of the profile's `location:` or first `contact:` entry that
    reads as a place in a US state; ("", "") when none does."""
    entries = [profile.get("location"), *(profile.get("contact") or [])]
    for entry in entries:
        if isinstance(entry, str) and (code := _state(entry)):
            return entry.strip().rstrip("."), code
    return "", ""


def _abroad(profile: dict) -> tuple[str, str]:
    """(place as the profile writes it, country as the page names it) of the profile's `location:` or first
    `contact:` entry that ends in a country other than the US ("Toronto, Ontario, Canada", "Pune, India");
    ("", "") when none does. A region ("Berlin, EU") names no country."""
    for entry in [profile.get("location"), *(profile.get("contact") or [])]:
        if not isinstance(entry, str) or "," not in entry or "@" in entry or len(entry) > 80:
            continue
        try:
            country = homecountry.parse(entry.rsplit(",", 1)[1].strip().rstrip("."))
        except ValueError:
            continue
        if country not in (homecountry.US, homecountry.ANY) and country not in REGIONS:
            return entry.strip().rstrip("."), homecountry.label(country)
    return "", ""


def lines(profile, answers) -> list[str]:
    """The facts, one per line, as the scorer reads them: where the candidate is based (the country, then the place
    and its state), that remote work within that country is fine, and whether work authorization needs
    sponsorship. Empty when the files say nothing the lines need."""
    profile = profile if isinstance(profile, dict) else {}
    answers = answers if isinstance(answers, dict) else {}
    out = []
    place, code = _place(profile)
    if code:
        out.append(f"Based in {US} ({place}; the state of {_STATES[code]})")
        out.append(f"Open to remote work within {US}")
    elif (found := _abroad(profile))[0]:
        out.append(f"Based in {found[1]} ({found[0]})")
        out.append(f"Open to remote work within {found[1]}")
    auth = answers.get("work_authorization")
    if isinstance(auth, dict) and auth.get("authorized_us") is True:
        sponsor = auth.get("sponsorship_now_or_future")
        if sponsor is False:
            out.append(f"Authorized to work in {US}; needs no visa sponsorship now or in the future")
        elif sponsor is True:
            out.append(f"Authorized to work in {US}; will need visa sponsorship")
    return out
