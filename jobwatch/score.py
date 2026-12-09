"""Fit scores from shortlist-ai (optional): how well a resume covers each job's requirements.

shortlist-ai (https://github.com/vinayvobbili/shortlist-ai) turns a posting into must-have and
nice-to-have requirements and judges each one against the resume, with quotes it checks. It is
slow next to keyword relevance, so only the top few jobs get scored, and each score is stored
against that exact resume file and the prompts it was scored with. The prompts can be edited in
Settings (scoring.prompts holds the edited ones), with a shortlist-ai that takes edited prompts.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import os
import re
import shlex
import subprocess
import threading
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import softtraits
from .ai import INSTALL_SCORE
from .models import Job
from .scorecontext import RULE as FACTS_RULE
from .scorecontext import adds_facts

INSTALL_HINT = "pip install 'jobwatch[score]' (for the local model, run an OpenAI-compatible server: see LOCAL_LLM_URL)"

# shortlist-ai scores a requirement the model gave no verdict for as not met, and flags it (score.finalize).
_UNJUDGED = re.compile(r"^no assessment returned for '([^']+)'")


def unjudged(flags) -> list[str]:
    """The requirements a result's model gave no verdict for, from its flags. Such a result isn't a fit score:
    each one left out counts as not met (a 5/100 for a good fit, once), so it's a failure to try again."""
    return [m.group(1) for f in flags or () if (m := _UNJUDGED.match(f))]


class ScoringUnavailable(RuntimeError):
    pass


# A plain `jobwatch` install has no scorer, so every fit score is blank: the page, the digest and `init` say how to
# add it, with the command for the way this copy was installed (pip doesn't reach a uv tool's environment).
NO_ADDON = (f"Fit scores are blank: the scoring add-on isn't installed. Run {INSTALL_SCORE}, then restart jobwatch.")


def installed() -> bool:
    """Whether shortlist-ai is here to score with (found, not imported)."""
    try:
        return importlib.util.find_spec("shortlist_ai") is not None
    except (ImportError, ValueError):  # ValueError: a module put in sys.modules by hand has no spec
        return True


def addon_hint() -> str:
    """NO_ADDON when the scoring add-on is missing, else ""."""
    return "" if installed() else NO_ADDON


AGY_WORKERS = 3  # agy starts a CLI process per call, on the subscription's quota: a few at once, no more


@dataclass(frozen=True)
class Provider:
    """A hosted OpenAI-compatible API that fit scores can run on (scoring.providers): its name is the backend in
    scoring.fallback entries (acme:<model>), url its /v1 base, keychain the macOS item with its API key."""
    name: str
    url: str
    keychain: str = ""             # unset: jobwatch-<name>
    workers: int = 1               # calls at once: free tiers rate-limit hard
    response_format: str = "json_schema"  # or json_object / none, for an API that rejects strict schemas
    account_url: str = ""          # the provider's account page, linked from its card in Settings

    @property
    def item(self) -> str:
        return self.keychain or f"jobwatch-{self.name}"

    @property
    def env(self) -> str:
        """The environment variable that holds its key (read first, and filled from the keychain)."""
        return re.sub(r"\W", "_", self.name).upper() + "_API_KEY"


def scorer_id() -> str:
    """Which scorer made a score: a short hash of shortlist-ai's version, its built-in prompt texts and the code
    that turns verdicts into a score, so a shortlist-ai whose own prompts or scoring changed (a new release, or
    a prompt or weight edited in its source) scores afresh instead of keeping scores made by the old one.
    Edited prompts (scoring.prompts) aren't in it: they have their own part of the key (see resume_id)."""
    try:
        version = importlib.metadata.version("shortlist-ai")
    except importlib.metadata.PackageNotFoundError:
        version = ""
    built_in = {p["name"]: p["default"] for p in prompt_info()["prompts"]}
    try:
        spec = importlib.util.find_spec("shortlist_ai.score")
        scoring = hashlib.sha256(Path(spec.origin).read_bytes()).hexdigest() if spec and spec.origin else ""
    except (ImportError, ValueError, OSError):  # ValueError: a module put in sys.modules by hand has no spec
        scoring = ""
    return hashlib.sha256(json.dumps([version, built_in, scoring], sort_keys=True).encode()).hexdigest()[:8]


def resume_id(resume: Path, prompts: Mapping[str, str] | None = None, context: str = "") -> str:
    """Scores are tied to the resume's content, to the scorer that made them (scorer_id: shortlist-ai's version
    and built-in prompts) and to any edited prompts (scoring.prompts), so an edited resume or prompt, or a
    changed scorer, is scored afresh. With no prompt edited there's no prompts part: putting the prompts back
    brings back the scores made with them. context: the id of what scoring.context adds to the resume
    (scorecontext.context_id), recorded as a last part; "" (the resume alone) adds none, so scores made before
    the setting keep their id. Like the scorer part, it records what made a score and never makes one stale (see
    resume_family)."""
    try:
        data = resume.read_bytes()
    except PermissionError:
        raise PermissionError(
            f"can't read the resume at {resume}: macOS keeps background apps (like `jobwatch ui` run by launchd) "
            "out of Downloads, Desktop and Documents. Move the resume to another folder and point `resume:` in "
            "the watchlist at it, or upload it in Settings.") from None
    rid = f"{resume.name}:{hashlib.sha256(data).hexdigest()[:12]}:scorer-{scorer_id()}"
    if prompts:
        rid += ":prompts-" + hashlib.sha256(json.dumps(dict(prompts), sort_keys=True).encode()).hexdigest()[:12]
    if context:
        rid += f":context-{context}"
    return rid


_CONTEXT_PART = re.compile(r":context-([0-9a-f]{12})")


def resume_family(rid: str) -> str:
    """A resume id without its scorer and context parts: the resume's content and the edited prompts, whoever
    scored it and with whatever scoring.context. Ids made before the scorer part existed are their own family
    already."""
    return _CONTEXT_PART.sub("", re.sub(r":scorer-[0-9a-f]{8}", "", rid, count=1), count=1)


def context_of(rid: str) -> str:
    """The context id a score was made with (see resume_id), "" for the resume alone."""
    m = _CONTEXT_PART.search(rid or "")
    return m[1] if m else ""


def takes_context() -> bool:
    """Can the installed shortlist-ai add context to the profile it scores (match_jobs' context)?"""
    import inspect

    try:
        from shortlist_ai.pipeline import match_jobs
    except ImportError:
        return False
    try:
        params = inspect.signature(match_jobs).parameters
    except (TypeError, ValueError):
        return False
    return "context" in params or any(p.kind is p.VAR_KEYWORD for p in params.values())


# The prompts shortlist-ai had before they could be edited (0.1.1): shown read-only (see prompt_info).
_FIXED_PROMPTS = (
    ("resume_system", "shortlist_ai.extract", "RESUME_SYSTEM", "Reads a resume into structured fields."),
    ("job_system", "shortlist_ai.extract", "JOB_SYSTEM", "Turns a posting into must-haves and nice-to-haves."),
    ("score_system", "shortlist_ai.score", "SCORE_SYSTEM", "Judges each requirement met, partial or not met."),
    ("years_system", "shortlist_ai.years", "ROLES_SYSTEM", 'For "N+ years of X": which roles count toward the years.'),
)
UPDATE_HINT = "pip install -U shortlist-ai"


def local_loads_in_process(backends=None) -> str:
    """Why the local backend can't be used, or "": a shortlist-ai from before the shared model server loads the
    model into this process (mlx_lm.load, its _load_local_generator), and `jobwatch ui` is a long-running one: it
    held ~5 GB of GPU memory from its first local score on, leaving the shared server (LOCAL_LLM_URL) too little to
    run. So that kind is refused, never run."""
    if backends is None:
        from shortlist_ai import backends
    if hasattr(backends, "_load_local_generator"):
        return (f"this shortlist-ai loads the local model into jobwatch's own process instead of asking the local "
                f"model server (LOCAL_LLM_URL): {UPDATE_HINT}")
    return ""


def _editable_prompts():
    """shortlist-ai's prompts by name ({name: Prompt}, see shortlist_ai.prompts), or None when it's missing or too
    old to take edited prompts."""
    try:
        from shortlist_ai.prompts import PROMPTS
    except ImportError:
        return None
    return PROMPTS


def sent_prompts(prompts: Mapping[str, str] | None, facts: bool = False) -> dict[str, str]:
    """The prompts to send: the edited ones (scoring.prompts), with softtraits.RULE added to job_system (the edited
    text, or shortlist-ai's own) so the scorer skips personality traits, and with facts (the context carries profile
    facts or a story digest: scorecontext.adds_facts) scorecontext.RULE added to score_system, so a requirement the
    facts cover is no gap and no fact is stretched past its words. Every backend scores through these. Not part of
    resume_id: it is how jobwatch uses the prompt, not an edit, so it never makes a stored score stale. A
    shortlist-ai that can't take prompts gets none."""
    out = dict(prompts or {})
    if (defaults := _editable_prompts()) is None:
        return out
    for name, rule, wanted in (("job_system", softtraits.RULE, True), ("score_system", FACTS_RULE, facts)):
        if not wanted or name not in defaults:
            continue
        base = out.get(name) or defaults[name].default
        if rule not in base:
            out[name] = f"{base.rstrip()}\n{rule}"
    return out


def check_prompts(prompts: Mapping[str, str]) -> str | None:
    """What's wrong with these edited prompts (scoring.prompts), or None. Checked by the shortlist-ai that's
    installed; without one that takes edited prompts they aren't checked here (scoring says so instead)."""
    if _editable_prompts() is None:
        return None
    from shortlist_ai.prompts import PromptError, check
    for name, text in prompts.items():
        try:
            check(name, text)
        except PromptError as e:
            return str(e)
    return None


def prompt_info(edited: Mapping[str, str] | None = None) -> dict:
    """The prompts fit scoring sends, for Settings: installed (shortlist-ai is), editable (it takes edited prompts),
    a note when it can't, and each prompt's name, about (one line), placeholders (ones a template must keep),
    default, text (the edited one, or the default) and edited."""
    edited = dict(edited or {})
    defaults = _editable_prompts()
    if defaults is not None:
        rows = [(p.name, p.about, list(p.placeholders), p.default) for p in defaults.values()]
        return {"installed": True, "editable": True, "note": None, "prompts": _rows(rows, edited)}
    rows = []
    for name, module, constant, about in _FIXED_PROMPTS:
        try:
            rows.append((name, about, [], getattr(importlib.import_module(module), constant)))
        except (ImportError, AttributeError):
            pass
    if not rows:
        return {"installed": False, "editable": False, "note": f"Fit scoring isn't installed: {INSTALL_HINT}",
                "prompts": []}
    note = f"This shortlist-ai can't take edited prompts: {UPDATE_HINT} to edit them."
    if edited:
        note += " The watchlist has edited ones, so scoring stops until then (or until they're removed)."
    return {"installed": True, "editable": False, "note": note, "prompts": _rows(rows, edited)}


def _rows(rows, edited: dict) -> list[dict]:
    return [{"name": name, "about": about, "placeholders": placeholders, "default": default,
             "text": edited.get(name, default), "edited": name in edited}
            for name, about, placeholders, default in rows]


def _safe(key: str) -> str:
    return re.sub(r"[^\w.-]+", "_", key)


def requirement_rows(result, spec) -> list[dict]:
    """Why a score is what it is: each requirement the posting asks for, its verdict, and the resume's words
    that back it (only quotes found in the resume), and whether it is core (the role's central skill, which caps the
    score when missing; kept so recompute.py can work the number out again). A gap the scorer tiered (hard, soft or
    close: see gaptier.py)
    carries "tier", and a soft one "covered_by"; with a shortlist-ai from before tiers, or a prompt that doesn't ask
    for them, a row has neither."""
    asked = {r.id: r.description for r in getattr(spec, "requirements", None) or []}
    rows = []
    for r in getattr(result, "requirements", None) or []:
        unverified = set(r.unverified_quotes)
        row = {"id": r.requirement_id, "requirement": asked.get(r.requirement_id, r.requirement_id),
               "kind": r.kind, "core": bool(getattr(r, "core", False)), "verdict": r.verdict,
               "evidence": [q for q in r.evidence if q not in unverified],
               "evidence_verified": r.evidence_verified, "reasoning": r.reasoning}
        if getattr(r, "tier", None):
            row["tier"] = r.tier
            if getattr(r, "covered_by", ""):
                row["covered_by"] = r.covered_by
        rows.append(row)
    return rows


SOFT_GAPS = 8  # the most soft_gaps lists: the card shows a couple of lines of them


def soft_gaps(fit: dict | None) -> list[str]:
    """What a fit score found missing or only partly shown when it lists no gaps of its own. fit.gaps are the
    must-haves not met; a posting with only a "what an ideal candidate has" list has no must-haves, so a weak fit
    would show an empty Gaps row. Then the requirements judged missing come first, the partly met after, each
    saying whether it is a must-have or a nice to have. Empty when the fit has gaps, or its requirements are all
    met, or it kept none (scores saved before requirements were kept)."""
    if not fit or fit.get("gaps"):
        return []
    rows = fit.get("requirements") or []
    out = []
    for verdict, said in (("not_met", "missing"), ("partial", "partly")):
        for r in rows:
            if r.get("verdict") == verdict:
                kind = "must-have" if r.get("kind") == "must_have" else "nice to have"
                out.append(f"{r.get('requirement', '')} ({kind}, {said})")
    return out[:SOFT_GAPS]


STRENGTHS = 2      # the most strengths a card's line names
STRENGTH_WORDS = 6  # a requirement still longer than this once cut to its subject isn't named: it wouldn't read short
# Where a requirement's subject ends ("Python services, ideally on AWS"), and the words around a subject that say
# nothing of it ("5+ years of experience building ...", "Strong proficiency in ...", "... experience").
_STRENGTH_END = re.compile(r"[,;:(]|\s(?:such as|including|e\.g\.|ideally|preferably|or equivalent|or similar)\b", re.I)
_STRENGTH_LEAD = re.compile(  # (a list of them goes whole: "Deep, hands-on ...", "designing and deploying ...")
    r"^(?:\d+\s*\+?\s*(?:-\s*\d+\s*)?(?:years?|yrs?)\s+(?:of\s+)?|(?:(?:an?\s+)?(?:demonstrated|proven|strong|deep|solid|"
    r"extensive|hands-on|excellent|practical|working|professional|industry)|building|designing|developing|deploying|"
    r"operating|architecting|working with|shipping|owning)(?![\w-])(?:\s*(?:,|&|\band\b))*\s*|"
    r"(?:experience|expertise|proficiency|understanding|knowledge|familiarity|background|fluency)\b\s*"
    r"(?:(?:with|in|of|using|on)\b)?\s*)", re.I)
_STRENGTH_TAIL = re.compile(r"\s+(?:experience|expertise|skills?|knowledge|background)\.?$", re.I)
# A cut that begins or ends mid-phrase ("a technical leader who", "and the") names nothing: better no bullet than that
_JOINING = r"(?:and|or|an?|the|to|of|with|in|on|for)"
_STRENGTH_BROKEN = re.compile(rf"^{_JOINING}\b|\b{_JOINING}$", re.I)


def _subject(requirement: str) -> str:
    """A requirement cut to what it asks for: "5+ years of experience building Python services, ideally on AWS" ->
    "Python services". "" when that is still long, broken off, or names a degree (a credential, not what the work
    rests on)."""
    text = requirement.strip()
    while (cut := _STRENGTH_LEAD.sub("", text, count=1).strip()) != text:
        text = cut
    text = _STRENGTH_END.split(text, maxsplit=1)[0].strip()
    text = _STRENGTH_TAIL.sub("", text).strip(" .")
    if (not text or len(text.split()) > STRENGTH_WORDS or _STRENGTH_BROKEN.search(text)
            or re.search(r"\bdegree\b|\bbachelor|\bmaster'?s\b", text, re.I)):
        return ""
    return text  # (as written: "Python services" isn't "python services")


def strengths(fit: dict | None) -> list[str]:
    """What a fit score found the resume shows, a few words each, for the line saying why a job fits: the requirements
    met, core ones first, then the other must-haves, then the nice-to-haves, each cut to its subject (see _subject);
    the first STRENGTHS that read short. Empty for a score that kept no requirements, or met none that do."""
    rows = [r for r in (fit or {}).get("requirements") or [] if r.get("verdict") == "met"]
    rows.sort(key=lambda r: (not r.get("core"), r.get("kind") != "must_have"))
    out = []
    for r in rows:
        if (s := _subject(str(r.get("requirement") or ""))) and s.lower() not in {o.lower() for o in out}:
            out.append(s)
        if len(out) == STRENGTHS:
            break
    return out


def brief(fit: dict | None) -> dict | None:
    """A fit score without its per-requirement detail, for lists of jobs (one job's view keeps it all). With no
    gaps of its own it carries soft_gaps (see above), so its card can say why the number is low; with requirements
    met, `strengths` (see above), so it can say why the number is high."""
    if not fit:
        return fit
    out = {k: v for k, v in fit.items() if k != "requirements"}
    if extra := soft_gaps(fit):
        out["soft_gaps"] = extra
    if good := strengths(fit):
        out["strengths"] = good
    return out


def calls_at_once(backend: str, workers: int, provider: Provider | None = None) -> int:
    """How many model calls run together: scoring.workers, held to what the backend allows (the local model and a
    provider's own workers: setting, agy's few)."""
    workers = max(1, workers)
    if backend == "local":
        return 1
    if backend == "agy":
        return min(workers, AGY_WORKERS)
    return min(workers, provider.workers) if provider else workers


def score_jobs(jobs: list[Job], resume: Path, backend: str, cache_dir: Path, workers: int = 1,
               progress: Callable[[str], None] | None = None,
               prompts: Mapping[str, str] | None = None, model: str = "",
               keychain: str = "", batch: bool = False,
               key_command: str = "", provider: Provider | None = None,
               context: str = "", context_mode: str = "") -> tuple[dict[str, dict], dict[str, str]]:
    """({job key: result}, {job key: error}). A result has score, must_haves_met/total, gaps, summary,
    requirements (see requirement_rows; results saved before it have none) and scored_by ("backend:model").
    prompts: the edited ones (scoring.prompts) in place of shortlist-ai's own; results belong under
    resume_id(resume, prompts). model: the backend's model (scoring.model); unset, shortlist-ai's own.
    keychain: the macOS keychain item with the Anthropic API key, for Claude (scoring.keychain); key_command: a
    command that prints it instead (scoring.key_command).
    workers: model calls at once (scoring.workers), for Claude; the local model takes one at a time.
    batch: Claude through the Message Batches API, half price, waiting for each batch (minutes, at most a day).
    provider: the scoring.providers entry that `backend` names (an OpenAI-compatible API; `model` is required).
    context: what scoring.context adds to the resume (scorecontext.Context.text), sent as shortlist-ai's context;
    context_mode names the setting it came from. Each result says which (its `context`: mode and id)."""
    try:
        from shortlist_ai.backends import get_backend
        from shortlist_ai.extract import Cache, extract_job
        from shortlist_ai.pipeline import match_jobs
    except ImportError:
        raise ScoringUnavailable(f"scoring needs shortlist-ai: {INSTALL_HINT}") from None
    if batch and backend != "claude":
        raise ScoringUnavailable(f"batch scoring is for Claude (scoring.backend: claude), not {backend}")
    if batch and importlib.util.find_spec("shortlist_ai.batch") is None:
        raise ScoringUnavailable(f"batch scoring needs a newer shortlist-ai: {UPDATE_HINT}")
    # Never score with the shipped prompts what will be stored as scored with the edited ones.
    if prompts and _editable_prompts() is None:
        raise ScoringUnavailable(f"the fit-score prompts are edited (scoring.prompts) and this shortlist-ai can't "
                                 f"use edited prompts: {UPDATE_HINT}, or reset them in Settings")
    if prompts and (problem := check_prompts(prompts)):
        raise ScoringUnavailable(f"scoring.prompts: {problem}")
    sent = sent_prompts(prompts, facts=adds_facts(context))
    edits = {"prompts": sent} if sent else {}  # none: works with a shortlist-ai from before prompts
    # Never score with the resume alone what will be stored as scored with more (see scorecontext).
    if context and not takes_context():
        raise ScoringUnavailable(f"scoring.context is {context_mode or 'set'}, and this shortlist-ai can't add "
                                 f"facts to the resume: {UPDATE_HINT}, or set scoring.context: resume")
    told = {"context": context} if context else {}
    made_with = {"mode": (context_mode or "custom") if context else "resume",
                 "id": hashlib.sha256(context.encode()).hexdigest()[:12] if context else ""}
    if backend == "claude" and (problem := load_api_key(keychain, key_command)):
        raise ScoringUnavailable(problem)
    if backend == "local" and (problem := local_loads_in_process()):
        raise ScoringUnavailable(problem)
    if provider:
        key, problem = provider_key(provider)
        if problem:
            raise ScoringUnavailable(problem)
        if not model:
            raise ScoringUnavailable(f"{provider.name} needs a model: write {provider.name}:<model> in "
                                     f"scoring.fallback (or set scoring.model when it is scoring.backend)")
    elif backend not in ("claude", "local", "agy"):
        raise ScoringUnavailable(f"unknown scoring backend {backend!r}: a provider is defined in scoring.providers")

    progress = progress or (lambda msg: None)
    workers = calls_at_once(backend, workers, provider)
    tokens = _Tokens(None, backend, batch)
    if batch:
        from shortlist_ai.batch import BatchBackend

        def said(msg: str):
            progress(msg)
            if msg.endswith(": collected"):  # shortlist-ai kept a batch's answers: keep what they cost now
                tokens.note()

        model = BatchBackend(cache_dir / "batch", **({"model": model} if model else {}), notify=said)
    elif provider:
        try:
            from shortlist_ai.backends import OpenAIBackend
        except ImportError:
            raise ScoringUnavailable(f"{provider.name} needs a newer shortlist-ai: {UPDATE_HINT}") from None
        model = OpenAIBackend(model, provider.url, key, provider=provider.name,
                              response_format=provider.response_format)
        model.name = provider.name  # scored_by says "acme:<model>", like any backend's
    else:
        model = get_backend(backend, model) if model else get_backend(backend)
        if backend == "agy":
            from .ai import find_agy

            model.executable = find_agy() or "agy"  # `jobwatch ui` as a service has no ~/.local/bin on PATH
    if not batch:
        _limit_calls(model, backend)
    cache = Cache(cache_dir / "shortlist")
    postings = cache_dir / "postings"
    postings.mkdir(parents=True, exist_ok=True)
    by_name = {}
    for job in jobs:
        name = _safe(job.key)
        by_name[name] = job
        (postings / f"{name}.md").write_text(job.to_text(), encoding="utf-8")

    out_of: list[str] = []  # the first error that says the step is out (quota, credit, a 429): no more calls this run

    def one(name: str):
        job = by_name[name]
        if out_of:
            return name, None, out_of[0]
        progress(f"requirements  {job.display_company}: {job.title}")
        try:
            return name, extract_job(postings / f"{name}.md", model, cache, **edits), None
        except Exception as e:
            error = error_text(e)
            if paused_until(error):
                out_of.append(error)
            return name, None, error

    def run() -> tuple[dict[str, dict], dict[str, str]]:
        specs, errors = {}, {}
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for name, spec, error in pool.map(one, by_name):
                if error:
                    errors[by_name[name].key] = error
                else:
                    specs[name] = spec
        if out_of:  # matching what was read would only meet the same refusal, a call per job
            errors.update({by_name[name].key: out_of[0] for name in specs})
            specs = {}
        if not specs:
            return {}, errors
        matches = match_jobs(resume, specs, model, cache=cache, workers=workers, progress=progress, **edits, **told)
        errors.update({by_name[k].key: v for k, v in matches.errors.items()})
        results = {}
        for m in matches.matches:
            r = m.result
            if missing := unjudged(r.flags):
                errors[by_name[m.job_id].key] = (f"the model judged {len(r.requirements) - len(missing)} of "
                                                 f"{len(r.requirements)} requirements (none for {', '.join(missing)})")
                continue
            results[by_name[m.job_id].key] = {
                "score": r.score, "must_haves_met": r.must_haves_met, "must_haves_total": r.must_haves_total,
                "gaps": m.gaps, "summary": r.summary, "flags": r.flags,
                "requirements": requirement_rows(r, specs.get(m.job_id)),
                "scored_by": f"{getattr(model, 'name', backend)}:{getattr(model, 'model', '')}",
                "context": made_with,
            }
        return results, errors

    tokens.model = model
    out = None
    try:
        out = model.run(run) if batch else run()
        return out
    except Exception as e:  # a batch is sent whole: the API refusing it fails the run, not one job
        if why := account_down(e):
            raise ScoringUnavailable(why) from e
        # the model failed on what every job needs (reading the resume), or the API refused the run (a 429)
        if type(e).__name__ == "BackendError" or paused_until(error_text(e)):
            said = error_text(e).removeprefix(f"{type(e).__name__}: ")
            raise ScoringUnavailable(f"{getattr(model, 'name', backend)} couldn't score: {said}") from e
        raise
    finally:
        tokens.note(len(out[0]) if out else 0)


# Out of a quota (agy's weekly or five-hour one, Gemini's RESOURCE_EXHAUSTED), or only rate limited (a 429)
_QUOTA = re.compile(r"quota|usage limit|resource_exhausted|hit (?:your|the) [\w -]{0,20}limit|"
                    r"\b(?:weekly|daily|hourly|monthly|\d+[- ]?hour|five[- ]hour) limit", re.I)
_RATE = re.compile(r"rate.?limit|too many requests|\b429\b", re.I)
# The wait a quota or rate limit names: agy's "Resets in 138h16m" or "4h53m6s", "it refreshes in 5 days, 10 hours",
# "try again in 30 seconds", the "retry after 20s" score_jobs adds from a Retry-After header, Google's retryDelay
_UNIT = r"(?:days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)(?![a-z])"
_WAIT = re.compile(r"(?:resets?|refresh(?:es)?|renews?|try again|retry|available again)\s+(?:in|after)\s*:?\s*"
                   rf"((?:\d+(?:\.\d+)?\s*{_UNIT}[\s,]*(?:and\s+)?)+)", re.I)
_RETRY_DELAY = re.compile(r"retryDelay\W+(\d+(?:\.\d+)?)s", re.I)
_PART = re.compile(r"(\d+(?:\.\d+)?)\s*([dhms])", re.I)
_SECONDS = {"d": 86400, "h": 3600, "m": 60, "s": 1}
_NO_CREDIT = re.compile(r"insufficient[ _](credit|funds|balance)|billing[ _]error|payment required|\b402\b", re.I)
_DOWN = re.compile(r"API at \S+ answered 5\d\d\b")  # a provider's own 5xx (shortlist-ai's OpenAIBackend words it so)
PAUSE = timedelta(hours=1)  # how long a step out of credit (or with no reset time given) is skipped before a retry
PAUSE_DOWN = timedelta(minutes=10)  # a provider answering 5xx: usually brief
NO_TIME = "no reset time given, so tried again in an hour"
UNTIL_RESUMED = datetime(9999, 1, 1, tzinfo=UTC)  # a pause no clock ends (the credit's total cap): `scorers --resume`


def reset_wait(error: str) -> timedelta | None:
    """How long the error says to wait before the quota or rate limit lifts, or None when it names no time."""
    if m := _WAIT.search(error):
        return timedelta(seconds=sum(float(n) * _SECONDS[u.lower()] for n, u in _PART.findall(m[1]))) or None
    if m := _RETRY_DELAY.search(error):
        return timedelta(seconds=float(m[1])) or None
    return None


def paused_until(error: str, now: datetime | None = None) -> tuple[str, datetime] | None:
    """Whether a scoring failure means the step can't score for a while, and until when: out of credit or its key
    refused (an hour: credit can be bought any time), or out of quota or rate limited (until the reset or retry time
    the error names, else an hour, and the reason says so). None for a failure of one job."""
    now = now or datetime.now(UTC)
    wait = reset_wait(error)
    if "credit balance is too low" in error or "out of credit" in error or _NO_CREDIT.search(error):
        return f"out of credit ({NO_TIME})", now + PAUSE
    if "refused the key" in error or "AuthenticationError" in error or "PermissionDeniedError" in error:
        return "API key refused", now + PAUSE
    if "refused the model" in error:  # a model the API no longer serves (a 404): no job will score with it
        return "model not served", now + PAUSE
    if _QUOTA.search(error) or _RATE.search(error):
        why = "out of quota" if _QUOTA.search(error) else "rate limited"
        return (why, now + wait) if wait else (f"{why} ({NO_TIME})", now + PAUSE)
    if _DOWN.search(error):
        return "unavailable (server error)", now + PAUSE_DOWN
    return None


def error_text(e: Exception) -> str:
    """An exception as a job's error: its type and message, with the wait a 429 asked for (shortlist-ai's
    BackendError.retry_after, or the Retry-After header of an anthropic SDK error) as "retry after Ns", so
    paused_until pauses the step that long."""
    text = f"{type(e).__name__}: {e}"
    wait = getattr(e, "retry_after", None)
    if wait is None and (response := getattr(e, "response", None)) is not None:
        wait = (getattr(response, "headers", None) or {}).get("retry-after")
    try:
        return f"{text} (retry after {float(wait):.0f}s)" if wait is not None else text
    except (TypeError, ValueError):  # an HTTP date: the hour's pause will do
        return text


_TIMED_OUT = re.compile(r"APITimeoutError|timed out|didn't answer within|ReadTimeout", re.I)


def failure_reason(error: str, timeout: float | None = None) -> str:
    """A scoring failure in a few words, for the page and the Activity log: a pause as it was said ("agy out of
    quota, paused until Tue Dec 1 9:50 PM"), why a step was refused (see paused_until), a call that got no answer in
    time (`timeout`: the seconds it was given), else the error without its exception's name, cut short."""
    text = " ".join((error or "").split())
    if "paused until" in text:
        return text
    if found := paused_until(text):
        return found[0]
    if _TIMED_OUT.search(text):
        return f"no answer within {timeout:g} s (timed out)" if timeout else "timed out"
    text = re.sub(r"^\w+(?:Error|Exception): ", "", text)
    return text if len(text) <= 240 else text[:239] + "…"


# The most one model call may take, and how many times it is tried again, while someone waits for it (see
# interactive_calls); None: each backend's own (Claude's client waits 10 minutes a call and tries it 3 times).
_CALL_LIMITS: ContextVar[tuple[float, int] | None] = ContextVar("jobwatch_call_limits", default=None)


@contextmanager
def interactive_calls(timeout: float, retries: int) -> Iterator[None]:
    """Inside the block, each model call score_jobs makes waits at most `timeout` seconds and is tried again at most
    `retries` times: for a score someone is waiting on (the page's Score again). Without it a stuck Claude call is a
    failure only after half an hour (the anthropic SDK's 600 s, three tries). agy and a scoring.providers API keep
    their own timeout when it is shorter; the local model is left alone (its server queues every program's calls, so
    a long wait there is no failure)."""
    token = _CALL_LIMITS.set((timeout, retries))
    try:
        yield
    finally:
        _CALL_LIMITS.reset(token)


def _limit_calls(model, backend: str):
    """Hold a backend's calls to interactive_calls' limits, when the caller set them."""
    limits = _CALL_LIMITS.get()
    if not limits or backend == "local":
        return
    timeout, retries = limits
    client = getattr(model, "client", None)
    if client is not None and hasattr(client, "with_options"):  # Claude's: the anthropic SDK's client
        model.client = client.with_options(timeout=timeout, max_retries=retries)
    elif isinstance(getattr(model, "timeout", None), int | float):  # agy's and a provider's own
        model.timeout = min(model.timeout, timeout)


def account_down(e: Exception) -> str:
    """Why the API won't score anything until its account is fixed (no credit left, a key it refuses), or "" for
    a failure of this one run. That one is ScoringUnavailable, which scoring.fallback takes over from."""
    if "credit balance is too low" in str(e):
        return "Claude's API is out of credit (console Billing: buy credits or turn on auto-reload)"
    if type(e).__name__ in ("AuthenticationError", "PermissionDeniedError"):
        return f"Claude's API refused the key: {e}"
    return ""


# Where score_jobs leaves the Claude token usage of a run for whoever asked (see collecting_usage), so the callers'
# signatures stay as they are.
_USAGE_SINK: ContextVar[Callable[[dict], None] | None] = ContextVar("jobwatch_score_usage", default=None)
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens")


@contextmanager
def collecting_usage(record: Callable[[dict], None] | None = None) -> Iterator[list[dict]]:
    """The token usage of every Claude run of score_jobs inside the block, each {backend, model, batch, jobs,
    input_tokens, output_tokens, cache_write_tokens, cache_read_tokens}, for Store.add_score_cost. A run hands
    them over in parts (see _Tokens); record gets each part as it comes, so what was paid for is kept even when
    the process is stopped part way (the page restarted during a batch run)."""
    used: list[dict] = []

    def sink(part: dict):
        used.append(part)
        if record:
            record(part)

    token = _USAGE_SINK.set(sink)
    try:
        yield used
    finally:
        _USAGE_SINK.reset(token)


class _Tokens:
    """A run's tokens (shortlist-ai's backend.usage, from the API replies) for collecting_usage, each note() handing
    over only what's new since the one before: after each batch is collected, and at the run's end with the jobs it
    scored. Claude only: the on-device model and agy don't bill by the token."""

    def __init__(self, model, backend: str, batch: bool):
        self.model, self.backend, self.batch = model, backend, batch
        self.seen = dict.fromkeys(TOKEN_FIELDS, 0)

    def note(self, jobs: int = 0):
        sink, usage = _USAGE_SINK.get(), getattr(self.model, "usage", None)
        if sink is None or self.backend != "claude" or not getattr(usage, "calls", 0):
            return
        now = {f: getattr(usage, f) for f in TOKEN_FIELDS}
        new = {f: now[f] - self.seen[f] for f in TOKEN_FIELDS}
        if not jobs and not any(new.values()):
            return
        self.seen = now
        sink({"backend": self.backend, "model": str(getattr(self.model, "model", "")), "batch": self.batch,
              "jobs": jobs, **new})


def _note_usage(model, backend: str, batch: bool, jobs: int):
    """A whole run's tokens at once (for a caller that has no _Tokens of its own)."""
    _Tokens(model, backend, batch).note(jobs)


def scorer_label(scored_by: str) -> str:
    """Who made a score, for people: "claude-sonnet-5-5", or "Qwen3.5-9B-MLX-4bit (local)"."""
    backend, _, model = scored_by.partition(":")
    named = backend != "claude" and model  # a provider's, agy's or the on-device one
    return f"{model.rsplit('/', 1)[-1]} ({backend})" if named else model or backend


def load_api_key(keychain: str, command: str = "") -> str | None:
    """For Claude: ANTHROPIC_API_KEY from the macOS keychain item named `keychain` (scoring.keychain), when the
    environment doesn't have a key already. Kept in this process's environment only: never stored, printed or
    logged. None when there's a key to use (or no keychain item named), else why there isn't one.
    command: scoring.key_command, a command that prints the key (a password manager's CLI, or a helper that asks
    for Touch ID), run in place of the keychain read; it may wait for the person to approve."""
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return None
    if command:
        with _KEY_LOCK:  # the page's chat and scoring can ask at once: one approval serves both
            if os.environ.get("ANTHROPIC_API_KEY"):
                return None
            return _key_from_command(command)
    if not keychain:
        return None
    key, problem = keychain_key(keychain, "scoring.keychain")
    if key:
        os.environ["ANTHROPIC_API_KEY"] = key
    return problem


def keychain_key(item: str, setting: str) -> tuple[str, str | None]:
    """(the key in the macOS keychain item `item`, None) or ("", why there isn't one); `setting` names where the
    item was configured, for the message. The key is returned to the caller only: never printed or logged."""
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", item, "-w"],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return "", f"couldn't read the keychain item {item!r} ({setting}): {type(e).__name__}"
    if r.returncode or not r.stdout.strip():
        return "", (f"no API key in the keychain item {item!r} ({setting}): add one with "
                    f"`security add-generic-password -s {item} -a \"$USER\" -w`")
    return r.stdout.strip(), None


def provider_key(provider: Provider) -> tuple[str, str | None]:
    """(a provider's API key, None) or ("", why there isn't one): the environment variable first (ACME_API_KEY for
    a provider named acme), else the macOS keychain item, kept in this process's environment so the keychain is
    asked once. Never printed or logged."""
    if key := os.environ.get(provider.env, "").strip():
        return key, None
    key, problem = keychain_key(provider.item, f"scoring.providers.{provider.name}.keychain")
    if key:
        os.environ[provider.env] = key
    return key, problem


KEY_COMMAND_WAIT = 120  # seconds: the command may be waiting for the person's approval
_KEY_LOCK = threading.Lock()


def _key_from_command(command: str) -> str | None:
    """The key from scoring.key_command's output. What it prints is never repeated in a message; what it says on
    stderr is, briefly, so a refused approval or a missing item explains itself."""
    try:
        argv = [os.path.expanduser(part) for part in shlex.split(command)]
    except ValueError as e:
        return f"scoring.key_command isn't a command line: {e}"
    if not argv:
        return None
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=KEY_COMMAND_WAIT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"couldn't run scoring.key_command ({argv[0]}): {type(e).__name__}"
    if r.returncode or not r.stdout.strip():
        said = " ".join((r.stderr or "").split())[:200]
        return f"scoring.key_command gave no API key (exit {r.returncode})" + (f": {said}" if said else "")
    os.environ["ANTHROPIC_API_KEY"] = r.stdout.strip()
    return None
