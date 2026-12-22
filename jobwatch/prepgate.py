"""The bar a packet passes before it counts as ready (`prepare.ats_floor`, default 70): the share of the posting's real
keywords (atsterms.py leaves out what it ignores, boilerplate.py the scam and legal text) that the tailored resume's
text shows. It is Prepare's "gate" step, right after the keyword check, live and in the overnight batch alike.

Below the bar it does, in order, only what keeps the resume true:
1. adds the missing keywords you already confirmed (atsauto.run: your own words, never one you didn't confirm);
2. at most once per resume, rebuilds the resume with a note naming the missing keywords your facts already show
   (resumeredo.py: a note only picks, orders and rewords confirmed facts, it is never a fact). That rebuild is a
   model call, so it runs only while the Claude caps leave room for it (prepbatch.room);
3. still below: the packet "needs work", with the keywords it misses. The overnight run doesn't count it toward the
   ready shelf (prepnight.py) and the Queue shows why. Your click on a keyword, or a redo of your own, can lift it.

What the step found is kept beside the job's letters (FILE), with the fingerprint of the resume it judged, so a later
build is judged again. The final check runs after it and may change the resume: it puts your confirmed keywords back
and `recheck` measures the resume again, so the verdict is never the one of a resume that is gone. No ATS has a
keyword cutoff: the bar is your own standard for a packet worth sending.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import atsauto, atsterms, callbook, cover, filelock, prepare, prepbatch, resumeredo, tailor
from .autofill import resume_for
from .config import Config
from .store import Store

FILE = "gate.json"
REDO_SHARE = 0.5   # a redo's cost as a share of a whole packet's, for the cap check before it
SHOWN = 8          # missing keywords named on the Queue
BACKED = (atsterms.SUPPORTED, atsterms.JUDGED)  # a fact shows these: a rebuild may bring that fact forward


def percent(check: dict | None) -> int | None:
    """The share of real keywords found (0-100) of an ATS check (ats.check or prepare.saved_ats), None for none."""
    if not check or not check.get("total"):
        return None
    return round(100 * (check.get("found_n") or 0) / check["total"])


def _passes(floor: int, check: dict | None) -> bool:
    got = percent(check)
    return not floor or got is None or got >= floor


def _path(store: Store, key: str) -> Path:
    return cover.folder_of(store, key) / FILE


def kept(store: Store, key: str) -> dict:
    """What the gate last found for a job: {at, resume, floor, percent, passed, missing, added, redo, why}; {}."""
    try:
        got = json.loads(_path(store, key).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _keep(store: Store, key: str, row: dict) -> dict:
    path = _path(store, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    filelock.write_json(path, row)
    return row


def _resume(cfg: Config, store: Store, key: str) -> str:
    job, _ = store.find(key)
    return prepare.file_digest(resume_for(cfg, store, job))


def state(cfg: Config, store: Store, key: str) -> dict | None:
    """For the Queue: {passed, percent, floor, missing, why} of the job's resume as it is now; None when there is no
    bar, no keyword check, or the check passes (nothing to say)."""
    floor = cfg.prepare.ats_floor
    if not floor:
        return None
    job, _ = store.find(key)
    saved = prepare.saved_ats(cfg, store, job)
    if _passes(floor, saved):
        return None
    row = kept(store, key)
    same = row.get("resume") == _resume(cfg, store, key)
    missing = row["missing"] if same and row.get("missing") else \
        [m["term"] for m in (saved or {}).get("missing", [])][:SHOWN]
    return {"passed": False, "percent": percent(saved), "floor": floor, "missing": missing,
            "why": row.get("why", "") if same else ""}


def needs_work(gate: dict) -> str:
    """The line a packet under the bar gets: "Needs work: 58% of the keywords (bar 70%), missing Terraform, Go"."""
    pct = f"{gate['percent']}% of the keywords" if gate.get("percent") is not None else "the keywords"
    miss = ", missing " + ", ".join(gate["missing"][:4]) if gate.get("missing") else ""
    return f"Needs work: {pct} (bar {gate['floor']}%){miss}"


def passes(cfg: Config, store: Store, key: str) -> bool:
    """Whether a job's packet meets the bar now (no bar, or no keyword check to judge by, passes)."""
    return state(cfg, store, key) is None


def missing(cfg: Config, store: Store, key: str) -> bool:
    """The gate has not judged the resume the job has now (Prepare's "Do what's missing")."""
    if not cfg.prepare.ats_floor:
        return False
    row = kept(store, key)
    return row.get("resume") != _resume(cfg, store, key) or row.get("floor") != cfg.prepare.ats_floor


def _redo_room(cfg: Config, store: Store) -> str:
    """Why the caps leave no room for a rebuild now; "" when they do."""
    left, why, _ = prepbatch.room(cfg, store)
    need = prepbatch.quote(store, 1, batch=callbook.active() is not None)["each"] * REDO_SHARE
    return "" if left >= need else (why or f"the Claude caps leave ${left:.2f} today, under the ${need:.2f} a rebuild "
                                           "takes")


def note(terms: list[str]) -> str:
    """The rebuild's note: bring forward the facts that already show these keywords, in the posting's words."""
    return ("Where my confirmed facts already show these, bring those facts forward and use the posting's words for "
            f"them: {', '.join(terms)}. Leave out any my facts don't show.")


def _record(cfg: Config, store: Store, key: str, got: dict, added: list[str], redo: str, why: str) -> dict:
    """Keep the verdict on the resume as it is now (FILE): the row kept."""
    floor = cfg.prepare.ats_floor
    ok, pct = _passes(floor, got), percent(got)
    return _keep(store, key, {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"), "resume": _resume(cfg, store, key),
        "floor": floor, "percent": pct, "passed": ok, "added": added, "redo": redo,
        "missing": [] if ok else [m["term"] for m in got["missing"]][:SHOWN], "why": "" if ok else why})


def recheck(cfg: Config, store: Store, key: str) -> dict:
    """After the final check changed the resume (prepcheck.py: a summary put right, a bullet swapped, a line dropped
    can take keywords out with it): measure it again, so the keyword count the job keeps and the bar's verdict are
    the resume's as it is now, not the one the check replaced. Never a rebuild here: it would undo the check's fixes.
    {found, total, percent, passed} (passed: True with no bar). Raises what ats.check raises."""
    from . import ats
    got = ats.check(cfg, store, key, wait=True, general=False)
    passed = True
    if cfg.prepare.ats_floor:
        before = kept(store, key)
        why = before.get("why") or "the final check's fixes took keywords out"
        passed = _record(cfg, store, key, got, list(before.get("added") or []), before.get("redo", ""), why)["passed"]
    return {"found": got.get("found_n") or 0, "total": got.get("total") or 0, "percent": percent(got),
            "passed": passed}


def run(cfg: Config, store: Store, key: str) -> str:
    """The gate step: a few words on where the packet stands. Raises what ats.check raises (ValueError) and
    callbook.Deferred in a batch: the step runs again, and a rebuild already started goes on, never starts twice."""
    from . import ats  # ats imports tailor, which imports atsauto
    floor = cfg.prepare.ats_floor
    if not floor:
        return "No bar set"
    before = kept(store, key)
    digest = _resume(cfg, store, key)
    redo = before.get("redo", "") if before.get("resume") == digest or before.get("redo") == "started" else ""
    got = ats.check(cfg, store, key, wait=True, general=False)
    added: list[str] = list(before.get("added") or []) if redo else []
    if not _passes(floor, got):
        if done := atsauto.run(cfg, store, key):
            added += [d["term"] for d in done]
            got = ats.check(cfg, store, key, wait=True, general=False)
    why = ""
    if not _passes(floor, got) and redo != "done":
        terms = [m["term"] for m in got["missing"] if m.get("sort") in BACKED]
        if not terms:
            why = "no fact you confirmed shows the missing keywords, so a rebuild can't add them"
        elif redo != "started" and (why := _redo_room(cfg, store)):
            why = f"not rebuilt: {why}"
        else:
            _keep(store, key, {**before, "redo": "started", "added": added})
            try:
                resumeredo.redo(cfg, store, key, note(terms[:SHOWN]))
            except tailor.TailorError as e:
                why = f"the rebuild didn't finish: {e}"
            redo = "done"
            got = ats.check(cfg, store, key, wait=True, general=False)
    row = _record(cfg, store, key, got, added, redo, why)
    ok, pct = row["passed"], row["percent"]
    if pct is None:
        return "The posting names no keywords: nothing to hold it to"
    if ok:
        return f"Ready: {pct}% of the keywords (bar {floor}%)" + (f", {len(added)} added" if added else "")
    return f"Needs work: {pct}% of the keywords, under {floor}%; missing " + ", ".join(row["missing"][:4])
