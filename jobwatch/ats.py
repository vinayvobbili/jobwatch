"""ATS check (`jobwatch ats KEY`, the second step of Prepare on a queued job, and the extension's ATS check): which of
the posting's keywords the resume for a job doesn't show, read the way an applicant tracking system's parser reads
it: from the built PDF's text, not from the version's source.

The latest result for a job's own resume is kept (see prepare.py), so the Queue card shows it again after a reload.

How it's checked:
- the keywords are what a model reads in the posting (atsai.py: once per posting text, through llm.order), the
  skills, tools, methods and domain terms a recruiter searches for, a catalog skill's aliases counting ("K8s" for
  "Kubernetes"). With no model to answer, patterns read them here instead: the skills the posting names (the catalog
  behind `jobwatch skills`) plus the tools and acronyms its requirement lines name (PostgreSQL, CI/CD, C++). One
  asked for under the requirements is a must; one under the nice-to-haves or elsewhere counts for half as much;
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

from . import atsai, atsauto, atsjudge, atsterms, boilerplate, hardreqs, newerbuild, prep, prepare, tailor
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
january february march april may june july august september october november december phd bs ms ba mba
product design research engineering sales marketing finance legal operations partners leadership recruiting people
talent group groups lab labs team teams org
here click link apply visit view read see learn more must only please note""".split())
# (above: degrees, departments one works with, and a link's or a warning's word written in capitals)
# A heading shouted in capitals ("EARN CUSTOMER TRUST"): three words or more and no list's punctuation.
_SHOUTED = re.compile(r"^[^a-z,;/()\n]*$")
# A degree and the fields it may be in ("PhD in Computer Science, Statistics, or a related field"): any one field
# answers it and the degree's level is the requirement, which hardreqs.py shows apart. None of it is a keyword.
_DEGREE_CLAUSE = re.compile(
    r"(?:\b(?:Ph\.?\s?D\b|doctorate|master'?s|bachelor'?s|undergraduate)|(?-i:(?<![A-Za-z])(?:B\.?S\.?c?|B\.?A\.|M\.?S\.?c?"
    r"|MBA|B\.?Tech|M\.?Tech|M\.?Eng)(?![A-Za-z]))|\bdegrees?\b)"
    r"[^.;\n]*?(?:\brelated\s+(?:technical\s+|quantitative\s+|scientific\s+)?(?:field|discipline|area|subject|major)s?\b"
    r"|\bequivalent\b(?:\s+(?:practical\s+|work\s+|professional\s+|industry\s+)?experience)?"
    r"|(?=[.;\n]|,?\s+(?:and|with|plus)\s|$))", re.I)
# What may stand between the names of a list ("A, B, or C"; "A or B"): any one of them answers it.
_LIST_GAP = re.compile(r"\s*,?\s*(?:(?:and/)?or\s+)?")
_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,5}\b")
# A name and its acronym in parentheses after it: "Agent Development Kit (ADK)".
_DEFINED = re.compile(r"((?:[A-Z][A-Za-z]+\s+){2,8})\(([A-Z][A-Z0-9]{1,5})\)")
_TOOLISH = re.compile(r"(?<![\w.])(?:[A-Za-z][A-Za-z0-9]*(?:\+\+|#)|\.NET|[A-Za-z][A-Za-z0-9]*\.(?:js|JS|NET))(?![\w])")
_CAMEL = re.compile(r"\b[A-Z][a-z]+[A-Z][A-Za-z0-9]*\b")
# Capitalized words in mid-sentence; neighbours are one name ("Widget Forge"), not a keyword each. Not the first part
# of a dotted name ("Node" of "Node.js": _TOOLISH has it whole).
_CAPITALIZED = re.compile(r"(?<=[a-z,;(] )[A-Z][a-z]{3,}(?: [A-Z][a-z]{2,})*\b(?!\.\w)")
# A team's or department's name ("the Billing & Platform team", "Initech Security Group") names no tool.
_TEAM = re.compile(r"\b(?!(?:The|Our|Your|This|An?) )(?:[A-Z][a-z]+(?: & | ))*[A-Z][a-z]+ "
                   r"(?:[Tt]eam|[Gg]roup|[Oo]rganization|[Dd]epartment|[Dd]ivision|[Oo]rg|[Ll]ab|[Ii]nstitute)s?\b")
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
    text = "\n".join(ln for ln in text.splitlines()
                     if not (_SHOUTED.match(ln) and len(re.findall(r"[A-Z]{2,}", ln)) >= 3))
    prose = _prose(text)

    def taken(term: str) -> bool:
        low = term.lower()
        return low in _SKIP or low in prep._STOP or low in skip or bool(_pattern(term).search(known))

    for rx, floor in ((_TOOLISH, 1), (_CAMEL, 1), (_ACRONYM, 1), (_CAPITALIZED, plain)):
        counts: dict[str, int] = {}
        for m in rx.finditer(prose if rx is _CAPITALIZED else text):
            names = [m.group(0)]
            if rx is _CAPITALIZED:  # a word that counts for nothing splits the run it is in
                names, run, split = [], [], False
                for word in [*m.group(0).split(), ""]:
                    if word and not taken(word) and word.lower() not in _LEVELS:
                        run.append(word)
                        continue
                    split = split or bool(word)
                    if run:
                        names.append(" ".join(run))
                        run = []
                if split:  # one word left of a longer name ("Computer" of "Computer Science") names nothing
                    names = [n for n in names if " " in n]
            for name in names:
                counts[name] = counts.get(name, 0) + 1
        for term, n in counts.items():
            if n >= floor and not taken(term):
                found[term] = max(found.get(term, 0), n)
    # A name spelled out before its acronym ("Agent Development Kit (ADK)") is one term: the acronym. A piece of the
    # name left over after a split ("Development Kit") would count it twice, and as a gap would hit any other kit.
    for m in _DEFINED.finditer(text):
        words, acronym = m.group(1).split(), m.group(2)
        if acronym not in found:
            continue
        for k in range(len(words), 1, -1):
            if "".join(w[0] for w in words[-k:]) == acronym:
                spelled, phrase = " ".join(words[-k:]), " ".join(words)
                for term in [t for t in found if t != acronym and (t in phrase or spelled in t)]:
                    del found[term]
                break
    return found


class _AnyOf:
    """A pattern that any one of several answers."""

    def __init__(self, patterns: list):
        self.patterns = patterns

    def search(self, text: str):
        return next((m for p in self.patterns if (m := p.search(text))), None)


def _or_lists(rows: list[dict], text: str) -> list[list[dict]]:
    """The runs of keywords in `text` that stand side by side with only commas and an "or" between them ("A, B, or
    C", "A or B", "such as A, B, or C"): each run a list of rows, in order."""
    lists = []
    for line in text.splitlines():
        spans = sorted(((m.start(), m.end(), id(r), r) for r in rows if "any" not in r
                        for m in r["pattern"].finditer(line) if m.end() > m.start()), key=lambda s: (s[0], -s[1]))
        kept, end = [], -1
        for s in spans:  # the longest name at each place; one inside another is the same mention
            if s[0] >= end:
                kept.append(s)
                end = s[1]
        if not kept:
            continue
        run, has_or = kept[:1], False
        for prev, cur in zip(kept, [*kept[1:], None], strict=True):
            gap = line[prev[1]:cur[0]] if cur else "."
            if cur and _LIST_GAP.fullmatch(gap) and cur[3] is not prev[3]:
                run.append(cur)
                has_or = has_or or bool(re.search(r"\bor\b", gap))
                continue
            if has_or and len(run) > 1:
                lists.append(list({id(s[3]): s[3] for s in run}.values()))
            run, has_or = [cur] if cur else [], False
    return lists


def _alternatives(rows: list[dict], text: str) -> list[dict]:
    """`rows` with the keywords a posting offers as alternatives ("A, B, or C"; "such as A or B") made one, "A / B /
    C", found when any of them is. One the posting also names outside such a list stays a keyword of its own."""
    lists = _or_lists(rows, text)
    listed: dict[int, int] = {}
    for names in lists:
        for r in names:
            listed[id(r)] = listed.get(id(r), 0) + 1
    for names in lists:
        group = [r for r in names if r in rows and r["count"] <= listed[id(r)]]
        if len(group) < 2:
            continue
        best = min(group, key=lambda r: ("must", "nice", "mentioned").index(r["kind"]))
        one = {"term": " / ".join(r["term"] for r in group), "kind": best["kind"],
               "count": max(r["count"] for r in group), "pattern": _AnyOf([r["pattern"] for r in group]), "any": True,
               "members": group}
        rows = [*(r for r in rows if r not in group), one]
    return rows


def _read_rows(read: list[dict], description: str) -> list[dict]:
    """The keywords a model read (atsai.terms) as rows: a one-word name or the very name of a catalog skill takes the
    skill's name and pattern, so its aliases count ("K8s" for Kubernetes); the rest are checked as written
    (atsai.pattern). A phrase a broad skill only lists ("model serving" under MLOps) stays itself: the resume naming
    the broad skill doesn't show it."""
    out, skills = [], {}
    for r in read:
        own = atsai.pattern(r["term"])
        skill = next((s for s in catalog() if s.pattern.fullmatch(r["term"])
                      and (len(r["term"].split()) == 1 or own.fullmatch(s.name))), None)
        name = skill.name if skill else r["term"]
        if same := skills.get(skill.id if skill else "") or skills.get(name.lower()):
            if r["kind"] == "must":  # two spellings of one skill ("agentic", "AI agents"): the stronger ask
                same["kind"] = "must"
            continue
        rx = skill.pattern if skill else own
        row = {"term": name, "kind": r["kind"],
               "count": max(1, len(rx.findall(description))), "pattern": rx, "as_written": r["term"]}
        if skill:
            row["skill"] = skill.id
            skills[skill.id] = row
        skills[name.lower()] = row
        out.append(row)
    return out


def keywords(title: str, company: str, description: str, read: list[dict] | None = None) -> list[dict]:
    """The posting's keywords, requirements first: [{term, kind (must | nice | mentioned), count, pattern}], at most
    MOST. `pattern` is the regex the resume is checked with (the catalog's, so aliases count). `read`: the keywords
    a model read in it (atsai.terms), which are then the keywords; without them the patterns below find them. A
    degree and its fields are left out: they are a requirement a form screens on (hardreqs.py), not words to match;
    so are the notices written to every applicant (boilerplate.py)."""
    description = _DEGREE_CLAUSE.sub(" ", boilerplate.strip(description))
    if read:
        out = _alternatives(_read_rows(read, description), description)
        rank = {"must": 0, "nice": 1, "mentioned": 2}
        out.sort(key=lambda k: rank[k["kind"]])  # stable: the model's order of importance within each kind
        return out[:MOST]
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
        out.append({"term": skill.name, "kind": kind, "count": n, "pattern": skill.pattern, "skill": skill.id,
                    "as_written": " ".join(skill.pattern.search(description).group(0).split())})
    # Tools and acronyms come from the requirement lines when the posting has any, else from all of it.
    # In the whole posting a capitalized word needs two mentions to count (one is as likely a place or a name).
    source = "\n".join(line for line, _ in asks)
    extras, rest = _products(source or description, skip)
    extras += [(term, n, _pattern(term))
               for term, n in _extra_terms(rest, covered, skip, 1 if source else 2).items()]
    for term, n, rx in extras:
        kind = "must" if rx.search(must) else "nice" if rx.search(nice) else "mentioned"
        out.append({"term": term, "kind": kind, "count": n, "pattern": rx, "as_written": term})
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


def _plans(cfg: Config, store: Store, job, missing: list[dict]) -> None:
    """Each supported keyword's proposed line (`plan`: {line, before, after}), as resume-kit would print it on the
    job's version; left out when there is no version yet or resume-kit can't say."""
    asks = [{"term": m["add"], "near": next((e["id"] for e in m["evidence"] if e["id"]), "")}
            for m in missing if m["sort"] in (atsterms.SUPPORTED, atsterms.JUDGED)]
    if not asks or not tailor.ready(cfg.resume_kit):
        return
    try:
        plans = tailor.plan_terms(cfg, store, job, asks)
    except tailor.TailorError:
        return
    for m in missing:
        if (p := plans.get(m["add"])) and not p.get("error"):
            m["plan"] = {k: p[k] for k in ("line", "before", "after", "note") if k in p}
            if p.get("limit"):  # resume-kit's reading: the line prints the keyword alone
                m["limit"] = p["limit"]


_SHOWN = (atsterms.SUPPORTED, atsterms.JUDGED)  # missing from the resume's text, but your facts show it


def _figure(r: dict | None) -> dict | None:
    """{found, total, at} of a kept check: the "x of y" it showed."""
    if not r or r.get("score") is None:
        return None
    if "total" in r:
        return {"found": r["found_n"], "total": r["total"], "at": r.get("at", "")}
    return {"found": len(r["found"]), "total": len(r["found"]) + len(r["missing"]), "at": r.get("at", "")}


class NoTailored(ValueError):
    """The job has no tailored resume of its own, and the check was not asked to read the general one."""


NO_TAILORED = "General resume, not this job's. Build the resume first."


def check(cfg: Config, store: Store, key: str, resume: Path | None = None, plans: bool = True,
          ai: bool = True, wait: bool = True, general: bool = True) -> dict:
    """The ATS check of a job's resume: {key, company, title, file, tailored, given, read_with, chars, terms_by, score
    (0-100, must-haves count double), found_n and total (x of y real keywords), covered_n (how many of the missing
    your facts show), facts_by (who judged the facts for keywords in other words, atsjudge.py; "" for no model),
    facts_pending (that judgement is still coming: wait=False asks for it on a thread and answers at once),
    found, missing (each {term, kind, count, sort, evidence, add, plan; said, near or why when a model judged it}:
    see atsterms.py and atsjudge.py), ignored, hard
    (hardreqs.py), before and first ({found, total, at}: the check before this one and the first one of this
    posting, when the resume changed since), checks}.
    `resume`: a file to check instead of the one kept with the job (given: true); plans: False leaves out the
    proposed lines (resume-kit takes seconds); ai: False reads the keywords with the patterns only (a report over
    many jobs). terms_by: who read the keywords, "" for the patterns. `general`: False for every automatic or batch
    caller (Prepare, the night run, the ready bar): with no resume of the job's own it raises NoTailored before any
    model call, never reading the general resume as if it were the job's; only a press on a check button asks for it.
    ValueError when there's no posting text, no resume or nothing can read it."""
    job, _ = store.find(key)
    posting = store.linked(job) or job
    if not posting.description.strip():
        raise ValueError(f"{job.display_company}: {job.title} has no posting text to take keywords from: add it first")
    took = None if resume else newerbuild.adopt(cfg, store, job.key)
    kept = None if resume else store.package(job.key).resume()
    if not resume and not kept and not general:
        raise NoTailored(NO_TAILORED)
    path = resume or resume_for(cfg, store, job)
    if not path:
        raise ValueError("no resume to check: tailor one for this job, or set one in Settings > Resume")
    text, how = read_file(Path(path).expanduser())
    read, by = (atsai.terms(cfg, store, job, posting) if ai else None) or (None, "")
    rows = [{**k, "found": bool(k["pattern"].search(text))}
            for k in keywords(posting.title, posting.display_company, posting.description, read)]
    profile = atsterms.profile_of(cfg)
    atsterms.sort(rows, job.key, store, profile)
    facts_by = atsjudge.apply(cfg, store, job, rows, profile, wait=wait) if ai else ""
    real =[r for r in rows if r.get("sort") != atsterms.IGNORED]
    weight = {"must": MUST_WEIGHT, "nice": 1, "mentioned": 1}
    total = sum(weight[r["kind"]] for r in real)
    got = sum(weight[r["kind"]] for r in real if r["found"])
    plain = ("term", "kind", "count")
    missing = [{**{k: r[k] for k in plain}, "pattern": atsterms.regex_of(r["pattern"]), "sort": r["sort"],
                "add": r["add"], "evidence": r["evidence"], **{k: r[k] for k in ("said", "near", "why") if r.get(k)}}
               for r in real if not r["found"]]
    known = atsterms.confirmed(profile)
    for m in missing:  # a limit you set shows even before the job has a version to plan on
        if m["add"] and (limit := known.get(atsterms._key(m["add"]), {}).get("limit")):
            m["limit"] = limit
    if plans and not resume:
        _plans(cfg, store, job, missing)
    for m in missing:  # the facts say it in its own words: nothing to judge (atsauto.py)
        m["literal"] = atsauto.literal(m)
    result = {"key": job.key, "company": job.display_company, "title": job.title, "file": Path(path).name,
              "tailored": bool(kept), "given": bool(resume), "read_with": how, "chars": len(text.strip()),
              "newer_build": bool(took),
              "terms_by": by,
              "score": round(100 * got / total) if total else None,
              "found_n": sum(r["found"] for r in real), "total": len(real),
              "covered_n": sum(m["sort"] in _SHOWN for m in missing), "facts_by": facts_by,
              "facts_pending": ai and atsjudge.running(store, job), "facts_v": atsjudge.VERSION,
              "auto_added": [] if resume else atsauto.listed(store, job.key, [r for r in real if r["found"]]),
              "found": [{**{k: r[k] for k in plain}, "pattern": atsterms.regex_of(r["pattern"])}
                        for r in real if r["found"]], "missing": missing,
              "ignored": [{k: r[k] for k in plain} for r in rows if r.get("sort") == atsterms.IGNORED],
              "hard": hardreqs.for_job(cfg, posting, store.reading_of(job.key)),
              "checks": format_checks(text, posting.title)}
    if not resume:  # a check of some other file isn't the job's: only the job's own resume is kept for the page
        last = prepare.saved_ats(cfg, store, job, raw=True)
        same_posting = bool(last) and last.get("posting") == prepare.posting_digest(posting)
        changed = same_posting and last.get("resume") != prepare.file_digest(Path(path))
        result["before"] = _figure(last) if changed else (last or {}).get("before") if same_posting else None
        result["first"] = ((last.get("first") or _figure(last)) if same_posting else None) or _figure(result)
        try:
            prepare.save_ats(store, job, posting, result, Path(path))
        except OSError:
            pass  # the check still answers; the page just won't show it again after a reload
    return result


def tailor_and_check(cfg: Config, store: Store, key: str) -> dict:
    """Tailor the job's resume (tailor.tailor) and end with its keyword pass: what tailor returns, with `keywords`
    (what check returns, or {error} when it can't be checked)."""
    r = tailor.tailor(cfg, store, key)
    try:
        r["keywords"] = check(cfg, store, key)
    except ValueError as e:
        r["keywords"] = {"error": str(e)}
    return r


ACTIONS = ("add", "confirm", "remove", "ignore", "gap", "undo")
HOW = ("Application systems screen people out on the form's questions (the hard requirements); keywords decide where "
       "a recruiter's search ranks you. There is no keyword score to pass.")


def act(cfg: Config, store: Store, key: str, action: str, term: str, said: str = "", wait: bool = True) -> dict:
    """Do what the person chose for a missing keyword (`term`: as the check names it, or the name it adds), then check
    again (what check returns, with `did`; `wait` as check's):

    add      the check found it supported by your facts (by their words, or as a model judged them): confirm it from
             the facts it showed and put it on the version's Key skills line, rebuilding the resume (tailor.add_term);
             one a model judged is confirmed with the line it proposed from the fact (`said`), else the fact's words;
    confirm  nothing in your files shows it and you say it is true: `said` is your own words for where and how, kept
             as the fact that backs it, then as add;
    remove   take it off the version again (it stays confirmed);
    ignore   no real requirement of this posting; gap: not true of you (atsterms.remember); undo: forget either."""
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}: one of {', '.join(ACTIONS)}")
    term = " ".join(term.split())
    if not term:
        raise ValueError("name the keyword")
    job, _ = store.find(key)
    did: dict = {"action": action, "term": term}
    if action == "add":
        now = check(cfg, store, job.key, plans=False, wait=wait)
        row = next((m for m in now["missing"] if term.lower() in (m["term"].lower(), m["add"].lower())), None)
        if not row and term.lower() in {f["term"].lower() for f in now.get("found", [])}:  # nothing to add: say so
            return {**check(cfg, store, job.key, wait=wait), "did": {**did, "already": True}}
        if not row or row["sort"] not in _SHOWN:
            raise ValueError(f"{term} isn't one your facts show: if it is true of you, confirm it in your own words")
        ids = tuple(dict.fromkeys(e["id"] for e in row["evidence"] if e["id"] and e["how"] != "confirmed"))
        # one a model judged: your click confirms it with the line drawn from the fact, else the fact's own words
        said = (row.get("said") or row["evidence"][0]["text"]) if row["sort"] == atsterms.JUDGED else ""
        did.update(term=row["add"], line=tailor.add_term(cfg, store, job.key, row["add"], near=ids[0] if ids else "",
                                                          said=said, backed_by=ids)["line"])
        atsauto.allow(store, job.key, row["add"])
    elif action == "confirm":
        if len(said.split()) < 3:
            raise ValueError(f"say where and how {term} is true of you, in a few words of your own: only your words "
                             "can add it")
        did["line"] = tailor.add_term(cfg, store, job.key, term, said=said)["line"]
    elif action == "remove":
        tailor.remove_term(cfg, store, job.key, term)
        did["undone"] = atsauto.undo(store, job.key, term)  # one added by itself stays off
    elif action in ("ignore", "gap"):
        atsterms.remember(store, job.key, term, atsterms.IGNORED if action == "ignore" else atsterms.GAP)
    else:
        did["forgot"] = atsterms.forget(store, job.key, term)
    return {**check(cfg, store, job.key, wait=wait), "did": did}


def act_all(cfg: Config, store: Store, key: str, action: str, terms: list[str], said: str = "",
            wait: bool = True) -> dict:
    """`act` for each of `terms` (a repeated --add and the like): the last check, with `done`, each one's `did`, and
    `already`, the adds the resume shows already (said, and the rest go on). Adds are all checked first, so one your
    facts don't show changes nothing."""
    terms = list(dict.fromkeys(" ".join(t.split()) for t in terms))
    already: list[str] = []
    if len(terms) > 1:
        if action == "confirm":
            raise ValueError("one --confirm at a time: each keyword needs its own --said")
        if not all(terms):
            raise ValueError("name the keyword")
        if action == "add":
            now = check(cfg, store, key, plans=False, wait=wait)
            shown = {n.lower(): m["add"] for m in now["missing"] if m["sort"] in _SHOWN
                     for n in (m["term"], m["add"])}
            found = {f["term"].lower() for f in now.get("found", [])}
            already = [t for t in terms if t.lower() not in shown and t.lower() in found]
            if unshown := [t for t in terms if t.lower() not in shown and t not in already]:
                raise ValueError(f"nothing was added: your facts don't show {', '.join(unshown)}. What is true of "
                                 "you, confirm in your own words")
            terms = list(dict.fromkeys(shown[t.lower()] for t in terms if t not in already))
    done: list[dict] = []
    r: dict | None = None
    for term in terms:
        try:
            r = act(cfg, store, key, action, term, said, wait=wait)
        except (ValueError, tailor.TailorError) as e:
            if not done:
                raise
            raise type(e)(f"{e} (already done: {', '.join(d['term'] for d in done)})") from None
        if r["did"].get("already"):  # an earlier add put it on
            already.append(r["did"]["term"])
        else:
            done.append(r["did"])
    return {**(r or check(cfg, store, key, wait=wait)), "done": done, "already": already}


def _plan_lines(m: dict) -> list[str]:
    """What adding the keyword would print, and what that line would not say."""
    p = m.get("plan") or {}
    return [*([f"      would print: {p['after']}"] if p else []),
            *([f"      note: {p['note']}"] if p.get("note") else []),
            *([f"      limit: {m['limit']} (the line prints the keyword alone, so it is never added by itself)"]
              if m.get("limit") else [])]


def render(r: dict) -> str:
    """The check as the text `jobwatch ats` prints: x of y real keywords (and where it started), the hard requirements
    a form screens on, then each missing keyword by what to do about it."""
    which = ("the file you named" if r.get("given") else "tailored for this job" if r["tailored"]
             else "your general resume, not tailored for this job")
    out = [f"{r['company']}: {r['title']}", f"Resume: {r['file']} ({which}; read with {r['read_with']}, "
           f"{r['chars']:,} characters)"]
    if r.get("newer_build"):
        out.append("This is your newer `resume build` of it, now kept with the job in place of the older copy.")
    if "terms_by" in r:
        out.append(f"Keywords read by {r['terms_by']}" if r["terms_by"]
                   else "Keywords read by patterns (no AI answered)")
    total = r.get("total", len(r["found"]) + len(r["missing"]))
    if r["score"] is None:
        out.append("The posting names no keywords to check.")
    else:
        line = f"Keywords: {r.get('found_n', len(r['found']))} of {total} real keywords in the resume's text"
        if (b := r.get("before")) and b.get("total"):
            line += f" (before: {b['found']} of {b['total']})"
        elif (f := r.get("first")) and (f["found"], f["total"]) != (r.get("found_n"), total):
            line += f" (first check: {f['found']} of {f['total']})"
        out.append(line)
        if (shown := r.get("covered_n")) and r["missing"]:
            out.append(f"Your facts already show {shown} of the {len(r['missing'])} missing: the count is the "
                       "resume's text, not what you can do")
    mark ={"meets": "ok   ", "short": "NO   ", "check": "check"}
    if r.get("hard"):
        out += ["", "Hard requirements a form can screen on (answer these truthfully on the form):"]
        out += [f"  {mark[h['status']]} {h['what']}: asks {h['asks']}; you: {h['you']}" for h in r["hard"]]
    label = {"must": "asked for", "nice": "nice to have", "mentioned": "mentioned"}
    sorts = {s: [m for m in r["missing"] if m.get("sort", atsterms.ASK) == s] for s in atsterms.SORTS}
    if r.get("auto_added"):
        out += ["", f"Added, you confirmed these before ({len(r['auto_added'])}; take one off: "
                    "`jobwatch ats KEY --remove TERM`):"]
        for a in r["auto_added"]:
            out.append(f"  {a['term']}")
            out += [f"      {e['how']}: {e['where'] + ': ' if e['where'] else ''}{e['text']}" for e in a["evidence"]]
    if sorts[atsterms.SUPPORTED]:
        out += ["", "Missing, but your facts show it (add it: `jobwatch ats KEY --add TERM`):"]
        for m in sorts[atsterms.SUPPORTED]:
            out.append(f"  {m['term']}  ({label[m['kind']]}): adds {m['add']!r}")
            out += [f"      {e['how']}: {e['where'] + ': ' if e['where'] else ''}{e['text']}" for e in m["evidence"]]
            out += _plan_lines(m)
    if sorts[atsterms.JUDGED]:
        out += ["", f"Missing, but your facts show it in other words (as {r.get('facts_by') or 'a model'} read them; "
                "add it with that fact as your confirmation: `--add TERM`; `--gap TERM` if it isn't true of you):"]
        for m in sorts[atsterms.JUDGED]:
            implied = any(e["how"] == "implied" for e in m["evidence"])
            out.append(f"  {m['term']}  ({label[m['kind']]}{', implied' if implied else ''}): adds {m['add']!r}")
            out += [f"      {e['where'] + ': ' if e['where'] else ''}\"{e['text']}\"" for e in m["evidence"]]
            if m.get("said") and m["said"] != m["evidence"][0]["text"]:
                out.append(f"      confirmed as: {m['said']}")
            out += _plan_lines(m)
    if r.get("facts_pending"):
        out += ["", "Still checking your facts for the keywords below in other words: run the check again shortly."]
    if sorts[atsterms.ASK]:
        none = (f"no fact shows it, in its words or others (as {r['facts_by']} read them)" if r.get("facts_by")
                else "no fact uses its words (no model checked for other wording)")
        out += ["", f"Missing, and {none}. Is it true of you? (`--confirm TERM --said "
                "\"where and how, in your words\"`; `--gap TERM` if not; `--ignore TERM` if it's no real requirement):"]
        for m in sorts[atsterms.ASK]:
            out.append(f"  {m['term']}  ({label[m['kind']]}, {m['count']}x in the posting)")
            if near := m.get("near"):
                out.append(f"      closest fact: {near['where'] + ': ' if near['where'] else ''}\"{near['text']}\"")
    if sorts[atsterms.ABSENT]:
        out += ["", "Not in your facts (a product or credential none of them names; `--confirm TERM --said ...` if it "
                "is true of you anyway, `--gap TERM` to put it away):"]
        out += [f"  {m['term']}  ({label[m['kind']]}){': ' + m['why'] if m.get('why') else ''}"
                for m in sorts[atsterms.ABSENT]]
    if sorts[atsterms.GAP]:
        gaps = ", ".join(m["term"] for m in sorts[atsterms.GAP])
        out += ["", f"Real gaps (you said they aren't true of you): {gaps}"]
    if r.get("ignored"):
        out += ["", "Ignored, not counted: " + ", ".join(m["term"] for m in r["ignored"])]
    if r["found"]:
        out += ["", "Found: " + ", ".join(f["term"] for f in r["found"])]
    if r["checks"]:
        out += ["", "How a parser reads it:"] + [f"  - {c}" for c in r["checks"]]
    elif r["score"] is not None:
        out += ["", "How a parser reads it: nothing to fix."]
    out += ["", HOW, "Add a keyword only where it's true of you."]
    return "\n".join(out)
