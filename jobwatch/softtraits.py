"""Requirements that are personality traits, not skills: a fit score can't judge them, so they never count.

A posting lists "Positive mindset and can-do attitude", "Self-starter", "Team player", "Strong communication skills",
"Passion for AI". A resume has no line that shows one, so the scorer rated each not met and it landed in the Gaps row,
dragging the must-haves count down for nothing the candidate could fix. Two layers keep them out:

- the scorer is told not to extract them (RULE, added after the job_system prompt: see score.score_jobs). A score made
  from then on has none.
- scores already stored have some, so every read of one drops them (reconcile): from the gaps, from the requirement rows
  and from the must-haves count, with no rescoring and no stored score changed. It is worked out each time, so a pattern
  added later applies to old scores at once.

A line is a soft trait when it is only trait words and filler ("Strong communication skills", "Collaborative team
player"), or begins like one of the trait phrases ("Passion for ..."). Anything with a skill, tool, domain or work
product in it stays a requirement, whatever trait words it also has: "Technical writing: TDRs and design docs",
"Experience partnering across product, data science and distributed teams", "Cross-team collaboration".
"""

from __future__ import annotations

import re

from .gaplist import SEPARATOR, split_gap

RULE = (
    "- Leave out personality traits, attitudes and generic soft skills: a positive mindset, can-do attitude, "
    "self-starter, team player, passion for a field, growth mindset, fast learner, \"strong communication skills\". A "
    "resume cannot show them. Keep a requirement only when a resume can evidence it: a skill, tool, experience, "
    "credential, domain knowledge, or a work habit with a product (technical writing, mentoring, cross-team "
    "collaboration, presenting to executives)."
)

# a line that begins like one of these is a soft trait, whatever follows ("Passion for distributed systems")
_STARTS = re.compile(
    r"^(?:an?\s+|the\s+)?(?:(?:strong|deep|genuine|real|great|burning)\s+)?"
    r"(?:passion(?:ate)?\s+(?:for|about)|enthusias(?:m|tic)\s+(?:for|about)|love\s+(?:for|of)|"
    r"self[- ](?:starter|motivated|driven)|team[- ]player|go[- ]getter|(?:fast|quick|rapid)\s+learner|"
    r"(?:growth|learning|ownership|builder|owner)\s+mindset|(?:positive|can[- ]do|winning)\s+(?:attitude|mindset)|"
    r"(?:willing|eager)(?:ness)?\s+to\s+learn)\b", re.I)

# words that make a line soft when nothing else is left of it
_TRAITS = frozenset("""
positive mindset attitude can-do cando self-starter self-motivated self-driven motivated driven team player
teamwork communication communications communicator interpersonal collaborative collaborator proactive
enthusiastic enthusiasm passion passionate curious curiosity adaptable adaptability flexible flexibility
resilient resilience humble energetic eager learner growth ownership accountable accountability dependable
reliable honest integrity empathy empathetic positive-minded detail-oriented organized problem-solver
problem-solving analytical critical thinking creative creativity innovative results-oriented
""".split())

# words that carry no requirement of their own
_FILLER = frozenset("""
a an the and or with of to for in on at by as be is are who that you your have has having
strong excellent great good proven demonstrated solid exceptional outstanding superior highly very really
skills skill ability able abilities capacity work working works well effective effectively written verbal oral
environment environments setting settings fast-paced dynamic independently autonomously self-directed
person individual candidate people other others all levels both
""".split())

_SUFFIX = re.compile(r"\s*\((?:must-have|nice to have), (?:missing|partly)\)$")  # what score.soft_gaps adds
_WORD = re.compile(r"[a-z0-9][a-z0-9+#.'-]*")


def is_soft_trait(requirement: object) -> bool:
    """Whether a requirement is a personality trait or generic soft skill, not something a resume can evidence."""
    text = _SUFFIX.sub("", str(requirement or "").strip().replace("’", "'")).lower()
    if not text:
        return False
    if _STARTS.match(text):
        return True
    words = [w.rstrip(".'-") for w in _WORD.findall(text)]
    if not any(w in _TRAITS for w in words):
        return False
    return all(w in _TRAITS or w in _FILLER for w in words)


def reconcile(fit: dict | None) -> dict | None:
    """The fit with its soft-trait requirements taken out of the gaps, the requirement rows and the must-haves count.
    A copy, with "soft_traits": the lines left out; the fit itself when it had none. The score is never touched: it
    still holds what the scorer made of them (see the page's note on the must-haves line).

    The count: with requirement rows, each soft row that was a must-have leaves the total (and the met count when
    it was met). Without rows (a score saved before they were kept), fit.gaps are must-haves not met, so each soft
    gap part leaves the total. Idempotent."""
    if not fit:
        return fit
    gaps, dropped = [], []
    for gap in fit.get("gaps") or []:
        kept = []
        for part in split_gap(gap):
            (dropped if is_soft_trait(part) else kept).append(part)
        if kept:
            gaps.append(SEPARATOR.join(kept))
    rows = fit.get("requirements") or []
    soft_rows = [r for r in rows if is_soft_trait(r.get("requirement"))]
    if not dropped and not soft_rows:
        return fit
    total, met = fit.get("must_haves_total") or 0, fit.get("must_haves_met") or 0
    if soft_rows:
        musts = [r for r in soft_rows if r.get("kind") == "must_have"]
        total -= len(musts)
        met -= sum(1 for r in musts if r.get("verdict") == "met")
        said = [str(r.get("requirement")) for r in soft_rows]
    else:
        total -= len(dropped)
        said = list(dict.fromkeys(dropped))
    total = max(0, total)
    out = {**fit, "gaps": gaps, "must_haves_total": total, "must_haves_met": max(0, min(met, total)),
           "soft_traits": said}
    if rows:
        out["requirements"] = [r for r in rows if r not in soft_rows]
    return out
