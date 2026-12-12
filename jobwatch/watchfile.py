"""The watchlist file as text for Settings' "Open in reader" (GET /api/watchlist/file): only the configured file,
with the value of any key that looks like a secret hidden, in case one was ever typed there."""

import itertools
import re

MASK = "••••"
_WORDS = {"password", "passwd", "secret", "secrets", "token", "apikey", "authorization"}
_KEY = re.compile(r"(?P<key>[\w.\-]+)(?P<colon>\s*:[ \t]*)(?P<value>[^,{}\n]*)")


def _secret_key(key: str) -> bool:
    parts = [p for p in re.split(r"[_.\-]+", key.lower()) if p]
    pairs = {a + b for a, b in itertools.pairwise(parts)}
    return bool(_WORDS & set(parts)) or bool({"apikey", "apppassword"} & pairs)


def _hide(m: re.Match) -> str:
    value = m["value"]
    if not _secret_key(m["key"]) or not value.strip() or value.strip() in {"|", ">", "|-", ">-"}:
        return m[0]
    return m["key"] + m["colon"] + MASK


def masked_text(text: str) -> tuple[str, int]:
    """The file's text with each secret-looking key's value replaced by ••••, and how many were."""
    out, hidden = [], 0
    for line in text.splitlines():
        if not line.lstrip().startswith("#"):
            new = _KEY.sub(_hide, line)
            hidden += new != line
            line = new
        out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else ""), hidden
