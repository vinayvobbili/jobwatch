"""Insights' flow card: where the applications went, as a tree of steps the page draws as a Sankey diagram.

Applied splits into reached a person, rejected unseen, still open and withdrawn or closed (rejections' sides). The ones
that reached a person go on to an interview, a final round and an offer (insights.step, how far each got), and at each
step the ones that went no further leave by their status: rejected there, withdrew or the posting closed, or still in
progress. An offer is where a path ends. Every application follows one path from Applied to where it stopped, so a
step's count is the sum of the branches out of it, and the page can open the applications behind any step or branch by
its node id (path).
"""

from __future__ import annotations

SPINE = (("applied", "Applied"), ("screen", "Reached a person"), ("interview", "Interview"),
         ("final", "Final round"), ("offer", "Offer"))  # insights.FUNNEL's steps, in step order
FIRST = (("unseen", "Rejected unseen"), ("open", "Still open"), ("other", "Withdrawn or closed"))
SHOWN = {"screen", "unseen", "open"}  # drawn even when none got there, so the first split always reads the same
EXITS = ("rejected", "withdrawn", "waiting")
REJECTED = {"screen": "Rejected after a screen", "interview": "Rejected after interviews",
            "final": "Rejected after the final"}
EXIT_LABEL = {"withdrawn": "Withdrew or closed", "waiting": "Still in progress"}
NAMES = 8  # applications named in a node's tooltip (the newest); its n says how many there are in all


def exit_of(r: dict) -> str:
    """How an application that reached a person stopped where it did: rejected, withdrawn (or the posting closed) or
    waiting (still screening or interviewing)."""
    return "rejected" if r["status"] == "rejected" else "withdrawn" if r["status"] in ("withdrawn", "closed") \
        else "waiting"


def path(r: dict) -> list[str]:
    """The node ids an application passes, from applied to where it stopped (needs insights.mark's side and step)."""
    if not r["step"]:
        return ["applied", r["side"] if r["side"] != "reached" else "open"]
    spine = [key for key, _ in SPINE[:r["step"] + 1]]
    return spine if r["step"] == len(SPINE) - 1 else [*spine, f"{spine[-1]}-{exit_of(r)}"]


def who(rows: list[dict], cap: int = NAMES) -> list[list[str]]:
    """[[company, title]] of the `cap` most recently applied rows, newest first, for a tooltip that says which ones."""
    newest = sorted(rows, key=lambda r: (r.get("applied") or "", r.get("company") or ""), reverse=True)
    return [[r.get("company") or "", r.get("title") or ""] for r in newest[:cap]]


def _label(node: str) -> str:
    step, _, how = node.partition("-")
    return REJECTED[step] if how == "rejected" else EXIT_LABEL[how]


def flow(rows: list[dict]) -> dict:
    """{nodes: [{id, label, col, kind, parent, n, who}], links: [{source, target, n}], total}: the spine (applied to
    offer; who is [[company, title]] of the newest few in a node) and the first split always, the exits further on
    only when some application took them; each column's nodes in the order drawn, the step that goes on first. A
    node's n is the applications whose path passes it; a link's n is its target's (every node but applied has one
    way in)."""
    paths = [r.get("path") or path(r) for r in rows]
    count: dict[str, int] = {}
    for p in paths:
        for node in p:
            count[node] = count.get(node, 0) + 1
    nodes = [{"id": "applied", "label": "Applied", "col": 0, "kind": "applied", "parent": None, "n": len(rows)}]
    for col, (key, label) in enumerate(SPINE[1:], start=1):
        before = SPINE[col - 1][0]
        nodes.append({"id": key, "label": label, "col": col, "kind": "step", "parent": before, "n": count.get(key, 0)})
        if col == 1:
            nodes += [{"id": side, "label": label, "col": 1, "kind": side, "parent": "applied", "n": count.get(side, 0)}
                      for side, label in FIRST if side in SHOWN or count.get(side)]
        else:
            outs = [(f"{before}-{how}", how) for how in EXITS if count.get(f"{before}-{how}")]
            at = col + 1 if col == len(SPINE) - 1 else col  # past the offer's column, so it never reads as under Offer
            nodes += [{"id": node, "label": _label(node), "col": at, "kind": how, "parent": before, "n": count[node]}
                      for node, how in outs]
    for n in nodes:
        n["who"] = who([r for r, p in zip(rows, paths, strict=True) if n["id"] in p])
    links = [{"source": n["parent"], "target": n["id"], "n": n["n"]} for n in nodes if n["parent"]]
    return {"nodes": nodes, "links": links, "total": len(rows)}
