"""ATS check (`jobwatch ats KEY`, the second step of Prepare on a queued job, and the extension's ATS check): which of
the posting's keywords the resume for a job doesn't show, read the way an applicant tracking system's parser reads
it: from the built PDF's text, not from the version's source.

The latest result for a job's own resume is kept (see prepare.py), so the Queue card shows it again after a reload.

Everything is checked here, on this computer, with no model:
- the keywords are the skills the posting names (the catalog behind `jobwatch skills`, so "K8s" and "Kubernetes"
  are one) plus the tools and acronyms its requirement lines name (PostgreSQL, CI/CD, C++). One asked for under
  the requirements is a must; one under the nice-to-haves or elsewhere in the posting counts for half as much;
- the resume is the file kept with the job (the tailored PDF), else the watchlist's. A PDF is read with pdftotext
  (poppler) when it's installed, else with shortlist-ai, as `jobwatch ask` reads it;
- the format checks are what makes a parser drop a field: no text at all (a scanned page), no email or phone, no
  Experience, Education or Skills heading, symbols that came out as boxes, the posting's title words missing.

A missing keyword is a prompt to look, not an order: add it only where it's true of you.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from . import prep, prepare
from .autofill import resume_for
from .config import Config
from .learn import catalog
from .resume import resume_text
from .store import Store

MOST = 30            # keywords checked per posting
MUST_WEIGHT = 2      # a requirement counts for twice a nice-to-have
MIN_TEXT = 300       # characters of text below which a PDF has probably no text layer (a scan or an image)
READ_TIMEOUT = 30
NO_READER = ("Can't read the PDF's text: install poppler (`brew install poppler`, which has pdftotext) or "
             "`pip install 'jobwatch[score]'`.")

# Words that look like tools (capitalized, an acronym) but aren't.
_SKIP = set("""us usa uk eu eeo eoe hr it ok pto and the for our you we are not all new job full time part pm am ceo
cto cfo vp ii iii iv inc llc ltd co etc faq url usd rn monday tuesday wednesday thursday friday saturday sunday
january february march april may june july august september october november december""".split())
_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,5}\b")
_TOOLISH = re.compile(r"(?<![\w.])(?:[A-Za-z][A-Za-z0-9]*(?:\+\+|#)|\.NET|[A-Za-z][A-Za-z0-9]*\.(?:js|JS|NET))(?![\w])")
_CAMEL = re.compile(r"\b[A-Z][a-z]+[A-Z][A-Za-z0-9]*\b")
# Capitalized words in mid-sentence; neighbours are one name ("Widget Forge"), not a keyword each.
_CAPITALIZED = re.compile(r"(?<=[a-z,;(] )[A-Z][a-z]{3,}(?: [A-Z][a-z]{2,})*\b")
# A team's or department's name ("the Billing & Platform team", "Initech Security Group") names no tool.
_TEAM = re.compile(r"\b(?!(?:The|Our|Your|This|An?) )(?:[A-Z][a-z]+(?: & | ))*[A-Z][a-z]+ "
                   r"(?:[Tt]eam|[Gg]roup|[Oo]rganization|[Dd]epartment|[Dd]ivision|[Oo]rg)s?\b")
# "tools such as A, B, or C": any one of them answers it.
_EXAMPLES = re.compile(r"(?:\bsuch as|\blike|\be\.g\.,?|\bfor example,?)\s+([^.;:()\n]*?,?\s+or\s+[^,.;:()\n]+)", re.I)
_ALTERNATIVE = re.compile(r"\s*,\s*(?:or\s+)?|\s+or\s+")
# A cloud product is one name, with or without its vendor ("Amazon Bedrock", "Vertex AI", "Azure OpenAI").
_VENDOR = r"(?:Amazon|AWS|Google Cloud|Google|Microsoft|Azure)"
_PRODUCT_NAMES = r"(?:Vertex(?: AI)?|Bedrock|SageMaker|Lambda|Redshift|Kinesis|AI (?:Foundry|Studio))"
_PRODUCT = re.compile(rf"(?<![\w-])(?:(?P<vendor>{_VENDOR})\s+(?P<after>{_PRODUCT_NAMES}|[A-Z][a-z]+[A-Z][A-Za-z0-9]*)"
                      rf"|(?P<bare>{_PRODUCT_NAMES}))(?![\w+#])")
# Title Case that is a heading, a bullet's lead-in or a job title: its plain capitalized words aren't tools.
_MINOR = {"and", "or", "of", "the", "to", "for", "in", "a", "an", "on", "at"}
_LEAD_IN = re.compile(r"^([^:\n–—]{3,80}?)(?::|\s[–—]\s)")
_TITLE_NOUNS = r"(?:Engineer|Architect|Scientist|Manager|Director|Developer|Analyst|Consultant|Specialist|Fellow)s?"
_JOB_TITLE = re.compile(r"\b(?:Applied|Distinguished|Principal|Senior|Staff|Associate|Junior)(?: [A-Z][A-Za-z]*)+"
                        rf"|\b(?:[A-Z][A-Za-z]*[ /-]){{1,5}}{_TITLE_NOUNS}\b")
_LEVELS = set("""applied distinguished principal senior staff associate junior engineer architect scientist manager
director developer analyst consultant specialist fellow amazon google microsoft""".split())
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?\d{1,2}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
_HEADINGS = (
    ("Experience", re.compile(r"^\W*(?:work |professional )?(?:experience|employment|work history)\W*$", re.I | re.M)),
    ("Education", re.compile(r"^\W*education\W*$", re.I | re.M)),
    ("Skills", re.compile(r"^\W*(?:technical |core )?(?:skills|expertise|competencies)\b.*$", re.I | re.M)))
_ODD = re.compile("[�-]")
_TITLE_NOISE = set("""senior sr staff principal lead junior jr associate ii iii iv i of the and for a an to in remote
hybrid us usa contract""".split())


def read_file(path: Path) -> tuple[str, str]:
    """(the file's text, how it was read) as a parser would get it: pdftotext for a PDF when installed, else
    shortlist-ai, as the chat reads a resume. ValueError when nothing here can read it."""
    if path.suffix.lower() == ".pdf":
        if exe := shutil.which("pdftotext"):
            try:
                done = subprocess.run([exe, "-enc", "UTF-8", str(path), "-"], capture_output=True, text=True,
                                      timeout=READ_TIMEOUT)
            except (OSError, subprocess.SubprocessError):
                done = None
            if done and done.returncode == 0:
                return done.stdout, "pdftotext"
        if text := resume_text(path):
            return text, "shortlist-ai"
        raise ValueError(NO_READER)
    return resume_text(path), "text"


def _pattern(term: str) -> re.Pattern:
    """The term as a whole word, so "Go" doesn't match "Google" and "C" doesn't match "CI"."""
    return re.compile(rf"(?<![\w+#.]){re.escape(term)}(?![\w+#])", re.I)


def _title_case(phrase: str) -> bool:
    """Two to eight words, each capitalized but for the little ones: how a heading or a lead-in is written."""
    words = re.findall(r"[A-Za-z][\w'’.+#-]*", phrase)
    return 2 <= len(words) <= 8 and all(w[0].isupper() or w in _MINOR for w in words)


def _prose(text: str) -> str:
    """The text without its Title Case headings, lead-ins ("Drive Business Impact: ..."), job titles and team names."""
    out = []
    for raw in text.splitlines():
        line = prep._BULLET.sub("", raw).strip()
        if not re.search(r"[.,;]$", line) and _title_case(line):
            continue
        if (m := _LEAD_IN.match(line)) and _title_case(m.group(1)):
            line = line[m.end():]
        out.append(_TEAM.sub(" . ", _JOB_TITLE.sub(" . ", line)))
    return "\n".join(out)


def _products(text: str, skip: set[str]) -> tuple[list[tuple[str, int, re.Pattern]], str]:
    """([(name, mentions, pattern)] for the cloud products in `text`, the text without them). The name carries the
    vendor when the posting ever gives it; the pattern finds the product with any vendor or none."""
    seen: dict[str, list] = {}  # product -> [name, mentions]
    for m in _PRODUCT.finditer(text):
        product = m.group("after") or m.group("bare")
        product = "Vertex AI" if product == "Vertex" else product
        if product.lower() in skip:
            continue
        row = seen.setdefault(product, [product, 0])
        row[1] += 1
        if m.group("vendor") and row[0] == product:
            row[0] = f"{m.group('vendor')} {product}"
    found = []
    for product, (name, n) in seen.items():
        body = r"Vertex(?:\s+AI)?" if product == "Vertex AI" else re.escape(product)
        found.append((name, n, re.compile(rf"(?<![\w+#.])(?:{_VENDOR}\s+)?{body}(?![\w+#])", re.I)))
    return found, _PRODUCT.sub(" . ", text)


def _extra_terms(text: str, known: str, skip: set[str], plain: int) -> dict[str, int]:
    """{term: mentions} for the tools and acronyms in `text` that the skills catalog doesn't already cover. A
    capitalized word in mid-sentence (Python, Rust) counts after `plain` mentions, and never from a heading, a
    lead-in or a job title."""
    found: dict[str, int] = {}
    prose = _prose(text)

    def taken(term: str) -> bool:
        low = term.lower()
        return low in _SKIP or low in prep._STOP or low in skip or bool(_pattern(term).search(known))

    for rx, floor in ((_TOOLISH, 1), (_CAMEL, 1), (_ACRONYM, 1), (_CAPITALIZED, plain)):
        counts: dict[str, int] = {}
        for m in rx.finditer(prose if rx is _CAPITALIZED else text):
            names = [m.group(0)]
            if rx is _CAPITALIZED:  # a word that counts for nothing splits the run it is in
                names, run = [], []
                for word in [*m.group(0).split(), ""]:
                    if word and not taken(word) and word.lower() not in _LEVELS:
                        run.append(word)
                    elif run:
                        names.append(" ".join(run))
                        run = []
            for name in names:
                counts[name] = counts.get(name, 0) + 1
        for term, n in counts.items():
            if n >= floor and not taken(term):
                found[term] = max(found.get(term, 0), n)
    return found


class _AnyOf:
    """A pattern that any one of several answers."""

    def __init__(self, patterns: list):
        self.patterns = patterns

    def search(self, text: str):
        return next((m for p in self.patterns if (m := p.search(text))), None)


def _alternatives(rows: list[dict], text: str) -> list[dict]:
    """`rows` with the keywords a posting offers as examples to choose from ("such as A, B, or C") made one, "A / B /
    C", found when any of them is. One the posting also names outside such a list stays a keyword of its own."""
    lists = [[a for a in _ALTERNATIVE.split(m.group(1).strip()) if a] for m in _EXAMPLES.finditer(text)]
    listed = [a for names in lists for a in names]
    for names in lists:
        group = []
        for i, name in enumerate(names):
            last = i == len(names) - 1  # the sentence may run on after the last one ("or Fenwick for delivery")
            row = next((r for r in rows if "any" not in r and (m := r["pattern"].match(name))
                        and (last or m.end() == len(name))), None)
            if row and row not in group and row["count"] <= sum(bool(row["pattern"].search(a)) for a in listed):
                group.append(row)
        if len(group) < 2:
            continue
        best = min(group, key=lambda r: ("must", "nice", "mentioned").index(r["kind"]))
        one = {"term": " / ".join(r["term"] for r in group), "kind": best["kind"],
               "count": max(r["count"] for r in group), "pattern": _AnyOf([r["pattern"] for r in group]), "any": True}
        rows = [*(r for r in rows if r not in group), one]
    return rows


def keywords(title: str, company: str, description: str) -> list[dict]:
    """The posting's keywords, requirements first: [{term, kind (must | nice | mentioned), count, pattern}], at most
    MOST. `pattern` is the regex the resume is checked with (the catalog's, so aliases count)."""
    asks = prep.asks(description, most=80)
    must = "\n".join(line for line, kind in asks if kind in ("need", "do"))
    nice = "\n".join(line for line, kind in asks if kind == "nice")
    skip = {w.lower() for w in re.findall(r"\w+", f"{title} {company}")}
    out, covered = [], ""
    for skill in catalog():
        if not (n := len(skill.pattern.findall(description))):
            continue
        covered += " " + " ".join(m.group(0) for m in skill.pattern.finditer(description))
        kind = "must" if skill.found_in(must) else "nice" if skill.found_in(nice) else "mentioned"
        out.append({"term": skill.name, "kind": kind, "count": n, "pattern": skill.pattern})
    # Tools and acronyms come from the requirement lines when the posting has any, else from all of it.
    # In the whole posting a capitalized word needs two mentions to count (one is as likely a place or a name).
    source = "\n".join(line for line, _ in asks)
    extras, rest = _products(source or description, skip)
    extras += [(term, n, _pattern(term))
               for term, n in _extra_terms(rest, covered, skip, 1 if source else 2).items()]
    for term, n, rx in extras:
        kind = "must" if rx.search(must) else "nice" if rx.search(nice) else "mentioned"
        out.append({"term": term, "kind": kind, "count": n, "pattern": rx})
    out = _alternatives(out, source or description)
    rank = {"must": 0, "nice": 1, "mentioned": 2}
    out.sort(key=lambda k: (rank[k["kind"]], -k["count"], k["term"].lower()))
    return out[:MOST]


def format_checks(text: str, title: str) -> list[str]:
    """What in the extracted text would make a parser drop or misread something, each as a sentence to act on."""
    if len(text.strip()) < MIN_TEXT:
        return ["The file has almost no readable text: a scanned or image-only PDF is invisible to a parser. "
                "Export it again from the document, not from a picture."]
    out = []
    if not _EMAIL.search(text):
        out.append("No email address in the text: parsers read contact details from the text, not from an icon.")
    if not _PHONE.search(text):
        out.append("No phone number in the text.")
    if gone := [name for name, rx in _HEADINGS if not rx.search(text)]:
        out.append(f"No {' or '.join(gone)} heading found on a line of its own: parsers split a resume by its "
                   "standard headings.")
    if _ODD.search(text):
        out.append("Some symbols came out as boxes or private-use characters (often bullets or icons): use plain "
                   "bullets and fonts that embed their letters.")
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z+#.]*", title) if w.lower() not in _TITLE_NOISE]
    if words and not any(_pattern(w).search(text) for w in words):
        out.append(f"None of the title's words ({', '.join(words)}) appear: recruiters search by title, and "
                   "an ATS ranks by it.")
    return out


def check(cfg: Config, store: Store, key: str, resume: Path | None = None) -> dict:
    """The ATS check of a job's resume: {key, company, title, file, tailored, read_with, chars, score (0-100, must-haves
    count double), found, missing (each {term, kind, count}), checks}. `resume`: a file to check instead of the one
    kept with the job. ValueError when there's no posting text, no resume or nothing can read it."""
    job, _ = store.find(key)
    posting = store.linked(job) or job
    if not posting.description.strip():
        raise ValueError(f"{job.display_company}: {job.title} has no posting text to take keywords from: add it first")
    kept = None if resume else store.package(job.key).resume()
    path = resume or resume_for(cfg, store, job)
    if not path:
        raise ValueError("no resume to check: tailor one for this job, or set one in Settings > Resume")
    text, how = read_file(Path(path).expanduser())
    kws = keywords(posting.title, posting.display_company, posting.description)
    rows = [{"term": k["term"], "kind": k["kind"], "count": k["count"], "found": bool(k["pattern"].search(text))}
            for k in kws]
    weight = {"must": MUST_WEIGHT, "nice": 1, "mentioned": 1}
    total = sum(weight[r["kind"]] for r in rows)
    got = sum(weight[r["kind"]] for r in rows if r["found"])
    result = {"key": job.key, "company": job.display_company, "title": job.title, "file": Path(path).name,
              "tailored": bool(kept), "read_with": how, "chars": len(text.strip()),
              "score": round(100 * got / total) if total else None,
              "found": [{k: r[k] for k in ("term", "kind", "count")} for r in rows if r["found"]],
              "missing": [{k: r[k] for k in ("term", "kind", "count")} for r in rows if not r["found"]],
              "checks": format_checks(text, posting.title)}
    if not resume:  # a check of some other file isn't the job's: only the job's own resume is kept for the page
        try:
            prepare.save_ats(store, job, posting, result, Path(path))
        except OSError:
            pass  # the check still answers; the page just won't show it again after a reload
    return result


def render(r: dict) -> str:
    """The check as the text `jobwatch ats` prints."""
    which = "tailored for this job" if r["tailored"] else "your general resume, not tailored for this job"
    out = [f"{r['company']}: {r['title']}", f"Resume: {r['file']} ({which}; read with {r['read_with']}, "
           f"{r['chars']:,} characters)"]
    if r["score"] is None:
        out.append("The posting names no keywords to check.")
    else:
        total = len(r["found"]) + len(r["missing"])
        out.append(f"Keywords: {len(r['found'])} of {total} found ({r['score']}%, must-haves count double)")
    label = {"must": "asked for", "nice": "nice to have", "mentioned": "mentioned"}
    if r["missing"]:
        out += ["", "Missing from the resume's text:"]
        out += [f"  {m['term']}  ({label[m['kind']]}, {m['count']}x in the posting)" for m in r["missing"]]
    if r["found"]:
        out += ["", "Found: " + ", ".join(f["term"] for f in r["found"])]
    if r["checks"]:
        out += ["", "How a parser reads it:"] + [f"  - {c}" for c in r["checks"]]
    elif r["score"] is not None:
        out += ["", "How a parser reads it: nothing to fix."]
    out += ["", "Add a keyword only where it's true of you; a missing one is a prompt to look, not an order."]
    return "\n".join(out)
