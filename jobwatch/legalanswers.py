"""Work authorization and sponsorship answers on applications already sent, checked against your applicant settings
(`jobwatch legal-answers`). Read-only: nothing is written, and only these legal questions and their answers are shown.

An extension before 0.14.2 could read "do you require work authorization?" as "may you work?" and answer it Yes, and
read some "without sponsorship" wordings backwards. This finds any such answer kept with an application.

read_legal is the extension's readLegal (chrome-extension/logic.js), word for word, so the two read a question the
same way: tests/test_legal_answers.py runs both over the extension's own table of wordings.
"""

from __future__ import annotations

import re

from .config import Applicant
from .countries import COUNTRIES as COUNTRIES  # logic.js's table, kept in countries.py
from .countries import COUNTRY_FORMS, REGIONS, countries_in, normalize
from .package import Package
from .store import STAGES, Store
from .text import bare_remote, in_us

MARK = "Recorded by the browser extension"  # sent.MARK: the note line of an application the extension recorded


# --- logic.js readLegal, regex for regex ----------------------------------------------------------------------------

LEGAL_TOPIC = re.compile("|".join([
    r"\bsponsorship\b", r"\bvisas?\b", r"\bimmigration\b",
    r"\b(?:requir\w*|need\w*)\b(?: \w+){0,6} sponsor\w*", r"\bsponsor (?:you|your)\b",
    r"\b(?:work|employment) (?:authori[sz]ation|permit|eligibility)\b", r"\bauthori[sz]ation to work\b",
    r"\bpermit to work\b",
    r"\bauthori[sz]ed\b.*\bwork\b", r"\b(?:legally|lawfully)\b.*\bwork\b", r"\beligib\w+ to (?:\w+ly )?work\b",
    r"\bright to work\b",
]))
LEGAL_ABOUT = re.compile(r"\b(?:experiences?|experienced|familiar\w*|knowledge|years|describe|tell us|a time)\b")
LEGAL_PLAINLY = re.compile(r"\b(?:sponsorship|authori[sz]\w*|eligib\w*)\b")
LEGAL_INVERTED = re.compile("|".join([
    r"\bwithout\b",
    r"\b(?:not|never|no longer|wont|dont|doesnt|cannot|cant|isnt|arent|neither|nor)(?: \w+){0,3} "
    r"(?:requir\w*|need\w*|authori[sz]ed|eligible|permitted|entitled|allowed|able)\b",
    r"\b(?:are|re) you (?:unable|unauthori[sz]ed|ineligible)\b",
    r"\bno (?:need|requirement)\b", r"\b(?:requir\w*|need\w*) no\b",
    r"\bno(?: \w+){0,2} (?:sponsor\w*|visas?)\b", r"\bfree (?:of|from)\b",
    r"\b(?:select|answer|choose|pick|mark|check|click|tick|respond)(?: \w+){0,2} (?:yes|no) "
    r"(?:\w+ )?(?:if|when|unless)\b",
]))
LEGAL_OTHER = re.compile(r"\b(?:clearance|tuition|education|certification|relocation|ever|previously|in the past|"
                         r"have you (?:been|had|required|needed))\b")
ASKS_ALLOWED = re.compile(
    r"\b(?:are|re) (?:you|u)(?: \w+){0,4} (?:authori[sz]ed|eligible|entitled|permitted|able|allowed)\b"
    r"|\b(?:will|would) you(?: \w+){0,2} be (?:able|authori[sz]ed|eligible|entitled|permitted|allowed)\b"
    r"|\b(?:do|will|would) you(?: \w+){0,3} have(?: \w+){0,4} (?:right|authori[sz]ation|permit|eligibility|ability)\b"
    r"|\bability to work\b|\bi am(?: \w+){0,3} (?:authori[sz]ed|eligible)\b|\bcan you(?: \w+){0,4} work\b")
ASKS_SPONSOR = re.compile(
    r"\b(?:requir\w*|need\w*|seek\w*|request\w*)\b(?: \w+){0,12} (?:sponsor\w*|visas?|immigration)\b"
    r"|\b(?:sponsor\w*|visas?)\b(?: \w+){0,5} (?:requir\w*|need\w*)\b")
SPONSOR_LABEL = re.compile(r"^(?:(?:immigration|employment|work) )?(?:visa )?sponsorship"
                           r"(?: (?:required|needed|requirement))?(?: now or in the future)?$")
ASKS_NEEDS_PERMIT = re.compile(
    r"\b(?:you|i)(?: \w+){0,6} (?:require|requires|need|needs)(?: (?:any|a|an|new|additional|further|some|kind|type|"
    r"form|sort|of|assistance|help|support|with|in|obtaining))* (?:(?:work|employment) authori[sz]ation|"
    r"authori[sz]ation to work)\b(?! (?:document\w*|verification|proof|form))")
OTHER_NEED = re.compile(
    r"\b(?:require|requires|requiring|need|needs|needing)\b(?: \w+){0,6} (?:authori[sz]ation|permit)\b")
ASKS_PERMITTED = re.compile(
    r"\b(?:legally|lawfully)\b.*\bwork\b|\bauthori[sz]ed\b.*\bwork\b|\beligib\w+ to (?:\w+ly )?work\b"
    r"|\bwork (?:authori[sz]ation|eligibility)\b|\bauthori[sz]ation to work\b|\bright to work\b")
WANTS_DETAIL = re.compile(r"^(?:what|which|describe|explain|please (?:describe|explain|specify|list|select|state))\b"
                          r"|\b(?:status|type|basis|expir\w*)\b")
SPONSOR_WORD = re.compile(r"\bsponsor\w*|\bvisas?\b|\bimmigration\b")
SAYS_ANSWER = re.compile(r"\b(?:select|answer|choose|pick|mark|check|click|tick|respond)\w*(?: \w+){0,2} (yes|no)\b")


def read_legal(question) -> str | None:
    """None: no question about the right to work. 'work_authorized': a yes means you may work. 'needs_sponsorship': a
    yes means you need the employer's help, now or later. '': one of these that can't be read safely (inverted, two
    questions in one, about something else, or wording not known). A question followed only by what it means is read
    alone (logic.js readLegal and plainRest)."""
    raw = str(question or "")
    cut = raw.find("?")
    head = _read_one(raw[:cut + 1]) if cut > 0 and raw[cut + 1:].strip() else ""
    return head if head and _plain_rest(head, raw[cut + 1:]) else _read_one(raw)


def _plain_rest(head: str, rest: str) -> bool:
    if "?" in rest:
        return False
    t = normalize(rest)
    if LEGAL_INVERTED.search(t):
        return False
    says = SAYS_ANSWER.search(t)
    return not says or (head == "needs_sponsorship" and says.group(1) == "yes" and bool(ASKS_SPONSOR.search(t)))


def _read_one(question) -> str | None:
    t = normalize(question)
    if not LEGAL_TOPIC.search(t) or (LEGAL_ABOUT.search(t) and not LEGAL_PLAINLY.search(t)):
        return None
    if LEGAL_INVERTED.search(t) or LEGAL_OTHER.search(t):
        return ""
    allowed = bool(ASKS_ALLOWED.search(t))
    if SPONSOR_WORD.search(t):
        return "needs_sponsorship" if not allowed and (ASKS_SPONSOR.search(t) or SPONSOR_LABEL.search(t)) else ""
    if ASKS_NEEDS_PERMIT.search(t):
        return "" if allowed else "needs_sponsorship"
    if OTHER_NEED.search(t) or WANTS_DETAIL.search(t):
        return ""
    return "work_authorized" if ASKS_PERMITTED.search(t) else ""


# --- logic.js legalElsewhere: which country's right to work -------------------------------------------------------

COUNTRY_CODES = {"us": "united states", "gb": "united kingdom"}  # a setting may hold the code


def country_of(text) -> str:
    """A country setting as countries_in names it ("USA" -> "united states"), "" when not set."""
    n = normalize(text)
    return COUNTRY_FORMS.get(n) or COUNTRY_CODES.get(n) or n


def _names(countries) -> str:
    return " and ".join(re.sub(r"\b[a-z]", lambda m: m.group().upper(), c) for c in countries)


def elsewhere(question, own, job_country="", job_countries=()) -> str:
    """Why the settings can't answer a work authorization or sponsorship question, or "" when they can: it names a
    country other than your own (or, with no country set, other than the job's), or names none and the job is in
    another country than yours (with yours among `job_countries`, the posting's, "this location" is yours).
    logic.js legalElsewhere, word for word."""
    mine, job, named = country_of(own), country_of(job_country), countries_in(question)
    if named:
        if not mine:
            return "" if job and all(c == job for c in named) else (
                f"it asks about {_names(named)}, and jobwatch doesn't know your own country "
                "(set Country in jobwatch Settings)")
        other = [c for c in named if c != mine]
        return f"it asks about {_names(other)}, and your settings answer only for {_names([mine])}" if other else ""
    listed = [country_of(c) for c in job_countries]
    if mine and mine in listed:
        return ""
    if mine and job and job != mine:
        return f"this job is in {_names([job])}, and your settings answer only for {_names([mine])}"
    if mine and not job and listed and RELATIVE_COUNTRY.search(normalize(question)):
        return f"this job lists {_names(listed)}, and your settings answer only for {_names([mine])}"
    if mine and not job and RELATIVE_COUNTRY.search(normalize(question)):
        return "it asks about this job's country, and jobwatch doesn't know which country this job is in"
    return ""


# "the country you are applying in", "this country": the job's country, whichever that is
RELATIVE_COUNTRY = re.compile(r"\b(the|this|that) (country|countries|location|region)\b|"
                              r"\bcountry (of|for|where|in which|you re applying|you are applying)\b")


def job_country(job) -> str:
    """The one country a job is in, by its places and the board's own country, "" when they name none, a region, a
    place jobwatch can't place, or more than one country. A bare "Remote" says nothing either way."""
    found = set()
    for place in [*job.locations, job.country or ""]:
        if not place or bare_remote(place):
            continue
        named = countries_in(place) or (["united states"] if in_us(place) else [])
        if not named or any(c in REGIONS for c in named):
            return ""
        found.update(named)
    return found.pop() if len(found) == 1 else ""


# "US" on its own, which countries_in leaves out ("us" is a word); in a place it is the country, beside any other
_US_SAID = re.compile(r"\bUSA?\b|\bU\.S\.")


def job_countries(job) -> list[str]:
    """Every country the job's places plainly name ("Remote - US; Remote - Canada": both). A region names none, and
    a place jobwatch can't place adds nothing."""
    found = set()
    for place in [*job.locations, job.country or ""]:
        named = set(countries_in(place))
        if _US_SAID.search(place) or (not named and in_us(place)):
            named.add("united states")
        found.update(named - set(REGIONS))
    return sorted(found)


# Visa status asked another way: citizenship or permanent residence (logic.js LEGAL_STANDING, its immigration part)
STATUS = re.compile(r"\b(?:citizen\w*|permanent resident\w*|green card)\b")

# --- the audit ----------------------------------------------------------------------------------------------------

SETTING = {"work_authorized": "authorized to work", "needs_sponsorship": "needs sponsorship"}


def yes_no(text) -> str:
    """'yes' or 'no' when an answer or setting plainly starts with one, else ''."""
    m = re.match(r"(yes|no)\b", normalize(text))
    return m.group(1) if m else ""


def judge(question: str, answer: str, applicant: Applicant, job_country: str = "",
          job_countries: tuple | list = ()) -> dict | None:
    """One saved answer: None when its question isn't about the right to work, sponsorship or visa status, else
    {question, answer, reads (what a yes means, '' unknown), verdict: agree, wrong or unjudged, why}. `job_country`:
    the job's, when known (see elsewhere): an answer about another country than the settings' is never judged."""
    reads = read_legal(question)
    if reads is None:
        if not STATUS.search(normalize(question)):
            return None
        return {"question": question, "answer": answer, "reads": "", "verdict": "unjudged",
                "why": "asks citizenship or residence, which the settings don't hold"}
    out = {"question": question, "answer": answer, "reads": reads}
    if away := elsewhere(question, applicant.country, job_country, job_countries):
        return {**out, "verdict": "unjudged", "why": f"{away}: check it yourself"}
    if not reads:
        return {**out, "verdict": "unjudged", "why": "inverted, two-part or unfamiliar wording"}
    expected = yes_no(getattr(applicant, reads))
    if not expected:
        return {**out, "verdict": "unjudged", "why": f'the "{SETTING[reads]}" setting is not a plain yes or no'}
    given = yes_no(answer)
    if not given:
        return {**out, "verdict": "unjudged", "why": "the answer is not a plain yes or no"}
    if given == expected:
        return {**out, "verdict": "agree", "why": ""}
    return {**out, "verdict": "wrong", "why": f'your settings say {SETTING[reads]}: {expected}'}


def audit(store: Store, applicant: Applicant, skip: tuple[str, ...] = ()) -> dict:
    """Every application sent (applied or further, closed ones too): its legal answers judged against `applicant`.
    A job whose key contains any of `skip` is never opened. {checked, apps: [{key, company, title, applied, extension,
    answers: [judge()]}], no_answers: [...], none_legal: [...], skipped: [...]}, the last three without answers
    (applied: the day, extension: the browser extension recorded it)."""
    apps, no_answers, none_legal, skipped = [], [], [], []
    for job, rec in store.iter_jobs(statuses=STAGES, include_closed=True):
        who = {"key": job.key, "company": job.display_company, "title": job.title,
               "applied": (rec.get("applied_at") or "")[:10], "extension": MARK in (rec.get("note") or "")}
        if any(s and s in job.key for s in skip):
            skipped.append(who)
            continue
        saved = Package(store.packages, job.key).data()["answers"]  # a password saved by an old version is masked
        if not saved:
            no_answers.append(who)
            continue
        country, listed = job_country(job), job_countries(job)
        found = [j for a in saved
                 if (j := judge(a.get("question") or "", a.get("answer") or "", applicant, country, listed))]
        (apps if found else none_legal).append({**who, "answers": found} if found else who)
    return {"checked": len(apps) + len(no_answers) + len(none_legal), "apps": apps, "no_answers": no_answers,
            "none_legal": none_legal, "skipped": skipped}


def _name(a: dict) -> str:
    return f"{a['company']}, {a['title']}  [{a['key']}]"


def text(result: dict, every: bool = False, since: str = "") -> str:
    """`jobwatch legal-answers`: wrong answers, the ones it can't judge, then the applications with none. `every`:
    the answers that agree are listed too, to read each question's wording yourself. `since` (YYYY-MM-DD): those with
    none applied on or after that day are named, to check another way (the confirmation email, say)."""
    rows = [(a, j) for a in result["apps"] for j in a["answers"]]
    out = [f"Work authorization and sponsorship answers on {result['checked']} sent applications."]
    shown = [("wrong", "Wrong for your settings"), ("unjudged", "Not judged: read these yourself")]
    for verdict, heading in shown + [("agree", "Agree with your settings")] * every:
        mine = [(a, j) for a, j in rows if j["verdict"] == verdict]
        out += ["", f"{heading} ({len(mine)}):"]
        last = None
        for a, j in mine:
            if a is not last:
                out.append(f"  {_name(a)}")
                last = a
            out.append(f'    "{j["question"]}"  answered "{j["answer"]}"' + (f'  ({j["why"]})' if j["why"] else ""))
    agree = [(a, j) for a, j in rows if j["verdict"] == "agree"]
    out += ["", f"Agree with your settings: {len(agree)} answers on {len({a['key'] for a, _ in agree})} applications."]
    none = result["no_answers"] + result["none_legal"]
    out += ["", f"No such answer recorded: {len(none)} applications ({len(result['no_answers'])} with no saved "
            f"answers, {len(result['none_legal'])} whose saved answers ask none of these)."]
    ext = [a for a in none if a["extension"]]
    if ext:
        out.append("  Recorded by the browser extension:")
        out += [f"    {_name(a)}" for a in ext]
    if since:
        late = sorted((a for a in none if a["applied"] >= since), key=lambda a: a["applied"])
        out.append(f"  Applied on or after {since} ({len(late)}):")
        out += [f"    {a['applied']}  {_name(a)}" for a in late]
    if result["skipped"]:
        out += ["", "Not checked (skipped, never opened):"] + [f"  {_name(a)}" for a in result["skipped"]]
    return "\n".join(out)
