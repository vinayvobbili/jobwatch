"""Keywords you already confirmed go on a tailored resume by themselves (setting ats.auto_add: facts).

A keyword scanner matches words literally, so a keyword you confirmed (resume-kit's terms.yaml) that the posting asks
for has to be printed to count, and a click on each is busywork. When the setting is on, tailor.tailor ends with `run`:
each such missing keyword goes on the version's Key skills line (tailor.add_term, with nothing to confirm it with, so
nothing is written to terms.yaml).

jobwatch never confirms a keyword by itself. A word in a fact can mean something else there (a product's name, another
company's "compatible" API), so a new keyword a fact says in the same words waits for your one click, the fact shown.
Also never added by itself: a keyword with a limit (a personal project, coursework: the line prints the keyword alone),
a nice-to-have past the line's cap of 8 (resume-kit says so in its plan; a must-have always goes on), and one you took
off again. Each one added is kept here, with its evidence, so the check can list it with an Undo (`undo`; the Undo is
act's "remove"). Kept beside the store: ats-auto.json.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import atsterms, filelock, tailor
from .config import Config
from .store import Store

FILE = "ats-auto.json"
LITERAL = ("same words", "confirmed")  # evidence that says the keyword itself; "other words" is a reading
STUFFING = "stuffing"                   # resume-kit's plan note once the line holds terms.CAP
SHOWN = ("how", "where", "text")


def literal(m: dict) -> bool:
    """A missing keyword that your facts back in the same words (or that you confirmed), with no limit on it."""
    ev = m.get("evidence") or []
    return m.get("sort") == atsterms.SUPPORTED and bool(ev) and all(e["how"] in LITERAL for e in ev) \
        and not m.get("limit")


def yours(m: dict) -> bool:
    """A literal keyword you confirmed yourself: the only kind added without a click."""
    return literal(m) and all(e["how"] == "confirmed" for e in m["evidence"])


def _path(store: Store) -> Path:
    return Path(store.path).parent / FILE


def _load(store: Store) -> dict:
    try:
        data = json.loads(_path(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(store: Store, data: dict) -> None:
    filelock.write_json(_path(store), data)


def kept(store: Store, key: str) -> dict:
    """{added: [{term, for, evidence, at}], undone: [term key, ...]} of one job."""
    row = _load(store).get(key)
    row = row if isinstance(row, dict) else {}
    return {"added": [a for a in row.get("added", []) if isinstance(a, dict)], "undone": list(row.get("undone", []))}


def listed(store: Store, key: str, found: list[dict]) -> list[dict]:
    """What was added by itself to this job that the resume still prints (`found`: the check's found keywords)."""
    now = {atsterms._key(f["term"]) for f in found}
    return [a for a in kept(store, key)["added"] if atsterms._key(a["for"]) in now]


def _put(store: Store, key: str, row: dict) -> None:
    with filelock.locked(_path(store)):  # one file for every job: Prepares running at once take turns
        data = _load(store)
        data[key] = row
        _save(store, data)


def undo(store: Store, key: str, term: str) -> bool:
    """The term (as added, or as the posting names it) was taken off: remember it, so it is not added by itself again,
    also when a click had put it on (it is confirmed now). Whether it was one added by itself."""
    row, k = kept(store, key), atsterms._key(term)
    hit = [a for a in row["added"] if k in (atsterms._key(a["term"]), atsterms._key(a["for"]))]
    row["added"] = [a for a in row["added"] if a not in hit]
    row["undone"] = sorted({*row["undone"], k, *(atsterms._key(a["term"]) for a in hit)})
    _put(store, key, row)
    return bool(hit)


def allow(store: Store, key: str, term: str) -> None:
    """You added it yourself again: it may be added by itself on a later build."""
    row, k = kept(store, key), atsterms._key(term)
    if k in row["undone"]:
        row["undone"].remove(k)
        _put(store, key, row)


def _room(plan: dict | None, must: bool = False) -> bool:
    """resume-kit can print the keyword: it gave a plan, with no limit, and the line is not past its cap. The cap holds
    back only the nice-to-haves: a must-have always goes on the line (resume-kit's rule, in its draft and its build)."""
    note = str(plan.get("note") or "") if plan else ""
    return bool(plan) and not plan.get("error") and not plan.get("limit") \
        and (must or STUFFING not in note) and "already says" not in note


def run(cfg: Config, store: Store, key: str) -> list[dict]:
    """Add each missing keyword you already confirmed, within the line's cap, while the setting is on. Returns
    [{term, for, evidence}] added. A keyword resume-kit refuses (page target, fact check) is left for you."""
    if cfg.ats_auto_add != "facts":
        return []
    from . import ats  # ats imports tailor, which imports this
    job, _ = store.find(key)
    try:
        now = ats.check(cfg, store, job.key, general=False)
    except ValueError:
        return []
    row = kept(store, job.key)
    todo = [m for m in now["missing"]
            if yours(m) and not {atsterms._key(m["add"]), atsterms._key(m["term"])} & set(row["undone"])]
    done: list[dict] = []
    while todo:
        asks = [{"term": m["add"], "near": next((e["id"] for e in m["evidence"] if e["id"]), "")} for m in todo]
        try:
            plans = tailor.plan_terms(cfg, store, job, asks)
        except tailor.TailorError:
            break
        m = next((m for m in todo if _room(plans.get(m["add"]), m.get("kind") == "must")), None)
        if not m:
            break  # the rest are past the cap, limited or already printed
        todo.remove(m)
        try:
            tailor.add_term(cfg, store, job.key, m["add"])  # no backed_by, no said: nothing gets confirmed here
        except tailor.TailorError:
            continue
        at = datetime.now().astimezone().isoformat(timespec="seconds")
        done.append({"term": m["add"], "for": m["term"], "at": at,
                     "evidence": [{k: e.get(k, "") for k in SHOWN} for e in m["evidence"]]})
    if done:
        row["added"] = [*[a for a in row["added"] if a["term"] not in {d["term"] for d in done}], *done]
        _put(store, job.key, row)
    return done
