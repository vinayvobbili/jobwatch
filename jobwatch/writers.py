"""Which model writes what: Settings' read-only view (GET /api/writers), worked out from the watchlist, the scoring
chain's pauses and the API credit's ledger at each call. No model is called and no key is read or shown.

Each task is {id, group, name, icon, steps, sends, setting}. `steps`: the writers in the order tried, each {kind
(claude, agy, local, template or the name of a scoring.providers API), label, model, note, off (why it isn't tried
now, or "")}. `sends`: what leaves this computer when a step off it writes, [] when none can. `setting`: the
watchlist keys that decide it.
"""

from __future__ import annotations

from datetime import date, datetime

from . import credit, followup, llmorder, outreach, resumechain, tailor
from .config import Config, fallback_entry
from .scorestats import default_model
from .store import Store
from .watch import chain_steps, unavailable_now

CHAT_SENDS = {
    "chat": ["your question", "what the assistant looks up to answer it (applications, notes, postings, resume)"],
    "prep": ["the posting", "your resume", "your stories", "your notes on the job"],
    "mock": ["the posting", "your resume", "your stories", "your spoken answers as text"],
    "answers": ["the form's question", "the posting", "your resume", "your stories"],
    "titles": ["your resume", "your goals"],
}
SCORE_SENDS = ["the posting's text", "your resume"]
ORDER_SETTING = "llm.order, llm.never_send"
CONTEXT_SENDS = {"resume_facts": ["your profile's confirmed facts"],
                 "resume_facts_stories": ["your profile's confirmed facts", "a cleaned digest of your stories"]}


def _day(d: date) -> str:
    return f"{d:%b} {d.day}"


def _step(kind: str, label: str, model: str = "", note: str = "", off: str = "") -> dict:
    return {"kind": kind, "label": label, "model": model, "note": note, "off": off}


def _here(model: str = "") -> dict:
    return _step("local", "This computer", model, "free")


def _task(id: str, group: str, name: str, icon: str, steps: list[dict], sends: list[str], setting: str) -> dict:
    away = any(s["kind"] not in ("local", "template") for s in steps)
    return {"id": id, "group": group, "name": name, "icon": icon, "steps": steps, "sends": sends if away else [],
            "setting": setting}


def _scorer(backend: str, model: str, note: str = "", off: str = "") -> dict:
    model = model or default_model(backend)
    if backend == "local":
        return _step("local", "This computer", model, "free", off)
    label = {"claude": "Claude API", "agy": "agy"}.get(backend, backend)
    return _step(backend, label, model, note, off)


def _fit(cfg: Config, store: Store, now: datetime | None) -> dict:
    dated = {fallback_entry(e): e for e in cfg.score_fallback if credit.is_dated(e)}
    steps = []
    for sid in chain_steps(cfg):
        backend, _, model = sid.partition(":")
        entry = dated.get((backend, model))
        note = credit.note(entry, credit.today_eastern(now)) if entry else \
            {"claude": "billed per job", "agy": "your subscription's quota"}.get(backend, "that API's limits")
        steps.append(_scorer(backend, model, note, unavailable_now(cfg, store, backend, model)))
    sends = SCORE_SENDS + CONTEXT_SENDS.get(cfg.score_context, [])
    setting = f"{ORDER_SETTING}; scoring.credit" if cfg.llm.order else "scoring.backend, scoring.fallback"
    return _task("fit", "scores", "Fit scores", "target", steps, sends, setting)


def _resume(cfg: Config, store: Store, now: datetime | None) -> dict:
    setting = "resume-kit: $RESUME_KIT_BACKEND, else its content folder's jobwatch.yaml scoring:; the credit's caps"
    if not tailor.ready(cfg.resume_kit):
        return _task("resume", "scores", "Resume scores", "file", [_step("template", "resume-kit isn't set up")], [],
                     setting)
    chain = resumechain.plan(cfg, store, now=now)
    steps = []
    for p in chain.passed:  # a preferred scorer left out: shown in its place, with why
        steps.append(_scorer(*fallback_entry(p["scorer"]), off=p["why"]))
    for e in chain.steps:
        backend, model = fallback_entry(e)
        if backend == "claude":
            note = credit.note(chain.credit or e, credit.today_eastern(now))
        else:
            note = "your subscription's quota"
        steps.append(_scorer(backend, model, note))
    if not chain.steps:
        steps += [_step("agy", "agy", "", "resume-kit's own default"), _here()]
    return _task("resume", "scores", "Resume scores", "file", steps, ["the built resume", "the posting's text"],
                 setting)


def _headline(cfg: Config, store: Store, now: datetime | None) -> dict:
    """A tailored resume's headline and summary: the resume scores' writers without Claude (fitwording.py), or
    llm.order's, then your general resume's wording for you to approve or edit."""
    scores = _resume(cfg, store, now)
    steps = [s for s in scores["steps"] if s["kind"] in ("agy", "local", "template")]
    setting = scores["setting"]
    if cfg.llm.order and tailor.ready(cfg.resume_kit):
        steps, setting = _order_steps(cfg, store, now), ORDER_SETTING
    if tailor.ready(cfg.resume_kit):
        steps.append(_step("template", "Your general resume's", "", "you approve or edit it in Prepare"))
    return _task("headline", "scores", "Tailored resume headline and summary", "file", steps,
                 ["the drafted resume", "the posting's text"], setting)


def _draft_steps(cfg: Config, store: Store, now: datetime | None) -> list[dict]:
    """Follow-ups', thank-yous' and contact notes' writers (followup.cloud's order)."""
    steps = []
    if cfg.reply.followup == "claude":
        entry = followup.credit_entry(cfg)
        note = credit.note(entry, credit.today_eastern(now)) if entry else "billed to your API key"
        off = credit.skip_reason(cfg, store, entry, now) if entry else ""
        steps.append(_step("claude", "Claude API", followup.CLAUDE_MODEL, note, off))
        if cfg.reply.followup_agy:
            model = followup.agy_model(cfg)
            steps.append(_step("agy", "agy", model, "no tools or files in reach",
                               unavailable_now(cfg, store, "agy", model)))
    return [*steps, _here()]


def _drafts(cfg: Config, store: Store, now: datetime | None) -> list[dict]:
    setting = "reply.followup, reply.followup_agy, reply.deny"
    steps = _draft_steps(cfg, store, now)
    emails, notes = list(followup.SENT), list(outreach.SENT)
    if cfg.llm.order:
        steps, setting = _order_steps(cfg, store, now), ORDER_SETTING
        emails, notes = list(followup.SENT_IN_FULL), [*notes, "your resume", "the posting's start"]
    return [
        _task("followup", "drafts", "Follow-up and thank-you emails", "send", steps, emails, setting),
        _task("contact", "drafts", "Contact notes", "users", [*steps, _step("template", "Fixed template")], notes,
              setting),
    ]


def _chat_step(cfg: Config) -> dict:
    c = cfg.chat
    if c.backend == "claude":
        return _step("claude", "Claude API", c.claude_model, "billed to your API key")
    return _here()


def _order_steps(cfg: Config, store: Store, now: datetime | None) -> list[dict]:
    """llm.order's writers (see llmorder), each with why it isn't asked now."""
    out = []
    for backend, model in llmorder.steps(cfg):
        if backend == "claude":
            entry = followup.credit_entry(cfg)
            note = credit.note(entry, credit.today_eastern(now)) if entry else "billed to your API key"
            out.append(_step("claude", "Claude API", model, note, llmorder.claude_blocked(cfg, store, model, now)))
        elif backend == "agy":
            out.append(_step("agy", "agy", model, "no tools or files in reach",
                             unavailable_now(cfg, store, "agy", model)))
        else:
            out.append(_here())
    return out


def _chatty(cfg: Config, store: Store, now: datetime | None) -> list[dict]:
    step = [_chat_step(cfg)]
    rows = [("chat", "Chat assistant", "chat"), ("prep", "Prep sheet drafts", "calendar"),
            ("mock", "Mock interviews and story finder", "mic"), ("answers", "Application form answers", "pencil"),
            ("titles", "Job title suggestions", "sparkle")]
    setting = "chat.backend"
    if cfg.llm.order:
        step, setting = _order_steps(cfg, store, now), ORDER_SETTING
    return [_task(i, "chat", name, icon, step, CHAT_SENDS[i], setting) for i, name, icon in rows]


def _letters(cfg: Config, store: Store, now: datetime | None) -> list[dict]:
    step = [_chat_step(cfg) if cfg.reply.backend == "chat" else _here()]
    setting = "reply.backend (chat: follow chat.backend)"
    stories, local_only = [_here()], "always local"
    if cfg.llm.order:
        step = stories = _order_steps(cfg, store, now)
        setting = local_only = ORDER_SETTING
    return [
        _task("cover", "private", "Cover letters", "note", step,
              ["the posting", "your resume", "your stories", "what you ask it to stress"], setting),
        _task("reply", "private", "Replies to recruiters", "inbox", step,
              ["the recruiter's thread", "your resume", "your stories", "your notes"], setting),
        _task("stories", "private", "Likely questions and story checks", "lock", stories,
              ["the posting's asks", "your stories"], local_only),
    ]


def overview(cfg: Config, store: Store, now: datetime | None = None) -> dict:
    """{tasks (see the module), credit: each API credit with its end (a monthly one's next renewal), caps and what the
    ledger says it spent, in all or in this cycle}."""
    money = [{k: c[k] for k in ("model", "until", "monthly", "renews", "since", "skipped", "spent_today", "spent_total",
                                "daily_cap", "total_cap")}
             for c in credit.status(cfg, store, now)]
    for c in money:
        c["ends"] = _day(date.fromisoformat(c["until"]))
        c["since"] = _day(date.fromisoformat(c["since"])) if c["since"] else ""
        c["days_left"] = max((date.fromisoformat(c["until"]) - credit.today_eastern(now)).days, 0)
    tasks = [_fit(cfg, store, now), _resume(cfg, store, now), _headline(cfg, store, now), *_drafts(cfg, store, now),
             *_chatty(cfg, store, now), *_letters(cfg, store, now)]
    return {"tasks": tasks, "credit": money}
