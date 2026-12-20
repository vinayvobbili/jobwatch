"""Knockouts: a must-have a posting states that your own truthful answer is No to.

Application forms screen on answers, not on a resume's words (see hardreqs.py): "Do you have 5+ years managing
engineers?", "Do you hold an active clearance?". An honest No there is very likely an automatic rejection, so a job
that asks one is flagged here, with the posting's own words, and left out of what jobwatch recommends (the digest,
Today's picks, Apply next and the card's advice), each saying how many it left out. Nothing is hidden or deleted: the
job stays on the page with its reason, and "Apply anyway" keeps it in the picks for good (store.keep_knockout).

A false flag hides a good job, so this reads only what is stated, in code, and only where your own files say the
answer. Your files saying nothing is never a No:

- managing people: a requirement line asking for people management ("5+ years managing engineers", "direct
  reports", "experience as an engineering manager"; leading, mentoring and "or" alternatives never count), against
  the answers file's leadership.direct_reports (false: none) or experience_years.people_management (years).
- a skill, tool or domain: experience_years in the answers file ({topic: years}). A requirement line asking more
  years of a topic than you have ("5+ years with LLMs" against llm: 3), or any hands-on experience of one you have 0
  years of ("experience with Terraform" against terraform: 0). A topic is read by its name (python_professional is
  Python) or the guardrail of the same id; a line that lists alternatives ("AWS, GCP or Azure"), gives it as an
  example ("such as", "e.g."), or only asks familiarity, exposure or knowledge is never flagged.
- a guardrail (resume-kit's guardrails.yaml beside the profile: claims you never make) that a requirement line
  trips, only when the fit score also lists that requirement among the must-haves not met: two sources agree.
- years of experience (more than your dated roles add up to) and a degree (above your highest, with no "or
  equivalent"), from the profile; an active clearance, or a board's "Final clearance:" line naming one (answers
  screening.security_clearance); no visa sponsorship when you need it (work_authorization, or
  applicant.needs_sponsorship).
- the place, only with `knockouts: {location: on}` in the watchlist and applicant.relocate (or the answers'
  screening.relocate) saying no: relocation asked of you, or an on-site or office-days requirement for a job that is
  on-site outside your places (filters.onsite_elsewhere).
- travel, only with filters.max_travel in the watchlist: a stated requirement above it (travel.py; "up to" that much
  is only flagged on the card, never left out).

Requirement lines are the ones under a requirements heading (prep.asks: not the preferred or nice-to-have ones);
a posting with no headings has only its sentences that say required, must or minimum read. Your files are never sent
anywhere. A job whose fit score was made with the scorer's reading of the posting (aireading.py) takes the managing,
years, degree, clearance and travel asks from that reading, each with the posting's words it quotes and the same checks
of them (a preference, an aside or another way in is never a knockout); the patterns read the rest, and everything for
a score made without one. One exception: a requirement line the pattern reads as people management while the reading
requires none (a scorer that marked a whole requirements section optional) is disputed, and the pattern stands until
a model of its own (managejudge.py) has read the line; its answer then decides.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import aifields, aireading, candidatefacts, degrees, hardreqs, managejudge, prep, travel, workhistory
from .filters import onsite_elsewhere
from .gaplist import gap_items
from .scorecontext import Rule, guardrails

KINDS = ("managing", "experience", "years", "degree", "clearance", "sponsorship", "location", "travel")
LABELS = {"managing": "Managing people", "experience": "Experience", "years": "Years of experience",
          "degree": "Degree", "clearance": "Security clearance", "sponsorship": "Visa sponsorship",
          "location": "Location", "travel": "Travel"}
QUOTE = 220  # the most of a posting's line quoted

# Words that make a line a preference, not a must-have
_NICE = re.compile(r"\b(?:prefer(?:red|ably|ence)?|nice[- ]to[- ]have|bonus|a plus|plus\b(?!\s*\d)|ideally|desired|"
                   r"desirable|advantage(?:ous)?|not required|optional|helpful|beneficial|valuable|valued|welcome[ds]?|"
                   r"(?:great|good) to have|appreciated|a big plus|is a strength)\b", re.I)
# A line that is the employer talking about itself, not a requirement ("Initech values diverse experiences ... we
# encourage candidates to apply"), and one that offers a way around the requirement ("for candidates without a ...")
_ASIDE = re.compile(r"\bencourage[ds]?\b[^.]{0,40}\bapply|\bequal opportunity\b|\bvalues diverse\b|\bwe value\b|"
                    r"\bregardless of\b|\baccommodation|\b(?:for )?(?:candidates|applicants|those) without\b|"
                    r"\bin lieu\b|\bdon'?t meet every\b|\bdo not meet all\b", re.I)
# A degree asked with another way in: "or equivalent experience", "or 8+ years"
_OTHER_WAY = re.compile(r"equivalent|in lieu|comparable|or (?:relevant |related )?(?:\w+ )?experience|or \d+\+? years",
                        re.I)
_ALTERNATIVE = re.compile(r"\W*(?:or|and/or|alternatively)\b", re.I)  # a line that is another way in: "OR a doctorate"
# Words that ask less than experience: a person with any acquaintance can say yes
_SOFT = re.compile(r"\b(?:familiar(?:ity)?|exposure|aware(?:ness)?|understanding|knowledge|interest(?:ed)?|curio\w*|"
                   r"learn\w*|appreciation|conceptual|basic|comfort(?:able)?)\b", re.I)
_EXAMPLE = re.compile(r"\b(?:such as|e\.\s?g\.?|eg\.|including|includes|like|for example|for instance|etc|ex\.)\b"
                      r"|\(", re.I)
_OR = re.compile(r"\bor\b|\band/or\b|\beither\b", re.I)
_EXPERIENCE = re.compile(r"\b(?:experience[ds]?|hands[- ]on|proficien\w*|expert\w*|track record|background in|"
                         r"years?|deep|strong|proven|built|building|deploy\w*|operat\w*|production|worked|working "
                         r"with|administ\w*|develop\w*|implement\w*|design\w*|manag\w*|ran|running)\b", re.I)
# A requirement stated in so many words, for a posting without headings
_STATED = re.compile(r"\b(?:required|requires?|must|minimum|at least)\b", re.I)

_YEARS_AT = re.compile(r"(?<![\d.$])(\d{1,2})\s*(?:\+|plus\b)?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)\b",
                       re.I)
_CLAUSE_END = re.compile(r"[.;:!?](?:\s|$)|\n")

# People management, as asked of you (never leading, mentoring or a tech lead's work)
_MANAGE_OBJECT = (r"(?:(?:a|the|your)\s+)?(?:(?:engineering|software|technical|development|security|data|ml|ai|"
                  r"high[- ]performing|distributed|global|remote|small|large|growing)\s+){0,2}"
                  r"(?:teams?\s+of\s+(?:\d+\+?\s+)?(?:engineers|people|developers|analysts|managers)|people|engineers|"
                  r"developers|engineering managers|managers|direct reports|staff|engineering teams?|teams?)\b")
_MANAGING = re.compile(
    r"\b(?:manag(?:e|ed|ing)|supervis(?:e|ed|ing))\s+(?:and\s+(?:develop|grow|mentor|hir|coach)\w*\s+)?"
    + _MANAGE_OBJECT +
    r"|\bpeople[- ](?:management|manager|leadership|leader)\b|\bdirect reports\b"
    r"|\b(?:engineering|team|line|people)\s+management\s+experience\b"
    r"|\bexperience\s+as\s+an?\s+(?:engineering\s+|people\s+|software\s+(?:engineering\s+|development\s+)?)?manager\b"
    r"|\b\d{1,2}\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:(?:people|engineering|team|line)\s+)?management"
    r"\s+experience\b", re.I)
_NOT_PEOPLE = re.compile(r"cross[- ]functional|stakeholder|vendor|partner|project|program|product|client|customer",
                         re.I)
_NOT_A_MANAGER = re.compile(r"\bwithout (?:any )?(?:formal )?(?:direct reports|people management|managing)|"
                            r"\bno direct reports\b|\bindividual contributor\b|\bnon-?manag\w*|"
                            r"\bnot (?:a )?(?:people )?manag\w*", re.I)

_CLEARANCE = re.compile(
    r"\b(?:active|current)\s+(?:[\w/-]+\s+){0,3}?clearance\b"
    r"|\b(?:must|required to|need to)\s+(?:currently\s+)?(?:have|hold|possess)\s+(?:an?\s+)?(?:active\s+)?"
    r"(?:[\w/-]+\s+){0,3}?clearance\b"
    r"|\b(?:security|secret|top secret|TS/SCI)\s+clearance\s+(?:is\s+)?required\b", re.I)
_CLEARANCE_SOFT = re.compile(r"\bobtain|\beligib|\bability to\b|\bable to\b|\bwilling|\bprefer|\ba plus\b|"
                             r"\bnot required\b|\bno clearance\b|\bwithout\b|\bsponsor", re.I)
# A board's own field for the clearance the role ends up needing, kept as a line of the text (sources.EIGHTFOLD_FIELDS)
_FINAL_CLEARANCE = re.compile(r"^Final clearance:[ \t]*(?!(?:none|no\b|not\b|n/?a\b))\S.*$", re.I | re.M)
_COUNTRY = re.compile(r"\bUnited States\b|\bU\.?S\.?A?\b|\bcountry\b|\bCanada\b|\bstates?\b", re.I)

# Names of topics as the answers file may write them, and how a posting writes them. Others are read by their own
# words (machine_learning: "machine learning") or by the guardrail of the same id.
_TOPICS = {
    "aws": r"\bAWS\b|Amazon Web Services", "gcp": r"\bGCP\b|Google Cloud", "azure": r"\bAzure\b",
    "kubernetes": r"\bKubernetes\b|\bK8s\b|\bEKS\b|\bGKE\b|\bAKS\b", "k8s": r"\bKubernetes\b|\bK8s\b",
    "terraform": r"\bTerraform\b", "llm": r"\bLLMs?\b|large language models?|generative AI|\bgen[- ]?AI\b",
    "llms": r"\bLLMs?\b|large language models?", "ml": r"\bML\b|machine learning",
    "ai": r"\bAI\b|artificial intelligence", "security": r"\b(?:cyber\s?|information\s+|info)?security\b|\binfosec\b",
    "cybersecurity": r"\bcyber\s?security\b", "golang": r"\bGolang\b|\bGo\b(?=\s*(?:[,/)]|$|\s+(?:and|or|language))",
    "go": r"\bGolang\b|\bGo\b(?=\s*(?:[,/)]|$|\s+(?:and|or|language))", "javascript": r"\bJavaScript\b|\bJS\b",
    "typescript": r"\bTypeScript\b", "c++": r"\bC\+\+", "c#": r"\bC#", "react": r"\bReact\b",
    "software": r"\bsoftware\b",
}
_TOPIC_SUFFIX = re.compile(r"_(?:professional|hands_on|years|experience|work)$")
_MANAGING_KEYS = ("people_management", "managing_people", "management", "people_manager", "direct_reports")


@dataclass(frozen=True)
class Hit:
    kind: str   # one of KINDS
    what: str   # "Managing people", "Terraform", "5+ years of llm"
    quote: str  # the posting's words
    you: str    # what your files say
    by: str = ""  # "ai": read by the fit scorer (aireading.py); "" by the patterns here

    def to_dict(self) -> dict:
        return {"kind": self.kind, "label": LABELS[self.kind], "what": self.what, "quote": self.quote,
                "you": self.you, **({"by": self.by} if self.by else {})}

    @property
    def line(self) -> str:
        return f'{self.what}: "{self.quote}" ({self.you})'


@dataclass(frozen=True)
class Topic:
    name: str
    years: float
    pattern: re.Pattern


@dataclass(frozen=True)
class Truth:
    """What your own files say, as far as they do: None (or "") is unknown, and never flags anything."""
    managing: float | None = None       # years managing people; 0 with no direct reports
    topics: tuple[Topic, ...] = ()      # experience_years
    rules: tuple[Rule, ...] = ()        # guardrails: claims you never make
    clearance: bool | None = None       # you hold an active clearance
    sponsorship: bool | None = None     # you need visa sponsorship
    career: int | None = None           # years of dated work history
    degree: int | None = None           # your highest degree's level (degrees.LEVELS)
    relocate: str = ""                  # "yes" or "no"
    location: bool = False              # knockouts.location
    where: str = field(default="")      # where the answers came from, for the reason ("answers.yaml")
    # managejudge.load's: {line key: whether a disputed line requires managing people}, as a model judged it
    managed: dict = field(default_factory=dict, compare=False, hash=False)


def _years(value) -> float | None:
    """A number of years as the answers file writes it: 6, "20+", "0 (coursework only)"; None when it isn't one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    m = re.match(r"\s*(\d+(?:\.\d+)?)", str(value or ""))
    return float(m.group(1)) if m else None


def _topic_pattern(name: str, rules: dict[str, Rule]) -> re.Pattern:
    key = name.lower()
    if key in _TOPICS:
        return re.compile(_TOPICS[key], 0 if key in ("go", "golang") else re.I)
    if (base := _TOPIC_SUFFIX.sub("", key)) in _TOPICS:
        return re.compile(_TOPICS[base], 0 if base in ("go", "golang") else re.I)
    if key in rules:
        return rules[key].pattern
    words = [w for w in re.split(r"[_\s-]+", base) if w]
    return re.compile(r"\b" + r"[\s-]+".join(re.escape(w) for w in words) + r"\b", re.I)


def truth(answers: dict, profile: Path | None, applicant_relocate: str = "", applicant_sponsor: str = "",
          location: bool = False) -> Truth:
    """What the answers file (a dict), the profile and its guardrails, and the applicant settings say."""
    answers = answers if isinstance(answers, dict) else {}
    rules = tuple(guardrails(profile.parent / "guardrails.yaml")) if profile else ()
    by_id = {r.id.lower(): r for r in rules if r.id}
    years = answers.get("experience_years") if isinstance(answers.get("experience_years"), dict) else {}
    lead = answers.get("leadership") if isinstance(answers.get("leadership"), dict) else {}
    managing = next((y for k in _MANAGING_KEYS if (y := _years(years.get(k))) is not None), None)
    if managing is None and lead.get("direct_reports") is False:
        managing = 0.0
    elif managing is None and (n := _years(lead.get("years_managing"))) is not None:
        managing = n
    topics = tuple(Topic(str(k), y, _topic_pattern(str(k), by_id)) for k, v in years.items()
                   if str(k).lower() not in _MANAGING_KEYS and (y := _years(v)) is not None)
    screening = answers.get("screening") if isinstance(answers.get("screening"), dict) else {}
    auth = answers.get("work_authorization") if isinstance(answers.get("work_authorization"), dict) else {}
    sponsor = auth.get("sponsorship_now_or_future") if auth.get("authorized_us") is True else None
    if not isinstance(sponsor, bool):
        sponsor = {"yes": True, "no": False}.get((applicant_sponsor or "").strip().lower())
    relocate = (applicant_relocate or "").strip().lower()
    if relocate not in ("yes", "no") and isinstance(screening.get("relocate"), bool):
        relocate = "yes" if screening["relocate"] else "no"
    held = degrees.load(profile)
    clearance = screening.get("security_clearance")
    return Truth(managing=managing, topics=topics, rules=rules,
                 clearance=clearance if isinstance(clearance, bool) else None,
                 sponsorship=sponsor, career=hardreqs.career_years(workhistory.load(profile)),
                 degree=max((d.level for d in held), default=None), relocate=relocate if relocate in ("yes", "no")
                 else "", location=location)


def for_config(cfg) -> Truth:
    """The truth of the files beside the watchlist (see truth)."""
    watchlist = Path(cfg.path)
    return truth(candidatefacts.load(candidatefacts.answers_file(watchlist)), degrees.profile_file(watchlist),
                 cfg.applicant.relocate, cfg.applicant.needs_sponsorship, cfg.knockouts.location)


def need_lines(description: str) -> list[str]:
    """The posting's must-have lines: the ones under a requirements heading, less any that read as a preference;
    with no headings, only the sentences that say required, must or minimum."""
    asked = prep.asks(description, most=120, guess=False)
    if asked:
        lines = [line for line, kind in asked if kind == "need"]
    else:
        lines = [s.strip() for s in re.split(r"(?<=[.;])\s+|\n", description)
                 if _STATED.search(s) and 4 <= len(s.split()) <= 60]
    return [line for line in lines if not _NICE.search(line) and not _ASIDE.search(line)
            and not _ALTERNATIVE.match(line)]


def _quote(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= QUOTE else text[:QUOTE - 1].rstrip() + "…"


def _clause(line: str, start: int, end: int) -> str:
    """The part of a line around [start, end) up to the nearest sentence or clause end either side."""
    before = max((m.end() for m in _CLAUSE_END.finditer(line, 0, start)), default=0)
    after = _CLAUSE_END.search(line, end)
    return line[before:after.start() if after else len(line)]


def _plain_ask(line: str, start: int, end: int) -> bool:
    """Whether what sits at [start, end) of a line is asked outright: not one of alternatives ("AWS or GCP"), not an
    example ("tools such as Terraform", "(e.g. Splunk)"), and not familiarity or knowledge only."""
    clause = _clause(line, start, end)
    if _OR.search(clause) or re.search(r"/\s*$", line[:start]) or re.match(r"\s*/", line[end:]):
        return False
    begins = max((m.end() for m in _CLAUSE_END.finditer(line, 0, start)), default=0)
    if _EXAMPLE.search(line[begins:start]) or _SOFT.search(clause):  # "tools like Vault, Splunk and Terraform"
        return False
    return bool(_EXPERIENCE.search(clause))


def _listed(line: str, start: int, end: int) -> bool:
    """Whether what sits at [start, end) is one item of a list ("threat modeling, security testing, and ..."): a
    form doesn't ask about one item of a list, so it is never a knockout on its own."""
    return bool(re.match(r"[\w-]*\s*,", line[end:]) or re.search(r",\s*(?:and\s+)?$", line[:start]))


def _years_asks(line: str) -> list[tuple[int, int, int]]:
    """(years asked, where its clause starts, where it ends) for each "N+ years" of a line."""
    out = []
    for m in _YEARS_AT.finditer(line):
        n = int(m.group(1))
        if not 0 < n <= 25:
            continue
        nxt = _YEARS_AT.search(line, m.end())
        stop = _CLAUSE_END.search(line, m.end())
        end = min(x for x in (nxt.start() if nxt else len(line), stop.start() if stop else len(line), m.end() + 90))
        out.append((n, m.start(), end))
    return out


def _topic_hits(line: str, t: Truth) -> tuple[list[Hit], bool]:
    """Hits for experience_years on one line, and whether any of your topics with years was named on it (a guardrail
    then doesn't speak for that line: the years do)."""
    hits, named = [], False
    asks = _years_asks(line)
    for topic in t.topics:
        for m in topic.pattern.finditer(line):
            named = named or topic.years > 0
            within = next((a for a in asks
                           if a[1] <= m.start() < a[2] and not re.search(r"[,(]", line[a[1]:m.start()])), None)
            if within:
                need = within[0]
                joint = re.search(r"\band\b|&", line[within[1]:m.start()])  # "15 years in engineering and security"
                if topic.years < need and not joint and _plain_ask(line, within[1], m.end()):
                    hits.append(Hit("experience", f"{need}+ years of {_name(topic)}", _quote(line),
                                    f"your answers say {topic.years:g} years"))
                    return hits, True
                continue
            if topic.years == 0 and _plain_ask(line, m.start(), m.end()) and not _listed(line, m.start(), m.end()):
                hits.append(Hit("experience", _name(topic), _quote(line), "your answers say 0 years"))
                return hits, True
    return hits, named


def _name(topic: Topic) -> str:
    base = _TOPIC_SUFFIX.sub("", topic.name)
    return base.upper() if len(base) <= 3 else base.replace("_", " ")


def manage_asks(line: str) -> list[int | None]:
    """The people management a line asks of you, by the pattern: the years each ask names (None for none); empty
    when it asks none (leading, mentoring, an alternative, familiarity, "no direct reports")."""
    if _NOT_A_MANAGER.search(line):
        return []
    out = []
    for m in _MANAGING.finditer(line):
        clause = _clause(line, m.start(), m.end())
        if _OR.search(clause) or _NOT_PEOPLE.search(m.group(0)) or _SOFT.search(clause):
            continue
        out.append(next((n for n, start, end in _years_asks(line) if start <= m.start() < end), None))
    return out


def disputed(text: str, fit: dict | None) -> list[str]:
    """The requirement lines that ask people management by the pattern while the fit scorer's reading found the ask
    but called it not required: that must-have call can be the one at fault (a scorer that read a whole requirements
    section as optional), so these lines go to a model of their own (managejudge.py), and the pattern answers until
    it has. A reading that found no people-management ask at all is the model's own call on what the line means, and
    stands."""
    asks = aireading.asks(fit, "managing")
    if not asks or any(a.get("required") for a in asks):
        return []
    return [line for line in need_lines(text) if manage_asks(line)]


def _managing(line: str, t: Truth) -> Hit | None:
    if t.managing is None:
        return None
    for asked in manage_asks(line):
        if t.managing == 0 or (asked and t.managing < asked):
            you = "your answers say no direct reports" if t.managing == 0 else \
                f"your answers say {t.managing:g} years"
            return Hit("managing", f"{asked}+ years managing people" if asked else "Managing people", _quote(line),
                       you)
    return None


def _guardrail(line: str, t: Truth, gaps: list[str]) -> Hit | None:
    """A guardrail the line trips that the fit score's unmet must-haves trip too."""
    if not gaps:
        return None
    topics = {x.name.lower() for x in t.topics}
    for rule in t.rules:
        if rule.id.lower() in topics or not (m := rule.pattern.search(line)):
            continue
        start = max(m.start(), m.end() - 30)  # a pattern that runs from the line's start: its last words
        if not _plain_ask(line, start, m.end()) or _listed(line, m.start(), m.end()) or \
                not any(rule.pattern.search(g) for g in gaps):
            continue
        why = rule.why.split(". ")[0].rstrip(".") if rule.why else f"your guardrail {rule.id}"
        return Hit("experience", rule.id.replace("-", " "), _quote(line), why[:160])
    return None


def _overall(line: str, t: Truth) -> Hit | None:
    """More years of experience in all than your dated roles add up to."""
    if t.career is None or _OR.search(line):
        return None
    for need, start, end in _years_asks(line):
        if need > t.career and re.match(r"\s*(?:of\s+)?(?:[\w-]+\s+){0,3}?experience\b",
                                        line[_YEARS_AT.match(line, start).end():end], re.I):
            return Hit("years", f"{need}+ years of experience", _quote(line),
                       f"your profile's roles add up to about {t.career} years")
    return None


def _degree(line: str, t: Truth) -> Hit | None:
    if t.degree is None or not (levels := degrees.level_in(line)):
        return None
    need = min(levels)
    if need <= t.degree or _ALTERNATIVE.match(line) or _OTHER_WAY.search(line):
        return None
    return Hit("degree", f"a {degrees.LEVELS[need]} degree", _quote(line),
               f"your profile's highest is a {degrees.LEVELS[t.degree]}")


def _sentence(text: str, m: re.Match) -> str:
    start = max(text.rfind(c, 0, m.start()) for c in ".;\n")
    stops = [i for c in ".;\n" if (i := text.find(c, m.end())) >= 0]
    return text[start + 1:min(stops) if stops else len(text)].strip()


def _read_hits(fit: dict | None, t: Truth) -> list[Hit]:
    """The asks the fit scorer's model read (aireading.py) that your files say No to. Only what it read as required,
    and its quote checked as a pattern line is: a preference, an aside or another way in is never a knockout."""
    out = []
    for kind in ("managing", "years", "degree", "clearance"):
        for a in aireading.asks(fit, kind):
            q = str(a["quote"])
            if not a.get("required") or _NICE.search(q) or _ASIDE.search(q):
                continue
            n = a.get("n") if isinstance(a.get("n"), int) else 0
            hit = None
            if kind == "managing" and t.managing is not None and not _NOT_A_MANAGER.search(q) and \
                    (t.managing == 0 or (n and t.managing < n)):
                hit = Hit("managing", f"{n}+ years managing people" if n else "Managing people", _quote(q),
                          "your answers say no direct reports" if t.managing == 0 else
                          f"your answers say {t.managing:g} years", "ai")
            elif kind == "years" and t.career is not None and n > t.career and not _OTHER_WAY.search(q) and \
                    not _OR.search(q) and re.search(r"\bexperience\b", q, re.I):  # (overall, not "6+ years of Go")
                hit = Hit("years", f"{n}+ years of experience", _quote(q),
                          f"your profile's roles add up to about {t.career} years", "ai")
            elif kind == "degree" and t.degree is not None and isinstance(a.get("level"), int) and \
                    not _OTHER_WAY.search(q) and not _ALTERNATIVE.match(q):
                need = min({a["level"], *degrees.level_in(q)})  # the quote naming a lower one: the lower one
                if need in degrees.LEVELS and need > t.degree:
                    hit = Hit("degree", f"a {degrees.LEVELS[need]} degree", _quote(q),
                              f"your profile's highest is a {degrees.LEVELS[t.degree]}", "ai")
            elif kind == "clearance" and t.clearance is False and not _CLEARANCE_SOFT.search(q):
                hit = Hit("clearance", "An active clearance", _quote(q), "your answers say you hold none", "ai")
            if hit:
                out.append(hit)
    return out


def check(job, t: Truth, fit: dict | None = None, filters=None) -> list[Hit]:
    """The must-haves of a posting (a Job) that your files say you'd answer No to, one per line of the posting, in
    KINDS order; empty when there are none or the files don't say. `fit`: its fit score (the unmet must-haves are
    its gaps), for the guardrails. `filters`: the job's (cfg.filters_for), for the place with t.location."""
    text = job.description or ""
    if not text.strip():
        return []
    gaps = gap_items((fit or {}).get("gaps") or [])
    read = {k for k in aireading.KINDS if aireading.reads(fit, k)}  # the kinds the fit scorer's reading answers
    out: list[Hit] = _read_hits(fit, t)
    open_lines = set(disputed(text, fit))  # read as not required, though the pattern finds it asked
    for line in need_lines(text):
        found, named = _topic_hits(line, t)
        pattern_managing = "managing" not in read or (line in open_lines and t.managed.get(managejudge.key(line))
                                                      is not False)
        hit = (_managing(line, t) if pattern_managing else None) or (found[0] if found else None) or \
            (None if named else _guardrail(line, t, gaps)) or (None if "years" in read else _overall(line, t)) or \
            (None if "degree" in read else _degree(line, t))
        if hit:
            out.append(hit)
    if t.clearance is False:
        if m := _FINAL_CLEARANCE.search(text):  # a board's own field: it speaks for itself, reading or not
            out = [h for h in out if h.kind != "clearance"]
            out.append(Hit("clearance", "A security clearance", _quote(m.group(0)), "your answers say you hold none"))
        elif "clearance" not in read:
            for m in _CLEARANCE.finditer(text):
                if not _CLEARANCE_SOFT.search(sentence := _sentence(text, m)):
                    out.append(Hit("clearance", "An active clearance", _quote(sentence),
                                   "your answers say you hold none"))
                    break
    def said(found: tuple[str, re.Match | None]) -> str:  # the model's quote is a sentence; a pattern's match is not
        return _quote(_sentence(text, found[1]) if found[1] else found[0])
    if t.sponsorship is True and (no := aifields.sponsorship_refused(text, fit))[0]:
        out.append(Hit("sponsorship", "No visa sponsorship", said(no), "your answers say you need sponsorship"))
    if t.location and t.relocate == "no":
        if (move := aifields.relocation_asked(text, fit))[0]:
            out.append(Hit("location", "Relocation", said(move), "you won't relocate"))
        elif not job.remote and filters is not None and (there := onsite_elsewhere(job, filters, fit)) and \
                (office := aifields.on_site_asked(text, fit))[0] and not _COUNTRY.search(office[0]):
            out.append(Hit("location", "On-site", said(office), f"{there}, and you won't relocate"))
    if asked := travel.over(job, filters, fit):
        out.append(Hit("travel", asked.label, asked.quote, f"your limit is {filters.max_travel}%", asked.by))
    seen, kept = set(), []
    for h in sorted(out, key=lambda h: KINDS.index(h.kind)):
        if h.quote not in seen:
            seen.add(h.quote)
            kept.append(h)
    return kept


def mark(cfg, store, entries, t: Truth | None = None) -> None:
    """Fill each entry's knockouts (check) and knockout_kept (you chose to keep it anyway)."""
    t = t or for_config(cfg)
    if not t.managed and getattr(store, "path", None):
        t = replace(t, managed=managejudge.load(store.path))
    kept = store.knockouts_kept()
    for e in entries:
        e.knockouts = check(e.job, t, e.fit, cfg.filters_for(e.job))
        e.knockout_kept = e.job.key in kept


def flagged(entry) -> bool:
    """Whether an entry is left out of the picks: a knockout, and not kept anyway."""
    return bool(getattr(entry, "knockouts", None)) and not getattr(entry, "knockout_kept", False)


def as_dict(entry) -> dict | None:
    """What a card shows: {hits, kept, out (left out of the picks)}; None with no knockout."""
    if not getattr(entry, "knockouts", None):
        return None
    return {"hits": [h.to_dict() for h in entry.knockouts], "kept": bool(entry.knockout_kept),
            "out": flagged(entry)}


def left_out_line(n: int) -> str:
    """ "2 jobs left out: a must-have you'd answer No to (jobwatch knockouts)" """
    return f"{n} job{'' if n == 1 else 's'} left out: a must-have you'd answer No to (jobwatch knockouts lists " \
           f"{'it' if n == 1 else 'them'})"
