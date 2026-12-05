"""The list of return-to-work programs (data/returnships.yaml): real programs, each with its official page and the day
it was last read. `jobwatch returnships` lists them; `--check` reads every page again and says which still describe a
program, which are gone and which couldn't be read (a site that turns programs away, or is down: open it yourself);
`--mark` puts today's date on the ones that passed. The page shows the list beside "Coming back after time away?"."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from importlib import resources
from pathlib import Path

from ruamel.yaml import YAML

from . import sources

DATA = "data/returnships.yaml"
FIELDS = ("company", "program", "url", "who", "length", "where", "verified")
# what a program's page says, one of these at least (else it no longer describes one)
_PROGRAM_WORDS = re.compile(r"return-?ship|return(?:ing)? to (?:the )?work|returners?\b|re-?entry|re-?launch|"
                            r"welcome back|career break|back to work|restart", re.I)
_TAGS = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.I | re.S)

OK, GONE, CHANGED, UNCHECKED = "ok", "gone", "changed", "unchecked"
SAYS = {OK: "still describes the program", GONE: "page gone",
        CHANGED: "the page no longer mentions a return-to-work program",
        UNCHECKED: "couldn't read it (the site turned the check away, or is down): open it yourself"}


@dataclass(frozen=True)
class Program:
    company: str
    program: str
    url: str
    who: str = ""
    length: str = ""
    where: str = ""
    verified: str = ""  # YYYY-MM-DD: the day its page was last read and still described it

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in FIELDS}


def path() -> Path:
    return Path(str(resources.files("jobwatch").joinpath(DATA)))


def load(file: Path | None = None) -> list[Program]:
    """The programs, in the file's order. Each needs a company, a program name and an https link."""
    raw = YAML(typ="safe").load((file or path()).read_text(encoding="utf-8")) or {}
    out = []
    for n, p in enumerate(raw.get("programs") or [], 1):
        p = {k: "" if p.get(k) is None else str(p[k]).strip() for k in FIELDS}
        if not (p["company"] and p["program"] and p["url"].startswith("https://")):
            raise ValueError(f"{DATA}: program {n} needs a company, a program and an https url, got {p}")
        out.append(Program(**p))
    return out


@dataclass(frozen=True)
class Checked:
    program: Program
    result: str  # OK, GONE, CHANGED or UNCHECKED
    why: str = ""  # what the reader said, for GONE and UNCHECKED


def check_one(p: Program, read=sources.get_text) -> Checked:
    """Read a program's page: OK while it still mentions a return-to-work program, GONE when the link is dead (404, 410,
    or sent to the site's home page), CHANGED when it reads but no longer mentions one, UNCHECKED when it can't be
    read (a bot check, a refusal, a timeout, a server error): no sign either way."""
    try:
        html = read(p.url)
    except sources.NotFound as e:
        return Checked(p, GONE, str(e))
    except sources.Unavailable as e:
        return Checked(p, GONE if "home page" in str(e) else UNCHECKED, str(e))
    except sources.SourceError as e:
        return Checked(p, UNCHECKED, str(e))
    return Checked(p, OK if _PROGRAM_WORDS.search(_TAGS.sub(" ", html)) else CHANGED)


def check(programs: list[Program], read=sources.get_text) -> list[Checked]:
    return [check_one(p, read) for p in programs]


def mark(results: list[Checked], file: Path | None = None, today: date | None = None) -> int:
    """Put today's date on each program that passed (OK), in the data file, keeping its comments and order. Returns how
    many changed."""
    file = file or path()
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 4096
    doc = yaml.load(file.read_text(encoding="utf-8"))
    passed = {c.program.url for c in results if c.result == OK}
    day, n = (today or date.today()).isoformat(), 0
    for p in doc.get("programs") or []:
        if p.get("url") in passed and str(p.get("verified")) != day:
            p["verified"], n = date.fromisoformat(day), n + 1
    if n:
        with file.open("w", encoding="utf-8") as f:
            yaml.dump(doc, f)
    return n


def line(c: Checked) -> str:
    """One program's result, for the command: "ok       JPMorganChase, ReEntry Program: still describes the program"."""
    why = f" ({c.why})" if c.why and c.result != OK else ""
    return f"{c.result:<9} {c.program.company}, {c.program.program}: {SAYS[c.result]}{why}"
