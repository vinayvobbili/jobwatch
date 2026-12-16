"""Look up one company across everything tracked: whichever status its jobs are in (new, queued, applied, an
interview, rejected, skipped...) and open or closed. Today only shows new roles on watched boards, so a company
you added by hand or are already talking to isn't there; this finds it by name.

A name matches the way dupes.py compares companies (case, punctuation, suffixes such as Inc aside), and a
domain ("acme.com", "https://www.acme.com/careers") matches the company's name: "acme" finds "Acme Robotics, Inc."
as a start of its name, "robotics" as part of it. An exact name comes first, then the ones whose name starts with
it, then the rest, companies you applied to before those you only watch.
"""

from __future__ import annotations

import re
import shlex
from collections import Counter
from dataclasses import replace
from urllib.parse import quote_plus, urlparse

from . import appstatus, dupes, jobpass, origin, quiet, report, rounds, sources, suggest
from . import contacts as people
from .boardfirst import alert_link
from .config import Config, ConfigError
from .config import mark_staffing as mark_company
from .filters import (
    KINDS,
    STAFFING_GUESSED,
    STAFFING_MARKED,
    STAFFING_WHY,
    focus_hits,
    hidden_line,
    hidden_short,
    rejection,
)
from .hiddenwhy import hidden_words
from .localday import local_day, local_when
from .models import Job
from .package import Package
from .store import CLOSED_HOW, ENDED, MANUAL, STAGES, STATUSES, Store, _letters, _name_words, closed_state
from .watch import job_fits, load_contacts

MIN_KEY = 2     # a shorter search ("a") would match nearly everything
OPEN_SHOWN = 25  # open roles listed that you haven't acted on: a watched board can have hundreds
HIDDEN_PAGE = 25  # roles the filters hide that the page lists at a time, on request (a bank's board has thousands)
HIDDEN_MOST = 100  # the most one call gives, whatever it asks for

PLACES_SHOWN = 2  # a job's places on its text line before "+N"

_HOST = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:[/?#:]\S*)?", re.I)
_SECOND_LEVEL = {"co", "com", "org", "net", "gov", "ac"}  # acme.co.uk: the name is "acme", not "co"


def query_key(text: str) -> str:
    """What a search matches on: a domain gives its name ("https://www.acme.com/careers" -> "acme"), any other
    text is set aside like a company name, its initials written beside it aside (see dupes.name_key)."""
    text = text.strip()
    if " " not in text and _HOST.fullmatch(text):
        host = (urlparse(text if "//" in text else "//" + text).hostname or "").removeprefix("www.")
        labels = host.split(".")[:-1]  # without the top-level domain
        if len(labels) > 1 and labels[-1] in _SECOND_LEVEL:
            labels.pop()
        if labels:
            return dupes.company_key(labels[-1])
    return dupes.name_key(text)


def on_a_board(store: Store, name: str) -> bool:
    """Whether a job of a company this name goes by was read from a board (not added by hand)."""
    return any(source != MANUAL for source, _ in _groups(store).get(dupes.name_key(name), {}).get("boards", ()))


def _rank(query: str, spellings: set[tuple[str, ...]]) -> int | None:
    """0 for the same name, 1 for a name that starts with the search, 2 for one that holds it, else None. Each
    spelling is a name's words, compared run together; a part of a name counts only inside one word or from the start
    of one, so a short search doesn't match the end of one word run into the next. Of two spellings with the same
    letters ("Dune Pilot" and its board's "dunepilot") the one in more words says where they start.
    (search ranks a company known by its board's name only after these.)"""
    names: dict[str, tuple[str, ...]] = {}
    for words in sorted(spellings, key=len):
        names["".join(words)] = words
    if query in names:
        return 0
    if any(k.startswith(query) for k in names):
        return 1
    held = any(query in word or "".join(words[i:]).startswith(query)
               for words in names.values() for i, word in enumerate(words))
    return 2 if held else None


def _groups(store: Store) -> dict[str, dict]:
    """Every company the jobs name, by its key: name, the spellings it goes by, its boards and its jobs counted by
    status. A name with the company's initials beside it ("Initech Data Systems / IDS", from a job alert) is the same
    company as the name alone or with a "The" ("The Initech Data Systems", its board's): dupes.name_key. Grouping the
    table takes most of a second, and the page's search box asks on every keystroke, so it is kept until something is
    written (see jobpass.py)."""
    return jobpass.remembered(store, "company-groups", (), lambda: _group_companies(store))


def _group_companies(store: Store) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in store.company_counts():
        probe = Job(source=r["source"], company=r["company"], id="", title="", url="", company_name=r["name"] or "")
        key = dupes.name_key(probe.display_company)
        if not key:
            continue
        g = out.setdefault(key, {"names": Counter(), "own": set(), "board": set(), "status": Counter(), "open": 0,
                                 "boards": set()})
        g["boards"].add((r["source"], r["company"]))
        g["names"][probe.display_company] += r["n"]
        g["own"].add(tuple(dupes.company_words(dupes.without_alias(probe.display_company))))
        g["board"] |= dupes.board_words(probe.source, probe.company, probe.company_name)
        g["status"][r["status"]] += r["n"]
        g["open"] += r["n"] * (not r["closed"] and r["status"] in ("new", "shown"))
    return out


def search(store: Store, text: str, limit: int = 8) -> list[dict]:
    """The companies a name, part of one (see _rank), or a domain matches, best first: name, key, applications
    (applied or a later stage), queued, skipped, open (new roles on a board), jobs (all of them) and exact (the
    same name). Names are also compared by their letters alone, as Store.find does: "Pied Piper" finds "Pied &
    Piper", whose key reads "piedandpiper", and as the same name as it."""
    query = query_key(text)
    if len(query) < MIN_KEY:
        return []
    groups = _groups(store)
    bare = _letters(text) if query == dupes.name_key(text) else query  # a domain's name is already bare
    found = _ranked(groups, lambda key, g: _rank(query, g["own"]),
                    lambda key, g: _rank(query, g["own"] | g["board"]))
    if len(bare) >= MIN_KEY:
        loose = _ranked(groups, lambda key, g: _rank(bare, {tuple(_name_words(n)) for n in g["names"]}),
                        lambda key, g: None)
        best = {f["key"]: (r, f) for r, f in loose}
        for r, f in found:  # the better of the two ranks
            if f["key"] not in best or r < best[f["key"]][0]:
                best[f["key"]] = (r, f)
        found = list(best.values())
    found.sort(key=lambda f: (f[0], not f[1]["applications"], not f[1]["queued"], f[1]["name"].lower()))
    return [f for _, f in found[:limit]]


def _ranked(groups: dict[str, dict], by_name, by_board) -> list[tuple[int, dict]]:
    """(rank, company) for each group whose name ranks, or else whose board's name does (below those)."""
    found = []
    for key, g in groups.items():
        rank = by_name(key, g)
        if rank is None and (rank := by_board(key, g)) is not None:
            rank += 3  # only its board's name matches
        if rank is not None:
            s = g["status"]
            found.append((rank, {"name": g["names"].most_common(1)[0][0], "key": key,
                                 "applications": sum(s[x] for x in STAGES), "queued": s["queued"],
                                 "skipped": s["skipped"], "open": g["open"], "jobs": sum(s.values()),
                                 "exact": rank == 0}))
    return found


# Open applications, then queued jobs, the ones that ended, skipped ones, and last the roles not acted on.
def _order(rec: dict) -> int:
    s = rec["status"]
    return (0 if s in STAGES and s not in ENDED else 1 if s in ("queued", "snoozed") else 2 if s in ENDED
            else 3 if s == "skipped" else 4)


def _day(value: str | None) -> str | None:
    return local_day(value) or None


def located(job: Job, where: tuple[str, ...] | list[str]) -> bool:
    """Whether the job's location holds any of the texts, whole words in any case ("lakeside" finds "Lakeside, MO"
    and "NC" finds "Fairview, NC", not "Financial Center"). No text: every job."""
    if not (terms := [w.strip() for w in where if w.strip()]):
        return True
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", place, re.I) for w in terms for place in job.places)


def titled(job: Job, words: tuple[str, ...] | list[str]) -> bool:
    """Whether the job's title holds any of the texts, anywhere in it and in any case ("engineer" finds "Staff
    Engineer", "eng" finds it too). No text: every job."""
    if not (terms := [w.strip().lower() for w in words if w.strip()]):
        return True
    return any(w in job.title.lower() for w in terms)


def place_text(places: list[str] | None) -> str:
    """A job's places for one text line: the first PLACES_SHOWN, then "+N" for the rest ("" when it has none)."""
    places = places or []
    return "; ".join(places[:PLACES_SHOWN]) + (f" +{len(places) - PLACES_SHOWN}" if len(places) > PLACES_SHOWN else "")


def _job(store: Store, job: Job, rec: dict, index: dupes.Index, quiet_found: dict[str, dict] | None = None) -> dict:
    """`quiet_found`: the applications that have gone quiet or cold (watch.quiet_applications), so `due` agrees with the
    Applications tab; without it `due` only says the follow-up day has come."""
    same = index.match(job, rec)
    pkg = Package(store.packages, job.key).summary()
    state = closed_state(rec)
    return {"key": job.key, "title": job.title, "posted_as": job.posted_as or None, "url": job.url,
            "alert_url": alert_link(rec) or None, "locations": job.places, "pay": job.pay(),
            "status": rec["status"], "closed": _day(rec.get("closed")), "closed_state": state,
            "closed_how": store.closed_how(job.key) if state == "closed" else None,
            "first_seen": _day(rec.get("first_seen")), **origin.fields(job, rec),
            "posted": job.posted.date().isoformat() if job.posted else None, "applied_at": rec.get("applied_at"),
            "status_at": _day(rec.get("status_at")), "next_step": rec.get("next_step"),
            "round": rec.get("round"), "length": rounds.length_of(rec), "follow_up": rec.get("follow_up"),
            "due": report.follow_up_due(rec, (quiet_found or {}).get(job.key)), "note": rec.get("note"),
            "follow": report.follow_kind(rec),
            "via": rec.get("via"), "package": pkg, "has_package": any(pkg.values()),
            "duplicate_of": same.to_dict() if same else None}


def _listed(cfg: Config, store: Store, rows: list[tuple[Job, dict]], index: dupes.Index,
            quiet_found: dict) -> list[dict]:
    """The jobs of a company's page, one dict each (see _job), with whether the firm is a staffing one."""
    appstatus.annotate(store, rows)  # a follow-up day before a scheduled round is not due, and not listed
    return [{**_job(store, j, rec, index, quiet_found), "staffing": cfg.staffing(j), "agency": j.agency or None}
            for j, rec in rows]


def _watch(cfg: Config, store: Store, name: str, jobs: list[Job]) -> dict:
    """Whether the company's board is on the watchlist and, when it isn't, what to pass add_board."""
    on = [e for j in jobs for e in suggest.posted_on(j)]
    if any(suggest.watched(cfg.boards, name, e) for e in on or [""]):
        return {"watched": True, "entry": None, "command": None, "add_board": None, "careers": None,
                "suggested": False}
    row = next((r for r in store.unwatched(dismissed=True) if r["company"] == suggest.company_id(name)), None)
    entry = on[0] if on else (row["entry"] if row else None)
    s = suggest.Suggestion(suggest.company_id(name), name, entry or None)
    # `suggest --add` knows the companies recorded as unwatched; for any other, `find` shows what to add.
    command = suggest.Suggestion(row["company"], row["name"], row["entry"]).command if row else \
        f"jobwatch find {shlex.quote(name)}"
    return {"watched": False, "entry": entry or None, "careers": s.careers or None, "command": command,
            "add_board": {"entry": entry, "name": s.board_name} if entry else None,
            "suggested": bool(row)}


def _left_out(cfg: Config, store: Store, rows: list[tuple[Job, dict]],
              fits: dict[str, dict] | None = None) -> dict[str, tuple[str, str]]:
    """The open roles not acted on that Today's filters would hide, each key -> (its filter (filters.KINDS), why):
    what view() leaves out under display.company: matches. Not their age: an older role still open at a company you
    looked up is one to see. Nor one you wrote a note, next step or follow-up on: you're keeping an eye on it.
    `fits`: the fit scores, when the caller has them already (job_fits)."""
    fits = job_fits(cfg, store) if fits is None else fits
    return {job.key: r for job, rec in rows
            if not (rec.get("note") or rec.get("next_step") or rec.get("follow_up"))
            and (r := rejection(job, replace(cfg.filters_for(job), max_age_days=None), fits.get(job.key)))}


def _mine(store: Store, key: str) -> list[tuple[Job, dict]]:
    """Every job at the company with this key (see search), closed postings too, open applications first, then
    queued ones, the ones that ended, skipped ones, and last the roles not acted on (newest first within each).
    Only the boards the company's jobs are on are read (_groups knows them), not all 63,000 jobs."""
    mine = [(job, rec) for job, rec in store.board_rows(_groups(store).get(key, {}).get("boards", ()))
            if dupes.name_key(job.display_company) == key]
    mine.sort(key=lambda r: _order(r[1]))  # stable: newest first within each
    return mine


def view(cfg: Config, store: Store, text: str, every: bool | None = None,
         statuses: tuple[str, ...] = (), where: tuple[str, ...] = (), title: tuple[str, ...] = ()) -> dict | None:
    """Everything tracked at the company a name or domain matches best (None when none matches): each job with
    its status and dates, next step, follow-up, note, whether a package was saved, and a duplicate warning;
    people you know there; and whether its board is watched. Roles that closed without being acted on are only
    counted (closed_unacted: confirmed closed). Those found gone once and still being checked are never counted
    or listed as open either: checking_unacted counts them and may_have_closed lists the ones the filters pass (up
    to OPEN_SHOWN, newest first), each saying so, so none is hidden without a word. Open ones you haven't acted on
    that Today's filters would hide, age aside (a big board lists roles in other cities, a pharmacy chain's lists
    nurses), are only counted too: left_out, with
    left_out_by (filter -> count); `every` (by default display.company: all) lists them as well. The rest are
    listed up to OPEN_SHOWN (more_open). Other companies the name matched are in `also`. With `statuses`, every job
    at one of them is listed instead (closed postings and the ones the filters leave out too, none cut); `where`
    (see located) does the same for the jobs in those places, and `title` (see titled) for the jobs whose title
    holds one of the words, alone or together."""
    found = search(store, text, limit=6)
    if not found:
        return None
    best, key = found[0], found[0]["key"]
    index = jobpass.acted_index(store)
    mine = _mine(store, key)
    acted = [r for r in mine if _order(r[1]) < 4]
    unacted = [r for r in mine if _order(r[1]) == 4 and not r[1].get("closed")]
    # A board's roles all arrive together when it's first watched: the latest posting leads, not the order they came
    unacted.sort(key=lambda r: (r[0].posted.isoformat() if r[0].posted else "", r[1]["first_seen"]), reverse=True)
    unacted.sort(key=lambda r: -focus_hits(r[0], cfg.focus))  # stable: the work wanted most (focus) first
    checking = [r for r in mine if _order(r[1]) == 4 and closed_state(r[1]) == "checking"]
    checking.sort(key=lambda r: r[1].get("closed") or "", reverse=True)  # the latest found gone first
    every = cfg.company_view == "all" if every is None else every
    filtered = {} if every else _left_out(cfg, store, unacted + checking)
    hide = {r[0].key: filtered[r[0].key][0] for r in unacted if r[0].key in filtered}
    open_ = [r for r in unacted if r[0].key not in hide]
    listed = acted + open_
    shown = acted + open_[:OPEN_SHOWN]
    closed_unacted = len(mine) - len(acted) - len(unacted) - len(checking)
    maybe = [r for r in checking if r[0].key not in filtered]
    title = tuple(w for w in title if w.strip())
    if statuses or where or title:
        listed = shown = [r for r in mine if (not statuses or r[1]["status"] in statuses) and located(r[0], where)
                          and titled(r[0], title)]
        hide, every, closed_unacted, checking, maybe = {}, True, 0, [], []
    by = Counter(hide.values())
    jobs = [j for j, _ in mine]
    known = load_contacts(cfg)
    names = {best["name"], *(j.company for j in jobs)}
    counts = Counter(rec["status"] for _, rec in listed)
    quiet_ = quiet.find(store.applications(), cfg.quiet, known=known)
    return {"company": best["name"], "query": text.strip(), "key": key,
            "staffing": staffing_of(cfg, best["name"], jobs),
            "counts": {s: counts[s] for s in counts},
            "jobs": _listed(cfg, store, shown, index, quiet_),
            "closed_unacted": closed_unacted, "checking_unacted": len(checking), "checking_passing": len(maybe),
            "may_have_closed": _listed(cfg, store, maybe[:OPEN_SHOWN], index, quiet_),
            "more_open": len(listed) - len(shown), "statuses": list(statuses),
            "where": [w for w in where if w.strip()], "title": list(title),
            "left_out": len(hide), "left_out_by": {k: by[k] for k in KINDS if by[k]}, "every": every,
            "contacts": known.at(*names) if known else [],
            "find_referral": people.linkedin_search(best["name"]), "watch": _watch(cfg, store, best["name"], jobs),
            "careers": careers(cfg, store, best["name"], jobs), "also": [f["name"] for f in found[1:]]}


def hidden_roles(cfg: Config, store: Store, key: str, offset: int = 0, limit: int = HIDDEN_PAGE,
                 search: str = "") -> dict | None:
    """One page of the open roles at the company with this key (view's "key") that its page leaves out under
    display.company: matches, the ones view counts as left_out (the same rule, _left_out). Each says which filter hid
    it and why (hidden: kind, why, short, line: see filters.hidden_line; label, detail: see hiddenwhy), best fit first
    and then by title, the ones with no score last. `search`: words that all appear in the title. total and by
    (filter -> count) are of all that are hidden, matching of those the search finds, more of those after this page.
    At most HIDDEN_MOST in a call.
    None when no company has the key."""
    if not (group := _groups(store).get(key)):
        return None
    index = jobpass.acted_index(store)
    mine = _mine(store, key)
    unacted = [r for r in mine if _order(r[1]) == 4 and not r[1].get("closed")]
    fits = job_fits(cfg, store)
    why = _left_out(cfg, store, unacted, fits)
    hid = [r for r in unacted if r[0].key in why]

    def best(r):
        score = (fits.get(r[0].key) or {}).get("score")
        return (score is None, -(score or 0), r[0].title.lower())
    hid.sort(key=best)
    words = search.lower().split()
    found = [r for r in hid if all(w in r[0].title.lower() for w in words)]
    limit = min(max(limit, 1), HIDDEN_MOST)
    offset = max(offset, 0)
    page = found[offset:offset + limit]
    by = Counter(why[r[0].key][0] for r in hid)
    quiet_ = quiet.find(store.applications(), cfg.quiet, known=load_contacts(cfg))
    jobs = _listed(cfg, store, page, index, quiet_)
    shown = {r[0].key: r[0] for r in page}
    for job in jobs:
        kind, reason = why[job["key"]]
        job["hidden"] = {"kind": kind, "why": reason, "short": hidden_short(kind, reason),
                         "line": hidden_line(kind, reason),
                         **hidden_words(shown[job["key"]], cfg.filters_for(shown[job["key"]]), kind, reason)}
    return {"company": group["names"].most_common(1)[0][0], "key": key, "total": len(hid),
            "by": {k: by[k] for k in KINDS if by[k]}, "matching": len(found), "offset": offset, "jobs": jobs,
            "more": max(0, len(found) - offset - len(page))}


def staffing_of(cfg: Config, name: str, jobs: list[Job]) -> str | None:
    """Whether the company is a staffing firm: "marked" (you marked it), "guessed" (one of its postings looks like an
    agency's) or None (see filters.staffing_source)."""
    key = dupes.company_key(name)
    if any(dupes.company_key(n) == key for n in cfg.staffing_firms):
        return STAFFING_MARKED
    kinds = {cfg.staffing(j) for j in jobs}
    return STAFFING_MARKED if STAFFING_MARKED in kinds else STAFFING_GUESSED if STAFFING_GUESSED in kinds else None


def mark_staffing(cfg: Config, name: str, on: bool | None = True) -> dict:
    """Mark the company a staffing firm (`jobwatch company NAME --staffing`), say it isn't one (on=False: the mark
    comes off and so does jobwatch's guess), or take back either (None), in the watchlist (the file is rewritten, the
    old one kept as .bak, its comments and layout kept). {"company": the name, "staffing": on, "was": what had been
    said before (true, false or None), "changed": whether the file changed, "marked": the companies marked, "line":
    what to tell the person}."""
    name = " ".join(name.split())
    key = dupes.company_key(name)
    was = next((said for said, names in ((True, cfg.staffing_firms), (False, cfg.not_staffing_firms))
                if any(dupes.company_key(n) == key for n in names)), None)
    try:
        new, changed = mark_company(cfg.path, name, on)
    except ConfigError as e:
        raise ValueError(str(e)) from None
    bak = f"{cfg.path.name}.bak"
    if on:
        line = (f"Marked {name} as a staffing firm ({new.path}; the old file is kept as {bak}). Its jobs carry the "
                "staffing warning and a Staffing firm tag, rank after other companies' in Apply next (never left "
                "out), and its board is never watched on its own." if changed
                else f"{name} is already marked as a staffing firm.")
    elif on is False:
        did = (f"{name} is no longer marked as a staffing firm, and jobwatch won't guess it is one" if was
               else f"jobwatch won't guess {name} is a staffing firm")
        line = (f"{did} ({new.path}; the old file is kept as {bak})." if changed
                else f"{name} is already marked as not a staffing firm.")
    else:
        line = (f"Took back what you said about {name} ({new.path}; the old file is kept as {bak}): only jobwatch's "
                "guess from a posting's wording is left." if changed else f"You hadn't said anything about {name}.")
    return {"company": name, "staffing": on, "was": was, "changed": changed, "marked": list(new.staffing_firms),
            "line": line}


def careers(cfg: Config, store: Store, name: str, jobs: list[Job]) -> dict:
    """Where a company's careers link goes: {"url", "kind"}. The first that holds: "board" (the job board jobwatch
    fetches its jobs from), "jobs" (the origin of its jobs' own links, not one posting), "site" (the careers site the
    watchlist gives its board, else the website its logo was found at) or "search" (a web search for its careers
    page, the last resort). Nothing personal is in any of them: the company's name only. The Company tab shows it
    as "Careers ↗" next to the company's name."""
    for job in jobs:  # a board that lists many companies (HN, a fund's portfolio) is not this company's
        if job.source in sources.SOURCES and not sources.SOURCES[job.source].many_companies:
            try:
                return {"url": sources.careers_url(job.source, job.company), "kind": "board"}
            except (KeyError, ValueError, IndexError):
                continue
    from . import logos  # logos reads company's helpers
    # the company's own site among its jobs' links (careers.acme.com for Acme), never an aggregator's (linkedin.com)
    own = [site for site, guess in logos.sites(jobs) if not guess]
    parsed = [urlparse(j.url) for j in jobs]
    origins = Counter(f"{p.scheme}://{p.netloc}/" for p in parsed
                      if p.scheme in ("http", "https") and own and logos.site_of(p.hostname or "") == own[0])
    if origins:
        return {"url": origins.most_common(1)[0][0], "kind": "jobs"}
    on = {(j.source, j.company) for j in jobs}
    given = next((b.careers for b in cfg.boards if (b.source, b.board) in on and b.careers), "")
    if given:
        return {"url": given, "kind": "site"}
    logo = store.logo(logos.key(name))
    if logo and logo[0]:
        return {"url": f"https://{logo[0]}/", "kind": "site"}
    return {"url": "https://www.google.com/search?q=" + quote_plus(f"{name} careers"), "kind": "search"}


NOTE_SHOWN = 200  # characters of a note the text view prints


def note_preview(note: str, most: int = NOTE_SHOWN) -> tuple[str, bool]:
    """(the note for a terminal, whether some was left out): the latest dated entry (notes grow a dated line at a
    time), cut to `most` characters with an ellipsis."""
    note = " ".join(note.split())
    latest = re.split(r"\s(?=\d{4}-\d{2}-\d{2}\b)", note)[-1]
    if len(latest) > most:
        latest = latest[:most - 1].rstrip() + "…"
    return latest, latest != note


def _line(j: dict) -> list[str]:
    """One job: its status and dates, then what's next, the note and any warning."""
    facts = [j["status"]]
    if j["applied_at"]:
        facts.append(f"applied {j['applied_at']}")
    elif j["posted"]:
        facts.append(f"posted {j['posted']}")
    elif j["status_at"] and j["status"] not in ("new", "shown"):
        facts.append(f"since {j['status_at']}")
    if j["closed"]:
        how = CLOSED_HOW.get(j.get("closed_how") or "")
        facts.append((f"posting closed {j['closed']}" + (f" ({how})" if how else "")) if j["closed_state"] == "closed"
                     else f"posting may have closed {j['closed']} (checking)")
    if j["has_package"]:
        facts.append("package saved")
    if place := place_text(j.get("locations")):
        facts.append(place)
    if j.get("posted_as"):
        facts.insert(1, f"posted as {j['posted_as']}")
    out = [f"  {j['company'] + ': ' if j.get('company') else ''}{j['title']}", f"    {' · '.join(facts)}"]
    if j.get("sources"):
        when = local_when(j.get("ingested"))
        out.append(f"    From: {', '.join(s['label'] for s in j['sources'])}" + (f" · ingested {when}" if when else ""))
    follow = (f"follow up {j['follow_up']}" + (" (after the round)" if j.get("follow") == report.AFTER_ROUND else "")
              if j["follow_up"] and j.get("follow") != report.HIDDEN else "")  # none before a scheduled round
    if step := " · ".join(x for x in (j["next_step"], follow) if x):
        out.append(("    Due: " if j["due"] else "    Next: ") + step)
    if j["note"]:
        shown, cut = note_preview(j["note"])
        out.append(f"    Note: {shown}" + (f" (all of it: `jobwatch show {j['key']}`)" if cut else ""))
    if j["duplicate_of"]:
        out.append(f"    Check: {j['duplicate_of']['text']}")
    return [*out, f"    `{j['key']}`"]


def mentions(store: Store, text: str, quiet_found: dict[str, dict] | None = None) -> list[dict]:
    """Every tracked job, whatever its status, open or closed, whose note, next step, via, title, company, key or
    link contains the text (see Store.search): each as view() lists a job, plus its company. `quiet_found`: see
    _job."""
    index, out = dupes.Index(store), []
    for job, rec in store.search(text):
        j = {**_job(store, job, rec, index, quiet_found), "company": job.display_company}
        # the text view shows a note's latest dated entry: show the one that matched instead (json has it all)
        entries = re.split(r"\s(?=\d{4}-\d{2}-\d{2}\b)", " ".join((j["note"] or "").split()))
        j["note_match"] = next((e for e in entries if text.strip().lower() in e.lower()), None)
        out.append(j)
    return out


def mentions_text(found: list[dict], query: str) -> str:
    """`jobwatch search`: the jobs to read."""
    if not found:
        return f"No tracked job has {query!r} in its note, next step, source, title, company, key or link."
    out = [f"{len(found)} job{'s' * (len(found) != 1)} mention{'s' * (len(found) == 1)} {query!r}:", ""]
    for j in found:
        out += _line({**j, "note": j["note_match"] or j["note"]})
    return "\n".join(out)


SNIPPET = 90  # characters of posting text kept on each side of a match


def term_pattern(term: str) -> re.Pattern:
    """A term as a whole word or phrase, never inside another word ("ITAR" is not in "military"). A term written
    in capitals (an acronym: ITAR, EAR) also matches in that case only, so "ear" in running text is not "EAR"; any
    other term matches in any case, and its plural too ("U.S. Person" finds "U.S. Persons"). Spaces match any run
    of whitespace; the rest is taken literally."""
    words = r"\s+".join(re.escape(w) for w in term.split())
    if term.isupper():
        return re.compile(rf"(?<!\w){words}(?!\w)")
    return re.compile(rf"(?<!\w){words}(?:s)?(?!\w)", re.I)


def posting_hits(store: Store, name: str, terms: list[str], include_closed: bool = False,
                 only_open: bool = False, live=None,
                 quiet_found: dict[str, dict] | None = None) -> dict | None:
    """The jobs of the company a name matches best (None when none matches) whose posting text holds any of the
    terms as whole words (see term_pattern), each as view() lists a job, plus `matches`: every term found with a
    bit of the text around its first occurrence. Reads the text jobwatch kept, which a live page can differ from;
    `slim` jobs lost theirs (see prune.py) and are counted as `no_text`. A posting whose closing a second look
    confirmed is left out unless include_closed; only_open leaves out every posting with a closed mark, one look
    or two; `scanned` counts the jobs read. With `live` (a function job -> the text of its page now, "" when it
    can't be read; see live_text) each job is read from its page instead of the kept text, falling back to the kept
    text when the page won't read (counted as `unreadable`); `in_saved` names the terms the kept text has, to show
    what a live page added; `quiet_found`: see _job. Nothing is saved."""
    if not (terms := [t.strip() for t in terms if t.strip()]):
        raise ValueError("give at least one term to look for")
    if not (found := search(store, name, limit=1)):
        return None
    patterns = {t: term_pattern(t) for t in terms}
    index, out, scanned, no_text, unreadable = jobpass.acted_index(store), [], 0, 0, []
    for job, rec in _mine(store, found[0]["key"]):
        state = closed_state(rec)
        if (state == "closed" and not include_closed) or (state and only_open):
            continue
        scanned += 1
        saved = _found(patterns, job.description)
        no_text += not job.description.strip()
        read, matches = "saved", saved
        if live:
            if page := live(job):
                read, matches = "live", _found(patterns, page)
            else:
                read = "saved (live page unreadable)"
                unreadable.append(job.key)
        if matches:
            out.append({**_job(store, job, rec, index, quiet_found), "company": job.display_company, "id": job.id,
                        "matches": matches, "read": read, "in_saved": [m["term"] for m in saved]})
    return {"company": found[0]["name"], "terms": terms, "scanned": scanned, "no_text": no_text,
            "unreadable": unreadable, "live": bool(live), "jobs": out}  # unreadable: the keys


def _found(patterns: dict[str, re.Pattern], text: str) -> list[dict]:
    """Each term that is in the text, with a bit of the text around its first occurrence."""
    body, found = " ".join(text.split()), []
    for term, pattern in patterns.items():
        if m := pattern.search(body):
            found.append({"term": term, "snippet": body[max(0, m.start() - SNIPPET):m.end() + SNIPPET]})
    return found


def live_text(job: Job, get=None) -> str:
    """The posting's text as its own page gives it now, or "" when that can't be read (the board no longer lists
    it, the link is no board's, a network error). Nothing is saved."""
    try:
        posting = sources.posting(job.posting_url or job.url, get) if job.url else None
    except sources.SourceError:
        return ""
    return posting.description if posting else ""


def posting_hits_text(v: dict | None, name: str) -> str:
    """`jobwatch grep`: the jobs to read."""
    if not v:
        return f"No tracked job is at a company matching {name!r}."
    n, terms = len(v["jobs"]), ", ".join(v["terms"])
    out = [f"# {v['company']}", f"{n} of {v['scanned']} job{'s' * (v['scanned'] != 1)} read name {terms}"
           + (f" ({v['no_text']} had no posting text kept)." if v["no_text"] and not v["live"] else "."), ""]
    if n := len(v["unreadable"]):
        out[1] += f" {n} live page{'s' * (n != 1)} couldn't be read (--format json lists them)."
    for j in v["jobs"]:
        out += _line(j)
        out += [f"    Read: {j['read']}; the kept text has: {', '.join(j['in_saved']) or 'none of them'}"]
        out += [f"    Found {m['term']!r}: ...{m['snippet']}..." for m in j["matches"]]
    return "\n".join(out)


def text(v: dict | None, query: str = "") -> str:
    """`jobwatch company`: the view to read."""
    if not v:
        return f"No tracked job is at a company matching {query!r}: nothing new, queued, applied to or skipped."
    n = sum(v["counts"].values())
    if (v.get("statuses") or v.get("where") or v.get("title")) and not n:
        kind = f"{' or '.join(v['statuses'])} job" if v.get("statuses") else "job"
        return (f"No {kind} at {v['company']}" + (f" in {' or '.join(v['where'])}" if v.get("where") else "")
                + (f" titled {' or '.join(repr(t) for t in v['title'])}" if v.get("title") else "") + ".")
    by = ", ".join(f"{c} {s}" for s, c in sorted(v["counts"].items(), key=lambda x: _order({"status": x[0]})))
    out = [f"# {v['company']}", f"{n} job{'s' * (n != 1)}: {by}."]
    if v.get("staffing"):
        out.append(f"Staffing firm: {STAFFING_WHY[v['staffing']]}")
    out.append("")
    for j in v["jobs"]:
        out += _line(j)
    if v["more_open"]:
        out.append(f"  and {v['more_open']} more open roles you haven't acted on: `jobwatch list --status new`")
    if v["left_out"]:
        why = ", ".join(f"{k} {n}" for k, n in v["left_out_by"].items())
        out.append(f"  {v['left_out']} open role{'s' * (v['left_out'] != 1)} your filters leave out ({why}) not "
                   "listed: --all lists them")
    if v["closed_unacted"]:
        out.append(f"  {v['closed_unacted']} closed posting{'s' * (v['closed_unacted'] != 1)} you never acted on "
                   "not listed")
    if n := v.get("checking_unacted"):
        maybe = v.get("may_have_closed") or []
        out.append(f"  {n} posting{'s' * (n != 1)} you never acted on may have closed (gone from the board once, "
                   "checking): not counted as open" + (
                       f"; {v['checking_passing']} your filters pass" + (f", the newest {len(maybe)}" if
                                                                        v["checking_passing"] > len(maybe) else "")
                       + ":" if maybe else ""))
        for j in maybe:
            out += ["  " + line for line in _line(j)]
    if v["contacts"]:
        out += ["", *report.know_lines(v["contacts"], most=10)]
    else:
        out += ["", f"Find someone who could refer you: {v['find_referral']}"]
    w = v["watch"]
    if not w["watched"]:
        out.append(f"Not watched: its board isn't on your watchlist, so new roles there aren't checked. "
                   f"Run `{w['command']}`"
                   + (f" (add_board {w['add_board']['entry']})" if w["add_board"] else "") + ".")
    if v["also"]:
        out.append("Also matches: " + ", ".join(v["also"]) + " (give a longer name to see one)")
    return "\n".join(out)


def _brief(job: Job, rec: dict) -> dict:
    return {"key": job.key, "title": job.title, "status": rec["status"]}


def mark_all(store: Store, name: str, status: str, only: tuple[str, ...] = (), include_active: bool = False,
             dry_run: bool = False, note: str | None = None, add_note: str | None = None, on: str | None = None,
             next_step: str | None = None, follow_up: str | None = None, round: str | None = None,
             length: str | None = None) -> dict:
    """Give every job at the company the name matches the status (`jobwatch mark STATUS --company NAME`): only
    those now in a status of `only` when given. A job you applied to (applied or any later stage) is left alone
    unless include_active: a status like skipped would drop its applied day. A job already in the status isn't
    touched. dry_run changes nothing. Returns company, status, dry_run, changed (key, title, was: its status
    before), left_alone (the jobs held back: key, title, status) and already (key, title). The name must match one
    company: the exact name, or no other."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    if note is not None and not note.strip():
        raise ValueError("--note is empty and would erase the note; leave it out to keep the note")
    found = search(store, name, limit=6)
    if not found:
        raise ValueError(f"no tracked job is at a company matching {name!r}")
    if len(found) > 1 and not (found[0]["exact"] and not found[1]["exact"]):
        raise ValueError(f"{name!r} matches several companies ({', '.join(f['name'] for f in found)}): give the "
                         "full name of one")
    if not include_active and (held := [s for s in only if s in STAGES]):
        raise ValueError(f"{', '.join(held)}: jobs you applied to are only changed with --include-active")
    rows = [r for r in _mine(store, found[0]["key"]) if not only or r[1]["status"] in only]
    left = [] if include_active else [r for r in rows if r[1]["status"] in STAGES]
    rest = [r for r in rows if r not in left]
    same = [r for r in rest if r[1]["status"] == status]
    change = [r for r in rest if r not in same]
    keys = [j.key for j, _ in change]
    if keys and not dry_run:
        store.set_status(keys, status, note, on=on)
        for k in keys:
            store.track(k, next_step=next_step, follow_up=follow_up, round=round, length=length)
            if add_note:
                store.add_note(k, add_note, source="you")
    return {"company": found[0]["name"], "status": status, "dry_run": dry_run,
            "changed": [{"key": j.key, "title": j.title, "was": rec["status"]} for j, rec in change],
            "left_alone": [_brief(j, rec) for j, rec in left],
            "already": [{"key": j.key, "title": j.title} for j, _ in same]}


def mark_all_text(r: dict) -> str:
    """`jobwatch mark --company`: a line per job changed (`key: status`, as `mark` prints one), then what was held
    back and why."""
    out = [f"would mark {c['key']}: {r['status']} (was {c['was']})" if r["dry_run"] else f"{c['key']}: {r['status']}"
           for c in r["changed"]]
    if r["left_alone"]:
        out.append("Left alone, applied to (--include-active changes them): " + ", ".join(
            f"{j['key']} ({j['status']})" for j in r["left_alone"]))
    if r["already"]:
        out.append(f"Already {r['status']}: {len(r['already'])}.")
    if not r["changed"] and not r["left_alone"] and not r["already"]:
        out.append(f"No job at {r['company']} to mark.")
    return "\n".join(out)
