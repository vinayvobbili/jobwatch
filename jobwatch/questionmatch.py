"""Which earlier question a form's question asks again in other words: the model judges, the words answer meanwhile.

The extension offers an earlier answer for a form's question when the two questions share enough words (logic-entries.js
matchPastAnswer). Words miss a question put another way ("What is your notice period?" and "When could you start?"
share none) and can't tell "Years of Python experience" from "Years of Java experience". So with each read of a form
the extension sends the wording of its questions and of the earlier questions it holds answers for (POST /ext/match;
never an answer, a profile fact or an id), and a model says which earlier question, if any, each one asks again.

- Through llm.order when it is set, else the chat backend (a public user's default: the model on this computer).
- The reply never waits on a model: verdicts already kept are sent back at once, and the questions without one are
  asked in the background, all of a form's in one call, and kept (question-matches.json beside the store) by a hash of
  the question. The extension's next read of the form gets them; until then the words decide.
- A match stays good while the earlier question is still among those sent; "none" only while the earlier questions
  sent are the same ones, so a question is asked again once there are new earlier questions to match it to.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path

from .config import Config
from .optionpick import NoModel, complete

FILE = "question-matches.json"
MAX_QUESTIONS = 60
MAX_PAST = 300
TOKENS = 800
SYSTEM = ("You help fill in a job application, and a wrong answer is worse than none. You get the form's numbered new "
          "questions and the numbered questions the person answered on earlier applications. For each new question, "
          "find the earlier question that asks for the very same thing in other words, so its answer can be used "
          "again (\"What is your notice period?\" and \"When could you start?\" ask the same). A question about a "
          "different subject, skill, tool, place or time is not the same, however alike the wording (\"Years of "
          "Python experience\" is not \"Years of Java experience\"; \"Why this company?\" is not \"Why this role?\"). "
          "When no earlier question asks the same, or several do and their answers could differ, answer 0. "
          'Reply with JSON only: {"matches": [{"q": <new question number>, "past": <earlier question number or 0>}]}')
VERSION = 1  # in the key of every kept verdict: one made under an older prompt is asked again

_lock = threading.Lock()
_asking: set[str] = set()  # the keys a background call is answering now


def _norm(text) -> str:
    return " ".join(str(text or "").lower().split())


def _key(question: str) -> str:
    return hashlib.sha256(json.dumps([VERSION, _norm(question)]).encode()).hexdigest()[:32]


def _pool(past: list[str]) -> str:
    return hashlib.sha256(json.dumps(sorted({_norm(p) for p in past})).encode()).hexdigest()[:16]


def _path(state: Path) -> Path:
    return Path(state).expanduser().parent / FILE


def _kept(state: Path) -> dict:
    try:
        got = json.loads(_path(state).read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(state: Path, add: dict) -> None:
    path = _path(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:  # re-read under the lock: two forms' calls may finish together
        kept = {**_kept(state), **add}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)


def clean(items, limit: int) -> list[str]:
    out, seen = [], set()
    for q in items if isinstance(items, list) else []:
        text = " ".join(str(q or "").split())[:300]
        if text and _norm(text) not in seen:
            seen.add(_norm(text))
            out.append(text)
    return out[:limit]


def prompt(questions: list[str], past: list[str]) -> str:
    new = "\n".join(f"{i}. {q}" for i, q in enumerate(questions, 1))
    old = "\n".join(f"{i}. {q}" for i, q in enumerate(past, 1))
    return f"New questions:\n{new}\n\nEarlier questions:\n{old}"


def ask(cfg: Config, content: str) -> tuple[str, str]:
    """(the model's reply, who wrote it). NoModel when none can answer. Tests replace this."""
    return complete(cfg, SYSTEM, content, TOKENS, "Matching a form's questions to earlier ones")


def parse(reply: str, questions: list[str], past: list[str]) -> list[str | None]:
    """Each question's earlier question, '' for none, None when the reply didn't say (asked again next time)."""
    out: list[str | None] = [None] * len(questions)
    m = re.search(r"\{.*\}", reply or "", re.S)
    try:
        got = json.loads(m.group(0)).get("matches") if m else None
    except (ValueError, AttributeError):
        got = None
    for g in got if isinstance(got, list) else []:
        try:
            q, p = int(g.get("q")), int(g.get("past"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 1 <= q <= len(questions) and 0 <= p <= len(past):
            out[q - 1] = past[p - 1] if p else ""
    return out


def judge(cfg: Config, questions: list[str], past: list[str]) -> str:
    """Ask the model about `questions` and keep its verdicts. Returns a note, '' when it answered."""
    try:
        reply, by = ask(cfg, prompt(questions, past))
    except NoModel as e:
        return f"No model could match: {e}"
    finally:
        with _lock:
            _asking.difference_update(_key(q) for q in questions)
    pool = _pool(past)
    _keep(cfg.state, {_key(q): {"past": p, "pool": pool, "by": by}
                      for q, p in zip(questions, parse(reply, questions, past), strict=True) if p is not None})
    return ""


def _verdict(kept: dict, question: str, past: list[str]) -> dict | None:
    got = kept.get(_key(question))
    if not isinstance(got, dict):
        return None
    if got.get("past"):
        return got if _norm(got["past"]) in {_norm(p) for p in past} else None
    return got if got.get("pool") == _pool(past) else None


def match(cfg: Config, body: dict, wait: bool = False) -> dict:
    """POST /ext/match: {matches: [{question, past, by, known}]} in the order asked, `past` '' for none and `known`
    false while no verdict is kept; the unknown ones are asked in the background (at once when `wait`, for tests)."""
    questions = clean(body.get("questions"), MAX_QUESTIONS)
    past = clean(body.get("past"), MAX_PAST)
    if not questions or not past:
        return {"matches": [], "asking": 0}
    kept = _kept(cfg.state)
    todo = [q for q in questions if _verdict(kept, q, past) is None]
    with _lock:
        todo = [q for q in todo if _key(q) not in _asking]
        _asking.update(_key(q) for q in todo)
    note = ""
    if todo:
        if wait:
            note = judge(cfg, todo, past)
            kept = _kept(cfg.state)
        else:
            threading.Thread(target=judge, args=(cfg, todo, past), daemon=True, name="question-match").start()
    out = []
    for q in questions:
        v = _verdict(kept, q, past) or {}
        out.append({"question": q, "past": v.get("past", ""), "by": v.get("by", ""), "known": bool(v)})
    return {"matches": out, "asking": 0 if wait else len(todo), **({"note": note} if note else {})}
