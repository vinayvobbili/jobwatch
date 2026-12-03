"""`jobwatch ratings`: company names that still carry a job site's star rating ("Initech 3.9"), in the watchlist's board
names and in what the store keeps, taken off. Job alerts and job lists drop the rating as they read (linkedin.unrated);
this cleans what was kept before that, or a board watched under a name copied off such a card.

A name is taken for rated when it ends in a rating (one decimal, 1.0 to 5.9, after a space). Two sorts are left alone,
as a version in the company's own name: one ending in ".0" ("Web 3.0"), and one whose board's id spells the number too
("initech44"). `also` takes the number off a name left alone, `keep` leaves a name as it is. A dry run unless applied;
applying renames only (job keys, notes and everything kept on a job stay), after a copy of the database."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import config, linkedin, prune
from .config import Config
from .store import Store


@dataclass
class Found:
    name: str                  # as kept
    clean: str                 # without the rating
    jobs: int = 0              # tracked jobs that go by it
    boards: list[str] = field(default_factory=list)  # watched boards (source:board) under it
    kept: str = ""             # why it is left alone; "" when the number comes off


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _why_kept(name: str, clean: str, ids: set[str]) -> str:
    if name.endswith(".0"):
        return "ends in .0, as a version in a name does"
    spelled = _letters(clean) + _letters(name[len(clean):])
    if any(spelled in _letters(i) for i in ids):
        return "its board's id spells the number too"
    return ""


def plan(cfg: Config, store: Store, also: tuple[str, ...] = (), keep: tuple[str, ...] = ()) -> list[Found]:
    """The names ending in a rating, with what goes by each, and which are left alone. Changes nothing."""
    counts = store.company_counts()
    names = [*(b.name for b in cfg.boards), *(r["name"] for r in counts), *store.other_company_names()]
    out = []
    for name in sorted({n for n in names if n and linkedin.unrated(n) != n.strip()}):
        clean = linkedin.unrated(name)
        boards = [b for b in cfg.boards if b.name == name]
        mine = [r for r in counts if r["name"] == name]
        ids = {b.board for b in boards} | {r["company"] for r in mine if r["source"] != "manual"}
        kept = "you said to keep it" if name in keep else "" if name in also else _why_kept(name, clean, ids)
        out.append(Found(name, clean, sum(r["n"] for r in mine), [b.entry for b in boards], kept))
    return out


def apply(cfg: Config, store: Store, found: list[Found]) -> str | None:
    """Take the rating off every name of `found` not left alone. Returns where the copy of the database made first is,
    or None when there was nothing to change."""
    todo = [f for f in found if not f.kept]
    if not todo:
        return None
    copy = prune.copy_before(store)
    for f in todo:
        for entry in f.boards:
            config.add_board(cfg.path, entry, f.clean)
        store.rename_company(f.name, f.clean)
    return str(copy)


def text(found: list[Found], applied: bool, copy: str | None = None) -> str:
    """What `jobwatch ratings` prints."""
    if not found:
        return "No company name ends in a star rating."
    out = []
    for f in found:
        has = ", ".join([f"{f.jobs:,} job{'s' * (f.jobs != 1)}",
                         *([f"watched as {', '.join(f.boards)}"] if f.boards else [])])
        out.append(f"{f.name!r} stays ({f.kept}; --also takes it off): {has}" if f.kept
                   else f"{f.name!r} -> {f.clean!r}: {has}")
    todo = [f for f in found if not f.kept]
    companies = f"{len(todo)} compan{'y' if len(todo) == 1 else 'ies'}"
    if not todo:
        out.append("Nothing to change.")
    elif applied:
        bak = " (the watchlist's old file is kept as .bak)" if any(f.boards for f in todo) else ""
        out.append(f"Renamed {companies}. Copy of the database: {copy}{bak}")
    else:
        out.append(f"Nothing was changed: --apply renames {companies}; --keep NAME leaves one.")
    return "\n".join(out)
