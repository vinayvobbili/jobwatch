"""One entry for one opening. A job tracked from a job alert's or list's own words (no posting found for it then) and
the same posting read later from the company's watched board would stay two entries; this makes them one, on the
board's key (its next reads keep that one), with your status, notes, rounds, scores, package and letters, and both
sources.
The old key still finds it.

A VC fund's portfolio board lists a copy of a company's posting too: one whose link names the posting's id (or is
the posting's link) is folded into it the same way. And an application, one you added by hand too, takes in the
board posting that shares its posting or requisition id, so an opening you applied to never comes back as a new card.

Only on strong evidence: the same posting link, posting id in the link or LinkedIn job id (under the same title, for
an alert's entry), the posting's requisition id, or, for an alert's entry, the only open posting on the company's
board with the same title word for word, in the same city (or neither naming one), not requisitioned differently nor
posted long after the alert named it. Never when you've applied on both entries (or acted on both, for an alert's or
portfolio's entry), or when two alert entries match one posting. A job you added by hand and haven't applied to is
left as it is."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import alerts, dupes, linkedin, origin, sources
from .config import Config
from .models import Job
from .package import Package
from .store import ENDED, MANUAL, STAGES, Store
from .text import cities

# A title's words that only say where the job is done: "(Remote)", "- Hybrid" at the end, "REMOTE - " before it.
_WORKPLACE = re.compile(r"[(\[]\s*(?:fully\s+)?(?:remote|hybrid|on-?site)\s*[)\]]"
                        r"|\s+[-|,]\s*(?:fully\s+)?(?:remote|hybrid|on-?site)\s*$"
                        r"|^\s*(?:fully\s+)?(?:remote|hybrid|on-?site)\s*(?:\s-|:|\|)\s+")
_SPELLED = {"sr": "senior", "snr": "senior", "jr": "junior"}
REPOSTED_AFTER = timedelta(days=7)  # a posting dated this long after the alert named the job may be a new opening


@dataclass
class Match:
    old: Job                    # the entry from the alert or list
    new: Job                    # the company board's posting
    why: str
    yours: bool = False         # your tracking is on the old entry: it's the one carried over


@dataclass
class Plan:
    matches: list[Match] = field(default_factory=list)
    apart: list[tuple[Job, str]] = field(default_factory=list)  # a likely pair left as two, and why


def _title(title: str) -> tuple[str, ...]:
    """A title word for word, bracketed words included; only where it's worked is set aside."""
    t = _WORKPLACE.sub(" ", title.lower()).replace("&", " and ")
    return tuple(_SPELLED.get(w, w) for w in re.findall(r"[a-z0-9+#]+", t))


def _specific(words: tuple[str, ...]) -> bool:
    """Enough of a title to say two listings are one opening: "Engineer" alone is anybody's."""
    return len(dupes.title_key(" ".join(words))[0].split()) >= 2


def _same_place(a: Job, b: Job) -> bool:
    mine, theirs = cities(a.locations), cities(b.locations)
    if mine or theirs:
        return bool(mine & theirs)
    return linkedin.places_agree(a.locations, b.locations)


def _links(*urls: str | None) -> tuple[set[str], set[str]]:
    """(the links, the LinkedIn job ids) among a job's addresses."""
    urls = [u for u in urls if u]
    return {alerts.clean_link(u) for u in urls}, {i for u in urls if (i := linkedin.job_id(u))}


def _listing(store: Store, board: tuple[str, str], listed: dict) -> list[tuple[str, tuple[str, ...], set, set]]:
    """(key, title words, links, LinkedIn ids) of a board's open postings, worked out once a plan: a board can hold
    thousands, and every entry from that company is held against them."""
    if board not in listed:
        listed[board] = [(key, _title(title or ""), *_links(url, second))
                         for key, title, url, second in store.open_links(*board)]
    return listed[board]


def _same_title(job: Job, other: Job) -> bool:
    return any(_title(t) == _title(other.listed_title) for t in job.titles)


def _retitled(other: Job) -> str:
    """Why a link or requisition id alone isn't taken: it may have been matched to the entry by a title only
    like its own, or the posting now says something else."""
    return f"{other.key} is what its link or requisition id names, under another title: {other.listed_title}"


def _acted(store: Store, job: Job, rec: dict) -> bool:
    """Whether you've done something with this entry beyond seeing it (a note alone is carried over either way)."""
    return bool(rec["status"] not in ("new", "shown") or rec.get("has_rounds") or store.comp(job.key)
                or any(rec.get(k) for k in ("applied_at", "next_step", "follow_up", "round"))
                or Package(store.packages, job.key).dir.exists())


def _match(store: Store, job: Job, rec: dict, boards: list[tuple[str, str]],
           listed: dict) -> tuple[Job, dict, str] | str | None:
    """The board posting an alert's entry is: (it, its record, why); why a likely one isn't taken; or None."""
    here = [p for board in boards for p in _listing(store, board, listed)]
    links, ids = _links(job.url, rec.get("alert_url"))
    linked = [key for key, _, theirs, their_ids in here if links & theirs or ids & their_ids]
    if len(linked) == 1:
        other, theirs = store.find(linked[0])
        return (other, theirs, "the same posting link") if _same_title(job, other) else _retitled(other)
    if found := store.linked(job, boards):
        other, theirs = store.find(found.key)
        if not theirs["closed"]:
            if _same_title(job, other) or any(linkedin.same_words(t, other.listed_title) for t in job.titles):
                return other, theirs, "the posting's requisition id"
            return _retitled(other)
    titles = {_title(t) for t in job.titles}
    titled = [(key, words) for key, words, _, _ in here if words in titles]
    if not titled or not _specific(titled[0][1]):
        return None
    if len(titled) > 1:
        return f"{len(titled)} open postings there have this title: {', '.join(sorted(k for k, _ in titled)[:4])}"
    other, theirs = store.find(titled[0][0])
    if not _same_place(job, other):
        return (f"{other.key} has this title, but the places don't name the same city "
                f"({'; '.join(job.locations) or 'none given'} / {'; '.join(other.locations) or 'none given'})")
    mine, its = dupes.Signature.of(job, rec.get("note")).reqs, dupes.Signature.of(other, theirs.get("note")).reqs
    if mine and its and not mine & its:
        return f"{other.key} has this title under another requisition id"
    if other.posted and other.posted > datetime.fromisoformat(rec["first_seen"]) + REPOSTED_AFTER:
        return f"{other.key} was posted more than a week after the alert named the job: perhaps a new opening"
    return other, theirs, "the only open posting there with this title, in the same place"


def _by_id(store: Store, job: Job, rec: dict, read: set[tuple[str, str]] | None,
           ids: dict) -> tuple[Job, dict] | None:
    """The one open posting on a company's own board that an entry's links name by its id (sources.posting_ref: a
    link on the board, or the company's careers page embedding it, "?gh_jid="). A link that doesn't say the board
    counts only for a posting at the entry's company."""
    found = {}
    for url in (job.url, rec.get("alert_url")):
        if not url or not (ref := sources.posting_ref(url)):
            continue
        source, board, pid = ref
        if source not in sources.SOURCES or sources.SOURCES[source].many_companies:
            continue
        if source not in ids:  # a source's open postings by id, read once a plan
            ids[source] = {}
            for key in store.open_keys(source):
                _, theirs, theirs_id = key.split(":", 2)
                ids[source].setdefault(theirs_id.lower(), []).append((theirs, key))
        for theirs, key in ids[source].get(pid.lower(), []):
            if not board or theirs.lower() == board.lower():
                found[key] = (source, theirs), board
    if len(found) != 1:
        return None
    [(key, (where, named))] = found.items()
    if read is not None and where not in read and (job.source, job.company) not in read:
        return None
    other, theirs = store.find(key)
    return (other, theirs) if named or dupes.companies(job) & dupes.companies(other) else None


def _candidate(store: Store, job: Job, rec: dict, watched: alerts._Resolver, read: set[tuple[str, str]] | None,
               listed: dict, ids: dict) -> tuple[Job, dict, str] | str | None:
    """_match for an entry, and the posting its link names by id. A portfolio board's copy (source "vc") links the
    posting itself, so its id is enough whatever it calls the role; it's never matched on a title alone. An alert's
    entry may have been given its link by a title like its own, so there the title must agree too."""
    copy = job.source == "vc"
    boards = [(s, b) for s, b, _ in watched.watched(job.display_company)
              if not sources.SOURCES[s].many_companies and (read is None or (s, b) in read or (job.source, job.company)
                                                            in read)]
    got = _match(store, job, rec, boards, listed) if boards and not copy else None
    if isinstance(got, tuple):
        return got
    if hit := _by_id(store, job, rec, read, ids):
        if copy or _same_title(job, hit[0]):
            return *hit, "the same posting id in its link"
        return _retitled(hit[0])
    if copy and boards:  # a careers site whose links carry no id jobwatch knows: the very same link
        links, _ = _links(job.url)
        here = [key for board in boards for key, _, theirs, _ in _listing(store, board, listed) if links & theirs]
        if len(here) == 1:
            other, theirs = store.find(here[0])
            if _same_title(job, other):
                return other, theirs, "the same posting link"
    return got


def _posting_ids(job: Job) -> set[str]:
    """The ids a board's posting is known by: its own and its link's, not ones its text mentions."""
    found = {dupes._norm_id(job.id)}
    if job.url and (link := dupes._link_id(job.url)):
        found.add(link[1])
    return found - {""}


def _applied_to(job: Job, sig: dupes.Signature, other: Job, theirs: dict, note: str) -> str | None:
    """Why a board's posting is the opening an application is for, or None. By id only. An id that only the
    application's note names may be a related opening's, so the title has to agree there too."""
    post = dupes.Signature.of(other, theirs.get("note"))
    why = dupes.same_opening(sig, post)
    shared = _posting_ids(other) & sig.ids
    if not why or why == dupes.SAME_TITLE or why.startswith("reposted") or not shared:
        return None
    if shared & dupes.Signature.of(job, "").ids:
        return why
    return why if any(dupes.title_key(a)[0] == dupes.title_key(b)[0] for a in job.titles for b in other.titles) \
        else None


def _applications(store: Store, read: set[tuple[str, str]] | None) -> Plan:
    """The board postings of openings already applied to (or further), to fold into the application: one you added
    by hand or from an alert takes its posting's key, link, text and closing, keeping your tracking; one that is on a
    board already takes that board's other copy of the posting (a Workday requisition listed twice)."""
    out = Plan()
    apps = [(job, rec, dupes.Signature.of(job, rec.get("note"))) for job, rec in store.applications()]
    if not apps:
        return out
    wanted = {i for _, _, sig in apps for i in sig.ids}
    by_id: dict[str, list[str]] = {}
    for key, source in store.board_keys():
        if source in sources.SOURCES and not sources.SOURCES[source].many_companies:
            if (i := dupes._norm_id(key.split(":", 2)[2])) in wanted:
                by_id.setdefault(i, []).append(key)
    claims: dict[str, list[tuple[Job, dict, Job, dict, str]]] = {}  # by posting key
    for job, rec, sig in apps:
        for other, theirs in store.jobs_with_keys(sorted({k for i in sig.ids for k in by_id.get(i, ())})):
            if other.key == job.key or not (why := _applied_to(job, sig, other, theirs, rec.get("note") or "")):
                continue
            if job.source != MANUAL and (job.source, job.company) != (other.source, other.company):
                continue
            if rec["status"] in ENDED and theirs["first_seen"] > (rec.get("status_at") or ""):
                continue  # posted again after it ended: worth its own card ("Open again")
            claims.setdefault(other.key, []).append((job, rec, other, theirs, why))
    mine: dict[str, list[tuple[Job, dict, str]]] = {}  # the postings of one application
    for found in claims.values():
        job, rec, other, theirs, why = found[0]
        if theirs["status"] in STAGES:
            if job.source == MANUAL:
                out.apart.append((job, f"you have applied on both it and {other.key}"))
        elif len(found) > 1:
            out.apart += [(j, f"{len(found)} applications match {other.key}") for j, *_ in found]
        else:
            mine.setdefault(job.key, []).append((other, theirs, why))
    for job, _, _ in apps:
        if not (here := mine.get(job.key)) or (read is not None and not any((o.source, o.company) in read
                                                                           for o, _, _ in here)):
            continue
        here.sort(key=lambda p: (bool(p[1]["closed"]), p[0].key))  # an open posting leads
        if job.source != MANUAL:
            out.matches += [Match(other, job, why) for other, _, why in here]
            continue
        if len({i for other, _, _ in here for i in _posting_ids(other)}) > 1:
            out.apart.append((job, f"it names several postings: {', '.join(o.key for o, _, _ in here)}"))
            continue
        (first, _, why), *copies = here
        if Package(store.packages, job.key).dir.exists() and Package(store.packages, first.key).dir.exists():
            out.apart.append((job, f"both it and {first.key} have a saved package"))
            continue
        out.matches.append(Match(job, first, why, True))
        out.matches += [Match(other, first, why) for other, _, why in copies]
    return out


def plan(cfg: Config, store: Store, read: set[tuple[str, str]] | None = None) -> Plan:
    """What would be merged, and the likely pairs that would not be. read: only entries or postings of these
    (source, board)s."""
    out, found, listed, ids = _applications(store, read), [], {}, {}
    done = {m.old.key for m in out.matches} | {job.key for job, _ in out.apart}
    taken = {m.new.key for m in out.matches}  # postings that get your tracking from an entry
    watched = alerts._Resolver(cfg.boards)
    for job, rec in [*store.from_alerts(), *store.portfolio_copies()]:
        if job.key in done or job.key in taken or not (got := _candidate(store, job, rec, watched, read, listed, ids)):
            continue
        if isinstance(got, str):
            out.apart.append((job, got))
            continue
        other, theirs, why = got
        yours = _acted(store, job, rec)
        if yours and _acted(store, other, theirs):
            out.apart.append((job, f"you have acted on both it and {other.key}"))
            continue
        if other.key in done:  # that posting is itself being folded into an application
            continue
        found.append(Match(job, other, why, yours))
    for m in found:
        # several funds list one posting; two alerts' entries matching one posting may be two openings
        if m.old.source != "vc" and (n := sum(x.new.key == m.new.key and x.old.source != "vc" for x in found)) > 1:
            out.apart.append((m.old, f"{n} alert entries match {m.new.key}"))
        elif m.yours and m.new.key in taken:
            out.apart.append((m.old, f"you have acted on both it and another entry for {m.new.key}"))
        else:
            out.matches.append(m)
            if m.yours:
                taken.add(m.new.key)
    return out


def apply(cfg: Config, store: Store, m: Match):
    """Merge one pair (see Store.merge_jobs), moving the saved package and cover letters, and saying so in the note
    when anything of yours came across."""
    from . import cover  # here: cover reads much of jobwatch, which merges (an import circle at the top)

    old, rec = store.find(m.old.key)
    where, letters = Package(store.packages, old.key).dir, cover.folder_of(store, old.key)
    store.merge_jobs(old.key, m.new.key, m.yours)
    new_package, new_letters = Package(store.packages, m.new.key).dir, cover.folder_of(store, m.new.key)
    for mine, theirs in ((where, new_package), (letters, new_letters)):
        if mine.is_dir() and not theirs.exists():  # where the board's job has its own, that one stands
            mine.rename(theirs)
    elsewhere = old.url if old.url and alerts.clean_link(old.url) != alerts.clean_link(m.new.url) else ""
    if old.url and not elsewhere and store.find(m.new.key)[1]["alert_url"] == old.url:
        store.clear_alert_url(m.new.key)  # the posting's own link with tracking on it is no second link
    if m.yours or rec.get("note"):
        if old.source == MANUAL and not rec["via"]:
            what = "the entry you added"
        elif rec["via"]:
            came = origin.label(rec["via"])
            what = f"the entry tracked from {'an' if came[0] in 'AEIOU' else 'a'} {came}"
        else:
            what = "a portfolio board's copy" if old.source == "vc" else "the board's other copy"
        store.add_note(m.new.key, f"Merged in {what}" + (f" ({elsewhere})" if elsewhere else "") + f": {m.why}.")
    if m.yours:  # a bare copy never had a reminder, and a first merge can fold thousands of them
        from . import reminders  # here: reminders reads watch, which merges (an import circle at the top)
        reminders.refresh(cfg, store, [m.new.key], gone=(old.key,))


def run(cfg: Config, store: Store, read: set[tuple[str, str]] | None = None) -> list[Match]:
    """Merge every pair there is strong evidence for; the ones merged."""
    matches = plan(cfg, store, read).matches
    for m in matches:
        apply(cfg, store, m)
    return matches


def line(m: Match) -> str:
    return f"{m.new.display_company}: {m.new.title}"


def _kind(old: Job) -> str:
    """The sort of entry folded into another, for the count."""
    return "added by you or from alerts" if old.source == MANUAL else \
        "from portfolio boards" if old.source == "vc" else "listed twice by a board"


def text(p: Plan, applied: bool = False) -> str:
    """`jobwatch dupes --merge`: what was or would be merged, and what is left as two."""
    n = len(p.matches)
    if not n:
        out = ["No entry has another for the same opening to merge with."]
    else:
        kinds = Counter((_kind(m.old), m.yours) for m in p.matches)
        counts = ", ".join(f"{count} {kind}{' with your tracking' if yours else ''}"
                           for (kind, yours), count in sorted(kinds.items()))
        out = [f"{'Merged' if applied else 'Would merge'} {n} entr{'y' if n == 1 else 'ies'} into the one for the "
               "same opening" + ("" if applied else " (nothing changed; add --apply)") + f": {counts}."]
        for m in p.matches:
            out.append(f"  {line(m)}")
            if _title(m.old.title) != _title(m.new.title):
                out.append(f"    tracked as: {m.old.title}")
            moved = "; your tracking comes across" if m.yours else ""
            out.append(f"    `{m.old.key}` into `{m.new.key}`: {m.why}{moved}")
    if p.apart:
        out += ["", f"Left as two ({len(p.apart)}):"]
        for job, why in p.apart:
            out += [f"  {job.display_company}: {job.title}", f"    `{job.key}`: {why}"]
    return "\n".join(out)
