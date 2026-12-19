"""Which choice of a form's list states a fact of yours, when the list's words don't say it plainly: the model judges.

The extension fills a list from your profile by its words first (a Degree list with one "Master's" entry). When the
list has none or several ("Master of Science", "Master of Business Administration", "Masters (MA, MS)"), picking the
right one is a judgement, so the extension sends the question, the fact (your degree line as the profile words it) and
the choices here (POST /ext/pick), and a model picks one, or none when none fits. Before this, such a list was left to
the person ("No single choice in the list is a Master's degree"). A search box's list (a school, a field of study, a
certification, whose names the form's list words its own way) comes here the same way, with the entries it listed.

- Through llm.order when it is set, else the chat backend (a public user's default: the model on this computer).
- One call for every list of a form, and each answer kept (option-picks.json beside the store) by a hash of the
  question, the fact and the choices, so the same list is never asked twice.
- The model's answer must be one of the choices, by its number; anything else is no pick, and the list stays the
  person's to choose (the extension's own rules answer meanwhile).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .config import Config

FILE = "option-picks.json"
MAX_OPTIONS = 120
TOKENS = 300
SYSTEM = ("You fill in a job application for a person, and a wrong answer is worse than none. For each numbered "
          "question you get the person's own fact and the form's numbered choices. Pick the one choice that states "
          "the very same fact in the form's own words: the same degree at the same level (an abbreviation such as MS "
          "for a Master of Science is fine; a degree the list knows only by another name of the same degree, such as "
          "an Artium Baccalaureus under Bachelor of Arts, is the same degree; when the list holds one degree "
          "under several names, take the first of them), the same school under its official or common name (an "
          "entry naming the school without its campus, when the list names no campus of it, is the same school), the "
          "same field of study or the broader field the form's list files it under, the same certification by its "
          "full name or its abbreviation. A different certification, school or degree is never a match, however close "
          "its field (a security certification is not another security certification). When no choice is the same, "
          "or several are equally, answer 0. Reply with JSON only: "
          '{"picks": [{"q": <question number>, "choice": <choice number or 0>}]}')
VERSION = 4 # in the key of every kept pick: a pick made under an older prompt is asked again


class NoModel(RuntimeError):
    """No model could answer."""


def _key(question: str, want: str, options: list[str]) -> str:
    raw = json.dumps([VERSION, question.strip().lower(), want.strip().lower(), options], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _path(state: Path) -> Path:
    return Path(state).expanduser().parent / FILE


def _kept(state: Path) -> dict:
    try:
        got = json.loads(_path(state).read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(state: Path, kept: dict) -> None:
    path = _path(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def prompt(asks: list[dict]) -> str:
    parts = []
    for n, a in enumerate(asks, 1):
        choices = "\n".join(f"  {i}. {o}" for i, o in enumerate(a["options"], 1))
        parts.append(f"Question {n}: {a['question']}\nThe person's fact: {a['want']}\nChoices:\n{choices}")
    return "\n\n".join(parts)


def complete(cfg: Config, system: str, content: str, tokens: int, say: str) -> tuple[str, str]:
    """(the model's reply, who wrote it), through llm.order when it's set, else the chat backend. NoModel when none can
    answer. questionmatch.py asks through this too."""
    from . import chat

    messages = [{"role": "user", "content": content}]
    try:
        if cfg.llm.order:
            from . import llmorder  # it reaches back to the scoring modules
            text, got = llmorder.complete(cfg, llmorder.Prompt(system, messages, tokens, say=say))
            return text, llmorder.who(got)
        c = cfg.chat
        chat.check(c.backend, c.keychain, c.key_command)
        text = "".join(p for p in chat.reply(c.backend, system, messages, model=c.model, max_tokens=tokens)
                       if isinstance(p, str))
        return text, chat.where(c.backend, c.model).get("label", c.backend)
    except Exception as e:  # no model, out of credit, a failed call: the person picks
        raise NoModel(f"{type(e).__name__}: {e}") from None


def ask(cfg: Config, content: str) -> tuple[str, str]:
    """The model's pick for `content` and who made it (complete). Tests replace this."""
    return complete(cfg, SYSTEM, content, TOKENS, "Picking from a form's list")


def parse(reply: str, asks: list[dict]) -> list[int]:
    """Each question's choice as an index into its options, -1 for none; a reply that doesn't read is all -1."""
    out = [-1] * len(asks)
    m = re.search(r"\{.*\}", reply or "", re.S)
    try:
        picks = json.loads(m.group(0)).get("picks") if m else None
    except (ValueError, AttributeError):
        picks = None
    for p in picks if isinstance(picks, list) else []:
        try:
            q, c = int(p.get("q")), int(p.get("choice"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 1 <= q <= len(asks) and 1 <= c <= len(asks[q - 1]["options"]):
            out[q - 1] = c - 1
    return out


def clean(asks) -> list[dict]:
    out = []
    for a in asks if isinstance(asks, list) else []:
        if not isinstance(a, dict):
            continue
        options = [" ".join(str(o).split())[:200] for o in (a.get("options") or [])][:MAX_OPTIONS]
        out.append({"question": " ".join(str(a.get("question") or "").split())[:300],
                    "want": " ".join(str(a.get("want") or "").split())[:300], "options": options})
    return out


def pick(cfg: Config, asks) -> dict:
    """POST /ext/pick: {picks: [{index, option, by}]} in the order asked; index -1 when no choice was picked."""
    asks = clean(asks)
    kept = _kept(cfg.state)
    keys = [_key(a["question"], a["want"], a["options"]) for a in asks]
    todo = [i for i, k in enumerate(keys) if k not in kept and asks[i]["want"] and asks[i]["options"]]
    note = ""
    if todo:
        batch = [asks[i] for i in todo]
        try:
            reply, by = ask(cfg, prompt(batch))
            for i, index in zip(todo, parse(reply, batch), strict=True):
                kept[keys[i]] = {"index": index, "by": by}
            _keep(cfg.state, kept)
        except NoModel as e:
            note = f"No model could pick: {e}"
    picks = []
    for a, k in zip(asks, keys, strict=True):
        got = kept.get(k) or {"index": -1, "by": ""}
        index = got["index"] if isinstance(got.get("index"), int) and -1 <= got["index"] < len(a["options"]) else -1
        picks.append({"index": index, "option": a["options"][index] if index >= 0 else "", "by": got.get("by", "")})
    return {"picks": picks, **({"note": note} if note else {})}
