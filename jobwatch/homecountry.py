"""The country a person job hunts from (filters.remote_country), and whether a job's place is in it.

remote_country was "US" or "any". It now takes any country countries.py knows, by name or code ("Canada", "CA",
"United Kingdom", "UK", "India", "IN", "Germany", "DE"), or a region ("EU", "Europe"): a remote job must then be open
there. "US" (the default) and "any" keep every rule they had: filters.py reads them exactly as before, and this
module only answers for the other countries.

A place is "here" when it names the country, a region the country is in ("Remote - EMEA" for Germany, "Remote -
LATAM" for Brazil), the whole world ("Remote - Worldwide"), a Canadian province for Canada, or ends in the country's
two-letter code ("Bengaluru, IN" for India). It is "elsewhere" when it names only other countries or regions, or the
US (by name, a state, or a "City, ST" code). Anything else (a city alone, a bare "Remote") is "unknown": the place
rules never hide a job on what they can't tell.
"""

from __future__ import annotations

import re
from functools import cache

from .countries import COUNTRIES, COUNTRY_FORMS, REGIONS, countries_in, normalize
from .text import in_us

US = "US"
ANY = "any"

# Two- and three-letter codes, and other names, a person may give for a country (remote_country only: in a place's
# text, "IN", "DE" and "NO" are words as often as countries).
CODES = {
    "us": "united states", "usa": "united states", "ca": "canada", "can": "canada", "mx": "mexico", "br": "brazil",
    "ar": "argentina", "cl": "chile", "co": "colombia", "pe": "peru", "cr": "costa rica", "ie": "ireland",
    "gb": "united kingdom", "uk": "united kingdom", "gbr": "united kingdom", "de": "germany", "deu": "germany",
    "fr": "france", "es": "spain", "pt": "portugal", "it": "italy", "nl": "netherlands", "be": "belgium",
    "lu": "luxembourg", "ch": "switzerland", "at": "austria", "pl": "poland", "cz": "czech republic", "se": "sweden",
    "no": "norway", "dk": "denmark", "fi": "finland", "is": "iceland", "ee": "estonia", "lv": "latvia",
    "lt": "lithuania", "ro": "romania", "bg": "bulgaria", "hu": "hungary", "gr": "greece", "hr": "croatia",
    "rs": "serbia", "ua": "ukraine", "tr": "turkey", "il": "israel", "ae": "united arab emirates",
    "sa": "saudi arabia", "qa": "qatar", "eg": "egypt", "za": "south africa", "ng": "nigeria", "ke": "kenya",
    "gh": "ghana", "ma": "morocco", "in": "india", "ind": "india", "pk": "pakistan", "bd": "bangladesh",
    "lk": "sri lanka", "np": "nepal", "cn": "china", "hk": "hong kong", "tw": "taiwan", "jp": "japan",
    "kr": "south korea", "sg": "singapore", "my": "malaysia", "id": "indonesia", "ph": "philippines", "vn": "vietnam",
    "th": "thailand", "au": "australia", "aus": "australia", "nz": "new zealand", "eu": "european union"}
_CODE_OF = {}
for _code, _name in CODES.items():
    if len(_code) == 2:
        _CODE_OF.setdefault(_name, _code.upper())
_CODE_OF["united kingdom"] = "UK"

# The countries in each region a place may name, by countries.py's names.
_EU = {"ireland", "germany", "france", "spain", "portugal", "italy", "netherlands", "belgium", "luxembourg",
       "austria", "poland", "czech republic", "sweden", "denmark", "finland", "estonia", "latvia", "lithuania",
       "romania", "bulgaria", "hungary", "greece", "croatia"}
_EUROPE = _EU | {"united kingdom", "switzerland", "norway", "iceland", "serbia", "ukraine", "european union"}
_MIDDLE_EAST = {"israel", "united arab emirates", "saudi arabia", "qatar", "turkey", "egypt"}
_AFRICA = {"egypt", "south africa", "nigeria", "kenya", "ghana", "morocco"}
_APAC = {"india", "pakistan", "bangladesh", "sri lanka", "nepal", "china", "hong kong", "taiwan", "japan",
         "south korea", "singapore", "malaysia", "indonesia", "philippines", "vietnam", "thailand", "australia",
         "new zealand"}
_LATAM = {"mexico", "brazil", "argentina", "chile", "colombia", "peru", "costa rica"}
_NORTH_AMERICA = {"united states", "canada", "mexico"}
# A region's words in a place (normalized), and the countries it covers.
_REGION_WORDS = [
    (r"emea", _EUROPE | _MIDDLE_EAST | _AFRICA), (r"european union|eu|eea", _EU | {"european union"}),
    (r"europe|european", _EUROPE), (r"dach", {"germany", "austria", "switzerland"}),
    (r"benelux", {"belgium", "netherlands", "luxembourg"}),
    (r"nordics?|scandinavia", {"sweden", "norway", "denmark", "finland", "iceland"}),
    (r"uk ?i|uk and ireland", {"united kingdom", "ireland"}),
    (r"apac|asia pacific|apj", _APAC), (r"asia", _APAC - {"australia", "new zealand"}),
    (r"anz", {"australia", "new zealand"}), (r"latam|latin america|south america|central america", _LATAM),
    (r"north america", _NORTH_AMERICA), (r"amer|americas", _NORTH_AMERICA | _LATAM),
    (r"middle east|mena", _MIDDLE_EAST | {"morocco", "egypt"}), (r"africa", _AFRICA),
    (r"worldwide|global|globally|anywhere in the world", None)]
_REGION_RES = [(re.compile(rf"\b(?:{words})\b"), covers) for words, covers in _REGION_WORDS]
# A region a person may give as their own (countries.py's name for it): a place naming any country in it is theirs.
_MEMBERS = {"european union": _EU | {"european union"}, "asia pacific": _APAC, "latin america": _LATAM,
            "south america": _LATAM - {"mexico", "costa rica"}, "central america": {"costa rica", "mexico"},
            "north america": _NORTH_AMERICA, "the americas": _NORTH_AMERICA | _LATAM, "africa": _AFRICA,
            "middle east": _MIDDLE_EAST}

# Canada's provinces and territories, by name or (in capitals, after a comma) code: "Toronto, ON".
_PROVINCES = ("ontario", "quebec", "british columbia", "alberta", "manitoba", "saskatchewan", "nova scotia",
              "new brunswick", "newfoundland", "prince edward island", "yukon", "northwest territories", "nunavut")
_PROVINCE_NAMES = re.compile(r"\b(?:" + "|".join(_PROVINCES) + r")\b")
_PROVINCE_CODES = re.compile(r",\s*(?:ON|QC|BC|AB|MB|SK|NS|NB|NL|PE|YT|NT|NU)\b")


def parse(value) -> str:
    """remote_country as the rules read it: "US" for the US by any name or code, "any", or a country or region by
    countries.py's name ("canada", "united kingdom", "european union"). Raises ValueError for anything else."""
    text = normalize(value)
    if not text or text in ("us", "usa", "u s", "u s a", "united states", "united states of america", "america"):
        return US
    if text in ("any", "anywhere", "worldwide", "global"):
        return ANY
    name = CODES.get(text) or COUNTRY_FORMS.get(text)
    if name == "united states":
        return US
    if not name:
        raise ValueError(f"filters.remote_country: {value!r} isn't a country jobwatch knows: write US, any, or a "
                         "country's name or code (Canada, UK, India, DE)")
    return name


def choices() -> list[str]:
    """The countries (and the EU) remote_country can name, as the page lists them: "Argentina" ... "Vietnam"."""
    names = ({line.split("|")[0] for line in COUNTRIES} - REGIONS - {"united states"}) | {"european union"}
    return sorted(" ".join(w.capitalize() for w in n.split()) for n in names)


def label(country: str) -> str:
    """A country as the page names it: "the US", "anywhere", "Canada", "the United Kingdom", "the EU"."""
    if country == US:
        return "the US"
    if country == ANY:
        return "anywhere"
    if country == "european union":
        return "the EU"
    name = " ".join(w.capitalize() for w in country.split())
    return f"the {name}" if country in ("united kingdom", "united arab emirates", "czech republic",
                                        "netherlands", "philippines") else name


def members(country: str) -> set[str]:
    """The countries a person's remote_country stands for: itself, or a region's."""
    return _MEMBERS.get(country, {country})


def _covers(country: str) -> list[re.Pattern]:
    """The region words that take in the country (or, for a region, any country of it)."""
    return [r for r, covers in _REGION_RES if covers is None or covers & members(country)]


@cache
def where(place: str, country: str) -> str:
    """"here", "elsewhere" or "unknown": whether a place is in the person's country (see the module docstring).
    `country` is parse()'s name for one that is neither the US nor any."""
    text = normalize(place)
    if not text:
        return "unknown"
    named = [c for c in countries_in(place) if c not in REGIONS]
    if set(named) & members(country) or any(r.search(text) for r in _covers(country)):
        return "here"
    if "united states" in members(country) and in_us(place):
        return "here"
    if "canada" in members(country) and (_PROVINCE_NAMES.search(text) or _PROVINCE_CODES.search(place)):
        return "here"
    if (code := _CODE_OF.get(country)) and re.search(rf",\s*{code}\s*$", place.strip()):
        return "here"
    if named or in_us(place) or any(r.search(text) for r, _ in _REGION_RES):
        return "elsewhere"
    return "unknown"
