"""A headline and summary written for the posting, from confirmed facts only: what Prepare's resume step asks for when
the version resume-kit drafted still carries wording that wasn't written for this job (a general resume's, or
another job's, see resume-kit's `resume wording`).

The model is one of the writers your resume scores already send your resume to (resume-kit's chain: agy with
nothing in its reach, see agytext.py, then the local model); a Claude entry is not used here, so nothing goes
anywhere a resume score wouldn't send it (`llm.order`, when set, takes the chain's place). It reads the posting, the
drafted resume's own text and the titles you have held or already use, and answers with JSON. resume-kit then holds
what it wrote to your facts (`resume wording --set --by`): every claim traced to a fact, a headline that leads with a
title you held or use, no rank no fact shows, no guardrail broken. What fails goes back once with the reasons; when
nothing passes, the general wording stays and the Prepare dialog asks you to approve or edit it.
"""

from __future__ import annotations

import os
import time

from pydantic import BaseModel, StrictStr

from . import agytext, callrec, chat, modeljson, promptbook, redonote, resumechain, writer
from .config import Config, fallback_entry
from .store import Store

MAX_POSTING = 6000
TRIES = 3          # model answers in all, across the writers
BUDGET = 150       # seconds: a writer isn't started past this
AGY_TIMEOUT = 75
MAX_TOKENS = 900
DEFAULT_CHAIN = ("agy", "local")  # resume-kit's own when its chain is unset

PROMPT = """You write the headline and summary at the top of a resume, for one job posting.

Use ONLY facts in the RESUME below. Never add a number, tool, employer, title, rank or claim the resume doesn't show,
never inflate one, and don't copy the posting's wording unless the resume shows the same thing.

The headline is "TITLE  •  focus area  •  focus area": three parts, under 90 characters in all, so that it fits on one
line of the page. TITLE must be exactly one of these titles:
{titles}
Pick the one closest to the posting; the two focus areas are short, and are what the resume shows that this posting
asks for most.

The summary is one paragraph of 2 to 4 sentences, under 420 characters in all, so that it takes no more than four
lines, first person without "I" at the start. It covers what the person has done over the last five years or so, at a
high level, in plain sentences a person would say out loud, and makes the reader want to read on. It leads with what
they have built recently (their AI projects, where the resume shows them) rather than with job titles such as
incident commander or detection engineer, and keeps one short clause for this posting's own field: the bullets below
carry the proof. Years of experience belong in it; tool counts, case counts, percentages and other measured results do
not, they stay in the bullets.

POSTING:
<<<
{posting}
>>>

RESUME:
<<<
{resume}
>>>"""

ASK = 'Answer with JSON only: {"headline": "...", "summary": "..."}'


def chain(cfg: Config) -> list[str]:
    """The writers to try, as `backend[:model]` entries: resume-kit's scoring chain without its Claude entries.
    ["order"] with llm.order set, which takes its place."""
    if cfg.llm.order:
        return ["order"]
    listed = resumechain.asked(resumechain.content_dir(), os.environ.get(resumechain.ENV, ""))
    entries = resumechain.as_resume_kit(listed) or list(DEFAULT_CHAIN)
    return [e for e in entries if fallback_entry(e)[0] in ("agy", "local")]


class _Wording(BaseModel):
    headline: StrictStr
    summary: StrictStr
    not_shown: list[StrictStr] = []  # what a redo's note asked for that the resume doesn't show (redonote.py)


def _parse(text: str) -> dict | None:
    got = modeljson.read(text, _Wording)
    if got and got.headline.strip() and got.summary.strip():
        gaps = [s.strip()[:120] for s in got.not_shown if s.strip()][:5]
        out = {"headline": got.headline.strip(), "summary": got.summary.strip()}
        return {**out, "not_shown": gaps} if gaps else out
    return None


def _ask(cfg: Config, store: Store | None, entry: str, prompt: str, ask: str) -> tuple[str, str]:
    """(the model's text, who wrote it: "agy:<model>" or "local"; "claude:<model>" only through llm.order)."""
    if entry == "order":
        text, where = writer.complete(cfg, prompt, ask, MAX_TOKENS)
        return text, "local" if where["local"] else f"{where['backend']}:{where['model']}"
    backend, model = fallback_entry(entry)
    if backend == "agy":
        from .followup import agy_model
        from .watch import pause_end, scorer_id, step_pause
        model = model or agy_model(cfg)
        if store is not None and (pause := step_pause(store.scorers_down(), scorer_id("agy", model))):
            raise agytext.AgyFailed(f"agy is paused until {pause_end(pause['until'])}: {pause['reason']}")
        try:
            text = agytext.complete(f"{prompt}\n\n{ask}", model, timeout=AGY_TIMEOUT)
        except agytext.AgyFailed as e:
            callrec.note("agy", model, failed=str(e)[:200])
            raise
        callrec.note("agy", model)
        return text, f"agy:{model}"
    text, where = writer.complete(cfg, prompt, ask, MAX_TOKENS, local=True)
    return text, "local" + (f":{where['model']}" if where.get("model") else "")


def write(cfg: Config, store: Store | None, posting: str, resume: str, titles: list[str], check) -> dict:
    """Have a writer draft {headline, summary} and `check` it (resume-kit's `wording --set --by`: returns its state,
    or raises ValueError with what failed). {by, state} when one passed, else {by: "", tried: [why each failed]}."""
    prompt = promptbook.render(cfg, "headline",
                               titles="\n".join(f"- {t}" for t in titles) or "- (none: use the resume's latest title)",
                               posting=posting.strip()[:MAX_POSTING], resume=resume.strip()) + redonote.block()
    tried: list[str] = []
    start, left = time.monotonic(), TRIES
    for entry in chain(cfg):
        ask = ASK
        while left and time.monotonic() - start < BUDGET:
            left -= 1
            try:
                with callrec.what("Headline and summary"):
                    text, by = _ask(cfg, store, entry, prompt, ask)
            except (agytext.AgyFailed, chat.ChatUnavailable) as e:
                tried.append(f"{entry}: {e}")
                break  # this writer can't answer now: the next one
            except Exception as e:  # the model or its server failed
                tried.append(f"{entry}: {type(e).__name__}: {str(e)[:160]}")
                break
            got = _parse(text)
            if not got:
                tried.append(f"{by}: no headline and summary in its answer")
                continue
            try:
                return {"by": by, "state": check(got["headline"], got["summary"], by),
                        "not_shown": got.get("not_shown") or []}
            except ValueError as e:
                why = str(e).strip()
                tried.append(f"{by}: {why[:400]}")
                ask = f"{ASK}\n\nYour last answer failed these checks against the resume; fix every one:\n{why[:1500]}"
    return {"by": "", "tried": tried}
