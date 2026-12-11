"""What in a recruiter's words can be read as a base pay. A sign-on, a bonus, equity or a make-whole payment is no
base: its figure is taken out before comps.amount reads the rest, so "base 180K, sign-on 25K" is 180K and "a 25K
make-whole" is no pay at all."""

from __future__ import annotations

import re

_OTHER = re.compile(r"\b(?:sign(?:ing)?[\s-]?on|signing|bonus(?:es)?|make[\s-]?(?:\w+\s+){0,2}whole|made\s+whole|"
                    r"buy[\s-]?out|retention|relocation|one[\s-]time|equity|stock|rsus?|grant)\b", re.I)
_BASE = re.compile(r"\b(?:base|salary)\b", re.I)
_NUM = r"\$?\d[\d,]*(?:\.\d+)?\s*(?:[kK](?![A-Za-z]))?"
_FIG = rf"{_NUM}(?:\s*(?:-|–|—|\bto\b)\s*{_NUM})?"
# the figure said to be the base: "base of 180K", "salary: 170-190K", "180K base"
_TIED = re.compile(rf"\b(?:base|salary)(?:\s+(?:pay|salary|range|is|of|at|around|about|up\s+to|target))*"
                   rf"\s*[:=~]?\s*{_FIG}|{_FIG}\s+(?:in\s+)?(?:base|salary)\b(?!\s+bonus)", re.I)
# a figure with no word saying what it is: "about 25K"
_BARE = re.compile(rf"(?:(?:about|around|roughly|approximately|approx\.?|~|of|is|it'?s|would\s+be|which\s+is|"
                   rf"likely|up\s+to|nearly|so)\s*)*{_FIG}(?:\s+total)?[.!]?", re.I)
_SENTENCE = re.compile(r"(?<!approx\.)(?<=[.!?;])\s+|\n+")
_PART = re.compile(r",\s+|\s*[()+&]\s*|\s+(?:plus|and|with|but)\s+", re.I)
_BACK = re.compile(r"(?:to|as|for)\b", re.I)  # "25K, to make you whole": the words after say what the figure was


def base_words(text: str | None) -> str:
    """`text` without the figures that are a sign-on, bonus, equity or make-whole rather than a base. Text that
    names none of those comes back as it is."""
    text = text or ""
    if not _OTHER.search(text):
        return text
    parts = [p.strip() for s in _SENTENCE.split(text) for p in _PART.split(s) if p.strip()]
    names = [bool(_OTHER.search(p)) for p in parts]
    figures = [bool(re.search(r"\d", p)) for p in parts]
    kept = []
    for i, part in enumerate(parts):
        if names[i]:
            kept += [m.group(0) for m in _TIED.finditer(part)]
            continue
        if _BARE.fullmatch(part):
            before = i > 0 and names[i - 1] and not figures[i - 1]
            after = i + 1 < len(parts) and names[i + 1] and not figures[i + 1] and _BACK.match(parts[i + 1])
            if before or after:
                continue
        kept.append(part)
    return "; ".join(kept)
