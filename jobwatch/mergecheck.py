"""Read-only checks around `jobwatch dupes --merge`, which folds one entry into another for good.

    python -m jobwatch.mergecheck -c jobwatch.yaml review [--sample 30]
    python -m jobwatch.mergecheck compare BEFORE AFTER [--into FOLDER] [--company NAME]

review: both sides of each pair the merge would make (every one that isn't a plain portfolio copy, and a sample of
those), with what differs. compare: a state before the merge against a state after it, each a jobwatch data folder or a
backup archive (unpacked into a new folder under --into): every status, day, note, round, score, pay detail, saved
package and cover letter of the earlier state must still be on the job, or on the one it was merged into. Neither
changes the data it reads; no answer or note text is printed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sqlite3
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

from . import boardmerge, config, dupes, levels
from .package import _safe
from .store import STAGES, Store
from .text import cities

TRACKING = ("status", "status_at", "applied_at", "next_step", "follow_up", "round", "length")
UNSEEN = ("new", "shown")
# rows of yours kept under a job's key: losing one is a loss
KEPT = ("note_history", "status_history", "interview_rounds", "round_declined", "comps", "story_evidence", "drafts",
        "knockout_kept", "place_by_hand")
ROWS_OF_ALL = ("added_people", "referral_feedback", "profile_links", "company_health")  # not kept by job


# -- review


def _words(text: str) -> set[str]:
    return {w for w in "".join(c if c.isalnum() else " " for c in text.lower()).split() if len(w) > 3}


def likeness(a: str, b: str) -> int | None:
    """How much of the shorter posting text's words the other has, in percent; None when one has no text to speak of."""
    one, two = _words(a), _words(b)
    if min(len(one), len(two)) < 30:
        return None
    return round(100 * len(one & two) / min(len(one), len(two)))


def flags(m: boardmerge.Match) -> list[str]:
    """What differs between the two entries of a pair: each a reason to look, none a verdict."""
    a, b = m.old, m.new
    out = []
    if not any(boardmerge._title(t) == boardmerge._title(u) for t in a.titles for u in b.titles):
        out.append("title")
    if (levels.seniority(a.title) or (0, ""))[0] != (levels.seniority(b.title) or (0, ""))[0]:
        out.append("level")
    mine, theirs = cities(a.locations), cities(b.locations)
    if mine and theirs and not mine & theirs:
        out.append("no city in common")
    if not dupes.companies(a) & dupes.companies(b):
        out.append("company")
    one, two = dupes.Signature.of(a, "").reqs, dupes.Signature.of(b, "").reqs
    if one and two and not one & two:
        out.append("requisition ids")
    if (like := likeness(a.description, b.description)) is not None and like < 60:
        out.append("text")
    return out


def _side(store: Store, label: str, key: str) -> list[str]:
    job, rec = store.find(key)
    sig = dupes.Signature.of(job, rec.get("note"))
    pay = f"{job.salary_min}-{job.salary_max} {job.currency or ''}".strip() if job.salary_min else "-"
    held = [name for name, there in (("package", (store.packages / _safe(key)).is_dir()),
                                     ("covers", (store.packages.parent / "covers" / _safe(key)).is_dir()),
                                     ("rounds", rec.get("has_rounds")), ("comp", store.comp(key)),
                                     ("note", rec.get("note"))) if there]
    return [f"  {label} {key}",
            f"      company: {job.display_company} | title: {' / '.join(job.titles)}",
            f"      places: {'; '.join(job.locations) or '-'} | remote: {job.remote}",
            f"      posted: {str(job.posted)[:10]} | seen: {rec['first_seen'][:10]} | closed: "
            f"{(rec.get('closed') or '-')[:10]} | pay: {pay} | text: {len(job.description):,} chars",
            f"      status: {rec['status']} | applied: {rec.get('applied_at') or '-'} | follow-up: "
            f"{rec.get('follow_up') or '-'} | has: {', '.join(held) or '-'}",
            f"      reqs/ids: {', '.join(sorted(sig.reqs | sig.ids)[:8]) or '-'}",
            f"      link: {job.url or '-'}", f"      alert link: {rec.get('alert_url') or '-'}"]


def _pair(store: Store, m: boardmerge.Match) -> list[str]:
    found = flags(m)
    like = likeness(m.old.description, m.new.description)
    return [f"## {boardmerge.line(m)}",
            f"  why: {m.why}{' | YOUR TRACKING' if m.yours else ''} | differs: {', '.join(found) or 'nothing'} | "
            f"text likeness: {'n/a' if like is None else f'{like}%'}",
            *_side(store, "old", m.old.key), *_side(store, "new", m.new.key), ""]


def review(cfg, store: Store, sample: int = 30, seed: int = 1, keys: tuple[str, ...] = ()) -> str:
    plan = boardmerge.plan(cfg, store)
    if keys:
        return "\n".join(line for m in plan.matches if m.old.key in keys or m.new.key in keys
                         for line in _pair(store, m))
    own = [m for m in plan.matches if m.old.source != "vc" or m.yours]
    copies = [m for m in plan.matches if m.old.source == "vc" and not m.yours]
    out = [f"{len(plan.matches):,} pairs: {len(own)} yours or from alerts, {len(copies):,} plain portfolio copies; "
           f"{len(plan.apart)} left as two", "", "# Every pair that is yours or from an alert", ""]
    out += [line for m in own for line in _pair(store, m)]
    why, differs, flagged = Counter(m.why for m in copies if "posting id " not in m.why), Counter(), {}
    for m in copies:
        for f in (found := flags(m)):
            differs[f] += 1
        if found:
            flagged[m.old.key] = (m, found)
    out += ["# Portfolio copies: all of them", "",
            f"  reasons other than a named posting id: {dict(why) or 'none'}",
            f"  pairs with a difference: {len(flagged):,} of {len(copies):,}: {dict(differs)}"]
    new = Counter(m.new.key for m in copies)
    out.append(f"  postings taking more than one copy: {sum(n > 1 for n in new.values()):,} (at most "
               f"{max(new.values(), default=0)})")
    names = Counter((m.old.display_company, m.new.display_company)
                    for m, found in flagged.values() if "company" in found)
    out.append(f"  company names that differ (copy's -> board's): {len(names)} distinct")
    out += [f"    {a} -> {b}: {n}" for (a, b), n in names.most_common()]
    unnamed = [m for m in copies if m.new.id.lower() not in (m.old.url or "").lower()]
    out.append(f"  copies whose own link doesn't hold the posting's id: {len(unnamed)}")
    out += [f"    {m.old.key} -> {m.new.key} | {m.old.url} | {m.new.url}" for m in unnamed[:40]]
    for name in ("company", "requisition ids", "text", "level", "no city in common", "title"):
        these = [m for m, found in flagged.values() if name in found]
        out += ["", f"  differs in {name}: {len(these):,}"]
        out += [f"    {m.new.display_company}: {m.old.title} [{'; '.join(m.old.locations)[:60]}] -> {m.new.title} "
                f"[{'; '.join(m.new.locations)[:60]}] ({m.old.key} -> {m.new.key}; text "
                f"{likeness(m.old.description, m.new.description)})" for m in these[:25]]
    picked = random.Random(seed).sample(copies, min(sample, len(copies)))
    out += ["", f"# Sample of {len(picked)} portfolio copies (seed {seed})", ""]
    out += [line for m in picked for line in _pair(store, m)]
    return "\n".join(out)


# -- compare


class State:
    """A jobwatch data folder, read without changing it."""

    def __init__(self, home: Path, covers: Path | None = None):
        """covers: the covers folder to count for this state, when `home` came from an older archive, which holds
        none."""
        self.home = home
        self.covers = covers or home / "covers"
        if not (home / "state.db").is_file():
            raise ValueError(f"no state.db in {home}")
        self.db = sqlite3.connect(f"{(home / 'state.db').resolve().as_uri()}?mode=ro", uri=True, timeout=60)
        self.db.row_factory = sqlite3.Row
        self.db.execute("BEGIN")  # one moment's view, whatever is writing meanwhile
        self.tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.jobs = {r["key"]: dict(r) for r in self.db.execute(
            f"SELECT key, source, note, alert_url, {', '.join(TRACKING)}, json_extract(data, '$.title') AS title, "
            "COALESCE(json_extract(data, '$.company_name'), company) AS name, json_extract(data, '$.url') AS url, "
            "seen_from FROM jobs")}
        self.merged = dict(self.db.execute("SELECT old, new FROM merged_keys")) if "merged_keys" in self.tables else {}
        self.rows = {t: self._by_key(t) for t in (*KEPT, "scores") if t in self.tables}

    def _by_key(self, table: str) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for r in self.db.execute(f"SELECT * FROM {table}"):
            row = dict(r)
            out.setdefault(row.pop("key"), []).append(row)
        return out

    def all_rows(self, table: str) -> Counter:
        if table not in self.tables:
            return Counter()
        return Counter(_content(dict(r)) for r in self.db.execute(f"SELECT * FROM {table}"))

    def survivor(self, key: str) -> str | None:
        seen = set()
        while key not in self.jobs:
            if key in seen or key not in self.merged:
                return None
            seen.add(key)
            key = self.merged[key]
        return key

    def files(self, kind: str, key: str) -> dict[str, str]:
        """{file: digest} of a job's package or covers folder."""
        where = (self.covers if kind == "covers" else self.home / kind) / _safe(key)
        return {str(p.relative_to(where)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(where.rglob("*")) if p.is_file()} if where.is_dir() else {}

    def acted(self, key: str) -> bool:
        r = self.jobs[key]
        return r["status"] not in UNSEEN or any(r[k] for k in ("applied_at", "next_step", "follow_up", "round"))

    def tracked(self, key: str) -> bool:
        return bool(self.acted(key) or self.jobs[key]["note"] or any(key in self.rows.get(t, {}) for t in KEPT)
                    or self.files("packages", key) or self.files("covers", key))


def _content(row: dict) -> str:
    return json.dumps(row, sort_keys=True, default=str)


def _took_over(before: State, after: State, key: str) -> str | None:
    """The key of an entry folded into the job at `key` whose tracking that job now has, or None."""
    return next((old for old in after.merged if old != key and old in before.jobs and before.acted(old)
                 and after.survivor(old) == key
                 and all(before.jobs[old][k] == after.jobs[key][k] for k in TRACKING)), None)


def _dropped(table: str, rows: list[dict]) -> str:
    """The rows of a table that a merge dropped, said so they can be put back: a place set by hand in full."""
    if table != "place_by_hand":
        return ""
    return " (" + "; ".join(f"places {r.get('locations')}, remote {r.get('remote')}, set {r.get('set_at')}"
                            for r in rows) + ")"


def losses(before: State, after: State, key: str) -> list[str]:
    """What the job at `key` before has that its job after (the same, or the one it was merged into) doesn't. A line
    starting "info:" is no loss of yours."""
    to = after.survivor(key)
    if to is None:
        return ["the job is gone and no merged key leads to another"]
    was, now = before.jobs[key], after.jobs[to]
    out = []
    if before.acted(key) and (changed := [k for k in TRACKING if was[k] != now[k]]):
        if to == key and (old := _took_over(before, after, key)):
            out.append(f"info: was {was['status']}; now has the tracking of {old}, merged into it")
        else:
            out += [f"{k}: {was[k]!r} before, {now[k]!r} after" for k in changed]
    if was["note"] and was["note"] not in (now["note"] or ""):
        out.append("its note is not in the note after")
    for table in KEPT:
        have = after.rows.get(table, {}).get(to, [])
        mine = before.rows.get(table, {}).get(key, [])
        left = Counter(map(_content, mine)) - Counter(map(_content, have))
        if not left:
            continue
        if table == "story_evidence" and have:  # a cached check of your stories against the posting: one a job
            out.append("info: story_evidence: the surviving job's own cached check stands")
            continue
        gone = [r for r in mine if _content(r) in left]
        out.append(f"{table}: {len(gone)} row(s) missing or changed{_dropped(table, gone)}")
    scores = {r["resume"]: r["scored_at"] for r in after.rows.get("scores", {}).get(to, [])}
    if gone := [r for r in before.rows.get("scores", {}).get(key, []) if scores.get(r["resume"], "") < r["scored_at"]]:
        out.append(f"scores: {len(gone)} missing")
    for kind in ("packages", "covers"):
        mine = before.files(kind, key)
        if not mine:
            continue
        theirs = after.files(kind, to)
        if bad := sorted(name for name, digest in mine.items() if theirs.get(name) != digest):
            where = " (still under the old key)" if to != key and after.files(kind, key) else ""
            out.append(f"{kind}: {len(bad)} of {len(mine)} file(s) not on {to} as they were{where}: "
                       f"{', '.join(bad[:6])}")
    if to != key and was["url"]:
        kept = " ".join(str(now[k] or "") for k in ("url", "alert_url", "note", "seen_from"))
        if was["url"] not in kept and was["url"].split("?")[0] not in kept:
            out.append(f"info: its link is no longer on the job: {was['url']}")
    return out


def _counts(state: State) -> str:
    stages = Counter(r["status"] for r in state.jobs.values() if r["status"] not in UNSEEN)
    return ", ".join(f"{k} {v}" for k, v in sorted(stages.items()))


def _show(before: State, after: State, key: str) -> list[str]:
    to = after.survivor(key)
    was, now = before.jobs[key], after.jobs.get(to or "", {})
    out = [f"  {was['name']}: {was['title']}", f"    {key}" + (f" -> {to}" if to != key else " (same key)")]
    for label, state, k, r in (("before", before, key, was), ("after", after, to, now)):
        if not r:
            continue
        rounds = "; ".join(f"{x['kind']} {x['state']} {x['day']} {x['time']}"
                           for x in state.rows.get("interview_rounds", {}).get(k, [])) or "none"
        out.append(f"    {label}: " + ", ".join(f"{f} {r[f]}" for f in TRACKING if r[f])
                   + f" | note {len(r['note'] or ''):,} chars | rounds: {rounds} | package files "
                     f"{len(state.files('packages', k))} | cover files {len(state.files('covers', k))} | comps "
                     f"{len(state.rows.get('comps', {}).get(k, []))}")
    found = losses(before, after, key)
    out.append(f"    differences that lose something: {'; '.join(found) if found else 'none'}")
    return out


def compare(before: State, after: State, companies: tuple[str, ...] = ()) -> tuple[str, int]:
    """(the report, how many jobs lost something)."""
    gone = [k for k in before.jobs if k not in after.jobs]
    unmapped = [k for k in gone if after.survivor(k) is None]
    tracked = [k for k in before.jobs if before.tracked(k)]
    lost, info = {}, {}
    for key in tracked:
        found = losses(before, after, key)
        if real := [f for f in found if not f.startswith("info:")]:
            lost[key] = real
        if notes := [f for f in found if f.startswith("info:")]:
            info[key] = notes
    moved = [k for k in tracked if k not in after.jobs and after.survivor(k)]
    apps = [k for k, r in before.jobs.items() if r["status"] in STAGES]
    out = [f"jobs: {len(before.jobs):,} before, {len(after.jobs):,} after; gone: {len(gone):,}, of them with no merged "
           f"key to another job: {len(unmapped):,}",
           f"by status before: {_counts(before)}", f"by status after:  {_counts(after)}",
           f"applications: {len(apps)} before, {sum(r['status'] in STAGES for r in after.jobs.values())} after",
           f"jobs with anything of yours before: {len(tracked):,}; of them merged into another: {len(moved)}",
           f"jobs that lost something: {len(lost)}"]
    for key, found in lost.items():
        out += [f"  {before.jobs[key]['name']}: {before.jobs[key]['title']}", f"    {key} -> {after.survivor(key)}",
                *(f"    - {f}" for f in found)]
    for table in ROWS_OF_ALL:
        missing = sum((before.all_rows(table) - after.all_rows(table)).values())
        out.append(f"{table}: {missing} row(s) of before missing or changed")
    changed = [k for k in after.jobs if k in before.jobs and any(before.jobs[k][f] != after.jobs[k][f]
                                                                 for f in TRACKING if f != "status_at")
               and (after.acted(k) or before.acted(k))
               and not (before.jobs[k]["status"] == "new" and after.jobs[k]["status"] == "shown")]
    out.append(f"jobs kept under their key whose tracking differs: {len(changed)} (a merge gives the surviving job the "
               "tracking of the entry folded in)")
    out += [f"  {k}: {before.jobs[k]['status']} -> {after.jobs[k]['status']}"
            f"{'' if k in set(map(after.survivor, moved)) else '  (NOT a merge survivor)'}" for k in changed]
    kinds = Counter("took a merged entry's tracking" if "tracking" in f else "cached story check dropped"
                    if "story_evidence" in f else "link" for found in info.values() for f in found)
    out.append(f"notes that lose nothing of yours: {len(info)} job(s): {dict(kinds)}")
    out += [f"  {k}: {'; '.join(v)}" for k, v in info.items() if any("link" in f or "tracking" in f for f in v)]
    out += ["", "tracked jobs that were merged:"]
    for key in moved:
        out += _show(before, after, key)
    if companies:
        out += ["", f"applications at {', '.join(companies)}:"]
        for key in apps:
            if any(c.lower() in str(before.jobs[key]["name"]).lower() for c in companies):
                out += _show(before, after, key)
    return "\n".join(out), len(lost)


def unpack(source: Path, into: Path | None) -> Path:
    """A data folder as it is; a backup archive unpacked into a new folder (its database and packages only)."""
    if source.is_dir():
        return source
    where = Path(tempfile.mkdtemp(prefix="jobwatch-compare-", dir=into))
    with tarfile.open(source) as tar:
        for member in tar:
            if member.name == "state.db" or member.name.split("/")[0] in ("packages", "covers"):
                tar.extract(member, where, filter="data")
    return where


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jobwatch.mergecheck", description=__doc__.split("\n")[0])
    ap.add_argument("-c", "--config", help="the watchlist (review needs it)")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("review", help="both sides of each pair the merge would make")
    p.add_argument("--sample", type=int, default=30, help="plain portfolio copies to show in full")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--key", action="append", default=[], help="only the pairs with this key")
    p = sub.add_parser("compare", help="what a state after a merge lost of the state before")
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--into", type=Path, help="where archives are unpacked, each in a new folder")
    p.add_argument("--covers", type=Path, help="the covers folder of BEFORE, when it's an older archive with none")
    p.add_argument("--company", action="append", default=[], help="also show every application at this company")
    args = ap.parse_args(argv)
    if args.command == "review":
        cfg = config.load(args.config)
        store = Store(cfg.state, read_only=True)
        try:
            print(review(cfg, store, args.sample, args.seed, tuple(args.key)))
        finally:
            store.close()
        return 0
    before = State(unpack(args.before, args.into), args.covers)
    after = State(unpack(args.after, args.into))
    text, lost = compare(before, after, tuple(args.company))
    print(text)
    return 1 if lost else 0


if __name__ == "__main__":
    sys.exit(main())
