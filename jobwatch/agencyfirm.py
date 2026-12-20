"""Whether a posting is a staffing or recruiting agency's: the company's name, the wording only an agency uses, and
the person's own marks. A tag and a warning, never a filter (filters.py re-exports these names)."""

from __future__ import annotations

import hashlib
import re

from . import intermediary
from .dupes import company_key, excluded_company
from .models import Job

STAFFING_WARNING = "staffing firm: ask the client's name, and full-time vs contract (W-2, C2C)"

# What only an agency's posting says: it speaks for a client, names the contract terms agencies sell, or says the
# company is an agency. "Staffing agency" or "talent solutions" alone say nothing: an employer turns agencies away in
# those words, asks for time at one, or has a team of that name.
_AGENCY_PHRASE = re.compile(
    r"(?P<behalf>on behalf of (?:our|its|their) client)|our client(?: is (?:seeking|looking|hiring)|,? an?\b)|"
    r"\bfor our client,? we are (?:seeking|looking|hiring)|"
    r"\bfor our client(?: in [\w ]{1,30})?,\s*an? (?:\w+ ){0,3}leader in the [^.\n]{1,60}\bspace\b|"
    r"(?P<terms>(?<![\w-])c2c\b|corp(?:oration)?[- ]to[- ]corp(?:oration)?|\bw-?2 (?:contract|only|or c2c)|"
    r"contract[- ]to[- ]hire)|"
    r"(?:we are|we['’]re|\bis) an? (?:[\w-]+ ){0,3}(?:staffing|recruiting) (?:firm|agency|company)|"
    r"\bas an? (?:[\w-]+ ){0,3}(?:staffing|recruiting) (?:firm|agency), (?:we|our)\b|"
    r"\((?:an? )?(?:staffing|recruiting) (?:firm|agency)\)|"
    r"\b(?:staffing|talent) solutions(?:,? (?:inc|llc|ltd)\b| (?:firm|company|provider|agency)\b|"
    r"[^.\n]{0,40}\b(?:connects|matches|places)\b[^.\n]{0,60}\b(?:employers|clients|companies)\b)|"
    r"(?:\bwe (?:provide|offer|deliver|speciali[sz]e in)|\bspeciali[sz]es in(?: providing)?|\bprovider of)"
    r"(?: [\w&/-]+,?){0,5}? (?:staffing|talent) solutions\b", re.I)
_CLAUSE_END = re.compile(r"[.;!?\n]|\bbut\b")
# Terms a posting turns away ("No agencies or C2C", "C2C arrangements are not accepted").
_REFUSED_BEFORE = re.compile(r"\b(?:no|not|cannot|unable)\b|n['’]t\b", re.I)
_CHIP = re.compile(r"\b(?:chip|die)[- ]to[- ](?:chip|die)\b|\b(?:PCIe|NVLink|SerDes)\b", re.I)  # a chip's C2C link
# C2C is also a finance process ("Contract to Cash") and a kind of market: beside these words, with no word of
# employment terms, it isn't corp-to-corp ("Billing Specialist (C2C)").
_PROCESS = re.compile(r"\b(?:billing|invoic\w*|cash|collections?|receivables?|payments?|order[- ]to|quote[- ]to|"
                      r"commerce|marketplaces?|consumers?|customers?)\b", re.I)
_TERMS = re.compile(r"\b(?:w-?2|1099|corp|rates?|consultants?|candidates?)\b", re.I)
_REFUSED_AFTER = re.compile(r"(?:\b(?:not|never)|n['’]t)\s+(?:be(?:ing)?\s+)?(?:accepted|available|considered|"
                            r"eligible|offered|supported|permitted|allowed|an option)\b", re.I)
_HIRING = re.compile(r"\b(?:hir|recruit|seek|search|looking|position|role|opening|opportunit|candidate)", re.I)
# Names that are an agency's alone, and ones (Talent, Solutions...) that any company might have.
_AGENCY_NAME = re.compile(r"\b(?:staffing|recruiting|recruitment)(?: (?:group|inc\.?|llc|solutions))?$|"
                          r"^(?:the )?ladders(?:,? (?:inc|llc)\.?)?$", re.I)  # Ladders doesn't name its clients
_MAYBE_AGENCY_NAME = re.compile(r"\b(?:talent|consulting group|solutions)$", re.I)
_CONTRACT_WORDS = re.compile(r"\bstaffing\b|\bcontract\b|\bclient\b", re.I)


STAFFING_TAG = "Staffing firm"
# What the tag says it rests on, for its tooltip: the person's own mark, or the guess below.
STAFFING_MARKED = "marked"
STAFFING_GUESSED = "guessed"
STAFFING_VIA = "via"  # the end client is named; the firm it came through is kept on the job (`jobwatch client`)
STAFFING_WHY = {STAFFING_MARKED: "Marked by you as a staffing firm.",
                STAFFING_VIA: "Found through a staffing firm: the end client is named, the firm is in the title "
                              "(via ...).",
                STAFFING_GUESSED: "Guessed from the posting (the company's name, or wording such as “our client” or "
                                  "C2C). Mark the company as a staffing firm to be sure."}


def marked_staffing(job: Job, names: list[str] | tuple[str, ...] = ()) -> str | None:
    """Which of the companies marked as staffing firms (the watchlist's staffing_firms) the job's company goes by, as
    written; None if none. Matched on the normalised name, like exclude_companies (case, punctuation, "Inc." aside)."""
    return excluded_company(job, list(names))


def staffing_evidence(job: Job) -> tuple[str, str, str] | None:
    """What a guess that the posting is an agency's rests on: (rule, the wording that matched, the text around it).
    The rule is "text" (what only an agency's posting says), "name" (a name that is an agency's alone) or "name and
    text" (an ambiguous name, with a contract word in the posting). None: no guess."""
    name = job.display_company.strip()
    text = f"{job.listed_title}\n{job.description}"
    if m := intermediary.opening(job.description):
        return "text", " ".join(m.group(0).split()), _around(job.description, m)
    if m := _agency_wording(text):
        return "text", " ".join(m.group(0).split()), _around(text, m)
    if m := _AGENCY_NAME.search(name):
        return "name", m.group(0), name
    if _MAYBE_AGENCY_NAME.search(name) and (m := _CONTRACT_WORDS.search(text)):
        return "name and text", m.group(0), _around(text, m)
    return None


class _Hit:
    """What of a regex match the callers read (group(0), start, end), without the text the match holds on to."""
    __slots__ = ("_end", "_start", "_text")

    def __init__(self, text: str, start: int, end: int):
        self._text, self._start, self._end = text, start, end

    def group(self, _: int = 0) -> str:
        return self._text

    def start(self) -> int:
        return self._start

    def end(self) -> int:
        return self._end


_WORDING_KEPT: dict[bytes, tuple[str, int, int] | None] = {}   # a posting's digest -> where the wording is, if any
_WORDING_MOST = 200_000   # postings remembered (about 100 bytes each); the table is emptied when it is full


def _agency_wording(text: str) -> _Hit | None:
    """_scan_agency_wording, each posting scanned once: its answer is kept by a digest of the text, since the scan
    (a regex over the whole posting and a look around each match) is most of the time the scorer's line takes when
    it is worked out again after every write, for every job Today could list."""
    digest = hashlib.blake2b(text.encode("utf-8", "replace"), digest_size=16).digest()
    if digest not in _WORDING_KEPT:
        if len(_WORDING_KEPT) >= _WORDING_MOST:
            _WORDING_KEPT.clear()
        m = _scan_agency_wording(text)
        _WORDING_KEPT[digest] = (m.group(0), m.start(), m.end()) if m else None
    found = _WORDING_KEPT[digest]
    return _Hit(*found) if found else None


def _scan_agency_wording(text: str) -> re.Match | None:
    """The first wording in a posting that only an agency's would use (_AGENCY_PHRASE). Not counted: contract terms
    the posting turns away ("No C2C"), a chip's C2C link, a finance process's C2C, and "on behalf of our client"
    said of work done for clients, not of hiring."""
    for m in _AGENCY_PHRASE.finditer(text):
        before = _CLAUSE_END.split(text[max(0, m.start() - 80):m.start()])[-1]
        after = _CLAUSE_END.split(text[m.end():m.end() + 80])[0]
        if m["terms"] and (_REFUSED_BEFORE.search(before) or _REFUSED_AFTER.search(after)
                           or _CHIP.search(f"{before} {after}")):
            continue
        near = f"{before} {after}"
        if m["terms"] and m["terms"].lower() == "c2c" and _PROCESS.search(near) and not _TERMS.search(near):
            continue
        if m["behalf"] and before.strip(" \t*•·-–\"'(") and not _HIRING.search(f"{before} {after}"):
            continue
        return m
    return None


def _around(text: str, m: re.Match, side: int = 80) -> str:
    """A match with up to `side` characters of the text on each side of it, on one line."""
    return " ".join(text[max(0, m.start() - side):m.end() + side].split())


def guessed_staffing(job: Job) -> bool:
    """True when the posting looks like an agency's, by its text or its company's name alone (see staffing_firm)."""
    return staffing_evidence(job) is not None


def staffing_source(job: Job, names: list[str] | tuple[str, ...] = (),
                    cleared: list[str] | tuple[str, ...] = ()) -> str | None:
    """Why the job counts as a staffing firm's: "marked" (its company is on the staffing_firms you keep), "via" (its
    end client was named and the firm kept on the job: Job.agency), "guessed" (the posting looks like an agency's:
    staffing_firm) or None. A job with its client named is "via" the firm (its board name is the firm's, so only a
    mark of the client's own name makes it "marked"); otherwise a mark wins over a guess. No guess is made for a
    company on `cleared` (not_staffing_firms: you said it isn't one)."""
    if job.agency:
        mine = company_key(job.display_company)
        return STAFFING_MARKED if any(company_key(str(n)) == mine for n in names) else STAFFING_VIA
    if marked_staffing(job, names):
        return STAFFING_MARKED
    return STAFFING_GUESSED if not excluded_company(job, list(cleared)) and guessed_staffing(job) else None


def staffing_label(kind: str | None, agency: str = "") -> str:
    """What the staffing tag reads: "Staffing firm", or "via Initech Staffing" for a job whose client is named."""
    return f"via {agency}" if kind == STAFFING_VIA and agency else STAFFING_TAG


def staffing_warning(kind: str | None, agency: str = "") -> str:
    """The warning for a staffing firm's job (STAFFING_WARNING), or, once its client is named, only what is left to
    ask: "via Initech Staffing: ask full-time vs contract (W-2, C2C)"."""
    if kind == STAFFING_VIA and agency:
        return f"via {agency}: ask full-time vs contract (W-2, C2C)"
    return STAFFING_WARNING


def staffing_firm(job: Job, names: list[str] | tuple[str, ...] = (),
                  cleared: list[str] | tuple[str, ...] = ()) -> str | None:
    """The warning for a posting from a staffing or recruiting agency (never a filter: it stays visible), or None.
    A company you marked (`names`, the watchlist's staffing_firms) always counts. Otherwise, sure signs: the text
    speaks for "our client", or says C2C, W2 contract, contract-to-hire, or that the company is a staffing firm; or
    a name ending in Staffing/Recruiting. A name ending in Talent, Solutions or Consulting Group counts only with
    the word staffing, contract or client in the text. One "contract" elsewhere, or a big employer's "Talent
    Acquisition" team, says nothing."""
    return staffing_warning(kind, job.agency) if (kind := staffing_source(job, names, cleared)) else None


def agency_name(name: str) -> bool:
    """True for a name that is an agency's alone (see staffing_firm): Ladders, or ending in Staffing or Recruiting."""
    return bool(_AGENCY_NAME.search(name.strip()))
