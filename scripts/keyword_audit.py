#!/usr/bin/env python3
"""List the keywords the ATS check takes from saved postings, to find words the counter gets wrong.

    scripts/keyword_audit.py FOLDER_OR_FILE... [--match REGEX] [--tools] [--dropped]

Each posting is a text or Markdown file; a "# Title" line and a "Company: Name" line are read when it has them. By
default every posting is listed with its keywords. --tools lists, across all postings, the keywords the skills catalog
doesn't know (where junk shows up), most postings first, each with a line it came from. --match keeps the keywords
that match REGEX, with their lines. --dropped lists what boilerplate.py took out of each posting, to check that no
requirement went with it. Nothing is written or sent anywhere.
"""

import argparse
import re
from pathlib import Path

from jobwatch import ats, boilerplate


def read(path: Path) -> tuple[str, str, str]:
    """(title, company, text) of a saved posting."""
    text = path.read_text(encoding="utf-8", errors="replace")
    title = re.search(r"^# +(.+)$", text, re.M)
    company = re.search(r"^Company: *(.+)$", text, re.M)
    body = re.sub(r"\A# .*\n(?:(?:Company|Location|Pay|URL):.*\n)*", "", text)
    return (title.group(1) if title else path.stem), (company.group(1) if company else ""), body


def files(paths: list[Path]) -> list[Path]:
    return [f for p in paths for f in (sorted([*p.glob("*.md"), *p.glob("*.txt")]) if p.is_dir() else [p])]


def line_of(kw: dict, text: str, most: int = 160) -> str:
    """The first line of the posting (its boilerplate aside) the keyword is found in, cut around it."""
    for line in boilerplate.strip(text).splitlines():
        if m := kw["pattern"].search(line):
            return line[max(0, m.start() - most // 2):m.start() + most // 2].strip()
    return ""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("paths", nargs="+", type=Path)
    p.add_argument("--match", help="only keywords matching this, with the line each came from")
    p.add_argument("--tools", action="store_true", help="keywords the skills catalog doesn't know, across postings")
    p.add_argument("--dropped", action="store_true", help="what was left out of each posting as boilerplate")
    args = p.parse_args(argv)
    seen: dict[str, list[tuple[str, str]]] = {}
    for path in files(args.paths):
        title, company, text = read(path)
        if args.dropped:
            if gone := boilerplate.dropped(text):
                print(f"== {path.name}", *(f"  - {g[:200]}" for g in gone), sep="\n")
            continue
        kws = ats.keywords(title, company, text)
        if args.tools:
            for k in kws:
                if not k.get("skill") and not k.get("any"):
                    seen.setdefault(k["term"], []).append((path.name, line_of(k, text)))
        elif args.match:
            for k in kws:
                if re.search(args.match, k["term"], re.I):
                    print(f"{path.name}: {k['term']} ({k['kind']}): {line_of(k, text)}")
        else:
            print(f"== {path.name}: " + "; ".join(f"{k['term']} [{k['kind']}]" for k in kws))
    for term, at in sorted(seen.items(), key=lambda s: (-len(s[1]), s[0].lower())):
        print(f"{term} ({len(at)}): {at[0][1]}  <{at[0][0]}>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
