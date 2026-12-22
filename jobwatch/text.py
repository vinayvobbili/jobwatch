"""Plain text from job-board HTML, pay ranges from free text, and where a location is."""

from __future__ import annotations

import functools
import html
import itertools
import re
from html.parser import HTMLParser

from . import money, officescope
from .countries import countries_in

_BLOCK = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "tr", "section", "article"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self.parts.append("\n- ")
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _BLOCK or tag == "li":
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


_ROLE_WORD = re.compile(r"\b(?:engineer|developer|manager|scientist|designer|architect|analyst|researcher|recruiter"
                        r"|strategist|consultant)s?\b", re.I)
_LEAD_WORD = re.compile(r"\b(?:lead|head|director|vp|cto|chief)\b", re.I)


# LinkedIn's own sidebar and footer, below everything about the job. A page read while the sections under the posting
# were still loading has none of the headings that end a description, so these come in with its text; the footer's
# menu ("Talent Solutions") once made an employer look like a staffing firm. Cut here, where text is stored, so it
# holds for whatever read the page, an installed extension of any version included.
_SITE_FOOTER = re.compile(r"^LinkedIn Corporation © \d{4}\s*$", re.M)
_SITE_ASIDE = re.compile(r"^(?:Job search smarter with Premium|Looking for talent\?|"
                         r"About\s+Accessibility\s+Talent Solutions)\s*$", re.M)


def without_site_chrome(text: str) -> str:
    """A posting's text without a job site's own sidebar and footer after it. Only a text holding LinkedIn's copyright
    line, surely a page's, is cut: from its Premium offer, "Looking for talent?" or footer menu, whichever is first."""
    if not (foot := _SITE_FOOTER.search(text)):
        return text
    first = _SITE_ASIDE.search(text, 0, foot.start())
    return text[:(first or foot).start()].rstrip()


def names_one_role(title: str) -> bool:
    """Does a post's title name one role? "Staff Engineers (Python)" and "Senior or Lead Data Engineer" do;
    "Designer + iOS Developer", "Engineering & Data Science" (a department) and "Multiple roles" don't."""
    roles = len(_ROLE_WORD.findall(title))
    return roles == 1 or (roles == 0 and bool(_LEAD_WORD.search(title)))


def html_to_text(markup: str) -> str:
    """Readable text: paragraphs on their own lines, list items as "- item".

    Greenhouse returns its HTML entity-escaped ("&lt;p&gt;"), so escaped markup is unescaped first."""
    if not markup:
        return ""
    if "&lt;" in markup:
        markup = html.unescape(markup)
    parser = _Text()
    parser.feed(markup)
    parser.close()  # else text ending in a bare "&" word ("R&D") stays held back, and is lost
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    text = "\n".join(line for line in lines if line and line != "-")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


_NUMBER = r"(\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+(?:\.\d+)?)"  # 180,000 or 180,000.00 or 180 (with K)
# a K right after the number, never the first letter of the next line or word ("$196,000\nKnowledge of ...")
_K = r"(?:[ \t]*([kK])(?!(?!USD)[A-Za-z]))?"
_AMOUNT = r"\$\s?" + _NUMBER + _K
# "USD $120,000.00 - USD $180,000.00" as well as "$180K - $220K", and another dollar's mark on the second figure
# ("CA$120,000 - CA$150,000", "A$140k – A$170k": see _which_dollar)
_SECOND = r"(?:USD\s*|(?:US|CA|C|AU|A|NZ|SG|S|HK|MX)(?=\$))?"
# "$90,000/year - $140,000/year": the first figure may say it is a year's too
_A_YEAR = r"(?:\s*(?:/|per\s+|a\s+)\s*(?:year|yr|annum)\b\.?|\s+annually\b)?"
_RANGE = re.compile(_AMOUNT + r"\s*(?:USD)?" + _A_YEAR + r"\s*(?:-|–|—|to)\s*" + _SECOND + r"\$?\s?" + _NUMBER
                    + _K)
# A range with words between its figures, within one sentence: "ranges from $130,000/year in our lowest market up to
# $195,000/year in our highest", "between $150K for this level and $190K". No sentence end and no other "$" in the gap,
# which is short (non-greedy, bounded): never two unrelated figures across sentences.
_GAP = r"(?:[^.;!?\n$]|\.(?=\d)){1,80}?"
_SPREAD = re.compile(r"\b(?:from|between)\s+" + _AMOUNT + r"\s*(?:USD)?" + _A_YEAR + r"(?=\s)" + _GAP
                     + r"\s(?:(?:up\s+)?to|and)\s+" + _SECOND + r"\$\s?" + _NUMBER + _K, re.I)
_NOT_ANNUAL = re.compile(r"\s*(?:USD\s*)?(?:/|per\s+|an?\s+)(hour|hr|month|mo|week|wk|day)\b", re.I)
# "$75 an hour", "$70/hr": one amount, an hourly wage
_HOURLY = re.compile(_AMOUNT + r"(?=\s*(?:USD\s*)?(?:/|per\s+|an?\s+)(?:hour|hr)\b)", re.I)
# "167,000 - 230,000 USD per year", "88,000 to 136,900.00 USD" or "184,000 USD – 287,500 USD": no dollar sign,
# the currency after (a CAD range next to it is skipped)
_USD_AFTER = re.compile(r"(?<![\d,.$])(\d{2,3},\d{3})(?:\.\d{2})?\s*(?:USD\s*)?(?:-|–|—|to)\s*(\d{2,3},\d{3})"
                        r"(?:\.\d{2})?\s*USD\b")
# One figure stated as the base: "base salary target of $150K", "base pay: $150,000", "starting at $150K base",
# "$180,000 annual base salary target". The word that makes it the base (base, starting, target) is right next to it,
# with only pay words between: a bonus, equity, sign-on or company figure ("target bonus of $20,000") has another
# word there and is not read. A range is read first (_RANGE), so a figure that starts one is left to it, and a
# rate ("$25,000 a month") is not a year's pay.
_PAY_WORD = r"(?:base|starting|target|annual|yearly|salary|pay|compensation|at)"
_ALONE = (r"(?!\s*(?:-|–|—|to)\s*" + _SECOND + r"\$)"
          r"(?!\s*(?:USD\s*)?(?:/|per\s+|an?\s+)(?:hour|hr|month|mo|week|wk|day)\b)")
_BASE_BEFORE = re.compile(r"\b(?:(?:annual|yearly)\s+)?(?:base|starting|target)\b(?:\s+" + _PAY_WORD + r"\b)*"
                          r"(?:[\s:=–—-]|\b(?:of|is|at|about|around|approximately)\b)*" + _AMOUNT + _ALONE, re.I)
_BASE_AFTER = re.compile(_AMOUNT + _ALONE + r"\s+(?:(?:annual|yearly)\s+)?(?:base|starting)\b"
                         r"(?!\s+(?:bonus|incentive|commission|equity|stock))", re.I)


def base_pay(text: str) -> int | None:
    """The yearly pay of a posting that gives one figure as its base ("$180,000 annual base salary target, plus
    bonus and equity"), in dollars: the first figure beside a base, starting or target word. None when there is
    none, or it is under the plausibility floor."""
    found = _base(text)
    return found[0] if found else None


def _base(text: str) -> tuple[int, str] | None:
    """base_pay's figure and the dollar it is in (see _which_dollar)."""
    found = [m for pattern in (_BASE_BEFORE, _BASE_AFTER) for m in pattern.finditer(text)]
    for m in sorted(found, key=lambda m: m.start()):
        if (amount := _dollars(m.group(1), m.group(2))) >= _LOWEST:
            sign = text.rfind("$", 0, m.start(1) + 1)
            return amount, _which_dollar(text, sign, m.end(2) if m.group(2) else m.end(1))
    return None


# Which dollar a "$" figure is, when the text says: a mark before its sign ("CA$", "C$", "A$", "AUD $", "US$") or a
# code after the figure or range ("$120,000 - $150,000 CAD", "$45/hr (AUD)"). USD when nothing says. A short mark
# only touching its sign: "Los Angeles, CA $150,000" is California's pay in US dollars.
_DOLLAR_BEFORE = re.compile(r"(?:^|[^A-Za-z])(?:(USD|CAD|AUD|NZD|SGD|HKD|MXN)\s?|(US|CA|C|AU|A|NZ|SG|S|HK|MX))$")
# A code after it, on the same line, ending the figure: not "CAD software", "CAD/CAM" (design) on the next line
_DOLLAR_AFTER = re.compile(r"[ \t]*\(?[ \t]*(USD|CAD|AUD|NZD|SGD|HKD|MXN)\b(?=[ \t]*(?:$|[^\w\s/]|/[ \t]*(?i:y|h|mo)"
                           r"|(?i:per|a|an|annual\w*|yearly|base|salary|gross|plus|and|or|\d)\b))", re.M)
_DOLLAR_MARKS = {"US": "USD", "CA": "CAD", "C": "CAD", "AU": "AUD", "A": "AUD", "NZ": "NZD", "SG": "SGD", "S": "SGD",
                 "HK": "HKD", "MX": "MXN"}


def _which_dollar(text: str, sign: int, end: int) -> str:
    """The currency of the "$" at `sign` whose figure (or range, or rate) ends at `end`."""
    if sign >= 0 and (m := _DOLLAR_BEFORE.search(text[max(0, sign - 8):sign])):
        return m.group(1) or _DOLLAR_MARKS[m.group(2)]
    m = _DOLLAR_AFTER.match(text, end)
    return m.group(1) if m else "USD"


# Paid hours, days, weeks and months in a year: a rate is compared and shown as the yearly pay it comes to.
PER_YEAR = {"hour": 2080, "hr": 2080, "day": 260, "week": 52, "wk": 52, "month": 12, "mo": 12}
_LOWEST = 20_000  # less a year than any salary: a bonus, a stipend or a typo
LOWEST = _LOWEST


_MOST_K = 10_000  # no yearly pay is written as this many thousands
_K_DOLLARS = {"", "USD", "CAD", "AUD", "NZD", "SGD"}


def _dollars(number: str, k: str | None) -> int:
    """A figure in dollars. A K counts thousands only on a small number: "$150K - $196000" lends its K to the second
    figure, which is whole already."""
    value = float(number.replace(",", ""))
    return int(value * 1000) if k and value < _MOST_K else int(value)


def repaired_top(low: int | None, high: int, currency: str = "") -> int:
    """The top of a kept range as it should have been read: one a thousand times too big (a whole figure once read
    as thousands) is divided back. Only in dollars: other currencies have pay in the millions."""
    if (low and low >= _LOWEST and currency in _K_DOLLARS and high > _MOST and high % 1000 == 0
            and low <= high // 1000 <= _MOST):
        return high // 1000
    return high


def sane_pay(low: float | None, high: float | None) -> tuple[int, int] | None:
    """A yearly pay range as it may be kept, whichever board gave it: a minimum under the plausibility floor (a
    typo like "$195" for $195,000, a zero, a missing figure) is dropped to 0, "no minimum known", so the top
    stands alone ("up to $415K"); None when no figure reaches the floor."""
    low, high = low or 0, high or low or 0
    if high < _LOWEST:
        return None
    return (int(low) if low >= _LOWEST else 0), int(high)


def annual(amount: float, per: str) -> int:
    """A rate as the yearly pay it comes to: per is hour, day, week or month (or "year")."""
    return round(amount * PER_YEAR.get(per.lower(), 1))


def pay_period(interval: str) -> str | None:
    """A board's pay interval as year, month, week, day or hour: Lever's "per-hour-wage", Ashby's "1 HOUR",
    schema.org's "HOUR". None when it's none of them."""
    words = set(re.findall(r"[a-z]+", str(interval or "").lower()))
    return next((p for p in ("year", "month", "week", "day", "hour") if p in words), None)


# A recruiting site's job-information block: "Salary" on a line of its own, the figure on the next (or after a colon),
# a bare number in dollars a year ("175000", "150,000 - 180,000"), with no sign, "k" or period. Only a line that is just
# the label, then a line that is just the figure: a zip code, a date, an id or a phone number sits under its own label.
_FIGURE = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_PAY_LABEL = (r"(?:(?:base|annual|yearly)\s+)?(?:salary(?:\s+range)?|compensation(?:\s+range)?|pay\s+range|base\s+pay)"
              r"(?:[ \t]*\((?:usd|us\$|annual|yearly|per\s+year|/\s*yr)\))?")
_LABELLED = re.compile(r"^[ \t]*" + _PAY_LABEL + r"[ \t]*(?::[ \t]*(?=\S)|:?[ \t]*\n(?:[ \t]*\n)*[ \t]*)"
                       r"(" + _FIGURE + r")(?:[ \t]*(?:-|–|—|to)[ \t]*(" + _FIGURE + r"))?[ \t]*$", re.I | re.M)
_COUNTRY = re.compile(r"^[ \t]*country[ \t]*:?[ \t]*\n?[ \t]*(\S[^\n]*)$", re.I | re.M)
_MOST = 10_000_000  # more a year than any salary: a phone number, an id


def labelled_pay(text: str) -> tuple[int, int] | None:
    """The yearly range of a labelled bare figure ("Salary", then "175000" or "150000 - 180000" on the next line),
    in dollars: a posting that states no country, or the US, is read as USD. None when the figure is under
    20,000 (an hourly wage or a month's pay: no year is meant), over 10,000,000, a range that runs backwards or has
    an end under the floor ("80301-1234"), or the posting's country is another one (its currency is not known)."""
    if (country := _COUNTRY.search(text)) and not in_us(country.group(1)):
        return None
    for m in _LABELLED.finditer(text):
        low, high = (float(g.replace(",", "")) for g in (m.group(1), m.group(2) or m.group(1)))
        if _LOWEST <= low <= high <= _MOST:
            return int(low), int(high)
    return None


def parse_pay(text: str) -> tuple[int, int, str] | None:
    """(low, high, per): the yearly pay range in the text, and per "hour" when it was an hourly wage turned into
    the year it comes to, else "" (a stated yearly pay). See parse_salary; dollar_pay also says which dollar."""
    found = dollar_pay(text)
    return found[:3] if found else None


# What introduces a range as the whole country's ("across the U.S.", "nationwide", "the US base salary range"), or
# as one state's or city's ("For Oregon", "NYC pay range"). "All other states" is neither: a tier (local_salary).
_US_WIDE_PAY = re.compile(r"(?i:\b(?:across|throughout)\s+(?:the\s+)?(?:US|USA|united states|country)\b"
                          r"|\bnationwide\b|\bUS[- ]wide\b|\bnational\s+(?:base\s+)?(?:salary|pay|range)\b)"
                          r"|\b(?:US|USA|United States)\s+(?:(?:base|annual)\s+)?(?:salary|pay|compensation)\b")
_PAY_CITY = re.compile(r"\b(?:NYC|New York City|San Francisco|Bay Area|Los Angeles|San Diego|San Jose|Seattle|Boston"
                       r"|Chicago|Denver|Boulder|Austin|Jersey City|(?i:metro(?:politan)?\s+area))\b")
_US_DOTS = re.compile(r"\bU\.\s?S\.(?:\s?A\.)?")
_SENTENCE_END = re.compile(r"(?<=[.;!?])\s+")


def _range_label(text: str, start: int, end: int) -> str:
    """What introduces the range at `end`: the last sentence since `start` (the text's start, or the range before)."""
    lines = [line.strip() for line in _US_DOTS.sub("US", text[start:end]).splitlines() if line.strip()]
    return _SENTENCE_END.split(lines[-1])[-1] if lines else ""


def _us_wide_range(text: str, first: re.Match) -> tuple[re.Match, int, int] | None:
    """When the first yearly range is introduced as one state's or city's, a later one introduced as the whole
    country's: that is the posting's general pay, whichever it states first. (match, low, high), else None. The
    tier for the person's own state is local_salary's to pick."""
    label = _range_label(text, 0, first.start())
    if _US_WIDE_PAY.search(label) or not (us_states(label) or _PAY_CITY.search(label)):
        return None
    end = first.end()
    for m in _RANGE.finditer(text, end):
        label, end = _range_label(text, end, m.start()), m.end()
        low, high = _dollars(m.group(1), m.group(2)), _dollars(m.group(3), m.group(4) or m.group(2))
        if _LOWEST <= low <= high and not _NOT_ANNUAL.match(text, end) and _US_WIDE_PAY.search(label):
            return m, low, high
    return None


def _spread(text: str) -> tuple[int, int, str, str] | None:
    """The first yearly range said with words between its figures (_SPREAD), as dollar_pay gives it."""
    for m in _SPREAD.finditer(text):
        sign = text.index("$", m.start())
        low, high = _dollars(m.group(1), m.group(2)), _dollars(m.group(3), m.group(4) or m.group(2))
        if _LOWEST <= low <= high and not _NOT_ANNUAL.match(text, m.end()):
            return low, high, "", _which_dollar(text, sign, m.end())
    return None


# A range said to run from the lowest-paid market to the highest ("in our lowest geographic market up to ... in our
# highest"): its top is the costliest place's pay, not the offer where the person lives.
_MARKETS = re.compile(r"\b(?:geographic|geo|labor|pay|cost)\s+(?:markets?|zones?|tiers?)\b"
                      r"|\b(?:lowest|highest)\s+(?:\w+\s+)?(?:markets?|zones?|tiers?)\b", re.I)


@functools.lru_cache(maxsize=4096)
def spans_markets(text: str, low: int, high: int) -> bool:
    """True when the posted range low-high is said, in its own sentence, to run across geographic markets."""
    for m in itertools.chain(_RANGE.finditer(text or ""), _SPREAD.finditer(text or "")):
        if (_dollars(m.group(1), m.group(2)), _dollars(m.group(3), m.group(4) or m.group(2))) == (low, high):
            start = max(text.rfind(c, 0, m.start()) for c in ".;!?\n") + 1
            ends = [i for c in ".;!?\n" if (i := text.find(c, m.end())) >= 0]
            return bool(_MARKETS.search(text, start, min(ends, default=len(text))))
    return False


def dollar_pay(text: str) -> tuple[int, int, str, str] | None:
    """parse_pay's (low, high, per) and the dollar it is in: USD, or CAD, AUD... when the text marks it ("CA$",
    "A$", "$120,000 - $150,000 CAD"; see _which_dollar). Of several yearly ranges the first, unless it is one
    state's or city's and another is the whole country's (_us_wide_range)."""
    text, hourly = text or "", None
    for m in _RANGE.finditer(text):
        low, high = _dollars(m.group(1), m.group(2)), _dollars(m.group(3), m.group(4) or m.group(2))
        if high < low:
            continue
        if per := _NOT_ANNUAL.match(text, m.end()):
            if PER_YEAR[per.group(1).lower()] == PER_YEAR["hour"]:
                hourly = hourly or (annual(low, "hour"), annual(high, "hour"),
                                    _which_dollar(text, m.start(), per.end()))
        elif low >= _LOWEST:
            m, low, high = _us_wide_range(text, m) or (m, low, high)
            return low, high, "", _which_dollar(text, m.start(), m.end())
    if found := _spread(text):
        return found
    for m in _USD_AFTER.finditer(text):
        low, high = _dollars(m.group(1), None), _dollars(m.group(2), None)
        if not (_NOT_ANNUAL.match(text, m.end()) or high < low):
            return low, high, "", "USD"
    if found := labelled_pay(text):  # the posting's own pay field, ahead of an hourly wage said in passing
        return (*found, "", "USD")
    if found := _base(text):  # one figure, as the base: low and high are the same
        return found[0], found[0], "", found[1]
    if not hourly and (m := _HOURLY.search(text)):
        end = (_NOT_ANNUAL.match(text, m.end()) or m).end()
        hourly = (*(annual(_dollars(m.group(1), m.group(2)), "hour"),) * 2, _which_dollar(text, m.start(), end))
    return (*hourly[:2], "hour", hourly[2]) if hourly and hourly[0] >= _LOWEST else None


def parse_salary(text: str) -> tuple[int, int] | None:
    """The yearly pay range in the text, e.g. "$180,000 — $220,000" or "$180K - $220K".

    A yearly range comes first; without one, an hourly wage ("$75 - $80/hr", "$70 an hour") is turned into
    the yearly pay it comes to (2,080 hours a year; parse_pay also says it was hourly). Amounts per day, week
    or month are skipped: in free text they're as often a stipend or a budget ("$15k/month for compute") as
    pay. So are amounts too small to be a yearly salary."""
    found = parse_pay(text)
    return found[:2] if found else None


RATE_UNITS = {"hour": "hr", "day": "day", "week": "wk", "month": "mo"}  # a rate's period, as written after a "/"


def pay_label(low: int, high: int, per: str = "", currency: str = "") -> str:
    """A yearly pay range as the page shows it: "$150K–$196K", in its own currency's sign ("€80K–€95K", "₹25L–₹30L";
    another dollar keeps its code after: "$150K–$196K CAD"). One that came from a rate says so, with the rate first:
    "$40–$80/hr, about $83K–$166K a year". A posting with only a top (low 0) reads "up to $415K"."""
    cur = currency or "USD"
    year = money.pay_span(low, high, cur)
    if per not in RATE_UNITS or not low:
        return year
    lo, hi = (f"{x / PER_YEAR[per]:,.2f}".removesuffix(".00") for x in (low, high))
    return f"{money.span([lo, hi] if hi != lo else [lo], cur, code=False)}/{RATE_UNITS[per]}, about {year} a year"


STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
_US_NAMES = re.compile(r"\bunited states\b|\bnorth america\b|\bamericas\b|\b(?:" + "|".join(STATES.values()) + r")\b",
                       re.I)
# Case-sensitive: "us", "or", "in" and "me" are also words.
# Workday boards lead with the code: "CT - Hartford", "TX - Work from home".
_US_CODES = re.compile(r"\bU\.S\.(?:A\.)?|\bUSA?\b|,\s*(?:" + "|".join(STATES) + r")\b"
                       r"|^\s*(?:" + "|".join(STATES) + r")\s+-\s")
_REMOTE_WORDS = re.compile(r"\b(?:remote|friendly|fully|first|only|anywhere|hybrid|or|and|work|from|at|home?)\b|[^\w]+",
                           re.I)
# Workday boards say "Work At Home-Texas" and "TX - Work from home" (sometimes cut short: "Work from hom").
_REMOTE = re.compile(r"remote|anywhere|work[\s-]+(?:from|at)[\s-]+hom|telecommut", re.I)


def in_us(location: str) -> bool:
    """True if a location names the US, a US state, or a "City, ST" state code."""
    return bool(_US_NAMES.search(location) or _US_CODES.search(location))


_DC = re.compile(r"\bWashington,?\s*D\.?\s?C\b\.?|\bDistrict of Columbia\b", re.I)
# A state by name (any case), or by code in capitals standing on its own ("Remote - CA", "CA, NV, OR or WA"):
# "or", "in" and "me" are words too.
_STATE = re.compile(r"(?i:\b(" + "|".join(sorted(STATES.values(), key=len, reverse=True)) + r")\b)"
                    r"|(?<![\w.])(" + "|".join(STATES) + r")(?![\w.])")
_CODE_OF = {name.lower(): code for code, name in STATES.items()}
# What a list of states says besides the states: "California, USA; Nevada, USA", "the following states: CA, NV".
_LIST_WORDS = re.compile(r"\b(?:and|or|only|states?|following|one|of|the|remote|locations?|in|within)\b|[^\w]+",
                         re.I)


def state_code(name: str) -> str | None:
    """ "CO" or "Colorado" (any case) -> "CO"; None for anything that isn't a US state (or DC)."""
    s = " ".join(name.split()).strip(" .")
    if s.upper() in STATES:
        return s.upper()
    return "DC" if _DC.fullmatch(s) else _CODE_OF.get(s.lower())


def us_states(text: str) -> list[str]:
    """The US states a place names, as codes in order, each once: "Remote-Minnesota-Minneapolis Metro" -> ["MN"],
    "Remote - Washington D.C." -> ["DC"]."""
    found = (state_code(m.group(0)) for m in _STATE.finditer(_DC.sub(" DC ", text)))
    return list(dict.fromkeys(c for c in found if c))


# A place's parts, and the words in them that name no city.
_PARTS = re.compile(r"\s+[-–—]\s+|[,/|;:()\[\]]")
_NO_CITY = {"center", "centre", "store", "support", "virtual", "headquarters", "office", "offices", "campus",
            "corporate", "remote", "hybrid", "onsite", "site", "building", "tower", "park", "area", "metro",
            "metropolitan", "greater", "region", "united", "states", "usa", "america", "north", "anywhere",
            "nationwide", "distributed", "work", "working", "from", "home", "hom", "wfh", "worker", "employee",
            "fully", "location", "locations", "multiple"}
_COUNTRIES = {"united states", "united states of america", "united kingdom", "great britain", "england", "scotland",
              "canada", "india", "germany", "france", "ireland", "australia", "new zealand", "poland", "spain",
              "netherlands", "mexico", "brazil", "japan", "israel", "china", "switzerland", "sweden", "italy",
              "portugal", "philippines", "romania", "costa rica", "argentina", "colombia"}


def cities(places: list[str]) -> set[str]:
    """The cities a job's places name: "HEADQUARTERS, BOULDER - 4200" -> {"boulder"}. States, countries,
    numbers and words for a building or for remote work are none."""
    out = set()
    for place in places:
        parts = [p.strip() for p in _PARTS.split(place) if p.strip()]
        for i, part in enumerate(parts):
            if code := state_code(part):
                # "New York, NY": a city that has its state's name
                if not (i == 0 and len(part) > 2 and len(parts) > 1 and state_code(parts[1]) == code):
                    continue
            if " ".join(part.lower().split()) in _COUNTRIES:
                continue
            if words := [w for w in re.findall(r"[^\W\d_]+", part.lower()) if len(w) > 2 and w not in _NO_CITY]:
                out.add(" ".join(words))
    return out


# A tier for the rest: "all other U.S. states", "any other location", "other U.S. locations", "rest of the US".
_OTHER_PLACES = re.compile(r"\b(?:all|any)\s+other\b|\bother\s+(?:u\.?s\.?a?\s+)?(?:states|locations|areas|regions)\b"
                           r"|\brest\s+of\s+(?:the\s+)?(?:u\.?s\.?a?|united\s+states|country)\b", re.I)


def local_salary(text: str, home_state: str) -> tuple[int, int] | None:
    """The yearly range of the pay tier that applies to a state, when the text lists pay by place:
    "(CO, WA) per year: $130,000 - $160,000" and "(all other U.S. states): $110,000 - $140,000". The tier
    naming the state (by code or name) wins, else the one for all other places. None when the text has one range,
    or the tiers don't settle it (none or several fit): parse_salary's first range then stands."""
    tiers, start = [], 0
    for m in _RANGE.finditer(text):
        low, high = _dollars(m.group(1), m.group(2)), _dollars(m.group(3), m.group(4) or m.group(2))
        if high < low or _NOT_ANNUAL.match(text, m.end()) or low < _LOWEST:
            continue
        # what names the tier: the text before the range, back to the line's start or the last range
        tiers.append((text[max(start, text.rfind("\n", 0, m.start()) + 1):m.start()], (low, high)))
        start = m.end()
    if len(tiers) < 2:
        return None
    for fits in (lambda label: home_state in us_states(label), _OTHER_PLACES.search):
        if len(found := [pay for label, pay in tiers if fits(label)]) == 1:
            return found[0]
    return None


def state_list(text: str) -> list[str] | None:
    """The states, when the text is nothing but a list of US states: "California, USA; Nevada, USA",
    "CA, NV, OR or WA", "Remote - Texas". None when it names anything else too ("Austin, TX", "anywhere in the
    United States, with travel to Austin, TX"), or no state at all."""
    text = _DC.sub(" DC ", text)
    rest = _STATE.sub(" ", text)
    rest = _LIST_WORDS.sub(" ", _US_WIDE_CODES.sub(" ", _US_WIDE.sub(" ", rest)))
    rest = re.sub(r"\b(?:work|from|at|home?|fully|friendly|first|anywhere|hybrid)\b", " ", rest, flags=re.I)
    return (us_states(text) or None) if not rest.strip() else None


# Where a posting says a remote job is open: "Remote locations: California, USA; Nevada, USA.", "remote in CA,
# NV, OR or WA", "must reside in one of the following states: ...". The rest of the line is checked with state_list.
_REMOTE_LIMIT = re.compile(
    r"remote\s+locations?\s*:(?P<a>[^\n]+)"
    r"|remote\s+(?:only\s+)?(?:in|from|within)\b(?P<b>[^\n]+)"
    r"|(?:must|required\s+to|need\s+to|should)\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)"
    r"\s+(?:in|within)\b(?P<c>[^\n]+)"
    # Looser wordings, trusted only for a list of two or more states (see remote_states_in_text): "eligible for
    # full-time remote work in one of our entities: CA, CO, ...", "open to candidates in California and Oregon".
    r"|remote(?:ly)?\b[^\n.:;]{0,80}?\b(?:entities|states|locations|jurisdictions)\s*:(?P<d>[^\n]+)"
    r"|open\s+to\s+(?:\w+\s+)?(?:candidates|applicants)\s+(?:\w+\s+)?(?:in|within)\b(?P<e>[^\n]+)", re.I)


_BY_TEXT_MAX = 20_000


def _once_per_text(fn):
    """fn(text) remembered by the text's hash and length, as filters._any_text does: every pass of the filters over
    the table asks of each unplaced job's posting, a few thousand of them a second apiece, and a posting's text
    rarely changes. Cleared when it gets big. A caller gets its own copy of a list."""
    kept: dict[tuple[int, int], object] = {}

    @functools.wraps(fn)
    def wrapper(text):
        k = (hash(text), len(text or ""))
        if k not in kept:
            if len(kept) >= _BY_TEXT_MAX:
                kept.clear()
            kept[k] = fn(text)
        got = kept[k]
        return list(got) if isinstance(got, list) else got
    return wrapper


@_once_per_text
def remote_states_in_text(text: str) -> list[str]:
    """The states a posting's text limits a remote job to; [] when it doesn't (or says the whole US). The looser
    wordings count only as a list of two or more states: one state mentioned there is no limit."""
    out: list[str] = []
    for m in _REMOTE_LIMIT.finditer(_DC.sub(" DC ", text)):
        # Up to the end of the sentence; "D.C." is "DC" by now, so a period ends it.
        segment = re.split(r"\.(?:\s|$)|\.$", m.group("a") or m.group("b") or m.group("c") or m.group("d")
                           or m.group("e"))[0]
        states = state_list(segment) or []
        if (m.group("d") or m.group("e")) and len(states) < 2:
            continue
        out += states
    return list(dict.fromkeys(out))


# The whole country, as opposed to a state or city in it.
_US_WIDE = re.compile(r"\bunited states(?: of america)?\b|\bnorth america\b|\bamericas\b|\bnationwide\b", re.I)
_US_WIDE_CODES = re.compile(r"\bU\.S\.(?:A\.)?|\bUSA?\b")
_FILLER = re.compile(r"\b(?:in|within|the|based|travel|required|occasional|select locations)\b", re.I)


def names_a_region(location: str) -> bool:
    """True for a remote place that names somewhere inside a country: "Remote - Washington D.C.", "Remote, CA"
    (remote only for people who live there), not "Remote - US" or "Remote in the US (Travel Required)"."""
    rest = _FILLER.sub("", _US_WIDE_CODES.sub("", _US_WIDE.sub("", location)))
    return bool(_REMOTE_WORDS.sub("", rest).strip())


def remote_us_wide(location: str) -> bool:
    """Remote anywhere in the US: "Remote - US", or one choice in a list ("Seattle, Chicago, US-Remote")."""
    return any(is_remote(p) and in_us(p) and not names_a_region(p) for p in [location, *location.split(",")])


def remote_abroad(location: str) -> bool:
    """Remote in a named country or region outside the US: "Remote Canada", "Remote - EMEA"."""
    return is_remote(location) and not in_us(location) and \
        any(c != "united states" for c in countries_in(location))


_SELECT_LOCATIONS = re.compile(r":\s*select locations\s*$", re.I)


def remote_in_listed_countries(locations: list[str]) -> bool:
    """Greenhouse's multi-country remote: "Remote - Canada: Select locations; Canada; US" splits into a remote
    head and the countries it's open in. True when one of those is the whole US (not a state: "Remote - California"
    stays that state's own)."""
    for i, head in enumerate(locations):
        if is_remote(head) and _SELECT_LOCATIONS.search(head) and not us_states(head):
            return any(in_us(p) and not names_a_region(p) for p in locations[:i] + locations[i + 1:])
    return False


def bare_remote(location: str) -> bool:
    """A "Remote" that names no place, alone or as one choice in a list of cities ("SF, NY, Remote")."""
    pieces = location.split(",")
    return names_no_place(location) or (len(pieces) >= 3 and any(names_no_place(p) for p in pieces))


def is_remote(location: str) -> bool:
    return bool(_REMOTE.search(location))


# "Principal Engineer (remote)", "Security Engineer - Remote": a title that says the job is remote, whatever office
# the location field names. Not "Remote Sensing Engineer": the word must be set off.
_REMOTE_TITLE = re.compile(r"\(\s*(?:fully |100% )?remote\b[^)]*\)"
                           r"|(?:\s[-–—|,]|^)\s*(?:fully )?remote\s*(?:$|[-–—|,(])", re.I)


def remote_title(title: str) -> bool:
    return bool(_REMOTE_TITLE.search(title or ""))


# A posting placed in one city whose text says remote can be arranged ("In-office 3 days a week unless designated
# remote"): the location field doesn't say so.
_REMOTE_OFFER = re.compile(
    r"unless (?:designated|approved|hired|agreed) (?:as |for |to be )?(?:a |fully )?remote"
    r"|remote (?:candidates|applicants) (?:will |may |would )?(?:also )?(?:be )?considered"
    r"|(?:will|would|may) (?:also )?consider (?:fully )?remote"
    r"|open to (?:fully )?remote(?: candidates| applicants| work)?"
    r"|remote (?:work )?(?:is )?(?:also )?(?:an option|possible|negotiable)"
    # A place that's just a country ("United States"), with the real answer in the text.
    r"|location\s*:\s*remote[\s,-]*(?:us|usa|u\.s\.|united states)\b"
    r"|100% remote work\b", re.I)
_NOT = re.compile(r"\b(?:not|no|never|isn't|aren't|won't|cannot|can't)\b[^.;\n]{0,25}$", re.I)


@_once_per_text
def remote_offer(text: str) -> str | None:
    """The words in a posting saying remote can be arranged ("unless designated remote", "remote candidates
    will be considered"); None when it says none, or says it's not ("we are not open to remote")."""
    for m in _REMOTE_OFFER.finditer(text or ""):
        if not _NOT.search(text[max(0, m.start() - 40):m.start()]):
            return m.group(0)
    return None


# "Will consider remote in the US for exceptional candidates": remote for a few, not the role's arrangement.
_RARELY = re.compile(r"^[^.;\n]{0,60}\b(?:exceptional|extraordinary|rare|rarely|select|case[- ]by[- ]case|exception)",
                     re.I)


def remote_rare(text: str) -> bool:
    """Whether the posting's remote offer is only for a few ("will consider remote for exceptional candidates")."""
    return any(not _NOT.search(text[max(0, m.start() - 40):m.start()]) and _RARELY.search(text[m.end():])
               for m in _REMOTE_OFFER.finditer(text or ""))


# A posting that asks for time in an office: "our office in Denver 2/week", "hybrid", "on-site 3 days a week".
# "hybrid" before a technology word ("hybrid, multi-cloud and on-prem environments") is not work arrangement.
_OFFICE_TIME = re.compile(
    r"\bhybrid\b(?!\s*[,/&-]?\s*(?:(?:and|or)\s+)?(?:multi[- ]?)?(?:clouds?|on-?prem\w*|infrastructure|environments?"
    r"|deployments?|architectures?|networks?|storage|data)\b)"
    r"|\bin[- ]office\b|\bon-?site\b[^.\n]{0,40}\b(?:days?\b|/\s*(?:wk|week)\b)"
    r"|\boffice\b[^.\n]{0,60}\b(?:\d|two|three|four|five)\s*(?:x\b|days?\b|times\b|/\s*(?:wk|week)\b)", re.I)


_NO_OFFICE = re.compile(r"\b(?:not|no|never|without|nor|isn't|aren't|doesn't|don't|won't)\b[^.;\n]{0,25}$", re.I)


def office_time(text: str) -> str | None:
    """The words in a posting saying the work includes time in an office ("our office in Denver (LoDo) 2/week",
    "hybrid"); None when it says none, or says there is none ("there is no minimum in-office requirement", "not a
    hybrid role"), or says it of other roles (officescope.py)."""
    for m in _OFFICE_TIME.finditer(text or ""):
        if not _NO_OFFICE.search(text[max(0, m.start() - 40):m.start()]) and not officescope.scoped(text, m):
            return " ".join(m.group(0).split())
    return None


# A remote posting whose text ties the job to its offices: "remote while working within reasonable commuting distance
# from any of our offices", "must live within 50 miles of one of our offices", "join our team in our Boulder, Austin or
# Tempe offices". The board's or alert's "Remote" tag doesn't say so.
_OFFICE_TIE = re.compile(
    r"\bwithin (?:a )?(?:reasonable |easy |daily )?commut\w* (?:distance )?(?:of|from|to) (?:any |one |each )?"
    r"(?:of )?(?:our|the|an?|its) (?:[\w.,' -]{0,80}? )?offices?\b"
    r"|\b(?:live|reside|be (?:located|based))\s+(?:with)?in\s+\d+\s*(?:miles|mi|km)\s+of\s+(?:an?|our|the|one of our)"
    r"\s+(?:[\w.,' -]{0,80}? )?offices?\b"
    r"|\bjoin (?:our|the) team (?:in|at) (?:one of )?our [A-Z][\w.,' &-]{1,160}? offices?\b", re.I)
_OFFICES_NAMED = re.compile(r"\b(?:in|at) (?:one of )?our ([A-Z][\w.,' &-]{1,160}?) offices?\b")


def office_tie(text: str) -> str | None:
    """The words in a posting that tie a remote job to the company's offices ("within reasonable commuting distance
    from any of our offices", "join our team in our Boulder or Tempe offices"); None when it says none, or says it's
    not ("no need to live near an office")."""
    for m in _OFFICE_TIE.finditer(text or ""):
        if not _NO_OFFICE.search(text[max(0, m.start() - 40):m.start()]):
            return " ".join(m.group(0).split())
    return None


def offices_named(text: str) -> str:
    """The places a posting names as its offices ("in our Boulder, Austin or Tempe offices" -> "Boulder, Austin or
    Tempe"), the first such list; "" when it names none."""
    m = _OFFICES_NAMED.search(text or "")
    return " ".join(m.group(1).split()).rstrip(" ,") if m else ""


def names_no_place(location: str) -> bool:
    """True for a bare "Remote" / "Remote-Friendly" with no country or city after it."""
    return not _REMOTE_WORDS.sub("", location).strip()


def split_locations(*raw: str) -> list[str]:
    """ "London, UK; Remote, US | Austin, TX" -> one entry per place, order kept, duplicates dropped."""
    out: list[str] = []
    for text in raw:
        for part in re.split(r"[;|]", text or ""):
            part = " ".join(part.split())
            if part and part not in out:
                out.append(part)
    return out


_HIRING_LINE = re.compile(r"^\W*hiring locations?\s*:\s*(.+)$", re.I | re.M)


def hiring_locations(text: str) -> list[str]:
    """The places a posting's text says it hires in ("HIRING LOCATIONS: Dayton - OH, Boise - ID" -> "Dayton, OH",
    "Boise, ID"): some boards give only the first in their data. Places are split on ; or |
    when the line has them, else on commas."""
    out = []
    for m in _HIRING_LINE.finditer(text or ""):
        line = m.group(1)
        for part in re.split(r"[;|]" if re.search(r"[;|]", line) else ",", line):
            if part := re.sub(r"\s+-\s+", ", ", part.strip(" .*")):
                out.append(part)
    return out
