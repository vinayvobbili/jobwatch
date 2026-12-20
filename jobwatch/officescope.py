"""Office-time wording that is about other roles: a company-wide policy ("a flexible hybrid environment for our
office-based roles") says nothing of the role posted. The patterns that look for office time, and the model's quote of
the posting (arrangement.py), leave such wording out."""

from __future__ import annotations

import re

from .aireading import _plain

_SCOPED = re.compile(
    r"\b(?:office[- ]based|in[- ]office|on-?site|hybrid[- ]eligible)\s+"
    r"(?:roles|positions|jobs|employees|staff|colleagues|workers)\b"
    r"|\b(?:some|certain|other|select|selected|eligible|applicable)\s+(?:of\s+(?:our|the)\s+)?"
    r"(?:roles|positions|jobs)\b", re.I)
_THIS_ROLE = re.compile(r"\b(?:this|the)\s+(?:[\w-]+\s+)?(?:role|position|job)\b", re.I)
_SENTENCE = re.compile(r"[^.;!?\n]+")
# A policy's heading on its own line ("Hybrid Work Model"): the sentence under it says whom it is for.
_HEADING = re.compile(r"\W*(?:[\w&/-]+\s+){0,5}(?:model|environment|policy|work(?:ing)?)\W*", re.I)


def _about_others(sentence: str) -> bool:
    return bool(_SCOPED.search(sentence)) and not _THIS_ROLE.search(sentence)


def _sentences(text: str) -> list[tuple[int, int, str]]:
    """(start, end, the words that say whom it is for) of each sentence; a heading takes the sentence under it."""
    found = [(m.start(), m.end(), m.group(0)) for m in _SENTENCE.finditer(text) if m.group(0).strip(" \t*#_:-•")]
    return [(a, b, f"{s} {found[i + 1][2]}" if i + 1 < len(found) and _HEADING.fullmatch(s) else s)
            for i, (a, b, s) in enumerate(found)]


def scoped(text: str, m: re.Match) -> bool:
    """Whether a pattern's match in the text sits in a sentence about other roles."""
    return any(a <= m.start() < b and _about_others(said) for a, b, said in _sentences(text))


def quote_scoped(quote: str, text: str) -> bool:
    """Whether a quote of the posting is about other roles: by its own words, or by those of every sentence of the
    posting it was taken from (a model may quote only the part before "for our office-based roles")."""
    if _about_others(quote):
        return True
    part = _plain(quote).strip(" .,;:")
    around = [said for _, _, said in _sentences(text or "") if part in _plain(said)]
    return bool(around) and all(map(_about_others, around))
