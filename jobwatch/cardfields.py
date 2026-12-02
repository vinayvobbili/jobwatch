"""The fields of an application card on the Applications tab: what the card says in labelled boxes instead of a
sentence and a note.

  event   the NEXT EVENT block: what (the round's kind), the day and time, how long, how (Zoom, phone, onsite) and
          the people, from the application's structured rounds (timeline.py), never from the next step's free text
  step    the free-text next step, only when it is not already the event and not a prep instruction
  with    the people at the next event
  prep    the prep sheet written for the next round (roundsheets.for_card: by its date or interviewer; `choices`, a
          menu of the sheets, when nothing tells them apart; the application's main sheet when no round is ahead), and
          the next step's words when they are a prep instruction ("Prepare a walk-through")
  last    the latest round that is done, with how it went in a few words
  follow  the follow-up day with its label (report.follow_kind: none before a scheduled round, "after the round"
          after one); the page draws the same words
  pay     what was asked, offered and so on (the base a recruiter told is on the card's header already)
  fields  which of with, prep, last, follow and pay have data, in card order: a field with none is left out

One pass over data the list already loaded: the rounds' timeline (timeline.timelines), the place's follow kind and
the prep sheets folder. Nothing here reads the posting or parses a date out of a note."""

from __future__ import annotations

import re
from datetime import date

from . import appstatus
from .store import ENDED

OUTCOME_MAX = 80  # characters of how a round went: a few words, the rest is in the timeline

_PREP = re.compile(r"\s*(?:prep(?:are)?|review|study|read|practi[sc]e|rehearse|bring|build|draft|write up|"
                   r"put together|get ready)\b", re.I)
# The extra pay lines, in the order shown: the base is the card header's told chip already.
PAY_LINES = (("asked", "Asked"), ("offered", "Offered"), ("signon", "Sign-on"), ("bonus", "Bonus"),
             ("equity", "Equity"))


def people(who: str | None) -> list[str]:
    """The names in a round's `who` ("Dana Lee (SVP Engineering), Sam Ortiz"): split at commas and semicolons that
    are not inside parentheses, so a title stays with its name."""
    out, depth, cur = [], 0, ""
    for ch in who or "":
        depth += (ch == "(") - (ch == ")" and depth > 0)
        if ch in ",;" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [p for p in (" ".join(x.split()) for x in [*out, cur]) if p]


def _cut(text: str | None, most: int = OUTCOME_MAX) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def build(rec: dict, tl: dict, follow: str, today: date, sheet: dict | None = None, comp: dict | None = None) -> dict:
    """The card's fields. `tl` is the application's timeline (timeline.build), `follow` its report.follow_kind,
    `sheet` roundsheets.for_card (the prep sheet of the next round, if there is one) and `comp` what a recruiter said
    about pay."""
    ended = rec.get("status") in ENDED or tl.get("over")
    nxt = None if ended else tl.get("next")
    event = nxt and {"what": nxt["label"], "day": nxt.get("day"), "time": nxt.get("time") or "",
                     "length": nxt.get("length"), "how": nxt.get("mode") or "", "kind": nxt.get("kind") or "",
                     "final": bool(nxt.get("final"))}  # the flag on the round, never read from the step's words
    step = "" if ended else " ".join((rec.get("next_step") or "").split())
    prep_line = step if _PREP.match(step) else ""
    if prep_line or (nxt and nxt.get("source") == "next_step"):  # the event already says it, or the prep field does
        step = ""
    done = [r for r in tl.get("items", []) if r["state"] == "done"]
    last = max(done, key=lambda r: (r.get("day") or "", r.get("time") or ""), default=None)
    day = rec.get("follow_up")
    follow_field = day and follow and follow != "hidden" and {
        "kind": follow, "day": day, "text": appstatus.follow_text(day, follow, today)}
    pay = [[label, " ".join(str(comp[key]).split())] for key, label in PAY_LINES if comp and comp.get(key)]
    sheet = sheet or {}
    out = {"event": event or None, "step": step, "with": people(nxt.get("who")) if nxt else [],
           "prep": ({"sheet": sheet.get("sheet"), "title": sheet.get("sheet_title"), "note": prep_line,
                     "why": sheet.get("sheet_why") or "", "choices": sheet.get("sheet_choices") or []}
                    if prep_line or ((sheet.get("sheet") or sheet.get("sheet_choices")) and not ended) else None),
           "last": last and {"what": last["label"], "day": last.get("day"),
                             "outcome": _cut(last.get("outcome") or last.get("note"))},
           "follow": follow_field or None, "pay": pay}
    out["fields"] = [k for k in ("with", "prep", "last", "follow", "pay") if out[k]]
    return out
