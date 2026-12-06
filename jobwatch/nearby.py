"""Employers near you: local employers that a public registry lists near the places named, for discover.py to read
before the starter directory's national ones. The directory knows large employers that hire everywhere; a registry
knows the ones in your own town that nobody would think to name.

Each registry is a plug-in (a Source, listed in SOURCES): given the places and titles, it says whether it has
anything for those titles (`wanted`), and returns the employers near each place (`find`), each with a name and, when
the registry has one, a link to its careers page (`look`). From there everything is shared: each employer's job board
is looked up as `jobwatch find` looks one up (directory.resolve_one: its careers page, else its name), kept only when
it's named for the employer and lists roles of the plug-in's kind (`keep`), and kept in the cache (BOARD_DAYS, or
MISSED_DAYS for none found), so a second look asks nothing again. An employer jobwatch can't read says why (an ATS
it doesn't read, none found, a registry's own reason).

Adding a plug-in (schools from a public school registry, say): a module with a Source, `wanted`, `find` and `keep`,
added to SOURCES (see hospitals.py, the first, and docs/guide/watchlist.md). Its registry is fetched at run time into
the cache, never shipped with jobwatch, and an unreachable one says so in plain words (Nearby.note) without stopping
the look.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Protocol

from . import directory, sources
from .directory import Listed
from .text import STATES, state_code

MOST = 15               # employers looked up for one look: the nearest and largest
BOARD_DAYS = 30         # a board found is kept this long,
MISSED_DAYS = 7         # and "none found" this long
LOOKUPS = 3             # employers looked up at once (each lookup asks many sources itself)
LOOKUP_DEADLINE = 150   # seconds: employers not started by then are looked up next time
NOT_FOUND = "no job board jobwatch can read was found under its name"
LATER = "not looked up yet: the next look tries it"


@dataclass
class Employer:
    name: str
    sites: int = 1                                    # its places near you (a health system's hospitals)
    towns: list[str] = field(default_factory=list)
    unit: str = "site"                                # what a site is called: "hospital"
    look: str = ""                                    # a link to its careers page, when the registry has one
    board: str = ""                                   # source:board, once looked up
    why: str = ""                                     # why it isn't read; set by the plug-in: not looked up
    here: bool = False                                # has a site in a town named
    source: str = ""                                  # the plug-in that found it

    def to_dict(self) -> dict:
        return {"name": self.name, "sites": self.sites, "unit": self.unit, "towns": self.towns,
                "board": self.board, "why": self.why, "source": self.source}


@dataclass
class Nearby:
    place: str = ""                                          # the places looked near, in words
    employers: list[Employer] = field(default_factory=list)  # nearest and largest first, MOST at most
    more: int = 0                                            # employers past MOST, not looked up
    note: str = ""                                           # plain words: offline, an old list, a town with none

    def to_dict(self) -> dict:
        return {"place": self.place, "employers": [e.to_dict() for e in self.employers], "more": self.more,
                "note": self.note}


class Source(Protocol):
    """A registry of local employers: the plug-in contract."""
    name: str                     # "hospitals": the plug-in's own name, in the cache and in Employer.source
    tlds: tuple[str, ...]         # where an employer's own careers site is looked for by its name

    def wanted(self, titles: list[str]) -> bool:
        """Whether its employers hire for any of these titles."""

    def find(self, places: list[tuple[str, str]], cache: Path) -> Nearby:
        """The employers near each (town, state code) place, nearest and largest first. Never raises for a registry
        that can't be reached: Nearby.note says so instead."""

    def keep(self, name: str, source: str, board: str, roles: list) -> bool:
        """Whether a board found under the employer's name is its own (see named_for) and lists roles of its kind."""


def sources_list() -> list[Source]:
    from . import hospitals  # the plug-ins import this module

    return [hospitals.SOURCE]


def places(locations: list[str]) -> list[tuple[str, str]]:
    """(town, state code) for each place named: "Millbrook, OH" -> ("Millbrook", "OH"); "Ohio" -> ("", "OH").
    Remote, and a place without a US state, are left out."""
    out = []
    for p in locations:
        parts = [x.strip() for x in str(p).split(",") if x.strip()]
        if not parts or parts[0].lower() == "remote":
            continue
        if code := state_code(parts[-1]):
            out.append(("" if len(parts) == 1 else parts[0], code))
    return list(dict.fromkeys(out))


def place_words(named: list[tuple[str, str]]) -> str:
    return "; ".join(f"{t}, {s}" if t else STATES.get(s, s) for t, s in named)


def wanted(titles: list[str], locations: list[str], plugins: list[Source] | None = None) -> list[Source]:
    """The plug-ins with employers for these titles, when a place to look near is named."""
    if not places(locations):
        return []
    return [p for p in (sources_list() if plugins is None else plugins) if p.wanted(titles)]


def look(titles: list[str], locations: list[str], cache: Path, plugins: list[Source] | None = None) -> Nearby:
    """The employers near the places named, from every plug-in wanted for the titles, MOST at most: those with a
    site in a town named first, then the largest. A plug-in that fails adds its note, never an error."""
    named = places(locations)
    out = Nearby(place=place_words(named))
    if not named:
        if [p for p in locations if str(p).lower() != "remote"]:
            out.note = "Add the state to your place (like “Millbrook, OH”) to see employers near you."
        return out
    found, notes = [], []
    for plugin in wanted(titles, locations, plugins):
        try:
            got = plugin.find(named, cache)
        except Exception as e:  # a plug-in's trouble never stops a look
            got = Nearby(note=f"Couldn't read the {plugin.name} list just now ({type(e).__name__}).")
        for e in got.employers:
            e.source = e.source or plugin.name
        found += got.employers
        notes += [got.note] if got.note else []
    found.sort(key=lambda e: (not e.here, -e.sites, e.name))
    out.employers, out.more = found[:MOST], max(0, len(found) - MOST)
    out.note = " ".join(dict.fromkeys(notes))
    return out


# -- is a board found under a name the employer's own?


def _words(name: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", name.lower().replace("'", "").replace("’", ""))


def board_token(board: str) -> str:
    """The name a board goes by: a hosted tenant's name, a board's slug, a careers host's own label
    ("careers-riverbend.icims.com" -> riverbend)."""
    b = board.lower().removeprefix("www.")
    first = re.split(r"[./]", b, maxsplit=1)[0]
    if first in ("jobs", "careers", "career") and "." in b:
        first = re.split(r"[./]", b.split(".", 1)[1], maxsplit=1)[0]
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^(?:careers?|jobs)-|-(?:careers?|jobs)$", "", first))


def named_for(name: str, board: str, vague: set[str] = frozenset()) -> bool:
    """Whether a board found under an employer's name is named for it: its name is the employer's first two words or
    more run together (stjoseph, riverbendhealth), or its first word alone when that word tells it apart (six letters
    or more, not a state's, not in `vague`). A guessed name can be anyone's: this keeps a board called "colorado" from
    a Colorado employer, and another firm's board linked from its careers page, out."""
    token, ws = board_token(board), _words(name)
    if len(ws) > 1 and any(token == "".join(ws[:k]) for k in range(2, len(ws) + 1)):
        return True
    states = {n.lower() for n in STATES.values()}
    return bool(ws) and token == ws[0] and len(token) >= 6 and ws[0] not in states and ws[0] not in vague


# -- boards


def _saved(file: Path) -> dict:
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def find_boards(employers: list[Employer], cache: Path, plugins: list[Source] | None = None, probe=None,
                today: date | None = None, heard: Callable[[Employer], None] | None = None,
                deadline: float = LOOKUP_DEADLINE) -> None:
    """Each employer's board (directory.resolve_one, from its careers link or name, its own site also looked for at
    its plug-in's tlds), unless the cache has it; sets board, or why none. heard(employer) after each one. One whose
    plug-in said why it isn't read isn't looked up; those not started within `deadline` seconds are left for the next
    look."""
    today, started = today or date.today(), time.monotonic()
    by_name = {p.name: p for p in (sources_list() if plugins is None else plugins)}
    file = cache / "nearby" / "boards.json"
    saved, limited, taken = _saved(file), set(), set()
    probe = probe or sources.probe

    def one(e: Employer):
        if e.why or e.source not in by_name:
            return
        plugin, key = by_name[e.source], f"{e.source}:{e.name}"
        hit = saved.get(key) or {}
        days = BOARD_DAYS if hit.get("board") else MISSED_DAYS
        if hit.get("day") and date.fromisoformat(hit["day"]) > today - timedelta(days=days):
            e.board, e.why = hit.get("board", ""), hit.get("why", "")
            return
        if time.monotonic() - started > deadline:
            e.why = LATER
            return
        unread: set[str] = set()
        e.board = directory.resolve_one(
            Listed(e.name, look=e.look), limited=limited, taken=taken,
            keep=lambda s, b, roles: plugin.keep(e.name, s, b, roles),
            probe=lambda q, limited=None: probe(q, limited=limited, unread=unread, tlds=plugin.tlds))
        e.why = "" if e.board else (f"its careers site uses {', '.join(sorted(unread))}, which jobwatch doesn't "
                                    "read yet" if unread else NOT_FOUND)
        saved[key] = {"board": e.board, "why": e.why, "day": today.isoformat()}

    with ThreadPoolExecutor(max_workers=LOOKUPS) as pool:
        for e, _ in zip(employers, pool.map(one, employers), strict=True):
            if e.board:
                if e.board in taken:  # two names, one board: the first keeps it
                    e.board, e.why = "", "the same board as another employer here"
                taken.add(e.board)
            if heard:
                heard(e)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(saved, indent=1, sort_keys=True), encoding="utf-8")


def listed(employers: list[Employer], kinds: tuple[str, ...] = ()) -> list[Listed]:
    """The employers with a board, as the directory's entries discover.py reads."""
    return [Listed(e.name, e.board, kinds=kinds or (("healthcare",) if e.source == "hospitals" else ()))
            for e in employers if e.board]


def line(e: Employer) -> str:
    """One employer for the command: "Riverbend Health (6 hospitals: Millbrook, Fairview): greenhouse:riverbend"."""
    towns = ", ".join(e.towns[:4]) + (f" and {len(e.towns) - 4} more" if len(e.towns) > 4 else "")
    head = f"{e.name} ({e.sites} {e.unit}{'' if e.sites == 1 else 's'}: {towns})"
    return f"{head}: {e.board}" if e.board else f"{head}: {e.why}" if e.why else head
