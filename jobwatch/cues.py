"""A cue sheet for an interview (`jobwatch prep KEY --cues`): one large-print page to keep beside a notebook and pen.

Each line is a likely question, ONE bold cue word (what to write down the moment they ask, so you know where you
are) and a short label for the story of yours to tell. No story text, no numbers, no scripts: the stories stay in
your head and in your story file. The lines are grouped under bold capital headings (Tell me about a time,
Technical questions, Why us, The basics), in the order the stage leans to.

Everything is worked out by rules, on this computer, with no model, so nothing of yours goes anywhere:
- the questions are the prep sheet's: the ranked ones (`--ranked`, local model, saved per posting) when there are
  any, else the drafted or role questions, else the generic screen or interview ones;
- the cue word is the question's topic: a behavioral question's from a short list of themes (disagreement,
  failure, ambiguity...), a technical one's the noun the question and the posting's line it probes lean on most
  (Kubernetes, pipeline...), and the "basics" (pay, location, authorization, timeline) have a word each;
- the story is the one in your story file (stories.py) that names the question's topic in its skills or shares
  words with it (storyfit.best), shown by its title cut short; a line with no story shows only the question and
  its cue word. A story cited by a drafted answer is used as it is. Tag a story's skills with a theme
  (conflict, mentoring, ambiguity) to have it answer that kind of question.

The sheet is HTML with Letter-size @page rules, and a PDF too when Chrome, Chromium or Edge is found. The type
starts at 18 pt and steps down (one column, then two, floor 12 pt) to the largest that prints on exactly one page,
checked by printing it; no line is ever dropped. When even the floor needs a second page, nothing is split: the
command says so and exits non-zero. With no browser the fit is only estimated, and the command says that.
"""

from __future__ import annotations

import html as _html
import math
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import questions as ranking
from . import storyfit
from .prep import Sheet, _screen
from .stories import Story

# (type size in pt, columns), tried in order: the first that prints on one page wins. The floor is 12 pt.
STEPS = ((18, 1), (17, 1), (16, 1), (15, 1), (14, 1), (16, 2), (15, 2), (14, 2), (13, 2), (12, 2))
FLOOR = STEPS[-1][0]
SPLIT_OVER = 6          # a group with more lines than this may run from one column into the next
LABEL_WORDS, LABEL_CHARS = 4, 30
HEADINGS = {"behavioral": "Tell me about a time", "technical": "Technical questions", "why_us": "Why us",
            "basics": "The basics"}
# Heading colours, dark enough to print well in black and white; the capital heading text is the signal.
COLORS = {"behavioral": "#0f5f5a", "technical": "#33308f", "why_us": "#8c1d5a", "basics": "#7a3b06"}

# Themes of a behavioral question, first match wins: (words in the question, cue word).
THEMES = (
    (r"disagree|push(?:ed)? back|pushback|differ(?:ent|ence) (?:opinion|view)", "Disagreement"),
    (r"conflict|difficult (?:person|coworker|colleague|stakeholder|teammate|boss)|clash", "Conflict"),
    (r"fail|mistake|went wrong|fell short|missed", "Failure"),
    (r"proud|best work|accomplish|achievement|greatest", "Proud"),
    (r"ambigu|unclear|without clear|no clear|vague|undefined", "Ambiguity"),
    (r"deadline|under pressure|pressure|stress|tight (?:time|schedule)", "Pressure"),
    (r"priorit|competing|juggl|too many", "Priorities"),
    (r"mentor|coach|grow (?:a|an|the|your) (?:engineer|junior|report|teammate)|develop(?:ing)? (?:others|people)",
     "Mentoring"),
    (r"influenc|persuad|convinc|buy-in|win over|align", "Influence"),
    (r"feedback|criticism", "Feedback"),
    (r"trade-?off|compromise|cut corners", "Tradeoff"),
    (r"\blead\b|\bled\b|leading|leadership", "Leading"),
    (r"decision|decide", "Decision"),
    (r"learn|pick up|new (?:skill|tool|language|domain)|steep", "Learning"),
    (r"collaborat|cross-functional|partner|stakeholder", "Partnering"),
    (r"improv|optimi[sz]|speed up|reduce|streamline|automat", "Improvement"),
    (r"own(?:ed|ership)?\b|initiative|took on|stepped up", "Ownership"),
    (r"background|yourself|walk me through your (?:career|resume|experience)|career", "Background"),
    (r"90 days|first (?:30|60|90)|ramp|first weeks?|first months?", "Plan"),
)
WHY_THEMES = (
    (r"\bnow\b|leaving|looking to leave|why are you looking|why.*(?:move|change)", "Timing"),
    (r"know about|heard about|familiar with (?:us|our|the company)|research", "Research"),
    (r"\b(?:role|position|job)\b(?!.*\b(?:compan|us\b|here))", "Role"),
)
BASICS = (
    (r"\bpay\b|salary|compensation|\bcomp\b|expectations?", "Pay"),
    (r"locat|relocat|travel|remote|on-?site|commute|hybrid", "Location"),
    (r"authori[sz]|sponsor|visa|work permit", "Authorization"),
    (r"timeline|elsewhere|notice|start date|other offers|other interviews|how soon", "Timeline"),
)
_WHY_US = re.compile(r"^\W*why (?:this|us|our|are you|do you want|would you|us\b)|why (?:this|our|us)\b.*"
                     r"(?:compan|role|team|join)|what (?:do you know|draws you|attracts you)|"
                     r"why (?:do you want|would you like) to (?:work|join)", re.I)
_BEHAVIORAL = re.compile(r"\b(?:tell me about|describe|give me an example|share an example|a time|time when|"
                         r"example of when|proudest|walk me through your (?:career|resume|background|experience)|"
                         r"first (?:30|60|90) days|your background|about yourself)\b|"
                         r"^\W*(?:a|an) (?:time|situation)", re.I)

# Words that are never the topic of a technical question.
_SKIP = set("""a an and are as at be been being by can could do does did for from has have how i if in into is it its
me my of on or our so than that the their them then there these they this those to us was we were what when where
which who whom whose why will with would you your yours about walk tell describe explain talk give show share take
took make made think thought handle handled approach approached design designed build built use used using work
worked working way ways thing things time times first next last most least some any all each both other another
example examples case cases situation role team teams company project projects experience experiences challenge
challenges problem problems part parts step steps process kind sort lot lots part good best better big large small
new old long short high low major minor key main core common typical usual real hard difficult complex simple
start started finish finished try tried decide decided go going went get got set run ran running see seen
need needs needed want wanted know knew like likely might may must should shall please reach reached""".split())
_KNOWN_SHORT = {"ai", "ml", "go", "c#", "ci", "cd", "qa", "ui", "ux", "db", "os", "ip"}
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9+#]*(?:[-.][A-Za-z0-9+#]+)*")
_LABEL_FILLER = {"a", "an", "the", "how", "my", "our", "i", "when"}
_LABEL_TAIL = {"a", "an", "the", "and", "or", "of", "to", "for", "in", "on", "onto", "into", "at", "with", "from", "by",
               "over", "across", "than"}
_LABEL_CUT = re.compile(r"\s+(?:at|for|in|with|during|across)\s+[A-Z]|\s*[:;,(]\s*")


@dataclass
class Cue:
    question: str
    cue: str            # one word, upper case
    story: str = ""     # the short label of the story to tell, "" for none


@dataclass
class Group:
    kind: str
    heading: str
    cues: list[Cue] = field(default_factory=list)


def _themed(table: tuple, text: str) -> str:
    return next((cue for pattern, cue in table if re.search(pattern, text, re.I)), "")


def classify(question: str) -> str:
    """behavioral, technical, why_us or basics, for a question that arrives without a kind (a generic one)."""
    if _themed(BASICS, question) and re.search(r"\b(?:your|you|are you|will you|what'?s)\b", question, re.I) \
            and not re.search(r"\b(?:system|design|pipeline|service)\b", question, re.I):
        return "basics"
    if _WHY_US.search(question):
        return "why_us"
    if _BEHAVIORAL.search(question):
        return "behavioral"
    return "technical"


def _stem(word: str) -> str:
    return storyfit.stem(word.lower())


def topic(question: str, ask: str = "", posting: str = "", kind: str = "technical", company: str = "") -> str:
    """The one word to write down for a question, upper case: a theme for a behavioral, why-us or basics question,
    else the noun the question leans on most (named in the posting line it probes, spelled like a name or a
    technology, often in the posting), else its first word that says something."""
    if kind == "basics" and (cue := _themed(BASICS, question)):
        return cue.upper()
    if kind == "why_us":
        return (_themed(WHY_THEMES, question) or "Company").upper()
    if kind == "behavioral" and (cue := _themed(THEMES, question)):
        return cue.upper()
    owned = {_stem(w) for w in _WORD.findall(company)}
    in_ask = {_stem(w) for w in _WORD.findall(ask)}
    heard = Counter(_stem(w) for w in _WORD.findall(posting))
    best: tuple[float, int, str] | None = None
    for n, word in enumerate(_WORD.findall(question)):
        low = word.lower().strip(".")
        if (low in _SKIP or (len(low) < 3 and low not in _KNOWN_SHORT) or _stem(low) in owned
                or low.isdigit()):
            continue
        stem = _stem(low)
        score = 0.0
        score += 3 if stem in in_ask else 0
        score += 2 if (re.search(r"[A-Z].*[A-Z]|[0-9+#]", word) or (word.isupper() and len(word) > 1)) else 0
        score += 1.5 if word[0].isupper() and n > 0 else 0
        score += min(heard[stem], 4) * 0.4
        if best is None or (score, -n) > best[:2]:  # the earlier word wins a tie
            best = (score, -n, word)
    if best:
        return best[2].strip(".").upper()
    return (_themed(THEMES, question) or "Question").upper()


def short_label(title: str, story_id: str = "") -> str:
    """A story's title cut to a few words: a lead-in like "How I" and a tail like "at Initech" dropped, at most
    LABEL_WORDS words and LABEL_CHARS letters, never ending on a joining word. The id (dashes as spaces) stands
    in for an empty title."""
    text = _LABEL_CUT.split(title.strip(), maxsplit=1)[0] if len(title.split()) > 3 else title.strip()
    words = text.split()
    while words and words[0].lower() in _LABEL_FILLER and len(words) > 1:
        words.pop(0)
    words = words[:LABEL_WORDS]
    while len(" ".join(words)) > LABEL_CHARS and len(words) > 1:
        words.pop()
    while len(words) > 1 and words[-1].lower().strip(".,;:") in _LABEL_TAIL:
        words.pop()
    out = " ".join(words).strip(" .,;:-")
    if not out and story_id:
        out = story_id.replace("-", " ").replace("_", " ")
    return out[:1].upper() + out[1:] if out else ""


def _questions(sheet: Sheet) -> list[dict]:
    """The sheet's questions as [{question, kind, ask, stories}], the best source it has: ranked, else drafted,
    else written for the role, else the generic ones."""
    if sheet.ranked_questions:
        return [{"question": q["question"], "kind": q["kind"], "ask": q["ask"], "stories": []}
                for q in sheet.ranked_questions]
    if sheet.drafted:
        return [{"question": d["question"], "kind": classify(d["question"]), "ask": d.get("probes", ""),
                 "stories": [short_label(s["title"], s["id"]) for s in d.get("stories", [])]}
                for d in sheet.drafted]
    return [{"question": q, "kind": classify(q), "ask": "", "stories": []}
            for q in sheet.role_questions or sheet.expect]


def groups(sheet: Sheet, bank: list[Story] | None = None) -> list[Group]:
    """The sheet's cue lines in groups, the stage's lean first (a first call about you and the company, then the
    work; interviews the other way), "the basics" last. Empty groups are left out."""
    bank = bank or []
    used: Counter = Counter()
    lean = [*ranking._LEAN[_screen(sheet.status)], "basics"]
    by_kind: dict[str, Group] = {k: Group(k, HEADINGS[k]) for k in lean}
    for q in _questions(sheet):
        kind = q["kind"] if q["kind"] in by_kind else "technical"
        question = q["question"].strip()
        cue = topic(question, q["ask"], sheet.posting, kind, sheet.company)
        labels = q["stories"][:2]
        if not labels and kind != "basics":
            found = storyfit.best(f"{question} {q['ask']} {cue.lower()}", bank, used)
            if found:
                used[found.id] += 1
                labels = [short_label(found.title, found.id)]
        by_kind[kind].cues.append(Cue(question, cue, " and ".join(x for x in labels if x)))
    return [by_kind[k] for k in lean if by_kind[k].cues]


# --- the page

CSS = """
@page { size: letter; margin: 0.4in 0.5in; }
* { box-sizing: border-box; }
html { font-size: __SIZE__pt; }
body { margin: 0; font-family: -apple-system, "Helvetica Neue", Arial, sans-serif; color: #000; background: #fff;
       line-height: 1.18; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
h1 { margin: 0 0 .3em; font-size: 1.2em; border-bottom: 3px solid #000; padding-bottom: .1em; }
.grp { break-inside: avoid; margin: 0 0 .4em; }
.grp.split { break-inside: auto; }
.grp h2 { margin: 0; padding: .05em 0; font-size: 1em; text-transform: uppercase; letter-spacing: .06em;
          color: var(--c); border-bottom: 3px solid var(--c); break-after: avoid; }
.grp ul { margin: 0; padding: 0; list-style: none; }
.grp li { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 40%); column-gap: .7em; align-items: baseline;
          padding: .12em 0 .14em; border-bottom: 1.5px dotted #777; break-inside: avoid; }
.grp li:last-child { border-bottom: 0; }
.q { font-weight: 700; }
.cue { display: block; }
.anc { display: block; font-weight: 900; text-transform: uppercase; letter-spacing: .04em; }
.lbl { display: block; font-weight: 400; }
.cols { column-count: 2; column-gap: .7em; }
"""


def esc(text: object) -> str:
    return _html.escape(str(text), quote=True)


def title_of(sheet: Sheet) -> str:
    return f"Cue sheet: {sheet.company}, {sheet.title}"


def render(title: str, gs: list[Group], size: int = STEPS[0][0], columns: int = 1) -> str:
    """The page at one step of the ladder. Colour only marks a group's heading and rule: the heading is bold
    capitals, so a black and white print loses nothing."""
    def line(c: Cue) -> str:
        lbl = f'<span class="lbl">{esc(c.story)}</span>' if c.story else ""
        return (f'<li><span class="q">{esc(c.question)}</span>'
                f'<span class="cue"><span class="anc">{esc(c.cue)}</span>{lbl}</span></li>')
    body = "".join(
        f'<section class="grp{" split" if len(g.cues) > SPLIT_OVER else ""}" style="--c:{COLORS[g.kind]}">'
        f'<h2>{esc(g.heading)}</h2><ul>{"".join(line(c) for c in g.cues)}</ul></section>' for g in gs)
    if columns == 2:
        body = f'<div class="cols">{body}</div>'
    return (f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>{esc(title)}</title>\n'
            f'<style>{CSS.replace("__SIZE__", str(size))}</style>\n</head>\n<body>\n<h1>{esc(title)}</h1>\n{body}\n'
            '</body>\n</html>\n')


def text(title: str, gs: list[Group]) -> str:
    """The same sheet as plain text, for a terminal or a test."""
    out = [title]
    for g in gs:
        out += ["", g.heading.upper()]
        out += [f"- {c.question}  >>  {c.cue}" + (f"  ({c.story})" if c.story else "") for c in g.cues]
    return "\n".join(out) + "\n"


# --- fitting it on one page

# Where a browser may be: the environment's choice, names on the PATH, then the usual install places.
BROWSER_ENV = "JOBWATCH_BROWSER"
BROWSER_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge")
BROWSER_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)
PRINT_SECONDS = 60


def find_browser() -> Path | None:
    """A Chrome, Chromium or Edge to print with: $JOBWATCH_BROWSER, one on the PATH, one in its usual place, or
    the Chromium Playwright installed (the tests')."""
    if (chosen := os.environ.get(BROWSER_ENV)) and Path(chosen).is_file():
        return Path(chosen)
    for name in BROWSER_NAMES:
        if found := shutil.which(name):
            return Path(found)
    for path in BROWSER_PATHS:
        if Path(path).is_file():
            return Path(path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            exe = Path(p.chromium.executable_path)
        return exe if exe.is_file() else None
    except Exception:  # playwright missing, or its browser not installed
        return None


def print_command(browser: Path, page: Path, pdf: Path, profile: Path) -> list[str]:
    """Headless print to PDF. A profile of its own, so a Chrome you have open isn't asked to do it."""
    return [str(browser), "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--no-first-run",
            f"--user-data-dir={profile}", f"--print-to-pdf={pdf}", page.resolve().as_uri()]


def pdf_pages(pdf: Path) -> int:
    """How many pages a PDF has: counted from its page objects, which Chrome writes in the clear."""
    return len(re.findall(rb"/Type\s*/Page\b", pdf.read_bytes()))


def print_pdf(browser: Path, page: Path, pdf: Path) -> int:
    """Print the page to pdf with the browser; its page count."""
    with tempfile.TemporaryDirectory(prefix="jobwatch-print-") as profile:
        run = subprocess.run(print_command(browser, page, pdf, Path(profile)), capture_output=True,
                             timeout=PRINT_SECONDS, check=False)
    if not pdf.is_file():
        raise RuntimeError(f"{browser.name} did not write {pdf}: {run.stderr.decode(errors='replace')[-300:]}")
    return pdf_pages(pdf)


def estimate_pages(gs: list[Group], size: int, columns: int) -> int:
    """A rough page count with no browser: lines of type, from characters that fit a line, plus the spacing, with
    a margin of safety. Only used when no browser is found; it errs towards a smaller step."""
    page_w, page_h = 7.5 * 72, 10.2 * 72
    col_w = (page_w - (columns - 1) * 0.7 * size) / columns

    def per_line(width: float, bold: bool) -> int:
        return max(8, int(width / (size * (0.58 if bold else 0.52))))
    q_chars = per_line((col_w - 0.7 * size) * 0.6, True)
    lbl_chars = per_line((col_w - 0.7 * size) * 0.4, False)
    heights = []
    for g in gs:
        h = size * 1.18 * 1.3 + size * 0.5
        for c in g.cues:
            q_lines = math.ceil(len(c.question) / q_chars)
            c_lines = 1 + (math.ceil(len(c.story) / lbl_chars) if c.story else 0)
            h += max(q_lines, c_lines) * size * 1.18 + size * 0.3
        heights.append(h + size * 0.4)
    head = size * 1.2 * 1.18 + size * 0.6
    if columns == 1:
        need = head + sum(heights)
    else:  # balanced columns: half the height, plus a group's worth of slack for what can't be split
        need = head + sum(heights) / 2 + max(heights, default=0) / 2
    return math.ceil(need * 1.08 / page_h)


@dataclass
class Fit:
    html: str
    size: int
    columns: int
    pages: int
    checked: bool        # printed by a browser (True) or only estimated (False)

    @property
    def fits(self) -> bool:
        return self.pages == 1


def fit(title: str, gs: list[Group], work: Path, browser: Path | None) -> Fit:
    """The page at the largest step of STEPS that prints on one page. With no step that does, the smallest, with
    its page count. `work` is a folder for the trial prints."""
    for n, (size, columns) in enumerate(STEPS):
        page = render(title, gs, size, columns)
        if browser:
            trial = work / "trial.html"
            trial.write_text(page, encoding="utf-8")
            pages = print_pdf(browser, trial, work / "trial.pdf")
        else:
            pages = estimate_pages(gs, size, columns)
        if pages == 1 or n == len(STEPS) - 1:
            return Fit(page, size, columns, pages, bool(browser))
    raise AssertionError("STEPS is empty")


def outputs(out: Path | None, slug: str) -> tuple[Path, Path]:
    """(the page, the PDF beside it): named by -o (.html or .pdf), else cues-<slug>.html in this folder."""
    base = out or Path(f"cues-{slug}.html")
    return base.with_suffix(".html"), base.with_suffix(".pdf")


def write(sheet: Sheet, bank: list[Story], out: Path | None = None, browser: Path | None = None,
          pdf: bool = True) -> tuple[Fit, Path, Path | None]:
    """Write the sheet's cue page (and its PDF, when a browser is there and pdf is True): (the fit, the page, the
    PDF or None). A sheet that fits no step is still written at the smallest, so it can be looked at: check
    `fits`."""
    gs = groups(sheet, bank)
    if not gs:
        raise ValueError("no questions to make cues from")
    slug = re.sub(r"[^a-z0-9]+", "-", sheet.key.lower()).strip("-") or "job"
    page, pdf_path = outputs(out, slug)
    page.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="jobwatch-cues-") as work:
        got = fit(title_of(sheet), gs, Path(work), browser)
    page.write_text(got.html, encoding="utf-8")
    if browser and pdf:
        print_pdf(browser, page, pdf_path)
        return got, page, pdf_path
    return got, page, None


def report(got: Fit, page: Path, pdf: Path | None) -> str:
    """What the command says it did."""
    how = f"{got.size} pt, {'two columns' if got.columns == 2 else 'one column'}"
    if not got.fits:
        return (f"Does not fit one page even at {FLOOR} pt in two columns ({got.pages} pages): nothing was dropped or "
                f"split. Cut some questions (a shorter prep sheet, or fewer ranked questions) and try again. "
                f"Written for inspection: {page}")
    note = "" if got.checked else (" (no Chrome, Chromium or Edge found: the fit is an estimate, so check the print "
                                   f"preview; set {BROWSER_ENV} to a browser to verify it)")
    return f"One page at {how}{note}. Wrote {page}" + (f" and {pdf}" if pdf else "")


