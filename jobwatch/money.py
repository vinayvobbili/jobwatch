"""Pay in more than one currency: how an amount is written ("€80K", "£65K", "₹25L", "$150K CAD"), which currency a
person's pay floor is in, and an approximate conversion for comparing a posting's pay with it.

Conversions use rates that ship with jobwatch (data/fx_rates.yaml: the European Central Bank's reference rates of
one day, refreshed by scripts/fx_rates.py) or ones the person set (filters.fx_rates), so nothing is asked of the
network when the filters run. A bundled rate is only roughly today's, so the pay filter leaves room for it (see
filters.pay_below) and every converted figure is shown as "about". A currency with no rate is never converted: a
posting paid in it is never hidden for its pay.
"""

from __future__ import annotations

from functools import cache
from importlib import resources

import yaml

# Currencies written with their own sign before the amount. The other dollars keep "$" with their code after
# ("$150K CAD"), as jobwatch always wrote them; any other currency is its code first ("CHF 120K").
SIGNS = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "JPY": "¥", "KRW": "₩", "ILS": "₪", "PHP": "₱",
         "NGN": "₦", "TRY": "₺", "UAH": "₴", "VND": "₫", "BRL": "R$", "ZAR": "R"}
DOLLARS = {"CAD", "AUD", "NZD", "SGD", "HKD", "MXN", "TWD"}

# The currency a country's pay is posted in, by the country's name as countries.py writes it.
_EURO = ("germany", "france", "spain", "portugal", "italy", "netherlands", "belgium", "luxembourg", "austria",
         "ireland", "finland", "estonia", "latvia", "lithuania", "greece", "croatia", "bulgaria", "european union")
COUNTRY_CURRENCY = {
    **dict.fromkeys(_EURO, "EUR"),
    "united states": "USD", "canada": "CAD", "mexico": "MXN", "brazil": "BRL", "argentina": "ARS", "chile": "CLP",
    "colombia": "COP", "peru": "PEN", "costa rica": "CRC", "united kingdom": "GBP", "switzerland": "CHF",
    "poland": "PLN", "czech republic": "CZK", "sweden": "SEK", "norway": "NOK", "denmark": "DKK", "iceland": "ISK",
    "romania": "RON", "hungary": "HUF", "serbia": "RSD", "ukraine": "UAH", "turkey": "TRY",
    "israel": "ILS", "united arab emirates": "AED", "saudi arabia": "SAR", "qatar": "QAR", "egypt": "EGP",
    "south africa": "ZAR", "nigeria": "NGN", "kenya": "KES", "ghana": "GHS", "morocco": "MAD", "india": "INR",
    "pakistan": "PKR", "bangladesh": "BDT", "sri lanka": "LKR", "nepal": "NPR", "china": "CNY", "hong kong": "HKD",
    "taiwan": "TWD", "japan": "JPY", "south korea": "KRW", "singapore": "SGD", "malaysia": "MYR",
    "indonesia": "IDR", "philippines": "PHP", "vietnam": "VND", "thailand": "THB", "australia": "AUD",
    "new zealand": "NZD"}


def country_currency(country: str) -> str:
    """The currency a country's pay is posted in ("canada" -> "CAD"); "USD" for the US, "any" or one not known."""
    return COUNTRY_CURRENCY.get(str(country or "").lower(), "USD")


def is_code(text) -> bool:
    """True for a currency code as written in settings: three letters ("EUR", "inr")."""
    return isinstance(text, str) and len(text.strip()) == 3 and text.strip().isalpha()


@cache
def bundled() -> tuple[str, dict[str, float]]:
    """(the day the bundled rates are for, {currency: units per euro})."""
    raw = yaml.safe_load(resources.files("jobwatch").joinpath("data/fx_rates.yaml").read_text(encoding="utf-8"))
    return str(raw.get("date") or ""), {str(k).upper(): float(v) for k, v in (raw.get("per_euro") or {}).items()}


def convert(amount: float, frm: str, to: str, own: dict | None = None) -> tuple[float, bool] | None:
    """`amount` of `frm` in `to`, and whether the rate was the person's own (`own`: {currency: what one unit of it is
    worth in `to`}, filters.fx_rates) rather than a bundled one. None when either currency has no rate."""
    frm, to = (frm or "USD").upper(), (to or "USD").upper()
    if frm == to:
        return float(amount), True
    if own and frm in own:
        return amount * float(own[frm]), True
    rates = bundled()[1]
    if frm not in rates or to not in rates:
        return None
    return amount / rates[frm] * rates[to], False


def _short(value: float, currency: str) -> str:
    """A yearly figure in few digits: thousands as K (millions as M outside the dollar's own way), and for rupees
    lakhs (L) and crores (Cr), as pay in India is said."""
    if currency == "INR":
        return f"{value / 1e7:.2f}".rstrip("0").rstrip(".") + "Cr" if value >= 1e7 else f"{value / 1e5:.1f}".rstrip(
            "0").rstrip(".") + "L"
    if value >= 1e6 and currency != "USD" and currency not in DOLLARS:
        return f"{value / 1e6:.1f}".rstrip("0").rstrip(".") + "M"
    return f"{value / 1000:.0f}K"


def short(value: float, currency: str = "USD") -> str:
    """A yearly figure without its currency: "150K", "25L", "8.5M"."""
    return _short(value, (currency or "USD").upper())


def amount(value: float, currency: str = "USD") -> str:
    """A yearly figure as the page writes it: "$150K", "€80K", "₹25L", "$150K CAD", "CHF 120K"."""
    return span([short(value, currency)], currency)


def pay_span(low: float, high: float, currency: str = "USD") -> str:
    """A yearly range: "$150K–$196K", "€80K" when both ends are the same, "up to $415K" with no low end (0)."""
    if not low:
        return f"up to {amount(high, currency)}"
    lo, hi = short(low, currency), short(high, currency)
    return span([lo, hi] if high != low else [lo], currency)


def span(figures: list[str], currency: str = "USD", code: bool = True) -> str:
    """Figures already in short form ("150K", "40.50"), joined by a dash, with their currency: "$150K–$196K",
    "€80K–€95K", "$150K–$196K CAD", "CHF 120K–140K". code=False leaves a dollar's code off ("$40–$80", for a rate
    whose year is written next to it with the code)."""
    cur = (currency or "USD").upper()
    if cur in SIGNS or cur in DOLLARS:
        sign = SIGNS.get(cur, "$")
        return "–".join(f"{sign}{f}" for f in figures) + (f" {cur}" if cur in DOLLARS and code else "")
    return f"{cur} " + "–".join(figures)
