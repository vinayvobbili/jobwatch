"""The line proposed for a missing keyword a fact shows (atsjudge.py): kept only when it is drawn from that fact.

A model reading your facts may offer a short line saying how a keyword is true of you ("Ran an on-prem LLM inference
fleet with failover across hosts"). One click adds the keyword with that line as your confirmation (kept in
resume-kit's terms.yaml as your words for it), so the line may say nothing the fact doesn't: every name and figure in
it is the fact's (its role and employer included) or the keyword's, and so is every other word but the little ones a
sentence needs and the plain verbs of doing (a word counts when it shares its stem with one of theirs: "lifting" for
"lifted"). A line that says more, runs long, or trips one of your guardrails is dropped, and the fact's own quoted
words stand in for it.
"""

from __future__ import annotations

from .scorecontext import _COMMON, Vocabulary, _tokens, _trips

MAX_CHARS = 200
STEM = 5          # letters two stems share to count as one ("automate", "automated", "automation")
_SUFFIXES = ("ations", "ation", "ings", "ing", "ers", "er", "ed", "es", "s", "ly")
# Words a line about your own work may add to the fact's: the glue of a sentence and the plain verbs of doing (a
# fact's "Run" is a line's "Ran"), never a claim of their own.
_GLUE = frozenset("""across against along am among around be been being can did do does done had has have having is
like many much other per same several should since some such then there via was were will would you your plus
including include includes ran run runs led lead leads built build builds owned own owns made make makes set sets kept
keep keeps used use uses wrote write writes work works worked working""".split())


def _stem(word: str) -> str:
    for s in _SUFFIXES:
        if word.endswith(s) and len(word) - len(s) >= 3:
            return word[:-len(s)]
    return word


def _known(stems: set[str], word: str) -> bool:
    s = _stem(word)
    return s in stems or (len(s) >= STEM and any(t[:STEM] == s[:STEM] for t in stems if len(t) >= STEM))


def drawn_from(wording: str, fact: str, term: str, rules: tuple = ()) -> str:
    """`wording` tidied when it says only what the fact (its text, and its role and employer) and the keyword do,
    else ""."""
    line = " ".join(str(wording or "").split()).strip(" \"'")
    if not line or len(line) > MAX_CHARS or _trips(line, list(rules)):
        return ""
    # a name or a figure the fact doesn't have (the line's first word is capitalized as a verb, not as a name: the
    # word check below still holds it to the fact's words)
    if Vocabulary.of([fact, term]).unknown(line[:1].lower() + line[1:]):
        return ""
    words = _tokens(f"{fact} {term}")
    stems = {_stem(p) for w in words for p in {w.lower(), *w.lower().split("-")} if p}
    for w in _tokens(line):
        low = w.lower()
        if low and low not in _COMMON and low not in _GLUE and not _known(stems, low):
            return ""
    return line
