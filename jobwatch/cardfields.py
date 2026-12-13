"""The fields of an application card on the Applications tab: what the card says in labelled boxes instead of a
sentence and a note.

  event   the NEXT EVENT block: what (the round's kind), the day and time, how long, how (Zoom, phone, onsite) and
          the people, from the application's structured rounds (timeline.py), never from the next step's free text
  step    the free-text next step, only when it is not already the event and not a prep instruction
  with    the people at the next event, one each: the name, the role in parentheses and a trailing tag
          ("coordinating") apart, and a LinkedIn link: their profile when it is known (saved with `rounds --profile`,
          a connection, or someone added by hand with a --url), else a people search for the name and the company;
          text that is not a name stays as written, with no link
  prep   the prep sheet written for the next round (roundsheets.for_card: by its date, interviewer or kind;
          `choices`, a menu, when several could be its; `missing` when the application has sheets and none is its, with
          the others as `earlier`; the application's main sheet when no round is ahead), and the next step's words when
          they are a prep instruction ("Prepare a walk-through")
  last    the previous round (the latest one that is done), with how it went in a few words
  follow  the follow-up day with its label (report.follow_kind: none before a scheduled round, "after the round"
          after one); the page draws the same words
  pay     the pay, one fact a line and only the ones with a figure: Published (the posted band), Told, Asked, Offered,
          then by the year (payyear.py, never a 4-year total): Base, Bonus, Equity, One-time sign-on and Total a year
          (left out when only the base is known); at a private company Cash a year, then the equity as paper and
          the quieter With paper equity
  fields which of with, prep, last, follow and pay have data, in card order: a field with none is left out

One pass over data the list already loaded: the rounds' timeline (timeline.timelines), the place's follow kind and
the prep sheets folder. Nothing here reads the posting or parses a date out of a note."""

from __future__ import annotations

import re
from datetime import date

from . import appstatus, payyear
from .comps import base_amount
from .contacts import link_of, person_search
from .store import ENDED

OUTCOME_MAX = 80  # characters of how a round went: a few words, the rest is in the timeline
ROLE_MAX = 60  # characters of a person's role in parentheses

_PREP = re.compile(r"\s*(?:prep(?:are)?|review|study|read|practi[sc]e|rehearse|bring|build|draft|write up|"
                   r"put together|get ready)\b", re.I)
_AND = re.compile(r"\s+(?:and|&)\s+(?=[A-Z])(?![^()]*\))")  # "Dana Lee and Sam Ortiz", not "(Data and Ops)"
_ROLE = re.compile(r"([^()]+?)\s*\(([^()]*)\)\s*([^()]*)")
_TAG = re.compile(r"[a-z][a-z' /&-]*")  # "coordinating", "scheduling the loop"
_TAG_WORDS = 4
_PARTICLES = {"de", "da", "di", "del", "della", "der", "van", "von", "la", "le", "bin", "al", "el", "dos", "du"}
_NAME_WORD = re.compile(r"[^\W\d_][\w'’.-]*")
_SEPARATORS = " -–—·:|/,"


def people(who: str | None) -> list[str]:
    """The people in a round's `who` ("Dana Lee (SVP Engineering), Sam Ortiz and Pat Kim"): split at commas,
    semicolons and a capitalised "and" or "&" that are not inside parentheses, so a title stays with its name."""
    out, depth, cur = [], 0, ""
    for ch in who or "":
        depth += (ch == "(") - (ch == ")" and depth > 0)
        if ch in ",;" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    chunks = [*out, cur]
    return [p for p in (" ".join(x.split()) for c in chunks for x in _AND.split(c)) if p]


def _is_name_word(word: str) -> bool:
    letters = re.sub(r"[^A-Za-z]", "", word)
    return bool(_NAME_WORD.fullmatch(word)) and word[0].isupper() and not (len(letters) >= 2 and letters.isupper())


def _name_of(words: list[str]) -> tuple[list[str], list[str]]:
    """(the leading words that make a name, the words after them): capitalised words, with a lowercase particle
    ("de", "van") between two of them."""
    n = 0
    while n < len(words):
        if _is_name_word(words[n]):
            n += 1
            continue
        run = n
        while run < len(words) and words[run] in _PARTICLES:
            run += 1
        if n and run > n and run < len(words) and _is_name_word(words[run]):
            n = run
        else:
            break
    return words[:n], words[n:]


def parse_person(text: str | None) -> dict:
    """One person from a round's `who` text: {text (as written, tidied), name, role, tag}. "Morgan Hale (SR VP)" is
    a name and a role; "Casey Whitman - coordinating" a name and a tag (the lowercase words after it). Text that
    is not a person's name (one word, "TBD", "the hiring panel") has a name of None: show `text` as it is."""
    text = " ".join((text or "").split())
    plain = {"text": text, "name": None, "role": "", "tag": ""}
    role, tail = "", ""
    if "(" in text or ")" in text:
        if not (m := _ROLE.fullmatch(text)):
            return plain
        head, role, tail = m.group(1), " ".join(m.group(2).split()), m.group(3)
    else:
        head = text
    name, rest = _name_of(head.split())
    tag = " ".join([*rest, *tail.split()]).strip(_SEPARATORS)
    if not 2 <= len(name) <= 5 or len(role) > ROLE_MAX or (tag and not (
            _TAG.fullmatch(tag) and len(tag.split()) <= _TAG_WORDS)):
        return plain
    return {"text": text, "name": " ".join(name), "role": role, "tag": tag}


def who_list(who: str | None, companies, known, links=()) -> list[dict]:
    """The people at an event, one dict each: parse_person's, plus `kind` ("message" when `known` has your LinkedIn
    conversation with them; "profile" when their LinkedIn profile is
    known: a link saved on its own (`links`, Store.profile_links), else from `known` (Contacts: a connection, or
    someone added by hand), either at one of `companies`; "search" for a LinkedIn people search of the name and
    company, None for text that is no name) and `url`. A lowercase word alone ("coordinating") tags the person
    before it."""
    out: list[dict] = []
    for seg in people(who):
        got = parse_person(seg)
        lone_tag = _TAG.fullmatch(seg) and len(seg.split()) <= _TAG_WORDS
        if got["name"] is None and out and not out[-1]["tag"] and lone_tag:
            out[-1]["tag"] = seg
            continue
        got.update(kind=None, url=None)
        if got["name"]:
            profile = link_of(links, got["name"], companies) or (
                known.profile_of(got["name"], companies) if known else None)
            thread = known.thread_of(got["name"], companies, link_of(links, got["name"], companies) or "") \
                if known else None
            got.update(kind="message" if thread else "profile" if profile else "search",
                       url=thread or profile or person_search(got["name"], next((c for c in companies if c), "")))
        out.append(got)
    return out


def _line(key: str, label: str, text: str, tip: str = "", bold: bool = False) -> dict:
    return {"key": key, "label": label, "text": text, "tip": tip, "bold": bold}


def pay_lines(comp: dict | None, posted: tuple | None, listing: str | None = None) -> list[dict]:
    """The pay as lines {key, label, text, tip, bold}, one fact each and only the ones with a figure (a part told in
    words alone, or one that cannot be valued, is left out; the typed words stay in the Comps page): what was
    published, told, asked and offered; then, when a bonus, equity or sign-on has a figure, the year's base, bonus,
    equity (payyear.py: a year, never over its vesting), the one-time sign-on and the total a year, in bold. With only
    a base the by-the-year lines would repeat the lines above: none. `posted` is (low, high, label) of the job.

    Cash first: at a company kept as private (`listing`, from its health) the bold line is the cash a year (base +
    bonus); the equity follows it as paper ("paper": true, it can't be sold yet), then the quieter total with paper
    equity. When nobody kept whether the company is public or private, the equity line carries "ask": true and the
    total stays as before, for the page to ask once per company."""
    comp = comp or {}
    lines = []
    if posted and posted[2]:
        lines.append(_line("published", "Published", posted[2], "The pay range in the posting"))
    named = (("told", "Told", "base"), ("asked", "You asked", "asked"), ("offered", "Offered", "offered"))
    for key, label, field in named:
        if got := base_amount(comp.get(field)):
            lines.append(_line(key, label, payyear.span(*got), " ".join(comp[field].split())))
    year = payyear.breakdown(comp, posted, listing) if comp else None
    shown = {name: year[name] for name in ("bonus", "equity", "signon")
             if year and year[name]["state"] == payyear.VALUED and year[name]["high"]}
    if not shown:
        return lines
    base, from_ = year["base"], {"offered": "the offer", "base": "the base you were told", "posted": "the posted range"}
    paper = year["with_paper"] if year["total"] else None
    equity = shown.get("equity")
    if base["state"] == payyear.VALUED:
        lines.append(_line("base", "Base a year", base["label"], f"From {from_.get(base['from'], 'what is known')}"))
    if part := shown.get("bonus"):
        lines.append(_line("bonus", "Bonus a year", part["label"], part["text"]))
    if equity and not paper:
        lines.append({**_line("equity", "Equity a year", payyear.span(equity["low"], equity["high"]),
                              equity["detail"]), **({"ask": True} if year["ask_listing"] else {})})
    if part := shown.get("signon"):
        lines.append(_line("signon", "One-time sign-on", part["label"], f"Paid once: not in the {year['total']['name']}"
                           if year["total"] else "Paid once"))
    if paper:
        lines.append(_line("total", "Cash a year", year["total"]["label"], " + ".join(year["total"]["includes"]),
                           bold=True))
        lines.append({**_line("equity", "Paper equity a year", payyear.span(equity["low"], equity["high"]),
                              f"Private company: its shares can't be sold yet. {equity['detail']}"), "paper": True})
        lines.append({**_line("paper", "With paper equity", paper["label"], " + ".join(paper["includes"])),
                      "quiet": True})
    elif year["total"] and len(year["total"]["includes"]) > 1:
        lines.append(_line("total", "Total a year", year["total"]["label"], " + ".join(year["total"]["includes"]),
                           bold=True))
    return lines


def _cut(text: str | None, most: int = OUTCOME_MAX) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def build(rec: dict, tl: dict, follow: str, today: date, sheet: dict | None = None, comp: dict | None = None,
          posted: tuple | None = None, companies: tuple = (), known=None, links=(), listing: str | None = None) -> dict:
    """The card's fields. `tl` is the application's timeline (timeline.build), `follow` its report.follow_kind,
    `sheet` roundsheets.for_card (the prep sheet of the next round, if there is one), `comp` what a recruiter said
    about pay, `posted` the job's posted range (low, high, label) and `listing` its company's public or private (from
    its health; see pay_lines). `companies` are the names the job's company
    goes by, `known` the Contacts and `links` the profile links saved on their own (Store.profile_links), for the
    LinkedIn links of the people at the next event."""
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
    sheet = sheet or {}
    # a round with no sheet of its own says so, where the application has sheets that could be taken for it
    missing = bool(sheet.get("sheet_missing") and sheet.get("sheet_earlier"))
    prep = None
    if prep_line or ((sheet.get("sheet") or sheet.get("sheet_choices") or missing) and not ended):
        prep = {"sheet": sheet.get("sheet"), "title": sheet.get("sheet_title"), "note": prep_line,
                "why": sheet.get("sheet_why") or "", "choices": sheet.get("sheet_choices") or []}
        if missing:
            prep.update(missing=True, hint=sheet.get("sheet_hint"), earlier=sheet["sheet_earlier"],
                        earlier_label=sheet.get("sheet_earlier_label") or "")
    out = {"event": event or None, "step": step,
           "with": who_list(nxt.get("who"), companies, known, links) if nxt else [],
           "prep": prep,
           "last": last and {"what": last["label"], "day": last.get("day"),
                             "outcome": _cut(last.get("outcome") or last.get("note"))},
           "follow": follow_field or None, "pay": pay_lines(comp, posted, listing)}
    out["fields"] = [k for k in ("with", "prep", "last", "follow", "pay") if out[k]]
    return out
