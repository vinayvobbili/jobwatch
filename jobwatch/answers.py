"""Answers given on earlier applications' forms, found again: what you wrote for "reason for leaving", "notice
period" or "salary" before. They're kept in each application's package (see package.py); this reads them across
all of them, newest application first. It is what later forms are offered, so the person's "Don't reuse" and Edit
apply here (reuse.py); the package keeps what was sent."""

from __future__ import annotations

from . import reuse
from .localday import local_day
from .models import Job
from .package import MANIFEST, Package, _safe
from .store import Store

# The list of every question shows this much of each answer: cover letters and essays run to pages, and 200
# applications' worth of them in full is too long to read (or to hand a model). A query returns answers in full.
PREVIEW = 160


def _preview(answer: str) -> str:
    flat = " ".join((answer or "").split())
    return flat if len(flat) <= PREVIEW else flat[:PREVIEW].rsplit(" ", 1)[0] + " …"


def _when(rec: dict) -> str:
    return rec.get("applied_at") or local_day(rec.get("status_at")) or local_day(rec.get("first_seen"))


def _with_answers(store: Store) -> list[tuple[Job, dict]]:
    """(job, record) of the jobs, closed ones too, whose package keeps form answers, newest first. The package folders
    say which (a few hundred); only those jobs are read. Reading every job for it (a quarter of a million, with their
    postings' text) took 6 seconds on an idle Mac and past the extension's 20 on a busy one, on every form read
    (GET /ext/context), so Fill's Add Another stopped with "jobwatch took too long to answer"."""
    if not store.packages.is_dir():
        return []
    kept = {p.parent.name for name in (MANIFEST, reuse.LOG) for p in store.packages.glob(f"*/{name}")}
    keys = [k for (k,) in store.db.execute("SELECT key FROM jobs ORDER BY first_seen DESC, rowid") if _safe(k) in kept]
    return store.jobs_with_keys(keys)


def find(store: Store, query: str = "", full: bool = False) -> list[dict]:
    """The form answers whose question contains every word of the query (any case), newest application first:
    key, company, title, applied (its day), question, answer. Without a query, each distinct question once, with
    the start of its latest answer (a query for it gives the whole one; full: the whole one at once) and asked (how
    many applications had it). A password or private number an earlier version saved shows as secretfields.MASK."""
    words = query.lower().split()
    rows = _with_answers(store)
    rows.sort(key=lambda r: (_when(r[1]), r[1].get("first_seen") or ""), reverse=True)
    rules, hits = reuse.Rules(store.path.parent), []
    for job, rec in rows:
        pkg = Package(store.packages, job.key)
        for a in reuse.current(pkg.data()["answers"], reuse.log(pkg.dir)):
            q = " ".join(a["question"].lower().split())
            if not all(w in q for w in words):
                continue
            answer, edited = rules.offered(a["question"], a["answer"])
            if answer is None:
                continue
            hits.append((max(edited, a["at"]) or _when(rec),
                         {"key": job.key, "company": job.display_company, "title": job.title,
                          "applied": _when(rec) or None, "question": a["question"], "answer": answer}))
    # newest first: by the day applied, but one typed or edited by hand since counts from then
    hits.sort(key=lambda h: h[0], reverse=True)
    found, seen = [], {}
    for _, hit in hits:
        q = " ".join(hit["question"].lower().split())
        if words:
            found.append(hit)
        elif q in seen:
            seen[q]["asked"] += 1
        else:
            seen[q] = {**hit, "answer": hit["answer"] if full else _preview(hit["answer"]), "asked": 1}
            found.append(seen[q])
    return found


def text(found: list[dict], query: str = "") -> str:
    """`jobwatch answers`: the answers to read."""
    if not found:
        return (f"No saved form answer has a question with {query!r} in it." if query else
                "No form answers saved yet: `jobwatch attach --answers` or save_application_package keeps them.")
    out = []
    for f in found:
        by = f"{f['company']}, {f['title']}" + (f" ({f['applied']})" if f["applied"] else "")
        out += [f"{f['question']}" + (f"  (asked {f['asked']} times)" if f.get("asked", 1) > 1 else ""),
                f"  {by}", *(f"    {line}" for line in (f["answer"] or "(no answer)").splitlines()), ""]
    return "\n".join(out).rstrip()
