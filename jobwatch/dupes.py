"""The same opening tracked twice: an application added by hand, and the same job back months later from a
job-alert email under another title ("Senior ..." and an em dash instead of "- ... (482913)"). Applying again, or
asking someone for a referral to a job already applied to, is what this is here to stop.

Jobs are compared with the ones the person acted on: queued, applied (or a later stage) and skipped, closed ones
too. Two jobs at the same company (case, punctuation and suffixes such as Inc or Investments aside) match in one
of two ways:

- **The same opening** (strong): they share a requisition or posting id. That's a board's posting id, a req in the
  title, note or posting text ("(482913)", "R-0123456", "JR12345", "req 4711", "Job ID: 20769"), or the id in a
  known link, in the job's link or its note (Workday's ..._R0123456, an Avature .../JobDetail/<title>/<id>,
  Greenhouse, Lever, Ashby, SmartRecruiters...). When a note says the job was reposted as the other's id, it's a
  repost: an application may or may not carry over. Two jobs each posted under its own req, different ones,
  aren't matched by a note on one naming the other's req: that's a note about a second opening ("asked whether
  the application carries over to R0822345"). A strong match is recorded on the new job (duplicate_of).
- **Possibly the same** (title only): the same title once case, dashes, punctuation, a req or where the job is done
  ("(Remote)") at the end, and seniority words are set aside ("Senior Data Platform Engineer — Payments" and
  "Data Platform Engineer - Payments (482913)"). A softer warning: a board can post one title many times, one
  per opening. Even so, a title counts only when it
  has at least two words left (not just "Engineer"), the seniority doesn't conflict ("Senior" and "Staff" are two
  openings; "Senior" and none may be one), the two don't name different reqs, and they aren't two postings on one
  board (the board itself lists them apart).

Nothing is hidden for a match: it's better to flag a posting as a possible duplicate than to hide it. Each one
shows with a label ("Already applied 2026-02-11", "Reposted: you applied 2026-03-02 (old req ...)", "Possible
duplicate of your 2026-03-02 application: check it's a different opening") on Today, in the queue, `show`,
get_job and `jobwatch dupes`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import linkedin, sources
from .localday import local_day
from .models import Job
from .store import ENDED, MANUAL, STAGES, Store

ACTED = ("queued", *STAGES, "skipped", "snoozed")
SAME_TITLE = "same title"  # why a title-only match matched: possibly the same opening

# Words after a company's name that don't change which company it is: "Globex Investments", "Initech, Inc.".
_COMPANY_SUFFIXES = {"inc", "incorporated", "llc", "llp", "lp", "ltd", "limited", "corp", "corporation", "co",
                     "company", "plc", "gmbh", "ag", "sa", "nv", "bv", "group", "holdings", "holding",
                     "technologies", "technology", "labs", "investments", "international",
                     "usa"}  # a board for one country's jobs: "Globex USA" is Globex

# Boards whose name is the company's own short name (greenhouse:acme); a Workday or Oracle board names a tenant.
_NAMED_BOARDS = {"greenhouse", "lever", "ashby", "workable", "rippling", "smartrecruiters", "google", "amazon", MANUAL}

# Boards whose posting id is the company's requisition number, so it can conflict with a req given elsewhere.
_REQ_BOARDS = {"workday", "oracle", "avature", "amazon", "sitemap"}

_SENIORITY = {"senior": "senior", "sr": "senior", "snr": "senior", "staff": "staff", "lead": "lead",
              "principal": "principal", "junior": "junior", "jr": "junior", "i": "i", "ii": "ii", "iii": "iii",
              "iv": "iv"}

_DASHES = re.compile(r"[‐‑‒–—―−]")
# A req at the end of a title, in brackets or after a dash: "(482913)", "[R-0123456]", "- Req 4711".
_REQ_WORD = r"(?:req(?:uisition)?\.?\s*(?:id)?\s*[#:]?\s*)?"
_TITLE_REQ = re.compile(rf"\s*(?:[(\[]\s*{_REQ_WORD}[a-z]{{0,4}}[-_ ]?\d{{4,}}(?:-\d{{1,2}})?\s*[)\]]"
                        rf"|[-|,]\s*{_REQ_WORD}[a-z]{{0,4}}-?\d{{5,}})\s*$", re.I)
# Reqs given in words: "req 482913", "Requisition ID: R0123456", "Job ID: 20769", "Job #4711".
_NAMED_REQ = re.compile(r"\b(?:req(?:uisition)?\.?(?:\s*(?:id|#|number|no\.?))?|job\s*(?:id|#|number|no\.?))"
                        r"\s*[:#-]?\s*([a-z]{0,4}[-_]?\d{4,}(?:-\d{1,2})?)\b", re.I)
# Reqs by their shape alone, in capitals: R-0123456, JR12345, REQ-4711, WD00203344.
_SHAPED_REQ = re.compile(r"(?<![A-Za-z0-9])((?:R|JR|REQ|WD)-?\d{4,}(?:-\d{1,2})?)(?![A-Za-z0-9])")
# Where the job is done, at the end of a title: "(Remote)", "(Hybrid - Austin)", ", Remote US", "- On-site".
_TITLE_WORKPLACE = re.compile(r"\s*(?:[(\[][^()\[\]]*\b(?:remote|hybrid|on-?site|in-office|wfh)\b[^()\[\]]*[)\]]"
                              r"|[-|,]\s*(?:fully\s+)?(?:remote|hybrid|on-?site)\b[^-|,()\[\]]*)\s*$", re.I)
# A bracketed number in a title: "(482913)", "(R0123456)"; a year in brackets "(2026)" is too short to count.
_BRACKETED_REQ = re.compile(r"[(\[]\s*([a-z]{0,4}-?\d{5,}(?:-\d{1,2})?|[a-z]{1,4}-?\d{4})\s*[)\]]", re.I)
# An Avature posting named in a note, as a link or not: "jobs.acme.com JobDetail/Solutions-Engineer/61542".
_DETAIL_ID = re.compile(r"JobDetail(?:/[^/\s?#]+)?/(\d{4,})\b|JobDetail\?jobId=(\d{4,})", re.I)
# A link, with or without its https://: "jobs.lever.co/acme/1b2c...".
_URL = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}/[^\s<>\"')]+", re.I)
_REPOSTED = re.compile(r"\bre-?post(?:ed|ing)?\b", re.I)


def company_words(name: str) -> list[str]:
    """A company's name as lowercase words, with a leading "the" and trailing suffixes (Inc, Investments) set aside."""
    words = re.findall(r"[a-z0-9]+", name.lower().replace("&", " and "))
    if words[:1] == ["the"] and len(words) > 1:
        words = words[1:]
    while len(words) > 1 and words[-1] in _COMPANY_SUFFIXES:
        words.pop()
    return words


def company_key(name: str) -> str:
    """A company's name with case, punctuation and suffixes set aside: "Globex Investments" and "globex",
    "Initech, Inc." and "initech". Names that are really different ("Initech Data Systems", "ids") stay
    different."""
    return "".join(company_words(name))


_ALIAS = re.compile(r"^(.+?)\s*(?:/\s*([^/()]+)|\(([^()]+)\))$")  # a name, then another after "/" or in ()


def _initials(short: str, name: str) -> bool:
    """Whether `short`, written in capitals, is the initials of `name` (two words or more): of all its words, of
    them without "the", "and" and "of", or with a "The" the name leaves out."""
    if not re.fullmatch(r"[A-Z0-9&.]+", short):
        return False
    letters = re.sub(r"[^a-z0-9]", "", short.lower())
    words = re.findall(r"[a-z0-9]+", name.lower())
    if len(words) < 2 or len(letters) < 2:
        return False
    forms = (words, [w for w in words if w not in ("the", "and", "of")], company_words(name))
    found = {"".join(w[0] for w in f) for f in forms}
    return letters in found | {"t" + i for i in found}


def without_alias(name: str) -> str:
    """A company's name without its own initials written beside it ("Initech Data Systems / IDS", "IDS (Initech
    Data Systems)"), as job alerts give some names. Any other name is returned as it is: "Globex / Initech" may be
    two companies, and "Globex Data (EU)" isn't initials."""
    if m := _ALIAS.match(name.strip()):
        a, b = m.group(1).strip(), (m.group(2) or m.group(3)).strip()
        for long_, short in ((a, b), (b, a)):
            if _initials(short, long_):
                return long_
    return name


def name_key(name: str) -> str:
    """company_key, with the company's own initials written beside its name set aside: "Initech Data Systems / IDS"
    and "The Initech Data Systems" are one company. What a company's page and its logo are kept under."""
    return company_key(without_alias(name or ""))


def company_extends(a: str, b: str) -> bool:
    """One name is the other with more words after it ("Initech United" and "Initech": a site's longer legal name),
    suffixes and case aside. Looser than company_key, for a caller that also has the job's title to go on."""
    x, y = company_words(a), company_words(b)
    short, long_ = sorted((x, y), key=len)
    return bool(short) and long_[:len(short)] == short


def company_names(source: str, board: str, name: str = "") -> set[str]:
    """The names a company goes by, from a job's source, its board's company and the name its posting gives."""
    names = {company_key(name or board)}
    if source in _NAMED_BOARDS:
        names.add(company_key(board.replace("-", " ")))
    return {n for n in names if n}


def board_words(source: str, board: str, name: str = "") -> set[tuple[str, ...]]:
    """company_names, each as its words (company_words) instead of run together."""
    spelled = {tuple(company_words(name or board))}
    if source in _NAMED_BOARDS:
        spelled.add(tuple(company_words(board.replace("-", " "))))
    return {w for w in spelled if w}


def companies(job: Job) -> set[str]:
    """The names a job's company goes by: its display name, and its board's name when that's the company's (not of a
    job found through a firm, whose board name is the firm's)."""
    return company_names(job.source, "" if job.agency else job.company, job.company_name)


def title_key(title: str) -> tuple[str, frozenset[str]]:
    """(the title's words, its seniority words): lowercase, every dash and punctuation mark alike, a req and where
    the job is done ("(Remote)", "(Hybrid)") at the end dropped, seniority words (senior, staff, lead, principal,
    junior, I-IV) set apart."""
    t = _DASHES.sub("-", title.lower()).replace("&", " and ")
    while (stripped := _TITLE_WORKPLACE.sub("", _TITLE_REQ.sub("", t))) != t:
        t = stripped
    words = re.findall(r"[a-z0-9+#]+", t)
    return " ".join(w for w in words if w not in _SENIORITY), frozenset(_SENIORITY[w] for w in words if w in _SENIORITY)


def _norm_id(raw: str) -> str:
    """One id however it's written: R0123456, R-0123456, JR123456 and 123456 are "123456" (a posting's copy,
    R0123456-1, too); any other id (a Lever or Ashby uuid) as it is, in lowercase."""
    raw = raw.strip()
    if m := re.fullmatch(r"[A-Za-z]{0,4}[-_ ]?(\d{4,})(?:-\d{1,2})?", raw):
        digits = m.group(1).lstrip("0")
        return digits if len(digits) >= 4 else ""
    return raw.lower()


def _text_reqs(text: str) -> set[str]:
    found = [m.group(1) for m in _NAMED_REQ.finditer(text)] + [m.group(1) for m in _SHAPED_REQ.finditer(text)]
    return {i for i in map(_norm_id, found) if i}


def _link_id(url: str) -> tuple[str, str] | None:
    """(source, id) of the posting a link is to, for a link to one job on a supported board (or a company's own
    careers page embedding one, "?gh_jid=") or LinkedIn."""
    if pid := linkedin.job_id(url):
        return "linkedin", f"linkedin:{pid}"
    found = sources.posting_ref(url)
    return (found[0], _norm_id(found[2])) if found and _norm_id(found[2]) else None


@dataclass
class Signature:
    """What two jobs are compared by."""
    job: Job
    companies: set[str]
    # (title_key) of each title the job goes by: the one it shows, and the posting's when the person gave their own
    titles: tuple[tuple[str, frozenset[str]], ...]
    ids: set[str]       # every id the job goes by: its posting id, reqs, ids in its links and note
    reqs: set[str]      # the ones that are requisition numbers, which two different openings can't share
    note_ids: set[str]  # the ones only its note names (another posting it's related to, say)
    reposted_as: set[str]  # the ones its note says it was reposted as ("Reposted as WD00207765 (...)")

    @property
    def reposted(self) -> bool:
        return bool(self.reposted_as)

    @classmethod
    def of(cls, job: Job, note: str | None = "") -> Signature:
        titles = tuple(title_key(t) for t in job.titles)
        note = note or ""
        ids: set[str] = set()
        said = " ".join(job.titles)
        reqs = _text_reqs(f"{said} {job.description}")
        reqs |= {i for i in map(_norm_id, (m.group(1) for m in _BRACKETED_REQ.finditer(said))) if i}
        if job.source != MANUAL and (pid := _norm_id(job.id)):
            ids.add(pid)
            if job.source in _REQ_BOARDS:
                reqs.add(pid)
        if job.url and (found := _link_id(job.url)):
            ids.add(found[1])
            if found[0] in _REQ_BOARDS:
                reqs.add(found[1])
        own = ids | reqs
        manual = job.source == MANUAL
        note_ids, note_reqs = _named(note, manual)
        # What a "reposted" names, up to the end of its sentence: "Reposted 2026-03-20 as WD00207765 (...)." Its
        # link counts whoever added the job: it's the new posting's ("Reposted as cccc-3333: jobs.lever.co/...").
        reposted_as, reposted_reqs = set(), set()
        for m in _REPOSTED.finditer(note):
            named, named_reqs = _named(re.split(r"[.;](?:\s|$)|\n", note[m.end():], maxsplit=1)[0], True)
            reposted_as |= named
            reposted_reqs |= named_reqs
        note_ids |= reposted_as
        return cls(job, companies(job), titles, own | note_ids, reqs | note_reqs | reposted_reqs, note_ids - own,
                   reposted_as)

    @property
    def own_reqs(self) -> set[str]:
        """The reqs the posting itself shows (not the ones its note names, which a repost changes)."""
        return self.reqs - self.note_ids

    @property
    def own_ids(self) -> set[str]:
        """The ids the posting itself goes by (its link, posting id and reqs), not the ones its note names."""
        return self.ids - self.note_ids


def _named(text: str, manual: bool) -> tuple[set[str], set[str]]:
    """The ids a note names, and the ones of them that are reqs: reqs in words, Avature postings, and (for a job
    added by hand) the real posting's link."""
    reqs = _text_reqs(text) | ({_norm_id(a or b) for a, b in _DETAIL_ID.findall(text)} - {""})
    ids = set(reqs)
    for url in _URL.findall(text) if manual else []:
        if found := _link_id(url):
            ids.add(found[1])
            if found[0] in _REQ_BOARDS:
                reqs.add(found[1])
    return ids, reqs


def same_opening(a: Signature, b: Signature) -> str | None:
    """Why two jobs are the same opening ("same req 482913", "reposted as req 61542", "same title"), or None when
    they aren't. "reposted": one's note says it was reposted as an id the other posting goes by."""
    if a.job.key == b.job.key or not (a.companies & b.companies):
        return None
    if shared := a.ids & b.ids:
        if again := sorted((a.reposted_as & b.own_ids) | (b.reposted_as & a.own_ids)):
            return f"reposted as req {again[0]}"
        if a.own_reqs and b.own_reqs and not a.own_reqs & b.own_reqs:
            return None  # each posted under its own req: a note naming the other's is about a second opening
        first = sorted(shared)[0]
        return f"same req {first}" if shared & (a.reqs | b.reqs) else f"same posting id {first}"
    if not any(t == u and len(t.split()) >= 2 and not (x and y and x != y)  # "Senior" and "Staff": two openings
               for t, x in a.titles for u, y in b.titles):
        return None
    if a.own_reqs and b.own_reqs:
        return None  # different reqs: two openings with one title (a note's reqs may be a repost's)
    if a.job.source == b.job.source != MANUAL and a.job.company == b.job.company:
        return None  # two postings on one board: it lists them apart
    return SAME_TITLE


@dataclass
class Match:
    """A job the person already did something with that another one is (maybe) the same opening as. Nothing is
    hidden for it: the other job is shown with `label` (a badge) and `line` (the warning)."""
    other: Job
    record: dict
    why: str
    old_req: str = ""  # for a repost: the req applied to before, when the old job names just one other
    # The same opening, applied to and ended (rejected, withdrawn), seen again after it ended: a req put on hold
    # and reopened. Worth hearing about whatever date the posting shows (some boards keep the first one).
    back: bool = False
    level_apart: bool = False  # a title-only match whose titles differ by level ("Senior" on one alone)

    @property
    def status(self) -> str:
        return self.record["status"]

    @property
    def applied(self) -> bool:
        return self.status in STAGES

    @property
    def day(self) -> str:
        """The day applied for an application, else the day it got its status."""
        return (self.record.get("applied_at") if self.applied else None) or local_day(self.record.get("status_at"))

    @property
    def strong(self) -> bool:
        """Matched by an id: the same opening. A title alone only says it may be (a board can post one title
        many times, one per opening)."""
        return self.why != SAME_TITLE

    @property
    def reposted(self) -> bool:
        """The same opening posted again under a new req: an application may or may not carry over."""
        return self.why.startswith("reposted")

    @property
    def label(self) -> str:
        """A few words for a badge: "Already applied 2026-02-11", "Reposted: you applied 2026-03-02 (old req
        200431)", "Possible duplicate of your 2026-03-02 application: check it's a different opening"."""
        later = f", now {self.status}" if self.applied and self.status != "applied" else ""
        if not self.strong:
            what = {"queued": f"a job you queued {self.day}", "skipped": f"a job you skipped {self.day}",
                    "snoozed": f"a job you snoozed {self.day}"}.get(self.status, f"your {self.day} application{later}")
            return f"Possible duplicate of {what}" + (": check it's a different opening"
                                                       if self.status != "skipped" else "")
        if self.back:
            return f"Open again: you applied {self.day}, now {self.status}"
        if self.applied and self.reposted:
            return f"Reposted: you applied {self.day}{later}" + (f" (old req {self.old_req})" if self.old_req else "")
        if self.applied:
            return f"Already applied {self.day}{later}"
        return {"queued": f"Already queued {self.day}", "snoozed": f"Snoozed {self.day}"}.get(
            self.status, f"Skipped before {self.day}")

    @property
    def line(self) -> str:
        """The warning, in one line: the label, the job it matches and why, and what to do."""
        o = self.other
        if not self.strong:
            head = self.label.removesuffix(": check it's a different opening")
            tail = ": check it's a different opening" if self.status != "skipped" else ""
            alike = "same title but for the level" if self.level_apart else "same title"
            return f"{head}, {o.title} ({o.key}; {alike}){tail}"
        todo = self._todo
        return f"{self.label}: same opening as {o.title} ({o.key}; {self.why}). {todo[0].upper()}{todo[1:]}"

    @property
    def _todo(self) -> str:
        return ("ask the recruiter whether your earlier loop carries over, or apply again" if self.back else
                "check whether that application carries over before applying again" if self.applied and
                self.reposted else "don't apply or ask for a referral again" if self.applied else
                "don't queue it twice" if self.status == "queued" else
                "it comes back when the other roles there are settled" if self.status == "snoozed"
                else "you skipped it then")

    @property
    def plain(self) -> str:
        """The warning in plain words, for a card's Note row and the written report: `line` without the other job's
        key and the matching id ("Already queued 2026-11-25: same opening as Data Engineer. Don't queue it twice.").
        `line` keeps both, for a tooltip and for tools that need them."""
        o = self.other
        if not self.strong:
            head = self.label.removesuffix(": check it's a different opening")
            alike = "only the level differs from" if self.level_apart else "same title as"
            return f"{head}: {alike} {o.title}." + (" Check it's a different opening."
                                                    if self.status != "skipped" else "")
        todo = self._todo
        return f"{self.label}: same opening as {o.title}. {todo[0].upper()}{todo[1:]}."

    def to_dict(self) -> dict:
        return {"key": self.other.key, "title": self.other.title, "company": self.other.display_company,
                "status": self.status, "date": self.day, "why": self.why, "strong": self.strong,
                "reposted": self.reposted, "back": self.back, "label": self.label, "text": self.line,
                "note": self.plain}


_RANK = {**{s: 0 for s in STAGES}, "queued": 1, "snoozed": 1, "skipped": 2}


def _order(rec: dict) -> int:
    return _RANK.get(rec["status"], 3)


class Index:
    """The jobs acted on (queued, applied or later, skipped; closed ones too), by company, to check others against.
    Build it once for a batch of jobs. `near`: (job, record) of one job to check: only the jobs at its company (and
    the one it was pinned to) are read, which is all its match looks at, and the posting text of the rest isn't."""

    def __init__(self, store: Store, near: tuple[Job, dict] | None = None):
        self.by_company: dict[str, list[tuple[Signature, dict]]] = {}
        self.records: dict[str, tuple[Signature, dict]] = {}
        if near:
            job, rec = near
            wanted, pinned = companies(job), rec.get("duplicate_of")
            rows = store.jobs_with_keys([k for k, source, board, name in store.company_names(ACTED, True)
                                         if k == pinned or company_names(source, board, name) & wanted])
        else:
            rows = store.jobs(ACTED, include_closed=True)
        for job, rec in rows:
            entry = (Signature.of(job, rec.get("note")), rec)
            self.records[job.key] = entry
            for name in entry[0].companies:
                self.by_company.setdefault(name, []).append(entry)

    def at(self, names: set[str]) -> list[tuple[Signature, dict]]:
        """The jobs acted on at a company that goes by any of these names, each once."""
        return list({sig.job.key: (sig, rec) for n in names for sig, rec in self.by_company.get(n, [])}.values())

    def match(self, job: Job, record: dict | None = None) -> Match | None:
        """The job acted on that this one matches best: the same opening (by an id) before a title alone, then an
        application before a queued job before a skipped one, the latest first. The one recorded when the job
        came in (`duplicate_of`) counts first, while it's still acted on."""
        record = record or {}
        pinned = self.records.get(record.get("duplicate_of") or "")
        others = self.at(companies(job))
        if not (pinned or others):
            return None
        sig = Signature.of(job, record.get("note"))
        if pinned and pinned[0].job.key != job.key:
            why = same_opening(sig, pinned[0])
            why = why if why and why != SAME_TITLE else "matched when it came in"
            return _back(Match(pinned[0].job, pinned[1], why, _old_req(sig, pinned[0], why)), record)
        found = [Match(other.job, rec, why, _old_req(sig, other, why),
                       level_apart=why == SAME_TITLE and _level_apart(sig, other))
                 for other, rec in others if (why := same_opening(sig, other))]
        found.sort(key=lambda m: m.record.get("status_at") or "", reverse=True)
        found.sort(key=lambda m: (not m.strong, _RANK[m.status]))  # stable: the latest first within each
        return _back(found[0], record) if found else None


def _level_apart(a: Signature, b: Signature) -> bool:
    """Whether two jobs matched by title alone say different levels: no title they go by is the same, level and all."""
    return not any(t == u for t in a.titles for u in b.titles)


def _back(m: Match, record: dict) -> Match:
    """Mark the match `back` when it's the same opening, its application ended, and this posting (its `record`)
    was first seen after that."""
    seen, ended = record.get("first_seen") or "", m.record.get("status_at") or ""
    m.back = m.strong and m.status in ENDED and bool(seen and ended) and seen > ended
    return m


def _old_req(new: Signature, old: Signature, why: str) -> str:
    """For a repost, the req applied to before: the one req the old job goes by that's neither the new posting's
    nor one it was reposted as, when there's just one."""
    left = old.reqs - new.ids - old.reposted_as if why.startswith("reposted") else set()
    return next(iter(left)) if len(left) == 1 else ""


def record(store: Store, jobs: list[Job], index: Index | None = None) -> dict[str, Match]:
    """Check jobs that just came in against the ones acted on. The same opening (matched by an id) is recorded on
    the new job (`duplicate_of`); a title alone isn't. Returns every match, possible ones too, by the new job's
    key."""
    index = index or Index(store)
    found = {}
    for job in jobs:
        if m := index.match(job):
            if m.strong:
                store.set_duplicate(job.key, m.other.key)
            found[job.key] = m
    return found


def check(store: Store, key: str, index: Index | None = None) -> Match | None:
    """The job acted on that a tracked job (by key) matches, if any (see Index.match)."""
    job, rec = store.find(key)
    return (index or Index(store, near=(job, rec))).match(job, rec)


@dataclass
class Pair:
    a: Job          # the one acted on (or acted on further: an application before a queued job)
    a_record: dict
    b: Job
    b_record: dict
    why: str

    @property
    def strong(self) -> bool:
        return self.why != SAME_TITLE


def pairs(store: Store, strong_only: bool = False) -> list[Pair]:
    """Every pair of tracked jobs that match where at least one was acted on (queued, applied or later, skipped),
    open or closed: the same opening first, then the possible ones (same title); applications before queued jobs
    before skipped ones within each. Changes nothing."""
    index = Index(store)
    out: dict[frozenset, Pair] = {}
    for job, rec in store.iter_jobs(include_closed=True):
        if not (names := companies(job)) or not any(n in index.by_company for n in names):
            continue
        sig = Signature.of(job, rec.get("note"))
        for other, orec in index.at(names):
            k = frozenset((job.key, other.job.key))
            if k in out or not (why := same_opening(sig, other)) or (strong_only and why == SAME_TITLE):
                continue
            first, second = ((other.job, orec), (job, rec)) if _order(orec) <= _order(rec) else \
                ((job, rec), (other.job, orec))
            out[k] = Pair(first[0], first[1], second[0], second[1], why)
    return sorted(out.values(), key=lambda p: (not p.strong, _order(p.a_record), _order(p.b_record),
                                               p.a.display_company.lower(), p.a.key, p.b.key))


def day_of(rec: dict) -> str:
    """The day that goes with a job's status: applied for an application, else when it got its status."""
    return (rec.get("applied_at") if rec["status"] in STAGES else None) or \
        local_day(rec.get("status_at") or rec.get("first_seen"))


def pair_dict(p: Pair) -> dict:
    """A pair for find_duplicates: why, whether it's the same opening (strong) or possibly (a title alone), and
    both jobs, the one acted on (or acted on further) first."""
    def side(j: Job, r: dict) -> dict:
        return {"key": j.key, "company": j.display_company, "title": j.title, "status": r["status"],
                "date": day_of(r), "closed": bool(r.get("closed"))}
    return {"why": p.why, "strong": p.strong, "jobs": [side(p.a, p.a_record), side(p.b, p.b_record)]}


def pairs_text(found: list[Pair]) -> str:
    """`jobwatch dupes`: each pair, with both jobs' status, day and key, and why they match."""
    if not found:
        return "No duplicates: no tracked job matches one you queued, applied to or skipped."
    out = []
    for p in found:
        kind = "same opening" if p.strong else "possibly the same opening: check it's a different one"
        out.append(f"{p.a.display_company}: {kind} ({p.why})")
        for j, r in ((p.a, p.a_record), (p.b, p.b_record)):
            closed = " [closed]" if r.get("closed") else ""
            out.append(f"  {r['status']:12} {day_of(r):10}  {j.title}{closed}  `{j.key}`")
    strong = sum(p.strong for p in found)
    out.append(f"\n{strong} the same opening, {len(found) - strong} possibly (same title). Nothing was changed: skip "
               "the one you don't need with `jobwatch mark skipped <key>`.")
    return "\n".join(out)


def excluded_company(job: Job, names: list[str]) -> str | None:
    """Which of the names left out the job's company goes by (companies), as written; None if none."""
    if not names:
        return None
    mine = companies(job) | {company_key(job.agency)} - {""}  # a firm left out leaves out what comes through it
    return next((n for n in names if company_key(str(n)) in mine), None)
