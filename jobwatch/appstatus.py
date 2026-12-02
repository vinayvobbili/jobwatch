"""Where an application sits on the Applications tab: Open or Closed, a chip under it, and a sub-chip under that.

Every application is in exactly one leaf, so every row of chips adds up to its parent and Open + Closed = All:

  Open      In progress       screening or interviewing:   Your move | Awaiting their verdict
            Awaiting reply    applied, no answer yet:      Recent | Gone quiet (snoozed ones too)
  Closed    Offer             an offer in hand (a chip only while there is one)
            Rejected          by the furthest stage it reached: none, recruiter screen, ... (a sub-chip only when
                              it has some)
            Withdrawn by you
            Position closed   the posting was filled or pulled (we can't tell which, so never "someone else got it")

Your move is the one thing that cuts across: an open application with something owed by you, one reason each (the
first that holds): a round scheduled to prepare for, a follow-up due now (report.follow_up_due: the rules that park a
cold or long-quiet one still apply), or a next step that says to reply or send something. It is a highlight, not a
bucket: an application in it is also counted once in its leaf, and the top row shows it apart from the sums. Inside
In progress, "Your move" is the leaf of the in-progress ones with such a reason; the rest are awaiting their verdict.

One pass over data the page already loaded (rounds, quiet, how far the ended ones got): no query per application.
The old four groups (report.group_of: needs, waiting, quiet, closed) stay for the MCP tool's `group` and the old
#applied/needs links; OLD_GROUPS says where each of those links goes now."""

from __future__ import annotations

import re
from datetime import date

from . import interviews, reached
from .quiet import snoozed_until
from .report import AFTER_ROUND, HIDDEN, follow_kind, follow_up_due
from .store import ENDED

OPEN, CLOSED = "open", "closed"
IN_PROGRESS_STATUSES = ("screening", "interviewing")

# The chips, in the order the page draws them: (id, label, tip). Offer and the stage sub-chips under Rejected appear
# only while they have some.
TOPS = [(OPEN, "Open", "Still in play: waiting for a reply, or in progress with a company."),
        (CLOSED, "Closed", "Over or decided: an offer in hand, rejected, withdrawn by you, or the position closed.")]
CHIPS = {
    OPEN: [("in_progress", "In progress", "Screening or interviewing: a company is talking to you."),
           ("awaiting", "Awaiting reply", "Applied, and nobody has answered yet.")],
    CLOSED: [("offer", "Offer", "An offer in hand: decide, negotiate or accept."),
             ("rejected", "Rejected", "They said no. Pick it to see how far each one got."),
             ("withdrawn", "Withdrawn by you", "You ended it."),
             ("position_closed", "Position closed", "The posting was filled or pulled. jobwatch can't tell which.")],
}
SUBS = {
    "in_progress": [("your_move", "Your move", "Something is owed by you: a round to prepare for, a reply to send, "
                                               "or a follow-up that is due now."),
                    ("verdict", "Awaiting their verdict", "Rounds done and nothing scheduled: it is their turn.")],
    "awaiting": [("recent", "Recent", "Applied lately: nothing to do yet."),
                 ("quiet", "Gone quiet", "No news for weeks, or snoozed. Cold ones (no reply in a couple of weeks) "
                                         "are never follow-ups.")],
}
# What a rejection can be sorted by: the furthest stage reached (reached.py), in the order of a process, "none" first.
REACH_LABELS = {"none": "Rejected without an interview", "recruiter_screen": "After recruiter screen",
                "coding_assessment": "After coding assignment", "hiring_manager": "After hiring manager",
                "technical": "After tech interview", "system_design": "After system design",
                "panel": "After panel / onsite", "executive": "After exec round", "hr": "After HR round",
                "other": "After another call", "offer_call": "After offer call",
                "unknown": "After an interview, stage unknown"}
NO_INTERVIEW_HELP = "No interview, round or note on record: it ended at the resume."
SUBS["rejected"] = [(k, REACH_LABELS[k],
                     NO_INTERVIEW_HELP if k == "none" else reached.HELP.get(k, reached.HELP[reached.OTHER]))
                    for k in ("none", "recruiter_screen", "coding_assessment", "hiring_manager", "technical",
                              "system_design", "panel", "executive", "hr", "other", "offer_call", "unknown")]
YOUR_MOVE = "move"  # the highlight chip's id (the hash says #applied/move)
MOVES = [("round", "Round to prep", "A round is scheduled: prepare for it."),
         ("followup", "Follow-up due", "Its follow-up day has come, and it isn't parked as cold or long quiet."),
         ("reply", "Reply to send", "Its next step says to reply, send or confirm something.")]
MOVE_TIP = ("Everything owed by you across Open: a round to prepare for, a follow-up due now, a reply to send. It is "
            "a shortcut, not another bucket: each of these is also counted once in the Open chips.")

# Where each old group (report.GROUPS) is now, for #applied/needs-style links and a choice kept in the browser:
# (top, chip, sub), "" for none.
OLD_GROUPS = {"needs": (YOUR_MOVE, "", ""), "waiting": (OPEN, "awaiting", "recent"),
              "quiet": (OPEN, "awaiting", "quiet"), "closed": (CLOSED, "", "")}

# A next step that starts with one of these asks something of you, not of them.
_OWED = re.compile(r"\s*(?:reply|respond|answer|send|confirm|schedule|book|submit|return|accept)\b", re.I)


def layout() -> dict:
    """The chips for the page: ids, labels and tips in the order they are drawn."""
    def rows(items):
        return [{"id": i, "label": label, "tip": tip} for i, label, tip in items]
    return {"tops": rows(TOPS), "chips": {k: rows(v) for k, v in CHIPS.items()},
            "subs": {k: rows(v) for k, v in SUBS.items()}, "moves": rows(MOVES), "move_tip": MOVE_TIP}


def _day_text(day: str, today: date) -> str:
    return reached.day_text(day, today)


def _move(rec: dict, q: dict | None, today: date, round_day: str | None) -> dict | None:
    """The one reason an open application is on you, or None."""
    if round_day:
        return {"kind": "round", "text": f"Round to prep on {_day_text(round_day, today)}", "day": round_day}
    if follow_up_due(rec, q, today.isoformat(), round_day):
        return {"kind": "followup", "text": f"Follow-up due {_day_text(rec['follow_up'], today)}",
                "day": rec["follow_up"]}
    step = (rec.get("next_step") or "").strip()
    if _OWED.match(step):
        return {"kind": "reply", "text": f"Reply to send: {step}", "day": rec.get("follow_up") or ""}
    return None


def place(rec: dict, q: dict | None = None, today: str | None = None, round_day: str | None = None,
          reach: str = reached.NONE) -> dict:
    """The place of one application: top (open, closed), chip, sub ("" when its chip has none) and move (None, or
    {kind, text}). `q` is its quiet.assess, `round_day` the first day (ISO) of a round scheduled from today on, and
    `reach` how far it got when it is rejected (reached.find's stage, "none" when nothing is recorded). `follow` is
    how its follow-up day relates to that round (report.follow_kind): the page shows no follow-up chip for "hidden"."""
    day = date.fromisoformat(today) if today else date.today()
    status = rec["status"]
    if status in ENDED or status == "offer":
        chip = {"rejected": "rejected", "withdrawn": "withdrawn", "closed": "position_closed"}.get(status, "offer")
        sub = ("other" if reach == "informal" else reach) if chip == "rejected" else ""
        return {"top": CLOSED, "chip": chip, "sub": sub, "move": None, "follow": follow_kind(rec, round_day)}
    move = _move(rec, q, day, round_day)
    follow = follow_kind(rec, round_day)
    if status in IN_PROGRESS_STATUSES:
        return {"top": OPEN, "chip": "in_progress", "sub": "your_move" if move else "verdict", "move": move,
                "follow": follow}
    quiet = bool(snoozed_until(rec, day) or q)
    return {"top": OPEN, "chip": "awaiting", "sub": "quiet" if quiet else "recent", "move": move, "follow": follow}


def _short_day(value: str, today: date) -> str:
    d = date.fromisoformat(value)
    return f"{d:%b} {d.day}" + (f", {d.year}" if d.year != today.year else "")


def _relative(value: str, today: date) -> str:
    n = (date.fromisoformat(value) - today).days
    return ("today" if n == 0 else "tomorrow" if n == 1 else "yesterday" if n == -1 else
            f"in {n} days" if n > 0 else f"{-n} days ago")


def follow_text(day: str | None, kind: str, today: date) -> str:
    """The follow-up chip's words, the same the page draws: "Follow up Dec 3 · tomorrow", or "Follow up Dec 14 · after
    the round" when it falls after the next scheduled round; "" when there is none or it is before the round (then it
    is not shown at all). Never a bare date."""
    if not day or kind in ("", HIDDEN):
        return ""
    return f"Follow up {_short_day(day, today)} · " + ("after the round" if kind == AFTER_ROUND
                                                       else _relative(day, today))


FOLLOW_TIP = "The day to check in if you haven't heard back."
FOLLOW_AFTER_TIP = "The day to check in after the round, if you haven't heard back."


def rounds_of(store, rows: list[tuple], today: str | None = None) -> dict[str, str]:
    """{job key: the first day (ISO) of a round scheduled from today on} for the open applications in `rows`: what
    the "next: <round> <day>" chip and "Round to prep" read. Two reads however many applications there are."""
    day = today or date.today().isoformat()
    stored = store.rounds_for()
    opened = [r for r in rows if r[1]["status"] not in ENDED]
    return scheduled_rounds(stored, interviews.upcoming(opened, date.fromisoformat(day), stored=stored), day)


def annotate(store, rows: list[tuple], today: str | None = None) -> list[tuple]:
    """Give each open application's record its `next_round` (the day of its next scheduled round, when it has one),
    so report.follow_up_due and every list and count built on it ignore a follow-up day that is before the round.
    Store.applications calls this; the rows come back as given."""
    recs = {job.key: rec for job, rec in rows}
    for key, day in rounds_of(store, rows, today).items():
        if key in recs:
            recs[key]["next_round"] = day
    return rows


def follow_for(store, job, rec: dict, today: str | None = None) -> str:
    """report.follow_kind of one application (for the Details dialog and the Comps table, which have one record
    and not the whole list): "" for none, "hidden" before a scheduled round, "after_round", "plain"."""
    return follow_kind(rec, rounds_of(store, [(job, rec)], today).get(job.key))


def follow_warning(store, key: str, today: str | None = None) -> str:
    """One line for `jobwatch mark --follow-up` and the assistant's tool when the saved follow-up day is before the
    application's next scheduled round (it is kept, but hidden until then); "" otherwise."""
    job, rec = store.find(key)
    day = rounds_of(store, [(job, rec)], today).get(job.key)
    if follow_kind(rec, day) != HIDDEN:
        return ""
    when = date.fromisoformat(day)
    return (f"  {job.key}: the follow-up day {rec['follow_up']} is before the round on {when:%a %b} {when.day} "
            f"({day}), so it stays hidden and nothing is due until then; it is saved.")


def scheduled_rounds(stored: dict[str, list[dict]], upcoming=(), today: str | None = None) -> dict[str, str]:
    """{job key: the first day (ISO) of a round scheduled from today on}: a round saved with a day and not marked
    done, or a meeting an open application's next step names (interviews.upcoming, passed as `upcoming`)."""
    now = today or date.today().isoformat()
    found: dict[str, str] = {}
    for key, mine in stored.items():
        days = [r["day"] for r in mine if r.get("state") == "scheduled" and r.get("day") and r["day"] >= now]
        if days:
            found[key] = min(days)
    for i in upcoming:
        if i.meeting is not None and (on := i.day.isoformat()) >= now:
            found[i.job.key] = min(on, found.get(i.job.key, on))
    return found


def places(rows: list[tuple], found: dict[str, dict] | None = None, today: str | None = None,
           rounds: dict[str, str] | None = None, reach: dict[str, dict] | None = None) -> dict[str, dict]:
    """{job key: place} for (job, record) rows. `found` is quiet.find, `rounds` scheduled_rounds, `reach`
    reached.find over the ended ones."""
    return {job.key: place(rec, (found or {}).get(job.key), today, (rounds or {}).get(job.key),
                           reached.stage_of(reach or {}, job.key)) for job, rec in rows}


def for_store(store, rows: list[tuple], found: dict[str, dict] | None = None, today: str | None = None,
              reach: dict[str, dict] | None = None) -> dict[str, dict]:
    """places() for `rows` ((job, record) pairs, as Store.applications gives them), reading the rounds once and how
    far the ended ones got once (`reach`, when the caller has reached.find's answer already), never a query per
    application. The page, `jobwatch applications` and the assistant's tool all come here, so their counts agree."""
    day = today or date.today().isoformat()
    rounds = rounds_of(store, rows, day)
    if reach is None:
        reach = reached.find(store, [r for r in rows if r[1]["status"] in ENDED])
    return places(rows, found, day, rounds, reach)


def tally(placed) -> dict:
    """The numbers on the chips from places (a dict's values or a list): all, open, closed, move (your move, over
    Open), chips ({chip: n}), subs ({chip: {sub: n}}) and moves ({kind: n}). Open + Closed = All, the chips under a
    top add up to it and the subs under a chip add up to the chip: tests/test_appstatus.py checks."""
    placed = list(placed.values() if isinstance(placed, dict) else placed)
    out = {"all": len(placed), "open": 0, "closed": 0, "move": 0, "chips": {}, "subs": {}, "moves": {}}
    for p in placed:
        out[p["top"]] += 1
        out["chips"][p["chip"]] = out["chips"].get(p["chip"], 0) + 1
        if p["sub"]:
            subs = out["subs"].setdefault(p["chip"], {})
            subs[p["sub"]] = subs.get(p["sub"], 0) + 1
        if p["move"]:
            out["move"] += 1
            out["moves"][p["move"]["kind"]] = out["moves"].get(p["move"]["kind"], 0) + 1
    return out


def label(p: dict) -> str:
    """Where it sits, in words: "Open, awaiting reply, gone quiet"; "Closed, rejected, after recruiter screen"."""
    chips = {i: lbl for items in CHIPS.values() for i, lbl, _ in items}
    subs = {(chip, i): lbl for chip, items in SUBS.items() for i, lbl, _ in items}
    top = dict((i, lbl) for i, lbl, _ in TOPS)[p["top"]]
    return ", ".join([top, chips[p["chip"]].lower(),
                      *([subs[p["chip"], p["sub"]].lower()] if p["sub"] and (p["chip"], p["sub"]) in subs else [])])


def summary(t: dict, asleep: int = 0) -> str:
    """The counts as one sentence for `jobwatch applications` and the assistant: Open with its chips, Closed with its
    chips, then Your move. `asleep` is how many of the gone-quiet ones are snoozed."""
    chips, subs = t["chips"], t["subs"]

    def got(chip, sub):
        return subs.get(chip, {}).get(sub, 0)
    quiet_n = got("awaiting", "quiet")
    quiet = f"gone quiet {quiet_n}" + (f" ({asleep} snoozed; `jobwatch quiet`)" if asleep else
                                       " (`jobwatch quiet`)" if quiet_n else "")
    closed = [f"{chips.get(c, 0)} {w}" for c, w in (("offer", "offer"), ("rejected", "rejected"),
                                                    ("withdrawn", "withdrawn by you"),
                                                    ("position_closed", "position closed")) if chips.get(c)]
    return (f"Open {t['open']}: in progress {chips.get('in_progress', 0)} (your move "
            f"{got('in_progress', 'your_move')}, awaiting their verdict {got('in_progress', 'verdict')}), awaiting "
            f"reply {chips.get('awaiting', 0)} (recent {got('awaiting', 'recent')}, {quiet}). Closed {t['closed']}"
            + (f" ({', '.join(closed)})" if closed else "") + f". Your move {t['move']} in all.")
