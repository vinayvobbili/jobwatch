"""An application's note as a dated timeline (the Notes dialog on a card).

A note grows a dated line at a time ("2026-11-20: Recruiter screen done." or "11/20: screen done"), so it reads as
events once split at the dates. An entry starts at the start of the note, at a new line or after a sentence's end,
with an ISO day ("2026-11-20: ") or a month and day ("11/20: ", "11/20/26: "), and runs to the next one. An ISO day
may follow any whitespace; a month and day mid-sentence ("moved from 11/20 to 11/21: fine") is not a prefix. Text
before the first date is one undated entry. Nothing is dropped or rewritten: an entry's text keeps its own line
breaks, and the entries come back latest date first (on one date, the later-written first; the undated lead last).
A note with month-and-day prefixes has no years to sort by: it comes back in the order written, reversed."""

from __future__ import annotations

import re

_START = re.compile(
    r"(?:(?<=\s)|^)(?P<iso>\d{4}-\d{2}-\d{2}): "                                   # an ISO day, after any whitespace
    r"|(?:^|(?<=\n)|(?<=[.;!?)] )|(?<=[.;!?)]\n))(?P<md>\d{1,2}/\d{1,2}(?:/\d{2,4})?): ")


def entries(note: str | None) -> list[dict]:
    """[{day, label, text}], latest first: `label` is the prefix as written ("2026-11-20", "11/20", "" for the
    undated lead), `day` its ISO form when the prefix is one ("" otherwise), `text` the entry without the prefix."""
    text = (note or "").strip()
    if not text:
        return []
    found = list(_START.finditer(text))
    out = []
    lead = text[:found[0].start()].strip() if found else text
    if lead:
        out.append({"day": "", "label": "", "text": lead})
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(text)
        label = m.group("iso") or m.group("md")
        out.append({"day": m.group("iso") or "", "label": label, "text": text[m.end():end].strip()})
    out.reverse()
    if all(e["day"] for e in out if e["label"]):
        out.sort(key=lambda e: e["day"], reverse=True)  # stable: on one date, the later-written stays first
    return out


def count(note: str | None) -> int:
    """How many dated entries a note has: the badge on a card's Notes button."""
    return sum(1 for e in entries(note) if e["label"])
