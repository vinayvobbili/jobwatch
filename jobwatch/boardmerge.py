"""One entry for one opening. A job tracked from a job alert's or list's own words (no posting found for it then) and
the same posting read later from the company's watched board would stay two entries; this makes them one, on the
board's key (its next reads keep that one), with your status, notes, rounds, scores and package, and both sources.
The old key still finds it.

Only on strong evidence: the same posting link or LinkedIn job id under the same title, the posting's requisition id,
or the only open posting on the company's board with the same title word for word, in the same city (or neither naming
one), not requisitioned differently nor posted long after the alert named it. Never when you've acted on both entries,
or when two entries match one posting. A job you added by hand is left as it is."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import alerts, dupes, linkedin, origin, sources
from .config import Config
from .models import Job
from .package import Package
from .store import Store
from .text import state_code

# A title's words that only say where the job is done: "(Remote)", "- Hybrid" at the end, "REMOTE - " before it.
_WORKPLACE = re.compile(r"[(\[]\s*(?:fully\s+)?(?:remote|hybrid|on-?site)\s*[)\]]"
                        r"|\s+[-|,]\s*(?:fully\s+)?(?:remote|hybrid|on-?site)\s*$"
                        r"|^\s*(?:fully\s+)?(?:remote|hybrid|on-?site)\s*(?:\s-|:|\|)\s+")
_SPELLED = {"sr": "senior", "snr": "senior", "jr": "junior"}
REPOSTED_AFTER = timedelta(days=7)  # a posting dated this long after the alert named the job may be a new opening
# A place's parts, and the words in them that name no city.
_PARTS = re.compile(r"\s+[-–—]\s+|[,/|;:()\[\]]")
_NO_CITY = {"center", "centre", "store", "support", "virtual", "headquarters", "office", "offices", "campus",
            "corporate", "remote", "hybrid", "onsite", "site", "building", "tower", "park", "area", "metro",
            "metropolitan", "greater", "region", "united", "states", "usa", "america", "north", "anywhere",
            "nationwide", "distributed", "work", "working", "from", "home", "hom", "wfh", "worker", "employee",
            "fully", "location", "locations", "multiple"}
_COUNTRIES = {"united states", "united states of america", "united kingdom", "great britain", "england", "scotland",
              "canada", "india", "germany", "france", "ireland", "australia", "new zealand", "poland", "spain",
              "netherlands", "mexico", "brazil", "japan", "israel", "china", "switzerland", "sweden", "italy",
              "portugal", "philippines", "romania", "costa rica", "argentina", "colombia"}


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


def _cities(places: list[str]) -> set[str]:
    """The cities a job's places name: "HEADQUARTERS, BOULDER - 4200" -> {"boulder"}. States, countries,
    numbers and words for a building or for remote work are none."""
    out = set()
    for place in places:
        parts = [p.strip() for p in _PARTS.split(place) if p.strip()]
        for i, part in enumerate(parts):
            if code := state_code(part):
                # "New York, NY": a city that has its state's name
                if not (i == 0 and len(part) > 2 and len(parts) > 1 and state_code(parts[1]) == code):
                    continue
            if " ".join(part.lower().split()) in _COUNTRIES:
                continue
            if words := [w for w in re.findall(r"[^\W\d_]+", part.lower()) if len(w) > 2 and w not in _NO_CITY]:
                out.add(" ".join(words))
    return out


def _same_place(a: Job, b: Job) -> bool:
    mine, theirs = _cities(a.locations), _cities(b.locations)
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


def plan(cfg: Config, store: Store, read: set[tuple[str, str]] | None = None) -> Plan:
    """What would be merged, and the likely pairs that would not be. read: only these (source, board)s."""
    out, found, listed = Plan(), [], {}
    watched = alerts._Resolver(cfg.boards)
    for job, rec in store.from_alerts():
        boards = [(s, b) for s, b, _ in watched.watched(job.display_company)
                  if not sources.SOURCES[s].many_companies and (read is None or (s, b) in read)]
        if not boards or not (got := _match(store, job, rec, boards, listed)):
            continue
        if isinstance(got, str):
            out.apart.append((job, got))
            continue
        other, theirs, why = got
        yours = _acted(store, job, rec)
        if yours and _acted(store, other, theirs):
            out.apart.append((job, f"you have acted on both it and {other.key}"))
            continue
        found.append(Match(job, other, why, yours))
    for m in found:
        if (n := sum(x.new.key == m.new.key for x in found)) > 1:
            out.apart.append((m.old, f"{n} alert entries match {m.new.key}"))
        else:
            out.matches.append(m)
    return out


def apply(cfg: Config, store: Store, m: Match):
    """Merge one pair (see Store.merge_jobs), moving the saved package and saying so in the note when anything of
    yours came across."""
    old, rec = store.find(m.old.key)
    where = Package(store.packages, old.key).dir
    store.merge_jobs(old.key, m.new.key, m.yours)
    if where.is_dir() and not (to := Package(store.packages, m.new.key).dir).exists():
        where.rename(to)
    if m.yours or rec.get("note"):
        came = origin.label(rec["via"])
        store.add_note(m.new.key, f"Merged in the entry tracked from {'an' if came[0] in 'AEIOU' else 'a'} {came}"
                       + (f" ({old.url})" if old.url and old.url != m.new.url else "") + f": {m.why}.")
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


def text(p: Plan, applied: bool = False) -> str:
    """`jobwatch dupes --merge`: what was or would be merged, and what is left as two."""
    n = len(p.matches)
    if not n:
        out = ["No entry from an alert or list has a posting on a watched board to merge with."]
    else:
        out = [f"{'Merged' if applied else 'Would merge'} {n} entr{'y' if n == 1 else 'ies'} from alerts or lists "
               "into the company board's posting" + (":" if applied else " (nothing changed; add --apply):")]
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
