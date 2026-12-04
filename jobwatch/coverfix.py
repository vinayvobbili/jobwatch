"""What the code does to a drafted cover letter before it is kept (cover.py), with no model: a small local model
writes sentences no applicant would send, so they are taken out or put right here.

- A sentence saying you already hold the job, or work at the company you're applying to, is cut (a lead such as "As a
  <title> at <company>, I ..." loses the lead and keeps the rest).
- A doubled word ("and and") is collapsed and an exclamation mark becomes a full stop.
- A sentence with a bracketed blank, a stock opener, a number found nowhere in your resume, stories or the posting, a
  detail a story says not to say, your salary, or a list of skills the posting doesn't ask for is cut.
- The sign-off is written by the code, with your name under it.

edit() keeps the letter reading on after a cut: a sentence that leaned on the one before it goes too, and a letter
doesn't open on "I also".
"""

from __future__ import annotations

import re

from . import claims, stories
from .config import Config
from .drafts import _numbers
from .reply import _OPENER

SIGN_OFF = "Sincerely,"

STOCK = re.compile(r"\bi am (?:writing to (?:apply|express)|(?:very |really )?excited to apply)|"
                   r"\bto whom it may concern\b", re.I)
# Only words nobody doubles on purpose ("had had" and "that that" can be right).
_DOUBLED = re.compile(r"\b(and|the|a|an|of|to|in|on|for|with|at|by|or|is|are|was|were|be|as|from|my|our|this|have|has|"
                      r"i|we|it)(?:\s+\1\b)+", re.I)
_BLANK = re.compile(r"\[[^\]\n]{0,60}\]|\{[^}\n]{0,60}\}|<(?:your|name|company)[^>\n]{0,40}>", re.I)
_SALARY = re.compile(r"\bsalary\b|\b(?:my|your) (?:compensation|pay)\b|"
                     r"\bcompensation (?:expectations?|requirements?)\b", re.I)
_SKILL_LIST = re.compile(r"^I(?: am|['’]m)(?: also)?(?: highly| very)? (?:proficient|skilled|fluent|well[- ]versed|"
                         r"adept) (?:in|with) (?P<skills>[^,;.]+)", re.I)
_ROLE = (r"(?:engineer|developer|manager|lead|architect|analyst|scientist|director|designer|consultant|specialist|"
         r"administrator|officer|president|researcher|intern|coordinator|strategist|technician|recruiter|accountant|"
         r"head)")

_GREETING = re.compile(r"^(?:hello|hi|dear|greetings)\b.{0,70}[,:]$", re.I)
_OFF = r"(?:sincerely(?: yours)?|best(?: regards| wishes)?|kind regards|warm(?:est)? regards|regards|respectfully|" \
       r"thank you|thanks|many thanks|cheers|warmly|yours (?:truly|sincerely))"
_OFF_LINE = re.compile(rf"^{_OFF}\s*[,.]?$", re.I)
_OFF_TAIL = re.compile(r"(?<=[.!?])\s+((?:sincerely|best regards|kind regards|warm regards|regards),?)$", re.I)

# A sentence that points back at the one before it: it goes when that one goes.
_LEANS = re.compile(r"^(?:this|that|these|those|it|its|which|such|there,|doing so|the result|as a result|"
                    r"that work|the same)\b", re.I)
_ALSO = re.compile(r"^(I(?:['’]ve| have)?) also\b")
_CONNECTOR = re.compile(r"^(?:also|additionally|furthermore|moreover|in addition|similarly|likewise),\s+", re.I)

_NAME_WORD = re.compile(r"^(?:[A-Z][A-Za-z'’.-]*|de|da|del|van|von|der|bin|al|la|le)$")
_NOT_A_NAME = re.compile(r"\b(?:resume|résumé|curriculum|vitae|summary|profile|experience|education|skills|contact|"
                         r"objective|engineer|developer|manager|analyst|architect|scientist|director)\b", re.I)


def signer(cfg: Config, resume: str) -> str:
    """The name to sign with: the resume's first line when it reads as a name, else the watchlist's applicant section;
    "" when neither gives one."""
    first = next((x.strip() for x in resume.splitlines() if x.strip()), "")
    head = re.split(r"\s*(?:\||,|•|·|\t|\s[–—-]\s|\s{2,})\s*", first.lstrip("# ").strip())[0].strip("* ")
    words = head.split()
    if 2 <= len(words) <= 5 and all(_NAME_WORD.match(w.title() if w.isupper() else w) for w in words) \
            and words[0][0].isupper() and not _NOT_A_NAME.search(head):
        return " ".join(w.title() if w.isupper() and len(w.strip(".")) > 1 else w for w in words)
    a = cfg.applicant
    given = a.preferred_name or a.first_name
    if given and a.last_name:
        return given if a.last_name.lower() in given.lower() else f"{given} {a.last_name}"
    return ""


def parse(text: str, name: str = "") -> tuple[str, list[list[str]], str]:
    """(greeting, body paragraphs as lists of sentences, sign-off). Anything after the model's sign-off (a name, a
    contact block, a blank to fill) is left behind: sign() writes those lines."""
    lines = [x.strip() for x in text.strip().splitlines()]
    greeting = "Hello,"
    if lines and _GREETING.match(lines[0]):
        greeting = "Hello," if _BLANK.search(lines[0]) else lines[0]
        lines = lines[1:]
    off = SIGN_OFF
    for i in range(len(lines) - 1, -1, -1):
        if _OFF_LINE.match(lines[i]):
            off, lines = lines[i].rstrip(".,") + ",", lines[:i]
            break
    while lines and (not lines[-1] or (name and lines[-1].lower() == name.lower()) or _BLANK.fullmatch(lines[-1])):
        lines.pop()
    paras = []
    for block in re.split(r"\n\s*\n", "\n".join(lines)):
        para = " ".join(block.split())
        if m := _OFF_TAIL.search(para):
            off, para = m.group(1).rstrip(",") + ",", para[:m.start()]
        if para:
            paras.append([s.strip() for s in claims.split(para) if s.strip()])
    return greeting, paras, off


def body(greeting: str, paras: list[list[str]]) -> str:
    """The letter without its sign-off: what the claim check reads."""
    return "\n\n".join([greeting, *(" ".join(p) for p in paras if p)])


def sign(letter: str, off: str, name: str) -> str:
    return f"{letter}\n\n{off}" + (f"\n{name}" if name else "")


def role_of(title: str) -> str:
    """A posting's title without its tail: "Platform Engineer (Remote) - Payments" is "Platform Engineer"."""
    return re.split(r"\s*(?:\(|\||,|\s[–—-]\s)", title.strip())[0].strip() or title.strip()


def _words(text: str) -> str:
    return r"\s+".join(map(re.escape, text.split()))


def _company(company: str) -> str:
    bare = re.sub(r",?\s+(?:inc|llc|ltd|corp|corporation|gmbh)\.?$", "", company.strip(), flags=re.I)
    return rf"(?<!\w){_words(bare)}(?!\w)" if bare else r"(?!)"


def self_claim(sentence: str, company: str, title: str, resume: str) -> tuple[str | None, str]:
    """(the sentence, why it changed): None when it says you hold the job applied for or work at the company, the
    sentence without its lead when only the lead says so, else unchanged with "". A company or title your resume names
    is yours to mention, but "I am a <title> at <company>" is never true of an application."""
    firm, role = _company(company), role_of(title)
    held = _words(role) if role else r"(?!)"
    worked_there = bool(re.search(firm, resume, re.I))
    held_title = bool(re.search(held, resume, re.I))
    why = ""
    lead = re.match(r"^(?:as|in my(?: current)? (?:role|position|capacity|work) as)\s+(?:(?:a|an|the)\s+)?"
                    r"(?P<mid>[^,]{1,100}),\s+(?=\S)", sentence, re.I)
    if lead:
        mid = lead["mid"]
        there = bool(re.search(rf"\bat\s+{firm}", mid, re.I))
        if (re.search(held, mid, re.I) and (there or not held_title)) or (there and not worked_there):
            sentence, why = _capital(sentence[lead.end():]), "its opening gave you a job you're applying for"
    lead = re.match(rf"^(?:here )?(?:at|while at|during my time at|in my(?: current)? (?:role|position|work) at)\s+"
                    rf"{firm}[^,]{{0,60}},\s+(?=\S)", sentence, re.I)
    if lead and not worked_there and not claims.about_next(sentence[lead.end():]):
        sentence, why = _capital(sentence[lead.end():]), f"its opening said you work at {company}"
    am = r"\bI(?:\s+am|['’]m)\s+(?:(?:currently|now|presently|also)\s+)?"
    mid = r"(?:(?!\b(?:for|candidate|applicant|applying|interested|excited|drawn|keen|admirer)\b)[^.;]){0,90}?"
    holds = [rf"{am}(?:(?:working|employed|serving)\s+)?(?:as\s+)?(?:(?:a|an|the)\s+)?{mid}\b{_ROLE}\b{mid}"
             rf"\bat\s+{firm}",
             rf"\bI(?:\s+(?:currently|now))?\s+(?:work|serve)\b{mid}\b(?:at|for)\s+{firm}",
             rf"{am}(?:working|employed)\b{mid}\bat\s+{firm}"]
    if not held_title:
        holds.append(rf"{am}(?:(?:working|employed|serving)\s+as\s+)?(?:(?:a|an|the)\s+)?{held}\b")
    if not worked_there:
        holds.append(rf"\bmy\s+(?:current\s+)?(?:role|position|job|tenure)\s+(?:here\s+)?at\s+{firm}")
    if any(re.search(p, sentence, re.I) for p in holds):
        return None, f"it says you already hold the job or work at {company}"
    return sentence, why


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def guard(sentence: str, company: str, title: str, resume: str, evidence: str, posting: str,
          bank: list[stories.Story]) -> tuple[str | None, str]:
    """One sentence of a draft: (what to keep of it, None to cut it; why, "" for a tidying not worth reporting)."""
    sentence = _DOUBLED.sub(r"\1", sentence).replace("!", ".")
    sentence, why = self_claim(sentence, company, title, resume)
    if sentence is None:
        return None, why
    unnamed = re.sub(re.escape(company), "", sentence, flags=re.I) if company else sentence
    if _BLANK.search(sentence):
        return None, "it has a blank left to fill"
    if STOCK.search(sentence) or _OPENER.search(sentence):
        return None, "a stock line"
    if extra := sorted(_numbers(sentence) - _numbers(evidence)):
        return None, f"a number that isn't in your resume, stories or the posting ({', '.join(extra)})"
    if said := stories.said(sentence, bank):
        return None, f"a story marks it as not confirmed ({', '.join(said)})"
    if _SALARY.search(unnamed):
        return None, "it talks about your pay"
    if (m := _SKILL_LIST.match(sentence)) and (named := claims.tokens(m["skills"])) \
            and not named & claims.tokens(posting):
        return None, "it lists skills the posting doesn't ask for"
    return sentence, why


def repeated_skills(paras: list[list[str]]) -> list[tuple[int, int]]:
    """Where a bare skill list ("I am proficient in...") names only skills another sentence shows at work."""
    out = []
    for i, para in enumerate(paras):
        for j, sentence in enumerate(para):
            if (m := _SKILL_LIST.match(sentence)) and (listed := claims.tokens(m["skills"])) and any(
                    listed <= claims.tokens(other) for p in paras for other in p if other != sentence):
                out.append((i, j))
    return out


def edit(paras: list[list[str]], changes: dict[tuple[int, int], str | None]) -> tuple[list[list[str]], list[str]]:
    """The paragraphs with sentences replaced or cut (changes: {(paragraph, sentence): new text, None to cut}), and the
    other sentences cut because they leaned on one that went. Empty paragraphs are dropped."""
    out: list[list[str]] = []
    leaned: list[str] = []
    gone = False
    for i, para in enumerate(paras):
        kept: list[str] = []
        for j, sentence in enumerate(para):
            new = changes.get((i, j), sentence)
            if new is not None and gone and _LEANS.match(new):
                leaned.append(new)
                new = None
            gone = new is None
            if new is None:
                continue
            if not out and not kept:                      # now the letter's first sentence: nothing came before it
                new = _capital(_CONNECTOR.sub("", _ALSO.sub(r"\1", new)))
            kept.append(new)
        if kept:
            out.append(kept)
    return out, leaned


def named(paras: list[list[str]], company: str, title: str) -> list[list[str]]:
    """The paragraphs, with a closing line that names the job when the cuts left the company unnamed."""
    if not company or not paras or company.split()[0].lower() in " ".join(s for p in paras for s in p).lower():
        return paras
    return [*paras, [f"I would welcome a conversation about the {role_of(title)} role at {company}."]]
