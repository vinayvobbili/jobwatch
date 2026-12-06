"""The starter directory (data/directory.yaml): public job boards of large employers that hire in many places, and of
boards that list many companies' jobs (venture funds' portfolio boards, HN's Who is hiring), for a first run that
names titles and places but no company (see discover.py). Only public board addresses are in it, each found from
the company's name or its public careers page, never from anyone's watchlist.

`jobwatch directory` lists it; `--resolve` looks up the board of each company that has none yet (from `look`, its
careers page, else its name, as `jobwatch find` does); `--check` peeks at every board and says which still list open
roles; `--mark` puts today's date on the ones that do. A board that's gone comes off the list, never kept on memory.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from importlib import resources
from pathlib import Path

from ruamel.yaml import YAML

from . import sources

DATA = "data/directory.yaml"
# The kinds of work an employer hires for in numbers beyond office roles: discover.py reads a clinical title's
# boards from the healthcare ones alone, and every other title's from all.
KINDS = ("healthcare", "retail", "finance", "tech", "logistics", "hospitality")

OK, EMPTY, GONE, UNCHECKED = "ok", "empty", "gone", "unchecked"
SAYS = {OK: "lists open roles", EMPTY: "lists no open roles", GONE: "board gone",
        UNCHECKED: "couldn't read it (turned away, or down): try again later"}


@dataclass(frozen=True)
class Listed:
    name: str                       # the employer, or the feeder's own name ("Example Ventures portfolio")
    board: str = ""                 # source:board; "" not looked up yet (--resolve)
    look: str = ""                  # what --resolve looks up instead of the name: a link to its careers page
    kinds: tuple[str, ...] = ()     # see KINDS; none: office roles only
    verified: str = ""              # YYYY-MM-DD: the day its board last listed open roles
    feeder: bool = False            # a board of many companies' jobs (a fund's portfolio, HN)

    @property
    def source(self) -> str:
        return self.board.split(":", 1)[0]


def path() -> Path:
    return Path(str(resources.files("jobwatch").joinpath(DATA)))


def _listed(raw: dict, n: int, feeder: bool) -> Listed:
    name, board = str(raw.get("name") or "").strip(), str(raw.get("board") or "").strip()
    kinds = tuple(str(k) for k in raw.get("kinds") or ())
    if not name:
        raise ValueError(f"{DATA}: entry {n} needs a name, got {raw}")
    if board and board.split(":", 1)[0] not in sources.SOURCES:
        raise ValueError(f"{DATA}: {name}'s board {board!r} isn't source:board")
    if bad := [k for k in kinds if k not in KINDS]:
        raise ValueError(f"{DATA}: {name}'s kinds {bad} aren't among {', '.join(KINDS)}")
    if feeder and not (board and sources.SOURCES[board.split(":", 1)[0]].many_companies):
        raise ValueError(f"{DATA}: feeder {name} needs a board of many companies (vc:, hn:), got {board!r}")
    return Listed(name, board, str(raw.get("look") or "").strip(), kinds,
                  str(raw.get("verified") or ""), feeder)


def load(file: Path | None = None) -> list[Listed]:
    """The feeders, then the companies, each in the file's order."""
    raw = YAML(typ="safe").load((file or path()).read_text(encoding="utf-8")) or {}
    return ([_listed(r, n, True) for n, r in enumerate(raw.get("feeders") or [], 1)]
            + [_listed(r, n, False) for n, r in enumerate(raw.get("companies") or [], 1)])


# Board names that are a page's word, not a company's: a careers page can link a hosted board of that name that
# belongs to someone else (jobs.gem.com/careers on three hospital groups' pages)
GENERIC = {"careers", "career", "jobs", "job", "apply", "join", "joinus", "work", "hiring", "talent", "openings",
           "positions", "opportunities", "company", "team", "home", "en", "us"}


def resolve_one(item: Listed, probe=sources.probe, limited: set[str] | None = None,
                taken: set[str] = frozenset(), keep=None) -> str:
    """The board for a company with none yet: of what its careers page (`look`) or its name finds, the one listing
    the most open roles that doesn't name another company as its owner, isn't named by a generic word (GENERIC) and
    isn't another listed company's (`taken`); with `keep(source, board, roles)`, one it passes (a hospital's board is
    named for it and lists clinical roles). "" when none is found."""
    try:
        hits = probe(item.look or item.name, limited=limited)
    except sources.SourceError:
        return ""
    hits = [(s, b, jobs) for s, b, jobs in hits if jobs and not sources.SOURCES[s].many_companies
            and not sources.another_companys(item.name, s, jobs) and f"{s}:{b}" not in taken
            and b.split("/", 1)[0].lower() not in GENERIC and (keep is None or keep(s, b, jobs))]
    return max(((f"{s}:{b}", len(jobs)) for s, b, jobs in hits), key=lambda h: h[1], default=("", 0))[0]


@dataclass(frozen=True)
class Checked:
    item: Listed
    result: str   # OK, EMPTY, GONE or UNCHECKED
    roles: str = ""  # open roles seen, as `find` counts them ("100+")
    why: str = ""


def check_one(item: Listed, peek=None) -> Checked:
    """Peek at one board, listing only (nothing read in full): OK with open roles, EMPTY with none, GONE when its
    address is gone, UNCHECKED when it couldn't be read. A feeder is read as a check reads it, for its newest roles."""
    peek = peek or (lambda source, board: sources.fetch(source, board, wanted=lambda _: False, cap=sources.PROBE_CAP))
    try:
        jobs = peek(item.source, item.board.split(":", 1)[1])
    except sources.NotFound as e:
        return Checked(item, GONE, why=str(e))
    except sources.SourceError as e:
        return Checked(item, UNCHECKED, why=str(e))
    return Checked(item, OK if jobs else EMPTY, sources.open_roles(jobs))


def _write(doc, file: Path, yaml: YAML):
    with file.open("w", encoding="utf-8") as f:
        yaml.dump(doc, f)


def _doc(file: Path) -> tuple:
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 4096
    yaml.indent(mapping=2, sequence=4, offset=2)
    return yaml, yaml.load(file.read_text(encoding="utf-8"))


def save_boards(found: dict[str, str], file: Path | None = None) -> int:
    """Write the boards --resolve found (by company name) into the data file, keeping its comments and order. Returns
    how many changed."""
    file = file or path()
    yaml, doc = _doc(file)
    n = 0
    for c in doc.get("companies") or []:
        if (board := found.get(str(c.get("name")))) and c.get("board") != board:
            if "board" in c:
                c["board"] = board
            else:
                c.insert(1, "board", board)  # under its name, as the file's hand-written ones are
            n += 1
    if n:
        _write(doc, file, yaml)
    return n


def mark(results: list[Checked], file: Path | None = None, today: date | None = None) -> int:
    """Put today's date on each board that listed open roles (OK), in the data file. Returns how many changed."""
    file = file or path()
    yaml, doc = _doc(file)
    passed = {c.item.board for c in results if c.result == OK}
    day, n = (today or date.today()).isoformat(), 0
    for c in [*(doc.get("feeders") or []), *(doc.get("companies") or [])]:
        if c.get("board") in passed and str(c.get("verified")) != day:
            c["verified"], n = date.fromisoformat(day), n + 1
    if n:
        _write(doc, file, yaml)
    return n


def line(c: Checked) -> str:
    """One board's result: "ok        Initech (greenhouse:initech): lists open roles, 42"."""
    what = SAYS[c.result] + (f", {c.roles}" if c.result == OK else f" ({c.why})" if c.why else "")
    return f"{c.result:<9} {c.item.name} ({c.item.board}): {what}"
