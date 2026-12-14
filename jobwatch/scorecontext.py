"""What the fit scorer reads about you: the resume, and when you choose, your confirmed facts and a story digest.

A fit score judges a posting's requirements against what the scorer is sent. By default (scoring.context: resume)
that is the resume file alone. A one- or two-page resume leaves out facts you have confirmed, so the same gap comes
back job after job. Two more settings send more, and nothing beyond them:

  resume                 the resume alone (the default).
  resume_facts           and PROFILE FACTS: lines from your profile (profile.yaml, resume-kit's fact library, found
                         as degrees.profile_file finds it) that are resume wording already: skills lines, role bullets
                         (under the role's title and employer), project and open-source items, degrees with their
                         field and coursework, certifications and `about` lines. Never your name, contact details or
                         anything under a key that reads private, personal, family, immigration, pay or notes, and
                         never a line that trips a `forbidden` rule of the guardrails beside the profile
                         (guardrails.yaml), so the scorer is never told a claim the profile itself forbids. A line the
                         resume already says word for word is left out, and so is a near copy of another fact, and
                         one with a word in scoring.context_deny. The keywords you confirmed (terms.yaml beside the
                         profile) go with them, under the same checks (termfacts.py).
  resume_facts_stories   and a STORY DIGEST: each story in your story file (stories:) reduced, with no model, to
                         resume-style claims: its title, the tags (skills) that pass, and one outcome sentence from
                         its result. Parenthetical notes and quoted speech are removed first. A title, tag or sentence
                         is dropped when it trips a guardrail, names an internal name (a guardrail whose id says
                         "internal", or a word in scoring.context_deny), says one of the story's own `avoid`
                         details, has a capitalised word (a person, a team, a system) that neither the resume nor
                         the facts sent use (a first word passes when you write it in lower case somewhere: it is a
                         word, not a name), or has a figure (digits, a percentage, a number word) they don't state.
                         When in doubt a story gives only its tags. The rest of a story (what you did, the hard
                         part, the rest of the result) never leaves this computer.

In every setting the scorer is also told where you are based and may work (candidatefacts.py): the country, the
place and its state, that remote work in that country is fine, and whether you need visa sponsorship. The blind
profile drops the home location, so without these lines a "Based in the United States" or "no sponsorship"
requirement could not be checked and showed as a gap. They come from the profile's contact line and the answers file
beside the watchlist; nothing is sent that those files don't say.

When facts or a digest are sent, the scorer is also told how to read them (RULE, added to its score_system prompt for
every backend: see score.sent_prompts): a requirement the resume or the facts cover is no gap, and no line is read past
its words, so a fact about one company never stands for "across many companies".

Everything here is plain code: the same files give the same text, and `jobwatch scores --show-context` (or Settings
> AI & fit scores > What the scorer sees) prints exactly what is sent. Scores record which context made them (a hash of
the text, part of the resume id they are stored under: see score.resume_id), and a change of context never makes
the scores you have stale: they stand as made, and new scores use the new context.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

RESUME, FACTS, STORIES = "resume", "resume_facts", "resume_facts_stories"
LABELS = {RESUME: "Resume and where you are based and may work", FACTS: "Resume and profile facts",
          STORIES: "Resume, profile facts and a story digest"}
CANDIDATE_HEADING = ("Where the candidate is based and may work (facts to check location, work-authorization and "
                     "based-in requirements against):")
FACTS_HEADING = "Profile facts (also confirmed by the candidate, not on the resume):"
STORIES_HEADING = "Project digest (the candidate's own projects, as resume-style claims):"
LOCAL_ONLY = "Full stories never leave your Mac: only the digest lines below are sent."
# What the scorer is told about the facts (added to its score_system prompt, edited or not, whenever the context
# carries profile facts or a digest: see score.sent_prompts). Not part of a score's id: it never makes one stale.
RULE = (
    "- The profile may end with profile facts and a project digest: claims the candidate confirmed that are not on "
    "the resume. They count as much as the resume. A requirement that either the resume or those facts cover is "
    "judged by the same rules as any other, never not_met only because the resume leaves it out; quote the fact as "
    "evidence.\n"
    "- Read every line, the resume's and the facts', for exactly what it says and no more: work at one company is "
    "not experience across many companies, a skill named is not years of it, and working with a group is not "
    "leading or advising it. What a requirement asks beyond a line's words is still missing (partial, or not_met)."
)

# Keys whose values are never sent, wherever they sit in the profile (a whole word, any case: pay_target, notes...)
_PRIVATE_KEY = re.compile(r"(?:^|_)(?:private|personal|family|immigration|visa|pay|salary|compensation|comp|notes?|"
                          r"health|contact|phone|email|address|ssn|dob|birth|name|gpa|dates?)(?:_|$)", re.I)
MAX_SENTENCE = 240
MAX_TITLE = 100
# Words a sentence can start with that are not names: checked against the resume's own words otherwise.
_COMMON = frozenset("""a about across after all also an and any as at before both built but by each every for from
he her his i if in into it its more most my no not now of on once one or our over she so than that the their them
then these they this those through to under up we what when where which while who with within without""".split())
_NUMBER_WORDS = frozenset("""two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred hundreds thousand
thousands million millions billion billions dozen dozens""".split())
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9+#&.'’/-]*")
_FIGURE = re.compile(r"\d")
_PAREN = re.compile(r"\s*\([^()]*\)")
_QUOTED = re.compile(r"[\"“”]")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“])")
# A note to yourself in a story, not a claim: "ask before using one", "no result stated", "CONFIRM", "TODO".
_NOTE = re.compile(r"\bask (?:him|her|them|me|before)\b|\b(?:did not|didn't|does not|doesn't) (?:state|say|recall)\b|"
                   r"\bnot (?:stated|confirmed|sure)\b|\bno \w+ (?:stated|confirmed)\b|\bunconfirmed\b|\bconfirm\b|"
                   r"\bTODO\b|\bTBD\b|\bthe user\b|\ban illustration\b", re.I)


def plain(text: str) -> str:
    """Accents dropped (Pokédex is Pokedex), so a rule written without them still matches."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", plain(text).lower())


def _tokens(text: str) -> list[str]:
    return [w.rstrip(".,;:'’/-&") for w in _WORD.findall(plain(text))]


def _figure(word: str) -> str:
    """A figure as compared: 140,000+ is 140000, 90 % is 90%, $50K is 50k."""
    return re.sub(r"[,$+]", "", word.lower())


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: re.Pattern
    internal: bool = False  # an internal name (its id says so): also kept out of the story digest's vocabulary
    why: str = ""           # the rule's reason, as the file gives it


def guardrails(path: Path | None) -> list[Rule]:
    """The `forbidden` rules of a guardrails file (resume-kit's: id, pattern, why; case-insensitive unless
    case_sensitive: true). None or a file that doesn't read: no rules. A pattern that doesn't compile is skipped."""
    if not path or not path.is_file():
        return []
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        return []
    out = []
    for r in (raw.get("forbidden") if isinstance(raw, dict) else None) or []:
        if not isinstance(r, dict) or not r.get("pattern"):
            continue
        try:
            rx = re.compile(str(r["pattern"]), 0 if r.get("case_sensitive") else re.I)
        except re.error:
            continue
        rid = str(r.get("id") or "")
        out.append(Rule(rid, rx, "internal" in rid.lower(), " ".join(str(r.get("why") or "").split())))
    return out


def _trips(text: str, rules: list[Rule], deny: tuple[str, ...] = ()) -> str:
    """The id of the first rule or deny word the text trips, or ""."""
    for t in {text, plain(text)}:
        for r in rules:
            if r.pattern.search(t):
                return r.id
    words = f" {' '.join(_tokens(text)).lower()} "
    for d in deny:
        if (w := " ".join(_tokens(d)).lower()) and f" {w} " in words:
            return f"deny:{d}"
    return ""


def _private(key) -> bool:
    return bool(_PRIVATE_KEY.search(str(key)))


def _texts(value) -> list[tuple[str, str]]:
    """(id, text) of a section that is a {id: text} map or a list of texts; a dict entry marked private: true, or
    under a private key, is left out."""
    if isinstance(value, dict):
        if value.get("private") is True or value.get("personal") is True:
            return []
        return [(str(k), str(v).strip()) for k, v in value.items() if isinstance(v, (str, int, float))
                and not _private(k) and str(v).strip()]
    if isinstance(value, list):
        return [(str(i), str(v).strip()) for i, v in enumerate(value) if isinstance(v, str) and v.strip()]
    return []


def _org(org) -> str:
    """The employer without its town: 'Initech, Boulder, CO' is Initech (the blind profile drops locations)."""
    return str(org or "").split(",")[0].strip()


@dataclass
class Fact:
    id: str
    text: str           # the line as sent
    section: str        # skills, roles, projects, education, certifications, about


def facts_from(profile: dict) -> list[Fact]:
    """Every resume-grade line of a profile (see the module's doc), in the file's order, before the guardrails."""
    if not isinstance(profile, dict):
        return []
    out = [Fact(f"about.{k}", v, "about") for k, v in _texts(profile.get("about"))]
    out += [Fact(f"skills.{k}", v, "skills") for k, v in _texts(profile.get("skills"))]
    for role in profile.get("roles") or []:
        if not isinstance(role, dict) or role.get("private") is True or role.get("personal") is True:
            continue
        title, org = str(role.get("title") or "").strip(), _org(role.get("org") or role.get("company"))
        head = " at ".join(x for x in (title, org) if x)
        for k, v in _texts(role.get("bullets")):
            out.append(Fact(f"{role.get('id') or head}.{k}", f"{head}: {v}" if head else v, "roles"))
    for name in ("open_source", "projects"):
        section = profile.get(name)
        items = section.get("items") if isinstance(section, dict) and "items" in section else section
        out += [Fact(f"{name}.{k}", v, "projects") for k, v in _texts(items)]
    for i, edu in enumerate(profile.get("education") or []):
        if not isinstance(edu, dict) or edu.get("private") is True:
            continue
        degree = " ".join(str(edu.get(k) or "").strip() for k in ("degree", "field") if edu.get(k)).strip()
        if degree:
            course = str(edu.get("coursework") or "").strip()
            out.append(Fact(f"education.{i}", f"{degree}" + (f"; coursework: {course}" if course else ""), "education"))
    for name in ("certs", "certifications"):
        out += [Fact(f"{name}.{k}", v, "certifications") for k, v in _texts(profile.get(name))]
    for f in out:
        f.text = re.sub(r"\s+", " ", f.text).strip()
    return out


def _similar(a: str, b: str) -> bool:
    x, y = set(_tokens(a.lower())), set(_tokens(b.lower()))
    return bool(x and y) and len(x & y) / len(x | y) >= 0.8


@dataclass
class Left:
    """What was left out and why, for the preview (never sent)."""
    what: str
    why: str


def pick_facts(found: list[Fact], rules: list[Rule], resume: str,
               deny: tuple[str, ...] = ()) -> tuple[list[Fact], list[Left]]:
    """The facts to send: none that trips a guardrail or says a scoring.context_deny word, none the resume already
    says word for word, and of two near copies (a skills line and its variant) the longer."""
    kept: list[Fact] = []
    left: list[Left] = []
    on_resume = _norm(resume)
    for f in found:
        if rule := _trips(f.text, rules, deny):
            left.append(Left(f.id, f"trips the guardrail {rule}"))
            continue
        if on_resume and _norm(f.text.split(": ", 1)[-1]) in on_resume:
            left.append(Left(f.id, "the resume says it already"))
            continue
        twin = next((k for k in kept if k.section == f.section and _similar(k.text, f.text)), None)
        if twin:
            if len(f.text) > len(twin.text):
                left.append(Left(twin.id, f"a near copy of {f.id}"))
                kept[kept.index(twin)] = f
            else:
                left.append(Left(f.id, f"a near copy of {twin.id}"))
            continue
        kept.append(f)
    return kept, left


@dataclass
class Vocabulary:
    """The words the resume and the facts sent use (accents dropped, any case), and the figures they state; and the
    words your own writing (the stories included) uses in lower case, which are words, not names."""
    words: set[str] = field(default_factory=set)
    figures: set[str] = field(default_factory=set)
    lower: set[str] = field(default_factory=set)

    @classmethod
    def of(cls, texts: list[str], leave_out: set[str] = frozenset(), also: list[str] = ()) -> Vocabulary:
        v = cls()
        for text in texts:
            for w in _tokens(text):
                low = w.lower()
                if low in leave_out:
                    continue
                v.words.add(low)
                if _FIGURE.search(w):
                    v.figures.add(_figure(w))
            for m in re.finditer(r"(\d[\d,.]*)\s*%", text):
                v.figures.add(_figure(m.group(1)) + "%")
        for text in [*texts, *also]:
            v.lower.update(w for w in _tokens(text) if w == w.lower() and not _FIGURE.search(w)
                           and w not in leave_out and w not in _NUMBER_WORDS)
        return v

    def unknown(self, text: str) -> str:
        """The first word of the text the vocabulary can't vouch for: a capitalised word it doesn't use (a name),
        a figure it doesn't state, or a number word it doesn't use; "" when there is none. The first word is
        capitalised because it starts the text, so it passes when you write it in lower case elsewhere."""
        for m in re.finditer(r"(\d[\d,.]*)\s*%", text):
            if _figure(m.group(1)) + "%" not in self.figures:
                return m.group(0)
        for i, w in enumerate(_tokens(text)):
            low = w.lower()
            if _FIGURE.search(w):
                if _figure(w) not in self.figures and _figure(w).rstrip("%") not in self.figures:
                    return w
            elif low in _NUMBER_WORDS:
                if low not in self.words:
                    return w
            elif (w[:1].isupper() and low not in self.words and low not in _COMMON
                  and not (i == 0 and low in self.lower)):
                return w
        return ""


def _clean(text: str) -> str:
    """Parenthetical notes removed (they hold dates, sources and asides), spaces closed up."""
    prev = None
    while prev != text:
        prev, text = text, _PAREN.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class StoryLine:
    story: str          # the story's title as the file has it (for the preview only: never sent unless it passed)
    line: str           # the digest line as sent ("" when nothing passed)
    dropped: list[str] = field(default_factory=list)  # what was left out and why (never sent)


def _why_not(text: str, story, vocab: Vocabulary, rules: list[Rule], deny: tuple[str, ...], longest: int) -> str:
    """Why this title, tag or sentence of a story can't be sent, or "" when it can (see the module's doc)."""
    from .stories import said

    if len(text) > longest:
        return "too long for a resume line"
    if _QUOTED.search(text):
        return "quoted speech"
    if _NOTE.search(text):
        return "a note, not a claim"
    if rule := _trips(text, rules, deny):
        return f"trips {rule}"
    if said(text, [story]):
        return "says a detail the story keeps back (avoid)"
    if word := vocab.unknown(text):
        return f"{'figure' if _FIGURE.search(word) else 'word'} {word!r} isn't on the resume or in the facts"
    return ""


def digest(stories, vocab: Vocabulary, rules: list[Rule], deny: tuple[str, ...] = ()) -> list[StoryLine]:
    """Each story as one resume-style line (see the module's doc): title, an outcome sentence, tags."""
    out = []
    for s in stories:
        dropped: list[str] = []

        def ok(text: str, what: str, longest: int, story=s, dropped=dropped) -> bool:
            why = _why_not(text, story, vocab, rules, deny, longest) if text else "empty"
            if why and text:
                dropped.append(f"{what}: {why}")
            return not why

        title = _clean(s.title)
        title = title if ok(title, "title", MAX_TITLE) else ""
        outcome = ""
        for sentence in _SENTENCE.split(_clean(s.result)):
            if ok(sentence.strip(), "result sentence", MAX_SENTENCE):
                outcome = sentence.strip()
                break
        tags = [t for t in s.skills if ok(_clean(t), f"tag {t}", 60)]
        if not title:
            outcome = ""  # an outcome without its title says too little to stand alone, and a tag list is enough
        outcome = outcome.rstrip(".")
        parts = ([f"{title.rstrip('.')}: {outcome}" if outcome else title] if title else []) + (
            [f"skills: {', '.join(tags)}"] if tags else [])
        line = "- " + "; ".join(parts) if parts else ""
        if line and (rule := _trips(line, rules, deny)):  # the line as a whole, as a rule anchored at ^ reads it
            dropped.append(f"the whole line: trips {rule}")
            line = ""
        out.append(StoryLine(s.title, line, dropped))
    return out


@dataclass
class Context:
    """What the scorer reads, for one setting: the resume text, the facts and digest lines sent, and the text added
    to the profile (`text`, exactly as shortlist-ai's match_jobs gets it as context). id: a short hash of `text`,
    "" for the resume alone."""
    mode: str
    resume: str = ""
    candidate: list[str] = field(default_factory=list)  # where you are based and may work (candidatefacts.lines)
    facts: list[Fact] = field(default_factory=list)
    stories: list[StoryLine] = field(default_factory=list)
    left: list[Left] = field(default_factory=list)
    text: str = ""
    profile: Path | None = None
    guardrails: Path | None = None
    story_file: Path | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()[:12] if self.text else ""

    @property
    def sent(self) -> str:
        """The section the scorer's profile gets after the resume's, as shortlist-ai words it (its heading, then
        `text`); "" for the resume alone."""
        if not self.text:
            return ""
        try:
            from shortlist_ai.pipeline import with_context
        except ImportError:
            return self.text
        return with_context("", self.text).lstrip("\n")


def adds_facts(text: str) -> bool:
    """Whether a context's text carries profile facts or a story digest (not only where you are based), so the
    scorer is told how to read them (RULE)."""
    return FACTS_HEADING in (text or "") or STORIES_HEADING in (text or "")


def tokens(text: str) -> int:
    """About how many tokens a text is to Claude (a token is about four characters of English)."""
    return (len(text) + 3) // 4


def _name_tokens(profile: dict) -> set[str]:
    name = str(profile.get("name") or "") if isinstance(profile, dict) else ""
    return {t.lower() for t in re.split(r"[\s,.]+", plain(name)) if len(t) > 1}


def _scrub(text: str, name: str) -> str:
    """shortlist-ai's own cleaning of context (blind.scrub_context), so `text` is exactly what it sends; without
    shortlist-ai, as it is."""
    try:
        from shortlist_ai.blind import scrub_context
    except ImportError:
        return text
    return scrub_context(text, name)


def build(cfg, mode: str | None = None) -> Context:
    """The context for `mode` (scoring.context when None) from the watchlist's resume, profile, guardrails and
    stories. Reads files only; sends nothing."""
    from . import candidatefacts, degrees
    from .resume import resume_text
    from .stories import load_usable

    mode = mode or cfg.score_context
    ctx = Context(mode, resume=resume_text(cfg.resume))
    ctx.profile = degrees.profile_file(cfg.path)
    profile = {}
    if ctx.profile:
        try:
            profile = yaml.safe_load(ctx.profile.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as e:
            if mode != RESUME:
                ctx.notes.append(f"the profile at {ctx.profile} doesn't read ({type(e).__name__}): no facts sent")
    elif mode != RESUME:
        ctx.notes.append("no profile.yaml next to the watchlist or in resume-kit's content folder: no facts sent")
    ctx.candidate = candidatefacts.lines(profile, candidatefacts.load(candidatefacts.answers_file(cfg.path)))
    text = _candidate_section(ctx.candidate)
    if mode == RESUME:
        ctx.text = _as_sent(text, profile)
        return ctx
    ctx.guardrails = ctx.profile.parent / "guardrails.yaml" if ctx.profile else None
    rules = guardrails(ctx.guardrails)
    if ctx.profile and not rules:
        ctx.notes.append("no guardrails.yaml beside the profile: facts are sent without forbidden-claim checks")
    ctx.facts, ctx.left = pick_facts(facts_from(profile), rules, ctx.resume, tuple(cfg.context_deny))
    from . import termfacts

    terms, left = termfacts.facts(ctx.profile, ctx.resume, ctx.facts, rules, tuple(cfg.context_deny))
    ctx.facts, ctx.left = [*ctx.facts, *terms], [*ctx.left, *left]
    lines = [f"- {f.text}" for f in ctx.facts]
    if lines:
        text += ([""] if text else []) + [FACTS_HEADING, *lines]
    if mode == STORIES:
        ctx.story_file = cfg.stories
        bank = []
        if cfg.stories:
            try:
                bank, _ = load_usable(cfg.stories)
            except Exception as e:  # a story file that doesn't read sends no digest, and says so
                ctx.notes.append(f"the story file doesn't read: {e}")
        else:
            ctx.notes.append("no story file (stories: in the watchlist): no digest sent")
        names = _name_tokens(profile)
        internal = {w.lower() for r in rules if r.internal for w in _tokens(r.pattern.pattern)}
        own = [str(t) for s in bank for t in (s.title, s.did, s.hard, s.result, *s.skills)]
        vocab = Vocabulary.of([ctx.resume, *(f.text for f in ctx.facts)], leave_out=names | internal, also=own)
        ctx.stories = digest(bank, vocab, rules, tuple(cfg.context_deny))
        sent = [s.line for s in ctx.stories if s.line]
        if sent:
            text += ([""] if text else []) + [STORIES_HEADING, *sent]
    ctx.text = _as_sent(text, profile)
    return ctx


def _candidate_section(lines: list[str]) -> list[str]:
    return [CANDIDATE_HEADING, *(f"- {x}" for x in lines)] if lines else []


def _as_sent(text: list[str], profile) -> str:
    return _scrub("\n".join(text), str(profile.get("name") or "") if isinstance(profile, dict) else "")


def whereabouts(cfg) -> str:
    """Where you are based and may work, as the section every scorer gets, and nothing else about you: what the resume
    score is told beside the built resume (resumescore.py). "" when your files don't say."""
    from . import candidatefacts, degrees

    profile = candidatefacts.load(degrees.profile_file(cfg.path))
    lines = candidatefacts.lines(profile, candidatefacts.load(candidatefacts.answers_file(cfg.path)))
    return _as_sent(_candidate_section(lines), profile)


_BUILT: dict[tuple, Context] = {}


def _stamp(p: Path | None) -> tuple:
    try:
        st = p.stat() if p else None
    except OSError:
        st = None
    return (str(p), st.st_mtime_ns, st.st_size) if st else (str(p),)


def current(cfg, mode: str | None = None) -> Context:
    """build(cfg, mode), kept until one of the files it is built from changes (it is asked for on every score
    lookup, through context_id)."""
    from . import candidatefacts, degrees

    mode = mode or cfg.score_context
    profile = degrees.profile_file(cfg.path)
    key = (mode, str(cfg.path), tuple(cfg.context_deny), _stamp(cfg.resume), _stamp(profile),
           _stamp(profile.parent / "guardrails.yaml" if profile else None),
           _stamp(profile.parent / "terms.yaml" if profile else None), _stamp(cfg.stories),
           _stamp(candidatefacts.answers_file(cfg.path)))
    if key not in _BUILT:
        if len(_BUILT) > 32:
            _BUILT.clear()
        _BUILT[key] = build(cfg, mode)
    return _BUILT[key]


def context_id(cfg) -> str:
    """The hash of what scoring.context adds to the resume ("" for the resume alone, or when nothing passed the
    checks): each fit score is stored under it (score.resume_id)."""
    return current(cfg).id


def render(ctx: Context) -> str:
    """The preview `jobwatch scores --show-context` prints: what is sent, in order, each part with its size, then
    what was left out and why (that list is never sent)."""
    sent = ctx.sent
    rule = tokens(RULE) if adds_facts(ctx.text) else 0
    total = tokens(ctx.resume) + tokens(sent) + rule
    out = [f"Fit scores read: {LABELS.get(ctx.mode, ctx.mode)} (scoring.context: {ctx.mode})"
           + (f", context {ctx.id}" if ctx.id else ""),
           f"About {total:,} tokens in all: the resume about {tokens(ctx.resume):,}"
           + (f", the added facts about {tokens(sent):,}" if sent else "")
           + (f", the scorer's rule for reading them about {rule:,}" if rule else "") + ".",
           LOCAL_ONLY if ctx.mode == STORIES else
           "Your stories are not sent." if ctx.mode == FACTS else
           "Only the resume and where you are based and may work are sent: no profile facts, no stories."
           if ctx.candidate else "Only the resume is sent: no facts, no stories.",
           *(f"Note: {n}" for n in ctx.notes),
           "", f"== The resume (about {tokens(ctx.resume):,} tokens)", ctx.resume.strip() or "(no resume text)"]
    if ctx.mode != RESUME or ctx.text:
        out += ["", f"== Added to the resume (about {tokens(sent):,} tokens)", sent or "(nothing passed the checks)"]
        if ctx.left or any(s.dropped for s in ctx.stories):
            out += ["", "== Left out (shown here only, never sent)"]
            out += [f"- {x.what}: {x.why}" for x in ctx.left]
            for s in ctx.stories:
                if s.dropped:
                    out.append(f"- story {s.story!r}" + ("" if s.line else " (nothing sent)") + ": "
                               + "; ".join(s.dropped))
    return "\n".join(out)


def as_dict(ctx: Context) -> dict:
    """The preview for the page: the same parts as render, as data."""
    sent = ctx.sent
    rule = RULE if adds_facts(ctx.text) else ""
    return {"mode": ctx.mode, "label": LABELS.get(ctx.mode, ctx.mode), "id": ctx.id, "modes": dict(LABELS),
            "resume": ctx.resume, "resume_tokens": tokens(ctx.resume), "sent": sent, "sent_tokens": tokens(sent),
            "rule": rule, "rule_tokens": tokens(rule), "tokens": tokens(ctx.resume) + tokens(sent) + tokens(rule),
            "candidate": ctx.candidate, "facts": [f.text for f in ctx.facts],
            "stories": [s.line for s in ctx.stories if s.line],
            "left": [f"{x.what}: {x.why}" for x in ctx.left]
            + [f"story {s.story!r}{'' if s.line else ' (nothing sent)'}: {'; '.join(s.dropped)}"
               for s in ctx.stories if s.dropped],
            "notes": ctx.notes, "local_only": LOCAL_ONLY if ctx.mode == STORIES else "",
            "files": {"profile": str(ctx.profile or ""), "guardrails": str(ctx.guardrails or ""),
                      "stories": str(ctx.story_file or "")}}
