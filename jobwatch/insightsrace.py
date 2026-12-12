"""Insights' race card: cumulative counts per week for each group, which the page plays as a bar chart race (bars
that grow and overtake each other week by week). Worked out from insights' rows; nothing is fetched or asked.

race(rows) gives every week from the first application's Monday to the last one's, and for each thing counted
(applications sent, reached a person) and each grouping (where the job was found, kind of work, company) the groups
that are ever in the top TOP, each with its running total per week, and `rest`, what the others add up to (the page
draws it as an "Others" bar). Counts go by the week applied, as the rest of the
tab does. A value that says a fact is missing ("unknown") is left out of the race and counted in `left_out`.
"""

from __future__ import annotations

from datetime import date, timedelta

TOPS = (5, 8, 12, 20)  # how many bars the page can show; the data keeps the groups ever in the biggest
TOP = TOPS[-1]
SHOW = 8  # shown to begin with
WHO = 40  # applications named per group, newest; enough for a bar's tooltip at most weeks without a big payload
COUNTS = (("applied", "Applications sent"), ("reached", "Reached a person"))
GROUPS = (("found", "Board / source"), ("domain", "Role kind"), ("company", "Company"))
MISSING = {"", "unknown", "not recorded", "not known"}


def _monday(day: str) -> date:
    d = date.fromisoformat(day[:10])
    return d - timedelta(days=d.weekday())


def counted(r: dict, what: str) -> bool:
    """Whether a row (marked by insights.mark) counts toward `what`, an id from COUNTS."""
    return what == "applied" or r.get("side") == "reached"


def series(rows: list[dict], weeks: list[date], what: str, field: str, top: int = TOP) -> tuple[list[dict], int]:
    """([{name, n: running total per week, who}] for the groups ever in the top `top`, biggest at the end first; ties
    by name), how many counted rows had no value for `field`, and `rest`: {total: the running total of every group
    per week, events: [[name, week, how many]] for the groups never in the top}. The page's "Others" is the total less
    the bars on show, and lists the rest from those events."""
    at = {w: i for i, w in enumerate(weeks)}
    per: dict[str, list[int]] = {}
    who: dict[str, list[list]] = {}
    missing = 0
    for r in rows:
        if not r.get("applied") or not counted(r, what):
            continue
        name = str(r.get(field) or "").strip()
        if name.lower() in MISSING:
            missing += 1
            continue
        week = at[_monday(r["applied"])]
        per.setdefault(name, [0] * len(weeks))[week] += 1
        who.setdefault(name, []).append([week, r.get("company") or "", r.get("title") or "", r["applied"]])
    running = {name: [sum(n[:i + 1]) for i in range(len(n))] for name, n in per.items()}
    ever = set()
    for i in range(len(weeks)):
        ranked = sorted((name for name in running if running[name][i]), key=lambda name: (-running[name][i], name))
        ever.update(ranked[:top])
    order = sorted(ever, key=lambda name: (-running[name][-1], name))
    rest = {"total": [sum(r[i] for r in running.values()) for i in range(len(weeks))],
            "events": [[name, w, c] for name in sorted(per) if name not in ever for w, c in enumerate(per[name]) if c]}
    return [{"name": name, "n": running[name], "who": _who(who[name])} for name in order], missing, rest


def _who(entries: list[list]) -> list[list]:
    """[[week, company, title]] of a group's WHO newest applications, oldest first (the page lists, for the week it
    shows, the newest of those up to then; `n` says how many there are in all)."""
    newest = sorted(entries, key=lambda e: (e[3], e[1]), reverse=True)[:WHO]
    return [e[:3] for e in reversed(newest)]


def race(rows: list[dict], top: int = TOP) -> dict:
    """The race card's data: {weeks, top, counts, groups, series: {count: {group: [...]}}, left_out: {count:
    {group: n}}}."""
    days = sorted(r["applied"] for r in rows if r.get("applied"))
    weeks: list[date] = []
    if days:
        at, last = _monday(days[0]), _monday(days[-1])
        while at <= last:
            weeks.append(at)
            at += timedelta(days=7)
    out: dict = {"weeks": [w.isoformat() for w in weeks], "top": top,
                 "counts": [{"id": k, "label": label} for k, label in COUNTS],
                 "groups": [{"id": k, "label": label} for k, label in GROUPS], "series": {}, "left_out": {},
                 "rest": {}, "show": SHOW, "tops": list(TOPS)}
    for what, _ in COUNTS:
        out["series"][what], out["left_out"][what], out["rest"][what] = {}, {}, {}
        for field, _ in GROUPS:
            got = series(rows, weeks, what, field, top)
            out["series"][what][field], out["left_out"][what][field], out["rest"][what][field] = got
    return out
