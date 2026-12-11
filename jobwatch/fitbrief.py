"""A fit score as a list of jobs shows it (brief): without its per-requirement detail, with the gaps it found when it
lists none of its own (soft_gaps) and a few words on what the resume shows (strengths). Moved out of score.py, which
still exports them."""

from __future__ import annotations

import re

SOFT_GAPS = 8  # the most soft_gaps lists: the card shows a couple of lines of them


def soft_gaps(fit: dict | None) -> list[str]:
    """What a fit score found missing or only partly shown when it lists no gaps of its own. fit.gaps are the
    must-haves not met; a posting with only a "what an ideal candidate has" list has no must-haves, so a weak fit
    would show an empty Gaps row. Then the requirements judged missing come first, the partly met after, each
    saying whether it is a must-have or a nice to have. Empty when the fit has gaps, or its requirements are all
    met, or it kept none (scores saved before requirements were kept)."""
    if not fit or fit.get("gaps"):
        return []
    rows = fit.get("requirements") or []
    out = []
    for verdict, said in (("not_met", "missing"), ("partial", "partly")):
        for r in rows:
            if r.get("verdict") == verdict:
                kind = "must-have" if r.get("kind") == "must_have" else "nice to have"
                out.append(f"{r.get('requirement', '')} ({kind}, {said})")
    return out[:SOFT_GAPS]


STRENGTHS = 2      # the most strengths a card's line names
STRENGTH_WORDS = 6  # a requirement still longer than this once cut to its subject isn't named: it wouldn't read short
# Where a requirement's subject ends ("Python services, ideally on AWS"), and the words around a subject that say
# nothing of it ("5+ years of experience building ...", "Strong proficiency in ...", "... experience").
_STRENGTH_END = re.compile(r"[,;:(]|\s(?:such as|including|e\.g\.|ideally|preferably|or equivalent|or similar)\b", re.I)
_STRENGTH_LEAD = re.compile(  # (a list of them goes whole: "Deep, hands-on ...", "designing and deploying ...")
    r"^(?:\d+\s*\+?\s*(?:-\s*\d+\s*)?(?:years?|yrs?)\s+(?:of\s+)?|(?:(?:an?\s+)?(?:demonstrated|proven|strong|deep|solid|"
    r"extensive|hands-on|excellent|practical|working|professional|industry)|building|designing|developing|deploying|"
    r"operating|architecting|working with|shipping|owning|has|have|built|designed|developed|deployed|operated|"
    r"architected|shipped|owned|led|scaled|delivered|implemented)(?![\w-])(?:\s*(?:,|&|\band\b))*\s*|"
    r"(?:experience|expertise|proficiency|understanding|knowledge|familiarity|background|fluency)\b\s*"
    r"(?:(?:with|in|of|using|on)\b)?\s*)", re.I)
_STRENGTH_TAIL = re.compile(r"\s+(?:experience|expertise|skills?|knowledge|background)\.?$", re.I)
# A cut that begins or ends mid-phrase ("a technical leader who", "and the") names nothing: better no bullet than that
_JOINING = r"(?:and|or|an?|the|to|of|with|in|on|for)"
_STRENGTH_BROKEN = re.compile(rf"^{_JOINING}\b|\b{_JOINING}$", re.I)
# A cut that still opens on a verb ("Can prototype", "Is comfortable ...") or is one lowercase word ("prototyping")
# doesn't read after "Resume shows": no bullet then either.
_STRENGTH_VERB = re.compile(r"^(?:has|have|had|is|are|was|were|can|could|will|would|able|comfortable|enjoys?|"
                            r"thrives?|loves?|wants?)\b", re.I)
_STRENGTH_BARE = re.compile(r"^[a-z][a-z-]*$")


def _subject(requirement: str) -> str:
    """A requirement cut to what it asks for: "5+ years of experience building Python services, ideally on AWS" ->
    "Python services". "" when that is still long, broken off, or names a degree (a credential, not what the work
    rests on)."""
    text = requirement.strip()
    while (cut := _STRENGTH_LEAD.sub("", text, count=1).strip()) != text:
        text = cut
    text = _STRENGTH_END.split(text, maxsplit=1)[0].strip()
    text = _STRENGTH_TAIL.sub("", text).strip(" .")
    if (not text or len(text.split()) > STRENGTH_WORDS or _STRENGTH_BROKEN.search(text)
            or _STRENGTH_VERB.match(text) or _STRENGTH_BARE.match(text)
            or re.search(r"\bdegree\b|\bbachelor|\bmaster'?s\b", text, re.I)):
        return ""
    return text  # (as written: "Python services" isn't "python services")


def strengths(fit: dict | None) -> list[str]:
    """What a fit score found the resume shows, a few words each, for the line saying why a job fits: the requirements
    met, core ones first, then the other must-haves, then the nice-to-haves, each cut to its subject (see _subject);
    the first STRENGTHS that read short. Empty for a score that kept no requirements, or met none that do."""
    rows = [r for r in (fit or {}).get("requirements") or [] if r.get("verdict") == "met"]
    rows.sort(key=lambda r: (not r.get("core"), r.get("kind") != "must_have"))
    out = []
    for r in rows:
        if (s := _subject(str(r.get("requirement") or ""))) and s.lower() not in {o.lower() for o in out}:
            out.append(s)
        if len(out) == STRENGTHS:
            break
    return out


def brief(fit: dict | None) -> dict | None:
    """A fit score without its per-requirement detail, for lists of jobs (one job's view keeps it all). With no
    gaps of its own it carries soft_gaps (see above), so its card can say why the number is low; with requirements
    met, `strengths` (see above), so it can say why the number is high. Its reading of the posting (aireading.py)
    stays: the picks' knockouts and travel are worked out from it."""
    if not fit:
        return fit
    out = {k: v for k, v in fit.items() if k != "requirements"}
    if extra := soft_gaps(fit):
        out["soft_gaps"] = extra
    if good := strengths(fit):
        out["strengths"] = good
    return out
