"""What never leaves this computer when `llm.order` sends text to a cloud model (see llmorder.py, the one caller):
passwords, API keys and tokens, social security, ID, passport, bank account and payment card numbers, and any line
that matches the private never-send file (`llm.never_send`: an employer's internal names, say).

The file is yours and stays outside any repository: one phrase per line, any case, matched as whole words; a line
starting `re:` is a regular expression; blank lines and lines starting # are skipped.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import secretfields

REMOVED = "[removed]"
LINE_REMOVED = "[line removed]"


class Unreadable(RuntimeError):
    """The never-send file is named but can't be read or holds a bad pattern: nothing may be sent."""


def load(path: Path | None) -> tuple[re.Pattern, ...]:
    """The private file's patterns (none without a file)."""
    if path is None:
        return ()
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as e:
        raise Unreadable(f"the never-send file (llm.never_send) can't be read ({type(e).__name__})") from None
    found = []
    for number, line in enumerate(lines, 1):
        if not (line := line.strip()) or line.startswith("#"):
            continue
        rx = line[3:].strip() if line.startswith("re:") else rf"(?<!\w){re.escape(line)}(?!\w)"
        try:
            found.append(re.compile(rx, re.I))
        except re.error:  # the pattern itself is private: only its line number is told
            raise Unreadable(f"line {number} of the never-send file isn't a regular expression") from None
    return tuple(found)


_KEY_BLOCK = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)

# Keys and tokens told by their shape, and numbers that are private wherever they stand
_SHAPES = tuple(re.compile(rx) for rx in (
    r"\bsk-[A-Za-z0-9_-]{16,}", r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}", r"\bwhsec_[A-Za-z0-9]{16,}",
    r"\bgh[pousr]_[A-Za-z0-9]{20,}", r"\bgithub_pat_[A-Za-z0-9_]{20,}", r"\bglpat-[\w-]{20,}",
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", r"\bAIza[\w-]{30,}", r"\bya29\.[\w-]{20,}", r"\bxox[abposr]-[\w-]{10,}",
    r"\bhf_[A-Za-z0-9]{30,}", r"\bpypi-[\w-]{30,}", r"\bnpm_[A-Za-z0-9]{30,}",
    r"\beyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,}",  # a signed web token
    r"(?i:\bbearer)\s+[\w.~+/=-]{20,}",
    r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)",  # a name and password inside an address
    r"(?<![\w-])\d{3}-\d{2}-\d{4}(?![\w-])",  # a social security number
    r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b",  # a bank account's IBAN
))

_CARD = re.compile(r"(?<![\w/=.-])\d(?:[ -]?\d){12,18}(?![\w-])")

# "password: x", "the API key is x": the whole line goes
_SECRET_LINE = re.compile(
    r"\b(?:pass ?word|passwd|pwd|pass ?code|pass ?phrase|api[ _-]?key|secret(?: access)?(?: key)?|client secret|"
    r"(?:access|auth\w*|refresh|api) token|token|pin|security answer|one[- ]time code|recovery codes?|cvv2?|cvc2?)"
    r"\b\s*(?:\([^)\n]*\))?\s*(?:[:=]|\bis\b)\s*\S", re.I)

# A line that names an ID or account number loses its numbers
_ID_LABEL = re.compile(
    r"\b(?:ssn|social security|itin|tax(?:payer)? ?id|ein|passport|drivers?['’]?s? licen[cs]e|national id\w*|aadhaar|"
    r"alien (?:registration )?number|a-number|uscis|receipt number|employee (?:id|number|no\b)|"
    r"(?:account|acct)\.? ?(?:number|no\b|#)|routing (?:number|no\b|#)|routing:|iban|(?:credit|debit) card|"
    r"card number)", re.I)
_NUMBER = re.compile(r"\b[A-Z]{0,3}[- ]?\d(?:[ -]?\d){3,}\b")


def _luhn(digits: str) -> bool:
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def redact(text: str, never: tuple[re.Pattern, ...] = ()) -> tuple[str, int]:
    """(the text without what is never sent, how many things were taken out)."""
    count = 0

    def gone(_m=None) -> str:
        nonlocal count
        count += 1
        return REMOVED

    text = _KEY_BLOCK.sub(gone, text)
    out, secret_answer = [], False
    for line in text.split("\n"):
        if secret_answer:  # the rest of the answer to a form's password or ID question
            if not line.strip() or line.startswith("Q: "):
                secret_answer = False
            else:
                continue
        if any(rx.search(line) for rx in never) or _SECRET_LINE.search(line):
            count += 1
            out.append(LINE_REMOVED)
            continue
        if line.startswith("Q: ") and secretfields.is_secret(line[3:]):
            count += 1
            out += [line, f"A: {REMOVED}"]
            secret_answer = True
            continue
        for rx in _SHAPES:
            line = rx.sub(gone, line)
        line = _CARD.sub(lambda m: gone() if _luhn(re.sub(r"\D", "", m[0])) else m[0], line)
        if _ID_LABEL.search(line):
            line = _NUMBER.sub(gone, line)
        out.append(line)
    return "\n".join(out), count
