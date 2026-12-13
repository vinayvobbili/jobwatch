"""The Comps tab: your live opportunities side by side, to compare them. Each one's stage, dates, posted pay,
place, fit score and the people you know there come from what's already tracked; what a recruiter told you about
pay (base, bonus, equity, sign-on, what you asked for, what they offered, a note) is kept per job with
`jobwatch comp`, the `set_comp` tool or the page. The page, `jobwatch comps` and the `get_comps` tool all read
it here.

How far along an application is never changes how jobs compare: the order and the suggestion rank on what the job
is worth if offered (career value, pay, fit, company health). Stage and dates are shown on their own, as an input
for odds and timing: the person's own likelihood (low, medium or high, set by hand, never computed) and a notice
when two live processes decide more than TIMING_GAP_DAYS apart (see decision_gap).

A company's health (public or private, funding, layoffs, rating, a risk note) is kept per company the same way:
`jobwatch health`, the `set_company_health` tool or the page; so is what kind of company it is (tech, consulting or
enterprise), and per job its role (building the product, customer-facing, internal tools) and a career note, which
the career part of the suggestion reads. Nothing is looked up from the web: the values come
from the person, or from Claude, who read them somewhere, with the links and the day they were true. The
suggestion at the top ranks the opportunities by plain rules (see WEIGHTS, which the watchlist's comps.weights
can change; the career part follows the watchlist's goals, when it has them); there is no model behind it."""

from __future__ import annotations

import re
import shlex
from datetime import date

from . import estimate, lca, origin, paysources, payyear, timeline
from .basepay import base_words
from .config import COMP_WEIGHTS, Config, Goals
from .contacts import company_key
from .filters import STAFFING_VIA, STAFFING_WHY, staffing_warning
from .report import follow_kind
from .score import resume_id
from .store import COMP_FIELDS, ENDED, STAGES, Store
from .text import pay_label
from .watch import _fits, load_contacts

LIVE = ("screening", "interviewing", "offer")  # the stages compared unless asked for more
MOST_CONTACTS = 3
MOST_GAPS = 3
STALE_DAYS = 90  # health older than this is marked stale
TIMING_GAP_DAYS = 14  # live processes deciding further apart than this get a notice
# What the suggestion weighs, as a share of its score, unless the watchlist's comps.weights say otherwise: career
# value, pay against your target, the fit score, and the company's health. Each part is 0-100 (see the _career,
# _pay, _fit and _health rules). How far along the process is isn't one: it says nothing of what the job is worth.
WEIGHTS = COMP_WEIGHTS
NEXT_FROM = {"round": "its next scheduled round", "next step": "its follow-up day"}  # where a next_date came from
KIND_BASE = {"tech": 80, "consulting": 55, "enterprise": 40}  # the career part by the kind of company
KIND_WORDS = {"tech": "tech company", "consulting": "consulting", "enterprise": "enterprise"}
ROLE_ADJUST = {"product": 15, "customer": 5, "internal": -5}  # added to it by what the job builds
GOAL_KIND_SCORES = (90, 65, 40)  # the career part by the kind of company, from your goals: best choice first
GOAL_ROLE_SCORES = (10, 0, -10)  # added to it by what the job builds, best choice first
ROLE_WORDS = {"product": "builds product", "customer": "customer-facing", "internal": "internal tools"}
GOAL_STAGE_SCORES = (10, 0, -10)  # added by the company's stage (from its health), best choice first; goals only
STAGE_WORDS = {"startup": "startup", "growth": "growth stage", "public": "public company"}
_EARLY = re.compile(r"\b(?:pre-?seed|seed|angel|series\s*[ab])\b", re.I)
_LATER = re.compile(r"\b(?:series\s*[c-z]|late[- ]stage|pre-?ipo)\b", re.I)
THIN = 20_000_000  # a private company that raised less than this in all counts as thinly funded
NEUTRAL = 50  # the default of a part with no real value to be found (always said): neither for nor against
MOSTLY_ASSUMED = 3  # this many parts scored by the default and the card says its score is mostly assumed
# the inputs of a part with nothing to go on
UNKNOWN = ("no pay known", "not scored", "no company health kept", "no kind or role kept")
_NONE = re.compile(r"\s*(none|no|nil|n/a|0)\b", re.I)

# A K or M counts only right after the number ("165K", "1.2M"), never a word that starts with one ("12 months")
_N = r"\$?(\d[\d,]*(?:\.\d+)?)(?:([kKmM])(?![A-Za-z]))?"
_RANGE = re.compile(rf"(?<![\w.]){_N}\s*(?:-|\u2013|\u2014|to)\s*{_N}(?![\d%])")
_ONE = re.compile(rf"(?<![\w.]){_N}(?![\d%])(?!\s*%)")
_SCALE = {"": 1, "k": 1000, "m": 1_000_000}
_H = r"\$?(\d+(?:\.\d+)?)"
_HOURLY = re.compile(rf"(?<![\w.]){_H}(?:\s*(?:-|–|—|to)\s*{_H})?\s*(?:/|per\s+|an?\s+)\s*(?:hours?|hrs?|h)\b",
                     re.I)
HOURS = 2080  # a year of full-time hours, to set an hourly rate against a salary


def hourly(text: str | None) -> tuple[float, float] | None:
    """The hourly rate or range a person wrote, as (low, high) dollars an hour: "$90/hr", "90 per hour", "$85-95/h"."""
    m = _HOURLY.search(text or "")
    if not m:
        return None
    low, high = sorted((float(m.group(1)), float(m.group(2) or m.group(1))))
    return (low, high) if low > 0 else None


def _scaled(number: str, k: str) -> float:
    """A written figure in dollars. A K lent by the other end of a range doesn't count on a whole figure."""
    value = float(number.replace(",", ""))
    return value if k == "k" and value >= 10_000 else value * _SCALE[k]


def base_amount(text: str | None) -> tuple[int, int] | None:
    """amount() of what can be a base: never a sign-on, bonus, equity or make-whole figure (basepay.py)."""
    return amount(base_words(text))


def amount(text: str | None) -> tuple[int, int] | None:
    """The yearly amount or range a person wrote, as (low, high) dollars: "140-165K", "$150K - $196K", "165,000",
    "180K most likely their max". A K or M on one end of a range applies to both ("140-165K"). Percentages and
    anything under $1,000 aren't pay (None). An hourly rate ("$90/hr") is set at HOURS a year."""
    text = text or ""
    if rate := hourly(text):
        return round(rate[0] * HOURS), round(rate[1] * HOURS)
    for m in _RANGE.finditer(text):
        (low, lk), (high, hk) = (m.group(1), m.group(2)), (m.group(3), m.group(4))
        lk, hk = (lk or hk or "").lower(), (hk or lk or "").lower()
        low, high = sorted(_scaled(n, k) for n, k in ((low, lk), (high, hk)))
        if low >= 1000:
            return round(low), round(high)
    for m in _ONE.finditer(text):
        value = round(float(m.group(1).replace(",", "")) * _SCALE[(m.group(2) or "").lower()])
        if value >= 1000:
            return value, value
    return None


def told_pay(pay: str, comp: dict | None) -> str:
    """The base a recruiter told, as a pay label ("$180K", "$165K–$195K"), when the job has no posted pay: "" when
    the posting lists one (a posted pay always wins and is never overwritten), or no base was kept or it holds no
    figure. The page shows it in the pay's place, marked as told, so it never reads as a posted range."""
    found = None if pay or not comp else base_amount(comp.get("base"))
    return pay_label(*found) if found else ""


def with_told(rows: list[dict], kept: dict[str, dict]) -> list[dict]:
    """`rows` (job dicts with a "key" and the posted "pay") with "told_pay" added to each: told_pay of the job's
    kept comp (`kept`: store.comps())."""
    for r in rows:
        r["told_pay"] = told_pay(r.get("pay") or "", kept.get(r["key"]))
    return rows


def with_card_pay(cfg, store: Store, rows: list[dict], jobs: dict) -> list[dict]:
    """`rows` (application or interview cards, with a "key" and the posted "pay") with what a card shows when the
    posting lists none: "told_pay" (with_told), else "est_pay" (estimate.py: a dict with its label and its basis), else
    neither, and the card says no pay is posted. `jobs` are the rows' jobs by key. Nothing is saved."""
    kept = store.comps()
    with_told(rows, kept)
    bare = [jobs[r["key"]] for r in rows if not r.get("pay") and not r["told_pay"]]
    guesses = estimate.for_jobs(cfg, store, bare, kept)
    for r in rows:
        r["est_pay"] = guesses.get(r["key"])
    return rows


def _best(rows: list[dict], value) -> list[str]:
    """The keys with the highest value, when at least two have one and they aren't all the same."""
    have = {r["key"]: v for r in rows if (v := value(r)) is not None}
    top = max(have.values(), default=None)
    return [k for k, v in have.items() if v == top] if len(have) > 1 and len(set(have.values())) > 1 else []


def company_of(store: Store, text: str) -> str:
    """The company a name or a job's key means: a job's company as written there, else the text itself."""
    try:
        return store.find(text)[0].display_company
    except KeyError:  # not a job (or several): it's the company's name
        return text.strip()


def _k(n: float) -> str:
    return f"${n / 1_000_000:.1f}M" if n >= 1_000_000 else f"${n / 1000:.0f}K"


def aged(health: dict | None, today: date | None = None) -> dict | None:
    """A company's health with how old it is: age_days since as_of (None when no day was given) and stale when that
    is over STALE_DAYS or unknown."""
    if not health:
        return None
    days = (((today or date.today()) - date.fromisoformat(health["as_of"])).days) if health.get("as_of") else None
    return {**health, "age_days": days, "stale": days is None or days > STALE_DAYS}


def _target(cfg: Config, total: bool = False) -> tuple[float, str] | None:
    """The pay target from the watchlist's pay: settings, as (middle, words); None when none is set. The base
    target (pay.target), or with `total` the total a year's (pay.target_total), which is only shown."""
    low, high = (cfg.pay.target_total, cfg.pay.target_total_max or cfg.pay.target_total) if total \
        else (cfg.pay.target, cfg.pay.target_max or cfg.pay.target)
    if not low:
        return None
    return (low + high) / 2, _k(low) + (f"-{_k(high)}" if high != low else "")


def _choice(prefs: tuple, value: str | None, scores: tuple, fixed: dict) -> tuple[int | None, str]:
    """(score, note) for a kind or role by the person's preferences: the first one listed scores scores[0], the
    next scores[1], and so on; one not listed ranks last; "any" scores the middle. With no preferences, or no
    value known, the fixed rule applies (no note). A value of None is not known: (None, "")."""
    if value is None:
        return None, ""
    if not prefs:
        return fixed.get(value), ""
    if prefs == ("any",):
        return scores[1], ""
    if value not in prefs:
        return scores[-1], "not on your list"
    n = prefs.index(value)
    return scores[n], f"your {('1st', '2nd', '3rd')[n]} choice"


def stage_of(health: dict | None) -> str | None:
    """startup, growth or public, from a company's health: public when it's listed, else from its stage ("Series
    B, $50M, 2025" is a startup, "Series D" growth stage); None when its health doesn't say."""
    h = health or {}
    if h.get("listing") == "public":
        return "public"
    stage = h.get("stage") or ""
    return "growth" if _LATER.search(stage) else "startup" if _EARLY.search(stage) else None


def _career(row: dict, goals: Goals | None = None) -> tuple[int, str, str]:
    """(part, input, phrase): what the job is worth to your career by plain rules. The kind of company starts it
    (tech 80, consulting 55, enterprise 40); the job's role adds to that (builds the product +15, customer-facing
    +5, internal tools -5); 0-100. A role with no kind known starts from NEUTRAL; neither known is NEUTRAL.
    With the watchlist's goals (a company_kinds, roles or stages preference), the steps follow your order instead:
    kinds score 90, 65, 40, roles add +10, 0, -10, and so does the company's stage (stage_of, only when its health
    says it), best first; the input says which choice of yours each is."""
    kind, role = (row["health"] or {}).get("kind"), row["comp"].get("role")
    kind = kind if kind in KIND_BASE else None
    role = role if role in ROLE_ADJUST else None
    g = goals if goals is not None and goals.scores else Goals()
    stage = stage_of(row["health"]) if g.stages else None  # no fixed rule: a stage counts only by your goals
    if kind is None and role is None and stage is None:
        return NEUTRAL, "no kind or role kept", "neither its kind of company nor its role is kept"
    base, kind_note = _choice(g.company_kinds, kind, GOAL_KIND_SCORES, KIND_BASE)
    adjust, role_note = _choice(g.roles, role, GOAL_ROLE_SCORES, ROLE_ADJUST)
    lift, stage_note = _choice(g.stages, stage, GOAL_STAGE_SCORES, {})
    part = max(0, min(100, (NEUTRAL if base is None else base) + (adjust or 0) + (lift or 0)))
    words = ", ".join(w + (f" ({n})" if n else "") for w, n in
                      ((KIND_WORDS.get(kind), kind_note), (ROLE_WORDS.get(role), role_note),
                       (STAGE_WORDS.get(stage), stage_note)) if w)
    return part, words, f"its career value is {part}/100 ({words})" + (", by your goals" if g.scores else "")


def _per_hour(rate: tuple[float, float]) -> str:
    return f"${rate[0]:g}" + (f"-{rate[1]:g}" if rate[1] != rate[0] else "") + "/hr"


def _figure(row: dict) -> tuple[float | None, str]:
    """(middle in dollars, kind) of the pay the pay part reads: the offer, else the base they gave ("base"), else
    the posted range's middle ("posted"). Always a base: the bonus, equity and sign-on never move it (the total a
    year is only shown beside it, see _total_clause)."""
    return next(((row[f"{k}_mid"], k) for k in ("offered", "base") if row[f"{k}_mid"]), (row["pay_mid"], "posted"))


def _said(row: dict, kind: str) -> str | None:
    """What was typed for the base the pay figure stands on (to see a contract rate), else None."""
    return (row.get("comp") or {}).get(kind) if kind != "posted" else None


def _top(rows: list[dict]) -> float:
    """The highest base told (not only posted), else the highest posted middle: what pay is set against when
    there is no target."""
    told = [f[0] for r in rows if (f := _figure(r))[1] != "posted" and f[0]]
    return max(told, default=0) or max((r["pay_mid"] or 0 for r in rows), default=0) or 1


def pay_marker(row: dict) -> dict | None:
    """The pay figure the pay part reads, for the page's gauge: {kind: offered, base or posted, figure: yearly
    dollars, rate: "$90/hr" for a contract rate (else None), w2: the rate is said to be W-2}; None with no pay
    known."""
    figure, kind = _figure(row)
    if not figure:
        return None
    said = _said(row, kind)
    rate = hourly(said)
    return {"kind": kind, "figure": round(figure), "rate": _per_hour(rate) if rate else None,
            "w2": bool(rate and re.search(r"\bw-?2\b", said, re.I))}


def _total_clause(row: dict, total_target: tuple[float, str] | None) -> str:
    """"total a year $185K (base + bonus + equity)", with how it sits against `pay.target_total` when one is set;
    "" when no bonus or equity could be valued. Shown beside the base the pay part scores, never scored."""
    year = row.get("pay_year")
    if not year or not year["adds"]:
        return ""
    total = year["total"]
    # the range itself, never its middle alone: "$170K" for $160K-$180K reads as a figure someone gave
    clause = f"{total['name']} {total['label']} ({' + '.join(total['includes'])})"
    if paper := year.get("with_paper"):
        clause += f", {paper['label']} with paper equity"
    if total_target:
        ratio = total["mid"] / total_target[0]
        gap = abs(ratio - 1)
        where = "about at" if gap < 0.03 else f"{gap:.0%} {'over' if ratio > 1 else 'under'}"
        clause += f"{', its middle,' if total['low'] != total['high'] else ''} is {where} your {total_target[1]} " \
                  "total target"
    return clause


def _middle_of(row: dict, kind: str) -> str:
    """" (the middle of $150K–$190K)" when the pay figure is a range's middle, else "": a middle said alone reads as
    a figure someone gave."""
    got = amount(row.get("pay") if kind == "posted" else (row.get("comp") or {}).get(kind))
    return f" (the middle of {payyear.span(*got)})" if got and got[0] != got[1] else ""


def _pay(row: dict, target: tuple[float, str] | None, top: float,
         total_target: tuple[float, str] | None = None) -> tuple[int, str, str]:
    """(part, input, phrase): the base known for the job (offered, else the base they gave, else as posted) against
    your base target; with no target, against the highest of these. The middle of a range, not the top: a
    nationwide band ("$94K-$316K") isn't what anyone is paid. At the target is 80, 10% over 100, 10% under 50, 30%
    under 0. A bonus or equity that could be valued adds a second clause with the total a year (and its place
    against `total_target`, `pay.target_total`); it is shown, never scored, and the sign-on is never in it."""
    figure, kind = _figure(row)
    if not figure:
        return NEUTRAL, "no pay known", "no pay is known yet"
    what = "base told" if kind == "base" else kind
    ratio = figure / target[0] if target else figure / top
    part = max(0, min(100, round(80 + (ratio - 1) * 300)))
    against = f"your {target[1]} base target" if target else "the best of these"
    gap = abs(ratio - 1)
    where = "about at" if gap < 0.03 else f"{gap:.0%} {'over' if ratio > 1 else 'under'}"
    total = _total_clause(row, total_target)
    said = _said(row, kind)
    if rate := hourly(said):
        per = _per_hour(rate)
        w2 = " as W-2" if re.search(r"\bw-?2\b", said, re.I) else ""
        yearly = f"{per}, about {_k(figure)} a year{w2}"
        return (part, f"{yearly} {what} vs {against}" + (f"; {total}" if total else ""),
                f"{what} pay {yearly} (at {HOURS} hours; a contract rate has no benefits or paid time off) "
                f"is {where} {against}" + (f", with {total}" if total else ""))
    middle = _middle_of(row, kind)
    return (part, f"{_k(figure)} {what}{middle} vs {against}" + (f"; {total}" if total else ""),
            f"{what} pay {_k(figure)}{middle} is {where} {against}" + (f", with {total}" if total else ""))


def _fit(row: dict) -> tuple[int, str, str]:
    fit = row["fit"]
    if not fit:
        return NEUTRAL, "not scored", "it isn't fit-scored yet"
    s = round(fit["score"])
    return s, f"fit {s}/100, must-haves {fit['met']}/{fit['total']}", f"fit is {s}/100"


def _health(row: dict) -> tuple[int, str, str]:
    """Start at 70 for a company we know a little of; public +10; a rating of 4.0+ +10, under 3.3 -10; recent
    layoffs -25; shrinking headcount -10, growing +10; a private company that raised under THIN -15; a risk note
    -10. Nothing known is NEUTRAL."""
    h = row["health"]
    if not h or not any(h.get(k) for k in ("listing", "stage", "raised", "layoffs", "rating", "risk", "headcount")):
        return NEUTRAL, "no company health kept", "nothing is kept on the company's health"
    part, notes, bad = 70, [], []
    if h["listing"] == "public":
        part += 10
        notes.append("public")
    if h["layoffs"] and not _NONE.match(h["layoffs"]):
        part -= 25
        bad.append("recent layoffs")
    if h["headcount"]:
        words = h["headcount"].lower()
        # a range of counts ("66-128") is no fall: only a signed number ("-5%") or a word says so
        if re.search(r"\b(shrink|declin|down|fall|cut)|(?<![\w.])-\d", words):
            part -= 10
            bad.append("shrinking headcount")
        elif re.search(r"\b(grow|up\b|rising|hiring)|(?<![\w.])\+\d", words):
            part += 10
            notes.append("growing headcount")
    if h["rating"] and (m := re.search(r"\d(?:\.\d+)?", h["rating"])):
        rating = float(m.group())
        if rating >= 4.0:
            part += 10
            notes.append(f"rated {rating:g}")
        elif rating < 3.3:
            part -= 10
            bad.append(f"rated {rating:g}")
    raised = amount(h["raised"])
    if h["listing"] != "public" and raised and raised[1] < THIN:
        part -= 15
        bad.append(f"thin funding ({_k(raised[1])} raised)")
    if h["risk"]:
        part -= 10
        bad.append("a risk noted")
    part = max(0, min(100, part))
    phrase = ("its health counts against it: " + ", ".join(bad)) if bad else \
        ("its health looks fine" + (f" ({', '.join(notes)})" if notes else ""))
    return part, ", ".join(notes + bad + (["stale"] if h["stale"] else [])) or "kept", phrase


def _shown(p: tuple) -> dict:
    """A part as the API sends it; known is False when it had nothing to go on (scored NEUTRAL, not a real 50)."""
    return {"score": p[0], "input": p[1], "known": p[1] not in UNKNOWN}


def part_text(k: str, p: dict) -> str:
    """'health 80 (public)', or 'health: not found, default 50 assumed (no company health kept)' when no real
    value could be found (the default is the last resort, and always said)."""
    if p.get("known", True):
        return f"{k} {p['score']} ({p['input']})"
    return f"{k}: not found, default {p['score']} assumed ({p['input']})"


def fill_steps(row: dict, assumed: list[str]) -> list[dict]:
    """What to run to find the real value of each part scored by its default: [{part, what, command}]. The career
    part needs the company's kind (health) and the job's role (comp); pay what a recruiter told you; fit a read
    posting; health what you know of the company."""
    key, company = shlex.quote(row["key"]), shlex.quote(row["company"])
    kind = f"jobwatch health {company} --kind tech|consulting|enterprise"
    role = f"jobwatch comp {key} --role product|customer|internal"
    steps = {
        "career": ("the company's kind and the job's role", f"{kind}; {role}"),
        "pay": ("the base or offer a recruiter gave (the posting lists none)", f"jobwatch comp {key} --base 165-195K"),
        "fit": ("a fit score: read the posting and score it", f"open {key} in the page: Details, Read posting"),
        "health": ("what you know of the company's health",
                   f"jobwatch health {company} --listing private --rating 4.1 --layoffs none"),
    }
    return [{"part": k, "what": steps[k][0], "command": steps[k][1]} for k in assumed]


def missing(v: dict) -> list[dict]:
    """[{key, company, title, status, steps}] for each compared job with a part scored by its default (the
    parts with no real value, and what to run to fill each, see fill_steps)."""
    return [{"key": r["key"], "company": r["company"], "title": r["title"], "status": r["status"], "steps": r["fill"]}
            for r in v["suggestion"]["ranking"] if r["assumed"]]


def missing_text(v: dict) -> str:
    """The same for the terminal."""
    rows = missing(v)
    if not v["suggestion"]["ranking"]:
        return "No jobs compared."
    if not rows:
        return "Every part of every compared job has a real value."
    out = []
    for r in rows:
        out.append(f"{r['company']}: {r['title']}  [{r['status']}]")
        for s in r["steps"]:
            out += [f"  {s['part']}: not found, default {NEUTRAL} assumed. Needs {s['what']}", f"    {s['command']}"]
    return "\n".join(out)


def suggest(cfg: Config, rows: list[dict]) -> dict:
    """{"weights", "target", "target_low", "target_high" (dollars, for the page's gauge), "ranking"}: the
    opportunities best first (each with its pay marker, see pay_marker), by the weighted sum of four parts (career
    value, pay against your target, fit, company health), each part 0-100 with the input it came from, and a
    sentence on why: the strongest reason for it, and the weakest if that is a worry. The weights are the
    watchlist's comps.weights (see WEIGHTS for the default). Only rules, no model: the same data gives the same
    ranking. The stage never enters it: a job moving to a later stage keeps its place (a tie keeps the order of
    `rows`)."""
    weights = cfg.comps.weights
    target, total_target = _target(cfg), _target(cfg, total=True)
    top = _top(rows)
    ranking = []
    for r in rows:
        parts = dict(zip(WEIGHTS, (_career(r, cfg.goals), _pay(r, target, top, total_target), _fit(r), _health(r)),
                         strict=True))
        total = round(sum(weights[k] * p[0] for k, p in parts.items()))
        known = {k: p for k, p in parts.items() if p[1] not in UNKNOWN}
        best = max(known, key=lambda k: parts[k][0] * weights[k], default=None)
        worst = min(parts, key=lambda k: parts[k][0])
        reason = (parts[best][2] if best else "little is known about it yet")
        reason = reason[0].upper() + reason[1:]
        if parts[worst][0] < 50 and worst != best:
            reason += f", but {parts[worst][2]}"
        assumed = [k for k in parts if k not in known]  # scored by the default: no real value was found
        ranking.append({"key": r["key"], "company": r["company"], "title": r["title"], "status": r["status"],
                        "url": r.get("url"), "total": total,
                        "reason": reason + ".", "pay": pay_marker(r), "assumed": assumed,
                        "mostly_assumed": len(assumed) >= MOSTLY_ASSUMED, "fill": fill_steps(r, assumed),
                        "parts": {k: _shown(p) for k, p in parts.items()}})
    ranking.sort(key=lambda x: -x["total"])
    return {"weights": weights, "target": target[1] if target else None,
            "target_low": cfg.pay.target or None, "target_high": (cfg.pay.target_max or cfg.pay.target) or None,
            "ranking": ranking}


def worth(cfg: Config, store: Store, jobs: list[tuple]) -> dict[str, dict]:
    """{job key: {"score", "parts"}}: how worth it each (job, fit) pair is, for Today's and the queue's "Worth it"
    order. The same rules as the Comps suggestion (career, pay, fit, company health; the comps.weights), from what
    is kept: the pay is the middle of the posted range (or the base a recruiter told you, if kept; see _figure),
    the career and health those of its company, and a part with no real value to be found takes the NEUTRAL
    default (listed in "assumed"). fit is the stored score as the lists carry it, or None.
    Health and comp details are read once for all of them, so thousands of jobs are cheap."""
    healths, kept, target = store.healths(), store.comps(), _target(cfg)
    total_target = _target(cfg, total=True)
    aged_by: dict[str, dict | None] = {}
    rows = []
    for job, fit in jobs:
        company = company_key(job.display_company)
        if company not in aged_by:
            aged_by[company] = aged(healths.get(company))
        comp = kept.get(job.key) or {}
        read = {k: base_amount(comp.get(k)) for k in ("base", "offered")}
        posted = [p for p in (job.salary_min, job.salary_max) if p]
        rows.append({"key": job.key, "status": "", "health": aged_by[company], "comp": comp, "pay": job.pay(),
                     "fit": {"score": fit["score"], "met": fit.get("must_haves_met"),
                             "total": fit.get("must_haves_total")} if fit else None,
                     "pay_year": payyear.breakdown(comp, (job.salary_min, job.salary_max),
                                                   (aged_by[company] or {}).get("listing")) if comp else None,
                     **{f"{k}_mid": (r[0] + r[1]) / 2 if r else None for k, r in read.items()},
                     "pay_mid": sum(posted) / len(posted) if posted else None})
    top = _top(rows)
    weights = cfg.comps.weights
    out = {}
    for r in rows:
        parts = {"career": _career(r, cfg.goals), "pay": _pay(r, target, top, total_target), "fit": _fit(r),
                 "health": _health(r)}
        score = sum(weights[k] * p[0] for k, p in parts.items())
        out[r["key"]] = {"score": round(score), "parts": {k: _shown(p) for k, p in parts.items()},
                         "assumed": [k for k, p in parts.items() if p[1] in UNKNOWN]}
    return out


def _company_row(name: str, healths: dict) -> dict:
    """A column for a company with no job to it: only its health (kept under any spelling of its name, shown under
    the way it was first written)."""
    name = (healths.get(company_key(name)) or {}).get("name") or name.strip()
    return {"key": f"company:{company_key(name)}", "kind": "company", "company": name, "title": "", "url": "",
            "status": "", "applied_at": None, "next_step": None, "follow_up": None, "next_date": None,
            "next_date_from": None, "pay": "", "pay_max": None,
            "places": [], "fit": None, "contacts": [], "comp": dict.fromkeys(COMP_FIELDS), "pay_year": None,
            "base_max": None,
            "asked_max": None, "offered_max": None, "pay_mid": None, "base_mid": None, "asked_mid": None,
            "offered_mid": None, "health": aged(healths.get(company_key(name)))}


def choices(store: Store) -> list[dict]:
    """What the page's picker offers to compare: {id, kind, label} for every job queued or applied to (id is its
    key), then every company with health kept that has none of those jobs (id is its name)."""
    jobs = [r for r in store.jobs(("queued", *(s for s in STAGES if s not in ENDED)), include_closed=True)]
    out = [{"id": j.key, "kind": "job", "label": f"{j.display_company}: {j.title} ({rec['status']})"}
           for j, rec in jobs]
    have = {company_key(j.display_company) for j, _ in jobs}
    return out + [{"id": h["name"], "kind": "company", "label": f"{h['name']} (company only)"}
                  for k, h in sorted(store.healths().items()) if k not in have]


def next_date(rec: dict, stored: list[dict], today: date) -> tuple[str | None, str | None]:
    """(day, where it came from) of the next decision point of a live application: its next scheduled round
    ("round"), else its follow-up day ("next step"), as long as it isn't past; (None, None) when it has neither,
    or has ended. The day is YYYY-MM-DD."""
    if rec["status"] in ENDED:
        return None, None
    nxt = timeline.build(rec, stored, today=today)["next"]
    if nxt and nxt.get("day"):
        return nxt["day"], "round"
    if rec.get("follow_up") and rec["follow_up"] >= today.isoformat():
        return rec["follow_up"], "next step"
    return None, None


def _md(day: str) -> str:
    return f"{int(day[5:7])}/{int(day[8:10])}"


def decision_gap(rows: list[dict], gap: int = TIMING_GAP_DAYS) -> dict | None:
    """When two live processes decide more than `gap` days apart: {gap_days, earliest, latest (each {key, company,
    date}), line}, the line being the notice in plain words; else None. Each company counts by its soonest date
    (rows with no date, ended ones and company-only columns are left out), and two companies are needed."""
    soonest: dict[str, dict] = {}
    for r in rows:
        if r["kind"] != "job" or r["status"] in ENDED or not r.get("next_date"):
            continue
        k = company_key(r["company"])
        if k not in soonest or r["next_date"] < soonest[k]["date"]:
            soonest[k] = {"key": r["key"], "company": r["company"], "date": r["next_date"]}
    if len(soonest) < 2:
        return None
    first, last = min(soonest.values(), key=lambda s: (s["date"], s["company"])), \
        max(soonest.values(), key=lambda s: (s["date"], s["company"]))
    days = (date.fromisoformat(last["date"]) - date.fromisoformat(first["date"])).days
    if days <= gap:
        return None
    return {"gap_days": days, "earliest": first, "latest": last,
            "line": f"{first['company']} decides about {_md(first['date'])}; {last['company']} about "
                    f"{_md(last['date'])}: {days} days apart. You may need to ask the later one to move faster, "
                    "or the earlier one for more time."}


def view(cfg: Config, store: Store, stages: tuple[str, ...] = LIVE, keys: list[str] | None = None,
         companies: list[str] | None = None) -> dict:
    """{"stages": [...], "opportunities": [...], "best": {...}}: the applications at these stages, or, when keys
    and/or companies are given, just those: the jobs named in keys (whatever their stage) in that order, then a
    column of only health for each company name, even one with no job. Without keys or companies the jobs are in
    the suggestion's order, best first, so a later stage never moves a job up or down. Each has key, kind (job or
    company), company, title, url, status,
    applied_at, next_step, follow_up, next_date (the day of its next scheduled round, else its follow-up day, from
    today on; None if neither) and next_date_from (round or next step), pay (as posted), pay_max, pay_estimate (for
    a job whose posting lists no pay:
    {estimate: true, low, mid, high, basis, label, detail}, a guess from what a recruiter told you, H-1B filings
    or Levels.fyi, never used in the suggestion; None otherwise), places, fit ({score, met, total, gaps, stale}
    or None), contacts, comp (what was kept: base, bonus, equity, signon, asked, offered, note) and base_max,
    asked_max, offered_max: the top of each range written, in dollars, when it can be read (and pay_mid, base_mid,
    asked_mid, offered_mid: each range's middle, which the suggestion weighs), pay_year (the pay by the year, see
    payyear.breakdown: base, bonus and equity per year, the one-time sign-on apart, total a year, first year, and
    what the suggestion's pay part reads), and health (the
    company's, with age_days and stale; None when none is kept). suggestion ranks them (see suggest). best says which
    opportunity (a list of keys: ties share) is highest in pay, base, offered and fit, for the page to mark."""
    bad = [s for s in stages if s not in STAGES or s in ENDED]
    if bad:
        raise ValueError(f"can only compare open application stages ({', '.join(s for s in STAGES if s not in ENDED)})"
                         f", not {', '.join(bad)}")
    if keys or companies:
        found = [store.find(k) for k in keys or []]
    else:
        found = [r for r in store.jobs(stages, include_closed=True) if r[1]["status"] in stages]
        found.sort(key=lambda r: (r[1]["applied_at"] or "", r[0].key))  # the stage has no say; see the order below
    today = date.today()
    stored = store.rounds_for([j.key for j, _ in found])
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id) if cfg.resume and cfg.resume.is_file() else None
    fits = _fits(store, rid) if rid else {}
    known, kept, healths = load_contacts(cfg), store.comps(), store.healths()
    filings = lca.Index.open(lca.cache_path(cfg))
    rows = []
    for job, rec in found:
        fit, comp = fits.get(job.key), kept.get(job.key) or {}
        read = {k: base_amount(comp.get(k)) for k in ("base", "asked", "offered")}
        posted = [p for p in (job.salary_min, job.salary_max) if p]
        ranges = {**{f"{k}_max": r[1] if r else None for k, r in read.items()},
                  **{f"{k}_mid": (r[0] + r[1]) / 2 if r else None for k, r in read.items()},
                  "pay_mid": sum(posted) / len(posted) if posted else None}
        filed = lca.for_job(filings, job, cfg.filters_for(job).home_state, unposted_only=True)
        guess = estimate.for_job(cfg, store, job, comps=kept, filings=filed)
        day, source = next_date(rec, stored.get(job.key, []), today)
        health = aged(healths.get(company_key(job.display_company)))
        rows.append({
            "key": job.key, "kind": "job", "company": job.display_company, "title": job.title, "url": job.url,
            "posted_as": job.posted_as or None,  # the posting's title, when yours is shown
            **origin.fields(job, rec),
            "staffing": cfg.staffing(job),  # marked, via, guessed or None (filters.staffing_source)
            "agency": job.agency or None,  # the staffing firm a job whose client is named came through
            "status": rec["status"], "applied_at": rec["applied_at"], "next_step": rec["next_step"],
            "follow_up": rec["follow_up"], "next_date": day, "next_date_from": source,
            "follow": follow_kind(rec, day if source == "round" else None),
            "pay": job.pay(), "pay_max": job.salary_max or job.salary_min,
            "pay_estimate": guess.to_dict() if guess else None,
            "places": job.places, "lca_pay": lca.as_dict(filed),
            "fit": {"score": fit["score"], "met": fit["must_haves_met"], "total": fit["must_haves_total"],
                    "gaps": (fit.get("gaps") or [])[:MOST_GAPS], "stale": bool(fit.get("stale"))} if fit else None,
            "contacts": [{k: p.get(k) for k in ("name", "position", "why", "url", "thread")}
                         for p in (known.at(job.display_company, job.company) if known else [])[:MOST_CONTACTS]],
            "comp": {k: comp.get(k) for k in COMP_FIELDS},
            "pay_year": payyear.breakdown(comp, (job.salary_min, job.salary_max, job.pay()),
                                          (health or {}).get("listing")),
            # where a typed-in Glassdoor figure can be checked: a search link (see paysources.py)
            "glassdoor_url": (paysources.glassdoor_url(job.display_company, job.title)
                              if comp.get("glassdoor") else None),
            "health": health,
            **ranges})
    if filings:
        filings.close()
    suggestion = suggest(cfg, [r for r in rows if r["kind"] == "job"])
    if not (keys or companies):  # the order of the suggestion's ranking: value if offered, never the stage
        place = {r["key"]: n for n, r in enumerate(suggestion["ranking"])}
        rows.sort(key=lambda r: place[r["key"]])
    rows += [_company_row(name, healths) for name in companies or [] if company_key(name)]
    best = {"pay": _best(rows, lambda r: r["pay_max"]), "base": _best(rows, lambda r: r["base_max"]),
            "offered": _best(rows, lambda r: r["offered_max"]),
            "total": _best(rows, lambda r: r["pay_year"] and r["pay_year"]["total"] and r["pay_year"]["total"]["high"]),
            "fit": _best(rows, lambda r: r["fit"] and round(r["fit"]["score"]))}
    return {"stages": list(stages), "today": today.isoformat(), "opportunities": rows, "best": best,
            "choices": choices(store), "suggestion": suggestion, "timing": decision_gap(rows)}


# What no record keeps, so a comparison must say it is not recorded rather than work it out (get_comps says it once).
NOT_KEPT = ("jobwatch keeps no offer deadline, no history of a negotiation (only what was asked and what was offered, "
            "undated and in no order), no rounds beyond each process's rounds line, nobody's part in a hiring (the "
            "people in known_there are the person's own connections at the company), and no company facts beyond its "
            "health (no size, age, product or reputation): anything this result doesn't say is not recorded, and two "
            "companies compare on a fact only where both have it.")
# Where a yearly base came from, said beside it: a told range is not a posted one, and neither is an offer.
BASE_FROM = {"offered": " (the offer)", "base": " (the base they told the person, not the posted pay)",
             "posted": " (the posted pay stands in: nothing was told)"}
UNKNOWN_PART = "not recorded (unknown, not zero)"  # a pay part nobody typed
HEALTH_SAID = ("listing", "kind", "stage", "raised", "revenue", "headcount", "layoffs", "rating", "risk")
HEALTH_WORDS = {"listing": "public or private", "kind": "kind of company", "stage": "stage and last round",
                "raised": "total raised", "revenue": "revenue", "headcount": "headcount trend", "layoffs": "layoffs",
                "rating": "employee rating", "risk": "risk"}


def _pay_said(r: dict) -> dict | None:
    """pay_year as words a year: each part's figure or "not given", the one-time sign-on apart, the total a year
    and the first year. None when there is neither a posted pay nor anything a recruiter said."""
    y, c = r["pay_year"], r["comp"]
    if not y or (y["base"]["state"] != payyear.VALUED and not any(c.get(k) for k in ("bonus", "equity", "signon"))):
        return None

    def said(p: dict) -> str:
        if p["state"] == payyear.NOT_GIVEN:  # nothing typed: unknown, which "not given" reads as none to a model
            return UNKNOWN_PART
        return p["label"] + (f" ({p['reason']})" if p["state"] == payyear.NOT_VALUED and p.get("reason") else "")

    base, equity = y["base"], y["equity"]
    unknown = [n for n, k in (("bonus", "bonus"), ("equity", "equity"), ("sign-on", "signon"))
               if y[k]["state"] == payyear.NOT_GIVEN]
    paper = y.get("with_paper")
    out = {"base": said(base) + BASE_FROM.get(base.get("from"), ""),
           "bonus": said(y["bonus"]),
           "equity": said(equity) + (f" ({equity['detail']})" if equity["state"] == payyear.VALUED else "")
                     + (f"; paper: {payyear.PAPER_WHY}, so it is not in the cash a year" if paper else ""),
           "signon": said(y["signon"]) + (", once" if y["signon"]["state"] == payyear.VALUED else ""),
           # a private company's equity is paper: its yearly figure is the cash, compared as such
           "cash_a_year" if paper else "total_a_year":
               f"{y['total']['label']} ({y['total']['note']}"
               + (f"; {', '.join(unknown)} not recorded" if unknown else "")
               # an unknown bonus or equity is left out of the sum: a ceiling it is not
               + ("; so the whole total is not known, and may be higher" if
                  {"bonus", "equity"} & set(unknown) else "") + ")"
               if y["total"] else "unknown: no base recorded"}
    if paper:
        out["with_paper_equity"] = f"{paper['label']} ({paper['note']}; not cash: {payyear.PAPER_WHY})"
    if y.get("ask_listing"):
        out["equity"] += ("; not recorded whether the company is public or private, so this equity is counted in the "
                          "total as if it could be sold")
    if y["first_year"] and y["signon"]["state"] == payyear.VALUED:
        out["first_year"] = f"{y['first_year']['label']} ({y['first_year']['note']})"
    return out


def _negotiation(comp: dict) -> str:
    asked, offered = comp.get("asked"), comp.get("offered")
    if not (asked or offered):
        return "nothing recorded: no ask, offer or counter-offer"
    # in no order: "they offered X and the person asked Y" read as a counter-offer the person made
    got = " and ".join(x for x in (offered and f"an offer of {offered}", asked and f"the person's ask of {asked}") if x)
    return (f"kept: {got}, undated and in no order; nothing else is. When each was said, which came first (so whether "
            "an ask was a counter-offer), whether either side moved or replied, and whether the negotiation is still "
            "open are not recorded")


def _versus(r: dict, offer: dict) -> str | None:
    """How one opportunity's yearly pay stands against an offer's, worked out here so the answer needs no sums, with
    the paying side named first: "Initech pays from $20K less to $10K more a year than the Globex offer (total a year
    $160K–$190K against $180K)". None when either has no total."""
    def total(x: dict) -> dict | None:
        return x["pay_year"] and x["pay_year"]["total"]

    mine, theirs = total(r), total(offer)
    if not (mine and theirs):
        return None
    low, high = mine["low"] - theirs["low"], mine["high"] - theirs["high"]
    if mine["low"] != mine["high"] or theirs["low"] != theirs["high"]:  # a range: its ends against the other's
        low, high = mine["low"] - theirs["high"], mine["high"] - theirs["low"]

    def words(d: float) -> str:
        return "the same" if not d else f"{payyear.money(abs(d))} {'more' if d > 0 else 'less'}"

    gap = words(low) if low == high else f"from {words(low)} to {words(high)}"
    unknown = [*_gap_unknowns(r), *_gap_unknowns(offer)]
    partial = any("not recorded" in c for c in unknown)
    if partial:
        unknown[-1] += ", so the real gap is not known"
    # said first when a part is missing: a bare "pays $35K less" was quoted as "at least $35K below"
    cash = mine["name"] == "cash a year" or theirs["name"] == "cash a year"
    said = (f"{'On recorded pay alone, ' if partial else ''}{r['company']} pays {gap} a year than the "
            f"{offer['company']} offer ({'cash' if cash else 'total'} a year {mine['label']} against "
            f"{theirs['label']})")
    # paper equity is beside the cash, never in the gap
    papers = [f"at {x['company']} {p['label']} with paper equity ({payyear.PAPER_WHY}), not in this gap"
              for x in (r, offer) if (p := x["pay_year"].get("with_paper"))]
    return said + "".join(f"; {c}" for c in (*unknown, *papers, _signons(r, offer)) if c)


def _gap_unknowns(r: dict) -> list[str]:
    """Why a versus_offer gap may be off on one side: a base that is only the posted pay, a bonus or equity nobody
    typed (unknown, which a sum would otherwise count as nothing)."""
    y, out = r["pay_year"], []
    if y["base"].get("from") == "posted":
        out.append(f"at {r['company']} the base is the posted pay: no base was told")
    if gone := [k for k in ("bonus", "equity") if y[k]["state"] == payyear.NOT_GIVEN]:
        out.append(f"at {r['company']} {' and '.join(gone)} {'are' if len(gone) > 1 else 'is'} not recorded (unknown, "
                   "not zero)")
    return out


def _signons(r: dict, offer: dict) -> str | None:
    """The sign-on, which neither total holds, side by side when either has one: so an unknown one isn't read as
    none."""
    def one(x: dict) -> str:
        s = x["pay_year"]["signon"]
        if s["state"] == payyear.VALUED:
            return f"at {x['company']} {s['label']} once"
        if s["state"] == payyear.NOT_VALUED:
            return f"at {x['company']} {s['text']}, not valued"
        return f"at {x['company']} not recorded (unknown, not zero)"

    if not any(x["pay_year"]["signon"]["state"] == payyear.VALUED for x in (r, offer)):
        return None
    return f"the sign-on is in neither total: {one(offer)}, {one(r)}"


def _health_versus(r: dict, offer: dict) -> str | None:
    """One company's kept health facts set against the offer's company, fact by fact, so a comparison quotes only
    what both have: "Initech against Vandelay Industries (the offer): they differ on raised $180M against $25M; ...
    The same at both: headcount growing; ... Only Initech has revenue. Nothing about runway, burn, profit, size or
    growth beyond these is kept." None when it's the same company or neither has a fact."""
    mine, theirs = r["health"] or {}, offer["health"] or {}
    if r["company"] == offer["company"] or not any(mine.get(k) or theirs.get(k) for k in HEALTH_SAID):
        return None
    differ, same, only = [], [], {r["company"]: [], offer["company"]: []}
    for k in HEALTH_SAID:
        a, b = mine.get(k), theirs.get(k)
        if a and b:
            (same if a == b else differ).append(f"{k} {a}" if a == b else f"{k} {a} against {b}")
        elif a or b:
            only[r["company"] if a else offer["company"]].append(HEALTH_WORDS[k])
    # the ties apart from the differences, and no "on what both have" to echo: answers summed it up as "stronger on
    # every fact both have" over ties
    said = f"{r['company']} against {offer['company']} (the offer): " + (
        ". ".join(x for x in (differ and "they differ on " + "; ".join(differ),
                              same and ("The" if differ else "the") + " same at both: " + "; ".join(same)) if x)
        or "no fact kept for both")
    return said + "".join(f". Only {name} has {', '.join(ks)}" for name, ks in only.items() if ks) + (
        ". Nothing about size, runway, burn, profit, track record or growth beyond these is kept, and "
        + UNSAID_BY_STAGE)


# What answers read into a funding stage ("a smaller Series A", "less runway"): said where the stage is
UNSAID_BY_STAGE = "a funding stage or amount raised doesn't tell them"


def health_said(h: dict | None) -> dict | str:
    """A company's health (aged) as a model reads it: only what was kept, with not_recorded naming each fact that
    wasn't, or one sentence saying nothing is recorded about the company at all."""
    if not h or not any(h.get(k) for k in HEALTH_SAID):
        return "nothing recorded about this company: no funding, headcount, layoffs, rating or kind kept"
    out = {k: h[k] for k in (*HEALTH_SAID, "sources", "as_of") if h.get(k)}
    if h.get("stale"):
        out["stale"] = f"{h['age_days']} days old: research it again" if h.get("age_days") else "no date given"
    gaps = [HEALTH_WORDS[k] for k in HEALTH_SAID if not h.get(k)]
    if h.get("stage") or h.get("raised"):
        gaps.append(f"size, runway and track record: {UNSAID_BY_STAGE}")
    if gaps:
        out["not_recorded"] = gaps
    return out


def _missing(r: dict) -> list[str]:
    """What is not recorded for one opportunity, in plain words, so it is said as missing rather than filled in."""
    c, gone = r["comp"], []
    if r["status"] == "offer":
        gone.append("the offer's deadline")
    elif r["status"] in ("screening", "interviewing"):
        gone.append("when they will decide or make an offer")
    elif r["status"] == "applied":  # a quiet record is not a company that never answered
        gone.append("any reply from the company since applying (none recorded doesn't mean none came)")
    if not r["pay"] and not c.get("base") and not c.get("offered"):
        gone.append("any pay figure: none posted or told" + (" (pay_estimate is only a guess)"
                                                             if r.get("pay_estimate") else ""))
    gone += [name for name, k in (("bonus", "bonus"), ("equity", "equity"), ("sign-on", "signon")) if not c.get(k)]
    if not r["fit"]:
        gone.append("a fit score")
    if not c.get("role") and not c.get("career_note"):
        gone.append("what the role is for a career")
    if not c.get("likelihood"):
        gone.append("the person's likelihood of an offer (only they can set it)")
    if c.get("note"):
        gone.append("when the comp note was said")
    return gone


def for_tool(v: dict, rounds: dict[str, dict]) -> dict:
    """The comparison as get_comps gives it to a model: what each opportunity's records hold, in words that need no
    working out, and what they don't hold, said plainly (not_recorded). rounds is timeline.summaries for its jobs.
    The page's fields for drawing (choices, sort figures, the per-part numbers) are left out."""
    rows = []
    for r in v["opportunities"]:
        if r["kind"] == "company":
            rows.append({"company": r["company"], "kind": "company", "health": health_said(r["health"])})
            continue
        c = r["comp"]
        follow = r["next_date_from"] == "next step"
        row = {"key": r["key"], "company": r["company"], "title": r["title"], "status": r["status"],
               "applied_at": r["applied_at"], "next_step": r["next_step"] or "none recorded",
               "follow_up": r["follow_up"],
               "next_date": r["next_date"] and (
                   f"{r['next_date']}: " + ("the person's own follow-up reminder, not a deadline the company set"
                                           if follow else "their next scheduled round")),
               "rounds": timeline.in_words(rounds.get(r["key"])),
               "posted_pay": r["pay"] or "none posted", "pay_year": _pay_said(r),
               "comp": {k: x for k, x in c.items() if x},
               "negotiation": _negotiation(c),
               "fit": (f"{r['fit']['score']:.0f}/100, must-haves {r['fit']['met']}/{r['fit']['total']}"
                       + (f"; gaps: {'; '.join(r['fit']['gaps'])}" if r["fit"]["gaps"] else "")
                       + ("; stale: the resume changed since" if r["fit"]["stale"] else "")) if r["fit"]
               else "not scored",
               "likelihood": f"{c['likelihood']} (the person's own estimate)" if c.get("likelihood") else "not set",
               "health": health_said(r["health"]),
               "known_there": [p["name"] + (f" ({p['position']})" if p.get("position") else "")
                               + (f", {p['why']}" if p.get("why") else "") for p in r["contacts"]],
               "not_recorded": _missing(r)}
        for name in ("posted_as", "staffing", "agency", "lca_pay", "glassdoor_url"):
            if r.get(name):
                row[name] = r[name]
        if guess := r.get("pay_estimate"):
            row["pay_estimate"] = {k: guess[k] for k in ("estimate", "basis", "label", "detail")}
        rows.append(row)
    s = v["suggestion"]
    ranking = [{"key": x["key"], "company": x["company"], "total": x["total"], "reason": x["reason"],
                "parts": [part_text(k, p) for k, p in x["parts"].items()],
                **({"assumed": x["assumed"], "fill": [f["what"] for f in x["fill"]]} if x["assumed"] else {})}
               for x in s["ranking"]]
    jobs = [r for r in v["opportunities"] if r["kind"] == "job"]
    offers = [o for o in jobs if o["status"] == "offer"]
    versus = [line for offer in offers for r in jobs if r is not offer and (line := _versus(r, offer))]
    health_versus = list(dict.fromkeys(line for offer in offers for r in v["opportunities"]  # once per company
                                       if (line := _health_versus(r, offer))))
    return {"today": v["today"], "stages": v["stages"], "not_kept": NOT_KEPT, "opportunities": rows,
            **({"versus_offer": versus} if versus else {}),
            **({"health_versus_offer": health_versus} if health_versus else {}),
            "best": {k: keys for k, keys in v["best"].items() if keys},
            "suggestion": {"weights": {k: round(w, 2) for k, w in s["weights"].items()}, "target": s["target"],
                           "ranking": ranking},
            **({"timing": v["timing"]["line"]} if v["timing"] else {})}


def text(v: dict) -> str:
    """The same comparison for the terminal: one block per opportunity, in the suggestion's order, with * after the
    highest in a row. What is worth to you comes first; where each stands (stage, dates, your likelihood) is a
    section of its own after it, which the order never reads. The timing notice, when there is one, opens it."""
    rows, best = v["opportunities"], v["best"]
    if not rows:
        return f"Nothing to compare: no applications at {', '.join(v['stages'])} (--applied adds the applied ones)."

    def star(r: dict, name: str, value: str | None) -> str:
        return value + (" *" if value and r["key"] in best[name] else "") if value else ""

    blocks = []
    for r in rows:
        c, fit = r["comp"], r["fit"]
        after = ", after the round" if r.get("follow") == "after_round" else ""
        follow = f"(follow up {r['follow_up']}{after})" if r["follow_up"] and r.get("follow") != "hidden" else ""
        next_step = " ".join(x for x in (r["next_step"], follow) if x)
        fit_line = ""
        if fit:
            fit_line = f"{fit['score']:.0f}/100, must-haves {fit['met']}/{fit['total']}"
            fit_line += " *" if r["key"] in best["fit"] else ""
            fit_line += f"; gaps: {'; '.join(fit['gaps'])}" if fit["gaps"] else ""
        know = "; ".join(p["name"] + (f" ({p['position']})" if p["position"] else "") for p in r["contacts"])
        rest = [(f"via {r['agency']}" if r.get("staffing") == STAFFING_VIA and r.get("agency") else "staffing firm",
                 r.get("staffing") and staffing_warning(r["staffing"], r.get("agency") or "")
                 .removeprefix(f"via {r.get('agency')}: ") + f" ({STAFFING_WHY[r['staffing']]})"),
                ("place", "; ".join(r["places"])),
                ("posted pay", star(r, "pay", r["pay"])),
                ("est. pay", (r.get("pay_estimate") or {}).get("label")
                 and f"{r['pay_estimate']['label']} (an estimate: {r['pay_estimate']['detail']})"),
                ("H-1B filings", (r.get("lca_pay") or {}).get("line")),
                *pay_lines(r, star), ("asked", c["asked"]),
                ("offered", star(r, "offered", c["offered"])), ("fit", fit_line), ("know", know),
                ("note", c["note"]), ("role", ROLE_WORDS.get(c["role"])), ("career note", c["career_note"]),
                *health_lines(r["health"]), ("link", r["url"]), ("key", r["key"])]
        head = f"{r['company']}: {r['title']}" if r["kind"] == "job" else f"{r['company']} [company only]"
        if r.get("posted_as"):
            head += f" (posted as {r['posted_as']})"
        stands =[("stage", r["status"]), ("applied", r["applied_at"]), ("next", next_step),
                  ("next decision", r["next_date"] and f"{r['next_date']} ({NEXT_FROM[r['next_date_from']]})"),
                  ("likelihood", c["likelihood"] and f"{c['likelihood']} (your own estimate)")]
        stands = [f"    {name}: {value}" for name, value in stands if value]
        blocks.append("\n".join([head] + [f"  {name}: {value}" for name, value in rest if value]
                                + (["  where it stands (not part of the order):", *stands] if stands else [])))
    timing = v.get("timing")
    ranked = (f"Timing: {timing['line']}\n\n" if timing else "") \
        + (suggestion_text(v["suggestion"]) + "\n\n" if v["suggestion"]["ranking"] else "")
    return (ranked + "\n\n".join(blocks)
            + ("\n\n* highest in its row" if any(best.values()) else ""))


def pay_lines(r: dict, star) -> list[tuple[str, str]]:
    """What a recruiter said about pay by the year, as (label, value) rows: base, bonus and equity per year, the
    one-time sign-on apart, the total a year and the first year; a part with no figure says "not given" or "not
    valued" and why, never 0. Nothing when no base, bonus, equity or sign-on was kept (the posted pay has its own row).
    The numbers are worked out here (payyear); what was typed stays as typed in `comp`."""
    y, c = r.get("pay_year"), r["comp"]
    if not y or not any(c[k] for k in ("base", "offered", "bonus", "equity", "signon")):
        return []

    def said(p: dict) -> str:
        return p["label"] + (f" ({p['reason']})" if p["state"] == payyear.NOT_VALUED else "")

    base = y["base"]
    base_said = said(base) + {"offered": " (the offer)", "posted": " (the posted pay stands in)"}.get(base["from"], "")
    equity = y["equity"]
    equity_said = said(equity) + (f" ({equity['detail']})" if equity["state"] == payyear.VALUED else "")
    sign_on = said(y["signon"]) + ("" if y["signon"]["state"] == payyear.NOT_GIVEN else " (not in the yearly total)")
    rows = [("base (per year)", star(r, "base", base_said) if base["from"] == "base" else base_said),
            ("bonus (per year)", said(y["bonus"])), ("equity (per year)", equity_said), ("one-time sign-on", sign_on)]
    if y.get("ask_listing"):
        # never guessed: `jobwatch health COMPANY --listing private` (or public) sets it once for the company
        rows[2] = (rows[2][0], equity_said + " (public or private? not kept: counted as cash)")
    if t := y["total"]:
        rows.append((t["name"], star(r, "total", f"{t['label']} ({t['note']})")))
        if p := y.get("with_paper"):
            rows.append(("with paper equity", f"{p['label']} ({p['note']}; not cash)"))
    else:
        rows.append(("total a year", "not given (no base)"))
    if f := y["first_year"]:
        if y["signon"]["state"] != payyear.NOT_GIVEN:
            rows.append(("first year", f"{f['label']} ({y['total']['name'] if y['total'] else 'total a year'} + "
                                       "sign-on)"))
    return rows


def health_lines(h: dict | None) -> list[tuple[str, str]]:
    """A company's health as (label, value) rows, with a note when it is old: "as of 2026-05-01 (stale, 176 days)"."""
    if not h:
        return []
    when = f"as of {h['as_of']}" + (f" (stale, {h['age_days']} days)" if h["stale"] and h["age_days"] else "") \
        if h["as_of"] else "no date given (stale)"
    rows = [("company", " / ".join(x for x in (h["listing"], h["stage"]) if x)),
            ("kind", KIND_WORDS.get(h["kind"])), ("raised", h["raised"]),
            ("revenue", h["revenue"]), ("headcount", h["headcount"]), ("layoffs", h["layoffs"]),
            ("rating", h["rating"]), ("risk", h["risk"]), ("sources", h["sources"]),
            ("LCA page", h.get("lca_page")), ("health", when)]
    return [(label, value) for label, value in rows if value]


def suggestion_text(s: dict) -> str:
    """The ranking with the weights and each part, for the terminal."""
    weights = ", ".join(f"{k} {w:.0%}" for k, w in s["weights"].items())
    out = [f"Suggestion (pay vs {'your ' + s['target'] + ' base target' if s['target'] else 'the best of these'}; "
           f"weights: {weights})",
           "  pay scores the base (the offer, else the base they gave, else the posted range). Where a bonus or equity "
           "could be valued, the total a year (base + bonus + equity) is shown beside it, never scored; for a private "
           "company it is the cash a year (base + bonus), its equity paper and shown apart."]
    for n, r in enumerate(s["ranking"], 1):
        parts = ", ".join(part_text(k, p) for k, p in r["parts"].items())
        assumed = f"  ({len(r['assumed'])} assumed)" if r["assumed"] else ""
        out += [f"  {n}. {r['company']}: {r['title']}  {r['total']}/100{assumed}", f"     {r['reason']}",
                f"     {parts}"]
    if any(r["assumed"] for r in s["ranking"]):
        out.append("  `jobwatch comps --missing` says what to run to find each real value.")
    return "\n".join(out)


