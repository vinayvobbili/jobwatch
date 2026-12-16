"""Form fields whose value jobwatch never keeps, offers back or prints: passwords, passcodes and one-time codes,
security answers, social security, national ID, passport and driver's license numbers, bank account and payment
card numbers, and dates of birth.

A field is told by its input type, its autocomplete or its label. The extension reads none of them (isSecretField in
chrome-extension/logic.js holds the same rules; tests/test_secret_fields.py holds the two to the same answers), what
is saved from anywhere else drops them (Package.write), and one an earlier version saved is masked wherever it would
be shown until `jobwatch secret-answers --remove` deletes it (see secretanswers.py).
"""

from __future__ import annotations

import re

MASK = "[hidden: a password or private number]"

SHORT = 15  # words: a field asking for one of these has a short label; a longer one is a question about them

_TERMS = re.compile("|".join((
    r"\bpass ?words?\b(?! ?less)", r"\bpasswd\b", r"\bpwd\b", r"\bpass ?codes?\b", r"\bpass ?phrases?\b",
    r"\botp\b", r"\bone time (?:pass ?code|password|code|pin)\b",
    r"\b(?:verification|authentication|authenticator|security|confirmation|login|sign in|sms|2fa|mfa) code\b",
    r"\b\d digit code\b",
    r"\b(?:security|secret) (?:questions?|answers?)\b",
    r"^(?:(?:your|enter|create|confirm|security|new) )*pin(?: number)?$", r"\b(?:security|your) pin\b",
    r"\bsocial security\b", r"\bssn\b", r"\bsocial insurance\b", r"\bnational insurance\b",
    r"\bnational (?:id|identity|identification) (?:number|no)\b",
    r"\btax(?:payer)? (?:id|identification) (?:number|no)\b", r"\bitin\b", r"\baadhaar\b",
    r"\bpassport (?:number|no)\b", r"\bdrivers? licen[cs]e (?:number|no)\b",
    r"\b(?:bank|checking|savings) account (?:number|no)\b", r"\brouting (?:number|no)\b", r"\biban\b",
    r"\b(?:credit|debit|payment) card (?:number|no|details|info\w*)\b", r"\bcard number\b",
    r"\bcvv2?\b", r"\bcvc2?\b", r"\bcard (?:security|verification)\b", r"\bcard expir\w*",
    r"\bdate of birth\b", r"\bbirth ?dates?\b", r"\bbirthday\b", r"\bdob\b", r"\b(?:year|month|day) of birth\b",
    r"\bbirth (?:year|month|day)\b",
)))

# words that make a label a question about passwords and the like (a security role asks many), not a field for one
_ABOUT = re.compile(r"\b(?:experiences?|experienced|describe|explain|tell us|how|why|familiar\w*|knowledge|manag\w*|"
                    r"implement\w*|design\w*|built|build|years|comfortable|proficien\w*|worked|projects?)\b")

# a label that opens by asking for one, however long its list of rules runs
_ASKS = re.compile(r"^(?:(?:new|current|old|confirm|verify|create|choose|set|enter|re ?enter|retype|type|repeat|your|a|"
                   r"an|the|account) )*(?:pass ?word|pass ?code|ssn|social security number|security code|"
                   r"verification code)\b")

# in a field's name or id, where the label says nothing
_HINT = re.compile(r"\b(?:pass ?word\d*|passwd|pwd|pass ?code|ssn|social security|otp|one time code|cvv2?|cvc2?|"
                   r"card ?number|cc ?number|dob|birth ?date|date of birth|bday)\b")

_AUTOCOMPLETE = {"current-password", "new-password", "one-time-code"}


def _normal(text: str) -> str:
    flat = re.sub(r"[’']", "", str(text or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", flat).strip()


def is_secret(label: str, kind: str = "", autocomplete: str = "", hint: str = "") -> bool:
    """Whether a field with this label, input type, autocomplete and name or id (hint) holds a value never kept."""
    if str(kind or "").lower() == "password":
        return True
    if any(t in _AUTOCOMPLETE or t.startswith(("cc-", "bday")) for t in str(autocomplete or "").lower().split()):
        return True
    text = _normal(label)
    if _ABOUT.search(text):
        return False
    short = len(text.split()) <= SHORT
    if _TERMS.search(text) and (short or _ASKS.search(text)):
        return True
    return short and bool(_HINT.search(_normal(re.sub(r"([a-z])([A-Z])", r"\1 \2", str(hint or "")))))


def is_secret_answer(a: dict) -> bool:
    """is_secret for a saved or sent {question, answer}, with its type and autocomplete when the sender gave them."""
    return is_secret(a.get("question") or "", a.get("type") or "", a.get("autocomplete") or "")


def split(answers: list) -> tuple[list, list[str]]:
    """(the answers that may be kept, the labels of those that may not). Anything but a dict is left as it is."""
    kept, dropped = [], []
    for a in answers:
        if isinstance(a, dict) and is_secret_answer(a):
            dropped.append(label(a.get("question") or ""))
        else:
            kept.append(a)
    return kept, dropped


def mask(answers: list[dict]) -> list[dict]:
    """The answers with the value of each one never kept replaced by MASK, for showing what an older version saved."""
    return [{**a, "answer": MASK} if a.get("answer") and is_secret_answer(a) else a for a in answers]


def label(question: str) -> str:
    """A field's label on one line, short enough to list."""
    flat = " ".join(str(question or "").split()) or "(no label)"
    return flat if len(flat) <= 100 else flat[:100].rsplit(" ", 1)[0] + " …"
