"""A board's search words (search_words on its watchlist entry), for a board with more roles than one read returns:
a check asks the board's own search for each of them, besides what the filters ask for (filters.board_reads). Here:
what a check says of a read that was cut, which watched boards' reads are cut (`jobwatch search-words --cut`) and
what words would add (`jobwatch search-words BOARD WORD... --dry-run`). Nothing here saves a job. Every read is held
to a time limit a board (sources.Meter), and says how far it is as it goes."""

from __future__ import annotations

import shlex
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from . import config, sources
from .filters import board_reads, rejection, title_ok
from .text import local_salary

# The sources whose lists say how many roles a search found, so a cut is seen in one request a term; the others that
# can be cut are listed through, the way a check lists them.
COUNTED = ("workday", "eightfold", "oracle", "taleo", "amazon", "jibe")
LISTED = ("smartrecruiters", "icims")
READ_MOST = 300  # postings a dry run reads in full at most (--read)
BOARD_LIMIT = 600  # seconds a dry run, or the look for cut boards, spends on one board at most
CHECK_LIMIT = 1200  # seconds a check gives a board with search words: each word adds up to 1,000 results to page


def command(entry: str, rest: str = "WORD --dry-run") -> str:
    return f"jobwatch search-words {shlex.quote(entry)} {rest}"


def named(term: str) -> str:
    return repr(term) if term else "the whole board"


def span(seconds: float) -> str:
    """ "42 s", "3 min 20 s"."""
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"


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
    if not getattr(listed, "cut", False) or listed.quiet:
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


def survey(cfg, get=None, workers: int = 4, limit: float = BOARD_LIMIT, progress=None) -> dict:
    """Which watched boards have more roles than a check reads: {checked, boards: [{entry, name, terms, totals, cut,
    search_words, takes_words}], errors: {entry: why}}. A board that says how many it lists is asked one request a
    search term; SmartRecruiters and iCIMS are listed through, as a check lists them, for `limit` seconds at most.
    `progress` is told each board as it answers. Read-only."""
    asked = [b for b in cfg.boards if b.source in COUNTED + LISTED]
    answered, lock = [0], threading.Lock()

    def one(b):
        started = time.monotonic()
        got = ask(b)
        if progress:
            with lock:
                answered[0] += 1
                failed = f": couldn't ask ({got[2]})" if got[2] else ""
                progress(f"Asked {answered[0]} of {len(asked)} how much they list: {b.label} "
                         f"({span(time.monotonic() - started)}){failed}")
        return got

    def ask(b):
        reads = board_reads(b, cfg.filters_of(b))
        terms = list(reads["search"]) or [""]
        meter = sources.metered(b.source, get, limit)
        try:
            if b.source in COUNTED:
                totals = sources.search_totals(b.source, b.board, terms, meter)
                cut = [t for t, n in totals.items() if n > sources.SEARCH_CAP]
            else:
                listed = sources.fetch(b.source, b.board, meter, **reads, wanted=_never)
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


def _timed(meter, read) -> tuple[sources.Listed, str, float, int]:
    """What read() listed, why it stopped partway ("" when it didn't), the seconds it took and the requests it made."""
    started, before = time.monotonic(), meter.requests
    try:
        listed, why = read(), ""
    except sources.Partial as e:
        listed, why = sources.Listed(e.jobs), str(e)
    return listed, why, time.monotonic() - started, meter.requests - before


def _untried(word: str) -> dict:
    return {"word": word, "tried": False, "total": None, "read": 0, "cut": False, "partial": "", "matching": 0,
            "missed": 0, "seconds": 0.0, "requests": 0, "error": ""}


def _try_word(b, f, row: dict, meter, wanted, seen: set, missed: dict, say):
    """Search the board for one word: fill its row, and add to `missed` the roles the plain read (`seen`) lacks."""
    word = row["word"]
    say(f"searching for {word!r}...")
    try:
        listed, why, took, asked = _timed(
            meter, lambda: sources.fetch(b.source, b.board, meter, search=[word], wanted=wanted))
    except sources.SourceError as e:
        row["error"] = str(e)
        say(f"{word!r}: couldn't search: {e}")
        return
    try:
        totals = sources.search_totals(b.source, b.board, [word], meter)
    except sources.SourceError:
        totals = None  # how many it lists is a nicety: the roles read are what count
    matching = [j for j in listed if title_ok(j.title, f)]
    new = [j for j in matching if j.key not in seen]
    for j in new:
        missed.setdefault(j.key, (j, []))[1].append(word)
    row.update(tried=True, total=totals[word] if totals else None, read=len(listed), cut=listed.cut, partial=why,
               matching=len(matching), missed=len(new), seconds=took, requests=asked)
    say(f"{word!r}: {len(listed):,} read, {len(new):,} the plain read misses, {span(took)} ({asked:,} requests)"
        + (f"; partly read: {why}" if why else ""))


def try_words(cfg, store, b, words: list[str], get=None, read: bool = False, most: int = READ_MOST,
              limit: float = BOARD_LIMIT, progress=None, gap: float = 0) -> dict:
    """What search `words` would add to a board's read, saving nothing: the plain read (what a check asks for with no
    search words) against each word's own search. `missed` counts the roles your title filters keep that the words
    find and the plain read doesn't; `read` reads those postings in full (`most` at most) and judges them by every
    filter (`passing`). `store` (or None) says which are tracked already.

    The board is given `limit` seconds in all, and no more requests once it keeps saying slow down: what was found by
    then is returned, `stopped` saying why. An interrupt (Ctrl-C) returns what was found too (`interrupted`). Words
    aren't tried against a plain read that didn't finish: every role it hadn't reached would count as missed.
    `gap` spaces the requests that many seconds apart, for a board that says slow down. `progress` is told each
    step."""
    say = progress or (lambda line: None)
    words = list(config._board({"board": b.entry, "search_words": list(words)}, cfg.path).search_words)
    f = cfg.filters_of(b)
    plain_reads = board_reads(replace(b, search_words=()), f)
    meter = sources.metered(b.source, get, limit, gap)
    # Amazon's results carry each role's text: kept for the titles that pass, so reading them in full asks nothing more
    wanted = (lambda title: title_ok(title, f)) if b.source == "amazon" else _never
    plain = {"terms": plain_reads["search"], "read": 0, "cut": False, "partial": "", "seconds": 0.0, "requests": 0}
    rows, missed, interrupted, done = [_untried(w) for w in words], {}, False, False
    began = time.monotonic()
    try:
        say("plain read (no search words)...")
        listed, why, took, asked = _timed(
            meter, lambda: sources.fetch(b.source, b.board, meter, **plain_reads, wanted=wanted))
        plain.update(read=len(listed), cut=listed.cut and not why, partial=why, seconds=took, requests=asked)
        done = True
        say(f"plain read: {len(listed):,} roles, {span(took)} ({asked:,} requests)"
            + (f"; partly read: {why}" if why else ""))
        seen = {j.key for j in listed} | set(getattr(listed, "also", ()))
        for row in rows:
            if why or meter.spent:
                break
            _try_word(b, f, row, meter, wanted, seen, missed, say)
    except KeyboardInterrupt:
        interrupted = True
        meter.stop("you interrupted it")
        if not done:  # its pages go with the interrupt, but not the time and requests they took
            plain.update(partial="you interrupted it", seconds=time.monotonic() - began, requests=meter.requests)
    found =[{"key": j.key, "title": j.title, "places": j.places, "url": j.url, "words": by,
              "posted": f"{j.posted:%Y-%m-%d}" if j.posted else "",
              "tracked": bool(store and store.has(j.key)), "read": False, "hidden": None} for j, by in missed.values()]
    read_seconds = 0.0
    if read and found and not interrupted:
        jobs = [store.find(j.key)[0] if store and store.has(j.key) else j for j, _ in missed.values()]
        started = time.monotonic()
        try:
            _read_in_full(cfg, b, found[:most], jobs[:most], meter, say)
        except KeyboardInterrupt:
            interrupted = True
            meter.stop("you interrupted it")
        read_seconds = time.monotonic() - started
    return {"entry": b.entry, "name": b.label, "plain": plain, "words": rows, "missed": len(found),
            "untracked": sum(not x["tracked"] for x in found),
            "read": sum(x["read"] for x in found) if read else None,
            "passing": sum(x["read"] and not x["hidden"] for x in found) if read else None,
            "added_seconds": sum(w["seconds"] for w in rows), "added_requests": sum(w["requests"] for w in rows),
            "read_seconds": read_seconds, "requests": meter.requests, "stopped": meter.spent,
            "interrupted": interrupted, "found": found}


def _read_in_full(cfg, b, rows: list[dict], jobs: list, get, say):
    """Read each listed posting from its link (a few at a time) and say which filter hides it, if one does. Each row
    is filled as its posting comes, so an interrupt keeps what was read."""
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

    read = 0
    # an Eightfold or Amazon board says "slow down" to several at once
    with ThreadPoolExecutor(max_workers=1 if b.source in sources.PACE else 4) as pool:
        for n, (row, got) in enumerate(zip(rows, pool.map(one, jobs), strict=True), 1):
            if got:
                job, hidden = got
                read += 1
                row.update(read=True, places=job.places, hidden=f"{hidden[0]}: {hidden[1]}" if hidden else None)
            if n % 25 == 0 or n == len(rows):
                say(f"reading in full: {n:,} of {len(rows):,} postings tried, {read:,} read")


def try_cut(cfg, store, words: list[str], get=None, read: bool = False, progress=None, show=None,
            limit: float = BOARD_LIMIT, gap: float = 0) -> dict:
    """The same words tried on every watched board whose read is cut and that takes words (try_words), one board at a
    time, each for `limit` seconds at most: {checked, words, boards: [{entry, name, plain, missed, untracked, read,
    passing, words, added_seconds, added_requests, read_seconds, stopped, suggested}], without: [cut boards with no
    search to ask], errors, interrupted, not_tried}. `suggested` is the fewest of the words, best first, that still
    find every role the words add (with `read`, every one that passes all filters). `progress` is told each step;
    `show` is given the report's text a piece at a time, each board's as soon as it is done, so a run that is stopped
    has said what it found."""
    say = progress or (lambda line: None)
    got = survey(cfg, get, limit=limit, progress=progress)
    out = {"checked": got["checked"], "words": list(words), "boards": [], "errors": dict(got["errors"]),
           "without": [r["entry"] for r in got["boards"] if not r["takes_words"]], "interrupted": False,
           "not_tried": []}
    watched = {b.entry: b for b in cfg.boards}
    asked = [r for r in got["boards"] if r["takes_words"]]
    if show:
        show(_cut_head("Trying", words, len(asked)))
    for n, r in enumerate(asked, 1):
        say(f"Trying {n} of {len(asked)}: {r['name']}")
        try:
            one = try_words(cfg, store, watched[r["entry"]], words, get, read=read, limit=limit, gap=gap,
                            progress=lambda line, name=r["name"]: say(f"  {name}: {line}"))
        except sources.SourceError as e:
            out["errors"][r["entry"]] = str(e)
            say(f"  {r['name']}: couldn't ask: {e}")
            continue
        wanted = {x["key"]: x["words"] for x in one["found"] if not read or (x["read"] and not x["hidden"])}
        row = {k: one[k] for k in ("entry", "name", "plain", "missed", "untracked", "read", "passing", "words",
                                   "added_seconds", "added_requests", "read_seconds", "stopped")}
        out["boards"].append({**row, "suggested": fewest(words, wanted)})
        if show:
            show("\n".join(_board_lines(out["boards"][-1])))
        if one["interrupted"]:
            out["interrupted"], out["not_tried"] = True, [x["entry"] for x in asked[n:]]
            break
    if show:
        show("\n".join(_cut_tail(out)))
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


def _cut_head(verb: str, words: list[str], boards: int) -> str:
    return (f"{verb} {', '.join(map(repr, words))} on {boards} cut board{'s' * (boards != 1)} that "
            f"take{'s' * (boards == 1)} search words. Nothing saved.")


def _times(r: dict) -> str:
    reading = f"; reading in full took {span(r['read_seconds'])}" if r["passing"] is not None else ""
    return (f"time: plain read {span(r['plain']['seconds'])}; the words add {span(r['added_seconds'])} and "
            f"{r['added_requests']:,} requests to a check's reading of the list{reading}")


def _word_note(w: dict) -> str:
    return " (not tried)" if not w["tried"] else " (partly read)" if w["partial"] else " (cut)" if w["cut"] else ""


def _board_lines(r: dict) -> list[str]:
    if why := r["plain"]["partial"]:
        return [f"{r['name']}  ({r['entry']}): not compared, the plain read didn't finish: {why}"]
    passing = "" if r["passing"] is None else f", {r['passing']:,} pass all your filters"
    if r["passing"] is not None and r["missed"] > r["read"]:
        passing += f" ({r['missed'] - r['read']:,} not read)"
    out = [f"{r['name']}  ({r['entry']}): {r['missed']:,} role{'s' * (r['missed'] != 1)} your title filters "
           f"keep that the plain read misses ({r['untracked']:,} not tracked yet){passing}"]
    counts = ", ".join(f"{w['word']!r} {w['missed']:,}{_word_note(w)}" for w in r["words"])
    out.append(f"    per word: {counts}")
    out.append(f"    {_times(r)}")
    if r["stopped"]:
        out.append(f"    stopped early ({r['stopped']}): there may be more than counted here")
    if r["suggested"]:
        words = " ".join(map(shlex.quote, r["suggested"]))
        out.append(f"    suggested: {command(r['entry'], words)}")
    else:
        out.append("    no word adds a role" + ("" if r["passing"] is None else " that passes all your filters"))
    return out


def _cut_tail(got: dict) -> list[str]:
    out = [f"{entry}: it has no search to add words to" for entry in got["without"]]
    out += [f"Couldn't ask {entry}: {why}" for entry, why in got["errors"].items()]
    if got["interrupted"]:
        out.append(f"Interrupted. Not tried: {', '.join(got['not_tried']) or 'no other board'}")
    if boards := got["boards"]:
        out.append(f"All told: {sum(r['missed'] for r in boards):,} roles the plain reads miss "
                   f"({sum(r['untracked'] for r in boards):,} not tracked yet); the words add "
                   f"{span(sum(r['added_seconds'] for r in boards))} of list reading and "
                   f"{sum(r['added_requests'] for r in boards):,} requests, added up over these boards (a check reads "
                   "several boards at once)")
    return out


def cut_text(got: dict) -> str:
    out = [_cut_head("Tried", got["words"], len(got["boards"]))]
    for r in got["boards"]:
        out += _board_lines(r)
    return "\n".join(out + _cut_tail(got))


def try_text(got: dict, show: int = 20) -> str:
    cap = f"{sources.SEARCH_CAP:,}"
    plain = got["plain"]
    asked = ", ".join(map(named, plain["terms"])) if plain["terms"] else "the whole board"
    how = (f", and didn't finish: {plain['partial']}" if plain["partial"]
           else f", cut at {cap} a search" if plain["cut"] else ", all there are")
    out = [f"{got['name']}  ({got['entry']})",
           f"The plain read (no search words) asks for {asked}: {plain['read']:,} roles{how}"]
    for w in got["words"]:
        if not w["tried"]:
            out.append(f"  {w['word']!r}: not tried" + (f": {w['error']}" if w["error"] else ""))
            continue
        listed = f"{w['total']:,} listed, " if w["total"] is not None else ""
        out.append(f"  {w['word']!r}: {listed}{w['read']:,} read{_word_note(w)}, "
                   f"{w['matching']:,} your title filters keep, {w['missed']:,} of them missed by the plain read, "
                   f"{span(w['seconds'])}")
    n = got["missed"]
    out.append(f"Together: {n:,} role{'s' * (n != 1)} your title filters keep that the plain read misses "
               f"({got['untracked']:,} not tracked yet)")
    out.append("T" + _times(got)[1:])
    if got["stopped"]:
        out.append(f"Stopped early ({got['stopped']}): there may be more than counted here")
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
