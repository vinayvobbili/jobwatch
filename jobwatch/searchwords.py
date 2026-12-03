"""A board's search words (search_words on its watchlist entry), for a board with more roles than one read returns:
a check asks the board's own search for each of them, besides what the filters ask for (filters.board_reads). Here:
what a check says of a read that was cut, which watched boards' reads are cut (`jobwatch search-words --cut`) and
what words would add (`jobwatch search-words BOARD WORD... --dry-run`). Nothing here saves a job."""

from __future__ import annotations

import shlex
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from . import config, sources
from .filters import board_reads, rejection, title_ok
from .text import local_salary

# The sources whose lists say how many roles a search found, so a cut is seen in one request a term; the others that
# can be cut are listed through, the way a check lists them.
COUNTED = ("workday", "eightfold", "oracle", "amazon", "jibe")
LISTED = ("smartrecruiters", "icims")
READ_MOST = 300  # postings a dry run reads in full at most (--read)


def command(entry: str, rest: str = "WORD --dry-run") -> str:
    return f"jobwatch search-words {shlex.quote(entry)} {rest}"


def named(term: str) -> str:
    return repr(term) if term else "the whole board"


def judge(cfg, job):
    """The job as a check would keep it (pay listed by place: the home state's tier), and why your filters hide it:
    (filter, why), or None when they keep it."""
    f = cfg.filters_for(job)
    if f.home_state and (pay := local_salary(job.description, f.home_state)):
        job.set_pay(*pay, job.currency or "USD")
    return rejection(job, f)


def cut_line(b, listed) -> str | None:
    """What a check says of a board whose read was cut; None when there is nothing to say: the read wasn't cut, or
    the board has search words and each of them was read whole (the cut of the rest is what they are there for)."""
    if not getattr(listed, "cut", False):
        return None
    cap = f"{sources.SEARCH_CAP:,}"
    terms = getattr(listed, "cut_terms", ())
    if b.search_words:
        own = {w.lower() for w in b.search_words}
        cut = [t for t in terms if t.lower() in own]
        if not cut:
            return None
        if len(cut) == 1:
            return (f"search word {cut[0]!r} matched more than {cap} results: only the first {cap} were read. A "
                    "narrower word would reach the rest")
        return (f"search words {', '.join(map(repr, cut))} each matched more than {cap} results: only the first {cap} "
                "of each were read. Narrower words would reach the rest")
    at = f" ({', '.join(map(named, terms))})" if terms else ""
    line = f"read cut at {cap} results{at}: the rest weren't read, and no role is marked closed for missing from it"
    src = sources.SOURCES.get(b.source)
    return f"{line}. Search words would help: {command(b.entry)}" if src and src.word_search else line


def _never(title: str) -> bool:
    return False


# -- which watched boards' reads are cut


def survey(cfg, get=None, workers: int = 4) -> dict:
    """Which watched boards have more roles than a check reads: {checked, boards: [{entry, name, terms, totals, cut,
    search_words, takes_words}], errors: {entry: why}}. A board that says how many it lists is asked one request a
    search term; SmartRecruiters and iCIMS are listed through, as a check lists them. Read-only."""
    asked = [b for b in cfg.boards if b.source in COUNTED + LISTED]

    def one(b):
        reads = board_reads(b, cfg.filters_of(b))
        terms = list(reads["search"]) or [""]
        try:
            if b.source in COUNTED:
                totals = sources.search_totals(b.source, b.board, terms, get)
                cut = [t for t, n in totals.items() if n > sources.SEARCH_CAP]
            else:
                listed = sources.fetch(b.source, b.board, get, **reads, wanted=_never)
                totals, cut = None, list(listed.cut_terms) or ([""] if listed.cut else [])
        except sources.SourceError as e:
            return b, None, str(e)
        row = {"entry": b.entry, "name": b.label, "terms": terms, "totals": totals, "cut": cut,
               "search_words": list(b.search_words), "takes_words": sources.SOURCES[b.source].word_search}
        return b, row, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(one, asked))
    return {"checked": len(asked), "boards": [r for _, r, _ in results if r and r["cut"]],
            "errors": {b.entry: why for b, _, why in results if why}}


def survey_text(got: dict) -> str:
    cap = f"{sources.SEARCH_CAP:,}"
    out = [f"{len(got['boards'])} of {got['checked']} boards asked have more roles than a read takes "
           f"({cap} a search)."]
    for r in got["boards"]:
        if r["totals"]:
            what = " · ".join(f"{named(t)} lists {r['totals'][t]:,}" for t in r["cut"])
        else:
            what = " · ".join(f"{named(t)} cut at {cap}" for t in r["cut"])
        out.append(f"{r['entry']}  {r['name']}: {what}")
        if not r["takes_words"]:
            out.append("    it has no search to add words to")
        elif r["search_words"]:
            out.append(f"    search words: {', '.join(r['search_words'])}")
        else:
            out.append(f"    no search words. Try some: {command(r['entry'])}")
    out += [f"Couldn't ask {entry}: {why}" for entry, why in got["errors"].items()]
    return "\n".join(out)


# -- trying words


def try_words(cfg, store, b, words: list[str], get=None, read: bool = False, most: int = READ_MOST) -> dict:
    """What search `words` would add to a board's read, saving nothing: the plain read (what a check asks for with no
    search words) against each word's own search. `missed` counts the roles your title filters keep that the words
    find and the plain read doesn't; `read` reads those postings in full (`most` at most) and judges them by every
    filter (`passing`). `store` (or None) says which are tracked already."""
    words = list(config._board({"board": b.entry, "search_words": list(words)}, cfg.path).search_words)
    f = cfg.filters_of(b)
    plain_reads = board_reads(replace(b, search_words=()), f)
    plain = sources.fetch(b.source, b.board, get, **plain_reads, wanted=_never)
    seen = {j.key for j in plain} | set(getattr(plain, "also", ()))
    rows, missed = [], {}
    for word in words:
        listed = sources.fetch(b.source, b.board, get, search=[word], wanted=_never)
        totals = sources.search_totals(b.source, b.board, [word], get)
        matching = [j for j in listed if title_ok(j.title, f)]
        new = [j for j in matching if j.key not in seen]
        for j in new:
            missed.setdefault(j.key, (j, []))[1].append(word)
        rows.append({"word": word, "total": totals[word] if totals else None, "read": len(listed),
                     "cut": listed.cut, "matching": len(matching), "missed": len(new)})
    found = [{"key": j.key, "title": j.title, "places": j.places, "url": j.url, "words": by,
              "posted": f"{j.posted:%Y-%m-%d}" if j.posted else "",
              "tracked": bool(store and store.has(j.key)), "read": False, "hidden": None} for j, by in missed.values()]
    if read:
        jobs = [store.find(j.key)[0] if store and store.has(j.key) else j for j, _ in missed.values()]
        _read_in_full(cfg, b, found[:most], jobs[:most], get)
    return {"entry": b.entry, "name": b.label, "plain": {"terms": plain_reads["search"], "read": len(plain),
                                                          "cut": getattr(plain, "cut", False)},
            "words": rows, "missed": len(found), "untracked": sum(not x["tracked"] for x in found),
            "read": sum(x["read"] for x in found) if read else None,
            "passing": sum(x["read"] and not x["hidden"] for x in found) if read else None, "found": found}


def _read_in_full(cfg, b, rows: list[dict], jobs: list, get):
    """Read each listed posting from its link (a few at a time) and say which filter hides it, if one does."""
    def one(job):
        if not job.description:
            try:
                job = sources.posting(job.url, get)
            except sources.SourceError:
                return None
        if job is None:
            return None
        job.company, job.company_name = b.board, b.name or job.company_name
        return job, judge(cfg, job)

    # an Eightfold or Amazon board says "slow down" to several at once
    with ThreadPoolExecutor(max_workers=1 if b.source in ("eightfold", "amazon") else 4) as pool:
        for row, got in zip(rows, pool.map(one, jobs), strict=True):
            if got:
                job, hidden = got
                row.update(read=True, places=job.places, hidden=f"{hidden[0]}: {hidden[1]}" if hidden else None)


def try_cut(cfg, store, words: list[str], get=None, read: bool = False, progress=None) -> dict:
    """The same words tried on every watched board whose read is cut and that takes words (try_words), one board at a
    time: {checked, words, boards: [{entry, name, missed, untracked, read, passing, words, suggested}], without:
    [cut boards with no search to ask], errors}. `suggested` is the fewest of the words, best first, that still find
    every role the words add (with `read`, every one that passes all filters). `progress` is told each board as it
    starts: this takes a while."""
    got = survey(cfg, get)
    out = {"checked": got["checked"], "words": list(words), "boards": [], "errors": dict(got["errors"]),
           "without": [r["entry"] for r in got["boards"] if not r["takes_words"]]}
    watched = {b.entry: b for b in cfg.boards}
    asked = [r for r in got["boards"] if r["takes_words"]]
    for n, r in enumerate(asked, 1):
        if progress:
            progress(f"Trying {n} of {len(asked)}: {r['name']}")
        try:
            one = try_words(cfg, store, watched[r["entry"]], words, get, read=read)
        except sources.SourceError as e:
            out["errors"][r["entry"]] = str(e)
            continue
        wanted = {x["key"]: x["words"] for x in one["found"] if not read or (x["read"] and not x["hidden"])}
        row = {k: one[k] for k in ("entry", "name", "missed", "untracked", "read", "passing", "words")}
        out["boards"].append({**row, "suggested": fewest(words, wanted)})
    return out


def fewest(words: list[str], found: dict[str, list[str]]) -> list[str]:
    """A few of `words` that still find every role in `found` (key -> the words that found it): the word with the
    most roles first, then each that adds the most of what is left; a tie goes to the word given first."""
    left, picked = dict(found), []
    while left:
        counts = {w: sum(w in by for by in left.values()) for w in words}
        best = max(counts, key=counts.get)
        if not counts[best]:
            break
        picked.append(best)
        left = {k: by for k, by in left.items() if best not in by}
    return picked


def cut_text(got: dict) -> str:
    n = len(got["boards"])
    out = [f"Tried {', '.join(map(repr, got['words']))} on {n} cut board{'s' * (n != 1)} that "
           f"take{'s' * (n == 1)} search words. Nothing saved."]
    for r in got["boards"]:
        passing = "" if r["passing"] is None else f", {r['passing']:,} pass all your filters"
        if r["passing"] is not None and r["missed"] > r["read"]:
            passing += f" ({r['missed'] - r['read']:,} not read)"
        out.append(f"{r['name']}  ({r['entry']}): {r['missed']:,} role{'s' * (r['missed'] != 1)} your title filters "
                   f"keep that the plain read misses ({r['untracked']:,} not tracked yet){passing}")
        counts = ", ".join(f"{w['word']!r} {w['missed']:,}{' (cut)' if w['cut'] else ''}" for w in r["words"])
        out.append(f"    per word: {counts}")
        if r["suggested"]:
            words = " ".join(map(shlex.quote, r["suggested"]))
            out.append(f"    suggested: {command(r['entry'], words)}")
        else:
            out.append("    no word adds a role" + ("" if r["passing"] is None else " that passes all your filters"))
    out += [f"{entry}: it has no search to add words to" for entry in got["without"]]
    out += [f"Couldn't ask {entry}: {why}" for entry, why in got["errors"].items()]
    return "\n".join(out)


def try_text(got: dict, show: int = 20) -> str:
    cap = f"{sources.SEARCH_CAP:,}"
    plain = got["plain"]
    asked = ", ".join(map(named, plain["terms"])) if plain["terms"] else "the whole board"
    out = [f"{got['name']}  ({got['entry']})",
           f"The plain read (no search words) asks for {asked}: {plain['read']:,} roles"
           + (f", cut at {cap} a search" if plain["cut"] else ", all there are")]
    for w in got["words"]:
        listed = f"{w['total']:,} listed, " if w["total"] is not None else ""
        out.append(f"  {w['word']!r}: {listed}{w['read']:,} read{' (cut)' if w['cut'] else ''}, "
                   f"{w['matching']:,} your title filters keep, {w['missed']:,} of them missed by the plain read")
    n = got["missed"]
    out.append(f"Together: {n:,} role{'s' * (n != 1)} your title filters keep that the plain read misses "
               f"({got['untracked']:,} not tracked yet)")
    rows = got["found"]
    if got["passing"] is not None:
        passes = got["passing"]
        unread = f" ({n - got['read']:,} not read)" if n > got["read"] else ""
        out.append(f"Read in full: {passes:,} {'passes' if passes == 1 else 'pass'} all your filters{unread}")
        rows = sorted(rows, key=lambda x: (not x["read"], bool(x["hidden"])))
    for x in rows[:show]:
        why = f"  [hidden, {x['hidden']}]" if x["hidden"] else ""
        place = f"  ({'; '.join(x['places'])})" if x["places"] else ""
        out.append(f"  - {x['title']}{place}{why}\n    {x['url']}")
    if len(rows) > show:
        out.append(f"  and {len(rows) - show:,} more (--show {len(rows)} lists them all)")
    words = " ".join(shlex.quote(w["word"]) for w in got["words"])
    out.append(f"Nothing saved. To keep these words: {command(got['entry'], words)}")
    return "\n".join(out)
