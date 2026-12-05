"""Return-to-work programs (returnships): paid roles for people coming back after a career break, often in a cohort
with training and a mentor. A posting is one when its title names such a program, or its text says the role is a
program for people who stepped away from work. It is a label (the "Returnship" badge), never a filter; for a person who
said they are coming back after a break (goals.returning) it also passes the title rules (filters.rejection), so a
program titled "2027 ReEntry Program" still shows.

What it is not: "return on investment", a store's returns, a tax return, a workers' compensation "return to work
coordinator" (helping injured staff back), a reentry program for people leaving prison, or a spacecraft's reentry."""

from __future__ import annotations

import re

from .models import Job

TAG = "Returnship"
LEAD = 1500  # how much of a posting's text is read for it: the end is "About us" and benefits, which may name a program
WHY = "A return-to-work program: a paid role for people coming back after a career break."

# A title that names the program: "Software Engineer Returnship", "ReEntry Program - Associate", "Career Returners
# Programme", "Return to Work Program, Technology", "Relaunch Fellowship".
_PROGRAM = r"(?:program(?:me)?|fellowship|internship|initiative|cohort)"
_TITLE = re.compile(
    r"\breturn-?ships?\b|\b(?:career )?returners?(?:'s)? (?:program(?:me)?|fellowship|internship|initiative|cohort)|"
    r"\bcareer returners?\b|"
    rf"\breturn[- ]to[- ]work {_PROGRAM}|\bre-?entry {_PROGRAM}|\bcareer re-?(?:entry|launch|start)\b|"
    rf"\b(?:re-?launch|restart|re-?ignite|comeback) {_PROGRAM}", re.I)

# Text that says the role is such a program: a program named as above, a partner that runs them, or a program for
# people who took time away from work (both in one sentence).
_TEXT = re.compile(
    rf"\breturn-?ships?\b|\b(?:career )?returners? {_PROGRAM}|\breturn[- ]to[- ]work {_PROGRAM}|"
    rf"\bre-?entry {_PROGRAM}|\bcareer re-?(?:entry|launch)\b|\bin partnership with path forward\b", re.I)
_BREAK = re.compile(
    r"\bcareer (?:break|gap|pause|hiatus)s?\b|"
    r"\b(?:time|years?|a break|stepped|step) (?:away )?(?:out of|from|away from) (?:the )?(?:paid )?"
    r"(?:work ?force|workplace|work)\b|"
    r"\bout of the (?:paid )?(?:work ?force|workplace)\b|\bre-?(?:enter|join)(?:ing)? the (?:work ?force|workplace)\b|"
    r"\breturning to (?:the )?(?:work ?force|workplace|work) after\b|"
    r"\brelaunch(?:ing)? (?:your|their) careers?\b", re.I)
_RETURNSHIP = re.compile(r"\breturn-?ships?\b", re.I)
_PROGRAM_WORD = re.compile(rf"\b{_PROGRAM}s?\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")

# Where the same words mean something else: helping injured staff back to work, leaving prison, a spacecraft.
_NOT = re.compile(
    r"\bworkers'? ?comp(?:ensation)?\b|\binjur(?:y|ies|ed)\b|\bdisability (?:case|claims?|management)\b|"
    r"\bleave of absence\b|"
    r"\bclaims? (?:adjuster|examiner|management)\b|\bincarcerat|\bjustice[- ]involved\b|\bprison\b|\bparole\b|"
    r"\bprobation\b|\bcorrection(?:al|s)\b|\bformerly incarcerated\b|\batmospher|\bhypersonic\b|\bheat shield\b|"
    r"\bspacecraft\b|\bre-?entry (?:vehicle|system|capsule|trajector)", re.I)


def evidence(title: str, text: str = "") -> str | None:
    """The words that make a posting a return-to-work program, on one line ("Returnship", "for people returning to
    the workforce after a career break ... program"); None when it isn't one."""
    if _NOT.search(title):
        return None
    text = text[:LEAD]  # a program says so up front; further down is "About us", benefits and EEO boilerplate
    clean = not _NOT.search(text)
    if m := _TITLE.search(title):
        # the title is enough, unless the text shows it's the other kind (injured staff, prison reentry); "returnship"
        # has no other kind
        words = " ".join(m.group(0).split())
        return words if clean or _RETURNSHIP.search(words) else None
    if not clean:
        return None
    if m := _TEXT.search(text):
        return " ".join(m.group(0).split())
    for sentence in _SENTENCE.split(text):
        if (b := _BREAK.search(sentence)) and _PROGRAM_WORD.search(sentence):
            return " ".join(b.group(0).split())
    return None


def is_returnship(job: Job) -> bool:
    """True for a posting that is a return-to-work program (see evidence)."""
    return returnship(job) is not None


def returnship(job: Job) -> str | None:
    """evidence() for a job: its title and posting text."""
    return evidence(job.listed_title, job.description)
