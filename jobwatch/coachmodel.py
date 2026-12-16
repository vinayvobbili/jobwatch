"""One model call for the Coaching tab's planner parts (rolegroups.py, practice.py), as coaching.ask makes its own:
through llm.order when it's set, else chat.backend, so the text goes only where the person's own model settings send
it. NoModel (coaching's) when none can answer: each caller then falls back to its plain reading."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import chat, promptbook
from .coaching import FOLDER, NoModel
from .config import Config


def digest(*parts: str) -> str:
    """A short fingerprint of what a kept reading was made from (the prompt as sent, say)."""
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:16]


def ask(cfg: Config, prompt: str, content: str, tokens: int, say: str) -> tuple[str, str]:
    """(the reply, who wrote it) to `content` under the prompt named `prompt` (promptbook). Tests replace the callers'
    own ask instead of this."""
    system = promptbook.render(cfg, prompt)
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
    except Exception as e:  # no model, out of credit, a failed call: the caller's plain reading takes over
        raise NoModel(f"{type(e).__name__}: {e}") from None


def kept_dir(cfg: Config) -> Path:
    """Where the Coaching tab keeps what it read and what you ticked, beside the store."""
    return Path(cfg.state).expanduser().parent / FOLDER


def save(where: Path, data: dict) -> None:
    """Writes `data` as JSON, whole or not at all (a .new file moved into place). OSError when it can't."""
    where.parent.mkdir(parents=True, exist_ok=True)
    tmp = where.with_name(where.name + ".new")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(where)


def load(where: Path) -> dict:
    """What save wrote; {} when nothing is kept or it can't be read."""
    try:
        got = json.loads(where.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def reply_json(reply: str) -> dict | None:
    """The JSON object in a model's reply, or None."""
    m = re.search(r"\{.*\}", reply or "", re.S)
    try:
        got = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    return got if isinstance(got, dict) else None
