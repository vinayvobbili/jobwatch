"""Verdicts a fit score downgraded for one quote it couldn't find, though other quotes were found.

The scorer (shortlist-ai) checks each evidence quote against the resume. Up to its 0.3.1 one quote not found
downgraded the whole requirement (met -> partial), even when the model's other quotes for it were real: a paraphrase
("Built a LangGraph multi-agent system" for the resume's "... a LangGraph multi-agent system") turned a met must-have
into a gap. shortlist-ai now drops such a quote and keeps the verdict on the quotes it found, downgrading only a
verdict left with none; scores made before that are put right here, on every read, with no model call and no stored
score changed.

A stored score holds what it takes: each requirement row keeps only the quotes found in the resume (score.
requirement_rows), and the flags say which verdict the quote check downgraded and from what ("'id': evidence not found
in profile (...); downgraded met -> partial"). A downgraded row that still has a quote found gets the model's verdict
back; one with none stays downgraded, so a verdict resting on made-up quotes alone still loses its level. The gaps,
the must-haves count and the flags follow, and so does the number, worked out again by the installed scorer's math
(shortlist_ai.score.score_of, the way recompute.py does it) when the stored verdicts give back the stored score;
otherwise the number is left as it is and the note says so.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

from .gaplist import SEPARATOR, split_gap
from .recompute import _CAPPED, _DOWNGRADED

_MISSING = re.compile(r"^missing must-have: (?P<ids>.+)$")


def downgraded(fit: dict | None) -> bool:
    """Whether a fit's flags hold a downgrade this module could undo: a cheap look before a full read."""
    return any(_DOWNGRADED.match(f) for f in (fit or {}).get("flags") or [])


def _restore(row: dict, was: str) -> dict:
    out = {**row, "verdict": was, "evidence_verified": True}
    if was == "met":  # a met requirement is no gap, so it has no tier (as the scorer makes it)
        out.pop("tier", None)
        out.pop("covered_by", None)
    return out


def _flag(flag: str, restored: dict[str, dict]) -> str | None:
    """A flag as the scorer words it now: a downgrade undone says the quote was dropped; a missing must-have no
    longer missing leaves the list (None when it empties it)."""
    if (m := _DOWNGRADED.match(flag)) and (row := restored.get(m["id"])):
        n = len(row.get("evidence") or [])
        head = flag[:flag.rindex("; downgraded ")]
        return f"{head}; dropped, {row['verdict']} kept on {n} quote{'' if n == 1 else 's'} found"
    if m := _MISSING.match(flag):
        ids = [i for i in (s.strip() for s in m["ids"].split(","))
               if not (i in restored and restored[i]["verdict"] != "not_met")]
        return f"missing must-have: {', '.join(ids)}" if ids else None
    return flag


def _scorer():
    """shortlist-ai's score_of (its verdicts-to-number math), or None when it isn't installed."""
    try:
        from shortlist_ai.score import score_of
    except ImportError:
        return None
    return score_of


def _score(fit: dict, rows: list[dict], flags: list[str]) -> tuple[float, list[str]] | None:
    """The number and cap flags the installed scorer makes of the corrected verdicts; None without shortlist-ai, a
    row that doesn't say whether it is core, or stored verdicts that don't give back the stored score."""
    if (score_of := _scorer()) is None:
        return None
    old = fit.get("requirements") or []
    if not all("core" in r for r in old):
        return None

    def reqs(rs, core=True):
        return [SimpleNamespace(requirement_id=r["id"], kind=r["kind"], verdict=r["verdict"],
                                core=core and bool(r["core"])) for r in rs]

    base, _ = score_of(reqs(old, core=False))
    was = [m["was"] for f in fit.get("flags") or [] if (m := _CAPPED.match(f))]
    before = float(was[0]) if was else fit.get("score")
    if before is None or abs(base - float(before)) > 0.05:
        return None
    judged = {m["id"]: m["was"] for f in flags if (m := _DOWNGRADED.match(f))}
    score, capped = score_of(reqs(rows), judged)
    return score, [f for f in flags if not _CAPPED.match(f)] + capped


def reconcile(fit: dict | None) -> dict | None:
    """The fit with each verdict downgraded only for an unfound quote, beside quotes that were found, given back. A
    copy, with "quotes_dropped": a note per requirement; the fit itself when there is none. Idempotent."""
    if not fit or not fit.get("requirements") or not downgraded(fit):
        return fit
    was = {m["id"]: m["was"] for f in fit.get("flags") or [] if (m := _DOWNGRADED.match(f))}
    restored: dict[str, dict] = {}
    rows = []
    for row in fit["requirements"]:
        rid = row.get("id")
        if rid in was and row.get("evidence") and row.get("verdict") != was[rid]:
            row = restored[rid] = _restore(row, was[rid])
        rows.append(row)
    if not restored:
        return fit
    flags = [f for f in (_flag(f, restored) for f in fit.get("flags") or []) if f is not None]
    musts_met = [r for r in restored.values() if r.get("kind") == "must_have" and r["verdict"] == "met"]
    met_now = {_key(r.get("requirement")) for r in musts_met}
    gaps = []
    for gap in fit.get("gaps") or []:
        if kept := [p for p in split_gap(gap) if _key(p) not in met_now]:
            gaps.append(SEPARATOR.join(kept))
    total = fit.get("must_haves_total") or 0
    out = {**fit, "requirements": rows, "flags": flags, "gaps": gaps,
           "must_haves_met": min(total, (fit.get("must_haves_met") or 0) + len(musts_met))}
    redone = _score(fit, rows, flags)
    if redone:
        out["score"], out["flags"] = redone
    after = "" if redone else " (the score was not made again)"
    out["quotes_dropped"] = [f"{r.get('requirement') or r['id']}: {r['verdict'].replace('_', ' ')} on the quotes "
                             f"found in your resume; a quote not found there was dropped, not counted{after}"
                             for r in restored.values()]
    return out


def _key(text: object) -> str:
    return " ".join(str(text or "").split()).casefold()
