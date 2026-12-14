"""The keywords you confirmed (resume-kit's terms.yaml, beside the profile) as profile facts for the fit scorer.

A confirmed term is true of you but often written nowhere: "Terraform" you said you ran, which no resume line names.
Without it the scorer reports the same gap on job after job. Each one is sent as a line under the profile facts
(scorecontext.py: scoring.context resume_facts and resume_facts_stories), under the same checks as the rest: none that
trips a guardrail or says a scoring.context_deny word, and none the resume already says. Your own words about a term
(`said`) go along only when every name and figure in them is already in the resume, the facts or the term, the rule
the story digest follows: else the term goes alone.
"""

from __future__ import annotations

from .atsai import pattern
from .atsterms import confirmed
from .scorecontext import _NOTE, _QUOTED, MAX_SENTENCE, Fact, Left, Rule, Vocabulary, _clean, _trips

SECTION = "terms"


def facts(profile, resume: str, sent: list[Fact], rules: list[Rule],
          deny: tuple[str, ...] = ()) -> tuple[list[Fact], list[Left]]:
    """(the confirmed terms to send as facts, what was left out and why). sent: the profile facts already going."""
    out: list[Fact] = []
    left: list[Left] = []
    for entry in confirmed(profile).values():
        term = " ".join(entry["term"].split())
        name = f"{SECTION}.{term}"
        if not term:
            continue
        if rule := _trips(term, rules, deny):
            left.append(Left(name, f"trips the guardrail {rule}"))
            continue
        if pattern(term).search(resume):
            left.append(Left(name, "the resume says it already"))
            continue
        said = _clean(str(entry.get("said") or "")).rstrip(".")
        if said:
            vocab = Vocabulary.of([resume, term, *(f.text for f in sent)])
            if (len(said) > MAX_SENTENCE or _QUOTED.search(said) or _NOTE.search(said) or _trips(said, rules, deny)
                    or vocab.unknown(said)):
                left.append(Left(f"{name}.said", "your words about it stay here: they say more than the facts do"))
                said = ""
        text = f"Confirmed skill or keyword: {term}" + (f" ({said})" if said else "")
        if rule := _trips(text, rules, deny):
            left.append(Left(name, f"trips the guardrail {rule}"))
            continue
        out.append(Fact(name, text, SECTION))
    return out, left
