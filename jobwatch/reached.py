"""How far each application got in the interview process, and what says so: for "who interviewed me and then said no?".

Nothing is guessed. An application reached an interview stage when one of these is on record, and each one found is
kept as a line of evidence next to the result:
  status history   it was marked screening, interviewing or offer (store.status_history: kept from the day it was
                   started; an application from before has only the stage it was at then)
  rounds done      interview rounds marked done (timeline: the Details dialog, `jobwatch rounds`)
  rounds scheduled a round with a day that isn't marked done (shown as such: it may or may not have been held)
  notes            dated History lines that say a round was held (timeline.infer: proposed, never written)

The furthest stage is the latest kind of round among the rounds done and the rounds the notes say were held, by
RANK (the kinds jobwatch already has, rounds.ROUNDS). Evidence that names no round (a screening status, a round
scheduled and never marked done) puts the application at "unknown": it did get somewhere, but how far can't be said.
An application with no evidence at all is "none": nothing is recorded, which is not the same as no interview."""

from __future__ import annotations

from datetime import date, datetime

from . import rounds, timeline
from .localday import local_day

LADDER = ("screening", "interviewing", "offer")  # the statuses that say an interview stage was reached
OTHER = "other"  # a round of no known kind
UNKNOWN, NONE = "unknown", "none"
# Round kinds, the earliest in a process first: the furthest stage is the last of these among the rounds held.
RANK = (OTHER, "informal", "recruiter_screen", "coding_assessment", "hiring_manager", "technical", "system_design",
        "panel", "hr", "executive", "offer_call")
LABELS = {**{k: rounds.label(k) for k in rounds.ROUNDS}, OTHER: "Other interview or call",
          UNKNOWN: "Unknown stage", NONE: "No interview yet"}
HELP = {**timeline.KIND_HELP, OTHER: timeline.KIND_HELP[""],
        UNKNOWN: "Evidence of an interview stage (a screening or interviewing status, or a round that was never marked "
                 "done) but no round held, so how far it got isn't known. Add its rounds in Timeline.",
        NONE: "Nothing recorded: no interview status, round or note. If you did interview, add the round in Timeline."}


def stages() -> list[dict]:
    """Every stage a result can be at, in the order the page lists them (RANK, then unknown, then none)."""
    return [{"id": k, "label": LABELS[k], "help": HELP[k]} for k in (*RANK, UNKNOWN, NONE)]


def day_text(value: str, today: date) -> str:
    """11/20 for a day this year, 11/20/25 for another year."""
    d = date.fromisoformat(value)
    return f"{d.month}/{d.day}" if d.year == today.year else f"{d.month}/{d.day}/{d:%y}"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _kind(r: dict) -> str:
    return r.get("kind") or OTHER


def find(store, rows: list[tuple], today: date | None = None, now: datetime | None = None) -> dict[str, dict]:
    """For the applications in `rows` ((job, record) pairs) that show evidence of an interview stage, by key: the
    furthest `stage` (a round kind, "other", or "unknown"), `rounds` (held: done, and per the notes), `ended` (the
    day the current status was set), `last` (the latest day among the evidence) and `evidence` (the lines saying
    why, in the order found)."""
    today, now = today or date.today(), now or datetime.now()
    keys = [j.key for j, _ in rows]
    history, stored = store.status_history(keys), store.rounds_for(keys)
    deleted = store.declined_rounds(keys, "deleted")  # a round the person deleted: its line is no evidence
    noted = timeline.counted_elsewhere(store, rows, {  # a call another application records isn't held twice
        j.key: timeline.new_proposals(rec, stored.get(j.key, []), today, deleted.get(j.key, [])) for j, rec in rows})
    out: dict[str, dict] = {}
    for job, rec in rows:
        evidence, held, days, seen = [], [], [], set()
        for h in history.get(job.key, []):  # each stage the first time it was set
            if h["status"] in LADDER and h["status"] not in seen:
                seen.add(h["status"])
                days.append(on := local_day(h["at"]))
                evidence.append(f"{h['status']} {day_text(on, today)}")
        mine = stored.get(job.key, [])
        done = [r for r in mine if r["state"] == "done" and r["day"]]
        if done:
            held += done
            days += [r["day"] for r in done]
            evidence.append("rounds done: " + ", ".join(
                f"{(LABELS[r['kind']] if r['kind'] else 'interview').lower()} {day_text(r['day'], today)}"
                for r in done))
        for r in (r for r in mine if r["state"] == "scheduled" and r["day"]):
            days.append(r["day"])
            evidence.append(f"{timeline.label(r['kind'])} scheduled {day_text(r['day'], today)}, not marked done"
                            + (" (its time had passed)" if timeline.held(r, now) else ""))
        if told := noted[job.key]:
            held += told
            days += [r["day"] for r in told]
            shown = [f"{timeline.label(r['kind'])} {day_text(r['day'], today)}" for r in told[:2]]
            more = f" (+{len(told) - 2} more)" if len(told) > 2 else ""
            evidence.append("notes say held: " + ", ".join(shown) + more)
        if not days:
            continue
        out[job.key] = {"key": job.key, "company": job.display_company, "title": job.title,
                        "status": rec["status"], "ended": local_day(rec.get("status_at")),
                        "stage": max((_kind(r) for r in held), key=RANK.index) if held else UNKNOWN,
                        "rounds": len(held), "last": max(days), "evidence": evidence}
    return out


def stage_of(found: dict[str, dict], key: str) -> str:
    """The stage of an application: its entry's, or "none" when `find` found no evidence for it."""
    return found[key]["stage"] if key in found else NONE


def line(e: dict, today: date | None = None) -> str:
    """One application as one line: when it ended, its status, the furthest stage, rounds, company: title, evidence."""
    today = today or date.today()
    rounds_text = _plural(e["rounds"], "round") if e["rounds"] else "no rounds"
    return (f"{day_text(e['ended'], today) if e['ended'] else '?':<9}{e['status']:<10}{LABELS[e['stage']]:<24}"
            f"{rounds_text:<10} {e['company']}: {e['title']}  [{'; '.join(e['evidence'])}]")
