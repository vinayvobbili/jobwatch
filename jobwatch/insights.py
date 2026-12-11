"""The Insights tab and `jobwatch insights`: numbers, trends and comparisons from your own applications. Everything is
worked out on this computer from what jobwatch keeps: no model is asked and nothing is fetched. The rows are
rejections.py's, so the tab, `jobwatch insights` and `jobwatch rejections` count the same way.

What it gives (view):
  tiles        applications sent, heard back, reached a person, rejected unseen, still open, median days to a
               rejection with no screen
  funnel       applied, reached a person, interview, final round, offer (each step counts the ones that got at
               least that far)
  flow         the same steps as a tree the page draws as a Sankey diagram, with the exits at each step: rejected,
               withdrawn or closed, still in progress (insightsflow.py)
  weeks/months applications per week; per month applied: how many reached a person of the ones decided either way,
               with a month still mostly open marked young (its rate will move), and the median days to a rejection
  measures     keyword coverage, fit score, resume score (one scorer's) and the posting's age, side by side for the
               applications that reached a person, the ones rejected unseen and the ones still open
  breakdowns   channel, application system, level, kind of work, the score bands, posting age, cover letter, posting
               taken down, screening questions answered No, pay against your target: how many of each reached a person
  suggestions  a few plain lines from fixed rules (see suggest): a difference is called out only when it holds after
               allowing for the number of comparisons made (Holm's method); one that doesn't is at most "worth
               watching", and a group under rejections.MIN_DECIDED decided is "too few to say"
  race         running totals per week by where the job was found, kind of work and company, for the race card
               (insightsrace.py)
  coverage     how many applications each number rests on, why the rest lack it, and how many keyword checks can be
               worked out now (on this computer, free)

Days to a rejection are counted to the day it was marked. On a day when BATCH or more rejections were marked (a
catch-up), the day says nothing of when the mail came: those are left out of every timing figure and flagged.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from statistics import median

from . import insightsflow, rejections
from .config import Config
from .insightsrace import race
from .rejections import MIN_DECIDED, UNSEEN, WAITING, in_group, kind_table, permutation_p, spread, value
from .store import Store

FUNNEL = (("applied", "Applied"), ("screen", "Reached a person"), ("interview", "Interview"),
          ("final", "Final round"), ("offer", "Offer"))
INTERVIEWS = {"coding_assessment", "hiring_manager", "technical", "system_design", "panel", "executive", "hr",
              "offer_call"}  # round kinds past a first call (reached.RANK)
FINALS = {"panel", "executive", "hr", "offer_call"}
BATCH = 5  # rejections marked on one day, this many or more: a catch-up, so the day marked isn't the mail's
YOUNG = 1 / 3  # a month with more than this share still open: its rate will move
ALPHA = .05
NOT_KNOWN = "not known"
# values that say a fact is missing, not a kind of application: shown, never tested against the rest
MISSING = {"not recorded", "unknown", "no answers kept", "skipped", "no target set", NOT_KNOWN}
SCORE_BANDS = (("0-49", 0, 50), ("50-64", 50, 65), ("65-79", 65, 80), ("80-100", 80, 101))
AGE_BANDS = (("0-3 days", 0, 4), ("4-7 days", 4, 8), ("8-14 days", 8, 15), ("15-30 days", 15, 31),
             ("31+ days", 31, 10**9))
BREAKDOWNS = (("channel", "How you applied"), ("system", "Application system"), ("level", "Level in the title"),
              ("domain", "Kind of work"), ("fit_band", "Fit score"),
              ("ats_band", "Keyword coverage of the resume sent"), ("resume_band", "Resume score"),
              ("age_band", "Posting age when you applied"),
              ("cover", "Cover letter sent"), ("closed", "Posting taken down"),
              ("said_no", "Screening questions answered No"), ("pay", "Pay posted against your target"))
BANDED = {"fit_band": SCORE_BANDS, "ats_band": SCORE_BANDS, "resume_band": SCORE_BANDS, "age_band": AGE_BANDS}
MEASURES = (("ats", "Keyword coverage", "%"), ("fit", "Fit score", ""), ("resume_score", "Resume score", ""),
            ("posting_age", "Posting age when applied", " days"))
SIDES = ("reached", "unseen", "open", "other")
ROW_KEYS = ("key", "company", "title", "status", "applied", "rejected", "rejected_basis", "batch", "days", "channel",
            "system", "level", "domain", "pay", "cover", "closed", "said_no", "said_no_to", "month", "fit",
            "resume_score", "resume_score_by", "posting_age", "interview", "side", "step", "path", *BANDED)


def rows(cfg: Config, store: Store, today: date | None = None, skip: tuple[str, ...] = (),
         facts: dict[str, dict] | None = None, check: bool = False) -> list[dict]:
    """Every application's row (rejections.application), with its keyword check from the cache beside the store and
    `batch`, `side` and `step` (see mark). check: work out the keyword checks the cache lacks (on this computer; a few
    seconds for a hundred) and keep them."""
    cache = rejections.AtsCache(store)
    out = rejections.applications(cfg, store, facts or {}, cfg.pay.years, today or date.today(), skip, None,
                                  check_ats=check, ats_cache=cache)
    try:
        cache.save()
    except OSError:
        pass  # read-only folder: the checks still count this time
    return mark(out)


def checkable(rows_: list[dict]) -> int:
    """Applications whose resume and posting text are kept but whose keyword check isn't worked out yet."""
    return sum(r["ats"]["why"] == rejections.NOT_CHECKED for r in rows_)


def step(r: dict) -> int:
    """How far an application got, as an index into FUNNEL."""
    went = set(r["went_through"])
    if "offer" in went or r["stage"] == "offer_call":
        return 4
    if r["stage"] in FINALS:
        return 3
    if r["stage"] in INTERVIEWS or "interviewing" in went:
        return 2
    return 1 if r["reached"] else 0


def side(r: dict) -> str:
    """reached (a person looked), unseen (rejected with no screen), open (no answer yet) or other (withdrawn,
    closed)."""
    return "reached" if r["reached"] else "unseen" if in_group(r, UNSEEN) else "open" if in_group(r, WAITING) \
        else "other"


def batch_days(rows_: list[dict]) -> dict[str, int]:
    """{day: rejections marked that day} for the days with BATCH or more marked (not read from a mail)."""
    marked = Counter(r["rejected"] for r in rows_ if r["rejected_basis"] == "marked" and r["rejected"])
    return {day: n for day, n in sorted(marked.items()) if n >= BATCH}


def mark(rows_: list[dict]) -> list[dict]:
    """Each row with batch (its rejection was marked in a catch-up), side and step."""
    days = batch_days(rows_)
    for r in rows_:
        r["batch"] = r["rejected_basis"] == "marked" and r["rejected"] in days
        r["side"], r["step"] = side(r), step(r)
        r["path"] = insightsflow.path(r)
    return rows_


def timed(rows_: list[dict]) -> list[dict]:
    """The rejections with no screen whose days can be read as time to an answer: not a catch-up, not before
    applying."""
    return [r for r in rows_ if r["side"] == "unseen" and r["days"] is not None and r["days"] >= 0 and not r["batch"]]


def band(v: float | None, bands: tuple) -> str:
    return NOT_KNOWN if v is None else next((label for label, low, high in bands if low <= v < high), NOT_KNOWN)


def banded(rows_: list[dict], scorer: str) -> list[dict]:
    """The rows with a band for each number (a resume score only from `scorer`)."""
    measure = {"fit_band": "fit", "ats_band": "ats", "resume_band": "resume_score", "age_band": "posting_age"}
    return [{**r, **{b: band(value(r, measure[b], scorer), BANDED[b]) for b in BANDED}} for r in rows_]


def in_range(rows_: list[dict], start: str = "", end: str = "") -> list[dict]:
    """The applications applied from `start` to `end` (days, either may be ""); with neither, all of them."""
    if not start and not end:
        return rows_
    return [r for r in rows_
            if r["applied"] and (not start or r["applied"] >= start) and (not end or r["applied"] <= end)]


def holm(ps: list[float]) -> list[float]:
    """Holm-adjusted chances, in the order given: a test counts as a finding when its adjusted chance is under ALPHA,
    which keeps the chance of any false finding among all of them under ALPHA."""
    order = sorted(range(len(ps)), key=ps.__getitem__)
    out, worst = [1.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        worst = max(worst, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = round(worst, 3)
    return out


def scorer_of(rows_: list[dict], asked: str = "") -> tuple[str, dict[str, int]]:
    """(the scorer whose resume scores are compared, {scorer: scores kept}): the one asked for when it scored any,
    else the one that scored the most. Scores by different scorers are never mixed."""
    made = Counter(r["resume_score_by"] or "unknown" for r in rows_ if r["resume_score"] is not None)
    if asked in made:
        return asked, dict(made)
    return (min(made, key=lambda k: (-made[k], k)) if made else ""), dict(made)


def _pct(a: int, b: int) -> int | None:
    return round(100 * a / b) if b else None


def tiles(rows_: list[dict]) -> dict:
    decided = sum(r["side"] in ("reached", "unseen") for r in rows_)
    reached_ = sum(r["side"] == "reached" for r in rows_)
    days = [r["days"] for r in timed(rows_)]
    return {"applications": len(rows_), "heard_back": sum(r["reached"] or r["status"] == "rejected" for r in rows_),
            "reached": reached_, "reached_rate": _pct(reached_, decided), "decided": decided,
            "unseen": sum(r["side"] == "unseen" for r in rows_), "open": sum(r["side"] == "open" for r in rows_),
            "other": sum(r["side"] == "other" for r in rows_),
            "median_days": median(days) if days else None, "timed": len(days), "within_day": sum(d <= 1 for d in days),
            "batch": sum(r["batch"] and r["side"] == "unseen" for r in rows_)}


def funnel(rows_: list[dict]) -> list[dict]:
    out, before = [], len(rows_)
    for i, (key, label) in enumerate(FUNNEL):
        n = sum(r["step"] >= i for r in rows_)
        out.append({"id": key, "label": label, "n": n, "of_previous": _pct(n, before) if i else None,
                    "of_applied": _pct(n, len(rows_))})
        before = n
    return out


def _monday(day: str) -> date:
    d = date.fromisoformat(day)
    return d - timedelta(days=d.weekday())


def weeks(rows_: list[dict]) -> list[dict]:
    """Applications per week (from Monday), every week from the first to the last, empty ones too."""
    count = Counter(_monday(r["applied"]) for r in rows_ if r["applied"])
    if not count:
        return []
    out, at, last = [], min(count), max(count)
    while at <= last:
        out.append({"week": at.isoformat(), "n": count.get(at, 0)})
        at += timedelta(days=7)
    return out


def months(rows_: list[dict]) -> list[dict]:
    out = []
    for m in sorted({r["month"] for r in rows_ if r["applied"]}):
        mine = [r for r in rows_ if r["month"] == m]
        got = Counter(r["side"] for r in mine)
        decided = got["reached"] + got["unseen"]
        days = [r["days"] for r in timed(mine)]
        out.append({"month": m, "n": len(mine), **{s: got[s] for s in SIDES}, "decided": decided,
                    "rate": _pct(got["reached"], decided), "young": got["open"] / len(mine) > YOUNG,
                    "median_days": median(days) if days else None, "timed": len(days)})
    return out


def measures(rows_: list[dict], scorer: str) -> list[dict]:
    """Each number side by side: per side its values (with the key, for a dot to open), spread and how many lack
    it; `p` the chance of a gap in means this large between reached and unseen if they didn't differ (permutation
    test), None when either side has under MIN_DECIDED."""
    out = []
    for m, title, unit in MEASURES:
        points = {s: [[v, r["key"]] for r in rows_ if r["side"] == s and (v := value(r, m, scorer)) is not None]
                  for s in ("reached", "unseen", "open")}
        lacking = {s: sum(r["side"] == s for r in rows_) - len(points[s]) for s in points}
        a, b = [v for v, _ in points["reached"]], [v for v, _ in points["unseen"]]
        p = permutation_p(a, b) if min(len(a), len(b)) >= MIN_DECIDED else None
        out.append({"id": m, "label": title, "unit": unit, "points": points, "lacking": lacking, "p": p,
                    "spread": {s: spread([v for v, _ in pts]) for s, pts in points.items()},
                    "scorer": scorer if m == "resume_score" else ""})
    return out


def breakdown(rows_: list[dict], field: str) -> list[dict]:
    """One kind's values (most applications first; bands in their order; values that say a fact is missing last):
    {value, n, reached, unseen, open, other, decided, rate, p, missing}. p: Fisher's exact test of the value's share
    that reached a person against the other known values' together; None for a missing value or too few decided."""
    known = [r for r in rows_ if str(r[field]) not in MISSING]
    tested = kind_table(known, field)
    out = []
    for v, got in kind_table(rows_, field).items():
        entry = {**got, "p": tested[v]["p"]} if v in tested else {**got, "p": None}
        out.append({"value": v, **entry, "decided": entry["reached"] + entry["unseen"], "missing": v in MISSING})
    if field in BANDED:
        order = [label for label, _, _ in BANDED[field]]
        out.sort(key=lambda e: order.index(e["value"]) if e["value"] in order else len(order))
    else:
        out.sort(key=lambda e: (e["missing"], -e["n"]))
    return out


def tests(breakdowns: dict[str, list[dict]], measured: list[dict]) -> list[dict]:
    """Every comparison made, once each (the two values of a yes/no kind are one test), with its Holm-adjusted
    chance and whether it holds: [{kind ("value" or "measure"), field, value?, p, adjusted, holds}]."""
    out = []
    for field, values in breakdowns.items():
        withp = [e for e in values if e["p"] is not None]
        if len([e for e in values if not e["missing"]]) == 2:
            withp = sorted(withp, key=lambda e: e["n"])[:1]  # said of the smaller side ("taken down: yes")
        out += [{"kind": "value", "field": field, "value": e["value"], "p": e["p"]} for e in withp]
    out += [{"kind": "measure", "field": m["id"], "p": m["p"]} for m in measured if m["p"] is not None]
    for t, adjusted in zip(out, holm([t["p"] for t in out]), strict=True):
        t["adjusted"], t["holds"] = adjusted, adjusted < ALPHA
    return sorted(out, key=lambda t: t["p"])


def _rest(values: list[dict], e: dict) -> tuple[int, int]:
    known = [x for x in values if not x["missing"]]
    return sum(x["reached"] for x in known) - e["reached"], sum(x["decided"] for x in known) - e["decided"]


def _num(v: float, unit: str) -> str:
    return f"{v:g}{unit}"


def suggest(t: dict, measured: list[dict], breakdowns: dict[str, list[dict]], done: list[dict],
            month_rows: list[dict]) -> list[dict]:
    """A few plain lines from fixed rules, the strongest first: {kind, text, detail?, field?, value?}. kind:
    "finding" (holds after allowing for every comparison made), "lean" (worth watching, could be chance), "none"
    (nothing stands out), "fact", "young" (a month still open) or "few" (too few to compare)."""
    titles, out = dict(BREAKDOWNS), []
    by_measure = {m["id"]: m for m in measured}
    n_tests = len(done)
    if not t["applications"]:
        return [{"kind": "few", "text": "Nothing to read yet: insights start with your first application."}]
    if t["decided"]:
        out.append({"kind": "fact", "text": f"{t['reached']} of {t['decided']} decided applications reached a person "
                    f"({t['reached_rate']}%)"
                    + (f"; {t['open']} are still waiting for an answer." if t["open"] else ".")})
    else:
        out.append({"kind": "few", "text": "No answers yet: once applications are rejected or reach a person, this "
                    "compares them."})
    if t["decided"] < 2 * MIN_DECIDED:
        out.append({"kind": "few", "text": f"Too few decided applications to compare groups yet ({t['decided']} so "
                    f"far): a group needs {MIN_DECIDED} decided, and so do the rest."})

    def line(test: dict) -> dict:
        detail = (f"Chance of a split at least this lopsided if it made no difference: {test['p']}; allowing for "
                  f"the {n_tests} comparisons made: {test['adjusted']}.")
        if test["kind"] == "value":
            values = breakdowns[test["field"]]
            e = next(x for x in values if x["value"] == test["value"])
            got, of = _rest(values, e)
            more = (e["reached"] / e["decided"]) > (got / of if of else 0)
            text = (f"{titles[test['field']]}, {test['value']}: reached a person {'more' if more else 'less'} often, "
                    f"{e['reached']} of {e['decided']} decided, against {got} of {of} for the rest.")
            return {"text": text, "detail": detail, "field": test["field"], "value": test["value"]}
        m = by_measure[test["field"]]
        a, b = m["spread"]["reached"], m["spread"]["unseen"]
        higher = "higher" if a["median"] > b["median"] else "lower"
        text = (f"{m['label']}: the ones that reached a person had a {higher} median, "
                f"{_num(a['median'], m['unit'])} ({a['n']}) against {_num(b['median'], m['unit'])} for "
                f"those rejected unseen ({b['n']}).")
        return {"text": text, "detail": detail, "field": test["field"]}

    holding = [x for x in done if x["holds"]]
    out += [{"kind": "finding", **line(x)} for x in holding]
    if n_tests and not holding:
        out.append({"kind": "none", "text": f"Nothing stands out beyond chance: {n_tests} comparison"
                    f"{'s were' if n_tests != 1 else ' was'} made, and none differs by more than chance would "
                    "explain.", "detail": f"Each was tested on its own and then allowed for the {n_tests} made "
                    "(Holm's method)."})
    for x in [x for x in done if x["p"] < ALPHA and not x["holds"]][:3]:
        lean = line(x)
        lean["text"] = "Worth watching, not proven: " + lean["text"][0].lower() + lean["text"][1:] + \
            (f" With {n_tests} comparisons, about {max(1, round(n_tests * ALPHA))} would look this lopsided by "
             "chance alone.")
        out.append({"kind": "lean", **lean})
    flat = [m["label"].lower() for m in measured if m["p"] is not None and m["p"] >= ALPHA]
    if flat:
        out.append({"kind": "fact", "text": "No clear difference between the ones that reached a person and the ones "
                    "rejected unseen in " + _and(flat) + "."})
    if t["timed"] >= 3:
        out.append({"kind": "fact", "text": f"Rejections with no screen came a median {t['median_days']:g} days after "
                    f"applying ({t['timed']} timed); {t['within_day']} within a day."
                    + (f" {t['batch']} marked in catch-ups are left out." if t["batch"] else "")})
    young = [m for m in month_rows[-2:] if m["young"] and m["n"] >= 3]
    if young:
        names = _and([_month_name(m["month"]) for m in young])
        out.append({"kind": "young", "text": f"{names} {'is' if len(young) == 1 else 'are'} still mostly open: "
                    "the rate will change as answers come in."})
    return out


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _month_name(month: str) -> str:
    return date.fromisoformat(month + "-01").strftime("%B %Y")


def coverage(rows_: list[dict], scorer: str) -> list[dict]:
    """How many applications each number rests on: {id, label, have, of, why: {reason: count}}; the resume score
    counts only `scorer`'s."""
    out = []
    for m, title, _ in MEASURES:
        why = Counter(w for r in rows_ if (w := rejections.why_missing(r, m, scorer)))
        out.append({"id": m, "label": title, "have": len(rows_) - sum(why.values()), "of": len(rows_),
                    "why": dict(why.most_common())})
    return out


def compact(r: dict) -> dict:
    """What the page needs of a row to list it: no posting text, form answers or file contents."""
    return {**{k: r.get(k) for k in ROW_KEYS}, "ats": r["ats"]["score"], "ats_keywords": r["ats"]["keywords"]}


def view(all_rows: list[dict], today: date | None = None, start: str = "", end: str = "", scorer: str = "") -> dict:
    """The Insights tab's data for the applications applied from `start` to `end` (see the module's docstring)."""
    today = today or date.today()
    chosen, scorers = scorer_of(all_rows, scorer)
    picked = banded(in_range(all_rows, start, end), chosen)
    t = tiles(picked)
    measured = measures(picked, chosen)
    kinds = {field: breakdown(picked, field) for field, _ in BREAKDOWNS}
    done = tests(kinds, measured)
    month_rows = months(picked)
    timing = rejections._timing(timed(picked))
    lines = suggest(t, measured, kinds, done, month_rows)
    applied = sorted(r["applied"] for r in all_rows if r["applied"])
    return {"today": today.isoformat(), "range": {"from": start, "to": end, "first": applied[0] if applied else "",
                                                  "last": applied[-1] if applied else ""},
            "all": len(all_rows), "tiles": t, "funnel": funnel(picked), "flow": insightsflow.flow(picked),
            "weeks": weeks(picked), "months": month_rows,
            "timing": {"buckets": [{"label": label, "low": low, "high": high, "n": timing["buckets"][label]}
                                   for label, low, high in rejections.DAY_BUCKETS],
                       "n": timing["n"], "batch_days": batch_days(all_rows), "batch_min": BATCH,
                       "before_applied": sum(r["days"] is not None and r["days"] < 0 for r in picked)},
            "measures": measured,
            "breakdowns": [{"id": f, "label": label, "values": kinds[f]} for f, label in BREAKDOWNS],
            "tests": done, "suggestions": lines, "coverage": coverage(picked, chosen),
            "checkable": checkable(picked), "scorer": chosen, "scorers": scorers, "min_decided": MIN_DECIDED,
            "race": race(picked),
            "rows": [compact(r) for r in picked]}


def render(v: dict) -> str:
    """The view as text, for `jobwatch insights`."""
    t = v["tiles"]
    span = f" applied {v['range']['from'] or v['range']['first']} to {v['range']['to'] or v['range']['last']}" \
        if v["range"]["from"] or v["range"]["to"] else ""
    days = "-" if t["median_days"] is None else f"{t['median_days']:g}"
    out = [f"Insights as of {v['today']}{span}", "",
           f"{t['applications']} applications sent, {t['heard_back']} heard back, {t['reached']} reached a person "
           f"({t['reached_rate'] if t['reached_rate'] is not None else '-'}% of {t['decided']} decided), "
           f"{t['unseen']} rejected unseen, {t['open']} still open; median {days} days to a rejection with no screen "
           f"({t['timed']} timed" + (f", {t['batch']} marked in catch-ups left out)" if t["batch"] else ")"), "",
           "Funnel: " + ", ".join(f"{s['label'].lower()} {s['n']}" + (f" ({s['of_previous']}%)" if s["of_previous"]
                                                                       is not None else "") for s in v["funnel"]), "",
           "By month applied (reached a person of decided; * still mostly open):"]
    out += [f"  {m['month']}  applied {m['n']:<4} reached {m['reached']:<3} rejected unseen {m['unseen']:<3} "
            f"open {m['open']:<3} rate {'-' if m['rate'] is None else str(m['rate']) + '%'}{' *' if m['young'] else ''}"
            for m in v["months"]]
    out += ["", "Side by side (median, how many have it): reached a person | rejected unseen | still open"]
    for m in v["measures"]:
        cells = [f"{_num(s['median'], m['unit'])} ({s['n']})" if s["n"] else "- (0)" for s in
                 (m["spread"][k] for k in ("reached", "unseen", "open"))]
        out.append(f"  {m['label']:<26} " + " | ".join(cells) + (f"  [{m['scorer']}]" if m["scorer"] else ""))
    out += ["", "What this suggests:"] + [f"  - {s['text']}" for s in v["suggestions"]]
    out += ["", "What each number rests on:"]
    for c in v["coverage"]:
        why = ", ".join(f"{k} {n}" for k, n in c["why"].items())
        out.append(f"  {c['label']}: {c['have']} of {c['of']}" + (f" (without: {why})" if why else ""))
    if v["scorers"]:
        out.append("  Resume scores by scorer: " + ", ".join(f"{k} {n}" for k, n in v["scorers"].items())
                   + f"; only {v['scorer']}'s are compared")
    if v["checkable"]:
        out.append(f"  {v['checkable']} keyword checks can be worked out now: `jobwatch insights --check`")
    if v["timing"]["batch_days"]:
        out.append("  Catch-up days (left out of timing): " + ", ".join(f"{d} ({n})" for d, n in
                                                                       v["timing"]["batch_days"].items()))
    return "\n".join(out)
