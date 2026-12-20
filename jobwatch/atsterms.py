"""What to do about each keyword the ATS check finds missing, so tailoring ends with a pass you can act on.

A tailored resume picks your confirmed facts by the posting's wording, but a fact often says a keyword in other words
("fine-tuned a reranker" is machine learning) and a keyword search only finds the word itself. Each missing keyword
is sorted into one of four, from your own files, with no model (and a fifth, judged, when a model answers):

- supported: a fact in your profile (resume-kit's profile.yaml) shows it, in the same words (one the version left
  out) or in other words (data/related.yaml: narrower work that implies it), or you confirmed it before (resume-kit's
  terms.yaml). The fact is the evidence, and adding the keyword puts it on the version's "Key skills" line and
  rebuilds (tailor.add_term), still within the page target;
- judged: no fact uses its words, but a model read one of your facts as showing it in other words, and quoted it
  (atsjudge.py, when a model answers). The quoted fact is the evidence; you add it with a click, as supported;
  A model may also read a fact as implying it (the work it names, not by its name): judged too, with a proposed line
  drawn from that fact, which your click confirms;
- absent: a model found no fact shows it and it names a product, platform or credential none of your facts names
  (a data platform you never used, a cloud certification), or it trips one of your guardrails. Listed out of the
  way; you can still say it is true, in your own words;
- ask: nothing in your files shows it in its words (nor, when a model answered, in others). Only you can say whether
  it is true of you; your own words for where and how become the fact that backs it (a model's closest fact, when it
  named one, is offered to start from). Nothing is ever added for you;
- gap: you said it isn't true of you. Remembered for every job (a real gap stays one), and listed apart;
- ignored: you said it is no real requirement of this posting (a team's name, a word the counter got wrong). It no
  longer counts, at this job; one ignored at LEARNED jobs or more stops counting anywhere, unless the skills catalog
  knows it. `jobwatch ats --ignored` lists them, to improve the counter.

What you chose is kept in ats-terms.json beside the store.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from functools import lru_cache
from importlib import resources
from pathlib import Path

import yaml

from . import degrees, filelock
from .store import Store

SUPPORTED, ASK, GAP, IGNORED = "supported", "ask", "gap", "ignored"
JUDGED = "judged"    # an ASK a model found a fact shows in other words (atsjudge.py)
ABSENT = "absent"    # an ASK a model found no fact shows: a product or credential your facts don't name
SORTS = (SUPPORTED, JUDGED, ASK, ABSENT, GAP)
FILE = "ats-terms.json"
LEARNED = 2          # a word ignored at this many jobs is no keyword anywhere (unless the catalog knows it)
EVIDENCE = 2         # facts shown per keyword
TERMS_FILE = "terms.yaml"  # resume-kit's confirmed keywords, beside profile.yaml


def _word(w: str) -> str:
    """One word, singular: "systems" and "system" are one keyword ("class", "bias", "status" keep their s)."""
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("xes", "ches", "shes", "sses")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "is", "us")):
        return w[:-1]
    return w


def _key(term: str) -> str:
    """The term as one answer is kept under: case, a hyphen or space between words and a plural don't matter
    ("Production-Grade AI Systems" and "production grade AI system" are one)."""
    return " ".join(_word(w) for w in re.sub(r"[-–—_]+", " ", term.lower()).split())


def _parts(term: str) -> list[str]:
    """The term, and each name of an any-of row ("JAX / Quillon"): an answer to the row is an answer to its names, so
    the next job that lists only one of them has it answered."""
    names = [" ".join(n.split()) for n in term.split(" / ")]
    return [term, *names] if len(names) > 1 else [term]


# ---- what you chose, remembered

def _path(store: Store) -> Path:
    return Path(store.path).parent / FILE


def memory(store: Store) -> dict:
    """{ignored: {term key: {term, jobs: [key, ...], at}}, gaps: {term key: {term, at}}}."""
    try:
        data = json.loads(_path(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    out: dict = {"ignored": {}, "gaps": {}}
    for sort_, rows in (("ignored", data.get("ignored")), ("gaps", data.get("gaps"))):
        for k, row in (rows if isinstance(rows, dict) else {}).items():  # answers kept under an older, plainer key
            if not isinstance(row, dict):
                continue
            into = out[sort_].setdefault(_key(str(row.get("term") or k)), row)
            if into is not row and sort_ == "ignored":
                into["jobs"] = sorted({*into.get("jobs", []), *row.get("jobs", [])})
    return out


def _save(store: Store, data: dict) -> None:
    filelock.write_json(_path(store), data)


def remember(store: Store, key: str, term: str, sort: str) -> None:
    """Keep that `term` is no real requirement of job `key` (IGNORED), or not true of you (GAP)."""
    if sort not in (IGNORED, GAP):
        raise ValueError(f"can only remember {IGNORED} or {GAP}, not {sort!r}")
    with filelock.locked(_path(store)):  # one file for every job: Prepares running at once take turns
        _remember(store, key, term, sort)


def _remember(store: Store, key: str, term: str, sort: str) -> None:
    data, now = memory(store), datetime.now().astimezone().isoformat(timespec="seconds")
    for name in _parts(term):
        k = _key(name)
        if sort == IGNORED:
            row = data["ignored"].setdefault(k, {"term": name, "jobs": [], "at": now})
            row["jobs"] = sorted({*row["jobs"], key})
        else:
            data["gaps"][k] = {"term": name, "at": now}
    _save(store, data)


def forget(store: Store, key: str, term: str) -> bool:
    """Undo `remember` for this job's term (a gap is forgotten everywhere). Whether anything was kept."""
    with filelock.locked(_path(store)):
        return _forget(store, key, term)


def _forget(store: Store, key: str, term: str) -> bool:
    data, changed = memory(store), False
    for k in dict.fromkeys(_key(n) for n in _parts(term)):
        changed = bool(data["gaps"].pop(k, None)) or changed
        if row := data["ignored"].get(k):
            if key in row["jobs"]:
                row["jobs"].remove(key)
                changed = True
            if not row["jobs"]:
                del data["ignored"][k]
    if changed:
        _save(store, data)
    return changed


def ignored_here(data: dict, key: str, term: str, catalog: bool) -> bool:
    """Ignored at this job, or (a word the catalog doesn't know) at LEARNED jobs or more."""
    row = data["ignored"].get(_key(term))
    return bool(row) and (key in row["jobs"] or (not catalog and len(row["jobs"]) >= LEARNED))


def ignored_list(store: Store) -> list[dict]:
    """Every ignored word with the jobs it was ignored at, most first: what to teach the counter."""
    rows = [{"term": r["term"], "jobs": r["jobs"], "learned": len(r["jobs"]) >= LEARNED}
            for r in memory(store)["ignored"].values()]
    return sorted(rows, key=lambda r: (-len(r["jobs"]), r["term"].lower()))


# ---- your facts

def library(profile: Path | None) -> list[dict]:
    """Every fact in the profile: [{id, text, where}] (role bullets first, then skills, projects, certificates)."""
    try:
        raw = yaml.safe_load(profile.read_text(encoding="utf-8")) if profile else None
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        raw = None
    if not isinstance(raw, dict):
        return []
    out = []
    for role in raw.get("roles") or []:
        if isinstance(role, dict):
            org = str(role.get("org") or "").split(",")[0].strip()  # "Northwind Traders, Denver, CO": the name
            where = ", ".join(w for w in (str(role.get("title") or ""), org) if w)
            out += [{"id": str(i), "text": " ".join(str(t).split()), "where": where}
                    for i, t in (role.get("bullets") or {}).items()]
    for section, items in (("Skills", raw.get("skills")), ("Projects", (raw.get("open_source") or {}).get("items")),
                           ("Certificates", raw.get("certs")), ("About", raw.get("about"))):
        if isinstance(items, dict):
            out += [{"id": str(i), "text": " ".join(str(t).split()), "where": section} for i, t in items.items()]
    return out


def confirmed(profile: Path | None) -> dict[str, dict]:
    """{term key: {term, backed_by, said}} from resume-kit's terms.yaml beside the profile."""
    try:
        raw = yaml.safe_load((profile.parent / TERMS_FILE).read_text(encoding="utf-8")) if profile else None
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        raw = None
    terms = (raw or {}).get("terms") if isinstance(raw, dict) else None
    return {_key(str(t)): {"term": str(t), **(v if isinstance(v, dict) else {})}
            for t, v in (terms or {}).items()} if isinstance(terms, dict) else {}


@lru_cache(maxsize=1)
def related() -> dict[str, list[re.Pattern]]:
    raw = yaml.safe_load(resources.files("jobwatch").joinpath("data/related.yaml").read_text(encoding="utf-8"))
    return {str(k).lower(): [re.compile(p, re.I) for p in v] for k, v in (raw or {}).items()}


def _names(row: dict) -> list[dict]:
    """The row's keywords: itself, or each one of an any-of row ("JAX / Quillon")."""
    return row.get("members") or [row]


def _short(text: str, at: re.Match | None = None, most: int = 220) -> str:
    """The fact, cut around where the match is when it's long."""
    if len(text) <= most:
        return text
    start = max(0, (at.start() if at else 0) - most // 3)
    cut = text[start:start + most].strip()
    return ("…" if start else "") + cut + ("…" if start + most < len(text) else "")


def _glued(text: str, m: re.Match) -> bool:
    """The match is only part of a hyphenated word: "Kafka" in "Kafka-compatible" names another thing (12/18: such
    a term went on a resume's Key skills line as a skill the person has, from a fact about a compatible product)."""
    after, before = text[m.end():m.end() + 2], text[max(0, m.start() - 2):m.start()]
    return (len(after) == 2 and after[0] == "-" and after[1].isalnum()) or \
        (len(before) == 2 and before[1] == "-" and before[0].isalnum())


def evidence(row: dict, facts: list[dict], known: dict[str, dict]) -> tuple[list[dict], str]:
    """(the facts that back the keyword, [{id, text, where, how, words}], and which of its names they back). how:
    "confirmed" (you said so before, in your words or by a fact), "same words" or "other words"."""
    for name in _names(row):
        if hit := known.get(_key(name.get("as_written") or name["term"])) or known.get(_key(name["term"])):
            by_id = {f["id"]: f for f in facts}
            out = [{**by_id[i], "how": "confirmed", "words": ""} for i in hit.get("backed_by", []) if i in by_id]
            if hit.get("said"):
                out.insert(0, {"id": "", "text": hit["said"], "where": "In your words", "how": "confirmed",
                               "words": ""})
            return out[:EVIDENCE] or [{"id": "", "text": "Confirmed before", "where": "", "how": "confirmed",
                                       "words": ""}], hit["term"]  # as confirmed: "machine learning", not "ML"
    loose: list[tuple[dict, str]] = []
    for how in ("same words", "other words"):
        for name in _names(row):
            rxs = [name["pattern"]] if how == "same words" else \
                related().get(name.get("skill") or "", []) + related().get(name["term"].lower(), [])
            out = []
            for f in facts:
                if m := next((m for rx in rxs if (m := rx.search(f["text"]))), None):
                    if how == "same words" and _glued(f["text"], m):  # says something else: "other words" at most
                        loose.append(({**f, "text": _short(f["text"], m), "how": "other words", "words": m.group(0)},
                                      name.get("as_written") or name["term"]))
                        continue
                    out.append({**f, "text": _short(f["text"], m), "how": how, "words": m.group(0)})
                if len(out) == EVIDENCE:
                    break
            if out:
                return out, name.get("as_written") or name["term"]
    return ([f for f, _ in loose[:EVIDENCE]], loose[0][1]) if loose else ([], "")


def _ignored(data: dict, key: str, row: dict) -> bool:
    return ignored_here(data, key, row["term"], bool(row.get("skill"))) or \
        all(ignored_here(data, key, n["term"], bool(n.get("skill"))) for n in _names(row))


def sort(rows: list[dict], key: str, store: Store, profile: Path | None) -> None:
    """Sort each row: a found one is only ever ignored (sort IGNORED, else left as it is); a missing one gets sort,
    evidence and add (the name to put on the resume)."""
    facts, known, data = library(profile), confirmed(profile), memory(store)
    for row in rows:
        if _ignored(data, key, row):
            row.update(sort=IGNORED, evidence=[], add="")
            continue
        if row.get("found"):
            continue
        names = _names(row)
        found, name = evidence(row, facts, known)
        if found:
            row.update(sort=SUPPORTED, evidence=found, add=name)
        elif any(_key(n["term"]) in data["gaps"] for n in names) or _key(row["term"]) in data["gaps"]:
            row.update(sort=GAP, evidence=[], add="")
        else:
            row.update(sort=ASK, evidence=[], add=names[0].get("as_written") or names[0]["term"])


def regex_of(pattern) -> str:
    """A keyword's check pattern as text (its catalog aliases and plurals included), for a tool that counts the way
    this check does. An any-of row ("JAX / Quillon") is its patterns joined with |."""
    return "|".join(p.pattern for p in getattr(pattern, "patterns", [pattern]))


def profile_of(cfg) -> Path | None:
    return degrees.profile_file(Path(cfg.path))
