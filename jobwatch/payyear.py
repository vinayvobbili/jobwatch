"""Pay by the year. What a recruiter said is kept as typed ("2200 ISO at 14.24 strike + 4000 RSU; secondary
18.50/share", "7% target paid twice a year"); this reads it into yearly dollars for what is printed and ranked, and
never writes anything back.

- base, bonus and equity are each worked out per year: a bonus percent is a share of the base for the year, however
  many times it is paid; equity is its value spread over its vesting (4 years when none is said, no cliff counted),
  or taken as it is when it is said to be yearly; a range gives a range;
- words that leave the period open ("per year or grant", "annual or total", "per year not confirmed") are never read
  as yearly: that equity or dollar bonus is not valued;
- the sign-on is one-time: it is shown apart, and only the first year adds it;
- a part that cannot be turned into a number says so plainly ("not valued", with the reason) and is left out of the
  total, never guessed; a part not given is "not given", never 0;
- total a year = base + bonus + equity per year; first year = total a year + sign-on;
- cash first: a private company's equity is paper (its shares can't be sold yet), so for a company kept as private
  the total is the cash a year (base + bonus), and the equity is added only in a second, quieter sum ("with paper
  equity") shown beside it. Every comparison and ranking reads the total, so a private company's paper is never
  weighed as cash. A public company's equity stays in the total. When whether the company is public or private isn't
  kept, the equity stays in the total as before and ask_listing says to ask (never guessed).

Dollar amounts are read with comps.amount, the same reader the base and offer use."""

from __future__ import annotations

import re

from .basepay import base_words

VEST_YEARS = 4  # when no vesting is said (no cliff reasoning)
NOT_GIVEN, NOT_VALUED, VALUED = "not given", "not valued", "valued"

_STRIKE = re.compile(r"(?:(?:at|@)\s*)?\$?(\d+(?:\.\d+)?)\s*strike\b|"
                     r"\bstrike(?:\s+price)?(?:\s+(?:of|at|is))?\s*\$?(\d+(?:\.\d+)?)", re.I)
_PRICE = re.compile(r"\$?(\d+(?:\.\d+)?)\s*(?:/|per\s+|a\s+)\s*share\b|"
                    r"\b(?:secondary|409a|fmv|fair\s+market\s+value|share\s+price|price)\b\D{0,15}?"
                    r"\$?(\d+(?:\.\d+)?)", re.I)
_RSU = r"rsus?|restricted\s+stock(?:\s+units?)?"
_OPTION = r"isos?|nsos?|nqsos?|(?:stock\s+)?options?"
_OTHER = r"shares?|units?|stock|equity|grant"
_COMP = re.compile(rf"(?<![\w.])(\$)?(\d[\d,]*(?:\.\d+)?)\s*([kKmM](?![A-Za-z]))?"
                   rf"(?:\s*(?:in|of)\b)?(?:\s*(?P<kind>{_OPTION}|{_RSU}|{_OTHER})\b)?", re.I)
_ANNUAL = re.compile(r"\b(?:a|per|each|every)\s+(?:year|yr)\b|/\s*(?:year|yr)\b|\bannual(?:ly)?\b|\byearly\b", re.I)
_LENGTH = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|whole|full|entire)"
# what a figure is when it isn't by the year: the whole grant, a total, paid once
_WHOLE = (r"(?:(?:per|a|an|the|as|in|if|whether|it'?s?|is|that|this|for|whole|entire|full|new[\s-]hire|initial)\s+)*"
          r"(?:(?:grant|total|altogether|overall|one[\s-]?time|one[\s-]?off|lump[\s-]?sum|up[\s-]?front)\b|"
          rf"(?:{_LENGTH}[\s-]*)(?:years?|yrs?)[\s-]+(?:total|grant|value|combined)\b|"
          rf"(?:over|across|for)\s+(?:(?:the|all)\s+)?(?:{_LENGTH}[\s-]*)?(?:years?|yrs?|vest\w*)\b)")
_OR = r"\s*[,(]?\s*(?:\bor\b|\bvs\b\.?|\bversus\b|/)\s*"
# a choice between the two, either way round ("per year or grant", "total or annual"): the period is not known
_EITHER = re.compile(rf"(?:{_ANNUAL.pattern}){_OR}{_WHOLE}|"
                     rf"\b{_WHOLE}{_OR}(?:(?:if|whether)\s+)?(?:{_ANNUAL.pattern})", re.I)
_DOUBT = re.compile(r"\?|\b(?:tbd|tba|tbc|unknown|unclear|unsure|unconfirmed|unspecified|unstated|"
                    r"to\s+be\s+(?:confirmed|determined)|to\s+confirm|confirm\s+(?:if|whether))\b|"
                    r"(?:\bnot|n['’]t)\s+(?:(?:yet|been|being|fully)\s+)*"
                    r"(?:asked|known|said|say|given|stated|clear|sure|confirmed|confirm|specified|specify|mentioned)\b",
                    re.I)
_FILLER = re.compile(r"\b(?:yet|still|but|and|this|that|it|is|was|has|did|which|either|way)\b|[\s()–—-]", re.I)
_CLAUSE = re.compile(r";|,(?!\d)|\.(?!\d)")
_BY_YEAR = re.compile(rf"{_ANNUAL.pattern}|\bperiod\b", re.I)  # a doubt about these is about the year or the grant
_PERIOD = re.compile(rf"{_BY_YEAR.pattern}|\b(?:years?|yrs?|grant|total|vest\w*|one[\s-]?time)\b", re.I)
_CLIFF = re.compile(r"cliff(?:\s+(?:of|at)|\s*:)?\s*\d+\s*(?:years?|yrs?|months?)", re.I)
_WORD_YEARS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
               "ten": 10}
_YEARS = re.compile(rf"(\d+(?:\.\d+)?|{'|'.join(_WORD_YEARS)})[\s-]*(?:years?|yrs?)\b(?!\s*cliff)", re.I)
# two ends of a range of dollars or shares: "30-40K", "$30,000 to $40,000", "1000-2000 RSU"
_SPAN = re.compile(r"(?<![\w.])(?P<d1>\$)?(?P<a>\d[\d,]*(?:\.\d+)?)\s*(?P<k1>[kKmM](?![A-Za-z]))?\s*(?:-|–|—|\bto\b)\s*"
                   r"(?P<d2>\$)?(?P<b>\d[\d,]*(?:\.\d+)?)\s*(?P<k2>[kKmM](?![A-Za-z]))?"
                   rf"(?P<unit>\s*(?:{_OPTION}|{_RSU}|{_OTHER})\b)?", re.I)
_SCALE = {"": 1, "k": 1000, "m": 1_000_000}
_UNCLEAR = re.compile(r"\b(?:tbd|tba|unknown|unclear|unsure|not\s+sure|performance|psus?|depends?|varies|variable)\b|"
                      r"\?|\bover\s+(?:a\s+few|several|some|many)\b|"
                      r"\bnot\s+(?:yet\s+)?(?:asked|known|said|given|stated|clear|sure)\b", re.I)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*)?%", re.I)
_SPLIT = re.compile(r"\b(?:twice|two\s+times|2x|semi-?annual\w*|bi-?annual\w*|quarterly|monthly|each|per\s+payment|"
                    r"per\s+quarter|per\s+month)\b", re.I)
_NONE = re.compile(r"\s*(?:none|no|nil|n/a)\s*$", re.I)


def _amount(text: str | None) -> tuple[int, int] | None:
    """comps.amount (imported when used: comps and paysources import this module)."""
    from .comps import amount
    return amount(text)


def money(n: float) -> str:
    """$12.6K, $185K, $1.2M: up to one decimal, none when it is a round figure."""
    if n >= 1_000_000:
        return f"${n / 1_000_000:.1f}M".replace(".0M", "M")
    return "$" + f"{n / 1000:.1f}".rstrip("0").rstrip(".") + "K"


def share(price: float) -> str:
    """A price for one share, to the cent when it has cents: $10, $18.50."""
    return f"${price:,.2f}".removesuffix(".00")


def span(low: float, high: float) -> str:
    return money(low) if round(low) == round(high) else f"{money(low)}–{money(high)}"


def _part(part: str, state: str, text: str | None, label: str, **more) -> dict:
    return {"part": part, "state": state, "text": text or None, "label": label, "reason": None, **more}


def _not_valued(part: str, text: str, reason: str, **more) -> dict:
    return _part(part, NOT_VALUED, text, NOT_VALUED, reason=reason, **more)


def _doubted(text: str) -> str | None:
    """The clause that says the period or the vesting is not known ("per year not confirmed", "vesting TBC"), or None.
    A clause that is nothing but the doubt ("40K a year, not confirmed") is about the one before it; a doubt about
    something else ("share count not confirmed") is not about the period."""
    clauses: list[str] = []
    for clause in filter(str.strip, _CLAUSE.split(text)):
        if clauses and _DOUBT.search(clause) and not _FILLER.sub("", _DOUBT.sub("", clause)):
            clauses[-1] += f" {clause}"
        else:
            clauses.append(clause)
    return next((c for c in clauses if _DOUBT.search(c) and _PERIOD.search(c)), None)


def _vesting(text: str) -> tuple[int | None, bool, str | None]:
    """(years, assumed, why not): 1 for a figure said to be yearly; the years said; VEST_YEARS assumed when none is
    said; why not when what was said is unclear (per year or the whole grant left open, a word with no years, two
    different lengths, or an odd one). "per <someone>" (as they said it) is not a rate."""
    doubt = _doubted(text)
    if _EITHER.search(text) or (doubt and _BY_YEAR.search(doubt)):
        return None, False, "per year or grant not said"
    if doubt or _UNCLEAR.search(text):
        return None, False, "vesting unclear"
    if _ANNUAL.search(text):
        return 1, False, None
    found = {_WORD_YEARS.get(m.group(1).lower()) or float(m.group(1)) for m in _YEARS.finditer(_CLIFF.sub(" ", text))}
    if len(found) > 1:
        return None, False, "vesting unclear"
    if not found:
        return VEST_YEARS, True, None
    years = found.pop()
    if years != int(years) or not 1 <= years <= 10:
        return None, False, "vesting unclear"
    return int(years), False, None


def _number(pattern: re.Pattern, text: str) -> tuple[float | None, str]:
    """(the number the first match of pattern holds, text with every match blanked out)."""
    m = pattern.search(text)
    return (next(float(g) for g in m.groups() if g) if m else None), pattern.sub(" ", text)


def _ends(text: str) -> tuple[str, str]:
    """text with every range of dollars or shares read at its low end, and at its high end. A K or M, a $ or the kind
    of share said at one end applies to both ("30-40K", "1000-2000 RSU")."""
    def end(m: re.Match, high: bool) -> str:
        scales = (m["k1"] or m["k2"] or "", m["k2"] or m["k1"] or "")
        low, top = (float(m[g].replace(",", "")) * _SCALE[k.lower()] for g, k in zip("ab", scales, strict=True))
        if not (m["k2"] or (m["d1"] and m["d2"]) or m["unit"]) or low > top:  # "2026 - 40K" is no range
            return m[0]
        return f"{m['d1'] or m['d2'] or ''}{m['b' if high else 'a']}{scales[high]}{m['unit'] or ''}"

    return _SPAN.sub(lambda m: end(m, False), text), _SPAN.sub(lambda m: end(m, True), text)


def _grant(text: str, strike: float | None, price: float | None) -> tuple[float, list[str], str | None]:
    """(what the grant text names is worth in dollars, how each count of shares was priced, why not)."""
    grant, parts = 0.0, []
    for m in _COMP.finditer(text):
        dollar, number, scale, kind = m.group(1), m.group(2), (m.group(3) or "").lower(), m.group("kind")
        if not (kind or dollar or scale):
            continue
        n = float(number.replace(",", "")) * _SCALE[scale]
        option = bool(kind and re.fullmatch(_OPTION, kind, re.I))
        if (dollar or (scale and price is None and not option)) or (not kind and not option):
            if option:
                return 0, [], "options given in dollars, no strike price"
            grant += n
            continue
        if option:
            if strike is None:
                return 0, [], "no strike price"
            if price is None:
                return 0, [], "no share price"
            spread = price - strike
            grant += n * max(spread, 0)
            parts.append(f"{n:,.0f} {kind} x {share(spread)} spread" if spread > 0 else
                         f"{n:,.0f} {kind} under water ({share(price)} against a {share(strike)} strike)")
            continue
        if price is None:
            return 0, [], "no share price"
        grant += n * price
        parts.append(f"{n:,.0f} {kind} x {share(price)}")
    return grant, parts, None if grant or parts else "no amount to read"


def equity(said: str | None) -> dict:
    """The equity as yearly dollars: {part, state, text, label ("about $21K a year"), annual, low, high, grant (its
    whole value), years, assumed (the years were not said), detail (how it was worked out), reason}. A range ("30-40K
    a year") gives low and high, with no single annual or grant.

    A number with $ is dollars; with a K or M and no share price it is dollars too ("40K RSUs"); otherwise it is
    shares, valued at the share price (the secondary, 409A or the like), and options only by what the price is over
    the strike. Anything that needs a price, strike, period or vesting that was not said is not valued, with the
    reason."""
    said = (said or "").strip()
    if not said:
        return _part("equity", NOT_GIVEN, None, NOT_GIVEN, annual=None, low=None, high=None)
    def fail(why: str) -> dict:
        return _not_valued("equity", said, why, annual=None, low=None, high=None)

    strike, rest = _number(_STRIKE, said)
    price, rest = _number(_PRICE, rest)
    years, assumed, why = _vesting(rest)
    if why:
        return fail(why)
    (grant, parts, why), (top, top_parts, top_why) = (_grant(t, strike, price) for t in _ends(_CLIFF.sub(" ", rest)))
    if why or top_why:
        return fail(why or top_why)
    low, high = round(grant / years), round(top / years)
    one = grant == top
    assumption = f" ({VEST_YEARS}-year vesting assumed, no cliff counted)" if assumed else ""
    when = f"{span(grant, top)} a year, as said" if years == 1 else f"{span(grant, top)} over {years} years{assumption}"
    priced = " + ".join(parts)
    if parts != top_parts:
        priced = f"{priced} to {' + '.join(top_parts)}"
    detail = (f"{priced} = " if priced else "") + when
    return _part("equity", VALUED, said, f"about {span(low, high)} a year", annual=low if one else None, low=low,
                 high=high, grant=round(grant) if one else None, years=years, assumed=assumed, detail=detail)


def bonus(said: str | None, base: tuple[float, float] | None) -> dict:
    """The bonus per year: {part, state, text, label ("$12.6K (7% target)"), low, high, pct, reason}. A percent is a
    share of the base for the year, however many times it is paid ("7% target paid twice a year" is 7%); dollars are
    the year's figure, unless a split is named (twice, quarterly) or the period is left open ("a year or one-time",
    "annual not confirmed"): then it is not clear and not valued."""
    said = (said or "").strip()
    if not said:
        return _part("bonus", NOT_GIVEN, None, NOT_GIVEN, low=None, high=None, pct=None)
    if _NONE.match(said):
        return _part("bonus", VALUED, said, "none", low=0, high=0, pct=None)
    def fail(why: str) -> dict:
        return _not_valued("bonus", said, why, low=None, high=None, pct=None)

    open_period = "per year or total not said"
    if _EITHER.search(said):
        return fail(open_period)
    if m := _PERCENT.search(said):  # a share of the base is by the year by itself: only a choice leaves it open
        low_pct, high_pct = sorted((float(m.group(1)), float(m.group(2) or m.group(1))))
        pct = f"{low_pct:g}%" if low_pct == high_pct else f"{low_pct:g}-{high_pct:g}%"
        if not base:
            return fail("it is a percent of the base, and no base is given")
        low, high = round(base[0] * low_pct / 100), round(base[1] * high_pct / 100)
        word = "target" if re.search(r"\btarget\b", said, re.I) else "of base"
        return _part("bonus", VALUED, said, f"{span(low, high)} ({pct} {word})", low=low, high=high, pct=pct)
    got = _amount(said)
    if not got:
        return fail("no figure to read")
    if _doubted(said):
        return fail(open_period)
    if _SPLIT.search(said):
        return fail("it is not clear whether the figure is each payment or the year")
    return _part("bonus", VALUED, said, span(*got), low=got[0], high=got[1], pct=None)


def signon(said: str | None) -> dict:
    """The sign-on, one-time: {part, state, text, label, low, high, reason}."""
    said = (said or "").strip()
    if not said:
        return _part("signon", NOT_GIVEN, None, NOT_GIVEN, low=None, high=None)
    if _NONE.match(said):
        return _part("signon", VALUED, said, "none", low=0, high=0)
    got = _amount(said)
    if not got:
        return _not_valued("signon", said, "no figure to read", low=None, high=None)
    return _part("signon", VALUED, said, span(*got), low=got[0], high=got[1])


def _base(comp: dict, posted: tuple | None) -> dict:
    """The base the year is built on: the offer if one was made, else the base told, else the posted range."""
    for key in ("offered", "base"):
        if got := _amount(base_words(comp.get(key))):
            return _part("base", VALUED, comp.get(key), span(*got), low=got[0], high=got[1], **{"from": key})
    typed = comp.get("offered") or comp.get("base")
    if posted and (posted[0] or posted[1]):
        low, high = posted[0] or posted[1], posted[1] or posted[0]
        return _part("base", VALUED, posted[2] if len(posted) > 2 else None, span(low, high), low=low, high=high,
                     **{"from": "posted"})
    if typed:
        return _not_valued("base", typed, "no figure to read", low=None, high=None, **{"from": None})
    return _part("base", NOT_GIVEN, None, NOT_GIVEN, low=None, high=None, **{"from": None})


def _sum(low: float, high: float, includes: list[str], left_out: list[dict], name: str = "total a year",
         **more) -> dict:
    note = " + ".join(includes) + "".join(f"; {x['part']} not valued ({x['reason']})" for x in left_out)
    return {"low": round(low), "high": round(high), "mid": (low + high) / 2, "label": span(low, high),
            "includes": includes, "left_out": left_out, "note": note, "name": name, **more}


LISTINGS = ("public", "private")
PAPER_WHY = "a private company's shares can't be sold yet"


def breakdown(comp: dict | None, posted: tuple | None = None, listing: str | None = None) -> dict:
    """{base, bonus, equity, signon (each a part, see equity), total, first_year, with_paper, listing, ask_listing,
    adds}.

    posted is the job's posted range, (low, high, label), used as the base only when no base or offer was kept.
    listing is the company's, from its health (public, private, or None when not kept).
    total is base + bonus + equity per year (None with no base; a part not valued is left out of it and named in
    left_out); its name says what it is: "total a year", or "cash a year" for a private company with equity valued,
    whose equity (marked paper) is then left out of it and added only in with_paper ("with paper equity"; None
    otherwise). first_year adds the one-time sign-on to the total (None when the sign-on cannot be read).
    ask_listing: equity is valued and nobody kept whether the company is public or private, so it is counted in the
    total as before and the page asks. adds says a bonus or equity could be valued and adds to the base: the
    suggestion then shows the total beside the base it scores (comps._pay), never scoring on it."""
    comp = comp or {}
    listing = listing if listing in LISTINGS else None
    base = _base(comp, posted)
    got = (base["low"], base["high"]) if base["state"] == VALUED else None
    parts = {"base": base, "bonus": bonus(comp.get("bonus"), got), "equity": equity(comp.get("equity")),
             "signon": signon(comp.get("signon"))}
    eq = parts["equity"]
    paper = listing == "private" and eq["state"] == VALUED and bool(eq["high"])
    if paper:
        parts["equity"] = {**eq, "paper": True}
    total = first = with_paper = None
    if got:
        low, high, includes = got[0], got[1], ["base"]
        left_out = []
        for name in ("bonus", "equity"):
            p = parts[name]
            if p["state"] == VALUED and not (name == "equity" and paper):
                low, high = low + (p["low"] or 0), high + (p["high"] or 0)
                includes.append(name)
            elif p["state"] == NOT_VALUED:
                left_out.append({"part": name, "reason": p["reason"]})
        total = _sum(low, high, includes, left_out, "cash a year" if paper else "total a year",
                     **{"from_base": base["from"]})
        if paper:
            total["note"] += f"; equity left out: paper ({PAPER_WHY})"
            with_paper = _sum(low + eq["low"], high + eq["high"], [*includes, "paper equity"], left_out,
                              "with paper equity")
        sign = parts["signon"]
        if sign["state"] != NOT_VALUED:
            plus = sign["low"] or 0
            with_sign_on = [*includes, "sign-on"] if sign["state"] == VALUED and plus else includes
            first = _sum(low + plus, high + plus, with_sign_on, left_out, "first year")
    adds = any((parts[n]["high"] or 0) > 0 for n in ("bonus", "equity") if parts[n]["state"] == VALUED)
    return {**parts, "total": total, "first_year": first, "with_paper": with_paper, "listing": listing,
            "ask_listing": listing is None and eq["state"] == VALUED and bool(eq["high"]),
            "adds": bool(total and adds)}
