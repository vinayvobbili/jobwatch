"""`jobwatch why <posting link>`: why a role seen elsewhere isn't in jobwatch. The posting is read from its own link
and judged by your filters, and its board is listed the way a check lists it (the same search words and limit, no
posting read in full). Read-only: nothing is saved."""

from __future__ import annotations

from datetime import datetime

from . import sources
from .filters import board_reads, rejection
from .text import local_salary


def explain(cfg, store, link: str, get=None) -> dict:
    job = sources.posting(link, get)
    if job is None:
        raise ValueError(f"{link}: not a link to one posting on a board jobwatch reads")
    board = next((b for b in cfg.boards if b.source == job.source and b.board.lower() == job.company.lower()), None)
    if board:
        job.company, job.company_name = board.board, board.name or job.company_name
    filters = cfg.filters_for(job)
    if filters.home_state and (pay := local_salary(job.description, filters.home_state)):
        job.set_pay(*pay, job.currency or "USD")  # pay listed by place: the home state's tier, as a check keeps it
    hidden = rejection(job, filters)
    found = {"key": job.key, "title": job.title, "url": job.url, "places": job.places, "pay": job.pay(),
             "posted": f"{job.posted:%Y-%m-%d}" if job.posted else "",
             "tracked": store.find(job.key)[1]["status"] if store.has(job.key) else None,
             "hidden": {"filter": hidden[0], "why": hidden[1]} if hidden else None,
             "board": f"{job.source}:{job.company}", "watched": board.label if board else None,
             "read_at": None, "listing": None}
    if board:
        found["read_at"] = (store.board_checks().get(board.entry) or {}).get("read_at")
        found["listing"] = _listing(cfg, board, job, get)
    return found


def _listing(cfg, board, job, get) -> dict:
    """What a check's read of the board lists, and whether the posting is in it."""
    searched = bool(sources.SOURCES[board.source].search)
    reads = board_reads(board, cfg.filters_of(board)) if searched else {}
    partial = ""
    try:
        listed = sources.fetch(board.source, board.board, get, **reads, wanted=lambda title: False)
    except sources.Partial as e:
        listed, partial = e.jobs, str(e)
    terms = list(reads.get("search") or [])
    totals = sources.search_totals(board.source, board.board, terms or [""], get)
    keys = [j.key.lower() for j in listed]
    place = keys.index(job.key.lower()) + 1 if job.key.lower() in keys else None
    posted = [j.posted for j in listed if j.posted]
    return {"searched": searched, "terms": terms, "read": len(listed), "totals": totals,
            "has_it": bool(place) or job.key.lower() in {k.lower() for k in getattr(listed, "also", ())},
            "place": place, "oldest": f"{min(posted):%Y-%m-%d}" if posted else "",
            "cut": getattr(listed, "cut", False), "partial": partial}


def text(v: dict) -> str:
    facts = [x for x in ("; ".join(v["places"]), v["pay"], f"posted {v['posted']}" if v["posted"] else "") if x]
    out = [f"{v['title']}  ({' · '.join(facts)})", f"  {v['url']}", f"  `{v['key']}`", ""]
    out.append(f"Tracked: {v['tracked']}" if v["tracked"] else "Tracked: no")
    out.append(f"Your filters: hide it ({v['hidden']['filter']}: {v['hidden']['why']})" if v["hidden"]
               else "Your filters: keep it")
    if not v["watched"]:
        return "\n".join([*out, f"Board: {v['board']} is not on your watchlist"])
    last = f"last read {_when(v['read_at'])}" if v["read_at"] else "never read"
    out.append(f"Board: {v['board']}, watched as {v['watched']}, {last}")
    got = v["listing"]
    if got["searched"]:
        asked = "searched for " + ", ".join(repr(t) for t in got["terms"]) if got["terms"] else \
            "the whole board (no title filter is a plain word to search for)"
        out.append(f"A check asks for: {asked}")
    totals = got["totals"]
    of = f" of {sum(totals.values()):,} the board lists" if totals else ""
    among = f"is among them (#{got['place']:,} as listed)" if got["place"] else \
        "is among them" if got["has_it"] else "is NOT among them"
    out.append(f"A check reads: {got['read']:,}{of}; this posting {among}")
    if got["cut"]:
        reach = f"; the oldest role read was posted {got['oldest']}" if got["oldest"] else ""
        out.append(f"The list is cut at {sources.SEARCH_CAP:,} a search{reach}")
    if got["partial"]:
        out.append(f"The read stopped partway: {got['partial']}")
    return "\n".join(out)


def _when(stamp: str) -> str:
    return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")
