"""An application's note as a dated timeline (the Notes dialog on a card), and the lossless split behind its entries.

A note grows a dated line at a time ("2026-11-20: Recruiter screen done." or "11/20: screen done"), so it reads as
events once split at the dates. An entry starts at the start of the note, at a new line or after a sentence's end,
with an ISO day ("2026-11-20: ") or a month and day ("11/20: ", "11/20/26: "), and runs to the next one. An ISO day
may follow any whitespace; a month and day mid-sentence ("moved from 11/20 to 11/21: fine") is not a prefix. Text
before the first date is one undated entry.

`split` and `render` are exact inverses: render(split(note)) == note for any text, every character kept (each entry
keeps the whitespace that followed it). The entries are what jobwatch stores (notestore.py); the note's text is
their rendering, which the CLI, the MCP tools, exports and other agents read as before. `timeline` puts them latest
date first for the page; a note with month-and-day prefixes has no years to sort by, so it comes back in the order
written, reversed."""

from __future__ import annotations

import re

_START = re.compile(
    r"(?:(?<=\s)|^)(?P<iso>\d{4}-\d{2}-\d{2}): "                                   # an ISO day, after any whitespace
    r"|(?:^|(?<=\n)|(?<=[.;!?)] )|(?<=[.;!?)]\n))(?P<md>\d{1,2}/\d{1,2}(?:/\d{2,4})?): ")

SOURCES = ("you", "email", "round", "jobwatch")  # who wrote an entry; "" when it isn't known (an older note)


def split(note: str | None) -> list[dict]:
    """The note's entries in the order written, as {label, day, text, sep}: `label` is the prefix as written
    ("2026-11-20", "11/20", "" for the undated lead), `day` its ISO form when it is one, `text` the entry without its
    prefix and without the whitespace after it, which is `sep`."""
    note = note or ""
    found = list(_START.finditer(note))
    out = []
    lead = note[:found[0].start()] if found else note
    if lead:
        out.append(entry("", lead))
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(note)
        out.append(entry(m.group("iso") or m.group("md"), note[m.end():end]))
    return out


def entry(label: str, body: str) -> dict:
    """One entry from its prefix and the text after it (its trailing whitespace goes to `sep`)."""
    text = body.rstrip()
    return {"label": label, "day": label if re.fullmatch(r"\d{4}-\d{2}-\d{2}", label) else "",
            "text": text, "sep": body[len(text):]}


def render(entries: list[dict]) -> str:
    """The note's text for entries in the order written: each one's prefix, text and following whitespace. An entry
    that lost its whitespace gets one space (another entry follows it)."""
    out = []
    for i, e in enumerate(entries):
        sep = e.get("sep") or ""
        if i + 1 < len(entries) and not sep and e["text"]:
            sep = " "
        out.append((f"{e['label']}: " if e.get("label") else "") + e["text"] + sep)
    return "".join(out)


def timeline(entries: list[dict]) -> list[dict]:
    """The entries (in the order written, each with its own fields: id, source...) as the page shows them, latest
    first: on one date the later-written first, the undated lead last.
    An entry with no label and no text is left out."""
    shown = [e for e in reversed(entries) if e["label"] or e["text"]]
    if all(e["day"] for e in shown if e["label"]):
        shown.sort(key=lambda e: e["day"], reverse=True)  # stable: on one date, the later-written stays first
    return shown


def entries(note: str | None) -> list[dict]:
    """[{day, label, text}], latest first, for a note's text (see timeline)."""
    return [{"day": e["day"], "label": e["label"], "text": e["text"].strip()}
            for e in timeline(split((note or "").strip()))]


def count(note: str | None) -> int:
    """How many dated entries a note has: the badge on a card's Notes button."""
    return sum(1 for e in split(note) if e["label"])


# What wrote a line, told from its words: only where they are plain. Lines jobwatch adds by itself, then the ones an
# email or an interview round gave. Anything else is unknown ("") and wears no tag.
_AUTO = re.compile(r"(?:Posting (?:found|closed|read|text)|Posted pay|From an? |Merged in|Snoozed |Set \w|"
                   r"Back from snooze|client (?:named|cleared)|Reposted|Follow up done|Followed up|"
                   r"[\w .&'-]+ (?:shows it taking applications again|says the posting was removed))", re.I)
_EMAIL = re.compile(r"\bemails?\b|\bmail from\b", re.I)
_ROUND = re.compile(r"\b(?:round|interview|phone screen|panel|onsite|on-site)\b", re.I)


def guess_source(text: str) -> str:
    """"jobwatch", "email" or "round" when an older entry's words say so, else "" (not known)."""
    text = text.strip()
    if _AUTO.match(text):
        return "jobwatch"
    if _EMAIL.search(text):
        return "email"
    if _ROUND.search(text):
        return "round"
    return ""
