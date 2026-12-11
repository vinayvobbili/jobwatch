"""Split the page's stylesheet and script parts (jobwatch/static/page) into smaller ones, and prove the split only moved
text.

  python scripts/split_page.py outline FILE...   the lines a file could be cut at: line number, size, first line
  python scripts/split_page.py apply PLAN.json   cut parts as the plan says and link the new ones in index.html
  python scripts/split_page.py verify REF        compare the working tree's page with the page at a git ref

A plan maps a part to its new pieces, in order: {"big.js": [["big-list.js", "// -- the list"], ...]}. Each piece starts
at the one line beginning with its anchor text; what is before the first anchor stays under the old name. A script
piece gets its own "use strict" line, the only text ever added.

verify holds when, in load order, the scripts joined (those lines aside) and the stylesheets joined are byte for byte
what they were, index.html differs only in its links to parts, and each part stands on its own. It also lists the
lines to read where code outside a function declaration names a function that now sits in a later file (a function is
hoisted only within its own script)."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STRICT = '"use strict";\n'
LINK = re.compile(r'^(?:<script src="/page/([a-z0-9-]+\.js)"></script>'
                  r'|<link rel="stylesheet" href="/page/([a-z0-9-]+\.css)">)\n', re.M)
FUNCTION = re.compile(r"(?:async )?function\*? ([A-Za-z_$][\w$]*)")


def starts(text: str) -> list[tuple[int, str]]:
    """(line number, line) of each place a part could be cut: a line at the left margin, not a closing bracket, that
    follows a blank line, or is a comment or a function that doesn't follow a comment (a cut goes above the comment)."""
    lines = text.split("\n")
    return [(i + 1, line) for i, line in enumerate(lines)
            if line and not line[0].isspace() and line[0] not in "})]"
            and (i == 0 or not lines[i - 1]
                 or (line.startswith(("//", "/*", "function ", "async function "))
                     and not lines[i - 1].startswith(("//", "/*"))))]


def outline(path: Path, least: int = 0, first: int = 1, last: int = 0) -> str:
    """The cuts of a file, one per line, for blocks of at least `least` lines that start between first and last."""
    text = path.read_text(encoding="utf-8")
    found = starts(text)
    ends = [n for n, _ in found[1:]] + [text.count("\n") + 1]
    return "\n".join(f"{n}\t{end - n}\t{line[:90]}" for (n, line), end in zip(found, ends, strict=True)
                     if end - n >= least and n >= first and (not last or n <= last))


def cut(text: str, pieces: list[list[str]], name: str) -> list[tuple[str, str]]:
    """[(file name, its text)] for a part cut at each piece's anchor; the first holds what comes before them."""
    lines = text.splitlines(keepends=True)
    at = [0]
    for new, anchor in pieces:
        hits = [i for i, line in enumerate(lines) if line.startswith(anchor)]
        if len(hits) != 1 or hits[0] <= at[-1]:
            raise ValueError(f"{name}: the anchor for {new} must begin one line, after the piece before it: {anchor!r} "
                             f"(found {len(hits)})")
        at.append(hits[0])
    names = [name] + [new for new, _ in pieces]
    out = []
    for i, (new, a) in enumerate(zip(names, at, strict=True)):
        body = "".join(lines[a:at[i + 1] if i + 1 < len(at) else len(lines)])
        out.append((new, STRICT + body if i and name.endswith(".js") else body))
    return out


def apply(plan: dict[str, list[list[str]]], root: Path = ROOT) -> dict[str, int]:
    """Write the pieces and their links; {file name: lines}. Nothing is written unless the whole plan fits."""
    static = root / "jobwatch" / "static"
    index = (static / "index.html").read_text(encoding="utf-8")
    files: dict[str, str] = {}
    for name, pieces in plan.items():
        out = cut((static / "page" / name).read_text(encoding="utf-8"), pieces, name)
        for new, body in out:
            if new in files or (new != name and (static / "page" / new).exists()):
                raise ValueError(f"{new} is already a part")
            files[new] = body
        line = next((m.group(0) for m in LINK.finditer(index) if name in m.groups()), None)
        if line is None:
            raise ValueError(f"index.html doesn't link {name}")
        index = index.replace(line, "".join(line.replace(f"/page/{name}", f"/page/{new}") for new, _ in out), 1)
    for new, body in files.items():
        (static / "page" / new).write_bytes(body.encode())
    (static / "index.html").write_bytes(index.encode())
    return {new: body.count("\n") for new, body in files.items()}


def linked(index: str, read) -> dict[str, list[tuple[str, str]]]:
    """The parts index.html links, by kind, in order: {"js": [(name, text)], "css": [...]}."""
    out: dict[str, list[tuple[str, str]]] = {"js": [], "css": []}
    for js, css in LINK.findall(index):
        out["js" if js else "css"].append((js or css, read(js or css)))
    return out


def load_time_code(text: str) -> list[tuple[int, str]]:
    """The lines outside top-level function declarations and comments: what may run as the script loads. Lines inside
    an arrow function kept in a constant count too, so a name found here wants a look."""
    out, inside, comment = [], False, False
    for n, line in enumerate(text.split("\n"), 1):
        if inside:
            inside = not line.startswith("}")
            continue
        if comment or line.lstrip().startswith("/*"):
            comment = "*/" not in line
            continue
        if FUNCTION.match(line):
            inside = not (line.count("{") == line.count("}") and line.rstrip().endswith("}"))
            continue
        code = re.sub(r"(^|\s)//.*$", "", line)
        if code.strip():
            out.append((n, code))
    return out


def later_calls(old: list[tuple[str, str]], new: list[tuple[str, str]]) -> list[str]:
    """Each load-time line naming a function declared in a later script, where both were one script before."""
    ends, size = [], 0
    for name, text in old:
        size += len(text.removeprefix(STRICT))
        ends.append((size, name))
    origin, size = {}, 0
    for name, text in new:
        origin[name] = next((was for end, was in ends if size < end), None)
        size += len(text.removeprefix(STRICT))
    declared = [{m.group(1) for line in text.split("\n") if (m := FUNCTION.match(line))} for _, text in new]
    found = []
    for i, (name, text) in enumerate(new):
        later = {f: other for j, (other, _) in enumerate(new[i + 1:], i + 1) if origin[other] == origin[name]
                 for f in declared[j]}
        if not later:
            continue
        for n, line in load_time_code(text):
            for word in sorted(set(re.findall(r"(?<![.\w$])[A-Za-z_$][\w$]*", line)) & set(later)):
                found.append(f"{name}:{n} names {word} (in {later[word]}): {line.strip()[:100]}")
    return found


def compare(before_index: str, before_read, after_index: str, after_read) -> list[str]:
    """What isn't move-only between two versions of the page, as lines; empty when nothing but the cuts changed.
    Whether a cut broke something at load time is later_calls' question, which needs a reader."""
    before, after = linked(before_index, before_read), linked(after_index, after_read)
    problems = []
    if LINK.sub("", before_index) != LINK.sub("", after_index):
        problems.append("index.html differs outside its links to parts")
    for kind in ("js", "css"):
        joined = []
        for parts in (before[kind], after[kind]):
            if kind == "js":
                problems += [f"{n} doesn't start with {STRICT.strip()}" for n, t in parts if not t.startswith(STRICT)]
                parts = [(n, t.removeprefix(STRICT)) for n, t in parts]
            joined.append("".join(t for _, t in parts))
        if joined[0] != joined[1]:
            at = next((i for i, (a, b) in enumerate(zip(*joined, strict=False)) if a != b), min(map(len, joined)))
            problems.append(f"the {kind} differs from line {joined[0][:at].count(chr(10)) + 1} of the old whole: "
                            f"{joined[0][at:at + 60]!r} became {joined[1][at:at + 60]!r}")
    return problems


def broken(paths: list[Path]) -> list[str]:
    """The parts that don't stand on their own: a stylesheet cut inside a block, or a script node can't parse (when
    node is installed)."""
    found, node = [], shutil.which("node")
    for path in paths:
        if path.suffix == ".css":
            bare = re.sub(r"""/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""", "",
                          path.read_text(encoding="utf-8"), flags=re.S)
            if bare.count("{") != bare.count("}") or "/*" in bare:
                found.append(f"{path.name} was cut inside a block or a comment")
        elif node and subprocess.run([node, "--check", str(path)], capture_output=True).returncode:
            found.append(f"{path.name} doesn't parse on its own")
    return found


def verify(ref: str, root: Path = ROOT) -> tuple[list[str], list[str], str]:
    """(problems, lines to read for a load-time call into a later file, what was compared) for the working tree
    against ref."""
    def old(path: str) -> str:
        return subprocess.run(["git", "show", f"{ref}:jobwatch/static/{path}"], cwd=root, check=True,
                              capture_output=True).stdout.decode()

    def new(path: str) -> str:
        return (root / "jobwatch" / "static" / path).read_bytes().decode()

    before, after = old("index.html"), new("index.html")
    problems = compare(before, lambda n: old(f"page/{n}"), after, lambda n: new(f"page/{n}"))
    parts = linked(after, lambda n: new(f"page/{n}"))
    unlinked = {p.name for p in (root / "jobwatch" / "static" / "page").iterdir()} - {
        n for kind in parts.values() for n, _ in kind}
    problems += [f"{n} is in static/page and index.html doesn't link it" for n in sorted(unlinked)]
    problems += broken([root / "jobwatch" / "static" / "page" / n for kind in parts.values() for n, _ in kind])
    was = linked(before, lambda n: old(f"page/{n}"))
    said = ", ".join(f"{kind}: {len(was[kind])} -> {len(parts[kind])} files, "
                     f"{sum(len(t.removeprefix(STRICT).encode()) for _, t in parts[kind])} bytes joined"
                     for kind in ("js", "css"))
    return problems, later_calls(was["js"], parts["js"]), said


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    shown = sub.add_parser("outline")
    shown.add_argument("files", nargs="+", type=Path)
    shown.add_argument("--min", type=int, default=0, help="only blocks of at least this many lines")
    shown.add_argument("--from", dest="first", type=int, default=1, help="only blocks starting at this line or after")
    shown.add_argument("--to", dest="last", type=int, default=0, help="only blocks starting at this line or before")
    sub.add_parser("apply").add_argument("plan", type=Path)
    sub.add_parser("verify").add_argument("ref")
    args = parser.parse_args(argv)
    if args.command == "outline":
        for path in args.files:
            print(f"== {path.name}\n{outline(path, args.min, args.first, args.last)}")
    elif args.command == "apply":
        for name, lines in apply(json.loads(args.plan.read_text(encoding="utf-8"))).items():
            print(f"{lines}\t{name}")
    else:
        problems, to_read, said = verify(args.ref)
        print("\n".join(problems) if problems else f"move-only against {args.ref}; {said}")
        if to_read:
            print("\nRead these: a function declared in a later file is named outside any function declaration.",
                  "It breaks the page only if the line runs while its file loads.", *to_read, sep="\n")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
