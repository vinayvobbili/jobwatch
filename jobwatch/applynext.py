"""Apply next: the order to apply to the queued jobs in, and why each one is where it is.

An order, not a go: nothing here changes who is queued or any status, and it never blocks an application. Every job
gets its reasons, said in plain words, and the order is a plain comparison of those reasons in this priority, never a
hidden score:

  1. Referral: a job where you know someone goes first, so you can ask for the referral before you apply. Only a
     contact you messaged in the past apply_next.referral_days days counts (365 unless the watchlist says
     otherwise; someone added by hand counts from the day you added them; 0 counts everyone), the others are only
     said ("You know 12 people there, none recently contacted"). More people first, then the closest tie
     (contacts.strength), then the more recent message.
  2. Location: a place that works for you (remote, or one of filters.locations: watch.place_problem, the check
     behind the card's "location: ..." warning) before one that needs an exception. Never left out: an exception
     can be asked for. It sits right after the referral, so a place problem outranks freshness, pay and fit.
  3. Staffing firm: a job from one (a company you marked in staffing_firms, or one jobwatch guesses from the posting:
     filters.staffing_source) goes after the jobs of other companies that are equal so far. It is flagged "staffing
     firm: ask the client's name" and never left out: a staffing firm's job can be a good one.
  4. Freshness: newer postings first, in bands (3, 7, 14, 30 and 60 days): the first days get the most looks. A
     posting with no date counts as two weeks old (never fresh), by when jobwatch first saw it past a month.
  5. Value if offered: the posted pay against pay.floor (or the watchlist's filters.min_salary), then the fit score,
     then the fewest hard gaps, then the fewest must-have gaps.
  6. Ties: the newer posting, then the key.

Two things sit apart from that, below the other jobs (each group follows the same rules inside): a weak role (no fit
score, or under STRONG_FIT) at a company where you already have an application in flight, applied to BUSY roles this
past week or were turned down TURNED_DOWN times after a call in the past 6 months is flagged and held back
(advice.History is the company logic the card's advice uses; a strong fit there is only flagged; rejections with no
call on record only add "find a referral first"), and last of all a posting that may have closed (found closed
once) or is over OLD_DAYS days old and not known to be open, flagged "check it is still open". An old posting is known
to be open when its company's board was read within LISTED_DAYS days and that read listed it (still_listed): it keeps
its place by the rules above, with its age ("posted 77 days ago") as one of its reasons and no flag.

Not now, with the reason, and left out of the order: a posting that is closed, the same opening as one you
already applied to, skipped or queued earlier (a possible duplicate of an application too), a job whose note says
it is out of the queue or on hold ("2026-11-02: Out of the queue ..."; a later "Back in the queue" lifts it), a job
at a company whose limit on applications is used up until the day the next one opens (applylimit.py), a job at a
company with an application from the past IN_FLIGHT_DAYS still open and unanswered (History.in_flight_lately), and a
job whose posting states a must-have your own files say you'd answer No to (knockout.py), unless you chose to apply
anyway.

There is no switch for pausing applications: the pace setting is advice, so no banner is shown for one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from . import applylimit, knockout, rolespread
from .advice import BUSY, IN_FLIGHT_DAYS, TURNED_DOWN, WEEK, History
from .config import ApplyNext, Config
from .contacts import last_contact
from .filters import STAFFING_VIA, STAFFING_WARNING, kept_open
from .store import STAGES, Store, closed_state
from .watch import STRONG_FIT, Entry, place_problem, plural

TOP = 5            # the jobs `jobwatch queue` names first
OLD_DAYS = 60      # a posting this old (or older) may be gone: check it is still open
LISTED_DAYS = 3    # a board read this recently (and listing the posting) says it is still open
# A board's sync stamps each listed job's last_seen, then the fetch records the read (board_checks.read_at) a little
# later (after the mailbox and the daily posting checks): a job that read listed was stamped at most this long before
# it, never after.
SYNC_SLACK = timedelta(hours=6)
BANDS = (3, 7, 14, 30, OLD_DAYS)  # freshness bands, in days: up to 3, up to 7, ...
UNKNOWN_BAND = 2   # a posting with no date sorts with the 8-14 day band (never fresh)
NORMAL, HELD_BACK, CHECK = 0, 1, 2  # the groups: everything else, a weak role at a busy company, a posting to check
STAFFING_FLAG = STAFFING_WARNING.split(",")[0]  # "staffing firm: ask the client's name"

HOLD = re.compile(r"out of the queue|on hold|hold off", re.I)       # a note line that takes a job out for now
RELEASE = re.compile(r"back in the queue|back in queue|in the queue again|off hold|resume applying", re.I)
# A line that starts with HOLD, UNHOLD or HOLD LIFTED says it outright, whatever else it says (the page reads the same
# words: static/page/note-hold.js).
LIFTED = re.compile(r"(?:un-?hold|hold\s+lifted)\b", re.I)
STARTS_HOLD = re.compile(r"hold\b", re.I)
# the words a reason drops when shown after "On hold" ("HOLD: ...", "On hold ..."; "Hold off until May" keeps its own)
HOLD_WORD = re.compile(r"^(?:on\s+hold\b|hold\b(?!\s+off))\s*[:,.–—-]*\s*", re.I)
NOTE_LINE = re.compile(r"^(?:(\d{4}-\d{2}-\d{2})(?!\d)\s*[:–—-]?\s*)?(.*)$", re.S)  # (day, the rest)
# where a note's lines start (Store.add_note), and a dated HOLD or UNHOLD written without the colon
DATED = re.compile(r"(?=\b\d{4}-\d{2}-\d{2}(?::\s|\s+(?:un-?)?hold\b))", re.I)


@dataclass
class Reason:
    rule: str   # referral, fresh, pay, fit, gaps (why it is here) or open, company, cold, duplicate, held (to look at
    #             first; cold: rejections with no call there, so find a referral first)
    text: str
    age: bool = False  # the posting's age ("posted 4 days ago"): the Queue card's meta line already shows it
    fit: bool = False  # the fit number ("fit 83"): the Queue card's score ring already shows it
    musthaves: bool = False  # "2 must-have gaps": the card's "must-haves 8/10" line (shown with a score) says it
    keys: list[str] = field(default_factory=list)  # the jobs its number counts ("2 applications ..."): the page links
    # the words naming one of those ("your Platform Engineer application") and its key: the page links them instead
    named: tuple[str, str] | None = None

    def to_dict(self) -> dict:
        return {"rule": self.rule, "text": self.text, **({"keys": self.keys} if self.keys else {}),
                **({"named": self.named[0], "named_key": self.named[1]} if self.named else {})}


@dataclass
class Pick:
    entry: Entry
    reasons: list[Reason] = field(default_factory=list)  # why it is here, in priority order
    flags: list[Reason] = field(default_factory=list)    # what to look at first
    rank: int | None = None                              # 1 for the job to apply to first; None when not now
    not_now: str = ""                                    # why it is left out of the order
    group: int = NORMAL
    key: tuple = ()                                      # what it was sorted by
    hold: str = ""  # why to hold off there for now (History.hold_for_rejections, else History.scattered)
    limit: dict | None = None  # the company's limit on applications and how it stands (applylimit.Standing.to_dict)

    @property
    def line(self) -> str:
        """One plain line: "You know 3 people there; posted 4 days ago; pay above your floor; fit 94". A job that is
        not now says why instead."""
        if self.not_now:
            return self.not_now
        text = "; ".join(r.text for r in [*self.reasons, *self.flags])
        return text[:1].upper() + text[1:]

    @property
    def card_reasons(self) -> list[Reason]:
        """The reasons for a page card, which has the posting's age in its meta line right above, the fit in its score
        ring and the must-haves met in a line of its own: all but those (hard gaps, which it doesn't say, stay)."""
        return [r for r in self.reasons if not (r.age or r.fit or r.musthaves)]

    def to_dict(self) -> dict:
        return {"rank": self.rank, "not_now": self.not_now or None, "line": self.line,
                "reasons": [r.to_dict() for r in self.reasons], "flags": [r.to_dict() for r in self.flags],
                "card_reasons": [r.to_dict() for r in self.card_reasons], "limit": self.limit}


@dataclass
class Order:
    ranked: list[Pick]    # apply to the first one first
    not_now: list[Pick]   # left out of the order, each with its reason

    @property
    def picks(self) -> list[Pick]:
        """Every job: the order, then the ones not now."""
        return [*self.ranked, *self.not_now]

    def top(self, n: int = TOP) -> list[Pick]:
        return self.ranked[:n]

    def by_key(self) -> dict[str, Pick]:
        return {p.entry.job.key: p for p in self.picks}


def _stamp(text: str | None) -> datetime | None:
    if not text:
        return None
    when = datetime.fromisoformat(text)
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _basis(entry: Entry) -> datetime | None:
    """When the posting went up, else when jobwatch first saw it."""
    return entry.job.posted or _stamp(entry.record.get("first_seen"))


def still_listed(entry: Entry, checks: dict[str, dict], watched: set[str], now: datetime) -> bool:
    """Whether the posting is known to be open: its company's board is watched (and is one company's own board: a
    thread of many companies' posts is not), that board was read within LISTED_DAYS days (board_checks.read_at), and
    that read listed the posting: its last_seen (store.sync stamps every listed job; store.keep stamps one added by
    hand or read from a link, and that is not a listing) falls just before that read. A job added after the board's
    last read, seen on an older read, alert-only, or from a board that is not watched is not known to be open."""
    job, rec = entry.job, entry.record
    name = f"{job.source}:{job.company}"
    if name not in watched or not kept_open(job) or closed_state(rec):
        return False
    read, seen = _stamp((checks.get(name) or {}).get("read_at")), _stamp(rec.get("last_seen"))
    return bool(read and seen and now - read <= timedelta(days=LISTED_DAYS) and read - SYNC_SLACK <= seen <= read)


def _band(days: int) -> int:
    return next((i for i, edge in enumerate(BANDS) if days <= edge), len(BANDS))


def _ago(days: int) -> str:
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


def held(note: str | None) -> str:
    """What the job's note says about being out of the queue now: the line that took it out ("Out of the queue 11/2:
    ... Next slot ~12/27."), or "" when the latest such line was lifted or there is none."""
    return _holding(note)[1]


def hold(note: str | None) -> dict | None:
    """The hold in force as the page and the order say it, {"day": the line's date or "", "text": its reason without
    the word HOLD, "" when none was given}, or None when nothing holds the job."""
    day, why = _holding(note)
    return {"day": day, "text": HOLD_WORD.sub("", why)} if why else None


def _holding(note: str | None) -> tuple[str, str]:
    """(day, line) of the note line holding the job now, ("", "") when none does."""
    found = ("", "")
    for line in DATED.split(note or ""):
        day, text = NOTE_LINE.match(line.strip()).groups()
        text = text.strip()
        if LIFTED.match(text):
            found = ("", "")
        elif STARTS_HOLD.match(text) or HOLD.search(text):
            found = (day or "", text)
        elif RELEASE.search(text):
            found = ("", "")
    return found


def _recent(people: list[dict], setting: ApplyNext, today: date) -> list[dict]:
    """The contacts that count as a referral: messaged within referral_days days (0: all of them)."""
    if not setting.referral_days:
        return list(people)
    return [p for p in people if (last := last_contact(p)) and (today - last).days <= setting.referral_days]


def _referral(people: list[dict], recent: list[dict]) -> Reason | None:
    """"You know 3 people there" (all recent), "..., 1 recently contacted", or "..., none recently contacted" (said, but
    no boost: its rule is "known")."""
    if not people:
        return None
    text = f"You know {len(people)} {'person' if len(people) == 1 else 'people'} there"
    if len(recent) == len(people):
        return Reason("referral", text)
    return Reason("referral", f"{text}, {len(recent)} recently contacted") if recent \
        else Reason("known", f"{text}, none recently contacted")


def _freshness(entry: Entry, now: datetime) -> tuple[int, Reason | None, int | None]:
    """(band, the reason, the posting's age in days or None when it has no date)."""
    job = entry.job
    if job.posted:
        age = job.age_days(now)
        text = f"posted {'about ' if job.posted_approx and age else ''}{_ago(age)}"
        return _band(age), Reason("fresh", text, age=True), age
    seen = _stamp(entry.record.get("first_seen"))
    tracked = max(0, (now - seen).days) if seen else 0
    band = UNKNOWN_BAND if tracked <= BANDS[3] else len(BANDS) - 1
    return band, Reason("fresh", "posting date unknown", age=True), None  # the card's meta line says "date unknown"


def _pay(entry: Entry, floor: int) -> tuple[int, Reason | None]:
    """(3 the low end reaches the floor, 2 the range reaches it, 1 no pay posted or no floor set, 0 under it)."""
    if not floor:
        return 1, None
    job = entry.job
    low, top = job.salary_min, job.salary_max or job.salary_min
    if not top:
        return 1, Reason("pay", "pay not posted")
    if low and low >= floor:
        return 3, Reason("pay", "pay above your floor")
    if top >= floor:
        return 2, Reason("pay", "pay range reaches your floor")
    return 0, Reason("pay", "pay under your floor")


def _weak(entry: Entry) -> bool:
    fit = entry.fit
    if not fit or fit.get("score") is None or fit["score"] < STRONG_FIT:
        return True
    total = fit.get("must_haves_total") or 0
    return bool(total) and fit.get("must_haves_met", 0) * 2 < total


def _company(entry: Entry, history: History) -> list[Reason]:
    """What the company already has from you that speaks against this role: applications in progress it is scattered
    from (History.scattered; a related role within a level of one is no concern, nor a role only queued there), a
    busy week, rejections."""
    name = entry.job.display_company
    out = []
    if spread := history.scattered(entry):
        out.append(Reason("company", spread.why(name), keys=spread.keys, named=(spread.named, spread.key)))
    if (n := history.applied_lately(entry)) >= BUSY:
        out.append(Reason("company", f"you applied to {plural(n, 'role')} at {name} this past week"))
    if held := history.hold_for_rejections(entry):
        out.append(Reason("company", held, keys=history.turned_down_keys(entry)))
    return out


def _excluded(entry: Entry) -> str:
    """Why this job is not in the order now, or "" when it is."""
    rec, d = entry.record, entry.duplicate
    if rec.get("status") in STAGES:
        return "Already applied: it is not in the queue"
    if closed_state(rec) == "closed":
        return "The posting is closed"
    if found := hold(rec.get("note")):
        return f"On hold: {found['text']}" if found["text"] else "On hold"
    if knockout.flagged(entry):
        hit = entry.knockouts[0]
        more = f" (and {len(entry.knockouts) - 1} more)" if len(entry.knockouts) > 1 else ""
        lead = "Over your travel limit" if hit.kind == "travel" else "A must-have you'd answer No to"
        return f"{lead}: {hit.what}{more}, \"{hit.quote}\" ({hit.you})"
    if d and not d.back and not d.reposted:
        other = d.other.title
        if d.strong and d.applied:
            return f"Already applied {d.day}: same opening as {other}"
        if d.strong and d.status == "skipped":
            return f"You skipped the same opening ({other}) on {d.day}"
        if d.strong and d.status in ("queued", "snoozed"):
            # the pair flags each other: the one queued first stays in the order
            mine = (rec.get("status_at") or "", entry.job.key)
            if mine > (d.record.get("status_at") or "", d.other.key):
                return f"Same opening as {other}, which you {d.status} {d.day}: apply to that one"
        elif not d.strong and d.applied:
            return f"Possible duplicate of your {d.day} application ({other}): check it is a different opening"
    return ""


def _in_flight(entry: Entry, history: History) -> str:
    """ "Application in flight (applied Dec 1)": an open application at the company from the past IN_FLIGHT_DAYS, with
    no answer yet, so this one waits for it (History.in_flight_lately); "" when there is none."""
    if not (days := history.in_flight_lately(entry)):
        return ""
    return f"Application in flight (applied {', '.join(applylimit.short_day(d) for d in days)})"


def order(cfg: Config, store: Store, entries: list[Entry], now: datetime | None = None) -> Order:
    """The jobs in the order to apply to them (see the module's doc). `entries`: the queue (watch.queue)."""
    now = now or datetime.now(UTC)
    history = History(store, today=now.astimezone().date(), quiet=cfg.quiet, cfg=cfg)
    checks, watched = store.board_checks(), {b.entry for b in cfg.boards}
    ranked, left = [], []
    for e in entries:
        limit = history.apply_limit(e)  # the company's limit on applications (applylimit.py), None when it has none
        said = limit.to_dict() if limit else None
        if why := _excluded(e) or (f"Application limit: {limit.why}" if limit and limit.why else "") \
                or _in_flight(e, history):
            left.append(Pick(e, not_now=why, limit=said))
            continue
        pick = _pick(cfg, e, history, now, still_listed(e, checks, watched, now))
        pick.limit = said
        ranked.append(pick)
    ranked.sort(key=lambda p: p.key)
    for n, p in enumerate(ranked, 1):
        p.rank = n
    left.sort(key=lambda p: (-(_basis(p.entry) or datetime.min.replace(tzinfo=UTC)).timestamp(), p.entry.job.key))
    return Order(ranked, left)


def _pick(cfg: Config, e: Entry, history: History, now: datetime, listed: bool = False) -> Pick:
    job, fit = e.job, e.fit
    reasons, flags = [], []
    people = e.contacts
    recent = _recent(people, cfg.apply_next, now.astimezone().date())
    if referral := _referral(people, recent):
        reasons.append(referral)
    wrong_place = bool(place_problem(job, cfg.filters_for(job), e.reading))
    if wrong_place:
        reasons.append(Reason("location", "location needs an exception"))
    kind = cfg.staffing(job)
    staffing = bool(kind)
    if staffing:  # a job whose client is named says which firm it came through, and no longer asks for the client
        flags.append(Reason("staffing", f"via {job.agency}: ask full-time vs contract"
                            if kind == STAFFING_VIA and job.agency else STAFFING_FLAG))
    band, fresh, age = _freshness(e, now)
    if fresh:
        reasons.append(fresh)
    pay, pay_reason = _pay(e, cfg.pay.floor or cfg.filters_for(job).min_salary or 0)
    if pay_reason:
        reasons.append(pay_reason)
    score = round(fit["score"]) if fit and fit.get("score") is not None else None
    reasons.append(Reason("fit", f"fit {score}", fit=True) if score is not None else Reason("fit", "not scored yet"))
    hard = sum(1 for t in (fit or {}).get("gap_tiers") or [] if t.get("tier") == "hard")
    missing = max(0, (fit or {}).get("must_haves_total", 0) - (fit or {}).get("must_haves_met", 0))
    if hard:
        reasons.append(Reason("gaps", plural(hard, "hard gap")))
    elif missing:
        reasons.append(Reason("gaps", plural(missing, "must-have gap"), musthaves=score is not None))

    group = NORMAL
    if closed_state(e.record) == "checking" or (age is not None and age > OLD_DAYS and not listed):
        group = CHECK
        flags.append(Reason("open", "the posting may have closed: check it is still open"
                            if closed_state(e.record) == "checking" else "check it is still open"))
    busy = _company(e, history)
    flags += busy
    if note := history.referral_note(e):  # cold rejections: a note, never a reason to rank it lower
        flags.append(Reason("cold", note))
    if busy and _weak(e) and group == NORMAL:
        group = HELD_BACK
        flags.append(Reason("held", "a weaker role there, so it ranks lower"))
    if (d := e.duplicate) and (not d.strong or d.back or d.reposted):  # the one queued first isn't flagged for the twin
        flags.append(Reason("duplicate", d.label[:1].lower() + d.label[1:]))

    basis = _basis(e)
    when = -(basis.timestamp() if basis else 0)
    last = max((last_contact(p) or date.min for p in recent), default=date.min)
    key = (group, -len(recent), -max((p.get("strength", 0) for p in recent), default=0), -last.toordinal(),
           wrong_place, staffing, band, -pay, -(score if score is not None else -1), hard, missing, when, job.key)
    spread = history.scattered(e)
    hold = history.hold_for_rejections(e) or (f"{spread.why(job.display_company)}, and scattered applications "
                                              "confuse recruiters" if spread else "")
    return Pick(e, reasons, flags, group=group, key=key, hold=hold)


@dataclass
class Rules:
    """The order told in plain words, for the Queue tab's "About this tab" dialog and docs/guide/applying.md. Made
    from the constants and settings above, so what is said is what the code does (rules() builds it)."""
    intro: str
    steps: list[str]                      # the comparison, one rule each, in the order they are applied
    sections: list[dict]                  # {"heading": str, "paragraphs": [str]}

    def to_dict(self) -> dict:
        return {"intro": self.intro, "steps": self.steps, "sections": self.sections}

    def markdown(self) -> str:
        """The guide's section: the lead, the numbered rules, then each section under a bold heading."""
        out = [self.intro, "", *(f"{n}. {step}" for n, step in enumerate(self.steps, 1))]
        for section in self.sections:
            out += ["", f"**{section['heading']}**", *(line for text in section["paragraphs"] for line in ("", text))]
        return "\n".join(out) + "\n"


def rules(cfg: Config | None = None) -> Rules:
    """The account of the order for this setting (the default one without a cfg)."""
    days = (cfg.apply_next if cfg else ApplyNext()).referral_days
    counts = (f"A person counts only if you messaged them in the past {days} days (someone you added by hand counts "
              "from the day you added them)." if days else
              "Everyone you know there counts, however long ago you messaged them.")
    low, high = BANDS[UNKNOWN_BAND - 1] + 1, BANDS[UNKNOWN_BAND]
    bands = ", ".join(f"up to {d}" for d in BANDS[:-1]) + f" and up to {BANDS[-1]} days old"
    steps = [
        "Referral. A job where you know someone goes first, so you can ask for a referral before you apply. "
        f"{counts} More people first, then the closest tie, then the most recent message. People you have not "
        "messaged lately still show on the card, and the line says so, but they do not move the job up.",
        "Place. A job in a place that works for you (remote, or one of your places) goes before one that would need "
        "an exception. A job that needs an exception is not left out, because you can ask for one: it only goes after "
        "the jobs that work, whatever their freshness, pay or fit.",
        "Staffing firm. A job from a staffing firm goes after the jobs from other companies that are equal so far, "
        "however fresh it is, because the client behind it is not named and you have to ask for it. A staffing firm is "
        "a company you marked on its card, with `jobwatch company NAME --staffing` or in the staffing_firms list of "
        "your watchlist, or one jobwatch guesses from the posting's wording. The job is flagged \"staffing firm: ask "
        "the client's name\" and is never left out: a staffing firm's job can be a good one. A job whose client you "
        "named (`jobwatch client`) ranks the same way and is flagged \"via\" the firm instead.",
        f"Freshness. Newer postings first, in bands: {bands}, then older ones. Inside a band the day does not matter, "
        "so what comes "
        f"next decides. A posting with no date counts as {low} to {high} days old, never fresh, and as "
        f"{BANDS[-2] + 1} to {BANDS[-1]} days old once jobwatch has known about it for more than {BANDS[-2]} days.",
        "Pay. The posted pay against your pay floor: pay that starts above it first, then a range that reaches it, "
        "then no pay posted, then pay under it. With no floor set, pay does not count.",
        "Fit score. The higher fit score first. A job that has not been scored yet comes after the scored ones.",
        "Hard gaps. Fewer hard gaps first: a hard gap is a specific tool, skill or credential your resume lacks, "
        "which years of experience cannot stand in for.",
        "Must-have gaps. Fewer must-haves not fully met first.",
        "Posting date, then the job's key. The newer posting first; and when even that is equal, the key, so the "
        "order is the same every time.",
    ]
    sections = [
        {"heading": "Held back, and postings to check", "paragraphs": [
            f"A weak role at a busy company goes below the other jobs, flagged on its line. A role is weak when it has "
            f"no fit score yet, a score under {STRONG_FIT}, or fewer than half its must-haves met. A company is busy "
            "when this role is scattered from every application you have in progress there (a different kind of "
            f"work, or {rolespread.LEVELS_APART} or more levels apart: a related role within a level of one is no "
            f"concern, and roles you only queued never count), when you applied to {BUSY} roles there in the past "
            f"{WEEK.days} days and this one is scattered from them, or when you have been turned down {TURNED_DOWN} "
            "times after a screen or interview in the past 6 months (unless you are in talks there now). A strong "
            "fit at a busy company is only flagged, not moved down. Rejections with no call on record never move a "
            f"job down: {TURNED_DOWN} or more only add \"find a referral first\", and older ones don't count.",
            f"A posting that may have closed, or one more than {OLD_DAYS} days old that is not known to be open, goes "
            "last of all and says \"check it is still open\". An old posting is known to be open when its company's "
            f"board is watched, was read in the past {LISTED_DAYS} days and still listed it: it is ranked by the rules "
            "above, its age one of its reasons, with no flag. One you added by hand, found in an alert, or from a "
            "board you do not watch, or last seen on an older read, is not known to be open."]},
        {"heading": "Not now", "paragraphs": [
            "These jobs are left out of the order and listed last, each with its reason: a posting that is closed; a "
            "job you already applied to; the same opening as one you already applied to, skipped or queued earlier "
            "(the one queued first stays in the order); a job whose note says it is out of the queue or on hold; a job "
            "at a company that limits applications (`jobwatch limit set`) when every one its window allows is used, "
            "rejected and withdrawn ones included, until the day the next one opens; a job at a company where an "
            f"application you sent in the past {IN_FLIGHT_DAYS} days is still open with no answer (it waits for that "
            "answer; an older one that never answered, or a rejection there, leaves the job in the order with its "
            "flag); and "
            "a job whose posting states a must-have your own files say you'd answer No to (years managing people, a "
            "tool you have 0 years of, a clearance), quoted on its card. A later note line that says back in the "
            "queue, in the queue again, off hold or resume applying lifts the hold, and Apply anyway on the card "
            "puts a must-have job back in the order for good. A job that only might be a duplicate stays in the "
            "order, flagged."]},
        {"heading": "An order, not a go", "paragraphs": [
            "Apply next only sorts. It does not change who is queued or any status, and it never stops you applying: "
            "nothing leaves the queue because of it. There is no score. Every job's reason line shows the parts it "
            "was placed by (who you know there, the place, how new the posting is, the pay and the fit), so you can "
            "see why it is where it is."]},
    ]
    intro = ("Apply next puts the queue in the order to apply, first one first. Jobs are compared on these rules, in "
             "this order: a later rule only matters when the ones before it are equal.")
    return Rules(intro, steps, sections)


if __name__ == "__main__":  # the guide's section: `python -m jobwatch.applynext`
    print(rules().markdown(), end="")
