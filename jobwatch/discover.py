"""Where should jobwatch look? For someone who named job titles and places but no company: the starter directory's
boards (data/directory.yaml, see directory.py) read once for those titles, so the companies hiring for them are found
and watched without a name typed.

Each board is listed the way a check lists it, searched for the watchlist's titles, but nothing is read in full: a
big employer's board is asked for each title near each place the person named (on a source whose search matches the
place too: PLACE_SEARCHED), a few pages at most. Its roles are judged by the watchlist's own filters (title, place,
pay, age), the ones Today uses. A clinical title (nurse, therapist...) reads only the healthcare employers' boards;
any other reads them all. A board already watched isn't read. First come the employers near the places named, from
the public registries whose employers hire for the titles (nearby.py: its plug-ins, hospitals.py the first), each
one's board looked up as `jobwatch find` looks one up.

With add, each board with a matching role joins the watchlist as it's found (add_board: the file rewritten, the old
one kept as .bak), and the roles it listed are kept in the store, so Today shows them at once; the next check reads
them in full, as for any board added. A feeder's (a fund's portfolio board, HN) matching roles each come in under
their own company, which becomes a company to watch (suggest.py), and suggestions.auto_watch is turned on, so the
companies whose jobs keep coming in, there or from alert emails, are watched by its rules.

What's sent anywhere is what a check sends: requests for public boards' job lists, with jobwatch's user agent and
each source's own pace, and to a registry what its plug-in says (hospitals: the state's code). Nothing about the
person beyond the titles and places searched for. LinkedIn and Indeed are never read: alert emails (Settings →
Alerts) are how their jobs come in.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from . import config, directory, nearby, sources, suggest
from .config import Config
from .directory import Listed
from .filters import reject_reason, search_terms
from .models import Job
from .store import Store

WORKERS = 6        # boards read at once: each source keeps its own pace within a read
LIST_CAP = 100     # roles listed per search term on a big board, at most
NEAR_CAP = 40      # the same for a term with a place in it: the nearest come first
DEADLINE = 240     # seconds: boards not started by then are left for another try
SHOWN = 12         # companies a progress report names, newest last

# Titles whose work is done where patients are: only healthcare employers hire for them in numbers
CLINICAL = re.compile(
    r"\b(?:nurs\w*|rn|lpn|lvn|cna|crna|aprn|np|midwi\w*|physicians?|doctor|hospitalist|surgeon|"
    r"medical assistant|(?:physical|occupational|respiratory|speech|massage) therap\w*|therapist|pharmac\w*|"
    r"sonograph\w*|radiolog\w*|phlebotom\w*|dental|dentist|hygienist|caregiver|paramedic|emt|"
    r"(?:surgical|patient care|lab(?:oratory)?|medical|x-?ray|ultrasound|dialysis|pharmacy) tech\w*|"
    r"clinical|clinician|patient|dietitian|counselor|psychologist|social worker)\b", re.I)

# Sources whose search matches where a role is, so "Registered Nurse Boulder" finds the ones near Boulder first
PLACE_SEARCHED = ("workday",)


def clinical(titles: list[str]) -> bool:
    """Every title is clinical work (see CLINICAL): only healthcare boards are worth reading."""
    return bool(titles) and all(CLINICAL.search(t) for t in titles)


def cities(cfg: Config) -> list[str]:
    """The places named, as words to search with: "Boulder, CO" -> "Boulder"; remote aside."""
    out = (str(p).split(",", 1)[0].strip() for p in cfg.filters.locations if str(p).lower() != "remote")
    return list(dict.fromkeys(p for p in out if p and not re.search(r"[\\^$.*+?()\[\]{}|]", p)))


def why_not(cfg: Config) -> str:
    """"" when there's something to look for, else what's missing, in plain words."""
    if not search_terms(cfg.filters):
        return "Add a job title first: jobwatch looks for companies hiring for your titles."
    return ""


def picked(cfg: Config, items: list[Listed] | None = None) -> list[Listed]:
    """The directory's boards to read for this watchlist: the healthcare ones alone for clinical titles, else all;
    none already watched, none not looked up yet. Feeders first: one read finds many companies."""
    items = directory.load() if items is None else items
    health = clinical(cfg.filters.titles)
    out = [i for i in items if i.board and not suggest.watched(cfg.boards, "" if i.feeder else i.name, i.board)
           and (not health or "healthcare" in i.kinds)]
    return sorted(out, key=lambda i: not i.feeder)


def terms(cfg: Config, source: str) -> list[tuple[str, int]]:
    """What to search a board for, each with how many roles to list: the titles, and on a board whose search
    matches places (PLACE_SEARCHED), each title with each place named, ahead of the title alone, which is asked for
    only when remote work is wanted or no place is named."""
    titles = search_terms(cfg.filters)
    near = cities(cfg) if source in PLACE_SEARCHED else []
    remote = not near or any(str(p).lower() == "remote" for p in cfg.filters.locations)
    return [(f"{t} {c}", NEAR_CAP) for t in titles for c in near] + ([(t, LIST_CAP) for t in titles] if remote else [])


@dataclass
class Found:
    item: Listed
    jobs: list[Job] = field(default_factory=list)      # every role listed
    matching: list[Job] = field(default_factory=list)  # the ones that pass the filters
    error: str = ""
    added: bool = False
    seconds: float = 0.0

    @property
    def companies(self) -> list[str]:
        """Who the matching roles are at: the employer, or on a feeder each role's own company."""
        return list(dict.fromkeys(j.display_company for j in self.matching)) if self.item.feeder \
            else [self.item.name] if self.matching else []


def read_one(cfg: Config, item: Listed, get=None) -> Found:
    """One board listed for the watchlist's titles (see terms), nothing read in full, its roles judged by the
    filters."""
    started, out = time.monotonic(), Found(item)
    source, board = item.board.split(":", 1)
    jobs: dict[str, Job] = {}
    try:
        if sources.SOURCES[source].search:
            for term, cap in terms(cfg, source):
                for j in sources.fetch(source, board, get, search=(term,), wanted=lambda _: False, cap=cap):
                    jobs.setdefault(j.key, j)
        else:
            jobs = {j.key: j for j in sources.fetch(source, board, get)}
    except sources.Partial as e:  # slowed down partway: what was listed still counts
        jobs.update((j.key, j) for j in e.jobs)
    except sources.SourceError as e:
        out.error = str(e)
    src = sources.SOURCES[source]
    for j in jobs.values():
        if not src.many_companies:  # a searched board's name is a tenant id: the employer's name reads better
            j.company_name = item.name if src.search else (j.company_name or item.name)
    out.jobs = list(jobs.values())
    out.matching = [j for j in out.jobs if reject_reason(j, cfg.filters_for(j)) is None]
    out.seconds = time.monotonic() - started
    return out


@dataclass
class Progress:
    """How a run goes, for the page and the command: boards read of all, the companies with a matching role and those
    roles, and the latest companies found. First, the employers near the places named (nearby.py), each with its
    board or why it has none."""
    total: int = 0
    done: int = 0
    companies: int = 0
    matching: int = 0
    watching: int = 0          # boards added to the watchlist
    failed: int = 0
    found: list[dict] = field(default_factory=list)  # {"company", "jobs", "board"}, in the order found
    finished: bool = False
    skipped: int = 0           # left unread at the deadline
    listed: int = 0            # roles the boards read listed, matching or not
    phase: str = ""            # "nearby" while the employers near the places are looked up, then "boards"
    near: dict | None = None   # nearby.Nearby.to_dict(): the place, the employers, a note
    # the roles counted so far, by company: two funds' boards listing one company's posting count it once
    seen: dict[str, set[str]] = field(default_factory=dict)

    def count(self, f: Found) -> None:
        """Count a board's matching roles: each company and each of its titles once, however many boards list it."""
        for job in f.matching:
            name = job.display_company if f.item.feeder else f.item.name
            titles = self.seen.setdefault(name.casefold(), set())
            title = " ".join(job.listed_title.lower().split())
            if title in titles:
                continue
            if not titles:
                self.companies += 1
                self.found.append({"company": name, "jobs": 0, "board": f.item.board})
            titles.add(title)
            self.matching += 1
            next(r for r in reversed(self.found) if r["company"].casefold() == name.casefold())["jobs"] += 1

    def to_dict(self) -> dict:
        return {"total": self.total, "done": self.done, "companies": self.companies, "matching": self.matching,
                "watching": self.watching, "failed": self.failed, "found": self.found[-SHOWN:],
                "finished": self.finished, "skipped": self.skipped, "listed": self.listed, "phase": self.phase,
                "near": self.near}


def _keep(cfg: Config, store: Store, f: Found) -> Config:
    """Watch a board with a matching role and keep what it listed (as a check would, closing nothing)."""
    source, board = f.item.board.split(":", 1)
    cfg = config.add_board(cfg.path, f.item.board, "" if f.item.feeder else f.item.name)
    f.added = True
    new = set(store.sync(source, board, f.jobs, close_missing=False))
    if f.item.feeder and new:
        try:
            suggest.record_posts(store, cfg, [j for j in f.jobs if j.key in new])
        except Exception:  # a company to watch is a hint: it never stops the run
            pass
    return cfg


def near_items(cfg: Config, p: Progress, progress: Callable[[Progress], None] | None = None,
               probe=None, plugins=None) -> list[Listed]:
    """The boards of the employers near the places named (nearby.py), for the run to read first; p.near says what
    was found as each one is looked up. Nothing when no registry could be read (p.near's note says why)."""
    p.phase = "nearby"
    try:
        found = nearby.look(cfg.filters.titles, cfg.filters.locations, cfg.cache, plugins)
    except Exception as e:  # employers near you are a bonus: never the end of a run
        found = nearby.Nearby(note=f"Couldn't look for employers near you just now ({type(e).__name__}).")
    p.near = found.to_dict()
    if progress:
        progress(p)

    def heard(_):
        p.near = found.to_dict()
        if progress:
            progress(p)
    if found.employers:
        nearby.find_boards(found.employers, cfg.cache, plugins, probe=probe, heard=heard)
        p.near = found.to_dict()
    return nearby.listed(found.employers)


def run(cfg: Config, store: Store, add: bool = False, progress: Callable[[Progress], None] | None = None,
        get=None, items: list[Listed] | None = None, deadline: float = DEADLINE, by: str = "",
        near: bool = True, probe=None, plugins=None) -> list[Found]:
    """Read the picked boards (see picked), WORKERS at once, and with add keep each one with a matching role as it
    comes in (see the module's docstring). progress(Progress) hears after each board. Boards not started within
    `deadline` seconds are skipped. Returns every board read, in the order they finished.

    With the starter directory (no `items`), the employers near the places named (nearby.py, its plug-ins or
    `plugins`) are looked up first (near_items; `near` False skips them, `probe` looks up a board) and their boards
    read before the directory's."""
    p = Progress()
    if items is None:
        items = directory.load()
        if near and nearby.wanted(cfg.filters.titles, cfg.filters.locations, plugins):
            local = near_items(cfg, p, progress, probe, plugins)
            seen = {i.board for i in local}
            items = local + [i for i in items if i.board not in seen]
    todo = picked(cfg, items)
    p.total, p.phase = len(todo), "boards"
    started, lock, out = time.monotonic(), threading.Lock(), []

    def one(item: Listed) -> Found | None:
        if time.monotonic() - started > deadline:
            return None
        return read_one(cfg, item, get)

    if progress:
        progress(p)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for fut in as_completed([pool.submit(one, i) for i in todo]):
            f = fut.result()
            with lock:
                p.done += 1
                if f is None:
                    p.skipped += 1
                else:
                    out.append(f)
                    p.failed += bool(f.error)
                    p.listed += len(f.jobs)
                    if f.matching:
                        if add:
                            try:
                                cfg = _keep(cfg, store, f)
                                p.watching += 1
                            except Exception as e:  # one board's trouble never stops the rest
                                f.error = f"not kept: {e}"
                        p.count(f)
            if progress:
                progress(p)
    if add:
        if not cfg.suggest.auto_watch:
            config.save(cfg.path, {"suggestions": {"auto_watch": True}})
        hits = [f for f in out if f.matching]
        store.log("boards", f"Looked for companies hiring for your titles: {_found_line(p)}",
                  detail=[f"{', '.join(f.companies[:5])}: {len(f.matching)} matching ({f.item.board})"
                          for f in hits][:20], by=by)
    p.finished = True
    if progress:
        progress(p)
    return out


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _found_line(p: Progress) -> str:
    return (f"{_plural(p.companies, 'company', 'companies')} with "
            f"{_plural(p.matching, 'matching job', 'matching jobs')}, "
            f"from {_plural(p.done - p.skipped, 'board', 'boards')} read")


def progress_line(p: Progress, seconds: float) -> str:
    """One line a board, for the command: "[12/40] 14s: 5 companies with 9 matching jobs, from 12 boards read (840
    roles listed, 1 couldn't be read)"."""
    return (f"[{p.done}/{p.total}] {seconds:.0f}s: {_found_line(p)} ({p.listed} roles listed"
            + (f", {p.failed} couldn't be read" if p.failed else "") + ")" + (" (done)" if p.finished else ""))


def near_text(near: dict | None) -> list[str]:
    """The employers near the places named, for the report: each with its board, or why it isn't read."""
    if not near:
        return []
    found = near.get("employers") or []
    head = (f"Employers near {near['place']}: {len(found)}, {sum(bool(e['board']) for e in found)} with a "
            "board jobwatch reads" + (f" ({near['more']} more not looked up)" if near.get("more") else "")
            if found else f"Employers near {near.get('place') or 'you'}: none found")
    out = [head] + ([f"    {near['note']}"] if near.get("note") else [])
    for e in found:
        n = e["sites"]
        out.append(f"    {e['name']} ({n} {e['unit']}{'' if n == 1 else 's'}): {e['board'] or e['why'] or 'looking'}")
    return [*out, ""]


def text(found: list[Found], add: bool, near: dict | None = None) -> str:
    """The report: the employers near the places named (near: Progress.near), the boards with matching roles,
    most first, then a line on the rest."""
    hits = sorted((f for f in found if f.matching), key=lambda f: -len(f.matching))
    out = []
    for f in hits:
        where = ", ".join(f.companies[:6]) + (f" and {len(f.companies) - 6} more" if len(f.companies) > 6 else "")
        out.append(f"{f.item.name} ({f.item.board}): {len(f.matching)} matching, {where if f.item.feeder else ''}"
                   .rstrip(", ") + (" — watching" if f.added else ""))
        out += [f"    {j.title}  ({'; '.join(j.places) or 'no place'})  {j.url}" for j in f.matching[:3]]
    failed = [f for f in found if f.error]
    companies = sum(len(f.companies) for f in hits)
    head = (f"{_plural(len(found), 'board', 'boards')} read: {_plural(companies, 'company', 'companies')} with "
            f"{_plural(sum(len(f.matching) for f in hits), 'matching job', 'matching jobs')}"
            + (f"; {len(failed)} couldn't be read" if failed else "")
            + ("" if add else "; `--add` watches them"))
    return "\n".join([*near_text(near), head, "", *out])
