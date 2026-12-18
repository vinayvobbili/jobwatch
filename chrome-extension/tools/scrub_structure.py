"""Turn a live form step's saved structure (live_form.py structure: values already masked as ‹…›) into a test fixture
for a public repo: the markup and its data-automation-ids kept as the page drew them, everything that could tie it to a
person, an employer or an application replaced.

  scrub_structure.py IN OUT [--title "Platform Engineer"] [--word "Old Name=New Name" ...] [--value "Initech Option"]

- class attributes go (generated CSS names, nothing the code reads)
- the job title heading becomes --title; each --word is replaced wherever it appears (an employer's name, a city)
- the site's own object ids (32 hex digits, as in pill-<id>) and per-render UUIDs become made-up ones, the same
  original always the same new one, so ids that point at each other still do
- every masked value (‹…›) becomes --value
Check the result by eye before committing it: a word the page wrote that names someone is not caught by rule.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HEX_ID = re.compile(r"\b[0-9a-f]{32}\b")
UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
TITLE = re.compile(r'(data-automation-id="jobTitleHeading"[^>]*>)[^<]*(<)')
CLASS = re.compile(r'\sclass="[^"]*"')
MASKED = "‹…›"


def _renumber(pattern: re.Pattern, text: str, make) -> str:
    seen: dict[str, str] = {}
    return pattern.sub(lambda m: seen.setdefault(m.group(0), make(len(seen) + 1)), text)


def scrub(text: str, title: str = "Platform Engineer", words: dict[str, str] | None = None,
          value: str = "Initech Option") -> str:
    out = CLASS.sub("", text)
    out = TITLE.sub(lambda m: f"{m.group(1)}{title}{m.group(2)}", out)
    for old, new in (words or {}).items():
        out = re.sub(re.escape(old), new, out, flags=re.I)
    out = _renumber(HEX_ID, out, lambda n: f"{n:032x}")
    out = _renumber(UUID, out, lambda n: f"00000000-0000-4000-8000-{n:012x}")
    return out.replace(MASKED, value)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("src", type=Path)
    p.add_argument("dst", type=Path)
    p.add_argument("--title", default="Platform Engineer")
    p.add_argument("--word", action="append", default=[], help='"Old=New", repeatable')
    p.add_argument("--value", default="Initech Option", help="what each masked value becomes")
    args = p.parse_args(argv)
    words = dict(w.split("=", 1) for w in args.word)
    args.dst.write_text(scrub(args.src.read_text(encoding="utf-8"), args.title, words, args.value), encoding="utf-8")
    print(f"wrote {args.dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
