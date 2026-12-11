"""A fit score's gaps as a list of single requirements, one per bullet.

fit.gaps is a list, but one entry can join several requirements with " · " (degrees.reconcile writes them that way,
and a scorer may). A page, a prep sheet and the terminal each show a gap on a line of its own, so a joined entry is
split here. The split is only at " · " outside brackets: "Kafka (nice to have, partly)" and "Go (must-have · missing)"
stay whole, and so does a gap with no separator. The page has the same split (splitGap in static/page/card-advice.js);
a test holds the two to the same answers.
"""

from __future__ import annotations

SEPARATOR = " · "  # how a gap string can join several requirements
_OPEN, _CLOSE = "([{", ")]}"


def split_gap(gap: object) -> list[str]:
    """The requirements one gap string names, each trimmed; separators inside brackets don't split, and a part left
    empty by a doubled or trailing separator is dropped. A gap with nothing in it gives []."""
    text = str(gap or "")
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        c = text[i]
        if c in _OPEN:
            depth += 1
        elif c in _CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and text.startswith(SEPARATOR, i):
            parts.append(text[start:i])
            i += len(SEPARATOR)
            start = i
            continue
        i += 1
    parts.append(text[start:])
    return [p.strip() for p in parts if p.strip()]


def gap_items(gaps: object) -> list[str]:
    """Every gap in a fit's list, joined entries split, in order and without repeats."""
    seen: dict[str, None] = {}
    for gap in gaps or []:  # type: ignore[union-attr]
        for part in split_gap(gap):
            seen.setdefault(part)
    return list(seen)
