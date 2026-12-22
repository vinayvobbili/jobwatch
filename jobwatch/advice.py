"""A suggestion on each job: queue it or skip it, and why, in a few words ("the posted pay goes up to $260K",
"you've applied to 2 roles at Globex this past week"). Advice only: the person decides, and nothing is hidden
or marked for it."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import applylimit, knockout, offices, reached, rolespread, travel
from . import quiet as quiet_
from .ai import INSTALL_SCORE
from .config import Config, Quiet
from .dupes import Index, companies, company_key
from .filters import FX_MARGIN, office_city, office_shown, onsite_elsewhere, pay_top, remote_tied
from .localday import local_day
from .officelink import office_jobs_url, search_place
from .score import addon_hint, brief
from .store import STAGES, Store, closed_state
from .watch import STRONG_FIT, Entry, job_fit, load_contacts, plural, scorable

WEEK = timedelta(days=7)
BUSY = 2    # applications at one company in a week: more starts to look like spraying
FRESH = 3   # days: posted this recently, an application is among the first read
CLOSE = 60  # a fit score under this isn't a close match: the verdict says skip it
# Rejections from one company after a call (a screen, a round, an interview on record: reached.find) within
# TURNED_DOWN_DAYS: past this, hold off there. Cold ones (no call on record) never hold a job back: this many only
# say to find a referral first. Older ones don't count either way.
TURNED_DOWN = 2
TURNED_DOWN_DAYS = 183  # about 6 months
# skip codes that are only a pause: the verdict says hold off, never skip
HOLDS = ("busy", "turned_down", "apply_limit")
OFFICE_PROOF = 2  # tech jobs seen at a nearby office before the ask stops saying it's unconfirmed (one is thin)
IN_PLAY = ("queued", "applied", "screening", "interviewing", "offer")
IN_FLIGHT = ("applied", "screening", "interviewing", "offer")  # an application still open
TALKING = ("screening", "interviewing", "offer")  # they're talking to you: past rejections there aren't a no
IN_FLIGHT_DAYS = 30  # an open application there this recent: Apply next waits for its answer before another
# Past advice: applied or further, or skipped by you. A skipped job's card keeps Queue as the way back, never a
# suggestion to take it.
DECIDED = (*STAGES, "skipped")


def past_advice(record: dict | None) -> bool:
    """Whether a job is past advice (its status is in DECIDED): no suggestion and no bottom line."""
    return (record or {}).get("status") in DECIDED


def _first_sentence(text: str) -> str:
    """A summary's lead: its first sentence up to a turn to what's missing ("Python work lines up; no Kubernetes
    shown", "..., but ..."), as written, capital and all (a lowercased "python" reads worse than a capital mid-line)."""
    first = re.split(r"(?<=[.!?])\s", (text or "").strip(), maxsplit=1)[0]
    return re.split(r";|,?\s+(?:but|though|however|while|although)\b", first, maxsplit=1)[0].strip().rstrip(".!?, ")


def why_fit(fit: dict | None) -> str:
    """What makes a job a fit, in words its card doesn't already show (the ring has the score and its word, the line
    under it the must-haves): the requirements the score found met ("your resume shows Python services and Kafka",
    see score.strengths), else the first sentence of the scorer's own summary. "" when the score kept neither: a
    line that would only say the score again is left out."""
    if not fit:
        return ""
    if good := fit.get("strengths"):
        return "your resume shows " + " and ".join(good)
    return _first_sentence(fit.get("summary") or "")


def fit_points(fit: dict | None, said: str = "") -> list[dict]:
    """What the fit rests on, as Why bullets: each requirement the resume shows ("resume shows Kafka"), else the lead
    of the scorer's summary (for a job that isn't a close match, its whole first sentence, the turn being the reason:
    a bullet for each side of a ";"). Nothing the bottom line `said` already gives; the summary's own words are the
    hover (`title`)."""
    if not fit:
        return []
    score = fit.get("score")
    close = score is not None and score >= CLOSE
    if close and (good := fit.get("strengths")) and why_fit(fit).lower() not in said.lower():
        return [{"sign": "favor", "text": f"resume shows {g}"} for g in good]
    summary = (fit.get("summary") or "").strip()
    first = _first_sentence(summary) if close \
        else re.split(r"(?<=[.!?])\s", summary, maxsplit=1)[0].rstrip(".!?, ")
    sign = "favor" if score is not None and score >= STRONG_FIT else "note"
    return [{"sign": sign, "text": part, "title": summary}
            for part in first.split("; ") if part and part.lower() not in said.lower()]


def why_points(advice: "Advice | None", fit: dict | None, said: str = "", queued: bool = False) -> list[dict]:
    """The Why row's bullets, [{"sign", "text", "title"?}], beside the bottom line `said` ("" where none shows): what
    speaks against it or says ask first ("skip", "ask", "score": the advice's action), then what the fit rests on
    (fit_points), then the rest in its favor ("favor"), pay among them, so pay stands alone only when the score kept
    nothing to say. Nothing `said` already says is said again. `queued`: a queued job's reasons to queue it are moot."""
    reasons, though = advice.beyond(said) if advice and not (queued and advice.action == "queue") else ([], [])
    fitting = why_fit(fit)  # the strong fit's reason: fit_points says it, a bullet for each part
    reasons, though = [r for r in reasons if r != fitting], [t for t in though if t != fitting]
    favors = reasons + though if advice and advice.action == "queue" else though
    sign = "ask" if advice and advice.held else advice.action if advice else ""  # a pause reads as a caution
    against = [] if not advice or advice.action == "queue" else [{"sign": sign, "text": r} for r in reasons]
    points = against + fit_points(fit, said) + [{"sign": "favor", "text": t} for t in favors]
    return [{**p, "text": p["text"][:1].upper() + p["text"][1:]} for p in points]


@dataclass
class Advice:
    action: str                                     # "queue", "skip", "ask" (queue it, but ask first) or "score"
    # One per code: "" for a rule with nothing to say beyond what the card shows (a strong fit whose score kept no
    # requirements met and no summary, see why_fit), which counts for the call but is never written out.
    reasons: list[str]
    though: list[str] = field(default_factory=list)  # for a skip: what speaks for it anyway
    codes: list[str] = field(default_factory=list)   # the rule behind each reason (REASONS)
    how: str = ""                                    # for "score": the way to get the score ("press Score on the card")
    link: dict = field(default_factory=dict)         # for "ask": {"city", "url"}: the reason's city, its jobs there

    @property
    def said(self) -> list[str]:
        """The reasons with words to them (see reasons)."""
        return [r for r in self.reasons if r]

    @property
    def held(self) -> bool:
        """A skip whose every reason is only a pause (HOLDS): the verdict says hold off, so the line does too."""
        return self.action == "skip" and bool(self.codes) and set(self.codes) <= set(HOLDS)

    @property
    def line(self) -> str:
        """ "Hold off: you've applied to 2 roles at Globex this past week (though the posted pay goes up to $260K)" """
        label = "Hold off" if self.held else \
            {"ask": "Ask first", "score": "Score first"}.get(self.action, self.action.capitalize())
        return f"{label}: {'; '.join(self.said)}" + (f" (though {self.though[0]})" if self.though else "")

    def beyond(self, said: str) -> tuple[list[str], list[str]]:
        """(reasons, though) that the sentence `said` (the card's bottom line) doesn't already say: the bottom line
        carries the call and its reason, so the Why row only adds what it left out."""
        return [r for r in self.said if r not in said], [t for t in self.though if t and t not in said]

    def to_dict(self) -> dict:
        return {"action": self.action, "reasons": self.said, "though": [t for t in self.though if t],
                "codes": self.codes, "line": self.line, "link": self.link or None}


class History:
    """The applications sent, by the names their company goes by (dupes.companies), to see how many went to one
    company lately. Build it once for a batch of jobs. `quiet`: the watchlist's quiet settings, for which
    applications are likely closed (posting gone, or no news for quiet.long days)."""

    def __init__(self, store: Store, today: date | None = None, quiet: Quiet | None = None,
                 cfg: Config | None = None):
        self.today = today or date.today()
        self.by_company: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
        self.titles: dict[str, str] = {}
        # how a role stands to the applications at its company (rolespread.py): with `cfg`, a kept model reading
        # where there is one; the patterns otherwise (and always without cfg)
        self.spread = rolespread.Judge(cfg)
        self.gone: set[str] = set()  # applications that never answered: they no longer hold a company's others
        self._rejected: list[tuple] = []  # (job, record) of each rejection, for _rejections
        for job, rec in store.jobs((*STAGES, "queued"), include_closed=True):
            q = quiet_.assess(job, rec, quiet or Quiet(), self.today)
            dropped = rec.get("status") == "queued" and rec.get("closed")  # a queued role gone with its posting
            if dropped or (q and q["move"] == "close"):
                self.gone.add(job.key)
            if rec.get("status") == "rejected":
                self._rejected.append((job, rec))
            self.titles[job.key] = job.title
            for name in companies(job):
                self.by_company[name].append((job.key, rec.get("applied_at") or "", rec.get("status") or ""))

        self.store = store
        self._tech: Counter | None = None
        self._kinds: dict[str, bool] | None = None
        self._book: applylimit.Book | None = None

    def apply_limit(self, entry: Entry) -> "applylimit.Standing | None":
        """How the job's company stands against its limit on applications (applylimit.py), from the applications
        read above; None when it has none. Read once, the first time it's asked."""
        if self._book is None:
            kept = applylimit.limits(self.store.db)
            sent = {name: [(key, day) for key, day, status in rows if status in STAGES]
                    for name, rows in self.by_company.items() if name in kept} if kept else {}
            self._book = applylimit.Book(kept, sent, self.today)
        return self._book.standing(entry.job)

    def office_proof(self, cfg: Config, job) -> int | None:
        """How many tech jobs the job's company has posted in your places (offices.tech_seen, read once for the
        batch); None for a company in filters.known_offices, one you know has a tech office there."""
        f = cfg.filters_for(job)
        keys = companies(job)
        if keys & {company_key(n) for n in f.known_offices}:
            return None
        if self._tech is None:
            self._tech = offices.tech_seen(cfg, self.store)
        return sum(self._tech[k] for k in keys)

    def _at(self, entry: Entry) -> list[tuple[str, str, str]]:
        rows = {r[0]: r for n in companies(entry.job) for r in self.by_company.get(n, [])}
        return [r for key, r in rows.items() if key != entry.job.key]

    def applied_lately(self, entry: Entry) -> int:
        """Applications sent to the company in the past WEEK, whatever became of them (a rejection for one role
        is no reason to skip another there)."""
        since = (self.today - WEEK).isoformat()
        return sum(1 for _, applied, status in self._at(entry) if status in STAGES and applied >= since)

    def in_play(self, entry: Entry) -> int:
        """Other roles at the company queued or in progress (applied, screening, interviewing, an offer): one
        more there starts to look like spraying, whenever they were sent. One that's likely closed (quiet.assess
        says close: its posting is gone, or no news for quiet.long days) doesn't count: many never answer."""
        return sum(1 for key, _, status in self._at(entry) if status in IN_PLAY and key not in self.gone)

    def queued(self, entry: Entry) -> int:
        """Other roles at the company waiting in your queue, their postings not gone (see in_play)."""
        return sum(1 for key, _, status in self._at(entry) if status == "queued" and key not in self.gone)

    def in_flight(self, entry: Entry) -> list[str]:
        """The statuses of the applications in progress at the company (applied, screening, interviewing, an
        offer), one each; one that's likely closed (see in_play) doesn't count. Queued roles aren't in flight."""
        return [status for key, _, status in self._at(entry) if status in IN_FLIGHT and key not in self.gone]

    def in_flight_keys(self, entry: Entry) -> list[str]:
        """The job keys of those applications (in_flight), so a page can link them."""
        return [key for key, _, status in self._at(entry) if status in IN_FLIGHT and key not in self.gone]

    def in_flight_lately(self, entry: Entry) -> list[str]:
        """The days (oldest first) of applications at the company sent in the past IN_FLIGHT_DAYS and still open, with
        no outcome yet (in_flight: not rejected, withdrawn or likely closed): Apply next waits on them. Older ones that
        never answered, and rejections, don't."""
        since = (self.today - timedelta(days=IN_FLIGHT_DAYS)).isoformat()
        return sorted(day for key, applied, status in self._at(entry)
                      if status in IN_FLIGHT and key not in self.gone and (day := applied[:10]) and day >= since)

    def in_play_keys(self, entry: Entry) -> list[str]:
        """The job keys behind in_play's count."""
        return [key for key, _, status in self._at(entry) if status in IN_PLAY and key not in self.gone]

    def queued_keys(self, entry: Entry) -> list[str]:
        """The job keys behind queued's count."""
        return [key for key, _, status in self._at(entry) if status == "queued" and key not in self.gone]

    def applied_lately_keys(self, entry: Entry) -> list[str]:
        """The job keys behind applied_lately's count."""
        since = (self.today - WEEK).isoformat()
        return [key for key, applied, status in self._at(entry) if status in STAGES and applied >= since]

    def _rejections(self) -> dict[str, bool]:
        """The rejections of the past TURNED_DOWN_DAYS, by key: True for one after a call (reached.find has evidence
        of a screen, round or interview), False for a cold one. Read once, the first time it's asked."""
        if self._kinds is None:
            since = (self.today - timedelta(days=TURNED_DOWN_DAYS)).isoformat()
            recent = [(j, r) for j, r in self._rejected
                      if (local_day(r.get("status_at")) or (r.get("applied_at") or "")[:10]) >= since]
            found = reached.find(self.store, recent, self.today) if recent else {}
            self._kinds = {j.key: j.key in found for j, _ in recent}
        return self._kinds

    def turned_down_keys(self, entry: Entry) -> list[str]:
        """Other roles at the company that ended in a rejection after a call, in the past TURNED_DOWN_DAYS."""
        kinds = self._rejections() if self._rejected else {}
        return [key for key, _, status in self._at(entry) if status == "rejected" and kinds.get(key)]

    def turned_down(self, entry: Entry) -> int:
        """How many turned_down_keys: TURNED_DOWN of them say hold off there."""
        return len(self.turned_down_keys(entry))

    def turned_down_cold(self, entry: Entry) -> int:
        """Other roles at the company rejected without a call on record, in the past TURNED_DOWN_DAYS: never a reason
        to hold off, only to find a referral first."""
        kinds = self._rejections() if self._rejected else {}
        return sum(1 for key, _, status in self._at(entry) if status == "rejected" and kinds.get(key) is False)

    def hold_for_rejections(self, entry: Entry) -> str:
        """Why to hold off on the company for now (TURNED_DOWN rejections after a call there lately, and no live
        conversation there now: that outweighs them), or ""."""
        if (n := self.turned_down(entry)) < TURNED_DOWN or self.talking(entry):
            return ""
        return f"{entry.job.display_company} turned you down after a call {n} times in the past 6 months"

    def referral_note(self, entry: Entry) -> str:
        """The note for TURNED_DOWN or more cold rejections there (and no live conversation), or "": a referral gets
        past the screen those never did."""
        if (n := self.turned_down_cold(entry)) < TURNED_DOWN or self.talking(entry):
            return ""
        return f"{n} earlier applications here ended without a call: find a referral first"

    def talking(self, entry: Entry) -> str:
        """The furthest stage of another role at the company where they're talking to you (screening,
        interviewing, an offer), or "" when there's none: one that's likely closed (see in_play) doesn't count."""
        live = [status for key, _, status in self._at(entry) if status in TALKING and key not in self.gone]
        return max(live, key=TALKING.index, default="")

    def scattered(self, entry: Entry) -> "Scattered | None":
        """Why this role would scatter your applications at its company, or None: only applications still in
        progress there count (never a queued role, nor one likely closed: see in_play), and only a role scattered
        from every one of them (rolespread.holds: a different kind of work, or levels apart) is held."""
        live = [(key, status) for key, _, status in self._at(entry) if status in IN_FLIGHT and key not in self.gone]
        pairs = [(key, status, self.spread.pair(entry.job.title, self.titles.get(key, ""))) for key, status in live]
        if not rolespread.holds([p for _, _, p in pairs]):
            return None
        # the one to name: a related one (only its level is off), the nearest first; else the first there
        named = min(pairs, key=lambda p: (not p[2].related, abs(p[2].gap)))
        return Scattered([k for k, _, _ in pairs], named[0], self.titles.get(named[0], ""), named[2],
                         max((s for _, s, _ in pairs if s in TALKING), key=TALKING.index, default=""))


@dataclass
class Scattered:
    """A role scattered from your applications at its company (History.scattered)."""
    keys: list[str]   # the applications in progress there
    key: str          # the one named: the nearest related one, else the first
    title: str        # its title
    pair: rolespread.Pair
    talking: str = ""  # the furthest stage they're talking to you at there, "" for none

    @property
    def named(self) -> str:
        """ "your Detection Engineer application" (the page links these words to it) """
        return f"your {self.title} application"

    def why(self, company: str) -> str:
        """ "it's a different kind of role from your Detection Engineer application at Globex" """
        what = f"{self.named} at {company}"
        if not self.pair.related:
            return f"it's a different kind of role from {what}"
        n = abs(self.pair.gap)
        return f"it's {plural(n, 'level')} {'above' if self.pair.gap > 0 else 'below'} {what}"


def _k(n: int) -> str:
    return f"${n / 1000:.0f}K"


def _ago(day: str, today: date) -> str:
    days = (today - date.fromisoformat(day)).days
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


def _target(cfg: Config) -> str:
    p = cfg.pay
    return f"{_k(p.target)}–{_k(p.target_max)}" if p.target_max else _k(p.target)


def _how_to_score(cfg: Config, job) -> str:
    """The way to get this job's score, for the line that says to score it first: the card's Score button, or Read
    posting when its text isn't there yet (that scores it at once). "" when nothing on the card can score it."""
    if not (cfg.resume and cfg.resume.is_file()) or not scorable(job):
        return ""
    if addon_hint():  # a plain install's card has no Score button: say what adds one
        return f"scores need the add-on: {INSTALL_SCORE}"
    return "press Score on the card" if job.description.strip() else "Read posting scores it"


def applied_already(entry: Entry):
    """The application this card's opening already has (a strong dupes match on the same req or posting id, not
    posted again under a new one nor back after it ended); None when there's none."""
    d = entry.duplicate
    if d and d.strong and d.applied and not d.reposted and not d.back \
            and (entry.record or {}).get("status") not in STAGES:
        return d
    return None


def advise(cfg: Config, entry: Entry, history: History, expected: dict | None = None) -> Advice | None:
    """Queue, skip or score it first, and why; None when nothing stands out either way. A job never scored has only
    its pay to go on, and pay alone says to score it first, not to queue it (a score made under an older resume
    counts as a score). Any reason to skip wins: applying twice,
    too often at one company, under the pay floor, or most must-haves not fully met costs more than a good job
    gained. Rejections there are weighed by how far they got (History.hold_for_rejections): TURNED_DOWN after a call
    in the past 6 months make it a hold, which the verdict says as "Hold off", never "Skip it"; cold ones never hold
    it back. `expected`: the job's
    expected pay from Levels.fyi, as levels.as_dict gives it."""
    job, fit = entry.job, entry.fit
    company = job.display_company
    floor = cfg.pay.floor or cfg.filters_for(job).min_salary or 0
    expected = expected if expected and not (expected.get("pending") or expected.get("refused")) else {}
    posted = job.salary_max or job.salary_min
    # the posted top in your own currency (₹96L is about $115K, never $9,600K); none when its currency has no rate
    top, rough = pay_top(job, cfg.filters_for(job)) or (0, False)
    about = "about " if rough else ""
    theirs = f" ({job.pay()})" if (job.currency or "USD").upper() != cfg.filters_for(job).pay_currency else ""
    skip, go, extra = [], [], []  # (code, reason): the code names the rule (REASONS)

    if done := applied_already(entry):  # nothing else about it matters: one reason, the one the bottom line says
        return Advice("skip", [f"you already applied to this opening on {done.day}"], codes=["applied_before"])
    d = entry.duplicate
    if d and d.strong and d.applied and entry.record.get("status") not in STAGES:
        skip.append(("applied_before", f"you already applied to this opening on {d.day}"))
    # a busy week there counts only for a role scattered from the applications in progress (see History.scattered)
    if (n := history.applied_lately(entry)) >= BUSY and history.scattered(entry):
        skip.append(("busy", f"you've applied to {plural(n, 'role')} at {company} this past week"))
    # rejections after a call there lately: hold off (the verdict says so, never skip); an interview there now
    # outweighs them. Cold ones never count against a job: the verdict only says to find a referral first.
    if entry.record.get("status") not in STAGES and (held := history.hold_for_rejections(entry)):
        skip.append(("turned_down", held))
    # every application the company allows in its window is used (applylimit.py): hold off until the next one opens
    if entry.record.get("status") not in STAGES and (limit := history.apply_limit(entry)) and limit.why:
        skip.append(("apply_limit", limit.why))
    if top and floor and top * (1 + FX_MARGIN if rough else 1) < floor:
        skip.append(("under_floor", f"the posted pay tops out at {about}{_k(top)}"
                                    f"{' a year (' + job.pay() + ')' if job.is_rate else theirs}, under your floor"))
    elif not posted and floor and expected.get("base") and expected["base"] < floor:
        skip.append(("under_floor", f"Levels.fyi's median base for this level is {_k(expected['base'])}, under "
                                    "your floor"))
    if knockout.flagged(entry):  # a form's question you'd answer No: the costliest kind of rejection unseen
        if asked := next((h for h in entry.knockouts if h.kind != "travel"), None):
            what = asked.what  # "Managing people" reads "managing people" mid-sentence; "AWS" stays
            what = what[:1].lower() + what[1:] if what[1:2].islower() else what
            skip.append(("knockout", f"it asks a must-have you'd answer No to ({what})"))
        if over := travel.over(job, cfg.filters_for(job), fit):
            skip.append(("travel", f"it requires {over.label}, over your {cfg.filters_for(job).max_travel}% limit"))
    if fit and fit.get("must_haves_total") and fit.get("must_haves_met", 0) * 2 < fit["must_haves_total"]:
        # "fully met", not "missing": the rest may be partly met.
        skip.append(("must_haves", f"it fully meets only {fit.get('must_haves_met', 0)} of "
                                   f"{fit['must_haves_total']} must-haves"))
    places = cfg.filters_for(job)
    if there := onsite_elsewhere(job, places, fit):
        skip.append(("place", there))
    shown = office_shown(job, places, fit)  # passes the place rules through its company's nearby office: ask first
    if shown and (seen := history.office_proof(cfg, job)) is not None and seen < OFFICE_PROOF:
        shown += f" (unconfirmed: {'one tech job' if seen else 'no tech job'} seen there)"
    city = office_city(job, places, fit) if shown else None  # the city in that note links to the company's jobs there
    link = {"city": city, "url": office_jobs_url(cfg, job, search_place(city, places.home_state))} if city else {}

    target, high = cfg.pay.target, cfg.pay.target_max or cfg.pay.target
    vs = lambda n: f"{'above' if n > high else 'within'} your {_target(cfg)} target"  # noqa: E731
    # Pay alone doesn't make a job worth applying to: it's a reason only with a fit score of CLOSE or more. A job
    # never scored has no score to judge it by: its pay is a note that says to score it first, not a reason to queue.
    score = fit.get("score") if fit else None
    pay = None
    if target and top and top >= target and not job.is_rate:  # an hourly contract wage isn't a salary
        pay = ("pay", f"the posted pay goes up to {about}{_k(top)}{theirs}, {vs(top)}")
    elif target and not posted and expected.get("ask") and expected["ask"] >= target:
        pay = ("pay", f"Levels.fyi suggests asking ~{_k(expected['ask'])} base, {vs(expected['ask'])}")
    unscored = [pay] if pay and score is None else []
    if pay and score is not None and score >= CLOSE:
        go.append(pay)
    if score is not None and score >= STRONG_FIT:
        go.append(("strong_fit", why_fit(fit)))  # what makes it one, never the score again: "" when nothing is kept
    if entry.contacts:
        who = entry.contacts[0]
        go.append(("contact", f"you know {who['name']} there: ask for a referral first"
                   + (f" ({who['note']})" if who.get("note") else "")))
    if (age := job.age_days()) is not None and age <= FRESH:
        extra.append(("fresh", f"posted {_ago((history.today - timedelta(days=age)).isoformat(), history.today)}, "
                               "so it's read early"))

    if skip:
        return Advice("skip", [r for _, r in skip], [r for _, r in unscored + go if r], [c for c, _ in skip])
    if shown:
        return Advice("ask", [shown], codes=["place_office"], link=link)
    if tied := remote_tied(job, places):  # a "Remote" tag the text takes back: confirm first, whatever the fit
        return Advice("ask", [tied], [r for _, r in go + unscored if r], codes=["place_tied"])
    if go:  # a contact: queue it, the pay fact after it
        return Advice("queue", [r for _, r in go + unscored + extra], codes=[c for c, _ in go + unscored + extra])
    if unscored:
        return Advice("score", [r for _, r in unscored], codes=["pay"], how=_how_to_score(cfg, job))
    return None


def verdict(entry: Entry, history: History, said: Advice | None) -> dict | None:
    """The card's bottom line (see _verdict); a go-ahead at a company with TURNED_DOWN cold rejections lately also
    says to find a referral first (History.referral_note)."""
    out = _verdict(entry, history, said)
    if out and out["call"] in ("apply", "stretch") and (note := history.referral_note(entry)):
        out["text"] = f"{out['text'].rstrip('.')}. {note[:1].upper()}{note[1:]}."
    return out


def _verdict(entry: Entry, history: History, said: Advice | None) -> dict | None:
    """The card's bottom line, in plain words: {"call": apply | stretch | hold | skip | score | applied, "text"}
    ("score": a job never scored whose pay is all there is to go on: score it first, with the way to; "applied": the
    opening already has your application, so there is nothing to queue, apply to or skip). Skip for a hard
    reason (under the pay floor, most must-haves not fully met, not a close match,
    or an opening you applied to that was posted again); hold off (the card offers Snooze) after TURNED_DOWN
    rejections there after a call in the past 6 months, or when the role is scattered from every application in
    progress at the company (History.scattered: a different kind of work, or levels apart; with one at screening or
    past it, ask the recruiter there too). Roles only queued there never hold it; go ahead (queue it from
    Today, apply once queued), or go ahead as a stretch when must-haves are missing or the fit is only fair. None
    while the job has no fit score and nothing else to go on."""
    fit, company = entry.fit, entry.job.display_company
    if past_advice(entry.record):  # applied, or skipped by you: decided, so no bottom line
        return None
    if done := applied_already(entry):
        since = f", now {done.status}" if done.status != "applied" else ""
        return {"call": "applied", "text": f"Nothing to send here: you already applied to this opening on {done.day}"
                                           f"{since}."}
    if closed_state(entry.record or {}) == "closed":  # confirmed by a second look: the one reason that settles it
        return {"call": "skip", "text": "The posting is closed."}
    why = dict(zip(said.codes, said.reasons, strict=False)) if said else {}  # older advice may carry no codes
    hard = [c for c in ("applied_before", "under_floor", "travel", "knockout", "must_haves")
            if c in why and said.action == "skip"]
    if hard:
        return {"call": "skip", "text": f"Skip it: {why[hard[0]]}."}
    score = round(fit["score"]) if fit and fit.get("score") is not None else None
    # (the ring beside the line has the score and the must-haves: the line never says them again)
    good = why_fit(fit) if score is not None else ""
    if score is not None and score < CLOSE:
        return {"call": "skip", "text": "Skip it: not a close match."}
    # The next step: queue it from Today, apply once it's queued.
    go = "Apply" if (entry.record or {}).get("status") == "queued" else "Queue it"
    # Holding off isn't skipping: Snooze sets it aside, and it comes back once the others there are settled.
    later = "snooze it, don't skip: it comes back to your queue once those are settled, or in 3 weeks."
    # nothing speaks for it: on-site elsewhere, no score, nobody there to ask
    nowhere = "place" in why and said.action == "skip" and score is None and not entry.contacts
    # Scattered from every application in progress there (a different kind of work, or levels apart): applying
    # would confuse their recruiters. Queued roles never hold one back, and a related role within a level goes
    # ahead. "keys": the applications it names, so the page can link them.
    if not nowhere and (spread := history.scattered(entry)):
        ask = f"ask your recruiter there about this one (that role is at {spread.talking}), or " \
            if spread.talking else ""
        return {"call": "hold", "text": f"Hold off: {spread.why(company)}, and scattered applications confuse "
                                        f"recruiters; {ask}{later}", "keys": spread.keys,
                "named": spread.named, "named_key": spread.key}
    if "apply_limit" in why:  # the company's form would refuse it now: a date, not a judgment
        return {"call": "hold", "text": f"Hold off: {why['apply_limit']}. Prepare it if you like, apply from then."}
    if "turned_down" in why:  # rejected after a call there lately: a pause, not a no for good
        return {"call": "hold", "text": f"Hold off: {why['turned_down']}; snooze it, don't skip: give it time before "
                                        "you try there again.", "keys": history.turned_down_keys(entry)}
    if "place" in why and said.action == "skip":  # still the person's call (they may pick an office elsewhere)
        if nowhere:
            return {"call": "skip", "text": f"Skip it: {why['place']}."}
        # The fit ring is about skills, the place is a separate check: with a score on the card, say that, so
        # "stretch" never reads as a second opinion on a 100.
        lead = "the place is the stretch, not the fit (the score is about skills)" \
            if score is not None and score >= STRONG_FIT else "it's a stretch"
        return {"call": "stretch", "text": f"{go}, but {lead}: {why['place']}. Ask the recruiter about your "
                                           "area or remote first."}
    if "place_office" in why:  # allowed through by its company's nearby office: conditional, never a plain Queue it
        return {"call": "stretch", "text": f"{go}, ask first: {why['place_office']}.",
                **({"link": said.link} if said.link else {})}
    if "place_tied" in why:  # tagged remote, tied to offices in the text: never a plain go-ahead, however strong
        about = " The score is about skills, not the place." if score is not None and score >= STRONG_FIT else ""
        return {"call": "stretch", "text": f"{go}, ask first: {why['place_tied']}.{about}"}
    if said and said.action == "score":  # never scored, pay the only fact: the score comes first
        return {"call": "score", "text": f"Score it first{f' ({said.how})' if said.how else ''}: {said.reasons[0]}."}
    met, total = (fit.get("must_haves_met", 0), fit.get("must_haves_total", 0)) if fit else (0, 0)
    gaps = "some must-haves aren't met, so check the gaps first"
    if total and met * 4 < total * 3:
        if score is not None and score >= STRONG_FIT:  # a caveat that agrees with the score, not a contradiction
            return {"call": "stretch", "text": f"{go}: {good}, but {gaps}." if good else f"{go}, but {gaps}."}
        return {"call": "stretch", "text": f"{go}, but it's a stretch: {gaps}."}
    if score is not None and score < STRONG_FIT:
        return {"call": "stretch", "text": f"{go}, but it's a stretch: {good}; check the gaps first." if good
                else f"{go}, but it's a stretch: check the gaps first."}
    if said and said.action == "queue" and said.said:
        return {"call": "apply", "text": f"{go}: {said.said[0]}."}
    if score is not None:
        return {"call": "apply", "text": f"{go}: {good}." if good else f"{go}."}
    return None


# Each rule, for `jobwatch advice`: what makes it fire.
REASONS = {
    "applied_before": "the same opening (a shared req or posting id) was applied to already",
    "busy": f"{BUSY} or more applications at the company in the past {WEEK.days} days, and this role is scattered "
            "from every one still in progress there (a different kind of work, or "
            f"{rolespread.LEVELS_APART} or more levels apart)",
    "turned_down": f"{TURNED_DOWN} or more rejections from the company after a call (a screen, a round or an "
                   f"interview on record) in the past 6 months: hold off there, don't skip. Rejections with no call "
                   f"on record never hold a job back: {TURNED_DOWN} or more only say to find a referral first. Older "
                   "ones don't count, and a live conversation there outweighs them",
    "apply_limit": "the company limits applications (jobwatch limit) and every one its window allows is used, "
                   "rejected and withdrawn ones included: hold off until the next one opens",
    "under_floor": "the posted pay, or Levels.fyi's median base when none is posted, is under pay.floor",
    "knockout": "the posting states a must-have your own files say you'd answer No to (jobwatch knockouts), and "
                "you haven't chosen to apply anyway",
    "travel": "the posting states more travel than filters.max_travel (never an \"up to\" figure), and you haven't "
              "chosen to apply anyway",
    "must_haves": "the fit score found fewer than half the must-haves fully met",
    "place": "the job is on-site only outside your places (filters.locations), whatever its remote flag says: "
             "listed in two or more places, or asking for office time",
    "pay": f"the posted pay, or Levels.fyi's ask when none is posted, reaches pay.target. Pay alone doesn't make a "
           f"job worth applying to: with a fit score under {CLOSE} it isn't a reason, and a job never scored is "
           "told to score it first",
    "place_office": "the job is on-site only outside your places but its company has a nearby office "
                    "(filters.nearby_offices): it shows, with the ask to work from that office",
    "place_tied": "the job is tagged remote, but its text ties it to the company's offices (commuting distance, "
                  "\"join our team in our ... offices\") and names none of your places: confirm first",
    "strong_fit": f"a fit score of {STRONG_FIT} or more",
    "contact": "someone you know works there",
    "fresh": f"posted in the last {FRESH} days (only alongside another reason to queue)",
}


def explain(cfg: Config, store: Store, key: str) -> dict:
    """One job's suggestion as its card would show it now: {"key", "title", "places", "fit" (the score the card
    shows, None when unscored), "why" (the Why row's bullets beside that bottom line, see why_points), "verdict" (the
    bottom line), "link" ({"city", "url"} when the advice names a nearby office's city, else None)}, with no expected
    pay (that's looked up in the background). KeyError for a key that names no job."""
    job, record = store.find(key)
    known = load_contacts(cfg)
    e = Entry(job, record, 0, [], fit=brief(job_fit(cfg, store, job.key)), duplicate=Index(store).match(job, record),
              contacts=known.at(job.display_company, job.company) if known else [])
    knockout.mark(cfg, store, [e])
    history = History(store, quiet=cfg.quiet, cfg=cfg)
    said = None if past_advice(record) else advise(cfg, e, history)
    fit = e.fit.get("score") if e.fit else None
    bottom = (verdict(e, history, said) or {}).get("text")
    why = [] if past_advice(record) else why_points(said, e.fit, bottom or "",
                                                    queued=(record or {}).get("status") == "queued")
    return {"key": job.key, "title": job.title, "places": job.places, "fit": None if fit is None else round(fit),
            "why": why, "verdict": bottom, "link": (said.link or None) if said else None}


def why_text(points: list[dict]) -> str:
    """The Why bullets as `jobwatch advice KEY` prints them: + in its favor, · from the score, x against, ! ask first,
    ? score first."""
    if not points:
        return "  why:     none"
    marks = {"favor": "+", "note": "·", "skip": "x", "ask": "!", "score": "?"}
    return "  why:\n" + "\n".join(f"    {marks[p['sign']]} {p['text']}" for p in points)


def summary(cfg: Config, store: Store, entries: list[Entry]) -> dict:
    """How the advice falls across these jobs (Today's, say): {"jobs", "by_action": {queue, skip, none},
    "by_reason": {code: jobs}}, with no expected pay (that's looked up in the background)."""
    history = History(store, quiet=cfg.quiet, cfg=cfg)
    by_action, by_reason = Counter(), Counter()
    for e in entries:
        said = advise(cfg, e, history, None)
        by_action[said.action if said else "none"] += 1
        by_reason.update(said.codes if said else [])
    return {"jobs": len(entries), "by_action": {a: by_action[a] for a in ("queue", "ask", "score", "skip", "none")},
            "by_reason": dict(by_reason.most_common())}


def summary_text(s: dict) -> str:
    a = s["by_action"]
    ask = f", ask first {a['ask']}" if a.get("ask") else ""
    score = f", score first {a['score']}" if a.get("score") else ""
    lines = [f"{plural(s['jobs'], 'job')}: queue {a['queue']}{ask}{score}, skip {a['skip']}, no suggestion {a['none']}"]
    lines += [f"  {n:>5}  {code}: {REASONS.get(code, '')}" for code, n in s["by_reason"].items()]
    return "\n".join(lines)
