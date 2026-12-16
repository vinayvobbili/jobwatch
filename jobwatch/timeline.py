"""The interview rounds of one application, as a timeline: the rounds that are done, the next one, and what isn't
scheduled yet (never invented).

Rounds are structured records (store.interview_rounds): kind (one of rounds.ROUNDS, or "" for an interview or call
that says no more), day, time, length, who, mode, outcome, note, and where it came from (`source`):
  next_step  written when `mark --next` / `--round` sets or moves the next step: the step's meeting is kept as a
             scheduled round, and when the step is replaced a round whose time has passed becomes done
  you        added or edited by hand (the Details dialog, `jobwatch rounds`, the MCP tool)
  inferred   proposed from the dated History lines when the person asked (`jobwatch rounds --backfill`, the
             Details dialog's From notes), written only on --apply or their press
A round the person deleted is remembered by day and kind (store.declined_rounds), so its line doesn't propose it
again. Nothing offers past rounds unasked.

`build` joins the stored rounds with the meeting the application's next step names right now (so an application
that was never synced shows its next round too) and says which round is next. `infer` reads the dated History
lines for rounds that were held; it only proposes, nothing here writes. `weighed` checks the proposals against the
other applications at the same company, so one meeting is never counted twice."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from . import dupes, ics, rounds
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


def in_words(line: dict | None) -> str:
    """Where an application's interviews stand, counted out for a model so nothing is left to work out (a chip's
    "Round 3 of 3" reads as three done): the rounds done, the next one and whether it is flagged final, and how many
    are left when the total is known, else that it is not recorded. line: a summaries() entry, or a timeline whose
    next is its item."""
    if not line:
        return "no interview rounds recorded"
    done, held, nxt = line["done"], line["held"], line["next"]
    said = [f"{done} round{'s' * (done != 1)} done"]
    if held:
        said.append(f"{held} held with no outcome recorded")
    if line.get("over"):
        return "; ".join([*said, "the application has ended"])
    if nxt:
        when = " ".join(x for x in (nxt.get("day"), nxt.get("time")) if x) or "not dated yet"
        said.append(f"next: {nxt['label']} on {when}" + (", flagged the final round" if nxt.get("final") else ""))
    if total := line.get("total"):
        left = total - done - held
        said.append(f"{total} rounds in all, {left} still to come" if left else f"{total} rounds in all, none left")
    else:
        typical = f" (the posting says about {line['typical']}: typical, not confirmed)" if line.get("typical") else ""
        said.append(f"how many rounds are left is not recorded: none is flagged final{typical}")
    if nxt and nxt.get("final"):  # a last round says nothing of when they decide: left unsaid, it gets made up
        said.append("when they decide after the final round is not recorded")
    return "; ".join(said)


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
    return [p for p, *_ in _read(rec, today)]


def _read(rec: dict, today: date | None = None) -> list[tuple[dict, set[str], bool, int]]:
    """infer's proposals, each with what says it may be a round already had (the days its sentences name, and
    whether they only point back at one) and how many days after the round its first line was written."""
    today = today or date.today()
    found: list[dict] = []
    named: list[set[str]] = []
    back: list[bool] = []
    late: list[int] = []

    def add(kind: str, on: date, who: str, mode: str, outcome: str, note: str, days: set[str], points_back: bool,
            after: int):
        at = next((i for i, r in enumerate(found) if r["day"] == on.isoformat() and _compatible(r["kind"], kind)),
                  None)
        if at is not None:
            same = found[at]
            same["kind"], same["who"] = same["kind"] or kind, same["who"] or who
            named[at] |= days
            back[at] = back[at] and points_back
            late[at] = min(late[at], after)
            return
        found.append({"kind": kind, "state": "done", "day": on.isoformat(), "time": "", "length": None,
                      "who": who, "mode": mode, "outcome": outcome, "note": note[:MAX_NOTE].rstrip(),
                      "source": "inferred"})
        named.append(days)
        back.append(points_back)
        late.append(after)

    for day_text, text in _entries(rec.get("note")):
        lead = _LEAD_DAY.match(text)
        if not (logged := date.fromisoformat(day_text) if day_text else today if lead else None):
            continue  # an undated line says when only by starting with its day ("11/13 HM round: ...")
        sentences = _SENTENCE.split(text)
        for n, sentence in enumerate(sentences):
            if listed := _recap(sentence, logged):
                for kind, on, words in listed:
                    if on <= today:
                        add(kind, on, who_from_text(words), mode_from_text(words), "", words, {on.isoformat()}, False,
                            (logged - on).days)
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
                _only_points_back(sentence, kind) or _reported(" ".join(sentences[:n]), sentence), (logged - on).days)
    return sorted(zip(found, named, back, late, strict=True), key=lambda x: x[0]["day"])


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
    refers back to. `declined` are the rounds the person deleted (store.declined_rounds), which count the same way.
    This looks at the one application only: `weighed` also looks at the others at its company."""
    return [p for p, _ in _new(rec, stored, today, declined)]


def _new(rec: dict, stored: list[dict], today: date | None, declined: list[dict] | tuple) -> list[tuple[dict, int]]:
    """new_proposals, each with how many days after the round its first line was written."""
    had = [*stored, *live_meetings(rec, today), *declined]
    out: list[tuple[dict, int]] = []
    for proposal, named, points_back, late in _read(rec, today):
        if not _already_had(proposal, named, points_back, [*had, *(p for p, _ in out)]):
            out.append((proposal, late))
    return out


# -- one call, one round: what is already counted on another application at the same company

ONCE = ("recruiter_screen", "hiring_manager", "offer_call")  # kinds a process seldom has twice


def _people(who: str | None) -> list[list[str]]:
    return [words for name in (who or "").split(",") if (words := name.lower().split())]


def _same_person(a: list[str], b: list[str]) -> bool:
    """Whether two names can be one person's: the same first name, and the same last one when both give it."""
    return a[0] == b[0] and (len(a) == 1 or len(b) == 1 or a[-1] == b[-1])


def match(a: dict, b: dict) -> str:
    """Whether two rounds recorded on two applications are one meeting. "same": one day, kinds that agree (equal, or
    either of no known kind) and a person in both (a first name counts for the full name). "maybe": one day, and
    either a person in both under two kinds, or kinds that agree where one of them names nobody. "" otherwise."""
    if not a.get("day") or a.get("day") != b.get("day"):
        return ""
    ours, theirs = _people(a.get("who")), _people(b.get("who"))
    shared = any(_same_person(x, y) for x in ours for y in theirs)
    kinds = _compatible(a.get("kind") or "", b.get("kind") or "")
    if shared:
        return "same" if kinds else "maybe"
    return "maybe" if kinds and not (ours and theirs) else ""


def _by_company(rows: list[tuple]) -> list[list[tuple]]:
    groups: dict[str, list[tuple]] = {}
    for job, rec in rows:
        groups.setdefault(dupes.name_key(job.display_company) or job.key, []).append((job, rec))
    return list(groups.values())


def _elsewhere(group: list[tuple], key: str, every: dict[str, list[dict]]) -> list[tuple]:
    """(job, record, round) for each stored round of the other applications of one company."""
    return [(job, rec, r) for job, rec in group if job.key != key for r in every.get(job.key, [])]


def counted_elsewhere(store, rows: list[tuple], proposals_by_key: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """`proposals_by_key` without the ones that are already a round of another application at the same company."""
    every_row = store.applications()
    every = store.rounds_for([j.key for j, _ in every_row])
    others = {job.key: _elsewhere(group, job.key, every) for group in _by_company(every_row) for job, _ in group}
    return {job.key: [p for p in proposals_by_key.get(job.key, [])
                      if not any(match(p, r) == "same" for _, _, r in others.get(job.key, []))] for job, _ in rows}


def _other(job, rec: dict) -> str:
    return f"your other {job.display_company} application, {job.title} ({rec['status']})"


def _doubt(proposal: dict, job, rec: dict, mine: list[dict], others: list[tuple], group: list[tuple]) -> str:
    """Why a proposal may be a round that is counted already, in words; "" when nothing says so."""
    if there := next(((j, r, x) for j, r, x in others if match(proposal, x)), None):
        j, r, x = there
        return f"May already be recorded: {label(x['kind'])} that day on {_other(j, r)}"
    kind = proposal["kind"]
    if had := next((r for r in mine if kind in ONCE and r["kind"] == kind and r["state"] == "done"), None):
        who = f" with {had['who']}" if had.get("who") else ""
        return f"This application already has a done round of this kind: {label(kind)}, {short_day(had['day'])}{who}"
    applied = rec.get("applied_at")
    if applied and proposal["day"] < applied and len(group) > 1:
        return (f"Dated before you applied for this role ({short_day(applied)}), and you have another application at "
                f"{job.display_company}")
    return ""


def weighed(store, today: date | None = None) -> list[tuple]:
    """(job, record, proposed rounds) for every application, in store.applications() order, each weighed against the
    others at its company. A round already recorded on one of them (`match` "same") is left out: one call is never
    counted twice. One that only may be counted already carries `unsure`, the reason: it is shown unticked and
    written only when asked for. Of two applications whose notes give one call that neither records yet, the one
    that wrote it down soonest keeps it sure. Rounds the person deleted stay out."""
    rows = store.applications()
    keys = [j.key for j, _ in rows]
    every, declined = store.rounds_for(keys), store.declined_rounds(keys, "deleted")
    out: dict[str, list[dict]] = {}
    for group in _by_company(rows):
        pending = []
        for job, rec in group:
            mine, others = every.get(job.key, []), _elsewhere(group, job.key, every)
            out[job.key] = []
            for proposal, late in _new(rec, mine, today, declined.get(job.key, [])):
                if any(match(proposal, r) == "same" for _, _, r in others):
                    continue
                if doubt := _doubt(proposal, job, rec, mine, others, group):
                    proposal["unsure"] = doubt
                out[job.key].append(proposal)
                pending.append((bool(doubt), late, len(pending), job, rec, proposal))
        offered: list[tuple] = []
        for *_, job, rec, proposal in sorted(pending, key=lambda x: x[:3]):
            if "unsure" not in proposal:
                if twin := next(((j, r) for j, r, p in offered if j.key != job.key and match(proposal, p)), None):
                    proposal["unsure"] = f"May be the same as the round your notes give on {_other(*twin)}: add it once"
            offered.append((job, rec, proposal))
    return [(job, rec, out[job.key]) for job, rec in rows]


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


def payload(store, job, rec: dict) -> dict:
    """The Details dialog's rounds: the timeline (`next` is the number of the next round), what each kind is, and
    whether there are notes to look in for rounds (`from_notes`). Nothing is read from them until the person asks:
    a round that was never recorded is not offered on its own. `interviewers` is what each person on the rounds
    does and the round changes that suggests (interviewer.view), from what is kept and the job words: no model is
    asked here."""
    from . import interviewer  # a function-level import: the model modules it reaches import this one
    store.sync_rounds(job.key)  # the next step's meeting has a row of its own, so it can be edited
    stored = store.rounds_for([job.key]).get(job.key, [])
    tl = build(rec, stored, job.description)
    return {**tl, "next": tl["next"]["number"] if tl["next"] else None,
            "interviewers": interviewer.view(None, store, job, rec, tl["items"]),
            "kinds": [{"id": k, "label": v[0], "help": KIND_HELP[k]} for k, v in rounds.ROUNDS.items()]
            + [{"id": "", "label": "Other interview or call", "help": KIND_HELP[""]}],
            "from_notes": rec.get("status") in STAGES and bool(rec.get("note"))}


def change(store, key: str, action: str, round_id: int | None = None, cfg=None, **fields) -> dict:
    """add, edit, done or delete one round of an application (fields: kind, state, day, time, length, who, mode,
    outcome, note, final). A round the next step names can't be moved from here (its day and time are the step's words),
    but its kind and length go to the application. Returns {"id": ...} for an add. A dated round that is the next one
    replaces a next step that only says the person is waiting (see nextstep.py; `cfg` gives it a model to judge with):
    the answer then also holds "next_step" (the new line), or "next_step_offer" when it can't tell the line from one
    the person wrote."""
    from . import nextstep  # a function-level import: it reads this module
    job, _ = store.find(key)
    if fields.get("kind") == "other":
        fields["kind"] = ""
    if action == "add":
        made = store.add_round(job.key, **fields)
        return {"id": made, **nextstep.after_round(store, cfg, job.key, made)}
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
        if not steps and {"day", "time"} & fields.keys():
            return nextstep.after_round(store, cfg, job.key, round_id)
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


def proposals(store, only: list[str] | None = None,
              today: date | None = None) -> list[tuple[str, dict, list[dict]]]:
    """The backfill, run only when asked for (`jobwatch rounds --backfill`, the Details dialog's From notes):
    (key, record, proposed rounds) for each application, or just those named (`only`), as `weighed` gives them."""
    keys = {store.find(k)[0].key for k in only} if only else None
    return [(j.key, r, props) for j, r, props in weighed(store, today) if keys is None or j.key in keys]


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
        for proposal, named, points_back, _ in _read(rec, today):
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


def recorded_twice(store, only: list[str] | None = None) -> list[tuple[str, tuple, tuple]]:
    """Done rounds that look counted twice, on two applications at one company, where at least one was written from
    notes: (how sure: "same" or "maybe", (job, record, round), the same for the other). Reads only."""
    keys = {store.find(k)[0].key for k in only} if only else None
    rows = store.applications()
    every = store.rounds_for([j.key for j, _ in rows])
    out = []
    for group in _by_company(rows):
        done = [(j, r, x) for j, r in group for x in every.get(j.key, []) if x["state"] == "done"]
        for n, a in enumerate(done):
            for b in done[n + 1:]:
                if a[0].key == b[0].key or "inferred" not in (a[2]["source"], b[2]["source"]):
                    continue
                if (how := match(a[2], b[2])) and (keys is None or keys & {a[0].key, b[0].key}):
                    out.append((how, a, b))
    return sorted(out, key=lambda x: (x[1][2]["day"], x[1][0].key, x[2][0].key))


def twice_text(found: list[tuple[str, tuple, tuple]]) -> str:
    """`jobwatch rounds --recheck`: the rounds that look counted twice, "" when none do."""
    if not found:
        return ""
    out = ["Counted twice? Rounds on two applications at one company:"]
    for how, a, b in found:
        out.append(f"{a[0].display_company}, {short_day(a[2]['day'])}: "
                   f"{'the same meeting' if how == 'same' else 'possibly the same meeting'}")
        for job, rec, r in (a, b):
            out += [f"{job.key}  ({rec['status']})", round_line(r)]
    n = len(found)
    out.append(f"{n} pair{'s' * (n != 1)}. Nothing is changed: `jobwatch rounds KEY --delete ID` takes one out.")
    return "\n".join(out)


def apply(store, found: list[tuple[str, dict, list[dict]]], unsure: bool = False) -> int:
    """Write the proposals (source inferred): the ones that may be counted already (`unsure`) only when `unsure`
    says to. Returns how many rounds."""
    n = 0
    for key, _, props in found:
        for p in props:
            if unsure or not p.get("unsure"):
                store.add_round(key, source="inferred",
                                **{k: v for k, v in p.items() if k not in ("source", "unsure")})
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


def backfill_text(found: list[tuple[str, dict, list[dict]]], applied: bool, unsure: bool = False) -> str:
    """The backfill's proposals, for each application (key, rec, proposals): what would be written, or was (`unsure`:
    the ones that may be counted already were written too)."""
    out = []
    for key, rec, props in found:
        if props:
            out.append(f"{key}  ({rec['status']})")
            for p in props:
                out.append(round_line({**p, "id": None}))
                if why := p.get("unsure"):
                    fate = "written anyway" if applied and unsure else "not written without --unsure"
                    out.append(f"           {fate}: {why}")
    counted = [[p for p in props if unsure or not applied or not p.get("unsure")] for _, _, props in found]
    n, total = sum(map(bool, counted)), sum(map(len, counted))
    head = f"{total} round(s) in {n} of {len(found)} application(s) " + ("written." if applied else
           "proposed. Nothing is written: look them over, then `jobwatch rounds --backfill --apply --only KEY...`.")
    return "\n".join([*out, head])
