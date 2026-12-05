"""The countries and regions a text names: for the place rules (text.remote_abroad) and the right-to-work questions
(legalanswers)."""

from __future__ import annotations

import re


def normalize(text) -> str:
    """logic.js normalize: lower case, apostrophes dropped, anything else not a letter or digit a single space."""
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"[’']", "", str(text or "").lower())).strip()


# A country (or region), then the other ways a question names it: logic.js COUNTRIES, word for word.
COUNTRIES = [
    "united states|united states of america|usa|u s a|u s|the us|a us|america|new mexico|new england",
    "united kingdom|uk|u k|great britain|britain|england|scotland|wales|northern ireland",
    "canada", "mexico", "brazil", "argentina", "chile", "colombia", "peru", "costa rica", "ireland", "germany",
    "france", "spain", "portugal", "italy", "netherlands|holland", "belgium", "luxembourg", "switzerland", "austria",
    "poland", "czech republic|czechia", "sweden", "norway", "denmark", "finland", "iceland", "estonia", "latvia",
    "lithuania", "romania", "bulgaria", "hungary", "greece", "croatia", "serbia", "ukraine", "russia", "turkey|turkiye",
    "israel", "united arab emirates|uae", "saudi arabia", "qatar", "egypt", "south africa", "nigeria", "kenya", "ghana",
    "morocco", "india", "pakistan", "bangladesh", "sri lanka", "nepal", "china", "hong kong", "taiwan", "japan",
    "south korea|korea", "singapore", "malaysia", "indonesia", "philippines", "vietnam", "thailand",
    "australia|new south wales", "new zealand", "european union|eu|eea|europe|emea", "asia pacific|apac|asia",
    "latin america|latam", "north america", "south america", "central america", "the americas|americas", "africa",
    "middle east"]
REGIONS = {"european union", "asia pacific", "latin america", "north america", "south america", "central america",
           "the americas", "africa", "middle east"}
COUNTRY_FORMS = {form: line.split("|")[0] for line in COUNTRIES for form in line.split("|")}
COUNTRY_RE = re.compile(r"\b(?:" + "|".join(sorted(COUNTRY_FORMS, key=len, reverse=True)) + r")\b")


def countries_in(text) -> list[str]:
    """The countries and regions a text names, each once, by its first name in COUNTRIES."""
    return list(dict.fromkeys(COUNTRY_FORMS[m] for m in COUNTRY_RE.findall(normalize(text))))
