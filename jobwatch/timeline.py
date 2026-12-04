"""The interview rounds of one application, as a timeline: the rounds that are done, the next one, and what isn't
scheduled yet (never invented).

Rounds are structured records (store.interview_rounds): kind (one of rounds.ROUNDS, or "" for an interview or call
that says no more), day, time, length, who, mode, outcome, note, and where it came from (`source`):
  next_step  written when `mark --next` / `--round` sets or moves the next step: the step's meeting is kept as a
             scheduled round, and when the step is replaced a round whose time has passed becomes done
  you        added or edited by hand (the Details dialog, `jobwatch rounds`, the MCP tool)
  inferred   proposed from the dated History lines by `jobwatch rounds --backfill`, written only on --apply
A round the person deleted, or an offer they put away, is remembered by day and kind (store.declined_rounds), so
the same line doesn't offer it again.

`build` joins the stored rounds with the meeting the application's next step names right now (so an application
that was never synced shows its next round too) and says which round is next. `infer` reads the dated History
lines for rounds that were held; it only proposes, nothing here writes."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from . import ics, rounds
from .store import ENDED, OVER, STAGES

STATES = ("scheduled", "done")
MODES = {"teams": "Teams", "zoom": "Zoom", "google meet": "Google Meet", "meet link": "Google Meet",
         "webex": "Webex", "phone": "Phone", "dial-in": "Phone", "dial in": "Phone", "on-site": "Onsite",
         "onsite": "Onsite", "in person": "Onsite", "in-person": "Onsite", "video": "Video"}
_MODE = re.compile(r"\b(" + "|".join(sorted((re.escape(m) for m in MODES), key=len, reverse=True)) + r")\b", re.I)

# What each kind of round is, for the tooltips (the page shows these next to the kind names).
KIND_HELP = {
    "recruiter_screen": "A short first call with a recruiter: your background, pay range, timing.",
    "coding_assessment": "A take-home project or a timed online coding test (CodeSignal, HackerRank), done on your "
                         "own: not a live interview.",
    "hiring_manager": "A conversation with the person you would work for: the team, the work, how you fit.",
    "technical": "A coding or hands-on technical interview.",
    "system_design": "You design a system on a whiteboard or document and talk through the trade-offs.",
    "panel": "Several interviews in a row, or a panel, often called the onsite loop.",
    "executive": "A VP or executive conversation, usually near the end.",
    "hr": "A people or HR conversation: values, logistics, references.",
    "informal": "A casual coffee or chat with no formal evaluation.",
    "offer_call": "The call where they talk about the offer.",
    "": "An interview or call that doesn't say what kind it is.",
}

_NAME = r"[A-Z][a-z'’-]+(?:\s+[A-Z][a-z'’-]+){0,2}"
_WHO = re.compile(rf"\bwith\s+({_NAME}(?:(?:,\s*|\s+and\s+|\s*&\s*){_NAME})*)")
NOT_NAMES = {"Teams", "Zoom", "Meet", "Webex", "Google", "Phone", "Slack", "Calendly", "The", "Their",
             "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Mon", "Tue", "Wed",
             "Thu", "Fri", "Sat", "Sun", "January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December", "Jan", "Feb", "Mar", "Apr", "Jun", "Jul", "Aug",
             "Sep", "Oct", "Nov", "Dec", "Hr", "Hiring", "Recruiter", "Team", "Panel"}


kind_from_text = rounds.kind_from_text  # lives in rounds.py: ics.py needs it for a meeting's default length


def label(kind: str) -> str:
    """The kind's name as shown: "Panel / onsite loop", or "Interview" for a round of no known kind."""
    return rounds.label(kind) or "Interview"


def mode_from_text(text: str | None) -> str:
    """Where a meeting is held, from its words ("Zoom", "phone"), else ""."""
    m = _MODE.search(text or "")
    return MODES[m.group(1).lower()] if m else ""


def who_from_text(text: str | None) -> str:
    """The people a text says the meeting is with ("call with Dana Lee and Sam Ortiz"), else "". Capitalised words
    after "with" that are not names (Teams, a weekday, a month) are left out."""
    names = []
    for m in _WHO.finditer(text or ""):
        for name in re.split(r",\s*|\s+and\s+|\s*&\s*", m.group(1)):
            if name.split()[0] not in NOT_NAMES and name not in names:
                names.append(name)
    return ", ".join(names)


def clock(value: str | None) -> str:
    """A time as HH:MM (24-hour), "" for none; ValueError for what isn't a time. Takes 14:30, 2:30 PM and 2pm."""
    text = (value or "").strip()
    if not text or text.lower() == "none":
        return ""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*([ap])?\.?m?\.?", text, re.I)
    if m and (hour := int(m.group(1))) < 24 and int(m.group(2) or 0) < 60 and (m.group(2) or m.group(3)):
        if m.group(3):
            if not 1 <= hour <= 12:
                raise ValueError(f"{value!r} isn't a time: use 14:30 or 2:30 PM")
            hour = hour % 12 + (12 if m.group(3).lower() == "p" else 0)
        return f"{hour:02d}:{m.group(2) or '00'}"
    raise ValueError(f"{value!r} isn't a time: use 14:30 or 2:30 PM")


def _local(m: ics.Meeting) -> tuple[datetime, datetime]:
    """A meeting's start and end on this computer's clock (a time the text gave no zone for is already that)."""
    return (m.start.astimezone().replace(tzinfo=None), m.end.astimezone().replace(tzinfo=None)) if m.zoned \
        else (m.start.replace(tzinfo=None), m.end.replace(tzinfo=None))


def live_meetings(rec: dict, today: date | None = None) -> list[dict]:
    """The meetings an application's next step names right now, as round dicts (no id, source next_step): one for
    each clause that reads as a meeting with a time; else, past the applied stage, one with no day when the step
    names a meeting and gives no time ("panel interview, the recruiter to schedule"). None once it has ended."""
    if rec.get("status") in ENDED:
        return []
    today = today or date.today()
    step, rid, length = rec.get("next_step"), rec.get("round") or None, rounds.length_of(rec)
    whole = ics.meeting(step, today, rid, length)
    clauses = [step or ""] if whole else [c for c in re.split(r"[;\r\n]+", step or "") if c.strip()]
    found = []
    for clause in clauses:
        m = ics.meeting(clause, today, rid, length)
        if not m:
            continue
        start, end = _local(m)
        kind = rid if len(clauses) == 1 and rid else kind_from_text(clause) or rid or ""
        found.append({"kind": kind, "day": start.date().isoformat(), "time": start.strftime("%H:%M"),
                      "length": round((end - start) / timedelta(minutes=1)), "who": who_from_text(clause),
                      "mode": mode_from_text(clause), "text": " ".join(clause.split()), "source": "next_step"})
    if not found and rec.get("status") != "applied" and ics.names_meeting(step, rid):
        found.append({"kind": rid or kind_from_text(step), "day": None, "time": "", "length": length,
                      "who": who_from_text(step), "mode": mode_from_text(step),
                      "text": " ".join((step or "").split()), "source": "next_step"})
    return found


def held(item: dict, now: datetime) -> bool:
    """Whether a scheduled round's time has passed: its end if it has a time, else the end of its day."""
    if not item.get("day"):
        return False
    start = datetime.combine(date.fromisoformat(item["day"]), datetime.min.time())
    if item.get("time"):
        h, m = map(int, item["time"].split(":"))
        length = item.get("length") or rounds.default_length(item.get("kind"))
        return start.replace(hour=h, minute=m) + timedelta(minutes=length) <= now
    return start + timedelta(days=1) <= now


def _same(a: dict, b: dict) -> bool:
    return (a.get("day"), a.get("time") or "") == (b.get("day"), b.get("time") or "")


def short_day(day: str | None) -> str:
    if not day:
        return ""
    d = date.fromisoformat(day)
    return f"{d:%a %b} {d.day}"


def ampm(t: str) -> str:
    h, m = map(int, t.split(":"))
    return f"{h % 12 or 12}{f':{m:02d}' if m else ''} {'AM' if h < 12 else 'PM'}"


# "a four-round interview process", "4 rounds of interviews", "interview process has 3 stages", "3-step process".
_NUMBER = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_N = r"(\d|two|three|four|five|six|seven)"
_TYPICAL = re.compile(
    rf"\b{_N}[- ](?:stage|step|round)s?(?:[- ]interview)?(?: interview)?(?: process)"
    rf"|\binterview process[^.\n]{{0,40}}?\b{_N}\s+(?:stages|steps|rounds)"
    rf"|\b{_N} rounds? of interviews?", re.I)


def typical_rounds(text: str | None) -> int | None:
    """How many rounds a posting says its process has, when it does ("a four-round interview process"), else None.
    Only a hint, shown as "typical, not confirmed"."""
    for m in _TYPICAL.finditer(text or ""):
        word = next(g for g in m.groups() if g).lower()
        n = _NUMBER.get(word) or int(word)
        if 2 <= n <= 8:
            return n
    return None


def build(rec: dict, stored: list[dict], text: str | None = None, today: date | None = None,
          now: datetime | None = None) -> dict:
    """The timeline of one application: `items` in order (each with a `state`: done, held (its time has passed and
    no outcome is recorded yet), next (the first one ahead) or scheduled (later ones)), counts, the `next` item,
    `number` (which round the next one is, else how many have happened), `typical` (a hint from the posting) and
    `chip`, the one line the lists show ("Round 3 of ? · next: Panel Mon Nov 30")."""
    today, now = today or date.today(), now or datetime.now()
    items = [dict(r) for r in stored]
    for lm in live_meetings(rec, today):
        # A step that names no day is the round of its kind that is already dated and still ahead, if there is one
        # (the day and time the person added with `jobwatch rounds`), else one with no day yet.
        have = any(_same(lm, r) for r in items) if lm["day"] else any(
            r["state"] == "scheduled" and (not r.get("day") or (lm["kind"] and r["kind"] == lm["kind"]
                                                                and not held(r, now))) for r in items)
        if not have:
            items.append({**lm, "id": None, "state": "scheduled", "outcome": "", "note": ""})
    items.sort(key=lambda r: (r["state"] != "done" and not r.get("day"), r.get("day") or "", r.get("time") or ""))
    nxt = None
    for r in items:
        r["label"] = label(r["kind"])
        r["inferred"] = r.get("source") == "inferred"
        r["final"] = bool(r.get("final"))
        if r["state"] == "scheduled":
            if held(r, now):
                r["state"] = "held"
            elif nxt is None:
                r["state"], nxt = "next", r
    for n, r in enumerate(items, 1):
        r["number"] = n
    done = sum(r["state"] == "done" for r in items)
    late = sum(r["state"] == "held" for r in items)
    tl = {"items": items, "done": done, "held": late, "next": nxt, "typical": typical_rounds(text),
          "number": nxt["number"] if nxt else done + late or None, "over": rec.get("status") in OVER,
          "total": known_total(items)}
    tl["chip"] = chip(tl)
    return tl


def known_total(items: list[dict]) -> int | None:
    """How many rounds the process has, when it says so: the last round, and only it, is flagged final (the person
    said it is the last), so the number is the rounds there are, this one included. None otherwise, also when a
    round comes after the one flagged final (the data disagrees with itself: say "?", never guess)."""
    finals = [r for r in items if r.get("final")]
    return len(items) if len(finals) == 1 and finals[0] is items[-1] else None


def chip(tl: dict) -> str | None:
    """The one-line summary: "Round 3 of ? · next: Panel Mon Nov 30" (of ~4 when the posting says four rounds; of 3 and
    "· final" when the next round is flagged the last one), "Round 2 held · how did it go?", "2 rounds done · none
    scheduled", None for an application with no rounds. An application that is over (rejected, withdrawn) says only
    how many rounds it had ("2 rounds done"): nothing is to come."""
    n, done, late, nxt = tl["number"], tl["done"], tl["held"], tl["next"]
    if tl.get("over"):  # a round never marked done may not have been held, so only the done ones count
        return f"{done} round{'s' * (done != 1)} done" if done else None
    if not n:
        return None
    total = tl.get("total")
    of = str(total) if total else f"~{tl['typical']}" if tl["typical"] else "?"
    if nxt:
        when = " ".join(x for x in (short_day(nxt.get("day")), nxt.get("time") and ampm(nxt["time"])) if x)
        last = " · final" if total and nxt.get("final") else ""
        return f"Round {n} of {of}{last} · next: {nxt['label']}" + (f" {when}" if when else ", not dated yet")
    if late:
        return f"Round {done + late} held · how did it go?"
    return f"{done} round{'s' * (done != 1)} done · none scheduled"


def public(r: dict) -> dict:
    """A stored round row as the API and the CLI show it."""
    return {**{k: r.get(k) for k in ("id", "kind", "state", "day", "time", "length", "who", "mode", "outcome", "note",
                                     "source")}, "final": bool(r.get("final"))}


# -- the backfill: done rounds proposed from the dated History lines

_ENTRY = re.compile(r"\s(?=\d{4}-\d{2}-\d{2}: )")
_LEAD_DAY = re.compile(r"^\s*(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?:\s+\d{1,2}:\d{2}\s*[AP]M)?\b", re.I)
_ANY_DAY = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?![\d/])")
_SENTENCE = re.compile(r"(?<=[.;!?])\s+|\s+[-–—]\s+")
# A sentence that says the round was held (done, went well, we spoke) ...
_HELD = re.compile(r"\b(?:done|completed|finished|interviewed|spoke|talked|met|debriefed|went (?:well|badly|fine|ok)|"
                   r"did (?:well|great|fine))\b|\bround:", re.I)
# A message written or sent is not a round, whatever round it is about: "thank-you sent to the panel", "texted: the
# loop went well", "emailed everyone I met". Held words count only ahead of the first sign of one ("Panel done,
# thank-you sent"). A coding assignment is itself sent in, so there only the messaging words count, not "sent".
_MESSAGING = (r"\bthank[- ]?you|\bthanks (?:note|e-?mail)|\bfollow[- ]?up (?:note|e-?mail|message|text)|"
              r"\bfollow(?:ed|ing)[- ]up\b|\b(?:e-?mailed|texted|messaged|forwarded)\b|\bwrote (?:to|back)\b|"
              r"\b(?:e-?mail|text|message) (?:from|to)\b")
_MESSAGE = re.compile(_MESSAGING, re.I)
_MESSAGE_OR_SENT = re.compile(_MESSAGING + r"|\bre-?sent\b|\bsent\b(?=[^,:]{0,60}?\bto\b)|"
                              r"\b(?:e-?mail|text|message|note|recap|follow[- ]?up) sent\b", re.I)
# A sentence that points back at a round already had ("spoke with Dana after the panel", "debriefed about the loop").
_BACK = re.compile(r"\b(?:after|since|following|about|regarding|(?:feedback|debrief) (?:on|from|for))\s+"
                   r"(?:the|that|my|our)\s+(?:[\w/'’-]+\s+){0,2}?(?:panel|on-?site|loop|screen|round|interview|call)\b"
                   r"|\b(?:panel|loop|interview|round) (?:feedback|debrief)\b", re.I)
BACK_DAYS = 60  # how long before the line the round it points back at can be
# ... unless it is about setting one up, waiting on it, or one that did not happen. ("Will Park" is a person.)
_SETTING_UP = re.compile(r"\b(?:schedul\w*|invit\w*|availab\w*|book(?:ed|ing)|confirm\w*|"
                         r"(?<!with )will(?!(?-i: [A-Z][a-z]))|would|upcoming|next|"
                         r"waiting|reminder|to (?:set|arrange)|send dates|propos\w*|reply|replied|draft\w*|"
                         r"ask(?:ed)? (?:the |them )?(?:for|to)|tomorrow|prep(?:are)? for|form|"
                         r"did not|didn't|no-?show|cancel\w*|postpon\w*|reschedul\w*|if passed|not happen)\b", re.I)
# A coding assignment is taken alone, so its line seldom says "done" the way a meeting's does: it needs a word for
# doing it or handing it in (_DID), and doesn't count when it says one was sent over or is awaited. A line that only
# names one ("take-home terms", "AI is fine on the take-home") says nothing of taking it.
CODING = "coding_assessment"
_DID = re.compile(r"\b(?:took|taken|did|done|complet\w+|finish\w+|submit\w+|solved|passed|failed|scored|sent|"
                  r"e-?mailed|uploaded|pushed|handed (?:it )?in|turned (?:it )?in|spent|wrapped up|"
                  r"went (?:well|badly|fine|ok))\b", re.I)
_CODING_PENDING = re.compile(r"\b(?:wait\w*|receiv\w*|link|due|deadline|assigned|sent (?:me|you|over)|pending|"
                             r"expect\w*)\b", re.I)
# ... or says it is being put off or is still to be taken ("deferred the take-home", "the test was moved to next
# week"; not "pushed the take-home to GitHub").
_CODING_TEST = r"(?:assessment|assignment|test|challenge|exercise|take-?home|code ?signal|hacker ?rank)"
_NOT_TO_GIT = r"(?!\s+(?:up\s+)?to\s+(?:git|the repo))"
_PUT_OFF = re.compile(
    r"\b(?:decid\w+|plan\w*|want\w*|going|chose|intend\w*)\s+to\s+(?:push|put|move|defer|delay|take|do|wait|practi)\w*"
    r"|\b(?:push(?:ed|es|ing)?|put(?:s|ting)? off|defer\w*|delay\w*|mov(?:e|ed|es|ing))\s+(?:(?:back|out|off)\s+)?"
    rf"(?:the|my|his|her|their|our|that|this)\s+(?:[\w-]+\s+){{0,3}}?{_CODING_TEST}\b{_NOT_TO_GIT}"
    rf"|\b{_CODING_TEST}\s+(?:(?:was|is|got|has been)\s+)?(?:pushed|put off|deferred|delayed|moved (?:back|out|to))\b"
    rf"{_NOT_TO_GIT}"
    r"|\b(?:not (?:yet )?(?:taken|started)|yet to (?:take|do|start)|(?:has|have)n't taken)\b", re.I)
# Words of the person who was there ("done", "we spoke"), ahead of which nothing above counts against them.
_FIRST_HAND = re.compile(r"\b(?:done|completed|finished|interviewed|spoke|talked|met|debriefed|took|submitted)\b", re.I)
# A verdict on a round passed on by someone, after word of where it came from ("Dana wrote: the design interview went
# well"): it is about a round already had, not one held the day the news came.
_VERDICT = re.compile(r"\b(?:went (?:well|badly|fine|ok)|did (?:well|great|fine|badly)|passed|advanced|liked|"
                      r"moved (?:me )?(?:forward|on))\b", re.I)
_RELAY = re.compile(r"\b(?:e-?mail|portal|whats ?app|said|says|told|wrote|heard|relayed|(?-i:per (?=[A-Z])))\b", re.I)
# A line listing rounds already had, each with its day ("Intro call with Sam 11/03, HM round 11/10").
_RECAP_ITEM = re.compile(r"(?:(?:an?|the)\s+)?(?P<what>(?:[\w/-]+\s+){0,3}?(?:call|round|screen|interview|loop|panel|"
                         r"intro|chat)(?:\s+with\s+(?-i:[A-Z])[\w'’-]+(?:\s+(?-i:[A-Z])[\w'’-]+){0,2})?)\s+"
                         r"(?:on\s+)?(?P<day>(?<![\d/])\d{1,2}/\d{1,2}(?:/\d{2,4})?)[.;!]?", re.I)
_GENERIC = re.compile(r"\b(call|interview|chat|round|meeting|conversation)\b", re.I)
_WELL = re.compile(r"\b(?:went well|did (?:well|great)|advanced|moved (?:me )?(?:forward|on))\b", re.I)
_BAD = re.compile(r"\bwent badly\b", re.I)
_FAILED = re.compile(r"\b(rejected|declined|not moving forward|won't be moving|will not be moving)\b", re.I)
MAX_NOTE = 140


def _entries(note: str | None) -> list[tuple[str | None, str]]:
    """A note's dated lines, oldest first, as (day, text); text before the first dated line has no day."""
    out = []
    for part in _ENTRY.split(" ".join((note or "").split())):
        m = re.match(r"(\d{4}-\d{2}-\d{2}): (.*)$", part)
        out.append((m.group(1), m.group(2)) if m else (None, part))
    return [e for e in out if e[1]]


def _day_in(match: re.Match, near: date) -> date | None:
    mo, d, y = int(match.group(1)), int(match.group(2)), match.group(3)
    try:
        if y:
            return date(int(y) + 2000 if len(y) == 2 else int(y), mo, d)
        on = date(near.year, mo, d)
        return on if on <= near + timedelta(days=31) else date(near.year - 1, mo, d)
    except ValueError:
        return None


def _compatible(a: str, b: str) -> bool:
    """Whether two rounds' kinds can be the same round's: equal, or either of no known kind."""
    return not a or not b or a == b


def _says_held(sentence: str, kind: str) -> bool:
    """Whether a sentence about a round of this kind says it happened (and isn't only about a message)."""
    if kind == CODING:  # "took the CodeSignal test": doing it, not being sent one, awaiting one or putting it off
        about, message = rounds.kind_words(CODING, sentence), _MESSAGE.search(sentence)
        return bool(_DID.search(sentence)) and not (_CODING_PENDING.search(sentence) or _put_off(sentence)
                                                    or (message and message.start() < about.start()))
    held_word, message = _HELD.search(sentence), _MESSAGE_OR_SENT.search(sentence)
    return bool(held_word) and not (message and message.start() < held_word.start())


def _put_off(sentence: str) -> bool:
    """Whether a sentence puts an assessment off or leaves it still to take, with nothing first-hand ahead of that."""
    if not (m := _PUT_OFF.search(sentence)):
        return False
    first = _FIRST_HAND.search(sentence)
    return not (first and first.start() < m.start())


def _reported(before: str, sentence: str) -> bool:
    """Whether a sentence passes on someone's verdict on a round: it has one, nothing first-hand, and word of where
    it came from ahead of it, in the sentence or earlier in the line (`before`)."""
    verdict = _VERDICT.search(sentence)
    return bool(verdict and not _FIRST_HAND.search(sentence)
                and _RELAY.search(f"{before} {sentence[:verdict.start()]}"))


def _recap(sentence: str, logged: date) -> list[tuple[str, date, str]]:
    """The rounds a sentence lists as had, as (kind, day, words): two or more of "<which round> <day>" between commas
    and nothing else, every day before the line's own. [] for any other sentence."""
    if _SETTING_UP.search(sentence):
        return []
    found = []
    for part in sentence.split(","):
        m = _RECAP_ITEM.fullmatch(part.strip())
        if not m or not (kind := kind_from_text(m["what"])):
            return []
        on = _day_in(_ANY_DAY.search(m["day"]), logged)
        if not on or not logged - timedelta(days=60) <= on < logged:
            return []
        found.append((kind, on, part.strip().rstrip(".;!")))
    return found if len(found) > 1 else []


def _only_points_back(sentence: str, kind: str) -> bool:
    """Whether the only mention of a round of this kind is one pointing back at it ("after the panel")."""
    if not any(_compatible(kind_from_text(m.group(0)), kind) for m in _BACK.finditer(sentence)):
        return False
    rest = _BACK.sub(" ", sentence)
    return kind_from_text(rest) != kind if kind else not _GENERIC.search(rest)


def infer(rec: dict, today: date | None = None) -> list[dict]:
    """The rounds an application's dated History lines say were held, as proposals (state done, source inferred,
    sorted by day), at most one for each day and kind. A line counts when one of its sentences names a round and
    says it happened ("11/13 HM round: Sam asked about ..."), not when it is about setting one up, waiting or
    putting an assessment off, or records a message (a thank-you, a follow-up, an email or text); and when a
    sentence only lists rounds had with their days (_recap). The day is the one inside the sentence ("the 11/13
    call"), else the line's own; a future day is never a held round. `who` is the people after "with"; the sentence
    itself is kept (shortened) as the note."""
    return [p for p, _, _ in _read(rec, today)]


def _read(rec: dict, today: date | None = None) -> list[tuple[dict, set[str], bool]]:
    """infer's proposals, each with what says it may be a round already had: the days its sentences name, and
    whether they only point back at one."""
    today = today or date.today()
    found: list[dict] = []
    named: list[set[str]] = []
    back: list[bool] = []

    def add(kind: str, on: date, who: str, mode: str, outcome: str, note: str, days: set[str], points_back: bool):
        at = next((i for i, r in enumerate(found) if r["day"] == on.isoformat() and _compatible(r["kind"], kind)),
                  None)
        if at is not None:
            same = found[at]
            same["kind"], same["who"] = same["kind"] or kind, same["who"] or who
            named[at] |= days
            back[at] = back[at] and points_back
            return
        found.append({"kind": kind, "state": "done", "day": on.isoformat(), "time": "", "length": None,
                      "who": who, "mode": mode, "outcome": outcome, "note": note[:MAX_NOTE].rstrip(),
                      "source": "inferred"})
        named.append(days)
        back.append(points_back)

    for day_text, text in _entries(rec.get("note")):
        lead = _LEAD_DAY.match(text)
        if not (logged := date.fromisoformat(day_text) if day_text else today if lead else None):
            continue  # an undated line says when only by starting with its day ("11/13 HM round: ...")
        sentences = _SENTENCE.split(text)
        for n, sentence in enumerate(sentences):
            if listed := _recap(sentence, logged):
                for kind, on, words in listed:
                    if on <= today:
                        add(kind, on, who_from_text(words), mode_from_text(words), "", words, {on.isoformat()}, False)
                continue
            kind = kind_from_text(sentence)
            if _SETTING_UP.search(sentence) or not _says_held(sentence, kind):
                continue
            if not kind and not _GENERIC.search(sentence):
                continue
            inside = [d for m in _ANY_DAY.finditer(sentence) if (d := _day_in(m, logged))]
            # two days, or one ahead of the line, name other meetings: this one was held the day the line is from
            on = inside[0] if len(inside) == 1 and inside[0] <= logged else logged
            if on > today or on < logged - timedelta(days=60):
                continue
            plain = " ".join(sentence.split())
            if lead and plain.startswith(lead.group(0).strip()):
                plain = plain[len(lead.group(0).strip()):].lstrip(" :-–—")
            outcome = "Not moving forward" if _FAILED.search(sentence) else "Went badly" if _BAD.search(
                sentence) else "Went well" if _WELL.search(sentence) else ""
            add(kind, on, who_from_text(sentence), mode_from_text(sentence), outcome, plain,
                {d.isoformat() for d in inside},
                _only_points_back(sentence, kind) or _reported(" ".join(sentences[:n]), sentence))
    return sorted(zip(found, named, back, strict=True), key=lambda x: x[0]["day"])


def _already_had(proposal: dict, named: set[str], points_back: bool, had: list[dict]) -> bool:
    """Whether a proposal is one of the rounds `had`: the same day, or an earlier one its lines refer back to (they
    name its day, or only point back at it). Kinds must be compatible."""
    day = proposal["day"]
    earliest = (date.fromisoformat(day) - timedelta(days=BACK_DAYS)).isoformat()

    def referred(had_day: str) -> bool:
        return had_day < day and (had_day in named or (points_back and had_day >= earliest))

    return any(_compatible(r["kind"], proposal["kind"]) and r.get("day") and (r["day"] == day or referred(r["day"]))
               for r in had)


def new_proposals(rec: dict, stored: list[dict], today: date | None = None,
                  declined: list[dict] | tuple = ()) -> list[dict]:
    """infer's proposals the application doesn't have yet: no round of a compatible kind (the same, or none either
    side) stored, named by its next step or proposed from an earlier line, on that day or on an earlier one the line
    refers back to. `declined` are the rounds the person said no to (store.declined_rounds: one they deleted, an
    offer they put away), which count the same way."""
    had = [*stored, *live_meetings(rec, today), *declined]
    out: list[dict] = []
    for proposal, named, points_back in _read(rec, today):
        if not _already_had(proposal, named, points_back, [*had, *out]):
            out.append(proposal)
    return out


# -- with the store

def for_job(store, job, rec: dict, stored: list[dict] | None = None, today: date | None = None,
            now: datetime | None = None) -> dict:
    """An application's timeline: its stored rounds (read here unless `stored` is given) and its next step."""
    if stored is None:
        stored = store.rounds_for([job.key]).get(job.key, [])
    return build(rec, stored, job.description, today, now)


def timelines(store, rows: list[tuple]) -> dict[str, dict]:
    """Every application's timeline by key (one read of all their rounds, however many applications there are)."""
    every = store.rounds_for([j.key for j, _ in rows])
    return {job.key: for_job(store, job, rec, every.get(job.key, [])) for job, rec in rows}


def _mark(r: dict) -> dict:
    """What one dot of the lists' strip is: its round's number, state, kind, day and time."""
    return {k: r.get(k) for k in ("number", "state", "label", "day", "time")}


def summaries(store, rows: list[tuple], tls: dict[str, dict] | None = None) -> dict[str, dict]:
    """The lists' view of each application's timeline, by key: the chip, the counts, the next round and the dots
    (the states of its rounds in order), for applications that have rounds. `tls` is timelines() when the caller
    has it already."""
    tls = timelines(store, rows) if tls is None else tls
    out = {}
    for job, _ in rows:
        tl = tls[job.key]
        if tl["items"]:
            nxt = tl["next"]
            shown = [r for r in tl["items"] if not tl["over"] or r["state"] in ("done", "held")]
            out[job.key] = {"chip": tl["chip"], "done": tl["done"], "held": tl["held"], "number": tl["number"],
                            "typical": tl["typical"], "over": tl["over"], "total": tl["total"],
                            "dots": [r["state"] for r in shown],
                            # what each dot is, for its name on hover and for screen readers
                            "marks": [_mark(r) for r in shown],
                            # which dot is the final round (the page draws it as a flag), when the total is known
                            "final_dot": next((i for i, r in enumerate(shown) if r.get("final")), None)
                            if tl["total"] else None,
                            "next": nxt and {**{k: nxt.get(k) for k in ("kind", "label", "day", "time", "length")},
                                             "final": bool(nxt.get("final"))}}
    return out


def found_counts(store, rows: list[tuple]) -> dict:
    """How many rounds the notes could add, and to how many of these applications: for the Applications page's
    one dismissible line. `proposals` says which they are (key, day, kind), so "Not now" puts away just those."""
    keys = [j.key for j, _ in rows]
    every, declined = store.rounds_for(keys), store.declined_rounds(keys)
    found = [{"key": j.key, "day": p["day"], "kind": p["kind"]} for j, rec in rows
             for p in new_proposals(rec, every.get(j.key, []), declined=declined.get(j.key, []))]
    return {"rounds": len(found), "applications": len({f["key"] for f in found}), "proposals": found}


def payload(store, job, rec: dict) -> dict:
    """The Details dialog's rounds: the timeline (`next` is the number of the next round), what each kind is, and
    the rounds the History lines could add (`proposed`: offered, never written without a click)."""
    store.sync_rounds(job.key)  # the next step's meeting has a row of its own, so it can be edited
    stored = store.rounds_for([job.key]).get(job.key, [])
    tl = build(rec, stored, job.description)
    return {**tl, "next": tl["next"]["number"] if tl["next"] else None,
            "kinds": [{"id": k, "label": v[0], "help": KIND_HELP[k]} for k, v in rounds.ROUNDS.items()]
            + [{"id": "", "label": "Other interview or call", "help": KIND_HELP[""]}],
            "proposed": [] if rec.get("status") not in STAGES else new_proposals(
                rec, stored, declined=store.declined_rounds([job.key]).get(job.key, []))}


def change(store, key: str, action: str, round_id: int | None = None, **fields) -> dict:
    """add, edit, done or delete one round of an application (fields: kind, state, day, time, length, who, mode,
    outcome, note, final). A round the next step names can't be moved from here (its day and time are the step's words),
    but its kind and length go to the application. Returns {"id": ...} for an add."""
    job, _ = store.find(key)
    if fields.get("kind") == "other":
        fields["kind"] = ""
    if action == "add":
        return {"id": store.add_round(job.key, **fields)}
    if round_id is None:
        raise ValueError(f"{action} needs the round's id")
    old = store.get_round(job.key, round_id)
    if action == "delete":
        store.delete_round(job.key, round_id)
    elif action == "done":
        store.finish_round(job.key, round_id, fields.pop("outcome", "") or "", fields.pop("note", None))
        if fields:
            store.edit_round(job.key, round_id, **fields)
    elif action == "edit":
        steps = old["source"] == "next_step" and old["state"] == "scheduled"
        if steps and any(k in fields and (fields[k] or "") != (old[k] or "") for k in ("day", "time")):
            raise ValueError("this round comes from the next step: change the step to move it")
        if steps:
            for name in ("kind", "length"):
                if fields.get(name) is not None:
                    store.track(job.key, **{"round" if name == "kind" else name: fields[name] or ""})
        store.edit_round(job.key, round_id, **fields)
    else:
        raise ValueError("action must be add, edit, done or delete")
    return {}


def flag_next(store, key: str, final: bool) -> int:
    """Flag (or unflag) the application's next scheduled round as the final one: the round `mark --next` made from
    the step. Returns its id; says so when there is no scheduled round."""
    job, rec = store.find(key)
    store.sync_rounds(job.key)
    tl = for_job(store, job, rec)
    nxt = tl["next"]
    if not nxt or not nxt.get("id"):
        raise ValueError(f"{job.key} has no scheduled round to flag: set a dated next step with --round first")
    store.edit_round(job.key, nxt["id"], final=final)
    return nxt["id"]


def proposals(store, only: list[str] | None = None, today: date | None = None,
              offered: bool = False) -> list[tuple[str, dict, list[dict]]]:
    """The backfill: (key, record, proposed rounds) for each application, or just those named (`only`). A round the
    person deleted is never proposed again. With `offered` (the page's offer) the ones put away with "Not now" are
    left out too; asked for outright (`jobwatch rounds --backfill`) they are still listed."""
    keys = {store.find(k)[0].key for k in only} if only else None
    rows = [(j, r) for j, r in store.applications() if keys is None or j.key in keys]
    every = store.rounds_for([j.key for j, _ in rows])
    declined = store.declined_rounds([j.key for j, _ in rows], None if offered else "deleted")
    return [(j.key, r, new_proposals(r, every.get(j.key, []), today, declined.get(j.key, []))) for j, r in rows]


def unsupported(store, only: list[str] | None = None, today: date | None = None,
                listed: bool = False) -> list[tuple[str, dict, list[dict]]]:
    """(key, record, rounds) for each application (or those in `only`) with rounds once written from its notes that
    the notes, read as they are read now, no longer give: a line since read better, edited or removed. `listed`:
    every round written from notes, given still or not, to look through. Reads only."""
    keys = {store.find(k)[0].key for k in only} if only else None
    rows = [(j, r) for j, r in store.applications() if keys is None or j.key in keys]
    every = store.rounds_for([j.key for j, _ in rows])
    out = []
    for job, rec in rows:
        stored = every.get(job.key, [])
        if not (written := [r for r in stored if r.get("source") == "inferred"]):
            continue
        if listed:
            out.append((job.key, rec, written))
            continue
        own, kept = [r for r in stored if r.get("source") != "inferred"], []
        for proposal, named, points_back in _read(rec, today):
            if not _already_had(proposal, named, points_back, [*own, *kept]):
                kept.append(proposal)
        gone = [r for r in written if not any(p["day"] == r.get("day") and _compatible(p["kind"], r["kind"])
                                              for p in kept)]
        if gone:
            out.append((job.key, rec, gone))
    return out


def unsupported_text(found: list[tuple[str, dict, list[dict]]], listed: bool = False) -> str:
    """`jobwatch rounds --recheck`: the rounds listed, and how to take a false one out."""
    out = []
    for key, rec, gone in found:
        out += [f"{key}  ({rec['status']})", *(round_line(r) for r in gone)]
    total = sum(len(g) for _, _, g in found)
    if not total:
        return ("No round was written from your notes." if listed
                else "Every round written from your notes is still what the notes say.")
    what = "written from notes" if listed else "written from notes that no longer read as saying so"
    return "\n".join([*out, f"{total} round(s) in {len(found)} application(s) were {what}. Nothing is changed:",
                      "`jobwatch rounds KEY --delete ID` takes a false one out."])


def dismiss(store, offers: list[dict]) -> int:
    """Put offered rounds away ("Not now"), each by its job's key, day and kind as it was offered: the page doesn't
    offer them again. A line of the notes that says something else (another day, another kind) is offered as usual.
    Returns how many; ValueError when one isn't a proposal, with nothing kept."""
    if not (isinstance(offers, list) and offers and all(
            isinstance(o, dict) and all(isinstance(o.get(k), str) for k in ("key", "day", "kind")) for o in offers)):
        raise ValueError("send the proposals to put away: each one's key, day and kind")
    clean = [(store.find(o["key"])[0].key, date.fromisoformat(o["day"]).isoformat(), rounds.check(o["kind"]))
             for o in offers]
    store.decline_rounds(clean, "dismissed")
    return len(clean)


def apply(store, found: list[tuple[str, dict, list[dict]]]) -> int:
    """Write the proposals (source inferred). Returns how many rounds."""
    n = 0
    for key, _, props in found:
        for p in props:
            store.add_round(key, source="inferred", **{k: v for k, v in p.items() if k != "source"})
            n += 1
    return n


# -- as text, for `jobwatch rounds` and the MCP tool

def round_line(r: dict) -> str:
    """One round as a line: its id, state, when, kind, who, length, mode, outcome."""
    when = " ".join(x for x in (short_day(r.get("day")) or "no day yet", r.get("time") and ampm(r["time"])) if x)
    bits = [r["label"] if "label" in r else label(r["kind"]), f"with {r['who']}" if r.get("who") else "",
            f"{r['length']} min" if r.get("length") else "", r.get("mode") or ""]
    tail = " — ".join(x for x in (r.get("outcome"), r.get("note")) if x)
    mark = ("  (final)" if r.get("final") else "") + (
        "  (inferred from your notes)" if r.get("source") == "inferred" else "")
    ident = f"#{r['id']}" if r.get("id") else "·"
    return (f"  {ident:>5}  {r.get('state', 'scheduled'):9} {when:20} {', '.join(b for b in bits if b)}"
            + (f" — {tail}" if tail else "") + mark)


def text(title: str, tl: dict) -> str:
    """A timeline as text: the title, each round, and the line for what isn't scheduled yet."""
    if not tl["items"]:
        return (f"{title}\n  No rounds yet. Add one with `jobwatch rounds KEY --add KIND --date DAY`, "
                "or set a next step.")
    hint = f" (the posting says about {tl['typical']}: typical, not confirmed)" if tl["typical"] else ""
    later = ("  The last round is flagged final: no later rounds" if tl.get("total")
             else "  Later rounds: not scheduled yet" + hint)
    return "\n".join([title, *(round_line(r) for r in tl["items"]), later])


def backfill_text(found: list[tuple[str, dict, list[dict]]], applied: bool) -> str:
    """The backfill's proposals, for each application (key, rec, proposals): what would be written, or was."""
    out = []
    for key, rec, props in found:
        if props:
            out += [f"{key}  ({rec['status']})", *(round_line({**p, "id": None}) for p in props)]
    n, total = sum(bool(p) for _, _, p in found), sum(len(p) for _, _, p in found)
    head = f"{total} round(s) in {n} of {len(found)} application(s) " + ("written." if applied else
           "proposed. Nothing is written: look them over, then `jobwatch rounds --backfill --apply --only KEY...`.")
    return "\n".join([*out, head])
