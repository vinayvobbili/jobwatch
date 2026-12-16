"""One job title put through the title filters, for Settings' "Try a title" box and `jobwatch rules --try`: whether a
job with that title shows, and why, in the title's own words.

- Shown: the rule that lets it through, and the words of the title each part of that rule found ("Staff", "Data",
  "Engineer"), so the page can light them up.
- Left out by a word: the word that hides it, and where that word is written: a rule's "but none of" words (a title
  with all of a rule's other words, stopped only by one of those), or the words left out of every title.
- Left out, no rule close: the rule that came closest, and which of its parts found nothing in the title.

The verdict is always the filters' own (titlematch.matches and the patterns as written); the parts only explain it."""

from __future__ import annotations

import re
from collections.abc import Iterable

from . import titlematch
from .plainrules import Flags, Group, parse, view

MOST = 50  # the most titles tried at once


def _parts(pattern: str) -> list[tuple[str, str]] | None:
    """A sentence rule's parts in the order the page shows them (plainrules.view: has, then each "also", then each
    "not"), each as the pattern that finds its words anywhere in a title; None for any other kind of rule."""
    try:
        if view(pattern, "titles")["kind"] != "sentence":
            return None
    except ValueError:
        return None
    items = [it for it in parse(pattern).branches[0].items if not isinstance(it.atom, Flags)][1:]  # after the ^
    conds = []
    while items and isinstance(items[0].atom, Group) and items[0].atom.kind in ("not", "has"):
        conds.append(items.pop(0))
    body = items[1:]  # after the .*
    out = [("has", pattern[body[0].start:body[-1].end])]
    for kind, role in (("has", "also"), ("not", "not")):
        for c in conds:
            if c.atom.kind == kind:
                inner = c.atom.alt.branches[0].items[1:]  # after the condition's own .*
                out.append((role, pattern[inner[0].start:inner[-1].end]))
    return out


def _found(src: str, title: str) -> str | None:
    """The words of the title a part finds, as written in the title; None when it finds none."""
    try:
        m = re.search(src, title, re.I)
    except re.error:
        return None
    return " ".join(m.group(0).split()) if m and m.group(0).strip() else None


def _quoted(words: list[str]) -> str:
    q = [f"“{w}”" for w in words]
    return q[0] if len(q) == 1 else ", ".join(q[:-1]) + " and " + q[-1]


def _no_rule(wanted: list[str], title: str) -> dict:
    """No title rule finds it: the word that stops a rule that has every other word, or the closest rule."""
    best = None  # (parts found, index, missing parts)
    for i, p in enumerate(wanted):
        parts = _parts(p)
        if not parts:
            continue
        found = [_found(src, title) for _, src in parts]
        seek = [k for k, (role, _) in enumerate(parts) if role != "not"]
        if all(found[k] for k in seek):
            stop = next((k for k, (role, _) in enumerate(parts) if role == "not" and found[k]), None)
            if stop is not None:
                return {"shown": False, "why": f"Left out: it has “{found[stop]}”, a word your job titles leave out.",
                        "rule": {"list": "titles", "index": i}, "word": found[stop], "part": stop}
            continue
        n = sum(1 for k in seek if found[k])
        if n and (best is None or n > best[0]):
            stop = next((found[k] for k, (role, _) in enumerate(parts) if role == "not" and found[k]), None)
            best = (n, i, [k for k in seek if not found[k]], stop)
    out = {"shown": False, "why": "Left out: none of your job titles match it.", "rule": None}
    if best:
        out["near"] = {"index": best[1], "missing": best[2], **({"word": best[3]} if best[3] else {})}
    return out


def try_title(filters: dict, title: str) -> dict:
    """One title through the title rules and the words to leave out (the title alone: on Today a posting's text is
    checked too). {shown, why, rule: {list, index} | None}, and as there is one: hits (the title's words that let it
    through), word (the word that hides it) with part (the rule's part it is in), near (the closest rule, its parts that
    found nothing, and a word of the title that rule never shows). why is in plain words, quoting the title's own."""
    title = " ".join((title or "").split())
    if not title:
        raise ValueError("type a job title to try")
    wanted = [p for p in filters.get("titles") or [] if isinstance(p, str)]
    hit = next((i for i, p in enumerate(wanted) if titlematch.matches(p, title)), None)
    if wanted and hit is None:
        return _no_rule(wanted, title)
    for key, what in (("exclude_titles", "Leave out titles with"), ("exclude_text", "Leave out postings that mention")):
        for i, p in enumerate(filters.get(key) or []):
            if m := re.search(p, title, re.I):
                said = " ".join(m.group(0).split()) or title
                return {"shown": False, "why": f"Left out: it has “{said}” ({what}).",
                        "rule": {"list": key, "index": i}, "word": said}
    if hit is None:
        return {"shown": True, "why": "Shown: you haven't named any job titles, so every title passes.", "rule": None}
    p = wanted[hit]
    rule = {"list": "titles", "index": hit}
    if parts := _parts(p):
        hits = [w for role, src in parts if role != "not" and (w := _found(src, title))]
        hits.sort(key=lambda w: title.lower().find(w.lower()))  # in the title's order
        if hits:
            return {"shown": True, "why": f"Shown: it has {_quoted(hits)} (Job titles).", "rule": rule, "hits": hits}
    written = re.search(titlematch.exact(p), title, re.I)
    if written and written.group(0).strip():
        said = " ".join(written.group(0).split())
        return {"shown": True, "why": f"Shown: it has “{said}” (Job titles).", "rule": rule, "hits": [said]}
    words = view(p, "titles")["text"]
    return {"shown": True, "why": f"Shown: it has the words of “{words}”, in another order (Job titles).", "rule": rule}


def try_titles(filters: dict, titles: Iterable[str]) -> list[dict]:
    """Several titles (one per line, pasted) tried at once: each one's try_title, with its title; blank lines
    skipped."""
    out = []
    for t in titles:
        t = " ".join(str(t or "").split())
        if t:
            out.append({"title": t, **try_title(filters, t)})
        if len(out) >= MOST:
            break
    if not out:
        raise ValueError("type a job title to try")
    return out
