"""The title and text filters in plain words: what Settings, the Filters dialog and first run show instead of a regex.

The watchlist keeps its patterns (filters.titles, exclude_titles, exclude_text and the keys of flags) as they are: this
module only reads them, and writes one only when the person edits it. Each pattern is read one of three ways:

- words: removable chips ("intern", "new grad", "recruit…"), one for each alternative of `\\b(intern|new grad)\\b`;
- a sentence: the shape `^(?!.*X)(?=.*Y).*Z` (titles with Z, and one of Y, and none of X), each part its own chips;
- advanced: anything else. Then nothing is claimed about what it does: the page names it, lists the words written in
  it and shows what it does to the person's own saved jobs (examples()).

A reading never claims more than the pattern does. The parser below takes a small part of the regex language (literal
text, alternatives, groups, ?, *, +, \\b, \\w*, \\s, small sets of characters, `.*` and the sentence's lookaheads) and
gives up on anything else; and every parse is written back out and compared with Python's own parse of the pattern
(_same_tree), so a misread pattern is called advanced, never described wrongly.

In the words shown, "…" marks where more can go: "recruit…" also finds recruiter, "…secur…" finds insecure, and
"senior … engineer" has anything between the two. "(s)" is an optional s. Words with no "…" are matched whole.

New words never need escaping: add() writes a phrase typed in plain words as a pattern that matches it literally
(C++, Sr., (contract) included); a word ending in "…" may run on."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from . import titlematch

KINDS = ("titles", "exclude_titles", "exclude_text", "flags")
TITLE_KINDS = ("titles", "exclude_titles")  # matched against a title alone: one line
_SPECIAL = re.compile(r"([\\^$.*+?()\[\]{}|])")
_SHORT = 4  # a title this short ("RN") is matched whole, as set_search writes it (searchsettings.pattern)
_SEPARATORS = set(" -–—_/.")
_WS = r"\s"  # \s in a set of characters
_SHARED = 16  # the most text (as written) the chips of one group of alternatives repeat each
MORE = "…"
# why a pattern with one of these codes is advanced, in words (the page says "it ..."); \b, \w and \s are read
_CODES = {"d": "matches any digit", "D": "matches anything but a digit", "W": "matches any symbol or space",
          "S": "matches anything but a space", "B": "needs letters on both sides of a spot",
          "A": "is tied to the start", "Z": "is tied to the end", "z": "is tied to the end"}


class Advanced(Exception):
    """A pattern this module doesn't put in plain words; the message says why, in a few words."""


# -- the parser: a pattern as a tree, each node knowing where it is in the pattern (for edits that change one part)

@dataclass
class Node:
    start: int
    end: int


@dataclass
class Lit(Node):
    ch: str


@dataclass
class Cls(Node):
    name: str  # "w" (\w), "s" (\s), "any" (.), "sentence" ([^.\n]), "set"
    chars: tuple[str, ...] = ()  # a set's characters; _WS stands for \s


@dataclass
class Edge(Node):
    kind: str  # "b" (\b), "<" ((?<!\w): no letter before), ">" ((?!\w): no letter after), "^", "$"


@dataclass
class Alt(Node):
    branches: list[Seq]


@dataclass
class Seq(Node):
    items: list[Item]


@dataclass
class Group(Node):
    kind: str  # "group", "not" ((?!...)), "has" ((?=...))
    alt: Alt
    capture: bool = False


@dataclass
class Flags(Node):  # (?i) at the start: the filters match ignoring case anyway
    pass


@dataclass
class Item(Node):
    atom: Node
    lo: int = 1
    hi: int | None = 1
    lazy: bool = False


class _Parser:
    def __init__(self, p: str):
        self.p, self.i = p, 0

    def peek(self, s: str) -> bool:
        return self.p.startswith(s, self.i)

    def alt(self) -> Alt:
        start = self.i
        branches = [self.seq()]
        while self.peek("|"):
            self.i += 1
            branches.append(self.seq())
        return Alt(start, self.i, branches)

    def seq(self) -> Seq:
        start, items = self.i, []
        while self.i < len(self.p) and self.p[self.i] not in "|)":
            items.append(self.item())
        return Seq(start, self.i, items)

    def item(self) -> Item:
        start = self.i
        atom = self.atom()
        lo, hi, lazy = 1, 1, False
        c = self.p[self.i] if self.i < len(self.p) else ""
        if c in ("?", "*", "+"):
            lo, hi = {"?": (0, 1), "*": (0, None), "+": (1, None)}[c]
            self.i += 1
        elif c == "{":
            m = re.match(r"\{(\d*)(,?)(\d*)\}", self.p[self.i:])
            if not m or not (m.group(1) or m.group(3)):
                raise Advanced("uses { } in a way that isn't a count")
            lo = int(m.group(1) or 0)
            hi = int(m.group(3)) if m.group(3) else (None if m.group(2) else lo)
            self.i += m.end()
        else:
            return Item(start, self.i, atom)
        if self.peek("?"):
            lazy = True
            self.i += 1
        elif self.peek("+"):
            raise Advanced("uses a possessive count")
        if isinstance(atom, (Edge, Flags)) or (isinstance(atom, Group) and atom.kind != "group"):
            raise Advanced("repeats a position")
        return Item(start, self.i, atom, lo, hi, lazy)

    def atom(self) -> Node:
        p, start = self.p, self.i
        c = p[self.i]
        if c == "(":
            return self.group()
        if c == "[":
            return self.charset()
        if c == "\\":
            if self.i + 1 >= len(p):
                raise Advanced("ends in a backslash")
            n = p[self.i + 1]
            self.i += 2
            if n == "b":
                return Edge(start, self.i, "b")
            if n in "ws":
                return Cls(start, self.i, n)
            if n in "nt":
                return Lit(start, self.i, {"n": "\n", "t": "\t"}[n])
            if n.isalnum() or n == "_":
                raise Advanced(_CODES.get(n, "repeats an earlier part" if n.isdigit() else "uses a special code"))
            return Lit(start, self.i, n)
        self.i += 1
        if c == ".":
            return Cls(start, self.i, "any")
        if c in "^$":
            return Edge(start, self.i, c)
        if c in "*+?{":
            raise Advanced(f"has a {c} with nothing before it")
        return Lit(start, self.i, c)

    def group(self) -> Node:
        p, start = self.p, self.i
        for spelled, kind in ((r"(?<!\w)", "<"), (r"(?!\w)", ">")):
            if self.peek(spelled):
                self.i += len(spelled)
                return Edge(start, self.i, kind)
        capture = False
        if self.peek("(?:"):
            kind, self.i = "group", self.i + 3
        elif self.peek("(?!"):
            kind, self.i = "not", self.i + 3
        elif self.peek("(?="):
            kind, self.i = "has", self.i + 3
        elif self.peek("(?i)"):
            if start:
                raise Advanced("sets a flag inside the pattern")
            self.i += 4
            return Flags(start, self.i)
        elif m := re.match(r"\(\?P<\w+>", p[self.i:]):
            kind, capture, self.i = "group", True, self.i + m.end()
        elif self.peek("(?"):
            raise Advanced("looks behind its words, or names a part")
        else:
            kind, capture, self.i = "group", True, self.i + 1
        alt = self.alt()
        if not self.peek(")"):
            raise Advanced("has a ( that isn't closed")
        self.i += 1
        return Group(start, self.i, kind, alt, capture)

    def charset(self) -> Cls:
        p, start = self.p, self.i
        self.i += 1
        negated = self.peek("^")
        if negated:
            self.i += 1
        members: list[str] = []
        first = True
        while self.i < len(p) and (p[self.i] != "]" or first):
            first = False
            c = p[self.i]
            if c == "\\":
                n = p[self.i + 1] if self.i + 1 < len(p) else ""
                self.i += 2
                if n in ("s", "n"):
                    members.append({"s": _WS, "n": "\n"}[n])
                elif not n or n.isalnum() or n == "_":
                    raise Advanced(_CODES.get(n, "uses a special code in a set of characters"))
                else:
                    members.append(n)
                continue
            if c == "[":
                raise Advanced("has a [ inside a set")
            if p.startswith("-", self.i + 1) and self.i + 2 < len(p) and p[self.i + 2] != "]":
                hi = p[self.i + 2]
                if hi == "\\" or ord(hi) < ord(c) or ord(hi) - ord(c) > 9:
                    raise Advanced("uses a range of letters")
                members += [chr(o) for o in range(ord(c), ord(hi) + 1)]
                self.i += 3
                continue
            members.append(c)
            self.i += 1
        if self.i >= len(p):
            raise Advanced("has a [ that isn't closed")
        self.i += 1
        if negated:
            if sorted(members) == ["\n", "."]:
                return Cls(start, self.i, "sentence")
            raise Advanced("uses a set of characters to leave out")
        if not members:
            raise Advanced("has an empty set")
        return Cls(start, self.i, "set", tuple(dict.fromkeys(members)))


def parse(pattern: str) -> Alt:
    """The pattern as a tree. Advanced for anything outside the part of the regex language read here, or a tree that
    isn't Python's own reading of the pattern."""
    try:
        re.compile(pattern)
    except re.error as e:
        raise Advanced(f"isn't a valid pattern: {e}") from None
    ps = _Parser(pattern)
    tree = ps.alt()
    if ps.i != len(pattern):
        raise Advanced("has a ) with no (")
    if not _same_tree(pattern, _emit(tree)):
        raise Advanced("is read differently by Python")
    return tree


# -- the self-check: the tree, written back out, must be the same pattern to Python's own parser

def _emit(node) -> str:
    if isinstance(node, Alt):
        return "|".join(_emit(b) for b in node.branches)
    if isinstance(node, Seq):
        return "".join(_emit(i) for i in node.items)
    if isinstance(node, Item):
        span = (node.lo, node.hi)
        q = {(1, 1): "", (0, 1): "?", (0, None): "*", (1, None): "+"}.get(span)
        if q is None:
            q = f"{{{node.lo}}}" if node.lo == node.hi else f"{{{node.lo},{'' if node.hi is None else node.hi}}}"
        return _emit(node.atom) + q + ("?" if node.lazy else "")
    if isinstance(node, Lit):
        return {"\n": r"\n", "\t": r"\t"}.get(node.ch) or _SPECIAL.sub(r"\\\1", node.ch)
    if isinstance(node, Cls):
        if node.name == "set":
            return "[" + "".join(c if c == _WS else r"\n" if c == "\n" else c if c.isalnum() else "\\" + c
                                 for c in node.chars) + "]"
        return {"w": r"\w", "s": r"\s", "any": ".", "sentence": r"[^.\n]"}[node.name]
    if isinstance(node, Edge):
        return {"b": r"\b", "<": r"(?<!\w)", ">": r"(?!\w)", "^": "^", "$": "$"}[node.kind]
    if isinstance(node, Flags):
        return "(?i)"
    if isinstance(node, Group):
        head = {"not": "(?!", "has": "(?="}.get(node.kind) or ("(" if node.capture else "(?:")
        return head + _emit(node.alt) + ")"
    raise TypeError(node)


def _tree(x) -> object:
    """Python's parse of a pattern as plain data, a set of characters as its sorted characters (so [5-7] is [567])."""
    if hasattr(x, "data"):
        return [_tree(i) for i in x.data]
    if isinstance(x, tuple) and len(x) == 2 and str(x[0]) == "IN":
        chars, other = set(), []
        for op, av in x[1]:
            if str(op) == "LITERAL":
                chars.add(av)
            elif str(op) == "RANGE":
                chars.update(range(av[0], av[1] + 1))
            else:
                other.append(_tree((op, av)))
        return ("IN", tuple(sorted(chars)), tuple(sorted(map(repr, other))))
    if isinstance(x, (tuple, list)):
        return tuple(_tree(i) for i in x)
    return repr(x)


try:  # the parser re itself uses; private, so a Python without it skips the self-check (the parser stays strict)
    from re import _parser  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    _parser = None


def _same_tree(pattern: str, emitted: str) -> bool:
    if _parser is None:  # pragma: no cover
        return True
    try:
        return _tree(_parser.parse(pattern)) == _tree(_parser.parse(emitted))
    except re.error:
        return False


# -- a phrase as tokens: "w" text, "more" (letters may follow), "gap" (anything between), "or" (one of some options,
# or maybe none), and "b"/"<"/">" word edges, resolved by _edges

def _t(v: str) -> dict:
    return {"t": "w", "v": v}


def _first(tok: dict) -> set[str]:
    t = tok["t"]
    if t == "w":
        return {"w" if re.match(r"\w", tok["v"]) else "n"}
    if t == "more":
        return {"w"}
    if t == "gap":
        return {"any"}
    if t == "or":
        return set().union(*(_seq_first(o) - {"edge"} for o in tok["opts"]))
    return set()


def _last(tok: dict) -> set[str]:
    if tok["t"] == "w":
        return {"w" if re.match(r"\w", tok["v"][-1]) else "n"}
    if tok["t"] == "or":
        return set().union(*(_seq_last(o) - {"edge"} for o in tok["opts"]))
    return _first(tok)


def _nullable(tok: dict) -> bool:
    t = tok["t"]
    if t == "more":
        return not tok.get("need")
    if t == "or":
        return tok["opt"] or any(all(_nullable(x) for x in o) for o in tok["opts"])
    return t != "w"


def _seq_first(toks: list[dict]) -> set[str]:
    out: set[str] = set()
    for tok in toks:
        out |= _first(tok)
        if not _nullable(tok):
            return out
    return out | {"edge"}


def _seq_last(toks: list[dict]) -> set[str]:
    out: set[str] = set()
    for tok in reversed(toks):
        out |= _last(tok)
        if not _nullable(tok):
            return out
    return out | {"edge"}


def _tokens(items: list[Item], kind: str, nested: bool = False) -> list[dict]:
    out: list[dict] = []

    def text(v: str):
        if out and out[-1]["t"] == "w":
            out[-1] = _t(out[-1]["v"] + v)
        else:
            out.append(_t(v))

    for it in items:
        a, span = it.atom, (it.lo, it.hi)
        if isinstance(a, Flags):
            continue
        if isinstance(a, Edge):
            if a.kind in "^$":
                raise Advanced("is tied to the start or end")
            if nested:
                raise Advanced("has a word edge inside a choice")
            out.append({"t": a.kind})
        elif isinstance(a, Lit):
            if span == (1, 1):
                text(a.ch)
            elif span == (0, 1):
                out.append({"t": "or", "opts": [[_t(a.ch)]], "opt": True})
            else:
                raise Advanced("repeats a letter")
        elif isinstance(a, Cls):
            if a.name == "w":
                if span not in ((0, None), (1, None)):
                    raise Advanced("counts letters")
                out.append({"t": "more", "need": it.lo == 1})
            elif a.name == "s":
                if span in ((1, 1), (1, None)):
                    text(" ")
                elif span in ((0, 1), (0, None)):
                    out.append({"t": "or", "opts": [[_t(" ")]], "opt": True})
                else:
                    raise Advanced("counts spaces")
            elif a.name == "any":
                if span != (0, None):
                    raise Advanced("uses a dot for one character")
                out.append({"t": "gap", "v": "any" if kind in TITLE_KINDS else "line"})
            elif a.name == "sentence":
                if it.lo != 0:
                    raise Advanced("counts characters")
                out.append({"t": "gap", "v": "sentence", "most": it.hi})
            else:
                if span not in ((1, 1), (0, 1)):
                    raise Advanced("repeats a set of characters")
                chars = [" " if c == _WS else c for c in a.chars]
                if span == (1, 1) and len(chars) == 1:
                    text(chars[0])
                else:
                    out.append({"t": "or", "opts": [[_t(c)] for c in dict.fromkeys(chars)], "opt": span == (0, 1)})
        elif isinstance(a, Group):
            if a.kind != "group":
                raise Advanced("checks what follows, inside a choice")
            if span not in ((1, 1), (0, 1)):
                raise Advanced("repeats a group")
            opts = [_tokens(b.items, kind, nested=True) for b in a.alt.branches]
            if span == (1, 1) and len(opts) == 1:
                for tok in opts[0]:
                    text(tok["v"]) if tok["t"] == "w" else out.append(tok)
            else:
                out.append({"t": "or", "opts": opts, "opt": span == (0, 1)})
        else:  # pragma: no cover
            raise Advanced("has a part this page can't read")
    return out


def _edges(toks: list[dict]) -> list[dict]:
    """Resolves the word edges: at the ends of the phrase they make it whole words; inside it they must say nothing
    more than a space or symbol there already does, or mark a gap's side as a word's start. An end with no edge gets
    a "more": the phrase can sit inside a longer word. Advanced when an edge means something the words can't show."""
    toks = list(toks)
    left = toks[0]["t"] if toks and toks[0]["t"] in ("b", "<") else None
    right = toks[-1]["t"] if len(toks) > 1 and toks[-1]["t"] in ("b", ">") else None
    toks = toks[bool(left):len(toks) - bool(right)]
    if not toks or not any(t["t"] == "w" or t["t"] == "or" for t in toks):
        raise Advanced("has no words")
    # "sr\.?\b": an optional symbol between a word and its edge changes nothing (without it, "Sr." still matches),
    # so the edge is the word's own
    if right == "b" and len(toks) > 1 and _optional_symbol(toks[-1]) and _seq_last(toks[:-1]) == {"w"}:
        toks.pop()
    if left == "b" and len(toks) > 1 and _optional_symbol(toks[0]) and _seq_first(toks[1:]) == {"w"}:
        toks.pop(0)
    # \b beside a symbol means a letter must be on its other side: the opposite of a whole word
    if (left == "b" and _seq_first(toks) != {"w"}) or (right == "b" and _seq_last(toks) != {"w"}):
        raise Advanced("has a word edge beside a symbol")
    out: list[dict] = []
    for i, tok in enumerate(toks):
        if tok["t"] not in ("b", "<", ">"):
            out.append(tok)
            continue
        before, after = _seq_last(toks[:i]), _seq_first(toks[i + 1:])
        k = tok["t"]
        if ((k == "b" and ((before == {"w"} and after == {"n"}) or (before == {"n"} and after == {"w"})))
                or (k == "<" and before == {"n"}) or (k == ">" and after == {"n"})):
            continue  # a space or symbol is there anyway
        if k in ("b", "<") and after == {"w"} and "any" in before and out and out[-1]["t"] == "gap":
            out[-1] = {**out[-1], "right": "spaced"}
            continue
        if k in ("b", ">") and before == {"w"} and "any" in after and i + 1 < len(toks) and toks[i + 1]["t"] == "gap":
            toks[i + 1] = {**toks[i + 1], "left": "spaced"}
            continue
        raise Advanced("has a word edge the words can't show")
    if not left and out[0]["t"] not in ("gap", "more"):
        out.insert(0, {"t": "more"})
    if not right and out[-1]["t"] not in ("gap", "more"):
        out.append({"t": "more"})
    return out


def _optional_symbol(tok: dict) -> bool:
    return tok["t"] == "or" and tok["opt"] and all(_seq_first(o) == {"n"} and _seq_last(o) == {"n"}
                                                   for o in tok["opts"])


def _small(tok: dict) -> bool:
    """A choice short enough to spell out each way ("-" or " ", "s", "graph"); a longer one is shown as a choice."""
    return all(len(text(o, strip=False)) <= 6 for o in tok["opts"])


def _variants(toks: list[dict], most: int = 3) -> list[list[dict]] | None:
    """Every way the phrase can be spelled, when there are at most `most`, no gap and only short choices:
    "front-end", "front end", "frontend". None otherwise."""
    out: list[list[dict]] = [[]]
    for tok in toks:
        if tok["t"] == "gap" or (tok["t"] == "or" and not _small(tok)):
            return None
        if tok["t"] != "or":
            out = [[*v, tok] for v in out]
        else:
            opts = []
            for o in tok["opts"]:
                v = _variants(o, most)
                if v is None:
                    return None
                opts += v
            if tok["opt"]:
                opts = [*opts, []]
            out = [v + o for v in out for o in opts]
        if len(out) > most:
            return None
    return [_join(v) for v in out]


def _join(toks: list[dict]) -> list[dict]:
    out: list[dict] = []
    for tok in toks:
        if tok["t"] == "w" and out and out[-1]["t"] == "w":
            out[-1] = _t(out[-1]["v"] + tok["v"])
        else:
            out.append(tok)
    return out


def _tidy(toks: list[dict]) -> list[dict]:
    """Easier to read, the same words: an optional ending after a letter in brackets ("kernel(s)"), a choice's
    options spelled out when they are few ("part[- ]?time" is part-time, part time, parttime)."""
    out: list[dict] = []
    for tok in toks:
        if tok["t"] == "or":
            if (tok["opt"] and len(tok["opts"]) == 1 and len(tok["opts"][0]) == 1 and tok["opts"][0][0]["t"] == "w"
                    and tok["opts"][0][0]["v"].isalpha() and len(tok["opts"][0][0]["v"]) <= 6 and out
                    and out[-1]["t"] == "w" and out[-1]["v"][-1:].isalpha()):  # an ending: "kernel(s)", "poly(graph)"
                out[-1] = _t(out[-1]["v"] + f"({tok['opts'][0][0]['v']})")
                continue
            opts = []
            for o in tok["opts"]:
                o = _tidy(o)
                v = _variants(o)
                opts += v if v and not _separators(tok) else [o]
            tok = {**tok, "opts": opts}
        if tok["t"] == "w" and out and out[-1]["t"] == "w":
            out[-1] = _t(out[-1]["v"] + tok["v"])
            continue
        out.append(tok)
    return out


def _separators(tok: dict) -> bool:
    """A choice of spaces and dashes only ("[- ]", "\\s*"): shown as one of them, where it's one of several choices."""
    return tok["t"] == "or" and all(len(o) == 1 and o[0]["t"] == "w" and len(o[0]["v"]) == 1
                                    and o[0]["v"] in _SEPARATORS for o in tok["opts"])


def _sep_shown(tok: dict, beside_sep: bool) -> str:
    """The one spelling a run of spaces and dashes is shown with: a dash where there may be one, an optional dot as
    a dot ("U.S."), an optional space beside another separator as nothing ("0-2")."""
    chars = [o[0]["v"] for o in tok["opts"]]
    if tok["opt"] and "." in chars:
        return "."
    if tok["opt"] and beside_sep:
        return ""
    return "-" if "-" in chars else " " if " " in chars else chars[0]


def segments(toks: list[dict]) -> list[dict]:
    """The tokens as pieces the page shows: {k: "w" | "more" | "gap" | "or" | "opt", v, sep?}. "or" is one of its
    words (v lists them, " / " between), "opt" a word that may be there or not; a run of spaces and dashes that can
    vary is shown as one of them, marked sep."""
    out: list[dict] = []
    for i, tok in enumerate(toks):
        t = tok["t"]
        if t == "w":
            out.append({"k": "w", "v": tok["v"]})
        elif t == "more":
            out.append({"k": "more", "v": MORE, **({"need": True} if tok.get("need") else {})})
        elif t == "gap":
            if tok["v"] == "sentence":
                v = f"up to {tok['most']} characters" if tok.get("most") is not None else "same sentence"
                out.append({"k": "gap", "v": v, "within": "sentence"})
            else:
                out.append({"k": "gap", "v": MORE, "within": tok["v"], "left": tok.get("left", "glued"),
                            "right": tok.get("right", "glued")})
        elif _separators(tok):
            beside = any(0 <= j < len(toks) and _separators(toks[j]) for j in (i - 1, i + 1))
            out.append({"k": "w", "v": _sep_shown(tok, beside), "sep": True})
        else:
            words = " / ".join(text(o, strip=False) for o in tok["opts"])
            out.append({"k": "opt" if tok["opt"] else "or", "v": words})
    merged: list[dict] = []
    for s in out:  # adjacent text, separators included, as one piece
        if s["k"] == "w" and merged and merged[-1]["k"] == "w":
            merged[-1] = {"k": "w", "v": merged[-1]["v"] + s["v"],
                          **({"sep": True} if s.get("sep") or merged[-1].get("sep") else {})}
        else:
            merged.append(s)
    return merged


def text(toks: list[dict], strip: bool = True) -> str:
    """The tokens as one line: "recruit…", "senior … engineer", "(conduct… / perform…) (maybe hands-on) pen test(s)"."""
    segs = segments(toks)
    out = []
    for s in segs:
        if s["k"] == "gap":
            if s["within"] == "sentence":
                out.append(f" {MORE}{s['v']}{MORE} ")
            else:
                out.append((" " if s["left"] == "spaced" else "") + MORE + (" " if s["right"] == "spaced" else ""))
        elif s["k"] == "opt":  # "(relevant )?": the space goes outside the brackets
            v = s["v"]
            out.append((" " if v[:1] == " " else "") + f"(maybe {v.strip()})" + (" " if v[-1:] == " " else ""))
        elif s["k"] == "or":
            out.append(s["v"] if len(segs) == 1 else f"({s['v']})")
        else:
            out.append(s["v"])
    line = re.sub(r" {2,}", " ", "".join(out))
    return line.strip() if strip else line


def _label(toks: list[dict]) -> str:
    v = _variants(toks)
    return " / ".join(text(x) for x in v) if v and len(v) > 1 else text(toks)


def _escape(word: str) -> str:
    return _SPECIAL.sub(r"\\\1", word)


# -- one rule read

@dataclass
class _Slot:
    """The alternatives a phrase is built around: each one, with the text before and after it, is a chip."""
    alt: Alt | None  # None: the whole phrase is one chip
    prefix: list[Item] = field(default_factory=list)
    suffix: list[Item] = field(default_factory=list)


def _slot(items: list[Item]) -> _Slot:
    groups = [i for i, it in enumerate(items) if isinstance(it.atom, Group) and it.atom.kind == "group"
              and (it.lo, it.hi) == (1, 1) and len(it.atom.alt.branches) > 1]
    if len(groups) != 1:
        return _Slot(None)
    g = groups[0]
    return _Slot(items[g].atom.alt, items[:g], items[g + 1:])


def _drop(pattern: str, alt: Alt, i: int) -> str:
    """The pattern without alternative i (with the | beside it)."""
    b = alt.branches
    if i < len(b) - 1:
        return pattern[:b[i].start] + pattern[b[i + 1].start:]
    return pattern[:b[i - 1].end] + pattern[b[i].end:]


def _chip(toks: list[dict], drop: str | None, quote: bool = False) -> dict:
    toks = _tidy(toks)
    v = _variants(toks)
    label = _label(toks)
    if quote and " " in label:
        label = f"“{label}”"
    out = {"text": label, "segments": segments(toks) if not v or len(v) == 1 else [{"k": "w", "v": label}],
           "drop": drop}
    if any(t["t"] == "more" and t.get("need") for t in toks):
        out["note"] = "“…” here needs at least one more letter"
    return out


def _chips(pattern: str, kind: str, items: list[Item], cut: tuple[int, int] | None, quote: bool) -> dict:
    """A part of a rule: its chips, and where a new word can go (the end of its alternatives, when the phrase is
    only those alternatives between word edges), or None. cut: what goes when its last chip does (a lookahead);
    None: the whole rule."""
    slot = _slot(items)
    last = None if cut is None else pattern[:cut[0]] + pattern[cut[1]:]
    if slot.alt is not None and sum(it.end - it.start for it in slot.prefix + slot.suffix
                                    if not isinstance(it.atom, Edge)) > _SHARED:
        slot = _Slot(None)  # each chip would repeat a long phrase: one chip, its choice shown inside it
    if slot.alt is None:
        return {"chips": [_chip(_edges(_tokens(items, kind)), last, quote)], "add_at": None}
    chips = []
    for i, b in enumerate(slot.alt.branches):
        drop = _drop(pattern, slot.alt, i) if len(slot.alt.branches) > 1 else last
        chips.append(_chip(_edges(_tokens(slot.prefix + b.items + slot.suffix, kind)), drop, quote))
    edges_only = all(isinstance(i.atom, Edge) and i.atom.kind in ("b", "<", ">") for i in slot.prefix + slot.suffix)
    return {"chips": chips, "add_at": slot.alt.end if edges_only else None}


def _words_in(pattern: str) -> list[str]:
    """The plain words written in a pattern: for an advanced rule, what it's about, never a claim of what it does."""
    bare = re.sub(r"\\[A-Za-z]|\(\?[:!=<]+|\{[\d,]*\}|\[[^\]]*\]", " ", pattern)
    words = re.findall(r"[A-Za-z][A-Za-z'’\-]{2,}(?: [A-Za-z][A-Za-z'’\-]{2,})?", bare)
    return list(dict.fromkeys(w.lower() for w in words))[:24]


def view(pattern: str, kind: str) -> dict:
    """One pattern read for the page: {pattern, kind: "words" | "sentence" | "advanced", parts, text}, and for an
    advanced one why and words (the words written in it), and error when it isn't a valid pattern.

    parts: [{role, chips, add_at}], role "has" (what it looks for), "also" (a title must also have one of these) or
    "not" (and none of these). A chip: {text, segments, drop}: drop is the pattern without that chip, or None when
    removing it removes the rule. A words rule has one part, a sentence more."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    base = {"pattern": pattern, "kind": "advanced", "parts": []}
    try:
        if kind == "titles" and (plain := _plain_title(pattern)) is not None:
            return {**base, "kind": "words", "parts": [{"role": "has", "chips": [plain], "add_at": None}],
                    "text": plain["text"], **({"anyorder": True} if plain.pop("anyorder", False) else {})}
        parts = _read(pattern, kind)
    except Advanced as e:
        out = {**base, "why": str(e), "words": _words_in(pattern), "text": "an advanced rule"}
        try:
            re.compile(titlematch.exact(pattern) if kind == "titles" else pattern)
        except re.error as err:
            out["error"] = str(err)
        return out
    words = len(parts) == 1 and parts[0]["role"] == "has"
    return {**base, "kind": "words" if words else "sentence", "parts": parts, "text": rule_text(parts, kind)}


def _plain_title(pattern: str) -> dict | None:
    """A title in plain words (any order), a "quoted" one (in order) or set_search's whole short word, as its chip;
    None for a regex."""
    p = pattern.strip()
    if m := titlematch.WHOLE_WORD.match(p):
        return {"text": m.group(1), "segments": [{"k": "w", "v": m.group(1)}], "drop": None}
    if len(p) >= 2 and p[0] == p[-1] == '"':
        inner = p[1:-1]
        if re.search(r"[\\^$*+?()\[\]{}|]", re.sub(r"\\(\W)", "", inner)):
            return None
        words = re.sub(r"\\(\W)", r"\1", inner)
        return {"text": f"“{words}”", "segments": [{"k": "w", "v": f"“{words}”"}], "drop": None, "quoted": True}
    if titlematch.plain_words(pattern) is None:
        return None
    words = re.sub(r"\\(\W)", r"\1", p)
    return {"text": words, "segments": [{"k": "w", "v": words}], "drop": None, "anyorder": True}


def _read(pattern: str, kind: str) -> list[dict]:
    tree = parse(pattern)
    quote = kind == "titles"  # a regex title is matched in order: its phrases are shown in quotes
    if len(tree.branches) > 1:  # a|b at the top: each alternative its own chip
        chips = []
        for i, b in enumerate(tree.branches):
            chips.append(_chip(_edges(_tokens(b.items, kind)), _drop(pattern, tree, i), quote))
        return [{"role": "has", "chips": chips, "add_at": None}]
    items = [it for it in tree.branches[0].items if not isinstance(it.atom, Flags)]
    if not items:
        raise Advanced("has no words")
    if isinstance(items[0].atom, Edge) and items[0].atom.kind == "^":
        return _sentence(pattern, kind, items[1:], False)  # a sentence is never beside an any-order title
    if any(isinstance(it.atom, Group) and it.atom.kind != "group" for it in items):
        raise Advanced("checks what comes after its words")
    return [{"role": "has", **_chips(pattern, kind, items, None, quote)}]


def _sentence(pattern: str, kind: str, items: list[Item], quote: bool) -> list[dict]:
    """^(?!.*X)(?=.*Y).*Z: a title with Z, and one of Y, and none of X, each anywhere in it."""
    if kind not in TITLE_KINDS:
        raise Advanced("checks only the first line of a posting")  # ^ and .* stop at the line break after the title
    conds, i = [], 0
    while i < len(items) and isinstance(items[i].atom, Group) and items[i].atom.kind in ("not", "has"):
        conds.append(items[i])
        i += 1
    rest = items[i:]
    if not conds or not rest or not _anywhere(rest[0]):
        raise Advanced("is tied to the start of the title")
    body = rest[1:]
    if not body:
        raise Advanced("has nothing it looks for")
    parts = [{"role": "has", **_chips(pattern, kind, body, None, quote)}]
    for c in conds:
        branches = c.atom.alt.branches
        if len(branches) != 1 or len(branches[0].items) < 2 or not _anywhere(branches[0].items[0]):
            raise Advanced("has a condition of another shape")
        part = _chips(pattern, kind, branches[0].items[1:], (c.start, c.end), quote)
        parts.append({"role": "not" if c.atom.kind == "not" else "also", **part})
    return sorted(parts, key=lambda p: ("has", "also", "not").index(p["role"]))


def _anywhere(it: Item) -> bool:
    return isinstance(it.atom, Cls) and it.atom.name == "any" and (it.lo, it.hi) == (0, None)


def rule_text(parts: list[dict], kind: str) -> str:
    """A rule as one line: "intern, new grad", or "director, principal; unless with engineer…, data"."""
    def words(p):
        return ", ".join(c["text"] for c in p["chips"])
    out = [words(next(p for p in parts if p["role"] == "has"))]
    for p in parts:
        if p["role"] == "also":
            out.append(f"with one of {words(p)}")
        elif p["role"] == "not":
            out.append(f"{'not with' if kind == 'titles' else 'unless with'} {words(p)}")
    return "; ".join(out)


# -- writing: new words, and a word added to a rule

def _phrase(phrase: str) -> str:
    p = " ".join((phrase or "").replace("...", MORE).split())
    if not p.strip(MORE + " \"“”"):
        raise ValueError("type a word or a phrase")
    return p


def add(kind: str, phrase: str) -> str:
    """A phrase typed in plain words as a new pattern that matches it literally; a word ending in "…" (or "...") may
    run on. Titles keep their own rule (titlematch.py): plain words in any order, a short word whole, "quotes" in
    order. The rest are matched as whole words: "intern" leaves out an Intern, not Internal Tools."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    p = _phrase(phrase)
    quoted = len(p) >= 2 and p[0] in "\"“" and p[-1] in "\"”"
    body = p[1:-1].strip() if quoted else p
    if not body.strip(MORE):
        raise ValueError("type a word or a phrase")
    escaped = r"\w*".join(_escape(x) for x in body.split(MORE))
    if kind == "titles":
        if quoted:
            return f'"{escaped}"'
        if MORE not in body and body.isalpha() and len(body) <= _SHORT and body.lower() != "remote":
            return rf"\b(?:{body})\b"
        if MORE not in body:
            return escaped
    left = r"\b" if re.match(r"\w", body) else r"(?<!\w)"
    right = "" if body.endswith(MORE) else r"\b" if re.search(r"\w$", body) else r"(?!\w)"
    return left + escaped + right


def insert(pattern: str, kind: str, at: int, phrase: str) -> str:
    """The pattern with a phrase added as one more alternative at `at` (a part's add_at): matched literally, between
    the same word edges as the words beside it."""
    if not any(p["add_at"] == at for p in view(pattern, kind)["parts"]):
        raise ValueError("a word can't be added there: change this rule under Advanced")
    p = _phrase(phrase)
    if not re.match(r"\w", p) or not re.search(r"\w$", p.rstrip(MORE)):
        raise ValueError("these words start and end with a letter or digit: add this one as a rule of its own")
    return pattern[:at] + "|" + r"\w*".join(_escape(x) for x in p.split(MORE)) + pattern[at:]


# -- what the rules do: examples from the saved jobs, and one title tried

def matches(pattern: str, kind: str, title: str, text: str = ""):
    """Whether a rule of this kind finds a posting, as the filters match it (filters.py): a wanted title, a title to
    leave out, or words in the posting (its title and text)."""
    if kind == "titles":
        return titlematch.matches(pattern, title)
    if kind == "exclude_titles":
        return re.search(pattern, title, re.I)
    return re.search(pattern, f"{title}\n{text}", re.I)


def examples(pattern: str, kind: str, titles: Iterable[str] = (), postings: Iterable[tuple[str, str]] = (),
             most: int = 6) -> dict:
    """What a rule does to the saved jobs: {found, near, found_n, scanned}. For a title rule, found is titles it
    matches and near titles with one of its words that it doesn't; for a text rule (exclude_text, flags), found is
    postings it matches, each with the words it found there (said)."""
    try:
        re.compile(titlematch.exact(pattern) if kind == "titles" else pattern)
    except re.error as e:
        raise ValueError(f"isn't a valid pattern: {e}") from None
    found, near, found_n, scanned = [], [], 0, 0
    if kind in TITLE_KINDS:
        words = [w for w in _words_in(pattern) if len(w) >= 4]
        near_rx = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")", re.I) if words else None
        for t in dict.fromkeys(titles):
            scanned += 1
            if matches(pattern, kind, t):
                found_n += 1
                if len(found) < most:
                    found.append({"title": t})
            elif near_rx and len(near) < most and near_rx.search(t):
                near.append({"title": t})
    else:
        for t, body in postings:
            scanned += 1
            if m := matches(pattern, kind, t, body):
                found_n += 1
                if len(found) < most:
                    found.append({"title": t, "said": _around(f"{t}\n{body}", m)})
    return {"found": found, "near": near, "found_n": found_n, "scanned": scanned}


TITLES = 40_000  # the most distinct saved titles a rule's examples look through
POSTINGS = 3_000  # and the newest open postings a text rule's examples read


def saved(store) -> tuple[list[str], list[tuple[str, str]]]:
    """The saved jobs examples() looks through: their distinct titles (closed ones too), and the newest open postings
    as (title, text)."""
    titles = list(dict.fromkeys(j.listed_title for j in store.iter_where(include_closed=True) if j.listed_title))
    postings = []
    for job, _ in store.iter_jobs():
        if job.description:
            postings.append((job.listed_title, job.description))
            if len(postings) >= POSTINGS:
                break
    return titles[:TITLES], postings


def _around(text: str, m: re.Match, side: int = 50) -> str:
    a, b = max(0, m.start() - side), min(len(text), m.end() + side)
    return ("…" if a else "") + " ".join(text[a:b].split()) + ("…" if b < len(text) else "")


def try_title(filters: dict, title: str) -> dict:
    """One title through the title rules and the words to leave out (the title alone: on Today a posting's text is
    checked too). {shown, why, rule: {list, index} | None}; why in plain words, quoting the title's own words."""
    title = " ".join((title or "").split())
    if not title:
        raise ValueError("type a job title to try")
    wanted = [p for p in filters.get("titles") or [] if isinstance(p, str)]
    hit = next((i for i, p in enumerate(wanted) if titlematch.matches(p, title)), None)
    if wanted and hit is None:
        return {"shown": False, "why": "Left out: none of your job titles match it.", "rule": None}
    for key, what in (("exclude_titles", "Leave out titles with"), ("exclude_text", "Leave out postings that mention")):
        for i, p in enumerate(filters.get(key) or []):
            if m := re.search(p, title, re.I):
                said = " ".join(m.group(0).split()) or title
                return {"shown": False, "why": f"Left out: it has “{said}” ({what}).",
                        "rule": {"list": key, "index": i}}
    if hit is None:
        return {"shown": True, "why": "Shown: you haven't named any job titles, so every title passes.", "rule": None}
    p = wanted[hit]
    written = re.search(titlematch.exact(p), title, re.I)
    why = (f"Shown: it has “{' '.join(written.group(0).split())}” (Job titles)." if written and written.group(0).strip()
           else f"Shown: it has the words of “{view(p, 'titles')['text']}”, in another order (Job titles).")
    return {"shown": True, "why": why, "rule": {"list": "titles", "index": hit}}


def views(filters: dict) -> dict:
    """The four lists read for the page: {titles: [view], exclude_titles, exclude_text, flags}; a flag's view has its
    warning (why it matters: the warning's name)."""
    out = {k: [view(p, k) for p in filters.get(k) or [] if isinstance(p, str)]
           for k in ("titles", "exclude_titles", "exclude_text")}
    flags = filters.get("flags") if isinstance(filters.get("flags"), dict) else {}
    out["flags"] = [{**view(p, "flags"), "warning": w} for p, w in flags.items()]
    return out


def counts(filters: dict) -> dict:
    """How each list reads, without what it says: {list: {rules, chips, sentences, advanced}}."""
    out = {}
    for k, vs in views(filters).items():
        out[k] = {"rules": len(vs),
                  "chips": sum(len(p["chips"]) for v in vs if v["kind"] == "words" for p in v["parts"]),
                  "sentences": sum(v["kind"] == "sentence" for v in vs),
                  "advanced": sum(v["kind"] == "advanced" for v in vs)}
    return out
