"""Pay in other currencies from a posting's free text: "€60,000 – €75,000", "£50k-£60k", "EUR 60.000 - 75.000",
"60 000 – 75 000 EUR brutto", "₹25-30 LPA", "INR 25,00,000", "CHF 120'000", "€4,500 per month".

text.parse_pay reads dollar figures (and text.dollar_pay says which dollar); this reads the others, for a
posting that has no dollar pay. Figures are read the way each place writes them: a dot, a space or an apostrophe
between thousands ("60.000", "60 000", "120'000"), Indian grouping ("25,00,000"), and K, lakh (L, LPA) and crore. A
range is read wherever it stands; one figure only next to a pay word (salary, pay, compensation, base, CTC, package,
gross): "€2 billion revenue", "a £10M round" or "€500 equipment budget" are never pay. A month's, a day's or an hour's
pay is the year it comes to, like a dollar rate (text.annual), and set_pay drops a year under its floor.
"""

from __future__ import annotations

import re

from .text import LOWEST, annual, dollar_pay

# A currency's mark before or after a figure, and the code it stands for.
_MARKS = {"€": "EUR", "£": "GBP", "₹": "INR", "rs": "INR", "rs.": "INR", "¥": "JPY", "₩": "KRW", "₪": "ILS",
          "r$": "BRL", "zł": "PLN", "zl": "PLN"}
_CODES = ("EUR", "GBP", "INR", "CHF", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "RON", "JPY", "CNY", "RMB", "KRW",
          "ILS", "BRL", "MXN", "CAD", "AUD", "NZD", "SGD", "HKD", "ZAR", "AED", "SAR", "TRY", "PHP", "MYR", "IDR",
          "THB", "TWD", "VND", "NGN", "KES", "EGP", "PKR", "BDT", "LKR", "ARS", "CLP", "COP", "PEN", "UAH")
_MARK = r"(?:€|£|₹|¥|₩|₪|R\$|(?<![A-Za-z])Rs\.?(?=\s?\d)|zł|(?<![A-Za-z])(?:" + "|".join(_CODES) + r")(?![A-Za-z]))"
# A figure: grouped thousands (comma, dot, space, thin space or apostrophe), Indian grouping, or plain digits with
# an optional decimal part; then K, lakh or crore.
_FIG = r"\d{1,2}(?:,\d{2})+,\d{3}|\d{1,3}(?:[,.'’   ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_UNIT = r"k|K|L|LPA|lpa|lakhs?|lacs?|cr|Cr|crores?"
_SEP = r"\s*(?:-|–|—|to|bis)\s*"
_BIG = re.compile(r"\s*(?:m|mn|mm|million|bn|b|billion)\b", re.I)


def _part(n: int) -> str:
    """A figure and its unit, as named groups f<n> and u<n>."""
    return rf"(?P<f{n}>{_FIG})(?:\s?(?P<u{n}>{_UNIT})(?![A-Za-z]))?"


_RANGE = re.compile(rf"(?P<m1>{_MARK})?\s?{_part(1)}{_SEP}(?P<m2>{_MARK})?\s?{_part(2)}\s?(?P<m3>{_MARK})?")
_ONE = re.compile(rf"(?P<m1>{_MARK})\s?{_part(1)}|{_part(2)}\s?(?P<m3>{_MARK})")
_PAY_WORD = re.compile(r"\b(?:salary|pay|compensation|base|ctc|package|gross|brutto|remuneration|stipend)\b", re.I)
_PER = re.compile(r"\s*(?:/\s*|per\s+|an?\s+|p\.?\s?)(year|yr|annum|a\.?|month|mo|m\.?|week|wk|day|hour|hr|h)\b\.?"
                  r"|\s*(annually|yearly|monthly|weekly|daily|hourly)\b|\s*(LPA)\b", re.I)
_PERIODS = {"year": "year", "yr": "year", "annum": "year", "a": "year", "a.": "year", "annually": "year",
            "yearly": "year", "lpa": "year", "month": "month", "mo": "month", "m": "month", "m.": "month",
            "monthly": "month", "week": "week", "wk": "week", "weekly": "week", "day": "day", "daily": "day",
            "hour": "hour", "hr": "hour", "h": "hour", "hourly": "hour"}
_UNITS = {"k": 1e3, "l": 1e5, "lpa": 1e5, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "cr": 1e7,
          "crore": 1e7, "crores": 1e7}


def _code(mark: str | None) -> str | None:
    if not mark:
        return None
    m = mark.strip()
    return _MARKS.get(m.lower()) or ("CNY" if m.upper() == "RMB" else m.upper() if m.upper() in _CODES else None)


def _number(figure: str, unit: str | None) -> float:
    """A figure as written ("60.000", "120'000", "25,00,000", "60,5") with its unit, as a number."""
    f = figure.replace(" ", " ").replace(" ", " ")
    if re.fullmatch(r"\d{1,3}(?:[,.' ’]\d{3})+", f):  # thousands grouped, however
        value = float(re.sub(r"\D", "", f))
    elif re.fullmatch(r"\d{1,2}(?:,\d{2})+,\d{3}", f):  # Indian grouping
        value = float(f.replace(",", ""))
    elif re.fullmatch(r"\d{1,3}(?:[,.' ’]\d{3})+[.,]\d{1,2}", f):  # thousands and a decimal part
        value = float(re.sub(r"\D", "", f[:-3]) + "." + f[-2:].lstrip(".,"))
    else:
        value = float(f.replace(",", "."))
    return value * _UNITS.get((unit or "").lower(), 1)


def _period(text: str, end: int, unit: str | None) -> str:
    if (unit or "").lower() == "lpa":
        return "year"
    m = _PER.match(text, end)
    return _PERIODS.get((m.group(1) or m.group(2) or m.group(3)).lower(), "year") if m else "year"


def pay_in(text: str, labelled: bool = False) -> tuple[int, int, str, str] | None:
    """(yearly low, yearly high, period, currency) of the pay in a posting's text: its dollar pay as text.parse_pay
    reads it, with the dollar it is in (USD unless the text says CAD, AUD, C$, A$...), else pay in another currency
    (parse). None when there is neither."""
    return dollar_pay(text) or parse(text, labelled)


def parse(text: str, labelled: bool = False) -> tuple[int, int, str, str] | None:
    """(yearly low, yearly high, period, currency) of the first pay in the text in a currency other than the dollar
    marks text.parse_pay reads; period is "" for a yearly pay, else the rate it came from (month, week, day, hour).
    `labelled` says the text is a pay field already (a Hacker News post's pay piece), so one figure needs no pay word
    before it. None when there is none."""
    text = text or ""
    for m in _RANGE.finditer(text):
        cur = _code(m["m1"]) or _code(m["m2"]) or _code(m["m3"])
        if not cur or _BIG.match(text, m.end("f2")):
            continue
        low, high = _number(m["f1"], m["u1"]), _number(m["f2"], m["u2"])
        if m["u2"] and not m["u1"] and low < high / 100:  # "25-30 LPA", "60-75k": the unit is both ends'
            low *= _UNITS.get(m["u2"].lower(), 1)
        per = _period(text, m.end(), m["u2"] or m["u1"])
        if high < low or annual(high, per) < LOWEST:  # years ("2020 - 2023 €..."), a budget or a bonus
            continue
        return annual(low, per), annual(high, per), "" if per == "year" else per, cur
    for m in _ONE.finditer(text):
        fig, unit = (m["f1"], m["u1"]) if m["m1"] else (m["f2"], m["u2"])
        if _BIG.match(text, m.end("f1") if m["m1"] else m.end("f2")) or \
                not (labelled or _PAY_WORD.search(text[max(0, m.start() - 40):m.start()])):
            continue
        value, per = _number(fig, unit), _period(text, m.end(), unit)
        if annual(value, per) < LOWEST:
            continue
        return annual(value, per), annual(value, per), "" if per == "year" else per, _code(m["m1"] or m["m3"])
    return None
